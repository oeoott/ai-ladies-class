
"""보호자 학습 리포트 이메일 생성 및 발송 관리."""

import time
from datetime import date

from ..store import Store
from . import email
from .report_narrative import render_narrative
from .report_trends import build_trends


SEND_INTERVAL_SECONDS = 60


class ReportEmailCooldown(Exception):
    """이메일 반복 발송 제한."""

    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__("Report email cooldown")


class ReportEmailConflict(Exception):
    """동시 발송 요청 또는 보호자 정보 변경."""


def _now() -> int:
    return int(time.time())


# ---------- 발송 제한 ----------

def reserve_send(
    store: Store,
    guardian: dict,
) -> None:
    """조건부 DB 업데이트를 통해 중복 발송 요청을 제한한다."""

    now = _now()

    last_requested = guardian.get(
        "report_email_requested_at"
    )

    if last_requested is not None:

        elapsed = now - last_requested

        if elapsed < SEND_INTERVAL_SECONDS:
            raise ReportEmailCooldown(
                SEND_INTERVAL_SECONDS - elapsed
            )

    # 보호자 인증 및 동의 상태가 변경되지 않았는지 확인
    expected = {
        "auth_version": guardian.get("auth_version"),
        "email": guardian["email"],
        "email_verified_at": guardian.get(
            "email_verified_at"
        ),
        "consent_records": guardian.get(
            "consent_records"
        ),
        "report_email_requested_at": last_requested,
    }

    changes = {
        "report_email_requested_at": now,
    }

    updated = store.update_guardian_if(
        guardian["id"],
        expected,
        changes,
    )

    if not updated:
        raise ReportEmailConflict()


# ---------- 이메일 본문 생성 ----------

def build_email(
    store: Store,
    child_id: str,
    start: date,
    end: date,
) -> tuple[str, str]:
    """학습 리포트 이메일 제목 및 본문을 생성한다."""

    trends = build_trends(
        store=store,
        child_id=child_id,
        start=start,
        end=end,
        unit="week",
    )

    narrative_text = render_narrative(
        trends.narrative
    )

    subject = (
        f"[마음숲] 학습 리포트 "
        f"({start.isoformat()} ~ {end.isoformat()})"
    )

    body = (
        "안녕하세요, 마음숲입니다.\n\n"

        "요청하신 학습 리포트를 보내드려요.\n\n"

        f"학습 기간: {start.isoformat()} "
        f"~ {end.isoformat()}\n\n"

        f"{narrative_text}\n\n"

        "마음숲과 함께해 주셔서 감사합니다."
    )

    return subject, body


# ---------- 이메일 발송 ----------

def send_report(
    store: Store,
    guardian: dict,
    child_id: str,
    start: date,
    end: date,
) -> None:
    """인증된 보호자 가입 이메일로 리포트를 발송한다."""

    subject, body = build_email(
        store=store,
        child_id=child_id,
        start=start,
        end=end,
    )

    email.send_email(
        recipient=guardian["email"],
        subject=subject,
        body=body,
    )
