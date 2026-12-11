import pytest

from hackpilot.arrival.adapters.in_memory_link_tokens import InMemoryLinkTokenStore
from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.adapters.telegram.link_call_provider import TelegramLinkCallProvider
from hackpilot.arrival.adapters.vapi.report_parser import ReportParseError, VapiReportParser
from hackpilot.arrival.domain import CallOutcome, CallResult, EscalationPolicy, TravelStatus
from hackpilot.arrival.ports import LinkTokenError
from hackpilot.arrival.services import (
    CallCampaignService,
    CallResultHandler,
    TalkSessionService,
    TalkUnavailableError,
)
from tests.fakes import FakeTelegramBot, ManualScheduler, RecordingNotifier, make_leader
from tests.vapi_payloads import end_of_call_report

WINDOW, GRACE = 600.0, 900.0


class Rig:
    def __init__(self) -> None:
        self.repo = InMemoryRepository([make_leader("L001", chat_id="555")])
        self.bot = FakeTelegramBot()
        self.tokens = InMemoryLinkTokenStore(1800)
        self.scheduler = ManualScheduler()
        self.notifier = RecordingNotifier()
        provider = TelegramLinkCallProvider(self.bot, self.tokens, "https://x.trycloudflare.com")
        handler = CallResultHandler(self.repo, self.notifier, EscalationPolicy(max_attempts=2))
        self.campaign = CallCampaignService(
            self.repo,
            provider,
            handler,
            self.scheduler,
            retry_delay_seconds=0,
            call_timeout_seconds=WINDOW,
            in_progress_grace_seconds=GRACE,
        )
        self.talk = TalkSessionService(self.tokens, self.repo, self.campaign)
        self.parser = VapiReportParser(self.campaign.row_for_call)

    def token(self, index: int = -1) -> str:
        return self.bot.link_urls()[index].rsplit("/", 1)[1]

    def status(self) -> TravelStatus:
        return self.repo.get("L001").status


def answered(attempt_id: str) -> CallResult:
    return CallResult("L001", CallOutcome.ANSWERED, reached=True, call_id=attempt_id)


def test_check_and_claim_do_not_consume_but_started_does() -> None:
    rig = Rig()
    rig.campaign.start()
    token = rig.token()
    session = rig.talk.check(token)
    assert rig.talk.claim(token) == rig.talk.claim(token) == session
    rig.talk.started(token)
    with pytest.raises(LinkTokenError):
        rig.talk.claim(token)


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (TravelStatus.CONFIRMED, "done"),
        (TravelStatus.DELAYED, "done"),
        (TravelStatus.ESCALATED, "escalated"),
        (TravelStatus.PENDING, "not_waiting"),
    ],
)
def test_final_states_refuse_talk(status: TravelStatus, reason: str) -> None:
    rig = Rig()
    rig.campaign.start()
    rig.repo.update(make_leader("L001", chat_id="555", status=status))
    with pytest.raises(TalkUnavailableError) as info:
        rig.talk.check(rig.token())
    assert info.value.reason == reason


def test_answer_on_first_link_after_reminder_still_counts() -> None:
    rig = Rig()
    rig.campaign.start()
    first_attempt = rig.talk.check(rig.token(0)).attempt_id
    rig.scheduler.advance(WINDOW)  # no call -> reminder (attempt 2) sent
    assert len(rig.bot.link_urls()) == 2 and "Reminder" in rig.bot.sent[1][1]
    assert rig.status() is TravelStatus.CALLING
    decision = rig.campaign.handle_result(answered(first_attempt))  # late, from link 1
    assert decision is not None and rig.status() is TravelStatus.CONFIRMED
    rig.scheduler.advance(10 * WINDOW)
    assert rig.status() is TravelStatus.CONFIRMED and rig.notifier.organizer == []


def test_stale_unanswered_report_for_old_link_is_ignored() -> None:
    rig = Rig()
    rig.campaign.start()
    first_attempt = rig.talk.check(rig.token(0)).attempt_id
    rig.scheduler.advance(WINDOW)
    stale = CallResult("L001", CallOutcome.NO_ANSWER, call_id=first_attempt)
    assert rig.campaign.handle_result(stale) is None


def test_call_in_progress_at_deadline_defers_escalation_once() -> None:
    rig = Rig()
    rig.campaign.start()
    rig.scheduler.advance(WINDOW)  # reminder
    token = rig.token()
    attempt = rig.talk.check(token).attempt_id
    rig.scheduler.advance(WINDOW - 60)
    rig.talk.started(token)  # leader starts talking 1 min before the deadline
    rig.scheduler.advance(60)
    assert rig.status() is TravelStatus.CALLING and rig.notifier.organizer == []
    rig.campaign.handle_result(answered(attempt))
    assert rig.status() is TravelStatus.CONFIRMED


def test_in_progress_call_with_lost_report_escalates_after_grace() -> None:
    rig = Rig()
    rig.campaign.start()
    rig.scheduler.advance(WINDOW)
    rig.talk.started(rig.token())
    rig.scheduler.advance(WINDOW)
    assert rig.status() is TravelStatus.CALLING
    rig.scheduler.advance(GRACE)
    assert rig.status() is TravelStatus.ESCALATED and len(rig.notifier.organizer) == 1


def test_mark_in_progress_unknown_call() -> None:
    assert Rig().campaign.mark_in_progress("att_unknown") is False


def test_parser_resolves_row_from_attempt_and_ignores_forged_row_id() -> None:
    rig = Rig()
    rig.campaign.start()
    attempt = rig.talk.check(rig.token()).attempt_id
    payload = end_of_call_report(row_id="L999", result={"reached": True})
    payload["message"]["artifact"]["variableValues"]["attempt_id"] = attempt
    result = rig.parser.parse(payload)
    assert (result.row_id, result.call_id) == ("L001", attempt)


def test_parser_rejects_unknown_attempt() -> None:
    payload = end_of_call_report(row_id="L001", result={"reached": True})
    payload["message"]["artifact"]["variableValues"]["attempt_id"] = "att_forged"
    with pytest.raises(ReportParseError, match="Unknown attempt"):
        Rig().parser.parse(payload)


def test_parser_reads_attempt_from_call_overrides() -> None:
    rig = Rig()
    rig.campaign.start()
    attempt = rig.talk.check(rig.token()).attempt_id
    payload = end_of_call_report(row_id=None, call_id="vapi-web-1", result={"reached": True})
    payload["message"]["call"]["assistantOverrides"] = {"variableValues": {"attempt_id": attempt}}
    assert rig.parser.parse(payload).call_id == attempt
