
"""공유 저장소 기반 인증 시도 제한 테스트."""

from dataclasses import replace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from app import config

from app.services import shared_rate_limit as rate

from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase

from .test_placement_history import env
from .test_report import guardian
from .test_auth import PASSWORD


KEY = "login:parent@example.com"


def enable_shared_limit(monkeypatch):

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            auth_shared_rate_limit=True,
        ),
    )


# ---------- 1. 최대 시도 횟수 제한 ----------

def test_shared_attempt_limit(env):

    client, store = env

    check = Mock(return_value=False)

    for _ in range(5):

        assert rate.verify_shared(
            store,
            KEY,
            check,
        ) is False

    with pytest.raises(HTTPException) as exc:

        rate.verify_shared(
            store,
            KEY,
            check,
        )

    assert exc.value.status_code == 429

    assert int(
        exc.value.headers["Retry-After"]
    ) > 0

    # 제한 초과 요청은 비밀번호 검사도 실행하지 않음
    assert check.call_count == 5

    hashed = rate.attempt_key(KEY)

    saved = store.get_auth_attempt(hashed)

    assert saved["count"] == 5

    assert saved["ttl"] == 1800

    # 이메일 원문 저장 방지
    assert "parent@example.com" not in str(saved)


# ---------- 2. 제한 시간 만료 ----------

def test_attempt_window_expiration(env):

    client, store = env

    now = [1000.0]

    clock = lambda: now[0]

    for _ in range(5):

        assert rate.verify_shared(
            store,
            KEY,
            lambda: False,
            clock=clock,
        ) is False

    now[0] += 899

    with pytest.raises(HTTPException) as exc:

        rate.verify_shared(
            store,
            KEY,
            lambda: False,
            clock=clock,
        )

    assert exc.value.status_code == 429

    assert exc.value.headers["Retry-After"] == "1"

    now[0] += 1

    # 15분 경과 이후 다시 인증 가능
    assert rate.verify_shared(
        store,
        KEY,
        lambda: False,
        clock=clock,
    ) is False

    saved = store.get_auth_attempt(
        rate.attempt_key(KEY)
    )

    assert saved["count"] == 1


# ---------- 3. 인증 성공 시 초기화 ----------

def test_success_clears_attempt_count(env):

    client, store = env

    for _ in range(4):

        assert rate.verify_shared(
            store,
            KEY,
            lambda: False,
        ) is False

    assert rate.verify_shared(
        store,
        KEY,
        lambda: True,
    ) is True

    saved = store.get_auth_attempt(
        rate.attempt_key(KEY)
    )

    assert saved["count"] == 0

    # 성공 이후 다시 5회까지 시도 가능
    for _ in range(5):

        assert rate.verify_shared(
            store,
            KEY,
            lambda: False,
        ) is False


# ---------- 4. 다른 인증 요청의 상태 보호 ----------

def test_success_does_not_clear_newer_attempt(env):

    client, store = env

    key = rate.attempt_key(KEY)

    clock = lambda: 1000.0

    first = rate.reserve_attempt(
        store,
        key,
        clock,
    )

    second = rate.reserve_attempt(
        store,
        key,
        clock,
    )

    # 첫 번째 요청이 뒤늦게 성공
    rate.clear_attempt(
        store,
        key,
        first,
    )

    saved = store.get_auth_attempt(key)

    # 두 번째 요청의 상태를 삭제하면 안 됨
    assert saved["revision"] == second["revision"]

    assert saved["count"] == 2


# ---------- 5. 조건부 업데이트 충돌 ----------

def test_stale_revision_cannot_overwrite_state(env):

    client, store = env

    key = rate.attempt_key(KEY)

    first = rate.reserve_attempt(
        store,
        key,
        lambda: 1000.0,
    )

    second = rate.reserve_attempt(
        store,
        key,
        lambda: 1000.0,
    )

    updated = store.update_auth_attempt_if(
        key,
        expected_revision=first["revision"],
        changes={
            "revision": "stale-revision",
            "count": 0,
            "window_end": 0,
            "ttl": 1800,
        },
    )

    assert updated is False

    current = store.get_auth_attempt(key)

    assert current["revision"] == second["revision"]

    assert current["count"] == 2


# ---------- 6. 저장소 장애 시 인증 차단 ----------

def test_storage_failure_blocks_password_check(
    env,
    monkeypatch,
):

    client, store = env

    check = Mock(return_value=True)

    def unavailable(*args, **kwargs):

        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(
        store,
        "get_auth_attempt",
        unavailable,
    )

    with pytest.raises(HTTPException) as exc:

        rate.verify_shared(
            store,
            KEY,
            check,
        )

    assert exc.value.status_code == 503

    assert exc.value.detail["code"] == (
        "AUTH_RATE_LIMIT_UNAVAILABLE"
    )

    # 저장소 장애 시 제한을 무시하면 안 됨
    check.assert_not_called()


# ---------- 7. 실제 로그인 API 연동 ----------

def test_login_api_uses_shared_limit(
    env,
    monkeypatch,
):

    client, store = env

    guardian(client)

    enable_shared_limit(monkeypatch)

    emails = [
        "parent@example.com",
        "unknown@example.com",
    ]

    for email in emails:

        for _ in range(5):

            response = client.post(
                "/auth/login",
                json={
                    "email": email,
                    "password": "incorrect-password",
                },
            )

            assert response.status_code == 401

        response = client.post(
            "/auth/login",
            json={
                "email": email,
                "password": PASSWORD,
            },
        )

        assert response.status_code == 429

        assert "Retry-After" in response.headers

    # 실제 계정과 존재하지 않는 계정 모두
    # 동일한 시도 제한 정책을 적용한다.


# ---------- 8. 기존 개발 환경 호환 ----------

def test_disabled_shared_limit_uses_local_limiter(
    env,
    monkeypatch,
):

    client, store = env

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            auth_shared_rate_limit=False,
        ),
    )

    local = Mock()

    local.verify.return_value = True

    check = Mock(return_value=True)

    assert rate.verify_password_attempt(
        store,
        local,
        KEY,
        check,
    ) is True

    local.verify.assert_called_once_with(
        KEY,
        check,
    )

    assert store.get_auth_attempt(
        rate.attempt_key(KEY)
    ) is None


# ---------- 9. 여러 CosmosStore 인스턴스 상태 공유 ----------

def test_multiple_cosmos_stores_share_attempts(env):

    # 동일한 Fake Cosmos DB를 사용하는
    # 별개의 Store 인스턴스 생성
    database = FakeDatabase()

    first = CosmosStore(database)

    second = CosmosStore(database)

    for _ in range(3):

        assert rate.verify_shared(
            first,
            KEY,
            lambda: False,
        ) is False

    for _ in range(2):

        assert rate.verify_shared(
            second,
            KEY,
            lambda: False,
        ) is False

    # 서버가 재시작되어 Store 객체가 새로 만들어진 상황
    restarted = CosmosStore(database)

    with pytest.raises(HTTPException) as exc:

        rate.verify_shared(
            restarted,
            KEY,
            lambda: True,
        )

    assert exc.value.status_code == 429
