"""Score validation, per-judge normalisation and ranking.

Judges differ: a harsh judge's 6 can mean what a lenient judge's 8 means. Each judge's
totals are turned into z-scores (``(total - judge mean) / judge std``); a team's score
is the mean z over its judges, kept at full precision.

Equal scores are separated by a fixed tie-break chain:

1. higher mean per-judge z-score on the main criterion (``JUDGING_MAIN_CRITERION``);
2. more judge agreement: lower standard deviation of the team's per-judge z-scores;
3. earlier submission: the team whose last score arrived first.

Only teams equal on all of these share a rank (standard competition ranking,
"1, 2, 2, 4") and are flagged ``tied``; :func:`tie_action_items` reports them so the
organizers decide (e.g. a jury vote).
"""

import math
import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from hackpilot.judging.domain.entities import (
    CRITERIA,
    SCORE_MAX,
    SCORE_MIN,
    JudgingTeam,
    Score,
    Standing,
)
from hackpilot.judging.domain.exceptions import InvalidScoreError

EPSILON = 1e-9  # float noise below this is not a real difference
TIE_BREAKS = ("main criterion", "judge agreement", "earlier submission")


def validate(criteria: Mapping[str, object]) -> dict[str, int]:
    found: dict[str, int] = {}
    for name in CRITERIA:
        value = criteria.get(name)
        try:
            number = int(str(value))
        except ValueError:
            raise InvalidScoreError(
                f"{name}: a whole number {SCORE_MIN}-{SCORE_MAX} is required"
            ) from None
        if not SCORE_MIN <= number <= SCORE_MAX:
            raise InvalidScoreError(f"{name}: {number} is outside {SCORE_MIN}-{SCORE_MAX}")
        found[name] = number
    unknown = set(criteria) - set(CRITERIA)
    if unknown:
        raise InvalidScoreError(f"Unknown criteria: {', '.join(sorted(unknown))}")
    return found


def _z(values: Mapping[str, float]) -> dict[str, float]:
    mean = statistics.fmean(values.values())
    std = statistics.pstdev(values.values())
    return {key: (v - mean) / std if std > 0 else 0.0 for key, v in values.items()}


def judge_z_scores(
    scores: Sequence[Score], criterion: str | None = None
) -> dict[tuple[str, str], float]:
    """(judge_id, team_id) -> z-score within that judge's own totals (or, with
    ``criterion``, within that judge's scores on that one criterion)."""
    by_judge: dict[str, dict[str, float]] = defaultdict(dict)
    for s in scores:
        value = s.total if criterion is None else float(s.criteria.get(criterion, 0))
        by_judge[s.judge_id][s.team_id] = value
    return {
        (judge_id, team_id): z
        for judge_id, mine in by_judge.items()
        for team_id, z in _z(mine).items()
    }


@dataclass(frozen=True, slots=True)
class _Row:
    team: JudgingTeam
    normalized: float
    main: float
    spread: float
    finished: datetime | None
    raw: float
    judges: int

    def ranking(self) -> tuple[float, float, float]:
        """Higher is better, in tie-break order (submission handled separately)."""
        return (self.normalized, self.main, -self.spread)


def _equal(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=0.0, abs_tol=EPSILON)


def _decider(above: _Row, row: _Row) -> str | None:
    """The tie-break that separates ``row`` from ``above`` ("" if the scores differ;
    None if nothing does)."""
    if not _equal(above.normalized, row.normalized):
        return ""
    if not _equal(above.main, row.main):
        return TIE_BREAKS[0]
    if not _equal(above.spread, row.spread):
        return TIE_BREAKS[1]
    if above.finished != row.finished:
        return TIE_BREAKS[2]
    return None


def _sort_key(row: _Row) -> tuple[float, float, float, float, str]:
    finished = row.finished.timestamp() if row.finished else math.inf
    # Round to EPSILON so float noise cannot reorder teams the tie-breaks treat as equal.
    normalized, main, spread = (round(v / EPSILON) for v in row.ranking())
    return (-normalized, -main, -spread, finished, row.team.team_id)


def standings(
    scores: Sequence[Score],
    teams: Sequence[JudgingTeam],
    *,
    track: str | None = None,
    main_criterion: str = CRITERIA[0],
) -> list[Standing]:
    if main_criterion not in CRITERIA:
        raise ValueError(f"Unknown main criterion {main_criterion!r}")
    z = judge_z_scores(scores)
    z_main = judge_z_scores(scores, main_criterion)
    per_team: dict[str, list[Score]] = defaultdict(list)
    for s in scores:
        per_team[s.team_id].append(s)
    rows = []
    for team in teams:
        mine = per_team.get(team.team_id)
        if not mine or (track is not None and team.track != track):
            continue
        totals = [z[s.judge_id, team.team_id] for s in mine]
        times = [s.submitted_at for s in mine if s.submitted_at is not None]
        rows.append(
            _Row(
                team,
                statistics.fmean(totals),
                statistics.fmean(z_main[s.judge_id, team.team_id] for s in mine),
                statistics.pstdev(totals),
                max(times) if len(times) == len(mine) else None,
                round(statistics.fmean(s.total for s in mine), 2),
                len(mine),
            )
        )
    rows.sort(key=_sort_key)
    deciders = [_decider(rows[i - 1], row) if i else "" for i, row in enumerate(rows)]
    found: list[Standing] = []
    for index, row in enumerate(rows):
        decider = deciders[index]
        shares_above = decider is None
        shares_below = index + 1 < len(rows) and deciders[index + 1] is None
        rank = found[-1].rank if shares_above else index + 1
        found.append(
            Standing(
                rank,
                row.team.team_id,
                row.team.name,
                row.team.track,
                row.normalized,
                row.raw,
                row.judges,
                shares_above or shares_below,
                decider or "",
            )
        )
    return found


def tie_action_items(rows: Sequence[Standing]) -> list[str]:
    """One line per rank still shared after every tie-break."""
    by_rank: dict[int, list[Standing]] = defaultdict(list)
    for s in rows:
        if s.tied:
            by_rank[s.rank].append(s)
    return [
        f"Rank {rank} is shared by {', '.join(f'{s.team_name} ({s.team_id})' for s in tied)}"
        " after every tie-break: decide before publishing (e.g. a jury vote)."
        for rank, tied in sorted(by_rank.items())
    ]


def judge_profiles(scores: Sequence[Score]) -> list[dict[str, float | str | int]]:
    """Mean and spread per judge (shows who is harsh or lenient)."""
    by_judge: dict[str, list[float]] = defaultdict(list)
    for s in scores:
        by_judge[s.judge_id].append(s.total)
    return [
        {
            "judge_id": judge,
            "scored": len(totals),
            "mean": round(statistics.fmean(totals), 2),
            "std": round(statistics.pstdev(totals), 2),
        }
        for judge, totals in sorted(by_judge.items())
    ]
