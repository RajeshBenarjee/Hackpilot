"""Use case: a leader opens a talk link and starts a web call."""

import logging
from dataclasses import dataclass

from hackpilot.arrival.domain import TeamLeader, TravelStatus
from hackpilot.arrival.ports import LinkTokenStore, StatusRepository
from hackpilot.arrival.services.campaign import CallCampaignService
from hackpilot.arrival.services.exceptions import ServiceError

logger = logging.getLogger(__name__)

TALKABLE = frozenset({TravelStatus.CALLING, TravelStatus.NO_ANSWER})


class TalkUnavailableError(ServiceError):
    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason  # "done" | "escalated" | "not_waiting"


@dataclass(frozen=True, slots=True)
class TalkSession:
    leader: TeamLeader
    attempt_id: str


class TalkSessionService:
    def __init__(
        self, tokens: LinkTokenStore, repository: StatusRepository, campaign: CallCampaignService
    ) -> None:
        self._tokens = tokens
        self._repository = repository
        self._campaign = campaign

    def check(self, token: str) -> TalkSession:
        """Validate a link without consuming it (safe for page loads and previews).

        Raises ``LinkTokenError`` or :class:`TalkUnavailableError`.
        """
        link = self._tokens.get_usable(token)
        leader = self._repository.get(link.row_id)
        if leader.status in (TravelStatus.CONFIRMED, TravelStatus.DELAYED):
            raise TalkUnavailableError("We already have your update. Thank you!", "done")
        if leader.status is TravelStatus.ESCALATED:
            raise TalkUnavailableError(
                "This check-in has been handed to the organizer. "
                "Please contact your coordinator directly.",
                "escalated",
            )
        if leader.status not in TALKABLE:
            raise TalkUnavailableError("This link is not active.", "not_waiting")
        return TalkSession(leader=leader, attempt_id=link.attempt_id)

    def claim(self, token: str) -> TalkSession:
        """Everything the page needs to start the call. Repeatable until the call starts,
        so a microphone-permission retry still works."""
        return self.check(token)

    def started(self, token: str) -> None:
        """The web call started: spend the token and tell the campaign it's in progress."""
        link = self._tokens.mark_started(token)
        self._campaign.mark_in_progress(link.attempt_id)
        logger.info(
            "Talk link call started", extra={"row_id": link.row_id, "call_id": link.attempt_id}
        )
