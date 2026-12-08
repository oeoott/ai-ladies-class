
"""학습 리포트 요약 지표 검증."""

from datetime import date

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services.report import build_report
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


CHILD_ID = "kid-report-summary"

START = date(2026, 11, 1)
END = date(2026, 11, 30)

SECRET = "test-secret-0123456789-abcdefghijklmnop"


@pytest.fixture(params=["memory", "cosmos"])
def store(request):
    return (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )


def make_walk(
    store,
    day=START,
    status="completed",
    review=False,
    topic_id="joy",
    child_id=CHILD_ID,
):
    walk = store.create_walk(
        child_id=child_id,
        topic_id=topic_id,
        level="basic",
        day=day,
        review=review,
    )

    walk.status = status

    store.save_walk(walk)

    return walk


def report(store):
    return build_report(
        store,
        CHILD_ID,
        START,
        END,
    )


def add_talk(
    store,
    walk,
    turns,
    fallbacks=0,
):
    conv = store.create_conversation(walk)

    conv["turns"] = turns

    conv["turn"] = sum(
        turn.get("resolved_by") != "fallback"
        for turn in turns
    )

    conv["fallbacks"] = fallbacks

    store.save_conversation(conv)

    return conv


# ---------- 학습 기록 없음 ----------

def test_empty_report_summary(store):
    result = report(store)

    summary = result.summary

    assert summary.period_days == 30
    assert summary.active_days == 0
    assert summary.reward_days == 0

    assert summary.walks_started == 0
    assert summary.walks_completed == 0
    assert summary.completion_rate is None

    assert summary.emotion_answers == 0
    assert summary.emotion_accuracy is None
    assert summary.emotion_hint_rate is None

    assert summary.mirror_recorded_walks == 0
    assert summary.story_participating_walks == 0
    assert summary.story_turns == 0


# ---------- 산책 상태 및 학습 지표 ----------

def test_mixed_learning_summary(store):
    first = make_walk(
        store,
        day=date(2026, 11, 1),
    )

    stopped = make_walk(
        store,
        day=date(2026, 11, 2),
        status="stopped",
        topic_id="sad",
    )

    make_walk(
        store,
        day=date(2026, 11, 2),
        status="inProgress",
    )

    review = make_walk(
        store,
        day=date(2026, 11, 3),
        review=True,
    )

    store.give_sticker(
        CHILD_ID,
        first.day,
    )

    store.add_attempt(
        first,
        "emotion",
        correct=True,
        used_hint=False,
    )

    store.add_attempt(
        stopped,
        "emotion",
        correct=False,
        used_hint=True,
    )

    store.add_attempt(
        review,
        "emotion",
        correct=True,
        used_hint=False,
    )

    store.add_attempt(
        first,
        "mirror",
        mode="camera",
        score=80,
    )

    store.add_attempt(
        stopped,
        "mirror",
        mode="touch",
        score=None,
        end_reason="exit",
    )

    store.add_attempt(
        review,
        "mirror",
        mode="touch",
        skipped=True,
        end_reason="skipped",
    )

    store.add_attempt(
        first,
        "story_action",
        action_index=0,
    )

    add_talk(
        store,
        first,
        [
            {
                "resolved_by": "button",
                "input_mode": "picture",
            },
            {
                "resolved_by": "fallback",
                "input_mode": "voice",
            },
        ],
    )

    result = report(store)

    summary = result.summary

    assert summary.active_days == 3
    assert summary.reward_days == 1

    assert summary.walks_started == 3
    assert summary.walks_completed == 1
    assert summary.walks_stopped == 1
    assert summary.walks_in_progress == 1

    assert summary.completion_rate == 0.33

    assert summary.review_walks_started == 1
    assert summary.review_walks_completed == 1

    assert summary.emotion_answers == 3
    assert summary.emotion_correct == 2
    assert summary.emotion_accuracy == 0.67

    assert summary.emotion_hint_used == 1
    assert summary.emotion_hint_rate == 0.33

    assert summary.mirror_recorded_walks == 3
    assert summary.mirror_skipped_records == 1
    assert summary.mirror_exit_records == 1
    assert summary.mirror_scored_records == 1

    assert summary.story_action_walks == 1
    assert summary.story_participating_walks == 1
    assert summary.story_turns == 1

    # 기존 리포트와 신규 요약의 일관성
    assert (
        result.walks.completed
        == summary.walks_completed
    )

    assert (
        result.walks.reviews
        == summary.review_walks_completed
    )

    assert (
        result.story.turns
        == summary.story_turns
    )


# ---------- 조회 기간 및 아동 구분 ----------

def test_summary_filters_period_and_child(store):
    included = make_walk(
        store,
        day=START,
    )

    outside = make_walk(
        store,
        day=date(2026, 10, 31),
    )

    other_child = make_walk(
        store,
        day=START,
        child_id="other-child",
    )

    for walk in (
        included,
        outside,
        other_child,
    ):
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
        )

        store.give_sticker(
            walk.child_id,
            walk.day,
        )

    # 산책 기록에 속하지 않는 레벨 테스트는 제외
    store.add_placement(
        CHILD_ID,
        [],
        "basic",
    )

    summary = report(store).summary

    assert summary.walks_started == 1
    assert summary.walks_completed == 1

    assert summary.active_days == 1
    assert summary.reward_days == 1

    assert summary.emotion_answers == 1
    assert summary.mirror_recorded_walks == 1


# ---------- 동일 산책의 반복 기록 ----------

def test_participation_counts_unique_walks(store):
    walk = make_walk(store)

    for _ in range(5):
        store.add_attempt(
            walk,
            "mirror",
            mode="touch",
        )

        store.add_attempt(
            walk,
            "story_action",
            action_index=0,
        )

    for _ in range(3):
        add_talk(
            store,
            walk,
            [
                {
                    "resolved_by": "button",
                    "input_mode": "picture",
                }
            ],
        )

    result = report(store)

    summary = result.summary

    # 같은 산책에서 여러 번 연습해도 참여 산책은 1회
    assert summary.mirror_recorded_walks == 1
    assert summary.story_action_walks == 1
    assert summary.story_participating_walks == 1

    # 실제 응답 및 연습 횟수는 유지
    assert result.mirror.records == 5
    assert summary.story_turns == 3

    # fallback만 존재하는 산책은 대화 참여에서 제외
    fallback_walk = make_walk(store)

    add_talk(
        store,
        fallback_walk,
        [
            {
                "resolved_by": "fallback",
                "input_mode": "voice",
            }
        ],
    )

    assert (
        report(store).summary.story_participating_walks
        == 1
    )


# ---------- 이전 데이터 및 개인정보 보호 ----------

def test_legacy_records_and_report_privacy(store):
    walk = make_walk(store)

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
        selected=["PRIVATE_SELECTED_WORD"],
    )

    add_talk(
        store,
        walk,
        [
            {
                "said": "PRIVATE_CHILD_MESSAGE",
                "reply": "PRIVATE_AI_REPLY",
                "input_mode": "picture",
            }
        ],
        fallbacks=2,
    )

    result = report(store)

    # resolved_by 필드가 없던 이전 데이터도 지원
    assert result.summary.story_turns == 1
    assert result.summary.story_participating_walks == 1

    assert result.story.fallback_to_picture == 2

    serialized = result.model_dump_json()

    assert "PRIVATE_SELECTED_WORD" not in serialized
    assert "PRIVATE_CHILD_MESSAGE" not in serialized
    assert "PRIVATE_AI_REPLY" not in serialized


# ---------- API 및 보호자 권한 ----------

def test_report_summary_api_and_authorization(
    store,
    monkeypatch,
):
    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(jwt_secret=SECRET),
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: store},
    )

    with TestClient(app) as client:

        def signup(email):
            response = client.post(
                "/auth/signup",
                json={
                    "email": email,
                    "password": "TestPassword123!",
                },
            )

            assert response.status_code == 201

            return {
                "Authorization": (
                    f"Bearer {response.json()['token']}"
                )
            }

        owner = signup("owner@example.com")
        other = signup("other@example.com")

        response = client.post(
            "/children",
            headers=owner,
            json={
                "nickname": "하늘",
                "character": "rabbit",
            },
        )

        assert response.status_code == 201

        child_id = response.json()["id"]

        make_walk(
            store,
            child_id=child_id,
            day=START,
        )

        path = (
            f"/children/{child_id}/report"
            "?from=2026-11-01&to=2026-11-30"
        )

        assert client.get(path).status_code == 401

        assert client.get(
            path,
            headers=other,
        ).status_code == 403

        response = client.get(
            path,
            headers=owner,
        )

        assert response.status_code == 200

        data = response.json()

        # 기존 응답 구조 유지
        assert {
            "walks",
            "emotion",
            "mirror",
            "story",
            "sticker_days",
            "summary",
        }.issubset(data)

        assert data["summary"]["walks_started"] == 1

        assert (
            data["summary"]["completion_rate"]
            == 1.0
        )
