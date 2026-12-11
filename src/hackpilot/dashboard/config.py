from pydantic import SecretStr

from hackpilot.core.config import CoreSettings


class DashboardSettings(CoreSettings):
    # Where the HackPilot API runs (``uv run python -m hackpilot``).
    dashboard_api_url: str = "http://127.0.0.1:8000"
    # Arrival's /status needs its shared secret: the same value as VAPI_WEBHOOK_SECRET.
    dashboard_arrival_secret: SecretStr | None = None
