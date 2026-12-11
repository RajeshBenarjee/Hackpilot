"""Pure normalisers for single registration values."""

import re
from datetime import date, datetime, time
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from hackpilot.registration.domain.entities import Gender, Role

_SPACES = re.compile(r"\s+")
_EMAIL = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)*\.[a-z]{2,}$")
_SKILL_SPLIT = re.compile(r"[,;/|]+")

EMAIL_DOMAIN_FIXES = {
    "gmial.com": "gmail.com",
    "gmai.com": "gmail.com",
    "gamil.com": "gmail.com",
    "gmail.co": "gmail.com",
    "gmail.con": "gmail.com",
    "hotmial.com": "hotmail.com",
    "yaho.com": "yahoo.com",
}

_GENDERS = {
    Gender.MALE: {"m", "male", "man", "boy"},
    Gender.FEMALE: {"f", "female", "woman", "girl"},
    Gender.OTHER: {"other", "non-binary", "nonbinary", "nb", "transgender", "trans"},
    Gender.UNDISCLOSED: {"", "prefer not to say", "na", "n/a", "-", "undisclosed"},
}
_TRUE = {"yes", "y", "true", "1", "required", "needed", "i agree", "agree", "agreed"}
_FALSE = {"no", "n", "false", "0", "not required", "not needed", ""}
_LEADER = {"leader", "team leader", "lead", "captain", "yes", "y"}

SOURCE_ALIASES = {
    "insta": "instagram",
    "ig": "instagram",
    "instagram": "instagram",
    "linkedin": "linkedin",
    "li": "linkedin",
    "whatsapp": "whatsapp",
    "wa": "whatsapp",
    "telegram": "telegram",
    "tg": "telegram",
    "email": "email",
    "mail": "email",
    "newsletter": "email",
    "friend": "referral",
    "friends": "referral",
    "word of mouth": "referral",
    "referral": "referral",
    "college": "campus",
    "campus": "campus",
    "poster": "campus",
}

_DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %I:%M %p",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %I:%M %p",
    "%d-%m-%Y %H:%M",
    "%d-%m-%Y %I:%M %p",
    "%d.%m.%Y %H:%M",
    "%d %b %Y %H:%M",
    "%d %b %Y %I:%M %p",
    "%d %B %Y %H:%M",
    "%d %B %Y %I:%M %p",
    "%b %d %Y %I:%M %p",
    "%B %d %Y %I:%M %p",
    "%b %d %Y %H:%M",
)
_TIME_FORMATS = ("%H:%M", "%I:%M %p", "%I %p", "%H%M")


def collapse(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def normalize_name(text: str) -> str:
    """Collapse spaces; title-case each part (``aNNa-maria o'brien`` -> ``Anna-Maria O'Brien``)."""
    words = collapse(text).split(" ")
    titled = " ".join(
        "-".join(part[:1].upper() + part[1:].lower() for part in word.split("-"))
        for word in words
        if word
    )
    return re.sub(r"'([a-z])", lambda m: "'" + m.group(1).upper(), titled)


def normalize_email(text: str) -> tuple[str, bool, bool]:
    """``(email, valid, corrected)``; ``email`` is lowercased even when invalid."""
    value = collapse(text).lower().replace(" ", "")
    local, at, domain = value.partition("@")
    corrected = False
    if at and domain in EMAIL_DOMAIN_FIXES:
        value, corrected = f"{local}@{EMAIL_DOMAIN_FIXES[domain]}", True
    return value, bool(_EMAIL.match(value)), corrected


def normalize_gender(text: str) -> Gender | None:
    """``None`` when the value is not recognised."""
    key = collapse(text).lower()
    for gender, spellings in _GENDERS.items():
        if key in spellings:
            return gender
    return None


def parse_yes_no(text: str) -> bool | None:
    key = collapse(text).lower().rstrip(".!")
    if key in _TRUE or key.startswith("yes") or key.startswith("i agree"):
        return True
    if key in _FALSE:
        return False
    return None


def parse_role(text: str) -> Role:
    return Role.LEADER if collapse(text).lower() in _LEADER else Role.MEMBER


def parse_skills(text: str) -> list[str]:
    return [collapse(s) for s in _SKILL_SPLIT.split(text) if collapse(s)]


def normalize_source(text: str) -> str:
    """UTM source or free text -> a short lowercase channel name ("direct" when empty)."""
    value = collapse(text)
    if "utm_source=" in value:
        query = urlparse(value).query or value.split("?", 1)[-1]
        value = parse_qs(query).get("utm_source", [""])[0]
    key = value.lower()
    if not key:
        return "direct"
    return SOURCE_ALIASES.get(key, re.sub(r"[^a-z0-9]+", "_", key).strip("_") or "direct")


def _clean_time_text(text: str) -> str:
    value = collapse(text).replace(",", " ")
    value = re.sub(r"(?i)\b([ap])\.?\s*m\.?(?=\s|$)", lambda m: m.group(1).upper() + "M", value)
    value = re.sub(r"(?i)(\d)(am|pm)\b", lambda m: f"{m.group(1)} {m.group(2).upper()}", value)
    return collapse(value)


def parse_datetime(text: str, tz: ZoneInfo, event_date: date | None = None) -> datetime | None:
    """Many human formats -> aware datetime in ``tz`` (day-first for dd/mm/yyyy).

    A bare time ("9:30 AM") needs ``event_date``. ``None`` when unparseable.
    """
    value = _clean_time_text(text)
    if not value:
        return None
    for fmt in _DATETIME_FORMATS:
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=tz)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = None
    if parsed is not None:
        return parsed.replace(tzinfo=tz) if parsed.tzinfo is None else parsed.astimezone(tz)
    if event_date is not None:
        for fmt in _TIME_FORMATS:
            try:
                clock = datetime.strptime(value, fmt).time()
            except ValueError:
                continue
            return datetime.combine(event_date, time(clock.hour, clock.minute), tzinfo=tz)
    return None
