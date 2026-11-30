
"""보호자 정기 학습 리포트 수신 설정 관리."""

from ..schemas import (
    ReportEmailSettingsIn,
    ReportEmailSettingsOut,
)
from ..store import Store, now_iso


class ReportEmailSettingsConflict(Exception):
    """보호자 설정 변경 중 충돌이 발생한 경우."""


def get_settings(
    guardian: dict,
    child_id: str,
) -> ReportEmailSettingsOut:
    """보호자의 정기 이메일 수신 설정을 반환한다."""

    saved = guardian.get(
        "report_email_settings"
    ) or {}

    # 아직 설정하지 않았거나 다른 아동의 설정인 경우
    if saved.get("child_id") != child_id:
        return ReportEmailSettingsOut(
            child_id=child_id,
        )

    return ReportEmailSettingsOut(
        child_id=child_id,
        enabled=saved.get("enabled", False),
        frequency=saved.get("frequency", "weekly"),
        updated_at=saved.get("updated_at"),
    )


def update_settings(
    store: Store,
    guardian: dict,
    child_id: str,
    body: ReportEmailSettingsIn,
) -> ReportEmailSettingsOut:
    """조건부 DB 업데이트로 수신 설정을 저장한다."""

    previous = guardian.get(
        "report_email_settings"
    )

    settings = {
        "child_id": child_id,
        "enabled": body.enabled,
        "frequency": body.frequency,
        "updated_at": now_iso(),
    }

    expected = {
        "auth_version": guardian.get("auth_version"),
        "email": guardian["email"],
        "email_verified_at": guardian.get(
            "email_verified_at"
        ),
        "consent_records": guardian.get(
            "consent_records"
        ),
        "report_email_settings": previous,
    }

    changes = {
        "report_email_settings": settings,
    }

    updated = store.update_guardian_if(
        guardian["id"],
        expected,
        changes,
    )

    if not updated:
        raise ReportEmailSettingsConflict()

    return ReportEmailSettingsOut(
        **settings
    )
