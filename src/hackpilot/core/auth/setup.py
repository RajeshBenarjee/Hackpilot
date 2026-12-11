"""Builds :class:`WebAuth` from settings (fake: demo users; live: Sheet + .env admin)."""

import logging
import secrets
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from hackpilot.core.auth.passwords import hash_password
from hackpilot.core.auth.sessions import SessionCodec
from hackpilot.core.auth.users import (
    USERS_COLUMNS,
    Role,
    User,
    UserDirectory,
    load_users_csv,
    users_from_table,
)
from hackpilot.core.auth.web import WebAuth
from hackpilot.core.config import CoreSettings, Mode
from hackpilot.core.ports import RepositoryError
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet

# Fake mode only: every demo user (data/synthetic/users.csv) signs in with this.
DEMO_PASSWORD = "hackpilot"
DEMO_ROUNDS = 4  # fast hashing for the demo and tests


logger = logging.getLogger(__name__)


def allowed_origins(settings: CoreSettings) -> tuple[str, ...]:
    """CORS_ORIGINS plus the portal's public origin (WEB_BASE_URL). Behind a tunnel the
    API sees plain http, so the portal's https origin must be listed to sign in."""
    origins = list(settings.cors_origins)
    parts = urlsplit(settings.web_base_url.strip())
    if parts.scheme and parts.netloc:
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in origins:
            origins.append(origin)
    return tuple(origins)


def build_web_auth(settings: CoreSettings, users_tab: Worksheet, demo_users_csv: Path) -> WebAuth:
    fake = settings.mode is Mode.FAKE
    if settings.session_secret is not None:
        secret: str | None = settings.session_secret.get_secret_value()
    else:
        secret = secrets.token_urlsafe(48) if fake else None  # live: sign-in disabled
    codec = SessionCodec(secret, timedelta(hours=settings.session_ttl_hours)) if secret else None
    admins: list[User] = []
    if settings.admin_email and settings.admin_password_hash is not None:
        admins.append(
            User(
                settings.admin_email.strip().lower(),
                "Admin",
                Role.ADMIN,
                settings.admin_password_hash.get_secret_value(),
            )
        )
    if fake:
        demo = load_users_csv(demo_users_csv, hash_password(DEMO_PASSWORD, DEMO_ROUNDS))
        directory = UserDirectory(lambda: [*admins, *demo])
    else:
        table = SheetTable(users_tab, USERS_COLUMNS)

        def sheet_users() -> list[User]:
            try:
                return [*admins, *users_from_table(table.records())]
            except RepositoryError as exc:  # the .env admin can still sign in
                logger.warning(
                    "Users tab unreadable; only ADMIN_EMAIL can sign in", extra={"error": str(exc)}
                )
                return list(admins)

        directory = UserDirectory(sheet_users)
    secure = settings.session_cookie_secure
    return WebAuth(
        directory,
        codec,
        allowed_origins=allowed_origins(settings),
        secure_cookie=(not fake) if secure is None else secure,
    )
