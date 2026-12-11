"""Prizes from standings (already tie-broken). A rank still shared after every
tie-break shares its prize."""

from collections.abc import Sequence

from hackpilot.core.sheets.leaderboard_tab import (
    AWARD_BEST_TRACK_PREFIX,
    AWARD_FIRST_RUNNER_UP,
    AWARD_SECOND_RUNNER_UP,
    AWARD_WINNER,
)
from hackpilot.judging.domain.entities import Standing

PODIUM = {1: AWARD_WINNER, 2: AWARD_FIRST_RUNNER_UP, 3: AWARD_SECOND_RUNNER_UP}


def awards(overall: Sequence[Standing]) -> list[tuple[Standing, str]]:
    """Podium by overall rank; then "Best in <track>" for each track's top team(s)
    that are not on the podium."""
    found = {s.team_id: PODIUM.get(s.rank, "") for s in overall}
    for track in sorted({s.track for s in overall}):
        mine = [s for s in overall if s.track == track]
        best = [s for s in mine if s.rank == mine[0].rank]  # >1 only for a shared rank
        if any(found[s.team_id] for s in best):
            continue  # the track's best team is already on the podium
        for s in best:
            found[s.team_id] = AWARD_BEST_TRACK_PREFIX + track
    return [(s, found[s.team_id]) for s in overall]
