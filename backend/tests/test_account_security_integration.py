
"""보호자 인증 및 계정 생명주기 보안 통합 테스트."""

from dataclasses import replace
from datetime import date

from app import config

from app.services import (
    email,
    password_reset,
)

from .test_placement_history import env

from .test_auth import PASSWORD, CHILD

from .test_consent_withdrawal import accept

from .test_privacy_enforcement import (
    enable_privacy,
    open_walk,
    start_talk,
)

from .test_shared_rate_limit import (
    enable_shared_limit,
)


EMAIL = "security-parent@example.com"

NEW_PASSWORD = "new-forest-password-2026"

WRONG_PASSWORD = "incorrect-password-2026"

DAY = date(2026, 12, 1)


# ---------- 공통 테스트 헬퍼 ----------

def signup(client, email_address=EMAIL):

    response = client.post(
        "/auth/signup",
        json={
            "email": email_address,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201, response.text

    result = response.json()

    headers = {
        "Authorization": f"Bearer {result['token']}",
    }

    return headers, result["guardian"]["id"]


def login(client, password=PASSWORD, email_address=EMAIL):

    return client.post(
        "/auth/login",
        json={
            "email": email_address,
            "password": password,
        },
    )


def create_child(client, headers):

    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert response.status_code == 201, response.text

    return response.json()["id"]


def delete_account(client, headers, password=PASSWORD):

    return client.request(
        "DELETE",
        "/me",
        headers=headers,
        json={
            "password": password,
        },
    )


def delete_child(client, headers, child_id, password=PASSWORD):

    return client.request(
        "DELETE",
        f"/children/{child_id}",
        headers=headers,
        json={
            "password": password,
            "confirm": True,
        },
    )


def reset_password(
    client,
    token,
    new_password=NEW_PASSWORD,
    email_address=EMAIL,
):

    return client.post(
        "/auth/reset-password",
        json={
            "email": email_address,
            "token": token,
            "new_password": new_password,
        },
    )


def mock_email_delivery(monkeypatch):
    """실제 SMTP를 사용하지 않고 발송 내용을 기록한다."""

    sent = []

    def send_email(**kwargs):

        sent.append(kwargs)

    monkeypatch.setattr(
        email,
        "enabled",
        lambda: True,
    )

    monkeypatch.setattr(
        email,
        "send_email",
        send_email,
    )

    return sent


def extract_code(message, label):

    for line in message["body"].splitlines():

        if line.startswith(label):

            return line.split(":", 1)[1].strip()

    raise AssertionError(
        "이메일에서 인증 코드를 찾을 수 없습니다."
    )


# ---------- 1. 비밀번호 재설정 전체 흐름 ----------

def test_password_reset_invalidates_existing_tokens(
    env,
    monkeypatch,
):

    client, store = env

    enable_shared_limit(monkeypatch)

    headers, guardian_id = signup(client)

    assert accept(
        client,
        headers,
    ).status_code == 200

    child_id = create_child(
        client,
        headers,
    )

    enable_privacy(monkeypatch)

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    # 같은 계정으로 다른 기기에서 로그인한 상황
    second_login = login(client)

    assert second_login.status_code == 200

    second_headers = {
        "Authorization": (
            f"Bearer {second_login.json()['token']}"
        ),
    }

    # 비밀번호 재설정 이메일 요청
    sent = mock_email_delivery(monkeypatch)

    response = client.post(
        "/auth/forgot-password",
        json={
            "email": EMAIL,
        },
    )

    assert response.status_code == 200

    assert len(sent) == 1

    assert sent[0]["recipient"] == EMAIL

    token = extract_code(
        sent[0],
        "재설정 코드:",
    )

    assert token

    # 비밀번호 변경 전 인증 버전 확인
    before = store.get_guardian(
        guardian_id
    )

    old_version = before.get(
        "auth_version",
        0,
    )

    response = reset_password(
        client,
        token,
    )

    assert response.status_code == 200

    after = store.get_guardian(
        guardian_id
    )

    assert after["auth_version"] == old_version + 1

    assert (
        after["password_hash"]
        != before["password_hash"]
    )

    # 기존에 발급받은 JWT 모두 무효화
    for old_headers in (
        headers,
        second_headers,
    ):

        response = client.get(
            "/me",
            headers=old_headers,
        )

        assert response.status_code == 401

        response = client.get(
            f"/children/{child_id}",
            headers=old_headers,
        )

        assert response.status_code == 401

        response = client.get(
            f"/walks/{walk_id}",
            headers=old_headers,
        )

        assert response.status_code == 401

    # 이전 비밀번호로 로그인할 수 없음
    assert login(
        client,
        PASSWORD,
    ).status_code == 401

    # 새 비밀번호 로그인
    response = login(
        client,
        NEW_PASSWORD,
    )

    assert response.status_code == 200

    new_headers = {
        "Authorization": (
            f"Bearer {response.json()['token']}"
        ),
    }

    # 기존 보호자 및 아동 데이터는 유지
    assert response.json()["guardian"]["id"] == guardian_id

    assert client.get(
        f"/children/{child_id}",
        headers=new_headers,
    ).status_code == 200

    assert client.get(
        f"/walks/{walk_id}",
        headers=new_headers,
    ).status_code == 200

    # 개인정보 동의 상태도 유지
    response = client.get(
        "/auth/consent",
        headers=new_headers,
    )

    assert response.status_code == 200

    assert response.json()["accepted"] is True


# ---------- 2. 재설정 코드 재사용 방지 ----------

def test_password_reset_token_cannot_be_reused(env):

    client, store = env

    headers, guardian_id = signup(client)

    token = password_reset.issue_token(
        store,
        guardian_id,
    )

    assert token is not None

    # 최초 사용
    response = reset_password(
        client,
        token,
    )

    assert response.status_code == 200

    before = store.get_guardian(
        guardian_id
    )

    # 이미 사용한 재설정 코드로 재시도
    response = reset_password(
        client,
        token,
        new_password="another-password-2026",
    )

    assert response.status_code == 400

    after = store.get_guardian(
        guardian_id
    )

    # 실패한 요청이 비밀번호나 인증 버전을
    # 변경하면 안 된다.
    assert (
        after["password_hash"]
        == before["password_hash"]
    )

    assert (
        after["auth_version"]
        == before["auth_version"]
    )

    assert login(
        client,
        NEW_PASSWORD,
    ).status_code == 200

    assert login(
        client,
        "another-password-2026",
    ).status_code == 401


# ---------- 3. 비밀번호 재설정 계정 노출 방지 ----------

def test_password_reset_does_not_disclose_account(
    env,
    monkeypatch,
):

    client, store = env

    headers, guardian_id = signup(client)

    sent = mock_email_delivery(monkeypatch)

    existing = client.post(
        "/auth/forgot-password",
        json={
            "email": EMAIL,
        },
    )

    unknown = client.post(
        "/auth/forgot-password",
        json={
            "email": "unknown-security@example.com",
        },
    )

    assert existing.status_code == 200

    assert unknown.status_code == 200

    # 이메일 존재 여부를 응답에서 구분할 수 없음
    assert existing.json() == unknown.json()

    # 실제 계정에만 이메일을 발송한다.
    assert len(sent) == 1

    assert sent[0]["recipient"] == EMAIL


# ---------- 4. 로그인·이메일 인증 제한 공유 ----------

def test_verification_and_login_share_rate_limit(
    env,
    monkeypatch,
):

    client, store = env

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            email_verification_required=True,
            auth_shared_rate_limit=True,
        ),
    )

    sent = mock_email_delivery(monkeypatch)

    response = client.post(
        "/auth/signup",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201

    # 이메일 인증 완료 전 JWT 발급 금지
    assert "token" not in response.json()

    assert len(sent) == 1

    token = extract_code(
        sent[0],
        "인증 코드:",
    )

    # 이메일 인증 이전에는 올바른 비밀번호로도
    # 로그인할 수 없다.
    assert login(
        client,
        PASSWORD,
    ).status_code == 403

    # 로그인 실패 3회
    for _ in range(3):

        assert login(
            client,
            WRONG_PASSWORD,
        ).status_code == 401

    # 이메일 인증 API에서 비밀번호 실패 1회
    response = client.post(
        "/auth/verify-email",
        json={
            "email": EMAIL,
            "password": WRONG_PASSWORD,
            "token": token,
        },
    )

    assert response.status_code == 401

    # 인증 이메일 재발송 API에서 실패 1회
    response = client.post(
        "/auth/resend-verification",
        json={
            "email": EMAIL,
            "password": WRONG_PASSWORD,
        },
    )

    assert response.status_code == 401

    # 총 5회 실패했으므로 모든 인증 경로에서 차단
    requests = [
        (
            "/auth/login",
            {
                "email": EMAIL,
                "password": PASSWORD,
            },
        ),
        (
            "/auth/verify-email",
            {
                "email": EMAIL,
                "password": PASSWORD,
                "token": token,
            },
        ),
        (
            "/auth/resend-verification",
            {
                "email": EMAIL,
                "password": PASSWORD,
            },
        ),
    ]

    for path, body in requests:

        response = client.post(
            path,
            json=body,
        )

        assert response.status_code == 429, path

        assert "Retry-After" in response.headers

    current = store.get_guardian_by_email(
        EMAIL
    )

    # 제한을 우회하여 이메일이 인증되지 않았는지 확인
    assert not current.get("email_verified_at")

    # 추가 이메일 발송도 발생하지 않음
    assert len(sent) == 1


# ---------- 5. 회원탈퇴·아동 삭제 제한 공유 ----------

def test_account_and_child_delete_share_rate_limit(
    env,
    monkeypatch,
):

    client, store = env

    enable_shared_limit(monkeypatch)

    headers, guardian_id = signup(client)

    child_id = create_child(
        client,
        headers,
    )

    # 회원탈퇴 비밀번호 실패 3회
    for _ in range(3):

        response = delete_account(
            client,
            headers,
            WRONG_PASSWORD,
        )

        assert response.status_code == 403

    # 아동 삭제 비밀번호 실패 2회
    for _ in range(2):

        response = delete_child(
            client,
            headers,
            child_id,
            WRONG_PASSWORD,
        )

        assert response.status_code == 403

    # 두 API에서 총 5회 실패했으므로
    # 올바른 비밀번호를 제출해도 제한 시간 동안 차단
    response = delete_account(
        client,
        headers,
        PASSWORD,
    )

    assert response.status_code == 429

    assert "Retry-After" in response.headers

    response = delete_child(
        client,
        headers,
        child_id,
        PASSWORD,
    )

    assert response.status_code == 429

    assert "Retry-After" in response.headers

    # 제한된 요청이 실제 데이터를 삭제하지 않았는지 확인
    assert store.get_guardian(
        guardian_id
    ) is not None

    assert store.get_child(
        guardian_id,
        child_id,
    ) is not None

    # 삭제 인증 제한은 로그인 제한과 별개로 관리
    assert login(
        client,
        PASSWORD,
    ).status_code == 200


# ---------- 6. 회원탈퇴 및 동일 이메일 재가입 ----------

def test_account_deletion_and_reregistration_isolation(
    env,
    monkeypatch,
):

    client, store = env

    enable_shared_limit(monkeypatch)

    headers, old_guardian_id = signup(client)

    assert accept(
        client,
        headers,
    ).status_code == 200

    old_child_id = create_child(
        client,
        headers,
    )

    enable_privacy(monkeypatch)

    # 이전 계정의 학습 기록 생성
    walk_id = open_walk(
        client,
        old_child_id,
        headers,
    )

    response = client.post(
        f"/lessons/emotion/walks/{walk_id}/answer",
        headers=headers,
        json={
            "selected": ["기뻐요"],
            "used_hint": False,
        },
    )

    assert response.status_code == 200

    conversation_id = start_talk(
        client,
        walk_id,
        headers,
    )

    response = client.post(
        f"/conversations/{conversation_id}/turn",
        headers=headers,
        json={
            "choice_index": 0,
            "input_mode": "picture",
        },
    )

    assert response.status_code == 200

    # 삭제 대상 스티커 기록 준비
    store.give_sticker(
        old_child_id,
        DAY,
    )

    # 계정 삭제 전에 발급된 재설정 코드
    old_reset_token = password_reset.issue_token(
        store,
        old_guardian_id,
    )

    assert old_reset_token is not None

    # 다른 보호자의 데이터도 준비
    other_headers, other_guardian_id = signup(
        client,
        "other-security@example.com",
    )

    assert accept(
        client,
        other_headers,
    ).status_code == 200

    other_child_id = create_child(
        client,
        other_headers,
    )

    # 기존 계정 회원탈퇴
    response = delete_account(
        client,
        headers,
    )

    assert response.status_code == 200, response.text

    # 보호자 및 이메일 연결 삭제
    assert store.get_guardian(
        old_guardian_id
    ) is None

    assert store.get_guardian_by_email(
        EMAIL
    ) is None

    # 아동 및 관련 데이터 삭제
    assert store.find_child(
        old_child_id
    ) is None

    assert store.list_walks(
        old_child_id
    ) == []

    assert store.list_attempts(
        old_child_id
    ) == []

    assert store.list_conversations(
        old_child_id
    ) == []

    assert store.sticker_days(
        old_child_id
    ) == []

    assert store.get_walk(
        walk_id
    ) is None

    assert store.get_conversation(
        conversation_id
    ) is None

    # 기존 JWT 무효화
    assert client.get(
        "/me",
        headers=headers,
    ).status_code == 401

    # 다른 보호자의 데이터는 유지
    assert store.get_guardian(
        other_guardian_id
    ) is not None

    assert store.get_child(
        other_guardian_id,
        other_child_id,
    ) is not None

    assert client.get(
        f"/children/{other_child_id}",
        headers=other_headers,
    ).status_code == 200

    # 동일 이메일로 다시 회원가입
    new_headers, new_guardian_id = signup(
        client,
        EMAIL,
    )

    assert new_guardian_id != old_guardian_id

    # 이전 개인정보 동의가 상속되지 않음
    response = client.get(
        "/auth/consent",
        headers=new_headers,
    )

    assert response.status_code == 200

    assert response.json()["accepted"] is False

    # 이전 아동 프로필도 상속되지 않음
    response = client.get(
        "/children",
        headers=new_headers,
    )

    assert response.status_code == 200

    assert response.json() == []

    # 이전 계정의 JWT는 여전히 사용할 수 없음
    assert client.get(
        "/me",
        headers=headers,
    ).status_code == 401

    # 이전 계정의 재설정 코드도 사용할 수 없음
    response = reset_password(
        client,
        old_reset_token,
    )

    assert response.status_code == 400

    # 신규 계정의 기존 비밀번호는 유지
    assert login(
        client,
        PASSWORD,
    ).status_code == 200

    # 새 개인정보 동의 및 아동 프로필 생성
    assert accept(
        client,
        new_headers,
    ).status_code == 200

    new_child_id = create_child(
        client,
        new_headers,
    )

    assert new_child_id != old_child_id

    # 이전 아동 데이터 접근 차단
    response = client.get(
        f"/children/{old_child_id}/report",
        headers=new_headers,
    )

    assert response.status_code == 403

    # 신규 아동은 학습 기록 없이 시작
    assert store.list_walks(
        new_child_id
    ) == []

    assert store.list_attempts(
        new_child_id
    ) == []

    assert store.list_conversations(
        new_child_id
    ) == []

    assert store.sticker_days(
        new_child_id
    ) == []
