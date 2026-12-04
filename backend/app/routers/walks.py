
"""공통: 하루 한 감정 산책(학습 1→2→3)과 스티커."""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)

from .. import config
from ..content import emotions, topic_ids

from ..deps import (
    check_child,
    child_access,
    current_guardian,
    today_kst,
    walk_or_404,
)

from ..schemas import (
    LearningProgress,
    Walk,
    WalkComplete,
    WalkStart,
)

from ..services import idempotency, privacy
from ..services.idempotency import IdempotencyKey
from ..services.learning import build_progress
from ..services.walk_updates import transition_walk

from ..store import Store, get_store


router = APIRouter(tags=["산책"])


# ---------- 학습 주제 조회 ----------

@router.get("/topics")
def list_topics():

    return [
        {
            "id": topic,
            "label": emotions()[topic]["label"],
        }
        for topic in topic_ids()
    ]


# ---------- 산책 시작 ----------

@router.post("/walks", response_model=Walk)
def start_walk(
    body: WalkStart,
    guardian: dict | None = Depends(current_guardian),
    store: Store = Depends(get_store),
    idempotency_key: IdempotencyKey = None,
):
    """새로운 산책을 시작하고 학습 난이도를 결정한다."""

    # 아동 소유권 및 접근 권한 검증
    # 삭제 진행 중인 아동의 접근도 차단한다.
    check_child(
        body.child_id,
        guardian,
        store,
    )

    # 개인정보 동의 및 학습 권한 검증
    privacy.require_learning_access(
        store,
        guardian,
        body.child_id,
    )

    # 기본적으로 기존 클라이언트 난이도를 사용한다.
    level = body.level

    # 서버 난이도 연동이 활성화된 경우,
    # 새로운 일반 학습에는 최신 레벨 테스트 결과를 적용한다.
    if (
        config.settings.placement_level_sync
        and not body.review
        and not body.replay
    ):

        placement = store.latest_placement(
            body.child_id
        )

        if placement is not None:

            saved_level = placement.get("level")

            if saved_level in ("basic", "expand"):

                level = saved_level

    # 복습 및 기존 산책의 난이도 정책 유지
    # Idempotency-Key 기반 중복 산책 생성 방지
    return idempotency.create_walk(
        store,
        idempotency_key,
        child_id=body.child_id,
        topic_id=body.topic_id,
        level=level,
        review=body.review,
        replay=body.replay,
        replay_step=body.replay_step if body.replay else None,
        day=body.day or today_kst(),
    )


# ---------- 산책 조회 ----------

@router.get(
    "/walks/{walk_id}",
    response_model=Walk,
)
def get_walk(
    walk: Walk = Depends(walk_or_404),
):

    return walk


# ---------- 학습 진행 상태 ----------

@router.get(
    "/walks/{walk_id}/progress",
    response_model=LearningProgress,
)
def get_learning_progress(
    walk: Walk = Depends(walk_or_404),
    store: Store = Depends(get_store),
):
    """실제 학습 기록에 따른 산책 진행 상태 조회."""

    return build_progress(
        store,
        walk,
    )


# ---------- 산책 중단 ----------

@router.post(
    "/walks/{walk_id}/stop",
    response_model=Walk,
)
def stop_walk(
    walk: Walk = Depends(walk_or_404),
    store: Store = Depends(get_store),
):
    """산책을 중단하고 동시 상태 변경 충돌을 방지한다."""

    return transition_walk(
        store,
        walk,
        "stopped",
    )


# ---------- 산책 완료 및 스티커 지급 ----------

@router.post(
    "/walks/{walk_id}/complete",
    response_model=WalkComplete,
)
def complete_walk(
    walk: Walk = Depends(walk_or_404),
    store: Store = Depends(get_store),
    guardian: dict | None = Depends(current_guardian),
):
    """산책 완료 및 스티커 지급. 재요청을 통한 보상 복구 지원."""

    # 개인정보 동의 및 학습 권한 검증
    privacy.require_learning_access(
        store,
        guardian,
        walk.child_id,
    )

    # 중단된 산책은 완료 처리할 수 없다.
    if walk.status == "stopped":

        raise HTTPException(
            status_code=409,
            detail="이미 중단된 산책이에요.",
        )

    # 아직 완료되지 않은 산책만 완료 조건을 검증한다.
    if walk.status == "inProgress":

        if config.settings.learning_completion_required:

            progress = build_progress(
                store,
                walk,
            )

            if not progress.ready_to_complete:

                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": (
                            "아직 완료하지 않은 학습이 있어요."
                        ),
                        "missing_steps": (
                            progress.missing_steps
                        ),
                        "completed_steps": (
                            progress.completed_steps
                        ),
                    },
                )

        # 산책 완료 상태를 먼저 저장한다.
        # CAS 기반 상태 전환으로 동시 요청 충돌을 방지한다.
        walk = transition_walk(
            store,
            walk,
            "completed",
        )

    # Phase 10-B-3:
    # 스티커 지급 직전 아동 접근 권한 재검증
    # 산책 완료 처리 도중 아동 삭제가 시작되었거나
    # 아동 프로필이 삭제된 경우 보상 생성을 차단한다.
    check_child(
        walk.child_id,
        guardian,
        store,
    )

    # 이미 완료된 산책도 스티커 지급 여부를 다시 확인한다.
    # 이전 요청에서 스티커 지급에 실패했다면 복구된다.
    # 기존 give_sticker()가 동일 날짜의 중복 지급을 방지한다.
    # 복습 산책에는 새로운 스티커를 지급하지 않는다.
    given = (
        False
        if walk.review or walk.replay
        else store.give_sticker(
            walk.child_id,
            walk.day,
        )
    )

    return WalkComplete(
        walk=walk,
        sticker_given=given,
        sticker_count=len(
            store.sticker_days(walk.child_id)
        ),
    )


# ---------- 스티커 조회 ----------

@router.get("/children/{child_id}/stickers")
def stickers(
    child_id: str = Depends(child_access),
    store: Store = Depends(get_store),
):

    return {
        "days": store.sticker_days(child_id),
    }
