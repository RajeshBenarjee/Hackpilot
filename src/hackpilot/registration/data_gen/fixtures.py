"""Deterministic fake registrations, rooms and judges (stdlib ``random`` with a fixed seed).

The raw registrations imitate a Google Form export with deliberately dirty
rows, planted at fixed positions so tests know exactly what cleaning must find:

* 100 people in 25 teams (23 x 4, 1 x 3, 1 x 5 -> one team too large);
  one team has no leader, one has two leaders;
* 6 resubmissions (5 by the same email with different casing, 1 by the same
  phone with a new email) -> 6 merges;
* 5 rejected rows: 3 without consent, 1 without a name, 1 without any contact;
* 6 bad phones, 2 email-domain typos, 8 misspelled colleges, 2 unknown
  colleges, 3 missing colleges, misspelled cities/stations, state abbreviations;
* arrival times in mixed formats, 2 time-only ("9:30 AM", needs EVENT_DATE)
  and 2 unparseable ones.

The output never depends on the clock or the environment.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

import phonenumbers

SEED = 2026
EVENT_DAY = datetime(2026, 12, 20)

FORM_HEADER = (
    "Timestamp",
    "Full Name",
    "Email Address",
    "Phone Number",
    "College",
    "City",
    "State",
    "Gender",
    "Team Name",
    "Role",
    "Skills",
    "Track",
    "Need accommodation?",
    "Arrival Station",
    "Arrival Time",
    "Consent",
    "Source",
)

FIRST = [
    "Aarav",
    "Vivaan",
    "Aditya",
    "Arjun",
    "Sai",
    "Reyansh",
    "Krishna",
    "Ishaan",
    "Rohan",
    "Kabir",
    "Ananya",
    "Diya",
    "Saanvi",
    "Aadhya",
    "Myra",
    "Ira",
    "Kavya",
    "Meera",
    "Riya",
    "Sneha",
    "Nikhil",
    "Rahul",
    "Priya",
    "Pooja",
    "Varun",
    "Karthik",
    "Lakshmi",
    "Harini",
    "Deepak",
    "Tanvi",
    "Yash",
    "Neha",
    "Siddharth",
    "Aisha",
    "Farhan",
    "Zoya",
    "Rajesh",
    "Swathi",
    "Manoj",
    "Bhavana",
]
LAST = [
    "Sharma",
    "Reddy",
    "Rao",
    "Iyer",
    "Nair",
    "Patel",
    "Gupta",
    "Kumar",
    "Singh",
    "Das",
    "Menon",
    "Pillai",
    "Joshi",
    "Kulkarni",
    "Chowdary",
    "Naidu",
    "Verma",
    "Mehta",
    "Bose",
    "Khan",
    "Varma",
    "Shetty",
    "Hegde",
    "Mishra",
]
TEAM_WORDS = [
    "Byte",
    "Code",
    "Null",
    "Pointer",
    "Stack",
    "Quantum",
    "Pixel",
    "Neural",
    "Cloud",
    "Logic",
    "Binary",
    "Async",
    "Kernel",
    "Vector",
    "Lambda",
    "Syntax",
    "Debug",
    "Matrix",
    "Cipher",
    "Echo",
]
TEAM_SUFFIX = ("Ninjas", "Squad", "Crew", "Labs", "Hackers", "Wizards", "Builders", "Coders")

# (college, city, state) — canonical spellings from data/catalogs
COLLEGES = (
    ("Osmania University", "Hyderabad", "Telangana"),
    ("IIT Hyderabad", "Hyderabad", "Telangana"),
    ("IIIT Hyderabad", "Hyderabad", "Telangana"),
    ("BITS Pilani Hyderabad Campus", "Hyderabad", "Telangana"),
    ("JNTU Hyderabad", "Hyderabad", "Telangana"),
    ("CBIT Hyderabad", "Hyderabad", "Telangana"),
    ("NIT Warangal", "Warangal", "Telangana"),
    ("Andhra University", "Visakhapatnam", "Andhra Pradesh"),
    ("KL University", "Vijayawada", "Andhra Pradesh"),
    ("IIT Madras", "Chennai", "Tamil Nadu"),
    ("VIT Vellore", "Vellore", "Tamil Nadu"),
    ("PES University", "Bengaluru", "Karnataka"),
    ("RV College of Engineering", "Bengaluru", "Karnataka"),
    ("College of Engineering Pune", "Pune", "Maharashtra"),
    ("IIT Bombay", "Mumbai", "Maharashtra"),
    ("Delhi Technological University", "New Delhi", "Delhi"),
)
COLLEGE_TYPOS = {
    "Osmania University": "Osmaniya Univercity",
    "IIT Hyderabad": "IIT Hydrabad",
    "JNTU Hyderabad": "JNTU Hyderbad",
    "CBIT Hyderabad": "C.B.I.T Hyderabad",
    "NIT Warangal": "NIT Warangel",
    "VIT Vellore": "VIT Velore",
    "PES University": "PES Univeristy",
    "IIT Bombay": "IIT Bombai",
    "Andhra University": "Andra University",
    "KL University": "K L University",
    "IIT Madras": "IIT Madrass",
    "IIIT Hyderabad": "IIIT Hyderbad",
    "BITS Pilani Hyderabad Campus": "BITS Pilani Hyderbad Campus",
    "RV College of Engineering": "RV Colege of Engineering",
    "College of Engineering Pune": "College of Enginering Pune",
    "Delhi Technological University": "Delhi Technological Universty",
}
CITY_TYPOS = {"Hyderabad": "Hydrabad", "Bengaluru": "Banglore", "Visakhapatnam": "Vizag"}
STATE_ABBREV = {"Telangana": "TS", "Andhra Pradesh": "AP", "Maharashtra": "MH"}
STATIONS = (
    "Secunderabad Junction",
    "Hyderabad Deccan (Nampally)",
    "Kacheguda",
    "Lingampalli",
    "MGBS Hyderabad",
    "Jubilee Bus Station, Secunderabad",
)
STATION_VARIANTS = ("SC", "Nampally", "Secundrabad Junction", "MGBS", "KCG", "Lingampally")
TRACKS = ("AI/ML", "Web3", "HealthTech", "FinTech", "Sustainability", "Open Innovation")
TRACK_VARIANTS = ("ai ml", "blockchain", "health tech", "Fin Tech")
SKILLS = [
    "Python",
    "JavaScript",
    "TypeScript",
    "React",
    "Node.js",
    "Java",
    "C++",
    "Go",
    "Rust",
    "Machine Learning",
    "SQL",
    "Flutter",
    "UI/UX",
    "Solidity",
    "Cloud",
]
SKILL_VARIANTS = ("py", "js", "ML", "reactjs", "golang", "figma")
SOURCES = (
    "Instagram",
    "https://hackpilot.example/register?utm_source=linkedin&utm_medium=post",
    "utm_source=whatsapp",
    "Telegram",
    "Email",
    "Friend",
    "Campus",
    "Insta",
    "",
)
TEAM_SIZES = (4,) * 23 + (3, 5)  # 100 people, 25 teams; the 5-person team is too large

# Planted dirt, by person index (0..99).
BAD_PHONES = {
    7: "98765",
    19: "12345 6789",
    33: "abcdefghij",
    48: "+91 0000",
    62: "N/A",
    85: "555",
}
EMAIL_TYPOS = {11: "gmial.com", 54: "gmail.con"}
COLLEGE_TYPO_AT = (3, 14, 22, 37, 41, 59, 70, 91)
UNKNOWN_COLLEGE = {28: "Hogwarts School of Coding", 77: "Springfield Tech"}
MISSING_COLLEGE = (5, 46, 88)
CITY_TYPO_AT = (9, 26, 64)
STATE_ABBREV_AT = (2, 17, 31, 66)
STATION_VARIANT_AT = (4, 13, 29, 42, 57, 73)
TIME_ONLY_AT = (15, 50)
BAD_TIME = {24: "morning", 81: "TBD"}
NO_LEADER_TEAM = 6
TWO_LEADER_TEAM = 12
DUPLICATE_BY_EMAIL = (1, 10, 35, 60, 90)
DUPLICATE_BY_PHONE = 44
REJECTS = 5  # 3 no consent, 1 no name, 1 no contact

TIME_FORMATS = (
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M",
    "%d/%m/%Y %I:%M %p",
    "%d-%m-%Y %H:%M",
    "%b %d, %Y %I:%M %p",
    "%d %b %Y %H:%M",
)


@dataclass(frozen=True)
class Person:
    index: int
    first: str
    last: str
    phone: str
    college: tuple[str, str, str]
    gender: str
    team: int
    leader: bool
    track: str
    skills: tuple[str, ...]
    accommodation: bool
    station: str
    arrival: datetime
    source: str
    submitted: datetime


def _valid_phone(rng: random.Random) -> str:
    while True:
        number = f"{rng.choice('6789')}{rng.randrange(10**8, 10**9)}"
        if phonenumbers.is_valid_number(phonenumbers.parse(number, "IN")):
            return number


def _people(rng: random.Random) -> list[Person]:
    people: list[Person] = []
    used_phones: set[str] = set()
    start = datetime(2026, 10, 15, 9, 0)
    for team, size in enumerate(TEAM_SIZES):
        track = rng.choice(TRACKS)
        college = rng.choice(COLLEGES)
        for member in range(size):
            index = len(people)
            phone = _valid_phone(rng)
            while phone in used_phones:
                phone = _valid_phone(rng)
            used_phones.add(phone)
            leader = member == 0 and team != NO_LEADER_TEAM
            if team == TWO_LEADER_TEAM and member == 1:
                leader = True
            minutes = rng.randrange(5 * 60, 14 * 60, 5)
            people.append(
                Person(
                    index=index,
                    first=rng.choice(FIRST),
                    last=rng.choice(LAST),
                    phone=phone,
                    college=college if rng.random() < 0.85 else rng.choice(COLLEGES),
                    gender=rng.choices(("Male", "Female", "Non-binary"), (58, 40, 2))[0],
                    team=team,
                    leader=leader,
                    track=track,
                    skills=tuple(rng.sample(SKILLS, rng.randint(1, 3))),
                    accommodation=rng.random() < 0.7,
                    station=rng.choice(STATIONS),
                    arrival=EVENT_DAY + timedelta(minutes=minutes),
                    source=rng.choice(SOURCES),
                    submitted=start + timedelta(minutes=index * 760 + rng.randrange(0, 600)),
                )
            )
    return people


def team_name(team: int) -> str:
    return f"{TEAM_WORDS[team % len(TEAM_WORDS)]} {TEAM_SUFFIX[team % len(TEAM_SUFFIX)]}"


def _messy_name(rng: random.Random, p: Person) -> str:
    name = f"{p.first} {p.last}"
    style = rng.random()
    if style < 0.12:
        return name.lower()
    if style < 0.2:
        return name.upper()
    if style < 0.3:
        return f"  {p.first}   {p.last} "
    return name


def _row(rng: random.Random, p: Person) -> dict[str, str]:
    i = p.index
    college, city, state = p.college
    if i in COLLEGE_TYPO_AT:
        college = COLLEGE_TYPOS[college]
    college = UNKNOWN_COLLEGE.get(i, college)
    if i in MISSING_COLLEGE:
        college = ""
    if i in CITY_TYPO_AT:
        city = CITY_TYPOS.get(city, "Hydrabad")
    if i in STATE_ABBREV_AT:
        state = STATE_ABBREV.get(state, state)
    domain = EMAIL_TYPOS.get(i, "example.com")
    station = (
        STATION_VARIANTS[STATION_VARIANT_AT.index(i)] if i in STATION_VARIANT_AT else p.station
    )
    if i in TIME_ONLY_AT:
        arrival = p.arrival.strftime("%I:%M %p").lstrip("0")
    elif i in BAD_TIME:
        arrival = BAD_TIME[i]
    else:
        arrival = p.arrival.strftime(rng.choice(TIME_FORMATS))
    skills = list(p.skills)
    if rng.random() < 0.25:
        skills.append(rng.choice(SKILL_VARIANTS))
    track = rng.choice(TRACK_VARIANTS) if rng.random() < 0.15 else p.track
    return {
        "Timestamp": p.submitted.strftime("%Y-%m-%d %H:%M:%S"),
        "Full Name": _messy_name(rng, p),
        "Email Address": f"{p.first}.{p.last}{i}@{domain}".lower(),
        "Phone Number": BAD_PHONES.get(i, _format_phone(rng, p.phone)),
        "College": college,
        "City": city,
        "State": state,
        "Gender": p.gender if rng.random() < 0.95 else rng.choice(("M", "F", "")),
        "Team Name": team_name(p.team) if rng.random() < 0.8 else team_name(p.team).lower(),
        "Role": "Team Leader" if p.leader else "Member",
        "Skills": ", ".join(skills),
        "Track": track,
        "Need accommodation?": "Yes" if p.accommodation else "No",
        "Arrival Station": station,
        "Arrival Time": arrival,
        "Consent": "Yes, I agree to the data policy",
        "Source": p.source,
    }


def _format_phone(rng: random.Random, phone: str) -> str:
    return rng.choice(
        (
            phone,
            f"+91 {phone[:5]} {phone[5:]}",
            f"0{phone}",
            f"91-{phone}",
            f"{phone[:3]}-{phone[3:6]}-{phone[6:]}",
        )
    )


def _later(row: dict[str, str], days: int) -> str:
    stamp = datetime.strptime(row["Timestamp"], "%Y-%m-%d %H:%M:%S") + timedelta(days=days)
    return stamp.strftime("%Y-%m-%d %H:%M:%S")


def registrations() -> list[dict[str, str]]:
    """Raw Google-Form rows, in submission order (111 rows)."""
    rng = random.Random(SEED)
    people = _people(rng)
    rows = [_row(rng, p) for p in people]

    extra: list[dict[str, str]] = []
    for i in DUPLICATE_BY_EMAIL:  # resubmitted, email in a different case, later
        again = dict(rows[i])
        again["Email Address"] = again["Email Address"].upper()
        again["Timestamp"] = _later(rows[i], 2)
        again["College"] = ""  # less complete: the original row is kept
        extra.append(again)
    again = dict(rows[DUPLICATE_BY_PHONE])  # same phone, new email
    again["Email Address"] = f"other.{DUPLICATE_BY_PHONE}@example.com"
    again["Timestamp"] = _later(rows[DUPLICATE_BY_PHONE], 1)
    again["City"] = ""
    extra.append(again)

    base = dict(rows[0])
    for n, consent in enumerate(("No", "", "I do not agree")):
        reject = dict(base)
        reject.update(
            {
                "Full Name": f"Walk In {n}",
                "Email Address": f"walkin{n}@example.com",
                "Phone Number": _valid_phone(rng),
                "Consent": consent,
                "Timestamp": _later(base, 30 + n),
            }
        )
        extra.append(reject)
    nameless = dict(base) | {
        "Full Name": "",
        "Email Address": "noname@example.com",
        "Phone Number": _valid_phone(rng),
        "Timestamp": _later(base, 34),
    }
    contactless = dict(base) | {
        "Full Name": "No Contact",
        "Email Address": "",
        "Phone Number": "",
        "Timestamp": _later(base, 35),
    }
    extra += [nameless, contactless]

    combined = rows + extra
    combined.sort(key=lambda r: r["Timestamp"])
    return combined


def rooms() -> list[dict[str, str]]:
    """Hostel rooms for Milestone 3 (gender-separated blocks)."""
    found = []
    for block, gender, floors in (("A", "male", 3), ("B", "female", 2), ("C", "any", 1)):
        for floor in range(1, floors + 1):
            for number in range(1, 7):
                capacity = 4 if number <= 4 else 2
                found.append(
                    {
                        "room_id": f"{block}{floor}{number:02d}",
                        "building": f"Block {block}",
                        "floor": str(floor),
                        "capacity": str(capacity),
                        "gender": gender,
                    }
                )
    return found


def judges() -> list[dict[str, str]]:
    """Judges for Milestone 4."""
    rng = random.Random(SEED + 1)
    found = []
    for n in range(1, 13):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        expertise = sorted(rng.sample(TRACKS, 2))
        found.append(
            {
                "judge_id": f"J{n:02d}",
                "name": f"Dr. {first} {last}",
                "email": f"judge{n:02d}@example.org",
                "college": rng.choice(COLLEGES)[0],
                "expertise_tracks": "; ".join(expertise),
                "max_teams": str(rng.choice((6, 8, 10))),
            }
        )
    return found
