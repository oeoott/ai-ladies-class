
"""보호자 학습 리포트 이메일 발송 및 설정 API."""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from ..deps import check_child, require_guardian

from ..schemas import (
    ReportEmailIn,
    ReportEmailOut,
    ReportEmailSettingsIn,
    ReportEmailSettingsOut,
    ReportEmailHistoryOut,
)

from ..services import (
    consent,
    email,
    email_verification,
    report_email,
    report_email_preferences,
)

from ..services.report_delivery_guard import (
    require_delivery_access,
)

from ..store import Store, get_store


router = APIRouter(
    prefix="/children/{child_id}",
    tags=["레벨 테스트·리포트"],
)

MAX_DAYS = 366


# ---------- 공통 보안 검증 ----------

def _check_email_permission(
    guardian: dict,
) -> None:

    if not email_verification.is_verified(guardian):

        raise HTTPException(
            status_code=403,
            detail="이메일 인증을 먼저 완료해 주세요.",
        )

    if not consent.get_status(guardian)["accepted"]:

        raise HTTPException(
            status_code=403,
            detail="개인정보 수집 및 이용 동의가 필요해요.",
        )


def _check_profile(
    store: Store,
    guardian: dict,
    child_id: str,
) -> None:
    """정기 이메일은 실제 보호자 프로필에만 설정한다."""

    if store.get_child(
        guardian["id"],
        child_id,
    ) is None:

        raise HTTPException(
            status_code=403,
            detail="이 보호자의 아이 기록이 아니에요.",
        )


# ---------- 수신 설정 조회 ----------

@router.get(
    "/report/email/settings",
    response_model=ReportEmailSettingsOut,
)
def get_report_email_settings(
    child_id: str,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):

    _check_profile(
        store,
        guardian,
        child_id,
    )

    return report_email_preferences.get_settings(
        guardian,
        child_id,
    )


# ---------- 수신 설정 변경 ----------

@router.put(
    "/report/email/settings",
    response_model=ReportEmailSettingsOut,
)
def update_report_email_settings(
    child_id: str,
    body: ReportEmailSettingsIn,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):

    _check_profile(
        store,
        guardian,
        child_id,
    )

    # 활성화할 때만 이메일 인증 및 동의를 요구한다.
    # 수신 중단 요청에는 추가 조건을 부과하지 않는다.
    if body.enabled:

        _check_email_permission(
            guardian
        )

        # 삭제 진행 중인 아동의 정기 이메일 활성화 방지
        check_child(
            child_id,
            guardian,
            store,
        )

    try:

        return report_email_preferences.update_settings(
            store=store,
            guardian=guardian,
            child_id=child_id,
            body=body,
        )

    except report_email_preferences.ReportEmailSettingsConflict:

        raise HTTPException(
            status_code=409,
            detail="수신 설정이 변경되었어요. 다시 요청해 주세요.",
        ) from None


# ---------- 발송 이력 조회 ----------

@router.get(
    "/report/email/history",
    response_model=ReportEmailHistoryOut,
)
def get_report_email_history(
    child_id: str,
    limit: int = Query(
        50,
        ge=1,
        le=50,
    ),
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):

    check_child(
        child_id,
        guardian,
        store,
    )

    return ReportEmailHistoryOut(
        child_id=child_id,
        items=report_email.get_history(
            guardian,
            child_id,
            limit,
        ),
    )


# ---------- 수동 이메일 발송 ----------

@router.post(
    "/report/email",
    response_model=ReportEmailOut,
)
def send_learning_report(
    child_id: str,
    body: ReportEmailIn,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """보호자가 요청한 학습 리포트를 가입 이메일로 발송한다."""

    # 아동 소유권 및 삭제 상태 확인
    check_child(
        child_id,
        guardian,
        store,
    )

    # 이메일 인증 및 개인정보 동의 확인
    _check_email_permission(
        guardian
    )

    # 조회 기간 확인
    start = body.from_day
    end = body.to_day

    period_days = (end - start).days + 1

    if (
        start > end
        or period_days > MAX_DAYS
        or start.toordinal() <= period_days
    ):

        raise HTTPException(
            status_code=422,
            detail="리포트 조회 기간을 확인해 주세요.",
        )

    # SMTP 서비스 확인
    if not email.enabled():

        raise HTTPException(
            status_code=503,
            detail="지금은 리포트 이메일을 보낼 수 없어요.",
        )

    # Phase 10-C-1:
    # 발송 예약 전 최신 보호자 및 아동 권한 확인
    require_delivery_access(
        store,
        guardian,
        child_id,
    )

    # 발송 제한 및 pending 이력 저장
    try:

        request_id = report_email.reserve_send(
            store=store,
            guardian=guardian,
            child_id=child_id,
            start=start,
            end=end,
            source="manual",
        )

    except report_email.ReportEmailCooldown as error:

        raise HTTPException(
            status_code=429,
            detail="잠시 후 이메일을 다시 요청해 주세요.",
            headers={
                "Retry-After": str(error.retry_after),
            },
        ) from None

    
    except report_email.ReportEmailInFlight:

        raise HTTPException(
            status_code=409,
            detail={
                "code": "REPORT_EMAIL_IN_FLIGHT",
                "message": (
                    "이전 리포트 이메일의 발송 결과가 "
                    "아직 확인되지 않았어요. "
                    "발송 이력을 확인해 주세요."
                ),
            },
        ) from None


    except report_email.ReportEmailConflict:

        raise HTTPException(
            status_code=409,
            detail=(
                "보호자 정보 또는 발송 요청 상태가 "
                "변경되었어요. 다시 요청해 주세요."
            ),
        ) from None

    # 이메일 발송
    try:

        # Phase 10-C-1:
        # 발송 예약 이후 최신 권한 재검증
        require_delivery_access(
            store,
            guardian,
            child_id,
        )

        # 최초 보호자 정보를 유지하여
        # 발송 준비 중 발생한 권한 변경을 감지한다.
        report_email.send_report(
            store=store,
            guardian=guardian,
            child_id=child_id,
            start=start,
            end=end,
        )

    except HTTPException:

        # 개인정보 철회, 인증 버전 변경,
        # 아동 삭제 등의 권한 검사 실패 처리
        report_email.record_result(
            store,
            guardian["id"],
            request_id,
            "failed",
        )

        raise

    except (
        email.EmailUnavailable,
        email.EmailDeliveryError,
    ):

        report_email.record_result(
            store,
            guardian["id"],
            request_id,
            "failed",
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "리포트 이메일을 보내지 못했어요. "
                "잠시 후 다시 시도해 주세요."
            ),
        ) from None

    except Exception:

        report_email.record_result(
            store,
            guardian["id"],
            request_id,
            "failed",
        )

        raise

    # SMTP 접수 성공 이력 저장
    report_email.record_result(
        store,
        guardian["id"],
        request_id,
        "sent",
    )

    return ReportEmailOut(
        from_day=start,
        to_day=end,
        message="가입하신 이메일로 학습 리포트를 발송했어요.",
    )
