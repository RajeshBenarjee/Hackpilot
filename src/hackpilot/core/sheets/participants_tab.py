"""Shared-data contract for the ``Participants`` tab (written by registration).

Other features may read only the columns listed here, and never contact
details: promotion counts sign-ups per ``source`` over ``created_at``.
"""

PARTICIPANTS_SOURCE_COLUMN = "source"
# ISO 8601 with offset (e.g. 2026-11-01T10:00:00+05:30); blank when unknown.
PARTICIPANTS_CREATED_AT_COLUMN = "created_at"
PARTICIPANTS_SHARED_COLUMNS: tuple[str, ...] = (
    PARTICIPANTS_SOURCE_COLUMN,
    PARTICIPANTS_CREATED_AT_COLUMN,
)
