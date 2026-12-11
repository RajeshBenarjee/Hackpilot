"""Use case: compare sign-ups per source with posts per channel; propose adjustments."""

import json
import logging
import threading
from collections import Counter
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

from hackpilot.core.llm import LLMPort
from hackpilot.core.ports import LLMError, Scheduler
from hackpilot.core.proposals import ProposalService
from hackpilot.promotion.domain import (
    Adjustment,
    AdjustmentAction,
    Channel,
    ChannelPerformance,
    PostStatus,
    extract_json_object,
    parse_adjustments,
    performance,
    rule_adjustments,
)
from hackpilot.promotion.ports import PostStore, SignupSource
from hackpilot.promotion.services.planning import SYSTEM_PROMPT, PlanningService
from hackpilot.promotion.services.publishing import PublishingService

logger = logging.getLogger(__name__)

ADJUST_KIND = "promotion.strategy_adjustment"
DAILY_JOB_KEY = "promotion-strategy-review"


@dataclass(frozen=True, slots=True)
class ReviewResult:
    source: str  # "llm", "rules" or "none" (no plan yet)
    performance: tuple[ChannelPerformance, ...]
    adjustments: tuple[Adjustment, ...]
    proposal_ids: tuple[str, ...]


class StrategyService:
    def __init__(
        self,
        store: PostStore,
        signups: SignupSource,
        llm: LLMPort,
        proposals: ProposalService,
        planning: PlanningService,
        publishing: PublishingService,
    ) -> None:
        self._store = store
        self._signups = signups
        self._llm = llm
        self._proposals = proposals
        self._planning = planning
        self._publishing = publishing
        self._stop = threading.Event()

    def performance(self) -> list[ChannelPerformance]:
        published = Counter(
            p.channel.value for p in self._store.posts() if p.status is PostStatus.PUBLISHED
        )
        return performance(self._signups.signups_by_source(), published)

    def review(self) -> ReviewResult:
        rows = self.performance()
        if self._store.latest_plan_id() is None:
            return ReviewResult("none", tuple(rows), (), ())
        adjustments, source = self._ask(rows), "llm"
        if adjustments is None:
            adjustments, source = rule_adjustments(rows), "rules"
        ids = []
        for adj in adjustments:
            proposal = self._proposals.propose(
                ADJUST_KIND,
                f"{adj.action.value.replace('_', ' ').title()}: {adj.channel.value}",
                {"action": adj.action.value, "channel": adj.channel.value, "reason": adj.reason},
                summary=adj.reason,
            )
            ids.append(proposal.id)
        logger.info("Strategy review", extra={"source": source, "adjustments": len(ids)})
        return ReviewResult(source, tuple(rows), tuple(adjustments), tuple(ids))

    def execute(self, payload: Mapping[str, Any]) -> str:
        """Proposal executor (``promotion.strategy_adjustment``)."""
        action = AdjustmentAction(str(payload.get("action")))
        channel = Channel(str(payload.get("channel")))
        if action is AdjustmentAction.PAUSE_CHANNEL:
            count = self._publishing.cancel_channel(channel)
            return f"{count} {channel.value} post(s) cancelled"
        plan_id = self._store.latest_plan_id()
        if plan_id is None:
            return "no promotion plan yet"
        post = self._planning.add_extra_post(plan_id, channel, str(payload.get("reason", "")))
        return f"extra {channel.value} post {post.post_id} proposed"

    def start_daily(self, scheduler: Scheduler, interval_seconds: float = 86400) -> None:
        """Run :meth:`review` every ``interval_seconds`` until :meth:`stop`."""

        def tick(_key: str) -> None:
            if self._stop.is_set():
                return
            try:
                self.review()
            except Exception:
                logger.exception("Daily strategy review failed")
            if not self._stop.is_set():
                scheduler.schedule_retry(DAILY_JOB_KEY, interval_seconds, tick)

        scheduler.schedule_retry(DAILY_JOB_KEY, interval_seconds, tick)

    def stop(self) -> None:
        self._stop.set()

    def _ask(self, rows: list[ChannelPerformance]) -> list[Adjustment] | None:
        prompt = (
            "Sign-ups per channel so far (posts = published posts):\n"
            f"{json.dumps([asdict(r) for r in rows])}\n"
            "Suggest at most 3 adjustments. Reply as "
            '{"adjustments": [{"action": "add_post|pause_channel", "channel": '
            '"instagram|linkedin|telegram|whatsapp|email", "reason": "..."}]}'
        )
        try:
            reply = self._llm.complete(prompt, system=SYSTEM_PROMPT, max_tokens=600)
        except LLMError as exc:
            logger.warning("LLM unavailable; using rules", extra={"error": str(exc)})
            return None
        return parse_adjustments(extract_json_object(reply))
