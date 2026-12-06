
from fastapi import FastAPI

from cloudops.api.routes.auth import router as auth_router
from cloudops.api.routes.health import router as health_router
from cloudops.api.routes.services import router as services_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="CloudOps API",
        description="Cloud Operations and Incident Management Platform",
        version="0.1.0",
    )

    app.include_router(
        health_router,
        prefix="/api/v1",
    )
    app.include_router(
        auth_router,
        prefix="/api/v1",
    )
    app.include_router(
        services_router,
        prefix="/api/v1",
    )

    return app


app = create_app()
