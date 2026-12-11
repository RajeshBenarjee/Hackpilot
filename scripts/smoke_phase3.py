"""Live smoke test: read the real Google Sheet and send one Telegram message.

    uv run python scripts/smoke_phase3.py            # read Sheet + 1 organizer message
    uv run python scripts/smoke_phase3.py --no-send  # read only

Uses the live adapters regardless of MODE. Never writes to the Sheet.
"""

import argparse
import sys

from hackpilot.arrival.config import load_settings
from hackpilot.arrival.container import build_sheet_repository, build_telegram_notifier
from hackpilot.arrival.ports import PortError
from hackpilot.core.logging_setup import configure_logging


def _mask(phone: str) -> str:
    return "*" * max(len(phone) - 4, 0) + phone[-4:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-send", action="store_true", help="skip the Telegram message")
    args = parser.parse_args()

    settings = load_settings()
    configure_logging(settings)

    try:
        repo = build_sheet_repository(settings)
        leaders = repo.list_all()
    except PortError as exc:
        print(f"SHEET FAIL: {exc}")
        return 1

    print(f"SHEET OK: {len(leaders)} leaders parsed")
    if repo.last_skipped_rows:
        print(f"  WARNING: malformed Sheet rows skipped: {list(repo.last_skipped_rows)} (see log)")
    for leader in leaders:
        print(
            f"  {leader.row_id} | {leader.name} | {_mask(leader.phone)} | {leader.mode.value} | "
            f"{leader.station} | {leader.expected_arrival:%Y-%m-%d %H:%M %Z} | "
            f"{leader.coordinator} | {leader.status.value}"
        )
    unmapped = sorted(
        {leader.coordinator for leader in leaders} - set(settings.telegram_coordinator_chat_ids)
    )
    if unmapped:
        print(f"  WARNING: coordinators without a Telegram chat id: {unmapped}")

    if args.no_send:
        return 0
    try:
        build_telegram_notifier(settings).notify_organizer(
            f"Travel agent smoke test: read {len(leaders)} leaders from the Sheet. "
            "Telegram alerts are working."
        )
    except PortError as exc:
        print(f"TELEGRAM FAIL: {exc}")
        if "chat not found" in str(exc) or "initiate conversation" in str(exc):
            print("  Open your bot in Telegram and send it /start from the organizer account.")
        return 1
    print("TELEGRAM OK: test message sent to the organizer chat")
    return 0


if __name__ == "__main__":
    sys.exit(main())
