"""scripts/demo_check.py: says whether a demo sign-up's phone, email and team are free."""

import importlib.util
from types import ModuleType

from hackpilot.core.paths import PROJECT_ROOT

ANSWERS = [
    {"Phone Number": "98765 43210", "Email Address": "Old@Example.com", "Team Name": "Maggi"},
]
LEADERS = [
    {"row_id": "L001", "phone": "+91 91234 56789", "managed_by": ""},
    {"row_id": "T003", "phone": "+919000000001", "managed_by": "registration"},
]


def script() -> ModuleType:
    path = PROJECT_ROOT / "scripts" / "demo_check.py"
    spec = importlib.util.spec_from_file_location("demo_check", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fresh_values_are_free() -> None:
    lines = script().check_identity(ANSWERS, LEADERS, "9811122233", "new@example.com", "Zeta")
    assert lines == ["phone: free", "email: free", "team name: free"]


def test_used_values_are_flagged_after_normalising() -> None:
    lines = script().check_identity(ANSWERS, LEADERS, "+919876543210", "old@example.com", " MAGGI ")
    assert lines[0].startswith("phone: ALREADY USED")
    assert lines[1].startswith("email: ALREADY USED")
    assert lines[2].startswith("team name: ALREADY USED")


def test_manual_leader_row_and_bad_phone() -> None:
    check = script().check_identity
    assert check(ANSWERS, LEADERS, "9123456789", "", "")[0].startswith("phone: on a hand-made")
    # a phone on a registration-owned row is fine: that row will be its own team's
    assert check(ANSWERS, LEADERS, "9000000001", "", "") == ["phone: free"]
    assert check(ANSWERS, LEADERS, "12", "", "") == ["phone: NOT a valid phone number"]
    assert check(ANSWERS, LEADERS, "", "", "") == []
