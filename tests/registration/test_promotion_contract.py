"""Shared-data contracts between promotion (writer of links) and registration (reader)."""

from urllib.parse import parse_qs, urlsplit

import pytest

from hackpilot.core.sheets.participants_tab import PARTICIPANTS_SHARED_COLUMNS
from hackpilot.core.utm import PROMOTION_SOURCES, registration_link
from hackpilot.registration.adapters.records import PARTICIPANT_COLUMNS
from hackpilot.registration.domain.normalize import normalize_source

FORM = "https://docs.google.com/forms/d/e/abc/viewform"


def test_participants_tab_has_the_columns_promotion_reads() -> None:
    assert set(PARTICIPANTS_SHARED_COLUMNS) <= set(PARTICIPANT_COLUMNS)


@pytest.mark.parametrize("source", PROMOTION_SOURCES)
def test_every_promotion_link_comes_back_as_its_channel(source: str) -> None:
    # Google Form: the UTM query is pre-filled into a question; that answer is `source`.
    link = registration_link(
        FORM, source=source, campaign="hp-2026", content="PL-1-01", prefill_field="entry.42"
    )
    answer = parse_qs(urlsplit(link).query)["entry.42"][0]
    assert normalize_source(answer) == source
    # Landing pages that keep query strings: the whole URL works too.
    direct = registration_link(FORM, source=source, campaign="hp-2026", content="PL-1-01")
    assert normalize_source(direct) == source
