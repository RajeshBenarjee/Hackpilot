import pytest

pytest_plugins = ["tests.coverage_gate"]


@pytest.fixture(autouse=True)
def _fake_mode_unless_a_test_says_otherwise(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer's .env may say MODE=live; tests never run against live services."""
    monkeypatch.setenv("MODE", "fake")
