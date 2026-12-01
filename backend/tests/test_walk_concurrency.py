
"""산책 상태 충돌 및 학습 진행 단계 안정성 테스트."""

import pytest

from fastapi import HTTPException

from app.services.walk_updates import (
    advance_walk_step,
    transition_walk,
)

from .test_placement_history import env

from .test_report import guardian

from .test_privacy_enforcement import open_walk


# ---------- 공통 헬퍼 ----------

def create_learning_walk(env):

    client, store = env

    headers, child_id = guardian(client)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    walk = store.get_walk(walk_id)

    assert walk is not None

    return headers, child_id, walk


# ---------- 1. 오래된 산책 객체 수정 차단 ----------

def test_stale_walk_cannot_overwrite_latest_state(env):

    client, store = env

    headers, child_id, walk = (
        create_learning_walk(env)
    )

    updated = store.update_walk_if(
        expected=walk,
        changes={
            "step": 2,
        },
    )

    assert updated is not None

    assert updated.step == 2

    # 이전 Step 0 객체를 기준으로 수정 시도
    stale = store.update_walk_if(
        expected=walk,
        changes={
            "step": 1,
        },
    )

    assert stale is None

    current = store.get_walk(
        walk.id
    )

    assert current.step == 2


# ---------- 2. 늦은 학습 응답의 진행 단계 역행 방지 ----------

def test_learning_step_never_moves_backward(env):

    client, store = env

    headers, child_id, walk = (
        create_learning_walk(env)
    )

    # 학습 2가 먼저 처리된 상황
    updated = advance_walk_step(
        store,
        walk,
        2,
    )

    assert updated.step == 2

    # 이전 산책 객체를 가진 학습 1 요청이
    # 뒤늦게 처리되는 상황
    result = advance_walk_step(
        store,
        walk,
        1,
    )

    assert result.step == 2

    current = store.get_walk(
        walk.id
    )

    assert current.step == 2


# ---------- 3. 종료된 산책 진행 단계 수정 제한 ----------

def test_closed_walk_cannot_advance_step(env):

    client, store = env

    headers, child_id, walk = (
        create_learning_walk(env)
    )

    stopped = transition_walk(
        store,
        walk,
        "stopped",
    )

    assert stopped.status == "stopped"

    with pytest.raises(HTTPException) as exc:

        advance_walk_step(
            store,
            walk,
            2,
        )

    assert exc.value.status_code == 409

    current = store.get_walk(
        walk.id
    )

    assert current.status == "stopped"

    assert current.step == 0


# ---------- 4. 완료 요청 도중 중단 요청 ----------

def test_stop_wins_over_concurrent_complete(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, walk = (
        create_learning_walk(env)
    )

    original = store.update_walk_if

    injected = False

    def concurrent_stop(
        expected,
        changes,
    ):

        nonlocal injected

        if (
            not injected
            and changes.get("status") == "completed"
        ):

            injected = True

            stopped = original(
                expected,
                {
                    "status": "stopped",
                },
            )

            assert stopped is not None

        return original(
            expected,
            changes,
        )

    monkeypatch.setattr(
        store,
        "update_walk_if",
        concurrent_stop,
    )

    response = client.post(
        f"/walks/{walk.id}/complete",
        headers=headers,
    )

    # 중단 요청이 먼저 성공했으므로 완료 불가
    assert response.status_code == 409

    assert injected is True

    current = store.get_walk(
        walk.id
    )

    assert current.status == "stopped"

    # 중단된 산책에 완료 보상이 지급되면 안 됨
    assert store.sticker_days(
        child_id
    ) == []


# ---------- 5. 중단 요청 도중 완료 요청 ----------

def test_complete_wins_over_concurrent_stop(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, walk = (
        create_learning_walk(env)
    )

    original = store.update_walk_if

    injected = False

    def concurrent_complete(
        expected,
        changes,
    ):

        nonlocal injected

        if (
            not injected
            and changes.get("status") == "stopped"
        ):

            injected = True

            completed = original(
                expected,
                {
                    "status": "completed",
                },
            )

            assert completed is not None

        return original(
            expected,
            changes,
        )

    monkeypatch.setattr(
        store,
        "update_walk_if",
        concurrent_complete,
    )

    response = client.post(
        f"/walks/{walk.id}/stop",
        headers=headers,
    )

    assert response.status_code == 409

    assert injected is True

    current = store.get_walk(
        walk.id
    )

    assert current.status == "completed"

    # 완료된 산책은 재요청으로 보상 복구 가능
    response = client.post(
        f"/walks/{walk.id}/complete",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["walk"]["status"] == (
        "completed"
    )

    assert len(
        store.sticker_days(child_id)
    ) == 1


# ---------- 6. 중복 완료 요청 및 보상 복구 ----------

def test_concurrent_complete_is_idempotent(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, walk = (
        create_learning_walk(env)
    )

    original = store.update_walk_if

    injected = False

    def concurrent_complete(
        expected,
        changes,
    ):

        nonlocal injected

        if (
            not injected
            and changes.get("status") == "completed"
        ):

            injected = True

            # 다른 요청이 먼저 완료 상태를 저장했지만
            # 아직 스티커를 저장하지 않은 상황
            result = original(
                expected,
                {
                    "status": "completed",
                },
            )

            assert result is not None

        return original(
            expected,
            changes,
        )

    monkeypatch.setattr(
        store,
        "update_walk_if",
        concurrent_complete,
    )

    first = client.post(
        f"/walks/{walk.id}/complete",
        headers=headers,
    )

    assert first.status_code == 200

    assert injected is True

    assert first.json()["walk"]["status"] == (
        "completed"
    )

    assert first.json()["sticker_given"] is True

    # 동일 완료 요청 재전송
    second = client.post(
        f"/walks/{walk.id}/complete",
        headers=headers,
    )

    assert second.status_code == 200

    assert second.json()["sticker_given"] is False

    # 동일 날짜에 스티커 한 장만 유지
    assert store.sticker_days(
        child_id
    ) == [str(walk.day)]


# ---------- 7. 삭제된 산책의 재생성 방지 ----------

def test_deleted_walk_cannot_be_recreated(env):

    client, store = env

    headers, child_id, walk = (
        create_learning_walk(env)
    )

    store.delete_child_records(
        child_id
    )

    assert store.get_walk(
        walk.id
    ) is None

    # 삭제되기 전의 산책 객체로 수정 시도
    result = store.update_walk_if(
        expected=walk,
        changes={
            "step": 2,
        },
    )

    assert result is None

    with pytest.raises(HTTPException) as exc:

        transition_walk(
            store,
            walk,
            "completed",
        )

    assert exc.value.status_code == 404

    # 삭제된 산책 문서가 다시 생성되지 않음
    assert store.get_walk(
        walk.id
    ) is None

    assert store.list_walks(
        child_id
    ) == []

    assert store.sticker_days(
        child_id
    ) == []
