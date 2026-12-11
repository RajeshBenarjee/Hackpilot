"""Promotion ports. Adapters live in ``hackpilot.promotion.adapters``."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

from hackpilot.core.ports import PortError
from hackpilot.promotion.domain import EventDetails, Post


class PublishError(PortError):
    """A post could not be published (message is safe to show and store)."""


class PostNotFoundError(PortError):
    """No post or plan with this id."""


class PostStore(ABC):
    """Plans and their posts (the ``PromotionPlans`` / ``PromotionPosts`` tabs)."""

    @abstractmethod
    def add_plan(self, plan_id: str, event: EventDetails, created_at: datetime) -> None: ...

    @abstractmethod
    def plan_event(self, plan_id: str) -> EventDetails:
        """Raises ``PostNotFoundError``."""

    @abstractmethod
    def latest_plan_id(self) -> str | None: ...

    @abstractmethod
    def add_posts(self, posts: list[Post]) -> None: ...

    @abstractmethod
    def get(self, post_id: str) -> Post:
        """Raises ``PostNotFoundError``."""

    @abstractmethod
    def update(self, post: Post) -> None: ...

    @abstractmethod
    def posts(self, plan_id: str | None = None) -> list[Post]: ...


class PublisherPort(ABC):
    @abstractmethod
    def publish(self, post: Post, poster: Path | None = None) -> str:
        """Publish ``post``; return a short receipt. Raises ``PublishError``."""


class SignupSource(ABC):
    """Sign-up counts per source, read from the shared Participants tab."""

    @abstractmethod
    def signups_by_source(self) -> Mapping[str, int]: ...


class PosterRenderer(ABC):
    @abstractmethod
    def render(self, event: EventDetails, post: Post, path: Path) -> None:
        """Write a poster image for ``post`` to ``path``."""


__all__ = [
    "PostNotFoundError",
    "PostStore",
    "PosterRenderer",
    "PublishError",
    "PublisherPort",
    "SignupSource",
]
