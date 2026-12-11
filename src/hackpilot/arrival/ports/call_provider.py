from abc import ABC, abstractmethod

from hackpilot.arrival.domain import TeamLeader


class CallProvider(ABC):
    """Places outbound voice calls."""

    @abstractmethod
    def place_call(self, leader: TeamLeader) -> str:
        """Start a call to ``leader`` and return the provider's call id.

        The call's result arrives later (e.g. via webhook) and is tagged with
        ``leader.row_id``. Raises ``CallProviderError`` if the call cannot start.
        """
