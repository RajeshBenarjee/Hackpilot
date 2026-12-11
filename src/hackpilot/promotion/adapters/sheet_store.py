"""Plans and posts in Sheet tabs (in-memory spreadsheet in fake mode)."""

import json
import threading
from dataclasses import asdict
from datetime import date, datetime

from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.promotion.domain import Channel, EventDetails, Phase, Post, PostStatus
from hackpilot.promotion.ports import PostNotFoundError, PostStore

PLAN_COLUMNS = ("plan_id", "created_at", "event_json")
POST_COLUMNS = (
    "post_id",
    "plan_id",
    "phase",
    "channel",
    "publish_at",
    "status",
    "proposal_id",
    "audience",
    "theme",
    "title",
    "subject",
    "text",
    "link",
    "receipt",
    "error",
    "poster",
)


def event_to_json(event: EventDetails) -> str:
    data = asdict(event)
    for key in ("start_date", "end_date", "registration_deadline"):
        data[key] = data[key].isoformat()
    data["tracks"] = list(event.tracks)
    return json.dumps(data, ensure_ascii=False)


def event_from_json(text: str) -> EventDetails:
    data = json.loads(text)
    for key in ("start_date", "end_date", "registration_deadline"):
        data[key] = date.fromisoformat(data[key])
    data["tracks"] = tuple(data.get("tracks", ()))
    return EventDetails(**data)


def post_to_record(post: Post) -> dict[str, str]:
    return {
        "post_id": post.post_id,
        "plan_id": post.plan_id,
        "phase": post.phase.value,
        "channel": post.channel.value,
        "publish_at": post.publish_at.isoformat(),
        "status": post.status.value,
        "proposal_id": post.proposal_id,
        "audience": post.audience,
        "theme": post.theme,
        "title": post.title,
        "subject": post.subject,
        "text": post.text,
        "link": post.link,
        "receipt": post.receipt,
        "error": post.error,
        "poster": post.poster,
    }


def record_to_post(r: dict[str, str]) -> Post:
    return Post(
        post_id=r["post_id"],
        plan_id=r.get("plan_id", ""),
        phase=Phase(r["phase"]),
        channel=Channel(r["channel"]),
        publish_at=datetime.fromisoformat(r["publish_at"]),
        audience=r.get("audience", ""),
        theme=r.get("theme", ""),
        title=r.get("title", ""),
        subject=r.get("subject", ""),
        text=r.get("text", ""),
        link=r.get("link", ""),
        status=PostStatus(r.get("status") or PostStatus.PROPOSED.value),
        proposal_id=r.get("proposal_id", ""),
        receipt=r.get("receipt", ""),
        error=r.get("error", ""),
        poster=r.get("poster", ""),
    )


class SheetPostStore(PostStore):
    def __init__(self, plans: Worksheet, posts: Worksheet) -> None:
        self._plans = SheetTable(plans, PLAN_COLUMNS)
        self._posts = SheetTable(posts, POST_COLUMNS)
        self._lock = threading.Lock()

    def add_plan(self, plan_id: str, event: EventDetails, created_at: datetime) -> None:
        with self._lock:
            self._plans.append(
                [
                    {
                        "plan_id": plan_id,
                        "created_at": created_at.isoformat(),
                        "event_json": event_to_json(event),
                    }
                ]
            )

    def plan_event(self, plan_id: str) -> EventDetails:
        for record in self._plans.records():
            if record.get("plan_id") == plan_id:
                return event_from_json(record["event_json"])
        raise PostNotFoundError(f"No promotion plan {plan_id!r}")

    def latest_plan_id(self) -> str | None:
        records = self._plans.records()
        return records[-1]["plan_id"] if records else None

    def add_posts(self, posts: list[Post]) -> None:
        with self._lock:
            self._posts.append([post_to_record(p) for p in posts])

    def get(self, post_id: str) -> Post:
        for record in self._posts.records():
            if record.get("post_id") == post_id:
                return record_to_post(record)
        raise PostNotFoundError(f"No promotion post {post_id!r}")

    def update(self, post: Post) -> None:
        with self._lock:
            header = self._posts.ensure_header()
            for sheet_row, record in self._posts.rows():
                if record.get("post_id") == post.post_id:
                    new = post_to_record(post)
                    changed = {k: v for k, v in new.items() if record.get(k, "") != v}
                    if changed:
                        self._posts.update_cells(sheet_row, header, changed)
                    return
            raise PostNotFoundError(f"No promotion post {post.post_id!r}")

    def posts(self, plan_id: str | None = None) -> list[Post]:
        return [
            record_to_post(r)
            for r in self._posts.records()
            if r.get("post_id") and (plan_id is None or r.get("plan_id") == plan_id)
        ]
