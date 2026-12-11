"""Fake judges for fake mode and the demo.

score = team strength + the team's own profile on that criterion (a team can be
technically strong and present weakly, +-``PROFILE``) + the judge's bias + noise per
(judge, team, criterion), rounded to a whole 1-10. Real judges disagree by about a
point, so the default noise is 1.0: with less, whole-number scores collapse and teams of
similar strength get identical score cards. Submissions arrive a few minutes after the
team's slot (``submission_delay``) at a per-judge pace, so "earlier submission" means
something too."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta

from hackpilot.judging.domain.entities import CRITERIA, SCORE_MAX, SCORE_MIN


@dataclass(frozen=True, slots=True)
class JudgeStyle:
    style: str  # harsh | lenient | neutral
    bias: float
    noise: float


def _unit(*parts: str) -> float:
    digest = hashlib.sha256("|".join(parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64 * 2 - 1  # [-1, 1)


PROFILE = 0.75  # per-team strength differences between criteria
MAX_DELAY_MINUTES = 15  # judges submit within this long after a team's slot


def simulated_scores(
    judge_id: str, team_id: str, strength: float, style: JudgeStyle
) -> dict[str, int]:
    found = {}
    for criterion in CRITERIA:
        profile = PROFILE * _unit("profile", team_id, criterion)
        noise = style.noise * _unit(judge_id, team_id, criterion)
        value = strength + profile + style.bias + noise
        found[criterion] = max(SCORE_MIN, min(SCORE_MAX, round(value)))
    return found


def submission_delay(judge_id: str, team_id: str) -> timedelta:
    """How long after the team's slot this judge submits (deterministic, 1-15 min)."""
    fraction = (_unit("delay", judge_id, team_id) + 1) / 2
    return timedelta(minutes=1 + fraction * (MAX_DELAY_MINUTES - 1))


def style_of(styles: Mapping[str, JudgeStyle], judge_id: str) -> JudgeStyle:
    return styles.get(judge_id, JudgeStyle("neutral", 0.0, 1.0))
