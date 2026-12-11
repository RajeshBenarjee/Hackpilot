from hackpilot.arrival.adapters.in_memory_repository import InMemoryRepository
from hackpilot.arrival.services import LeaderRegistrationService
from hackpilot.arrival.services.invites import BotInviteService
from tests.fakes import RecordingNotifier, make_leader


def rig() -> tuple[InMemoryRepository, RecordingNotifier, BotInviteService]:
    repo = InMemoryRepository(
        [
            make_leader("L001", chat_id="555"),
            make_leader("L002", phone="9000000002", coordinator="Coord B"),
            make_leader("L003", phone="9876543210", coordinator=""),
        ]
    )
    notifier = RecordingNotifier()
    return repo, notifier, BotInviteService(repo, notifier, "https://t.me/hackbot")


def test_proposal_lists_only_unregistered_leaders_without_phone_numbers() -> None:
    _repo, _notifier, invites = rig()
    assert [x.row_id for x in invites.unregistered()] == ["L002", "L003"]
    draft = invites.proposal()
    assert draft is not None
    title, payload, summary = draft
    assert payload == {"row_ids": ["L002", "L003"]}
    assert "2 leader" in title and "https://t.me/hackbot" in summary
    assert "9876543210" not in f"{title}{payload}{summary}"


def test_execute_goes_to_coordinator_or_organizer_and_skips_registered() -> None:
    repo, notifier, invites = rig()
    result = invites.execute({"row_ids": ["L001", "L002", "L003", "GONE"]})
    assert result == "2 invite(s) sent, 2 skipped (already registered or removed)"
    ((coordinator, message),) = notifier.coordinator
    assert coordinator == "Coord B" and "https://t.me/hackbot" in message
    (organizer_message,) = notifier.organizer
    assert "Leader L003" in organizer_message and "******3210" in organizer_message
    assert "9876543210" not in organizer_message


def test_nothing_to_propose_when_everyone_is_registered() -> None:
    repo, _notifier, invites = rig()
    assert LeaderRegistrationService(repo).register_console_chats() == ["L002", "L003"]
    assert repo.get("L002").chat_id == "console-L002"
    assert repo.get("L001").chat_id == "555"  # existing chats are kept
    assert LeaderRegistrationService(repo).register_console_chats() == []
    assert invites.proposal() is None


def test_invite_without_bot_username_still_explains_what_to_do() -> None:
    repo, notifier, _ = rig()
    BotInviteService(repo, notifier, "").execute({"row_ids": ["L002"]})
    assert "the event Telegram bot" in notifier.coordinator[0][1]
