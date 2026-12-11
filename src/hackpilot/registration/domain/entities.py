"""Registration entities. Immutable dataclasses."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from hackpilot.registration.domain.exceptions import InvalidRulesError


class Role(StrEnum):
    LEADER = "leader"
    MEMBER = "member"


class Gender(StrEnum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    UNDISCLOSED = "undisclosed"


class IssueCode(StrEnum):
    # Rejections: the row does not become a participant.
    NO_CONSENT = "NO_CONSENT"
    MISSING_NAME = "MISSING_NAME"
    MISSING_CONTACT = "MISSING_CONTACT"  # neither a valid email nor a valid phone
    # Per-participant data problems (the row is kept).
    INVALID_EMAIL = "INVALID_EMAIL"
    MISSING_EMAIL = "MISSING_EMAIL"
    INVALID_PHONE = "INVALID_PHONE"
    MISSING_PHONE = "MISSING_PHONE"
    MISSING_COLLEGE = "MISSING_COLLEGE"
    UNMATCHED_COLLEGE = "UNMATCHED_COLLEGE"
    UNMATCHED_CITY = "UNMATCHED_CITY"
    UNMATCHED_STATE = "UNMATCHED_STATE"
    UNMATCHED_TRACK = "UNMATCHED_TRACK"
    UNKNOWN_GENDER = "UNKNOWN_GENDER"
    UNKNOWN_ACCOMMODATION = "UNKNOWN_ACCOMMODATION"
    UNMATCHED_STATION = "UNMATCHED_STATION"
    INVALID_ARRIVAL_TIME = "INVALID_ARRIVAL_TIME"
    MISSING_ARRIVAL = "MISSING_ARRIVAL"
    MISSING_TEAM = "MISSING_TEAM"
    DUPLICATE_MERGED = "DUPLICATE_MERGED"
    # Team rules (on the team and on each member).
    TEAM_TOO_SMALL = "TEAM_TOO_SMALL"
    TEAM_TOO_LARGE = "TEAM_TOO_LARGE"
    TEAM_NO_LEADER = "TEAM_NO_LEADER"
    TEAM_MULTIPLE_LEADERS = "TEAM_MULTIPLE_LEADERS"


REJECTING_ISSUES = frozenset(
    {IssueCode.NO_CONSENT, IssueCode.MISSING_NAME, IssueCode.MISSING_CONTACT}
)


@dataclass(frozen=True, slots=True)
class RawRegistration:
    """One untouched sign-up row. ``data`` keys are the source's own column names."""

    raw_id: str
    origin: str  # "form" | "upload"
    received_at: str
    data: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class Participant:
    id: str
    name: str
    email: str
    phone: str  # E.164, or "" when missing/invalid
    college: str
    city: str
    state: str
    gender: Gender
    team_id: str
    role: Role
    skills: tuple[str, ...]
    track: str
    needs_accommodation: bool
    arrival_station: str
    arrival_time: datetime | None
    consent: bool
    source: str
    created_at: datetime | None
    issues: tuple[IssueCode, ...] = ()
    raw_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Team:
    team_id: str
    name: str
    leader_participant_id: str  # "" unless exactly one leader
    track: str
    college: str
    size: int
    issues: tuple[IssueCode, ...] = ()


@dataclass(frozen=True, slots=True)
class RejectedRow:
    """A raw row left out of Participants. Contact details are masked (never raw),
    enough for an organizer to recognise and follow up (e.g. ask for consent)."""

    raw_id: str
    reasons: tuple[IssueCode, ...]
    name: str = ""
    masked_email: str = ""
    masked_phone: str = ""
    team_name: str = ""


@dataclass(frozen=True, slots=True)
class ActionItem:
    """A team arrival cannot call yet, and why (same list the leader sync skips)."""

    team_id: str
    team_name: str
    reason: str


@dataclass(frozen=True, slots=True)
class Merge:
    kept_raw_id: str
    merged_raw_id: str
    matched_on: str  # "email" | "phone"


@dataclass(frozen=True, slots=True)
class CleaningReport:
    raw_rows: int
    participants: int
    teams: int
    rejected: tuple[RejectedRow, ...]
    merges: tuple[Merge, ...]
    issue_counts: Mapping[str, int]  # IssueCode -> participants carrying it
    team_issue_counts: Mapping[str, int]  # IssueCode -> teams carrying it
    standardized: Mapping[str, int]  # field -> values rewritten to a canonical form
    action_items: tuple[ActionItem, ...] = ()


@dataclass(frozen=True, slots=True)
class CleaningResult:
    participants: tuple[Participant, ...]
    teams: tuple[Team, ...]
    report: CleaningReport


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    """A canonical value with its accepted spellings and extra attributes."""

    name: str
    aliases: tuple[str, ...] = ()
    attrs: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Catalogs:
    colleges: tuple[CatalogEntry, ...] = ()
    cities: tuple[CatalogEntry, ...] = ()  # attrs: state
    states: tuple[CatalogEntry, ...] = ()
    stations: tuple[CatalogEntry, ...] = ()  # attrs: mode (train|bus)
    tracks: tuple[CatalogEntry, ...] = ()
    skills: tuple[CatalogEntry, ...] = ()  # exact/alias match only
    # word-level expansions used before matching, e.g. {"univ": "university"}
    abbreviations: Mapping[str, str] = field(default_factory=dict)

    def station_modes(self) -> dict[str, str]:
        """Station name -> travel mode (train/bus) from the station catalog."""
        return {e.name: e.attrs.get("mode", "") for e in self.stations}


@dataclass(frozen=True, slots=True)
class CleaningRules:
    team_size_min: int = 2
    team_size_max: int = 4
    phone_region: str = "IN"
    fuzzy_threshold: int = 85
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("Asia/Kolkata"))
    event_date: date | None = None  # date for time-only arrival values ("9:30 AM")

    def __post_init__(self) -> None:
        if not 1 <= self.team_size_min <= self.team_size_max:
            raise InvalidRulesError("Need 1 <= team_size_min <= team_size_max")
        if not 0 <= self.fuzzy_threshold <= 100:
            raise InvalidRulesError("fuzzy_threshold must be 0..100")
