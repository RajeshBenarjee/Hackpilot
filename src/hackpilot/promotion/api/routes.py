"""Organizer API for promotion (thin: HTTP <-> use cases)."""

from dataclasses import asdict
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from hackpilot.core.api_auth import OrganizerOnly
from hackpilot.promotion.api.schemas import (
    AdjustmentOut,
    PerformanceRow,
    PlanOut,
    PostOut,
    StrategyOut,
)
from hackpilot.promotion.container import PromotionContainer
from hackpilot.promotion.domain import EventDetails, InvalidEventError, Post
from hackpilot.promotion.ports import PostNotFoundError
from hackpilot.promotion.services import PostStateError

router = APIRouter(prefix="/promotion", tags=["promotion"], dependencies=[OrganizerOnly])


def get_promotion(request: Request) -> PromotionContainer:
    container: PromotionContainer = request.app.state.promotion
    return container


PromotionDep = Annotated[PromotionContainer, Depends(get_promotion)]


class EventIn(BaseModel):
    name: str = Field(examples=["HackPilot Hyderabad 2026"])
    start_date: date = Field(examples=["2026-12-20"])
    end_date: date = Field(examples=["2026-12-21"])
    venue: str = Field(examples=["T-Hub"])
    city: str = Field(examples=["Hyderabad"])
    registration_deadline: date = Field(examples=["2026-12-15"])
    audience: str = "college students"
    tracks: list[str] = Field(default_factory=list, examples=[["AI/ML", "Web3"]])
    prizes: str = ""
    tagline: str = ""


def post_out(container: PromotionContainer, post: Post) -> PostOut:
    return PostOut(
        **{
            "post_id": post.post_id,
            "plan_id": post.plan_id,
            "phase": post.phase.value,
            "channel": post.channel.value,
            "publish_at": post.publish_at.isoformat(),
            "status": container.planning.display_status(post),
            "proposal_id": post.proposal_id,
            "title": post.title,
            "subject": post.subject,
            "text": post.text,
            "link": post.link,
            "receipt": post.receipt,
            "error": post.error,
            "poster": f"/promotion/posts/{post.post_id}/poster" if post.poster else "",
        }
    )


@router.post("/plan")
def create_plan(body: EventIn, promo: PromotionDep) -> PlanOut:
    """Event details -> dated timeline and posts; each post becomes a Proposal."""
    try:
        event = EventDetails(**(body.model_dump() | {"tracks": tuple(body.tracks)}))
    except InvalidEventError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    result = promo.planning.create_plan(event)
    return PlanOut(
        plan_id=result.plan_id,
        timeline_source=result.timeline_source,
        llm_posts=result.llm_posts,
        posts=[post_out(promo, p) for p in result.posts],
    )


@router.get("/posts")
def list_posts(promo: PromotionDep, plan_id: str | None = None) -> list[PostOut]:
    posts = promo.publishing_posts(plan_id)
    return [post_out(promo, p) for p in posts]


@router.post("/posts/{post_id}/publish-now")
def publish_now(post_id: str, promo: PromotionDep) -> PostOut:
    """Publish an approved (SCHEDULED) post right away instead of at its time."""
    try:
        post = promo.publishing.publish_now(post_id)
    except PostNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PostStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return post_out(promo, post)


@router.get("/posts/{post_id}/poster")
def poster(post_id: str, promo: PromotionDep) -> FileResponse:
    try:
        post = promo.planning_post(post_id)
    except PostNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    path = promo.planning.poster_path(post)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This post has no poster")
    return FileResponse(path, media_type="image/png")


@router.get("/performance")
def channel_performance(promo: PromotionDep) -> list[PerformanceRow]:
    """Sign-ups per source (from Participants) vs published posts per channel."""
    return [PerformanceRow(**asdict(r)) for r in promo.strategy.performance()]


@router.post("/strategy-review")
def strategy_review(promo: PromotionDep) -> StrategyOut:
    """Ask for strategy adjustments now; each becomes a Proposal."""
    result = promo.strategy.review()
    return StrategyOut(
        source=result.source,
        performance=[PerformanceRow(**asdict(r)) for r in result.performance],
        adjustments=[
            AdjustmentOut(action=a.action.value, channel=a.channel.value, reason=a.reason)
            for a in result.adjustments
        ],
        proposal_ids=list(result.proposal_ids),
    )
