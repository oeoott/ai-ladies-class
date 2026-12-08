
"""아동 프로필 및 학습 환경 동시 수정 테스트."""

from .test_placement_history import env
from .test_report import guardian
from .test_guardian_integration import delete_child

from .test_child_settings import DEFAULTS


def guardian_id(store):

    return store.get_guardian_by_email(
        "parent@example.com"
    )["id"]


def get_child(store, child_id):

    return store.get_child(
        guardian_id(store),
        child_id,
    )


# ---------- 1. 조건부 업데이트 ----------

def test_child_conditional_update(env):

    client, store = env

    headers, child_id = guardian(client)

    current = get_child(
        store,
        child_id,
    )

    updated = store.update_child_if(
        guardian_id(store),
        child_id,
        expected={
            "nickname": current["nickname"],
        },
        changes={
            "nickname": "구름",
        },
    )

    assert updated is not None
    assert updated["nickname"] == "구름"

    # 오래된 값으로 다시 수정 시도
    result = store.update_child_if(
        guardian_id(store),
        child_id,
        expected={
            "nickname": current["nickname"],
        },
        changes={
            "nickname": "바다",
        },
    )

    assert result is None

    assert get_child(
        store,
        child_id,
    )["nickname"] == "구름"


# ---------- 2. 다른 보호자의 수정 차단 ----------

def test_conditional_update_checks_owner(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, other_child_id = guardian(
        client,
        "other@example.com",
    )

    other_id = store.get_guardian_by_email(
        "other@example.com"
    )["id"]

    result = store.update_child_if(
        other_id,
        child_id,
        expected={},
        changes={
            "nickname": "변경",
        },
    )

    assert result is None

    assert store.find_child(
        child_id
    )["nickname"] != "변경"


# ---------- 3. 프로필 수정 중 설정 변경 ----------

def test_profile_update_preserves_concurrent_settings(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    original = store.update_child_if

    injected = False

    def concurrent_update(
        guardian_id,
        child_id,
        expected,
        changes,
    ):

        nonlocal injected

        if not injected:

            injected = True

            # 프로필 수정 직전에
            # 다른 요청이 환경 설정을 변경
            saved = original(
                guardian_id,
                child_id,
                expected={},
                changes={
                    "learning_settings": {
                        **DEFAULTS,
                        "camera_enabled": True,
                    },
                },
            )

            assert saved is not None

        return original(
            guardian_id,
            child_id,
            expected=expected,
            changes=changes,
        )

    monkeypatch.setattr(
        store,
        "update_child_if",
        concurrent_update,
    )

    response = client.patch(
        f"/children/{child_id}",
        headers=headers,
        json={
            "nickname": "구름",
        },
    )

    assert response.status_code == 200

    child = get_child(
        store,
        child_id,
    )

    assert child["nickname"] == "구름"

    assert child[
        "learning_settings"
    ]["camera_enabled"] is True


# ---------- 4. 두 학습 환경 설정의 동시 변경 ----------

def test_concurrent_settings_changes_are_merged(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    original = store.update_child_if

    injected = False

    def concurrent_update(
        guardian_id,
        child_id,
        expected,
        changes,
    ):

        nonlocal injected

        if not injected:

            injected = True

            saved = original(
                guardian_id,
                child_id,
                expected={},
                changes={
                    "learning_settings": {
                        **DEFAULTS,
                        "microphone_enabled": True,
                    },
                },
            )

            assert saved is not None

        return original(
            guardian_id,
            child_id,
            expected=expected,
            changes=changes,
        )

    monkeypatch.setattr(
        store,
        "update_child_if",
        concurrent_update,
    )

    response = client.patch(
        f"/children/{child_id}/settings",
        headers=headers,
        json={
            "camera_enabled": True,
        },
    )

    assert response.status_code == 200

    settings = response.json()["settings"]

    # 두 요청의 변경 내용 모두 보존
    assert settings["camera_enabled"] is True

    assert settings["microphone_enabled"] is True


# ---------- 5. 삭제된 프로필 재생성 방지 ----------

def test_update_cannot_recreate_deleted_child(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    original = store.update_child_if

    injected = False

    def delete_before_update(
        guardian_id,
        child_id,
        expected,
        changes,
    ):

        nonlocal injected

        if not injected:

            injected = True

            # 수정 요청이 저장되기 직전에
            # 아동 프로필 삭제
            store.delete_child(
                guardian_id,
                child_id,
            )

        return original(
            guardian_id,
            child_id,
            expected=expected,
            changes=changes,
        )

    monkeypatch.setattr(
        store,
        "update_child_if",
        delete_before_update,
    )

    response = client.patch(
        f"/children/{child_id}",
        headers=headers,
        json={
            "nickname": "구름",
        },
    )

    assert response.status_code == 403

    # 삭제한 아동 문서가 재생성되면 안 됨
    assert store.find_child(child_id) is None


# ---------- 6. 반복 충돌 처리 ----------

def test_child_update_conflict_returns_409(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    before = get_child(
        store,
        child_id,
    )

    calls = []

    def conflict(*args, **kwargs):

        calls.append(True)

        return None

    monkeypatch.setattr(
        store,
        "update_child_if",
        conflict,
    )

    response = client.patch(
        f"/children/{child_id}",
        headers=headers,
        json={
            "nickname": "구름",
        },
    )

    assert response.status_code == 409

    assert response.json()["detail"]["code"] == (
        "CHILD_UPDATE_CONFLICT"
    )

    # 최대 3회 시도
    assert len(calls) == 3

    # 충돌 이후 기존 데이터 유지
    assert get_child(
        store,
        child_id,
    ) == before


# ---------- 7. 환경 초기화와 프로필 수정 ----------

def test_settings_reset_preserves_profile(env):

    client, store = env

    headers, child_id = guardian(client)

    response = client.patch(
        f"/children/{child_id}",
        headers=headers,
        json={
            "nickname": "구름",
        },
    )

    assert response.status_code == 200

    response = client.patch(
        f"/children/{child_id}/settings",
        headers=headers,
        json={
            "camera_enabled": True,
            "microphone_enabled": True,
            "reduced_motion": True,
            "sound_enabled": False,
        },
    )

    assert response.status_code == 200

    response = client.post(
        f"/children/{child_id}/settings/reset",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["settings"] == DEFAULTS

    child = get_child(
        store,
        child_id,
    )

    # 환경 설정만 초기화되고
    # 프로필 정보는 유지
    assert child["nickname"] == "구름"

    # 기존 삭제 API 정상 동작 확인
    response = delete_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None
