"""Assistant ``variableValues`` shared by phone and web calls (names used in the prompt)."""

from hackpilot.arrival.adapters.sheet_mapper import format_datetime
from hackpilot.arrival.domain import TeamLeader


def call_variables(leader: TeamLeader) -> dict[str, str]:
    return {
        "row_id": leader.row_id,
        "leader_name": leader.name,
        "group_name": leader.group_name,
        "travel_mode": leader.mode.value,
        "station": leader.station,
        "expected_arrival": format_datetime(leader.expected_arrival),
        "coordinator": leader.coordinator,
        "attempt": str(leader.attempts),
    }
