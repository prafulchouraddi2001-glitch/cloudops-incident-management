from cloudops.core.config import Settings


def test_alert_ingestion_rate_limit_defaults():
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        jwt_secret_key="test-secret",
        _env_file=None,
    )

    assert settings.alert_ingestion_rate_limit_requests == 60
    assert settings.alert_ingestion_rate_limit_window_seconds == 60


def test_alert_ingestion_rate_limit_custom_values():
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        jwt_secret_key="test-secret",
        alert_ingestion_rate_limit_requests=120,
        alert_ingestion_rate_limit_window_seconds=30,
        _env_file=None,
    )

    assert settings.alert_ingestion_rate_limit_requests == 120
    assert settings.alert_ingestion_rate_limit_window_seconds == 30
