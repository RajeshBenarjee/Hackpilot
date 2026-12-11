from pathlib import Path

from hackpilot.core.config import Mode
from hackpilot.promotion.adapters.publishers import (
    ChannelRouter,
    ExportPublisher,
    FakePublisher,
    SmtpEmailPublisher,
    TelegramChannelPublisher,
    UnconfiguredPublisher,
)
from hackpilot.promotion.config import PromotionSettings
from hackpilot.promotion.container import build_publisher
from hackpilot.promotion.domain import Channel
from hackpilot.promotion.ports import PublisherPort
from tests.fakes import FakeTelegramBot


def routes(router: PublisherPort) -> dict[Channel, PublisherPort]:
    assert isinstance(router, ChannelRouter)
    return router._routes


def test_fake_mode_publishes_to_console_and_files(tmp_path: Path) -> None:
    r = routes(build_publisher(PromotionSettings(_env_file=None, mode=Mode.FAKE), tmp_path))
    assert isinstance(r[Channel.TELEGRAM], FakePublisher)
    assert isinstance(r[Channel.INSTAGRAM], ExportPublisher)


def test_live_mode_uses_real_adapters_or_fails_clearly(tmp_path: Path) -> None:
    bare = routes(build_publisher(PromotionSettings(_env_file=None, mode=Mode.LIVE), tmp_path))
    assert isinstance(bare[Channel.TELEGRAM], UnconfiguredPublisher)
    assert isinstance(bare[Channel.EMAIL], UnconfiguredPublisher)
    configured = PromotionSettings(
        _env_file=None,
        mode=Mode.LIVE,
        promotion_telegram_channel="@hp",
        smtp_host="smtp.example.com",
        smtp_sender="team@example.com",
        promotion_email_recipients=["list@example.com"],
    )
    r = routes(build_publisher(configured, tmp_path, bot=FakeTelegramBot()))
    assert isinstance(r[Channel.TELEGRAM], TelegramChannelPublisher)
    assert isinstance(r[Channel.EMAIL], SmtpEmailPublisher)
    assert isinstance(r[Channel.WHATSAPP], ExportPublisher)
