
"""아동별 개별 개인정보 처리 동의 테스트."""

from app.services import media_consent

from .test_placement_history import env
from .test_report import guardian
from .test_auth import PASSWORD, CHILD

from .test_consent_withdrawal import (
    accept,
    withdraw,
)


VERSION = media_consent.CURRENT_VERSION


def path(child_id):

    return f"/children/{child_id}/consent/media"


def get_status(
    client,
    child_id,
    headers,
):

    response = client.get(
        path(child_id),
        headers=headers,
    )

    assert response.status_code == 200

    return response.json()


def change_consent(
    client,
    child_id,
    headers,
    scope,
    accepted=True,
    version=VERSION,
):

    return client.put(
        f"{path(child_id)}/{scope}",
        headers=headers,
        json={
            "version": version,
            "accepted": accepted,
        },
    )


def get_history(
    client,
    child_id,
    headers,
):

    response = client.get(
        f"{path(child_id)}/history",
        headers=headers,
    )

    assert response.status_code == 200

    return response.json()


def update_settings(
    client,
    child_id,
    headers,
    **settings,
):

    response = client.patch(
        f"/children/{child_id}/settings",
        headers=headers,
        json=settings,
    )

    assert response.status_code == 200

    return response.json()


# ---------- 1. 기본 미동의 상태 ----------

def test_default_media_consent(env):

    client, store = env

    headers, child_id = guardian(client)

    status = get_status(
        client,
        child_id,
        headers,
    )

    assert status == {
        "child_id": child_id,
        "version": VERSION,
        "general_accepted": False,

        "camera": False,
        "microphone": False,
        "azure_speech": False,

        "camera_eligible": False,
        "microphone_eligible": False,
        "azure_speech_eligible": False,
    }

    assert get_history(
        client,
        child_id,
        headers,
    )["total"] == 0


# ---------- 2. 전체 개인정보 동의 필요 ----------

def test_media_requires_general_consent(env):

    client, store = env

    headers, child_id = guardian(client)

    for scope in (
        "camera",
        "microphone",
        "azure_speech",
    ):

        response = change_consent(
            client,
            child_id,
            headers,
            scope,
        )

        assert response.status_code == 403

    assert accept(
        client,
        headers,
    ).status_code == 200

    response = change_consent(
        client,
        child_id,
        headers,
        "camera",
    )

    assert response.status_code == 200

    assert response.json()["camera"] is True


# ---------- 3. 개별 동의 및 환경 설정 분리 ----------

def test_camera_consent_and_settings_are_separate(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    update_settings(
        client,
        child_id,
        headers,
        camera_enabled=True,
    )

    status = get_status(
        client,
        child_id,
        headers,
    )

    # 설정을 켜도 동의하지 않았다면 사용 조건 미충족
    assert status["camera"] is False

    assert status["camera_eligible"] is False

    response = change_consent(
        client,
        child_id,
        headers,
        "camera",
    )

    assert response.status_code == 200

    assert response.json()["camera"] is True

    assert response.json()["camera_eligible"] is True

    # 카메라 동의는 마이크 동의로 확대되지 않음
    assert response.json()["microphone"] is False

    update_settings(
        client,
        child_id,
        headers,
        camera_enabled=False,
    )

    status = get_status(
        client,
        child_id,
        headers,
    )

    # 설정을 꺼도 동의 기록 자체는 유지
    assert status["camera"] is True

    assert status["camera_eligible"] is False


# ---------- 4. Azure 음성 전송 별도 동의 ----------

def test_azure_speech_requires_separate_consent(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    update_settings(
        client,
        child_id,
        headers,
        microphone_enabled=True,
        voice_provider="azure",
    )

    response = change_consent(
        client,
        child_id,
        headers,
        "microphone",
    )

    assert response.status_code == 200

    status = response.json()

    assert status["microphone_eligible"] is True

    assert status["azure_speech_eligible"] is False

    response = change_consent(
        client,
        child_id,
        headers,
        "azure_speech",
    )

    assert response.status_code == 200

    assert response.json()[
        "azure_speech_eligible"
    ] is True

    # 기기 음성으로 변경
    update_settings(
        client,
        child_id,
        headers,
        voice_provider="device",
    )

    status = get_status(
        client,
        child_id,
        headers,
    )

    assert status["azure_speech"] is True

    assert status["azure_speech_eligible"] is False


# ---------- 5. 개별 동의 철회 및 재동의 ----------

def test_media_withdrawal_and_reacceptance(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    for scope in (
        "camera",
        "microphone",
        "azure_speech",
    ):

        assert change_consent(
            client,
            child_id,
            headers,
            scope,
        ).status_code == 200

    update_settings(
        client,
        child_id,
        headers,
        camera_enabled=True,
        microphone_enabled=True,
        voice_provider="azure",
    )

    response = change_consent(
        client,
        child_id,
        headers,
        "microphone",
        accepted=False,
    )

    assert response.status_code == 200

    status = response.json()

    assert status["microphone"] is False

    assert status["microphone_eligible"] is False

    assert status["azure_speech_eligible"] is False

    # 마이크 철회는 카메라 동의에 영향 없음
    assert status["camera_eligible"] is True

    response = change_consent(
        client,
        child_id,
        headers,
        "microphone",
    )

    assert response.status_code == 200

    assert response.json()[
        "microphone_eligible"
    ] is True

    records = get_history(
        client,
        child_id,
        headers,
    )

    assert records["total"] == 5


# ---------- 6. 전체 철회 및 재동의 ----------

def test_general_withdrawal_invalidates_media_consent(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    for scope in (
        "camera",
        "microphone",
        "azure_speech",
    ):

        assert change_consent(
            client,
            child_id,
            headers,
            scope,
        ).status_code == 200

    assert withdraw(
        client, headers
    ).status_code == 200

    status = get_status(
        client,
        child_id,
        headers,
    )

    assert status["general_accepted"] is False

    assert status["camera"] is False
    assert status["microphone"] is False
    assert status["azure_speech"] is False

    # 전체 개인정보에 다시 동의
    assert accept(
        client, headers
    ).status_code == 200

    status = get_status(
        client,
        child_id,
        headers,
    )

    assert status["general_accepted"] is True

    # 이전 개별 동의가 자동 복구되면 안 됨
    assert status["camera"] is False
    assert status["microphone"] is False
    assert status["azure_speech"] is False

    # 과거 동의 이력은 유지
    assert get_history(
        client,
        child_id,
        headers,
    )["total"] == 3

    # 새로운 개별 동의 가능
    assert change_consent(
        client,
        child_id,
        headers,
        "camera",
    ).status_code == 200

    assert get_history(
        client,
        child_id,
        headers,
    )["total"] == 4


# ---------- 7. 중복 동의 및 철회 방지 ----------

def test_repeated_media_consent_is_idempotent(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    for _ in range(3):

        assert change_consent(
            client,
            child_id,
            headers,
            "camera",
        ).status_code == 200

    assert get_history(
        client,
        child_id,
        headers,
    )["total"] == 1

    for _ in range(3):

        assert change_consent(
            client,
            child_id,
            headers,
            "camera",
            accepted=False,
        ).status_code == 200

    records = get_history(
        client,
        child_id,
        headers,
    )

    assert records["total"] == 2

    assert [
        item["accepted"]
        for item in records["items"]
    ] == [
        False,
        True,
    ]


# ---------- 8. 입력 검증 및 접근 권한 ----------

def test_media_consent_validation_and_access(env):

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

    assert client.get(
        path(child_id)
    ).status_code == 401

    assert client.get(
        path(child_id),
        headers=other,
    ).status_code == 403

    assert change_consent(
        client,
        child_id,
        other,
        "camera",
    ).status_code == 403

    assert client.get(
        f"{path(child_id)}/history",
        headers=other,
    ).status_code == 403

    # 지원하지 않는 동의 종류
    assert change_consent(
        client,
        child_id,
        owner,
        "unknown",
    ).status_code == 422

    # 이전 동의 버전
    assert change_consent(
        client,
        child_id,
        owner,
        "camera",
        version="old-version",
    ).status_code == 409

    # 문자열 Boolean 거부
    assert change_consent(
        client,
        child_id,
        owner,
        "camera",
        accepted="true",
    ).status_code == 422

    assert change_consent(
        client,
        child_id,
        owner,
        "camera",
    ).status_code == 200

    assert get_history(
        client,
        other_child_id,
        other,
    )["total"] == 0


# ---------- 9. 아동 삭제 시 동의 기록 삭제 ----------

def test_child_deletion_clears_media_consent(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    assert change_consent(
        client,
        child_id,
        headers,
        "camera",
    ).status_code == 200

    assert change_consent(
        client,
        child_id,
        headers,
        "microphone",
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

    current = store.get_guardian_by_email(
        "parent@example.com"
    )

    assert current is not None

    assert current.get(
        "media_consent_records"
    ) == []

    # 새 아동 프로필에는 개별 동의가 상속되지 않음
    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert response.status_code == 201

    new_child_id = response.json()["id"]

    status = get_status(
        client,
        new_child_id,
        headers,
    )

    assert status["general_accepted"] is True

    assert status["camera"] is False

    assert status["microphone"] is False

    assert status["azure_speech"] is False


# ---------- 10. 동의 상태 업데이트 충돌 ----------

def test_media_consent_update_conflict(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    monkeypatch.setattr(
        store,
        "update_guardian_if",
        lambda *args, **kwargs: False,
    )

    response = change_consent(
        client,
        child_id,
        headers,
        "camera",
    )

    assert response.status_code == 409

    status = get_status(
        client,
        child_id,
        headers,
    )

    assert status["camera"] is False

    assert get_history(
        client,
        child_id,
        headers,
    )["total"] == 0
