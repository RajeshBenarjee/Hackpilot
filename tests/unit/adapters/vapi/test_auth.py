import pytest
from pydantic import SecretStr

from hackpilot.arrival.adapters.vapi.auth import VapiSecretVerifier

verifier = VapiSecretVerifier(SecretStr("s3cret-value"), allow_unsigned=False)


@pytest.mark.parametrize(
    ("headers", "ok"),
    [
        ({"X-Vapi-Secret": "s3cret-value"}, True),
        ({"x-vapi-secret": "s3cret-value"}, True),
        ({"Authorization": "Bearer s3cret-value"}, True),
        ({"X-Vapi-Secret": "wrong"}, False),
        ({"Authorization": "s3cret-value"}, False),
        ({"Authorization": "Bearer "}, False),
        ({}, False),
    ],
)
def test_secret_check(headers: dict[str, str], ok: bool) -> None:
    assert verifier.is_authorized(headers) is ok


def test_unconfigured_secret_fails_closed_unless_allowed() -> None:
    assert VapiSecretVerifier(None, allow_unsigned=False).is_authorized({}) is False
    assert VapiSecretVerifier(None, allow_unsigned=True).is_authorized({}) is True
