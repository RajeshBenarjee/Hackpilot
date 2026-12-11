"""Milestone 5 e2e (fake mode, synthetic event): certificates + personalised emails,
48 h feedback reminders, feedback analysis, final report, raw-data purge."""

from collections.abc import Iterator
from datetime import date
from email import message_from_bytes, policy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hackpilot.app import AppSettings, HackPilot, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.config import Mode
from hackpilot.core.mail import OutboxMailer
from tests.fakes import ManualScheduler, RecordingNotifier


class World:
    def __init__(self, tmp: Path) -> None:
        settings = AppSettings(
            _env_file=None,
            mode=Mode.FAKE,
            call_channel=CallChannel.PHONE,
            event_date=date(2026, 12, 20),
        )
        self.mailer = OutboxMailer(tmp / "outbox")
        self.reminders = ManualScheduler()
        self.tmp = tmp
        self.hp: HackPilot = build_hackpilot(
            settings,
            notifier=RecordingNotifier(),
            scheduler=ManualScheduler(),
            promotion_scheduler=ManualScheduler(),
            postevent_scheduler=self.reminders,
            mailer=self.mailer,
            artifacts_dir=tmp,
        )


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[World, TestClient]]:
    w = World(tmp_path_factory.mktemp("postevent"))
    with TestClient(create_app(w.hp)) as client:
        client.post("/registration/ingest-form")
        yield w, client


def approve(client: TestClient, proposal_id: str) -> dict[str, str]:
    done: dict[str, str] = client.post(
        f"/proposals/{proposal_id}/approve", json={"by": "organizer"}
    ).json()
    return done


def test_post_event_lifecycle(world: tuple[World, TestClient]) -> None:
    w, client = world
    approve(client, client.post("/judging/panels/plan").json()["proposal_id"])
    client.post("/judging/simulate")
    approve(client, client.post("/judging/results/publish").json()["proposal_id"])

    proposal = client.post("/postevent/certificates/send").json()
    assert proposal["status"] == "PENDING" and "100 certificates" in proposal["summary"]
    assert w.mailer.sent == [] or all(e.tag != "certificate" for e in w.mailer.sent)
    done = approve(client, proposal["proposal_id"])
    assert done["status"] == "EXECUTED", done
    assert done["result"] == "Rendered 100 certificates; emailed 100"  # typos were fixed
    certs = [e for e in w.mailer.sent if e.tag == "certificate"]
    winners = [e for e in certs if "was awarded" in e.body]
    assert len(certs) == 100 and winners
    assert all(e.attachments[0].suffix == ".pdf" for e in certs)
    eml = sorted((w.tmp / "outbox").glob("*-certificate.eml"))[0]
    parsed = message_from_bytes(eml.read_bytes(), policy=policy.default)
    assert [a.get_content_type() for a in parsed.iter_attachments()] == ["application/pdf"]
    pdf = client.get("/postevent/certificates/" + certs[0].attachments[0].stem.split("-", 1)[1])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get("/postevent/certificates/nobody").status_code == 404

    # Feedback analysis (synthetic answers: positive, negative, mixed and blank).
    feedback = client.get("/postevent/feedback").json()
    assert feedback["responses"] == 78 and feedback["invited"] == 100
    assert set(feedback["tones"]) == {"positive", "negative", "mixed", "blank"}
    assert feedback["nps"] is not None and feedback["summary_source"] == "template"
    assert any(t["name"] == "Wi-Fi" and t["criticised"] for t in feedback["themes"])
    assert "@" not in str(feedback)

    # 48 h later the reminder is proposed (not sent) for the non-responders.
    assert w.reminders.delays() == [48 * 3600]
    w.reminders.advance(48 * 3600)
    pending = client.get("/proposals", params={"status": "PENDING"}).json()
    reminder = next(p for p in pending if p["kind"] == "postevent.feedback_reminders")
    assert reminder["summary"].startswith("22 participants have not answered")
    assert client.post("/postevent/feedback/reminders").json() is None  # one already pending
    assert approve(client, reminder["id"])["result"] == "Reminded 22 participants"

    # Final report: Markdown + PDF, no contact details.
    paths = client.post("/postevent/report").json()
    text = Path(paths["markdown"]).read_text(encoding="utf-8")
    assert Path(paths["pdf"]).read_bytes().startswith(b"%PDF")
    for heading in (
        "## Registrations",
        "## Arrivals",
        "## What was done",
        "## Results",
        "## Feedback",
    ):
        assert heading in text
    assert "Winner" in text and "NPS" in text and "@" not in text
    assert client.get("/postevent/report").text == text

    # Purge raw registrations: a proposal; afterwards registration is closed.
    purge = client.post("/postevent/purge").json()
    assert purge["kind"] == "registration.purge_raw" and purge["status"] == "PENDING"
    result = approve(client, purge["proposal_id"])
    assert result["result"].startswith("Deleted 111 raw registration rows")
    assert client.post("/registration/ingest-form").status_code == 409
    assert len(client.get("/registration/participants").json()) == 100

    rendered = client.post("/postevent/certificates/render").json()
    assert rendered["rendered"] == 100 and rendered["achievement"] > 0
