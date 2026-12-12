"""Before a live demo sign-up: is this phone, email and team name still unused?

    uv run python scripts/demo_check.py

Asks for the phone and email without echoing them, and for the team name. Reads the
Form answers and the Leaders tab (writes nothing) and says, for each value, whether it
is free. A phone or email that is already in the Form answers would merge the new
sign-up into the old one; a leader phone already on a hand-made Leaders row would keep
the team off the Arrivals board. Nothing it reads is printed.
"""

import getpass
import sys
from collections.abc import Iterable, Mapping, Sequence

from hackpilot.app import AppSettings
from hackpilot.core.config import Mode
from hackpilot.core.phone import normalize_phone
from hackpilot.core.sheets.leaders_tab import OWNER_COLUMN, REGISTRATION_OWNER
from hackpilot.registration.domain.cleaning import team_key
from hackpilot.registration.domain.fields import canonical_fields
from hackpilot.registration.domain.normalize import normalize_email


def check_identity(
    answers: Iterable[Mapping[str, str]],
    leaders: Iterable[Mapping[str, str]],
    phone: str,
    email: str,
    team: str,
    region: str = "IN",
) -> list[str]:
    """One line per value: "free" or why it is not. Never echoes what it compared."""
    want_phone = normalize_phone(phone, region) if phone.strip() else None
    want_email = normalize_email(email)[0] if email.strip() else ""
    want_team = team_key(team)
    used_phone = used_email = used_team = False
    for row in answers:
        f = canonical_fields(row)
        if want_phone and normalize_phone(f.get("phone", ""), region) == want_phone:
            used_phone = True
        if want_email and normalize_email(f.get("email", ""))[0] == want_email:
            used_email = True
        if want_team and team_key(f.get("team_name", "")) == want_team:
            used_team = True
    on_manual_row = bool(want_phone) and any(
        r.get(OWNER_COLUMN, "").strip() != REGISTRATION_OWNER
        and normalize_phone(r.get("phone", ""), region) == want_phone
        for r in leaders
    )
    lines = []
    if phone.strip():
        if want_phone is None:
            lines.append("phone: NOT a valid phone number")
        elif used_phone:
            lines.append("phone: ALREADY USED in a Form answer (the sign-ups would merge)")
        elif on_manual_row:
            lines.append("phone: on a hand-made Leaders row (the team would not reach Arrivals)")
        else:
            lines.append("phone: free")
    if email.strip():
        lines.append(
            "email: ALREADY USED in a Form answer (the sign-ups would merge)"
            if used_email
            else "email: free"
        )
    if team.strip():
        lines.append(
            "team name: ALREADY USED (the new member would join that team)"
            if used_team
            else "team name: free"
        )
    return lines


def _records(values: Sequence[Sequence[str]]) -> list[dict[str, str]]:
    if not values:
        return []
    header = list(values[0])
    return [dict(zip(header, row, strict=False)) for row in values[1:]]


def main() -> int:
    phone = getpass.getpass("Phone (hidden, Enter to skip): ")
    email = getpass.getpass("Email (hidden, Enter to skip): ")
    team = input("Team name (Enter to skip): ")
    settings = AppSettings(mode=Mode.LIVE)
    from hackpilot.core.wiring import open_spreadsheet

    sheet = open_spreadsheet(settings)
    answers = _records(sheet.worksheet(settings.form_responses_tab).get_all_values())
    leaders = _records(sheet.worksheet(settings.google_worksheet_name).get_all_values())
    for line in check_identity(answers, leaders, phone, email, team, settings.phone_region):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
