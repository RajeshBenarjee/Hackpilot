"""Post text per channel: templates, and checks on LLM-written text. Pure.

The registration link is always appended by code (the LLM never writes links),
so every post carries its own UTM-tagged link.
"""

import re
from collections.abc import Mapping
from typing import Any

from hackpilot.promotion.domain.entities import Channel, EventDetails, Phase, PostContent, Slot

MAX_LENGTH = {  # body length allowed before the link is appended
    Channel.INSTAGRAM: 2000,
    Channel.LINKEDIN: 2800,
    Channel.TELEGRAM: 3800,
    Channel.WHATSAPP: 900,
    Channel.EMAIL: 4000,
}
_URL = re.compile(r"https?://|www\.", re.IGNORECASE)

_OPENERS = {
    Phase.TEASER: "Something big is coming to {city}...",
    Phase.LAUNCH: "Registrations are OPEN for {name}!",
    Phase.REMINDER: "{name} is filling up.",
    Phase.LAST_CALL: "Last call: registrations for {name} close {deadline}!",
}


def _dates(event: EventDetails) -> str:
    start, end = event.start_date, event.end_date
    if start == end:
        return start.strftime("%d %b %Y")
    return f"{start.strftime('%d %b')} - {end.strftime('%d %b %Y')}"


def hashtags(event: EventDetails) -> str:
    words = re.sub(r"[^A-Za-z0-9 ]", "", event.name).split()
    tag = "".join(w.capitalize() for w in words) or "Hackathon"
    return f"#{tag} #hackathon #{re.sub(r'[^A-Za-z0-9]', '', event.city) or 'India'}"


def title_for(event: EventDetails, slot: Slot, channel: Channel) -> str:
    label = slot.phase.value.replace("_", " ").title()
    return f"{event.name}: {label} ({channel.value})"


def template_content(event: EventDetails, slot: Slot, channel: Channel, link: str) -> PostContent:
    opener = _OPENERS[slot.phase].format(
        name=event.name,
        city=event.city,
        deadline=event.registration_deadline.strftime("%d %b"),
    )
    lines = [opener]
    if event.tagline:
        lines.append(event.tagline)
    lines.append(f"{_dates(event)} at {event.venue}, {event.city}.")
    if event.tracks:
        lines.append("Tracks: " + ", ".join(event.tracks) + ".")
    if event.prizes:
        lines.append(f"Prizes: {event.prizes}.")
    if slot.phase is not Phase.TEASER:
        lines.append(f"Register by {event.registration_deadline.strftime('%d %b')}.")
    body = "\n".join(lines)
    subject = ""
    if channel is Channel.EMAIL:
        subject = opener
        body = f"Hi,\n\n{body}\n\nSee you there,\nThe {event.name} team"
    return PostContent(title_for(event, slot, channel), finish(body, channel, link, event), subject)


def finish(body: str, channel: Channel, link: str, event: EventDetails) -> str:
    text = f"{body.strip()}\n\nRegister: {link}"
    if channel in (Channel.INSTAGRAM, Channel.LINKEDIN):
        text += f"\n\n{hashtags(event)}"
    return text


def llm_content(
    data: Mapping[str, Any] | None,
    event: EventDetails,
    slot: Slot,
    channel: Channel,
    link: str,
) -> PostContent | None:
    """``{"text": ..., "subject": ...}`` from the LLM, if usable; else ``None``.

    Rejected: empty text, text over the channel's limit, or any URL (links are ours).
    """
    if data is None:
        return None
    text = str(data.get("text") or "").strip()
    subject = str(data.get("subject") or "").strip() if channel is Channel.EMAIL else ""
    if not text or len(text) > MAX_LENGTH[channel] or _URL.search(text):
        return None
    if channel is Channel.EMAIL and (not subject or len(subject) > 150 or _URL.search(subject)):
        return None
    return PostContent(title_for(event, slot, channel), finish(text, channel, link, event), subject)
