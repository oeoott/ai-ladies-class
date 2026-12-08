
"""학습 진단 서버 판정 및 응답 검증 테스트."""

import copy

import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


DEVICE = "device-placement-test"

PATH = f"/children/{DEVICE}/placement"


CORRECT_ANSWERS = [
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
]


@pytest.fixture(params=["memory", "cosmos"])
def env(request, monkeypatch):
    db = (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: db},
    )

    with TestClient(app) as client:
        yield client, db


def submit(client, answers, level="basic"):
    return client.post(
        PATH,
        json={
            "answers": answers,
            "level": level,
        },
    )


def test_server_determines_expand(env):
    client, db = env

    answers = copy.deepcopy(
        CORRECT_ANSWERS
    )

    # 클라이언트가 basic을 보내도 서버가 판단
    response = submit(
        client,
        answers,
        level="basic",
    )

    assert response.status_code == 201
    assert response.json()["level"] == "expand"

    saved = db.latest_placement(DEVICE)

    assert saved["level"] == "expand"
    assert saved["answers"] == answers


def test_server_determines_basic_from_wrong_answer(env):
    client, db = env

    answers = copy.deepcopy(
        CORRECT_ANSWERS
    )

    answers[0]["picks"] = [
        "sad",
        "joy",
    ]

    # 힌트를 사용하지 않았다고 보내더라도
    # 오답 이력이 있으면 기본 난이도
    response = submit(
        client,
        answers,
        level="expand",
    )

    assert response.status_code == 201
    assert response.json()["level"] == "basic"

    assert (
        db.latest_placement(DEVICE)["level"]
        == "basic"
    )


def test_server_determines_basic_from_hint(env):
    client, db = env

    answers = copy.deepcopy(
        CORRECT_ANSWERS
    )

    answers[1]["used_hint"] = True

    response = submit(
        client,
        answers,
        level="expand",
    )

    assert response.status_code == 201
    assert response.json()["level"] == "basic"


@pytest.mark.parametrize(
    "case",
    [
        "missing_question",
        "duplicate_question",
        "invalid_choice",
        "not_completed",
        "answer_after_correct",
    ],
)
def test_invalid_placement_is_not_saved(env, case):
    client, db = env

    answers = copy.deepcopy(
        CORRECT_ANSWERS
    )

    if case == "missing_question":
        answers.pop()

    elif case == "duplicate_question":
        answers[1] = copy.deepcopy(
            answers[0]
        )

    elif case == "invalid_choice":
        answers[0]["picks"] = [
            "anger",
            "joy",
        ]

    elif case == "not_completed":
        answers[0]["picks"] = [
            "sad"
        ]

    elif case == "answer_after_correct":
        answers[0]["picks"] = [
            "joy",
            "sad",
            "joy",
        ]

    response = submit(
        client,
        answers,
    )

    assert response.status_code == 422

    # 잘못된 진단 기록은 DB에 저장하지 않는다.
    assert db.latest_placement(
        DEVICE
    ) is None
