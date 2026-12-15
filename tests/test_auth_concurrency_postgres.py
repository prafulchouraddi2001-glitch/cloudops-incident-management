import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from cloudops.core.security import hash_password, hash_refresh_token
from cloudops.models.alert import Alert
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.notification_delivery import NotificationDelivery
from cloudops.models.refresh_token_session import RefreshTokenSession
from cloudops.models.role import Role
from cloudops.models.service import Service
from cloudops.models.user import User
from cloudops.models.user_role import UserRole
from cloudops.repositories.notification import claim_notification_execution
from cloudops.schemas.users import UserStatusUpdate
from cloudops.services.alert_processor import process_alert
from cloudops.services.auth import (
    InvalidCredentialsError,
    RefreshTokenReuseError,
    login_user,
    refresh_user_tokens,
)
from cloudops.services.user import update_admin_user_status

TEST_DATABASE_NAME = "cloudops_concurrency_test"
EXPECTED_ALEMBIC_HEAD = "0a6eab970b35"


@pytest.fixture(scope="module")
def postgres_engine():
    database_url = os.getenv("CLOUDOPS_CONCURRENCY_TEST_DATABASE_URL")

    if not database_url:
        pytest.skip(
            "Set CLOUDOPS_CONCURRENCY_TEST_DATABASE_URL "
            "to run PostgreSQL concurrency tests."
        )

    url = make_url(database_url)

    if (
        url.drivername != "postgresql+psycopg"
        or url.database != TEST_DATABASE_NAME
        or url.host not in {"localhost", "127.0.0.1"}
        or url.port != 55432
    ):
        pytest.fail(
            "Refusing to run concurrency tests against an unexpected "
            "database. Expected the isolated PostgreSQL database "
            f"{TEST_DATABASE_NAME} on localhost:55432."
        )

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=0,
    )

    with engine.connect() as connection:
        database_name = connection.scalar(
            text("SELECT current_database()")
        )
        version = connection.scalar(
            text("SHOW server_version_num")
        )
        revision = connection.scalar(
            text("SELECT version_num FROM alembic_version")
        )

        assert database_name == TEST_DATABASE_NAME
        assert int(version) // 10000 == 17
        assert revision == EXPECTED_ALEMBIC_HEAD

    yield engine

    engine.dispose()


@pytest.fixture
def session_factory(postgres_engine: Engine):
    return sessionmaker(
        bind=postgres_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def create_test_accounts(
    factory: sessionmaker[Session],
    *,
    include_refresh_session: bool = False,
) -> dict:
    suffix = uuid4().hex

    with factory() as db:
        admin_role = db.scalar(
            select(Role).where(Role.name == "ADMIN")
        )
        viewer_role = db.scalar(
            select(Role).where(Role.name == "VIEWER")
        )

        if admin_role is None:
            admin_role = Role(name="ADMIN")
            db.add(admin_role)

        if viewer_role is None:
            viewer_role = Role(name="VIEWER")
            db.add(viewer_role)

        db.flush()

        admin = User(
            email=f"concurrency-admin-{suffix}@example.com",
            full_name="Concurrency Admin",
            password_hash=hash_password("Admin-Test-Password-123!"),
        )

        target = User(
            email=f"concurrency-user-{suffix}@example.com",
            full_name="Concurrency Test User",
            password_hash=hash_password("User-Test-Password-123!"),
        )

        db.add_all([admin, target])
        db.flush()

        db.add_all([
            UserRole(user_id=admin.id, role_id=admin_role.id),
            UserRole(user_id=target.id, role_id=viewer_role.id),
        ])

        raw_refresh_token = f"initial-refresh-{suffix}"
        token_family_id = uuid4()

        if include_refresh_session:
            from datetime import UTC, datetime, timedelta

            db.add(
                RefreshTokenSession(
                    user_id=target.id,
                    token_hash=hash_refresh_token(raw_refresh_token),
                    token_family_id=token_family_id,
                    expires_at=datetime.now(UTC) + timedelta(days=7),
                )
            )

        result = {
            "admin_id": admin.id,
            "user_id": target.id,
            "email": target.email,
            "password": "User-Test-Password-123!",
            "refresh_token": raw_refresh_token,
            "token_family_id": token_family_id,
        }

        db.commit()

        return result


def get_user_and_sessions(factory, user_id):
    with factory() as db:
        user = db.get(User, user_id)

        sessions = list(
            db.scalars(
                select(RefreshTokenSession).where(
                    RefreshTokenSession.user_id == user_id
                )
            ).all()
        )

        return user.is_active, sessions


def run_refresh(factory, raw_token, barrier):
    with factory() as db:
        barrier.wait(timeout=15)

        try:
            result = refresh_user_tokens(db, raw_token)
            db.commit()
            return "success", result["refresh_token"]

        except RefreshTokenReuseError:
            # Reuse detection revokes the entire token family.
            db.commit()
            return "reuse", None

        except Exception:
            db.rollback()
            raise


def run_deactivation(factory, accounts, barrier):
    with factory() as db:
        barrier.wait(timeout=15)

        try:
            update_admin_user_status(
                db=db,
                user_id=accounts["user_id"],
                actor_id=accounts["admin_id"],
                status_data=UserStatusUpdate(is_active=False),
            )
            db.commit()
            return "deactivated"

        except Exception:
            db.rollback()
            raise


def test_concurrent_refresh_only_allows_one_rotation(session_factory):
    accounts = create_test_accounts(
        session_factory,
        include_refresh_session=True,
    )

    barrier = Barrier(2)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                run_refresh,
                session_factory,
                accounts["refresh_token"],
                barrier,
            )
            for _ in range(2)
        ]

        results = [future.result(timeout=30) for future in futures]

    statuses = sorted(result[0] for result in results)

    assert statuses == ["reuse", "success"]

    with session_factory() as db:
        sessions = list(
            db.scalars(
                select(RefreshTokenSession).where(
                    RefreshTokenSession.token_family_id
                    == accounts["token_family_id"]
                )
            ).all()
        )

        assert len(sessions) == 2

        # Reuse detection revokes the entire family, including
        # the newly rotated session.
        assert all(session.revoked_at is not None for session in sessions)


def test_refresh_racing_deactivation_leaves_no_active_sessions(
    session_factory,
):
    accounts = create_test_accounts(
        session_factory,
        include_refresh_session=True,
    )

    barrier = Barrier(2)

    with ThreadPoolExecutor(max_workers=2) as executor:
        refresh_future = executor.submit(
            run_refresh,
            session_factory,
            accounts["refresh_token"],
            barrier,
        )

        deactivation_future = executor.submit(
            run_deactivation,
            session_factory,
            accounts,
            barrier,
        )

        refresh_result = refresh_future.result(timeout=30)
        deactivation_result = deactivation_future.result(timeout=30)

    assert refresh_result[0] in {"success", "reuse"}
    assert deactivation_result == "deactivated"

    is_active, sessions = get_user_and_sessions(
        session_factory,
        accounts["user_id"],
    )

    assert is_active is False
    assert len(sessions) >= 1
    assert all(session.revoked_at is not None for session in sessions)


def test_login_racing_deactivation_leaves_no_active_sessions(
    session_factory,
):
    accounts = create_test_accounts(session_factory)

    barrier = Barrier(2)

    def run_login():
        with session_factory() as db:
            barrier.wait(timeout=15)

            try:
                result = login_user(
                    db=db,
                    email=accounts["email"],
                    password=accounts["password"],
                )
                db.commit()
                return "success", result

            except InvalidCredentialsError:
                db.rollback()
                return "rejected", None

            except Exception:
                db.rollback()
                raise

    with ThreadPoolExecutor(max_workers=2) as executor:
        login_future = executor.submit(run_login)

        deactivation_future = executor.submit(
            run_deactivation,
            session_factory,
            accounts,
            barrier,
        )

        login_result = login_future.result(timeout=30)
        deactivation_result = deactivation_future.result(timeout=30)

    assert login_result[0] in {"success", "rejected"}
    assert deactivation_result == "deactivated"

    is_active, sessions = get_user_and_sessions(
        session_factory,
        accounts["user_id"],
    )

    assert is_active is False

    expected_session_count = 1 if login_result[0] == "success" else 0
    assert len(sessions) == expected_session_count
    assert all(session.revoked_at is not None for session in sessions)

def test_concurrent_notification_execution_allows_only_one_claim(
    session_factory,
):
    suffix = uuid4().hex
    dispatch_token = uuid4()

    with session_factory() as db:
        owner = User(
            email=f"notification-concurrency-{suffix}@example.com",
            full_name="Notification Concurrency Owner",
            password_hash="test-password-hash",
        )
        db.add(owner)
        db.flush()

        service = Service(
            name=f"Notification Concurrency {suffix}",
            slug=f"notification-concurrency-{suffix}",
            base_url="https://example.com",
            owner_id=owner.id,
        )
        db.add(service)
        db.flush()

        incident = Incident(
            service_id=service.id,
            title="Concurrency test incident",
            severity="HIGH",
            status="OPEN",
        )
        db.add(incident)
        db.flush()

        event = IncidentEvent(
            incident_id=incident.id,
            event_type="INCIDENT_CREATED",
        )
        db.add(event)
        db.flush()

        notification = NotificationDelivery(
            incident_id=incident.id,
            incident_event_id=event.id,
            channel="EMAIL",
            recipient=f"operator-{suffix}@example.com",
            delivery_status="PROCESSING",
            attempt_count=1,
            lock_token=dispatch_token,
            locked_until=datetime.now(UTC) + timedelta(minutes=5),
        )
        db.add(notification)
        db.commit()

        notification_id = notification.id

    barrier = Barrier(2)

    def claim_execution():
        with session_factory() as db:
            barrier.wait(timeout=15)

            try:
                execution_token = claim_notification_execution(
                    db=db,
                    notification_id=notification_id,
                    lock_token=dispatch_token,
                )
                db.commit()
                return execution_token
            except Exception:
                db.rollback()
                raise

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(claim_execution)
            for _ in range(2)
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    successful_claims = [
        token for token in results if token is not None
    ]
    rejected_claims = [
        token for token in results if token is None
    ]

    assert len(successful_claims) == 1
    assert len(rejected_claims) == 1
    assert successful_claims[0] != dispatch_token

    with session_factory() as db:
        persisted = db.get(NotificationDelivery, notification_id)

        assert persisted.lock_token == successful_claims[0]
        assert persisted.delivery_status == "PROCESSING"

def test_concurrent_alerts_create_only_one_active_incident(
    session_factory,
):
    suffix = uuid4().hex
    correlation_key = f"concurrent-payment-{suffix}"

    with session_factory() as db:
        owner = User(
            email=f"alert-concurrency-{suffix}@example.com",
            full_name="Alert Concurrency Owner",
            password_hash="test-password-hash",
        )
        db.add(owner)
        db.flush()

        service = Service(
            name=f"Alert Concurrency {suffix}",
            slug=f"alert-concurrency-{suffix}",
            base_url="https://example.com",
            owner_id=owner.id,
        )
        db.add(service)
        db.flush()

        alerts = [
            Alert(
                service_id=service.id,
                source_type="INTERNAL",
                severity="HIGH",
                title=f"Concurrent alert {index}",
                payload={"correlation_key": correlation_key},
            )
            for index in range(2)
        ]

        db.add_all(alerts)
        db.commit()

        service_id = service.id
        alert_ids = [alert.id for alert in alerts]

    barrier = Barrier(2)

    def process_one_alert(alert_id):
        with session_factory() as db:
            barrier.wait(timeout=15)

            try:
                alert = process_alert(
                    db=db,
                    alert_id=alert_id,
                )
                db.commit()
                return alert.incident_id

            except Exception:
                db.rollback()
                raise

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(process_one_alert, alert_id)
            for alert_id in alert_ids
        ]

        incident_ids = [
            future.result(timeout=30)
            for future in futures
        ]

    assert incident_ids[0] == incident_ids[1]

    with session_factory() as db:
        active_incidents = list(
            db.scalars(
                select(Incident).where(
                    Incident.service_id == service_id,
                    Incident.correlation_key == correlation_key,
                    Incident.status.in_(
                        ["OPEN", "ACKNOWLEDGED", "INVESTIGATING"]
                    ),
                )
            ).all()
        )

        assert len(active_incidents) == 1

        processed_alerts = list(
            db.scalars(
                select(Alert).where(Alert.id.in_(alert_ids))
            ).all()
        )

        assert len(processed_alerts) == 2
        assert all(
            alert.processing_status == "PROCESSED"
            for alert in processed_alerts
        )
        assert all(
            alert.incident_id == active_incidents[0].id
            for alert in processed_alerts
        )