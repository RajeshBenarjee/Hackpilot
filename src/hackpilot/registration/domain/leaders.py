"""Which team leaders go to the shared ``Leaders`` tab, and with what values. Pure."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from hackpilot.core.sheets.leaders_tab import (
    LEADERS_DATETIME_FORMAT,
    LEADERS_TIMEZONE,
    TRAVEL_MODES,
)
from hackpilot.registration.domain.entities import IssueCode, Participant, Role, Team

_TZ = ZoneInfo(LEADERS_TIMEZONE)


@dataclass(frozen=True, slots=True)
class LeaderRow:
    """A row registration owns in the Leaders tab (``row_id`` = team id)."""

    row_id: str
    leader_name: str
    phone: str
    group_name: str
    mode: str
    station: str
    expected_arrival: datetime

    def cells(self) -> dict[str, str]:
        """The registration-owned columns, formatted per the shared contract."""
        return {
            "leader_name": self.leader_name,
            "phone": self.phone,
            "group_name": self.group_name,
            "mode": self.mode,
            "station": self.station,
            "expected_arrival": self.expected_arrival.astimezone(_TZ).strftime(
                LEADERS_DATETIME_FORMAT
            ),
        }


@dataclass(frozen=True, slots=True)
class SkippedTeam:
    team_id: str
    reason: str


def leader_rows(
    participants: Sequence[Participant],
    teams: Sequence[Team],
    station_modes: Mapping[str, str],
) -> tuple[list[LeaderRow], list[SkippedTeam]]:
    """Rows arrival can call, plus the teams that cannot be synced yet (and why)."""
    by_id = {p.id: p for p in participants}
    rows: list[LeaderRow] = []
    skipped: list[SkippedTeam] = []
    for team in sorted(teams, key=lambda t: t.team_id):
        leader = by_id.get(team.leader_participant_id)
        mode = station_modes.get(leader.arrival_station, "") if leader else ""
        if leader is None:
            reason = _no_leader_reason(team, participants)
        elif not leader.phone:
            reason = "leader has no valid phone"
        elif not leader.arrival_station:
            reason = "leader has no arrival station"
        elif mode not in TRAVEL_MODES:
            reason = "arrival station is not a known train/bus station"
        elif leader.arrival_time is None:
            reason = "leader has no valid arrival time"
        else:
            rows.append(
                LeaderRow(
                    row_id=team.team_id,
                    leader_name=leader.name,
                    phone=leader.phone,
                    group_name=team.name,
                    mode=mode,
                    station=leader.arrival_station,
                    expected_arrival=leader.arrival_time,
                )
            )
            continue
        skipped.append(SkippedTeam(team.team_id, reason))
    return rows, skipped


def _no_leader_reason(team: Team, participants: Sequence[Participant]) -> str:
    if IssueCode.TEAM_MULTIPLE_LEADERS in team.issues:
        count = sum(1 for p in participants if p.team_id == team.team_id and p.role is Role.LEADER)
        return f"team has {count} leaders: mark exactly one as leader"
    if IssueCode.TEAM_NO_LEADER in team.issues:
        return "team has no leader: mark one member as leader"
    return "team leader is not among the participants"
