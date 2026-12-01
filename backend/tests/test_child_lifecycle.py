
"""아동 삭제 상태 및 학습 접근 제한 테스트."""

from app.services.child_lifecycle import (
    mark_child_deleting,
)

from .test_placement_history import env

from .test_account_security_integration import (
    signup,
    create_child,
    delete_child,
    delete_account,
)

from .test_privacy_enforcement import (
    open_walk,
    start_walk,
    start_talk,
)


DEVICE = (
    "device-3f2b8c1e-9a4d-4e6f-"
    "8b7a-1c2d3e4f5a6b"
)


def setup_child(env):

    client, store = env

    headers, guardian_id = signup(client)

    child_id = create_child(
        client,
        headers,
    )

    return headers, guardian_id, child_id


def assert_deleting(response):

    assert response.status_code == 409, response.text

    assert response.json()["detail"]["code"] == (
        "CHILD_DELETION_IN_PROGRESS"
    )


# ---------- 1. 삭제 상태 전환 및 재시도 ----------

def test_mark_child_deleting_is_idempotent(env):

    client, store = env

    headers, guardian_id, child_id = setup_child(env)

    first = mark_child_deleting(
        store,
        guardian_id,
        child_id,
    )

    assert first["deleting"] is True

    second = mark_child_deleting(
        store,
        guardian_id,
        child_id,
    )

    assert first == second

    # 삭제 진행 상태에서도 실제 삭제 가능
    response = delete_child(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None


# ---------- 2. 신규 학습 및 기존 세션 접근 차단 ----------

def test_deleting_child_blocks_learning(env):

    client, store = env

    headers, guardian_id, child_id = setup_child(env)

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

    mark_child_deleting(
        store,
        guardian_id,
        child_id,
    )

    response = start_walk(
        client,
        child_id,
        headers,
    )

    assert_deleting(response)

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

        assert_deleting(response)

    assert len(store.list_walks(child_id)) == 1

    assert store.list_attempts(child_id) == []

    assert store.sticker_days(child_id) == []

    assert store.get_conversation(
        conversation_id
    )["turns"] == []


# ---------- 3. 프로필 및 설정 변경 차단 ----------

def test_deleting_child_blocks_profile_updates(env):

    client, store = env

    headers, guardian_id, child_id = setup_child(env)

    mark_child_deleting(
        store,
        guardian_id,
        child_id,
    )

    response = client.patch(
        f"/children/{child_id}",
        headers=headers,
        json={
            "nickname": "새별명",
        },
    )

    assert_deleting(response)

    response = client.patch(
        f"/children/{child_id}/settings",
        headers=headers,
        json={
            "camera_enabled": True,
        },
    )

    assert_deleting(response)

    response = client.post(
        f"/children/{child_id}/settings/reset",
        headers=headers,
    )

    assert_deleting(response)


# ---------- 4. 신규 기기 연결 차단 ----------

def test_deleting_child_blocks_device_link(env):

    client, store = env

    headers, guardian_id, child_id = setup_child(env)

    mark_child_deleting(
        store,
        guardian_id,
        child_id,
    )

    response = client.post(
        f"/children/{child_id}/link-device",
        headers=headers,
        json={
            "device_child_id": DEVICE,
        },
    )

    assert_deleting(response)

    assert store.get_device_claim(
        DEVICE
    ) is None


# ---------- 5. 삭제 실패 후 재시도 ----------

def test_deletion_failure_preserves_deleting_state(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id, child_id = setup_child(env)

    open_walk(
        client,
        child_id,
        headers,
    )

    def fail(*args, **kwargs):

        raise RuntimeError(
            "Simulated deletion failure"
        )

    with monkeypatch.context() as patch:

        patch.setattr(
            store,
            "delete_child_records",
            fail,
        )

        try:

            response = delete_child(
                client,
                headers,
                child_id,
            )

            assert response.status_code == 500

        except RuntimeError as exc:

            assert str(exc) == (
                "Simulated deletion failure"
            )

    # 삭제 실패 이후에도 삭제 진행 상태 유지
    current = store.get_child(
        guardian_id,
        child_id,
    )

    assert current is not None

    assert current["deleting"] is True

    response = start_walk(
        client,
        child_id,
        headers,
    )

    assert_deleting(response)

    # 저장소 복구 이후 삭제 재시도
    response = delete_child(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None

    assert store.list_walks(child_id) == []

    assert store.list_attempts(child_id) == []


# ---------- 6. 삭제 진행 상태에서 회원탈퇴 ----------

def test_account_deletion_can_resume_child_deletion(env):

    client, store = env

    headers, guardian_id, child_id = setup_child(env)

    mark_child_deleting(
        store,
        guardian_id,
        child_id,
    )

    response = delete_account(
        client,
        headers,
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None

    assert store.get_guardian(
        guardian_id
    ) is None
