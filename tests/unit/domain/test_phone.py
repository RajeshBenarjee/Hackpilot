import pytest

from hackpilot.arrival.domain import InvalidPhoneError, to_e164


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9000000001", "+919000000001"),
        (" 90000 00001 ", "+919000000001"),
        ("090000-00001", "+919000000001"),
        ("919000000001", "+919000000001"),
        ("+919000000001", "+919000000001"),
        ("00919000000001", "+919000000001"),
        ("+1 (555) 010-0000", "+15550100000"),
    ],
)
def test_valid_numbers(raw: str, expected: str) -> None:
    assert to_e164(raw) == expected


@pytest.mark.parametrize("raw", ["", "12345", "abcdefghij", "+0123456789", "+91abc"])
def test_invalid_numbers(raw: str) -> None:
    with pytest.raises(InvalidPhoneError):
        to_e164(raw)


def test_other_default_country() -> None:
    assert to_e164("2025550100", default_country_code="1") == "+12025550100"
