from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from . import config
from .schemas import Walk
from .services import auth, email_verification
from .store import Store, get_store

from .services import privacy
from .services.child_lifecycle import require_active_child


KST = timezone(timedelta(hours=9))
_bearer = HTTPBearer(auto_error=False)
_LOGIN = {"WWW-Authenticate": "Bearer"}


def today_kst():
    return datetime.now(KST).date()


# ---------- 보호자 ----------
def current_guardian(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    store: Store = Depends(get_store),
) -> dict | None:
    """보호자 JWT, 인증 버전 및 이메일 인증 여부 확인."""

    if cred is None:

        # 인증 헤더를 보냈지만 형식이 잘못된 경우
        if request.headers.get("Authorization") is not None:

            raise HTTPException(
                status_code=401,
                detail="올바른 인증 정보가 필요해요.",
                headers=_LOGIN,
            )

        # 인증 헤더 자체가 없는 비로그인 요청
        return None

    claims = auth.read_token_claims(
        cred.credentials
    )

    guardian = (
        store.get_guardian(claims["sub"])
        if claims
        else None
    )

    if guardian is None:
        raise HTTPException(
            401,
            "다시 로그인해 주세요.",
            headers=_LOGIN,
        )

    # 비밀번호 재설정 이전에 발급된 JWT 차단
    if claims["ver"] != guardian.get("auth_version", 0):
        raise HTTPException(
            401,
            "다시 로그인해 주세요.",
            headers=_LOGIN,
        )

    # 기존 이메일 인증 검사 유지
    if (
        config.settings.email_verification_required
        and not email_verification.is_verified(guardian)
    ):
        raise HTTPException(
            403,
            "이메일 인증을 먼저 완료해 주세요.",
        )

    return guardian




def require_guardian(guardian: dict | None = Depends(current_guardian)) -> dict:
    if guardian is None:
        raise HTTPException(401, "로그인이 필요해요.", headers=_LOGIN)
    return guardian


# ---------- 아이 소유 확인 ----------

def check_child(
    child_id: str,
    guardian: dict | None,
    store: Store,
) -> None:
    """아동 프로필 및 기기 기록 접근 권한을 검증한다."""

    # ---------- 1. 비로그인 접근 제한 ----------

    if guardian is None:

        # 개인정보 보호 강제 적용 환경에서는
        # 아동 데이터에 비로그인으로 접근할 수 없다.
        if privacy.enforcement_enabled():

            raise HTTPException(
                status_code=401,
                detail={
                    "code": "LOGIN_REQUIRED",
                    "message": "보호자 로그인이 필요해요.",
                },
                headers=_LOGIN,
            )

    # ---------- 2. 기기 연결 정보 확인 ----------

    claim = (
        store.get_device_claim(child_id)
        if child_id.startswith("device-")
        else None
    )

    # ---------- 3. 기존 비로그인 환경 호환 ----------

    if guardian is None:

        # 보호자 프로필 또는 연결된 기기의 기록은
        # 비로그인 상태로 접근할 수 없다.
        if claim or store.find_child(child_id):

            raise HTTPException(
                status_code=401,
                detail="로그인이 필요해요.",
                headers=_LOGIN,
            )

        return

    # ---------- 4. 연결된 기기 접근 권한 ----------

    if claim:

        # 다른 보호자의 기기 접근 차단
        if claim["guardian_id"] != guardian["id"]:

            raise HTTPException(
                status_code=403,
                detail="이 보호자의 아이 기록이 아니에요.",
            )

        # 기기가 연결된 실제 아동 프로필 확인
        linked_child = store.get_child(
            guardian["id"],
            claim["child_id"],
        )

        if linked_child is None:

            raise HTTPException(
                status_code=403,
                detail="연결된 아이 프로필이 없어요.",
            )

        require_active_child(linked_child)

        return

        # 삭제되었거나 존재하지 않는 프로필에
        # 연결된 기기 기록 접근 차단
        if linked_child is None:

            raise HTTPException(
                status_code=403,
                detail="연결된 아이 프로필이 없어요.",
            )

        return

    # ---------- 5. 일반 아동 프로필 접근 권한 ----------

    child = store.get_child(
        guardian["id"],
        child_id,
    )

    if child is None:

        raise HTTPException(
            status_code=403,
            detail="이 보호자의 아이 기록이 아니에요.",
        )

    require_active_child(child)


def child_access(child_id: str, guardian: dict | None = Depends(current_guardian),
                 store: Store = Depends(get_store)) -> str:
    """경로에 child_id가 있는 API에 건다."""
    check_child(child_id, guardian, store)
    return child_id


# ---------- 산책·대화 ----------
def walk_or_404(walk_id: str, guardian: dict | None = Depends(current_guardian),
                store: Store = Depends(get_store)) -> Walk:
    walk = store.get_walk(walk_id)
    if walk is None:
        raise HTTPException(404, "산책 기록을 찾을 수 없어요.")
    check_child(walk.child_id, guardian, store)
    return walk


def open_walk(walk: Walk = Depends(walk_or_404)) -> Walk:
    if walk.status != "inProgress":
        raise HTTPException(409, "이미 끝난 산책이에요.")
    return walk


def conversation_or_404(conversation_id: str, guardian: dict | None = Depends(current_guardian),
                        store: Store = Depends(get_store)) -> dict:
    conv = store.get_conversation(conversation_id)
    if conv is None:
        raise HTTPException(404, "대화를 찾을 수 없어요.")
    check_child(conv["child_id"], guardian, store)
    return conv



# ---------- 개인정보 동의 기반 학습 권한 ----------

def learning_child_access(
    child_id: str,
    guardian: dict | None = Depends(current_guardian),
    store: Store = Depends(get_store),
) -> str:

    check_child(
        child_id,
        guardian,
        store,
    )

    privacy.require_learning_access(
        store,
        guardian,
        child_id,
    )

    return child_id


def learning_open_walk(
    walk: Walk = Depends(open_walk),
    guardian: dict | None = Depends(current_guardian),
    store: Store = Depends(get_store),
) -> Walk:

    privacy.require_learning_access(
        store,
        guardian,
        walk.child_id,
    )

    return walk
def open_conversation(conv: dict = Depends(conversation_or_404), store: Store = Depends(get_store)) -> dict:
    """턴을 받을 대화: 그 산책이 아직 진행 중이어야 한다. 완료·중단된 산책이면 409 (프론트는 로컬 대본으로 이어 감)."""
    walk = store.get_walk(conv["walk_id"])
    if walk is None:
        raise HTTPException(404, "산책 기록을 찾을 수 없어요.")
    if walk.status != "inProgress":
        raise HTTPException(409, "이미 끝난 산책이에요.")
    return conv
