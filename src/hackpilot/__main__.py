"""Run the API: ``uv run python -m hackpilot`` (port 8000)."""

import uvicorn

from hackpilot.app import build_hackpilot, create_app, load_app_settings
from hackpilot.core.logging_setup import configure_logging


def main() -> None:
    settings = load_app_settings()
    configure_logging(settings)
    app = create_app(build_hackpilot(settings))
    uvicorn.run(app, host="127.0.0.1", port=8000, log_config=None)


if __name__ == "__main__":
    main()
