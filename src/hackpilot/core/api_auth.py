"""Organizer authentication for the HTTP API.

Send the key as ``X-Organizer-Key: <key>`` or ``Authorization: Bearer <key>``.
Fake mode without a key allows everything; live mode without a key refuses
everything (fail closed).
"""

import hmac
from collections.abc import Mapping

from fastapi import Depends, HTTPException, Request, status
from pydantic import SecretStr


class OrganizerVerifier:
    def __init__(self, key: SecretStr | None, *, allow_without_key: bool) -> None:
        self._key = key.get_secret_value() if key is not None else ""
        self._allow_without_key = allow_without_key

    def is_authorized(self, headers: Mapping[str, str]) -> bool:
        if not self._key:
            return self._allow_without_key
        supplied = headers.get("x-organizer-key", "")
        auth = headers.get("authorization", "")
        if not supplied and auth.lower().startswith("bearer "):
            supplied = auth[7:]
        return hmac.compare_digest(supplied.encode(), self._key.encode())


def require_organizer(request: Request) -> None:
    verifier: OrganizerVerifier = request.app.state.organizer_verifier
    if not verifier.is_authorized(request.headers):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Organizer key missing or invalid")


OrganizerOnly = Depends(require_organizer)
