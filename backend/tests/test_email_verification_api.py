
"""보호자 이메일 인증 API 통합 테스트."""

from dataclasses import replace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services import (
    auth,
    email,
    email_verification,
)
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


EMAIL = "parent@example.com"
PASSWORD = "TestPassword123!"
SECRET = "test-secret-0123456789-abcdefghijklmnop"

CREDENTIALS = {
    "email": EMAIL,
    "password": PASSWORD,
}


@pytest.fixture(params=["memory", "cosmos"])
def env(request, monkeypatch):

    db = (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )

    settings = config.Settings(
        jwt_secret=SECRET,
        email_verification_required=True,
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_username="test-user",
        smtp_password="test-password",
        smtp_from="forest@example.com",
    )

    monkeypatch.setattr(
        config,
        "settings",
        settings,
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: db},
    )

    mail_mock = MagicMock()

    monkeypatch.setattr(
        email,
        "send_email",
        mail_mock,
    )

    with TestClient(app) as client:
        yield client, db, mail_mock


def signup(client):
    return client.post(
        "/auth/signup",
        json=CREDENTIALS,
    )


def login(client):
    return client.post(
        "/auth/login",
        json=CREDENTIALS,
    )


def extract_token(mail_mock):
    """Mock 이메일에서 실제 발급된 인증 코드를 추출."""

    body = mail_mock.call_args.kwargs["body"]

    for line in body.splitlines():
        if line.startswith("인증 코드: "):
            return line.split(": ", 1)[1]

    raise AssertionError(
        "인증 이메일에 코드가 없어요."
    )


def verify(client, token, **overrides):
    return client.post(
        "/auth/verify-email",
        json={
            **CREDENTIALS,
            "token": token,
            **overrides,
        },
    )


def resend(client, **overrides):
    return client.post(
        "/auth/resend-verification",
        json={
            **CREDENTIALS,
            **overrides,
        },
    )


def test_signup_verify_and_login(env):
    client, db, mail = env

    response = signup(client)

    assert response.status_code == 201
    assert response.json()["verification_required"] is True
    assert "token" not in response.json()

    mail.assert_called_once()

    assert mail.call_args.kwargs["recipient"] == EMAIL

    guardian = db.get_guardian_by_email(EMAIL)

    assert not email_verification.is_verified(guardian)

    # 미인증 보호자는 로그인 불가
    assert login(client).status_code == 403

    token = extract_token(mail)

    assert token not in response.text

    result = verify(client, token)

    assert result.status_code == 200

    # 인증 후에는 로그인 가능
    response = login(client)

    assert response.status_code == 200

    assert response.json()["guardian"]["email_verified"] is True

    jwt_token = response.json()["token"]

    me = client.get(
        "/me",
        headers={
            "Authorization": f"Bearer {jwt_token}"
        },
    )

    assert me.status_code == 200
    assert me.json()["email_verified"] is True


def test_invalid_token_and_password(env):
    client, db, mail = env

    assert signup(client).status_code == 201

    token = extract_token(mail)

    assert verify(
        client, f"{(int(token) + 1) % 1_000_000:06d}"
    ).status_code == 400

    assert verify(
        client,
        token,
        password="WrongPassword123!",
    ).status_code == 401

    guardian = db.get_guardian_by_email(EMAIL)

    assert not email_verification.is_verified(guardian)

    assert login(client).status_code == 403


def test_resend_and_old_token_invalidated(
    env,
    monkeypatch,
):
    client, db, mail = env

    now = [1_000_000]

    monkeypatch.setattr(
        email_verification.time,
        "time",
        lambda: now[0],
    )

    assert signup(client).status_code == 201

    first_token = extract_token(mail)

    # 60초 이전 재발송 제한
    assert resend(client).status_code == 429
    assert mail.call_count == 1

    now[0] += 60

    assert resend(client).status_code == 200
    assert mail.call_count == 2

    second_token = extract_token(mail)

    assert first_token != second_token

    # 이전 코드는 재사용할 수 없다.
    assert verify(client, first_token).status_code == 400

    assert verify(client, second_token).status_code == 200

    # 인증 완료 후에는 코드 재사용 및 재발송 불가
    assert verify(client, second_token).status_code == 400
    assert resend(client).status_code == 409


def test_email_delivery_failure_can_recover(
    env,
    monkeypatch,
):
    client, db, mail = env

    now = [1_000_000]

    monkeypatch.setattr(
        email_verification.time,
        "time",
        lambda: now[0],
    )

    mail.side_effect = email.EmailDeliveryError(
        "SMTP failure"
    )

    response = signup(client)

    assert response.status_code == 503
    assert "token" not in response.json()

    guardian = db.get_guardian_by_email(EMAIL)

    assert guardian is not None
    assert not email_verification.is_verified(guardian)

    assert login(client).status_code == 403

    # SMTP가 복구된 상황
    mail.side_effect = None

    now[0] += 60

    assert resend(client).status_code == 200

    token = extract_token(mail)

    assert verify(client, token).status_code == 200


def test_missing_smtp_cannot_bypass_verification(
    env,
    monkeypatch,
):
    client, db, mail = env

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            smtp_host="",
        ),
    )

    assert signup(client).status_code == 503

    # SMTP 설정이 없으면 신규 계정 생성 전 거부
    assert db.get_guardian_by_email(EMAIL) is None

    mail.assert_not_called()


def test_old_jwt_cannot_access_unverified_account(env):
    client, db, mail = env

    guardian = db.create_guardian(
        EMAIL,
        auth.hash_password(PASSWORD),
    )

    # 인증 기능 도입 전에 발급된 토큰을 재현
    token = auth.make_token(guardian["id"])

    headers = {
        "Authorization": f"Bearer {token}",
    }

    assert client.get(
        "/me",
        headers=headers,
    ).status_code == 403

    assert client.get(
        "/children",
        headers=headers,
    ).status_code == 403

    # 기존 비로그인 기기 학습 기능은 유지
    response = client.post(
        "/walks",
        json={
            "child_id": "device-email-test",
            "topic_id": "joy",
        },
    )

    assert response.status_code == 200


def test_disabled_verification_preserves_old_flow(
    env,
    monkeypatch,
):
    client, db, mail = env

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            email_verification_required=False,
        ),
    )

    response = signup(client)

    assert response.status_code == 201
    assert "token" in response.json()
    assert "verification_required" not in response.json()

    assert "email_verified" not in (
        response.json()["guardian"]
    )

    assert login(client).status_code == 200

    mail.assert_not_called()


def test_resend_requires_correct_credentials(env):
    client, db, mail = env

    assert signup(client).status_code == 201

    wrong = resend(
        client,
        password="WrongPassword123!",
    )

    unknown = resend(
        client,
        email="unknown@example.com",
    )

    assert wrong.status_code == 401
    assert unknown.status_code == 401
    assert wrong.json() == unknown.json()

    # 잘못된 인증 정보로 메일을 추가 발송할 수 없다.
    assert mail.call_count == 1


def test_verification_setting(tmp_path):
    settings = config.load_settings(
        path=tmp_path / ".env",
        environ={
            "EMAIL_VERIFICATION_REQUIRED": "true",
        },
    )

    assert settings.email_verification_required is True

    with pytest.raises(ValueError):
        config.load_settings(
            path=tmp_path / ".env",
            environ={
                "EMAIL_VERIFICATION_REQUIRED": "invalid",
            },
        )
