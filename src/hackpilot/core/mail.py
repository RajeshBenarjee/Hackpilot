"""Outgoing email (participant messages, certificates, feedback requests).

Features depend on :class:`Mailer`. Fake mode uses :class:`OutboxMailer`, which
writes each message as an ``.eml`` file (open it in any mail client) plus one line in
``outbox.csv``; live mode uses :class:`SmtpMailer`.
"""

import csv
import re
import smtplib
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from hackpilot.core.ports.exceptions import PortError
from hackpilot.core.privacy import mask_email


class MailError(PortError):
    """The message could not be sent."""


@dataclass(frozen=True, slots=True)
class Email:
    to: str
    subject: str
    body: str
    attachments: tuple[Path, ...] = ()
    # Free-form tag for the outbox index, e.g. "certificate" or "feedback_reminder".
    tag: str = ""
    headers: dict[str, str] = field(default_factory=dict)


_MIME = {".pdf": ("application", "pdf"), ".png": ("image", "png"), ".csv": ("text", "csv")}


def build_message(email: Email, sender: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = email.to
    message["Subject"] = email.subject
    for name, value in email.headers.items():
        message[name] = value
    message.set_content(email.body)
    for path in email.attachments:
        maintype, subtype = _MIME.get(path.suffix.lower(), ("application", "octet-stream"))
        message.add_attachment(
            path.read_bytes(), maintype=maintype, subtype=subtype, filename=path.name
        )
    return message


class Mailer(ABC):
    @abstractmethod
    def send(self, email: Email) -> str:
        """Send ``email``; returns a reference (file name or message id). Raises MailError."""


def _highest_number(directory: Path) -> int:
    """Continue numbering after earlier runs, so restarts never overwrite old messages."""
    if not directory.is_dir():
        return 0
    numbers = [int(m.group(1)) for f in directory.glob("*.eml") if (m := _NUMBERED.match(f.name))]
    return max(numbers, default=0)


_NUMBERED = re.compile(r"^(\d+)-")


class OutboxMailer(Mailer):
    """Writes messages to a folder instead of sending them (fake mode and the demo)."""

    def __init__(self, directory: Path, sender: str = "hackpilot@example.org") -> None:
        self._directory = directory
        self._sender = sender
        self._lock = threading.Lock()
        self._count = _highest_number(directory)
        self.sent: list[Email] = []

    @property
    def directory(self) -> Path:
        return self._directory

    def send(self, email: Email) -> str:
        if "@" not in email.to:
            raise MailError("Recipient has no valid email address")
        with self._lock:
            self._directory.mkdir(parents=True, exist_ok=True)
            self._count += 1
            slug = re.sub(r"[^a-z0-9]+", "-", f"{email.tag or 'mail'}").strip("-")
            name = f"{self._count:04d}-{slug}.eml"
            message = build_message(email, self._sender)
            (self._directory / name).write_bytes(bytes(message))
            index = self._directory / "outbox.csv"
            new = not index.exists()
            with index.open("a", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh, lineterminator="\n")
                if new:
                    writer.writerow(["file", "tag", "to", "subject", "attachments"])
                writer.writerow(
                    [
                        name,
                        email.tag,
                        mask_email(email.to),
                        email.subject,
                        ";".join(p.name for p in email.attachments),
                    ]
                )
            self.sent.append(email)
        return name


SmtpFactory = Callable[[str, int], Any]


class SmtpMailer(Mailer):
    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        *,
        username: str = "",
        password: SecretStr | None = None,
        starttls: bool = True,
        smtp_factory: SmtpFactory = smtplib.SMTP,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._username = username
        self._password = password
        self._starttls = starttls
        self._factory = smtp_factory

    def send(self, email: Email) -> str:
        message = build_message(email, self._sender)
        try:
            with self._factory(self._host, self._port) as smtp:
                if self._starttls:
                    smtp.starttls()
                if self._username and self._password is not None:
                    smtp.login(self._username, self._password.get_secret_value())
                smtp.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            raise MailError(f"Email could not be sent: {type(exc).__name__}") from None
        return f"smtp:{mask_email(email.to)}"


class UnconfiguredMailer(Mailer):
    def __init__(self, reason: str) -> None:
        self._reason = reason

    def send(self, email: Email) -> str:
        raise MailError(self._reason)


def send_all(mailer: Mailer, emails: Sequence[Email]) -> tuple[int, list[str]]:
    """Send each message; a failure is recorded (masked recipient) and the rest still go."""
    sent = 0
    failures: list[str] = []
    for email in emails:
        try:
            mailer.send(email)
            sent += 1
        except MailError as exc:
            failures.append(f"{mask_email(email.to) if '@' in email.to else '(no email)'}: {exc}")
    return sent, failures
