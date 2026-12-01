
"""산책 상태 전환 및 진행 단계 조건부 수정."""

from typing import Literal

from fastapi import HTTPException

from ..schemas import Walk
from ..store import Store


MAX_RETRIES = 3


def _latest_walk(
    store: Store,
    original: Walk,
) -> Walk:
    """최신 산책 상태를 조회한다."""

    current = store.get_walk(
        original.id
    )

    if current is None:

        raise HTTPException(
            status_code=404,
            detail="산책 기록을 찾을 수 없어요.",
        )

    # 기기 기록 연결 등으로 소유 정보가
    # 변경된 요청은 그대로 처리하지 않는다.
    if current.child_id != original.child_id:

        raise HTTPException(
            status_code=409,
            detail={
                "code": "WALK_OWNER_CHANGED",
                "message": (
                    "산책 정보가 변경되었어요. "
                    "다시 시도해 주세요."
                ),
            },
        )

    return current


def _conflict():

    return HTTPException(
        status_code=409,
        detail={
            "code": "WALK_UPDATE_CONFLICT",
            "message": (
                "산책 정보가 변경되었어요. "
                "다시 시도해 주세요."
            ),
        },
    )


def _already_closed():

    return HTTPException(
        status_code=409,
        detail="이미 끝난 산책이에요.",
    )


# ---------- 산책 완료 및 중단 ----------

def transition_walk(
    store: Store,
    walk: Walk,
    target: Literal["completed", "stopped"],
) -> Walk:
    """진행 중인 산책을 완료 또는 중단 상태로 전환한다."""

    if target not in ("completed", "stopped"):
        raise ValueError("잘못된 산책 상태예요.")

    for _ in range(MAX_RETRIES):

        current = _latest_walk(
            store,
            walk,
        )

        # 완료 요청은 재시도를 허용한다.
        # 보상 저장 실패 이후 복구에도 사용한다.
        if (
            target == "completed"
            and current.status == "completed"
        ):

            return current

        # 중단 또는 완료된 산책의 상태 변경 금지
        if current.status != "inProgress":

            raise _already_closed()

        updated = store.update_walk_if(
            expected=current,
            changes={
                "status": target,
            },
        )

        if updated is not None:
            return updated

        # 다른 요청이 먼저 수정했다면
        # 최신 상태를 다시 읽어서 검증한다.

    raise _conflict()


# ---------- 학습 진행 단계 ----------

def advance_walk_step(
    store: Store,
    walk: Walk,
    target_step: int,
) -> Walk:
    """산책의 학습 진행 단계를 앞으로만 이동시킨다."""

    if target_step not in (1, 2):

        raise ValueError(
            "잘못된 학습 진행 단계예요."
        )

    for _ in range(MAX_RETRIES):

        current = _latest_walk(
            store,
            walk,
        )

        if current.status != "inProgress":

            raise _already_closed()

        # 이미 해당 단계 이상이면
        # 기존 최신 상태를 그대로 반환한다.
        if current.step >= target_step:

            return current

        updated = store.update_walk_if(
            expected=current,
            changes={
                "step": target_step,
            },
        )

        if updated is not None:

            return updated

    raise _conflict()
