
"""산책 완료 재요청 및 스티커 지급 복구 테스트."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


DEVICE = "device-reward-test"
DAY = "2026-11-30"

SECRET = "test-secret-0123456789-abcdefghijklmnop"


@pytest.fixture(params=["memory", "cosmos"])
def env(request, monkeypatch):
    db = (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )

    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(
            jwt_secret=SECRET,
            learning_completion_required=False,
        ),
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: db},
    )

    # 서버 내부 오류를 예외 대신 HTTP 500으로 받는다.
    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as client:
        yield client, db


def start(client, headers=None, **kwargs):
    response = client.post(
        "/walks",
        headers=headers,
        json={
            "child_id": DEVICE,
            "topic_id": "joy",
            "level": "basic",
            "day": DAY,
            "review": False,
            **kwargs,
        },
    )

    assert response.status_code == 200

    return response.json()["id"]


def complete(client, walk_id, headers=None):
    return client.post(
        f"/walks/{walk_id}/complete",
        headers=headers,
    )


# ---------- 반복 요청 ----------

def test_repeated_completion_does_not_duplicate_reward(env):
    client, db = env

    walk_id = start(client)

    first = complete(client, walk_id)

    assert first.status_code == 200
    assert first.json()["sticker_given"] is True
    assert first.json()["sticker_count"] == 1

    second = complete(client, walk_id)

    assert second.status_code == 200
    assert second.json()["sticker_given"] is False
    assert second.json()["sticker_count"] == 1

    assert db.get_walk(walk_id).status == "completed"

    assert db.sticker_days(DEVICE) == [DAY]


# ---------- 지급 실패 후 복구 ----------

def test_reward_failure_before_write_can_recover(
    env,
    monkeypatch,
):
    client, db = env

    walk_id = start(client)

    original = db.give_sticker

    def fail(*args, **kwargs):
        raise RuntimeError("Simulated sticker DB failure")

    monkeypatch.setattr(
        db,
        "give_sticker",
        fail,
    )

    first = complete(client, walk_id)

    assert first.status_code == 500

    # 산책은 완료됐지만 스티커 지급은 실패
    assert db.get_walk(walk_id).status == "completed"
    assert db.sticker_days(DEVICE) == []

    # DB 장애 복구
    monkeypatch.setattr(
        db,
        "give_sticker",
        original,
    )

    retry = complete(client, walk_id)

    assert retry.status_code == 200
    assert retry.json()["sticker_given"] is True
    assert retry.json()["sticker_count"] == 1

    assert db.sticker_days(DEVICE) == [DAY]


def test_reward_failure_after_write_does_not_duplicate(
    env,
    monkeypatch,
):
    client, db = env

    walk_id = start(client)

    original = db.give_sticker

    def write_then_fail(*args, **kwargs):
        original(*args, **kwargs)

        raise RuntimeError(
            "Simulated failure after sticker write"
        )

    monkeypatch.setattr(
        db,
        "give_sticker",
        write_then_fail,
    )

    first = complete(client, walk_id)

    assert first.status_code == 500

    # 응답은 실패했지만 실제 DB에는 저장된 상태
    assert db.get_walk(walk_id).status == "completed"
    assert db.sticker_days(DEVICE) == [DAY]

    monkeypatch.setattr(
        db,
        "give_sticker",
        original,
    )

    retry = complete(client, walk_id)

    assert retry.status_code == 200
    assert retry.json()["sticker_given"] is False
    assert retry.json()["sticker_count"] == 1

    assert db.sticker_days(DEVICE) == [DAY]


def test_walk_save_failure_does_not_grant_reward(
    env,
    monkeypatch,
):
    client, db = env

    walk_id = start(client)

    original = db.update_walk_if

    def fail(*args, **kwargs):
        raise RuntimeError("Simulated walk DB failure")

    monkeypatch.setattr(
        db,
        "update_walk_if",
        fail,
    )

    first = complete(client, walk_id)

    assert first.status_code == 500

    # 산책 완료 저장 실패 시 보상 지급 금지
    assert db.get_walk(walk_id).status == "inProgress"
    assert db.sticker_days(DEVICE) == []

    monkeypatch.setattr(
        db,
        "update_walk_if",
        original,
    )

    retry = complete(client, walk_id)

    assert retry.status_code == 200
    assert retry.json()["sticker_given"] is True

    assert db.get_walk(walk_id).status == "completed"
    assert db.sticker_days(DEVICE) == [DAY]


# ---------- 산책 상태별 지급 정책 ----------

def test_stopped_walk_cannot_receive_reward(env):
    client, db = env

    walk_id = start(client)

    stopped = client.post(
        f"/walks/{walk_id}/stop"
    )

    assert stopped.status_code == 200

    response = complete(client, walk_id)

    assert response.status_code == 409

    assert db.get_walk(walk_id).status == "stopped"
    assert db.sticker_days(DEVICE) == []


def test_replay_never_receives_reward(env):
    client, db = env
    walk_id = start(client, replay=True, replay_step=2)
    response = complete(client, walk_id)
    assert response.status_code == 200
    body = response.json()
    assert body["sticker_given"] is False and body["sticker_count"] == 0
    assert body["walk"]["replay"] is True and body["walk"]["replay_step"] == 2


def test_review_never_receives_reward(env):
    client, db = env

    walk_id = start(
        client,
        review=True,
    )

    for _ in range(3):
        response = complete(
            client,
            walk_id,
        )

        assert response.status_code == 200
        assert response.json()["sticker_given"] is False
        assert response.json()["sticker_count"] == 0

    assert db.get_walk(walk_id).status == "completed"
    assert db.sticker_days(DEVICE) == []


# ---------- 동시 요청 ----------

def test_concurrent_completion_of_same_walk(env):
    client, db = env

    walk_id = start(client)

    def attempt(_):
        return complete(
            client,
            walk_id,
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(
            pool.map(attempt, range(8))
        )

    assert all(
        response.status_code == 200
        for response in responses
    )

    granted = [
        response.json()["sticker_given"]
        for response in responses
    ]

    assert granted.count(True) == 1

    assert db.sticker_days(DEVICE) == [DAY]

    assert db.get_walk(walk_id).status == "completed"


def test_concurrent_completion_of_same_day_walks(env):
    client, db = env

    # 서로 다른 산책이지만 같은 아동과 날짜
    walk_ids = [
        start(client)
        for _ in range(6)
    ]

    def attempt(walk_id):
        return complete(
            client,
            walk_id,
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(
            pool.map(attempt, walk_ids)
        )

    assert all(
        response.status_code == 200
        for response in responses
    )

    granted = [
        response.json()["sticker_given"]
        for response in responses
    ]

    assert granted.count(True) == 1

    assert db.sticker_days(DEVICE) == [DAY]

    assert all(
        db.get_walk(walk_id).status == "completed"
        for walk_id in walk_ids
    )


# ---------- Phase 3-B 호환성 ----------

def test_completion_validation_and_reward_recovery(
    env,
    monkeypatch,
):
    client, db = env

    old_walk = start(client)

    # 이전 호환 모드에서 완료된 산책을 재현한다.
    saved = db.get_walk(old_walk)

    saved.status = "completed"

    db.save_walk(saved)

    assert db.sticker_days(DEVICE) == []

    # 이후 학습 완료 검증 기능을 활성화
    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            learning_completion_required=True,
        ),
    )

    # 이미 완료된 산책은 보상 복구 가능
    recovered = complete(
        client,
        old_walk,
    )

    assert recovered.status_code == 200
    assert recovered.json()["sticker_given"] is True

    # 새로운 미완료 산책은 완료 요청 거부
    new_walk = start(
        client,
        day="2026-12-01",
    )

    denied = complete(
        client,
        new_walk,
    )

    assert denied.status_code == 409

    assert db.get_walk(new_walk).status == "inProgress"

    assert db.sticker_days(DEVICE) == [DAY]


# ---------- 기기 기록 연결 호환성 ----------

def test_reward_retry_after_device_link(env):
    client, db = env

    device = (
        "device-3f2b8c1e-9a4d-4e6f-8b7a-1c2d3e4f5a6b"
    )

    walk_id = start(
        client,
        child_id=device,
    )

    first = complete(client, walk_id)

    assert first.status_code == 200
    assert first.json()["sticker_given"] is True

    # 보호자 계정 생성
    response = client.post(
        "/auth/signup",
        json={
            "email": "parent@example.com",
            "password": "TestPassword123!",
        },
    )

    assert response.status_code == 201

    headers = {
        "Authorization": (
            f"Bearer {response.json()['token']}"
        ),
    }

    # 아이 프로필 생성
    response = client.post(
        "/children",
        headers=headers,
        json={
            "nickname": "하늘",
            "character": "rabbit",
        },
    )

    assert response.status_code == 201

    child_id = response.json()["id"]

    # 기존 기기 학습 기록을 보호자 계정에 연결
    response = client.post(
        f"/children/{child_id}/link-device",
        headers=headers,
        json={
            "device_child_id": device,
        },
    )

    assert response.status_code == 200

    # 보상 기록도 함께 이동해야 한다.
    assert db.sticker_days(device) == []
    assert db.sticker_days(child_id) == [DAY]

    # 기기 기록 연결 후 비로그인 접근 차단
    assert complete(
        client,
        walk_id,
    ).status_code == 401

    # 보호자 계정으로 재요청해도 중복 지급되지 않는다.
    retry = complete(
        client,
        walk_id,
        headers=headers,
    )

    assert retry.status_code == 200
    assert retry.json()["sticker_given"] is False
    assert retry.json()["sticker_count"] == 1

    assert db.sticker_days(child_id) == [DAY]
