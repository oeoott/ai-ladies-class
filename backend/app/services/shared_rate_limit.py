
"""공유 저장소 기반 비밀번호 인증 시도 제한."""

import hashlib
import hmac
import math
import time

from collections.abc import Callable
from uuid import uuid4

from fastapi import HTTPException

from .. import config
from ..store import Store


MAX_ATTEMPTS = 5

WINDOW_SECONDS = 15 * 60

RECORD_TTL = 30 * 60

MAX_RETRIES = 10


# ---------- 인증 제한 식별자 ----------

def attempt_key(key: str) -> str:

    secret = config.settings.jwt_secret

    if not secret:

        raise HTTPException(
            status_code=503,
            detail="인증 서비스를 사용할 수 없어요.",
        )

    # 이메일 및 보호자 ID 원문은 저장하지 않는다.
    return hmac.new(
        secret.encode("utf-8"),
        f"auth-rate-limit:v1:{key}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _unavailable():

    return HTTPException(
        status_code=503,
        detail={
            "code": "AUTH_RATE_LIMIT_UNAVAILABLE",
            "message": "잠시 후 다시 시도해 주세요.",
        },
        headers={
            "Retry-After": "1",
        },
    )


def _limited(seconds: float):

    return HTTPException(
        status_code=429,
        detail="인증 시도가 너무 많아요. 잠시 후 다시 시도해 주세요.",
        headers={
            "Retry-After": str(
                max(1, math.ceil(seconds))
            ),
        },
    )


# ---------- 인증 시도 횟수 선점 ----------

def reserve_attempt(
    store: Store,
    key: str,
    clock: Callable[[], float],
) -> dict:

    for _ in range(MAX_RETRIES):

        now = clock()

        try:

            current = store.get_auth_attempt(key)

        except Exception:

            raise _unavailable() from None

        revision = (
            current["revision"]
            if current is not None
            else None
        )

        # 신규 제한 시간 또는 이전 제한 시간 만료
        if (
            current is None
            or current["window_end"] <= now
        ):

            count = 0

            window_end = now + WINDOW_SECONDS

        else:

            count = current["count"]

            window_end = current["window_end"]

        # 비밀번호 검사 전에 제한 횟수 확인
        if count >= MAX_ATTEMPTS:

            raise _limited(
                window_end - now
            )

        updated = {
            "revision": uuid4().hex,
            "count": count + 1,
            "window_end": window_end,
            "ttl": RECORD_TTL,
        }

        try:

            saved = store.update_auth_attempt_if(
                key,
                expected_revision=revision,
                changes=updated,
            )

        except Exception:

            raise _unavailable() from None

        if saved:

            return updated

        # 다른 요청이 먼저 인증 시도 횟수를 확보했다면
        # 최신 상태를 다시 조회한다.

    raise _unavailable()


# ---------- 인증 성공 시 제한 초기화 ----------

def clear_attempt(
    store: Store,
    key: str,
    reservation: dict,
) -> None:

    updated = {
        "revision": uuid4().hex,
        "count": 0,
        "window_end": 0,
        "ttl": RECORD_TTL,
    }

    try:

        store.update_auth_attempt_if(
            key,
            expected_revision=reservation["revision"],
            changes=updated,
        )

    except Exception:

        raise _unavailable() from None

    # 다른 인증 요청이 먼저 상태를 변경했다면
    # 이후의 시도까지 지우지 않도록 재시도하지 않는다.


# ---------- 공유 저장소 비밀번호 검증 ----------

def verify_shared(
    store: Store,
    key: str,
    check_password: Callable[[], bool],
    *,
    clock: Callable[[], float] | None = None,
) -> bool:

    hashed_key = attempt_key(key)

    reservation = reserve_attempt(
        store,
        hashed_key,
        clock or time.time,
    )

    # 시도 횟수 확보 이후 실제 비밀번호 확인
    ok = check_password()

    if ok:

        clear_attempt(
            store,
            hashed_key,
            reservation,
        )

    return ok


# ---------- 기존 제한 서비스와의 호환 ----------

def verify_password_attempt(
    store: Store,
    local_limiter,
    key: str,
    check_password: Callable[[], bool],
) -> bool:

    # 기존 단일 서버 및 개발 환경
    if not config.settings.auth_shared_rate_limit:

        return local_limiter.verify(
            key,
            check_password,
        )

    # 공유 저장소 기반 인증 제한
    return verify_shared(
        store,
        key,
        check_password,
    )
