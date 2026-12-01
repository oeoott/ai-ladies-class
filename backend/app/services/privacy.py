
"""개인정보 동의 기반 학습 활동 권한 검사."""

from fastapi import HTTPException

from .. import config
from ..schemas import MediaConsentOut
from ..store import Store

from . import consent
from .media_consent import get_media_consent


def enforcement_enabled() -> bool:
    """개인정보 동의 강제 적용 여부."""

    return config.settings.privacy_consent_required


def _deny(code: str, message: str) -> None:

    raise HTTPException(
        status_code=403,
        detail={
            "code": code,
            "message": message,
        },
    )


# ---------- 전체 개인정보 동의 확인 ----------

def require_general_consent(
    store: Store,
    guardian: dict | None,
) -> dict | None:

    if not enforcement_enabled():
        return guardian

    if guardian is None:

        raise HTTPException(
            status_code=401,
            detail={
                "code": "LOGIN_REQUIRED",
                "message": "보호자 로그인이 필요해요.",
            },
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )

    # 요청 시점의 오래된 보호자 정보 대신
    # 저장소의 최신 동의 상태를 확인한다.
    current = store.get_guardian(
        guardian["id"]
    )

    if (
        current is None
        or current.get("auth_version", 0)
        != guardian.get("auth_version", 0)
    ):

        raise HTTPException(
            status_code=401,
            detail="다시 로그인해 주세요.",
        )

    if not consent.get_status(
        current
    )["accepted"]:

        _deny(
            "GENERAL_CONSENT_REQUIRED",
            "먼저 개인정보 처리에 동의해 주세요.",
        )

    return current


# ---------- 학습 기록 수집 권한 ----------

def require_learning_access(
    store: Store,
    guardian: dict | None,
    child_id: str,
) -> MediaConsentOut | None:

    if not enforcement_enabled():
        return None

    current = require_general_consent(
        store,
        guardian,
    )

    # 강제 적용 환경에서는 실제 아동 프로필에만
    # 새로운 학습 기록을 저장한다.
    child = store.get_child(
        current["id"],
        child_id,
    )

    if child is None:

        _deny(
            "CHILD_PROFILE_REQUIRED",
            "보호자 계정의 아이 프로필이 필요해요.",
        )

    return get_media_consent(
        current,
        child,
    )


# ---------- Mirror 카메라 활동 권한 ----------

def require_mirror_access(
    store: Store,
    guardian: dict | None,
    child_id: str,
    body,
) -> None:

    status = require_learning_access(
        store,
        guardian,
        child_id,
    )

    if status is None:
        return

    if body.mode == "camera":

        if not status.camera_eligible:

            _deny(
                "CAMERA_CONSENT_REQUIRED",
                "카메라 사용 동의와 활동 설정을 "
                "확인해 주세요.",
            )

    elif body.mode == "touch":

        # 터치 활동으로 표시한 요청에
        # 카메라 기반 측정 결과를 포함할 수 없다.
        camera_fields = (
            "score",
            "score_version",
            "stars",
            "tracked_sec",
        )

        if any(
            getattr(body, field, None) is not None
            for field in camera_fields
        ):

            raise HTTPException(
                status_code=422,
                detail={
                    "code": "INVALID_MIRROR_DATA",
                    "message": (
                        "터치 활동에는 카메라 측정 "
                        "결과를 저장할 수 없어요."
                    ),
                },
            )


# ---------- 이야기 및 대화 입력 권한 ----------

def require_story_input(
    store: Store,
    guardian: dict | None,
    child_id: str,
    body,
) -> None:

    status = require_learning_access(
        store,
        guardian,
        child_id,
    )

    if status is None:
        return

    if body.input_mode == "voice":

        if not status.microphone_eligible:

            _deny(
                "MICROPHONE_CONSENT_REQUIRED",
                "마이크 사용 동의와 활동 설정을 "
                "확인해 주세요.",
            )

    # 그림 선택 방식으로 자유 입력 문장을
    # 전송하는 비정상 요청을 방지한다.
    if (
        body.input_mode == "picture"
        and body.text
    ):

        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_INPUT_MODE",
                "message": (
                    "그림 선택에는 보기 번호를 "
                    "사용해 주세요."
                ),
            },
        )

    if (
        body.choice_index is not None
        and body.text
    ):

        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_STORY_INPUT",
                "message": (
                    "보기 번호와 문장 중 하나만 "
                    "보내 주세요."
                ),
            },
        )


# ---------- Azure Speech 사용 권한 ----------

def require_azure_speech_access(
    store: Store,
    guardian: dict | None,
    child_id: str,
) -> None:

    status = require_learning_access(
        store,
        guardian,
        child_id,
    )

    if status is None:
        return

    if not status.azure_speech_eligible:

        _deny(
            "AZURE_SPEECH_CONSENT_REQUIRED",
            "Azure 음성 전송 동의와 음성 설정을 "
            "확인해 주세요.",
        )
