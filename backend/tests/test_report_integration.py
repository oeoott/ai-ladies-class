
"""학습 리포트 및 이메일 서비스 최종 통합 검증."""

import json

from datetime import date, datetime, timezone
from unittest.mock import Mock

from app.services import email
from app.services.report_scheduler import run_due

from .test_placement_history import env
from .test_report import guardian
from .test_report_email import create_family


PREVIOUS_START = date(2026, 11, 16)
PREVIOUS_END = date(2026, 11, 22)

CURRENT_START = date(2026, 11, 23)
CURRENT_END = date(2026, 11, 29)

TODAY = CURRENT_END

PRIVATE_MESSAGE = "PRIVATE_CHILD_MESSAGE"
PRIVATE_REPLY = "PRIVATE_FRIEND_REPLY"


# ---------- 공통 학습 데이터 ----------

def create_learning(
    store,
    child_id,
    day,
    answers,
    score,
    story_turns,
    completed=True,
):

    walk = store.create_walk(
        child_id=child_id,
        topic_id="joy",
        level="basic",
        day=day,
        review=False,
    )

    # 학습 1: 감정 이미지
    for correct in answers:

        store.add_attempt(
            walk,
            "emotion",
            correct=correct,
            used_hint=not correct,
            selected=["PRIVATE_SELECTION"],
        )

    # 학습 2: 감정 미러링
    store.add_attempt(
        walk,
        "mirror",
        mode="camera" if score is not None else "touch",
        score=score,
        score_version="v1" if score is not None else None,
        attempts=2,
        end_reason="locked" if score is not None else None,
    )

    # 학습 3: 이야기 및 대화
    if story_turns > 0:

        store.add_attempt(
            walk,
            "story_action",
            action_index=0,
        )

        conversation = store.create_conversation(
            walk
        )

        conversation.update(
            turn=story_turns,
            turns=[
                {
                    "said": PRIVATE_MESSAGE,
                    "reply": PRIVATE_REPLY,
                    "input_mode": "picture",
                    "resolved_by": "button",
                }
                for _ in range(story_turns)
            ],
            ended_by="button",
        )

        store.save_conversation(
            conversation
        )

    if completed:

        walk.status = "completed"

        store.save_walk(walk)

        store.give_sticker(
            child_id,
            day,
        )

    return walk


def seed_learning(store, child_id):
    """두 기간의 학습 데이터를 생성한다."""

    # 이전 기간: 산책 2회, 정답률 50%
    create_learning(
        store,
        child_id,
        date(2026, 11, 16),
        answers=[False, True],
        score=60,
        story_turns=1,
    )

    create_learning(
        store,
        child_id,
        date(2026, 11, 18),
        answers=[False, True],
        score=80,
        story_turns=1,
    )

    # 현재 기간: 산책 3회, 정답률 80%
    create_learning(
        store,
        child_id,
        date(2026, 11, 23),
        answers=[False, True],
        score=80,
        story_turns=2,
    )

    create_learning(
        store,
        child_id,
        date(2026, 11, 25),
        answers=[True, True],
        score=90,
        story_turns=2,
    )

    # 미완료 산책: 실제 학습 응답은 집계
    create_learning(
        store,
        child_id,
        date(2026, 11, 27),
        answers=[True],
        score=None,
        story_turns=0,
        completed=False,
    )


# ---------- 공통 리포트 조회 ----------

def get_report(
    client,
    child_id,
    headers,
    start,
    end,
    suffix="",
    **params,
):

    response = client.get(
        f"/children/{child_id}/report{suffix}",
        headers=headers,
        params={
            "from": start.isoformat(),
            "to": end.isoformat(),
            **params,
        },
    )

    assert response.status_code == 200

    return response.json()


def basic_stats(report):

    return next(
        level
        for level in report["emotion_by_level"]
        if level["level"] == "basic"
    )


def assert_private_data_hidden(value):
    """리포트에 아동 원본 데이터가 포함되지 않는지 확인."""

    text = (
        value
        if isinstance(value, str)
        else json.dumps(value, ensure_ascii=False)
    )

    assert PRIVATE_MESSAGE not in text
    assert PRIVATE_REPLY not in text
    assert "PRIVATE_SELECTION" not in text


def assert_email_details(body):

    assert "[상세 학습 기록]" in body

    assert "정답률은 80%" in body
    assert "30%p 증가했어요" in body

    assert "평균 점수 85점" in body
    assert "15점 증가했어요" in body

    assert "총 4회의 대화 응답" in body

    assert_private_data_hidden(body)


# ---------- 1. 기간별·누적 리포트 집계 일치 ----------

def test_period_and_lifetime_report_consistency(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    seed_learning(
        store,
        child_id,
    )

    monkeypatch.setattr(
        "app.routers.report.today_kst",
        lambda: TODAY,
    )

    previous = get_report(
        client,
        child_id,
        headers,
        PREVIOUS_START,
        PREVIOUS_END,
    )

    current = get_report(
        client,
        child_id,
        headers,
        CURRENT_START,
        CURRENT_END,
    )

    response = client.get(
        f"/children/{child_id}/report/lifetime",
        headers=headers,
    )

    assert response.status_code == 200

    lifetime = response.json()

    # 전체 조회 기간 검증
    assert lifetime["from_day"] == "2026-11-16"
    assert lifetime["to_day"] == "2026-11-29"

    # 이전 기간
    assert previous["summary"]["walks_started"] == 2
    assert previous["summary"]["walks_completed"] == 2

    assert previous["summary"]["emotion_answers"] == 4
    assert previous["summary"]["emotion_correct"] == 2

    # 현재 기간
    assert current["summary"]["walks_started"] == 3
    assert current["summary"]["walks_completed"] == 2

    assert current["summary"]["emotion_answers"] == 5
    assert current["summary"]["emotion_correct"] == 4

    # 전체 누적
    summary = lifetime["summary"]

    assert summary["walks_started"] == 5
    assert summary["walks_completed"] == 4

    assert summary["emotion_answers"] == 9
    assert summary["emotion_correct"] == 6

    assert summary["emotion_accuracy"] == 0.67

    assert summary["mirror_recorded_walks"] == 5

    assert summary["story_turns"] == 6

    assert summary["reward_days"] == 4

    # 학습 1 상세 통계
    basic = basic_stats(lifetime)

    assert basic["answers"] == 9
    assert basic["correct"] == 6
    assert basic["incorrect"] == 3

    assert basic["accuracy"] == 0.67

    # 학습 2 상세 통계
    mirror = lifetime["mirror_detail"]

    assert mirror["records"] == 5
    assert mirror["camera_records"] == 4
    assert mirror["touch_records"] == 1

    assert mirror["scored_records"] == 4

    version = mirror["score_versions"][0]

    assert version["score_version"] == "v1"

    assert version["average_score"] == 77.5
    assert version["best_score"] == 90

    # 학습 3 상세 통계
    story = lifetime["story_detail"]

    assert story["conversations"] == 4
    assert story["turns"] == 6

    assert story["completed_activity_walks"] == 4

    # 누적 보상
    assert lifetime["sticker_days"] == [
        "2026-11-16",
        "2026-11-18",
        "2026-11-23",
        "2026-11-25",
    ]

    # 동일 기간 조회 결과의 일관성
    period = get_report(
        client,
        child_id,
        headers,
        PREVIOUS_START,
        CURRENT_END,
    )

    assert lifetime == period

    assert_private_data_hidden(lifetime)


# ---------- 2. 기간 비교와 자연어 요약의 일관성 ----------

def test_trends_and_narrative_consistency(env):

    client, store = env

    headers, child_id = guardian(client)

    seed_learning(
        store,
        child_id,
    )

    report = get_report(
        client,
        child_id,
        headers,
        CURRENT_START,
        CURRENT_END,
    )

    trends = get_report(
        client,
        child_id,
        headers,
        CURRENT_START,
        CURRENT_END,
        suffix="/trends",
        unit="week",
    )

    # 기간별 리포트와 비교 API의 현재 통계 일치
    current = trends["current"]

    assert current["summary"] == report["summary"]

    assert current["details"]["emotion_by_level"] == (
        report["emotion_by_level"]
    )

    assert current["details"]["mirror_detail"] == (
        report["mirror_detail"]
    )

    assert current["details"]["story_detail"] == (
        report["story_detail"]
    )

    changes = trends["detail_change"]

    # 학습 1 변화
    emotion = changes["emotion_by_level"][
        "basic"
    ]["metrics"]

    assert emotion["accuracy"]["previous"] == 0.5

    assert emotion["accuracy"]["current"] == 0.8

    assert emotion["accuracy"]["delta"] == 30.0

    # 학습 2 변화
    score = changes["mirror"]["score_versions"][
        "v1"
    ]["average_score"]

    assert score["previous"] == 70
    assert score["current"] == 85
    assert score["delta"] == 15

    # 학습 3 변화
    story = changes["story"]["metrics"]

    assert story["turns"]["previous"] == 2

    assert story["turns"]["current"] == 4

    assert story["turns"]["delta"] == 2

    # 자연어 요약 검증
    narrative = "\n".join(
        trends["narrative"]["details"]
    )

    assert "정답률은 80%" in narrative

    assert "30%p 증가했어요" in narrative

    assert "평균 점수 85점" in narrative

    assert "15점 증가했어요" in narrative

    assert "총 4회의 대화 응답" in narrative

    assert "2회 증가했어요" in narrative

    assert_private_data_hidden(trends)


# ---------- 3. 실제 수동 이메일 API 연동 ----------

def test_manual_email_with_integrated_report(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    seed_learning(
        store,
        child_id,
    )

    # 실제 SMTP 호출 대신 Mock 사용
    sender = Mock()

    monkeypatch.setattr(
        email,
        "enabled",
        lambda: True,
    )

    monkeypatch.setattr(
        email,
        "send_email",
        sender,
    )

    response = client.post(
        f"/children/{child_id}/report/email",
        headers=headers,
        json={
            "from_day": CURRENT_START.isoformat(),
            "to_day": CURRENT_END.isoformat(),
        },
    )

    assert response.status_code == 200

    assert response.json()["status"] == "sent"

    sender.assert_called_once()

    sent = sender.call_args.kwargs

    assert sent["recipient"] == (
        "parent@example.com"
    )

    assert "마음숲" in sent["subject"]

    assert_email_details(
        sent["body"]
    )


# ---------- 4. 자동 이메일 스케줄러 연동 ----------

def test_automatic_email_with_integrated_report(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    seed_learning(
        store,
        child_id,
    )

    sender = Mock()

    monkeypatch.setattr(
        email,
        "enabled",
        lambda: True,
    )

    monkeypatch.setattr(
        email,
        "send_email",
        sender,
    )

    # 주간 자동 발송 설정
    guardian_record = store.get_guardian(
        guardian_id
    )

    updated = store.update_guardian_if(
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
                "updated_at":
                    "2026-11-22T00:00:00+00:00",
            },
        },
    )

    assert updated is True

    # 2026-11-30 월요일 오전 9시(KST)
    now = datetime(
        2026, 11, 30, 0, 0,
        tzinfo=timezone.utc,
    )

    result = run_due(
        store,
        now=now,
        dry_run=False,
    )

    assert result["sent"] == 1

    sender.assert_called_once()

    sent = sender.call_args.kwargs

    assert sent["recipient"] == (
        "parent@example.com"
    )

    assert_email_details(
        sent["body"]
    )

    # 동일 기간에 스케줄러가 다시 실행되어도
    # 이메일이 중복 발송되지 않는다.
    repeated = run_due(
        store,
        now=now,
        dry_run=False,
    )

    assert repeated["sent"] == 0

    sender.assert_called_once()


# ---------- 5. 전체 리포트 접근 권한 및 격리 ----------

def test_integrated_reports_are_isolated(
    env,
    monkeypatch,
):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, other_child_id = guardian(
        client,
        "other@example.com",
    )

    seed_learning(
        store,
        child_id,
    )

    create_learning(
        store,
        other_child_id,
        CURRENT_START,
        answers=[True],
        score=100,
        story_turns=1,
    )

    monkeypatch.setattr(
        "app.routers.report.today_kst",
        lambda: TODAY,
    )

    paths = [
        f"/children/{child_id}/report",
        f"/children/{child_id}/report/trends",
        f"/children/{child_id}/report/lifetime",
    ]

    for path in paths:

        assert client.get(
            path
        ).status_code == 401

        assert client.get(
            path,
            headers=other,
        ).status_code == 403

        assert client.get(
            path,
            headers=owner,
        ).status_code == 200

    # 다른 아동의 학습 기록이 섞이지 않는지 확인
    owner_report = get_report(
        client,
        child_id,
        owner,
        CURRENT_START,
        CURRENT_END,
    )

    other_report = get_report(
        client,
        other_child_id,
        other,
        CURRENT_START,
        CURRENT_END,
    )

    assert owner_report["summary"][
        "emotion_answers"
    ] == 5

    assert other_report["summary"][
        "emotion_answers"
    ] == 1

    assert owner_report["summary"][
        "story_turns"
    ] == 4

    assert other_report["summary"][
        "story_turns"
    ] == 1

    assert_private_data_hidden(owner_report)
    assert_private_data_hidden(other_report)
