"""Use case: registration analytics as JSON-ready structures."""

from collections import Counter
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from typing import Any

from hackpilot.registration.domain import CleaningReport, Gender, IssueCode, Participant
from hackpilot.registration.ports import ParticipantStore

UNKNOWN = "(unknown)"
ARRIVAL_WINDOW_MINUTES = 30


def counts(values: Iterable[str], top: int | None = None) -> list[dict[str, Any]]:
    """``[{"value", "count"}]`` by count (desc), then value; blanks become "(unknown)"."""
    tally = Counter(v or UNKNOWN for v in values)
    ordered = sorted(tally.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"value": v, "count": n} for v, n in ordered[:top]]


def registrations_over_time(participants: Iterable[Participant]) -> list[dict[str, Any]]:
    per_day = Counter(p.created_at.date().isoformat() for p in participants if p.created_at)
    total = 0
    series = []
    for day in sorted(per_day):
        total += per_day[day]
        series.append({"date": day, "count": per_day[day], "cumulative": total})
    return series


def gender_ratio(participants: list[Participant]) -> list[dict[str, Any]]:
    tally = Counter(p.gender.value for p in participants)
    total = len(participants) or 1
    return [
        {"gender": g.value, "count": tally[g.value], "share": round(tally[g.value] / total, 4)}
        for g in Gender
    ]


def accommodation_by_gender(participants: list[Participant]) -> list[dict[str, Any]]:
    return [
        {
            "gender": g.value,
            "needs_accommodation": sum(
                1 for p in participants if p.gender is g and p.needs_accommodation
            ),
            "participants": sum(1 for p in participants if p.gender is g),
        }
        for g in Gender
    ]


def window_start(moment: datetime, minutes: int = ARRIVAL_WINDOW_MINUTES) -> datetime:
    floored = moment.replace(second=0, microsecond=0)
    return floored - timedelta(minutes=floored.minute % minutes)


def arrival_histogram(participants: list[Participant]) -> list[dict[str, Any]]:
    """Per station, arrivals per 30-minute window (feeds pickup planning)."""
    per_station: dict[str, Counter[str]] = {}
    for p in participants:
        if p.arrival_time is None:
            continue
        station = p.arrival_station or UNKNOWN
        per_station.setdefault(station, Counter())[window_start(p.arrival_time).isoformat()] += 1
    return [
        {
            "station": station,
            "total": sum(windows.values()),
            "windows": [{"start": w, "count": windows[w]} for w in sorted(windows)],
        }
        for station, windows in sorted(per_station.items())
    ]


def report_to_dict(report: CleaningReport) -> dict[str, Any]:
    return {
        "raw_rows": report.raw_rows,
        "participants": report.participants,
        "teams": report.teams,
        "rejected": [
            {
                "raw_id": r.raw_id,
                "reasons": [c.value for c in r.reasons],
                "name": r.name,
                "email": r.masked_email,
                "phone": r.masked_phone,
                "team": r.team_name,
            }
            for r in report.rejected
        ],
        "action_items": action_items(report),
        "rejected_by_reason": dict(
            sorted(Counter(c.value for r in report.rejected for c in r.reasons).items())
        ),
        "duplicates_merged": len(report.merges),
        "merges": [
            {"kept": m.kept_raw_id, "merged": m.merged_raw_id, "matched_on": m.matched_on}
            for m in report.merges
        ],
        "issue_counts": dict(report.issue_counts),
        "team_issue_counts": dict(report.team_issue_counts),
        "standardized": dict(report.standardized),
    }


def action_items(report: CleaningReport) -> list[dict[str, str]]:
    """What organizers must fix: teams arrival cannot call, consent to collect."""
    items = [
        {"kind": "team", "id": a.team_id, "title": a.team_name, "reason": a.reason}
        for a in report.action_items
    ]
    items += [
        {
            "kind": "registration",
            "id": r.raw_id,
            "title": r.name or "(no name)",
            "reason": "no consent: ask them to re-submit with consent"
            if IssueCode.NO_CONSENT in r.reasons
            else ", ".join(c.value for c in r.reasons),
        }
        for r in report.rejected
    ]
    return items


def data_quality(report: CleaningReport, participants: list[Participant]) -> dict[str, Any]:
    flagged = sum(1 for p in participants if p.issues)
    return report_to_dict(report) | {
        "participants_with_issues": flagged,
        "clean_share": round(1 - flagged / len(participants), 4) if participants else 1.0,
    }


class AnalyticsService:
    def __init__(self, store: ParticipantStore, report: Callable[[], CleaningReport]) -> None:
        self._store = store
        self._report = report

    def _people(self) -> list[Participant]:
        return self._store.participants()

    def registrations_over_time(self) -> list[dict[str, Any]]:
        return registrations_over_time(self._people())

    def breakdown(self, field: str, top: int | None = None) -> list[dict[str, Any]]:
        """``field`` is one of college, city, state, track, source."""
        return counts((str(getattr(p, field)) for p in self._people()), top)

    def skills(self, top: int | None = None) -> list[dict[str, Any]]:
        return counts((s for p in self._people() for s in p.skills), top)

    def gender(self) -> list[dict[str, Any]]:
        return gender_ratio(self._people())

    def accommodation(self) -> list[dict[str, Any]]:
        return accommodation_by_gender(self._people())

    def arrivals(self) -> list[dict[str, Any]]:
        return arrival_histogram(self._people())

    def data_quality(self) -> dict[str, Any]:
        return data_quality(self._report(), self._people())

    def summary(self) -> dict[str, Any]:
        people = self._people()
        report = self._report()
        return {
            "participants": len(people),
            "teams": len(self._store.teams()),
            "registrations_over_time": registrations_over_time(people),
            "colleges": counts((p.college for p in people), 10),
            "cities": counts((p.city for p in people), 10),
            "states": counts(p.state for p in people),
            "tracks": counts(p.track for p in people),
            "skills": counts((s for p in people for s in p.skills), 15),
            "gender": gender_ratio(people),
            "accommodation": accommodation_by_gender(people),
            "arrivals": arrival_histogram(people),
            "sources": counts(p.source for p in people),
            "data_quality": data_quality(report, people),
            "action_items": action_items(report),
        }
