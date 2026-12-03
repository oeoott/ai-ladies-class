
"""보호자 이메일 인증용 일회용 토큰 관리."""

import hashlib
import hmac
import secrets
import time

from ..store import Store


TOKEN_EXPIRES_SECONDS = 15 * 60
RESEND_INTERVAL_SECONDS = 60

# 6자리 숫자 코드. 틀린 입력이 MAX_ATTEMPTS번이 되면 코드를 지운다(다시 받아야 함).
CODE_DIGITS = 6
MAX_ATTEMPTS = 5


def new_code() -> str:
    """메일로 보내는 6자리 숫자 코드."""
    return f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"


def code_active(guardian: dict | None, prefix: str, now: int) -> bool:
    """아직 쓸 수 있는 코드가 있는지 (없거나, 만료됐거나, 시도 초과로 지워졌으면 False)."""
    if guardian is None:
        return False
    expires_at = guardian.get(f"{prefix}_expires_at")
    return bool(guardian.get(f"{prefix}_hash")) and expires_at is not None and now < expires_at


def count_wrong_attempt(store: Store, guardian: dict, prefix: str) -> None:
    """틀린 코드 한 번을 센다. MAX_ATTEMPTS번째에는 코드를 지운다."""
    attempts = (guardian.get(f"{prefix}_attempts") or 0) + 1
    changes = {f"{prefix}_attempts": attempts}
    if attempts >= MAX_ATTEMPTS:
        changes.update({
            f"{prefix}_hash": None,
            f"{prefix}_expires_at": None,
            f"{prefix}_attempts": None,
        })
    # 동시에 들어온 다른 시도와 겹치면 한 번만 센다.
    store.update_guardian_if(
        guardian["id"],
        {
            f"{prefix}_hash": guardian.get(f"{prefix}_hash"),
            f"{prefix}_attempts": guardian.get(f"{prefix}_attempts"),
        },
        changes,
    )


def hash_token(token: str) -> str:
    """인증 토큰을 SHA-256 해시로 변환한다."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_verified(guardian: dict) -> bool:
    """보호자의 이메일 인증 완료 여부."""
    return guardian.get("email_verified_at") is not None


def issue_token(
    store: Store,
    guardian_id: str,
    *,
    now: int | None = None,
) -> str | None:
    """인증 토큰을 생성하고 해시 및 만료 시각을 저장한다.

    원본 토큰은 이메일 발송에만 사용한다.
    이미 인증되었거나 재발급 제한 중이면 None을 반환한다.
    """

    now = int(time.time()) if now is None else now

    guardian = store.get_guardian(guardian_id)

    if guardian is None or is_verified(guardian):
        return None

    last_issued = guardian.get("email_token_issued_at")

    # 인증 이메일 반복 발송 제한
    if (
        last_issued is not None
        and now - last_issued < RESEND_INTERVAL_SECONDS
    ):
        return None

    token = new_code()

    expected = {
        "email_verified_at": guardian.get("email_verified_at"),
        "email_token_hash": guardian.get("email_token_hash"),
        "email_token_issued_at": last_issued,
    }

    changes = {
        "email_token_hash": hash_token(token),
        "email_token_issued_at": now,
        "email_token_expires_at": now + TOKEN_EXPIRES_SECONDS,
        "email_token_attempts": 0,
    }

    updated = store.update_guardian_if(
        guardian_id,
        expected,
        changes,
    )

    return token if updated else None


def verify_token(
    store: Store,
    guardian_id: str,
    token: str,
    *,
    now: int | None = None,
) -> bool:
    """토큰을 검증하고 이메일 인증을 완료한다."""

    now = int(time.time()) if now is None else now

    guardian = store.get_guardian(guardian_id)

    if guardian is None or is_verified(guardian):
        return False

    saved_hash = guardian.get("email_token_hash")
    expires_at = guardian.get("email_token_expires_at")

    if not saved_hash or expires_at is None:
        return False

    # 만료된 토큰 거부
    if now >= expires_at:
        return False

    # 토큰 비교
    if not hmac.compare_digest(
        hash_token(token),
        saved_hash,
    ):
        count_wrong_attempt(store, guardian, "email_token")
        return False

    expected = {
        "email_verified_at": guardian.get("email_verified_at"),
        "email_token_hash": saved_hash,
        "email_token_expires_at": expires_at,
    }

    changes = {
        "email_verified_at": now,
        "email_token_hash": None,
        "email_token_expires_at": None,
        "email_token_issued_at": None,
        "email_token_attempts": None,
    }

    # 한 번 인증된 토큰은 다시 사용할 수 없다.
    return store.update_guardian_if(
        guardian_id,
        expected,
        changes,
    )
