
"""학습 1: 감정 이미지 학습의 난이도별 상세 통계."""

from collections import Counter

from ..content import emotions, topic_ids
from ..schemas import (
    EmotionDetailStat,
    EmotionLevelDetail,
    EmotionTopicDetail,
    Walk,
)


LEVELS = ("basic", "expand")


def _ratio(
    numerator: int,
    denominator: int,
) -> float | None:
    """분모가 없으면 null을 반환한다."""

    if denominator == 0:
        return None

    return round(
        numerator / denominator,
        2,
    )


def _summarize(
    records: list[dict],
) -> EmotionDetailStat:
    """감정 학습 응답을 집계한다."""

    answers = len(records)

    correct = sum(
        record.get("correct") is True
        for record in records
    )

    incorrect = sum(
        record.get("correct") is False
        for record in records
    )

    graded = correct + incorrect

    ungraded = answers - graded

    hint_used = sum(
        record.get("used_hint") is True
        for record in records
    )
    durations = [
        duration for record in records
        if type(duration := record.get("elapsed_ms")) is int and 0 <= duration <= 3_600_000
    ]

    responses_by_walk = Counter(
        record["walk_id"]
        for record in records
    )

    answered_walks = len(
        responses_by_walk
    )

    retried_walks = sum(
        count >= 2
        for count in responses_by_walk.values()
    )

    return EmotionDetailStat(
        answered_walks=answered_walks,
        retried_walks=retried_walks,
        answers=answers,
        correct=correct,
        incorrect=incorrect,
        ungraded=ungraded,
        accuracy=_ratio(correct, graded),
        hint_used=hint_used,
        hint_rate=_ratio(hint_used, answers),
        timed_answers=len(durations),
        total_elapsed_ms=sum(durations) if durations else None,
    )


def build_emotion_detail(
    walks: dict[str, Walk],
    attempts: list[dict],
) -> list[EmotionLevelDetail]:
    """기간 내 산책 기록을 기준으로 감정 학습을 집계한다."""

    # 학습 1 응답만 사용한다.
    # 레벨 테스트, Mirror, 동화 기록은 제외한다.
    emotion_records = [
        record
        for record in attempts
        if (
            record.get("kind") == "emotion"
            and record.get("walk_id") in walks
        )
    ]

    results = []

    # 기존 콘텐츠 정의에서 감정 목록을 가져온다.
    topics = topic_ids()

    content = emotions()

    for level in LEVELS:

        # 현재 레벨 테스트 결과가 아니라
        # 응답 당시 산책의 난이도를 사용한다.
        level_records = [
            record
            for record in emotion_records
            if walks[
                record["walk_id"]
            ].level == level
        ]

        level_summary = _summarize(
            level_records
        )

        topic_details = []

        for topic_id in topics:

            topic_records = [
                record
                for record in level_records
                if walks[
                    record["walk_id"]
                ].topic_id == topic_id
            ]

            topic_summary = _summarize(
                topic_records
            )

            topic_details.append(
                EmotionTopicDetail(
                    topic_id=topic_id,
                    label=content[topic_id]["label"],
                    **topic_summary.model_dump(),
                )
            )

        results.append(
            EmotionLevelDetail(
                level=level,
                topics=topic_details,
                **level_summary.model_dump(),
            )
        )

    return results
