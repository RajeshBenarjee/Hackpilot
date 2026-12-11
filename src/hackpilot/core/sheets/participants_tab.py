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

# Logistics, judging and post-event read these too (rooms, pickups, certificates,
# feedback emails). Contact details stay out of logs, proposals and API responses.
PARTICIPANTS_ID_COLUMN = "id"
PARTICIPANTS_OPERATIONS_COLUMNS: tuple[str, ...] = (
    PARTICIPANTS_ID_COLUMN,
    "name",
    "email",
    "gender",
    "team_id",
    "role",
    "college",
    "track",
    "needs_accommodation",
    "arrival_station",
    "arrival_time",
)
# Values as registration writes them.
PARTICIPANT_GENDERS = ("male", "female", "other", "undisclosed")
PARTICIPANT_LEADER_ROLE = "leader"
PARTICIPANT_TRUE = "yes"
