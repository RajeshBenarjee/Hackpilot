"""Plan rooms (a Proposal), then save, export and email the approved plan."""

import csv
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from hackpilot.core.mail import Email, Mailer, send_all
from hackpilot.core.ports import Notifier
from hackpilot.core.proposals import Proposal, ProposalService
from hackpilot.logistics.domain import RoomPlan, plan_rooms
from hackpilot.logistics.domain.messages import no_room_email, room_email, unassigned_alert
from hackpilot.logistics.domain.serialize import room_plan_from_dict, room_plan_to_dict
from hackpilot.logistics.ports import LogisticsData, PlanStore

logger = logging.getLogger(__name__)

ROOMS_KIND = "logistics.room_plan"


class RoomService:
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
        time_limit_seconds: float = 10.0,
    ) -> None:
        self._data = data
        self._store = store
        self._proposals = proposals
        self._mailer = mailer
        self._notifier = notifier
        self._event = event_name
        self._export_dir = export_dir
        self._time_limit = time_limit_seconds

    def propose(self) -> Proposal:
        guests = self._data.guests()
        rooms = self._data.rooms()
        plan = plan_rooms(guests, rooms, time_limit_seconds=self._time_limit)
        beds = sum(r.capacity for r in rooms)
        summary = (
            f"{len(plan.assignments)} of {len(guests)} guests housed in "
            f"{len({a.room_id for a in plan.assignments})} rooms ({beds} beds); "
            f"{len(plan.unassigned)} without a bed. Approving emails every guest."
        )
        logger.info("Room plan proposed", extra={"housed": len(plan.assignments)})
        return self._proposals.propose(
            ROOMS_KIND, "Room allocation", {"plan": room_plan_to_dict(plan)}, summary
        )

    def execute(self, payload: Mapping[str, Any]) -> str:
        plan = room_plan_from_dict(payload["plan"])
        rooms = {r.room_id: r for r in self._data.rooms()}
        contacts = self._data.contacts()
        self._store.save_rooms(plan, list(rooms.values()), contacts)
        self._export(plan, contacts)
        emails = []
        for a in plan.assignments:
            who = contacts.get(a.participant_id)
            if who is None or a.room_id not in rooms:
                continue
            mates = [
                contacts[p].name
                for p in plan.occupants(a.room_id)
                if p != a.participant_id and p in contacts
            ]
            subject, body = room_email(who.name, rooms[a.room_id], mates, self._event)
            emails.append(Email(who.email, subject, body, tag="room"))
        for u in plan.unassigned:
            who = contacts.get(u.id)
            if who is not None:
                subject, body = no_room_email(who.name, self._event)
                emails.append(Email(who.email, subject, body, tag="room-pending"))
        sent, failures = send_all(self._mailer, emails)
        if plan.unassigned:
            names = {pid: c.name for pid, c in contacts.items()}
            self._notifier.notify_organizer(unassigned_alert(plan.unassigned, names))
        result = (
            f"Saved {len(plan.assignments)} room assignments; emailed {sent} guests; "
            f"{len(plan.unassigned)} without a bed (organizer alerted)"
        )
        if failures:
            result += f"; {len(failures)} emails failed: " + "; ".join(failures[:5])
        return result

    def current(self) -> RoomPlan | None:
        return self._store.load_rooms()

    def _export(self, plan: RoomPlan, contacts: Mapping[str, Any]) -> None:
        self._export_dir.mkdir(parents=True, exist_ok=True)
        with (self._export_dir / "room_plan.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(["participant_id", "name", "team_id", "room_id", "note"])
            for a in plan.assignments:
                who = contacts.get(a.participant_id)
                writer.writerow(
                    [
                        a.participant_id,
                        who.name if who else "",
                        who.team_id if who else "",
                        a.room_id,
                        "",
                    ]
                )
            for u in plan.unassigned:
                who = contacts.get(u.id)
                writer.writerow(
                    [u.id, who.name if who else "", who.team_id if who else "", "", u.reason]
                )
