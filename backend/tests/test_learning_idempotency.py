
"""학습 요청 중복 저장 방지 테스트."""

from .test_placement_history import env
from .test_report import guardian
from .test_privacy_enforcement import open_walk


DAY = "2026-12-01"


def keyed(headers, key):

    return {
        **headers,
        "Idempotency-Key": key,
    }


def walk_body(child_id):

    return {
        "child_id": child_id,
        "topic_id": "joy",
        "level": "basic",
        "day": DAY,
    }


def attempts(store, child_id, kind):

    return [
        row
        for row in store.list_attempts(child_id)
        if row["kind"] == kind
    ]


# ---------- 1. 중복 산책 생성 방지 ----------

def test_duplicate_walk_request(env):

    client, store = env

    headers, child_id = guardian(client)

    headers = keyed(
        headers,
        "walk-request-001",
    )

    first = client.post(
        "/walks",
        headers=headers,
        json=walk_body(child_id),
    )

    second = client.post(
        "/walks",
        headers=headers,
        json=walk_body(child_id),
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json()["id"] == second.json()["id"]

    assert len(store.list_walks(child_id)) == 1


# ---------- 2. 동일 키의 다른 요청 차단 ----------

def test_same_walk_key_different_payload(env):

    client, store = env

    headers, child_id = guardian(client)

    headers = keyed(
        headers,
        "walk-request-002",
    )

    first = client.post(
        "/walks",
        headers=headers,
        json=walk_body(child_id),
    )

    assert first.status_code == 200

    second = client.post(
        "/walks",
        headers=headers,
        json={
            **walk_body(child_id),
            "topic_id": "sad",
        },
    )

    assert second.status_code == 409

    assert second.json()["detail"]["code"] == (
        "IDEMPOTENCY_CONFLICT"
    )

    assert len(store.list_walks(child_id)) == 1


# ---------- 3. 감정 응답 중복 방지 ----------

def test_duplicate_emotion_answer(env):

    client, store = env

    headers, child_id = guardian(client)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    path = (
        f"/lessons/emotion/walks/{walk_id}/answer"
    )

    body = {
        "selected": ["기뻐요"],
        "used_hint": False,
        "elapsed_ms": 1250,
    }

    for _ in range(2):

        response = client.post(
            path,
            headers=keyed(
                headers,
                "emotion-request-001",
            ),
            json=body,
        )

        assert response.status_code == 200

    saved = attempts(store, child_id, "emotion")
    assert len(saved) == 1
    assert saved[0]["elapsed_ms"] == 1250

    day = store.get_walk(walk_id).day.isoformat()
    report = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={"from": day, "to": day},
    )
    assert report.status_code == 200
    basic = report.json()["emotion_by_level"][0]
    assert basic["timed_answers"] == 1
    assert basic["total_elapsed_ms"] == 1250

    # 실제 새로운 학습 시도는 별도 저장
    response = client.post(
        path,
        headers=keyed(
            headers,
            "emotion-request-002",
        ),
        json=body,
    )

    assert response.status_code == 200

    assert len(
        attempts(store, child_id, "emotion")
    ) == 2


# ---------- 4. Mirror 기록 중복 방지 ----------

def test_duplicate_mirror_record(env):

    client, store = env

    headers, child_id = guardian(client)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    path = (
        f"/lessons/mirror/walks/{walk_id}/record"
    )

    body = {
        "mode": "touch",
        "score": None,
    }

    first = client.post(
        path,
        headers=keyed(headers, "mirror-001"),
        json=body,
    )

    second = client.post(
        path,
        headers=keyed(headers, "mirror-001"),
        json=body,
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json()["saved"] == (
        second.json()["saved"]
    )

    assert len(
        attempts(store, child_id, "mirror")
    ) == 1

    assert store.get_walk(walk_id).step == 2


# ---------- 5. 동화 행동 기록 중복 방지 ----------

def test_duplicate_story_action(env):

    client, store = env

    headers, child_id = guardian(client)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    path = (
        f"/lessons/story/walks/{walk_id}/action"
    )

    for _ in range(2):

        response = client.post(
            path,
            headers=keyed(headers, "story-001"),
            json={"action_index": 0},
        )

        assert response.status_code == 200

    assert len(
        attempts(store, child_id, "story_action")
    ) == 1


# ---------- 6. 학습 요청 데이터 충돌 ----------

def test_same_attempt_key_different_payload(env):

    client, store = env

    headers, child_id = guardian(client)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    path = (
        f"/lessons/emotion/walks/{walk_id}/answer"
    )

    headers = keyed(
        headers,
        "emotion-conflict-001",
    )

    first = client.post(
        path,
        headers=headers,
        json={
            "selected": ["기뻐요"],
            "used_hint": False,
        },
    )

    assert first.status_code == 200

    second = client.post(
        path,
        headers=headers,
        json={
            "selected": ["기뻐요"],
            "used_hint": True,
        },
    )

    assert second.status_code == 409

    assert second.json()["detail"]["code"] == (
        "IDEMPOTENCY_CONFLICT"
    )

    records = attempts(
        store,
        child_id,
        "emotion",
    )

    assert len(records) == 1

    assert records[0]["used_hint"] is False


# ---------- 7. 보호자별 요청 키 격리 ----------

def test_idempotency_key_isolated_by_child(env):

    client, store = env

    first_headers, first_child = guardian(
        client,
        "first@example.com",
    )

    second_headers, second_child = guardian(
        client,
        "second@example.com",
    )

    first = client.post(
        "/walks",
        headers=keyed(first_headers, "same-key"),
        json=walk_body(first_child),
    )

    second = client.post(
        "/walks",
        headers=keyed(second_headers, "same-key"),
        json=walk_body(second_child),
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json()["id"] != second.json()["id"]

    assert len(store.list_walks(first_child)) == 1

    assert len(store.list_walks(second_child)) == 1


# ---------- 8. 기존 요청 방식 호환 ----------

def test_requests_without_key_remain_compatible(env):

    client, store = env

    headers, child_id = guardian(client)

    first = client.post(
        "/walks",
        headers=headers,
        json=walk_body(child_id),
    )

    second = client.post(
        "/walks",
        headers=headers,
        json=walk_body(child_id),
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json()["id"] != second.json()["id"]

    assert len(store.list_walks(child_id)) == 2
