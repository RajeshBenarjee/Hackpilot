"""Live updates for the web portal: core events -> Server-Sent Events.

Event handlers run on whatever thread published (scheduler threads, request
threads), so each subscriber owns an ``asyncio.Queue`` on its event loop and is fed
with ``call_soon_threadsafe``. Messages carry ids and statuses only, never contact
details; clients re-fetch what they show.
"""

import asyncio
import json
import threading
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from hackpilot.core.auth import Principal, Role
from hackpilot.core.auth.web import session_principal
from hackpilot.core.events import (
    EventBus,
    LeadersSynced,
    LeaderStatusChanged,
    ProposalCreated,
    ProposalDecided,
)

HEARTBEAT_SECONDS = 15.0
QUEUE_LIMIT = 500  # a stalled client drops messages instead of growing memory


@dataclass(frozen=True, slots=True)
class LiveMessage:
    topic: str  # "arrival" | "proposal" | "roster"
    data: dict[str, Any]
    station: str = ""  # arrival messages: the leader's station (coordinator filter)

    def sse(self) -> str:
        return f"event: {self.topic}\ndata: {json.dumps(self.data)}\n\n"


@dataclass(eq=False)
class _Subscriber:
    loop: asyncio.AbstractEventLoop
    queue: "asyncio.Queue[LiveMessage]"
    accepts: Callable[[LiveMessage], bool]


def _offer(sub: _Subscriber, message: LiveMessage) -> None:
    if not sub.queue.full():
        sub.queue.put_nowait(message)


class LiveFeed:
    def __init__(self, station_of: Callable[[str], str] = lambda _row: "") -> None:
        self._station_of = station_of  # leader row id -> station
        self._subscribers: list[_Subscriber] = []
        self._lock = threading.Lock()

    def attach(self, bus: EventBus) -> None:
        bus.subscribe(LeaderStatusChanged, self._on_leader)
        bus.subscribe(LeadersSynced, self._on_roster)
        bus.subscribe(ProposalCreated, self._on_created)
        bus.subscribe(ProposalDecided, self._on_decided)

    def subscribe(self, accepts: Callable[[LiveMessage], bool]) -> _Subscriber:
        sub = _Subscriber(asyncio.get_running_loop(), asyncio.Queue(QUEUE_LIMIT), accepts)
        with self._lock:
            self._subscribers.append(sub)
        return sub

    def unsubscribe(self, sub: _Subscriber) -> None:
        with self._lock:
            if sub in self._subscribers:
                self._subscribers.remove(sub)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def publish(self, message: LiveMessage) -> None:
        with self._lock:
            targets = [s for s in self._subscribers if s.accepts(message)]
        for sub in targets:
            try:
                sub.loop.call_soon_threadsafe(_offer, sub, message)
            except RuntimeError:  # its loop is closed: the client is gone
                self.unsubscribe(sub)

    def _on_leader(self, event: LeaderStatusChanged) -> None:
        self.publish(
            LiveMessage(
                "arrival",
                {
                    "row_id": event.row_id,
                    "old_status": event.old_status,
                    "new_status": event.new_status,
                    "delay_minutes": event.delay_minutes,
                },
                self._station_of(event.row_id),
            )
        )

    def _on_roster(self, event: LeadersSynced) -> None:
        """New or changed team leaders: open boards re-fetch (counts only)."""
        if event.inserted or event.updated:
            self.publish(
                LiveMessage("roster", {"inserted": event.inserted, "updated": event.updated})
            )

    def _on_created(self, event: ProposalCreated) -> None:
        self.publish(
            LiveMessage(
                "proposal",
                {"proposal_id": event.proposal_id, "kind": event.kind, "status": "PENDING"},
            )
        )

    def _on_decided(self, event: ProposalDecided) -> None:
        self.publish(
            LiveMessage(
                "proposal",
                {"proposal_id": event.proposal_id, "kind": event.kind, "status": event.status},
            )
        )


def accepts_for(principal: Principal) -> Callable[[LiveMessage], bool]:
    """Admins get everything; coordinators get arrival news of their station and
    roster changes (counts only, so they can re-fetch their filtered board)."""
    if principal.role is Role.ADMIN:
        return lambda _m: True
    return lambda m: (
        m.topic == "roster" or (m.topic == "arrival" and m.station == principal.station)
    )


async def stream(
    feed: LiveFeed,
    principal: Principal,
    is_disconnected: Callable[[], Any],
    *,
    heartbeat: float = HEARTBEAT_SECONDS,
    limit: int | None = None,
) -> AsyncIterator[str]:
    """SSE text: a hello, then messages and heartbeats until the client leaves (or,
    in tests, after ``limit`` messages)."""
    sub = feed.subscribe(accepts_for(principal))
    sent = 0
    try:
        yield f"event: hello\ndata: {json.dumps({'role': principal.role.value})}\n\n"
        while limit is None or sent < limit:
            if await is_disconnected():
                break
            try:
                message = await asyncio.wait_for(sub.queue.get(), heartbeat)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            sent += 1
            yield message.sse()
    finally:
        feed.unsubscribe(sub)


router = APIRouter(tags=["live"])


def _viewer(request: Request) -> Principal:
    principal = session_principal(request)
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    if principal.role not in (Role.ADMIN, Role.COORDINATOR):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed for your role")
    return principal


@router.get(
    "/events/stream",
    summary="Server-Sent Events: arrival status changes and proposals (signed-in users)",
    response_class=StreamingResponse,
)
def events_stream(
    request: Request,
    principal: Annotated[Principal, Depends(_viewer)],
    limit: Annotated[int | None, Query(ge=1, le=1000, include_in_schema=False)] = None,
) -> StreamingResponse:
    feed: LiveFeed = request.app.state.live
    return StreamingResponse(
        stream(feed, principal, request.is_disconnected, limit=limit),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
