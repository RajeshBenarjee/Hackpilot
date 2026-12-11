"""Pure promotion domain: entities, timeline, content, strategy."""

from hackpilot.promotion.domain.content import llm_content, template_content
from hackpilot.promotion.domain.entities import (
    TIMEZONE,
    Channel,
    EventDetails,
    Phase,
    Post,
    PostContent,
    PostStatus,
    Slot,
)
from hackpilot.promotion.domain.exceptions import InvalidEventError, PromotionDomainError
from hackpilot.promotion.domain.llm_json import extract_json_object
from hackpilot.promotion.domain.strategy import (
    Adjustment,
    AdjustmentAction,
    ChannelPerformance,
    parse_adjustments,
    performance,
    rule_adjustments,
)
from hackpilot.promotion.domain.timeline import parse_timeline, template_timeline

__all__ = [
    "TIMEZONE",
    "Adjustment",
    "AdjustmentAction",
    "Channel",
    "ChannelPerformance",
    "EventDetails",
    "InvalidEventError",
    "Phase",
    "Post",
    "PostContent",
    "PostStatus",
    "PromotionDomainError",
    "Slot",
    "extract_json_object",
    "llm_content",
    "parse_adjustments",
    "parse_timeline",
    "performance",
    "rule_adjustments",
    "template_content",
    "template_timeline",
]
