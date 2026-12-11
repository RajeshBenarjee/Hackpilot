"""In-process domain events: a publisher/subscriber port and a sync implementation.

Features publish events through :class:`EventPublisher` and other features
subscribe through :class:`EventBus`. Shared event types live here, carrying
only plain values, so a subscriber never imports the publishing feature.

Delivery is synchronous, on the publisher's thread, in subscription order.
A failing subscriber is logged and skipped: publishing never raises because of
a subscriber, so adding one cannot change the publisher's behavior.
"""

import logging
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, TypeVar

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, kw_only=True)
class DomainEvent:
    """Base class for every event. Subclasses are frozen dataclasses."""

    occurred_at: datetime = field(default_factory=_utc_now)


E = TypeVar("E", bound=DomainEvent)
Handler = Callable[[E], object]


class EventPublisher(ABC):
    @abstractmethod
    def publish(self, event: DomainEvent) -> None:
        """Deliver ``event`` to its subscribers. Never raises for a subscriber's error."""


class EventBus(EventPublisher):
    @abstractmethod
    def subscribe(self, event_type: type[E], handler: Handler[E]) -> None:
        """Call ``handler`` for every published ``event_type`` (subclasses included)."""


class InMemoryEventBus(EventBus):
    """Synchronous, thread-safe, in-process bus."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscriptions: list[tuple[type[DomainEvent], Handler[Any]]] = []

    def subscribe(self, event_type: type[E], handler: Handler[E]) -> None:
        with self._lock:
            self._subscriptions.append((event_type, handler))

    def publish(self, event: DomainEvent) -> None:
        with self._lock:
            handlers = [h for t, h in self._subscriptions if isinstance(event, t)]
        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception(
                    "Event subscriber failed",
                    extra={"event": type(event).__name__, "handler": repr(handler)},
                )


# --- Shared event types -----------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class LeaderStatusChanged(DomainEvent):
    """Arrival changed a team leader's status, ETA or delay.

    Statuses are the arrival ``TravelStatus`` values as text (e.g. "CALLING",
    "DELAYED"); ``eta`` is the free-text ETA stored in the Sheet.
    """

    row_id: str
    old_status: str
    new_status: str
    eta: str | None
    delay_minutes: int | None


@dataclass(frozen=True, kw_only=True)
class RegistrationsUpdated(DomainEvent):
    """Registration re-cleaned its data (counts only; no personal data)."""

    new_raw_rows: int
    participants: int
    teams: int
    rejected: int


@dataclass(frozen=True, kw_only=True)
class LeadersSynced(DomainEvent):
    """Registration wrote team leaders into the shared ``Leaders`` tab (counts only)."""

    inserted: int
    updated: int


@dataclass(frozen=True, kw_only=True)
class ProposalCreated(DomainEvent):
    """A proposal now waits for approval (or was auto-approved right after)."""

    proposal_id: str
    kind: str
    title: str


@dataclass(frozen=True, kw_only=True)
class ProposalDecided(DomainEvent):
    """A proposal was executed, failed or rejected."""

    proposal_id: str
    kind: str
    status: str
