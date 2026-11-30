
"""보호자 학습 리포트 이메일 발송 API."""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)

from ..deps import check_child, require_guardian
from ..schemas import ReportEmailIn, ReportEmailOut
from ..services import (
    consent,
    email,
    email_verification,
    report_email,
)
from ..store import Store, get_store


router = APIRouter(
    prefix="/children/{child_id}",
    tags=["레벨 테스트·리포트"],
)

MAX_DAYS = 366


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

    # 1. 아동 소유권 검증
    check_child(
        child_id,
        guardian,
        store,
    )

    # 2. 이메일 인증 검증
    if not email_verification.is_verified(guardian):
        raise HTTPException(
            status_code=403,
            detail="이메일 인증을 먼저 완료해 주세요.",
        )

    # 3. 보호자 개인정보 동의 검증
    if not consent.get_status(guardian)["accepted"]:
        raise HTTPException(
            status_code=403,
            detail="개인정보 수집 및 이용 동의가 필요해요.",
        )

    # 4. 조회 기간 검증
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

    # 5. 이메일 발송 서비스 활성화 확인
    if not email.enabled():
        raise HTTPException(
            status_code=503,
            detail="지금은 리포트 이메일을 보낼 수 없어요.",
        )

    # 6. 발송 요청 제한 및 동시 요청 방지
    try:
        report_email.reserve_send(
            store,
            guardian,
        )

    except report_email.ReportEmailCooldown as error:
        raise HTTPException(
            status_code=429,
            detail="잠시 후 이메일을 다시 요청해 주세요.",
            headers={
                "Retry-After": str(error.retry_after),
            },
        ) from None

    except report_email.ReportEmailConflict:
        raise HTTPException(
            status_code=409,
            detail="보호자 정보 또는 발송 요청 상태가 변경되었어요. 다시 요청해 주세요.",
        ) from None

    # 7. 학습 리포트 이메일 발송
    try:
        report_email.send_report(
            store=store,
            guardian=guardian,
            child_id=child_id,
            start=start,
            end=end,
        )

    except (
        email.EmailUnavailable,
        email.EmailDeliveryError,
    ):
        raise HTTPException(
            status_code=503,
            detail="리포트 이메일을 보내지 못했어요. 잠시 후 다시 시도해 주세요.",
        ) from None

    # 8. SMTP 발송 성공 응답
    return ReportEmailOut(
        from_day=start,
        to_day=end,
        message="가입하신 이메일로 학습 리포트를 발송했어요.",
    )
