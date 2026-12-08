
"""학습 1 감정 이미지 상세 리포트 테스트."""

import json

from datetime import date

from .test_placement_history import env
from .test_report import guardian


START = date(2026, 12, 1)
END = date(2026, 12, 7)


# ---------- 공통 함수 ----------

def create_walk(
    store,
    child_id,
    level="basic",
    topic_id="joy",
    day=START,
    review=False,
):

    return store.create_walk(
        child_id=child_id,
        topic_id=topic_id,
        level=level,
        day=day,
        review=review,
    )


def record_answer(
    store,
    walk,
    correct,
    used_hint=False,
):

    return store.add_attempt(
        walk,
        "emotion",
        correct=correct,
        used_hint=used_hint,
        selected=["기뻐요"],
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


def level_stats(report):

    return {
        item["level"]: item
        for item in report["emotion_by_level"]
    }


def topic_stats(level):

    return {
        item["topic_id"]: item
        for item in level["topics"]
    }


# ---------- 1. 기록이 없는 경우 ----------

def test_empty_emotion_detail(env):

    client, store = env

    headers, child_id = guardian(client)

    report = get_report(
        client,
        child_id,
        headers,
    )

    levels = level_stats(report)

    assert set(levels) == {
        "basic",
        "expand",
    }

    for item in levels.values():

        assert item["answers"] == 0
        assert item["correct"] == 0
        assert item["incorrect"] == 0
        assert item["ungraded"] == 0

        assert item["answered_walks"] == 0
        assert item["retried_walks"] == 0

        assert item["hint_used"] == 0

        assert item["accuracy"] is None
        assert item["hint_rate"] is None

        topics = topic_stats(item)

        assert {
            "joy",
            "surprise",
            "sad",
            "anger",
        } <= set(topics)

        for topic in topics.values():

            assert topic["answers"] == 0

            assert topic["accuracy"] is None

            assert topic["hint_rate"] is None


# ---------- 2. 난이도별·감정별 집계 ----------

def test_emotion_grouping_and_period_filter(env):

    client, store = env

    headers, child_id = guardian(client)

    _, other_child_id = guardian(
        client,
        "other@example.com",
    )

    # Basic 기쁨: 오답 후 정답
    basic_joy = create_walk(
        store,
        child_id,
        level="basic",
        topic_id="joy",
    )

    record_answer(
        store,
        basic_joy,
        correct=False,
    )

    record_answer(
        store,
        basic_joy,
        correct=True,
        used_hint=True,
    )

    # Basic 슬픔: 복습 중 오답
    basic_sad = create_walk(
        store,
        child_id,
        level="basic",
        topic_id="sad",
        review=True,
    )

    record_answer(
        store,
        basic_sad,
        correct=False,
        used_hint=True,
    )

    # Expand 기쁨: 정답
    expand_joy = create_walk(
        store,
        child_id,
        level="expand",
        topic_id="joy",
    )

    record_answer(
        store,
        expand_joy,
        correct=True,
    )

    # 응답이 없는 산책
    create_walk(
        store,
        child_id,
        topic_id="anger",
    )

    # 조회 기간 밖의 기록
    old_walk = create_walk(
        store,
        child_id,
        day=date(2026, 11, 30),
    )

    record_answer(
        store,
        old_walk,
        correct=True,
    )

    # 다른 아동의 기록
    other_walk = create_walk(
        store,
        other_child_id,
    )

    record_answer(
        store,
        other_walk,
        correct=True,
    )

    # 감정 학습이 아닌 기록
    store.add_attempt(
        basic_joy,
        "mirror",
        mode="touch",
        score=None,
    )

    store.add_attempt(
        basic_joy,
        "story_action",
        action_index=0,
    )

    report = get_report(
        client,
        child_id,
        headers,
    )

    levels = level_stats(report)

    basic = levels["basic"]
    expand = levels["expand"]

    # 기본 학습 통계
    assert basic["answered_walks"] == 2
    assert basic["retried_walks"] == 1

    assert basic["answers"] == 3
    assert basic["correct"] == 1
    assert basic["incorrect"] == 2

    assert basic["accuracy"] == 0.33

    assert basic["hint_used"] == 2
    assert basic["hint_rate"] == 0.67

    # 확장 학습 통계
    assert expand["answered_walks"] == 1
    assert expand["retried_walks"] == 0

    assert expand["answers"] == 1
    assert expand["correct"] == 1
    assert expand["accuracy"] == 1.0

    assert expand["hint_rate"] == 0.0

    # 감정별 통계
    topics = topic_stats(basic)

    assert topics["joy"]["answers"] == 2
    assert topics["joy"]["accuracy"] == 0.5
    assert topics["joy"]["retried_walks"] == 1

    assert topics["sad"]["answers"] == 1
    assert topics["sad"]["accuracy"] == 0.0

    assert topics["anger"]["answers"] == 0
    assert topics["anger"]["accuracy"] is None

    # 기존 전체 통계와 합계 일치
    assert report["summary"]["emotion_answers"] == 4
    assert report["summary"]["emotion_correct"] == 2


# ---------- 3. 실제 0%와 기록 없음 구분 ----------

def test_zero_accuracy_and_ungraded_records(env):

    client, store = env

    headers, child_id = guardian(client)

    basic_walk = create_walk(
        store,
        child_id,
        level="basic",
    )

    record_answer(
        store,
        basic_walk,
        correct=False,
    )

    # 이전 기록 중 채점 여부가 없는 경우
    store.add_attempt(
        basic_walk,
        "emotion",
        used_hint=False,
    )

    expand_walk = create_walk(
        store,
        child_id,
        level="expand",
    )

    # 채점되지 않은 응답만 존재
    store.add_attempt(
        expand_walk,
        "emotion",
        used_hint=False,
    )

    report = get_report(
        client,
        child_id,
        headers,
    )

    levels = level_stats(report)

    basic = levels["basic"]

    assert basic["answers"] == 2
    assert basic["correct"] == 0
    assert basic["incorrect"] == 1
    assert basic["ungraded"] == 1

    assert basic["accuracy"] == 0.0

    assert basic["hint_rate"] == 0.0

    expand = levels["expand"]

    assert expand["answers"] == 1
    assert expand["correct"] == 0
    assert expand["incorrect"] == 0
    assert expand["ungraded"] == 1

    assert expand["accuracy"] is None


# ---------- 4. 실제 확장 학습 복수 선택 ----------

def test_expand_multiple_selection_counts_as_one_answer(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
        level="expand",
    )

    response = client.post(
        f"/lessons/emotion/walks/{walk.id}/answer",
        headers=headers,
        json={
            "selected": [
                "기뻐요",
                "즐거워요",
            ],
            "used_hint": False,
        },
    )

    assert response.status_code == 200
    assert response.json()["correct"] is True

    report = get_report(
        client,
        child_id,
        headers,
    )

    expand = level_stats(report)["expand"]

    # 두 단어를 선택해도 한 번의 응답으로 집계
    assert expand["answers"] == 1
    assert expand["correct"] == 1
    assert expand["accuracy"] == 1.0

    assert expand["retried_walks"] == 0


# ---------- 5. 레벨 재검사 이후 과거 기록 유지 ----------

def test_reassessment_does_not_change_past_statistics(env):

    client, store = env

    headers, child_id = guardian(client)

    old_walk = create_walk(
        store,
        child_id,
        level="basic",
    )

    record_answer(
        store,
        old_walk,
        correct=True,
    )

    before = get_report(
        client,
        child_id,
        headers,
    )

    # 새로운 레벨 판정 결과를 직접 저장한다.
    # 레벨 테스트 판정 알고리즘에 의존하지 않는다.
    store.add_placement(
        child_id,
        [
            {
                "target": "joy",
                "picks": ["joy"],
                "used_hint": False,
            },
            {
                "target": "surprise",
                "picks": ["surprise"],
                "used_hint": False,
            },
        ],
        "expand",
    )

    after = get_report(
        client,
        child_id,
        headers,
    )

    assert (
        before["emotion_by_level"]
        == after["emotion_by_level"]
    )

    levels = level_stats(after)

    assert levels["basic"]["answers"] == 1
    assert levels["expand"]["answers"] == 0


# ---------- 6. 접근 권한 및 개인정보 ----------

def test_emotion_detail_requires_owner_and_hides_raw_data(env):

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

    private_value = "PRIVATE_RAW_SELECTION"

    store.add_attempt(
        walk,
        "emotion",
        selected=[private_value],
        correct=False,
        used_hint=False,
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

    detail = report["emotion_by_level"]

    serialized = json.dumps(
        detail,
        ensure_ascii=False,
    )

    assert private_value not in serialized

    assert '"selected"' not in serialized

    assert '"walk_id"' not in serialized

    assert level_stats(report)["basic"]["answers"] == 1
