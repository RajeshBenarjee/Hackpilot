from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from hackpilot.arrival.container import Container


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


def require_secret(request: Request, container: ContainerDep) -> None:
    """Shared-secret check (X-Vapi-Secret or Authorization: Bearer)."""
    if not container.verifier.is_authorized(request.headers):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing secret")


Authorized = Depends(require_secret)
