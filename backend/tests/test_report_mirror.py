
"""학습 2 감정 미러링 상세 리포트 테스트."""

import json
from datetime import date

from .test_placement_history import env
from .test_report import guardian


START = date(2026, 12, 1)
END = date(2026, 12, 7)


def create_walk(
    store,
    child_id,
    topic_id="joy",
    day=START,
    review=False,
):

    return store.create_walk(
        child_id=child_id,
        topic_id=topic_id,
        level="basic",
        day=day,
        review=review,
    )


def record_mirror(
    store,
    walk,
    **data,
):

    return store.add_attempt(
        walk,
        "mirror",
        **data,
    )


def get_report(
    client,
    child_id,
    headers,
):

    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={
            "from": START.isoformat(),
            "to": END.isoformat(),
        },
    )

    assert response.status_code == 200

    return response.json()


def get_topics(detail):

    return {
        item["topic_id"]: item
        for item in detail["topics"]
    }


def get_versions(detail):

    return {
        item["score_version"]: item
        for item in detail["score_versions"]
    }


# ---------- 1. 기록이 없는 경우 ----------

def test_empty_mirror_detail(env):

    client, store = env

    headers, child_id = guardian(client)

    report = get_report(
        client,
        child_id,
        headers,
    )

    detail = report["mirror_detail"]

    assert detail["records"] == 0
    assert detail["recorded_walks"] == 0

    assert detail["camera_records"] == 0
    assert detail["touch_records"] == 0

    assert detail["camera_ratio"] is None
    assert detail["touch_ratio"] is None

    assert detail["scored_records"] == 0
    assert detail["score_versions"] == []

    assert detail["attempt_records"] == 0
    assert detail["total_attempts"] == 0

    assert detail["total_tracked_sec"] is None
    assert detail["average_tracked_sec"] is None

    topics = get_topics(detail)

    assert {
        "joy",
        "surprise",
        "sad",
        "anger",
    } <= set(topics)

    for topic in topics.values():

        assert topic["records"] == 0
        assert topic["score_versions"] == []


# ---------- 2. 감정별·기간별·학습 방식별 집계 ----------

def test_mirror_grouping_and_period_filter(env):

    client, store = env

    headers, child_id = guardian(client)

    _, other_child_id = guardian(
        client,
        "other@example.com",
    )

    joy = create_walk(
        store,
        child_id,
        topic_id="joy",
    )

    record_mirror(
        store,
        joy,
        mode="camera",
        score=80,
        score_version="v1",
        stars=2,
        attempts=3,
        tracked_sec=10,
        end_reason="locked",
    )

    # 같은 산책에 두 번째 기록
    record_mirror(
        store,
        joy,
        mode="camera",
        score=90,
        score_version="v1",
        stars=3,
        attempts=2,
        tracked_sec=20,
        end_reason="locked",
    )

    sad = create_walk(
        store,
        child_id,
        topic_id="sad",
        review=True,
    )

    record_mirror(
        store,
        sad,
        mode="touch",
        score=None,
        attempts=1,
    )

    # 조회 기간 밖의 기록
    old = create_walk(
        store,
        child_id,
        day=date(2026, 11, 30),
    )

    record_mirror(
        store,
        old,
        mode="camera",
        score=100,
        score_version="v1",
    )

    # 다른 아동의 기록
    other = create_walk(
        store,
        other_child_id,
    )

    record_mirror(
        store,
        other,
        mode="camera",
        score=100,
        score_version="v1",
    )

    # 감정 탐색 기록은 제외
    store.add_attempt(
        joy,
        "emotion",
        correct=True,
    )

    report = get_report(
        client,
        child_id,
        headers,
    )

    detail = report["mirror_detail"]

    assert detail["records"] == 3
    assert detail["recorded_walks"] == 2

    assert detail["camera_records"] == 2
    assert detail["touch_records"] == 1

    assert detail["camera_ratio"] == 0.67
    assert detail["touch_ratio"] == 0.33

    assert detail["scored_records"] == 2
    assert detail["unscored_records"] == 1

    assert detail["total_attempts"] == 6
    assert detail["attempt_records"] == 3

    assert detail["tracked_records"] == 2
    assert detail["total_tracked_sec"] == 30
    assert detail["average_tracked_sec"] == 15

    versions = get_versions(detail)

    assert versions["v1"]["best_score"] == 90
    assert versions["v1"]["average_score"] == 85

    assert versions["v1"]["total_stars"] == 5
    assert versions["v1"]["average_stars"] == 2.5

    topics = get_topics(detail)

    assert topics["joy"]["records"] == 2
    assert topics["joy"]["recorded_walks"] == 1

    assert topics["sad"]["touch_records"] == 1
    assert topics["sad"]["score_versions"] == []

    # 기존 리포트와 참여 기록 수 일치
    assert report["mirror"]["records"] == 3
    assert report["mirror"]["camera"] == 2
    assert report["mirror"]["touch"] == 1


# ---------- 3. 채점 버전별 독립 집계 ----------

def test_score_versions_are_not_mixed(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
    )

    for score, version in [
        (70, "v1"),
        (90, "v1"),
        (30, "v2"),
        (50, None),
    ]:

        record_mirror(
            store,
            walk,
            mode="camera",
            score=score,
            score_version=version,
            end_reason="locked",
        )

    report = get_report(
        client,
        child_id,
        headers,
    )

    detail = report["mirror_detail"]

    versions = get_versions(detail)

    assert set(versions) == {
        "v1",
        "v2",
        None,
    }

    assert versions["v1"]["scored_records"] == 2
    assert versions["v1"]["average_score"] == 80
    assert versions["v1"]["best_score"] == 90

    assert versions["v2"]["scored_records"] == 1
    assert versions["v2"]["average_score"] == 30

    assert versions[None]["average_score"] == 50

    assert detail["scored_records"] == 4


# ---------- 4. 실제 0점 및 누락 기록 구분 ----------

def test_zero_score_is_not_missing(env):

    client, store = env

    headers, child_id = guardian(client)

    joy = create_walk(
        store,
        child_id,
        topic_id="joy",
    )

    record_mirror(
        store,
        joy,
        mode="camera",
        score=0,
        stars=0,
        attempts=0,
        tracked_sec=0,
        score_version="v1",
        end_reason="locked",
    )

    sad = create_walk(
        store,
        child_id,
        topic_id="sad",
    )

    record_mirror(
        store,
        sad,
        mode="camera",
        score=None,
        stars=None,
        tracked_sec=None,
        attempts=None,
    )

    report = get_report(
        client,
        child_id,
        headers,
    )

    topics = get_topics(
        report["mirror_detail"]
    )

    joy_detail = topics["joy"]

    scores = get_versions(joy_detail)["v1"]

    assert scores["scored_records"] == 1
    assert scores["best_score"] == 0
    assert scores["average_score"] == 0

    assert scores["star_records"] == 1
    assert scores["average_stars"] == 0

    assert joy_detail["tracked_records"] == 1
    assert joy_detail["total_tracked_sec"] == 0

    assert joy_detail["attempt_records"] == 1
    assert joy_detail["total_attempts"] == 0

    sad_detail = topics["sad"]

    assert sad_detail["scored_records"] == 0
    assert sad_detail["unscored_records"] == 1

    assert sad_detail["score_versions"] == []

    assert sad_detail["tracked_records"] == 0
    assert sad_detail["total_tracked_sec"] is None


# ---------- 5. 종료 사유 및 건너뛰기 ----------

def test_mirror_end_reasons(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
    )

    for body in [
        {
            "mode": "camera",
            "score": 80,
            "end_reason": "locked",
        },
        {
            "mode": "camera",
            "score": 90,
            "end_reason": "skipped",
            "skipped": True,
        },
        {
            "mode": "touch",
            "end_reason": "cameraDenied",
        },
        {
            "mode": "camera",
            "score": 70,
            "end_reason": "exit",
        },
        {
            "mode": "touch",
            "skipped": True,
        },
        {
            "mode": "touch",
        },
    ]:

        record_mirror(
            store,
            walk,
            **body,
        )

    report = get_report(
        client,
        child_id,
        headers,
    )

    detail = report["mirror_detail"]

    assert detail["records"] == 6
    assert detail["recorded_walks"] == 1

    assert detail["skipped_records"] == 2

    assert detail["end_reasons"] == {
        "locked": 1,
        "skipped": 2,
        "camera_denied": 1,
        "exit": 1,
        "unknown": 1,
    }

    # 건너뛰기 및 종료 중 점수는
    # 표정 점수 통계에 포함하지 않는다.
    assert detail["scored_records"] == 1

    versions = get_versions(detail)

    assert versions[None]["best_score"] == 80


# ---------- 6. 실제 Mirror API 연동 ----------

def test_real_mirror_record_api(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
        topic_id="surprise",
    )

    response = client.post(
        f"/lessons/mirror/walks/{walk.id}/record",
        headers=headers,
        json={
            "mode": "camera",
            "score": 72.5,
            "score_version": "face-v1.0",
            "stars": 2,
            "tracked_sec": 12.4,
            "attempts": 3,
            "end_reason": "locked",
        },
    )

    assert response.status_code == 200

    report = get_report(
        client,
        child_id,
        headers,
    )

    topic = get_topics(
        report["mirror_detail"]
    )["surprise"]

    assert topic["records"] == 1
    assert topic["total_attempts"] == 3

    assert topic["total_tracked_sec"] == 12.4

    version = get_versions(topic)["face-v1.0"]

    assert version["best_score"] == 72.5
    assert version["average_score"] == 72.5

    assert version["total_stars"] == 2

    # 얼굴 특징값은 기존 API에서 거부
    rejected = client.post(
        f"/lessons/mirror/walks/{walk.id}/record",
        headers=headers,
        json={
            "mode": "camera",
            "landmarks": [[0.1, 0.2, 0.3]],
        },
    )

    assert rejected.status_code == 422


# ---------- 7. 접근 권한 및 개인정보 보호 ----------

def test_mirror_detail_privacy_and_owner(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    walk = create_walk(
        store,
        child_id,
    )

    # 저장소에 이전 비정상 데이터가 있더라도
    # 상세 리포트에서 원본을 반환하지 않는다.
    record_mirror(
        store,
        walk,
        mode="camera",
        score=85,
        score_version="v1",
        landmarks="PRIVATE_FACE_FEATURES",
        frame="PRIVATE_CAMERA_FRAME",
    )

    path = f"/children/{child_id}/report"

    assert client.get(
        path
    ).status_code == 401

    assert client.get(
        path,
        headers=other,
    ).status_code == 403

    report = get_report(
        client,
        child_id,
        owner,
    )

    serialized = json.dumps(
        report["mirror_detail"],
        ensure_ascii=False,
    )

    assert "PRIVATE_FACE_FEATURES" not in serialized
    assert "PRIVATE_CAMERA_FRAME" not in serialized

    assert '"landmarks"' not in serialized
    assert '"frame"' not in serialized

    assert '"walk_id"' not in serialized
