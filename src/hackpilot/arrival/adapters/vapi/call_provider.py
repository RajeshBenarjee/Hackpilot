"""Outbound calls via Vapi ``POST /call``."""

import httpx
from pydantic import SecretStr

from hackpilot.arrival.adapters.sheet_mapper import format_datetime
from hackpilot.arrival.domain import TeamLeader
from hackpilot.arrival.ports import CallProvider, CallProviderError
from hackpilot.core.phone import normalize_phone
from hackpilot.core.privacy import mask_phone

VAPI_API = "https://api.vapi.ai"


class VapiCallProvider(CallProvider):
    """Starts a call with a saved assistant.

    Vapi has no documented call-level ``metadata``, so ``row_id`` travels in
    ``assistantOverrides.metadata`` and ``assistantOverrides.variableValues``;
    the webhook parser reads either (and the campaign also maps call id -> row).
    The server URL and its secret live on the saved assistant, not here:
    Vapi withholds org credentials for server URLs supplied per request.
    """

    def __init__(
        self, api_key: SecretStr, assistant_id: str, phone_number_id: str, client: httpx.Client
    ) -> None:
        if not api_key.get_secret_value():
            raise CallProviderError("VAPI_API_KEY is not configured")
        if not assistant_id or not phone_number_id:
            raise CallProviderError("VAPI_ASSISTANT_ID and VAPI_PHONE_NUMBER_ID are required")
        self._api_key = api_key
        self._assistant_id = assistant_id
        self._phone_number_id = phone_number_id
        self._client = client

    def build_request(self, leader: TeamLeader) -> dict[str, object]:
        number = normalize_phone(leader.phone)
        if number is None:
            raise CallProviderError(f"Not a valid phone number: {mask_phone(leader.phone)}")
        variables = {
            "row_id": leader.row_id,
            "leader_name": leader.name,
            "group_name": leader.group_name,
            "travel_mode": leader.mode.value,
            "station": leader.station,
            "expected_arrival": format_datetime(leader.expected_arrival),
            "coordinator": leader.coordinator,
            "attempt": str(leader.attempts),
        }
        return {
            "assistantId": self._assistant_id,
            "phoneNumberId": self._phone_number_id,
            "customer": {"number": number, "name": leader.name[:40]},
            "assistantOverrides": {
                "variableValues": variables,
                "metadata": {"row_id": leader.row_id},
            },
        }

    def place_call(self, leader: TeamLeader) -> str:
        try:
            response = self._client.post(
                f"{VAPI_API}/call",
                json=self.build_request(leader),
                headers={"Authorization": f"Bearer {self._api_key.get_secret_value()}"},
            )
        except httpx.HTTPError as exc:
            raise CallProviderError(f"Vapi request failed: {type(exc).__name__}") from None
        if response.status_code not in (200, 201):
            raise CallProviderError(f"Vapi returned {response.status_code}: {_error(response)}")
        try:
            call_id = response.json()["id"]
        except (ValueError, KeyError, TypeError):
            raise CallProviderError("Vapi response has no call id") from None
        return str(call_id)


def _error(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:200]
    if isinstance(payload, dict):
        message = payload.get("message", payload.get("error", payload))
        return str(message)[:300]
    return str(payload)[:300]
