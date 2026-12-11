"""Publishers: Telegram channel, SMTP email, file export, console fake, and a router."""

import logging
import re
import shutil
import smtplib
import threading
from collections.abc import Callable, Mapping, Sequence
from email.message import EmailMessage
from pathlib import Path
from typing import Any, TextIO

from pydantic import SecretStr

from hackpilot.core.telegram.bot_api import TelegramApiError, TelegramBot
from hackpilot.promotion.domain import Channel, Post
from hackpilot.promotion.ports import PublisherPort, PublishError

logger = logging.getLogger(__name__)


class FakePublisher(PublisherPort):
    """Fake mode: prints the post and remembers it."""

    def __init__(self, stream: TextIO | None = None) -> None:
        self.published: list[Post] = []
        self._stream = stream
        self._lock = threading.Lock()

    def publish(self, post: Post, poster: Path | None = None) -> str:
        with self._lock:
            self.published.append(post)
        line = f"[PUBLISH {post.channel.value}] {post.title}\n{post.text}\n"
        if self._stream is not None:
            print(line, file=self._stream, flush=True)
        else:
            logger.info("Fake publish", extra={"post_id": post.post_id, "channel": post.channel})
        return f"fake:{post.channel.value}"


class ExportPublisher(PublisherPort):
    """Channels without a free posting API (Instagram, LinkedIn, WhatsApp): writes a
    ready-to-post text file (and copies the poster) for a human to post."""

    def __init__(self, directory: Path) -> None:
        self._dir = directory

    def publish(self, post: Post, poster: Path | None = None) -> str:
        stem = f"{post.publish_at:%Y-%m-%d}_{post.channel.value}_{_safe(post.post_id)}"
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            target = self._dir / f"{stem}.txt"
            target.write_text(f"{post.title}\n\n{post.text}\n", encoding="utf-8")
            if poster is not None and poster.exists():
                shutil.copyfile(poster, self._dir / f"{stem}{poster.suffix}")
        except OSError as exc:
            raise PublishError(f"Could not write the export file: {type(exc).__name__}") from exc
        return f"exported:{target.name}"


class TelegramChannelPublisher(PublisherPort):
    """Posts to a Telegram channel the bot administers (``@channel`` or numeric id)."""

    def __init__(self, bot: TelegramBot, channel_id: str) -> None:
        self._bot = bot
        self._channel = channel_id

    def publish(self, post: Post, poster: Path | None = None) -> str:
        try:
            self._bot.send_message(self._channel, post.text)
        except TelegramApiError as exc:
            raise PublishError(f"Telegram channel post failed: {exc}") from None
        return f"telegram:{self._channel}"


SmtpFactory = Callable[[str, int], Any]


class SmtpEmailPublisher(PublisherPort):
    """One email per post to the mailing list, recipients in Bcc (they never see each other)."""

    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        recipients: Sequence[str],
        *,
        username: str = "",
        password: SecretStr | None = None,
        starttls: bool = True,
        smtp_factory: SmtpFactory = smtplib.SMTP,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._recipients = list(recipients)
        self._username = username
        self._password = password
        self._starttls = starttls
        self._factory = smtp_factory

    def publish(self, post: Post, poster: Path | None = None) -> str:
        if not self._recipients:
            raise PublishError("No email recipients configured (PROMOTION_EMAIL_RECIPIENTS)")
        message = EmailMessage()
        message["Subject"] = post.subject or post.title
        message["From"] = self._sender
        message["To"] = self._sender
        message["Bcc"] = ", ".join(self._recipients)
        message.set_content(post.text)
        if poster is not None and poster.exists():
            message.add_attachment(
                poster.read_bytes(), maintype="image", subtype="png", filename=poster.name
            )
        try:
            with self._factory(self._host, self._port) as smtp:
                if self._starttls:
                    smtp.starttls()
                if self._username and self._password is not None:
                    smtp.login(self._username, self._password.get_secret_value())
                smtp.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            raise PublishError(f"Email could not be sent: {type(exc).__name__}") from None
        return f"email:{len(self._recipients)} recipient(s)"


class UnconfiguredPublisher(PublisherPort):
    """Live mode with a channel not set up: fail clearly at publish time."""

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def publish(self, post: Post, poster: Path | None = None) -> str:
        raise PublishError(self._reason)


class ChannelRouter(PublisherPort):
    def __init__(self, routes: Mapping[Channel, PublisherPort]) -> None:
        self._routes = dict(routes)

    def publish(self, post: Post, poster: Path | None = None) -> str:
        publisher = self._routes.get(post.channel)
        if publisher is None:
            raise PublishError(f"No publisher for channel {post.channel.value}")
        return publisher.publish(post, poster)


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text)
