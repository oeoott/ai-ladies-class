
"""민감정보의 API 응답 및 오류 메시지 노출 방지 테스트."""

from .test_placement_history import env

from .test_report import guardian

from .test_auth import PASSWORD

from .test_privacy_enforcement import (
    open_walk,
    start_talk,
)


SECRET_MARKER = "private-data-security-test"


def assert_safe_validation_error(response, *secrets):

    assert response.status_code == 422, response.text

    for secret in secrets:

        assert secret not in response.text

    errors = response.json()["detail"]

    assert isinstance(errors, list)

    assert errors

    for error in errors:

        assert set(error) == {
            "loc",
            "type",
            "msg",
        }

        assert "input" not in error

        assert "ctx" not in error


# ---------- 1. 잘못된 비밀번호의 오류 응답 노출 방지 ----------

def test_invalid_password_not_echoed(env):

    client, store = env

    short_password = "S3cr3t"

    response = client.post(
        "/auth/signup",
        json={
            "email": "privacy@example.com",
            "password": short_password,
        },
    )

    assert_safe_validation_error(
        response,
        short_password,
    )

    assert any(
        error["loc"] == ["body", "password"]
        for error in response.json()["detail"]
    )


# ---------- 2. 이메일 및 요청 원본 노출 방지 ----------

def test_invalid_credentials_not_echoed(env):

    client, store = env

    invalid_email = "private-email-no-at-sign"

    response = client.post(
        "/auth/login",
        json={
            "email": invalid_email,
            "password": PASSWORD,
        },
    )

    assert_safe_validation_error(
        response,
        invalid_email,
        PASSWORD,
    )


# ---------- 3. 비밀번호 재설정 정보 노출 방지 ----------

def test_invalid_reset_token_not_echoed(env):

    client, store = env

    invalid_token = "private123"

    new_password = "private-new-password-2026"

    response = client.post(
        "/auth/reset-password",
        json={
            "email": "privacy@example.com",
            "token": invalid_token,
            "new_password": new_password,
        },
    )

    assert_safe_validation_error(
        response,
        invalid_token,
        new_password,
    )


# ---------- 4. 카메라 원본 데이터 입력 차단 ----------

def test_mirror_raw_image_is_not_accepted(env, caplog):

    client, store = env

    headers, child_id = guardian(client)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    response = client.post(
        f"/lessons/mirror/walks/{walk_id}/record",
        headers=headers,
        json={
            "mode": "camera",
            "image": SECRET_MARKER,
            "landmarks": [
                0.123,
                0.456,
            ],
        },
    )

    assert_safe_validation_error(
        response,
        SECRET_MARKER,
    )

    assert store.list_attempts(child_id) == []

    assert SECRET_MARKER not in caplog.text


# ---------- 5. 음성 원본 데이터 입력 차단 ----------

def test_story_raw_audio_is_not_accepted(env, caplog):

    client, store = env

    headers, child_id = guardian(client)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    conversation_id = start_talk(
        client,
        walk_id,
        headers,
    )

    response = client.post(
        f"/conversations/{conversation_id}/turn",
        headers=headers,
        json={
            "input_mode": "voice",
            "text": "기뻐요",
            "audio": SECRET_MARKER,
        },
    )

    assert_safe_validation_error(
        response,
        SECRET_MARKER,
        "기뻐요",
    )

    conversation = store.get_conversation(
        conversation_id
    )

    assert conversation["turns"] == []

    assert SECRET_MARKER not in caplog.text


# ---------- 6. 임의 필드명을 이용한 정보 노출 방지 ----------

def test_unknown_field_name_is_sanitized(env):

    client, store = env

    response = client.post(
        "/auth/signup",
        json={
            "email": "privacy@example.com",
            "password": PASSWORD,
            SECRET_MARKER: "unexpected-value",
        },
    )

    assert_safe_validation_error(
        response,
        SECRET_MARKER,
        "unexpected-value",
        PASSWORD,
    )

    assert store.get_guardian_by_email(
        "privacy@example.com"
    ) is None


# ---------- 7. 보호자 정보에서 인증 내부 데이터 제외 ----------

def test_guardian_response_excludes_auth_secrets(env):

    client, store = env

    email_address = "private-parent@example.com"

    response = client.post(
        "/auth/signup",
        json={
            "email": email_address,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201

    result = response.json()

    # 로그인용 JWT는 의도적으로 반환한다.
    assert result["token"]

    headers = {
        "Authorization": (
            f"Bearer {result['token']}"
        ),
    }

    current = store.get_guardian_by_email(
        email_address
    )

    assert current is not None

    assert current["password_hash"] != PASSWORD

    forbidden = {
        "password",
        "password_hash",
        "auth_version",
        "reset_token_hash",
        "email_verification_token_hash",
        "consent_records",
        "media_consent_records",
        "report_email_history",
    }

    assert not (
        forbidden & set(result["guardian"])
    )

    assert PASSWORD not in response.text

    assert current["password_hash"] not in response.text

    response = client.get(
        "/me",
        headers=headers,
    )

    assert response.status_code == 200

    assert not (
        forbidden & set(response.json())
    )

    assert current["password_hash"] not in response.text

    # 일반 보호자 조회 API는 JWT를 다시 반환하지 않는다.
    assert "token" not in response.json()


# ---------- 8. Health API 비밀정보 노출 방지 ----------

def test_health_does_not_expose_secrets(env):

    client, store = env

    response = client.get("/health")

    assert response.status_code == 200

    result = response.json()

    assert result["ok"] is True

    # Health API는 서비스 활성화 여부만 공개한다.
    allowed = {
        "ok",
        "openai",
        "language",
        "content_safety",
        "store",
        "auth",
    }

    assert set(result) <= allowed

    for field in (
        "ok",
        "openai",
        "language",
        "content_safety",
        "auth",
    ):

        if field in result:
            assert isinstance(
                result[field],
                bool,
            )

    if "store" in result:

        assert result["store"] in (
            "memory",
            "cosmos",
        )
