"""Shared-data contract for the ``Leaders`` tab.

Arrival owns the calling columns; registration fills the leader details.
Both features read this module instead of importing each other.
"""

LEADERS_TIMEZONE = "Asia/Kolkata"
# ``expected_arrival`` / ``last_updated``: naive text, interpreted in LEADERS_TIMEZONE.
LEADERS_DATETIME_FORMAT = "%Y-%m-%d %H:%M"

LEADERS_COLUMNS: tuple[str, ...] = (
    "row_id",
    "leader_name",
    "phone",
    "group_name",
    "mode",
    "station",
    "expected_arrival",
    "coordinator",
    "status",
    "reached",
    "attempts",
    "eta",
    "delay_minutes",
    "notes",
    "last_updated",
    "leader_chat_id",
)

# Written by registration's leader sync on every run (key: row_id = team id).
REGISTRATION_OWNED_COLUMNS: tuple[str, ...] = (
    "leader_name",
    "phone",
    "group_name",
    "mode",
    "station",
    "expected_arrival",
)

# Written only when a row is first inserted; afterwards they belong to arrival
# (or to humans, for ``coordinator``).
INITIAL_VALUES: dict[str, str] = {
    "coordinator": "",
    "status": "PENDING",
    "reached": "no",
    "attempts": "0",
}

TRAVEL_MODES = ("train", "bus")

# Ownership. Registration writes REGISTRATION_OWNER here on the rows it inserts and
# afterwards changes only rows carrying it. Rows that people (or other tools) add
# are never updated, overwritten or deleted by the sync. Arrival does not need
# this column (an older 16-column tab keeps working); the app adds it at startup.
OWNER_COLUMN = "managed_by"
REGISTRATION_OWNER = "registration"
