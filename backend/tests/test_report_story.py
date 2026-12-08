
"""학습 3 이야기 및 AI 대화 상세 리포트 테스트."""

import json
from datetime import date

from .test_placement_history import env
from .test_report import guardian


START = date(2026, 12, 1)
END = date(2026, 12, 7)


def create_walk(
    store,
    child_id,
    topic_id="joy",
    day=START,
    review=False,
):
    return store.create_walk(
        child_id=child_id,
        topic_id=topic_id,
        level="basic",
        day=day,
        review=review,
    )


def turn(
    resolved_by="button",
    input_mode="picture",
):
    return {
        "said": "PRIVATE_CHILD_MESSAGE",
        "reply": "PRIVATE_FRIEND_REPLY",
        "input_mode": input_mode,
        "resolved_by": resolved_by,
    }


def save_conversation(
    store,
    walk,
    turns=None,
    **data,
):
    conversation = store.create_conversation(
        walk
    )

    turns = turns or []

    conversation["turns"] = turns

    conversation["turn"] = sum(
        item.get("resolved_by") != "fallback"
        for item in turns
    )

    conversation.update(data)

    store.save_conversation(conversation)

    return conversation


def add_action(store, walk):

    return store.add_attempt(
        walk,
        "story_action",
        action_index=0,
    )


def get_report(
    client,
    child_id,
    headers,
):
    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={
            "from": START.isoformat(),
            "to": END.isoformat(),
        },
    )

    assert response.status_code == 200

    return response.json()


def get_topics(detail):

    return {
        item["topic_id"]: item
        for item in detail["topics"]
    }


# ---------- 1. 빈 학습 기록 ----------

def test_empty_story_detail(env):

    client, store = env

    headers, child_id = guardian(client)

    report = get_report(
        client,
        child_id,
        headers,
    )

    detail = report["story_detail"]

    assert detail["action_records"] == 0
    assert detail["action_walks"] == 0

    assert detail["participating_walks"] == 0

    assert detail["completed_activity_walks"] == 0

    assert detail["conversations"] == 0

    assert detail["turns"] == 0

    assert detail["average_turns"] is None

    assert detail["extra_conversation_rate"] is None

    assert detail["fallback_rate"] is None

    assert detail["generation_calls"] == 0

    topics = get_topics(detail)

    assert {
        "joy",
        "surprise",
        "sad",
        "anger",
    } <= set(topics)

    for topic in topics.values():

        assert topic["conversations"] == 0

        assert topic["turns"] == 0


# ---------- 2. 감정 및 기간별 집계 ----------

def test_story_grouping_and_period_filter(env):

    client, store = env

    headers, child_id = guardian(client)

    _, other_child_id = guardian(
        client,
        "other@example.com",
    )

    # 기쁨: 행동 선택 + 대화 2턴
    joy = create_walk(
        store,
        child_id,
        topic_id="joy",
    )

    add_action(store, joy)
    add_action(store, joy)

    save_conversation(
        store,
        joy,
        turns=[
            turn("button", "picture"),
            turn("exact", "voice"),
        ],
        ended_by="maxTurns",
    )

    # 슬픔: 행동 선택만 수행
    sad = create_walk(
        store,
        child_id,
        topic_id="sad",
        review=True,
    )

    add_action(store, sad)

    # 놀람: 대화만 수행
    surprise = create_walk(
        store,
        child_id,
        topic_id="surprise",
    )

    save_conversation(
        store,
        surprise,
        turns=[
            turn("button", "picture"),
        ],
        ended_by="button",
    )

    # 기간 밖 학습
    old = create_walk(
        store,
        child_id,
        day=date(2026, 11, 30),
    )

    add_action(store, old)

    save_conversation(
        store,
        old,
        turns=[turn()],
    )

    # 다른 아동 학습
    other = create_walk(
        store,
        other_child_id,
    )

    add_action(store, other)

    save_conversation(
        store,
        other,
        turns=[turn()],
    )

    # 학습 1 기록은 제외
    store.add_attempt(
        joy,
        "emotion",
        correct=True,
    )

    report = get_report(
        client,
        child_id,
        headers,
    )

    detail = report["story_detail"]

    assert detail["action_records"] == 3
    assert detail["action_walks"] == 2

    assert detail["participating_walks"] == 3

    assert detail["completed_activity_walks"] == 1

    assert detail["conversations"] == 2

    assert detail["answered_conversations"] == 2

    assert detail["ended_conversations"] == 2

    assert detail["turns"] == 3

    assert detail["average_turns"] == 1.5

    assert detail["extra_conversations"] == 1

    assert detail["extra_conversation_rate"] == 0.5

    topics = get_topics(detail)

    assert topics["joy"]["action_records"] == 2
    assert topics["joy"]["turns"] == 2

    assert topics["sad"]["conversations"] == 0

    assert topics["surprise"]["turns"] == 1

    # 기존 리포트와 일치
    assert report["story"]["turns"] == 3
    assert report["story"]["conversations"] == 2


# ---------- 3. AI 처리 및 입력 방식 ----------

def test_ai_resolution_and_fallback_statistics(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
    )

    add_action(store, walk)

    save_conversation(
        store,
        walk,
        turns=[
            turn("button", "picture"),
            turn("exact", "voice"),
            turn("llm", "text"),
            {
                "said": None,
                "reply": None,
                "resolved_by": "fallback",
                "input_mode": "voice",
            },
        ],
        generated={
            "2026-12-01": 2,
            "2026-12-02": 1,
        },
        limited=1,
        safety=[
            {
                "blocked": True,
                "categories": ["Violence"],
            },
            {
                "blocked": False,
                "categories": [],
            },
        ],
        ended_by="button",
    )

    detail = get_report(
        client,
        child_id,
        headers,
    )["story_detail"]

    assert detail["turns"] == 3

    assert detail["input_modes"] == {
        "picture": 1,
        "voice": 1,
        "text": 1,
        "unknown": 0,
    }

    assert detail["resolved_by"] == {
        "button": 1,
        "exact": 1,
        "llm": 1,
        "fallback": 1,
        "unknown": 0,
    }

    assert detail["script_turns"] == 2

    assert detail["llm_turns"] == 1

    # AI 호출과 LLM 응답은 다른 지표
    assert detail["generation_calls"] == 3

    assert detail["fallback_to_picture"] == 1

    assert detail["fallback_rate"] == 0.25

    assert detail["safety_blocked"] == 1

    assert detail["generation_limited"] == 1


# ---------- 4. 종료 사유 및 추가 대화 ----------

def test_end_reasons_and_extra_conversations(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
    )

    save_conversation(
        store,
        walk,
        turns=[turn(), turn()],
        ended_by="maxTurns",
    )

    save_conversation(
        store,
        walk,
        turns=[turn()],
        ended_by="button",
    )

    # 응답 없이 종료
    save_conversation(
        store,
        walk,
        turns=[],
        ended_by="button",
    )

    # 대화 시작 후 종료 기록 없음
    save_conversation(
        store,
        walk,
        turns=[],
        ended_by=None,
    )

    detail = get_report(
        client,
        child_id,
        headers,
    )["story_detail"]

    assert detail["conversations"] == 4

    assert detail["answered_conversations"] == 2

    assert detail["ended_conversations"] == 3

    assert detail["ended_with_response"] == 2

    assert detail["end_reasons"] == {
        "button": 2,
        "max_turns": 1,
        "not_ended": 1,
        "unknown": 0,
    }

    assert detail["extra_conversations"] == 1

    assert detail["extra_conversation_rate"] == 0.5

    assert detail["participating_walks"] == 1

    # 행동 선택 기록이 없으므로
    # 기존 학습 3 완료 조건은 충족하지 않음
    assert detail["completed_activity_walks"] == 0


# ---------- 5. 과거 대화 기록 호환성 ----------

def test_legacy_story_records(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
    )

    save_conversation(
        store,
        walk,
        turns=[
            {
                "said": "이전 대화 기록",
                "reply": "이전 응답",
                "input_mode": "picture",
            },
            {
                "said": "이전 음성 기록",
                "reply": "이전 응답",
                "input_mode": "voice",
            },
        ],
        fallbacks=2,
        ended_by="button",
    )

    detail = get_report(
        client,
        child_id,
        headers,
    )["story_detail"]

    assert detail["turns"] == 2

    assert detail["resolved_by"]["unknown"] == 2

    assert detail["input_modes"]["picture"] == 1

    assert detail["input_modes"]["voice"] == 1

    assert detail["fallback_to_picture"] == 2

    assert detail["fallback_rate"] == 0.5

    # 과거 데이터 처리 방식을 임의 추정하지 않음
    assert detail["script_turns"] == 0

    assert detail["llm_turns"] == 0


# ---------- 6. 실제 이야기 및 대화 API 연동 ----------

def test_real_story_api_integration(env):

    client, store = env

    headers, child_id = guardian(client)

    walk = create_walk(
        store,
        child_id,
    )

    action = client.post(
        f"/lessons/story/walks/{walk.id}/action",
        headers=headers,
        json={
            "action_index": 0,
        },
    )

    assert action.status_code == 200

    started = client.post(
        f"/lessons/story/walks/{walk.id}/talk",
        headers=headers,
    )

    assert started.status_code == 200

    conversation_id = started.json()[
        "conversation_id"
    ]

    answered = client.post(
        f"/conversations/{conversation_id}/turn",
        headers=headers,
        json={
            "choice_index": 0,
            "input_mode": "picture",
        },
    )

    assert answered.status_code == 200

    ended = client.post(
        f"/conversations/{conversation_id}/end",
        headers=headers,
    )

    assert ended.status_code == 200

    detail = get_report(
        client,
        child_id,
        headers,
    )["story_detail"]

    assert detail["action_records"] == 1

    assert detail["conversations"] == 1

    assert detail["answered_conversations"] == 1

    assert detail["completed_activity_walks"] == 1

    assert detail["ended_conversations"] == 1

    assert detail["turns"] == 1

    assert detail["script_turns"] == 1

    assert detail["input_modes"]["picture"] == 1

    assert detail["generation_calls"] == 0

    assert detail["extra_conversation_rate"] == 0.0


# ---------- 7. 접근 권한 및 대화 개인정보 보호 ----------

def test_story_detail_privacy_and_owner(env):

    client, store = env

    owner, child_id = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    walk = create_walk(
        store,
        child_id,
    )

    conversation = save_conversation(
        store,
        walk,
        turns=[
            turn("llm", "voice"),
        ],
        ended_by="button",
    )

    path = f"/children/{child_id}/report"

    assert client.get(
        path
    ).status_code == 401

    assert client.get(
        path,
        headers=other,
    ).status_code == 403

    report = get_report(
        client,
        child_id,
        owner,
    )

    serialized = json.dumps(
        report["story_detail"],
        ensure_ascii=False,
    )

    assert "PRIVATE_CHILD_MESSAGE" not in serialized

    assert "PRIVATE_FRIEND_REPLY" not in serialized

    assert conversation["id"] not in serialized

    assert '"said"' not in serialized

    assert '"reply"' not in serialized

    assert '"walk_id"' not in serialized

    assert '"categories"' not in serialized

    assert report["story_detail"]["turns"] == 1
