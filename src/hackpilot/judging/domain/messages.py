"""Message texts for judges, team leaders and organizers."""

from collections.abc import Sequence

from hackpilot.judging.domain.entities import CRITERIA, SCORE_MAX, SCORE_MIN, Slot, Standing


def judge_email(
    judge_name: str, room: str, rows: Sequence[tuple[Slot, str, str]], event: str
) -> tuple[str, str]:
    """``rows``: (slot, team name, one-time scoring link)."""
    lines = [
        f"Dear {judge_name},",
        "",
        f"Thank you for judging {event}. You are on the panel in {room}.",
        f"Score each team on {', '.join(CRITERIA)} ({SCORE_MIN}-{SCORE_MAX}).",
        "Each link works once.",
        "",
    ]
    for slot, team, link in rows:
        lines.append(f"{slot.start:%H:%M}-{slot.end:%H:%M}  {team}: {link}")
    lines += [
        "",
        "Scores from all judges are normalised, so use the full scale freely.",
        "",
        "Thank you!",
    ]
    return f"{event}: your judging schedule ({room})", "\n".join(lines)


def leader_slot_email(leader: str, team: str, slot: Slot, event: str) -> tuple[str, str]:
    first = leader.split()[0] if leader.split() else leader
    body = (
        f"Hi {first},\n\n"
        f"Team {team} presents in {slot.room} at {slot.start:%H:%M} on {slot.start:%d %b} "
        f"({(slot.end - slot.start).seconds // 60} minutes including questions). Please be at "
        "the room 10 minutes early with your demo ready.\n\nGood luck!\nThe organizing team"
    )
    return f"{event}: your judging slot ({slot.start:%H:%M}, {slot.room})", body


def results_summary(rows: Sequence[tuple[Standing, str]]) -> str:
    lines = ["Results published:"]
    for s, award in rows:
        if award:
            tie = " (tie)" if s.tied else ""
            lines.append(f"- {award}: {s.team_name} ({s.team_id}){tie}")
    ties = sorted({s.rank for s, _ in rows if s.tied})
    if ties:
        lines.append(
            f"Tied ranks: {', '.join(map(str, ties))} (shared after every tie-break; "
            "organizers decide)"
        )
    return "\n".join(lines)
