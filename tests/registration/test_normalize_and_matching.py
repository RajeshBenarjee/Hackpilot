from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from hackpilot.registration.domain import (
    CanonicalMatcher,
    CatalogEntry,
    CleaningRules,
    Gender,
    Role,
)
from hackpilot.registration.domain.exceptions import InvalidRulesError
from hackpilot.registration.domain.fields import canonical_fields, header_key
from hackpilot.registration.domain.matching import distinctive
from hackpilot.registration.domain.normalize import (
    normalize_email,
    normalize_gender,
    normalize_name,
    normalize_source,
    parse_datetime,
    parse_role,
    parse_skills,
    parse_yes_no,
)

IST = ZoneInfo("Asia/Kolkata")
EVENT = date(2026, 12, 20)


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("  asha   RAO ", "Asha Rao"),
        ("aNNa-maria o'brien", "Anna-Maria O'Brien"),
        ("", ""),
    ],
)
def test_normalize_name(raw: str, clean: str) -> None:
    assert normalize_name(raw) == clean


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" Asha.Rao@Example.COM ", ("asha.rao@example.com", True, False)),
        ("ravi@gmial.com", ("ravi@gmail.com", True, True)),
        ("ravi at gmail", ("raviatgmail", False, False)),
        ("x@y", ("x@y", False, False)),
    ],
)
def test_normalize_email(raw: str, expected: tuple[str, bool, bool]) -> None:
    assert normalize_email(raw) == expected


@pytest.mark.parametrize(
    ("raw", "gender"),
    [
        ("F", Gender.FEMALE),
        (" Male ", Gender.MALE),
        ("Non-binary", Gender.OTHER),
        ("Prefer not to say", Gender.UNDISCLOSED),
        ("", Gender.UNDISCLOSED),
        ("robot", None),
    ],
)
def test_normalize_gender(raw: str, gender: Gender | None) -> None:
    assert normalize_gender(raw) is gender


@pytest.mark.parametrize(
    ("raw", "value"),
    [
        ("Yes", True),
        ("yes, I agree to the data policy.", True),
        ("I agree", True),
        ("Required", True),
        ("no", False),
        ("", False),
        ("maybe", None),
    ],
)
def test_parse_yes_no(raw: str, value: bool | None) -> None:
    assert parse_yes_no(raw) is value


def test_roles_and_skills() -> None:
    assert parse_role("Team Leader") is Role.LEADER
    assert parse_role("Yes") is Role.LEADER
    assert parse_role("member") is Role.MEMBER
    assert parse_skills(" python, ML ;react/  | ") == ["python", "ML", "react"]


@pytest.mark.parametrize(
    ("raw", "source"),
    [
        ("Insta", "instagram"),
        ("https://hack.example/register?utm_source=linkedin&utm_medium=post", "linkedin"),
        ("utm_source=wa", "whatsapp"),
        ("", "direct"),
        ("A Friend!", "a_friend"),
        ("?utm_source=", "direct"),
        ("!!!", "direct"),
    ],
)
def test_normalize_source(raw: str, source: str) -> None:
    assert normalize_source(raw) == source


@pytest.mark.parametrize(
    "raw",
    [
        "2026-12-20 09:30",
        "2026-12-20T09:30:00",
        "20/12/2026 09:30",
        "20/12/2026 9:30 AM",
        "20-12-2026 9:30 a.m.",
        "20 Dec 2026 09:30",
        "Dec 20, 2026 9:30 AM",
        "December 20 2026 9:30am",
        "2026-12-20T04:00:00+00:00",
        "9:30 AM",
        "0930",
    ],
)
def test_parse_datetime_accepts_mixed_formats(raw: str) -> None:
    assert parse_datetime(raw, IST, EVENT) == datetime(2026, 12, 20, 9, 30, tzinfo=IST)


def test_parse_datetime_rejects_garbage_and_bare_times_without_a_date() -> None:
    assert parse_datetime("next tuesday", IST, EVENT) is None
    assert parse_datetime("9:30 AM", IST) is None
    assert parse_datetime("", IST, EVENT) is None


def test_header_aliases() -> None:
    assert header_key("  Email   Address:* ") == "email address"
    fields = canonical_fields(
        {"Full Name": " Asha ", "E-mail": "a@x.io", "Email": "second@x.io", "Unknown": "z"}
    )
    assert fields == {"name": "Asha", "email": "a@x.io"}
    assert canonical_fields({"Email Address": "", "email": "b@x.io"}) == {"email": "b@x.io"}


COLLEGES = (
    CatalogEntry("Osmania University", aliases=("OU",)),
    CatalogEntry("IIT Bombay", aliases=("Indian Institute of Technology Bombay",)),
)


def test_matcher_exact_alias_and_fuzzy() -> None:
    m = CanonicalMatcher(COLLEGES, threshold=85)
    exact = m.match("ou")
    assert exact is not None and exact.exact and exact.entry.name == "Osmania University"
    alias = m.match("Indian Institute of Technology, Bombay")
    assert alias is not None and alias.entry.name == "IIT Bombay"
    fuzzy = m.match("Osmaniya Univercity")
    assert fuzzy is not None and not fuzzy.exact and fuzzy.entry.name == "Osmania University"
    assert m.match("Stanford") is None
    assert m.match("  ") is None


def test_matcher_without_fuzzy_or_entries() -> None:
    assert CanonicalMatcher(COLLEGES, fuzzy=False).match("Osmaniya Univercity") is None
    assert CanonicalMatcher(()).match("anything") is None


@pytest.mark.parametrize(
    "kwargs",
    [{"team_size_min": 0}, {"team_size_min": 5, "team_size_max": 4}, {"fuzzy_threshold": 101}],
)
def test_rules_are_validated(kwargs: dict[str, int]) -> None:
    with pytest.raises(InvalidRulesError):
        CleaningRules(**kwargs)  # type: ignore[arg-type]


ABBREVIATIONS = {"univ": "university", "engg": "engineering", "inst": "institute", "jn": "junction"}
CATALOG_COLLEGES = (
    CatalogEntry("Osmania University", aliases=("OU",)),
    CatalogEntry("IIT Hyderabad", aliases=("Indian Institute of Technology Hyderabad",)),
    CatalogEntry("CBIT Hyderabad"),
    CatalogEntry("RV College of Engineering"),
    CatalogEntry("St Martins Engineering College"),
    CatalogEntry("College of Engineering Pune"),
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Osmania Univ", "Osmania University"),  # abbreviation table
        ("University, Osmania", "Osmania University"),  # word order (token_sort_ratio)
        ("Osmaniya Univercity", "Osmania University"),  # typos, incl. in a generic word
        ("C.B.I.T Hyderabad", "CBIT Hyderabad"),  # initialism
        ("RV Colege of Engg", "RV College of Engineering"),
        ("College of Engg, Pune", "College of Engineering Pune"),
        ("Indian Inst of Technology Hyderabad", "IIT Hyderabad"),
        # different places that merely share generic words stay unmatched (flagged)
        ("Stanford University", None),
        ("Hyderabad Institute of Technology", None),
        ("St Marys Engineering College", None),
        ("ABC College of Engineering", None),
        ("College of Engineering", None),
    ],
)
def test_matcher_rules(text: str, expected: str | None) -> None:
    m = CanonicalMatcher(CATALOG_COLLEGES, threshold=85, abbreviations=ABBREVIATIONS)
    found = m.match(text)
    assert (found.entry.name if found else None) == expected


def test_generic_words_are_not_what_makes_a_match() -> None:
    assert distinctive("st martins engineering colege") == "martins st"
    assert distinctive("college of engineering") == ""
