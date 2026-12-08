
"""아동 프로필 상세 조회 및 개별 삭제 테스트."""

from datetime import date

import pytest

from app.services.child_management import (
    ChildDeleteConflict,
    delete_child_profile,
)

from .test_placement_history import env
from .test_report import guardian
from .test_auth import PASSWORD, CHILD


DAY = date(2026, 12, 1)

DEVICE = (
    "device-3f2b8c1e-9a4d-4e6f-"
    "8b7a-1c2d3e4f5a6b"
)


def remove_child(
    client,
    child_id,
    headers=None,
    password=PASSWORD,
    confirm=True,
):

    return client.request(
        "DELETE",
        f"/children/{child_id}",
        headers=headers or {},
        json={
            "password": password,
            "confirm": confirm,
        },
    )


def seed_records(store, child_id):
    """아동에 연결된 전체 학습 기록을 생성한다."""

    walk = store.create_walk(
        child_id=child_id,
        topic_id="joy",
        level="basic",
        day=DAY,
        review=False,
    )

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
    )

    store.add_attempt(
        walk,
        "mirror",
        mode="touch",
        score=None,
    )

    store.add_attempt(
        walk,
        "story_action",
        action_index=0,
    )

    store.add_placement(
        child_id,
        answers=[],
        level="basic",
    )

    conversation = store.create_conversation(
        walk
    )

    store.give_sticker(
        child_id,
        DAY,
    )

    return walk, conversation


def assert_records_deleted(
    store,
    child_id,
):

    assert store.list_walks(child_id) == []

    assert store.list_attempts(child_id) == []

    assert store.list_conversations(child_id) == []

    assert store.sticker_days(child_id) == []

    assert store.latest_placement(child_id) is None


# ---------- 1. 아동 프로필 상세 조회 ----------

def test_get_child_profile(env):

    client, store = env

    headers, child_id = guardian(client)

    response = client.get(
        f"/children/{child_id}",
        headers=headers,
    )

    assert response.status_code == 200

    child = response.json()

    assert child["id"] == child_id

    assert set(child) == {
        "id",
        "nickname",
        "birth_year",
        "character",
    }

    assert "guardian_id" not in child


# ---------- 2. 보호자 접근 권한 ----------

def test_child_management_requires_owner(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    seed_records(
        store,
        child_id,
    )

    path = f"/children/{child_id}"

    assert client.get(path).status_code == 401

    assert client.get(
        path,
        headers=other,
    ).status_code == 403

    assert remove_child(
        client,
        child_id,
    ).status_code == 401

    assert remove_child(
        client,
        child_id,
        other,
    ).status_code == 403

    assert client.get(
        path,
        headers=owner,
    ).status_code == 200

    assert len(
        store.list_walks(child_id)
    ) == 1


# ---------- 3. 비밀번호 및 삭제 동의 검증 ----------

def test_delete_requires_password_and_confirmation(env):

    client, store = env

    headers, child_id = guardian(client)

    seed_records(
        store,
        child_id,
    )

    wrong = remove_child(
        client,
        child_id,
        headers,
        password="wrong-password",
    )

    assert wrong.status_code == 403

    unconfirmed = remove_child(
        client,
        child_id,
        headers,
        confirm=False,
    )

    assert unconfirmed.status_code == 400

    invalid = remove_child(
        client,
        child_id,
        headers,
        confirm="true",
    )

    assert invalid.status_code == 422

    assert client.get(
        f"/children/{child_id}",
        headers=headers,
    ).status_code == 200

    assert len(
        store.list_walks(child_id)
    ) == 1


# ---------- 4. 비밀번호 시도 횟수 제한 ----------

def test_child_delete_password_rate_limit(env):

    client, store = env

    headers, child_id = guardian(client)

    for _ in range(5):

        response = remove_child(
            client,
            child_id,
            headers,
            password="wrong-password",
        )

        assert response.status_code == 403

    response = remove_child(
        client,
        child_id,
        headers,
        password=PASSWORD,
    )

    assert response.status_code == 429

    assert "Retry-After" in response.headers

    # 제한에 걸려도 아동 프로필은 유지
    assert client.get(
        f"/children/{child_id}",
        headers=headers,
    ).status_code == 200


# ---------- 5. 아동 관련 전체 기록 삭제 ----------

def test_delete_child_cascades_learning_records(env):

    client, store = env

    headers, child_id = guardian(client)

    walk, conversation = seed_records(
        store,
        child_id,
    )

    response = remove_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "child_id": child_id,
        "deleted": {
            "children": 1,
            "walks": 1,
            "attempts": 4,
            "conversations": 1,
            "stickers": 1,
            "device_links": 0,
        },
    }

    assert store.find_child(child_id) is None

    assert_records_deleted(
        store,
        child_id,
    )

    assert store.get_walk(
        walk.id
    ) is None

    assert store.get_conversation(
        conversation["id"]
    ) is None

    # 삭제된 아동 리포트 접근 불가
    for suffix in (
        "",
        "/trends",
        "/lifetime",
    ):

        response = client.get(
            f"/children/{child_id}/report{suffix}",
            headers=headers,
        )

        assert response.status_code == 403


# ---------- 6. 보호자 계정 유지 및 재생성 ----------

def test_guardian_remains_and_can_create_new_child(env):

    client, store = env

    headers, child_id = guardian(client)

    seed_records(
        store,
        child_id,
    )

    me_before = client.get(
        "/me",
        headers=headers,
    ).json()

    assert remove_child(
        client,
        child_id,
        headers,
    ).status_code == 200

    assert client.get(
        "/me",
        headers=headers,
    ).json() == me_before

    assert client.get(
        "/children",
        headers=headers,
    ).json() == []

    # 동일 보호자 계정으로 새 프로필 생성
    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert response.status_code == 201

    new_child_id = response.json()["id"]

    assert new_child_id != child_id

    assert_records_deleted(
        store,
        new_child_id,
    )

    # 이전 삭제 요청 반복 시 새 프로필은 영향 없음
    assert remove_child(
        client,
        child_id,
        headers,
    ).status_code == 403

    assert store.find_child(
        new_child_id
    ) is not None


# ---------- 7. 기기 및 리포트 이메일 정보 삭제 ----------

def test_delete_child_clears_devices_and_email_data(env):

    client, store = env

    headers, child_id = guardian(client)

    guardian_record = store.get_guardian_by_email(
        "parent@example.com"
    )

    guardian_id = guardian_record["id"]

    seed_records(
        store,
        child_id,
    )

    # 연결 처리 중 실패했을 때 남아 있을 수 있는
    # 기기 쪽 잔여 기록 생성
    seed_records(
        store,
        DEVICE,
    )

    store.claim_device(
        DEVICE,
        guardian_id,
        child_id,
    )

    settings = {
        "child_id": child_id,
        "enabled": True,
        "frequency": "weekly",
        "updated_at": "2026-12-01T00:00:00Z",
    }

    history = [
        {
            "id": "send-1",
            "child_id": child_id,
            "status": "sent",
        },
        {
            "id": "send-2",
            "child_id": DEVICE,
            "status": "sent",
        },
    ]

    claims = {
        f"{child_id}:weekly": "2026-11-29",
        f"{child_id}:monthly": "2026-11-30",
        f"{DEVICE}:weekly": "2026-11-29",
    }

    fields = (
        "report_email_settings",
        "report_email_history",
        "report_email_auto_claims",
    )

    assert store.update_guardian_if(
        guardian_id,
        expected={
            field: guardian_record.get(field)
            for field in fields
        },
        changes={
            "report_email_settings": settings,
            "report_email_history": history,
            "report_email_auto_claims": claims,
        },
    )

    response = remove_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    deleted = response.json()["deleted"]

    assert deleted["walks"] == 2

    assert deleted["attempts"] == 8

    assert deleted["conversations"] == 2

    assert deleted["stickers"] == 2

    assert deleted["device_links"] == 1

    assert_records_deleted(store, child_id)

    assert_records_deleted(store, DEVICE)

    assert store.get_device_claim(
        DEVICE
    ) is None

    current = store.get_guardian(
        guardian_id
    )

    assert current is not None

    assert current.get(
        "report_email_settings"
    ) is None

    assert current.get(
        "report_email_history"
    ) == []

    assert current.get(
        "report_email_auto_claims"
    ) == {}

    # 보호자 계정 정보 유지
    assert current["password_hash"] == (
        guardian_record["password_hash"]
    )

    assert current["email"] == (
        guardian_record["email"]
    )


# ---------- 8. 다른 아동 데이터 격리 ----------

def test_delete_does_not_affect_other_family(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, other_child_id = guardian(
        client,
        "other@example.com",
    )

    seed_records(
        store,
        child_id,
    )

    seed_records(
        store,
        other_child_id,
    )

    assert remove_child(
        client,
        child_id,
        owner,
    ).status_code == 200

    assert_records_deleted(
        store,
        child_id,
    )

    assert store.find_child(
        other_child_id
    ) is not None

    assert len(
        store.list_walks(other_child_id)
    ) == 1

    assert len(
        store.list_attempts(other_child_id)
    ) == 4

    assert len(
        store.list_conversations(other_child_id)
    ) == 1

    assert store.sticker_days(
        other_child_id
    ) == [DAY.isoformat()]

    assert client.get(
        "/me",
        headers=other,
    ).status_code == 200


# ---------- 9. 중간 삭제 실패 이후 재시도 ----------

def test_partial_delete_can_be_retried(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    guardian_record = store.get_guardian_by_email(
        "parent@example.com"
    )

    seed_records(
        store,
        child_id,
    )

    seed_records(
        store,
        DEVICE,
    )

    store.claim_device(
        DEVICE,
        guardian_record["id"],
        child_id,
    )

    original_delete = store.delete_child_records

    def fail_on_device(target_child_id):

        if target_child_id == DEVICE:
            raise RuntimeError(
                "temporary storage failure"
            )

        return original_delete(
            target_child_id
        )

    monkeypatch.setattr(
        store,
        "delete_child_records",
        fail_on_device,
    )

    with pytest.raises(RuntimeError):

        delete_child_profile(
            store,
            guardian_record,
            child_id,
        )

    # 중간 실패 시 프로필 및 기기 연결 유지
    assert store.find_child(
        child_id
    ) is not None

    assert store.get_device_claim(
        DEVICE
    ) is not None

    # 장애 복구
    monkeypatch.setattr(
        store,
        "delete_child_records",
        original_delete,
    )

    response = remove_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    assert_records_deleted(store, child_id)

    assert_records_deleted(store, DEVICE)

    assert store.find_child(
        child_id
    ) is None


# ---------- 10. 이메일 설정 변경 충돌 ----------

def test_email_cleanup_conflict_preserves_child(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    guardian_record = store.get_guardian_by_email(
        "parent@example.com"
    )

    guardian_id = guardian_record["id"]

    seed_records(
        store,
        child_id,
    )

    assert store.update_guardian_if(
        guardian_id,
        expected={
            "report_email_settings":
                guardian_record.get(
                    "report_email_settings"
                ),
        },
        changes={
            "report_email_settings": {
                "child_id": child_id,
                "enabled": True,
                "frequency": "weekly",
            },
        },
    )

    monkeypatch.setattr(
        store,
        "update_guardian_if",
        lambda *args, **kwargs: False,
    )

    response = remove_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 409

    # 이메일 설정 정리에 실패하면
    # 학습 기록 삭제를 시작하지 않는다.
    assert store.find_child(
        child_id
    ) is not None

    assert len(
        store.list_walks(child_id)
    ) == 1
