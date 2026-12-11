"""Masking for personal data in logs and API output. Never log raw phones or emails."""


def mask_phone(phone: str) -> str:
    """``+919876543210`` -> ``+91******3210``; short values are fully masked."""
    value = phone.strip()
    if len(value) <= 4:
        return "*" * len(value)
    keep_head = 3 if value.startswith("+") else 0
    return value[:keep_head] + "*" * (len(value) - keep_head - 4) + value[-4:]


def mask_email(email: str) -> str:
    """``asha.rao@example.com`` -> ``a***@example.com``."""
    value = email.strip()
    local, at, domain = value.partition("@")
    if not at:
        return "*" * len(value)
    return (local[:1] + "***" if local else "***") + "@" + domain
