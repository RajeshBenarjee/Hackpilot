class JudgingError(Exception):
    """Base class for judging errors."""


class NoPanelPlanError(JudgingError):
    """No feasible panel assignment (e.g. too many conflicts or too little capacity)."""


class InvalidScoreError(JudgingError):
    """A submitted score is incomplete or out of range."""
