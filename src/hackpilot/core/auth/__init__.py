"""Organizer sign-in for the web portal: users, bcrypt passwords, JWT session cookie.

Roles: ``admin`` (everything), ``coordinator`` (arrivals and logistics of their
station), ``judge`` (the judge portal). Scripts keep using ``X-Organizer-Key``.
"""

from hackpilot.core.auth.passwords import hash_password, verify_password
from hackpilot.core.auth.sessions import SessionCodec, SessionError
from hackpilot.core.auth.users import (
    Principal,
    Role,
    User,
    UserDirectory,
    load_users_csv,
    users_from_table,
)

__all__ = [
    "Principal",
    "Role",
    "SessionCodec",
    "SessionError",
    "User",
    "UserDirectory",
    "hash_password",
    "load_users_csv",
    "users_from_table",
    "verify_password",
]
