
"""학습 상세 통계의 기간별 변화 비교 테스트."""

import pytest

from datetime import date

from app.services.report_detail_trends import _compare

from .test_placement_history import env
from .test_report import guardian


PREVIOUS = date(2026, 11, 24)
CURRENT = date(2026, 12, 1)


def create_walk(
    store,
    child_id,
    day,
    topic_id="joy",
    level="basic",
):

    return store.create_walk(
        child_id=child_id,
        topic_id=topic_id,
        level=level,
        day=day,
        review=False,
    )


def get_trends(
    client,
    child_id,
    headers,
    unit="week",
    start="2026-12-01",
    end="2026-12-07",
):

    response = client.get(
        f"/children/{child_id}/report/trends",
        headers=headers,
        params={
            "from": start,
            "to": end,
            "unit": unit,
        },
    )

    assert response.status_code == 200

    return response.json()


def add_emotion(
    store,
    walk,
    correct,
    hint=False,
):

    store.add_attempt(
        walk,
        "emotion",
        correct=correct,
        used_hint=hint,
    )


def add_mirror(
    store,
    walk,
    score,
    version,
):

    store.add_attempt(
        walk,
        "mirror",
        mode="camera",
        score=score,
        score_version=version,
        end_reason="locked",
    )


def add_story(
    store,
    walk,
    count,
):

    store.add_attempt(
        walk,
        "story_action",
        action_index=0,
    )

    conversation = store.create_conversation(
        walk
    )

    conversation.update(
        turn=count,
        turns=[
            {
                "said": "PRIVATE_MESSAGE",
                "reply": "PRIVATE_REPLY",
                "input_mode": "picture",
                "resolved_by": "button",
            }
            for _ in range(count)
        ],
        ended_by="button",
    )

    store.save_conversation(
        conversation
    )


# ---------- 1. 변화량 계산 ----------

@pytest.mark.parametrize(
    "current,previous,unit,expected",
    [
        (0.8, 0.6, "percentage_point", 20.0),
        (0.5, 0.8, "percentage_point", -30.0),
        (0.0, 0.5, "percentage_point", -50.0),
        (0.8, None, "percentage_point", None),
        (None, 0.8, "percentage_point", None),
        (0, 0, "count", 0),
        (12, 8, "count", 4),
        (85, 70, "score", 15),
    ],
)
def test_metric_change(
    current,
    previous,
    unit,
    expected,
):

    result = _compare(
        current,
        previous,
        unit,
    )

    assert result.current == current

    assert result.previous == previous

    assert result.delta == expected


# ---------- 2. 빈 기간 비교 ----------

def test_empty_detail_trends(env):

    client, store = env

    headers, child_id = guardian(client)

    report = get_trends(
        client,
        child_id,
        headers,
    )

    change = report["detail_change"]

    basic = change[
        "emotion_by_level"
    ]["basic"]["metrics"]

    assert basic["answers"]["delta"] == 0

    assert basic["accuracy"]["current"] is None

    assert basic["accuracy"]["previous"] is None

    assert basic["accuracy"]["delta"] is None

    assert change["mirror"]["score_versions"] == {}

    assert change["story"]["metrics"][
        "extra_conversation_rate"
    ]["delta"] is None


# ---------- 3. 감정 및 난이도별 비교 ----------

def test_emotion_detail_changes(env):

    client, store = env

    headers, child_id = guardian(client)

    previous = create_walk(
        store,
        child_id,
        PREVIOUS,
    )

    current = create_walk(
        store,
        child_id,
        CURRENT,
    )

    add_emotion(
        store,
        previous,
        False,
        hint=True,
    )

    add_emotion(
        store,
        previous,
        True,
    )

    add_emotion(
        store,
        current,
        True,
    )

    add_emotion(
        store,
        current,
        True,
    )

    report = get_trends(
        client,
        child_id,
        headers,
    )

    changes = report["detail_change"][
        "emotion_by_level"
    ]

    basic = changes["basic"]["metrics"]

    assert basic["accuracy"] == {
        "previous": 0.5,
        "current": 1.0,
        "delta": 50.0,
        "delta_unit": "percentage_point",
    }

    assert basic["hint_rate"]["delta"] == -50.0

    joy = changes["basic"]["topics"]["joy"]

    assert joy["metrics"]["accuracy"][
        "delta"
    ] == 50.0

    # 확장 학습 기록 없음
    expand = changes["expand"]["metrics"]

    assert expand["accuracy"]["delta"] is None


# ---------- 4. 동일 채점 버전만 비교 ----------

def test_mirror_score_version_changes(env):

    client, store = env

    headers, child_id = guardian(client)

    previous = create_walk(
        store,
        child_id,
        PREVIOUS,
    )

    current = create_walk(
        store,
        child_id,
        CURRENT,
    )

    # 같은 버전
    add_mirror(
        store, previous, 70, "v1"
    )

    add_mirror(
        store, current, 85, "v1"
    )

    # 현재 기간에만 존재하는 버전
    add_mirror(
        store, current, 50, "v2"
    )

    # 이전 기간에만 존재하는 버전
    add_mirror(
        store, previous, 90, "v3"
    )

    # 채점 버전 미기록
    add_mirror(
        store, previous, 60, None
    )

    add_mirror(
        store, current, 100, None
    )

    report = get_trends(
        client,
        child_id,
        headers,
    )

    mirror = report["detail_change"]["mirror"]

    versions = mirror["score_versions"]

    assert set(versions) == {
        "v1",
        "v2",
        "v3",
    }

    assert versions["v1"]["average_score"] == {
        "previous": 70,
        "current": 85,
        "delta": 15,
        "delta_unit": "score",
    }

    assert versions["v2"]["average_score"][
        "delta"
    ] is None

    assert versions["v3"]["average_score"][
        "delta"
    ] is None

    # 감정별 비교에도 같은 정책 적용
    joy_versions = mirror["topics"]["joy"][
        "score_versions"
    ]

    assert joy_versions["v1"]["average_score"][
        "delta"
    ] == 15


# ---------- 5. 이야기 및 추가 대화 비교 ----------

def test_story_detail_changes(env):

    client, store = env

    headers, child_id = guardian(client)

    previous = create_walk(
        store,
        child_id,
        PREVIOUS,
    )

    current = create_walk(
        store,
        child_id,
        CURRENT,
    )

    add_story(
        store,
        previous,
        count=1,
    )

    add_story(
        store,
        current,
        count=2,
    )

    report = get_trends(
        client,
        child_id,
        headers,
    )

    story = report["detail_change"]["story"]

    metrics = story["metrics"]

    assert metrics["turns"]["previous"] == 1

    assert metrics["turns"]["current"] == 2

    assert metrics["turns"]["delta"] == 1

    assert metrics[
        "extra_conversation_rate"
    ]["delta"] == 100.0

    assert metrics[
        "completed_activity_walks"
    ]["delta"] == 0


# ---------- 6. 주간·월간 상세 통계 제공 ----------

@pytest.mark.parametrize(
    "unit",
    ["week", "month"],
)
def test_periods_include_activity_details(
    env,
    unit,
):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
        CURRENT,
    )

    add_emotion(
        store,
        walk,
        True,
    )

    add_mirror(
        store,
        walk,
        80,
        "v1",
    )

    add_story(
        store,
        walk,
        count=2,
    )

    report = get_trends(
        client,
        child_id,
        headers,
        unit=unit,
        start="2026-12-01",
        end="2026-12-31",
    )

    assert report["current"]["details"] is not None

    assert report["previous"]["details"] is not None

    assert report["periods"]

    for period in report["periods"]:

        details = period["details"]

        assert details is not None

        assert "emotion_by_level" in details

        assert "mirror_detail" in details

        assert "story_detail" in details

    details = report["current"]["details"]

    assert details["mirror_detail"][
        "records"
    ] == 1

    assert details["story_detail"][
        "turns"
    ] == 2


# ---------- 7. 접근 권한 및 개인정보 ----------

def test_detail_trends_privacy(env):

    import json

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
        CURRENT,
    )

    add_story(
        store,
        walk,
        count=1,
    )

    path = (
        f"/children/{child_id}/report/trends"
    )

    assert client.get(
        path
    ).status_code == 401

    assert client.get(
        path,
        headers=other,
    ).status_code == 403

    report = get_trends(
        client,
        child_id,
        owner,
    )

    serialized = json.dumps(
        report,
        ensure_ascii=False,
    )

    assert "PRIVATE_MESSAGE" not in serialized

    assert "PRIVATE_REPLY" not in serialized

    assert '"said"' not in serialized

    assert '"reply"' not in serialized

    assert '"walk_id"' not in serialized
