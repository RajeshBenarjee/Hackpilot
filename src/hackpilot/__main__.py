"""Run the API: ``uv run python -m hackpilot`` (port 8000)."""

import uvicorn

from hackpilot.arrival.api.app import create_app
from hackpilot.arrival.config import load_settings
from hackpilot.arrival.container import build_container
from hackpilot.core.logging_setup import configure_logging


def main() -> None:
    settings = load_settings()
    configure_logging(settings)
    app = create_app(build_container(settings))
    uvicorn.run(app, host="127.0.0.1", port=8000, log_config=None)


if __name__ == "__main__":
    main()
