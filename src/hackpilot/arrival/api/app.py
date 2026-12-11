from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from hackpilot.arrival.api.routes import router
from hackpilot.arrival.api.talk_routes import router as talk_router
from hackpilot.arrival.container import Container


def create_app(container: Container) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        container.start_background()
        try:
            yield
        finally:
            container.close()

    app = FastAPI(title="Travel confirmation agent", lifespan=lifespan)
    app.state.container = container
    app.include_router(router)
    app.include_router(talk_router)
    return app
