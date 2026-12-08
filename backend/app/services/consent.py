
"""보호자 개인정보 수집 및 이용 동의 기록 관리."""

from ..store import Store, now_iso
from datetime import datetime, timezone


# 실제 동의 문서 확정 후 정식 버전으로 변경
CURRENT_VERSION = "draft-v1"



def get_status(guardian: dict) -> dict:
    """현재 버전의 가장 최근 동의 상태를 반환한다."""

    records = guardian.get(
        "consent_records"
    ) or []

    for record in reversed(records):

        if record.get("version") != CURRENT_VERSION:
            continue

        # 이전 버전의 저장 구조에는
        # accepted 필드가 없으므로 True로 처리
        accepted = record.get(
            "accepted",
            True,
        ) is True

        return {
            "version": CURRENT_VERSION,
            "accepted": accepted,
            "accepted_at": (
                record.get("accepted_at")
                if accepted
                else None
            ),
            "items": record.get("items") if accepted else None,
        }

    return {
        "version": CURRENT_VERSION,
        "accepted": False,
        "accepted_at": None,
        "items": None,
    }


def record_consent(
    store: Store,
    guardian: dict,
    version: str,
    items: dict[str, bool] | None = None,
) -> dict | None:
    """보호자의 명시적 동의를 기록한다. items: 가입 동의 화면의 항목별 동의
    (privacy, guardian, camera, azure_speech → bool). 항목마다 동의 여부와 시각을 함께 남긴다."""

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

    at = now_iso()
    record = {
        "version": version,
        "accepted_at": at,
    }
    if items is not None:
        record["items"] = {
            name: {"accepted": bool(value), "at": at}
            for name, value in items.items()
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
            "items": record.get("items"),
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



def withdraw_consent(
    store: Store,
    guardian: dict,
) -> dict | None:
    """현재 개인정보 동의를 철회한다."""

    guardian_id = guardian["id"]

    for _ in range(3):

        current = store.get_guardian(
            guardian_id
        )

        if current is None:
            return None

        if current.get(
            "auth_version", 0
        ) != guardian.get("auth_version", 0):

            return None

        status = get_status(current)

        records = list(
            current.get("consent_records") or []
        )

        settings = current.get(
            "report_email_settings"
        )

        changes = {}

        # 현재 동의 상태인 경우에만
        # 새로운 철회 기록을 추가한다.
        if status["accepted"]:

            records.append({
                "version": CURRENT_VERSION,
                "accepted": False,
                "accepted_at": None,
                "withdrawn_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            })

            changes["consent_records"] = records

        # 동의 철회 이후 자동 이메일 발송 중단
        if settings is not None:

            changes[
                "report_email_settings"
            ] = None

        # 이미 미동의 및 이메일 미설정 상태
        if not changes:
            return status

        # 동의 철회와 이메일 설정 정리를
        # 동일한 조건부 업데이트로 처리
        expected = {
            "consent_records": current.get(
                "consent_records"
            ),
            "report_email_settings": current.get(
                "report_email_settings"
            ),
            "auth_version": current.get(
                "auth_version"
            ),
        }

        updated = store.update_guardian_if(
            guardian_id,
            expected=expected,
            changes=changes,
        )

        if updated:

            return get_status({
                **current,
                **changes,
            })

    return None



def get_consent_history(
    guardian: dict,
    limit: int = 50,
) -> dict:
    """최근 동의 및 철회 이력을 반환한다."""

    records = guardian.get(
        "consent_records"
    ) or []

    items = []

    for record in list(reversed(records))[:limit]:

        accepted = record.get(
            "accepted",
            True,
        ) is True

        items.append({
            "version": record["version"],
            "accepted": accepted,
            "accepted_at": (
                record.get("accepted_at")
                if accepted
                else None
            ),
            "withdrawn_at": (
                record.get("withdrawn_at")
                if not accepted
                else None
            ),
        })

    return {
        "total": len(records),
        "items": items,
    }
