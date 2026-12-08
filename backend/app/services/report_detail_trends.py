
"""학습 1·2·3 상세 리포트의 기간별 변화 비교."""

from ..schemas import (
    ActivityDetailChange,
    DetailMetricChange,
    DetailMetricGroup,
    LearningDetailChange,
    Report,
    ReportActivityDetails,
)


# ---------- 비교 대상 지표 정의 ----------

EMOTION_METRICS = {
    "answered_walks": "count",
    "retried_walks": "count",
    "answers": "count",
    "correct": "count",
    "incorrect": "count",
    "ungraded": "count",
    "accuracy": "percentage_point",
    "hint_used": "count",
    "hint_rate": "percentage_point",
}


MIRROR_METRICS = {
    "records": "count",
    "recorded_walks": "count",
    "camera_records": "count",
    "touch_records": "count",
    "camera_ratio": "percentage_point",
    "touch_ratio": "percentage_point",
    "skipped_records": "count",
    "scored_records": "count",
    "unscored_records": "count",
    "attempt_records": "count",
    "total_attempts": "count",
    "tracked_records": "count",
    "total_tracked_sec": "seconds",
    "average_tracked_sec": "seconds",
}


MIRROR_SCORE_METRICS = {
    "scored_records": "count",
    "best_score": "score",
    "average_score": "score",
    "star_records": "count",
    "total_stars": "count",
    "average_stars": "score",
}


STORY_METRICS = {
    "action_records": "count",
    "action_walks": "count",
    "participating_walks": "count",
    "completed_activity_walks": "count",
    "conversations": "count",
    "answered_conversations": "count",
    "ended_conversations": "count",
    "ended_with_response": "count",
    "extra_conversations": "count",
    "extra_conversation_rate": "percentage_point",
    "turns": "count",
    "average_turns": "turns",
    "script_turns": "count",
    "llm_turns": "count",
    "generation_calls": "count",
    "fallback_to_picture": "count",
    "fallback_rate": "percentage_point",
    "safety_blocked": "count",
    "generation_limited": "count",
}


# ---------- 공통 지표 비교 ----------

def _compare(
    current,
    previous,
    unit="count",
) -> DetailMetricChange:
    """현재 값과 이전 값의 변화량을 계산한다."""

    delta = None

    if current is not None and previous is not None:

        if unit == "percentage_point":

            delta = round(
                (current - previous) * 100,
                2,
            )

        else:

            delta = round(
                current - previous,
                2,
            )

    return DetailMetricChange(
        previous=previous,
        current=current,
        delta=delta,
        delta_unit=unit,
    )


def _compare_metrics(
    current,
    previous,
    metrics: dict,
) -> dict[str, DetailMetricChange]:

    return {
        field: _compare(
            getattr(current, field, None),
            getattr(previous, field, None),
            unit,
        )
        for field, unit in metrics.items()
    }


# ---------- Mirror 채점 버전 비교 ----------

def _compare_score_versions(
    current,
    previous,
) -> dict:

    current_versions = {
        item.score_version: item
        for item in getattr(
            current, "score_versions", []
        )
        if item.score_version is not None
    }

    previous_versions = {
        item.score_version: item
        for item in getattr(
            previous, "score_versions", []
        )
        if item.score_version is not None
    }

    versions = (
        set(current_versions)
        | set(previous_versions)
    )

    results = {}

    for version in sorted(versions):

        results[version] = _compare_metrics(
            current_versions.get(version),
            previous_versions.get(version),
            MIRROR_SCORE_METRICS,
        )

    return results


# ---------- 활동별 상세 비교 ----------

def _compare_group(
    current,
    previous,
    metrics,
    include_scores=False,
) -> DetailMetricGroup:

    return DetailMetricGroup(
        metrics=_compare_metrics(
            current,
            previous,
            metrics,
        ),

        score_versions=(
            _compare_score_versions(
                current,
                previous,
            )
            if include_scores else {}
        ),
    )


def _compare_activity(
    current,
    previous,
    metrics,
    include_scores=False,
) -> ActivityDetailChange:

    summary = _compare_group(
        current,
        previous,
        metrics,
        include_scores=include_scores,
    )

    current_topics = {
        topic.topic_id: topic
        for topic in getattr(
            current, "topics", []
        )
    }

    previous_topics = {
        topic.topic_id: topic
        for topic in getattr(
            previous, "topics", []
        )
    }

    topic_ids = (
        set(current_topics)
        | set(previous_topics)
    )

    topic_changes = {}

    for topic_id in sorted(topic_ids):

        topic_changes[topic_id] = _compare_group(
            current_topics.get(topic_id),
            previous_topics.get(topic_id),
            metrics,
            include_scores=include_scores,
        )

    return ActivityDetailChange(
        **summary.model_dump(),
        topics=topic_changes,
    )


# ---------- 학습 1·2·3 통합 비교 ----------

def build_detail_change(
    current: Report,
    previous: Report,
) -> LearningDetailChange:
    """기존 리포트 결과만 활용하여 상세 변화를 계산한다."""

    current_levels = {
        item.level: item
        for item in current.emotion_by_level
    }

    previous_levels = {
        item.level: item
        for item in previous.emotion_by_level
    }

    emotion_changes = {}

    for level in ("basic", "expand"):

        emotion_changes[level] = _compare_activity(
            current_levels.get(level),
            previous_levels.get(level),
            EMOTION_METRICS,
        )

    mirror_changes = _compare_activity(
        current.mirror_detail,
        previous.mirror_detail,
        MIRROR_METRICS,
        include_scores=True,
    )

    story_changes = _compare_activity(
        current.story_detail,
        previous.story_detail,
        STORY_METRICS,
    )

    return LearningDetailChange(
        emotion_by_level=emotion_changes,
        mirror=mirror_changes,
        story=story_changes,
    )


# ---------- 기간별 상세 리포트 변환 ----------

def build_activity_details(
    report: Report,
) -> ReportActivityDetails:
    """주간·월간 기간별 상세 통계 반환."""

    return ReportActivityDetails(
        emotion_by_level=report.emotion_by_level,
        mirror_detail=report.mirror_detail,
        story_detail=report.story_detail,
    )
