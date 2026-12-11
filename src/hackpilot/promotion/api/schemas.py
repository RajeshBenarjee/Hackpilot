"""Response models: they give the OpenAPI schema (and the web client) real types."""

from pydantic import BaseModel


class PostOut(BaseModel):
    post_id: str
    plan_id: str
    phase: str
    channel: str
    publish_at: str
    status: str
    proposal_id: str
    title: str
    subject: str
    text: str
    link: str
    receipt: str
    error: str
    poster: str  # API path of the poster image, or ""


class PlanOut(BaseModel):
    plan_id: str
    timeline_source: str
    llm_posts: int
    posts: list[PostOut]


class PerformanceRow(BaseModel):
    channel: str
    posts: int
    signups: int
    signups_per_post: float | None


class AdjustmentOut(BaseModel):
    action: str
    channel: str
    reason: str


class StrategyOut(BaseModel):
    source: str
    performance: list[PerformanceRow]
    adjustments: list[AdjustmentOut]
    proposal_ids: list[str]
