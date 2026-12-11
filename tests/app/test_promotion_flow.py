"""Milestone 2 in MODE=fake through the API: plan -> proposals -> approve -> publish ->
exported files / console posts -> sign-ups per source -> strategy review."""

from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hackpilot.app import AppSettings, HackPilot, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.config import Mode
from tests.fakes import ManualScheduler, RecordingNotifier


@pytest.fixture
def hp(tmp_path: Path) -> HackPilot:
    settings = AppSettings(
        _env_file=None,
        mode=Mode.FAKE,
        call_channel=CallChannel.PHONE,
        event_date=date(2026, 12, 20),
    )
    return build_hackpilot(
        settings,
        notifier=RecordingNotifier(),
        scheduler=ManualScheduler(),
        promotion_scheduler=ManualScheduler(),
        promotion_export_dir=tmp_path,
    )


@pytest.fixture
def client(hp: HackPilot) -> Iterator[TestClient]:
    with TestClient(create_app(hp)) as c:
        yield c


def event_body() -> dict[str, object]:
    today = date.today()
    return {
        "name": "HackPilot Hyderabad",
        "start_date": (today + timedelta(days=40)).isoformat(),
        "end_date": (today + timedelta(days=41)).isoformat(),
        "venue": "T-Hub",
        "city": "Hyderabad",
        "registration_deadline": (today + timedelta(days=35)).isoformat(),
        "tracks": ["AI/ML", "Web3"],
    }


def test_promotion_end_to_end(client: TestClient, tmp_path: Path) -> None:
    plan = client.post("/promotion/plan", json=event_body()).json()
    assert plan["timeline_source"] == "template"  # FakeLLM never returns JSON
    posts = plan["posts"]
    assert len(posts) >= 12 and {p["status"] for p in posts} == {"PROPOSED"}
    pending = client.get("/proposals", params={"status": "PENDING"}).json()
    assert {p["kind"] for p in pending} == {"promotion.publish_post"}

    insta = next(p for p in posts if p["channel"] == "instagram" and p["poster"])
    poster = client.get(insta["poster"])
    assert poster.status_code == 200 and poster.content.startswith(b"\x89PNG")

    # Not approved yet: cannot publish.
    assert client.post(f"/promotion/posts/{insta['post_id']}/publish-now").status_code == 409
    done = client.post(f"/proposals/{insta['proposal_id']}/approve", json={"by": "asha"}).json()
    assert done["status"] == "EXECUTED" and done["result"].startswith("scheduled for")
    published = client.post(f"/promotion/posts/{insta['post_id']}/publish-now").json()
    assert published["status"] == "PUBLISHED" and published["receipt"].startswith("exported:")
    assert (tmp_path / published["receipt"].split(":", 1)[1]).exists()

    telegram = next(p for p in posts if p["channel"] == "telegram")
    client.post(f"/proposals/{telegram['proposal_id']}/reject", json={"by": "asha"})
    listed = {p["post_id"]: p for p in client.get("/promotion/posts").json()}
    assert listed[telegram["post_id"]]["status"] == "REJECTED"
    assert client.post("/promotion/posts/NOPE/publish-now").status_code == 404
    assert client.get("/promotion/posts/NOPE/poster").status_code == 404
    assert client.get(f"/promotion/posts/{telegram['post_id']}/poster").status_code == 404

    client.post("/registration/ingest-form")  # synthetic sign-ups with UTM sources
    perf = {r["channel"]: r for r in client.get("/promotion/performance").json()}
    assert perf["instagram"]["posts"] == 1 and perf["instagram"]["signups"] > 0
    review = client.post("/promotion/strategy-review").json()
    assert review["source"] == "rules" and review["proposal_ids"]
    assert review["adjustments"][0] == {
        "action": "add_post",
        "channel": "instagram",
        "reason": review["adjustments"][0]["reason"],
    }


def test_invalid_event_is_refused(client: TestClient) -> None:
    body = event_body() | {"registration_deadline": "2099-01-01"}
    response = client.post("/promotion/plan", json=body)
    assert response.status_code == 422 and "deadline" in response.json()["detail"]
