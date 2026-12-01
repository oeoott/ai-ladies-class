
"""학습 3: 이야기 및 AI 실시간 대화 상세 통계."""

from ..content import emotions, tales, topic_ids
from ..schemas import (
    StoryDetailOut,
    StoryDetailStat,
    StoryEndReasonStat,
    StoryInputStat,
    StoryResolutionStat,
    StoryTopicDetail,
    Walk,
)


def _ratio(
    numerator: int,
    denominator: int,
) -> float | None:

    if denominator == 0:
        return None

    return round(
        numerator / denominator,
        2,
    )


def _safe_count(value) -> int:
    """유효한 음이 아닌 정수만 집계한다."""

    if type(value) is int and value >= 0:
        return value

    return 0


def _successful_turns(
    conversation: dict,
) -> list[dict]:
    """그림 선택 대체 턴을 제외한 응답 기록."""

    return [
        turn
        for turn in conversation.get("turns", [])
        if turn.get("resolved_by") != "fallback"
    ]


def _build_input_modes(
    turns: list[dict],
) -> StoryInputStat:

    counts = {
        "picture": 0,
        "voice": 0,
        "text": 0,
        "unknown": 0,
    }

    for turn in turns:

        mode = turn.get("input_mode")

        if mode in ("picture", "voice", "text"):
            counts[mode] += 1

        else:
            counts["unknown"] += 1

    return StoryInputStat(**counts)


def _build_resolution(
    turns: list[dict],
) -> StoryResolutionStat:

    counts = {
        "button": 0,
        "exact": 0,
        "llm": 0,
        "fallback": 0,
        "unknown": 0,
    }

    for turn in turns:

        method = turn.get("resolved_by")

        if method in (
            "button",
            "exact",
            "llm",
            "fallback",
        ):
            counts[method] += 1

        else:
            # resolved_by가 없던 이전 기록
            counts["unknown"] += 1

    return StoryResolutionStat(**counts)


def _build_end_reasons(
    conversations: list[dict],
) -> StoryEndReasonStat:

    counts = {
        "button": 0,
        "max_turns": 0,
        "not_ended": 0,
        "unknown": 0,
    }

    for conversation in conversations:

        reason = conversation.get("ended_by")

        if reason == "button":
            counts["button"] += 1

        elif reason == "maxTurns":
            counts["max_turns"] += 1

        elif reason is None:
            counts["not_ended"] += 1

        else:
            counts["unknown"] += 1

    return StoryEndReasonStat(**counts)


def _generation_calls(
    conversations: list[dict],
) -> int:
    """산책에 연결된 AI 모델 호출 횟수."""

    total = 0

    for conversation in conversations:

        generated = conversation.get("generated")

        if not isinstance(generated, dict):
            continue

        total += sum(
            _safe_count(count)
            for count in generated.values()
        )

    return total


def _summarize(
    actions: list[dict],
    conversations: list[dict],
) -> StoryDetailStat:

    action_walk_ids = {
        action["walk_id"]
        for action in actions
    }

    conversation_walk_ids = {
        conversation["walk_id"]
        for conversation in conversations
    }

    answered_walk_ids = set()

    answered_conversations = 0
    extra_conversations = 0
    ended_with_response = 0

    all_turns = []
    successful_turns = []

    for conversation in conversations:

        turns = conversation.get("turns", [])

        answered = _successful_turns(
            conversation
        )

        all_turns.extend(turns)

        successful_turns.extend(answered)

        if answered:

            answered_conversations += 1

            answered_walk_ids.add(
                conversation["walk_id"]
            )

            if conversation.get("ended_by") in (
                "button",
                "maxTurns",
            ):
                ended_with_response += 1

        # 첫 응답 이후 한 번 이상 추가 응답
        if len(answered) >= 2:
            extra_conversations += 1

    input_modes = _build_input_modes(
        successful_turns
    )

    resolution = _build_resolution(
        all_turns
    )

    end_reasons = _build_end_reasons(
        conversations
    )

    # 기존 문서의 fallbacks 필드와
    # 최신 fallback 턴 기록을 함께 집계
    legacy_fallbacks = sum(
        _safe_count(
            conversation.get("fallbacks")
        )
        for conversation in conversations
    )

    fallback_count = (
        resolution.fallback
        + legacy_fallbacks
    )

    turn_count = len(successful_turns)

    blocked_count = sum(
        safety.get("blocked") is True
        for conversation in conversations
        for safety in conversation.get("safety", [])
    )

    limited_count = sum(
        _safe_count(
            conversation.get("limited")
        )
        for conversation in conversations
    )

    return StoryDetailStat(
        action_records=len(actions),

        action_walks=len(action_walk_ids),

        participating_walks=len(
            action_walk_ids
            | conversation_walk_ids
        ),

        # 기존 Phase 3-B의 학습 3 완료 기준:
        # 행동 선택 + 성공한 대화 응답 1개 이상
        completed_activity_walks=len(
            action_walk_ids
            & answered_walk_ids
        ),

        conversations=len(conversations),

        answered_conversations=(
            answered_conversations
        ),

        ended_conversations=(
            end_reasons.button
            + end_reasons.max_turns
        ),

        ended_with_response=ended_with_response,

        extra_conversations=extra_conversations,

        extra_conversation_rate=_ratio(
            extra_conversations,
            answered_conversations,
        ),

        turns=turn_count,

        average_turns=_ratio(
            turn_count,
            len(conversations),
        ),

        input_modes=input_modes,

        resolved_by=resolution,

        end_reasons=end_reasons,

        script_turns=(
            resolution.button
            + resolution.exact
        ),

        llm_turns=resolution.llm,

        generation_calls=_generation_calls(
            conversations
        ),

        fallback_to_picture=fallback_count,

        fallback_rate=_ratio(
            fallback_count,
            turn_count + fallback_count,
        ),

        safety_blocked=blocked_count,

        generation_limited=limited_count,
    )


def build_story_detail(
    walks: dict[str, Walk],
    attempts: list[dict],
    conversations: list[dict],
) -> StoryDetailOut:
    """기간 내 학습 3 기록을 감정별로 집계한다."""

    actions = [
        record
        for record in attempts
        if (
            record.get("kind") == "story_action"
            and record.get("walk_id") in walks
        )
    ]

    conversations = [
        conversation
        for conversation in conversations
        if conversation.get("walk_id") in walks
    ]

    summary = _summarize(
        actions,
        conversations,
    )

    content = emotions()
    story_content = tales()

    topic_details = []

    for topic_id in topic_ids():

        topic_actions = [
            action
            for action in actions
            if walks[
                action["walk_id"]
            ].topic_id == topic_id
        ]

        topic_conversations = [
            conversation
            for conversation in conversations
            if walks[
                conversation["walk_id"]
            ].topic_id == topic_id
        ]

        topic_summary = _summarize(
            topic_actions,
            topic_conversations,
        )

        topic_details.append(
            StoryTopicDetail(
                topic_id=topic_id,
                label=content[topic_id]["label"],
                title=story_content.get(
                    topic_id, {}
                ).get("title", ""),
                **topic_summary.model_dump(),
            )
        )

    return StoryDetailOut(
        **summary.model_dump(),
        topics=topic_details,
    )
