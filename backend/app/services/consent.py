
"""보호자 개인정보 수집 및 이용 동의 기록 관리."""

from ..store import Store, now_iso


# 실제 동의 문서 확정 후 정식 버전으로 변경
CURRENT_VERSION = "draft-v1"


def get_status(guardian: dict) -> dict:
    """현재 동의 문서 버전에 대한 보호자 동의 상태."""

    records = guardian.get("consent_records") or []

    for record in reversed(records):
        if record["version"] == CURRENT_VERSION:
            return {
                "version": CURRENT_VERSION,
                "accepted": True,
                "accepted_at": record["accepted_at"],
            }

    return {
        "version": CURRENT_VERSION,
        "accepted": False,
        "accepted_at": None,
    }


def record_consent(
    store: Store,
    guardian: dict,
    version: str,
) -> dict | None:
    """보호자의 명시적 동의를 기록한다."""

    if version != CURRENT_VERSION:
        return None

    current = store.get_guardian(
        guardian["id"]
    )

    if current is None:
        return None

    # 비밀번호 재설정 등으로 인증 상태가 변경됐는지 확인
    if current.get("auth_version", 0) != guardian.get(
        "auth_version", 0
    ):
        return None

    status = get_status(current)

    # 동일한 문서에 다시 동의해도
    # 중복 기록을 생성하지 않는다.
    if status["accepted"]:
        return status

    previous_records = current.get(
        "consent_records"
    )

    records = list(previous_records or [])

    record = {
        "version": version,
        "accepted_at": now_iso(),
    }

    records.append(record)

    expected = {
        "consent_records": previous_records,
        "auth_version": current.get("auth_version"),
    }

    changes = {
        "consent_records": records,
    }

    updated = store.update_guardian_if(
        guardian["id"],
        expected,
        changes,
    )

    if updated:
        return {
            "version": version,
            "accepted": True,
            "accepted_at": record["accepted_at"],
        }

    # 동시 요청으로 다른 요청이 먼저 동의한 경우
    latest = store.get_guardian(guardian["id"])

    if latest is None:
        return None

    if latest.get("auth_version", 0) != guardian.get(
        "auth_version", 0
    ):
        return None

    status = get_status(latest)

    return status if status["accepted"] else None
