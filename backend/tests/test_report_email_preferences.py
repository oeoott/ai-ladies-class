
"""정기 리포트 수신 설정 및 이메일 발송 이력 테스트."""

import pytest

from app.services import email, report_email

from .test_report_email import (
    env,
    create_family,
    send,
    START,
    END,
)


def settings_path(child_id):
    return (
        f"/children/{child_id}"
        "/report/email/settings"
    )


def history_path(child_id):
    return (
        f"/children/{child_id}"
        "/report/email/history"
    )


def update_settings(
    client,
    child_id,
    headers,
    enabled=True,
    frequency="weekly",
):
    return client.put(
        settings_path(child_id),
        headers=headers,
        json={
            "enabled": enabled,
            "frequency": frequency,
        },
    )


# ---------- 기본 수신 설정 ----------

def test_default_email_settings_are_disabled(env):

    client, store, sender, _ = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    response = client.get(
        settings_path(child_id),
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "child_id": child_id,
        "enabled": False,
        "frequency": "weekly",
        "updated_at": None,
    }

    assert store.get_guardian(
        guardian_id
    ).get("report_email_settings") is None

    sender.assert_not_called()


# ---------- 수신 설정 변경 ----------

def test_email_settings_can_be_enabled_and_disabled(env):

    client, store, sender, _ = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    response = update_settings(
        client,
        child_id,
        headers,
        enabled=True,
        frequency="monthly",
    )

    assert response.status_code == 200

    assert response.json()["enabled"] is True

    assert response.json()["frequency"] == "monthly"

    saved = store.get_guardian(
        guardian_id
    )["report_email_settings"]

    assert saved["enabled"] is True

    assert saved["frequency"] == "monthly"

    assert saved["updated_at"]

    # 저장한 설정을 다시 조회할 수 있어야 한다.
    response = client.get(
        settings_path(child_id),
        headers=headers,
    )

    assert response.json()["frequency"] == "monthly"

    # 정기 발송 수신 중단
    response = update_settings(
        client,
        child_id,
        headers,
        enabled=False,
        frequency="monthly",
    )

    assert response.status_code == 200

    assert response.json()["enabled"] is False

    # 설정 변경 자체로 이메일이 발송되지는 않는다.
    sender.assert_not_called()

    # 정기 발송이 꺼져 있어도 수동 발송은 가능
    assert send(
        client,
        child_id,
        headers,
    ).status_code == 200


# ---------- 보호자 접근 권한 ----------

def test_email_settings_and_history_require_owner(env):

    client, store, sender, _ = env

    owner, child_id, _ = create_family(
        client,
        store,
        address="owner@example.com",
    )

    other, _, _ = create_family(
        client,
        store,
        address="other@example.com",
    )

    for path in (
        settings_path(child_id),
        history_path(child_id),
    ):

        assert client.get(
            path
        ).status_code == 401

        assert client.get(
            path,
            headers=other,
        ).status_code == 403

        assert client.get(
            path,
            headers=owner,
        ).status_code == 200

    assert update_settings(
        client,
        child_id,
        other,
    ).status_code == 403

    sender.assert_not_called()


# ---------- 인증 및 동의 ----------

def test_unverified_guardian_cannot_enable_subscription(env):

    client, store, sender, _ = env

    headers, child_id, _ = create_family(
        client,
        store,
        verified=False,
    )

    response = update_settings(
        client,
        child_id,
        headers,
        enabled=True,
    )

    assert response.status_code == 403

    assert "이메일 인증" in response.json()["detail"]

    # 수신 중단 자체는 가능해야 한다.
    response = update_settings(
        client,
        child_id,
        headers,
        enabled=False,
    )

    assert response.status_code == 200

    sender.assert_not_called()


def test_guardian_without_consent_cannot_enable_subscription(env):

    client, store, sender, _ = env

    headers, child_id, _ = create_family(
        client,
        store,
        consented=False,
    )

    response = update_settings(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 403

    assert "동의" in response.json()["detail"]

    assert update_settings(
        client,
        child_id,
        headers,
        enabled=False,
    ).status_code == 200

    sender.assert_not_called()


# ---------- 잘못된 설정 요청 ----------

def test_invalid_subscription_settings_are_rejected(env):

    client, store, sender, guardian_clock = env

    headers, child_id, _ = create_family(
        client,
        store,
    )

    invalid_bodies = [
        {
            "enabled": True,
            "frequency": "daily",
        },
        {
            "enabled": "true",
            "frequency": "weekly",
        },
        {
            "enabled": True,
            "frequency": "weekly",
            "recipient": "other@example.com",
        },
    ]

    for body in invalid_bodies:

        response = client.put(
            settings_path(child_id),
            headers=headers,
            json=body,
        )

        assert response.status_code == 422

    sender.assert_not_called()


# ---------- 발송 이력 ----------

def test_successful_email_is_saved_in_history(env):

    client, store, sender, clock = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    response = client.get(
        history_path(child_id),
        headers=headers,
    )

    assert response.status_code == 200

    items = response.json()["items"]

    assert len(items) == 1

    item = items[0]

    assert item["status"] == "sent"

    assert item["source"] == "manual"

    assert item["from_day"] == START.isoformat()

    assert item["to_day"] == END.isoformat()

    assert item["requested_at"] == clock[0]

    assert item["finished_at"] == clock[0]

    assert item["id"]

    saved = store.get_guardian(
        guardian_id
    )["report_email_history"][0]

    assert "recipient" not in saved
    assert "subject" not in saved
    assert "body" not in saved

    sender.assert_called_once()


def test_failed_email_and_retry_have_separate_history(env):

    client, store, sender, clock = env

    headers, child_id, _ = create_family(
        client,
        store,
    )

    sender.side_effect = email.EmailDeliveryError(
        "Simulated SMTP failure"
    )

    assert send(
        client,
        child_id,
        headers,
    ).status_code == 503

    # 제한 시간 내 재요청은 새 이력을 만들지 않는다.
    assert send(
        client,
        child_id,
        headers,
    ).status_code == 429

    items = client.get(
        history_path(child_id),
        headers=headers,
    ).json()["items"]

    assert len(items) == 1

    assert items[0]["status"] == "failed"

    assert items[0]["finished_at"] == clock[0]

    # 장애 복구 후 새로운 요청
    clock[0] += 60

    sender.side_effect = None

    assert send(
        client,
        child_id,
        headers,
    ).status_code == 200

    items = client.get(
        history_path(child_id),
        headers=headers,
    ).json()["items"]

    assert len(items) == 2

    assert [
        item["status"]
        for item in items
    ] == ["sent", "failed"]

    assert items[0]["id"] != items[1]["id"]

    # 최신 이력 한 개만 조회
    response = client.get(
        history_path(child_id) + "?limit=1",
        headers=headers,
    )

    assert len(response.json()["items"]) == 1


# ---------- pending 상태 및 중복 결과 방지 ----------

def test_pending_history_and_final_status(env):

    client, store, sender, clock = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    guardian = store.get_guardian(
        guardian_id
    )

    request_id = report_email.reserve_send(
        store,
        guardian,
        child_id,
        START,
        END,
    )

    items = client.get(
        history_path(child_id),
        headers=headers,
    ).json()["items"]

    assert items[0]["status"] == "pending"

    assert items[0]["finished_at"] is None

    clock[0] += 5

    assert report_email.finish_send(
        store,
        guardian_id,
        request_id,
        "sent",
    ) is True

    # 이미 성공한 이력을 실패로 덮어쓸 수 없다.
    assert report_email.finish_send(
        store,
        guardian_id,
        request_id,
        "failed",
    ) is False

    items = client.get(
        history_path(child_id),
        headers=headers,
    ).json()["items"]

    assert items[0]["status"] == "sent"

    assert items[0]["finished_at"] == clock[0]


# ---------- 발송 이력 최대 보관 수 ----------

def test_history_retains_latest_fifty_requests(env):

    client, store, sender, clock = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    ids = []

    for _ in range(52):

        guardian = store.get_guardian(
            guardian_id
        )

        request_id = report_email.reserve_send(
            store,
            guardian,
            child_id,
            START,
            END,
        )

        ids.append(request_id)

        assert report_email.finish_send(
            store,
            guardian_id,
            request_id,
            "sent",
        )

        clock[0] += 60

    response = client.get(
        history_path(child_id),
        headers=headers,
    )

    assert response.status_code == 200

    items = response.json()["items"]

    assert len(items) == 50

    assert items[0]["id"] == ids[-1]

    assert items[-1]["id"] == ids[2]

    assert client.get(
        history_path(child_id) + "?limit=51",
        headers=headers,
    ).status_code == 422


# ---------- 설정 변경 동시성 ----------

def test_concurrent_subscription_change_conflict(env):

    from app.schemas import ReportEmailSettingsIn
    from app.services import report_email_preferences

    client, store, sender, _ = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    stale_guardian = store.get_guardian(
        guardian_id
    )

    # 첫 번째 요청에서 설정 변경
    report_email_preferences.update_settings(
        store,
        stale_guardian,
        child_id,
        ReportEmailSettingsIn(
            enabled=True,
            frequency="weekly",
        ),
    )

    # 변경 이전 상태를 읽은 다른 요청은 충돌 처리
    with pytest.raises(
        report_email_preferences.ReportEmailSettingsConflict
    ):
        report_email_preferences.update_settings(
            store,
            stale_guardian,
            child_id,
            ReportEmailSettingsIn(
                enabled=False,
                frequency="monthly",
            ),
        )

    current = client.get(
        settings_path(child_id),
        headers=headers,
    ).json()

    assert current["enabled"] is True

    assert current["frequency"] == "weekly"


# ---------- 발송 성공 후 이력 저장 장애 ----------

def test_history_failure_does_not_change_smtp_success(
    env,
    monkeypatch,
):

    client, store, sender, _ = env

    headers, child_id, _ = create_family(
        client,
        store,
    )

    def fail(*args, **kwargs):
        raise RuntimeError(
            "Simulated history database failure"
        )

    monkeypatch.setattr(
        report_email,
        "finish_send",
        fail,
    )

    response = send(
        client,
        child_id,
        headers,
    )

    # 실제 SMTP 호출은 성공했으므로 성공 응답 유지
    assert response.status_code == 200

    sender.assert_called_once()

    items = client.get(
        history_path(child_id),
        headers=headers,
    ).json()["items"]

    # 최종 발송 이력은 확정되지 않은 상태
    assert len(items) == 1

    assert items[0]["status"] == "pending"
