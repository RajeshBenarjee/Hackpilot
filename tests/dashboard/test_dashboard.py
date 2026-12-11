import types
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

import hackpilot.dashboard.client as client_module
from hackpilot.app import AppSettings, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.config import Mode
from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.dashboard.client import ApiError, HackPilotClient
from tests.fakes import ManualScheduler, RecordingNotifier

SCRIPT = PROJECT_ROOT / "src" / "hackpilot" / "dashboard" / "app.py"


def mock_client(handler: Any) -> HackPilotClient:
    return HackPilotClient(
        "http://api",
        organizer_key=SecretStr("org-key"),
        arrival_secret=SecretStr("arr-key"),
        client=httpx.Client(base_url="http://api", transport=httpx.MockTransport(handler)),
    )


def test_client_sends_the_right_secret_to_each_api() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[] if request.url.path != "/analytics/summary" else {})

    api = mock_client(handle)
    api.summary()
    api.arrival_statuses()
    api.proposals("PENDING")
    assert seen[0].headers["x-organizer-key"] == "org-key"
    assert "x-vapi-secret" not in seen[0].headers
    assert seen[1].headers["x-vapi-secret"] == "arr-key"
    assert seen[2].url.params["status"] == "PENDING"


def test_client_turns_failures_into_api_errors() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/registration/report":
            return httpx.Response(500, text="boom")
        return httpx.Response(401, json={"detail": "Organizer key missing or invalid"})

    api = mock_client(refuse)
    with pytest.raises(ApiError, match="401: Organizer key"):
        api.summary()
    with pytest.raises(ApiError, match="500: boom"):
        api.report()

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ApiError, match="Cannot reach"):
        mock_client(down).ingest_form()


@pytest.fixture
def fake_api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    """Point the dashboard's HTTP client at an in-process fake-mode HackPilot."""
    settings = AppSettings(
        _env_file=None,
        mode=Mode.FAKE,
        call_channel=CallChannel.PHONE,
        event_date=date(2026, 12, 20),
    )
    hp = build_hackpilot(
        settings,
        notifier=RecordingNotifier(),
        scheduler=ManualScheduler(),
        promotion_scheduler=ManualScheduler(),
        promotion_export_dir=tmp_path,
        artifacts_dir=tmp_path,
        postevent_scheduler=ManualScheduler(),
    )
    with TestClient(create_app(hp)) as api:
        fake_httpx = types.SimpleNamespace(Client=lambda **_: api, HTTPError=httpx.HTTPError)
        monkeypatch.setattr(client_module, "httpx", fake_httpx)
        for name in ("ORGANIZER_API_KEY", "DASHBOARD_ARRIVAL_SECRET"):
            monkeypatch.delenv(name, raising=False)
        yield api


def test_dashboard_renders_with_data(fake_api: TestClient) -> None:
    fake_api.post("/registration/ingest-form")
    at = AppTest.from_file(str(SCRIPT), default_timeout=30).run()
    assert not at.exception
    assert [m.value for m in at.metric][:2] == ["100", "25"]
    assert len(at.tabs) == 10
    warnings = [w.value for w in at.warning]
    assert any("Team T007" in w and "no leader" in w for w in warnings)
    assert any("Team T013" in w and "2 leaders" in w for w in warnings)
    assert any("23 leader(s) are not registered" in w for w in warnings)  # phone channel


def test_dashboard_promotion_tab(fake_api: TestClient) -> None:
    at = AppTest.from_file(str(SCRIPT), default_timeout=60).run()
    (create,) = [b for b in at.button if b.label.startswith("Create plan")]
    create.click().run()
    assert not at.exception
    assert any("posts (timeline from template)" in s.value for s in at.success)
    pending = fake_api.get("/proposals", params={"status": "PENDING"}).json()
    first = next(p for p in pending if p["kind"] == "promotion.publish_post")
    fake_api.post(f"/proposals/{first['id']}/approve", json={"by": "t"})
    at.run()
    (publish,) = [b for b in at.button if b.label == "Publish now"]
    publish.click().run()
    assert not at.exception and any("PUBLISHED" in s.value for s in at.success)
    (review,) = [b for b in at.button if b.label.startswith("Run strategy review")]
    review.click().run()
    assert any("adjustment(s) from" in i.value for i in at.info)


def test_dashboard_logistics_tab(fake_api: TestClient) -> None:
    fake_api.post("/registration/ingest-form")
    at = AppTest.from_file(str(SCRIPT), default_timeout=60).run()
    assert any("No approved room plan yet" in c.value for c in at.caption)
    for label in ("Plan rooms", "Plan pickups"):
        (button,) = [b for b in at.button if b.label.startswith(label)]
        button.click().run()
        assert not at.exception
    assert sum("PENDING" in i.value for i in at.info) == 1
    for p in fake_api.get("/proposals", params={"status": "PENDING"}).json():
        fake_api.post(f"/proposals/{p['id']}/approve", json={"by": "t"})
    at.run()
    assert not at.exception
    warnings = [w.value for w in at.warning]
    assert sum("no female bed left" in w for w in warnings) == 3
    assert len(at.dataframe) >= 2


def test_dashboard_judging_tab(fake_api: TestClient) -> None:
    fake_api.post("/registration/ingest-form")
    at = AppTest.from_file(str(SCRIPT), default_timeout=90).run()
    assert any("No approved panel plan yet" in c.value for c in at.caption)
    (plan,) = [b for b in at.button if b.label.startswith("Plan panels")]
    plan.click().run()
    assert not at.exception
    for p in fake_api.get("/proposals", params={"status": "PENDING"}).json():
        fake_api.post(f"/proposals/{p['id']}/approve", json={"by": "t"})
    at.run()
    (simulate,) = [b for b in at.button if b.label.startswith("Simulate judges")]
    simulate.click().run()
    assert not at.exception and any("100 scores submitted" in i.value for i in at.info)
    assert not any("is shared by" in w.value for w in at.warning)  # no ties left
    at.selectbox[0].select("AI/ML").run()
    assert not at.exception
    (publish,) = [b for b in at.button if b.label.startswith("Publish results")]
    publish.click().run()
    assert any("Winner" in i.value for i in at.info)


def test_dashboard_post_event_tab(fake_api: TestClient) -> None:
    fake_api.post("/registration/ingest-form")
    at = AppTest.from_file(str(SCRIPT), default_timeout=90).run()
    assert not at.exception
    assert any(m.label == "NPS" for m in at.metric)
    for label in ("Send certificates", "Remind non-responders", "Purge raw"):
        (button,) = [b for b in at.button if b.label.startswith(label)]
        button.click().run()
        assert not at.exception
    kinds = {p["kind"] for p in fake_api.get("/proposals", params={"status": "PENDING"}).json()}
    assert kinds >= {
        "postevent.certificates",
        "postevent.feedback_reminders",
        "registration.purge_raw",
    }
    (build,) = [b for b in at.button if b.label.startswith("Build final report")]
    build.click().run()
    assert any("final_report.pdf" in s.value for s in at.success)


def test_dashboard_lifecycle_tab_runs_every_step_with_manual_approvals(
    fake_api: TestClient,
) -> None:
    at = AppTest.from_file(str(SCRIPT), default_timeout=120).run()
    for key in (
        "ingest",
        "rooms",
        "pickups",
        "calls",
        "panels",
        "simulate",
        "publish",
        "certificates",
        "report",
        "purge",
    ):
        at.button(key=f"life-{key}").click().run()
        assert not at.exception, key
        for p in fake_api.get("/proposals", params={"status": "PENDING"}).json():
            fake_api.post(f"/proposals/{p['id']}/approve", json={"by": "t"})
    at.run()
    done = [m.value for m in at.markdown if "_done_" in m.value]
    assert len(done) == 6  # every proposal-backed step
    assert fake_api.post("/registration/ingest-form").status_code == 409  # purged


def test_dashboard_invite_button_creates_a_proposal(fake_api: TestClient) -> None:
    fake_api.post("/registration/ingest-form")
    at = AppTest.from_file(str(SCRIPT), default_timeout=30).run()
    (invite,) = [b for b in at.button if b.label.startswith("Send registration invite")]
    invite.click().run()
    assert not at.exception
    pending = fake_api.get("/proposals", params={"status": "PENDING"}).json()
    assert [p["kind"] for p in pending] == ["arrival.bot_invite"]


def test_dashboard_renders_before_any_data(fake_api: TestClient) -> None:
    at = AppTest.from_file(str(SCRIPT), default_timeout=30).run()
    assert not at.exception
    assert [m.value for m in at.metric][:2] == ["0", "0"]


def test_dashboard_sidebar_actions(fake_api: TestClient) -> None:
    at = AppTest.from_file(str(SCRIPT), default_timeout=30).run()
    at.sidebar.button[0].click().run()  # pull form responses
    assert not at.exception
    assert "111 new rows" in at.sidebar.success[0].value
    at.sidebar.button[-1].click().run()  # sync leaders
    assert "0 added" in at.sidebar.success[0].value


def test_dashboard_shows_api_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DASHBOARD_API_URL", "http://127.0.0.1:9")  # nothing listens here
    at = AppTest.from_file(str(SCRIPT), default_timeout=30).run()
    assert not at.exception
    assert "Cannot reach the API" in at.error[0].value
