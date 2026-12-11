"""Promotion entities. Immutable dataclasses; times are timezone-aware."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from hackpilot.promotion.domain.exceptions import InvalidEventError

TIMEZONE = ZoneInfo("Asia/Kolkata")


class Channel(StrEnum):
    """Where a post goes. Values are the UTM sources registration counts."""

    INSTAGRAM = "instagram"
    LINKEDIN = "linkedin"
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"
    EMAIL = "email"


class Phase(StrEnum):
    TEASER = "teaser"
    LAUNCH = "launch"
    REMINDER = "reminder"
    LAST_CALL = "last_call"


class PostStatus(StrEnum):
    PROPOSED = "PROPOSED"  # waiting for organizer approval
    SCHEDULED = "SCHEDULED"  # approved; publishes at publish_at
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"  # e.g. channel paused by a strategy adjustment


@dataclass(frozen=True, slots=True)
class EventDetails:
    name: str
    start_date: date
    end_date: date
    venue: str
    city: str
    registration_deadline: date
    audience: str = "college students"
    tracks: tuple[str, ...] = ()
    prizes: str = ""
    tagline: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidEventError("The event needs a name")
        if self.end_date < self.start_date:
            raise InvalidEventError("end_date is before start_date")
        if self.registration_deadline > self.start_date:
            raise InvalidEventError("registration_deadline is after start_date")


@dataclass(frozen=True, slots=True)
class Slot:
    """One timeline entry: a phase published on some channels at one moment."""

    phase: Phase
    publish_at: datetime
    channels: tuple[Channel, ...]
    audience: str
    theme: str


@dataclass(frozen=True, slots=True)
class PostContent:
    title: str
    text: str  # complete, ready to publish (link included)
    subject: str = ""  # email only


@dataclass(frozen=True, slots=True)
class Post:
    post_id: str
    plan_id: str
    phase: Phase
    channel: Channel
    publish_at: datetime
    audience: str
    theme: str
    title: str
    subject: str
    text: str
    link: str
    status: PostStatus = PostStatus.PROPOSED
    proposal_id: str = ""
    receipt: str = ""
    error: str = ""
    poster: str = ""  # file name of the poster image, if any
