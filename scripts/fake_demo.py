"""Fake-mode demo: the whole flow in a few seconds, no accounts needed.

    uv run python scripts/fake_demo.py

Loads data/leaders.csv into memory, "calls" every leader with scripted
outcomes, prints the coordinator/organizer alerts, retries after a short
delay and prints the final status table.
"""

import sys
import time

from hackpilot.arrival.config import CallChannel, load_settings
from hackpilot.arrival.container import build_container
from hackpilot.core.config import Mode
from hackpilot.core.logging_setup import configure_logging


def main() -> int:
    settings = load_settings().model_copy(
        update={
            "mode": Mode.FAKE,
            "call_channel": CallChannel.PHONE,  # scripted call simulation
            "retry_delay_seconds": 3,
            "fake_call_delay_seconds": 1,
            "call_timeout_seconds": 30,
            "log_level": "WARNING",
        }
    )
    configure_logging(settings)
    container = build_container(settings)
    try:
        report = container.campaign.start()
        print(f"Calls started: {report.started}  failed to place: {report.failed}\n")
        deadline = time.monotonic() + 20
        settled = {"CONFIRMED", "DELAYED", "ESCALATED"}
        while time.monotonic() < deadline:
            if all(x.status.value in settled for x in container.repository.list_all()):
                break
            time.sleep(0.2)
        print("\nFinal status:")
        for leader in container.repository.list_all():
            print(
                f"  {leader.row_id}  {leader.name:<20} {leader.status.value:<10} "
                f"attempts={leader.attempts}  {leader.notes}"
            )
    finally:
        container.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
