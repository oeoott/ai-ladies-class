
"""요청 유효성 검사 오류의 민감정보 노출 방지."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


SAFE_LOCATIONS = {
    "body",
    "query",
    "path",
    "header",
    "cookie",
    "email",
    "password",
    "new_password",
    "token",
    "confirm",
    "child_id",
    "walk_id",
    "conversation_id",
    "device_child_id",
    "nickname",
    "birth_year",
    "character",
    "topic_id",
    "level",
    "day",
    "review",
    "selected",
    "used_hint",
    "mode",
    "score",
    "score_version",
    "skipped",
    "stars",
    "tracked_sec",
    "attempts",
    "end_reason",
    "action_index",
    "choice_index",
    "text",
    "input_mode",
    "answers",
    "target",
    "picks",
    "hint_used",
    "version",
    "accepted",
    "scope",
    "settings",
    "voice_enabled",
    "sound_enabled",
    "reduced_motion",
    "voice_provider",
    "camera_enabled",
    "microphone_enabled",
    "from_day",
    "to_day",
    "frequency",
    "enabled",
    "limit",
    "offset",
    "unit",
    "idempotency-key",
}


SAFE_MESSAGES = {
    "missing": "필수 입력 항목이에요.",
    "extra_forbidden": "허용되지 않은 입력 항목이에요.",
    "string_too_short": "입력 길이가 너무 짧아요.",
    "string_too_long": "입력 길이가 너무 길어요.",
    "string_pattern_mismatch": "입력 형식을 확인해 주세요.",
    "string_type": "문자열을 입력해 주세요.",
    "int_type": "정수를 입력해 주세요.",
    "int_parsing": "정수를 입력해 주세요.",
    "float_type": "숫자를 입력해 주세요.",
    "float_parsing": "숫자를 입력해 주세요.",
    "bool_type": "참 또는 거짓 값을 입력해 주세요.",
    "literal_error": "허용된 값 중 하나를 선택해 주세요.",
    "greater_than_equal": "입력값의 범위를 확인해 주세요.",
    "less_than_equal": "입력값의 범위를 확인해 주세요.",
    "json_invalid": "요청 데이터 형식을 확인해 주세요.",
    "date_parsing": "날짜 형식을 확인해 주세요.",
}


def sanitize_location(location) -> list:
    """사용자 정의 필드 이름을 통한 정보 노출 방지."""

    result = []

    for part in location:

        if isinstance(part, int):
            result.append(part)

        elif (
            isinstance(part, str)
            and part in SAFE_LOCATIONS
        ):
            result.append(part)

        else:
            result.append("field")

    return result


def sanitize_validation_errors(
    errors: list[dict],
) -> list[dict]:
    """입력값 없이 안전한 오류 정보만 반환한다."""

    sanitized = []

    for error in errors:

        error_type = error.get(
            "type",
            "invalid_request",
        )

        sanitized.append({
            "loc": sanitize_location(
                error.get("loc", ())
            ),
            "type": error_type,
            "msg": SAFE_MESSAGES.get(
                error_type,
                "입력 정보를 확인해 주세요.",
            ),
        })

    return sanitized


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """요청 원본을 응답이나 로그에 포함하지 않는다."""

    return JSONResponse(
        status_code=422,
        content={
            "detail": sanitize_validation_errors(
                exc.errors()
            ),
        },
    )
