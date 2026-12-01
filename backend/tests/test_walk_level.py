
"""서버 레벨 테스트 결과와 산책 난이도 연동 테스트."""

from dataclasses import replace

import pytest

from app import config

from .test_placement_history import env, placement_body
from .test_report import guardian


# ---------- 공통 함수 ----------

def enable_sync(monkeypatch, enabled=True):
    """서버 난이도 연동 설정을 변경한다."""

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            placement_level_sync=enabled,
        ),
    )


def save_placement(
    client,
    child_id,
    headers=None,
    level="basic",
):
    """서버 판정 결과가 지정된 난이도가 되도록 진단을 저장한다."""

    body = placement_body(
        wrong_count=1 if level == "basic" else 0,
        level=level,
    )

    response = client.post(
        f"/children/{child_id}/placement",
        headers=headers or {},
        json=body,
    )

    assert response.status_code == 201
    assert response.json()["level"] == level

    return response.json()


def start_walk(
    client,
    child_id,
    headers=None,
    level="basic",
    review=False,
):
    return client.post(
        "/walks",
        headers=headers or {},
        json={
            "child_id": child_id,
            "topic_id": "joy",
            "level": level,
            "day": "2026-12-01",
            "review": review,
        },
    )


# ---------- 기존 프론트 호환성 ----------

def test_disabled_sync_keeps_requested_level(
    env,
    monkeypatch,
):
    client, store = env

    enable_sync(monkeypatch, False)

    headers, child_id = guardian(client)

    save_placement(
        client,
        child_id,
        headers,
        level="basic",
    )

    response = start_walk(
        client,
        child_id,
        headers,
        level="expand",
    )

    assert response.status_code == 200
    assert response.json()["level"] == "expand"


# ---------- 서버 진단 결과 우선 적용 ----------

@pytest.mark.parametrize(
    "saved_level,requested_level",
    [
        ("basic", "expand"),
        ("expand", "basic"),
    ],
)
def test_server_placement_overrides_requested_level(
    env,
    monkeypatch,
    saved_level,
    requested_level,
):
    client, store = env

    enable_sync(monkeypatch)

    headers, child_id = guardian(client)

    save_placement(
        client,
        child_id,
        headers,
        level=saved_level,
    )

    response = start_walk(
        client,
        child_id,
        headers,
        level=requested_level,
    )

    assert response.status_code == 200

    walk = response.json()

    assert walk["level"] == saved_level

    # 응답뿐 아니라 실제 저장소의 산책에도 반영
    stored = store.get_walk(walk["id"])

    assert stored.level == saved_level

    # 확장 학습의 유사 감정 어휘 채점에도
    # 서버에서 결정한 난이도가 적용되는지 확인
    answer = client.post(
        f"/lessons/emotion/walks/{walk['id']}/answer",
        headers=headers,
        json={
            "selected": ["즐거워요"],
        },
    )

    assert answer.status_code == 200

    assert answer.json()["correct"] == (
        saved_level == "expand"
    )


# ---------- 진단 기록 없는 경우 ----------

@pytest.mark.parametrize(
    "requested_level",
    ["basic", "expand"],
)
def test_missing_placement_keeps_requested_level(
    env,
    monkeypatch,
    requested_level,
):
    client, store = env

    enable_sync(monkeypatch)

    headers, child_id = guardian(client)

    assert store.latest_placement(child_id) is None

    response = start_walk(
        client,
        child_id,
        headers,
        level=requested_level,
    )

    assert response.status_code == 200

    assert response.json()["level"] == requested_level


# ---------- 복습 학습 난이도 유지 ----------

def test_review_keeps_requested_level(
    env,
    monkeypatch,
):
    client, store = env

    enable_sync(monkeypatch)

    headers, child_id = guardian(client)

    save_placement(
        client,
        child_id,
        headers,
        level="expand",
    )

    response = start_walk(
        client,
        child_id,
        headers,
        level="basic",
        review=True,
    )

    assert response.status_code == 200
    assert response.json()["review"] is True
    assert response.json()["level"] == "basic"


# ---------- 재검사 및 기존 학습 유지 ----------

def test_retest_updates_only_new_walks(
    env,
    monkeypatch,
):
    client, store = env

    enable_sync(monkeypatch)

    headers, child_id = guardian(client)

    save_placement(
        client,
        child_id,
        headers,
        level="basic",
    )

    first = start_walk(
        client,
        child_id,
        headers,
        level="expand",
    )

    assert first.status_code == 200
    assert first.json()["level"] == "basic"

    first_id = first.json()["id"]

    # 재검사 결과 확장 학습으로 변경
    save_placement(
        client,
        child_id,
        headers,
        level="expand",
    )

    # 기존 산책은 변경되지 않아야 한다.
    existing = client.get(
        f"/walks/{first_id}",
        headers=headers,
    )

    assert existing.status_code == 200
    assert existing.json()["level"] == "basic"
    assert existing.json()["status"] == "inProgress"

    # 새로운 산책에는 최신 진단 결과 적용
    second = start_walk(
        client,
        child_id,
        headers,
        level="basic",
    )

    assert second.status_code == 200
    assert second.json()["level"] == "expand"

    assert second.json()["id"] != first_id


# ---------- 비로그인 기기 학습 ----------

def test_device_placement_is_used(
    env,
    monkeypatch,
):
    client, store = env

    enable_sync(monkeypatch)

    child_id = "device-placement-test"

    save_placement(
        client,
        child_id,
        level="expand",
    )

    response = start_walk(
        client,
        child_id,
        level="basic",
    )

    assert response.status_code == 200
    assert response.json()["level"] == "expand"


# ---------- 다른 보호자 접근 차단 ----------

def test_other_guardian_cannot_start_walk(
    env,
    monkeypatch,
):
    client, store = env

    enable_sync(monkeypatch)

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    save_placement(
        client,
        child_id,
        owner,
        level="expand",
    )

    unauthorized = start_walk(
        client,
        child_id,
        level="basic",
    )

    assert unauthorized.status_code == 401

    forbidden = start_walk(
        client,
        child_id,
        other,
        level="basic",
    )

    assert forbidden.status_code == 403

    assert store.list_walks(child_id) == []


# ---------- 기기 기록 연결 후 난이도 적용 ----------

def test_linked_placement_is_used_by_profile(
    env,
    monkeypatch,
):
    client, store = env

    enable_sync(monkeypatch)

    device_id = (
        "device-3f2b8c1e-9a4d-4e6f-8b7a-1c2d3e4f5a6b"
    )

    save_placement(
        client,
        device_id,
        level="expand",
    )

    headers, child_id = guardian(client)

    linked = client.post(
        f"/children/{child_id}/link-device",
        headers=headers,
        json={
            "device_child_id": device_id,
        },
    )

    assert linked.status_code == 200

    placement = store.latest_placement(child_id)

    assert placement["level"] == "expand"

    response = start_walk(
        client,
        child_id,
        headers,
        level="basic",
    )

    assert response.status_code == 200
    assert response.json()["level"] == "expand"


# ---------- 환경변수 검증 ----------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", False),
        ("false", False),
        ("true", True),
        ("TRUE", True),
    ],
)
def test_placement_level_sync_setting(
    tmp_path,
    raw,
    expected,
):
    settings = config.load_settings(
        path=tmp_path / ".env",
        environ={
            "PLACEMENT_LEVEL_SYNC": raw,
        },
    )

    assert settings.placement_level_sync is expected


def test_invalid_placement_level_sync_setting(
    tmp_path,
):
    with pytest.raises(ValueError):
        config.load_settings(
            path=tmp_path / ".env",
            environ={
                "PLACEMENT_LEVEL_SYNC": "invalid",
            },
        )
