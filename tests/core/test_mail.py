"""Outbox (fake) and SMTP (live) mailers."""

import smtplib
from email import message_from_bytes, policy
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from hackpilot.core.config import CoreSettings, Mode
from hackpilot.core.mail import (
    Email,
    MailError,
    OutboxMailer,
    SmtpMailer,
    UnconfiguredMailer,
    send_all,
)
from hackpilot.core.wiring import build_mailer


def test_outbox_writes_eml_files_and_a_masked_index(tmp_path: Path) -> None:
    pdf = tmp_path / "cert.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    mailer = OutboxMailer(tmp_path / "out")
    name = mailer.send(
        Email(
            "asha@example.org",
            "Your certificate",
            "Hi Asha",
            (pdf,),
            tag="certificate",
            headers={"X-Team": "T001"},
        )
    )
    assert name == "0001-certificate.eml"
    message = message_from_bytes((tmp_path / "out" / name).read_bytes(), policy=policy.default)
    assert message["To"] == "asha@example.org" and message["X-Team"] == "T001"
    assert [p.get_filename() for p in message.iter_attachments()] == ["cert.pdf"]
    mailer.send(Email("ravi@example.org", "Hello", "Hi"))
    index = (tmp_path / "out" / "outbox.csv").read_text(encoding="utf-8").splitlines()
    assert index[0].startswith("file,tag,to") and "a***@example.org" in index[1]
    assert "asha@" not in "".join(index) and len(mailer.sent) == 2
    assert mailer.directory == tmp_path / "out"
    with pytest.raises(MailError):
        mailer.send(Email("", "x", "y"))


class FakeSmtp:
    def __init__(self, host: str, port: int, fail: bool = False) -> None:
        self.calls: list[Any] = [("connect", host, port)]
        self.fail = fail

    def __enter__(self) -> "FakeSmtp":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def starttls(self) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(("login", user, password))

    def send_message(self, message: Any) -> None:
        if self.fail:
            raise smtplib.SMTPRecipientsRefused({})
        self.calls.append(("send", message["To"]))


def test_smtp_mailer_sends_and_wraps_errors() -> None:
    made: list[FakeSmtp] = []

    def factory(host: str, port: int) -> FakeSmtp:
        made.append(FakeSmtp(host, port))
        return made[-1]

    mailer = SmtpMailer(
        "smtp.example.org",
        587,
        "team@example.org",
        username="u",
        password=SecretStr("p"),
        smtp_factory=factory,
    )
    assert mailer.send(Email("asha@example.org", "s", "b")) == "smtp:a***@example.org"
    assert made[0].calls[1:] == ["starttls", ("login", "u", "p"), ("send", "asha@example.org")]
    failing = SmtpMailer(
        "h",
        25,
        "s@example.org",
        starttls=False,
        smtp_factory=lambda h, p: FakeSmtp(h, p, fail=True),
    )
    with pytest.raises(MailError, match="SMTPRecipientsRefused"):
        failing.send(Email("asha@example.org", "s", "b"))


def test_send_all_continues_after_failures(tmp_path: Path) -> None:
    sent, failures = send_all(
        OutboxMailer(tmp_path), [Email("a@example.org", "s", "b"), Email("bad", "s", "b")]
    )
    assert sent == 1 and failures == ["(no email): Recipient has no valid email address"]
    sent, failures = send_all(UnconfiguredMailer("no smtp"), [Email("a@example.org", "s", "b")])
    assert (sent, failures) == (0, ["a***@example.org: no smtp"])


def test_build_mailer_by_mode(tmp_path: Path) -> None:
    fake = CoreSettings(_env_file=None, mode=Mode.FAKE)
    assert isinstance(build_mailer(fake, tmp_path), OutboxMailer)
    live = CoreSettings(_env_file=None, mode=Mode.LIVE)
    assert isinstance(build_mailer(live, tmp_path), UnconfiguredMailer)
    smtp = CoreSettings(_env_file=None, mode=Mode.LIVE, smtp_host="h", smtp_sender="s@x.org")
    assert isinstance(build_mailer(smtp, tmp_path), SmtpMailer)


def test_outbox_continues_numbering_after_restart(tmp_path: Path) -> None:
    OutboxMailer(tmp_path).send(Email("a@example.org", "s", "b", tag="first"))
    (tmp_path / "notes.eml").write_text("not numbered", encoding="utf-8")
    second = OutboxMailer(tmp_path)
    second.send(Email("b@example.org", "s", "b", tag="second"))
    names = sorted(f.name for f in tmp_path.glob("0*.eml"))
    assert names == ["0001-first.eml", "0002-second.eml"]
