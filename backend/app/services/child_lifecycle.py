
"""아동 프로필 삭제 상태 및 접근 제한 관리."""

from fastapi import HTTPException

from ..store import Store


MAX_RETRIES = 3


def require_active_child(child: dict) -> None:
    """삭제 진행 중인 아동의 일반 접근을 제한한다."""

    if child.get("deleting") is True:

        raise HTTPException(
            status_code=409,
            detail={
                "code": "CHILD_DELETION_IN_PROGRESS",
                "message": (
                    "아이 정보가 삭제 중이에요."
                ),
            },
        )


def mark_child_deleting(
    store: Store,
    guardian_id: str,
    child_id: str,
) -> dict:
    """데이터 삭제 전에 아동을 삭제 진행 상태로 전환한다."""

    for _ in range(MAX_RETRIES):

        current = store.get_child(
            guardian_id,
            child_id,
        )

        if current is None:

            raise HTTPException(
                403,
                "이 보호자의 아이 기록이 아니에요.",
            )

        # 삭제 실패 이후 재시도 허용
        if current.get("deleting") is True:
            return current

        updated = store.update_child_if(
            guardian_id,
            child_id,
            expected={
                "deleting": current.get("deleting"),
            },
            changes={
                "deleting": True,
            },
        )

        if updated is not None:
            return updated

    raise HTTPException(
        status_code=409,
        detail={
            "code": "CHILD_DELETION_CONFLICT",
            "message": (
                "아이 정보가 변경되었어요. "
                "다시 시도해 주세요."
            ),
        },
    )
