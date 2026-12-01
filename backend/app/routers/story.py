
"""학습 3: 동화 속 역할놀이 + 친구와 대화."""

from fastapi import APIRouter, Depends, HTTPException

from ..content import named, tales

from ..deps import (
    conversation_or_404,
    current_guardian,
    learning_open_walk,
    today_kst,
)

from ..schemas import (
    StoryActionPick,
    StoryLesson,
    TaleAction,
    TalkStart,
    TalkStartIn,
    TalkTurnIn,
    TalkTurnOut,
    TopicId,
    Walk,
)

from ..services import conversation, privacy
from ..store import Store, get_store

from ..services import idempotency
from ..services.idempotency import IdempotencyKey


router = APIRouter(tags=["학습 3 동화·대화"])


# ---------- 이야기 학습 콘텐츠 조회 ----------

@router.get(
    "/lessons/story/{topic_id}",
    response_model=StoryLesson,
)
def lesson(topic_id: TopicId):

    t = tales()[topic_id]

    return StoryLesson(
        topic_id=topic_id,
        title=t["title"],
        pages=t["pages"],
        situation=t["situation"],
        explanation=t["explanation"],
        actions=t["actions"],
    )


# ---------- 이야기 행동 선택 ----------


@router.post(
    "/lessons/story/walks/{walk_id}/action",
    response_model=TaleAction,
)
def pick_action(
    body: StoryActionPick,
    walk: Walk = Depends(learning_open_walk),
    store: Store = Depends(get_store),
    idempotency_key: IdempotencyKey = None,
):

    actions = tales()[walk.topic_id]["actions"]

    if body.action_index >= len(actions):

        raise HTTPException(
            422,
            "없는 행동이에요.",
        )

    idempotency.add_attempt(
        store,
        walk,
        "story_action",
        idempotency_key,
        action_index=body.action_index,
    )

    return actions[body.action_index]


# ---------- 대화 시작 ----------

@router.post(
    "/lessons/story/walks/{walk_id}/talk",
    response_model=TalkStart,
)
def start_talk(
    body: TalkStartIn | None = None,
    walk: Walk = Depends(learning_open_walk),
    store: Store = Depends(get_store),
):
    """body는 선택. 숲 친구 id(character)로 질문의
    {친구}와 AI 응답의 친구 이름을 정한다.
    없으면 라온을 사용한다.
    """

    character = (
        body or TalkStartIn()
    ).character

    conv = store.create_conversation(
        walk,
        friend=character,
    )

    ask, choices = conversation.opening(
        walk.topic_id
    )

    return TalkStart(
        conversation_id=conv["id"],
        ask=named(ask, character),
        choices=choices,
    )


# ---------- 대화 응답 ----------

@router.post(
    "/conversations/{conversation_id}/turn",
    response_model=TalkTurnOut,
)
def talk_turn(
    body: TalkTurnIn,
    conv: dict = Depends(conversation_or_404),
    store: Store = Depends(get_store),
    guardian: dict | None = Depends(current_guardian),
):

    # 개인정보 동의 및 음성 입력 권한 확인
    privacy.require_story_input(
        store,
        guardian,
        conv["child_id"],
        body,
    )

    # 종료된 대화인지 확인
    if conv["ended_by"]:

        raise HTTPException(
            409,
            "이미 끝난 대화예요.",
        )

    # 입력값 검증
    if body.choice_index is None and not body.text:

        raise HTTPException(
            422,
            "보기 번호나 문장이 필요해요.",
        )

    # 비용 제한:
    # 말·글 입력일 때만 아이의 오늘 모델 호출 수를 센다.
    # 보기 선택은 모델을 호출하지 않는다.
    day = str(today_kst())

    used = (
        conversation.generated_on(
            store.list_conversations(
                conv["child_id"]
            ),
            day,
        )
        if body.choice_index is None and body.text
        else 0
    )

    result = conversation.take_turn(
        conv,
        body.choice_index,
        body.text,
        body.input_mode,
        day=day,
        generated_today=used,
    )

    # 그림 선택 방식으로 돌아가는 경우
    if result.get("fallback"):

        # 문장 없이 resolved_by만 저장한다.
        conv["turns"].append({
            "said": None,
            "reply": None,
            "input_mode": body.input_mode,
            "resolved_by": "fallback",
        })

        store.save_conversation(conv)

        return TalkTurnOut(
            reply="그림으로 골라 볼까요?",
            finished=False,
            choices=result["choices"],
            fallback_to_picture=True,
        )

    # 개인정보가 마스킹된 문장만 저장
    conv["turns"].append({
        "said": result["said"],
        "reply": result["reply"],
        "input_mode": body.input_mode,
        "resolved_by": result["resolved_by"],
    })

    conv["turn"] += 1

    # 최대 대화 횟수에 도달한 경우
    if conv["turn"] >= conversation.MAX_TURNS:

        conv["ended_by"] = "maxTurns"

        store.save_conversation(conv)

        return TalkTurnOut(
            reply=result["reply"],
            finished=True,
            expression=result.get("expression"),
        )

    # 대화 기록 저장
    store.save_conversation(conv)

    # 추가 대화 안내
    talk = tales()[conv["topic_id"]]["talk"]

    return TalkTurnOut(
        reply=result["reply"],
        finished=False,
        ask=named(
            talk["again"],
            conv.get("friend"),
        ),
        choices=talk["extra"],
        expression=result.get("expression"),
    )


# ---------- 대화 종료 ----------

@router.post("/conversations/{conversation_id}/end")
def end_talk(
    conv: dict = Depends(conversation_or_404),
    store: Store = Depends(get_store),
):
    """개인정보 동의 철회 이후에도 기존 대화 종료는 허용한다."""

    conv["ended_by"] = (
        conv["ended_by"] or "button"
    )

    store.save_conversation(conv)

    return {
        "ended_by": conv["ended_by"],
        "turns": conv["turn"],
    }
