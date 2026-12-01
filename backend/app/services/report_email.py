
"""보호자 학습 리포트 이메일 생성 및 발송 이력 관리."""

import logging
import time

from datetime import date
from typing import Literal
from uuid import uuid4

from ..schemas import ReportEmailHistoryItem
from ..store import Store

from . import email
from .report_delivery_guard import require_delivery_access
from .report_narrative import render_narrative
from .report_trends import build_trends


logger = logging.getLogger(__name__)

SEND_INTERVAL_SECONDS = 60

MAX_HISTORY_ITEMS = 50

MAX_UPDATE_RETRIES = 3

PENDING_GRACE_SECONDS = 15 * 60


# ---------- 이메일 발송 예외 ----------

class ReportEmailCooldown(Exception):
    """이메일 반복 발송 제한."""

    def __init__(self, retry_after: int):

        self.retry_after = retry_after

        super().__init__("Report email cooldown")


class ReportEmailConflict(Exception):
    """동시 발송 요청 또는 보호자 정보 변경."""


class ReportEmailAlreadyClaimed(ReportEmailConflict):
    """이미 자동 발송이 예약된 기간."""


class ReportEmailInFlight(ReportEmailConflict):
    """진행 중이거나 결과가 확인되지 않은 이메일 발송."""

# ---------- 자동 발송 중복 확인 ----------

def auto_claimed(
    guardian: dict,
    child_id: str,
    frequency: str,
    end: date,
) -> bool:
    """동일하거나 더 이전 기간이 이미 예약되었는지 확인한다."""

    claims = guardian.get(
        "report_email_auto_claims"
    ) or {}

    key = f"{child_id}:{frequency}"

    last_period = claims.get(key)

    return (
        last_period is not None
        and last_period >= end.isoformat()
    )


def _now() -> int:

    return int(time.time())


# ---------- 발송 예약 및 초기 이력 ----------

def reserve_send(
    store: Store,
    guardian: dict,
    child_id: str,
    start: date,
    end: date,
    source: Literal["manual", "automatic"] = "manual",
    frequency: Literal["weekly", "monthly"] | None = None,
) -> str:
    """발송 제한, 발송 이력 및 자동 발송 기간을 함께 예약한다."""

    now = _now()

    auto_expected = {}
    auto_changes = {}

    # ---------- 자동 발송 기간 중복 방지 ----------

    if source == "automatic":

        settings = guardian.get(
            "report_email_settings"
        ) or {}

        if (
            frequency not in ("weekly", "monthly")
            or settings.get("enabled") is not True
            or settings.get("child_id") != child_id
            or settings.get("frequency") != frequency
        ):

            raise ReportEmailConflict()

        if auto_satisfied(
            guardian,
            child_id,
            frequency,
            start,
            end,
        ):

            raise ReportEmailAlreadyClaimed()

        previous_claims = guardian.get(
            "report_email_auto_claims"
        )

        claims = dict(
            previous_claims or {}
        )

        key = f"{child_id}:{frequency}"

        claims[key] = end.isoformat()

        auto_expected = {
            "report_email_settings": settings,
            "report_email_auto_claims": previous_claims,
        }

        auto_changes = {
            "report_email_auto_claims": claims,
        }

    # ---------- 공통 발송 제한 ----------

    last_requested = guardian.get(
        "report_email_requested_at"
    )

    if last_requested is not None:

        elapsed = now - last_requested

        if elapsed < SEND_INTERVAL_SECONDS:

            raise ReportEmailCooldown(
                SEND_INTERVAL_SECONDS - elapsed
            )


    # ---------- 진행 중인 발송 충돌 방지 ----------

    if has_unresolved_send(
        guardian,
        child_id,
        start,
        end,
        now=now,
    ):

        raise ReportEmailInFlight()

    # ---------- pending 발송 이력 ----------

    previous_history = guardian.get(
        "report_email_history"
    )

    history = list(
        previous_history or []
    )

    request_id = uuid4().hex

    record = ReportEmailHistoryItem(
        id=request_id,
        child_id=child_id,
        source=source,
        from_day=start,
        to_day=end,
        requested_at=now,
        status="pending",
    ).model_dump(mode="json")

    history.insert(0, record)

    history = history[:MAX_HISTORY_ITEMS]

    # ---------- 조건부 DB 업데이트 ----------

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
        "report_email_history": previous_history,
        **auto_expected,
    }

    changes = {
        "report_email_requested_at": now,
        "report_email_history": history,
        **auto_changes,
    }

    updated = store.update_guardian_if(
        guardian["id"],
        expected,
        changes,
    )

    if not updated:

        raise ReportEmailConflict()

    return request_id


def auto_satisfied(
    guardian: dict,
    child_id: str,
    frequency: str,
    start: date,
    end: date,
) -> bool:
    """동일 기간의 자동 발송을 생략할 수 있는지 확인한다."""

    if auto_claimed(
        guardian,
        child_id,
        frequency,
        end,
    ):
        return True

    history = guardian.get(
        "report_email_history"
    ) or []

    return any(
        item.get("child_id") == child_id
        and item.get("status") == "sent"
        and item.get("from_day") == start.isoformat()
        and item.get("to_day") == end.isoformat()
        for item in history
    )


def has_unresolved_send(
    guardian: dict,
    child_id: str,
    start: date,
    end: date,
    now: int | None = None,
) -> bool:
    """진행 중이거나 결과가 확인되지 않은 발송을 확인한다."""

    if now is None:
        now = _now()

    history = guardian.get(
        "report_email_history"
    ) or []

    for item in history:

        if item.get("status") != "pending":
            continue

        same_period = (
            item.get("child_id") == child_id
            and item.get("from_day") == start.isoformat()
            and item.get("to_day") == end.isoformat()
        )

        # 동일 기간은 실제 발송 성공 여부를
        # 확인하기 전까지 재발송하지 않는다.
        if same_period:
            return True

        requested_at = item.get(
            "requested_at",
            now,
        )

        # 다른 기간이라도 기존 발송이 진행 중일 수 있으면
        # 추가 발송을 제한한다.
        if now - requested_at < PENDING_GRACE_SECONDS:
            return True

    return False


# ---------- 발송 결과 저장 ----------

def finish_send(
    store: Store,
    guardian_id: str,
    request_id: str,
    status: Literal["sent", "failed"],
) -> bool:
    """pending 상태의 이메일 발송 이력을 갱신한다."""

    for _ in range(MAX_UPDATE_RETRIES):

        guardian = store.get_guardian(
            guardian_id
        )

        if guardian is None:
            return False

        previous_history = guardian.get(
            "report_email_history"
        )

        history = [
            dict(item)
            for item in previous_history or []
        ]

        target = next(
            (
                item
                for item in history
                if item["id"] == request_id
            ),
            None,
        )

        if target is None:
            return False

        # 이미 완료된 발송 상태는 덮어쓰지 않는다.
        if target["status"] != "pending":

            return target["status"] == status

        target["status"] = status

        target["finished_at"] = _now()

        updated = store.update_guardian_if(
            guardian_id,
            {
                "report_email_history": previous_history,
            },
            {
                "report_email_history": history,
            },
        )

        if updated:
            return True

    return False


def record_result(
    store: Store,
    guardian_id: str,
    request_id: str,
    status: Literal["sent", "failed"],
) -> None:
    """발송 결과를 저장한다.

    SMTP 발송이 성공한 이후 이력 저장에 실패했다고
    이메일 자체가 실패했다고 응답하지 않는다.
    """

    try:

        updated = finish_send(
            store,
            guardian_id,
            request_id,
            status,
        )

        if not updated:

            logger.warning(
                "Report email history update incomplete"
            )

    except Exception:

        # 로그에 이메일 주소와 학습 내용을 남기지 않는다.
        logger.error(
            "Report email history update failed"
        )


# ---------- 발송 이력 조회 ----------

def get_history(
    guardian: dict,
    child_id: str,
    limit: int = MAX_HISTORY_ITEMS,
) -> list[ReportEmailHistoryItem]:
    """해당 아동의 최근 발송 이력을 반환한다."""

    history = guardian.get(
        "report_email_history"
    ) or []

    rows = [
        item
        for item in history
        if item.get("child_id") == child_id
    ]

    return [
        ReportEmailHistoryItem.model_validate(item)
        for item in rows[:limit]
    ]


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

    # 기존 학습 리포트 제목 및 본문 생성
    subject, body = build_email(
        store=store,
        child_id=child_id,
        start=start,
        end=end,
    )

    # Phase 10-C-1:
    # 리포트 생성 이후 실제 SMTP 발송 직전
    # 최신 보호자 및 아동 접근 권한을 재검증한다.
    #
    # - 보호자 계정 존재 여부
    # - 인증 버전 변경 여부
    # - 이메일 변경 및 인증 상태
    # - 개인정보 동의 및 철회 여부
    # - 아동 소유권 및 존재 여부
    # - 아동 삭제 진행 여부

    current_guardian = require_delivery_access(
        store,
        guardian,
        child_id,
    )

    # 모든 권한 검사를 통과한 경우에만 발송한다.
    # 최신 검증을 통과한 보호자의 이메일을 사용한다.
    email.send_email(
        recipient=current_guardian["email"],
        subject=subject,
        body=body,
    )
