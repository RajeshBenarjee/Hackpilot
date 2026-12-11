"""Fake judges for fake mode and the demo: score = true strength + the judge's bias +
deterministic noise. The noise depends on (judge, strength, criterion), not on the team,
so two teams of equal strength judged by the same panel get identical scores (a tie)."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass

from hackpilot.judging.domain.entities import CRITERIA, SCORE_MAX, SCORE_MIN


@dataclass(frozen=True, slots=True)
class JudgeStyle:
    style: str  # harsh | lenient | neutral
    bias: float
    noise: float


def _unit(*parts: str) -> float:
    digest = hashlib.sha256("|".join(parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64 * 2 - 1  # [-1, 1)


def simulated_scores(judge_id: str, strength: float, style: JudgeStyle) -> dict[str, int]:
    found = {}
    for criterion in CRITERIA:
        value = strength + style.bias + style.noise * _unit(judge_id, f"{strength:.1f}", criterion)
        found[criterion] = max(SCORE_MIN, min(SCORE_MAX, round(value)))
    return found


def style_of(styles: Mapping[str, JudgeStyle], judge_id: str) -> JudgeStyle:
    return styles.get(judge_id, JudgeStyle("neutral", 0.0, 0.5))
