"""Single source of truth for the Google Sheet layout.

Used by the Data Designer export (Phase 2) and the Sheet repository (Phase 3),
so the two can never drift apart.

``expected_arrival`` and ``last_updated`` are stored as naive
``YYYY-MM-DD HH:MM`` strings and interpreted in :data:`SHEET_TIMEZONE`.
``reached`` is stored as ``"yes"`` / ``"no"``.
"""

SHEET_TIMEZONE = "Asia/Kolkata"
DATETIME_FORMAT = "%Y-%m-%d %H:%M"
YES = "yes"
NO = "no"

# Sheet column -> TeamLeader attribute (None = Sheet-only bookkeeping column).
COLUMN_TO_FIELD: dict[str, str | None] = {
    "row_id": "row_id",
    "leader_name": "name",
    "phone": "phone",
    "group_name": "group_name",
    "mode": "mode",
    "station": "station",
    "expected_arrival": "expected_arrival",
    "coordinator": "coordinator",
    "status": "status",
    "reached": "reached",
    "attempts": "attempts",
    "eta": "eta",
    "delay_minutes": "delay_minutes",
    "notes": "notes",
    "last_updated": None,
    "leader_chat_id": "chat_id",
}

SHEET_COLUMNS: tuple[str, ...] = tuple(COLUMN_TO_FIELD)
