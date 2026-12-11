"""Post-event domain and services."""

from pathlib import Path
from typing import Any

import pytest

from hackpilot.core.llm import FakeLLM, LLMPort
from hackpilot.core.mail import OutboxMailer
from hackpilot.core.ports import LLMError
from hackpilot.core.proposals.kinds import PURGE_RAW_REGISTRATIONS
from hackpilot.postevent.domain import (
    FeedbackAnalysis,
    Recipient,
    analyze,
    final_report,
    parse_responses,
    template_summary,
)
from hackpilot.postevent.domain.messages import first_name, reminder_email, thank_you_email
from hackpilot.postevent.ports import CertificateRenderer, PostEventData
from hackpilot.postevent.services import (
    CERTIFICATES_KIND,
    REMINDERS_KIND,
    CertificateService,
    FeedbackService,
    PurgeService,
)
from tests.fakes import ManualScheduler
from tests.logistics.helpers import proposals

HEADER = (
    "Timestamp",
    "Email Address",
    "Overall rating (1-5)",
    "How likely are you to recommend us? (0-10)",
    "What did you like?",
    "What could be better?",
)


def answer(email: str, rating: str, nps: str, liked: str, better: str) -> dict[str, str]:
    return dict(
        zip(HEADER, ("2026-12-22 10:00:00", email, rating, nps, liked, better), strict=True)
    )


ROWS = [
    answer("a@x.org", "5", "10", "The mentors were great", ""),
    answer("b@x.org", "2", "3", "", "Wi-Fi kept dropping"),
    answer("c@x.org", "3", "7", "Loved the food", "Judging felt rushed"),
    answer("d@x.org", "4", "8", "", ""),
    answer("D@x.org", "4", "9", "", ""),  # resubmission: latest wins
    answer("not-an-email", "5", "10", "x", ""),
    answer("e@x.org", "nine", "11", "", ""),
]


def test_parse_and_analyze() -> None:
    responses = parse_responses(ROWS)
    assert len(responses) == 5
    assert [r.tone for r in responses] == ["positive", "negative", "mixed", "blank", "blank"]
    assert responses[3].nps == 9 and responses[4].rating is None and responses[4].nps is None
    a = analyze(responses, invited=10)
    assert (a.average_rating, a.nps, a.promoters, a.passives, a.detractors) == (3.5, 25, 2, 1, 1)
    assert a.response_rate == 0.5 and a.tones == {
        "blank": 2,
        "mixed": 1,
        "negative": 1,
        "positive": 1,
    }
    themes = {t.name: (t.praised, t.criticised) for t in a.themes}
    assert themes == {"Mentors": (1, 0), "Wi-Fi": (0, 1), "Food": (1, 0), "Judging": (0, 1)}
    summary = template_summary(a)
    assert "5 of 10 participants answered (50%)" in summary and "NPS +25" in summary
    assert "People liked: Food, Mentors." in summary and "Fix next time: Judging, Wi-Fi." in summary
    assert "2 responses left both text answers blank." in summary
    empty = analyze([], invited=0)
    assert template_summary(empty) == "No feedback yet." and empty.response_rate == 0.0
    assert empty.nps is None and empty.average_rating is None


def recipient(award: str = "", email: str = "asha@x.org") -> Recipient:
    return Recipient(
        "P1", "Asha Rao", email, "T1", "Byte Ninjas", "AI/ML", "CBIT", award, 1 if award else None
    )


def test_messages_and_report() -> None:
    subject, body = thank_you_email(recipient("Winner"), "HP", "https://f")
    assert subject == "HP: congratulations, Winner!" and "was awarded Winner" in body
    subject, body = thank_you_email(recipient(), "HP", "https://f")
    assert subject == "HP: your certificate" and "AI/ML track" in body and "https://f" in body
    assert "Hi Asha" in reminder_email(recipient(), "HP", "https://f")[1]
    assert first_name("") == "there"
    a = analyze(parse_responses(ROWS), 10)
    report = final_report(
        "HP",
        {"participants": 5, "teams": 2, "colleges": 2, "sources": {"instagram": 3, "unknown": 2}},
        {"CONFIRMED": 1},
        [("logistics.room_plan", "Room allocation", "Saved 4")],
        [
            {
                "team_id": "T1",
                "team_name": "One",
                "track": "AI",
                "score": "1.0",
                "tied": "yes",
                "award": "Winner",
            },
            {"team_id": "T2", "award": ""},
        ],
        a,
    )
    assert "| Winner | One (T1) (tie) | AI | 1.0 |" in report and "| instagram | 3 |" in report
    assert "What to improve:" in report and "Themes:" in report
    bare = final_report(
        "HP",
        {"participants": 0, "teams": 0, "colleges": 0, "sources": {}},
        {},
        [],
        [],
        FeedbackAnalysis(0, 0, None, None, 0, 0, 0),
    )
    assert "Nothing approved yet." in bare and "Results not published yet." in bare
    assert "No feedback yet." in bare


class Data(PostEventData):
    def __init__(self, people: list[Recipient], rows: list[dict[str, str]]) -> None:
        self.people, self.rows = people, rows

    def recipients(self) -> list[Recipient]:
        return self.people

    def feedback_rows(self) -> list[dict[str, str]]:
        return self.rows

    def leaderboard(self) -> list[dict[str, str]]:
        return []

    def registration_stats(self) -> dict[str, Any]:
        return {}

    def arrival_statuses(self) -> dict[str, int]:
        return {}


class Renderer(CertificateRenderer):
    def render(self, recipient: Recipient, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"%PDF-fake")
        return path


def test_certificates_and_reminders(tmp_path: Path) -> None:
    people = [
        recipient("Winner"),
        Recipient("P2", "Ravi", "a@x.org", "T1", "One", "AI", ""),
        Recipient("P3", "No Mail", "", "T1", "One", "AI", ""),
    ]
    service = proposals()
    scheduler = ManualScheduler()
    certs = CertificateService(
        Data(people, ROWS),
        service,
        OutboxMailer(tmp_path / "out"),
        Renderer(),
        scheduler,
        event_name="HP",
        feedback_link="https://f",
        reminder_hours=48,
        output_dir=tmp_path / "c",
    )
    service.register(CERTIFICATES_KIND, certs.execute)
    service.register(REMINDERS_KIND, certs.execute_reminders)
    proposal = certs.propose()
    assert "3 certificates (1 achievement, 2 participation); 2 emails" in proposal.summary
    done = service.approve(proposal.id, "o")
    assert done.result == "Rendered 3 certificates; emailed 2; 1 without a working email"
    assert [p.participant_id for p in certs.non_responders()] == ["P1"]  # P2 answered as a@x.org
    scheduler.advance(48 * 3600)
    assert certs.propose_reminders() is None  # one is already pending
    pending = service.find()[-1]
    assert service.approve(pending.id, "o").result == "Reminded 1 participants"
    everyone = CertificateService(
        Data(people[1:2], ROWS),
        service,
        OutboxMailer(tmp_path / "o2"),
        Renderer(),
        scheduler,
        event_name="HP",
        feedback_link="https://f",
        reminder_hours=48,
        output_dir=tmp_path / "c2",
    )
    assert everyone.propose_reminders() is None  # everyone answered


class Failing(LLMPort):
    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int = 512) -> str:
        raise LLMError("down")


@pytest.mark.parametrize(
    ("llm", "source", "starts"),
    [
        (FakeLLM({"responses": '{"summary": "Great mentors; fix the Wi-Fi."}'}), "llm", "Great"),
        (FakeLLM({"responses": "not json"}), "template", "5 of"),
        (FakeLLM({"responses": '{"other": 1}'}), "template", "5 of"),
        (Failing(), "template", "5 of"),
        (None, "template", "5 of"),
    ],
)
def test_feedback_summary_sources(llm: LLMPort | None, source: str, starts: str) -> None:
    people = [
        recipient(),
        *(Recipient(f"P{i}", "X", f"{i}@x.org", "T", "", "", "") for i in range(9)),
    ]
    result = FeedbackService(Data(people, ROWS), llm).analysis()
    assert result.summary_source == source and result.summary.startswith(starts)
    assert FeedbackService(Data(people, []), llm).analysis().summary == "No feedback yet."


def test_purge_is_a_proposal_for_registration() -> None:
    service = proposals()
    service.register(PURGE_RAW_REGISTRATIONS, lambda payload: "purged")
    proposal = PurgeService(service).propose()
    assert proposal.kind == PURGE_RAW_REGISTRATIONS and "registration closes" in proposal.summary
