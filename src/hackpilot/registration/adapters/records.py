"""Participant / Team <-> Sheet records (``Participants`` and ``Teams`` tabs)."""

from collections.abc import Mapping
from datetime import datetime

from hackpilot.core.ports import RepositoryError
from hackpilot.registration.domain import Gender, IssueCode, Participant, Role, Team

PARTICIPANT_COLUMNS = (
    "id",
    "name",
    "email",
    "phone",
    "college",
    "city",
    "state",
    "gender",
    "team_id",
    "role",
    "skills",
    "track",
    "needs_accommodation",
    "arrival_station",
    "arrival_time",
    "consent",
    "source",
    "created_at",
    "issues",
    "raw_ids",
)
TEAM_COLUMNS = ("team_id", "name", "leader_participant_id", "track", "college", "size", "issues")
LIST_SEPARATOR = "; "


def _join(values: tuple[str, ...]) -> str:
    return LIST_SEPARATOR.join(values)


def _split(text: str) -> tuple[str, ...]:
    return tuple(v.strip() for v in text.split(";") if v.strip())


def _time(value: datetime | None) -> str:
    return value.isoformat() if value else ""


def _parse_time(text: str) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def participant_to_record(p: Participant) -> dict[str, str]:
    return {
        "id": p.id,
        "name": p.name,
        "email": p.email,
        "phone": p.phone,
        "college": p.college,
        "city": p.city,
        "state": p.state,
        "gender": p.gender.value,
        "team_id": p.team_id,
        "role": p.role.value,
        "skills": _join(p.skills),
        "track": p.track,
        "needs_accommodation": "yes" if p.needs_accommodation else "no",
        "arrival_station": p.arrival_station,
        "arrival_time": _time(p.arrival_time),
        "consent": "yes" if p.consent else "no",
        "source": p.source,
        "created_at": _time(p.created_at),
        "issues": _join(tuple(i.value for i in p.issues)),
        "raw_ids": _join(p.raw_ids),
    }


def record_to_participant(r: Mapping[str, str]) -> Participant:
    try:
        return Participant(
            id=r["id"],
            name=r.get("name", ""),
            email=r.get("email", ""),
            phone=r.get("phone", ""),
            college=r.get("college", ""),
            city=r.get("city", ""),
            state=r.get("state", ""),
            gender=Gender(r.get("gender") or "undisclosed"),
            team_id=r.get("team_id", ""),
            role=Role(r.get("role") or "member"),
            skills=_split(r.get("skills", "")),
            track=r.get("track", ""),
            needs_accommodation=r.get("needs_accommodation", "") == "yes",
            arrival_station=r.get("arrival_station", ""),
            arrival_time=_parse_time(r.get("arrival_time", "")),
            consent=r.get("consent", "") == "yes",
            source=r.get("source", ""),
            created_at=_parse_time(r.get("created_at", "")),
            issues=tuple(IssueCode(i) for i in _split(r.get("issues", ""))),
            raw_ids=_split(r.get("raw_ids", "")),
        )
    except (KeyError, ValueError) as exc:
        raise RepositoryError(f"Malformed participant row: {exc}") from exc


def team_to_record(t: Team) -> dict[str, str]:
    return {
        "team_id": t.team_id,
        "name": t.name,
        "leader_participant_id": t.leader_participant_id,
        "track": t.track,
        "college": t.college,
        "size": str(t.size),
        "issues": _join(tuple(i.value for i in t.issues)),
    }


def record_to_team(r: Mapping[str, str]) -> Team:
    try:
        return Team(
            team_id=r["team_id"],
            name=r.get("name", ""),
            leader_participant_id=r.get("leader_participant_id", ""),
            track=r.get("track", ""),
            college=r.get("college", ""),
            size=int(r.get("size") or 0),
            issues=tuple(IssueCode(i) for i in _split(r.get("issues", ""))),
        )
    except (KeyError, ValueError) as exc:
        raise RepositoryError(f"Malformed team row: {exc}") from exc
