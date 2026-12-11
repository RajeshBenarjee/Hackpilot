"""Phone normalisation with ``phonenumbers`` (shared by every feature).

Registration (cleaning) and arrival (dialling, Telegram contact matching) both
use it. Telegram shares contacts as bare digits with the country code
(``919876543210``); region-aware parsing turns those into E.164 too.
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
