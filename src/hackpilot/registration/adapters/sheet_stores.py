"""Sheet-backed registration stores. In fake mode they run on an in-memory spreadsheet."""

import threading
from collections.abc import Sequence

from hackpilot.core.sheets.leaders_tab import INITIAL_VALUES, LEADERS_COLUMNS
from hackpilot.core.sheets.table import SheetTable
from hackpilot.core.sheets.worksheet import Worksheet
from hackpilot.registration.adapters.records import (
    PARTICIPANT_COLUMNS,
    TEAM_COLUMNS,
    participant_to_record,
    record_to_participant,
    record_to_team,
    team_to_record,
)
from hackpilot.registration.domain import Participant, RawRegistration, Team
from hackpilot.registration.domain.leaders import LeaderRow
from hackpilot.registration.ports import (
    BoardSyncResult,
    FormResponseSource,
    LeaderBoard,
    ParticipantStore,
    RawRegistrationStore,
)

RAW_META_COLUMNS = ("raw_id", "origin", "received_at")
FORM_TIMESTAMP_COLUMN = "Timestamp"


class SheetRawRegistrationStore(RawRegistrationStore):
    """``RawRegistrations`` tab: three bookkeeping columns, then every source column as-is."""

    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, RAW_META_COLUMNS)
        self._lock = threading.Lock()

    def list_raw(self) -> list[RawRegistration]:
        found = []
        for record in self._table.records():
            data = {k: v for k, v in record.items() if k not in RAW_META_COLUMNS and v}
            found.append(
                RawRegistration(
                    raw_id=record.get("raw_id", ""),
                    origin=record.get("origin", ""),
                    received_at=record.get("received_at", ""),
                    data=data,
                )
            )
        return found

    def append_raw(self, rows: Sequence[RawRegistration]) -> int:
        with self._lock:
            known = {r.get("raw_id", "") for r in self._table.records()}
            fresh: list[dict[str, str]] = []
            for row in rows:
                if row.raw_id in known:
                    continue
                known.add(row.raw_id)
                meta = {"raw_id": row.raw_id, "origin": row.origin, "received_at": row.received_at}
                fresh.append(meta | {k: v for k, v in row.data.items() if k not in meta})
            self._table.append(fresh, new_columns=True)
            return len(fresh)


class SheetFormSource(FormResponseSource):
    """A Google Form response tab. Row N gets the stable raw id ``F0000N``."""

    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, ())

    def fetch(self) -> list[RawRegistration]:
        return [
            RawRegistration(
                raw_id=f"F{sheet_row:05d}",
                origin="form",
                received_at=record.get(FORM_TIMESTAMP_COLUMN, ""),
                data=record,
            )
            for sheet_row, record in self._table.rows()
        ]


class SheetParticipantStore(ParticipantStore):
    def __init__(self, participants: Worksheet, teams: Worksheet) -> None:
        self._participants = SheetTable(participants, PARTICIPANT_COLUMNS)
        self._teams = SheetTable(teams, TEAM_COLUMNS)
        self._lock = threading.Lock()

    def save(self, participants: Sequence[Participant], teams: Sequence[Team]) -> None:
        with self._lock:
            self._participants.replace_all([participant_to_record(p) for p in participants])
            self._teams.replace_all([team_to_record(t) for t in teams])

    def participants(self) -> list[Participant]:
        return [record_to_participant(r) for r in self._participants.records()]

    def teams(self) -> list[Team]:
        return [record_to_team(r) for r in self._teams.records()]


class SheetLeaderBoard(LeaderBoard):
    """Registration's view of the shared ``Leaders`` tab.

    Existing rows: only the registration-owned cells that changed are written,
    one range per contiguous run, so arrival's status/attempts/chat id and a
    human-assigned coordinator are never overwritten. New rows are appended
    with the contract's initial values.
    """

    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, LEADERS_COLUMNS)
        self._lock = threading.Lock()

    def upsert(self, rows: Sequence[LeaderRow]) -> BoardSyncResult:
        with self._lock:
            header = self._table.ensure_header()
            existing = {
                record.get("row_id", "").strip(): (sheet_row, record)
                for sheet_row, record in self._table.rows()
            }
            inserted: list[dict[str, str]] = []
            updated = unchanged = writes = 0
            for row in rows:
                cells = row.cells()
                if row.row_id not in existing:
                    inserted.append({"row_id": row.row_id} | INITIAL_VALUES | cells)
                    continue
                sheet_row, record = existing[row.row_id]
                changed = {c: v for c, v in cells.items() if record.get(c, "") != v}
                if not changed:
                    unchanged += 1
                    continue
                writes += self._table.update_cells(sheet_row, header, changed)
                updated += 1
            if inserted:
                self._table.append(inserted)
                writes += 1
            return BoardSyncResult(len(inserted), updated, unchanged, writes)
