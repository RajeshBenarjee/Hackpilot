"""Guards for commands that delete or overwrite local data (seed, demo, data generators)."""

from hackpilot.core.config import CoreSettings, Mode, load_core_settings


def refuse_in_live(command: str, settings: CoreSettings | None = None) -> None:
    """Stop with a message when MODE=live (from the environment or .env)."""
    if (settings or load_core_settings()).mode is Mode.LIVE:
        raise SystemExit(
            f"{command} deletes or overwrites local data, so it does not run while MODE=live.\n"
            "Run it from a new cmd window after:  set MODE=fake"
        )
