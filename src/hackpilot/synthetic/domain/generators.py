"""Synthetic event data with deliberate edge cases. Deterministic for a given input.

Edge cases planted on purpose:
* rooms: mixed capacities 1-4 in three buildings; female beds are 3 short of demand
  (someone must stay unassigned, with a reason);
* arrivals: on time, delayed < 30 min, delayed >= 30 min, problem reported, no answer
  (twice -> escalation), provider error then reached;
* judges: 12, two tracks each, varied max load; three sit at colleges that have teams
  (conflict of interest);
* judge styles: harsh, lenient and neutral judges; two same-track teams of identical
  strength (a tie on the leaderboard);
* feedback: positive, negative, mixed and blank answers.
"""

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

SEED = 2026

TRACKS = ("AI/ML", "Web3", "HealthTech", "FinTech", "Sustainability", "Open Innovation")
_FIRST = (
    "Ananya",
    "Rohan",
    "Meera",
    "Arjun",
    "Kavya",
    "Vikram",
    "Sneha",
    "Rahul",
    "Divya",
    "Karthik",
    "Pooja",
    "Siddharth",
    "Lakshmi",
    "Nikhil",
    "Isha",
    "Aditya",
)
_LAST = (
    "Rao",
    "Sharma",
    "Iyer",
    "Reddy",
    "Nair",
    "Gupta",
    "Menon",
    "Kulkarni",
    "Das",
    "Patel",
    "Bose",
    "Varma",
)
_OTHER_COLLEGES = (
    "IISc Bengaluru",
    "University of Hyderabad",
    "NIT Trichy",
    "IIT Delhi",
    "BITS Pilani Goa Campus",
    "Manipal Institute of Technology",
)


@dataclass(frozen=True, slots=True)
class TeamInfo:
    team_id: str
    college: str
    track: str
    size: int


@dataclass(frozen=True, slots=True)
class Person:
    participant_id: str
    email: str
    gender: str  # male | female | other | undisclosed
    needs_accommodation: bool
    team_id: str


def event_details() -> dict[str, object]:
    return {
        "name": "HackPilot Hyderabad 2026",
        "tagline": "36 hours. 100 builders. Real problems.",
        "start_date": "2026-12-20",
        "end_date": "2026-12-21",
        "venue": "T-Hub, Raidurg",
        "city": "Hyderabad",
        "registration_deadline": "2026-12-15",
        "audience": "engineering students across India",
        "tracks": list(TRACKS),
        "prizes": "Rs 3,00,000 in prizes + incubation interviews",
        "judging_start": "2026-12-21T10:00:00+05:30",
        "judging_rooms": ["Hall A", "Hall B", "Hall C"],
        "slot_minutes": 15,
        "buffer_minutes": 5,
    }


def rooms(people: Sequence[Person], female_shortfall: int = 3) -> list[dict[str, str]]:
    """Beds: male demand + 4 spare; female demand - ``female_shortfall``; 2 single
    "any" rooms (for anyone, one person each). Capacities 1-4, three buildings."""
    demand = Counter(p.gender for p in people if p.needs_accommodation)
    plan = (
        ("Block A", "male", demand["male"] + 4),
        ("Block B", "female", max(demand["female"] - female_shortfall, 0)),
    )
    rng = random.Random(SEED + 10)
    found: list[dict[str, str]] = []
    for building, gender, beds in plan:
        number = 0
        while beds > 0:
            capacity = min(beds, rng.choice((4, 4, 3, 2, 1)))
            number += 1
            floor = 1 + (number - 1) // 6
            found.append(
                {
                    "room_id": f"{building[-1]}{floor}{number:02d}",
                    "building": building,
                    "floor": str(floor),
                    "capacity": str(capacity),
                    "gender": gender,
                }
            )
            beds -= capacity
    for n in (1, 2):
        found.append(
            {
                "room_id": f"C10{n}",
                "building": "Guest House",
                "floor": "1",
                "capacity": "1",
                "gender": "any",
            }
        )
    return found


# How a judge might type their own college: judging must still see the conflict.
_INFORMAL = {
    "IIT Hyderabad": "IIT-H",
    "PES University": "PES Univ",
    "College of Engineering Pune": "College of Engg Pune",
}


def judges(teams: Sequence[TeamInfo]) -> list[dict[str, str]]:
    """12 judges, two tracks each (every track covered by 4); J01-J03 sit at the three
    colleges with the most teams (conflict of interest), written informally where we
    know a variant ("IIT-H"). ``max_teams`` is 10 except J04 and J09 (8): judging three
    rooms of <= 9 teams stays feasible."""
    rng = random.Random(SEED + 20)
    top = [c for c, _ in Counter(t.college for t in teams if t.college).most_common(3)]
    found = []
    for n in range(1, 13):
        expertise = (TRACKS[(n - 1) % 6], TRACKS[(n + 2) % 6])
        if n <= len(top):
            college = _INFORMAL.get(top[n - 1], top[n - 1])
        else:
            college = _OTHER_COLLEGES[(n - 1) % len(_OTHER_COLLEGES)]
        found.append(
            {
                "judge_id": f"J{n:02d}",
                "name": f"Dr. {rng.choice(_FIRST)} {rng.choice(_LAST)}",
                "email": f"judge{n:02d}@example.org",
                "college": college,
                "expertise_tracks": "; ".join(expertise),
                "max_teams": "8" if n in (4, 9) else "10",
            }
        )
    return found


def judge_styles() -> list[dict[str, str]]:
    """How each simulated judge scores: bias added to the true strength, and noise."""
    styles = {
        "J02": ("harsh", -2.0),
        "J05": ("harsh", -1.5),
        "J07": ("lenient", 1.5),
        "J10": ("lenient", 2.0),
    }
    return [
        {
            "judge_id": f"J{n:02d}",
            "style": styles.get(f"J{n:02d}", ("neutral", 0.0))[0],
            "bias": f"{styles.get(f'J{n:02d}', ('neutral', 0.0))[1]:.1f}",
            "noise": "1.0",
        }
        for n in range(1, 13)
    ]


def team_strengths(teams: Sequence[TeamInfo]) -> list[dict[str, str]]:
    """True quality 4.0-9.0 per team. Simulated judges add their own bias and per-team
    noise, so even teams of equal strength rarely tie (exact ties are covered by the
    judging tests)."""
    rng = random.Random(SEED + 30)
    ordered = sorted(teams, key=lambda t: t.team_id)
    return [
        {"team_id": team.team_id, "strength": f"{round(rng.uniform(4.0, 9.0), 1):.1f}"}
        for team in ordered
    ]


# Share of leaders per outcome, like a real arrival day: most on time, some a little
# late (< 30 min: DELAYED), a few escalated to a human (>= 30 min late, no answer).
# Every scenario (also "problem") is exercised directly in the arrival tests.
SCENARIO_MIX = (("on_time", 0.70), ("delayed", 0.20), ("escalated", 0.10))
# The first on-time leader also hits one provider error (the call is retried).
_ON_TIME = (("reached", 0, ""), ("on_time", 0, ""))
_PROVIDER_ERROR = ("provider_error_then_reached", 0, "")
_DELAYED = (
    ("delayed_short", 15, "Train running 15 min late"),
    ("delayed_short", 20, "Stuck in traffic near Secunderabad"),
    ("delayed_short", 10, "Bus a little behind schedule"),
    ("delayed_short", 25, "Train held at the outer signal"),
)
_ESCALATED = (
    ("delayed_long", 45, "Bus broke down near Kurnool"),
    ("no_answer", 0, ""),
    ("problem", 0, "Lost luggage at the station, needs help"),
)


def mix_counts(total: int, mix: Sequence[tuple[str, float]] = SCENARIO_MIX) -> dict[str, int]:
    """Largest-remainder rounding: counts per outcome that add up to ``total``."""
    exact = {name: total * share for name, share in mix}
    counts = {name: int(value) for name, value in exact.items()}
    by_remainder = sorted(mix, key=lambda m: (-(exact[m[0]] - counts[m[0]]), m[0]))
    for name, _ in by_remainder[: total - sum(counts.values())]:
        counts[name] += 1
    return counts


def arrival_scenarios(team_ids: Sequence[str]) -> list[dict[str, str]]:
    """One scripted call outcome per team, in the ``SCENARIO_MIX`` proportions
    (23 teams: 16 on time incl. one provider error, 5 delayed, 2 escalated), assigned
    to teams by a seeded shuffle."""
    ordered = sorted(team_ids)
    shuffled = ordered[:]
    random.Random(SEED + 50).shuffle(shuffled)
    variants = {"on_time": _ON_TIME, "delayed": _DELAYED, "escalated": _ESCALATED}
    chosen: dict[str, tuple[str, int, str]] = {}
    position = 0
    for outcome, count in mix_counts(len(ordered)).items():
        options = variants[outcome]
        for index in range(count):
            first_on_time = outcome == "on_time" and index == 0
            chosen[shuffled[position]] = (
                _PROVIDER_ERROR if first_on_time else options[index % len(options)]
            )
            position += 1
    return [
        {
            "team_id": team_id,
            "scenario": chosen[team_id][0],
            "delay_minutes": str(chosen[team_id][1]),
            "notes": chosen[team_id][2],
        }
        for team_id in ordered
    ]


def coordinators(stations: Sequence[str]) -> list[dict[str, str]]:
    """One pickup coordinator per arrival station (console Telegram chats in fake mode)."""
    rng = random.Random(SEED + 40)
    return [
        {
            "name": f"{rng.choice(_FIRST)} {rng.choice(_LAST)} (coord)",
            "station": station,
            "chat_id": f"console-coord-{i + 1}",
        }
        for i, station in enumerate(sorted(stations))
    ]


def users(
    coordinator_rows: Sequence[dict[str, str]], judge_rows: Sequence[dict[str, str]]
) -> list[dict[str, str]]:
    """Web-portal sign-ins for the demo: one admin, a coordinator per station and every
    judge. No password hashes here: fake mode gives everyone the demo password."""
    rows = [{"email": "admin@example.org", "name": "Event Admin", "role": "admin"}]
    rows += [
        {
            "email": f"coord{i + 1}@example.org",
            "name": c["name"],
            "role": "coordinator",
            "station": c["station"],
        }
        for i, c in enumerate(coordinator_rows)
    ]
    rows += [
        {"email": j["email"], "name": j["name"], "role": "judge", "judge_id": j["judge_id"]}
        for j in judge_rows
    ]
    columns = ("email", "name", "role", "station", "judge_id")
    return [{c: r.get(c, "") for c in columns} for r in rows]


def vehicles() -> list[dict[str, str]]:
    """The pickup fleet: mixed sizes, so packing matters."""
    fleet = [
        ("V1", "tempo traveller", 12),
        ("V2", "tempo traveller", 12),
        ("V3", "SUV", 6),
        ("V4", "SUV", 6),
        ("V5", "car", 4),
        ("V6", "car", 4),
        ("V7", "mini bus", 20),
    ]
    return [{"vehicle_id": v, "type": t, "capacity": str(c)} for v, t, c in fleet]


_LIKED = (
    "The mentors were amazing and very approachable.",
    "Great problem statements and smooth check-in.",
    "Loved the food and the 2 AM chai!",
    "Well organised, pickups were on time.",
)
_BETTER = (
    "Wi-Fi kept dropping in Hall B.",
    "Judging felt rushed, only 5 minutes to demo.",
    "Rooms were too far from the venue.",
    "More vegetarian options please.",
)


def feedback_responses(people: Sequence[Person], submitted: date) -> list[dict[str, str]]:
    """~80% respond; tone cycles positive / negative / mixed / blank."""
    rng = random.Random(SEED + 50)
    rows = []
    for index, person in enumerate(sorted(people, key=lambda p: p.participant_id)):
        if rng.random() > 0.8:
            continue  # did not respond (gets the 48 h reminder)
        tone = ("positive", "negative", "mixed", "blank")[index % 4]
        rating, nps = {
            "positive": (5, rng.choice((9, 10))),
            "negative": (2, rng.choice((2, 3, 4))),
            "mixed": (3, rng.choice((6, 7, 8))),
            "blank": (4, 8),
        }[tone]
        liked = "" if tone in ("negative", "blank") else rng.choice(_LIKED)
        better = "" if tone in ("positive", "blank") else rng.choice(_BETTER)
        when = datetime.combine(submitted, datetime.min.time()) + timedelta(minutes=17 * index)
        rows.append(
            {
                "Timestamp": when.strftime("%Y-%m-%d %H:%M:%S"),
                "Email Address": person.email,
                "Overall rating (1-5)": str(rating),
                "How likely are you to recommend us? (0-10)": str(nps),
                "What did you like?": liked,
                "What could be better?": better,
            }
        )
    return rows
