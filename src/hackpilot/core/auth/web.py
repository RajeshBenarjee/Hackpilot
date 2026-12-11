"""Sessions over HTTP: the cookie, role checks and the ``/auth`` routes.

A request is authenticated by the ``hp_session`` cookie (web portal) or, for organizer
endpoints, by ``X-Organizer-Key`` (scripts). When a session cookie is present its role
decides, also in fake mode. Cookie-authenticated writes must come from an allowed
origin (``CORS_ORIGINS`` or the server itself): a cheap CSRF guard on top of
``SameSite=Lax``.
"""

import logging
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from hackpilot.core.auth.sessions import COOKIE_NAME, SessionCodec, SessionError
from hackpilot.core.auth.users import Principal, Role, UserDirectory
from hackpilot.core.privacy import mask_email

logger = logging.getLogger(__name__)
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 15 * 60


@dataclass
class WebAuth:
    """Everything the session layer needs; stored as ``app.state.auth``.

    ``codec`` is None when no session secret is configured in live mode: sign-in is
    then refused (fail closed) and cookies are ignored.
    """

    users: UserDirectory
    codec: SessionCodec | None
    allowed_origins: tuple[str, ...] = ()
    secure_cookie: bool = False
    _failures: dict[str, deque[float]] = field(default_factory=lambda: defaultdict(deque))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def blocked(self, email: str, now: float) -> bool:
        with self._lock:
            recent = self._failures[email]
            while recent and now - recent[0] > FAILURE_WINDOW_SECONDS:
                recent.popleft()
            return len(recent) >= MAX_FAILURES

    def failed(self, email: str, now: float) -> None:
        with self._lock:
            self._failures[email].append(now)

    def succeeded(self, email: str) -> None:
        with self._lock:
            self._failures.pop(email, None)


def _auth(request: Request) -> WebAuth | None:
    return getattr(request.app.state, "auth", None)


def session_principal(request: Request) -> Principal | None:
    """The signed-in user, or None (no cookie, no secret, or an invalid cookie)."""
    auth = _auth(request)
    token = request.cookies.get(COOKIE_NAME)
    if auth is None or auth.codec is None or not token:
        return None
    try:
        principal = auth.codec.decode(token)
    except SessionError:
        return None
    _check_origin(request, auth)
    return principal


def _check_origin(request: Request, auth: WebAuth) -> None:
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is None:  # not a browser form/fetch from another site
        return
    own = f"{request.url.scheme}://{request.headers.get('host', '')}"
    if origin != own and origin not in auth.allowed_origins:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Request origin not allowed")


def require_roles(*roles: Role) -> object:
    """Dependency: a signed-in user with one of ``roles``; returns the Principal."""

    def dependency(request: Request) -> Principal:
        principal = session_principal(request)
        if principal is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
        if principal.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed for your role")
        return principal

    return Depends(dependency)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=500)


class MeOut(BaseModel):
    email: str
    name: str
    role: Role
    station: str
    judge_id: str

    @classmethod
    def of(cls, p: Principal) -> "MeOut":
        return cls(email=p.email, name=p.name, role=p.role, station=p.station, judge_id=p.judge_id)


router = APIRouter(prefix="/auth", tags=["auth"])


def _require_auth(request: Request) -> WebAuth:
    auth = _auth(request)
    if auth is None or auth.codec is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in is not configured (set SESSION_SECRET)"
        )
    return auth


AuthDep = Annotated[WebAuth, Depends(_require_auth)]


@router.post("/login", summary="Sign in; sets the hp_session cookie")
def login(body: LoginIn, response: Response, request: Request, auth: AuthDep) -> MeOut:
    email = body.email.strip().lower()
    now = time.monotonic()
    if auth.blocked(email, now):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts; try later")
    _check_origin(request, auth)
    user = auth.users.authenticate(email, body.password)
    if user is None:
        auth.failed(email, now)
        logger.warning("Sign-in failed", extra={"email": mask_email(email)})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    auth.succeeded(email)
    principal = Principal.of(user)
    assert auth.codec is not None  # guaranteed by _require_auth
    response.set_cookie(
        COOKIE_NAME,
        auth.codec.encode(principal),
        max_age=int(auth.codec.ttl.total_seconds()),
        httponly=True,
        secure=auth.secure_cookie,
        samesite="lax",
        path="/",
    )
    logger.info("Signed in", extra={"email": mask_email(email), "role": principal.role.value})
    return MeOut.of(principal)


@router.post("/logout", summary="Sign out (clears the cookie)")
def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me", summary="The signed-in user")
def me(request: Request) -> MeOut:
    principal = session_principal(request)
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return MeOut.of(principal)
