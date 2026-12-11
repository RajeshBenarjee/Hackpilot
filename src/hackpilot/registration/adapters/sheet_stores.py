"""Sheet-backed registration stores. In fake mode they run on an in-memory spreadsheet."""

import threading
from collections.abc import Sequence

from hackpilot.core.phone import normalize_phone
from hackpilot.core.sheets.leaders_tab import (
    INITIAL_VALUES,
    LEADERS_COLUMNS,
    OWNER_COLUMN,
    REGISTRATION_OWNER,
)
from hackpilot.core.sheets.spreadsheet import Spreadsheet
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
from hackpilot.registration.domain import FormNotLinkedError, Participant, RawRegistration, Team
from hackpilot.registration.domain.leaders import LeaderRow
from hackpilot.registration.domain.upload import content_ids
from hackpilot.registration.ports import (
    BoardSyncResult,
    FormResponseSource,
    LeaderBoard,
    ParticipantStore,
    RawRegistrationStore,
)

RAW_META_COLUMNS = ("raw_id", "origin", "received_at")
# The single row left after a purge (marks registration as closed).
PURGED_ORIGIN = "purged"
FORM_TIMESTAMP_COLUMN = "Timestamp"


class SheetRawRegistrationStore(RawRegistrationStore):
    """``RawRegistrations`` tab: three bookkeeping columns, then every source column as-is."""

    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, RAW_META_COLUMNS)
        self._lock = threading.Lock()

    def list_raw(self) -> list[RawRegistration]:
        found = []
        for record in self._table.records():
            if record.get("origin") == PURGED_ORIGIN:
                continue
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

    def purge(self, at: str) -> int:
        with self._lock:
            count = sum(1 for r in self._table.records() if r.get("origin") != PURGED_ORIGIN)
            self._table.replace_all(
                [{"raw_id": "PURGED", "origin": PURGED_ORIGIN, "received_at": at}]
            )
            return count

    def purged_at(self) -> str:
        for record in self._table.records():
            if record.get("origin") == PURGED_ORIGIN:
                return record.get("received_at", "")
        return ""


class SheetFormSource(FormResponseSource):
    """A Google Form response tab. Raw ids hash each row's content, so sorting or
    filtering the tab never makes old answers look new."""

    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, ())

    def fetch(self) -> list[RawRegistration]:
        records = [record for _sheet_row, record in self._table.rows()]
        return [
            RawRegistration(
                raw_id=raw_id,
                origin="form",
                received_at=record.get(FORM_TIMESTAMP_COLUMN, ""),
                data=record,
            )
            for raw_id, record in zip(content_ids("F", records), records, strict=True)
        ]


class LinkedFormSource(FormResponseSource):
    """Live mode: the response tab of a Google Form linked to the Sheet.

    The tab is looked up on every fetch and never created: if HackPilot made an empty
    "Form Responses 1" first, linking a Form would name its tab "Form Responses 2".
    """

    def __init__(self, spreadsheet: Spreadsheet, title: str) -> None:
        self._spreadsheet = spreadsheet
        self._title = title

    def fetch(self) -> list[RawRegistration]:
        titles = self._spreadsheet.titles()
        if self._title not in titles:
            others = [t for t in titles if t.lower().startswith("form responses")]
            hint = (
                f" The Sheet has {', '.join(repr(t) for t in others)}: "
                "set FORM_RESPONSES_TAB to that name."
                if others
                else " Link the Google Form to this Sheet (Form > Responses > Link to Sheets)."
            )
            raise FormNotLinkedError(f"No tab {self._title!r} in the Sheet yet.{hint}")
        return SheetFormSource(self._spreadsheet.worksheet(self._title)).fetch()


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

    Rows it created (``managed_by = registration``): only the registration-owned
    cells that changed are written, one range per contiguous run, so arrival's
    status/attempts/chat id and a human-assigned coordinator are never
    overwritten. New rows are appended with the contract's initial values.

    Any other row (typed in by an organizer, left by an older tool) is never
    touched; if one already uses a team's row_id or its leader's phone, that
    team is reported as a conflict instead of being written twice.
    """

    def __init__(self, worksheet: Worksheet) -> None:
        self._table = SheetTable(worksheet, (*LEADERS_COLUMNS, OWNER_COLUMN))
        self._lock = threading.Lock()

    def upsert(self, rows: Sequence[LeaderRow]) -> BoardSyncResult:
        with self._lock:
            header = self._table.ensure_header()
            existing: dict[str, tuple[int, dict[str, str]]] = {}
            foreign_phones: dict[str, str] = {}
            for sheet_row, record in self._table.rows():
                row_id = record.get("row_id", "").strip()
                existing.setdefault(row_id, (sheet_row, record))
                if record.get(OWNER_COLUMN, "").strip() != REGISTRATION_OWNER:
                    phone = normalize_phone(record.get("phone", ""))
                    if phone:
                        foreign_phones.setdefault(phone, row_id or f"sheet row {sheet_row}")
            inserted: list[dict[str, str]] = []
            conflicts: list[tuple[str, str]] = []
            updated = unchanged = writes = 0
            for row in rows:
                cells = row.cells()
                if row.row_id not in existing:
                    other = foreign_phones.get(row.phone)
                    if other is not None:
                        conflicts.append(
                            (row.row_id, f"leader is already on the tab as {other} (not ours)")
                        )
                        continue
                    owner = {OWNER_COLUMN: REGISTRATION_OWNER}
                    inserted.append({"row_id": row.row_id} | INITIAL_VALUES | cells | owner)
                    continue
                sheet_row, record = existing[row.row_id]
                if record.get(OWNER_COLUMN, "").strip() != REGISTRATION_OWNER:
                    conflicts.append(
                        (row.row_id, f"row {row.row_id} exists and was not created by registration")
                    )
                    continue
                changed = {c: v for c, v in cells.items() if record.get(c, "") != v}
                if not changed:
                    unchanged += 1
                    continue
                writes += self._table.update_cells(sheet_row, header, changed)
                updated += 1
            if inserted:
                self._table.append(inserted)
                writes += 1
            return BoardSyncResult(len(inserted), updated, unchanged, writes, tuple(conflicts))
