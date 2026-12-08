
"""학습 1·2·3 상세 통계 기반 자연어 리포트."""

from ..schemas import (
    LearningDetailChange,
    Report,
)


LEVEL_LABELS = {
    "basic": "기본 학습",
    "expand": "확장 학습",
}


def _percent(value: float | None) -> str:
    """비율을 보호자가 읽기 쉬운 문자열로 변환."""

    if value is None:
        return "기록 없음"

    return f"{value * 100:.0f}%"


def _number(value: float) -> str:

    return f"{value:.2f}".rstrip("0").rstrip(".")


def _change_text(
    delta: float | None,
    unit: str,
) -> str:

    if delta is None:
        return "비교할 기록이 부족해요."

    if delta == 0:
        return "이전 기간과 같았어요."

    direction = (
        "증가했어요"
        if delta > 0
        else "감소했어요"
    )

    return (
        f"이전 기간보다 "
        f"{_number(abs(delta))}{unit} "
        f"{direction}."
    )


# ---------- 학습 1. 감정 이미지 ----------

def _emotion_details(
    current: Report,
    change: LearningDetailChange,
) -> list[str]:

    results = []

    for level in current.emotion_by_level:

        label = LEVEL_LABELS.get(
            level.level,
            level.level,
        )

        if level.answers == 0:

            results.append(
                f"{label}: 이번 기간에는 "
                "감정 이미지 학습 응답 기록이 없어요."
            )

            continue

        text = (
            f"{label}: 감정 이미지 학습에 "
            f"{level.answers}회 응답했으며, "
            f"채점된 응답의 정답률은 "
            f"{_percent(level.accuracy)}예요."
        )

        text += (
            f" 힌트 사용률은 "
            f"{_percent(level.hint_rate)}예요."
        )

        if level.ungraded:

            text += (
                f" 채점 정보가 없는 응답 "
                f"{level.ungraded}회는 "
                "정답률 계산에서 제외했어요."
            )

        level_change = (
            change.emotion_by_level.get(
                level.level
            )
        )

        if level_change is not None:

            accuracy = level_change.metrics.get(
                "accuracy"
            )

            if accuracy is not None:

                text += (
                    " 정답률은 "
                    + _change_text(
                        accuracy.delta,
                        "%p",
                    )
                )

        results.append(text)

    return results


# ---------- 학습 2. 감정 미러링 ----------

def _mirror_details(
    current: Report,
    change: LearningDetailChange,
) -> list[str]:

    mirror = current.mirror_detail

    if mirror.records == 0:

        return [
            "감정 미러링: 이번 기간에는 "
            "표정 연습 기록이 없어요."
        ]

    results = []

    text = (
        f"감정 미러링: "
        f"{mirror.recorded_walks}개의 산책에서 "
        f"총 {mirror.records}회 기록이 저장되었어요. "
        f"카메라 기록은 {mirror.camera_records}회, "
        f"터치 기록은 {mirror.touch_records}회예요."
    )

    if mirror.attempt_records > 0:

        text += (
            f" 시도 횟수가 저장된 기록에서 "
            f"총 {mirror.total_attempts}회 "
            "표정 연습을 기록했어요."
        )

    if mirror.total_tracked_sec is not None:

        text += (
            f" 기록된 얼굴 추적 시간은 "
            f"총 {_number(mirror.total_tracked_sec)}초예요."
        )

    if mirror.scored_records == 0:

        text += (
            " 이번 기간에는 집계할 수 있는 "
            "표정 유사도 점수가 없어요."
        )

    results.append(text)

    # 감정별·동일 채점 버전별 점수만 비교한다.
    for topic in mirror.topics:

        topic_change = change.mirror.topics.get(
            topic.topic_id
        )

        for version in topic.score_versions:

            if version.scored_records == 0:
                continue

            version_label = (
                version.score_version
                or "채점 버전 미기록"
            )

            score_text = (
                f"{topic.label} 표정 연습"
                f"({version_label}): "
                f"채점 기록 {version.scored_records}회, "
                f"최고 점수 "
                f"{_number(version.best_score)}점, "
                f"평균 점수 "
                f"{_number(version.average_score)}점이에요."
            )

            if (
                topic_change is not None
                and version.score_version is not None
            ):

                version_change = (
                    topic_change.score_versions.get(
                        version.score_version,
                        {},
                    )
                )

                average = version_change.get(
                    "average_score"
                )

                if average is not None:

                    score_text += (
                        " 평균 점수는 "
                        + _change_text(
                            average.delta,
                            "점",
                        )
                    )

            else:

                score_text += (
                    " 채점 버전이 확인되지 않아 "
                    "이전 점수와 직접 비교하지 않아요."
                    if version.score_version is None
                    else ""
                )

            results.append(score_text)

    return results


# ---------- 학습 3. 이야기 및 AI 대화 ----------

def _story_details(
    current: Report,
    change: LearningDetailChange,
) -> list[str]:

    story = current.story_detail

    if story.participating_walks == 0:

        return [
            "이야기 및 대화: 이번 기간에는 "
            "학습 기록이 없어요."
        ]

    text = (
        f"이야기 및 대화: "
        f"{story.participating_walks}개의 산책에서 "
        "이야기 학습에 참여했으며, "
        f"{story.completed_activity_walks}개의 산책에서 "
        "행동 선택과 대화 응답을 모두 기록했어요."
    )

    text += (
        f" 대화를 {story.conversations}회 시작했고, "
        f"총 {story.turns}회의 대화 응답이 "
        "저장되었어요."
    )

    if story.answered_conversations > 0:

        text += (
            f" 응답 기록이 있는 대화 중 "
            f"{story.extra_conversations}회에서 "
            "추가 대화에 참여했어요. "
            f"추가 대화 참여율은 "
            f"{_percent(story.extra_conversation_rate)}예요."
        )

    if story.turns > 0:

        modes = story.input_modes

        text += (
            f" 입력 방식은 그림 선택 {modes.picture}회, "
            f"음성 {modes.voice}회, "
            f"텍스트 {modes.text}회였어요."
        )

        if modes.unknown:

            text += (
                f" 입력 방식이 확인되지 않은 "
                f"응답은 {modes.unknown}회예요."
            )

    turns_change = change.story.metrics.get(
        "turns"
    )

    if turns_change is not None:

        text += (
            " 대화 응답 횟수는 "
            + _change_text(
                turns_change.delta,
                "회",
            )
        )

    results = [text]

    if story.fallback_to_picture > 0:

        results.append(
            f"대화 중 {story.fallback_to_picture}회 "
            "그림 선택 방식으로 전환되었어요. "
            "이는 서비스의 대체 응답 기록이며, "
            "아동의 능력을 평가하는 지표는 아니에요."
        )

    return results


# ---------- 전체 상세 요약 ----------

def build_detail_narrative(
    current: Report,
    change: LearningDetailChange,
) -> list[str]:
    """저장된 학습 통계만 사용해 상세 요약을 생성한다."""

    results = []

    results.extend(
        _emotion_details(
            current,
            change,
        )
    )

    results.extend(
        _mirror_details(
            current,
            change,
        )
    )

    results.extend(
        _story_details(
            current,
            change,
        )
    )

    return results
