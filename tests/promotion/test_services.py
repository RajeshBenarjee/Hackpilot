import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from itertools import count
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from hackpilot.core.llm import FakeLLM, LLMPort
from hackpilot.core.ports import LLMError
from hackpilot.core.proposals import ProposalService, ProposalStatus
from hackpilot.core.proposals.memory import InMemoryAuditLog, InMemoryProposalRepository
from hackpilot.core.sheets.worksheet import InMemoryWorksheet
from hackpilot.promotion.adapters.poster import PillowPoster
from hackpilot.promotion.adapters.sheet_store import SheetPostStore
from hackpilot.promotion.domain import Channel, Phase, Post, PostStatus
from hackpilot.promotion.ports import PosterRenderer, PublisherPort, PublishError, SignupSource
from hackpilot.promotion.services import (
    ADJUST_KIND,
    PUBLISH_KIND,
    PlanningService,
    PostStateError,
    PublishingService,
    StrategyService,
)
from hackpilot.promotion.services.publishing import MISSED_AFTER
from tests.fakes import ManualScheduler
from tests.promotion.helpers import EVENT, NOW, at

FORM = "https://docs.google.com/forms/d/e/abc/viewform"


class Signups(SignupSource):
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def signups_by_source(self) -> Mapping[str, int]:
        return self.counts


class FlakyPublisher(PublisherPort):
    def __init__(self) -> None:
        self.fail = False
        self.sent: list[str] = []

    def publish(self, post: Post, poster: Path | None = None) -> str:
        if self.fail:
            raise PublishError("channel down")
        self.sent.append(post.post_id)
        return f"ok:{post.post_id}"


class DownLLM(LLMPort):
    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int = 512) -> str:
        raise LLMError("NIM returned 503")


class Rig:
    def __init__(
        self,
        llm: LLMPort | None = None,
        *,
        auto_approve: bool = False,
        prefill: str = "",
        poster_dir: Path | None = None,
        poster: PosterRenderer | None = None,
    ) -> None:
        self.now = NOW
        ids = count(1)
        self.store = SheetPostStore(InMemoryWorksheet(), InMemoryWorksheet())
        self.proposals = ProposalService(
            InMemoryProposalRepository(),
            InMemoryAuditLog(),
            auto_approve=auto_approve,
            new_id=lambda: f"PR{next(ids)}",
        )
        self.llm = llm or FakeLLM()
        self.scheduler = ManualScheduler()
        self.publisher = FlakyPublisher()
        self.signups = Signups()
        self.planning = PlanningService(
            self.store,
            self.llm,
            self.proposals,
            form_url=FORM,
            prefill_field=prefill,
            poster=poster,
            poster_dir=poster_dir,
            clock=lambda: self.now,
            new_id=lambda: "PL-T",
        )
        self.publishing = PublishingService(
            self.store,
            self.publisher,
            self.scheduler,
            poster_path=self.planning.poster_path,
            clock=lambda: self.now,
        )
        self.strategy = StrategyService(
            self.store, self.signups, self.llm, self.proposals, self.planning, self.publishing
        )
        self.proposals.register(PUBLISH_KIND, self.publishing.execute)
        self.proposals.register(ADJUST_KIND, self.strategy.execute)

    def approve_all(self) -> None:
        for p in self.proposals.find(ProposalStatus.PENDING):
            self.proposals.approve(p.id, "asha")


def test_fake_llm_plan_uses_templates_and_proposes_every_post() -> None:
    rig = Rig()
    result = rig.planning.create_plan(EVENT)
    assert (result.plan_id, result.timeline_source, result.llm_posts) == ("PL-T", "template", 0)
    posts = result.posts
    assert len(posts) == 2 + 5 + 3 * 4 + 5  # teaser, launch, 3 reminders, last call
    assert [p.post_id for p in posts][:2] == ["PL-T-01", "PL-T-02"]
    assert all(p.status is PostStatus.PROPOSED and p.proposal_id for p in posts)
    pending = rig.proposals.find(ProposalStatus.PENDING)
    assert len(pending) == len(posts) and {p.kind for p in pending} == {PUBLISH_KIND}
    assert pending[0].payload == {"post_id": "PL-T-01"}
    assert pending[0].title == "Publish teaser on instagram (17 Nov 18:00 IST)"
    query = parse_qs(urlsplit(posts[0].link).query)
    assert query == {
        "utm_source": ["instagram"],
        "utm_medium": ["social"],
        "utm_campaign": ["hackpilot-hyderabad-2026"],
        "utm_content": ["PL-T-01"],
    }
    assert all(p.link in p.text for p in posts)


def test_prefill_link_carries_the_utm_tags_into_the_form() -> None:
    rig = Rig(prefill="entry.42")
    post = rig.planning.create_plan(EVENT).posts[2]
    query = parse_qs(urlsplit(post.link).query)
    assert query["usp"] == ["pp_url"]
    inner = parse_qs(query["entry.42"][0])
    assert inner["utm_source"] == [post.channel.value] and inner["utm_content"] == [post.post_id]


def canned_llm() -> FakeLLM:
    timeline = {
        "posts": [
            {"phase": "launch", "date": "2026-11-05", "channels": ["instagram", "email"]},
            {"phase": "last_call", "date": "2026-12-14", "channels": ["telegram"]},
        ]
    }
    texts = {
        "instagram": {"text": "Build. Ship. Win. 🚀"},
        "email": {"text": "Join us", "subject": "Registrations open"},
        "telegram": {"text": "Visit https://spam.example now"},  # refused: has a URL
    }
    return FakeLLM(
        {
            "Plan the promotion timeline": "Here you go:\n```json\n" + json.dumps(timeline) + "```",
            "Write the": json.dumps(texts),
        }
    )


def test_llm_plan_is_used_when_valid_and_checked_per_post() -> None:
    rig = Rig(canned_llm())
    result = rig.planning.create_plan(EVENT)
    assert (result.timeline_source, result.llm_posts) == ("llm", 2)
    insta, email, telegram = result.posts
    assert insta.text.startswith("Build. Ship. Win. 🚀") and email.subject == "Registrations open"
    assert telegram.text.startswith("Last call")  # template, the LLM text had a link
    assert all("@" not in prompt for prompt in rig.llm.prompts)  # type: ignore[attr-defined]


def test_llm_outage_falls_back_to_templates() -> None:
    result = Rig(DownLLM()).planning.create_plan(EVENT)
    assert (result.timeline_source, result.llm_posts) == ("template", 0)


def test_posters_for_visual_channels(tmp_path: Path) -> None:
    rig = Rig(poster=PillowPoster(), poster_dir=tmp_path)
    posts = rig.planning.create_plan(EVENT).posts
    by_channel = {p.channel: p for p in posts if p.phase is Phase.LAUNCH}
    assert by_channel[Channel.INSTAGRAM].poster == "PL-T-S02.png"
    assert by_channel[Channel.TELEGRAM].poster == ""
    path = rig.planning.poster_path(by_channel[Channel.INSTAGRAM])
    assert path is not None and path.exists()
    assert rig.planning.poster_path(by_channel[Channel.TELEGRAM]) is None
    assert Rig().planning.poster_path(by_channel[Channel.INSTAGRAM]) is None  # no dir


def test_poster_failure_is_not_fatal(tmp_path: Path) -> None:
    class Broken(PosterRenderer):
        def render(self, event: object, post: object, path: Path) -> None:
            raise OSError("disk full")

    posts = Rig(poster=Broken(), poster_dir=tmp_path).planning.create_plan(EVENT).posts
    assert all(p.poster == "" for p in posts)


def test_approval_schedules_and_publishes_exactly_once() -> None:
    rig = Rig()
    posts = rig.planning.create_plan(EVENT).posts
    first = posts[0]
    proposal = rig.proposals.approve(first.proposal_id, "asha")
    assert proposal.result == "scheduled for 2026-11-17 18:00 IST"
    assert rig.store.get(first.post_id).status is PostStatus.SCHEDULED
    assert rig.scheduler.delays() == [(at(17) - NOW).total_seconds()]
    assert rig.publishing.execute({"post_id": first.post_id}) == (
        f"post {first.post_id} is already SCHEDULED"
    )
    published = rig.publishing.publish_now(first.post_id)
    assert published.status is PostStatus.PUBLISHED and published.receipt == "ok:PL-T-01"
    rig.scheduler.advance(60 * 86400)  # the original timer fires later: nothing happens
    assert rig.publisher.sent == ["PL-T-01"]
    with pytest.raises(PostStateError, match="PUBLISHED"):
        rig.publishing.publish_now(first.post_id)
    with pytest.raises(PostStateError, match="PROPOSED"):
        rig.publishing.publish_now(posts[1].post_id)


def test_scheduled_post_failure_is_recorded() -> None:
    rig = Rig(auto_approve=True)
    rig.planning.create_plan(EVENT)
    assert all(p.status is PostStatus.SCHEDULED for p in rig.store.posts())
    rig.publisher.fail = True
    rig.scheduler.advance((at(17) - NOW).total_seconds())
    teaser = rig.store.get("PL-T-01")
    assert (teaser.status, teaser.error) == (PostStatus.FAILED, "channel down")


def test_rejected_proposal_shows_as_rejected() -> None:
    rig = Rig()
    post = rig.planning.create_plan(EVENT).posts[0]
    rig.proposals.reject(post.proposal_id, "asha", "not now")
    assert rig.planning.display_status(rig.store.get(post.post_id)) == "REJECTED"
    assert rig.planning.display_status(replace(post, proposal_id="PR-missing")) == "PROPOSED"
    assert rig.planning.display_status(replace(post, status=PostStatus.FAILED)) == "FAILED"


def test_resume_after_restart() -> None:
    rig = Rig(auto_approve=True)
    rig.planning.create_plan(EVENT)
    restarted = Rig()  # a new process: empty scheduler, same sheet
    restarted.store = rig.store
    publishing = PublishingService(
        rig.store, restarted.publisher, restarted.scheduler, clock=lambda: at(17, hour=23)
    )
    # teaser (17 Nov 18:00) is 5 h late: still sent; the rest are re-scheduled
    assert publishing.resume() == len(rig.store.posts())
    late = PublishingService(
        rig.store, restarted.publisher, ManualScheduler(), clock=lambda: at(17) + MISSED_AFTER * 2
    )
    assert late.resume() == len(rig.store.posts()) - 2  # both teaser posts missed
    for post_id in ("PL-T-01", "PL-T-02"):
        missed = rig.store.get(post_id)
        assert missed.status is PostStatus.FAILED and missed.error.startswith("missed")


def test_strategy_review_with_rules_then_execution() -> None:
    rig = Rig(auto_approve=True)
    assert rig.strategy.review().source == "none"  # no plan yet
    rig.planning.create_plan(EVENT)
    for post_id in ("PL-T-01", "PL-T-02", "PL-T-03", "PL-T-04"):
        rig.publishing.publish_now(post_id)  # instagram x2, linkedin x2 (teaser, launch)
    rig.signups.counts = {"instagram": 12, "direct": 4}
    rows = {r.channel: r for r in rig.strategy.performance()}
    assert (rows["instagram"].posts, rows["instagram"].signups_per_post) == (2, 6.0)
    result = rig.strategy.review()
    assert result.source == "rules"
    actions = [(a.action.value, a.channel.value) for a in result.adjustments]
    assert actions == [("add_post", "instagram"), ("pause_channel", "linkedin")]
    # AUTO_APPROVE: both adjustments ran, the extra post was proposed and scheduled
    extra = [p for p in rig.store.posts() if "-X" in p.post_id]
    assert len(extra) == 1 and extra[0].status is PostStatus.SCHEDULED
    assert extra[0].publish_at == at(2)  # tomorrow 18:00 IST
    linkedin = [p for p in rig.store.posts() if p.channel is Channel.LINKEDIN]
    assert {p.status for p in linkedin} == {PostStatus.PUBLISHED, PostStatus.CANCELLED}


def test_strategy_review_with_llm_and_outage() -> None:
    reply = '{"adjustments": [{"action": "pause_channel", "channel": "email", "reason": "x"}]}'
    rig = Rig(FakeLLM({"Sign-ups per channel": reply}))
    rig.planning.create_plan(EVENT)
    result = rig.strategy.review()
    assert result.source == "llm" and len(result.proposal_ids) == 1
    proposal = rig.proposals.get(result.proposal_ids[0])
    assert proposal.kind == ADJUST_KIND and proposal.payload["channel"] == "email"
    down = Rig(DownLLM())
    down.planning.create_plan(EVENT)
    assert down.strategy.review().source == "rules"


def test_add_post_edge_cases() -> None:
    rig = Rig()
    assert (
        rig.strategy.execute({"action": "add_post", "channel": "email"}) == "no promotion plan yet"
    )
    rig.planning.create_plan(EVENT)
    rig.now = at(15, 12, hour=19)  # after the deadline evening
    post = rig.planning.add_extra_post("PL-T", Channel.EMAIL, "push")
    assert post.publish_at == rig.now + timedelta(hours=1)
    assert post.status is PostStatus.PROPOSED and post.proposal_id


def test_daily_review_reschedules_itself_until_stopped() -> None:
    rig = Rig()
    calls: list[int] = []
    rig.strategy.review = lambda: calls.append(1)  # type: ignore[method-assign,assignment,return-value]
    rig.strategy.start_daily(rig.scheduler, interval_seconds=100)
    rig.scheduler.advance(250)
    assert len(calls) == 2
    rig.strategy.stop()
    rig.scheduler.advance(1000)
    assert len(calls) == 2


def test_daily_review_survives_a_failure() -> None:
    rig = Rig()

    def boom() -> None:
        raise RuntimeError("sheet down")

    rig.strategy.review = boom  # type: ignore[method-assign,assignment]
    rig.strategy.start_daily(rig.scheduler, interval_seconds=10)
    rig.scheduler.advance(25)
    assert len(rig.scheduler.jobs) == 1  # still rescheduled
    rig.strategy.stop()
    rig.scheduler.advance(10)
    assert rig.scheduler.jobs == []
