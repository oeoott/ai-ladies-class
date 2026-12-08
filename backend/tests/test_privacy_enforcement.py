
"""개인정보 동의 기반 학습 API 제한 테스트."""

from dataclasses import replace

import pytest
from fastapi import HTTPException

from app import config
from app.services import privacy

from .test_placement_history import (
    env,
    placement_body,
)
from .test_report import guardian
from .test_auth import CHILD, PASSWORD

from .test_consent_withdrawal import (
    accept,
    withdraw,
)

from .test_media_consent import (
    change_consent,
    update_settings,
)


DAY = "2026-12-01"

DEVICE = (
    "device-3f2b8c1e-9a4d-4e6f-"
    "8b7a-1c2d3e4f5a6b"
)


def enable_privacy(monkeypatch):

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            privacy_consent_required=True,
        ),
    )


def start_walk(
    client,
    child_id,
    headers=None,
):

    return client.post(
        "/walks",
        headers=headers or {},
        json={
            "child_id": child_id,
            "topic_id": "joy",
            "level": "basic",
            "day": DAY,
        },
    )


def open_walk(
    client,
    child_id,
    headers,
):

    response = start_walk(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200, response.text

    return response.json()["id"]


def start_talk(
    client,
    walk_id,
    headers,
):

    response = client.post(
        f"/lessons/story/walks/{walk_id}/talk",
        headers=headers,
    )

    assert response.status_code == 200

    return response.json()["conversation_id"]


def assert_denied(
    response,
    code,
    status=403,
):

    assert response.status_code == status

    assert response.json()["detail"]["code"] == code


# ---------- 1. 기존 환경과의 호환 ----------

def test_privacy_disabled_preserves_device_mode(env):

    client, store = env

    assert privacy.enforcement_enabled() is False

    response = start_walk(
        client,
        DEVICE,
    )

    assert response.status_code == 200

    assert len(
        store.list_walks(DEVICE)
    ) == 1


# ---------- 2. 아동 생성 전 전체 동의 필요 ----------

def test_child_creation_requires_consent(
    env,
    monkeypatch,
):

    client, store = env

    enable_privacy(monkeypatch)

    signup = client.post(
        "/auth/signup",
        json={
            "email": "parent@example.com",
            "password": PASSWORD,
        },
    )

    assert signup.status_code == 201

    headers = {
        "Authorization": (
            f"Bearer {signup.json()['token']}"
        ),
    }

    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert_denied(
        response,
        "GENERAL_CONSENT_REQUIRED",
    )

    assert accept(
        client, headers
    ).status_code == 200

    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert response.status_code == 201


# ---------- 3. 비로그인 학습 기록 저장 제한 ----------

def test_anonymous_learning_is_blocked(
    env,
    monkeypatch,
):

    client, store = env

    enable_privacy(monkeypatch)

    response = start_walk(
        client,
        DEVICE,
    )

    assert_denied(
        response,
        "LOGIN_REQUIRED",
        status=401,
    )

    response = client.post(
        f"/children/{DEVICE}/placement",
        json=placement_body(),
    )

    assert_denied(
        response,
        "LOGIN_REQUIRED",
        status=401,
    )

    assert store.list_walks(DEVICE) == []

    assert store.list_attempts(DEVICE) == []

    # 공개 콘텐츠 조회는 가능
    assert client.get("/topics").status_code == 200

    assert client.get(
        "/lessons/emotion/joy"
    ).status_code == 200


# ---------- 4. 레벨 테스트 및 산책 시작 제한 ----------

def test_learning_requires_general_consent(
    env,
    monkeypatch,
):

    client, store = env

    # 이전 버전에서 생성된 프로필
    headers, child_id = guardian(client)

    enable_privacy(monkeypatch)

    response = start_walk(
        client,
        child_id,
        headers,
    )

    assert_denied(
        response,
        "GENERAL_CONSENT_REQUIRED",
    )

    response = client.post(
        f"/children/{child_id}/placement",
        headers=headers,
        json=placement_body(),
    )

    assert_denied(
        response,
        "GENERAL_CONSENT_REQUIRED",
    )

    assert store.list_walks(child_id) == []

    assert store.list_attempts(child_id) == []

    # 전체 개인정보 동의 후 이용 가능
    assert accept(
        client, headers
    ).status_code == 200

    response = client.post(
        f"/children/{child_id}/placement",
        headers=headers,
        json=placement_body(),
    )

    assert response.status_code == 201

    assert start_walk(
        client,
        child_id,
        headers,
    ).status_code == 200


# ---------- 5. 기기 기록 연결 제한 ----------

def test_device_link_requires_consent(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    # 기존 호환 환경에서 저장한 기기 기록
    assert start_walk(
        client, DEVICE
    ).status_code == 200

    enable_privacy(monkeypatch)

    path = f"/children/{child_id}/link-device"

    body = {
        "device_child_id": DEVICE,
    }

    response = client.post(
        path,
        headers=headers,
        json=body,
    )

    assert_denied(
        response,
        "GENERAL_CONSENT_REQUIRED",
    )

    assert store.get_device_claim(
        DEVICE
    ) is None

    assert len(
        store.list_walks(DEVICE)
    ) == 1

    assert accept(
        client, headers
    ).status_code == 200

    response = client.post(
        path,
        headers=headers,
        json=body,
    )

    assert response.status_code == 200

    assert store.list_walks(DEVICE) == []

    assert len(
        store.list_walks(child_id)
    ) == 1


# ---------- 6. 카메라 동의 및 설정 검사 ----------

def test_mirror_camera_requires_media_consent(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    path = (
        f"/lessons/mirror/walks/{walk_id}/record"
    )

    camera_body = {
        "mode": "camera",
        "score": 80,
        "score_version": "v1",
    }

    # 환경 설정만 활성화
    update_settings(
        client,
        child_id,
        headers,
        camera_enabled=True,
    )

    response = client.post(
        path,
        headers=headers,
        json=camera_body,
    )

    assert_denied(
        response,
        "CAMERA_CONSENT_REQUIRED",
    )

    assert store.list_attempts(child_id) == []

    # 카메라 개별 동의
    assert change_consent(
        client,
        child_id,
        headers,
        "camera",
    ).status_code == 200

    response = client.post(
        path,
        headers=headers,
        json=camera_body,
    )

    assert response.status_code == 200

    # 개별 동의 철회 이후 다시 차단
    assert change_consent(
        client,
        child_id,
        headers,
        "camera",
        accepted=False,
    ).status_code == 200

    response = client.post(
        path,
        headers=headers,
        json=camera_body,
    )

    assert_denied(
        response,
        "CAMERA_CONSENT_REQUIRED",
    )

    assert len(
        store.list_attempts(child_id)
    ) == 1


# ---------- 7. 터치 대체 활동 허용 ----------

def test_touch_activity_remains_available(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    path = (
        f"/lessons/mirror/walks/{walk_id}/record"
    )

    # 카메라 측정값을 터치 기록으로 저장하지 못함
    response = client.post(
        path,
        headers=headers,
        json={
            "mode": "touch",
            "score": 90,
        },
    )

    assert_denied(
        response,
        "INVALID_MIRROR_DATA",
        status=422,
    )

    assert store.list_attempts(child_id) == []

    # 정상적인 터치 대체 활동
    response = client.post(
        path,
        headers=headers,
        json={
            "mode": "touch",
            "score": None,
            "skipped": False,
        },
    )

    assert response.status_code == 200

    assert len(
        store.list_attempts(child_id)
    ) == 1


# ---------- 8. 음성 입력 및 대체 입력 ----------

def test_story_voice_requires_microphone_consent(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    conversation_id = start_talk(
        client,
        walk_id,
        headers,
    )

    path = (
        f"/conversations/{conversation_id}/turn"
    )

    voice_body = {
        "text": "안녕",
        "input_mode": "voice",
    }

    # 마이크 동의 없는 음성 입력 차단
    response = client.post(
        path,
        headers=headers,
        json=voice_body,
    )

    assert_denied(
        response,
        "MICROPHONE_CONSENT_REQUIRED",
    )

    assert store.get_conversation(
        conversation_id
    )["turns"] == []

    # 그림 선택에 자유 입력 문장을 섞는 요청 거부
    response = client.post(
        path,
        headers=headers,
        json={
            "text": "안녕",
            "input_mode": "picture",
        },
    )

    assert_denied(
        response,
        "INVALID_INPUT_MODE",
        status=422,
    )

    # 그림 선택 응답은 계속 가능
    response = client.post(
        path,
        headers=headers,
        json={
            "choice_index": 0,
            "input_mode": "picture",
        },
    )

    assert response.status_code == 200


# ---------- 9. 전체 동의 철회 이후 학습 제한 ----------

def test_withdrawal_blocks_existing_learning(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    conversation_id = start_talk(
        client,
        walk_id,
        headers,
    )

    assert withdraw(
        client, headers
    ).status_code == 200

    requests = [
        (
            f"/lessons/emotion/walks/{walk_id}/answer",
            {
                "selected": ["기뻐요"],
                "used_hint": False,
            },
        ),
        (
            f"/lessons/mirror/walks/{walk_id}/record",
            {
                "mode": "touch",
                "score": None,
            },
        ),
        (
            f"/lessons/story/walks/{walk_id}/action",
            {
                "action_index": 0,
            },
        ),
        (
            f"/conversations/{conversation_id}/turn",
            {
                "choice_index": 0,
                "input_mode": "picture",
            },
        ),
        (
            f"/walks/{walk_id}/complete",
            None,
        ),
    ]

    for path, body in requests:

        kwargs = (
            {"json": body}
            if body is not None
            else {}
        )

        response = client.post(
            path,
            headers=headers,
            **kwargs,
        )

        assert_denied(
            response,
            "GENERAL_CONSENT_REQUIRED",
        )

    assert store.list_attempts(child_id) == []

    assert store.sticker_days(child_id) == []

    assert store.get_conversation(
        conversation_id
    )["turns"] == []

    # 기존 리포트는 조회 가능
    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
    )

    assert response.status_code == 200

    # 새로운 기록 생성 없이 기존 활동 종료 가능
    assert client.post(
        f"/conversations/{conversation_id}/end",
        headers=headers,
    ).status_code == 200

    assert client.post(
        f"/walks/{walk_id}/stop",
        headers=headers,
    ).status_code == 200


# ---------- 10. 전체 재동의 후 학습 가능 ----------

def test_learning_resumes_after_reconsent(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    assert withdraw(
        client, headers
    ).status_code == 200

    assert_denied(
        start_walk(
            client,
            child_id,
            headers,
        ),
        "GENERAL_CONSENT_REQUIRED",
    )

    assert accept(
        client, headers
    ).status_code == 200

    assert start_walk(
        client,
        child_id,
        headers,
    ).status_code == 200

    # 전체 재동의만으로 카메라 사용이
    # 자동 허용되지 않는다.
    current = store.get_guardian_by_email(
        "parent@example.com"
    )

    status = privacy.require_learning_access(
        store,
        current,
        child_id,
    )

    assert status.camera_eligible is False

    assert status.microphone_eligible is False


# ---------- 11. Azure Speech 권한 검사 ----------

def test_azure_speech_access_requires_all_conditions(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    update_settings(
        client,
        child_id,
        headers,
        microphone_enabled=True,
        voice_provider="azure",
    )

    assert change_consent(
        client,
        child_id,
        headers,
        "microphone",
    ).status_code == 200

    current = store.get_guardian_by_email(
        "parent@example.com"
    )

    with pytest.raises(HTTPException) as exc:

        privacy.require_azure_speech_access(
            store,
            current,
            child_id,
        )

    assert exc.value.status_code == 403

    assert exc.value.detail["code"] == (
        "AZURE_SPEECH_CONSENT_REQUIRED"
    )

    assert change_consent(
        client,
        child_id,
        headers,
        "azure_speech",
    ).status_code == 200

    # 최신 DB 동의 상태를 읽어 허용
    privacy.require_azure_speech_access(
        store,
        current,
        child_id,
    )

    # 마이크 철회 이후 Azure 전송도 차단
    assert change_consent(
        client,
        child_id,
        headers,
        "microphone",
        accepted=False,
    ).status_code == 200

    with pytest.raises(HTTPException) as exc:

        privacy.require_azure_speech_access(
            store,
            current,
            child_id,
        )

    assert exc.value.status_code == 403


# ---------- 12. 철회 이후에도 삭제 가능 ----------

def test_withdrawal_does_not_prevent_deletion(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    assert withdraw(
        client, headers
    ).status_code == 200

    response = client.request(
        "DELETE",
        f"/children/{child_id}",
        headers=headers,
        json={
            "password": PASSWORD,
            "confirm": True,
        },
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None

    # 보호자 계정 유지
    assert client.get(
        "/me",
        headers=headers,
    ).status_code == 200
