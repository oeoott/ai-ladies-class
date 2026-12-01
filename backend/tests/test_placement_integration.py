
"""레벨 테스트부터 학습, 보상, 리포트까지 통합 검증."""

from dataclasses import replace

import pytest

from app import config

from .test_placement_history import env
from .test_report import guardian
from .test_walk_level import save_placement, start_walk


DAY = "2026-12-01"


# ---------- 공통 테스트 설정 ----------

def enable_strict_learning(monkeypatch):
    """서버 난이도 및 학습 완료 검증을 활성화한다."""

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            placement_level_sync=True,
            learning_completion_required=True,
        ),
    )


def get_progress(client, walk_id, headers=None):

    response = client.get(
        f"/walks/{walk_id}/progress",
        headers=headers or {},
    )

    assert response.status_code == 200

    return response.json()


def get_report(client, child_id, headers):

    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={
            "from": DAY,
            "to": DAY,
        },
    )

    assert response.status_code == 200

    return response.json()


# ---------- 전체 학습 진행 ----------

def finish_learning(
    client,
    walk_id,
    level,
    headers=None,
):

    headers = headers or {}

    # 학습 1: 감정 이미지 학습
    selected = (
        ["기뻐요"]
        if level == "basic"
        else ["기뻐요", "즐거워요"]
    )

    emotion = client.post(
        f"/lessons/emotion/walks/{walk_id}/answer",
        headers=headers,
        json={
            "selected": selected,
            "used_hint": False,
        },
    )

    assert emotion.status_code == 200
    assert emotion.json()["correct"] is True

    progress = get_progress(
        client,
        walk_id,
        headers,
    )

    assert progress["emotion_completed"] is True

    # 학습 2: 감정 미러링
    mirror = client.post(
        f"/lessons/mirror/walks/{walk_id}/record",
        headers=headers,
        json={
            "mode": "touch",
            "score": None,
            "skipped": False,
        },
    )

    assert mirror.status_code == 200

    progress = get_progress(
        client,
        walk_id,
        headers,
    )

    assert progress["mirror_completed"] is True

    # 학습 3: 동화 행동 선택
    action = client.post(
        f"/lessons/story/walks/{walk_id}/action",
        headers=headers,
        json={
            "action_index": 0,
        },
    )

    assert action.status_code == 200

    # 이야기 속 친구와 대화 시작
    talk = client.post(
        f"/lessons/story/walks/{walk_id}/talk",
        headers=headers,
    )

    assert talk.status_code == 200

    conversation_id = talk.json()["conversation_id"]

    # 첫 번째 대화
    first = client.post(
        f"/conversations/{conversation_id}/turn",
        headers=headers,
        json={
            "choice_index": 0,
            "input_mode": "picture",
        },
    )

    assert first.status_code == 200

    # 두 번째 대화
    if not first.json()["finished"]:

        second = client.post(
            f"/conversations/{conversation_id}/turn",
            headers=headers,
            json={
                "choice_index": 1,
                "input_mode": "picture",
            },
        )

        assert second.status_code == 200

    # 세 가지 학습 활동의 완료 상태 검증
    progress = get_progress(
        client,
        walk_id,
        headers,
    )

    assert progress["emotion_completed"] is True
    assert progress["mirror_completed"] is True
    assert progress["story_completed"] is True

    assert progress["completed_steps"] == 3
    assert progress["total_steps"] == 3

    assert progress["progress_percent"] == 100

    assert progress["ready_to_complete"] is True

    assert progress["missing_steps"] == []

    # 산책 완료 및 스티커 지급
    completed = client.post(
        f"/walks/{walk_id}/complete",
        headers=headers,
    )

    assert completed.status_code == 200

    result = completed.json()

    assert result["walk"]["status"] == "completed"
    assert result["walk"]["level"] == level

    return result


# ---------- 1. Basic / Expand 전체 학습 통합 ----------

@pytest.mark.parametrize(
    "saved_level,requested_level",
    [
        ("basic", "expand"),
        ("expand", "basic"),
    ],
)
def test_placement_to_report_full_flow(
    env,
    monkeypatch,
    saved_level,
    requested_level,
):

    client, store = env

    enable_strict_learning(monkeypatch)

    # 보호자 및 아동 프로필 생성
    headers, child_id = guardian(client)

    # 서버 레벨 테스트
    placement = save_placement(
        client,
        child_id,
        headers,
        level=saved_level,
    )

    assert placement["level"] == saved_level

    # 반대 난이도로 산책 시작 요청
    response = start_walk(
        client,
        child_id,
        headers,
        level=requested_level,
    )

    assert response.status_code == 200

    walk = response.json()

    # 서버 판정 난이도 우선 적용
    assert walk["level"] == saved_level

    walk_id = walk["id"]

    # 학습하지 않은 상태에서 완료 요청 차단
    premature = client.post(
        f"/walks/{walk_id}/complete",
        headers=headers,
    )

    assert premature.status_code == 409

    assert store.sticker_days(child_id) == []

    # 학습 1 → 2 → 3 수행
    completed = finish_learning(
        client,
        walk_id,
        saved_level,
        headers,
    )

    assert completed["sticker_given"] is True
    assert completed["sticker_count"] == 1

    # 동일 완료 요청 재전송
    repeated = client.post(
        f"/walks/{walk_id}/complete",
        headers=headers,
    )

    assert repeated.status_code == 200

    assert repeated.json()["sticker_given"] is False
    assert repeated.json()["sticker_count"] == 1

    # 최종 보호자 리포트 검증
    report = get_report(
        client,
        child_id,
        headers,
    )

    summary = report["summary"]

    assert summary["walks_started"] == 1
    assert summary["walks_completed"] == 1

    assert summary["completion_rate"] == 1.0

    assert summary["emotion_answers"] == 1
    assert summary["emotion_correct"] == 1
    assert summary["emotion_accuracy"] == 1.0

    assert summary["mirror_recorded_walks"] == 1

    assert summary["story_participating_walks"] == 1
    assert summary["story_turns"] >= 1

    assert summary["reward_days"] == 1

    assert report["sticker_days"] == [DAY]


# ---------- 2. 레벨 재검사 및 기존 학습 보존 ----------

def test_retest_preserves_existing_walk_and_report(
    env,
    monkeypatch,
):

    client, store = env

    enable_strict_learning(monkeypatch)

    headers, child_id = guardian(client)

    # 최초 레벨 테스트: Basic
    save_placement(
        client,
        child_id,
        headers,
        level="basic",
    )

    first = start_walk(
        client,
        child_id,
        headers,
        level="expand",
    )

    assert first.status_code == 200

    first_walk_id = first.json()["id"]

    assert first.json()["level"] == "basic"

    # 학습 도중 재검사: Expand
    save_placement(
        client,
        child_id,
        headers,
        level="expand",
    )

    # 이전 학습 난이도는 유지되어야 한다.
    old_walk = store.get_walk(first_walk_id)

    assert old_walk.level == "basic"

    # 이전 Basic 학습 정상 완료
    first_completed = finish_learning(
        client,
        first_walk_id,
        "basic",
        headers,
    )

    assert first_completed["sticker_given"] is True

    # 새 산책에는 최신 Expand 난이도 적용
    second = start_walk(
        client,
        child_id,
        headers,
        level="basic",
    )

    assert second.status_code == 200

    second_walk_id = second.json()["id"]

    assert second.json()["level"] == "expand"

    second_completed = finish_learning(
        client,
        second_walk_id,
        "expand",
        headers,
    )

    # 같은 날짜의 두 번째 완료는 스티커 추가 지급 없음
    assert second_completed["sticker_given"] is False
    assert second_completed["sticker_count"] == 1

    # 두 학습의 난이도는 각각 유지
    assert store.get_walk(first_walk_id).level == "basic"
    assert store.get_walk(second_walk_id).level == "expand"

    # 진단 이력도 유지
    history = client.get(
        f"/children/{child_id}/placement/history",
        headers=headers,
    )

    assert history.status_code == 200

    assert history.json()["total"] == 2

    assert [
        item["level"]
        for item in history.json()["items"]
    ] == ["expand", "basic"]

    # 두 번의 학습과 한 번의 보상
    report = get_report(
        client,
        child_id,
        headers,
    )

    summary = report["summary"]

    assert summary["walks_started"] == 2
    assert summary["walks_completed"] == 2

    assert summary["emotion_answers"] == 2
    assert summary["emotion_correct"] == 2

    assert summary["mirror_recorded_walks"] == 2

    assert summary["story_participating_walks"] == 2

    assert summary["reward_days"] == 1


# ---------- 3. 기기 학습 후 계정 연결 ----------

def test_device_learning_to_guardian_report(
    env,
    monkeypatch,
):

    client, store = env

    enable_strict_learning(monkeypatch)

    device_id = (
        "device-3f2b8c1e-9a4d-4e6f-8b7a-1c2d3e4f5a6b"
    )

    # 비로그인 상태의 레벨 테스트
    save_placement(
        client,
        device_id,
        level="expand",
    )

    # 비로그인 상태의 산책 시작
    started = start_walk(
        client,
        device_id,
        level="basic",
    )

    assert started.status_code == 200

    walk_id = started.json()["id"]

    assert started.json()["level"] == "expand"

    # 비로그인 상태에서 전체 학습 완료
    completed = finish_learning(
        client,
        walk_id,
        "expand",
    )

    assert completed["sticker_given"] is True

    # 보호자 계정 및 아동 프로필 생성
    headers, child_id = guardian(client)

    # 기기 기록 연결
    linked = client.post(
        f"/children/{child_id}/link-device",
        headers=headers,
        json={
            "device_child_id": device_id,
        },
    )

    assert linked.status_code == 200

    # 기존 레벨 결과 유지
    placement = store.latest_placement(child_id)

    assert placement["level"] == "expand"

    # 기존 산책 ID와 난이도 유지
    moved = store.get_walk(walk_id)

    assert moved.child_id == child_id
    assert moved.level == "expand"

    assert moved.status == "completed"

    # 기기 쪽 기록이 프로필로 이전되었는지 확인
    assert store.list_walks(device_id) == []
    assert store.latest_placement(device_id) is None

    # 보호자 계정에서 레벨 이력 확인
    history = client.get(
        f"/children/{child_id}/placement/history",
        headers=headers,
    )

    assert history.status_code == 200
    assert history.json()["total"] == 1

    # 보호자 리포트에 이전된 학습 기록 반영
    report = get_report(
        client,
        child_id,
        headers,
    )

    summary = report["summary"]

    assert summary["walks_completed"] == 1
    assert summary["emotion_correct"] == 1

    assert summary["mirror_recorded_walks"] == 1

    assert summary["story_participating_walks"] == 1
    assert summary["reward_days"] == 1

    # 기기 연결 이후 비로그인 접근 차단
    unauthorized = client.get(
        f"/walks/{walk_id}",
    )

    assert unauthorized.status_code == 401

    # 새로운 일반 학습에도 이전된 난이도 적용
    next_walk = start_walk(
        client,
        child_id,
        headers,
        level="basic",
    )

    assert next_walk.status_code == 200
    assert next_walk.json()["level"] == "expand"
