from hackpilot.app import AppSettings, build_hackpilot, create_app
from hackpilot.core.config import Mode


def test_openapi_declares_both_api_key_schemes() -> None:
    """/docs gets an Authorize button for the organizer key and the Vapi secret."""
    hp = build_hackpilot(AppSettings(_env_file=None, mode=Mode.FAKE))
    schema = create_app(hp).openapi()
    schemes = schema["components"]["securitySchemes"]
    assert schemes["OrganizerKey"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-Organizer-Key",
        "description": "ORGANIZER_API_KEY (not needed in MODE=fake when unset)",
    }
    assert schemes["VapiSecret"]["name"] == "X-Vapi-Secret"
    assert schema["paths"]["/analytics/summary"]["get"]["security"] == [{"OrganizerKey": []}]
    assert schema["paths"]["/start-calls"]["post"]["security"] == [{"VapiSecret": []}]
