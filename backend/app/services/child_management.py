
"""아동 프로필 및 관련 학습 기록 삭제."""

from ..store import Store
from .child_lifecycle import mark_child_deleting

class ChildDeleteConflict(Exception):
    """보호자 설정 변경으로 삭제를 완료하지 못한 경우."""


def _clear_report_email_data(
    store: Store,
    guardian: dict,
    child_ids: set[str],
) -> None:
    """삭제 대상 아동의 리포트 이메일 관련 정보를 정리한다."""

    guardian_id = guardian["id"]

    fields = (
        "report_email_settings",
        "report_email_history",
        "report_email_auto_claims",
        "media_consent_records",
    )

    # 다른 요청에서 보호자 설정을 변경할 수 있으므로
    # 최신 문서를 읽고 조건부 업데이트한다.
    for _ in range(3):

        current = store.get_guardian(
            guardian_id
        )

        if current is None:
            raise ChildDeleteConflict()

        if current.get(
            "auth_version", 0
        ) != guardian.get("auth_version", 0):

            raise ChildDeleteConflict()

        settings = current.get(
            "report_email_settings"
        )

        history = current.get(
            "report_email_history"
        ) or []

        auto_claims = current.get(
            "report_email_auto_claims"
        ) or {}

        changes = {}

        # ---------- 이메일 자동 발송 설정 ----------

        if (
            settings
            and settings.get("child_id") in child_ids
        ):
            changes["report_email_settings"] = None

        # ---------- 이메일 발송 이력 ----------

        remaining_history = [
            item
            for item in history
            if item.get("child_id") not in child_ids
        ]

        if remaining_history != history:

            changes[
                "report_email_history"
            ] = remaining_history

        # ---------- 자동 발송 중복 방지 기록 ----------

        remaining_claims = {
            key: value
            for key, value in auto_claims.items()
            if not any(
                key.startswith(f"{child_id}:")
                for child_id in child_ids
            )
        }

        if remaining_claims != auto_claims:

            changes[
                "report_email_auto_claims"
            ] = remaining_claims

        
        # ---------- 카메라·마이크 개별 동의 기록 ----------

        media_records = current.get(
            "media_consent_records"
        ) or []

        remaining_media_records = [
            record
            for record in media_records
            if record.get("child_id") not in child_ids
        ]

        if remaining_media_records != media_records:

            changes["media_consent_records"] = (
                remaining_media_records
            )


        if not changes:
            return

        expected = {
            field: current.get(field)
            for field in fields
        }

        expected["auth_version"] = current.get(
            "auth_version"
        )

        updated = store.update_guardian_if(
            guardian_id,
            expected=expected,
            changes=changes,
        )

        if updated:
            return

    raise ChildDeleteConflict()


def delete_child_profile(
    store: Store,
    guardian: dict,
    child_id: str,
) -> dict:
    """아동 프로필과 해당 아동에 연결된 기록을 삭제한다."""

    guardian_id = guardian["id"]

    # 실제 보호자 소유의 프로필인지 재확인한다.
    child = store.get_child(
        guardian_id,
        child_id,
    )

    if child is None:
        raise ChildDeleteConflict()

    mark_child_deleting(
        store,
        guardian["id"],
        child_id,
    )

    deleted = {
        "children": 0,
        "walks": 0,
        "attempts": 0,
        "conversations": 0,
        "stickers": 0,
        "device_links": 0,
    }

    def add_counts(counts: dict) -> None:

        for name, count in counts.items():

            if name in deleted:
                deleted[name] += count

    # ---------- 연결된 기기 조회 ----------

    claims = store.list_device_claims(
        child_id
    )

    device_ids = {
        claim["id"]
        for claim in claims
        if (
            claim.get("guardian_id") == guardian_id
            and claim.get("child_id") == child_id
        )
    }

    # ---------- 1. 리포트 이메일 관련 정보 정리 ----------

    _clear_report_email_data(
        store,
        guardian,
        {child_id} | device_ids,
    )

    # ---------- 2. 아동 학습 기록 삭제 ----------

    add_counts(
        store.delete_child_records(
            child_id
        )
    )

    # ---------- 3. 연결된 기기의 잔여 기록 삭제 ----------

    for device_id in sorted(device_ids):

        add_counts(
            store.delete_child_records(
                device_id
            )
        )

        store.delete_device_claim(
            device_id
        )

        deleted["device_links"] += 1

    # ---------- 4. 아동 프로필 삭제 ----------

    # 프로필은 모든 관련 기록의 삭제가 완료된 후
    # 마지막에 제거한다.
    store.delete_child(
        guardian_id,
        child_id,
    )

    deleted["children"] = 1

    return deleted
