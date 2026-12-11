"""Per-package coverage floors, enforced as part of ``uv run pytest``.

pytest-cov measures all of ``hackpilot`` and its single ``--cov-fail-under``
can only check the grand total, so this plugin checks each area separately
once pytest-cov has finished:

* ``hackpilot/core``                         >= CORE_FLOOR
* every feature's ``domain/`` + ``services/`` >= FEATURE_FLOOR
  (except UI-only packages in EXEMPT_FEATURES)

Features are discovered (every ``hackpilot`` subpackage except ``core``), so a
new module is gated as soon as it exists. A failed floor fails the run the
same way ``--cov-fail-under`` does. Runs with ``--no-cov`` skip the gate.
"""

import io
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

import pytest

CORE_FLOOR = 90.0
FEATURE_FLOOR = 95.0
# UI-only packages, exempt by the spec (still type-checked and linted).
EXEMPT_FEATURES = frozenset({"dashboard"})
PACKAGE_DIR = Path(__file__).resolve().parents[1] / "src" / "hackpilot"
_RESULTS = pytest.StashKey[list[tuple["Floor", float | None]]]()


@dataclass(frozen=True)
class Floor:
    label: str
    include: tuple[str, ...]
    minimum: float


def floors(package_dir: Path = PACKAGE_DIR) -> list[Floor]:
    found = [Floor("core", ("*/hackpilot/core/*",), CORE_FLOOR)]
    for path in sorted(package_dir.iterdir()):
        if path.name == "core" or path.name in EXEMPT_FEATURES:
            continue
        if not (path / "__init__.py").exists():
            continue
        found.append(
            Floor(
                f"{path.name} domain+services",
                (f"*/hackpilot/{path.name}/domain/*", f"*/hackpilot/{path.name}/services/*"),
                FEATURE_FLOOR,
            )
        )
    return found


@pytest.hookimpl(wrapper=True, tryfirst=True)  # outermost: runs after pytest-cov's wrapper
def pytest_runtestloop(session: pytest.Session) -> Generator[None, object, object]:
    result = yield
    cov_plugin = session.config.pluginmanager.getplugin("_cov")
    controller = getattr(cov_plugin, "cov_controller", None)
    if controller is None or getattr(cov_plugin, "cov_total", None) is None:
        return result  # coverage disabled or not reported
    if session.config.option.collectonly:
        return result

    from coverage.exceptions import NoDataError

    results: list[tuple[Floor, float | None]] = []
    for floor in floors():
        try:
            percent: float | None = controller.cov.report(
                include=list(floor.include), file=io.StringIO()
            )
        except NoDataError:
            percent = None  # a feature with no domain/ or services/ fails the floor
        results.append((floor, percent))
        if percent is None or round(percent, 2) < floor.minimum:
            session.testsfailed += 1
    session.config.stash[_RESULTS] = results
    return result


@pytest.hookimpl(trylast=True)
def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    results = config.stash.get(_RESULTS, None)
    if not results:
        return
    terminalreporter.write_sep("=", "coverage floors")
    for floor, percent in results:
        ok = percent is not None and round(percent, 2) >= floor.minimum
        shown = "no files" if percent is None else f"{percent:.2f}%"
        line = (
            f"{'ok  ' if ok else 'FAIL'} {floor.label:<32} {shown:>9}  (floor {floor.minimum:g}%)"
        )
        terminalreporter.write_line(line, green=ok, red=not ok, bold=not ok)
