"""HTTP routes. Thin: translate HTTP <-> use cases, nothing else."""

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from starlette.concurrency import run_in_threadpool

from hackpilot.arrival.adapters.vapi.report_parser import ReportParseError
from hackpilot.arrival.api.dependencies import (
    Authorized,
    ContainerDep,
    ViewerDep,
    WebhookAuthorized,
)
from hackpilot.arrival.api.schemas import CampaignOut, LeaderOut, WebhookOut
from hackpilot.arrival.container import Container
from hackpilot.arrival.ports import LeaderNotFoundError, PortError

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
def health(container: ContainerDep) -> dict[str, str]:
    return {"status": "ok", "mode": container.settings.mode.value}


@router.get("/status")
def get_status(container: ContainerDep, viewer: ViewerDep) -> list[LeaderOut]:
    """Every leader; a signed-in coordinator sees only their station."""
    try:
        leaders = container.repository.list_all()
        if viewer is not None:
            leaders = [x for x in leaders if x.station == viewer.station]
        return [LeaderOut.from_leader(x) for x in leaders]
    except PortError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.post("/start-calls", dependencies=[Authorized])
def start_calls(container: ContainerDep) -> CampaignOut:
    try:
        report = container.campaign.start()
    except PortError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    return CampaignOut(
        started=report.started,
        failed=report.failed,
        skipped=report.skipped,
        skip_reasons=report.skip_reasons,
    )


@router.post("/calls/{row_id}")
def call_one(row_id: str, container: ContainerDep, viewer: ViewerDep) -> CampaignOut:
    """Call a single leader. A signed-in coordinator may call only their station's leaders."""
    try:
        if viewer is not None and container.repository.get(row_id).station != viewer.station:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not a leader at your station")
        outcome, reason = container.campaign.try_call(row_id)
    except LeaderNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PortError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    report = CampaignOut(started=[], failed=[], skipped=[])
    getattr(report, outcome).append(row_id)
    if reason:
        report.skip_reasons[row_id] = reason
    return report


@router.post("/vapi/webhook", dependencies=[WebhookAuthorized])
async def vapi_webhook(request: Request, container: ContainerDep) -> WebhookOut:
    try:
        payload: Any = await request.json()
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Body is not JSON") from None
    container.payload_recorder.record(payload)
    message = payload.get("message") if isinstance(payload, dict) else None
    message_type = message.get("type") if isinstance(message, dict) else None
    if message_type != "end-of-call-report":
        return WebhookOut(handled=False, detail=f"ignored message type {message_type!r}")
    # Sheet + Telegram calls are blocking: keep them off the event loop.
    return await run_in_threadpool(_handle_report, container, payload)


def _handle_report(container: Container, payload: dict[str, Any]) -> WebhookOut:
    try:
        result = container.report_parser.parse(payload)
    except ReportParseError as exc:
        logger.error("Unusable end-of-call report", extra={"error": str(exc)})
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    try:
        decision = container.campaign.handle_result(result)
    except LeaderNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PortError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    if decision is None:
        return WebhookOut(handled=False, row_id=result.row_id, detail="duplicate or stale report")
    return WebhookOut(
        handled=True,
        row_id=result.row_id,
        action=decision.action.value,
        status=decision.status.value,
        detail=decision.reason,
    )
