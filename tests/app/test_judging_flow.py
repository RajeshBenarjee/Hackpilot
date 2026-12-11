"""Milestone 4 e2e (fake mode, synthetic event): CP-SAT panels with conflicts of
interest, one-time scoring links, simulated harsh/lenient judges, z-score leaderboard
with a tie, results published as a proposal."""

import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hackpilot.app import AppSettings, HackPilot, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.config import Mode
from hackpilot.core.mail import OutboxMailer
from hackpilot.core.sheets.table import SheetTable
from tests.fakes import ManualScheduler, RecordingNotifier

LINK = re.compile(r"/judging/score/(\S+)")


@pytest.fixture(scope="module")
def world(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[tuple[HackPilot, TestClient, OutboxMailer]]:
    tmp: Path = tmp_path_factory.mktemp("judging")
    settings = AppSettings(
        _env_file=None,
        mode=Mode.FAKE,
        call_channel=CallChannel.PHONE,
        event_date=date(2026, 12, 20),
    )
    mailer = OutboxMailer(tmp / "outbox")
    hp = build_hackpilot(
        settings,
        notifier=RecordingNotifier(),
        scheduler=ManualScheduler(),
        promotion_scheduler=ManualScheduler(),
        mailer=mailer,
        artifacts_dir=tmp,
    )
    with TestClient(create_app(hp)) as client:
        client.post("/registration/ingest-form")
        yield hp, client, mailer


def approve(client: TestClient, proposal_id: str) -> dict[str, str]:
    done: dict[str, str] = client.post(
        f"/proposals/{proposal_id}/approve", json={"by": "organizer"}
    ).json()
    return done


def test_judging_end_to_end(world: tuple[HackPilot, TestClient, OutboxMailer]) -> None:
    hp, client, mailer = world
    proposal = client.post("/judging/panels/plan").json()
    assert proposal["status"] == "PENDING", proposal
    assert "25 teams in 3 rooms" in proposal["summary"]
    assert client.get("/judging/panels").json()["approved"] is False
    done = approve(client, proposal["proposal_id"])
    assert done["status"] == "EXECUTED", done
    assert "issued 100 one-time links" in done["result"]

    # Conflicts of interest never share a room; every room has 4 judges.
    panels = client.get("/judging/panels").json()
    pairs = {tuple(p) for p in panels["conflicts_avoided"]}
    assert len(pairs) >= 12
    for panel in panels["panels"]:
        assert len(panel["judges"]) == 4
        for slot in panel["slots"]:
            assert all((j, slot["team_id"]) not in pairs for j in panel["judges"])
        starts = [s["start"] for s in panel["slots"]]
        assert starts == sorted(starts) and len(set(starts)) == len(starts)

    judge_mails = [e for e in mailer.sent if e.tag == "judge-links"]
    assert len(judge_mails) == 12
    assert sum(e.tag == "judging-slot" for e in mailer.sent) == 23  # teams with one leader
    tokens = LINK.findall(judge_mails[0].body)
    assert len(tokens) >= 8

    # A judge scores through the one-time link (form post), then the link is spent.
    page = client.get(f"/judging/score/{tokens[0]}")
    assert page.status_code == 200 and "<form" in page.text
    scores = {"innovation": "8", "technical": "7", "impact": "9", "presentation": "8"}
    posted = client.post(f"/judging/score/{tokens[0]}", data=scores)
    assert posted.status_code == 200 and "Thank you" in posted.text
    assert client.get(f"/judging/score/{tokens[0]}").status_code == 410
    assert client.post(f"/judging/score/{tokens[0]}", json=scores).status_code == 410
    bad = client.post(f"/judging/score/{tokens[1]}", json=scores | {"impact": 11})
    assert bad.status_code == 422 and "outside 1-10" in bad.json()["detail"]
    assert client.post(f"/judging/score/{tokens[1]}", data={"impact": "x"}).status_code == 422
    assert client.get("/judging/score/not-a-token").status_code == 410
    ok = client.post(f"/judging/score/{tokens[1]}", json=scores)
    assert ok.json()["total"] == 8.0

    progress = client.get("/judging/progress").json()
    assert (progress["expected"], progress["submitted"]) == (100, 2)
    assert client.post("/judging/simulate").json() == {"submitted": 98}
    assert client.get("/judging/progress").json()["submitted"] == 100

    board = client.get("/judging/leaderboard").json()
    overall = board["overall"]
    assert len(overall) == 25 and overall[0]["rank"] == 1
    assert [s["rank"] for s in overall] == list(range(1, 26))  # no shared rank
    assert board["action_items"] == [] and not any(s["tied"] for s in overall)
    ranked = [s["score"] for s in overall]
    assert ranked == sorted(ranked, reverse=True) and len(set(ranked)) == 25
    means = {j["judge_id"]: j["mean"] for j in board["judges"]}
    assert max(means["J02"], means["J05"]) < min(means["J07"], means["J10"])  # harsh < lenient
    track = client.get("/judging/leaderboard", params={"track": "AI/ML"}).json()["overall"]
    assert {s["track"] for s in track} == {"AI/ML"} and track[0]["rank"] == 1

    publish = client.post("/judging/results/publish").json()
    assert publish["status"] == "PENDING" and "Winner" in publish["summary"]
    assert approve(client, publish["proposal_id"])["status"] == "EXECUTED"
    rows = SheetTable(hp.spreadsheet.worksheet("Leaderboard"), ()).records()
    awards = [r["award"] for r in rows if r["award"]]
    assert "Winner" in awards and any(a.startswith("Best in ") for a in awards)
    assert (hp.judging.results._export_dir / "leaderboard.md").exists()


def test_simulation_is_refused_in_live_mode(
    world: tuple[HackPilot, TestClient, OutboxMailer],
) -> None:
    hp, client, _ = world
    object.__setattr__(hp.judging, "simulation", None)
    assert client.post("/judging/simulate").status_code == 409
