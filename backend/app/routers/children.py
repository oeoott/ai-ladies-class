"""아이 프로필 (백엔드 1). 보호자당 아이 1명.
별명·출생 연도(선택)·캐릭터만 받는다. 실명·사진은 받지 않는다."""
from fastapi import APIRouter, Depends, HTTPException

from ..deps import require_guardian
from ..schemas import ChildIn, ChildOut, ChildPatch
from ..store import Store, get_store

from ..schemas import DeleteChildIn, DeleteChildOut

from ..services import auth

from ..services.child_management import (
    ChildDeleteConflict,
    delete_child_profile,
)

from .auth import limiter

from ..schemas import (
    ChildLearningSettings,
    ChildSettingsOut,
)

from ..services.child_settings import (
    build_settings_response,
    update_learning_settings,
    reset_learning_settings,
)

router = APIRouter(prefix="/children", tags=["아이 프로필"])


def _out(child: dict) -> ChildOut:
    return ChildOut(**{k: child.get(k) for k in ChildOut.model_fields})


@router.post("", response_model=ChildOut, status_code=201)
def create_child(body: ChildIn, guardian: dict = Depends(require_guardian), store: Store = Depends(get_store)):
    child = store.create_child(guardian["id"], **body.model_dump())
    if child is None:
        raise HTTPException(409, "이미 아이 프로필이 있어요.")
    return _out(child)


@router.get("", response_model=list[ChildOut])
def list_children(guardian: dict = Depends(require_guardian), store: Store = Depends(get_store)):
    """보호자당 아이 1명이라 0개 또는 1개."""
    children = sorted(store.list_children(guardian["id"]), key=lambda c: c["created_at"])
    return [_out(c) for c in children]


@router.patch("/{child_id}", response_model=ChildOut)
def update_child(child_id: str, body: ChildPatch, guardian: dict = Depends(require_guardian),
                 store: Store = Depends(get_store)):
    child = store.get_child(guardian["id"], child_id)
    if child is None:
        raise HTTPException(403, "이 보호자의 아이 기록이 아니에요.")
    child.update(body.model_dump(exclude_unset=True, exclude_none=True))
    store.save_child(child)
    return _out(child)



@router.get(
    "/{child_id}",
    response_model=ChildOut,
)
def get_child_profile(
    child_id: str,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """보호자가 자신의 아동 프로필을 조회한다."""

    child = store.get_child(
        guardian["id"],
        child_id,
    )

    if child is None:

        raise HTTPException(
            403,
            "이 보호자의 아이 기록이 아니에요.",
        )

    return _out(child)



@router.delete(
    "/{child_id}",
    response_model=DeleteChildOut,
)
def remove_child_profile(
    child_id: str,
    body: DeleteChildIn,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """아동 프로필과 관련 학습 기록을 삭제한다."""

    child = store.get_child(
        guardian["id"],
        child_id,
    )

    if child is None:

        raise HTTPException(
            403,
            "이 보호자의 아이 기록이 아니에요.",
        )

    # 삭제 확인 여부 검증
    if not body.confirm:

        raise HTTPException(
            400,
            "아이 프로필 삭제에 동의해 주세요.",
        )

    # 보호자 비밀번호 재확인 및 시도 횟수 제한
    ok = limiter.verify(
        f"delete:{guardian['id']}",
        lambda: auth.verify_password(
            body.password,
            guardian["password_hash"],
        ),
    )

    if not ok:

        raise HTTPException(
            403,
            "비밀번호를 확인해 주세요.",
        )

    try:

        deleted = delete_child_profile(
            store,
            guardian,
            child_id,
        )

    except ChildDeleteConflict:

        raise HTTPException(
            409,
            "기록이 변경되었어요. 다시 시도해 주세요.",
        )

    return DeleteChildOut(
        child_id=child_id,
        deleted=deleted,
    )



# ---------- 아동 학습 환경 설정 ----------

def _owned_child(
    store: Store,
    guardian: dict,
    child_id: str,
) -> dict:
    """실제 보호자 소유의 아동 프로필을 확인한다."""

    child = store.get_child(
        guardian["id"],
        child_id,
    )

    if child is None:

        raise HTTPException(
            403,
            "이 보호자의 아이 기록이 아니에요.",
        )

    return child


@router.get(
    "/{child_id}/settings",
    response_model=ChildSettingsOut,
)
def get_child_settings(
    child_id: str,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """아동별 학습 환경 설정을 조회한다."""

    child = _owned_child(
        store,
        guardian,
        child_id,
    )

    return build_settings_response(
        child
    )


@router.patch(
    "/{child_id}/settings",
    response_model=ChildSettingsOut,
)
def patch_child_settings(
    child_id: str,
    body: ChildLearningSettings,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """아동별 학습 환경 설정을 수정한다."""

    child = _owned_child(
        store,
        guardian,
        child_id,
    )

    return update_learning_settings(
        store,
        child,
        body,
    )


@router.post(
    "/{child_id}/settings/reset",
    response_model=ChildSettingsOut,
)
def reset_child_settings(
    child_id: str,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """아동별 학습 환경 설정을 초기화한다."""

    child = _owned_child(
        store,
        guardian,
        child_id,
    )

    return reset_learning_settings(
        store,
        child,
    )
