from typing import Annotated

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from hackpilot.arrival.container import Container
from hackpilot.core.auth import Principal, Role
from hackpilot.core.auth.web import session_principal


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


vapi_secret_header = APIKeyHeader(
    name="X-Vapi-Secret",
    scheme_name="VapiSecret",
    description="VAPI_WEBHOOK_SECRET (not needed in MODE=fake when unset)",
    auto_error=False,
)


def require_secret(
    request: Request,
    container: ContainerDep,
    _secret: str | None = Security(vapi_secret_header),
) -> None:
    """Shared-secret check (X-Vapi-Secret or Authorization: Bearer); a signed-in admin
    (web portal) passes too."""
    principal = session_principal(request)
    if principal is not None:
        if principal.role is not Role.ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Organizers (admin) only")
        return
    if not container.verifier.is_authorized(request.headers):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing secret")


def secret_only(
    request: Request,
    container: ContainerDep,
    _secret: str | None = Security(vapi_secret_header),
) -> None:
    """The Vapi webhook: the shared secret only, never a browser session."""
    if not container.verifier.is_authorized(request.headers):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing secret")


def viewer(
    request: Request,
    container: ContainerDep,
    _secret: str | None = Security(vapi_secret_header),
) -> Principal | None:
    """Read access: the secret (scripts, dashboard) or an admin/coordinator session.
    Returns the coordinator so callers can limit rows to their station."""
    principal = session_principal(request)
    if principal is not None:
        if principal.role not in (Role.ADMIN, Role.COORDINATOR):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed for your role")
        return principal if principal.role is Role.COORDINATOR else None
    if not container.verifier.is_authorized(request.headers):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing secret")
    return None


Authorized = Depends(require_secret)
WebhookAuthorized = Depends(secret_only)
ViewerDep = Annotated[Principal | None, Depends(viewer)]
