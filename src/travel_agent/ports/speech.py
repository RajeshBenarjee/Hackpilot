from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    is_final: bool


class SpeechToText(ABC):
    @abstractmethod
    def stream_transcribe(
        self, audio: AsyncIterator[bytes], sample_rate_hz: int
    ) -> AsyncIterator[Transcript]:
        """Transcribe mono 16-bit PCM chunks, yielding partial and final transcripts."""


class TextToSpeech(ABC):
    @abstractmethod
    async def synthesize(self, text: str, sample_rate_hz: int) -> bytes:
        """Return raw mono 16-bit little-endian PCM at ``sample_rate_hz``."""
