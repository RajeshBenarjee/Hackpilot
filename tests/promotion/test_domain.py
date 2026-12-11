from dataclasses import replace
from datetime import date, timedelta

import pytest

from hackpilot.promotion.domain import (
    Adjustment,
    AdjustmentAction,
    Channel,
    EventDetails,
    InvalidEventError,
    Phase,
    extract_json_object,
    llm_content,
    parse_adjustments,
    parse_timeline,
    performance,
    rule_adjustments,
    template_content,
    template_timeline,
)
from hackpilot.promotion.domain.content import MAX_LENGTH, hashtags
from tests.promotion.helpers import EVENT, NOW, at

LINK = "https://forms.gle/x?utm_source=instagram"


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"end_date": date(2026, 12, 19)},
        {"registration_deadline": date(2026, 12, 21)},
    ],
)
def test_event_details_are_validated(changes: dict[str, object]) -> None:
    with pytest.raises(InvalidEventError):
        replace(EVENT, **changes)  # type: ignore[arg-type]


def test_template_timeline_for_a_long_window() -> None:
    slots = template_timeline(EVENT, NOW)
    assert [s.phase for s in slots] == [
        Phase.TEASER,
        Phase.LAUNCH,
        Phase.REMINDER,
        Phase.REMINDER,
        Phase.REMINDER,
        Phase.LAST_CALL,
    ]
    assert [s.publish_at for s in slots[2:5]] == [at(27), at(4, 12), at(11, 12)]
    assert slots[0].publish_at == at(17)  # deadline - 28 days, 18:00 IST
    assert slots[1].publish_at == at(20)
    assert slots[-1].publish_at == at(14, 12)  # the day before the deadline
    assert slots[1].channels == tuple(Channel)
    times = [s.publish_at for s in slots]
    assert times == sorted(times) and all(NOW < t <= at(15, 12) for t in times)
    assert Channel.LINKEDIN in slots[2].channels and Channel.EMAIL in slots[3].channels


def test_template_timeline_for_a_short_window() -> None:
    now = at(14, 12, hour=20)  # deadline tomorrow, past today's evening slot
    slots = template_timeline(EVENT, now)
    assert [s.phase for s in slots] == [Phase.LAUNCH]
    assert slots[0].publish_at == now + timedelta(hours=1)
    two_days = template_timeline(EVENT, at(12, 12, hour=9))
    assert [s.phase for s in two_days] == [Phase.LAUNCH, Phase.LAST_CALL]


def llm_timeline(**overrides: object) -> dict[str, object]:
    posts: list[dict[str, object]] = [
        {"phase": "teaser", "date": "2026-11-10", "channels": ["instagram"]},
        {"phase": "Launch", "date": "2026-11-15", "time": "19:30", "channels": ["email", "email"]},
        {"phase": "last_call", "date": "2026-12-15", "channels": ["telegram"], "theme": "Go"},
    ]
    return {"posts": posts} | overrides


def test_llm_timeline_is_accepted_when_valid() -> None:
    slots = parse_timeline(llm_timeline(), EVENT, NOW)
    assert slots is not None
    assert [s.phase for s in slots] == [Phase.TEASER, Phase.LAUNCH, Phase.LAST_CALL]
    assert slots[1].publish_at == at(15, hour=19).replace(minute=30)
    assert slots[1].channels == (Channel.EMAIL,)
    assert slots[2].theme == "Go" and slots[0].theme == "Teaser"
    assert slots[0].audience == EVENT.audience


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"posts": []},
        {"posts": "x"},
        {"posts": ["not a dict"]},
        {"posts": [{"phase": "hype", "date": "2026-11-10", "channels": ["instagram"]}]},
        {"posts": [{"phase": "launch", "date": "soon", "channels": ["instagram"]}]},
        {"posts": [{"phase": "launch", "date": "2026-11-10", "channels": "instagram"}]},
        {"posts": [{"phase": "launch", "date": "2026-11-10", "channels": []}]},
        {"posts": [{"phase": "launch", "date": "2026-11-10", "channels": ["tiktok"]}]},
        {"posts": [{"phase": "launch", "date": "2026-10-01", "channels": ["email"]}]},  # past
        {"posts": [{"phase": "launch", "date": "2026-12-16", "channels": ["email"]}]},  # late
        {"posts": [{"phase": "launch", "date": "2026-11-10", "channels": ["email"]}]},  # no last
        {
            "posts": [
                {"phase": "reminder", "date": "2026-11-09", "channels": ["email"]},
                {"phase": "launch", "date": "2026-11-10", "channels": ["email"]},
                {"phase": "last_call", "date": "2026-12-14", "channels": ["email"]},
            ]
        },
    ],
)
def test_unusable_llm_timelines_are_refused(bad: dict[str, object] | None) -> None:
    assert parse_timeline(bad, EVENT, NOW) is None


def test_extract_json_object_tolerates_prose_fences_and_reasoning() -> None:
    reply = '<think>{"posts": "draft"}</think>Sure! ```json\n{"a": {"b": [1, 2]}}\n``` done'
    assert extract_json_object(reply) == {"a": {"b": [1, 2]}}
    assert extract_json_object("[1, 2] {broken") is None
    assert extract_json_object("no json here") is None


def test_template_content_per_channel() -> None:
    slots = template_timeline(EVENT, NOW)
    teaser, launch = slots[0], slots[1]
    insta = template_content(EVENT, teaser, Channel.INSTAGRAM, LINK)
    assert insta.title == "HackPilot Hyderabad 2026: Teaser (instagram)"
    assert insta.text.startswith("Something big is coming to Hyderabad")
    assert "Register by" not in insta.text  # teasers do not ask yet
    assert f"Register: {LINK}" in insta.text and "#HackpilotHyderabad2026" in insta.text
    email = template_content(EVENT, launch, Channel.EMAIL, LINK)
    assert email.subject == "Registrations are OPEN for HackPilot Hyderabad 2026!"
    assert email.text.startswith("Hi,") and "Tracks: AI/ML, Web3." in email.text
    assert "#" not in email.text and "20 Dec - 21 Dec 2026" in email.text
    plain = replace(EVENT, tracks=(), prizes="", tagline="", end_date=EVENT.start_date)
    wa = template_content(plain, launch, Channel.WHATSAPP, LINK)
    assert "Tracks" not in wa.text and "20 Dec 2026 at T-Hub" in wa.text
    assert hashtags(replace(EVENT, name="!!!", city="")) == "#Hackathon #hackathon #India"


def test_llm_content_is_checked() -> None:
    slot = template_timeline(EVENT, NOW)[1]
    ok = llm_content({"text": "Build cool stuff 🚀"}, EVENT, slot, Channel.INSTAGRAM, LINK)
    assert ok is not None and ok.text.startswith("Build cool stuff 🚀\n\nRegister: ")
    email = {"text": "Hello", "subject": "Join us"}
    got = llm_content(email, EVENT, slot, Channel.EMAIL, LINK)
    assert got is not None and got.subject == "Join us"
    for bad, channel in [
        (None, Channel.TELEGRAM),
        ({"text": ""}, Channel.TELEGRAM),
        ({"text": "see https://evil.example"}, Channel.TELEGRAM),
        ({"text": "go to www.x.in"}, Channel.TELEGRAM),
        ({"text": "x" * (MAX_LENGTH[Channel.WHATSAPP] + 1)}, Channel.WHATSAPP),
        ({"text": "Hello"}, Channel.EMAIL),  # email without subject
        ({"text": "Hello", "subject": "x" * 151}, Channel.EMAIL),
    ]:
        assert llm_content(bad, EVENT, slot, channel, LINK) is None


def test_performance_and_rule_adjustments() -> None:
    rows = performance(
        {"instagram": 30, "email": 0, "direct": 12, "referral": 3},
        {"instagram": 3, "email": 2, "linkedin": 0},
    )
    by = {r.channel: r for r in rows}
    assert by["instagram"].signups_per_post == 10.0
    assert by["linkedin"].signups_per_post is None and by["telegram"].posts == 0
    assert [r.channel for r in rows][-2:] == ["direct", "referral"]
    assert by["direct"].signups_per_post is None
    assert rule_adjustments(rows) == [
        Adjustment(
            AdjustmentAction.ADD_POST, Channel.INSTAGRAM, "best channel: 10.0 sign-ups per post"
        ),
        Adjustment(AdjustmentAction.PAUSE_CHANNEL, Channel.EMAIL, "2 posts and no sign-ups yet"),
    ]
    assert rule_adjustments(performance({"direct": 5}, {})) == []
    assert rule_adjustments(performance({}, {"email": 1})) == []  # nothing worth backing


def test_parse_adjustments() -> None:
    data = {
        "adjustments": [
            {"action": "ADD_POST", "channel": "linkedin", "reason": "growing"},
            {"action": "pause_channel", "channel": "whatsapp"},
        ]
        * 3
    }
    found = parse_adjustments(data)
    assert found is not None and len(found) == 3
    assert found[1].reason == "suggested by the LLM" and found[0].channel is Channel.LINKEDIN
    assert parse_adjustments(None) is None
    assert parse_adjustments({"adjustments": "x"}) is None
    assert parse_adjustments({"adjustments": [1]}) is None
    assert parse_adjustments({"adjustments": [{"action": "boost", "channel": "email"}]}) is None
    assert parse_adjustments({"adjustments": []}) == []


def test_event_name_is_required_even_with_spaces() -> None:
    with pytest.raises(InvalidEventError):
        EventDetails("", date(2026, 1, 2), date(2026, 1, 2), "v", "c", date(2026, 1, 1))
