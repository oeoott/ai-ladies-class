
"""상세 자연어 요약 및 이메일 리포트 연동 테스트."""

from datetime import date

from app.services.report_email import build_email

from .test_placement_history import env
from .test_report import guardian

from .test_report_detail_trends import (
    create_walk,
    add_emotion,
    add_mirror,
    add_story,
    get_trends,
)


PREVIOUS = date(2026, 11, 24)
CURRENT = date(2026, 12, 1)

START = date(2026, 12, 1)
END = date(2026, 12, 7)


def get_detail_text(
    client,
    child_id,
    headers,
):

    report = get_trends(
        client,
        child_id,
        headers,
    )

    details = report["narrative"]["details"]

    assert isinstance(details, list)

    return "\n".join(details)


# ---------- 1. 빈 학습 기록 ----------

def test_empty_detail_narrative(env):

    client, store = env

    headers, child_id = guardian(client)

    text = get_detail_text(
        client,
        child_id,
        headers,
    )

    assert "기본 학습" in text
    assert "확장 학습" in text

    assert "감정 이미지 학습 응답 기록이 없어요" in text

    assert "표정 연습 기록이 없어요" in text

    assert "이야기 및 대화" in text
    assert "학습 기록이 없어요" in text

    # 기록 없음이 0%로 표시되지 않도록 검증
    assert "정답률은 0%" not in text


# ---------- 2. 난이도별 정답률 변화 ----------

def test_emotion_accuracy_narrative(env):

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
        store, previous, False
    )

    add_emotion(
        store, previous, True
    )

    add_emotion(
        store, current, True
    )

    add_emotion(
        store, current, True
    )

    text = get_detail_text(
        client,
        child_id,
        headers,
    )

    assert "기본 학습" in text

    assert "2회 응답" in text

    assert "정답률은 100%" in text

    assert "50%p 증가했어요" in text

    assert "힌트 사용률은 0%" in text


# ---------- 3. 실제 0%와 기록 부족 구분 ----------

def test_zero_accuracy_and_missing_comparison(env):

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
        False,
    )

    text = get_detail_text(
        client,
        child_id,
        headers,
    )

    assert "정답률은 0%" in text

    assert "비교할 기록이 부족해요" in text

    assert "정답률은 100%" not in text


# ---------- 4. Mirror 버전별 점수 비교 ----------

def test_mirror_version_narrative(env):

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

    add_mirror(
        store,
        previous,
        70,
        "v1",
    )

    add_mirror(
        store,
        current,
        85,
        "v1",
    )

    add_mirror(
        store,
        current,
        40,
        "v2",
    )

    text = get_detail_text(
        client,
        child_id,
        headers,
    )

    assert "기쁨" in text

    assert "v1" in text
    assert "평균 점수 85점" in text

    assert "15점 증가했어요" in text

    assert "v2" in text
    assert "평균 점수 40점" in text

    # 서로 다른 버전의 점수는 직접 비교하지 않음
    assert "30점 감소했어요" not in text


# ---------- 5. 이야기 및 대화 요약 ----------

def test_story_detail_narrative(env):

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

    text = get_detail_text(
        client,
        child_id,
        headers,
    )

    assert "이야기 및 대화" in text

    assert "총 2회의 대화 응답" in text

    assert "추가 대화 참여율은 100%" in text

    assert "1회 증가했어요" in text

    # 대화 원문을 요약 결과에 포함하지 않음
    assert "PRIVATE_MESSAGE" not in text

    assert "PRIVATE_REPLY" not in text


# ---------- 6. 이메일 상세 리포트 연동 ----------

def test_email_contains_detail_narrative(env):

    client, store = env

    headers, child_id = guardian(client)

    current = create_walk(
        store,
        child_id,
        CURRENT,
    )

    add_emotion(
        store,
        current,
        True,
    )

    add_mirror(
        store,
        current,
        85,
        "v1",
    )

    add_story(
        store,
        current,
        count=2,
    )

    subject, body = build_email(
        store,
        child_id,
        START,
        END,
    )

    assert "마음숲" in subject

    assert "[상세 학습 기록]" in body

    assert "기본 학습" in body

    assert "정답률은 100%" in body

    assert "감정 미러링" in body

    assert "평균 점수 85점" in body

    assert "이야기 및 대화" in body

    assert "총 2회의 대화 응답" in body

    # 개인정보 및 원문 보호
    assert "PRIVATE_MESSAGE" not in body

    assert "PRIVATE_REPLY" not in body

    assert current.id not in body
