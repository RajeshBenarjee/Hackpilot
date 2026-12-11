"""LLM port with an NVIDIA NIM adapter (OpenAI-compatible API) and a deterministic fake."""

import hashlib
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any

import httpx
from pydantic import SecretStr

from hackpilot.core.ports import LLMError

DEFAULT_NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"


class LLMPort(ABC):
    @abstractmethod
    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int = 512) -> str:
        """Return the model's text reply. Raises ``LLMError``."""


class FakeLLM(LLMPort):
    """Deterministic stand-in: the same prompt always gives the same reply.

    ``canned`` maps a substring of the prompt to a fixed reply (first match wins).
    """

    def __init__(self, canned: Mapping[str, str] | None = None) -> None:
        self._canned = dict(canned or {})
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int = 512) -> str:
        self.prompts.append(prompt)
        for needle, reply in self._canned.items():
            if needle in prompt:
                return reply
        digest = hashlib.sha256(f"{system}\n{prompt}".encode()).hexdigest()[:8]
        return f"[fake-llm {digest}] {prompt.strip()[:120]}"


class UnconfiguredLLM(LLMPort):
    """Live mode without a model: every call fails, so callers use their rule-based text."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int = 512) -> str:
        raise LLMError(self.reason)


class NimLLM(LLMPort):
    """NVIDIA NIM / Nemotron chat completions. The API key never appears in errors."""

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        client: httpx.Client,
        base_url: str = DEFAULT_NIM_BASE_URL,
        temperature: float = 0.2,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._temperature = temperature

    def complete(self, prompt: str, *, system: str | None = None, max_tokens: int = 512) -> str:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": self._temperature,
        }
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        try:
            response = self._client.post(self._url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed: {type(exc).__name__}") from None
        if response.status_code != 200:
            raise LLMError(f"LLM returned HTTP {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise LLMError("LLM response had no message content") from None
        if not isinstance(content, str):
            raise LLMError("LLM response had no message content")
        return content
