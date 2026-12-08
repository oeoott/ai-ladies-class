
"""학습 단계별 완료 상태 및 산책 완료 조건 검증."""

from dataclasses import replace

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


DEVICE = "device-learning-test"

SECRET = "test-secret-0123456789-abcdefghijklmnop"


@pytest.fixture(params=["memory", "cosmos"])
def env(request, monkeypatch):
    db = (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )

    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(
            jwt_secret=SECRET,
            learning_completion_required=True,
        ),
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: db},
    )

    with TestClient(app) as client:
        yield client, db


def start(client, **kwargs):
    response = client.post(
        "/walks",
        json={
            "child_id": DEVICE,
            "topic_id": "joy",
            "level": "basic",
            "day": "2026-11-30",
            **kwargs,
        },
    )

    assert response.status_code == 200

    return response.json()["id"]


def progress(client, walk_id):
    response = client.get(
        f"/walks/{walk_id}/progress"
    )

    assert response.status_code == 200

    return response.json()


def emotion(client, walk_id, correct=True):
    response = client.post(
        f"/lessons/emotion/walks/{walk_id}/answer",
        json={
            "selected": [
                "기뻐요" if correct else "슬퍼요"
            ],
        },
    )

    assert response.status_code == 200

    return response.json()


def mirror(client, walk_id, **kwargs):
    response = client.post(
        f"/lessons/mirror/walks/{walk_id}/record",
        json={
            "mode": "touch",
            "score": None,
            **kwargs,
        },
    )

    assert response.status_code == 200


def story_action(client, walk_id):
    response = client.post(
        f"/lessons/story/walks/{walk_id}/action",
        json={"action_index": 0},
    )

    assert response.status_code == 200


def story_talk(client, walk_id):
    response = client.post(
        f"/lessons/story/walks/{walk_id}/talk"
    )

    assert response.status_code == 200

    return response.json()["conversation_id"]


def story_turn(client, conversation_id):
    response = client.post(
        f"/conversations/{conversation_id}/turn",
        json={"choice_index": 0},
    )

    assert response.status_code == 200


def finish(client, walk_id):
    return client.post(
        f"/walks/{walk_id}/complete"
    )


def test_initial_progress(env):
    client, db = env

    walk_id = start(client)

    result = progress(client, walk_id)

    assert result["completed_steps"] == 0
    assert result["progress_percent"] == 0
    assert result["ready_to_complete"] is False

    assert result["missing_steps"] == [
        "emotion",
        "mirror",
        "story",
    ]


def test_progress_updates_from_learning_records(env):
    client, db = env

    walk_id = start(client)

    # 학습 1 완료
    emotion(client, walk_id)

    result = progress(client, walk_id)

    assert result["emotion_completed"] is True
    assert result["completed_steps"] == 1
    assert result["progress_percent"] == 33

    # 학습 2 완료
    mirror(client, walk_id)

    result = progress(client, walk_id)

    assert result["mirror_completed"] is True
    assert result["completed_steps"] == 2
    assert result["progress_percent"] == 67

    # 학습 3 행동 선택만으로는 완료 아님
    story_action(client, walk_id)

    assert progress(
        client, walk_id
    )["story_completed"] is False

    # 대화 시작만으로도 완료 아님
    conversation_id = story_talk(
        client,
        walk_id,
    )

    assert progress(
        client, walk_id
    )["story_completed"] is False

    # 정상 대화 1턴 완료
    story_turn(client, conversation_id)

    result = progress(client, walk_id)

    assert result["completed_steps"] == 3
    assert result["progress_percent"] == 100
    assert result["ready_to_complete"] is True
    assert result["missing_steps"] == []


def test_incorrect_emotion_and_exited_mirror(env):
    client, db = env

    walk_id = start(client)

    emotion(
        client,
        walk_id,
        correct=False,
    )

    mirror(
        client,
        walk_id,
        end_reason="exit",
    )

    result = progress(client, walk_id)

    assert result["emotion_completed"] is False
    assert result["mirror_completed"] is False
    assert result["completed_steps"] == 0

    # 기존 step 값이 2로 변경됐더라도
    # 실제 학습 완료 상태는 별도로 판단한다.
    assert result["ready_to_complete"] is False


def test_touch_and_intentional_skip_are_supported(env):
    client, db = env

    walk_id = start(client)

    mirror(
        client,
        walk_id,
        mode="touch",
        skipped=True,
        end_reason="skipped",
    )

    result = progress(client, walk_id)

    # 카메라와 유사도 점수 없이도 완료 가능
    assert result["mirror_completed"] is True
    assert result["completed_steps"] == 1


def test_records_from_other_walk_are_not_counted(env):
    client, db = env

    first = start(client)
    second = start(client)

    emotion(client, first)
    mirror(client, first)
    story_action(client, first)

    conversation_id = story_talk(
        client,
        first,
    )

    story_turn(client, conversation_id)

    assert progress(
        client, first
    )["completed_steps"] == 3

    assert progress(
        client, second
    )["completed_steps"] == 0


def test_incomplete_walk_cannot_receive_sticker(env):
    client, db = env

    walk_id = start(client)

    emotion(client, walk_id)
    mirror(client, walk_id)

    response = finish(client, walk_id)

    assert response.status_code == 409

    detail = response.json()["detail"]

    assert detail["missing_steps"] == ["story"]
    assert detail["completed_steps"] == 2

    # 완료 요청이 실패해도 산책 상태를 유지
    saved = db.get_walk(walk_id)

    assert saved.status == "inProgress"

    # 스티커 지급되지 않음
    assert db.sticker_days(DEVICE) == []


def test_completed_learning_receives_sticker(env):
    client, db = env

    walk_id = start(client)

    emotion(client, walk_id)
    mirror(client, walk_id)
    story_action(client, walk_id)

    conversation_id = story_talk(
        client,
        walk_id,
    )

    story_turn(client, conversation_id)

    response = finish(client, walk_id)

    assert response.status_code == 200
    assert response.json()["sticker_given"] is True

    assert db.get_walk(
        walk_id
    ).status == "completed"

    assert len(
        db.sticker_days(DEVICE)
    ) == 1

    # 완료된 산책의 진행 상태도 조회 가능
    assert progress(
        client, walk_id
    )["progress_percent"] == 100


def test_legacy_completion_flow_is_preserved(
    env,
    monkeypatch,
):
    client, db = env

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            learning_completion_required=False,
        ),
    )

    walk_id = start(client)

    assert progress(
        client, walk_id
    )["completed_steps"] == 0

    # 기존 프론트엔드 및 오프라인 학습 방식 호환
    response = finish(client, walk_id)

    assert response.status_code == 200

    assert db.get_walk(
        walk_id
    ).status == "completed"


def test_progress_respects_child_ownership(env):
    client, db = env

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

    response = client.post(
        "/walks",
        headers=owner,
        json={
            "child_id": child_id,
            "topic_id": "joy",
        },
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    path = f"/walks/{walk_id}/progress"

    assert client.get(
        path,
        headers=owner,
    ).status_code == 200

    assert client.get(
        path,
        headers=other,
    ).status_code == 403

    assert client.get(path).status_code == 401


def test_learning_completion_setting(tmp_path):
    settings = config.load_settings(
        path=tmp_path / ".env",
        environ={
            "LEARNING_COMPLETION_REQUIRED": "true",
        },
    )

    assert settings.learning_completion_required is True

    with pytest.raises(ValueError):
        config.load_settings(
            path=tmp_path / ".env",
            environ={
                "LEARNING_COMPLETION_REQUIRED": "invalid",
            },
        )


def test_replay_walk_is_ready_when_its_chosen_play_is_done(env):
    # 놀이 골라서 다시 하기 (표정 거울): 그 놀이 하나만 마치면 완료할 수 있다
    client, _ = env
    walk_id = start(client, replay=True, replay_step=1)
    before = progress(client, walk_id)
    assert before["ready_to_complete"] is False and before["missing_steps"] == ["mirror"]
    mirror(client, walk_id)
    after = progress(client, walk_id)
    assert after["ready_to_complete"] is True and after["missing_steps"] == []
    assert client.post(f"/walks/{walk_id}/complete").status_code == 200
