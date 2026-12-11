"""Who may sign in. Live mode: the ``Users`` Sheet tab plus one admin from ``.env``;
fake mode: ``data/synthetic/users.csv`` with a known demo password."""

import csv
import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from hackpilot.core.auth.passwords import verify_password

USERS_COLUMNS = ("email", "name", "role", "password_hash", "station", "judge_id")


class Role(StrEnum):
    ADMIN = "admin"
    COORDINATOR = "coordinator"
    JUDGE = "judge"


@dataclass(frozen=True, slots=True)
class User:
    email: str
    name: str
    role: Role
    password_hash: str
    station: str = ""  # coordinators: the arrival station they look after
    judge_id: str = ""  # judges: their id in the Judges tab


@dataclass(frozen=True, slots=True)
class Principal:
    """The signed-in user, as carried in the session (no password hash)."""

    email: str
    name: str
    role: Role
    station: str = ""
    judge_id: str = ""

    @classmethod
    def of(cls, user: User) -> "Principal":
        return cls(user.email, user.name, user.role, user.station, user.judge_id)


def _user(row: Mapping[str, str], password_hash: str | None = None) -> User | None:
    email = (row.get("email") or "").strip().lower()
    try:
        role = Role((row.get("role") or "").strip().lower())
    except ValueError:
        return None
    hashed = password_hash if password_hash is not None else (row.get("password_hash") or "")
    if not email or not hashed:
        return None
    return User(
        email,
        (row.get("name") or email).strip(),
        role,
        hashed.strip(),
        (row.get("station") or "").strip(),
        (row.get("judge_id") or "").strip(),
    )


def users_from_table(rows: Iterable[Mapping[str, str]]) -> list[User]:
    """Rows with a valid role, an email and a bcrypt hash; others are ignored."""
    return [u for r in rows if (u := _user(r)) is not None]


def load_users_csv(path: Path, password_hash: str) -> list[User]:
    """Demo users (no hashes in the file): everyone gets ``password_hash``."""
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return [u for r in csv.DictReader(fh) if (u := _user(r, password_hash)) is not None]


class UserDirectory:
    """Looks users up by email. ``source`` is re-read on every login, so a user added
    to the Sheet can sign in without a restart."""

    def __init__(self, source: Callable[[], list[User]]) -> None:
        self._source = source
        self._lock = threading.Lock()

    def users(self) -> list[User]:
        with self._lock:
            return self._source()

    def authenticate(self, email: str, password: str) -> User | None:
        wanted = email.strip().lower()
        for user in self.users():
            if user.email == wanted:
                return user if verify_password(password, user.password_hash) else None
        return None
