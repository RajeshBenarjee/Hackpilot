"""Run the API: ``uv run python -m hackpilot [--port 8010]`` (default port 8000)."""

import argparse
import logging
import socket
import sys

import uvicorn

from hackpilot.app import build_hackpilot, create_app, load_app_settings
from hackpilot.core.config import Mode
from hackpilot.core.logging_setup import configure_logging

logger = logging.getLogger("hackpilot")


def port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m hackpilot", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    # Fail before building anything: otherwise uvicorn reports the clash only after
    # "startup complete", and requests silently reach whatever already owns the port.
    if port_in_use(args.host, args.port):
        print(
            f"Port {args.port} is already in use (another server is running there). "
            f"Stop it, or start this one with --port {args.port + 10}.",
            file=sys.stderr,
        )
        return 1

    settings = load_app_settings()
    configure_logging(settings)
    if settings.mode is Mode.FAKE:
        logger.info(
            "MODE=fake: all Sheet tabs are in memory and start fresh on every start "
            "(the form tab is seeded from data/registrations_raw.csv); nothing is saved"
        )
    app = create_app(build_hackpilot(settings))
    uvicorn.run(app, host=args.host, port=args.port, log_config=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
