"""Feedback analysis, the final report, and the raw-data purge proposal."""

import json
import logging
import re
from dataclasses import replace
from pathlib import Path

from hackpilot.core.llm import LLMPort
from hackpilot.core.ports import LLMError
from hackpilot.core.proposals import Proposal, ProposalService
from hackpilot.core.proposals.kinds import PURGE_RAW_REGISTRATIONS
from hackpilot.core.proposals.model import AuditOutcome
from hackpilot.postevent.domain import FeedbackAnalysis, analyze, final_report, parse_responses
from hackpilot.postevent.domain.feedback import template_summary
from hackpilot.postevent.ports import PostEventData, ReportRenderer

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "detailed thinking off\nYou summarise hackathon feedback for organisers. Reply with JSON "
    'only: {"summary": "<3 sentences: what worked, what to fix, one concrete action>"}.'
)


class FeedbackService:
    def __init__(self, data: PostEventData, llm: LLMPort | None = None) -> None:
        self._data = data
        self._llm = llm

    def analysis(self) -> FeedbackAnalysis:
        invited = sum(1 for p in self._data.recipients() if "@" in p.email)
        result = analyze(parse_responses(self._data.feedback_rows()), invited)
        result = replace(result, summary=template_summary(result))
        if self._llm is None or not result.responses:
            return result
        facts = {
            "responses": result.responses,
            "invited": result.invited,
            "average_rating": result.average_rating,
            "nps": result.nps,
            "themes": [[t.name, t.praised, t.criticised] for t in result.themes],
            "praise": list(result.praise),
            "complaints": list(result.complaints),
        }
        try:
            reply = self._llm.complete(json.dumps(facts), system=SYSTEM_PROMPT, max_tokens=300)
        except LLMError:
            logger.warning("LLM summary failed; using the template")
            return result
        match = re.search(r"\{.*\}", reply, re.S)
        try:
            summary = str(json.loads(match.group())["summary"]).strip() if match else ""
        except (ValueError, KeyError, TypeError):
            summary = ""
        if not summary:
            return result
        return replace(result, summary=summary[:1200], summary_source="llm")


class ReportService:
    def __init__(
        self,
        data: PostEventData,
        feedback: FeedbackService,
        proposals: ProposalService,
        renderer: ReportRenderer,
        *,
        event_name: str,
        output_dir: Path,
    ) -> None:
        self._data = data
        self._feedback = feedback
        self._proposals = proposals
        self._renderer = renderer
        self._event = event_name
        self._dir = output_dir

    def markdown(self) -> str:
        actions = [
            (e.kind, e.title, e.detail)
            for e in self._proposals.audit_entries()
            if e.outcome is AuditOutcome.EXECUTED
        ]
        return final_report(
            self._event,
            self._data.registration_stats(),
            self._data.arrival_statuses(),
            actions,
            self._data.leaderboard(),
            self._feedback.analysis(),
        )

    def build(self) -> tuple[Path, Path]:
        text = self.markdown()
        self._dir.mkdir(parents=True, exist_ok=True)
        md = self._dir / "final_report.md"
        md.write_text(text, encoding="utf-8")
        pdf = self._renderer.render(text, self._dir / "final_report.pdf")
        return md, pdf


class PurgeService:
    def __init__(self, proposals: ProposalService) -> None:
        self._proposals = proposals

    def propose(self) -> Proposal:
        return self._proposals.propose(
            PURGE_RAW_REGISTRATIONS,
            "Purge raw registrations (privacy)",
            {},
            "Deletes every row of the RawRegistrations tab. Participants and Teams stay; "
            "registration closes (no more ingests). Also delete the Google Form responses.",
        )
