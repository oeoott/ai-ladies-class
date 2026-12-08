
"""보호자 비밀번호 재설정 토큰 관리."""

import hmac
import time

from . import auth
from .email_verification import count_wrong_attempt, hash_token, new_code
from ..store import Store


TOKEN_EXPIRES_SECONDS = 15 * 60
RESEND_INTERVAL_SECONDS = 60


def _now() -> int:
    return int(time.time())


def issue_token(
    store: Store,
    guardian_id: str,
    *,
    now: int | None = None,
) -> str | None:
    """일회용 비밀번호 재설정 토큰 생성 및 저장."""

    now = _now() if now is None else now

    guardian = store.get_guardian(guardian_id)

    if guardian is None:
        return None

    last_issued = guardian.get(
        "reset_token_issued_at"
    )

    # 반복적인 재설정 이메일 발송 방지
    if (
        last_issued is not None
        and now - last_issued < RESEND_INTERVAL_SECONDS
    ):
        return None

    token = new_code()

    expected = {
        "password_hash": guardian["password_hash"],
        "auth_version": guardian.get("auth_version"),
        "reset_token_hash": guardian.get(
            "reset_token_hash"
        ),
        "reset_token_issued_at": last_issued,
    }

    changes = {
        "reset_token_hash": hash_token(token),
        "reset_token_issued_at": now,
        "reset_token_expires_at": (
            now + TOKEN_EXPIRES_SECONDS
        ),
        "reset_token_attempts": 0,
    }

    updated = store.update_guardian_if(
        guardian_id,
        expected,
        changes,
    )

    return token if updated else None


def reset_password(
    store: Store,
    guardian_id: str,
    token: str,
    new_password: str,
    *,
    now: int | None = None,
) -> bool:
    """재설정 토큰을 검증하고 비밀번호를 변경한다."""

    now = _now() if now is None else now

    guardian = store.get_guardian(guardian_id)

    if guardian is None:
        return False

    saved_hash = guardian.get(
        "reset_token_hash"
    )

    expires_at = guardian.get(
        "reset_token_expires_at"
    )

    if not saved_hash or expires_at is None:
        return False

    # 토큰 만료 여부
    if now >= expires_at:
        return False

    # 토큰 일치 여부
    if not hmac.compare_digest(
        hash_token(token),
        saved_hash,
    ):
        count_wrong_attempt(store, guardian, "reset_token")
        return False

    expected = {
        "password_hash": guardian["password_hash"],
        "auth_version": guardian.get("auth_version"),
        "reset_token_hash": saved_hash,
        "reset_token_expires_at": expires_at,
    }

    changes = {
        # 새 비밀번호는 반드시 해시로 저장
        "password_hash": auth.hash_password(
            new_password
        ),

        # 기존 JWT 무효화
        "auth_version": (
            guardian.get("auth_version", 0) + 1
        ),

        # 사용한 재설정 토큰 무효화
        "reset_token_hash": None,
        "reset_token_expires_at": None,
        "reset_token_issued_at": None,
        "reset_token_attempts": None,

        # 기존 이메일 인증 대기 토큰도 무효화
        "email_token_hash": None,
        "email_token_expires_at": None,
        "email_token_issued_at": None,
    }

    # 비밀번호 변경과 토큰 무효화를 함께 처리
    return store.update_guardian_if(
        guardian_id,
        expected,
        changes,
    )
