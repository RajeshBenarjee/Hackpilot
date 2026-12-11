"""Judging domain."""

from hackpilot.judging.domain.colleges import CollegeNames
from hackpilot.judging.domain.entities import (
    CRITERIA,
    SCORE_MAX,
    SCORE_MIN,
    TIMEZONE,
    Judge,
    JudgingPlan,
    JudgingTeam,
    Panel,
    Score,
    Slot,
    Standing,
)
from hackpilot.judging.domain.exceptions import InvalidScoreError, JudgingError, NoPanelPlanError
from hackpilot.judging.domain.panels import conflicted, plan_panels
from hackpilot.judging.domain.scoring import judge_profiles, judge_z_scores, standings, validate
from hackpilot.judging.domain.simulation import JudgeStyle, simulated_scores

__all__ = [
    "CRITERIA",
    "CollegeNames",
    "SCORE_MAX",
    "SCORE_MIN",
    "TIMEZONE",
    "InvalidScoreError",
    "Judge",
    "JudgeStyle",
    "JudgingError",
    "JudgingPlan",
    "JudgingTeam",
    "NoPanelPlanError",
    "Panel",
    "Score",
    "Slot",
    "Standing",
    "conflicted",
    "judge_profiles",
    "judge_z_scores",
    "plan_panels",
    "simulated_scores",
    "standings",
    "validate",
]
