"""Small catalogs and raw-row builders for registration tests."""

from datetime import date
from itertools import count
from typing import Any

from hackpilot.registration.domain import CatalogEntry, Catalogs, CleaningRules, RawRegistration

CATALOGS = Catalogs(
    colleges=(
        CatalogEntry("Osmania University", aliases=("OU",)),
        CatalogEntry("IIT Hyderabad", aliases=("IITH",)),
        CatalogEntry("BITS Pilani Hyderabad"),
    ),
    cities=(
        CatalogEntry("Hyderabad", attrs={"state": "Telangana"}),
        CatalogEntry("Pune", attrs={"state": "Maharashtra"}),
    ),
    states=(
        CatalogEntry("Telangana", aliases=("TS",)),
        CatalogEntry("Maharashtra", aliases=("MH",)),
    ),
    stations=(
        CatalogEntry(
            "Secunderabad Junction", aliases=("SC", "Secunderabad"), attrs={"mode": "train"}
        ),
        CatalogEntry("MGBS Bus Station", aliases=("MGBS",), attrs={"mode": "bus"}),
    ),
    tracks=(CatalogEntry("AI/ML"), CatalogEntry("Web3"), CatalogEntry("HealthTech")),
    skills=(
        CatalogEntry("Python", aliases=("py",)),
        CatalogEntry("Machine Learning", aliases=("ML",)),
    ),
)
RULES = CleaningRules(team_size_min=2, team_size_max=3, event_date=date(2026, 12, 20))
_ids = count(1)


def row(**overrides: Any) -> dict[str, str]:
    """A clean Google-Form-style row; override any question by our field name."""
    base = {
        "timestamp": "2026-11-01 10:00:00",
        "name": "asha rao",
        "email": "asha@example.com",
        "phone": "98765 43210",
        "college": "Osmania University",
        "city": "Hyderabad",
        "state": "Telangana",
        "gender": "female",
        "team_name": "Byte Me",
        "role": "leader",
        "skills": "py, ML",
        "track": "AI/ML",
        "needs_accommodation": "yes",
        "arrival_station": "Secunderabad Junction",
        "arrival_time": "2026-12-20 09:30",
        "consent": "Yes",
        "source": "insta",
    }
    base.update({k: str(v) for k, v in overrides.items()})
    headers = {
        "timestamp": "Timestamp",
        "name": "Full Name",
        "email": "Email Address",
        "phone": "Phone Number",
        "college": "College",
        "city": "City",
        "state": "State",
        "gender": "Gender",
        "team_name": "Team Name",
        "role": "Role",
        "skills": "Skills",
        "track": "Track",
        "needs_accommodation": "Need accommodation?",
        "arrival_station": "Arrival Station",
        "arrival_time": "Arrival Time",
        "consent": "Consent",
        "source": "Source",
    }
    return {headers[k]: v for k, v in base.items()}


def raw(data: dict[str, str], raw_id: str | None = None) -> RawRegistration:
    return RawRegistration(
        raw_id=raw_id or f"R{next(_ids):04d}",
        origin="form",
        received_at="2026-11-01 10:00:00",
        data=data,
    )
