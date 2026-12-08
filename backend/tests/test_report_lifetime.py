
"""전체 누적 학습 리포트 테스트."""

from datetime import date

from .test_placement_history import env
from .test_report import guardian


TODAY = date(2026, 12, 1)


def fix_today(monkeypatch):
    """테스트 기준일을 고정한다."""

    monkeypatch.setattr(
        "app.routers.report.today_kst",
        lambda: TODAY,
    )


def create_walk(
    store,
    child_id,
    day,
    level="basic",
    topic_id="joy",
    review=False,
    completed=False,
):

    walk = store.create_walk(
        child_id=child_id,
        topic_id=topic_id,
        level=level,
        day=day,
        review=review,
    )

    if completed:
        walk.status = "completed"
        store.save_walk(walk)

    return walk


def get_lifetime(
    client,
    child_id,
    headers=None,
):

    response = client.get(
        f"/children/{child_id}/report/lifetime",
        headers=headers or {},
    )

    assert response.status_code == 200

    return response.json()


# ---------- 1. 학습 기록이 없는 경우 ----------

def test_empty_lifetime_report(
    env,
    monkeypatch,
):

    client, store = env

    fix_today(monkeypatch)

    headers, child_id = guardian(client)

    report = get_lifetime(
        client,
        child_id,
        headers,
    )

    assert report["child_id"] == child_id

    assert report["from_day"] == TODAY.isoformat()
    assert report["to_day"] == TODAY.isoformat()

    assert report["summary"]["active_days"] == 0

    assert report["summary"]["walks_started"] == 0
    assert report["summary"]["walks_completed"] == 0

    assert report["summary"]["emotion_answers"] == 0

    assert report["mirror_detail"]["records"] == 0

    assert report["story_detail"]["conversations"] == 0

    assert report["sticker_days"] == []


# ---------- 2. 366일을 초과하는 누적 기록 ----------

def test_lifetime_includes_long_period(
    env,
    monkeypatch,
):

    client, store = env

    fix_today(monkeypatch)

    headers, child_id = guardian(client)

    first_day = date(2025, 10, 1)

    first = create_walk(
        store,
        child_id,
        first_day,
        completed=True,
    )

    second = create_walk(
        store,
        child_id,
        TODAY,
        completed=True,
    )

    for walk in (first, second):

        store.add_attempt(
            walk,
            "emotion",
            correct=True,
            used_hint=False,
        )

        store.give_sticker(
            child_id,
            walk.day,
        )

    report = get_lifetime(
        client,
        child_id,
        headers,
    )

    assert report["from_day"] == "2025-10-01"
    assert report["to_day"] == "2026-12-01"

    assert report["summary"]["period_days"] > 366

    assert report["summary"]["active_days"] == 2
    assert report["summary"]["walks_completed"] == 2

    assert report["summary"]["emotion_answers"] == 2

    assert report["sticker_days"] == [
        "2025-10-01",
        "2026-12-01",
    ]

    # 기존 기간별 API의 조회 제한은 유지된다.
    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={
            "from": first_day.isoformat(),
            "to": TODAY.isoformat(),
        },
    )

    assert response.status_code == 422


# ---------- 3. 학습 1·2·3 상세 통계 통합 ----------

def test_lifetime_contains_all_learning_details(
    env,
    monkeypatch,
):

    client, store = env

    fix_today(monkeypatch)

    headers, child_id = guardian(client)

    basic = create_walk(
        store,
        child_id,
        date(2026, 10, 1),
        level="basic",
        completed=True,
    )

    expand = create_walk(
        store,
        child_id,
        TODAY,
        level="expand",
        completed=True,
    )

    for walk in (basic, expand):

        # 학습 1: 감정 이미지
        store.add_attempt(
            walk,
            "emotion",
            correct=True,
            used_hint=False,
        )

        # 학습 2: 감정 미러링
        store.add_attempt(
            walk,
            "mirror",
            mode="camera",
            score=80,
            score_version="v1",
            attempts=2,
            tracked_sec=10,
            end_reason="locked",
        )

        # 학습 3: 이야기 행동 선택
        store.add_attempt(
            walk,
            "story_action",
            action_index=0,
        )

        # 학습 3: 대화
        conversation = store.create_conversation(
            walk
        )

        conversation.update(
            turn=1,
            turns=[
                {
                    "said": "테스트 문장",
                    "reply": "테스트 응답",
                    "input_mode": "picture",
                    "resolved_by": "button",
                }
            ],
            ended_by="button",
        )

        store.save_conversation(
            conversation
        )

        store.give_sticker(
            child_id,
            walk.day,
        )

    report = get_lifetime(
        client,
        child_id,
        headers,
    )

    # 학습 1
    levels = {
        item["level"]: item
        for item in report["emotion_by_level"]
    }

    assert levels["basic"]["answers"] == 1
    assert levels["expand"]["answers"] == 1

    assert levels["basic"]["accuracy"] == 1.0
    assert levels["expand"]["accuracy"] == 1.0

    # 학습 2
    mirror = report["mirror_detail"]

    assert mirror["records"] == 2
    assert mirror["recorded_walks"] == 2

    assert mirror["total_attempts"] == 4

    assert mirror["total_tracked_sec"] == 20

    assert mirror["score_versions"][0][
        "average_score"
    ] == 80

    # 학습 3
    story = report["story_detail"]

    assert story["action_records"] == 2

    assert story["completed_activity_walks"] == 2

    assert story["conversations"] == 2

    assert story["turns"] == 2

    # 통합 요약
    summary = report["summary"]

    assert summary["walks_completed"] == 2

    assert summary["emotion_correct"] == 2

    assert summary["mirror_recorded_walks"] == 2

    assert summary["story_participating_walks"] == 2

    assert summary["reward_days"] == 2


# ---------- 4. 기간 밖 및 다른 아동 기록 제외 ----------

def test_lifetime_excludes_future_and_other_children(
    env,
    monkeypatch,
):

    client, store = env

    fix_today(monkeypatch)

    headers, child_id = guardian(
        client,
        "owner@example.com",
    )

    _, other_child_id = guardian(
        client,
        "other@example.com",
    )

    own = create_walk(
        store,
        child_id,
        date(2026, 11, 1),
        completed=True,
    )

    future = create_walk(
        store,
        child_id,
        date(2026, 12, 2),
        completed=True,
    )

    other = create_walk(
        store,
        other_child_id,
        date(2025, 1, 1),
        completed=True,
    )

    for walk in (own, future, other):

        store.add_attempt(
            walk,
            "emotion",
            correct=True,
            used_hint=False,
        )

        store.give_sticker(
            walk.child_id,
            walk.day,
        )

    report = get_lifetime(
        client,
        child_id,
        headers,
    )

    assert report["from_day"] == "2026-11-01"

    assert report["to_day"] == "2026-12-01"

    assert report["summary"]["walks_completed"] == 1

    assert report["summary"]["emotion_answers"] == 1

    assert report["sticker_days"] == [
        "2026-11-01"
    ]


# ---------- 5. 기존 기간별 API와 집계 일치 ----------

def test_lifetime_matches_period_report(
    env,
    monkeypatch,
):

    client, store = env

    fix_today(monkeypatch)

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
        date(2026, 11, 1),
        completed=True,
    )

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
    )

    lifetime = get_lifetime(
        client,
        child_id,
        headers,
    )

    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={
            "from": lifetime["from_day"],
            "to": lifetime["to_day"],
        },
    )

    assert response.status_code == 200

    # 같은 기간이면 동일한 통계가 반환되어야 한다.
    assert lifetime == response.json()


# ---------- 6. 보호자 접근 권한 ----------

def test_lifetime_requires_owner(
    env,
    monkeypatch,
):

    client, store = env

    fix_today(monkeypatch)

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    path = f"/children/{child_id}/report/lifetime"

    # 비로그인 접근 차단
    assert client.get(
        path
    ).status_code == 401

    # 다른 보호자의 접근 차단
    assert client.get(
        path,
        headers=other,
    ).status_code == 403

    # 실제 보호자의 접근 허용
    assert client.get(
        path,
        headers=owner,
    ).status_code == 200

    # 존재하지 않는 아동
    assert client.get(
        "/children/unknown-child/report/lifetime",
        headers=owner,
    ).status_code == 403


# ---------- 7. 스티커 기록만 남아 있는 경우 ----------

def test_lifetime_includes_earlier_sticker(
    env,
    monkeypatch,
):

    client, store = env

    fix_today(monkeypatch)

    headers, child_id = guardian(client)

    store.give_sticker(
        child_id,
        date(2026, 10, 1),
    )

    create_walk(
        store,
        child_id,
        date(2026, 11, 1),
    )

    report = get_lifetime(
        client,
        child_id,
        headers,
    )

    assert report["from_day"] == "2026-10-01"

    assert report["summary"]["reward_days"] == 1

    assert report["sticker_days"] == [
        "2026-10-01"
    ]
