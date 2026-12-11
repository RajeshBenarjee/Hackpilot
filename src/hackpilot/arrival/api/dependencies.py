from typing import Annotated

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from hackpilot.arrival.container import Container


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
    """Shared-secret check (X-Vapi-Secret or Authorization: Bearer)."""
    if not container.verifier.is_authorized(request.headers):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing secret")


Authorized = Depends(require_secret)
