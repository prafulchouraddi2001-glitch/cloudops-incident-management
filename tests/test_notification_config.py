from cloudops.core.config import Settings


def test_notification_settings_defaults():
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        jwt_secret_key="test-secret",
        _env_file=None,
    )

    assert settings.smtp_host == "localhost"
    assert settings.smtp_port == 587
    assert settings.smtp_username is None
    assert settings.smtp_password is None
    assert settings.smtp_sender_email == "no-reply@cloudops.local"
    assert settings.smtp_use_tls is True
    assert settings.smtp_timeout_seconds == 10

    assert settings.notification_max_attempts == 5
    assert settings.notification_retry_delay_seconds == 60
    assert settings.notification_batch_size == 100
    assert settings.notification_lease_seconds == 60


def test_notification_settings_accept_custom_values():
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        jwt_secret_key="test-secret",
        smtp_host="smtp.example.com",
        smtp_port=465,
        smtp_username="cloudops@example.com",
        smtp_password="test-password",
        smtp_sender_email="alerts@example.com",
        smtp_use_tls=False,
        smtp_timeout_seconds=20,
        notification_max_attempts=3,
        notification_retry_delay_seconds=120,
        notification_batch_size=50,
        notification_lease_seconds=90,
        _env_file=None,
    )

    assert settings.smtp_host == "smtp.example.com"
    assert settings.smtp_port == 465
    assert settings.smtp_username == "cloudops@example.com"
    assert settings.smtp_password == "test-password"
    assert settings.smtp_sender_email == "alerts@example.com"
    assert settings.smtp_use_tls is False
    assert settings.smtp_timeout_seconds == 20

    assert settings.notification_max_attempts == 3
    assert settings.notification_retry_delay_seconds == 120
    assert settings.notification_batch_size == 50
    assert settings.notification_lease_seconds == 90
