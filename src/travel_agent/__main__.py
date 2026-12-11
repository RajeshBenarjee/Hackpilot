"""Run the API: ``uv run python -m travel_agent`` (port 8000)."""

import uvicorn

from travel_agent.api.app import create_app
from travel_agent.config import load_settings
from travel_agent.container import build_container
from travel_agent.logging_setup import configure_logging


def main() -> None:
    settings = load_settings()
    configure_logging(settings)
    app = create_app(build_container(settings))
    uvicorn.run(app, host="127.0.0.1", port=8000, log_config=None)


if __name__ == "__main__":
    main()
