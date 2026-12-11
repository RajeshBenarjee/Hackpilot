"""Use case: an approved post is scheduled, then published exactly once."""

import logging
import threading
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from hackpilot.core.ports import Scheduler
from hackpilot.promotion.domain import TIMEZONE, Channel, Post, PostStatus
from hackpilot.promotion.ports import PostStore, PublisherPort, PublishError

logger = logging.getLogger(__name__)

MISSED_AFTER = timedelta(hours=6)  # a post this late after a restart is not sent


def _utc_now() -> datetime:
    return datetime.now(UTC)


class PostStateError(Exception):
    """The post is not in a state that allows this action."""


class PublishingService:
    def __init__(
        self,
        store: PostStore,
        publisher: PublisherPort,
        scheduler: Scheduler,
        *,
        poster_path: Callable[[Post], Path | None] = lambda _post: None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._store = store
        self._publisher = publisher
        self._scheduler = scheduler
        self._poster_path = poster_path
        self._clock = clock
        self._lock = threading.RLock()

    def execute(self, payload: Mapping[str, Any]) -> str:
        """Proposal executor (``promotion.publish_post``): schedule the approved post."""
        with self._lock:
            post = self._store.get(str(payload.get("post_id", "")))
            if post.status is not PostStatus.PROPOSED:
                return f"post {post.post_id} is already {post.status.value}"
            scheduled = replace(post, status=PostStatus.SCHEDULED)
            self._store.update(scheduled)
        self._schedule(scheduled)
        when = post.publish_at.astimezone(TIMEZONE).strftime("%Y-%m-%d %H:%M")
        return f"scheduled for {when} IST"

    def publish(self, post_id: str) -> Post:
        """Publish now if still SCHEDULED (a later timer for it then does nothing)."""
        with self._lock:
            post = self._store.get(post_id)
            if post.status is not PostStatus.SCHEDULED:
                return post
            try:
                receipt = self._publisher.publish(post, self._poster_path(post))
            except PublishError as exc:
                done = replace(post, status=PostStatus.FAILED, error=str(exc))
                logger.error("Post failed", extra={"post_id": post_id, "error": str(exc)})
            else:
                done = replace(post, status=PostStatus.PUBLISHED, receipt=receipt, error="")
                logger.info("Post published", extra={"post_id": post_id, "receipt": receipt})
            self._store.update(done)
            return done

    def publish_now(self, post_id: str) -> Post:
        """Organizer shortcut for an approved post (demo, or "post it now")."""
        post = self._store.get(post_id)
        if post.status is not PostStatus.SCHEDULED:
            raise PostStateError(
                f"Post {post_id} is {post.status.value}; only approved (SCHEDULED) posts "
                "can be published"
            )
        return self.publish(post_id)

    def resume(self) -> int:
        """After a restart: re-schedule approved posts; mark long-missed ones FAILED."""
        now = self._clock()
        count = 0
        for post in self._store.posts():
            if post.status is not PostStatus.SCHEDULED:
                continue
            if post.publish_at < now - MISSED_AFTER:
                self._store.update(
                    replace(
                        post,
                        status=PostStatus.FAILED,
                        error="missed: the server was not running at publish time",
                    )
                )
                continue
            self._schedule(post)
            count += 1
        return count

    def cancel_channel(self, channel: Channel) -> int:
        """Cancel ``channel``'s posts that are not published yet."""
        cancelled = 0
        with self._lock:
            for post in self._store.posts():
                if post.channel is channel and post.status in (
                    PostStatus.PROPOSED,
                    PostStatus.SCHEDULED,
                ):
                    self._store.update(replace(post, status=PostStatus.CANCELLED))
                    cancelled += 1
        return cancelled

    def _schedule(self, post: Post) -> None:
        delay = max((post.publish_at - self._clock()).total_seconds(), 0.0)
        self._scheduler.schedule_retry(post.post_id, delay, self.publish)
