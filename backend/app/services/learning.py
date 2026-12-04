
"""학습 단계별 기록 검증 및 산책 진행 상태 계산."""

from ..schemas import LearningProgress, Walk
from ..store import Store


TOTAL_STEPS = 3


def build_progress(
    store: Store,
    walk: Walk,
) -> LearningProgress:
    """현재 산책의 실제 기록을 기반으로 완료 상태를 계산한다."""

    # 동일한 아동의 다른 산책 기록은 제외
    attempts = [
        row
        for row in store.list_attempts(walk.child_id)
        if row.get("walk_id") == walk.id
    ]

    conversations = [
        row
        for row in store.list_conversations(walk.child_id)
        if row.get("walk_id") == walk.id
    ]

    # 학습 1: 감정 탐색 정답 기록 확인
    emotion_completed = any(
        row.get("kind") == "emotion"
        and row.get("correct") is True
        for row in attempts
    )

    # 학습 2: 카메라 또는 터치 연습 기록 확인
    # 점수 및 얼굴 인식 성공 여부를 필수로 요구하지 않는다.
    mirror_completed = any(
        row.get("kind") == "mirror"
        and row.get("mode") in ("camera", "touch")
        and row.get("end_reason") != "exit"
        for row in attempts
    )

    # 학습 3: 동화 속 행동 선택 여부
    story_action_completed = any(
        row.get("kind") == "story_action"
        for row in attempts
    )

    # 학습 3: 친구가 정상적으로 답한 대화가 있는지 확인
    # fallback은 기존 대화 코드에서 turn에 포함되지 않는다.
    conversation_completed = any(
        row.get("turn", 0) >= 1
        for row in conversations
    )

    story_completed = (
        story_action_completed
        and conversation_completed
    )

    states = {
        "emotion": emotion_completed,
        "mirror": mirror_completed,
        "story": story_completed,
    }

    completed_steps = sum(states.values())

    missing_steps = [
        step
        for step, completed in states.items()
        if not completed
    ]

    # 놀이 골라서 다시 하기: 고른 놀이 하나만 마치면 된다
    ready = completed_steps == TOTAL_STEPS
    if walk.replay and walk.replay_step is not None:
        chosen = ("emotion", "mirror", "story")[walk.replay_step]
        missing_steps = [step for step in missing_steps if step == chosen]
        ready = states[chosen]

    return LearningProgress(
        walk_id=walk.id,
        emotion_completed=emotion_completed,
        mirror_completed=mirror_completed,
        story_completed=story_completed,
        completed_steps=completed_steps,
        total_steps=TOTAL_STEPS,
        progress_percent=round(
            completed_steps / TOTAL_STEPS * 100
        ),
        ready_to_complete=ready,
        missing_steps=missing_steps,
    )
