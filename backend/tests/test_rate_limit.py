
"""로그인 및 탈퇴 비밀번호 시도 횟수 제한 테스트."""

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.routers import auth as auth_router
from app.services.rate_limit import PasswordAttemptLimiter
from app.store import MemoryStore, get_store


EMAIL = "rate-limit@example.com"
PASSWORD = "TestPassword123!"
WRONG_PASSWORD = "WrongPassword123!"



@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(
            jwt_secret="test-secret-0123456789-abcdefghijklmnop"
        ),
    )

    # 테스트마다 독립적인 메모리 저장소 생성
    test_store = MemoryStore()

    # 이전 테스트의 의존성 설정으로부터 격리
    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: test_store},
    )

    with TestClient(app) as client:
        yield client



def signup(client, email=EMAIL):
    response = client.post(
        "/auth/signup",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201
    return response.json()["token"]


def login(client, password=PASSWORD, email=EMAIL):
    return client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )


def delete_account(client, token, password):
    return client.request(
        "DELETE",
        "/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": password},
    )


def test_login_blocked_after_five_failures(client):
    signup(client)

    for _ in range(5):
        assert login(
            client, WRONG_PASSWORD
        ).status_code == 401

    response = login(client, WRONG_PASSWORD)

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0

    # 차단 기간에는 올바른 비밀번호도 허용하지 않는다.
    assert login(client).status_code == 429


def test_successful_login_resets_failures(client):
    signup(client)

    for _ in range(4):
        assert login(
            client, WRONG_PASSWORD
        ).status_code == 401

    assert login(client).status_code == 200

    for _ in range(5):
        assert login(
            client, WRONG_PASSWORD
        ).status_code == 401

    assert login(
        client, WRONG_PASSWORD
    ).status_code == 429


def test_email_case_cannot_bypass_limit(client):
    signup(client)

    for _ in range(5):
        assert login(
            client,
            WRONG_PASSWORD,
            EMAIL.upper(),
        ).status_code == 401

    assert login(client).status_code == 429


def test_other_account_is_not_blocked(client):
    signup(client)

    other_email = "other@example.com"
    signup(client, other_email)

    for _ in range(5):
        login(client, WRONG_PASSWORD)

    assert login(client).status_code == 429

    assert login(
        client, PASSWORD, other_email
    ).status_code == 200


def test_login_allowed_after_block_expires(client, monkeypatch):
    now = [0.0]

    monkeypatch.setattr(
        auth_router,
        "limiter",
        PasswordAttemptLimiter(clock=lambda: now[0]),
    )

    signup(client)

    for _ in range(5):
        login(client, WRONG_PASSWORD)

    assert login(client).status_code == 429

    # 실제로 기다리지 않고 15분 경과를 재현한다.
    now[0] += 900

    assert login(client).status_code == 200


def test_unknown_email_is_also_limited(client):
    for _ in range(5):
        assert login(
            client,
            PASSWORD,
            "unknown@example.com",
        ).status_code == 401

    assert login(
        client,
        PASSWORD,
        "unknown@example.com",
    ).status_code == 429


def test_delete_blocked_after_five_failures(client):
    token = signup(client)

    for _ in range(5):
        response = delete_account(
            client, token, WRONG_PASSWORD
        )
        assert response.status_code == 403

    response = delete_account(
        client, token, PASSWORD
    )

    assert response.status_code == 429

    # 탈퇴 요청이 차단되더라도 계정은 삭제되지 않는다.
    assert login(client).status_code == 200


def test_login_and_delete_have_separate_limits(client):
    token = signup(client)

    for _ in range(5):
        login(client, WRONG_PASSWORD)

    assert login(client).status_code == 429

    # 로그인 차단 상태와 탈퇴 비밀번호 제한은 별개다.
    response = delete_account(
        client, token, WRONG_PASSWORD
    )

    assert response.status_code == 403
