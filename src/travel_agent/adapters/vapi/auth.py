"""Shared-secret check for requests from Vapi."""

import hmac
from collections.abc import Mapping

from pydantic import SecretStr


class VapiSecretVerifier:
    """Accepts ``X-Vapi-Secret: <secret>`` or ``Authorization: Bearer <secret>``.

    With no secret configured, requests are accepted only if ``allow_unsigned``
    (fake mode); live mode fails closed.
    """

    def __init__(self, secret: SecretStr | None, allow_unsigned: bool) -> None:
        self._secret = secret.get_secret_value() if secret else ""
        self._allow_unsigned = allow_unsigned

    def is_authorized(self, headers: Mapping[str, str]) -> bool:
        if not self._secret:
            return self._allow_unsigned
        lowered = {k.lower(): v for k, v in headers.items()}
        provided = lowered.get("x-vapi-secret", "")
        bearer = lowered.get("authorization", "")
        bearer = bearer[7:] if bearer.lower().startswith("bearer ") else ""
        return any(
            candidate and hmac.compare_digest(candidate.encode(), self._secret.encode())
            for candidate in (provided, bearer)
        )
