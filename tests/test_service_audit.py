
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from cloudops.schemas.service import ServiceCreate
from cloudops.services.service import register_service


@pytest.fixture
def service_data() -> ServiceCreate:
    return ServiceCreate(
        name="Payment API",
        slug="payment-api",
        description="Payment processing service",
        base_url="https://payments.example.com",
    )


def test_register_service_creates_audit_log(
    service_data: ServiceCreate,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    owner_id = uuid4()
    service = SimpleNamespace(
        id=uuid4(),
        name="Payment API",
        slug="payment-api",
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        service_module,
        "get_service_by_slug",
        lambda db, slug: None,
    )
    monkeypatch.setattr(
        service_module,
        "create_service",
        lambda **kwargs: service,
    )

    def fake_create_audit_log(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        fake_create_audit_log,
    )

    result = register_service(
        db=MagicMock(),
        service_data=service_data,
        owner_id=owner_id,
    )

    assert result is service
    assert captured["actor_id"] == owner_id
    assert captured["action"] == "SERVICE_CREATED"
    assert captured["resource_type"] == "SERVICE"
    assert captured["resource_id"] == service.id
    assert captured["metadata"] == {
        "name": "Payment API",
        "slug": "payment-api",
    }


def test_audit_integrity_error_propagates(
    service_data: ServiceCreate,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    owner_id = uuid4()
    service = SimpleNamespace(
        id=uuid4(),
        name="Payment API",
        slug="payment-api",
    )

    monkeypatch.setattr(
        service_module,
        "get_service_by_slug",
        lambda db, slug: None,
    )

    service_creation = {"called": False}

    def fake_create_service(**kwargs: object) -> SimpleNamespace:
        service_creation["called"] = True
        return service

    monkeypatch.setattr(
        service_module,
        "create_service",
        fake_create_service,
    )

    def raise_audit_error(**kwargs: object) -> None:
        raise IntegrityError("INSERT", {}, Exception("constraint violation"))

    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        raise_audit_error,
    )

    with pytest.raises(IntegrityError):
        register_service(
            db=MagicMock(),
            service_data=service_data,
            owner_id=owner_id,
        )

    assert service_creation["called"] is True
