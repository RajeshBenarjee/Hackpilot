"""Abstract interfaces the services depend on (Dependency Inversion)."""

from hackpilot.arrival.ports.call_provider import CallProvider
from hackpilot.arrival.ports.exceptions import (
    CallProviderError,
    LeaderNotFoundError,
    LinkTokenError,
    NotifierError,
    PortError,
    RepositoryError,
    SchedulerError,
    SpeechError,
)
from hackpilot.arrival.ports.link_tokens import LinkToken, LinkTokenStore
from hackpilot.arrival.ports.repository import StatusRepository
from hackpilot.arrival.ports.speech import SpeechToText, TextToSpeech, Transcript
from hackpilot.core.ports.notifier import Notifier
from hackpilot.core.ports.scheduler import Scheduler

__all__ = [
    "CallProvider",
    "CallProviderError",
    "LeaderNotFoundError",
    "LinkToken",
    "LinkTokenError",
    "LinkTokenStore",
    "Notifier",
    "NotifierError",
    "PortError",
    "RepositoryError",
    "Scheduler",
    "SchedulerError",
    "SpeechError",
    "SpeechToText",
    "StatusRepository",
    "TextToSpeech",
    "Transcript",
]
