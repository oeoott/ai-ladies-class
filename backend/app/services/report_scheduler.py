
"""정기 학습 리포트의 발송 대상 및 기간 관리."""

import logging

from datetime import date, datetime, timedelta
from typing import Literal

from ..deps import KST
from ..store import Store
from . import consent, email, email_verification, report_email


logger = logging.getLogger(__name__)

SEND_HOUR_KST = 9


# ---------- 정기 발송 기간 계산 ----------

def due_period(
    now: datetime,
    frequency: Literal["weekly", "monthly"],
) -> tuple[date, date] | None:
    """한국 시간 기준으로 오늘 발송해야 할 기간을 계산한다."""

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Timezone-aware datetime is required")

    local = now.astimezone(KST)

    if local.hour < SEND_HOUR_KST:
        return None

    today = local.date()

    if frequency == "weekly":

        # 월요일에만 지난 한 주 리포트 발송
        if today.weekday() != 0:
            return None

        return (
            today - timedelta(days=7),
            today - timedelta(days=1),
        )

    if frequency == "monthly":

        # 매월 1일에만 지난달 리포트 발송
        if today.day != 1:
            return None

        last_day = today - timedelta(days=1)

        first_day = last_day.replace(day=1)

        return first_day, last_day

    raise ValueError("Unsupported report frequency")


# ---------- 보호자 및 아동 권한 검증 ----------

def _eligible(
    store: Store,
    guardian: dict | None,
    child_id: str,
    frequency: str,
) -> bool:
    """실제 자동 발송 권한을 검증한다."""

    if guardian is None:
        return False

    if not email_verification.is_verified(guardian):
        return False

    if not consent.get_status(guardian)["accepted"]:
        return False

    settings = guardian.get(
        "report_email_settings"
    ) or {}

    if (
        settings.get("enabled") is not True
        or settings.get("child_id") != child_id
        or settings.get("frequency") != frequency
    ):
        return False

    return (
        store.get_child(
            guardian["id"],
            child_id,
        )
        is not None
    )


# ---------- 최종 발송 상태 기록 ----------

def _finish(
    store: Store,
    guardian_id: str,
    request_id: str,
    status: Literal["sent", "failed"],
) -> str:

    try:
        updated = report_email.finish_send(
            store,
            guardian_id,
            request_id,
            status,
        )

        if updated:
            return status

    except Exception:
        pass

    # 개인정보 및 이메일 본문은 로그에 기록하지 않는다.
    logger.warning(
        "Scheduled report history update incomplete"
    )

    return "pending"


# ---------- 개별 보호자 발송 ----------

def _send_one(
    store: Store,
    guardian_id: str,
    now: datetime,
    dry_run: bool,
) -> str:

    guardian = store.get_guardian(
        guardian_id
    )

    if guardian is None:
        return "skipped"

    settings = guardian.get(
        "report_email_settings"
    ) or {}

    child_id = settings.get("child_id")

    frequency = settings.get("frequency")

    if (
        not child_id
        or frequency not in ("weekly", "monthly")
    ):
        return "skipped"

    if not _eligible(
        store,
        guardian,
        child_id,
        frequency,
    ):
        return "skipped"

    period = due_period(
        now,
        frequency,
    )

    if period is None:
        return "skipped"

    start, end = period

    if report_email.auto_claimed(
        guardian,
        child_id,
        frequency,
        end,
    ):
        return "skipped"

    # dry-run에서는 DB를 수정하거나 SMTP를 호출하지 않는다.
    if dry_run:
        return "would_send"

    # 발송 예약 및 기간 중복 방지
    try:
        request_id = report_email.reserve_send(
            store=store,
            guardian=guardian,
            child_id=child_id,
            start=start,
            end=end,
            source="automatic",
            frequency=frequency,
        )

    except (
        report_email.ReportEmailCooldown,
        report_email.ReportEmailConflict,
    ):
        return "skipped"

    try:
        # 기존 학습 리포트 본문 생성 서비스 재사용
        subject, body = report_email.build_email(
            store,
            child_id,
            start,
            end,
        )

        # 실제 이메일 발송 직전 최신 보호자 상태 재확인
        latest = store.get_guardian(
            guardian_id
        )

        if (
            not _eligible(
                store,
                latest,
                child_id,
                frequency,
            )
            or latest["email"] != guardian["email"]
            or latest.get("auth_version")
            != guardian.get("auth_version")
            or latest.get("report_email_settings")
            != settings
        ):
            return _finish(
                store,
                guardian_id,
                request_id,
                "failed",
            )

        # 기존 SMTP 서비스 재사용
        email.send_email(
            recipient=latest["email"],
            subject=subject,
            body=body,
        )

    except Exception:
        logger.warning(
            "Scheduled report delivery failed"
        )

        return _finish(
            store,
            guardian_id,
            request_id,
            "failed",
        )

    return _finish(
        store,
        guardian_id,
        request_id,
        "sent",
    )


# ---------- 전체 정기 발송 작업 ----------

def run_due(
    store: Store,
    now: datetime | None = None,
    *,
    dry_run: bool = True,
) -> dict[str, int]:
    """정기 발송 대상자를 조회하고 필요한 리포트를 발송한다."""

    now = now or datetime.now(KST)

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Timezone-aware datetime is required")

    if not dry_run and not email.enabled():
        raise RuntimeError(
            "SMTP is not configured"
        )

    stats = {
        "sent": 0,
        "failed": 0,
        "skipped": 0,
        "pending": 0,
        "would_send": 0,
    }

    guardian_ids = store.list_report_subscriber_ids()

    for guardian_id in guardian_ids:

        try:
            result = _send_one(
                store,
                guardian_id,
                now,
                dry_run,
            )

            stats[result] += 1

        except Exception:
            # 한 보호자의 처리 오류가 다른 보호자의
            # 발송 작업을 중단시키지 않도록 한다.
            logger.error(
                "Scheduled report processing failed"
            )

            stats["failed"] += 1

    return stats
