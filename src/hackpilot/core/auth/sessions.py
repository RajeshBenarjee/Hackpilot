"""Signed session tokens (JWT, HS256) for the ``hp_session`` cookie."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import jwt

from hackpilot.core.auth.users import Principal, Role

COOKIE_NAME = "hp_session"
ISSUER = "hackpilot"


class SessionError(Exception):
    """The token is missing, expired, tampered with or malformed."""


class SessionCodec:
    def __init__(
        self,
        secret: str,
        ttl: timedelta = timedelta(hours=12),
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if len(secret) < 32:
            raise ValueError("The session secret must be at least 32 characters")
        self._secret = secret
        self._ttl = ttl
        self._clock = clock

    @property
    def ttl(self) -> timedelta:
        return self._ttl

    def encode(self, principal: Principal) -> str:
        now = self._clock()
        claims = {
            "iss": ISSUER,
            "sub": principal.email,
            "name": principal.name,
            "role": principal.role.value,
            "station": principal.station,
            "judge_id": principal.judge_id,
            "iat": int(now.timestamp()),
            "exp": int((now + self._ttl).timestamp()),
        }
        return jwt.encode(claims, self._secret, algorithm="HS256")

    def decode(self, token: str) -> Principal:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                issuer=ISSUER,
                options={"require": ["exp", "sub", "role"], "verify_iat": False},
                leeway=0,
                # PyJWT checks exp against the real clock; also check our own clock below.
            )
        except jwt.PyJWTError as exc:
            raise SessionError(str(exc)) from None
        if int(claims["exp"]) <= int(self._clock().timestamp()):
            raise SessionError("Signature has expired")
        try:
            role = Role(claims["role"])
        except ValueError:
            raise SessionError("Unknown role") from None
        return Principal(
            str(claims["sub"]),
            str(claims.get("name", "")),
            role,
            str(claims.get("station", "")),
            str(claims.get("judge_id", "")),
        )
