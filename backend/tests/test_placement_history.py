
"""레벨 테스트 입력 검증 및 진단 이력 조회 테스트."""

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase
from .test_auth import SECRET
from .test_report import guardian


# ---------- 테스트 환경 ----------

@pytest.fixture(params=["memory", "cosmos"])
def env(request, monkeypatch):

    store = (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )

    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(
            jwt_secret=SECRET,
        ),
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: store},
    )

    with TestClient(app) as client:
        yield client, store


def placement_path(child_id):
    return f"/children/{child_id}/placement"


def history_path(child_id):
    return (
        f"/children/{child_id}"
        "/placement/history"
    )


def placement_body(
    wrong_count=0,
    level="expand",
):
    """레벨 테스트 요청 데이터 생성."""

    return {
        "answers": [
            {
                "target": "joy",
                "picks": (
                    ["sad"] * wrong_count
                    + ["joy"]
                ),
                "used_hint": wrong_count > 0,
            },
            {
                "target": "surprise",
                "picks": ["surprise"],
                "used_hint": False,
            },
        ],
        "level": level,
    }


# ---------- 반복 오답 입력 허용 ----------

@pytest.mark.parametrize(
    "pick_count",
    [5, 256],
)
def test_repeated_wrong_answers_are_accepted(
    env,
    pick_count,
):

    client, store = env

    headers, child_id = guardian(client)

    body = placement_body(
        wrong_count=pick_count - 1,
        level="expand",
    )

    response = client.post(
        placement_path(child_id),
        headers=headers,
        json=body,
    )

    assert response.status_code == 201

    result = response.json()

    # 클라이언트가 expand를 전달해도
    # 서버는 오답 기록을 근거로 basic을 판정한다.
    assert result["level"] == "basic"

    assert len(
        result["answers"][0]["picks"]
    ) == pick_count

    saved = store.latest_placement(
        child_id
    )

    assert saved["level"] == "basic"


# ---------- 과도한 입력 차단 ----------

def test_placement_pick_limit(env):

    client, store = env

    headers, child_id = guardian(client)

    # 오답 256회 + 정답 1회 = 총 257개
    body = placement_body(
        wrong_count=256,
    )

    response = client.post(
        placement_path(child_id),
        headers=headers,
        json=body,
    )

    assert response.status_code == 422

    assert store.latest_placement(
        child_id
    ) is None


# ---------- Boolean 타입 검증 ----------

def test_hint_value_requires_boolean(env):

    client, store = env

    headers, child_id = guardian(client)

    body = placement_body()

    # 문자열 true는 실제 Boolean이 아니다.
    body["answers"][0]["used_hint"] = "true"

    response = client.post(
        placement_path(child_id),
        headers=headers,
        json=body,
    )

    assert response.status_code == 422

    assert store.latest_placement(
        child_id
    ) is None


# ---------- 진단 이력이 없는 경우 ----------

def test_empty_placement_history(env):

    client, store = env

    headers, child_id = guardian(client)

    response = client.get(
        history_path(child_id),
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "child_id": child_id,
        "total": 0,
        "limit": 20,
        "offset": 0,
        "items": [],
    }


# ---------- 진단 이력 정렬 및 데이터 분리 ----------

def test_history_is_sorted_and_filtered(env):

    client, store = env

    headers, child_id = guardian(
        client,
        "owner@example.com",
    )

    _, other_child_id = guardian(
        client,
        "other@example.com",
    )

    basic_answers = placement_body(
        wrong_count=1,
    )["answers"]

    expand_answers = placement_body(
        wrong_count=0,
    )["answers"]

    # 저장 순서와 시간 순서를 다르게 구성
    newest = store.add_placement(
        child_id,
        expand_answers,
        "expand",
        created_at="2026-12-01T05:00:00+00:00",
    )

    oldest = store.add_placement(
        child_id,
        basic_answers,
        "basic",
        created_at="2026-11-20T05:00:00+00:00",
    )

    middle = store.add_placement(
        child_id,
        basic_answers,
        "basic",
        created_at="2026-11-25T05:00:00+00:00",
    )

    # 다른 아동의 레벨 테스트
    store.add_placement(
        other_child_id,
        expand_answers,
        "expand",
        created_at="2026-12-01T06:00:00+00:00",
    )

    # 일반 감정 학습 기록
    walk = store.create_walk(
        child_id=child_id,
        topic_id="joy",
        level="basic",
        day=__import__("datetime").date(
            2026, 11, 30
        ),
        review=False,
    )

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
    )

    response = client.get(
        history_path(child_id),
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 3

    assert [
        item["id"]
        for item in data["items"]
    ] == [
        newest["id"],
        middle["id"],
        oldest["id"],
    ]

    # 진단 이력은 필요한 요약 데이터만 제공
    for item in data["items"]:

        assert set(item) == {
            "id",
            "level",
            "created_at",
        }


# ---------- 레벨 테스트 재실시 ----------

def test_retest_updates_latest_and_keeps_history(env):

    client, store = env

    headers, child_id = guardian(client)

    # 첫 번째 테스트: 오답 기록 존재
    first = client.post(
        placement_path(child_id),
        headers=headers,
        json=placement_body(
            wrong_count=2,
            level="expand",
        ),
    )

    assert first.status_code == 201

    assert first.json()["level"] == "basic"

    # 두 번째 테스트: 도움 없이 모두 정답
    second = client.post(
        placement_path(child_id),
        headers=headers,
        json=placement_body(
            wrong_count=0,
            level="basic",
        ),
    )

    assert second.status_code == 201

    assert second.json()["level"] == "expand"

    # 기존 최신 결과 조회 API
    latest = client.get(
        placement_path(child_id),
        headers=headers,
    )

    assert latest.status_code == 200

    assert latest.json()["level"] == "expand"

    # 신규 이력 조회 API
    history = client.get(
        history_path(child_id),
        headers=headers,
    )

    assert history.status_code == 200

    data = history.json()

    assert data["total"] == 2

    assert [
        item["level"]
        for item in data["items"]
    ] == ["expand", "basic"]


# ---------- 보호자 접근 권한 ----------

def test_history_requires_guardian_and_owner(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    path = history_path(child_id)

    # 로그인하지 않은 사용자
    assert client.get(
        path
    ).status_code == 401

    # 다른 보호자
    assert client.get(
        path,
        headers=other,
    ).status_code == 403

    # 아동의 보호자
    assert client.get(
        path,
        headers=owner,
    ).status_code == 200

    # 로그인하지 않은 기기의 이력 조회도 제한
    assert client.get(
        history_path("device-test")
    ).status_code == 401


# ---------- 페이지 단위 조회 ----------

def test_history_pagination_and_validation(env):

    client, store = env

    headers, child_id = guardian(client)

    answers = placement_body()["answers"]

    ids = []

    for day in range(1, 6):

        record = store.add_placement(
            child_id,
            answers,
            "expand",
            created_at=(
                f"2026-11-{day:02d}"
                "T05:00:00+00:00"
            ),
        )

        ids.append(record["id"])

    path = history_path(child_id)

    response = client.get(
        path + "?limit=2&offset=0",
        headers=headers,
    )

    assert response.status_code == 200

    first_page = response.json()

    assert first_page["total"] == 5

    assert [
        item["id"]
        for item in first_page["items"]
    ] == [ids[4], ids[3]]

    response = client.get(
        path + "?limit=2&offset=2",
        headers=headers,
    )

    assert response.status_code == 200

    assert [
        item["id"]
        for item in response.json()["items"]
    ] == [ids[2], ids[1]]

    response = client.get(
        path + "?limit=2&offset=5",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["items"] == []

    # 잘못된 페이지 요청
    for query in (
        "?limit=0",
        "?limit=101",
        "?offset=-1",
    ):

        response = client.get(
            path + query,
            headers=headers,
        )

        assert response.status_code == 422
