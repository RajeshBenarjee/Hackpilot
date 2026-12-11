"""Shared-data contract for the ``Teams`` tab (written by registration).

Logistics, judging and post-event read these columns; registration owns the tab.
"""

TEAMS_COLUMNS: tuple[str, ...] = (
    "team_id",
    "name",
    "leader_participant_id",
    "track",
    "college",
    "size",
)
