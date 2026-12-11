"""The lifecycle demo runs the whole synthetic event and writes real files."""

import json
from pathlib import Path

import pytest

from hackpilot.demo import main, run


def test_demo_runs_every_step_and_writes_artifacts(tmp_path: Path) -> None:
    out = tmp_path / "demo"
    (out / "stale").mkdir(parents=True)  # wiped first
    lines: list[str] = []
    steps = run(out, echo=lines.append)
    names = [s["step"] for s in steps]
    assert names == [
        "Promotion",
        "Registration",
        "Logistics",
        "Arrival calls",
        "Judging",
        "Post-event",
        "Files",
    ]
    by = {s["step"]: s for s in steps}
    assert by["Registration"]["participants"] == 100 and by["Registration"]["teams"] == 25
    assert by["Logistics"]["without_bed"] == 3
    assert by["Arrival calls"]["pickup_replans"] >= 1
    assert by["Judging"]["scores"] == 100 and by["Judging"]["tied_teams"] == 0
    assert by["Post-event"]["purge"] == "EXECUTED"
    assert not (out / "stale").exists() and len(lines) == 7
    assert len(list((out / "postevent" / "certificates").glob("*.pdf"))) == 100
    assert (out / "postevent" / "final_report.pdf").exists()
    assert (out / "judging" / "leaderboard.md").exists()
    assert (out / "logistics" / "room_plan.csv").exists()
    assert (out / "sheet" / "Leaderboard.csv").exists()
    audit = json.loads((out / "audit_log.json").read_text(encoding="utf-8"))
    assert all(e["actor"] == "auto" for e in audit) and len(audit) >= 15
    assert "[COORDINATOR" in (out / "notifications.log").read_text(encoding="utf-8")
    assert "# HackPilot lifecycle demo" in (out / "README.md").read_text(encoding="utf-8")


def test_main_and_missing_seed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Path] = []

    def fake_run(out: Path) -> list[dict[str, object]]:
        calls.append(out)
        return []

    monkeypatch.setattr("hackpilot.demo.run", fake_run)
    assert main(["--out", str(tmp_path)]) == 0 and calls == [tmp_path]
    monkeypatch.undo()
    monkeypatch.setattr("hackpilot.demo.SYNTHETIC_DIR", tmp_path / "none")
    with pytest.raises(SystemExit, match="hackpilot.seed"):
        run(tmp_path / "x")
