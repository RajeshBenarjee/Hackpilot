"""Phone-number normalisation (pure)."""

import re

from hackpilot.arrival.domain.exceptions import InvalidPhoneError

_SEPARATORS = re.compile(r"[\s\-().]")
_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def to_e164(phone: str, default_country_code: str = "91") -> str:
    """Return ``phone`` in E.164 form (``+<country><number>``).

    Accepts a 10-digit national number, a ``0``-prefixed national number,
    a number already prefixed with the country code, or an E.164 string.
    """
    cleaned = _SEPARATORS.sub("", phone.strip())
    if cleaned.startswith("+"):
        candidate = cleaned
    elif cleaned.startswith("00"):
        candidate = "+" + cleaned[2:]
    elif len(cleaned) == 10 and cleaned.isdigit():
        candidate = f"+{default_country_code}{cleaned}"
    elif len(cleaned) == 11 and cleaned.startswith("0") and cleaned.isdigit():
        candidate = f"+{default_country_code}{cleaned[1:]}"
    elif cleaned.startswith(default_country_code) and cleaned.isdigit() and len(cleaned) > 10:
        candidate = "+" + cleaned
    else:
        raise InvalidPhoneError(f"Unrecognised phone number format: {phone!r}")

    if not _E164.match(candidate):
        raise InvalidPhoneError(f"Not a valid E.164 number: {phone!r}")
    return candidate
