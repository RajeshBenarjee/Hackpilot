import json
import logging
from collections.abc import Iterator

import pytest

from hackpilot.core.config import CoreSettings
from hackpilot.core.logging_setup import (
    REDACTED,
    JsonFormatter,
    RedactingFilter,
    configure_logging,
    secret_values,
)

SECRET = "123456:SUPER-SECRET-TOKEN"


@pytest.fixture
def restore_root() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def record(msg: str, *args: object, **extra: object) -> logging.LogRecord:
    rec = logging.makeLogRecord({"msg": msg, "args": args, "levelname": "INFO", "name": "t"})
    for key, value in extra.items():
        setattr(rec, key, value)
    return rec


def test_json_formatter_includes_extras() -> None:
    out = json.loads(JsonFormatter().format(record("hello %s", "world", row_id="L001")))
    assert out["msg"] == "hello world" and out["row_id"] == "L001" and out["level"] == "INFO"


def test_json_formatter_includes_exception() -> None:
    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        rec = record("oops")
        rec.exc_info = sys.exc_info()
    assert "ValueError: bad" in json.loads(JsonFormatter().format(rec))["exc"]


def test_redacting_filter_scrubs_message_args_and_extras() -> None:
    rec = record("calling https://api/bot%s/send", SECRET, url=f"x{SECRET}y")
    RedactingFilter([SECRET, "short"]).filter(rec)
    out = JsonFormatter().format(rec)
    assert SECRET not in out and REDACTED in out


def test_secret_values_and_configure(restore_root: None) -> None:
    settings = CoreSettings(_env_file=None, telegram_bot_token=SECRET, log_level="debug")  # type: ignore[arg-type]
    assert secret_values(settings) == [SECRET]
    configure_logging(settings)
    root = logging.getLogger()
    assert root.level == logging.DEBUG and len(root.handlers) == 1
    assert logging.getLogger("httpx").level == logging.WARNING


def test_configured_logging_never_prints_token_urls(
    restore_root: None, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = CoreSettings(_env_file=None, telegram_bot_token=SECRET)  # type: ignore[arg-type]
    configure_logging(settings)
    url = f"https://api.telegram.org/bot{SECRET}/sendMessage"
    logging.getLogger("httpx").info("HTTP Request: POST %s", url)  # silenced (WARNING)
    logging.getLogger("uvicorn.access").info("GET /talk/secret-link-token")  # silenced
    logging.getLogger("hackpilot.arrival.x").error("failed calling %s", url)  # redacted
    err = capsys.readouterr().err
    assert SECRET not in err and "secret-link-token" not in err
    assert REDACTED in err
