"""Synthetic arrival scenarios become scripted fake calls."""

from pathlib import Path

import pytest

from hackpilot.arrival.adapters.fake_call_provider import (
    load_scenario_scripts,
    scenario_script,
)
from hackpilot.arrival.domain import CallOutcome
from hackpilot.core.paths import SYNTHETIC_DIR


def test_every_seeded_team_gets_a_script() -> None:
    scripts = load_scenario_scripts(SYNTHETIC_DIR / "arrivals.csv")
    assert len(scripts) == 23 and "T007" not in scripts


def test_scenarios_map_to_calls(tmp_path: Path) -> None:
    long = scenario_script("delayed_long", 45, "Bus broke down")
    assert long[0].outcome is CallOutcome.BUSY and long[1].delay_minutes == 45
    assert scenario_script("problem", 0, "Lost luggage")[0].problem_reported
    assert scenario_script("provider_error_then_reached", 0, "")[0].fail_to_place
    assert [c.outcome for c in scenario_script("no_answer", 0, "")] == [CallOutcome.NO_ANSWER] * 2
    assert scenario_script("on_time", 0, "")[0].delay_minutes == 0
    with pytest.raises(ValueError, match="Unknown arrival scenario"):
        scenario_script("teleported", 0, "")
    path = tmp_path / "a.csv"
    path.write_text("team_id,scenario,delay_minutes,notes\nT1,delayed_short,,x\n", encoding="utf-8")
    assert load_scenario_scripts(path)["T1"][0].delay_minutes == 0
