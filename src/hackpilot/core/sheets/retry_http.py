"""A gspread HTTP client that retries briefly when Google is busy (429, 408, 5xx)."""

import logging
import time
from typing import Any

import gspread
from gspread.exceptions import APIError
from requests import Response

logger = logging.getLogger(__name__)

RETRY_WAITS = (1.0, 2.0, 4.0)  # then the error is raised (about 7 s in total)


def retryable(code: int) -> bool:
    return code in (408, 429) or code >= 500


class RetryingHTTPClient(gspread.HTTPClient):
    waits: tuple[float, ...] = RETRY_WAITS

    def request(self, *args: Any, **kwargs: Any) -> Response:
        for wait in (*self.waits, None):
            try:
                return super().request(*args, **kwargs)
            except APIError as exc:
                if wait is None or not retryable(exc.code):
                    raise
                logger.warning(
                    "Google Sheets is busy; retrying", extra={"status": exc.code, "wait_s": wait}
                )
                time.sleep(wait)
        raise AssertionError("unreachable")  # pragma: no cover
