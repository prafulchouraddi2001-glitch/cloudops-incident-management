from fastapi.testclient import TestClient

from cloudops.core.metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_IN_PROGRESS,
    HTTP_REQUESTS_TOTAL,
)
from cloudops.main import app

client = TestClient(app)


def test_metrics_endpoint_returns_prometheus_format():
    response = client.get("/metrics")

    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "cloudops_http_requests_total" in response.text
    assert "cloudops_http_request_duration_seconds" in response.text
    assert "cloudops_http_requests_in_progress" in response.text


def test_http_request_increments_request_counter():
    endpoint = "/health"

    before = HTTP_REQUESTS_TOTAL.labels(
        method="GET",
        endpoint=endpoint,
        status_code="200",
    )._value.get()

    response = client.get("/api/v1/health")

    after = HTTP_REQUESTS_TOTAL.labels(
        method="GET",
        endpoint=endpoint,
        status_code="200",
    )._value.get()

    assert response.status_code == 200
    assert after == before + 1


def test_http_request_records_duration():
    endpoint = "/health"

    before = HTTP_REQUEST_DURATION_SECONDS.labels(
        method="GET",
        endpoint=endpoint,
    )._sum.get()

    response = client.get("/api/v1/health")

    after = HTTP_REQUEST_DURATION_SECONDS.labels(
        method="GET",
        endpoint=endpoint,
    )._sum.get()

    assert response.status_code == 200
    assert after > before


def test_in_progress_gauge_returns_to_zero():
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert HTTP_REQUESTS_IN_PROGRESS._value.get() == 0


def test_metrics_scrape_does_not_count_itself():
    before = HTTP_REQUESTS_TOTAL.labels(
        method="GET",
        endpoint="/metrics",
        status_code="200",
    )._value.get()

    response = client.get("/metrics")

    after = HTTP_REQUESTS_TOTAL.labels(
        method="GET",
        endpoint="/metrics",
        status_code="200",
    )._value.get()

    assert response.status_code == 200
    assert after == before


def test_dynamic_routes_use_route_templates_for_metric_labels():
    first_response = client.get("/api/v1/services/11111111-1111-1111-1111-111111111111")
    second_response = client.get("/api/v1/services/22222222-2222-2222-2222-222222222222")

    assert first_response.status_code in {401, 403, 404}
    assert second_response.status_code in {401, 403, 404}

    metrics_response = client.get("/metrics")

    assert 'endpoint="/services/{service_id}"' in metrics_response.text
    assert "11111111-1111-1111-1111-111111111111" not in metrics_response.text
    assert "22222222-2222-2222-2222-222222222222" not in metrics_response.text


def test_unmatched_request_records_duration_and_releases_gauge():
    response = client.get("/route-that-does-not-exist")

    assert response.status_code == 404
    assert HTTP_REQUESTS_IN_PROGRESS._value.get() == 0

    metrics_response = client.get("/metrics")

    assert (
        'cloudops_http_request_duration_seconds_count{endpoint="unmatched",method="GET"}'
    ) in metrics_response.text


def test_unhandled_exception_increments_request_counter():
    endpoint = "/metrics-test-error"

    async def raise_server_error():
        raise RuntimeError("Simulated server failure")

    app.add_api_route(
        endpoint,
        raise_server_error,
        methods=["GET"],
    )

    before = HTTP_REQUESTS_TOTAL.labels(
        method="GET",
        endpoint=endpoint,
        status_code="500",
    )._value.get()

    try:
        error_client = TestClient(app, raise_server_exceptions=False)
        response = error_client.get(endpoint)

        after = HTTP_REQUESTS_TOTAL.labels(
            method="GET",
            endpoint=endpoint,
            status_code="500",
        )._value.get()

        assert response.status_code == 500
        assert after == before + 1
        assert HTTP_REQUESTS_IN_PROGRESS._value.get() == 0
    finally:
        app.router.routes[:] = [
            route for route in app.router.routes if getattr(route, "path", None) != endpoint
        ]
