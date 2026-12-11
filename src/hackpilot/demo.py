"""Run the whole synthetic event end to end, through the HTTP API, in fake mode.

    uv run python -m hackpilot.seed        (once: writes the synthetic data)
    uv run python -m hackpilot.demo        (writes everything to artifacts/demo/)

Every step uses the same endpoints as the dashboard. ``AUTO_APPROVE`` is on, so each
Proposal executes as soon as it is made (the audit log still records every one).
Time runs on a virtual clock: call retries, scheduled posts and the 48-hour feedback
reminder happen in seconds. Nothing leaves the machine: email goes to
``outbox/*.eml``, Telegram and organizer alerts to ``notifications.log``.

To walk through the same lifecycle by hand with manual approvals, start the server
and use the dashboard's "Lifecycle" tab.
"""

import argparse
import csv
import json
import logging
import shutil
import sys
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, TextIO

# Starlette warns about httpx when its TestClient is imported; the demo uses it only as
# an in-process HTTP client, so that notice is noise in the demo output.
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message=r"Using `httpx` with `starlette.testclient`")
    from fastapi.testclient import TestClient

from hackpilot.app import AppSettings, HackPilot, build_hackpilot, create_app
from hackpilot.arrival.config import CallChannel
from hackpilot.core.config import Mode
from hackpilot.core.console_notifier import ConsoleNotifier
from hackpilot.core.mail import OutboxMailer
from hackpilot.core.manual_scheduler import ManualScheduler
from hackpilot.core.paths import ARTIFACTS_DIR, SYNTHETIC_DIR
from hackpilot.core.safety import refuse_in_live
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet
from hackpilot.core.telegram.console_bot import ConsoleTelegramBot

DEMO_DIR = ARTIFACTS_DIR / "demo"
DAY = 24 * 3600


@dataclass
class Demo:
    out: Path
    client: TestClient
    hp: HackPilot
    calls: ManualScheduler
    posts: ManualScheduler
    reminders: ManualScheduler
    echo: Callable[[str], None]
    steps: list[dict[str, Any]] = field(default_factory=list)

    def api(self, method: str, path: str, **kw: Any) -> Any:
        response = self.client.request(method, path, **kw)
        if response.status_code >= 400:
            raise RuntimeError(f"{method} {path} -> {response.status_code}: {response.text}")
        content_type = response.headers.get("content-type", "")
        return response.json() if content_type.startswith("application/json") else response.text

    def step(self, title: str, facts: dict[str, Any]) -> None:
        self.steps.append({"step": title} | facts)
        shown = ", ".join(f"{k}={v}" for k, v in facts.items())
        self.echo(f"[{len(self.steps):>2}] {title}: {shown}")


def build(out: Path, log: TextIO) -> Demo:
    settings = AppSettings(
        _env_file=None,
        mode=Mode.FAKE,
        auto_approve=True,
        call_channel=CallChannel.PHONE,  # scripted calls from data/synthetic/arrivals.csv
        fake_call_delay_seconds=2,
        event_date=date(2026, 12, 20),
        public_base_url="http://127.0.0.1:8000",
    )
    calls, posts, reminders = ManualScheduler(), ManualScheduler(), ManualScheduler()
    hp = build_hackpilot(
        settings,
        spreadsheet=InMemorySpreadsheet(),
        notifier=ConsoleNotifier(log),
        telegram_bot=ConsoleTelegramBot(log),
        scheduler=calls,
        promotion_scheduler=posts,
        postevent_scheduler=reminders,
        promotion_export_dir=out / "promotion",
        mailer=OutboxMailer(out / "outbox"),
        artifacts_dir=out,
    )
    client = TestClient(create_app(hp))
    return Demo(out, client, hp, calls, posts, reminders, print)


def promotion(d: Demo) -> None:
    event = json.loads((SYNTHETIC_DIR / "event.json").read_text(encoding="utf-8"))
    fields = (
        "name",
        "start_date",
        "end_date",
        "venue",
        "city",
        "registration_deadline",
        "audience",
        "tracks",
        "prizes",
        "tagline",
    )
    plan = d.api("POST", "/promotion/plan", json={k: event[k] for k in fields})
    d.posts.advance(30 * DAY)  # every approved post reaches its publish time
    posts = d.api("GET", "/promotion/posts")
    status: dict[str, int] = {}
    for p in posts:
        status[p["status"]] = status.get(p["status"], 0) + 1
    perf = d.api("GET", "/promotion/performance")
    d.step(
        "Promotion",
        {
            "posts": len(plan["posts"]),
            **{s.lower(): n for s, n in sorted(status.items())},
            "top_source": max(perf, key=lambda r: r["signups"])["channel"] if perf else "-",
        },
    )


def registration(d: Demo) -> None:
    ingest = d.api("POST", "/registration/ingest-form")
    report = ingest["report"]
    summary = d.api("GET", "/analytics/summary")
    (d.out / "registration_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    d.step(
        "Registration",
        {
            "raw_rows": ingest["new"],
            "participants": report["participants"],
            "teams": report["teams"],
            "merged": report["duplicates_merged"],
            "rejected": len(report["rejected"]),
            "action_items": len(summary["action_items"]),
            "leaders_synced": len(d.api("GET", "/status")),
        },
    )


def logistics(d: Demo) -> None:
    rooms = d.api("POST", "/logistics/rooms/plan")
    pickups = d.api("POST", "/logistics/pickups/plan")
    plan = d.api("GET", "/logistics/rooms")
    trips = d.api("GET", "/logistics/pickups")
    d.step(
        "Logistics",
        {
            "rooms": rooms["status"],
            "housed": plan["guests"] - len(plan["unassigned"]),
            "without_bed": len(plan["unassigned"]),
            "pickups": pickups["status"],
            "trips": len(trips["trips"]),
            "unscheduled": len(trips["unserved"]),
        },
    )


def arrivals(d: Demo) -> None:
    started = d.api("POST", "/start-calls")
    for _ in range(6):  # results arrive, retries fire, escalations happen
        d.calls.advance(600)
    statuses: dict[str, int] = {}
    for row in d.api("GET", "/status"):
        statuses[row["status"]] = statuses.get(row["status"], 0) + 1
    replans = [p for p in d.api("GET", "/proposals") if p["kind"] == "logistics.pickup_replan"]
    d.step(
        "Arrival calls",
        {
            "called": len(started["started"]),
            "provider_errors_retried": len(started["failed"]),
            **{s.lower(): n for s, n in sorted(statuses.items())},
            "pickup_replans": sum(1 for p in replans if p["status"] == "EXECUTED"),
        },
    )


def judging(d: Demo) -> None:
    panels = d.api("POST", "/judging/panels/plan")
    simulated = d.api("POST", "/judging/simulate")
    board = d.api("GET", "/judging/leaderboard")
    published = d.api("POST", "/judging/results/publish")
    overall = board["overall"]
    d.step(
        "Judging",
        {
            "panels": panels["status"],
            "scores": simulated["submitted"],
            "winner": overall[0]["team_name"] if overall else "-",
            "tied_teams": sum(1 for s in overall if s["tied"]),
            "results": published["status"],
        },
    )


def post_event(d: Demo) -> None:
    certificates = d.api("POST", "/postevent/certificates/send")
    d.reminders.advance(2 * DAY)  # the 48 h feedback reminder
    reminders = [
        p for p in d.api("GET", "/proposals") if p["kind"] == "postevent.feedback_reminders"
    ]
    feedback = d.api("GET", "/postevent/feedback")
    report = d.api("POST", "/postevent/report")
    purge = d.api("POST", "/postevent/purge")
    d.step(
        "Post-event",
        {
            "certificates": certificates["result"],
            "reminders": reminders[-1]["result"] if reminders else "-",
            "responses": feedback["responses"],
            "nps": feedback["nps"],
            "report": Path(report["pdf"]).name,
            "purge": purge["status"],
        },
    )


def dump(d: Demo) -> None:
    """Every tab of the (in-memory) spreadsheet as CSV, plus the audit log and summary."""
    sheet = d.hp.spreadsheet
    assert isinstance(sheet, InMemorySpreadsheet)
    tabs = d.out / "sheet"
    tabs.mkdir(parents=True, exist_ok=True)
    for title in sheet.titles():
        name = "".join(c if c.isalnum() else "_" for c in title)
        with (tabs / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
            csv.writer(fh, lineterminator="\n").writerows(sheet.worksheet(title).get_all_values())
    audit = d.api("GET", "/audit-log")
    (d.out / "audit_log.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    (d.out / "summary.json").write_text(json.dumps(d.steps, indent=2), encoding="utf-8")
    lines = [
        "# HackPilot lifecycle demo",
        "",
        f"{len(audit)} proposals executed (AUTO_APPROVE).",
        "",
    ]
    for s in d.steps:
        lines.append(f"## {s['step']}")
        lines += [f"- {k}: {v}" for k, v in s.items() if k != "step"]
        lines.append("")
    lines += ["## Files", ""]
    for path in sorted(p for p in d.out.rglob("*") if p.is_dir()):
        count = sum(1 for f in path.iterdir() if f.is_file())
        lines.append(f"- {path.relative_to(d.out).as_posix()}/: {count} files")
    (d.out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    d.step(
        "Files", {"folder": str(d.out), "audit_entries": len(audit), "tabs": len(sheet.titles())}
    )


STEPS: tuple[Callable[[Demo], None], ...] = (
    promotion,
    registration,
    logistics,
    arrivals,
    judging,
    post_event,
    dump,
)


def run(out: Path = DEMO_DIR, echo: Callable[[str], None] = print) -> list[dict[str, Any]]:
    if not (SYNTHETIC_DIR / "event.json").exists():
        raise SystemExit("No synthetic data: run  uv run python -m hackpilot.seed  first")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    logging.getLogger("hackpilot").setLevel(logging.WARNING)
    with (out / "notifications.log").open("w", encoding="utf-8") as log:
        demo = build(out, log)
        demo.echo = echo
        with demo.client:
            for step in STEPS:
                step(demo)
    return demo.steps


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m hackpilot.demo",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--out", type=Path, default=DEMO_DIR, help="output folder (wiped first)")
    args = parser.parse_args(argv)
    refuse_in_live("python -m hackpilot.demo")
    run(args.out)
    print(f"Done. Open {args.out / 'README.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
