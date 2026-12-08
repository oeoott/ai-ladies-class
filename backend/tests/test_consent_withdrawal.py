
"""개인정보 동의 철회 및 재동의 테스트."""

from app.services import consent

from .test_placement_history import env
from .test_report import guardian
from .test_report_email import create_family


VERSION = consent.CURRENT_VERSION


def accept(client, headers):

    return client.post(
        "/auth/consent",
        headers=headers,
        json={
            "version": VERSION,
            "accepted": True,
        },
    )


def withdraw(
    client,
    headers,
    confirm=True,
):

    return client.post(
        "/auth/consent/withdraw",
        headers=headers,
        json={
            "confirm": confirm,
        },
    )


def status(client, headers):

    response = client.get(
        "/auth/consent",
        headers=headers,
    )

    assert response.status_code == 200

    return response.json()


def history(client, headers):

    response = client.get(
        "/auth/consent/history",
        headers=headers,
    )

    assert response.status_code == 200

    return response.json()


# ---------- 1. 개인정보 동의 철회 ----------

def test_withdraw_consent(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    assert status(
        client, headers
    )["accepted"] is True

    response = withdraw(
        client,
        headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "version": VERSION,
        "accepted": False,
        "accepted_at": None,
        "required": False,
        "items": None,  # 항목별 동의 (동의하기 전에는 없음)
    }

    assert status(
        client, headers
    )["accepted"] is False

    # 보호자 계정은 유지
    assert client.get(
        "/me",
        headers=headers,
    ).status_code == 200

    # 철회 자체가 프로필 삭제를 의미하지 않음
    assert store.find_child(
        child_id
    ) is not None


# ---------- 2. 중복 철회 방지 ----------

def test_repeated_withdrawal(env):

    client, store = env

    headers, child_id = guardian(client)

    # 최초 미동의 상태에서 철회 요청
    assert withdraw(
        client, headers
    ).status_code == 200

    assert history(
        client, headers
    )["total"] == 0

    assert accept(
        client, headers
    ).status_code == 200

    assert withdraw(
        client, headers
    ).status_code == 200

    before = history(
        client, headers
    )

    assert before["total"] == 2

    assert withdraw(
        client, headers
    ).status_code == 200

    after = history(
        client, headers
    )

    assert before == after


# ---------- 3. 철회 이후 재동의 ----------

def test_accept_again_after_withdrawal(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    assert withdraw(
        client, headers
    ).status_code == 200

    response = accept(
        client, headers
    )

    assert response.status_code == 200

    assert response.json()["accepted"] is True

    assert status(
        client, headers
    )["accepted"] is True

    records = history(
        client,
        headers,
    )

    assert records["total"] == 3

    # 최신 이력이 먼저 반환된다.
    assert [
        item["accepted"]
        for item in records["items"]
    ] == [
        True,
        False,
        True,
    ]

    assert records["items"][1][
        "withdrawn_at"
    ] is not None

    # 재동의 요청도 중복 저장되지 않는다.
    assert accept(
        client, headers
    ).status_code == 200

    assert history(
        client, headers
    )["total"] == 3


# ---------- 4. 철회 요청 검증 ----------

def test_withdraw_requires_confirmation(env):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    assert withdraw(
        client,
        headers,
        confirm=False,
    ).status_code == 400

    assert withdraw(
        client,
        headers,
        confirm="true",
    ).status_code == 422

    response = client.post(
        "/auth/consent/withdraw",
        headers=headers,
        json={
            "confirm": True,
            "unknown": True,
        },
    )

    assert response.status_code == 422

    assert status(
        client, headers
    )["accepted"] is True


# ---------- 5. 보호자별 동의 이력 격리 ----------

def test_consent_history_is_private(env):

    client, store = env

    owner, _ = guardian(
        client,
        "owner@example.com",
    )

    other, _ = guardian(
        client,
        "other@example.com",
    )

    assert accept(
        client, owner
    ).status_code == 200

    assert withdraw(
        client, owner
    ).status_code == 200

    assert history(
        client, owner
    )["total"] == 2

    assert history(
        client, other
    )["total"] == 0

    assert client.get(
        "/auth/consent/history"
    ).status_code == 401

    assert withdraw(
        client, {}
    ).status_code == 401

    response = client.get(
        "/auth/consent/history?limit=1",
        headers=owner,
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 2
    assert len(result["items"]) == 1

    assert result["items"][0][
        "accepted"
    ] is False


# ---------- 6. 이메일 자동 발송 설정 해제 ----------

def test_withdraw_disables_report_email(env):

    client, store = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    current = store.get_guardian(
        guardian_id
    )

    assert store.update_guardian_if(
        guardian_id,
        expected={
            "report_email_settings":
                current.get(
                    "report_email_settings"
                ),
        },
        changes={
            "report_email_settings": {
                "child_id": child_id,
                "enabled": True,
                "frequency": "weekly",
            },
        },
    )

    assert withdraw(
        client, headers
    ).status_code == 200

    updated = store.get_guardian(
        guardian_id
    )

    assert updated.get(
        "report_email_settings"
    ) is None

    assert consent.get_status(
        updated
    )["accepted"] is False

    # 재동의 이후에도 자동 이메일은
    # 보호자가 직접 다시 활성화해야 한다.
    assert accept(
        client, headers
    ).status_code == 200

    updated = store.get_guardian(
        guardian_id
    )

    assert updated.get(
        "report_email_settings"
    ) is None

    assert consent.get_status(
        updated
    )["accepted"] is True


# ---------- 7. 동의 상태 변경 충돌 ----------

def test_withdrawal_update_conflict(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    before = history(
        client, headers
    )

    monkeypatch.setattr(
        store,
        "update_guardian_if",
        lambda *args, **kwargs: False,
    )

    response = withdraw(
        client,
        headers,
    )

    assert response.status_code == 409

    # 실패한 철회 요청으로 동의 기록이
    # 잘못 변경되지 않아야 한다.
    assert status(
        client, headers
    )["accepted"] is True

    assert history(
        client, headers
    ) == before
