
"""공통 이메일 발송 서비스 테스트."""

import pytest
from unittest.mock import MagicMock

from app import config
from app.services import email


@pytest.fixture
def mail_settings(monkeypatch):
    """테스트용 이메일 환경 설정."""

    settings = config.Settings(
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_username="test-user",
        smtp_password="test-password",
        smtp_from="forest@example.com",
    )

    monkeypatch.setattr(config, "settings", settings)

    return settings


@pytest.fixture
def smtp_mock(monkeypatch):
    """실제 외부 SMTP 연결을 가짜 객체로 교체."""

    smtp = MagicMock()
    smtp_ssl = MagicMock()
    server = MagicMock()

    smtp.return_value.__enter__.return_value = server
    smtp_ssl.return_value.__enter__.return_value = server

    server.send_message.return_value = {}

    monkeypatch.setattr(email.smtplib, "SMTP", smtp)
    monkeypatch.setattr(email.smtplib, "SMTP_SSL", smtp_ssl)

    return smtp, smtp_ssl, server


def test_email_settings_from_environment(tmp_path):
    settings = config.load_settings(
        path=tmp_path / ".env",
        environ={
            "SMTP_HOST": "smtp.example.com",
            "SMTP_PORT": "587",
            "SMTP_USERNAME": "test-user",
            "SMTP_PASSWORD": "test-password",
            "SMTP_FROM": "forest@example.com",
        },
    )

    assert settings.email_enabled is True
    assert settings.smtp_port == 587
    assert settings.smtp_from == "forest@example.com"


def test_email_disabled_without_settings(smtp_mock):
    smtp, smtp_ssl, _ = smtp_mock

    assert email.enabled() is False

    with pytest.raises(email.EmailUnavailable):
        email.send_email(
            "parent@example.com",
            "테스트",
            "테스트 메시지",
        )

    smtp.assert_not_called()
    smtp_ssl.assert_not_called()


@pytest.mark.parametrize("port", [587, 465])
def test_send_email(
    mail_settings,
    smtp_mock,
    monkeypatch,
    port,
):
    from dataclasses import replace

    monkeypatch.setattr(
        config,
        "settings",
        replace(mail_settings, smtp_port=port),
    )

    smtp, smtp_ssl, server = smtp_mock

    email.send_email(
        recipient="parent@example.com",
        subject="[마음숲] 이메일 인증",
        body="이메일 인증 안내입니다.",
    )

    if port == 465:
        smtp_ssl.assert_called_once()
        smtp.assert_not_called()
        server.starttls.assert_not_called()
    else:
        smtp.assert_called_once()
        smtp_ssl.assert_not_called()
        server.starttls.assert_called_once()

    server.login.assert_called_once_with(
        "test-user",
        "test-password",
    )

    server.send_message.assert_called_once()

    message = server.send_message.call_args.args[0]

    assert message["From"] == "forest@example.com"
    assert message["To"] == "parent@example.com"
    assert message["Subject"] == "[마음숲] 이메일 인증"
    assert "이메일 인증 안내입니다." in message.get_content()


def test_email_rejected(mail_settings, smtp_mock):
    _, _, server = smtp_mock

    server.send_message.return_value = {
        "parent@example.com": (550, b"Rejected")
    }

    with pytest.raises(email.EmailDeliveryError):
        email.send_email(
            "parent@example.com",
            "테스트",
            "테스트 메시지",
        )


def test_email_connection_failure(mail_settings, smtp_mock):
    smtp, _, _ = smtp_mock

    smtp.side_effect = OSError(
        "SMTP connection failed"
    )

    with pytest.raises(email.EmailDeliveryError) as exc:
        email.send_email(
            "parent@example.com",
            "테스트",
            "테스트 메시지",
        )

    assert str(exc.value) == "이메일을 보내지 못했어요."
