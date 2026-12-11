"""Write the API's OpenAPI schema to web/openapi.json (the web client is generated from it).

    uv run python scripts/export_openapi.py

The app is built with fixed fake-mode settings and ignores .env, so the schema does
not depend on the machine. tests/app/test_openapi_export.py fails when the committed
file is out of date.
"""

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from hackpilot.app import AppSettings, build_hackpilot, create_app
from hackpilot.core.config import Mode
from hackpilot.core.paths import PROJECT_ROOT
from hackpilot.core.sheets.spreadsheet import InMemorySpreadsheet

TARGET = PROJECT_ROOT / "web" / "openapi.json"


def schema() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        settings = AppSettings(_env_file=None, mode=Mode.FAKE)
        hp = build_hackpilot(
            settings,
            spreadsheet=InMemorySpreadsheet(),
            artifacts_dir=Path(tmp),
            promotion_export_dir=Path(tmp) / "promotion",
        )
        return create_app(hp).openapi()


def render() -> str:
    return json.dumps(schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(render(), encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET.relative_to(PROJECT_ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
