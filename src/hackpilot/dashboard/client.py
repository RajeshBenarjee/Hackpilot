"""Thin typed client for the HackPilot API, used by the dashboard."""

from typing import Any

import httpx
from pydantic import SecretStr


class ApiError(Exception):
    """The API refused or failed a request (message is safe to show)."""


class HackPilotClient:
    def __init__(
        self,
        base_url: str,
        *,
        organizer_key: SecretStr | None = None,
        arrival_secret: SecretStr | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self._client = client or httpx.Client(base_url=base_url.rstrip("/"), timeout=30.0)
        self._organizer = (
            {"X-Organizer-Key": organizer_key.get_secret_value()} if organizer_key else {}
        )
        self._arrival = (
            {"X-Vapi-Secret": arrival_secret.get_secret_value()} if arrival_secret else {}
        )

    def _call(self, method: str, path: str, *, arrival: bool = False, **kw: Any) -> Any:
        headers = dict(self._arrival if arrival else self._organizer) | kw.pop("headers", {})
        try:
            response = self._client.request(method, path, headers=headers, **kw)
        except httpx.HTTPError as exc:
            raise ApiError(f"Cannot reach the API: {type(exc).__name__}") from None
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise ApiError(f"{method} {path} -> HTTP {response.status_code}: {detail}")
        return response.json()

    # registration
    def ingest_form(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/registration/ingest-form")
        return result

    def upload_csv(self, content: bytes) -> dict[str, Any]:
        result: dict[str, Any] = self._call(
            "POST", "/registration/upload", content=content, headers={"Content-Type": "text/csv"}
        )
        return result

    def sync_leaders(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/registration/leaders/sync")
        return result

    def report(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/registration/report")
        return result

    def summary(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/analytics/summary")
        return result

    # proposals
    def proposals(self, status: str | None = None) -> list[dict[str, Any]]:
        params = {"status": status} if status else {}
        result: list[dict[str, Any]] = self._call("GET", "/proposals", params=params)
        return result

    def decide(self, proposal_id: str, approve: bool, by: str, reason: str = "") -> dict[str, Any]:
        action = "approve" if approve else "reject"
        result: dict[str, Any] = self._call(
            "POST", f"/proposals/{proposal_id}/{action}", json={"by": by, "reason": reason}
        )
        return result

    def audit_log(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/audit-log")
        return result

    # promotion
    def create_plan(self, event: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/promotion/plan", json=event)
        return result

    def promotion_posts(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/promotion/posts")
        return result

    def publish_now(self, post_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", f"/promotion/posts/{post_id}/publish-now")
        return result

    def promotion_performance(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/promotion/performance")
        return result

    def strategy_review(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/promotion/strategy-review")
        return result

    # arrival: bot registration invites (organizer key)
    def unregistered_leaders(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/bot-invites")
        return result

    def propose_invites(self) -> dict[str, Any] | None:
        result: dict[str, Any] | None = self._call("POST", "/bot-invites")
        return result

    # arrival (Leaders tab)
    def arrival_statuses(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/status", arrival=True)
        return result

    def start_calls(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/start-calls", arrival=True)
        return result

    # logistics
    def plan_rooms(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/logistics/rooms/plan")
        return result

    def rooms(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/logistics/rooms")
        return result

    def plan_pickups(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/logistics/pickups/plan")
        return result

    def pickups(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/logistics/pickups")
        return result

    def logistics_arrivals(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._call("GET", "/logistics/arrivals")
        return result

    # judging
    def plan_panels(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/judging/panels/plan")
        return result

    def panels(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/judging/panels")
        return result

    def judging_progress(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/judging/progress")
        return result

    def simulate_judges(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/judging/simulate")
        return result

    def leaderboard(self, track: str | None = None) -> dict[str, Any]:
        params = {"track": track} if track else {}
        result: dict[str, Any] = self._call("GET", "/judging/leaderboard", params=params)
        return result

    def publish_results(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/judging/results/publish")
        return result

    # post-event
    def send_certificates(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/postevent/certificates/send")
        return result

    def feedback(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("GET", "/postevent/feedback")
        return result

    def feedback_reminders(self) -> dict[str, Any] | None:
        result: dict[str, Any] | None = self._call("POST", "/postevent/feedback/reminders")
        return result

    def build_report(self) -> dict[str, str]:
        result: dict[str, str] = self._call("POST", "/postevent/report")
        return result

    def report_markdown(self) -> str:
        try:
            response = self._client.get("/postevent/report", headers=self._organizer)
        except httpx.HTTPError as exc:
            raise ApiError(f"Cannot reach the API: {type(exc).__name__}") from None
        if response.status_code >= 400:
            raise ApiError(f"GET /postevent/report -> HTTP {response.status_code}")
        return response.text

    def propose_purge(self) -> dict[str, Any]:
        result: dict[str, Any] = self._call("POST", "/postevent/purge")
        return result
