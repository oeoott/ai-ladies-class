
"""기간별 학습 추이 및 이전 기간 비교 테스트."""

from datetime import date

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services.report_trends import build_trends
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


CHILD_ID = "kid-report-trends"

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
    day,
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


# ---------- 데이터가 없는 기간 ----------

def test_empty_trends(store):
    result = build_trends(
        store,
        CHILD_ID,
        date(2026, 11, 23),
        date(2026, 11, 29),
        "week",
    )

    assert result.current.summary.active_days == 0

    assert result.previous.summary.active_days == 0

    assert result.change.active_days == 0

    assert result.change.walks_completed == 0

    assert result.change.completion_rate_pp is None

    assert result.change.emotion_accuracy_pp is None

    assert result.change.emotion_hint_rate_pp is None

    assert len(result.periods) == 1

    assert result.periods[0].partial is False


# ---------- 이전 기간 비교 ----------

def test_compare_equal_length_periods(store):
    # 이전 기간: 11월 1일 ~ 7일
    first = make_walk(
        store,
        date(2026, 11, 1),
    )

    second = make_walk(
        store,
        date(2026, 11, 2),
        status="stopped",
    )

    store.add_attempt(
        first,
        "emotion",
        correct=True,
        used_hint=False,
    )

    store.add_attempt(
        second,
        "emotion",
        correct=False,
        used_hint=True,
    )

    # 현재 기간: 11월 8일 ~ 14일
    third = make_walk(
        store,
        date(2026, 11, 8),
    )

    fourth = make_walk(
        store,
        date(2026, 11, 9),
    )

    make_walk(
        store,
        date(2026, 11, 9),
        review=True,
    )

    for walk in (third, fourth):
        store.add_attempt(
            walk,
            "emotion",
            correct=True,
            used_hint=False,
        )

    result = build_trends(
        store,
        CHILD_ID,
        date(2026, 11, 8),
        date(2026, 11, 14),
        "week",
    )

    assert result.previous.from_day == date(
        2026, 11, 1
    )

    assert result.previous.to_day == date(
        2026, 11, 7
    )

    assert result.current.summary.period_days == 7

    assert result.previous.summary.period_days == 7

    assert (
        result.previous.summary.completion_rate
        == 0.5
    )

    assert (
        result.current.summary.completion_rate
        == 1.0
    )

    assert result.change.walks_completed == 1

    assert result.change.completion_rate_pp == 50.0

    assert result.change.emotion_accuracy_pp == 50.0

    assert result.change.emotion_hint_rate_pp == -50.0

    # 같은 날짜의 복습은 참여 날짜를 늘리지 않는다.
    assert result.current.summary.active_days == 2

    assert result.change.active_days == 0


def test_missing_previous_data_is_not_zero_percent(store):
    walk = make_walk(
        store,
        date(2026, 11, 23),
    )

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
    )

    result = build_trends(
        store,
        CHILD_ID,
        date(2026, 11, 23),
        date(2026, 11, 29),
        "week",
    )

    assert result.current.summary.emotion_accuracy == 1.0

    assert result.previous.summary.emotion_accuracy is None

    assert result.change.emotion_accuracy_pp is None

    assert result.change.walks_completed == 1


# ---------- 주간 집계 ----------

def test_weekly_buckets_include_partial_periods(store):
    # 조회 범위: 수요일 ~ 다음다음 주 화요일
    for day in (4, 9, 15, 17):
        make_walk(
            store,
            date(2026, 11, day),
        )

    # 범위 밖의 기록은 제외
    make_walk(
        store,
        date(2026, 11, 18),
    )

    result = build_trends(
        store,
        CHILD_ID,
        date(2026, 11, 4),
        date(2026, 11, 17),
        "week",
    )

    assert [
        (
            p.from_day,
            p.to_day,
            p.partial,
            p.summary.active_days,
        )
        for p in result.periods
    ] == [
        (
            date(2026, 11, 4),
            date(2026, 11, 8),
            True,
            1,
        ),
        (
            date(2026, 11, 9),
            date(2026, 11, 15),
            False,
            2,
        ),
        (
            date(2026, 11, 16),
            date(2026, 11, 17),
            True,
            1,
        ),
    ]

    assert result.current.summary.active_days == 4


# ---------- 월간 집계 ----------

def test_monthly_buckets_across_year_boundary(store):
    for day in (
        date(2026, 12, 31),
        date(2027, 1, 1),
        date(2027, 1, 20),
        date(2027, 2, 2),
    ):
        make_walk(store, day)

    result = build_trends(
        store,
        CHILD_ID,
        date(2026, 12, 30),
        date(2027, 2, 2),
        "month",
    )

    assert [
        p.summary.walks_completed
        for p in result.periods
    ] == [1, 2, 1]

    assert [
        p.partial
        for p in result.periods
    ] == [True, False, True]

    assert result.periods[1].from_day == date(
        2027, 1, 1
    )

    assert result.periods[1].to_day == date(
        2027, 1, 31
    )


# ---------- DB 반복 조회 방지 ----------

def test_trends_fetch_records_only_once(
    store,
    monkeypatch,
):
    make_walk(
        store,
        date(2026, 11, 1),
    )

    methods = (
        "list_walks",
        "list_attempts",
        "list_conversations",
        "sticker_days",
    )

    calls = {
        name: 0
        for name in methods
    }

    for name in methods:

        original = getattr(store, name)

        def counted(
            *args,
            _name=name,
            _original=original,
            **kwargs,
        ):
            calls[_name] += 1

            return _original(
                *args,
                **kwargs,
            )

        monkeypatch.setattr(
            store,
            name,
            counted,
        )

    result = build_trends(
        store,
        CHILD_ID,
        date(2026, 8, 1),
        date(2026, 11, 30),
        "month",
    )

    assert len(result.periods) == 4

    assert calls == {
        name: 1
        for name in methods
    }


# ---------- API 테스트 환경 ----------

@pytest.fixture
def api(store, monkeypatch):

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

        headers = signup(
            client,
            "owner@example.com",
        )

        response = client.post(
            "/children",
            headers=headers,
            json={
                "nickname": "하늘",
                "character": "rabbit",
            },
        )

        assert response.status_code == 201

        child_id = response.json()["id"]

        yield client, child_id, headers


def signup(client, email):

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


# ---------- API 권한 및 응답 ----------

def test_trends_api_authorization(api):
    client, child_id, owner = api

    other = signup(
        client,
        "other@example.com",
    )

    path = (
        f"/children/{child_id}/report/trends"
        "?from=2026-11-01"
        "&to=2026-11-30"
        "&unit=month"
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

    result = response.json()

    assert result["child_id"] == child_id

    assert result["unit"] == "month"

    assert len(result["periods"]) == 1

    assert result["periods"][0]["partial"] is False

    assert {
        "current",
        "previous",
        "change",
        "periods",
    }.issubset(result)


# ---------- 잘못된 요청 ----------

@pytest.mark.parametrize(
    "query",
    [
        "from=2026-11-30&to=2026-11-01",

        "from=2025-01-01&to=2026-11-30",

        "unit=day",

        "from=0001-01-01&to=0001-01-05",

        "from=invalid",
    ],
)
def test_invalid_trends_query(api, query):
    client, child_id, headers = api

    response = client.get(
        f"/children/{child_id}/report/trends?{query}",
        headers=headers,
    )

    assert response.status_code == 422
