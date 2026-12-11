"""Organizer API for post-event work."""

from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse, PlainTextResponse

from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.core.proposals import Proposal
from hackpilot.postevent.container import PostEventContainer

router = APIRouter(prefix="/postevent", tags=["post-event"], dependencies=[OrganizerOnly])


def get_postevent(request: Request) -> PostEventContainer:
    container: PostEventContainer = request.app.state.postevent
    return container


PostEventDep = Annotated[PostEventContainer, Depends(get_postevent)]


def proposal_out(p: Proposal | None) -> dict[str, Any] | None:
    if p is None:
        return None
    return {
        "proposal_id": p.id,
        "kind": p.kind,
        "title": p.title,
        "summary": p.summary,
        "status": p.status.value,
        "result": p.result,
        "error": p.error,
    }


@router.post("/certificates/send", summary="Propose certificates + thank-you emails")
def send_certificates(post: PostEventDep) -> dict[str, Any] | None:
    return proposal_out(post.certificates.propose())


@router.post("/certificates/render", summary="Render every certificate PDF (no email)")
def render_certificates(post: PostEventDep) -> dict[str, Any]:
    rendered = post.certificates.render_all()
    return {
        "rendered": len(rendered),
        "achievement": sum(1 for r, _ in rendered if r.achievement),
        "files": [f"/postevent/certificates/{r.participant_id}" for r, _ in rendered],
    }


@router.get("/certificates/{participant_id}", summary="One certificate PDF")
def certificate(participant_id: str, post: PostEventDep) -> FileResponse:
    path = post.certificates.certificate_path(participant_id)
    if not participant_id.isalnum() or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No certificate rendered for this id")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/feedback", summary="Feedback analysis (NPS, tones, themes; no emails)")
def feedback(post: PostEventDep) -> dict[str, Any]:
    a = post.feedback.analysis()
    data = asdict(a)
    data["response_rate"] = round(a.response_rate, 3)
    data["themes"] = [
        {"name": t.name, "praised": t.praised, "criticised": t.criticised} for t in a.themes
    ]
    return data


@router.post("/feedback/reminders", summary="Propose reminders to non-responders now")
def reminders(post: PostEventDep) -> dict[str, Any] | None:
    return proposal_out(post.certificates.propose_reminders())


@router.post("/report", summary="Build the final report (Markdown + PDF)")
def build_report(post: PostEventDep) -> dict[str, str]:
    md, pdf = post.report.build()
    return {"markdown": str(md), "pdf": str(pdf)}


@router.get("/report", response_class=PlainTextResponse, summary="The final report (Markdown)")
def report(post: PostEventDep) -> str:
    return post.report.markdown()


@router.post("/purge", summary="Propose purging raw registrations (privacy)")
def purge(post: PostEventDep) -> dict[str, Any] | None:
    return proposal_out(post.purge.propose())
