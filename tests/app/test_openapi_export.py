"""The committed web/openapi.json (source of the web client's types) is up to date."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from hackpilot.core.paths import PROJECT_ROOT


def load_exporter() -> ModuleType:
    path = PROJECT_ROOT / "scripts" / "export_openapi.py"
    spec = importlib.util.spec_from_file_location("export_openapi", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_committed_schema_matches_the_api() -> None:
    exporter = load_exporter()
    committed = (PROJECT_ROOT / "web" / "openapi.json").read_text(encoding="utf-8")
    assert committed == exporter.render(), (
        "web/openapi.json is stale: run `uv run python scripts/export_openapi.py` "
        "then `npm run gen:api` in web/"
    )


def test_main_writes_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    exporter = load_exporter()
    target = tmp_path / "web" / "openapi.json"
    monkeypatch.setattr(exporter, "TARGET", target)
    monkeypatch.setattr(exporter, "PROJECT_ROOT", tmp_path)
    assert exporter.main() == 0
    assert target.read_text(encoding="utf-8").startswith("{")
