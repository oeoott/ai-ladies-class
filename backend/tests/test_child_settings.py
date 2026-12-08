
"""아동별 학습 환경 설정 테스트."""

from .test_placement_history import env
from .test_report import guardian
from .test_auth import PASSWORD, CHILD


DEFAULTS = {
    "voice_enabled": True,
    "sound_enabled": True,
    "reduced_motion": False,
    "voice_provider": "device",
    "camera_enabled": False,
    "microphone_enabled": False,
}


def path(child_id):

    return f"/children/{child_id}/settings"


def get_settings(
    client,
    child_id,
    headers,
):

    response = client.get(
        path(child_id),
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["child_id"] == child_id

    return response.json()["settings"]


def patch_settings(
    client,
    child_id,
    headers,
    **changes,
):

    return client.patch(
        path(child_id),
        headers=headers,
        json=changes,
    )


# ---------- 1. 기존 프로필의 기본 설정 ----------

def test_default_learning_settings(env):

    client, store = env

    headers, child_id = guardian(client)

    settings = get_settings(
        client,
        child_id,
        headers,
    )

    assert settings == DEFAULTS

    # 기본값 조회만으로 기존 DB 문서를 변경하지 않음
    child = store.find_child(
        child_id
    )

    assert "learning_settings" not in child


# ---------- 2. 일부 설정만 수정 ----------

def test_partial_settings_update(env):

    client, store = env

    headers, child_id = guardian(client)

    response = patch_settings(
        client,
        child_id,
        headers,
        sound_enabled=False,
        reduced_motion=True,
    )

    assert response.status_code == 200

    assert response.json()["settings"] == {
        **DEFAULTS,
        "sound_enabled": False,
        "reduced_motion": True,
    }

    # 다음 요청에서는 카메라만 변경
    response = patch_settings(
        client,
        child_id,
        headers,
        camera_enabled=True,
    )

    assert response.status_code == 200

    assert response.json()["settings"] == {
        **DEFAULTS,
        "sound_enabled": False,
        "reduced_motion": True,
        "camera_enabled": True,
    }


# ---------- 3. 재로그인 이후 설정 유지 ----------

def test_settings_persist_after_login(env):

    client, store = env

    headers, child_id = guardian(client)

    response = patch_settings(
        client,
        child_id,
        headers,
        voice_provider="azure",
        microphone_enabled=True,
    )

    assert response.status_code == 200

    login = client.post(
        "/auth/login",
        json={
            "email": "parent@example.com",
            "password": PASSWORD,
        },
    )

    assert login.status_code == 200

    new_headers = {
        "Authorization": (
            f"Bearer {login.json()['token']}"
        ),
    }

    settings = get_settings(
        client,
        child_id,
        new_headers,
    )

    assert settings == {
        **DEFAULTS,
        "voice_provider": "azure",
        "microphone_enabled": True,
    }

    saved = store.find_child(
        child_id
    )

    assert saved["learning_settings"] == settings


# ---------- 4. 잘못된 입력 검증 ----------

def test_invalid_learning_settings(env):

    client, store = env

    headers, child_id = guardian(client)

    invalid_bodies = [
        {"voice_enabled": "true"},
        {"sound_enabled": 1},
        {"reduced_motion": "false"},
        {"camera_enabled": None},
        {"microphone_enabled": 0},
        {"voice_provider": "unknown"},
        {"voice_provider": None},
        {"unknown_setting": True},
        {"consent": True},
        {"landmarks": [[0.1, 0.2]]},
    ]

    for body in invalid_bodies:

        response = client.patch(
            path(child_id),
            headers=headers,
            json=body,
        )

        assert response.status_code == 422, body

    # 잘못된 요청으로 설정이 변경되지 않음
    assert get_settings(
        client,
        child_id,
        headers,
    ) == DEFAULTS


# ---------- 5. 보호자 접근 권한 ----------

def test_settings_require_owner(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    # 조회 권한
    assert client.get(
        path(child_id)
    ).status_code == 401

    assert client.get(
        path(child_id),
        headers=other,
    ).status_code == 403

    # 수정 권한
    assert client.patch(
        path(child_id),
        json={
            "camera_enabled": True,
        },
    ).status_code == 401

    assert client.patch(
        path(child_id),
        headers=other,
        json={
            "camera_enabled": True,
        },
    ).status_code == 403

    # 초기화 권한
    assert client.post(
        f"{path(child_id)}/reset"
    ).status_code == 401

    assert client.post(
        f"{path(child_id)}/reset",
        headers=other,
    ).status_code == 403

    # 실제 소유자의 설정은 변경되지 않음
    assert get_settings(
        client,
        child_id,
        owner,
    ) == DEFAULTS


# ---------- 6. 다른 아동과 설정 격리 ----------

def test_learning_settings_are_isolated(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, other_child_id = guardian(
        client,
        "other@example.com",
    )

    response = patch_settings(
        client,
        child_id,
        owner,
        voice_enabled=False,
        reduced_motion=True,
    )

    assert response.status_code == 200

    assert get_settings(
        client,
        child_id,
        owner,
    )["reduced_motion"] is True

    assert get_settings(
        client,
        other_child_id,
        other,
    ) == DEFAULTS


# ---------- 7. 설정 초기화 ----------

def test_reset_learning_settings(env):

    client, store = env

    headers, child_id = guardian(client)

    response = patch_settings(
        client,
        child_id,
        headers,
        voice_enabled=False,
        sound_enabled=False,
        reduced_motion=True,
        voice_provider="azure",
        camera_enabled=True,
        microphone_enabled=True,
    )

    assert response.status_code == 200

    response = client.post(
        f"{path(child_id)}/reset",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["settings"] == DEFAULTS

    assert get_settings(
        client,
        child_id,
        headers,
    ) == DEFAULTS

    # 초기화 요청을 반복해도 동일한 결과
    response = client.post(
        f"{path(child_id)}/reset",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["settings"] == DEFAULTS


# ---------- 8. 기존 프로필 수정과 설정 호환 ----------

def test_profile_and_settings_are_preserved(env):

    client, store = env

    headers, child_id = guardian(client)

    response = patch_settings(
        client,
        child_id,
        headers,
        reduced_motion=True,
        sound_enabled=False,
    )

    assert response.status_code == 200

    # 기존 프로필 수정
    response = client.patch(
        f"/children/{child_id}",
        headers=headers,
        json={
            "nickname": "보리",
            "character": "bear",
        },
    )

    assert response.status_code == 200

    assert response.json()["nickname"] == "보리"

    assert response.json()["character"] == "bear"

    # 기존 ChildOut 응답 구조 유지
    assert set(response.json()) == {
        "id",
        "nickname",
        "birth_year",
        "character",
    }

    # 프로필을 수정해도 환경 설정 유지
    settings = get_settings(
        client,
        child_id,
        headers,
    )

    assert settings["reduced_motion"] is True

    assert settings["sound_enabled"] is False

    # 환경 설정을 수정해도 프로필 유지
    response = patch_settings(
        client,
        child_id,
        headers,
        voice_enabled=False,
    )

    assert response.status_code == 200

    profile = store.find_child(
        child_id
    )

    assert profile["nickname"] == "보리"

    assert profile["character"] == "bear"


# ---------- 9. 이전 일부 설정 및 빈 요청 ----------

def test_legacy_partial_settings_and_empty_patch(env):

    client, store = env

    headers, child_id = guardian(client)

    child = store.find_child(
        child_id
    )

    # 이전 버전에서 일부 설정만 저장된 경우
    child["learning_settings"] = {
        "sound_enabled": False,
    }

    store.save_child(child)

    expected = {
        **DEFAULTS,
        "sound_enabled": False,
    }

    assert get_settings(
        client,
        child_id,
        headers,
    ) == expected

    response = client.patch(
        path(child_id),
        headers=headers,
        json={},
    )

    assert response.status_code == 200

    assert response.json()["settings"] == expected


# ---------- 10. 아동 삭제 후 설정 초기화 ----------

def test_deleted_child_settings_are_not_inherited(env):

    client, store = env

    headers, child_id = guardian(client)

    response = patch_settings(
        client,
        child_id,
        headers,
        voice_enabled=False,
        camera_enabled=True,
        microphone_enabled=True,
    )

    assert response.status_code == 200

    # Phase 9-A의 아동 삭제 API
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

    assert store.find_child(
        child_id
    ) is None

    # 삭제한 아동 설정 접근 불가
    assert client.get(
        path(child_id),
        headers=headers,
    ).status_code == 403

    # 새로운 아동 프로필 생성
    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert response.status_code == 201

    new_child_id = response.json()["id"]

    assert new_child_id != child_id

    # 이전 아동 설정이 상속되지 않음
    assert get_settings(
        client,
        new_child_id,
        headers,
    ) == DEFAULTS
