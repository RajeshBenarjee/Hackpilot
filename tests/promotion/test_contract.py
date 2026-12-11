from hackpilot.core.utm import PROMOTION_SOURCES, registration_link
from hackpilot.promotion.domain import Channel


def test_channels_are_the_shared_utm_sources() -> None:
    assert tuple(c.value for c in Channel) == PROMOTION_SOURCES


def test_registration_link_keeps_existing_query() -> None:
    link = registration_link("https://x.in/f?lang=en", source="email", campaign="c", content="p")
    assert link.startswith("https://x.in/f?lang=en&utm_source=email&utm_medium=social")
