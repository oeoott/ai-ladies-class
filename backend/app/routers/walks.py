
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
    open_walk,
    today_kst,
    walk_or_404,
)
from ..schemas import (
    LearningProgress,
    Walk,
    WalkComplete,
    WalkStart,
)
from ..services.learning import build_progress
from ..store import Store, get_store


router = APIRouter(tags=["산책"])


@router.get("/topics")
def list_topics():
    return [
        {
            "id": topic,
            "label": emotions()[topic]["label"],
        }
        for topic in topic_ids()
    ]


@router.post(
    "/walks",
    response_model=Walk,
)
def start_walk(
    body: WalkStart,
    guardian: dict | None = Depends(current_guardian),
    store: Store = Depends(get_store),
):
    check_child(
        body.child_id,
        guardian,
        store,
    )

    return store.create_walk(
        child_id=body.child_id,
        topic_id=body.topic_id,
        level=body.level,
        review=body.review,
        day=body.day or today_kst(),
    )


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


@router.post(
    "/walks/{walk_id}/stop",
    response_model=Walk,
)
def stop_walk(
    walk: Walk = Depends(walk_or_404),
    store: Store = Depends(get_store),
):
    walk.status = "stopped"

    store.save_walk(walk)

    return walk



@router.post(
    "/walks/{walk_id}/complete",
    response_model=WalkComplete,
)
def complete_walk(
    walk: Walk = Depends(walk_or_404),
    store: Store = Depends(get_store),
):
    """산책 완료 및 스티커 지급. 재요청을 통한 보상 복구 지원."""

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
        walk.status = "completed"

        store.save_walk(walk)

    # 이미 완료된 산책도 스티커 지급 여부를 다시 확인한다.
    # 이전 요청에서 스티커 지급에 실패했다면 복구된다.
    # 기존 give_sticker()가 동일 날짜의 중복 지급을 방지한다.
    given = (
        False
        if walk.review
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



@router.get("/children/{child_id}/stickers")
def stickers(
    child_id: str = Depends(child_access),
    store: Store = Depends(get_store),
):
    return {
        "days": store.sticker_days(child_id),
    }
