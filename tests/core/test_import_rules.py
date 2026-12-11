"""Architecture rules, checked on every module's imports (including ones inside functions).

* ``hackpilot.core`` imports no feature.
* A feature (``hackpilot.<name>``, anything but ``core``) imports only itself and core.
* ``hackpilot/app.py`` (the composition root) and the ``__init__``/``__main__`` entry
  points may import anything.
"""

import ast
from pathlib import Path

import pytest

PACKAGE_DIR = Path(__file__).resolve().parents[2] / "src" / "hackpilot"
ENTRY_POINTS = {"__init__", "__main__", "app", "seed", "demo"}


def module_name(path: Path) -> str:
    parts = path.relative_to(PACKAGE_DIR.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def imported_modules(source: str, module: str, is_package: bool) -> set[str]:
    """Absolute names of every module ``source`` imports (``from a import b`` gives a.b)."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = module.split(".")
                base = base[: len(base) - node.level + (1 if is_package else 0)]
                target = ".".join(base + ([node.module] if node.module else []))
            else:
                target = node.module or ""
            found.add(target)
            found.update(f"{target}.{alias.name}" for alias in node.names)
    return found


def area(module: str) -> str | None:
    """'core', a feature name, or None for the top-level entry points / non-hackpilot."""
    parts = module.split(".")
    if parts[0] != "hackpilot" or len(parts) < 2 or parts[1] in ENTRY_POINTS:
        return None
    return parts[1]


def violations(module: str, imports: set[str], features: set[str]) -> list[str]:
    own = area(module)
    if own is None:
        return []
    allowed = {"core"} if own == "core" else {"core", own}
    bad = []
    for name in sorted(imports):
        target = area(name)
        if target in features | {"core"} and target not in allowed:
            bad.append(f"{module} imports {name}")
    return bad


def features() -> set[str]:
    return {
        p.name
        for p in PACKAGE_DIR.iterdir()
        if p.is_dir() and (p / "__init__.py").exists() and p.name != "core"
    }


def all_violations() -> list[str]:
    feats = features()
    found: list[str] = []
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        module = module_name(path)
        source = path.read_text(encoding="utf-8")
        imports = imported_modules(source, module, path.name == "__init__.py")
        found += violations(module, imports, feats)
    return found


def test_arrival_is_a_known_feature() -> None:
    assert "arrival" in features()


def test_core_imports_no_feature_and_features_are_independent() -> None:
    assert all_violations() == []


@pytest.mark.parametrize(
    ("module", "source", "forbidden"),
    [
        ("hackpilot.core.x", "from hackpilot.arrival.domain import TeamLeader", 1),
        ("hackpilot.core.x", "def f():\n    import hackpilot.arrival", 1),
        ("hackpilot.core.x", "from hackpilot import arrival", 1),
        ("hackpilot.core.x", "from hackpilot.core.events import DomainEvent", 0),
        ("hackpilot.registration.x", "from hackpilot.arrival.ports import Notifier", 1),
        ("hackpilot.registration.x", "from hackpilot.core.ports import Notifier", 0),
        ("hackpilot.registration.x", "from . import y", 0),
        ("hackpilot.registration.x", "from ..arrival import domain", 1),
        ("hackpilot.arrival.x", "import httpx\nfrom hackpilot.arrival import domain", 0),
        ("hackpilot.__main__", "from hackpilot.arrival.api.app import create_app", 0),
    ],
)
def test_rule_checker_detects_violations(module: str, source: str, forbidden: int) -> None:
    imports = imported_modules(source, module, is_package=False)
    assert bool(violations(module, imports, {"arrival", "registration"})) is bool(forbidden)
