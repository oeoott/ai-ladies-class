
"""학습 리포트 발송 직전 보호자 및 아동 권한 재검증."""

from fastapi import HTTPException

from ..store import Store
from . import consent, email_verification


def require_delivery_access(
    store: Store,
    guardian: dict,
    child_id: str,
) -> dict:
    """최신 보호자 정보를 확인하고 발송 가능 여부를 검증한다."""

    current = store.get_guardian(
        guardian["id"]
    )

    # 계정이 삭제된 경우
    if current is None:

        raise HTTPException(
            status_code=401,
            detail={
                "code": "GUARDIAN_NOT_FOUND",
                "message": "보호자 계정을 찾을 수 없어요.",
            },
        )

    # 비밀번호 변경 등으로 기존 인증이 무효화된 경우
    if (
        current.get("auth_version", 0)
        != guardian.get("auth_version", 0)
    ):

        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTH_VERSION_CHANGED",
                "message": "다시 로그인해 주세요.",
            },
        )

    # 이메일 정보가 변경된 경우
    if current["email"] != guardian["email"]:

        raise HTTPException(
            status_code=409,
            detail={
                "code": "EMAIL_CHANGED",
                "message": "이메일 정보가 변경되었어요.",
            },
        )

    # 이메일 인증 상태 확인
    if not email_verification.is_verified(current):

        raise HTTPException(
            status_code=403,
            detail={
                "code": "EMAIL_VERIFICATION_REQUIRED",
                "message": "이메일 인증이 필요해요.",
            },
        )

    # 현재 개인정보 동의 상태 확인
    status = consent.get_status(current)

    if not status["accepted"]:

        raise HTTPException(
            status_code=403,
            detail={
                "code": "GENERAL_CONSENT_REQUIRED",
                "message": "개인정보 이용 동의가 필요해요.",
            },
        )

    # 발송 준비 과정에서 동의 상태가 변경된 경우
    if (
        current.get("consent_records", [])
        != guardian.get("consent_records", [])
    ):

        raise HTTPException(
            status_code=409,
            detail={
                "code": "CONSENT_CHANGED",
                "message": "개인정보 동의 정보가 변경되었어요.",
            },
        )

    # 아동 소유권 및 존재 여부 확인
    child = store.get_child(
        current["id"],
        child_id,
    )

    if child is None:

        raise HTTPException(
            status_code=403,
            detail={
                "code": "CHILD_PROFILE_REQUIRED",
                "message": "아이 프로필을 찾을 수 없어요.",
            },
        )

    # 아동 삭제 진행 중 발송 차단
    if child.get("deleting") is True:

        raise HTTPException(
            status_code=409,
            detail={
                "code": "CHILD_DELETION_IN_PROGRESS",
                "message": "아이 정보가 삭제 중이에요.",
            },
        )

    return current
