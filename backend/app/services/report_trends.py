
"""보호자 학습 리포트의 기간별 추이 및 변화량 계산."""

from calendar import monthrange
from datetime import date, timedelta
from typing import Literal

from ..schemas import (
    LearningChange,
    LearningSummary,
    ReportPeriod,
    ReportTrends,
    TrendPeriod,
)
from ..store import Store
from .report import build_period_reports
from .report_narrative import build_narrative
from .report_detail_narrative import build_detail_narrative

from .report_detail_trends import (
    build_activity_details,
    build_detail_change,
)


def _percentage_point(
    current: float | None,
    previous: float | None,
) -> float | None:
    """비율 지표의 퍼센트포인트 변화량."""

    if current is None or previous is None:
        return None

    return round(
        (current - previous) * 100,
        2,
    )


def _build_change(
    current: LearningSummary,
    previous: LearningSummary,
) -> LearningChange:
    """현재 기간에서 이전 기간을 뺀 변화량."""

    return LearningChange(
        active_days=(
            current.active_days
            - previous.active_days
        ),

        reward_days=(
            current.reward_days
            - previous.reward_days
        ),

        walks_started=(
            current.walks_started
            - previous.walks_started
        ),

        walks_completed=(
            current.walks_completed
            - previous.walks_completed
        ),

        completion_rate_pp=_percentage_point(
            current.completion_rate,
            previous.completion_rate,
        ),

        emotion_accuracy_pp=_percentage_point(
            current.emotion_accuracy,
            previous.emotion_accuracy,
        ),

        emotion_hint_rate_pp=_percentage_point(
            current.emotion_hint_rate,
            previous.emotion_hint_rate,
        ),

        mirror_recorded_walks=(
            current.mirror_recorded_walks
            - previous.mirror_recorded_walks
        ),

        story_action_walks=(
            current.story_action_walks
            - previous.story_action_walks
        ),

        story_participating_walks=(
            current.story_participating_walks
            - previous.story_participating_walks
        ),

        story_turns=(
            current.story_turns
            - previous.story_turns
        ),
    )


def split_periods(
    start: date,
    end: date,
    unit: Literal["week", "month"],
) -> list[tuple[date, date, bool]]:
    """조회 범위를 달력 기준 주간 또는 월간으로 나눈다."""

    if start > end:
        raise ValueError("잘못된 조회 기간이에요.")

    if unit not in ("week", "month"):
        raise ValueError("지원하지 않는 집계 단위예요.")

    periods = []
    cursor = start

    while cursor <= end:

        if unit == "week":
            # 월요일 시작, 일요일 종료
            days_remaining = 6 - cursor.weekday()

            full_start = cursor.weekday() == 0

        else:
            # 해당 월의 마지막 날짜
            last_day = monthrange(
                cursor.year,
                cursor.month,
            )[1]

            days_remaining = last_day - cursor.day

            full_start = cursor.day == 1

        remaining = (end - cursor).days

        period_end = cursor + timedelta(
            days=min(days_remaining, remaining)
        )

        partial = (
            not full_start
            or remaining < days_remaining
        )

        periods.append(
            (cursor, period_end, partial)
        )

        if period_end == end:
            break

        cursor = period_end + timedelta(days=1)

    return periods


def build_trends(
    store: Store,
    child_id: str,
    start: date,
    end: date,
    unit: Literal["week", "month"],
) -> ReportTrends:
    """현재 기간, 직전 동일 길이 기간 및 주·월간 추이."""

    if start > end:
        raise ValueError("잘못된 조회 기간이에요.")

    period_days = (end - start).days + 1

    if start.toordinal() <= period_days:
        raise ValueError(
            "이전 비교 기간을 계산할 수 없어요."
        )

    # 현재 기간과 동일한 길이의 직전 기간
    previous_start = start - timedelta(
        days=period_days
    )

    previous_end = start - timedelta(days=1)

    buckets = split_periods(
        start,
        end,
        unit,
    )

    ranges = [
        (start, end),
        (previous_start, previous_end),
        *[
            (period_start, period_end)
            for period_start, period_end, _
            in buckets
        ],
    ]

    # 전체 원본 데이터는 한 번씩만 조회
    reports = build_period_reports(
        store,
        child_id,
        ranges,
    )

    current = reports[0]
    previous = reports[1]

    # 주간·월간 학습 추이 생성
    trends = [
        TrendPeriod(
            from_day=report.from_day,
            to_day=report.to_day,
            summary=report.summary,
            partial=partial,
            details=build_activity_details(report),
        )
        for (
            period_start,
            period_end,
            partial,
        ), report in zip(
            buckets,
            reports[2:],
        )
    ]

    # 이전 기간 대비 변화량 계산
    change = _build_change(
        current.summary,
        previous.summary,
    )

    # 보호자용 자연어 요약 생성
    
    # 기존 전체 학습 요약 생성
    narrative = build_narrative(
        current=current.summary,
        previous=previous.summary,
        change=change,
    )

    # 학습 1·2·3 상세 기간 비교
    detail_change = build_detail_change(
        current=current,
        previous=previous,
    )

    # 상세 학습 자연어 요약 추가
    narrative.details = build_detail_narrative(
        current=current,
        change=detail_change,
    )

    return ReportTrends(
        child_id=child_id,
        unit=unit,

        current=ReportPeriod(
            from_day=current.from_day,
            to_day=current.to_day,
            summary=current.summary,
            details=build_activity_details(current),
        ),

        previous=ReportPeriod(
            from_day=previous.from_day,
            to_day=previous.to_day,
            summary=previous.summary,
            details=build_activity_details(previous),
        ),

        change=change,

        periods=trends,

        narrative=narrative,

        detail_change=detail_change,
    )


