"""Scripted stand-in for a real call provider (fake mode and tests)."""

import csv
import itertools
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from hackpilot.arrival.domain import CallOutcome, CallResult, TeamLeader
from hackpilot.arrival.ports import CallProvider, CallProviderError, Scheduler

ResultSink = Callable[[CallResult], object]


@dataclass(frozen=True, slots=True)
class ScriptedCall:
    """What happens on one call attempt. ``fail_to_place`` simulates an API error."""

    outcome: CallOutcome = CallOutcome.ANSWERED
    reached: bool = False
    eta: str | None = None
    delay_minutes: int | None = None
    notes: str = ""
    problem_reported: bool = False
    fail_to_place: bool = False


class FakeCallProvider(CallProvider):
    """Returns scripted results, like a provider whose webhook calls us back.

    Attempt *n* for a row uses ``scripts[row_id][n]`` (the last entry repeats).
    Results are delivered to the connected sink after ``delivery_delay_seconds``
    via the scheduler; with no sink they queue in :attr:`undelivered`.
    """

    def __init__(
        self,
        scripts: Mapping[str, Sequence[ScriptedCall]],
        default: ScriptedCall = ScriptedCall(reached=True),
        scheduler: Scheduler | None = None,
        delivery_delay_seconds: float = 0.0,
    ) -> None:
        self._scripts = {row: list(calls) for row, calls in scripts.items()}
        self._default = default
        self._scheduler = scheduler
        self._delay = delivery_delay_seconds
        self._sink: ResultSink | None = None
        self._lock = threading.Lock()
        self._attempts: dict[str, int] = {}
        self._ids = itertools.count(1)
        self.placed: list[tuple[str, str]] = []
        self.undelivered: list[CallResult] = []

    def connect(self, sink: ResultSink) -> None:
        """Wire results to the app (what configuring a webhook URL does for Vapi)."""
        self._sink = sink

    def place_call(self, leader: TeamLeader) -> str:
        with self._lock:
            attempt = self._attempts.get(leader.row_id, 0)
            self._attempts[leader.row_id] = attempt + 1
            script = self._scripts.get(leader.row_id) or [self._default]
            call = script[min(attempt, len(script) - 1)]
            if call.fail_to_place:
                raise CallProviderError("Simulated provider failure")
            call_id = f"fake-{next(self._ids)}"
            self.placed.append((leader.row_id, call_id))
        result = CallResult(
            row_id=leader.row_id,
            outcome=call.outcome,
            reached=call.reached,
            eta=call.eta,
            delay_minutes=call.delay_minutes,
            notes=call.notes,
            problem_reported=call.problem_reported,
            call_id=call_id,
        )
        self._deliver(result)
        return call_id

    def _deliver(self, result: CallResult) -> None:
        sink = self._sink
        if sink is None or self._scheduler is None:
            with self._lock:
                self.undelivered.append(result)
            return
        self._scheduler.schedule_retry(result.row_id, self._delay, lambda _row: sink(result))

    def take_undelivered(self) -> list[CallResult]:
        with self._lock:
            results, self.undelivered = self.undelivered, []
        return results


# Fake-mode demo: each leader (in Sheet order) gets the next scenario.
DEMO_SCENARIOS: tuple[tuple[ScriptedCall, ...], ...] = (
    (ScriptedCall(reached=True, notes="Reached the station, waiting at exit 1"),),
    (ScriptedCall(CallOutcome.NO_ANSWER), ScriptedCall(CallOutcome.NO_ANSWER)),
    (
        ScriptedCall(CallOutcome.BUSY),
        ScriptedCall(eta="12:10", delay_minutes=45, notes="Train held near Kazipet"),
    ),
    (ScriptedCall(eta="09:50", delay_minutes=15),),
    (ScriptedCall(problem_reported=True, notes="Lost luggage; group split up"),),
    (ScriptedCall(fail_to_place=True), ScriptedCall(reached=True)),
    (
        ScriptedCall(CallOutcome.VOICEMAIL),
        ScriptedCall(eta="09:30", delay_minutes=0, notes="On the bus, on time"),
    ),
)


def demo_scripts(row_ids: Sequence[str]) -> dict[str, tuple[ScriptedCall, ...]]:
    return {row: DEMO_SCENARIOS[i % len(DEMO_SCENARIOS)] for i, row in enumerate(row_ids)}


def scenario_script(scenario: str, delay_minutes: int, notes: str) -> tuple[ScriptedCall, ...]:
    """Calls for one synthetic-event scenario (``data/synthetic/arrivals.csv``)."""
    scripts: dict[str, tuple[ScriptedCall, ...]] = {
        "reached": (ScriptedCall(reached=True, notes=notes or "Reached the station"),),
        "on_time": (ScriptedCall(eta="on time", delay_minutes=0, notes=notes or "On time"),),
        "delayed_short": (ScriptedCall(delay_minutes=delay_minutes, notes=notes),),
        "delayed_long": (
            ScriptedCall(CallOutcome.BUSY),
            ScriptedCall(delay_minutes=delay_minutes, notes=notes),
        ),
        "problem": (ScriptedCall(problem_reported=True, notes=notes),),
        "no_answer": (ScriptedCall(CallOutcome.NO_ANSWER), ScriptedCall(CallOutcome.NO_ANSWER)),
        "provider_error_then_reached": (
            ScriptedCall(fail_to_place=True),
            ScriptedCall(reached=True, notes=notes or "Reached the station"),
        ),
    }
    if scenario not in scripts:
        raise ValueError(f"Unknown arrival scenario {scenario!r}")
    return scripts[scenario]


def load_scenario_scripts(path: Path) -> dict[str, tuple[ScriptedCall, ...]]:
    """``team_id,scenario,delay_minutes,notes`` rows -> scripts keyed by row id."""
    with path.open(encoding="utf-8", newline="") as fh:
        return {
            row["team_id"]: scenario_script(
                row["scenario"], int(row["delay_minutes"] or 0), row["notes"]
            )
            for row in csv.DictReader(fh)
        }
