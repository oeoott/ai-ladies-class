
"""공통 인증 및 아동 데이터 접근 보안 테스트."""

from .test_placement_history import env

from .test_report import guardian

from .test_auth import PASSWORD

from .test_consent_withdrawal import (
    accept,
    withdraw,
)

from .test_privacy_enforcement import (
    enable_privacy,
    start_walk,
    open_walk,
    start_talk,
)

from .test_guardian_integration import (
    delete_child,
)


DEVICE = (
    "device-3f2b8c1e-9a4d-4e6f-"
    "8b7a-1c2d3e4f5a6b"
)


# ---------- 1. 잘못된 인증 헤더 차단 ----------

def test_invalid_authorization_headers(env):

    client, store = env

    invalid_headers = [
        "Basic abc123",
        "Bearer",
        "Bearer ",
        "",
        "invalid-token",
        "Bearer invalid-token",
    ]

    for value in invalid_headers:

        response = client.post(
            "/walks",
            headers={
                "Authorization": value,
            },
            json={
                "child_id": DEVICE,
                "topic_id": "joy",
                "level": "basic",
                "day": "2026-12-01",
            },
        )

        assert response.status_code == 401, (
            value,
            response.text,
        )

        assert response.headers.get(
            "WWW-Authenticate"
        ) == "Bearer"

    # 인증 실패 요청으로 기록이 생성되지 않아야 함
    assert store.list_walks(DEVICE) == []


# ---------- 2. 기존 비로그인 환경 호환 ----------

def test_legacy_device_access_without_header(env):

    client, store = env

    response = start_walk(
        client,
        DEVICE,
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    response = client.get(
        f"/walks/{walk_id}"
    )

    assert response.status_code == 200

    assert response.json()["child_id"] == DEVICE

    assert len(
        store.list_walks(DEVICE)
    ) == 1


# ---------- 3. 강제 적용 환경의 비로그인 접근 제한 ----------

def test_strict_privacy_blocks_anonymous_reads(
    env,
    monkeypatch,
):

    client, store = env

    # 이전 개발 환경에서 생성된 기록
    response = start_walk(
        client,
        DEVICE,
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    conversation_id = start_talk(
        client,
        walk_id,
        {},
    )

    enable_privacy(monkeypatch)

    paths = [
        f"/walks/{walk_id}",
        f"/children/{DEVICE}/placement",
        f"/children/{DEVICE}/stickers",
        f"/children/{DEVICE}/walks/today",
    ]

    for path in paths:

        response = client.get(path)

        assert response.status_code == 401, path

        assert response.json()["detail"]["code"] == (
            "LOGIN_REQUIRED"
        )

    # 비로그인 대화 종료 요청도 차단
    response = client.post(
        f"/conversations/{conversation_id}/end"
    )

    assert response.status_code == 401

    # 공개 콘텐츠는 계속 이용 가능
    assert client.get(
        "/topics"
    ).status_code == 200

    assert client.get(
        "/lessons/emotion/joy"
    ).status_code == 200


# ---------- 4. 타인 아동 기록 접근 차단 ----------

def test_cross_guardian_access_is_blocked(
    env,
    monkeypatch,
):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, other_child_id = guardian(
        client,
        "other@example.com",
    )

    assert accept(
        client, owner
    ).status_code == 200

    assert accept(
        client, other
    ).status_code == 200

    enable_privacy(monkeypatch)

    walk_id = open_walk(
        client,
        child_id,
        owner,
    )

    conversation_id = start_talk(
        client,
        walk_id,
        owner,
    )

    paths = [
        f"/walks/{walk_id}",
        f"/children/{child_id}",
        f"/children/{child_id}/stickers",
        f"/children/{child_id}/walks/today",
        f"/children/{child_id}/report",
        f"/children/{child_id}/settings",
        f"/children/{child_id}/consent/media",
    ]

    for path in paths:

        response = client.get(
            path,
            headers=other,
        )

        assert response.status_code == 403, path

    # 다른 보호자의 산책 수정 제한
    response = client.post(
        f"/walks/{walk_id}/stop",
        headers=other,
    )

    assert response.status_code == 403

    # 다른 보호자의 대화 입력 제한
    response = client.post(
        f"/conversations/{conversation_id}/turn",
        headers=other,
        json={
            "choice_index": 0,
            "input_mode": "picture",
        },
    )

    assert response.status_code == 403

    # 실제 데이터가 변경되지 않았는지 확인
    assert store.get_walk(
        walk_id
    ).status == "inProgress"

    assert store.get_conversation(
        conversation_id
    )["turns"] == []

    assert store.list_walks(
        other_child_id
    ) == []


# ---------- 5. 삭제된 아동 ID 재사용 방지 ----------

def test_deleted_child_id_cannot_be_reused(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    # 아동 삭제
    response = delete_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None

    # 기존 아동 ID를 비로그인 기록으로 재사용
    response = start_walk(
        client,
        child_id,
    )

    assert response.status_code == 401

    # 기존 보호자도 삭제된 ID로 기록 생성 불가
    response = start_walk(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 403

    # 삭제된 아동에 대한 기록 조회 제한
    response = client.get(
        f"/children/{child_id}/stickers"
    )

    assert response.status_code == 401

    response = client.get(
        f"/children/{child_id}/stickers",
        headers=headers,
    )

    assert response.status_code == 403

    assert store.list_walks(child_id) == []

    assert store.list_attempts(child_id) == []


# ---------- 6. 존재하지 않는 아동의 기기 연결 차단 ----------

def test_orphaned_device_claim_is_blocked(env):

    client, store = env

    headers, child_id = guardian(client)

    current = store.get_guardian_by_email(
        "parent@example.com"
    )

    guardian_id = current["id"]

    # 정상적으로 아동에 기기를 연결
    store.claim_device(
        DEVICE,
        guardian_id,
        child_id,
    )

    response = client.get(
        f"/children/{DEVICE}/stickers",
        headers=headers,
    )

    assert response.status_code == 200

    # 아동 프로필만 삭제된 비정상 상태를 재현한다.
    # 정상적인 아동 삭제 서비스에서는
    # 기기 연결도 함께 삭제한다.
    store.delete_child(
        guardian_id,
        child_id,
    )

    assert store.find_child(child_id) is None

    assert store.get_device_claim(
        DEVICE
    ) is not None

    # 연결한 보호자도 존재하지 않는
    # 아동의 기기 기록에 접근할 수 없음
    response = client.get(
        f"/children/{DEVICE}/stickers",
        headers=headers,
    )

    assert response.status_code == 403

    # 신규 산책 기록 생성도 제한
    response = start_walk(
        client,
        DEVICE,
        headers,
    )

    assert response.status_code == 403

    assert store.list_walks(DEVICE) == []


# ---------- 7. 개인정보 철회 후 데이터 관리 보장 ----------

def test_owner_can_manage_data_after_withdrawal(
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

    assert withdraw(
        client, headers
    ).status_code == 200

    paths = [
        f"/children/{child_id}",
        f"/children/{child_id}/settings",
        f"/children/{child_id}/stickers",
        f"/children/{child_id}/report",
        f"/walks/{walk_id}",
    ]

    # 본인 데이터 조회는 계속 가능해야 함
    for path in paths:

        response = client.get(
            path,
            headers=headers,
        )

        assert response.status_code == 200, path

    # 신규 기록 생성은 제한
    response = start_walk(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 403

    assert response.json()["detail"]["code"] == (
        "GENERAL_CONSENT_REQUIRED"
    )

    # 기존 산책 종료는 가능
    response = client.post(
        f"/walks/{walk_id}/stop",
        headers=headers,
    )

    assert response.status_code == 200

    # 아동 데이터 삭제도 가능
    response = delete_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None

    assert store.list_walks(child_id) == []

    # 보호자 계정은 유지
    assert client.get(
        "/me",
        headers=headers,
    ).status_code == 200
