"""What the /talk page needs to start a Vapi web call (Web SDK @vapi-ai/web 3.x)."""

from typing import Any

from hackpilot.arrival.adapters.vapi.variables import call_variables
from hackpilot.arrival.domain import TeamLeader


class VapiWebCallConfig:
    """Builds ``vapi.start(assistantId, {variableValues})`` arguments.

    Only ``variableValues`` is sent: a public key restricted to an assistant
    rejects any other override (no ``metadata`` from the browser). The
    server-issued ``attempt_id`` in it is how the webhook finds the leader.
    """

    def __init__(self, public_key: str, assistant_id: str) -> None:
        self._public_key = public_key
        self._assistant_id = assistant_id

    @property
    def configured(self) -> bool:
        return bool(self._public_key and self._assistant_id)

    def build(self, leader: TeamLeader, attempt_id: str) -> dict[str, Any]:
        variables = call_variables(leader) | {"attempt_id": attempt_id}
        return {
            "publicKey": self._public_key,
            "assistantId": self._assistant_id,
            "assistantOverrides": {"variableValues": variables},
            "leaderName": leader.name.split(" ")[0],
        }
