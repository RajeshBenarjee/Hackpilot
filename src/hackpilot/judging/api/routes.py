"""Judging API: organizer endpoints plus the public one-time scoring pages."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse

from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.core.auth import Principal, Role
from hackpilot.core.auth.web import require_roles
from hackpilot.core.proposals import Proposal
from hackpilot.core.proposals.api import ProposalRefOut
from hackpilot.judging.api.schemas import (
    Assignment,
    JudgeProfile,
    LeaderboardOut,
    MissingScore,
    MyJudgingOut,
    PanelJudge,
    PanelOut,
    PanelsOut,
    ProgressOut,
    ScoreFormOut,
    ScoreIn,
    ScoreOut,
    SimulateOut,
    SlotOut,
    StandingOut,
)
from hackpilot.judging.api.score_page import message, score_form
from hackpilot.judging.container import JudgingContainer
from hackpilot.judging.domain import (
    SCORE_MAX,
    SCORE_MIN,
    InvalidScoreError,
    NoPanelPlanError,
    Standing,
)
from hackpilot.judging.domain.scoring import tie_action_items
from hackpilot.judging.services import LinkError

router = APIRouter(prefix="/judging", tags=["judging"], dependencies=[OrganizerOnly])
public_router = APIRouter(prefix="/judging/score", tags=["judging"])
judge_router = APIRouter(prefix="/judging/me", tags=["judging"])
JudgeDep = Annotated[Principal, require_roles(Role.JUDGE)]


def get_judging(request: Request) -> JudgingContainer:
    container: JudgingContainer = request.app.state.judging
    return container


JudgingDep = Annotated[JudgingContainer, Depends(get_judging)]


def proposal_out(p: Proposal) -> ProposalRefOut:
    return ProposalRefOut(
        proposal_id=p.id,
        kind=p.kind,
        title=p.title,
        summary=p.summary,
        status=p.status,
        result=p.result,
        error=p.error,
    )


def standing_out(s: Standing) -> StandingOut:
    return StandingOut(
        rank=s.rank,
        team_id=s.team_id,
        team_name=s.team_name,
        track=s.track,
        score=s.normalized,
        raw=s.raw,
        judges=s.judges,
        tied=s.tied,
        tie_break=s.tie_break,
    )


@router.post("/panels/plan", summary="Solve panels + slots (CP-SAT) and propose them")
def plan_panels(judging: JudgingDep) -> ProposalRefOut:
    try:
        return proposal_out(judging.panels.propose())
    except NoPanelPlanError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/panels", summary="The approved panels and schedule")
def panels(judging: JudgingDep) -> PanelsOut:
    plan = judging.panels.current()
    if plan is None:
        return PanelsOut(approved=False, panels=[], conflicts_avoided=[])
    teams = {t.team_id: t.name for t in judging.scoring.teams()}
    judges = judging.scoring.judge_names()
    return PanelsOut(
        approved=True,
        panels=[
            PanelOut(
                room=p.room,
                judges=list(p.judge_ids),
                judge_names=[PanelJudge(judge_id=j, name=judges.get(j, j)) for j in p.judge_ids],
                slots=[
                    SlotOut(
                        team_id=t,
                        team_name=teams.get(t, t),
                        start=slot.start.isoformat(),
                        end=slot.end.isoformat(),
                    )
                    for t in p.team_ids
                    if (slot := plan.slot_of(t)) is not None
                ],
            )
            for p in plan.panels
        ],
        conflicts_avoided=[list(pair) for pair in plan.conflicts_avoided],
    )


@router.get("/progress", summary="Scores submitted per judge, and the ones still missing")
def progress(judging: JudgingDep) -> ProgressOut:
    done = judging.scoring.progress()
    return ProgressOut(**done, missing=[MissingScore(**m) for m in judging.scoring.missing()])


@router.post("/simulate", summary="Fake mode: simulated judges submit every missing score")
def simulate(judging: JudgingDep) -> SimulateOut:
    if judging.simulation is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Simulation is only available in MODE=fake")
    return SimulateOut(submitted=judging.simulation.run())


@router.get("/leaderboard", summary="Live standings (normalised per judge, tie-broken)")
def leaderboard(judging: JudgingDep, track: str | None = None) -> LeaderboardOut:
    rows = judging.results.leaderboard(track)
    return LeaderboardOut(
        released=judging.results.released(),
        overall=[standing_out(s) for s in rows],
        action_items=tie_action_items(rows),
        tracks=judging.results.tracks(),
        judges=[JudgeProfile(**j) for j in judging.results.judges()],
    )


@router.post("/results/publish", summary="Propose publishing the leaderboard and awards")
def publish(judging: JudgingDep) -> ProposalRefOut:
    return proposal_out(judging.results.propose())


# --- Judges in the web portal ------------------------------------------------------


@judge_router.get("", summary="The signed-in judge's teams, slots and submitted scores")
def my_judging(judging: JudgingDep, judge: JudgeDep) -> MyJudgingOut:
    return MyJudgingOut(
        judge_id=judge.judge_id,
        name=judge.name,
        score_min=SCORE_MIN,
        score_max=SCORE_MAX,
        assignments=[Assignment(**a) for a in judging.scoring.assignments(judge.judge_id)],
    )


@judge_router.post("/scores/{team_id}", summary="Score one of my teams (once)")
def score_my_team(team_id: str, body: ScoreIn, judging: JudgingDep, judge: JudgeDep) -> ScoreOut:
    try:
        score = judging.scoring.submit_as(judge.judge_id, team_id, body.criteria, body.comment)
    except LinkError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except InvalidScoreError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return ScoreOut(team_id=score.team_id, total=score.total)


# --- One-time links (no sign-in) ---------------------------------------------------


@public_router.get("/{token}/form", summary="What a scoring link is for (does not use it up)")
def score_link_form(token: str, request: Request) -> ScoreFormOut:
    try:
        details = get_judging(request).scoring.details(token)
        return ScoreFormOut(**details, score_min=SCORE_MIN, score_max=SCORE_MAX)
    except LinkError as exc:
        raise HTTPException(status.HTTP_410_GONE, str(exc)) from None


@public_router.post("/{token}/submit", summary="Submit the score for a one-time link")
def score_link_submit(token: str, body: ScoreIn, request: Request) -> ScoreOut:
    try:
        score = get_judging(request).scoring.submit(token, body.criteria, body.comment)
    except LinkError as exc:
        raise HTTPException(status.HTTP_410_GONE, str(exc)) from None
    except InvalidScoreError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return ScoreOut(team_id=score.team_id, total=score.total)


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
