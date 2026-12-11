"""Read-only preflight for MODE=live: settings, the Google Sheet, and the linked Form.

    uv run python scripts/check_live.py

Changes nothing: it creates no tab and writes no cell. It prints counts and column
names only, never an answer, name, email or phone number. Exit code 1 when something
would stop live mode from working.
"""

from collections import Counter
from typing import Any

from hackpilot.app import AppSettings
from hackpilot.core.config import Mode
from hackpilot.core.ports import RepositoryError
from hackpilot.core.sheets.spreadsheet import GspreadSpreadsheet
from hackpilot.registration.adapters.catalog_csv import load_catalogs
from hackpilot.registration.adapters.sheet_stores import LinkedFormSource
from hackpilot.registration.container import cleaning_rules
from hackpilot.registration.domain import FormNotLinkedError, clean
from hackpilot.registration.domain.fields import FIELD_ALIASES, header_key

# Questions the Form needs for teams, pickups and arrival calls to work.
NEEDED = ("name", "email", "phone", "team_name", "role", "consent")
USEFUL = ("college", "city", "track", "needs_accommodation", "arrival_station", "arrival_time")
# Sheet locales that write dates day-first, as the cleaner reads them (dd/mm/yyyy).
DAY_FIRST_LOCALES = ("en_IN", "en_GB", "hi_IN", "te_IN", "ta_IN", "kn_IN", "ml_IN", "mr_IN")

problems = 0


def say(level: str, text: str) -> None:
    global problems
    if level == "FAIL":
        problems += 1
    print(f"{level:<5} {text}")


def check_settings(s: AppSettings) -> None:
    print("== Settings (.env)")
    if s.mode is not Mode.LIVE:
        say("info", "MODE is fake in .env; checking as if MODE=live")
    secret = s.session_secret.get_secret_value() if s.session_secret else ""
    if len(secret) < 32:
        say("FAIL", "SESSION_SECRET needs 32+ characters, or nobody can sign in to the portal")
    else:
        say("ok", "SESSION_SECRET set")
    if s.admin_email and s.admin_password_hash:
        say("ok", "ADMIN_EMAIL and ADMIN_PASSWORD_HASH set")
    else:
        say("FAIL", "ADMIN_EMAIL / ADMIN_PASSWORD_HASH missing: no admin can sign in")
    if s.organizer_api_key:
        say("ok", "ORGANIZER_API_KEY set (scripts and /docs)")
    else:
        say("WARN", "ORGANIZER_API_KEY empty: only signed-in users can use the API")
    if s.nvidia_api_key:
        say("ok", "NVIDIA_API_KEY set (LLM post text and reports)")
    else:
        say("info", "NVIDIA_API_KEY empty: posts and reports use rule-based text")
    if s.telegram_bot_token:
        say("ok", "TELEGRAM_BOT_TOKEN set")
    else:
        say("WARN", "TELEGRAM_BOT_TOKEN empty: no Telegram alerts or talk links")
    if s.smtp_host and s.smtp_sender:
        say("ok", "SMTP set (emails are sent)")
    else:
        say("WARN", "SMTP_HOST / SMTP_SENDER empty: emails (judge links, certificates) fail")
    if s.event_date is None:
        say("WARN", "EVENT_DATE empty: time-only arrival answers like '9:30 AM' get no date")
    if s.form_sync_seconds:
        say("ok", f"FORM_SYNC_SECONDS={s.form_sync_seconds:g}: new answers are pulled on a timer")
    else:
        say("info", "FORM_SYNC_SECONDS=0: pull answers with the Registrations page button")


def check_sheet(s: AppSettings) -> GspreadSpreadsheet | None:
    print("== Google Sheet")
    if not s.google_sheet_id:
        say("FAIL", "GOOGLE_SHEET_ID is not set")
        return None
    import gspread

    try:
        client = gspread.service_account(filename=str(s.google_creds_path))
        book: Any = client.open_by_key(s.google_sheet_id)
    except (OSError, ValueError, gspread.exceptions.GSpreadException) as exc:
        say("FAIL", f"Cannot open the Sheet: {exc or type(exc).__name__}")
        say("info", f"Share the Sheet (Editor) with {_client_email(s)}")
        return None
    say("ok", f"Sheet {book.title!r} opens with the service account")
    locale = getattr(book, "locale", "") or ""
    if locale in DAY_FIRST_LOCALES:
        say("ok", f"Sheet locale {locale}: dates are day-first, as the cleaner reads them")
    else:
        say(
            "WARN",
            f"Sheet locale {locale or 'unknown'}: set File > Settings > Locale to India so "
            "Form timestamps are dd/mm/yyyy (otherwise 05/12 can be read as 5 Dec or 12 May)",
        )
    return GspreadSpreadsheet(book)


def _client_email(s: AppSettings) -> str:
    import json

    try:
        data = json.loads(s.google_creds_path.read_text(encoding="utf-8"))
        return str(data.get("client_email", "the service account"))
    except (OSError, ValueError):
        return "the service account in GOOGLE_CREDS_PATH"


def check_form(s: AppSettings, sheet: GspreadSpreadsheet) -> None:
    print("== Google Form answers")
    tabs = sheet.titles()
    say("info", f"Tabs now: {', '.join(tabs) or '(none)'}")
    try:
        rows = LinkedFormSource(sheet, s.form_responses_tab).fetch()
    except FormNotLinkedError as exc:
        say("FAIL", str(exc))
        return
    except RepositoryError as exc:
        say("FAIL", str(exc))
        return
    headers = list(sheet.worksheet(s.form_responses_tab).get_all_values()[:1] or [[]])[0]
    mapped: dict[str, str] = {}
    lookup = {alias: name for name, aliases in FIELD_ALIASES.items() for alias in aliases}
    for header in headers:
        field = lookup.get(header_key(header))
        print(f"      {header!r:<45} -> {field or 'ignored'}")
        if field:
            mapped.setdefault(field, header)
    for field in NEEDED:
        if field not in mapped:
            say("FAIL", f"No question maps to {field!r}; rename one to {FIELD_ALIASES[field][0]!r}")
    for field in USEFUL:
        if field not in mapped:
            say("WARN", f"No question maps to {field!r} (e.g. {FIELD_ALIASES[field][0]!r})")
    if not rows:
        say("WARN", "No answers yet: submit one test answer, then run this again")
        return
    result = clean(rows, load_catalogs(s.catalog_dir), cleaning_rules(s))
    report = result.report
    say(
        "ok",
        f"{len(rows)} answers -> {report.participants} participants in {report.teams} teams, "
        f"{len(report.rejected)} left out",
    )
    reasons = Counter(r.value for row in report.rejected for r in row.reasons)
    for reason, n in reasons.most_common():
        say("WARN", f"left out: {reason} x{n}")
    for issue, n in sorted(report.issue_counts.items(), key=lambda kv: -kv[1]):
        say("info", f"participants with {issue}: {n}")
    for issue, n in sorted(report.team_issue_counts.items(), key=lambda kv: -kv[1]):
        say("info", f"teams with {issue}: {n}")


def main() -> int:
    settings = AppSettings(mode=Mode.LIVE)
    check_settings(settings)
    sheet = check_sheet(settings)
    if sheet is not None:
        check_form(settings, sheet)
    print("== Result")
    print("ready for MODE=live" if problems == 0 else f"{problems} problem(s) to fix first")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
