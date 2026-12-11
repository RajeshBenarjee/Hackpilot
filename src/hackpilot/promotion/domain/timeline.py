"""The promotion timeline: a safe template, and validation of an LLM-proposed one. Pure."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from hackpilot.promotion.domain.entities import TIMEZONE, Channel, EventDetails, Phase, Slot

PUBLISH_TIME = time(18, 0)  # evening, when students scroll
ALL_CHANNELS = tuple(Channel)
SOCIAL = (Channel.INSTAGRAM, Channel.LINKEDIN)
MESSAGING = (Channel.INSTAGRAM, Channel.TELEGRAM, Channel.WHATSAPP)


def at_evening(day: date) -> datetime:
    return datetime.combine(day, PUBLISH_TIME, tzinfo=TIMEZONE)


def template_timeline(event: EventDetails, now: datetime) -> list[Slot]:
    """Teaser -> launch -> weekly reminders -> last call, all before the deadline.

    Always valid: slots in the past are dropped, except the launch, which then
    goes out one hour from ``now``. Short windows simply get fewer posts.
    """
    today = now.astimezone(TIMEZONE).date()
    deadline = event.registration_deadline
    last_call_day = max(deadline - timedelta(days=1), today)
    teaser_day = max(deadline - timedelta(days=28), today + timedelta(days=1))
    launch_day = teaser_day + timedelta(days=3)
    audience = event.audience
    slots: list[Slot] = []
    if launch_day < last_call_day:
        slots.append(Slot(Phase.TEASER, at_evening(teaser_day), SOCIAL, audience, "Save the date"))
    else:
        launch_day = today
    launch_at = at_evening(launch_day)
    if launch_at <= now:
        launch_at = now + timedelta(hours=1)
    slots.append(Slot(Phase.LAUNCH, launch_at, ALL_CHANNELS, audience, "Registrations open"))
    day = launch_day + timedelta(days=7)
    reminders = 0
    while day < last_call_day - timedelta(days=2):
        extra = Channel.LINKEDIN if reminders % 2 == 0 else Channel.EMAIL
        slots.append(
            Slot(Phase.REMINDER, at_evening(day), (*MESSAGING, extra), audience, "Why join")
        )
        day += timedelta(days=7)
        reminders += 1
    last_call_at = at_evening(last_call_day)
    if last_call_at > launch_at:
        slots.append(
            Slot(Phase.LAST_CALL, last_call_at, ALL_CHANNELS, audience, "Last day to register")
        )
    return slots


def parse_timeline(
    data: Mapping[str, Any] | None, event: EventDetails, now: datetime
) -> list[Slot] | None:
    """An LLM timeline (``{"posts": [{phase, date, time?, channels, audience?, theme?}]}``)
    if every entry is usable, else ``None`` (the caller falls back to the template).

    Rules: known phases and channels only; every post after ``now`` and no later
    than the deadline; exactly one launch, at least one last call, launch first.
    """
    if data is None or not isinstance(data.get("posts"), list) or not data["posts"]:
        return None
    end = at_evening(event.registration_deadline)
    slots: list[Slot] = []
    for item in data["posts"]:
        slot = _slot(item, event)
        if slot is None or not now < slot.publish_at <= end:
            return None
        slots.append(slot)
    slots.sort(key=lambda s: s.publish_at)
    phases = [s.phase for s in slots]
    launches = [i for i, p in enumerate(phases) if p is Phase.LAUNCH]
    if len(launches) != 1 or Phase.LAST_CALL not in phases:
        return None
    if any(p is not Phase.TEASER for p in phases[: launches[0]]):
        return None
    return slots


def _slot(item: object, event: EventDetails) -> Slot | None:
    if not isinstance(item, Mapping):
        return None
    try:
        phase = Phase(str(item.get("phase", "")).strip().lower())
        day = date.fromisoformat(str(item.get("date", "")).strip())
        clock = time.fromisoformat(str(item.get("time") or "18:00").strip())
        raw_channels = item.get("channels")
        if not isinstance(raw_channels, Sequence) or isinstance(raw_channels, str):
            return None
        channels = tuple(dict.fromkeys(Channel(str(c).strip().lower()) for c in raw_channels))
    except ValueError:
        return None
    if not channels:
        return None
    return Slot(
        phase=phase,
        publish_at=datetime.combine(day, clock, tzinfo=TIMEZONE),
        channels=channels,
        audience=str(item.get("audience") or event.audience)[:200],
        theme=str(item.get("theme") or phase.value.replace("_", " ").title())[:200],
    )
