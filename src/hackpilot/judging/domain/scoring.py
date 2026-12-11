"""Score validation, per-judge normalisation and ranking.

Judges differ: a harsh judge's 6 can mean what a lenient judge's 8 means. Each judge's
totals are turned into z-scores (``(total - judge mean) / judge std``); a team's score
is the mean z over its judges. Standings use standard competition ranking ("1, 2, 2,
4"): teams whose normalised scores are equal to ``TIE_DECIMALS`` share a rank and are
flagged ``tied``. There is no hidden tie-break: organizers decide (e.g. a jury vote).
"""

import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence

from hackpilot.judging.domain.entities import (
    CRITERIA,
    SCORE_MAX,
    SCORE_MIN,
    JudgingTeam,
    Score,
    Standing,
)
from hackpilot.judging.domain.exceptions import InvalidScoreError

TIE_DECIMALS = 3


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


def judge_z_scores(scores: Sequence[Score]) -> dict[tuple[str, str], float]:
    """(judge_id, team_id) -> z-score within that judge's own totals."""
    by_judge: dict[str, list[Score]] = defaultdict(list)
    for s in scores:
        by_judge[s.judge_id].append(s)
    z: dict[tuple[str, str], float] = {}
    for judge_id, mine in by_judge.items():
        totals = [s.total for s in mine]
        mean = statistics.fmean(totals)
        std = statistics.pstdev(totals)
        for s in mine:
            z[judge_id, s.team_id] = (s.total - mean) / std if std > 0 else 0.0
    return z


def standings(
    scores: Sequence[Score], teams: Sequence[JudgingTeam], *, track: str | None = None
) -> list[Standing]:
    z = judge_z_scores(scores)
    per_team: dict[str, list[float]] = defaultdict(list)
    raw: dict[str, list[float]] = defaultdict(list)
    for s in scores:
        per_team[s.team_id].append(z[s.judge_id, s.team_id])
        raw[s.team_id].append(s.total)
    rows = []
    for team in teams:
        if team.team_id not in per_team or (track is not None and team.track != track):
            continue
        rows.append(
            (
                round(statistics.fmean(per_team[team.team_id]), TIE_DECIMALS),
                team,
                round(statistics.fmean(raw[team.team_id]), 2),
                len(per_team[team.team_id]),
            )
        )
    rows.sort(key=lambda r: (-r[0], r[1].team_id))
    counts: dict[float, int] = defaultdict(int)
    for value, *_ in rows:
        counts[value] += 1
    found: list[Standing] = []
    for index, (value, team, mean_raw, n) in enumerate(rows):
        rank = found[-1].rank if found and found[-1].normalized == value else index + 1
        found.append(
            Standing(
                rank, team.team_id, team.name, team.track, value, mean_raw, n, counts[value] > 1
            )
        )
    return found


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
