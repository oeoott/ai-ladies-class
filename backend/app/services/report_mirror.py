
"""학습 2: 감정 미러링 상세 통계."""

from collections import defaultdict
from math import isfinite

from ..content import emotions, topic_ids
from ..schemas import (
    MirrorDetailOut,
    MirrorDetailStat,
    MirrorEndReasonStat,
    MirrorScoreVersionStat,
    MirrorTopicDetail,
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


def _average(
    values: list[float],
) -> float | None:

    if not values:
        return None

    return round(
        sum(values) / len(values),
        2,
    )


def _valid_number(
    value,
    minimum,
    maximum,
) -> bool:
    """누락되거나 유효하지 않은 숫자는 집계하지 않는다."""

    if type(value) not in (int, float):
        return False

    return (
        minimum <= value <= maximum
        and isfinite(value)
    )


def _valid_int(
    value,
    minimum,
    maximum,
) -> bool:

    return (
        type(value) is int
        and minimum <= value <= maximum
    )


def _is_skipped(record: dict) -> bool:

    return (
        record.get("skipped") is True
        or record.get("end_reason") == "skipped"
    )


def _score_eligible(record: dict) -> bool:
    """정상적인 카메라 연습 결과만 점수 통계에 사용한다."""

    return (
        record.get("mode") == "camera"
        and not _is_skipped(record)
        and record.get("end_reason")
        in (None, "locked")
    )


def _build_score_versions(
    records: list[dict],
) -> list[MirrorScoreVersionStat]:
    """AI 채점 버전별로 점수 및 연습용 별을 집계한다."""

    grouped = defaultdict(list)

    for record in records:

        if not _score_eligible(record):
            continue

        score = record.get("score")
        stars = record.get("stars")

        has_score = _valid_number(
            score, 0, 100
        )

        has_stars = _valid_int(
            stars, 0, 3
        )

        if not has_score and not has_stars:
            continue

        version = record.get("score_version")

        if (
            not isinstance(version, str)
            or not version.strip()
        ):
            version = None

        grouped[version].append(record)

    results = []

    for version, rows in sorted(
        grouped.items(),
        key=lambda item: (
            item[0] is None,
            item[0] or "",
        ),
    ):

        scores = [
            float(record["score"])
            for record in rows
            if _valid_number(
                record.get("score"), 0, 100
            )
        ]

        stars = [
            record["stars"]
            for record in rows
            if _valid_int(
                record.get("stars"), 0, 3
            )
        ]

        results.append(
            MirrorScoreVersionStat(
                score_version=version,
                scored_records=len(scores),
                best_score=(
                    max(scores)
                    if scores else None
                ),
                average_score=_average(scores),
                star_records=len(stars),
                total_stars=sum(stars),
                average_stars=_average(stars),
            )
        )

    return results


def _build_end_reasons(
    records: list[dict],
) -> MirrorEndReasonStat:

    counts = {
        "locked": 0,
        "skipped": 0,
        "camera_denied": 0,
        "exit": 0,
        "unknown": 0,
    }

    mapping = {
        "locked": "locked",
        "skipped": "skipped",
        "cameraDenied": "camera_denied",
        "exit": "exit",
    }

    for record in records:

        reason = record.get("end_reason")

        if reason in mapping:
            counts[mapping[reason]] += 1

        elif _is_skipped(record):
            # 종료 사유가 없던 과거 데이터 지원
            counts["skipped"] += 1

        else:
            counts["unknown"] += 1

    return MirrorEndReasonStat(**counts)


def _summarize(
    records: list[dict],
) -> MirrorDetailStat:

    record_count = len(records)

    camera = sum(
        record.get("mode") == "camera"
        for record in records
    )

    touch = sum(
        record.get("mode") == "touch"
        for record in records
    )

    skipped = sum(
        _is_skipped(record)
        for record in records
    )

    recorded_walks = len({
        record["walk_id"]
        for record in records
    })

    # 실제 시도 횟수가 저장된 데이터만 사용
    attempts = [
        record["attempts"]
        for record in records
        if _valid_int(
            record.get("attempts"), 0, 100
        )
    ]

    # 얼굴 추적 시간은 카메라 기록에서만 집계
    tracked_seconds = [
        float(record["tracked_sec"])
        for record in records
        if (
            record.get("mode") == "camera"
            and _valid_number(
                record.get("tracked_sec"),
                0,
                600,
            )
        )
    ]

    versions = _build_score_versions(
        records
    )

    scored_count = sum(
        version.scored_records
        for version in versions
    )

    return MirrorDetailStat(
        records=record_count,
        recorded_walks=recorded_walks,

        camera_records=camera,
        touch_records=touch,

        unknown_mode_records=(
            record_count - camera - touch
        ),

        camera_ratio=_ratio(
            camera, record_count
        ),

        touch_ratio=_ratio(
            touch, record_count
        ),

        skipped_records=skipped,

        scored_records=scored_count,

        unscored_records=(
            record_count - scored_count
        ),

        attempt_records=len(attempts),

        total_attempts=sum(attempts),

        tracked_records=len(tracked_seconds),

        total_tracked_sec=(
            round(sum(tracked_seconds), 2)
            if tracked_seconds else None
        ),

        average_tracked_sec=_average(
            tracked_seconds
        ),

        end_reasons=_build_end_reasons(
            records
        ),

        score_versions=versions,
    )


def build_mirror_detail(
    walks: dict[str, Walk],
    attempts: list[dict],
) -> MirrorDetailOut:
    """기간 내 산책을 기준으로 감정 미러링을 집계한다."""

    mirror_records = [
        record
        for record in attempts
        if (
            record.get("kind") == "mirror"
            and record.get("walk_id") in walks
        )
    ]

    summary = _summarize(
        mirror_records
    )

    content = emotions()

    topic_details = []

    for topic_id in topic_ids():

        topic_records = [
            record
            for record in mirror_records
            if walks[
                record["walk_id"]
            ].topic_id == topic_id
        ]

        topic_summary = _summarize(
            topic_records
        )

        topic_details.append(
            MirrorTopicDetail(
                topic_id=topic_id,
                label=content[topic_id]["label"],
                **topic_summary.model_dump(),
            )
        )

    return MirrorDetailOut(
        **summary.model_dump(),
        topics=topic_details,
    )
