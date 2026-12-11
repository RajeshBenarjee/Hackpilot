import io
import smtplib
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pydantic import SecretStr

from hackpilot.core.sheets.worksheet import InMemoryWorksheet
from hackpilot.promotion.adapters.poster import PillowPoster
from hackpilot.promotion.adapters.publishers import (
    ChannelRouter,
    ExportPublisher,
    FakePublisher,
    SmtpEmailPublisher,
    TelegramChannelPublisher,
    UnconfiguredPublisher,
)
from hackpilot.promotion.adapters.sheet_store import SheetPostStore, event_from_json, event_to_json
from hackpilot.promotion.adapters.signups import SheetSignupSource
from hackpilot.promotion.domain import Channel, Phase, Post, PostStatus
from hackpilot.promotion.ports import PostNotFoundError, PublishError
from tests.fakes import FakeTelegramBot
from tests.promotion.helpers import EVENT, NOW, at


def post(post_id: str = "PL-1-01", **kw: Any) -> Post:
    base: dict[str, Any] = {
        "post_id": post_id,
        "plan_id": "PL-1",
        "phase": Phase.LAUNCH,
        "channel": Channel.INSTAGRAM,
        "publish_at": at(20),
        "audience": "students",
        "theme": "Open",
        "title": "Launch (instagram)",
        "subject": "",
        "text": "We are live!\n\nRegister: https://forms.gle/x",
        "link": "https://forms.gle/x",
    }
    return Post(**(base | kw))


def test_event_json_round_trip() -> None:
    assert event_from_json(event_to_json(EVENT)) == EVENT


def test_post_store_round_trip_and_updates() -> None:
    store = SheetPostStore(InMemoryWorksheet(), InMemoryWorksheet())
    assert store.latest_plan_id() is None
    store.add_plan("PL-1", EVENT, NOW)
    store.add_plan("PL-2", EVENT, NOW)
    assert store.latest_plan_id() == "PL-2" and store.plan_event("PL-1") == EVENT
    with pytest.raises(PostNotFoundError):
        store.plan_event("PL-9")
    first, second = post(), post("PL-2-01", plan_id="PL-2", channel=Channel.EMAIL)
    store.add_posts([first, second])
    assert store.get("PL-1-01") == first
    assert [p.post_id for p in store.posts("PL-2")] == ["PL-2-01"]
    done = replace(first, status=PostStatus.PUBLISHED, receipt="fake:instagram")
    store.update(done)
    store.update(done)  # nothing changed: no write
    assert store.get("PL-1-01") == done and len(store.posts()) == 2
    with pytest.raises(PostNotFoundError):
        store.get("nope")
    with pytest.raises(PostNotFoundError):
        store.update(post("nope"))


def test_signups_read_only_the_source_column() -> None:
    ws = InMemoryWorksheet(
        [
            ["id", "email", "source", "created_at"],
            ["P1", "a@x.in", "instagram", ""],
            ["P2", "b@x.in", "instagram", ""],
            ["P3", "c@x.in", "", ""],
        ]
    )
    assert SheetSignupSource(ws).signups_by_source() == {"instagram": 2, "direct": 1}


def test_fake_and_router_publishers() -> None:
    stream = io.StringIO()
    fake = FakePublisher(stream)
    router = ChannelRouter({Channel.INSTAGRAM: fake})
    assert router.publish(post()) == "fake:instagram"
    assert "[PUBLISH instagram]" in stream.getvalue() and fake.published == [post()]
    assert FakePublisher().publish(post()) == "fake:instagram"  # logs instead of printing
    with pytest.raises(PublishError, match="No publisher for channel email"):
        router.publish(post(channel=Channel.EMAIL))
    with pytest.raises(PublishError, match="not set"):
        UnconfiguredPublisher("PROMOTION_TELEGRAM_CHANNEL is not set").publish(post())


def test_export_publisher_writes_text_and_poster(tmp_path: Path) -> None:
    poster = tmp_path / "p.png"
    poster.write_bytes(b"png")
    receipt = ExportPublisher(tmp_path / "out").publish(post("PL/1 01"), poster)
    assert receipt == "exported:2026-11-20_instagram_PL_1_01.txt"
    out = tmp_path / "out"
    assert "We are live!" in (out / "2026-11-20_instagram_PL_1_01.txt").read_text("utf-8")
    assert (out / "2026-11-20_instagram_PL_1_01.png").read_bytes() == b"png"
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(PublishError, match="export file"):
        ExportPublisher(blocker / "sub").publish(post())


def test_telegram_channel_publisher() -> None:
    bot = FakeTelegramBot()
    publisher = TelegramChannelPublisher(bot, "@hackpilot")
    assert publisher.publish(post(channel=Channel.TELEGRAM)) == "telegram:@hackpilot"
    assert bot.sent[0][:2] == ("@hackpilot", post().text)
    bot.fail = True
    with pytest.raises(PublishError, match="Telegram channel post failed"):
        publisher.publish(post())


class FakeSmtp:
    instances: list["FakeSmtp"] = []

    def __init__(self, host: str, port: int, fail: bool = False) -> None:
        self.host, self.port, self.fail = host, port, fail
        self.calls: list[Any] = []
        FakeSmtp.instances.append(self)

    def __enter__(self) -> "FakeSmtp":
        return self

    def __exit__(self, *exc: object) -> None:
        self.calls.append("quit")

    def starttls(self) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(("login", user, password))

    def send_message(self, message: Any) -> None:
        if self.fail:
            raise smtplib.SMTPRecipientsRefused({})
        self.calls.append(message)


def test_smtp_publisher_sends_one_bcc_message(tmp_path: Path) -> None:
    FakeSmtp.instances.clear()
    poster = tmp_path / "p.png"
    poster.write_bytes(b"\x89PNG")
    publisher = SmtpEmailPublisher(
        "smtp.example.com",
        587,
        "team@example.com",
        ["a@example.com", "b@example.com"],
        username="team",
        password=SecretStr("pw"),
        smtp_factory=FakeSmtp,
    )
    email_post = post(channel=Channel.EMAIL, subject="We are live")
    assert publisher.publish(email_post, poster) == "email:2 recipient(s)"
    smtp = FakeSmtp.instances[0]
    assert (smtp.host, smtp.port) == ("smtp.example.com", 587)
    assert smtp.calls[:2] == ["starttls", ("login", "team", "pw")]
    message = smtp.calls[2]
    assert message["Subject"] == "We are live" and message["To"] == "team@example.com"
    assert message["Bcc"] == "a@example.com, b@example.com"
    assert [p.get_filename() for p in message.iter_attachments()] == ["p.png"]


def test_smtp_publisher_errors() -> None:
    with pytest.raises(PublishError, match="No email recipients"):
        SmtpEmailPublisher("h", 25, "s@x.in", []).publish(post())

    def failing(host: str, port: int) -> FakeSmtp:
        return FakeSmtp(host, port, fail=True)

    plain = SmtpEmailPublisher("h", 25, "s@x.in", ["a@x.in"], starttls=False, smtp_factory=failing)
    with pytest.raises(PublishError, match="SMTPRecipientsRefused"):
        plain.publish(post())  # subject falls back to the title; no login without password

    def unreachable(host: str, port: int) -> FakeSmtp:
        raise ConnectionRefusedError

    down = SmtpEmailPublisher("h", 25, "s@x.in", ["a@x.in"], smtp_factory=unreachable)
    with pytest.raises(PublishError, match="ConnectionRefusedError"):
        down.publish(post())


@pytest.mark.parametrize("single_day", [False, True])
def test_pillow_poster(tmp_path: Path, single_day: bool) -> None:
    event = (
        replace(EVENT, end_date=EVENT.start_date, tagline="", tracks=()) if single_day else EVENT
    )
    path = tmp_path / "posters" / "p.png"
    PillowPoster().render(event, post(phase=Phase.LAST_CALL), path)
    with Image.open(path) as image:
        assert image.size == (1080, 1350) and image.format == "PNG"
