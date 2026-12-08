
"""보호자 가입·로그인·이메일 인증·탈퇴 (백엔드 1)."""

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
)

from .. import config
from ..deps import require_guardian

from ..schemas import (
    AuthOut,
    Credentials,
    DeleteAccountIn,
    DeleteAccountOut,
    EmailVerificationIn,
    EmailVerificationOut,
    ForgotPasswordIn,
    GuardianConsentHistoryOut,
    GuardianConsentIn,
    GuardianConsentOut,
    GuardianConsentWithdrawIn,
    GuardianOut,
    PasswordResetOut,
    ResetPasswordIn,
    SignupPendingOut,
)

from ..services import (
    account,
    auth,
    consent,
    email,
    email_verification,
    password_reset,
)

from ..services.rate_limit import PasswordAttemptLimiter
from ..services.shared_rate_limit import verify_password_attempt

from ..store import Store, get_store, normalize_email


router = APIRouter(
    prefix="/auth",
    tags=["보호자 계정"],
)

me_router = APIRouter(tags=["보호자 계정"])

limiter = PasswordAttemptLimiter()


# ---------- 공통 인증 기능 ----------

def _ready() -> None:
    """보호자 로그인 기능 사용 가능 여부."""

    if not auth.enabled():
        raise HTTPException(
            503,
            "지금은 보호자 로그인을 쓸 수 없어요.",
        )


def _verification_required() -> bool:

    return config.settings.email_verification_required


def _verification_ready(
    *,
    require_mail: bool = False,
) -> None:
    """이메일 인증 기능의 활성화 상태 검사."""

    _ready()

    if not _verification_required():
        raise HTTPException(
            503,
            "이메일 인증 기능이 활성화되지 않았어요.",
        )

    if require_mail and not email.enabled():
        raise HTTPException(
            503,
            "지금은 인증 이메일을 보낼 수 없어요.",
        )


def _guardian_out(guardian: dict) -> GuardianOut:
    """외부에 공개할 보호자 정보."""

    return GuardianOut(
        id=guardian["id"],
        email=guardian["email"],
        email_verified=(
            email_verification.is_verified(guardian)
            if _verification_required()
            else None
        ),
    )


def _out(guardian: dict) -> AuthOut:
    """인증 버전이 포함된 JWT 및 보호자 정보 반환."""

    return AuthOut(
        token=auth.make_token(
            guardian["id"],
            guardian.get("auth_version", 0),
        ),
        guardian=_guardian_out(guardian),
    )


def _check_credentials(
    body: Credentials,
    store: Store,
) -> dict:
    """로그인 시도 제한을 적용하여 보호자 비밀번호를 검사한다."""

    normalized = normalize_email(body.email)

    guardian = store.get_guardian_by_email(
        normalized
    )

    password_hash = (
        guardian["password_hash"]
        if guardian
        else auth.DUMMY_HASH
    )

    # Phase 10-A-3:
    # 공유 저장소 기반 인증 시도 제한 적용
    ok = verify_password_attempt(
        store,
        limiter,
        f"login:{normalized}",
        lambda: (
            auth.verify_password(
                body.password,
                password_hash,
            )
            and guardian is not None
        ),
    )

    if not ok:
        raise HTTPException(
            401,
            "이메일과 비밀번호를 확인해 주세요.",
        )

    return guardian


def _send_verification(
    store: Store,
    guardian: dict,
) -> None:
    """인증 토큰 생성 및 이메일 발송."""

    token = email_verification.issue_token(
        store,
        guardian["id"],
    )

    if token is None:
        raise HTTPException(
            429,
            "잠시 후 인증 이메일을 다시 요청해 주세요.",
            headers={"Retry-After": "60"},
        )

    try:

        email.send_email(
            recipient=guardian["email"],
            subject="[마음숲] 보호자 이메일 인증",
            body=(
                "안녕하세요, 마음숲입니다.\n\n"
                "보호자 계정의 이메일 인증을 완료해 주세요.\n\n"
                f"인증 코드: {token}\n\n"
                "인증 코드는 15분 동안 유효합니다.\n"
                "직접 가입을 요청하지 않았다면 "
                "이 이메일을 무시해 주세요."
            ),
        )

    except (
        email.EmailUnavailable,
        email.EmailDeliveryError,
    ):

        raise HTTPException(
            503,
            "인증 이메일을 보내지 못했어요. "
            "잠시 후 인증 이메일 재발송을 요청해 주세요.",
        ) from None


def _code_error(active: bool, kind: str) -> HTTPException:
    """틀린 코드와, 다시 받아야 하는 코드(만료·시도 5회 초과·사용됨)를 나눠 알려 준다."""

    if active:
        return HTTPException(
            400,
            {"code": "INVALID_CODE", "message": f"{kind} 코드가 맞지 않아요."},
        )

    return HTTPException(
        400,
        {"code": "CODE_EXPIRED", "message": "코드를 다시 받아 주세요."},
    )


# ---------- 회원가입 ----------

@router.post(
    "/signup",
    response_model=AuthOut | SignupPendingOut,
    response_model_exclude_none=True,
    status_code=201,
)
def signup(
    body: Credentials,
    store: Store = Depends(get_store),
):

    _ready()

    # 인증이 필수라면 메일 설정을 먼저 확인한다.
    if _verification_required():

        _verification_ready(require_mail=True)

    guardian = store.create_guardian(
        body.email,
        auth.hash_password(body.password),
    )

    if guardian is None:

        raise HTTPException(
            409,
            "이미 가입한 이메일이에요.",
        )

    # 기존 개발 환경과 프론트엔드 호환
    if not _verification_required():

        return _out(guardian)

    # 인증 완료 전에는 JWT를 발급하지 않는다.
    _send_verification(
        store,
        guardian,
    )

    return SignupPendingOut(
        email=guardian["email"],
        message="인증 이메일을 확인해 주세요.",
    )


# ---------- 로그인 ----------

@router.post(
    "/login",
    response_model=AuthOut,
    response_model_exclude_none=True,
)
def login(
    body: Credentials,
    store: Store = Depends(get_store),
):

    _ready()

    guardian = _check_credentials(
        body,
        store,
    )

    if (
        _verification_required()
        and not email_verification.is_verified(guardian)
    ):

        raise HTTPException(
            403,
            "이메일 인증을 먼저 완료해 주세요.",
        )

    return _out(guardian)


# ---------- 이메일 인증 완료 ----------

@router.post(
    "/verify-email",
    response_model=EmailVerificationOut,
)
def verify_email(
    body: EmailVerificationIn,
    store: Store = Depends(get_store),
):

    # 이미 발급된 토큰은 SMTP 서버가 일시적으로
    # 다운되더라도 인증할 수 있어야 한다.
    _verification_ready()

    guardian = _check_credentials(
        body,
        store,
    )

    if not email_verification.verify_token(
        store,
        guardian["id"],
        body.token,
    ):

        raise _code_error(
            email_verification.code_active(
                store.get_guardian(guardian["id"]),
                "email_token",
                int(email_verification.time.time()),
            ),
            "인증",
        )

    return EmailVerificationOut(
        message="이메일 인증이 완료되었어요. 로그인해 주세요.",
    )


# ---------- 이메일 인증 재발송 ----------

@router.post(
    "/resend-verification",
    response_model=EmailVerificationOut,
)
def resend_verification(
    body: Credentials,
    store: Store = Depends(get_store),
):

    _verification_ready(
        require_mail=True
    )

    guardian = _check_credentials(
        body,
        store,
    )

    if email_verification.is_verified(guardian):

        raise HTTPException(
            409,
            "이미 이메일 인증이 완료된 계정이에요.",
        )

    _send_verification(
        store,
        guardian,
    )

    return EmailVerificationOut(
        message="인증 이메일을 다시 보냈어요.",
    )


# ---------- 보호자 정보 조회 ----------

@me_router.get(
    "/me",
    response_model=GuardianOut,
    response_model_exclude_none=True,
)
def me(
    guardian: dict = Depends(require_guardian),
):

    return _guardian_out(guardian)


# ---------- 회원 탈퇴 ----------

@me_router.delete(
    "/me",
    response_model=DeleteAccountOut,
)
def delete_me(
    body: DeleteAccountIn,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """비밀번호 재확인 후 계정 및 관련 기록 삭제."""

    # Phase 10-A-3:
    # 계정 삭제 비밀번호 확인에도 공유 인증 제한 적용
    ok = verify_password_attempt(
        store,
        limiter,
        f"delete:{guardian['id']}",
        lambda: auth.verify_password(
            body.password,
            guardian["password_hash"],
        ),
    )

    if not ok:

        raise HTTPException(
            403,
            "비밀번호를 확인해 주세요.",
        )

    return DeleteAccountOut(
        deleted=account.delete_account(
            store,
            guardian,
        )
    )


# ---------- 비밀번호 재설정 ----------

def _deliver_password_reset(
    store: Store,
    email_address: str,
) -> None:
    """계정 확인, 재설정 토큰 발급 및 이메일 전송."""

    guardian = store.get_guardian_by_email(
        email_address
    )

    if guardian is None:

        return

    token = password_reset.issue_token(
        store,
        guardian["id"],
    )

    if token is None:

        return

    try:

        email.send_email(
            recipient=guardian["email"],
            subject="[마음숲] 비밀번호 재설정",
            body=(
                "안녕하세요, 마음숲입니다.\n\n"
                "보호자 계정의 비밀번호 재설정이 "
                "요청되었습니다.\n\n"
                f"재설정 코드: {token}\n\n"
                "재설정 코드는 15분 동안 유효합니다.\n"
                "직접 요청하지 않았다면 "
                "이 이메일을 무시해 주세요."
            ),
        )

    except (
        email.EmailUnavailable,
        email.EmailDeliveryError,
    ):

        # 발송 실패로 계정 존재 여부가 노출되지 않도록 한다.
        return


@router.post(
    "/forgot-password",
    response_model=PasswordResetOut,
)
def forgot_password(
    body: ForgotPasswordIn,
    background_tasks: BackgroundTasks,
    store: Store = Depends(get_store),
):
    """비밀번호 재설정 이메일 요청."""

    _ready()

    if not email.enabled():

        raise HTTPException(
            503,
            "지금은 비밀번호 재설정 이메일을 "
            "보낼 수 없어요.",
        )

    # 계정 조회와 이메일 전송은 응답 이후 처리한다.
    background_tasks.add_task(
        _deliver_password_reset,
        store,
        normalize_email(body.email),
    )

    # 가입 여부, 재발급 제한, 발송 실패에 대해
    # 동일한 메시지를 반환한다.
    return PasswordResetOut(
        message=(
            "가입된 이메일이라면 "
            "비밀번호 재설정 안내가 발송돼요."
        ),
    )


@router.post(
    "/reset-password",
    response_model=PasswordResetOut,
)
def reset_password(
    body: ResetPasswordIn,
    store: Store = Depends(get_store),
):
    """재설정 토큰 검증 후 비밀번호 변경."""

    _ready()

    guardian = store.get_guardian_by_email(
        normalize_email(body.email)
    )

    success = (
        guardian is not None
        and password_reset.reset_password(
            store,
            guardian["id"],
            body.token,
            body.new_password,
        )
    )

    if not success:

        raise _code_error(
            guardian is not None
            and email_verification.code_active(
                store.get_guardian(guardian["id"]),
                "reset_token",
                password_reset._now(),
            ),
            "재설정",
        )

    return PasswordResetOut(
        message=(
            "비밀번호가 변경되었어요. "
            "새 비밀번호로 로그인해 주세요."
        ),
    )


# ---------- 보호자 동의 관리 ----------

def _consent_out(status: dict) -> GuardianConsentOut:
    """동의 상태와 함께, 이 서버가 동의를 요구하는지(PRIVACY_CONSENT_REQUIRED)."""

    return GuardianConsentOut(
        **status,
        required=config.settings.privacy_consent_required,
    )

@router.get(
    "/consent",
    response_model=GuardianConsentOut,
)
def get_consent(
    guardian: dict = Depends(require_guardian),
):
    """현재 보호자의 개인정보 수집 및 이용 동의 상태."""

    return _consent_out(
        consent.get_status(guardian)
    )


@router.post(
    "/consent",
    response_model=GuardianConsentOut,
)
def create_consent(
    body: GuardianConsentIn,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """보호자의 명시적인 개인정보 수집 및 이용 동의 기록."""

    if not body.accepted:

        raise HTTPException(
            400,
            "명시적인 동의가 필요해요.",
        )

    if body.version != consent.CURRENT_VERSION:

        raise HTTPException(
            409,
            "동의 문서가 변경되었어요. "
            "최신 문서를 확인해 주세요.",
        )

    # 가입 동의 화면: 필수 항목(개인정보, 법정대리인)은 둘 다 동의해야 한다.
    if body.items is not None and not (
        body.items.privacy and body.items.guardian
    ):

        raise HTTPException(
            400,
            "필수 항목에 모두 동의해 주세요.",
        )

    result = consent.record_consent(
        store,
        guardian,
        body.version,
        body.items.model_dump() if body.items is not None else None,
    )

    if result is None:

        raise HTTPException(
            409,
            "동의 정보를 저장하지 못했어요. "
            "다시 시도해 주세요.",
        )

    return _consent_out(
        result
    )


# ---------- 개인정보 동의 철회 ----------

@router.post(
    "/consent/withdraw",
    response_model=GuardianConsentOut,
)
def withdraw_guardian_consent(
    body: GuardianConsentWithdrawIn,
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """보호자의 개인정보 동의를 철회한다."""

    if not body.confirm:

        raise HTTPException(
            400,
            "개인정보 동의 철회를 확인해 주세요.",
        )

    status = consent.withdraw_consent(
        store,
        guardian,
    )

    if status is None:

        raise HTTPException(
            409,
            "동의 정보가 변경되었어요. "
            "다시 시도해 주세요.",
        )

    return _consent_out(
        status
    )


# ---------- 개인정보 동의 이력 ----------

@router.get(
    "/consent/history",
    response_model=GuardianConsentHistoryOut,
)
def guardian_consent_history(
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    guardian: dict = Depends(require_guardian),
    store: Store = Depends(get_store),
):
    """현재 보호자의 동의 및 철회 이력을 조회한다."""

    current = store.get_guardian(
        guardian["id"]
    )

    if current is None:

        raise HTTPException(
            401,
            "다시 로그인해 주세요.",
        )

    return GuardianConsentHistoryOut(
        **consent.get_consent_history(
            current,
            limit=limit,
        )
    )
