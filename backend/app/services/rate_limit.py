
"""로그인 및 탈퇴 비밀번호 시도 횟수 제한."""

import math
import time
from collections.abc import Callable
from threading import Lock

from fastapi import HTTPException


MAX_FAILURES = 5
BLOCK_SECONDS = 15 * 60


class PasswordAttemptLimiter:
    def __init__(
        self,
        max_failures: int = MAX_FAILURES,
        block_seconds: int = BLOCK_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_failures = max_failures
        self.block_seconds = block_seconds
        self.clock = clock

        self._locks = [Lock() for _ in range(32)]
        self._records = [{} for _ in range(32)]

    def verify(
        self,
        key: str,
        check_password: Callable[[], bool],
    ) -> bool:
        index = hash(key) % len(self._locks)

        with self._locks[index]:
            records = self._records[index]
            now = self.clock()

            # 만료된 기록 정리
            for expired_key in [
                k for k, (_, expires) in records.items()
                if expires <= now
            ]:
                records.pop(expired_key, None)

            failures, expires = records.get(
                key, (0, now + self.block_seconds)
            )

            # 최대 실패 횟수 초과
            if failures >= self.max_failures:
                remaining = max(1, math.ceil(expires - now))

                raise HTTPException(
                    status_code=429,
                    detail="시도 횟수가 너무 많아요. 잠시 후 다시 시도해 주세요.",
                    headers={"Retry-After": str(remaining)},
                )

            # 비밀번호가 올바르면 실패 기록 초기화
            if check_password():
                records.pop(key, None)
                return True

            failures += 1

            # 마지막 허용 시도까지 실패하면 15분간 차단
            if failures >= self.max_failures:
                expires = self.clock() + self.block_seconds

            records[key] = (failures, expires)

            return False
