"""Shared-data contract for the ``Leaderboard`` tab (written by judging when results
are approved; post-event reads it for winner certificates and the final report)."""

LEADERBOARD_COLUMNS: tuple[str, ...] = (
    "rank",
    "team_id",
    "team_name",
    "track",
    "score",
    "raw_score",
    "tied",
    "award",
    "tie_break",
)
# Empty award = participation only.
AWARD_WINNER = "Winner"
AWARD_FIRST_RUNNER_UP = "1st Runner-up"
AWARD_SECOND_RUNNER_UP = "2nd Runner-up"
AWARD_BEST_TRACK_PREFIX = "Best in "
