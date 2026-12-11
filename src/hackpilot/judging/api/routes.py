"""Judging API: organizer endpoints plus the public one-time scoring pages."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.core.proposals import Proposal
from hackpilot.judging.api.score_page import message, score_form
from hackpilot.judging.container import JudgingContainer
from hackpilot.judging.domain import InvalidScoreError, NoPanelPlanError, Standing
from hackpilot.judging.domain.scoring import tie_action_items
from hackpilot.judging.services import LinkError


class JudgeProgress(BaseModel):
    judge_id: str
    submitted: int
    expected: int


class ProgressOut(BaseModel):
    expected: int
    submitted: int
    judges: list[JudgeProgress]


router = APIRouter(prefix="/judging", tags=["judging"], dependencies=[OrganizerOnly])
public_router = APIRouter(prefix="/judging/score", tags=["judging"])


def get_judging(request: Request) -> JudgingContainer:
    container: JudgingContainer = request.app.state.judging
    return container


JudgingDep = Annotated[JudgingContainer, Depends(get_judging)]


def proposal_out(p: Proposal) -> dict[str, Any]:
    return {
        "proposal_id": p.id,
        "kind": p.kind,
        "title": p.title,
        "summary": p.summary,
        "status": p.status.value,
        "result": p.result,
        "error": p.error,
    }


def standing_out(s: Standing) -> dict[str, Any]:
    return {
        "rank": s.rank,
        "team_id": s.team_id,
        "team_name": s.team_name,
        "track": s.track,
        "score": s.normalized,
        "raw": s.raw,
        "judges": s.judges,
        "tied": s.tied,
        "tie_break": s.tie_break,
    }


@router.post("/panels/plan", summary="Solve panels + slots (CP-SAT) and propose them")
def plan_panels(judging: JudgingDep) -> dict[str, Any]:
    try:
        return proposal_out(judging.panels.propose())
    except NoPanelPlanError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/panels", summary="The approved panels and schedule")
def panels(judging: JudgingDep) -> dict[str, Any]:
    plan = judging.panels.current()
    if plan is None:
        return {"approved": False, "panels": [], "conflicts_avoided": []}
    return {
        "approved": True,
        "panels": [
            {
                "room": p.room,
                "judges": list(p.judge_ids),
                "slots": [
                    {
                        "team_id": t,
                        "start": slot.start.isoformat(),
                        "end": slot.end.isoformat(),
                    }
                    for t in p.team_ids
                    if (slot := plan.slot_of(t)) is not None
                ],
            }
            for p in plan.panels
        ],
        "conflicts_avoided": [list(pair) for pair in plan.conflicts_avoided],
    }


@router.get("/progress", summary="Scores submitted per judge", response_model=ProgressOut)
def progress(judging: JudgingDep) -> dict[str, Any]:
    return judging.scoring.progress()


@router.post("/simulate", summary="Fake mode: simulated judges submit every missing score")
def simulate(judging: JudgingDep) -> dict[str, int]:
    if judging.simulation is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Simulation is only available in MODE=fake")
    return {"submitted": judging.simulation.run()}


@router.get("/leaderboard", summary="Live standings (normalised per judge, tie-broken)")
def leaderboard(judging: JudgingDep, track: str | None = None) -> dict[str, Any]:
    rows = judging.results.leaderboard(track)
    return {
        "overall": [standing_out(s) for s in rows],
        "action_items": tie_action_items(rows),
        "tracks": judging.results.tracks(),
        "judges": judging.results.judges(),
    }


@router.post("/results/publish", summary="Propose publishing the leaderboard and awards")
def publish(judging: JudgingDep) -> dict[str, Any]:
    return proposal_out(judging.results.propose())


@public_router.get("/{token}", response_class=HTMLResponse, include_in_schema=False)
def score_page(token: str, request: Request) -> HTMLResponse:
    judging = get_judging(request)
    try:
        info = judging.scoring.form(token)
    except LinkError as exc:
        return HTMLResponse(message("Link not usable", str(exc)), status.HTTP_410_GONE)
    return HTMLResponse(score_form(token, info["judge"], info["team"], info["track"]))


@public_router.post("/{token}", summary="Submit a score (form post or JSON)", response_model=None)
async def submit_score(token: str, request: Request) -> HTMLResponse | JSONResponse:
    judging = get_judging(request)
    is_json = request.headers.get("content-type", "").startswith("application/json")
    body: dict[str, Any] = await request.json() if is_json else dict(await request.form())
    comment = str(body.pop("comment", "") or "")
    try:
        score = judging.scoring.submit(token, body, comment)
    except LinkError as exc:
        if is_json:
            return JSONResponse({"detail": str(exc)}, status.HTTP_410_GONE)
        return HTMLResponse(message("Link not usable", str(exc)), status.HTTP_410_GONE)
    except InvalidScoreError as exc:
        if is_json:
            return JSONResponse({"detail": str(exc)}, status.HTTP_422_UNPROCESSABLE_CONTENT)
        return HTMLResponse(message("Please check the score", str(exc)), 422)
    if is_json:
        return JSONResponse({"team_id": score.team_id, "total": score.total})
    return HTMLResponse(message("Thank you!", f"Your score ({score.total:.2f}) was recorded."))
