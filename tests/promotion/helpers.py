"""Shared promotion test data."""

from datetime import date, datetime

from hackpilot.promotion.domain import TIMEZONE, EventDetails

EVENT = EventDetails(
    name="HackPilot Hyderabad 2026",
    start_date=date(2026, 12, 20),
    end_date=date(2026, 12, 21),
    venue="T-Hub",
    city="Hyderabad",
    registration_deadline=date(2026, 12, 15),
    tracks=("AI/ML", "Web3"),
    prizes="Rs 3 lakh",
    tagline="36 hours. 100 builders.",
)
NOW = datetime(2026, 11, 1, 10, 0, tzinfo=TIMEZONE)  # 44 days before the deadline


def at(day: int, month: int = 11, hour: int = 18) -> datetime:
    return datetime(2026, month, day, hour, 0, tzinfo=TIMEZONE)
