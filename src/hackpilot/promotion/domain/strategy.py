"""Sign-ups per source vs posts per channel, and strategy adjustments. Pure."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from hackpilot.promotion.domain.entities import Channel

MAX_ADJUSTMENTS = 3


class AdjustmentAction(StrEnum):
    ADD_POST = "add_post"  # one extra reminder on this channel
    PAUSE_CHANNEL = "pause_channel"  # cancel this channel's posts not yet published


@dataclass(frozen=True, slots=True)
class ChannelPerformance:
    channel: str
    posts: int  # published so far
    signups: int
    signups_per_post: float | None  # None when nothing was published there


@dataclass(frozen=True, slots=True)
class Adjustment:
    action: AdjustmentAction
    channel: Channel
    reason: str


def performance(
    signups_by_source: Mapping[str, int], posts_by_channel: Mapping[str, int]
) -> list[ChannelPerformance]:
    """One row per promotion channel, then one per other source (direct, referral...)."""
    rows = []
    for channel in Channel:
        posts = posts_by_channel.get(channel.value, 0)
        signups = signups_by_source.get(channel.value, 0)
        rows.append(
            ChannelPerformance(
                channel.value, posts, signups, round(signups / posts, 2) if posts else None
            )
        )
    known = {c.value for c in Channel}
    for source in sorted(set(signups_by_source) - known):
        rows.append(ChannelPerformance(source, 0, signups_by_source[source], None))
    return rows


def rule_adjustments(rows: list[ChannelPerformance]) -> list[Adjustment]:
    """Fallback when the LLM gives nothing usable: back the best channel, pause dead ones."""
    channels = {c.value for c in Channel}
    measured = [r for r in rows if r.signups_per_post is not None and r.channel in channels]
    found: list[Adjustment] = []
    if measured:
        best = max(measured, key=lambda r: (r.signups_per_post or 0, r.signups))
        if best.signups > 0:
            found.append(
                Adjustment(
                    AdjustmentAction.ADD_POST,
                    Channel(best.channel),
                    f"best channel: {best.signups_per_post} sign-ups per post",
                )
            )
    for row in measured:
        if row.posts >= 2 and row.signups == 0:
            found.append(
                Adjustment(
                    AdjustmentAction.PAUSE_CHANNEL,
                    Channel(row.channel),
                    f"{row.posts} posts and no sign-ups yet",
                )
            )
    return found[:MAX_ADJUSTMENTS]


def parse_adjustments(data: Mapping[str, Any] | None) -> list[Adjustment] | None:
    """``{"adjustments": [{action, channel, reason}]}`` from the LLM, or ``None`` if unusable."""
    if data is None or not isinstance(data.get("adjustments"), list):
        return None
    found: list[Adjustment] = []
    for item in data["adjustments"]:
        if not isinstance(item, Mapping):
            return None
        try:
            action = AdjustmentAction(str(item.get("action", "")).strip().lower())
            channel = Channel(str(item.get("channel", "")).strip().lower())
        except ValueError:
            return None
        reason = str(item.get("reason") or "").strip()[:300] or "suggested by the LLM"
        found.append(Adjustment(action, channel, reason))
    return found[:MAX_ADJUSTMENTS]
