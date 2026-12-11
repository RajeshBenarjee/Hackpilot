"""Phone normalisation with ``phonenumbers`` (shared by every feature).

Arrival keeps its own historical ``to_e164`` (regex based) so its behavior and
exception types stay unchanged; new code uses this module.
"""

import phonenumbers

DEFAULT_REGION = "IN"


def normalize_phone(raw: str, region: str = DEFAULT_REGION) -> str | None:
    """E.164 form of ``raw`` (``+919876543210``), or ``None`` if it is not a valid number."""
    text = raw.strip()
    if not text:
        return None
    if text.startswith("00"):
        text = "+" + text[2:]
    try:
        parsed = phonenumbers.parse(text, region)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_valid_number(parsed):
        return None
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
