"""Turn a leader row update into the shared ``LeaderStatusChanged`` event."""

from hackpilot.arrival.domain import TeamLeader
from hackpilot.core.events import EventPublisher, LeaderStatusChanged


def status_change_event(before: TeamLeader, after: TeamLeader) -> LeaderStatusChanged | None:
    """The event for this update, or ``None`` if status, ETA and delay are unchanged."""
    if (before.status, before.eta, before.delay_minutes) == (
        after.status,
        after.eta,
        after.delay_minutes,
    ):
        return None
    return LeaderStatusChanged(
        row_id=after.row_id,
        old_status=before.status.value,
        new_status=after.status.value,
        eta=after.eta,
        delay_minutes=after.delay_minutes,
    )


def publish_status_change(events: EventPublisher, before: TeamLeader, after: TeamLeader) -> None:
    event = status_change_event(before, after)
    if event is not None:
        events.publish(event)
