
"""학습 리포트 발송 직전 권한 검증 테스트."""

import pytest

from fastapi import HTTPException

from app.services.report_delivery_guard import (
    require_delivery_access,
)

from app.services.child_lifecycle import (
    mark_child_deleting,
)

from .test_placement_history import env
from .test_report_email import create_family
from .test_consent_withdrawal import accept, withdraw


def setup_family(env):

    client, store = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    guardian = store.get_guardian(
        guardian_id
    )

    return headers, child_id, guardian


def assert_blocked(
    store,
    guardian,
    child_id,
    status,
    code,
):

    with pytest.raises(HTTPException) as exc:

        require_delivery_access(
            store,
            guardian,
            child_id,
        )

    assert exc.value.status_code == status

    assert exc.value.detail["code"] == code


def update_guardian(store, guardian, changes):

    expected = {
        key: guardian.get(key)
        for key in changes
    }

    assert store.update_guardian_if(
        guardian["id"],
        expected=expected,
        changes=changes,
    )


# ---------- 1. 정상 발송 권한 ----------

def test_delivery_access_allowed(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    current = require_delivery_access(
        store,
        guardian,
        child_id,
    )

    assert current["id"] == guardian["id"]

    assert current["email"] == guardian["email"]


# ---------- 2. 개인정보 철회 ----------

def test_delivery_blocked_after_withdrawal(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    assert withdraw(
        client,
        headers,
    ).status_code == 200

    assert_blocked(
        store,
        guardian,
        child_id,
        403,
        "GENERAL_CONSENT_REQUIRED",
    )


# ---------- 3. 철회 및 재동의 ----------

def test_old_delivery_blocked_after_reconsent(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    assert withdraw(
        client,
        headers,
    ).status_code == 200

    assert accept(
        client,
        headers,
    ).status_code == 200

    # 이전 발송 요청은 취소
    assert_blocked(
        store,
        guardian,
        child_id,
        409,
        "CONSENT_CHANGED",
    )

    # 최신 상태에서 시작하는 신규 요청은 허용
    current = store.get_guardian(
        guardian["id"]
    )

    assert require_delivery_access(
        store,
        current,
        child_id,
    ) is not None


# ---------- 4. 인증 버전 변경 ----------

def test_delivery_blocked_after_auth_version_change(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    update_guardian(
        store,
        guardian,
        {
            "auth_version": (
                guardian.get("auth_version", 0) + 1
            ),
        },
    )

    assert_blocked(
        store,
        guardian,
        child_id,
        401,
        "AUTH_VERSION_CHANGED",
    )


# ---------- 5. 이메일 변경 ----------

def test_delivery_blocked_after_email_change(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    update_guardian(
        store,
        guardian,
        {
            "email": "changed@example.com",
        },
    )

    assert_blocked(
        store,
        guardian,
        child_id,
        409,
        "EMAIL_CHANGED",
    )


# ---------- 6. 이메일 인증 해제 ----------

def test_delivery_blocked_without_verification(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    update_guardian(
        store,
        guardian,
        {
            "email_verified_at": None,
        },
    )

    assert_blocked(
        store,
        guardian,
        child_id,
        403,
        "EMAIL_VERIFICATION_REQUIRED",
    )


# ---------- 7. 아동 삭제 진행 ----------

def test_delivery_blocked_during_child_deletion(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    mark_child_deleting(
        store,
        guardian["id"],
        child_id,
    )

    assert_blocked(
        store,
        guardian,
        child_id,
        409,
        "CHILD_DELETION_IN_PROGRESS",
    )


# ---------- 8. 아동 삭제 완료 ----------

def test_delivery_blocked_after_child_deletion(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    store.delete_child(
        guardian["id"],
        child_id,
    )

    assert_blocked(
        store,
        guardian,
        child_id,
        403,
        "CHILD_PROFILE_REQUIRED",
    )


# ---------- 9. 보호자 계정 삭제 ----------

def test_delivery_blocked_after_account_deletion(env):

    client, store = env

    headers, child_id, guardian = setup_family(env)

    store.delete_guardian(
        guardian["id"],
        guardian["email"],
    )

    assert_blocked(
        store,
        guardian,
        child_id,
        401,
        "GUARDIAN_NOT_FOUND",
    )
