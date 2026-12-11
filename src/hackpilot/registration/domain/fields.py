"""Map a source's column names (Google Form questions, CSV headers) to our fields."""

import re
from collections.abc import Mapping

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "timestamp": ("timestamp", "submitted at", "submission time", "created at"),
    "name": ("name", "full name", "participant name", "your name"),
    "email": ("email", "email address", "e-mail", "email id", "mail"),
    "phone": (
        "phone",
        "phone number",
        "mobile",
        "mobile number",
        "whatsapp number",
        "contact number",
    ),
    "college": ("college", "college name", "institution", "university"),
    "city": ("city", "home city"),
    "state": ("state",),
    "gender": ("gender",),
    "team_name": ("team name", "team"),
    "role": ("role", "team role", "are you the team leader?", "team leader"),
    "skills": ("skills", "tech stack"),
    "track": ("track", "preferred track", "theme"),
    "needs_accommodation": (
        "needs accommodation",
        "need accommodation?",
        "accommodation required",
        "accommodation",
    ),
    "arrival_station": ("arrival station", "station", "arriving at"),
    "arrival_time": ("arrival time", "expected arrival", "arrival date & time", "arrival datetime"),
    "consent": ("consent", "data consent", "i agree to the data policy"),
    "source": ("source", "utm_source", "how did you hear about us?", "referral source"),
}

_SPACES = re.compile(r"\s+")
_LOOKUP = {alias: name for name, aliases in FIELD_ALIASES.items() for alias in aliases}


def header_key(header: str) -> str:
    """Case/space/punctuation-insensitive form of a column name."""
    return _SPACES.sub(" ", header.strip().lower().rstrip(":*").strip())


def canonical_fields(data: Mapping[str, str]) -> dict[str, str]:
    """Our field name -> value. Unknown columns are ignored.

    When several columns map to one field, the first non-empty value wins.
    """
    found: dict[str, str] = {}
    for header, value in data.items():
        name = _LOOKUP.get(header_key(header))
        text = (value or "").strip()
        if name is not None and (name not in found or (text and not found[name])):
            found[name] = text
    return found
