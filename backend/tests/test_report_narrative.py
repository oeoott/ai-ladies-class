
"""보호자 학습 결과 자연어 요약 테스트."""

from datetime import date

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services.report_narrative import render_narrative
from app.services.report_trends import build_trends
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


CHILD_ID = "kid-report-narrative"

START = date(2026, 11, 23)
END = date(2026, 11, 29)

PREVIOUS_DAY = date(2026, 11, 16)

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
    child_id=CHILD_ID,
):
    walk = store.create_walk(
        child_id=child_id,
        topic_id="joy",
        level="basic",
        day=day,
        review=review,
    )

    walk.status = status

    store.save_walk(walk)

    return walk


def narrative(store):
    return build_trends(
        store,
        CHILD_ID,
        START,
        END,
        "week",
    ).narrative


# ---------- 학습 기록 없음 ----------

def test_empty_narrative(store):
    result = narrative(store)

    assert "산책 기록이 없어요" in result.participation

    assert "응답 기록이 없어요" in result.emotion

    assert "연습 기록이 없어요" in result.mirror

    assert "응답 기록이 없어요" in result.story

    assert any(
        "기록이 부족해요" in message
        for message in result.comparison
    )

    assert "정답률은 0%" not in result.emotion


# ---------- 복합 학습 기록 ----------

def test_narrative_describes_actual_learning_records(store):
    walk = make_walk(store)

    store.give_sticker(
        CHILD_ID,
        START,
    )

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
    )

    store.add_attempt(
        walk,
        "emotion",
        correct=False,
        used_hint=True,
    )

    store.add_attempt(
        walk,
        "mirror",
        mode="touch",
        skipped=True,
        end_reason="skipped",
    )

    store.add_attempt(
        walk,
        "story_action",
        action_index=0,
    )

    conv = store.create_conversation(walk)

    conv["turn"] = 1

    conv["turns"] = [
        {
            "resolved_by": "button",
            "input_mode": "picture",
        }
    ]

    store.save_conversation(conv)

    result = narrative(store)

    assert "총 1일" in result.participation

    assert (
        "일반 산책 1회 중 1회를 완료"
        in result.participation
    )

    assert "정답률은 50%" in result.emotion

    assert "힌트 사용률은 50%" in result.emotion

    assert "건너뛰기 기록은 1회" in result.mirror

    assert "총 1턴" in result.story


# ---------- 실제 0%와 기록 없음 구분 ----------

def test_zero_accuracy_is_not_missing_data(store):
    walk = make_walk(store)

    store.add_attempt(
        walk,
        "emotion",
        correct=False,
        used_hint=False,
    )

    result = narrative(store)

    assert "정답률은 0%" in result.emotion

    assert "힌트 사용률은 0%" in result.emotion

    assert "응답 기록이 없어요" not in result.emotion


# ---------- 이전 기간 변화량 ----------

def test_narrative_describes_period_changes(store):
    previous = make_walk(
        store,
        day=PREVIOUS_DAY,
        status="stopped",
    )

    current = make_walk(
        store,
        day=START,
    )

    store.add_attempt(
        previous,
        "emotion",
        correct=False,
        used_hint=True,
    )

    store.add_attempt(
        current,
        "emotion",
        correct=True,
        used_hint=False,
    )

    result = narrative(store)

    comparison = "\n".join(
        result.comparison
    )

    assert (
        "감정 탐색 정답률이(가) 이전 기간보다 "
        "100%p 증가"
        in comparison
    )

    assert (
        "힌트 사용률이(가) 이전 기간보다 "
        "100%p 감소"
        in comparison
    )

    assert (
        "일반 산책 완료 횟수이(가) 이전 기간보다 "
        "1회 증가"
        in comparison
    )

    assert "산책 참여 날짜은(는)" in comparison


# ---------- 개인정보 보호 및 이메일 변환 ----------

def test_rendered_narrative_excludes_private_records(store):
    walk = make_walk(store)

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
        selected=["PRIVATE_SELECTED_WORD"],
    )

    conv = store.create_conversation(walk)

    conv["turn"] = 1

    conv["turns"] = [
        {
            "said": "PRIVATE_CHILD_MESSAGE",
            "reply": "PRIVATE_AI_REPLY",
            "input_mode": "picture",
            "resolved_by": "button",
        }
    ]

    store.save_conversation(conv)

    result = narrative(store)

    text = render_narrative(result)

    assert "[학습 참여]" in text
    assert "[감정 탐색]" in text
    assert "[표정 거울]" in text
    assert "[동화 및 대화]" in text
    assert "[이전 기간 비교]" in text

    assert "PRIVATE_SELECTED_WORD" not in text
    assert "PRIVATE_CHILD_MESSAGE" not in text
    assert "PRIVATE_AI_REPLY" not in text

    assert "임상적 상태" in text

    assert "평가하는 자료는 아닙니다" in text


# ---------- API 연동 및 권한 검증 ----------

def test_report_trends_returns_narrative(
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
                ),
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
        )

        path = (
            f"/children/{child_id}/report/trends"
            "?from=2026-11-23"
            "&to=2026-11-29"
            "&unit=week"
        )

        assert client.get(
            path
        ).status_code == 401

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

        assert {
            "current",
            "previous",
            "change",
            "periods",
            "narrative",
        }.issubset(data)

        assert {
            "participation",
            "emotion",
            "mirror",
            "story",
            "comparison",
            "notice",
            "details",
        } == set(data["narrative"])

        assert isinstance(
            data["narrative"]["details"],
            list,
        )

        assert all(
            isinstance(item, str)
            for item in data["narrative"]["details"]
        )

        assert (
            "일반 산책 1회 중 1회를 완료"
            in data["narrative"]["participation"]
        )
