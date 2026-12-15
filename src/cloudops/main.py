import time

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST

from cloudops.api.routes.alert_integrations import (
    router as alert_integrations_router,
)
from cloudops.api.routes.alerts import router as alerts_router
from cloudops.api.routes.analytics import router as analytics_router
from cloudops.api.routes.audit import router as audit_router
from cloudops.api.routes.auth import router as auth_router
from cloudops.api.routes.health import router as health_router
from cloudops.api.routes.health_checks import router as health_checks_router
from cloudops.api.routes.incidents import router as incidents_router
from cloudops.api.routes.services import router as services_router
from cloudops.api.routes.users import router as users_router
from cloudops.core.config import get_settings
from cloudops.core.logging import configure_logging
from cloudops.core.metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_IN_PROGRESS,
    HTTP_REQUESTS_TOTAL,
    generate_metrics,
)


def create_app() -> FastAPI:
    configure_logging(get_settings().log_level)

    app = FastAPI(
        title="CloudOps API",
        description="Cloud Operations and Incident Management Platform",
        version="0.1.0",
    )

    @app.middleware("http")
    async def record_http_metrics(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)

        method = request.method
        started_at = time.perf_counter()
        endpoint = "unmatched"

        HTTP_REQUESTS_IN_PROGRESS.inc()

        try:
            response = await call_next(request)

            endpoint = getattr(
                request.scope.get("route"),
                "path",
                "unmatched",
            )

            HTTP_REQUESTS_TOTAL.labels(
                method=method,
                endpoint=endpoint,
                status_code=str(response.status_code),
            ).inc()

            return response
        except Exception:
            endpoint = getattr(
                request.scope.get("route"),
                "path",
                "unmatched",
            )

            HTTP_REQUESTS_TOTAL.labels(
                method=method,
                endpoint=endpoint,
                status_code="500",
            ).inc()

            raise
        finally:
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=method,
                endpoint=endpoint,
            ).observe(time.perf_counter() - started_at)

            HTTP_REQUESTS_IN_PROGRESS.dec()

    @app.get("/metrics", include_in_schema=False)
    async def metrics_endpoint() -> Response:
        return Response(
            content=generate_metrics(),
            media_type=CONTENT_TYPE_LATEST,
        )

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(services_router, prefix="/api/v1")
    app.include_router(health_checks_router, prefix="/api/v1")
    app.include_router(incidents_router, prefix="/api/v1")
    app.include_router(alerts_router, prefix="/api/v1")
    app.include_router(audit_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(alert_integrations_router, prefix="/api/v1")
    app.include_router(users_router, prefix="/api/v1")

    return app


app = create_app()
