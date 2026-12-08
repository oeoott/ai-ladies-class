
"""보호자용 학습 결과의 규칙 기반 자연어 요약."""

from ..schemas import (
    LearningChange,
    LearningSummary,
    ReportNarrative,
)


NOTICE = (
    "이 리포트는 서버에 기록된 학습 활동을 "
    "바탕으로 작성되었으며, "
    "아동의 발달 수준이나 임상적 상태를 "
    "평가하는 자료는 아닙니다."
)


def _percent(value: float | None) -> str:
    """비율을 백분율 문자열로 변환한다."""

    if value is None:
        return "기록 없음"

    return f"{value * 100:.0f}%"


def _count_change(
    label: str,
    value: int,
    unit: str,
) -> str:
    """횟수 또는 날짜 수의 변화 설명."""

    if value > 0:
        return (
            f"{label}이(가) 이전 기간보다 "
            f"{value}{unit} 증가했어요."
        )

    if value < 0:
        return (
            f"{label}이(가) 이전 기간보다 "
            f"{abs(value)}{unit} 감소했어요."
        )

    return (
        f"{label}은(는) 이전 기간과 같아요."
    )


def _ratio_change(
    label: str,
    value: float | None,
) -> str:
    """비율 지표의 퍼센트포인트 변화 설명."""

    if value is None:
        return (
            f"{label}: 비교할 기록이 부족해요."
        )

    if value > 0:
        return (
            f"{label}이(가) 이전 기간보다 "
            f"{value:g}%p 증가했어요."
        )

    if value < 0:
        return (
            f"{label}이(가) 이전 기간보다 "
            f"{abs(value):g}%p 감소했어요."
        )

    return (
        f"{label}은(는) 이전 기간과 같아요."
    )


# ---------- 학습 참여 ----------

def _participation(
    summary: LearningSummary,
) -> str:

    if summary.active_days == 0:
        return (
            "이번 기간에는 저장된 산책 기록이 없어요. "
            f"스티커 획득 기록은 "
            f"{summary.reward_days}일이에요."
        )

    message = (
        f"이번 기간에는 총 "
        f"{summary.active_days}일의 "
        "산책 기록이 있어요. "
        f"일반 산책 {summary.walks_started}회 중 "
        f"{summary.walks_completed}회를 완료했어요. "
    )

    if summary.completion_rate is not None:
        message += (
            "일반 산책 완료율은 "
            f"{_percent(summary.completion_rate)}예요. "
        )

    if summary.review_walks_started > 0:
        message += (
            f"복습 산책은 "
            f"{summary.review_walks_completed}회 "
            "완료했어요. "
        )

    message += (
        f"스티커를 {summary.reward_days}일 "
        "동안 획득했어요."
    )

    return message


# ---------- 학습 1: 감정 탐색 ----------

def _emotion(
    summary: LearningSummary,
) -> str:

    if summary.emotion_answers == 0:
        return (
            "이번 기간에는 감정 탐색 "
            "응답 기록이 없어요."
        )

    return (
        f"총 {summary.emotion_answers}번의 "
        "응답 중 "
        f"{summary.emotion_correct}번 "
        "정답을 선택했어요. "
        f"정답률은 "
        f"{_percent(summary.emotion_accuracy)}이며, "
        f"힌트 사용률은 "
        f"{_percent(summary.emotion_hint_rate)}예요."
    )


# ---------- 학습 2: 표정 거울 ----------

def _mirror(
    summary: LearningSummary,
) -> str:

    if summary.mirror_recorded_walks == 0:
        return (
            "이번 기간에는 표정 거울 "
            "연습 기록이 없어요."
        )

    message = (
        f"총 {summary.mirror_recorded_walks}회의 "
        "산책에서 표정 연습 기록이 "
        "확인되었어요."
    )

    if summary.mirror_skipped_records > 0:
        message += (
            " 연습 건너뛰기 기록은 "
            f"{summary.mirror_skipped_records}회예요."
        )

    if summary.mirror_exit_records > 0:
        message += (
            " 중도 종료 기록은 "
            f"{summary.mirror_exit_records}회예요."
        )

    return message


# ---------- 학습 3: 동화 및 대화 ----------

def _story(
    summary: LearningSummary,
) -> str:

    if (
        summary.story_action_walks == 0
        and summary.story_participating_walks == 0
    ):
        return (
            "이번 기간에는 동화 속 행동 선택 또는 "
            "정상 대화 응답 기록이 없어요."
        )

    return (
        f"{summary.story_action_walks}회의 "
        "산책에서 동화 속 행동을 선택했고, "
        f"{summary.story_participating_walks}회의 "
        "산책에서 숲 친구와 "
        f"총 {summary.story_turns}턴의 "
        "정상 대화를 나누었어요."
    )


# ---------- 이전 기간 비교 ----------

def _comparison(
    current: LearningSummary,
    previous: LearningSummary,
    change: LearningChange,
) -> list[str]:

    messages = []

    if previous.active_days == 0:
        messages.append(
            "이전 비교 기간에는 "
            "저장된 산책 기록이 없어요."
        )

    if current.active_days == 0:
        messages.append(
            "현재 비교 기간에는 "
            "저장된 산책 기록이 없어요."
        )

    messages.extend([
        _count_change(
            "산책 참여 날짜",
            change.active_days,
            "일",
        ),

        _count_change(
            "일반 산책 완료 횟수",
            change.walks_completed,
            "회",
        ),

        _ratio_change(
            "일반 산책 완료율",
            change.completion_rate_pp,
        ),

        _ratio_change(
            "감정 탐색 정답률",
            change.emotion_accuracy_pp,
        ),

        _ratio_change(
            "힌트 사용률",
            change.emotion_hint_rate_pp,
        ),

        _count_change(
            "표정 연습 기록이 있는 산책 수",
            change.mirror_recorded_walks,
            "회",
        ),

        _count_change(
            "정상 대화 응답 수",
            change.story_turns,
            "턴",
        ),
    ])

    return messages


# ---------- 최종 자연어 요약 ----------

def build_narrative(
    current: LearningSummary,
    previous: LearningSummary,
    change: LearningChange,
) -> ReportNarrative:
    """이미 집계된 숫자를 보호자용 문장으로 변환한다."""

    return ReportNarrative(
        participation=_participation(current),
        emotion=_emotion(current),
        mirror=_mirror(current),
        story=_story(current),

        comparison=_comparison(
            current,
            previous,
            change,
        ),

        notice=NOTICE,
    )


# ---------- 이메일 발송용 텍스트 ----------

def _render_base_narrative(
    narrative: ReportNarrative,
) -> str:
    """학습 요약을 일반 텍스트 형식으로 변환한다."""

    comparison = "\n".join(
        f"- {message}"
        for message in narrative.comparison
    )

    sections = [
        "[학습 참여]\n"
        + narrative.participation,

        "[감정 탐색]\n"
        + narrative.emotion,

        "[표정 거울]\n"
        + narrative.mirror,

        "[동화 및 대화]\n"
        + narrative.story,

        "[이전 기간 비교]\n"
        + comparison,

        narrative.notice,
    ]

    return "\n\n".join(sections)


def render_narrative(
    narrative: ReportNarrative,
) -> str:
    """기존 자연어 리포트에 상세 학습 요약을 추가한다."""

    base = _render_base_narrative(
        narrative
    )

    if not narrative.details:
        return base

    sections = [
        base,
        "",
        "[상세 학습 기록]",
    ]

    sections.extend(
        f"- {detail}"
        for detail in narrative.details
    )

    return "\n".join(sections)
