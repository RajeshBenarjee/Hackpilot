"""Web-portal sign-in: passwords, users, session tokens, the WebAuth builder."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from pydantic import SecretStr

from hackpilot.core.auth import (
    Principal,
    Role,
    SessionCodec,
    SessionError,
    User,
    UserDirectory,
    hash_password,
    load_users_csv,
    users_from_table,
    verify_password,
)
from hackpilot.core.auth.setup import DEMO_PASSWORD, build_web_auth
from hackpilot.core.auth.web import MAX_FAILURES, WebAuth
from hackpilot.core.config import CoreSettings, Mode
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet

SECRET = "s" * 40


def test_passwords_hash_and_verify_including_long_ones() -> None:
    hashed = hash_password("correct horse", rounds=4)
    assert hashed.startswith("$2b$04$") and verify_password("correct horse", hashed)
    assert not verify_password("wrong", hashed)
    long = "x" * 200  # beyond bcrypt's 72 bytes: still all significant
    assert verify_password(long, hash_password(long, 4))
    assert not verify_password(long[:-1] + "y", hash_password(long, 4))
    assert not verify_password("anything", "not-a-hash")


def test_users_from_rows_and_csv(tmp_path: Path) -> None:
    hashed = hash_password("pw", 4)
    rows = [
        {"email": " Admin@Example.org ", "name": "A", "role": "Admin", "password_hash": hashed},
        {"email": "c@example.org", "role": "coordinator", "password_hash": hashed, "station": "S"},
        {"email": "x@example.org", "role": "wizard", "password_hash": hashed},
        {"email": "", "role": "admin", "password_hash": hashed},
        {"email": "nohash@example.org", "role": "admin"},
    ]
    found = users_from_table(rows)
    assert [(u.email, u.role, u.name) for u in found] == [
        ("admin@example.org", Role.ADMIN, "A"),
        ("c@example.org", Role.COORDINATOR, "c@example.org"),
    ]
    assert found[1].station == "S"
    path = tmp_path / "users.csv"
    path.write_text(
        "email,name,role,station,judge_id\nj@example.org,Judge,judge,,J01\n", encoding="utf-8"
    )
    (judge,) = load_users_csv(path, hashed)
    assert judge.judge_id == "J01" and judge.password_hash == hashed
    assert load_users_csv(tmp_path / "missing.csv", hashed) == []


def test_directory_authenticates_by_email_and_password() -> None:
    user = User("a@example.org", "A", Role.ADMIN, hash_password("pw", 4))
    directory = UserDirectory(lambda: [user])
    assert directory.authenticate("A@example.org ", "pw") == user
    assert directory.authenticate("a@example.org", "nope") is None
    assert directory.authenticate("b@example.org", "pw") is None


def test_session_tokens_round_trip_and_reject_bad_ones() -> None:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    clock = [now]
    codec = SessionCodec(SECRET, timedelta(hours=1), clock=lambda: clock[0])
    principal = Principal("c@example.org", "Coord", Role.COORDINATOR, "Kacheguda")
    token = codec.encode(principal)
    assert codec.decode(token) == principal
    with pytest.raises(SessionError):
        SessionCodec("t" * 40).decode(token)  # other secret
    with pytest.raises(SessionError):
        codec.decode(token + "x")
    clock[0] = now + timedelta(hours=2)
    with pytest.raises(SessionError, match="expired"):
        codec.decode(token)
    forged = jwt.encode(
        {"iss": "hackpilot", "sub": "x", "role": "root", "exp": 4102444800}, SECRET, "HS256"
    )
    with pytest.raises(SessionError, match="Unknown role"):
        SessionCodec(SECRET).decode(forged)
    with pytest.raises(ValueError, match="32 characters"):
        SessionCodec("short")


def test_failed_logins_are_throttled() -> None:
    auth = WebAuth(UserDirectory(list), None)
    for _ in range(MAX_FAILURES):
        assert not auth.blocked("a", 0.0)
        auth.failed("a", 0.0)
    assert auth.blocked("a", 1.0)
    assert not auth.blocked("a", 16 * 60.0)  # the window passed
    auth.failed("b", 0.0)
    auth.succeeded("b")
    assert not auth.blocked("b", 0.0)


def settings(**kw: object) -> CoreSettings:
    return CoreSettings(_env_file=None, **kw)  # type: ignore[arg-type]


def test_fake_mode_has_demo_users_and_a_random_secret(tmp_path: Path) -> None:
    demo = tmp_path / "users.csv"
    demo.write_text("email,name,role\nadmin@example.org,Admin,admin\n", encoding="utf-8")
    sheet = InMemorySpreadsheet()
    auth = build_web_auth(settings(mode=Mode.FAKE), sheet.worksheet("Users"), demo)
    assert auth.codec is not None and auth.secure_cookie is False
    assert auth.users.authenticate("admin@example.org", DEMO_PASSWORD) is not None
    assert auth.allowed_origins == ("http://localhost:5173",)


def test_live_mode_reads_the_sheet_and_the_env_admin(tmp_path: Path) -> None:
    sheet = InMemorySpreadsheet()
    tab = sheet.worksheet("Users")
    tab.update(
        range_name="A1:F2",
        values=[
            ["email", "name", "role", "password_hash", "station", "judge_id"],
            ["c@example.org", "Coord", "coordinator", hash_password("pw1", 4), "S", ""],
        ],
        value_input_option="RAW",
    )
    live = settings(
        mode=Mode.LIVE,
        session_secret=SecretStr(SECRET),
        admin_email="Boss@example.org",
        admin_password_hash=SecretStr(hash_password("pw2", 4)),
    )
    auth = build_web_auth(live, tab, tmp_path / "none.csv")
    assert auth.secure_cookie is True and auth.codec is not None
    assert auth.users.authenticate("c@example.org", "pw1") is not None
    assert auth.users.authenticate("boss@example.org", "pw2") is not None
    assert auth.users.authenticate("admin@example.org", DEMO_PASSWORD) is None


def test_live_mode_without_a_secret_disables_sign_in(tmp_path: Path) -> None:
    sheet = InMemorySpreadsheet()
    auth = build_web_auth(
        settings(mode=Mode.LIVE, session_cookie_secure=False),
        sheet.worksheet("Users"),
        tmp_path / "x.csv",
    )
    assert auth.codec is None and auth.secure_cookie is False


def test_the_portal_origin_from_web_base_url_is_allowed() -> None:
    from hackpilot.core.auth.setup import allowed_origins

    settings = CoreSettings(_env_file=None, web_base_url="https://portal.example.org/")  # type: ignore[call-arg]
    assert allowed_origins(settings) == ("http://localhost:5173", "https://portal.example.org")
    same = CoreSettings(_env_file=None, web_base_url="http://localhost:5173")  # type: ignore[call-arg]
    assert allowed_origins(same) == ("http://localhost:5173",)
    assert allowed_origins(CoreSettings(_env_file=None)) == ("http://localhost:5173",)  # type: ignore[call-arg]


class BrokenTab:
    """A Users tab Google refuses to read (quota, outage)."""

    def get_all_values(self) -> list[list[str]]:
        raise ConnectionError("429 quota exceeded")

    def update(self, **kwargs: object) -> None:
        raise ConnectionError("429 quota exceeded")


def test_the_env_admin_can_sign_in_when_the_users_tab_is_unreadable(tmp_path: Path) -> None:
    live = settings(
        mode=Mode.LIVE,
        session_secret=SecretStr(SECRET),
        admin_email="boss@example.org",
        admin_password_hash=SecretStr(hash_password("pw2", 4)),
    )
    auth = build_web_auth(live, BrokenTab(), tmp_path / "none.csv")  # type: ignore[arg-type]
    assert auth.users.authenticate("boss@example.org", "pw2") is not None
    assert auth.users.authenticate("c@example.org", "pw1") is None
