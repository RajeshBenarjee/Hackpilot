"""Human-readable alert texts. One reason to change: wording."""

from hackpilot.arrival.domain import CallResult, Decision, TeamLeader, TravelStatus


def _when(leader: TeamLeader) -> str:
    return f"{leader.expected_arrival:%d %b %H:%M}"


def _who(leader: TeamLeader) -> str:
    return f"{leader.name} ({leader.group_name})"


def _details(result: CallResult) -> str:
    parts = []
    if result.eta:
        parts.append(f"ETA: {result.eta}")
    if result.notes:
        parts.append(f"Notes: {result.notes}")
    return ("\n" + "\n".join(parts)) if parts else ""


class AlertComposer:
    def coordinator_alert(self, leader: TeamLeader, result: CallResult, decision: Decision) -> str:
        if decision.status is TravelStatus.ESCALATED and result.outcome.is_unanswered:
            return (
                f"⚠️ Could not reach {_who(leader)} after {leader.attempts} calls. "
                f"Expected at {leader.station} at {_when(leader)}. The organizer has been alerted."
            )
        if decision.status is TravelStatus.ESCALATED:
            return (
                f"🚨 {_who(leader)} — {decision.reason}. Expected at {leader.station} at "
                f"{_when(leader)}. The organizer has been alerted.{_details(result)}"
            )
        if decision.status is TravelStatus.DELAYED:
            return (
                f"🕒 {_who(leader)} is running {result.effective_delay} min late to "
                f"{leader.station} (due {_when(leader)}).{_details(result)}"
            )
        if result.reached:
            return (
                f"✅ {_who(leader)} has reached {leader.station}. Please arrange pickup."
                f"{_details(result)}"
            )
        return (
            f"🚆 {_who(leader)} is on the way to {leader.station}, on schedule for "
            f"{_when(leader)}.{_details(result)}"
        )

    def organizer_escalation(
        self, leader: TeamLeader, result: CallResult, decision: Decision
    ) -> str:
        return (
            f"🚨 ESCALATION: {_who(leader)}, phone {leader.phone}\n"
            f"Reason: {decision.reason}\n"
            f"Travel: {leader.mode.value} to {leader.station}, due {_when(leader)}\n"
            f"Coordinator: {leader.coordinator}{_details(result)}"
        )
