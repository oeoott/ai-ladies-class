
"""보호자 리포트 집계 (백엔드 1).

학습 참여 및 결과를 수치로 집계한다.
대화 문장, 선택한 낱말, 얼굴 특징은 반환하지 않는다.
"""

from datetime import date

from .report_emotion import build_emotion_detail
from .report_mirror import build_mirror_detail
from .report_story import build_story_detail

from ..content import emotions, topic_ids
from ..schemas import (
    EmotionStat,
    LearningSummary,
    MirrorStat,
    MonthlyReport,
    MonthWalks,
    Report,
    ResolvedCounts,
    StoryStat,
    Walk,
    WalkStat,
)
from ..store import Store


def _ratio(
    part: int,
    whole: int,
) -> float | None:
    """분모가 0이면 기록 없음으로 처리한다."""

    return (
        round(part / whole, 2)
        if whole
        else None
    )


# ---------- 학습 요약 지표 ----------

def _build_summary(
    walks: dict[str, Walk],
    attempts: list[dict],
    conversations: list[dict],
    emotion: list[EmotionStat],
    sticker_days: list[str],
    start: date,
    end: date,
) -> LearningSummary:

    # 일반 산책과 복습 산책 분리
    normal_walks = [
        walk
        for walk in walks.values()
        if not walk.review and not walk.replay
    ]

    review_walks = [
        walk
        for walk in walks.values()
        if walk.review
    ]

    # 놀이 골라서 다시 하기 (산책 수·완료율에는 넣지 않고 따로 센다)
    replay_walks = [
        walk
        for walk in walks.values()
        if walk.replay
    ]

    completed = sum(
        walk.status == "completed"
        for walk in normal_walks
    )

    stopped = sum(
        walk.status == "stopped"
        for walk in normal_walks
    )

    in_progress = sum(
        walk.status == "inProgress"
        for walk in normal_walks
    )

    # 같은 날짜에 여러 번 산책해도 하루로 계산
    active_days = len({
        walk.day
        for walk in walks.values()
    })

    # 학습 1: 감정별 집계 결과를 재사용
    emotion_answers = sum(
        stat.answers for stat in emotion
    )

    emotion_correct = sum(
        stat.correct for stat in emotion
    )

    emotion_hint_used = sum(
        stat.hint_used for stat in emotion
    )

    # 학습 2: 표정 거울
    mirror_rows = [
        row
        for row in attempts
        if row["kind"] == "mirror"
    ]

    mirror_recorded_walks = len({
        row["walk_id"]
        for row in mirror_rows
    })

    mirror_skipped_records = sum(
        bool(row.get("skipped"))
        or row.get("end_reason") == "skipped"
        for row in mirror_rows
    )

    mirror_exit_records = sum(
        row.get("end_reason") == "exit"
        for row in mirror_rows
    )

    # 유사도 점수가 기록된 횟수만 집계
    # 서로 다른 점수 산정 기준을 임의로 평균하지 않는다.
    mirror_scored_records = sum(
        row.get("score") is not None
        for row in mirror_rows
    )

    # 학습 3: 동화 행동 선택
    story_action_walks = len({
        row["walk_id"]
        for row in attempts
        if row["kind"] == "story_action"
    })

    # 그림으로 돌아간 fallback은 정상 대화에서 제외
    story_turns = 0
    participating_walks = set()

    for conv in conversations:
        successful_turns = [
            turn
            for turn in conv.get("turns", [])
            if turn.get("resolved_by") != "fallback"
        ]

        story_turns += len(successful_turns)

        if successful_turns:
            participating_walks.add(
                conv["walk_id"]
            )

    return LearningSummary(
        period_days=(end - start).days + 1,
        active_days=active_days,
        reward_days=len(set(sticker_days)),

        walks_started=len(normal_walks),
        walks_completed=completed,
        walks_stopped=stopped,
        walks_in_progress=in_progress,

        completion_rate=_ratio(
            completed,
            len(normal_walks),
        ),

        review_walks_started=len(review_walks),
        replay_walks_started=len(replay_walks),

        review_walks_completed=sum(
            walk.status == "completed"
            for walk in review_walks
        ),

        emotion_answers=emotion_answers,
        emotion_correct=emotion_correct,

        emotion_accuracy=_ratio(
            emotion_correct,
            emotion_answers,
        ),

        emotion_hint_used=emotion_hint_used,

        emotion_hint_rate=_ratio(
            emotion_hint_used,
            emotion_answers,
        ),

        mirror_recorded_walks=mirror_recorded_walks,
        mirror_skipped_records=mirror_skipped_records,
        mirror_exit_records=mirror_exit_records,
        mirror_scored_records=mirror_scored_records,

        story_action_walks=story_action_walks,
        story_participating_walks=len(
            participating_walks
        ),
        story_turns=story_turns,
    )


# ---------- 보호자 학습 리포트 ----------


def build_report(
    store: Store,
    child_id: str,
    start: date,
    end: date,
) -> Report:
    """단일 기간의 학습 리포트 생성."""

    return build_period_reports(
        store,
        child_id,
        [(start, end)],
    )[0]


def build_period_reports(
    store: Store,
    child_id: str,
    periods: list[tuple[date, date]],
) -> list[Report]:
    """학습 데이터를 한 번 조회하고 여러 기간을 집계한다."""

    walk_rows = store.list_walks(child_id)

    attempt_rows = store.list_attempts(child_id)

    conversation_rows = store.list_conversations(child_id)

    sticker_rows = store.sticker_days(child_id)

    return [
        _build_report_from_records(
            child_id=child_id,
            start=start,
            end=end,
            walk_rows=walk_rows,
            attempt_rows=attempt_rows,
            conversation_rows=conversation_rows,
            sticker_rows=sticker_rows,
        )
        for start, end in periods
    ]


def _build_report_from_records(
    child_id: str,
    start: date,
    end: date,
    walk_rows: list[Walk],
    attempt_rows: list[dict],
    conversation_rows: list[dict],
    sticker_rows: list[str],
) -> Report:
    """이미 조회한 학습 데이터를 기간별로 집계한다."""

    walks = {
        walk.id: walk
        for walk in walk_rows
        if start <= walk.day <= end
    }

    attempts = [
        row
        for row in attempt_rows
        if row.get("walk_id") in walks
    ]

    conversations = [
        conv
        for conv in conversation_rows
        if conv["walk_id"] in walks
    ]

    sticker_days = [
        day
        for day in sticker_rows
        if str(start) <= day <= str(end)
    ]

    # ---------- 학습 1 ----------

    emotion = []

    for topic_id in topic_ids():
        rows = [
            row
            for row in attempts
            if row["kind"] == "emotion"
            and walks[row["walk_id"]].topic_id == topic_id
        ]

        correct = sum(
            1
            for row in rows
            if row.get("correct")
        )

        emotion.append(
            EmotionStat(
                topic_id=topic_id,
                label=emotions()[topic_id]["label"],
                answers=len(rows),
                correct=correct,
                accuracy=_ratio(
                    correct,
                    len(rows),
                ),
                hint_used=sum(
                    1
                    for row in rows
                    if row.get("used_hint")
                ),
            )
        )

    # ---------- 학습 2 ----------

    mirror = [
        row
        for row in attempts
        if row["kind"] == "mirror"
    ]

    camera = sum(
        1
        for row in mirror
        if row.get("mode") == "camera"
    )

    touch = sum(
        1
        for row in mirror
        if row.get("mode") == "touch"
    )

    # ---------- 학습 3 ----------

    all_turns = [
        turn
        for conv in conversations
        for turn in conv["turns"]
    ]

    turns = [
        turn
        for turn in all_turns
        if turn.get("resolved_by") != "fallback"
    ]

    voice = sum(
        1
        for turn in turns
        if turn.get("input_mode") == "voice"
    )

    resolved = {
        kind: sum(
            1
            for turn in all_turns
            if turn.get("resolved_by") == kind
        )
        for kind in (
            "button",
            "exact",
            "llm",
            "fallback",
        )
    }

    # ---------- 신규 학습 요약 ----------

    summary = _build_summary(
        walks=walks,
        attempts=attempts,
        conversations=conversations,
        emotion=emotion,
        sticker_days=sticker_days,
        start=start,
        end=end,
    )

    # ---------- 최종 리포트 ----------

    return Report(
        child_id=child_id,
        from_day=start,
        to_day=end,

        walks=WalkStat(
            completed=summary.walks_completed,
            reviews=summary.review_walks_completed,
            replays=summary.replay_walks_started,
        ),

        emotion=emotion,

        emotion_by_level=build_emotion_detail(
            walks,
            attempts,
        ),

        mirror=MirrorStat(
            records=len(mirror),
            camera=camera,
            touch=touch,
            camera_ratio=_ratio(
                camera,
                len(mirror),
            ),
            touch_ratio=_ratio(
                touch,
                len(mirror),
            ),
        ),


        mirror_detail=build_mirror_detail(
            walks,
            attempts,
        ),

        story=StoryStat(
            conversations=len(conversations),
            turns=len(turns),
            voice_turns=voice,
            voice_ratio=_ratio(
                voice,
                len(turns),
            ),

            fallback_to_picture=(
                resolved["fallback"]
                + sum(
                    conv.get("fallbacks", 0)
                    for conv in conversations
                )
            ),

            blocked=sum(
                1
                for conv in conversations
                for safety in conv.get("safety", [])
                if safety.get("blocked")
            ),

            generation_limited=sum(
                conv.get("limited", 0)
                for conv in conversations
            ),

            resolved_by=ResolvedCounts(
                **resolved
            ),
        ),

        story_detail=build_story_detail(
            walks,
            attempts,
            conversations,
        ),

        sticker_days=sticker_days,
        summary=summary,
    )


# ---------- 월별 산책 리포트 ----------

def build_monthly(
    store: Store,
    child_id: str,
    year: int,
    month: int,
    months: int,
) -> MonthlyReport:
    """최근 months개월의 스티커 획득 날짜 수."""

    keys = []

    for back in range(
        months - 1,
        -1,
        -1,
    ):
        y, m = divmod(
            year * 12 + (month - 1) - back,
            12,
        )

        keys.append(
            f"{y:04d}-{m + 1:02d}"
        )

    counts = {
        key: 0
        for key in keys
    }

    for day in set(
        store.sticker_days(child_id)
    ):
        if day[:7] in counts:
            counts[day[:7]] += 1

    return MonthlyReport(
        child_id=child_id,
        months=[
            MonthWalks(
                month=key,
                walks=counts[key],
            )
            for key in keys
        ],
    )


def build_lifetime_report(
    store: Store,
    child_id: str,
    end: date,
) -> Report:
    """최초 학습 기록부터 조회 기준일까지 누적 리포트를 생성한다."""

    # 기준일까지 존재하는 산책 날짜
    walk_days = [
        walk.day
        for walk in store.list_walks(child_id)
        if walk.day <= end
    ]

    # 기존 스티커 기록도 누적 기간에 포함한다.
    sticker_days = [
        date.fromisoformat(day)
        for day in store.sticker_days(child_id)
        if day <= end.isoformat()
    ]

    recorded_days = walk_days + sticker_days

    # 학습 기록이 없다면 오늘을 시작일로 사용한다.
    start = min(
        recorded_days,
        default=end,
    )

    # 기존 기간별 리포트 집계 로직을 그대로 재사용한다.
    return build_report(
        store,
        child_id,
        start,
        end,
    )

