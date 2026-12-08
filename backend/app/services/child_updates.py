
"""아동 문서 조건부 수정 및 충돌 처리."""

from collections.abc import Callable

from fastapi import HTTPException

from ..store import Store
from .child_lifecycle import require_active_child

MAX_RETRIES = 3


def update_child_fields(
    store: Store,
    guardian_id: str,
    child_id: str,
    build_changes: Callable[[dict], dict],
) -> dict:
    """최신 아동 정보를 기준으로 변경 사항을 계산하고 저장한다."""

    for _ in range(MAX_RETRIES):

        current = store.get_child(
            guardian_id,
            child_id,
        )

        if current is None:

            raise HTTPException(
                status_code=403,
                detail="이 보호자의 아이 기록이 아니에요.",
            )

        require_active_child(current)

        # 최신 문서로 변경 사항 계산
        changes = build_changes(current)

        # 실제로 값이 바뀐 항목만 저장
        changes = {
            key: value
            for key, value in changes.items()
            if current.get(key) != value
        }

        # 변경 사항이 없으면 저장하지 않음
        if not changes:
            return current

        # 변경하려는 항목의 기존 값
        expected = {
            key: current.get(key)
            for key in changes
        }

        expected["deleting"] = current.get("deleting")

        updated = store.update_child_if(
            guardian_id,
            child_id,
            expected=expected,
            changes=changes,
        )

        if updated is not None:
            return updated

        # 충돌 발생 시 다음 반복에서
        # 최신 문서를 다시 읽고 변경 사항을 계산한다.

    raise HTTPException(
        status_code=409,
        detail={
            "code": "CHILD_UPDATE_CONFLICT",
            "message": (
                "아이 정보가 변경되었어요. "
                "다시 시도해 주세요."
            ),
        },
    )
