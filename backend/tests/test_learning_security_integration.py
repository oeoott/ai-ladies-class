
"""학습 세션 및 보상 안정성 통합 테스트."""

from dataclasses import replace

from app import config

from app.content import emotions

from app.services.child_lifecycle import (
    mark_child_deleting,
)

from .test_placement_history import env

from .test_account_security_integration import (
    signup,
    create_child,
    delete_child,
)

from .test_consent_withdrawal import (
    accept,
    withdraw,
)

from .test_privacy_enforcement import (
    open_walk,
    start_talk,
)


DAY = "2026-12-01"


# ---------- 공통 헬퍼 ----------

def setup_family(env, monkeypatch):

    client, store = env

    headers, guardian_id = signup(client)

    assert accept(
        client,
        headers,
    ).status_code == 200

    child_id = create_child(
        client,
        headers,
    )

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            privacy_consent_required=True,
            learning_completion_required=True,
        ),
    )

    return headers, guardian_id, child_id


def keyed(headers, key):

    return {
        **headers,
        "Idempotency-Key": key,
    }


def start_learning(
    client,
    headers,
    child_id,
    key,
    review=False,
):

    return client.post(
        "/walks",
        headers=keyed(headers, key),
        json={
            "child_id": child_id,
            "topic_id": "joy",
            "level": "basic",
            "day": DAY,
            "review": review,
        },
    )


def complete_activities(
    client,
    headers,
    walk_id,
    key="learning",
):
    """학습 1·2·3을 모두 수행한다."""

    # 학습 1: 감정 탐색
    response = client.post(
        f"/lessons/emotion/walks/{walk_id}/answer",
        headers=keyed(
            headers,
            f"{key}-emotion",
        ),
        json={
            "selected": [
                emotions()["joy"]["word"],
            ],
            "used_hint": False,
        },
    )

    assert response.status_code == 200, response.text

    assert response.json()["correct"] is True

    # 학습 2: 터치 대체 활동
    response = client.post(
        f"/lessons/mirror/walks/{walk_id}/record",
        headers=keyed(
            headers,
            f"{key}-mirror",
        ),
        json={
            "mode": "touch",
        },
    )

    assert response.status_code == 200, response.text

    # 학습 3: 동화 행동 선택
    response = client.post(
        f"/lessons/story/walks/{walk_id}/action",
        headers=keyed(
            headers,
            f"{key}-story",
        ),
        json={
            "action_index": 0,
        },
    )

    assert response.status_code == 200, response.text

    conversation_id = start_talk(
        client,
        walk_id,
        headers,
    )

    response = client.post(
        f"/conversations/{conversation_id}/turn",
        headers=headers,
        json={
            "choice_index": 0,
            "input_mode": "picture",
        },
    )

    assert response.status_code == 200, response.text

    response = client.post(
        f"/conversations/{conversation_id}/end",
        headers=headers,
    )

    assert response.status_code == 200

    # 모든 학습 완료 확인
    response = client.get(
        f"/walks/{walk_id}/progress",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["ready_to_complete"] is True

    return conversation_id


def complete_walk(client, headers, walk_id):

    return client.post(
        f"/walks/{walk_id}/complete",
        headers=headers,
    )


# ---------- 1. 학습 전체 흐름 및 중복 보상 방지 ----------

def test_learning_lifecycle_is_idempotent(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id, child_id = setup_family(
        env,
        monkeypatch,
    )

    first = start_learning(
        client,
        headers,
        child_id,
        "walk-001",
    )

    second = start_learning(
        client,
        headers,
        child_id,
        "walk-001",
    )

    assert first.status_code == 200
    assert second.status_code == 200

    walk_id = first.json()["id"]

    assert second.json()["id"] == walk_id

    assert len(store.list_walks(child_id)) == 1

    # 학습을 완료하지 않은 상태에서는 보상 지급 불가
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 409

    assert store.sticker_days(child_id) == []

    complete_activities(
        client,
        headers,
        walk_id,
    )

    # 최초 완료
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 200

    assert response.json()["sticker_given"] is True

    assert response.json()["walk"]["status"] == "completed"

    # 완료 요청 재전송
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 200

    assert response.json()["sticker_given"] is False

    assert response.json()["sticker_count"] == 1

    assert store.sticker_days(child_id) == [DAY]

    records = store.list_attempts(child_id)

    for kind in (
        "emotion",
        "mirror",
        "story_action",
    ):

        assert sum(
            row["kind"] == kind
            for row in records
        ) == 1


# ---------- 2. 같은 날짜의 일반 학습 및 복습 보상 ----------

def test_daily_reward_and_review_policy(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id, child_id = setup_family(
        env,
        monkeypatch,
    )

    # 서로 다른 일반 학습과 복습
    for i, review in enumerate(
        (False, False, True)
    ):

        response = start_learning(
            client,
            headers,
            child_id,
            f"walk-{i}",
            review=review,
        )

        assert response.status_code == 200

        walk_id = response.json()["id"]

        complete_activities(
            client,
            headers,
            walk_id,
            key=f"learning-{i}",
        )

        response = complete_walk(
            client,
            headers,
            walk_id,
        )

        assert response.status_code == 200

        assert response.json()["sticker_given"] == (
            i == 0
        )

    # 일반 산책을 여러 번 완료하고 복습해도
    # 같은 날짜의 스티커는 한 장만 존재
    assert store.sticker_days(child_id) == [DAY]

    walks = store.list_walks(child_id)

    assert len(walks) == 3

    assert all(
        walk.status == "completed"
        for walk in walks
    )


# ---------- 3. 중단된 산책 재전송 ----------

def test_stopped_walk_cannot_receive_reward(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id, child_id = setup_family(
        env,
        monkeypatch,
    )

    response = start_learning(
        client,
        headers,
        child_id,
        "stop-walk",
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    complete_activities(
        client,
        headers,
        walk_id,
    )

    response = client.post(
        f"/walks/{walk_id}/stop",
        headers=headers,
    )

    assert response.status_code == 200

    # 중단 이전 시작 요청 재전송
    response = start_learning(
        client,
        headers,
        child_id,
        "stop-walk",
    )

    assert response.status_code == 200

    assert response.json()["id"] == walk_id

    assert response.json()["status"] == "stopped"

    # 모든 학습을 수행했더라도 중단 상태면 완료 불가
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 409

    assert store.sticker_days(child_id) == []

    assert len(store.list_walks(child_id)) == 1


# ---------- 4. 개인정보 철회 이후 재전송 ----------

def test_consent_withdrawal_blocks_request_replay(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id, child_id = setup_family(
        env,
        monkeypatch,
    )

    response = start_learning(
        client,
        headers,
        child_id,
        "withdraw-walk",
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    complete_activities(
        client,
        headers,
        walk_id,
    )

    before = store.list_attempts(child_id)

    assert withdraw(
        client,
        headers,
    ).status_code == 200

    # 기존 요청 키가 있어도 개인정보 검사를 우회할 수 없음
    response = start_learning(
        client,
        headers,
        child_id,
        "withdraw-walk",
    )

    assert response.status_code == 403

    response = client.post(
        f"/lessons/emotion/walks/{walk_id}/answer",
        headers=keyed(
            headers,
            "learning-emotion",
        ),
        json={
            "selected": [
                emotions()["joy"]["word"],
            ],
            "used_hint": False,
        },
    )

    assert response.status_code == 403

    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 403

    assert store.list_attempts(child_id) == before

    assert store.sticker_days(child_id) == []

    # 개인정보 재동의 이후 정상 완료 가능
    assert accept(
        client,
        headers,
    ).status_code == 200

    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 200

    assert response.json()["sticker_given"] is True


# ---------- 5. 아동 삭제 진행 중 보상 생성 차단 ----------

def test_deletion_started_before_reward_blocks_reward(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id, child_id = setup_family(
        env,
        monkeypatch,
    )

    response = start_learning(
        client,
        headers,
        child_id,
        "delete-walk",
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    complete_activities(
        client,
        headers,
        walk_id,
    )

    original = store.update_walk_if

    injected = False

    def begin_deletion(expected, changes):

        nonlocal injected

        result = original(
            expected,
            changes,
        )

        # 산책 완료 저장 직후,
        # 스티커 지급 직전 삭제가 시작된 상황
        if (
            result is not None
            and changes.get("status") == "completed"
            and not injected
        ):

            injected = True

            mark_child_deleting(
                store,
                guardian_id,
                child_id,
            )

        return result

    monkeypatch.setattr(
        store,
        "update_walk_if",
        begin_deletion,
    )

    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 409

    assert injected is True

    assert response.json()["detail"]["code"] == (
        "CHILD_DELETION_IN_PROGRESS"
    )

    assert store.sticker_days(child_id) == []

    # 삭제 진행 상태에서 실제 삭제 재시도
    response = delete_child(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 200

    assert store.find_child(child_id) is None

    assert store.list_walks(child_id) == []

    assert store.list_attempts(child_id) == []

    assert store.list_conversations(child_id) == []

    assert store.sticker_days(child_id) == []

    # 삭제된 산책 완료 요청 재전송
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 404

    # 삭제된 아동 ID로 산책 생성 불가
    response = start_learning(
        client,
        headers,
        child_id,
        "delete-walk",
    )

    assert response.status_code == 403

    assert store.list_walks(child_id) == []

    assert store.sticker_days(child_id) == []


# ---------- 6. 학습 기록 중복 및 리포트 일관성 ----------

def test_duplicate_learning_records_do_not_inflate_report(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id, child_id = setup_family(
        env,
        monkeypatch,
    )

    response = start_learning(
        client,
        headers,
        child_id,
        "report-walk",
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    complete_activities(
        client,
        headers,
        walk_id,
    )

    report_path = f"/children/{child_id}/report"

    params = {
        "from_day": DAY,
        "to_day": DAY,
    }

    before = client.get(
        report_path,
        headers=headers,
        params=params,
    )

    assert before.status_code == 200

    # 기존 학습 요청 재전송
    requests = [
        (
            f"/lessons/emotion/walks/{walk_id}/answer",
            "learning-emotion",
            {
                "selected": [
                    emotions()["joy"]["word"],
                ],
                "used_hint": False,
            },
        ),
        (
            f"/lessons/mirror/walks/{walk_id}/record",
            "learning-mirror",
            {
                "mode": "touch",
            },
        ),
        (
            f"/lessons/story/walks/{walk_id}/action",
            "learning-story",
            {
                "action_index": 0,
            },
        ),
    ]

    for path, key, body in requests:

        response = client.post(
            path,
            headers=keyed(headers, key),
            json=body,
        )

        assert response.status_code == 200

    after = client.get(
        report_path,
        headers=headers,
        params=params,
    )

    assert after.status_code == 200

    # 요청 재전송으로 리포트 수치가 변경되지 않음
    assert before.json() == after.json()

    assert len(
        store.list_attempts(child_id)
    ) == 3
