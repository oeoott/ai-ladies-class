
"""비밀번호 재설정 및 JWT 무효화 테스트."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import MagicMock

import jwt
import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services import (
    auth,
    email,
    email_verification,
    password_reset,
)
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


EMAIL = "parent@example.com"
PASSWORD = "OriginalPassword123!"
NEW_PASSWORD = "NewPassword456!"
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

    mail = MagicMock()

    monkeypatch.setattr(
        email,
        "send_email",
        mail,
    )

    now = [1_000_000]

    monkeypatch.setattr(
        password_reset,
        "_now",
        lambda: now[0],
    )

    with TestClient(app) as client:
        yield client, db, mail, now


def signup(client):
    response = client.post(
        "/auth/signup",
        json=CREDENTIALS,
    )

    assert response.status_code == 201

    return response.json()["token"]


def forgot(client, email_address=EMAIL):
    return client.post(
        "/auth/forgot-password",
        json={"email": email_address},
    )


def login(client, password=PASSWORD):
    return client.post(
        "/auth/login",
        json={
            "email": EMAIL,
            "password": password,
        },
    )


def reset(
    client,
    token,
    new_password=NEW_PASSWORD,
):
    return client.post(
        "/auth/reset-password",
        json={
            "email": EMAIL,
            "token": token,
            "new_password": new_password,
        },
    )


def wrong_code(code):
    """받은 코드와 다른 6자리 코드."""
    return f"{(int(code) + 1) % 1_000_000:06d}"


def extract_token(mail):
    body = mail.call_args.kwargs["body"]

    for line in body.splitlines():
        if line.startswith("재설정 코드: "):
            return line.split(": ", 1)[1]

    raise AssertionError(
        "재설정 이메일에 코드가 없어요."
    )


def bearer(token):
    return {
        "Authorization": f"Bearer {token}"
    }


def test_forgot_does_not_expose_account_existence(env):
    client, db, mail, now = env

    signup(client)

    known = forgot(client)

    unknown = forgot(
        client,
        "unknown@example.com",
    )

    assert known.status_code == 200
    assert unknown.status_code == 200
    assert known.json() == unknown.json()

    mail.assert_called_once()

    token = extract_token(mail)

    guardian = db.get_guardian_by_email(EMAIL)

    assert token not in known.text
    assert token != guardian["reset_token_hash"]

    assert guardian["reset_token_hash"] == (
        email_verification.hash_token(token)
    )


def test_reset_changes_password_and_revokes_jwt(env):
    client, db, mail, now = env

    old_jwt = signup(client)

    guardian = db.get_guardian_by_email(EMAIL)

    # 인증 버전이 없던 과거 JWT도 재현
    legacy_jwt = jwt.encode(
        {
            "sub": guardian["id"],
            "exp": 4_102_444_800,
        },
        SECRET,
        algorithm="HS256",
    )

    assert client.get(
        "/me",
        headers=bearer(old_jwt),
    ).status_code == 200

    assert client.get(
        "/me",
        headers=bearer(legacy_jwt),
    ).status_code == 200

    assert forgot(client).status_code == 200

    token = extract_token(mail)

    assert reset(client, token).status_code == 200

    # 기존 비밀번호 사용 불가
    assert login(client).status_code == 401

    # 기존 JWT 사용 불가
    for old_token in (old_jwt, legacy_jwt):
        assert client.get(
            "/me",
            headers=bearer(old_token),
        ).status_code == 401

        assert client.get(
            "/children",
            headers=bearer(old_token),
        ).status_code == 401

    # 새로운 비밀번호로 로그인 가능
    response = login(client, NEW_PASSWORD)

    assert response.status_code == 200

    new_jwt = response.json()["token"]

    assert client.get(
        "/me",
        headers=bearer(new_jwt),
    ).status_code == 200

    saved = db.get_guardian_by_email(EMAIL)

    assert saved["auth_version"] == 1
    assert saved["reset_token_hash"] is None

    assert auth.verify_password(
        NEW_PASSWORD,
        saved["password_hash"],
    )

    # 사용된 재설정 토큰 재사용 불가
    assert reset(client, token).status_code == 400


def test_invalid_and_expired_tokens_are_rejected(env):
    client, db, mail, now = env

    signup(client)

    assert forgot(client).status_code == 200

    token = extract_token(mail)

    assert reset(
        client,
        wrong_code(token),
    ).status_code == 400

    # 15분 경과
    now[0] += 900

    assert reset(client, token).status_code == 400

    # 실패한 재설정은 기존 비밀번호에 영향을 주지 않는다.
    assert login(client).status_code == 200

    assert login(
        client,
        NEW_PASSWORD,
    ).status_code == 401


def test_resend_cooldown_and_old_token_invalidated(env):
    client, db, mail, now = env

    signup(client)

    assert forgot(client).status_code == 200

    first_token = extract_token(mail)

    now[0] += 59

    # 응답은 동일하지만 이메일은 재발송하지 않는다.
    assert forgot(client).status_code == 200

    assert mail.call_count == 1

    now[0] += 1

    assert forgot(client).status_code == 200

    assert mail.call_count == 2

    second_token = extract_token(mail)

    assert first_token != second_token

    assert reset(
        client,
        first_token,
    ).status_code == 400

    assert reset(
        client,
        second_token,
    ).status_code == 200


def test_missing_smtp_is_handled(env, monkeypatch):
    client, db, mail, now = env

    signup(client)

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            smtp_host="",
        ),
    )

    known = forgot(client)

    unknown = forgot(
        client,
        "unknown@example.com",
    )

    assert known.status_code == 503
    assert unknown.status_code == 503
    assert known.json() == unknown.json()

    mail.assert_not_called()


def test_delivery_failure_can_recover(env):
    client, db, mail, now = env

    signup(client)

    mail.side_effect = email.EmailDeliveryError(
        "SMTP failure"
    )

    response = forgot(client)

    assert response.status_code == 200

    unknown = forgot(
        client,
        "unknown@example.com",
    )

    assert response.json() == unknown.json()

    mail.side_effect = None

    now[0] += 60

    assert forgot(client).status_code == 200

    token = extract_token(mail)

    assert reset(client, token).status_code == 200


def test_reset_preserves_email_verification_policy(
    env,
    monkeypatch,
):
    client, db, mail, now = env

    signup(client)

    guardian = db.get_guardian_by_email(EMAIL)

    verification_token = (
        email_verification.issue_token(
            db,
            guardian["id"],
            now=now[0],
        )
    )

    assert verification_token is not None

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            email_verification_required=True,
        ),
    )

    assert forgot(client).status_code == 200

    token = extract_token(mail)

    assert reset(client, token).status_code == 200

    saved = db.get_guardian(guardian["id"])

    assert not email_verification.is_verified(saved)

    assert saved["email_token_hash"] is None

    # 비밀번호 재설정만으로 이메일 인증 우회 불가
    assert login(
        client,
        NEW_PASSWORD,
    ).status_code == 403


def test_concurrent_reset_succeeds_only_once(env):
    client, db, mail, now = env

    signup(client)

    guardian = db.get_guardian_by_email(EMAIL)

    token = password_reset.issue_token(
        db,
        guardian["id"],
        now=now[0],
    )

    def attempt(_):
        return password_reset.reset_password(
            db,
            guardian["id"],
            token,
            NEW_PASSWORD,
            now=now[0] + 1,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(attempt, range(4))
        )

    assert sum(results) == 1

    saved = db.get_guardian(guardian["id"])

    assert saved["auth_version"] == 1
    assert saved["reset_token_hash"] is None


def test_issued_token_works_when_smtp_is_unavailable(
    env,
    monkeypatch,
):
    client, db, mail, now = env

    signup(client)

    assert forgot(client).status_code == 200

    token = extract_token(mail)

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            smtp_host="",
        ),
    )

    # 이미 발급된 토큰은 SMTP 연결 없이도 사용 가능
    assert reset(client, token).status_code == 200
