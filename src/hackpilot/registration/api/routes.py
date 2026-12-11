"""``/registration/*`` and ``/analytics/*``. Personal data is masked in every response."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.core.privacy import mask_email, mask_phone
from hackpilot.registration.api.schemas import (
    AccommodationRow,
    Count,
    DataQualityOut,
    DayCount,
    GenderShare,
    IngestOut,
    LeadersPreviewOut,
    LeadersSyncOut,
    ParticipantOut,
    ReportOut,
    StationArrivals,
    SummaryOut,
    SyncStatusOut,
    TeamOut,
)
from hackpilot.registration.container import RegistrationContainer
from hackpilot.registration.domain import (
    FormNotLinkedError,
    Participant,
    RegistrationClosedError,
    Team,
    UploadError,
)
from hackpilot.registration.services import IngestResult
from hackpilot.registration.services.analytics import report_to_dict

MAX_UPLOAD_BYTES = 5_000_000


router = APIRouter(prefix="/registration", tags=["registration"], dependencies=[OrganizerOnly])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[OrganizerOnly])


def get_registration(request: Request) -> RegistrationContainer:
    container: RegistrationContainer = request.app.state.registration
    return container


RegistrationDep = Annotated[RegistrationContainer, Depends(get_registration)]
Top = Annotated[int | None, Query(ge=1, le=500)]


def _ingested(result: IngestResult) -> dict[str, Any]:
    return {"received": result.received, "new": result.new, "report": report_to_dict(result.report)}


def participant_out(p: Participant) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "email": mask_email(p.email) if p.email else "",
        "phone": mask_phone(p.phone) if p.phone else "",
        "college": p.college,
        "city": p.city,
        "state": p.state,
        "gender": p.gender.value,
        "team_id": p.team_id,
        "role": p.role.value,
        "skills": list(p.skills),
        "track": p.track,
        "needs_accommodation": p.needs_accommodation,
        "arrival_station": p.arrival_station,
        "arrival_time": p.arrival_time.isoformat() if p.arrival_time else None,
        "source": p.source,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "issues": [i.value for i in p.issues],
    }


def team_out(t: Team) -> dict[str, Any]:
    return {
        "team_id": t.team_id,
        "name": t.name,
        "leader_participant_id": t.leader_participant_id,
        "track": t.track,
        "college": t.college,
        "size": t.size,
        "issues": [i.value for i in t.issues],
    }


@router.post("/ingest-form", response_model=IngestOut)
def ingest_form(reg: RegistrationDep) -> dict[str, Any]:
    """Pull new rows from the Google Form response tab and re-clean.

    409 when registration is closed or no Form is linked to the Sheet yet."""
    try:
        return _ingested(reg.form_sync.pull())
    except (RegistrationClosedError, FormNotLinkedError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("/sync-status", response_model=SyncStatusOut)
def sync_status(reg: RegistrationDep) -> SyncStatusOut:
    """How the last Form pull went (timer or button). ``at`` is "" before the first."""
    s = reg.form_sync.status()
    return SyncStatusOut(
        interval_seconds=s.interval_seconds,
        at=s.at,
        ok=s.ok,
        new=s.new,
        participants=s.participants,
        error=s.error,
    )


CSV_BODY = {
    "requestBody": {
        "required": True,
        "content": {"text/csv": {"schema": {"type": "string"}}},
    }
}


@router.post("/upload", response_model=IngestOut, openapi_extra=CSV_BODY)
async def upload(request: Request, reg: RegistrationDep) -> dict[str, Any]:
    """Body: the CSV file itself (``Content-Type: text/csv``)."""
    body = await request.body()
    if len(body) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "CSV is larger than 5 MB")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "CSV must be UTF-8") from None
    try:
        return _ingested(reg.registrations.ingest_upload(text))
    except UploadError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    except RegistrationClosedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("/report", response_model=ReportOut)
def report(reg: RegistrationDep) -> dict[str, Any]:
    return report_to_dict(reg.registrations.report())


@router.get("/participants", response_model=list[ParticipantOut])
def participants(reg: RegistrationDep) -> list[dict[str, Any]]:
    return [participant_out(p) for p in reg.registrations.participants()]


@router.get("/teams", response_model=list[TeamOut])
def teams(reg: RegistrationDep) -> list[dict[str, Any]]:
    return [team_out(t) for t in reg.registrations.teams()]


@router.get("/leaders/preview", response_model=LeadersPreviewOut)
def leaders_preview(reg: RegistrationDep) -> dict[str, Any]:
    plan = reg.leader_sync.plan()
    return {
        "rows": [
            {"row_id": r.row_id} | r.cells() | {"phone": mask_phone(r.phone)} for r in plan.rows
        ],
        "skipped": [{"team_id": s.team_id, "reason": s.reason} for s in plan.skipped],
    }


@router.post("/leaders/sync", response_model=LeadersSyncOut)
def leaders_sync(reg: RegistrationDep) -> dict[str, Any]:
    outcome = reg.leader_sync.sync()
    r = outcome.result
    return {
        "inserted": r.inserted,
        "updated": r.updated,
        "unchanged": r.unchanged,
        "writes": r.writes,
        "skipped": [{"team_id": s.team_id, "reason": s.reason} for s in outcome.skipped],
        "conflicts": [{"team_id": t, "reason": reason} for t, reason in r.conflicts],
    }


@analytics_router.get("/summary", response_model=SummaryOut)
def summary(reg: RegistrationDep) -> dict[str, Any]:
    return reg.analytics.summary()


@analytics_router.get("/registrations-over-time", response_model=list[DayCount])
def over_time(reg: RegistrationDep) -> list[dict[str, Any]]:
    return reg.analytics.registrations_over_time()


def _breakdown(field: str) -> Any:
    def endpoint(reg: RegistrationDep, top: Top = None) -> list[dict[str, Any]]:
        return reg.analytics.breakdown(field, top)

    endpoint.__name__ = f"by_{field}"
    return endpoint


for _path, _field in (
    ("colleges", "college"),
    ("cities", "city"),
    ("states", "state"),
    ("tracks", "track"),
    ("sources", "source"),
):
    analytics_router.add_api_route(
        f"/{_path}", _breakdown(_field), methods=["GET"], response_model=list[Count]
    )


@analytics_router.get("/skills", response_model=list[Count])
def skills(reg: RegistrationDep, top: Top = None) -> list[dict[str, Any]]:
    return reg.analytics.skills(top)


@analytics_router.get("/gender", response_model=list[GenderShare])
def gender(reg: RegistrationDep) -> list[dict[str, Any]]:
    return reg.analytics.gender()


@analytics_router.get("/accommodation", response_model=list[AccommodationRow])
def accommodation(reg: RegistrationDep) -> list[dict[str, Any]]:
    return reg.analytics.accommodation()


@analytics_router.get("/arrivals", response_model=list[StationArrivals])
def arrivals(reg: RegistrationDep) -> list[dict[str, Any]]:
    return reg.analytics.arrivals()


@analytics_router.get("/data-quality", response_model=DataQualityOut)
def data_quality(reg: RegistrationDep) -> dict[str, Any]:
    return reg.analytics.data_quality()
