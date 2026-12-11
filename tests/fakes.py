"""Test doubles shared across test modules."""

import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from hackpilot.arrival.adapters.sheet_mapper import leader_to_row
from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.domain import TeamLeader, TravelMode, TravelStatus
from hackpilot.arrival.ports import Notifier, NotifierError, Scheduler

IST = ZoneInfo("Asia/Kolkata")
FIXED_NOW = datetime(2026, 12, 20, 8, 0, tzinfo=IST)


def make_leader(row_id: str = "L001", **overrides: Any) -> TeamLeader:
    values: dict[str, Any] = {
        "row_id": row_id,
        "name": f"Leader {row_id}",
        "phone": f"90000000{row_id[-2:]}",
        "group_name": "Group A",
        "mode": TravelMode.TRAIN,
        "station": "Test Junction",
        "expected_arrival": datetime(2026, 12, 20, 9, 30, tzinfo=IST),
        "coordinator": "Coordinator One",
        "status": TravelStatus.PENDING,
    }
    values.update(overrides)
    return TeamLeader(**values)


class FakeWorksheet:
    """In-memory stand-in for ``gspread.Worksheet`` (get_all_values + update)."""

    _RANGE = re.compile(r"^A(\d+):([A-Z]+)(\d+)$")

    def __init__(self, values: list[list[str]]) -> None:
        self.values = [list(row) for row in values]
        self.updates: list[dict[str, Any]] = []
        self.fail_reads = False
        self.fail_writes = False

    @classmethod
    def from_leaders(cls, leaders: list[TeamLeader]) -> "FakeWorksheet":
        rows = [list(SHEET_COLUMNS)]
        rows += [list(leader_to_row(leader, FIXED_NOW).values()) for leader in leaders]
        return cls(rows)

    def get_all_values(self) -> list[list[str]]:
        if self.fail_reads:
            raise ConnectionError("network down")
        return [list(row) for row in self.values]

    def update(self, *, range_name: str, values: list[list[str]], value_input_option: str) -> Any:
        if self.fail_writes:
            raise ConnectionError("network down")
        self.updates.append(
            {"range_name": range_name, "values": values, "value_input_option": value_input_option}
        )
        match = self._RANGE.match(range_name)
        assert match and match.group(1) == match.group(3), f"unexpected range {range_name}"
        self.values[int(match.group(1)) - 1] = list(values[0])
        return {}


class ManualScheduler(Scheduler):
    """Scheduler on a virtual clock: jobs run only when the test calls ``advance``."""

    def __init__(self) -> None:
        self.now = 0.0
        self._seq = 0
        self.jobs: list[tuple[float, int, str, Any]] = []

    def schedule_retry(self, row_id: str, delay_seconds: float, job: Any) -> None:
        self._seq += 1
        self.jobs.append((self.now + delay_seconds, self._seq, row_id, job))

    def advance(self, seconds: float) -> None:
        target = self.now + seconds
        while True:
            due = sorted(j for j in self.jobs if j[0] <= target)
            if not due:
                break
            job = due[0]
            self.jobs.remove(job)
            self.now = job[0]
            job[3](job[2])
        self.now = target

    def delays(self) -> list[float]:
        return sorted(j[0] - self.now for j in self.jobs)

    def shutdown(self) -> None:
        self.jobs.clear()


class RecordingNotifier(Notifier):
    def __init__(self) -> None:
        self.coordinator: list[tuple[str, str]] = []
        self.organizer: list[str] = []
        self.fail = False

    def notify_coordinator(self, coordinator: str, message: str) -> None:
        if self.fail:
            raise NotifierError("down")
        self.coordinator.append((coordinator, message))

    def notify_organizer(self, message: str) -> None:
        if self.fail:
            raise NotifierError("down")
        self.organizer.append(message)


class FakeTelegramBot:
    """Records outgoing messages; serves queued updates. Can be told to fail."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, dict[str, Any] | None]] = []
        self.updates: list[dict[str, Any]] = []
        self.fail = False
        self.offsets: list[int | None] = []

    def send_message(
        self, chat_id: str, text: str, reply_markup: dict[str, Any] | None = None
    ) -> None:
        if self.fail:
            from hackpilot.core.telegram.bot_api import TelegramApiError

            raise TelegramApiError("Telegram returned 403: Forbidden: bot was blocked")
        self.sent.append((chat_id, text, reply_markup))

    def get_updates(self, offset: int | None, timeout_seconds: int) -> list[dict[str, Any]]:
        self.offsets.append(offset)
        batch, self.updates = self.updates, []
        return batch

    def link_urls(self, chat_id: str | None = None) -> list[str]:
        return [
            button["url"]
            for cid, _, markup in self.sent
            if markup and (chat_id is None or cid == chat_id)
            for row in markup.get("inline_keyboard", [])
            for button in row
        ]


def private_message(user_id: int, **fields: Any) -> dict[str, Any]:
    return {
        "chat": {"id": user_id, "type": "private"},
        "from": {"id": user_id, "is_bot": False, "first_name": "T"},
        **fields,
    }
