"""Public talk-link endpoints. The random token in the path is the only credential."""

from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import HTMLResponse

from hackpilot.arrival.api.dependencies import ContainerDep
from hackpilot.arrival.api.talk_page import message_page, talk_page
from hackpilot.arrival.ports import LeaderNotFoundError, LinkTokenError, PortError
from hackpilot.arrival.services import TalkUnavailableError

router = APIRouter(prefix="/talk")

_NO_STORE = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
_TOKEN_STATUS = {"unknown": 404, "expired": 410, "used": 410}


@router.get("/{token}", response_class=HTMLResponse)
def open_link(token: str, container: ContainerDep) -> HTMLResponse:
    """Render the page. Never consumes the token (link previews may fetch it)."""
    try:
        container.talk_sessions.check(token)
    except LinkTokenError as exc:
        return HTMLResponse(
            message_page("Link not available", str(exc)),
            status_code=_TOKEN_STATUS[exc.reason],
            headers=_NO_STORE,
        )
    except TalkUnavailableError as exc:
        return HTMLResponse(message_page("Thank you", str(exc)), status_code=200, headers=_NO_STORE)
    except (LeaderNotFoundError, PortError):
        return HTMLResponse(
            message_page("Please try again", "Service temporarily unavailable."),
            status_code=503,
            headers=_NO_STORE,
        )
    return HTMLResponse(talk_page(), headers=_NO_STORE)


@router.post("/{token}/session")
def claim_session(token: str, container: ContainerDep, response: Response) -> dict[str, object]:
    """Called on tap: returns the Vapi web-call config. Repeatable until the call starts."""
    if not container.web_call.configured:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Voice calls are not set up")
    try:
        session = container.talk_sessions.claim(token)
    except LinkTokenError as exc:
        raise HTTPException(_TOKEN_STATUS[exc.reason], str(exc)) from exc
    except TalkUnavailableError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except PortError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Try again shortly") from exc
    response.headers.update(_NO_STORE)
    return container.web_call.build(session.leader, session.attempt_id)


@router.post("/{token}/started", status_code=status.HTTP_204_NO_CONTENT)
def call_started(token: str, container: ContainerDep) -> None:
    """The browser's call-start event: spends the token, extends the response window."""
    try:
        container.talk_sessions.started(token)
    except LinkTokenError as exc:
        raise HTTPException(_TOKEN_STATUS[exc.reason], str(exc)) from exc
