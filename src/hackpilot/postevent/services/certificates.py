"""Certificates + personalised thank-you emails (a Proposal), then feedback reminders
(another Proposal, proposed automatically ``reminder_hours`` later)."""

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from hackpilot.core.mail import Email, Mailer, send_all
from hackpilot.core.ports import Scheduler
from hackpilot.core.proposals import Proposal, ProposalService, ProposalStatus
from hackpilot.postevent.domain import Recipient, parse_responses
from hackpilot.postevent.domain.messages import reminder_email, thank_you_email
from hackpilot.postevent.ports import CertificateRenderer, PostEventData

logger = logging.getLogger(__name__)

CERTIFICATES_KIND = "postevent.certificates"
REMINDERS_KIND = "postevent.feedback_reminders"
REMINDER_JOB = "postevent-feedback-reminder"


class CertificateService:
    def __init__(
        self,
        data: PostEventData,
        proposals: ProposalService,
        mailer: Mailer,
        renderer: CertificateRenderer,
        scheduler: Scheduler,
        *,
        event_name: str,
        feedback_link: str,
        reminder_hours: float,
        output_dir: Path,
    ) -> None:
        self._data = data
        self._proposals = proposals
        self._mailer = mailer
        self._renderer = renderer
        self._scheduler = scheduler
        self._event = event_name
        self._link = feedback_link
        self._reminder_seconds = reminder_hours * 3600
        self._dir = output_dir

    def certificate_path(self, participant_id: str) -> Path:
        return self._dir / f"certificate-{participant_id}.pdf"

    def propose(self) -> Proposal:
        people = self._data.recipients()
        winners = sum(1 for p in people if p.achievement)
        reachable = sum(1 for p in people if "@" in p.email)
        summary = (
            f"{len(people)} certificates ({winners} achievement, {len(people) - winners} "
            f"participation); {reachable} emails with the certificate and the feedback link. "
            f"Feedback reminders are proposed {self._reminder_seconds / 3600:g} h later."
        )
        return self._proposals.propose(
            CERTIFICATES_KIND,
            "Send certificates and thank-you emails",
            {"count": len(people)},
            summary,
        )

    def render_all(self) -> list[tuple[Recipient, Path]]:
        return [
            (p, self._renderer.render(p, self.certificate_path(p.participant_id)))
            for p in self._data.recipients()
        ]

    def execute(self, payload: Mapping[str, Any]) -> str:
        rendered = self.render_all()
        emails = []
        for person, path in rendered:
            subject, body = thank_you_email(person, self._event, self._link)
            emails.append(Email(person.email, subject, body, (path,), tag="certificate"))
        sent, failures = send_all(self._mailer, emails)
        self._scheduler.schedule_retry(
            REMINDER_JOB, self._reminder_seconds, lambda _key: self.propose_reminders()
        )
        result = f"Rendered {len(rendered)} certificates; emailed {sent}"
        return result + (f"; {len(failures)} without a working email" if failures else "")

    def non_responders(self) -> list[Recipient]:
        answered = {r.email for r in parse_responses(self._data.feedback_rows())}
        return [
            p for p in self._data.recipients() if "@" in p.email and p.email.lower() not in answered
        ]

    def propose_reminders(self) -> Proposal | None:
        if any(p.kind == REMINDERS_KIND for p in self._proposals.find(ProposalStatus.PENDING)):
            return None
        missing = self.non_responders()
        if not missing:
            logger.info("Everyone answered the feedback form")
            return None
        return self._proposals.propose(
            REMINDERS_KIND,
            "Send feedback reminders",
            {"count": len(missing)},
            f"{len(missing)} participants have not answered the feedback form yet.",
        )

    def execute_reminders(self, payload: Mapping[str, Any]) -> str:
        missing = self.non_responders()  # recomputed: people may have answered meanwhile
        emails = []
        for person in missing:
            subject, body = reminder_email(person, self._event, self._link)
            emails.append(Email(person.email, subject, body, tag="feedback-reminder"))
        sent, _ = send_all(self._mailer, emails)
        return f"Reminded {sent} participants"
