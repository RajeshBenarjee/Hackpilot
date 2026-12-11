class LogisticsError(Exception):
    """Base class for logistics domain errors."""


class NoPlanError(LogisticsError):
    """The solver found no feasible plan within the time limit."""
