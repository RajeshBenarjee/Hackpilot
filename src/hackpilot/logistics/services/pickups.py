"""Plan station pickups (a Proposal); re-plan when arrival reports a delay."""

import csv
import logging
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from hackpilot.core.events import LeaderStatusChanged
from hackpilot.core.mail import Email, Mailer, send_all
from hackpilot.core.ports import Notifier
from hackpilot.core.proposals import Proposal, ProposalService, ProposalStatus
from hackpilot.logistics.domain import PickupPlan, PlanChange, diff_plans, plan_pickups
from hackpilot.logistics.domain.messages import (
    coordinator_sheet,
    pickup_email,
    replan_coordinator_message,
    replan_email,
)
from hackpilot.logistics.domain.pickups import affected_stations
from hackpilot.logistics.domain.serialize import (
    changes_from_list,
    changes_to_list,
    pickup_plan_from_dict,
    pickup_plan_to_dict,
)
from hackpilot.logistics.ports import LogisticsData, PlanStore

logger = logging.getLogger(__name__)

PICKUPS_KIND = "logistics.pickup_plan"
REPLAN_KIND = "logistics.pickup_replan"
SYSTEM_ACTOR = "system"


class PickupService:
    def __init__(
        self,
        data: LogisticsData,
        store: PlanStore,
        proposals: ProposalService,
        mailer: Mailer,
        notifier: Notifier,
        *,
        event_name: str,
        export_dir: Path,
        window_minutes: int = 30,
        turnaround_minutes: int = 90,
        time_limit_seconds: float = 10.0,
    ) -> None:
        self._data = data
        self._store = store
        self._proposals = proposals
        self._mailer = mailer
        self._notifier = notifier
        self._event = event_name
        self._export_dir = export_dir
        self._window = window_minutes
        self._turnaround = turnaround_minutes
        self._time_limit = time_limit_seconds
        self._lock = threading.Lock()

    def solve(self, previous: PickupPlan | None = None) -> PickupPlan:
        return plan_pickups(
            self._data.arrivals(),
            self._data.vehicles(),
            window_minutes=self._window,
            turnaround_minutes=self._turnaround,
            time_limit_seconds=self._time_limit,
            previous=previous,
        )

    def propose(self) -> Proposal:
        plan = self.solve()
        people = sum(t.seats_used for t in plan.trips)
        summary = (
            f"{len(plan.trips)} trips carry {people} people; {len(plan.unserved)} teams "
            "need another arrangement. Approving messages coordinators and team leaders."
        )
        return self._proposals.propose(
            PICKUPS_KIND, "Station pickups", {"plan": pickup_plan_to_dict(plan)}, summary
        )

    def execute(self, payload: Mapping[str, Any]) -> str:
        plan = pickup_plan_from_dict(payload["plan"])
        names = self._data.team_names()
        self._store.save_pickups(plan, names)
        self._export(plan, names)
        coordinators = self._data.coordinators()
        filled = self._store.fill_coordinators(
            {
                team: coordinators[trip.station]
                for trip in plan.trips
                for team in trip.team_ids
                if trip.station in coordinators
            }
        )
        stations = sorted({t.station for t in plan.trips})
        for station in stations:
            self._notifier.notify_coordinator(
                coordinators.get(station, ""), coordinator_sheet(station, plan, names)
            )
        if plan.unserved:
            lines = [f"Pickups: {len(plan.unserved)} team(s) not scheduled:"]
            lines += [f"- {names.get(u.id, u.id)} ({u.id}): {u.reason}" for u in plan.unserved]
            self._notifier.notify_organizer("\n".join(lines))
        sent, failures = send_all(self._mailer, self._leader_emails(plan, plan.trips_team_ids()))
        result = (
            f"Saved {len(plan.trips)} trips; briefed {len(stations)} coordinators; "
            f"emailed {sent} team leaders; {len(plan.unserved)} teams unscheduled; "
            f"{filled} Leaders rows got their coordinator"
        )
        return result + (f"; {len(failures)} emails failed" if failures else "")

    def on_status_changed(self, event: LeaderStatusChanged) -> Proposal | None:
        """A delay can move a team to a later pickup: propose the new plan (diff only)."""
        if not event.delay_minutes and event.new_status != "DELAYED":
            return None
        with self._lock:
            current = self._store.load_pickups()
            if current is None:
                return None  # nothing approved yet; the first plan will include the delay
            new = self.solve(previous=current)
            teams = [a.team_id for a in self._data.arrivals()]
            changes = diff_plans(current, new, teams)
            if not changes:
                logger.info("Delay needs no pickup change", extra={"row_id": event.row_id})
                return None
            for pending in self._proposals.find(ProposalStatus.PENDING):
                if pending.kind == REPLAN_KIND:
                    self._proposals.reject(
                        pending.id, SYSTEM_ACTOR, "superseded by a newer re-plan"
                    )
            names = self._data.team_names()
            summary = "; ".join(
                f"{names.get(c.team_id, c.team_id)}: {c.before} -> {c.after}" for c in changes
            )
            return self._proposals.propose(
                REPLAN_KIND,
                f"Re-plan pickups ({names.get(event.row_id, event.row_id)} delayed "
                f"{event.delay_minutes or 0} min)",
                {
                    "plan": pickup_plan_to_dict(new),
                    "changes": changes_to_list(changes),
                    "before": pickup_plan_to_dict(current),
                },
                summary,
            )

    def execute_replan(self, payload: Mapping[str, Any]) -> str:
        plan = pickup_plan_from_dict(payload["plan"])
        before = pickup_plan_from_dict(payload["before"])
        changes = changes_from_list(payload["changes"])
        names = self._data.team_names()
        self._store.save_pickups(plan, names)
        self._export(plan, names)
        coordinators = self._data.coordinators()
        stations = affected_stations(plan, changes, before)
        for station in stations:
            mine = [
                c
                for c in changes
                if any(
                    (t := p.trip_of(c.team_id)) is not None and t.station == station
                    for p in (plan, before)
                )
            ]
            self._notifier.notify_coordinator(
                coordinators.get(station, ""), replan_coordinator_message(station, mine, names)
            )
        sent, _ = send_all(self._mailer, self._change_emails(changes, names))
        return (
            f"Re-planned {len(changes)} team(s); told {len(stations)} coordinators; "
            f"emailed {sent} leaders"
        )

    def replans(self) -> list[Proposal]:
        """Every pickup re-plan proposal, newest first (pending, approved or rejected)."""
        found = [p for p in self._proposals.find() if p.kind == REPLAN_KIND]
        return sorted(found, key=lambda p: p.created_at, reverse=True)

    def current(self) -> PickupPlan | None:
        return self._store.load_pickups()

    def _leader_emails(self, plan: PickupPlan, team_ids: list[str]) -> list[Email]:
        leaders = self._data.team_leaders()
        contacts = self._data.contacts()
        names = self._data.team_names()
        kinds = {v.vehicle_id: v.kind for v in self._data.vehicles()}
        emails = []
        for team_id in team_ids:
            trip = plan.trip_of(team_id)
            who = contacts.get(leaders.get(team_id, ""))
            if trip is None or who is None:
                continue
            subject, body = pickup_email(
                who.name,
                names.get(team_id, team_id),
                trip,
                kinds.get(trip.vehicle_id, "vehicle"),
                self._event,
            )
            emails.append(Email(who.email, subject, body, tag="pickup"))
        return emails

    def _change_emails(self, changes: list[PlanChange], names: Mapping[str, str]) -> list[Email]:
        leaders = self._data.team_leaders()
        contacts = self._data.contacts()
        emails = []
        for change in changes:
            who = contacts.get(leaders.get(change.team_id, ""))
            if who is None:
                continue
            subject, body = replan_email(
                who.name, names.get(change.team_id, change.team_id), change, self._event
            )
            emails.append(Email(who.email, subject, body, tag="pickup-change"))
        return emails

    def _export(self, plan: PickupPlan, names: Mapping[str, str]) -> None:
        self._export_dir.mkdir(parents=True, exist_ok=True)
        with (self._export_dir / "pickup_plan.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(
                ["trip_id", "vehicle_id", "station", "pickup_at", "teams", "seats", "note"]
            )
            for t in plan.trips:
                writer.writerow(
                    [
                        t.trip_id,
                        t.vehicle_id,
                        t.station,
                        t.pickup_at.strftime("%Y-%m-%d %H:%M"),
                        "; ".join(f"{names.get(i, i)} ({i})" for i in t.team_ids),
                        f"{t.seats_used}/{t.capacity}",
                        "",
                    ]
                )
            for u in plan.unserved:
                writer.writerow(["", "", "", "", f"{names.get(u.id, u.id)} ({u.id})", "", u.reason])
