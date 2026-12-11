"""Use case: event details -> dated timeline -> posts (with UTM links) -> one Proposal each."""

import json
import logging
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hackpilot.core.llm import LLMPort
from hackpilot.core.ports import LLMError
from hackpilot.core.proposals import ProposalService
from hackpilot.core.proposals.model import ProposalNotFoundError, ProposalStatus
from hackpilot.core.utm import registration_link
from hackpilot.promotion.domain import (
    TIMEZONE,
    Channel,
    EventDetails,
    Phase,
    Post,
    PostContent,
    PostStatus,
    Slot,
    extract_json_object,
    llm_content,
    parse_timeline,
    template_content,
    template_timeline,
)
from hackpilot.promotion.domain.timeline import at_evening
from hackpilot.promotion.ports import PosterRenderer, PostStore

logger = logging.getLogger(__name__)

PUBLISH_KIND = "promotion.publish_post"
SYSTEM_PROMPT = (
    "detailed thinking off\n"
    "You are the promotion planner for a student hackathon in India. "
    "Reply with one JSON object only, no prose, no links."
)
MEDIUM = {
    Channel.INSTAGRAM: "social",
    Channel.LINKEDIN: "social",
    Channel.TELEGRAM: "messaging",
    Channel.WHATSAPP: "messaging",
    Channel.EMAIL: "email",
}
POSTER_CHANNELS = (Channel.INSTAGRAM, Channel.LINKEDIN, Channel.EMAIL)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _new_plan_id() -> str:
    return "PL-" + uuid.uuid4().hex[:6].upper()


def campaign_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "hackathon"


@dataclass(frozen=True, slots=True)
class PlanResult:
    plan_id: str
    timeline_source: str  # "llm" or "template"
    llm_posts: int  # posts whose text came from the LLM (the rest use templates)
    posts: tuple[Post, ...]


class PlanningService:
    def __init__(
        self,
        store: PostStore,
        llm: LLMPort,
        proposals: ProposalService,
        *,
        form_url: str,
        prefill_field: str = "",
        poster: PosterRenderer | None = None,
        poster_dir: Path | None = None,
        clock: Callable[[], datetime] = _utc_now,
        new_id: Callable[[], str] = _new_plan_id,
    ) -> None:
        self._store = store
        self._llm = llm
        self._proposals = proposals
        self._form_url = form_url
        self._prefill = prefill_field
        self._poster = poster if poster_dir is not None else None
        self._poster_dir = poster_dir
        self._clock = clock
        self._new_id = new_id

    # --- plan ---------------------------------------------------------------

    def create_plan(self, event: EventDetails) -> PlanResult:
        now = self._clock()
        plan_id = self._new_id()
        slots, source = self._timeline(event, now)
        posts: list[Post] = []
        llm_posts = 0
        for index, slot in enumerate(slots, start=1):
            texts = self._ask_texts(event, slot)
            poster = self._render_poster(event, slot, f"{plan_id}-S{index:02d}")
            for channel in slot.channels:
                post_id = f"{plan_id}-{len(posts) + 1:02d}"
                link = self.link(event, channel, post_id)
                content = llm_content(texts.get(channel.value), event, slot, channel, link)
                if content is None:
                    content = template_content(event, slot, channel, link)
                else:
                    llm_posts += 1
                posts.append(
                    self._post(
                        plan_id,
                        post_id,
                        slot,
                        channel,
                        content,
                        link,
                        poster if channel in POSTER_CHANNELS else "",
                    )
                )
        self._store.add_plan(plan_id, event, now)
        self._store.add_posts(posts)
        for post in posts:
            self._propose(post)
        logger.info(
            "Promotion plan created",
            extra={"plan_id": plan_id, "posts": len(posts), "timeline": source},
        )
        stored = tuple(self._store.get(p.post_id) for p in posts)
        return PlanResult(plan_id, source, llm_posts, stored)

    def add_extra_post(self, plan_id: str, channel: Channel, reason: str) -> Post:
        """One extra reminder on ``channel`` (from a strategy adjustment), proposed."""
        event = self._store.plan_event(plan_id)
        now = self._clock()
        day = now.astimezone(TIMEZONE).date() + timedelta(days=1)
        publish_at = min(at_evening(day), at_evening(event.registration_deadline))
        if publish_at <= now:
            publish_at = now + timedelta(hours=1)
        slot = Slot(Phase.REMINDER, publish_at, (channel,), event.audience, reason)
        existing = self._store.posts(plan_id)
        post_id = f"{plan_id}-X{len(existing) + 1:02d}"
        link = self.link(event, channel, post_id)
        texts = self._ask_texts(event, slot)
        content = llm_content(
            texts.get(channel.value), event, slot, channel, link
        ) or template_content(event, slot, channel, link)
        post = self._post(plan_id, post_id, slot, channel, content, link, "")
        self._store.add_posts([post])
        self._propose(post)
        return self._store.get(post_id)

    def link(self, event: EventDetails, channel: Channel, post_id: str) -> str:
        return registration_link(
            self._form_url,
            source=channel.value,
            campaign=campaign_slug(event.name),
            content=post_id,
            medium=MEDIUM[channel],
            prefill_field=self._prefill,
        )

    # --- views --------------------------------------------------------------

    def display_status(self, post: Post) -> str:
        """The post status, or REJECTED when its proposal was rejected."""
        if post.status is PostStatus.PROPOSED and post.proposal_id:
            try:
                if self._proposals.get(post.proposal_id).status is ProposalStatus.REJECTED:
                    return "REJECTED"
            except ProposalNotFoundError:
                return post.status.value
        return post.status.value

    def poster_path(self, post: Post) -> Path | None:
        if not post.poster or self._poster_dir is None:
            return None
        path = self._poster_dir / post.poster
        return path if path.exists() else None

    # --- helpers ------------------------------------------------------------

    def _post(
        self,
        plan_id: str,
        post_id: str,
        slot: Slot,
        channel: Channel,
        content: PostContent,
        link: str,
        poster: str,
    ) -> Post:
        return Post(
            post_id=post_id,
            plan_id=plan_id,
            phase=slot.phase,
            channel=channel,
            publish_at=slot.publish_at,
            audience=slot.audience,
            theme=slot.theme,
            title=content.title,
            subject=content.subject,
            text=content.text,
            link=link,
            poster=poster,
        )

    def _propose(self, post: Post) -> None:
        # The row exists before proposing: with AUTO_APPROVE the executor runs now.
        when = post.publish_at.astimezone(TIMEZONE).strftime("%d %b %H:%M")
        proposal = self._proposals.propose(
            PUBLISH_KIND,
            f"Publish {post.phase.value.replace('_', ' ')} on {post.channel.value} ({when} IST)",
            {"post_id": post.post_id},
            summary=post.text[:500],
        )
        current = self._store.get(post.post_id)
        self._store.update(replace(current, proposal_id=proposal.id))

    def _timeline(self, event: EventDetails, now: datetime) -> tuple[list[Slot], str]:
        prompt = (
            "Plan the promotion timeline for this hackathon.\n"
            f"Event: {_event_json(event)}\n"
            f"Today: {now.astimezone(TIMEZONE).date().isoformat()}. "
            f"Registrations close {event.registration_deadline.isoformat()}.\n"
            'Reply as {"posts": [{"phase": "teaser|launch|reminder|last_call", '
            '"date": "YYYY-MM-DD", "time": "HH:MM", "channels": '
            '["instagram","linkedin","telegram","whatsapp","email"], '
            '"audience": "...", "theme": "..."}]}. Exactly one launch, at least one '
            "last_call, teasers only before the launch, all dates after today and "
            "not after the deadline."
        )
        slots = parse_timeline(self._ask(prompt, 1200), event, now)
        if slots is None:
            return template_timeline(event, now), "template"
        return slots, "llm"

    def _ask_texts(self, event: EventDetails, slot: Slot) -> dict[str, dict[str, object]]:
        channels = ", ".join(c.value for c in slot.channels)
        prompt = (
            f"Write the {slot.phase.value.replace('_', ' ')} post for: {_event_json(event)}\n"
            f"Theme: {slot.theme}. Audience: {slot.audience}.\n"
            f"Channels: {channels}. Do not include any link or URL (we add it).\n"
            'Reply as {"<channel>": {"text": "..."}} with one key per channel; the '
            'email entry also needs "subject". Instagram: catchy, emojis ok. LinkedIn: '
            "professional. Telegram/WhatsApp: short broadcast. Email: friendly, plain."
        )
        data = self._ask(prompt, 1500) or {}
        return {k: v for k, v in data.items() if isinstance(v, dict)}

    def _ask(self, prompt: str, max_tokens: int) -> dict[str, object] | None:
        try:
            reply = self._llm.complete(prompt, system=SYSTEM_PROMPT, max_tokens=max_tokens)
        except LLMError as exc:
            logger.warning("LLM unavailable; using templates", extra={"error": str(exc)})
            return None
        return extract_json_object(reply)

    def _render_poster(self, event: EventDetails, slot: Slot, name: str) -> str:
        if self._poster is None or self._poster_dir is None:
            return ""
        if not any(c in POSTER_CHANNELS for c in slot.channels):
            return ""
        filename = f"{name}.png"
        stub = Post(
            post_id=name,
            plan_id="",
            phase=slot.phase,
            channel=slot.channels[0],
            publish_at=slot.publish_at,
            audience=slot.audience,
            theme=slot.theme,
            title="",
            subject="",
            text="",
            link="",
        )
        try:
            self._poster.render(event, stub, self._poster_dir / filename)
        except OSError as exc:
            logger.warning("Poster not rendered", extra={"error": type(exc).__name__})
            return ""
        return filename


def _event_json(event: EventDetails) -> str:
    return json.dumps(
        {
            "name": event.name,
            "tagline": event.tagline,
            "dates": f"{event.start_date.isoformat()} to {event.end_date.isoformat()}",
            "venue": f"{event.venue}, {event.city}",
            "registration_deadline": event.registration_deadline.isoformat(),
            "audience": event.audience,
            "tracks": list(event.tracks),
            "prizes": event.prizes,
        },
        ensure_ascii=False,
    )
