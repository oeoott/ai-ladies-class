
"""수동·자동 학습 리포트 발송 안정성 통합 테스트."""

from datetime import date, datetime, timezone
from unittest.mock import Mock

import pytest

from app.services import email, report_email

from app.services.child_lifecycle import mark_child_deleting
from app.services.report_scheduler import run_due

from .test_placement_history import env
from .test_report_email import create_family
from .test_consent_withdrawal import accept, withdraw


START = date(2026, 11, 23)
END = date(2026, 11, 29)

# 월요일 오전 9시 KST
NOW = datetime(
    2026, 11, 30, 0, 0,
    tzinfo=timezone.utc,
)


# ---------- 공통 헬퍼 ----------

def setup_delivery(env, monkeypatch):

    client, store = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    sender = Mock()

    monkeypatch.setattr(
        email,
        "enabled",
        lambda: True,
    )

    monkeypatch.setattr(
        email,
        "send_email",
        sender,
    )

    clock = [1800000000]

    monkeypatch.setattr(
        report_email,
        "_now",
        lambda: clock[0],
    )

    return (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    )


def send_manual(client, headers, child_id):

    return client.post(
        f"/children/{child_id}/report/email",
        headers=headers,
        json={
            "from_day": START.isoformat(),
            "to_day": END.isoformat(),
        },
    )


def subscribe(
    client,
    headers,
    child_id,
    enabled=True,
    frequency="weekly",
):

    response = client.put(
        f"/children/{child_id}/report/email/settings",
        headers=headers,
        json={
            "enabled": enabled,
            "frequency": frequency,
        },
    )

    assert response.status_code == 200, response.text

    return response.json()


def history(store, guardian_id):

    guardian = store.get_guardian(
        guardian_id
    )

    return guardian.get(
        "report_email_history"
    ) or []


# ---------- 1. 수동 리포트 생성 중 개인정보 철회 ----------

def test_manual_delivery_blocked_during_withdrawal(
    env,
    monkeypatch,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    original = report_email.build_email

    def build_and_withdraw(*args, **kwargs):

        result = original(*args, **kwargs)

        assert withdraw(
            client,
            headers,
        ).status_code == 200

        return result

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_and_withdraw,
    )

    response = send_manual(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 403

    assert response.json()["detail"]["code"] == (
        "GENERAL_CONSENT_REQUIRED"
    )

    sender.assert_not_called()

    records = history(store, guardian_id)

    assert len(records) == 1

    assert records[0]["source"] == "manual"

    assert records[0]["status"] == "failed"

    assert records[0]["finished_at"] is not None


# ---------- 2. 철회 및 재동의로 이전 발송 요청 무효화 ----------

def test_manual_delivery_blocked_after_reconsent(
    env,
    monkeypatch,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    original = report_email.build_email

    def build_and_reconsent(*args, **kwargs):

        result = original(*args, **kwargs)

        assert withdraw(
            client,
            headers,
        ).status_code == 200

        assert accept(
            client,
            headers,
        ).status_code == 200

        return result

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_and_reconsent,
    )

    response = send_manual(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 409

    assert response.json()["detail"]["code"] == (
        "CONSENT_CHANGED"
    )

    sender.assert_not_called()

    assert history(
        store,
        guardian_id,
    )[0]["status"] == "failed"

    # 최신 동의 상태에서 시작한 새로운 요청은 허용
    monkeypatch.setattr(
        report_email,
        "build_email",
        original,
    )

    clock[0] += 60

    response = send_manual(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 200

    sender.assert_called_once()

    records = history(store, guardian_id)

    assert records[0]["status"] == "sent"

    assert records[1]["status"] == "failed"


# ---------- 3. 리포트 생성 중 인증 버전 변경 ----------

def test_manual_delivery_blocked_after_auth_change(
    env,
    monkeypatch,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    original = report_email.build_email

    def build_and_change_auth(*args, **kwargs):

        result = original(*args, **kwargs)

        guardian = store.get_guardian(
            guardian_id
        )

        previous = guardian.get("auth_version")

        assert store.update_guardian_if(
            guardian_id,
            expected={
                "auth_version": previous,
            },
            changes={
                "auth_version": (
                    guardian.get("auth_version", 0) + 1
                ),
            },
        )

        return result

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_and_change_auth,
    )

    response = send_manual(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 401

    assert response.json()["detail"]["code"] == (
        "AUTH_VERSION_CHANGED"
    )

    sender.assert_not_called()

    assert history(
        store,
        guardian_id,
    )[0]["status"] == "failed"

    # 이전 JWT도 사용할 수 없음
    assert client.get(
        "/me",
        headers=headers,
    ).status_code == 401


# ---------- 4. 리포트 생성 중 아동 삭제 시작 ----------

@pytest.mark.parametrize(
    "source",
    ["manual", "automatic"],
)
def test_delivery_blocked_during_child_deletion(
    env,
    monkeypatch,
    source,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    if source == "automatic":

        subscribe(
            client,
            headers,
            child_id,
        )

    original = report_email.build_email

    def build_and_delete(*args, **kwargs):

        result = original(*args, **kwargs)

        mark_child_deleting(
            store,
            guardian_id,
            child_id,
        )

        return result

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_and_delete,
    )

    if source == "manual":

        response = send_manual(
            client,
            headers,
            child_id,
        )

        assert response.status_code == 409

        assert response.json()["detail"]["code"] == (
            "CHILD_DELETION_IN_PROGRESS"
        )

    else:

        result = run_due(
            store,
            now=NOW,
            dry_run=False,
        )

        assert result["sent"] == 0

        assert result["failed"] == 1

    sender.assert_not_called()

    records = history(store, guardian_id)

    assert len(records) == 1

    assert records[0]["source"] == source

    assert records[0]["status"] == "failed"


# ---------- 5. 자동 이메일 생성 중 구독 해제 ----------

def test_automatic_delivery_blocked_after_unsubscribe(
    env,
    monkeypatch,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    subscribe(
        client,
        headers,
        child_id,
    )

    original = report_email.build_email

    def build_and_unsubscribe(*args, **kwargs):

        result = original(*args, **kwargs)

        subscribe(
            client,
            headers,
            child_id,
            enabled=False,
        )

        return result

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_and_unsubscribe,
    )

    result = run_due(
        store,
        now=NOW,
        dry_run=False,
    )

    assert result["sent"] == 0

    assert result["failed"] == 1

    sender.assert_not_called()

    records = history(store, guardian_id)

    assert records[0]["status"] == "failed"

    # 이후 스케줄러가 재실행되어도 발송하지 않음
    clock[0] += 60

    result = run_due(
        store,
        now=NOW,
        dry_run=False,
    )

    assert result["sent"] == 0

    sender.assert_not_called()

    assert len(
        history(store, guardian_id)
    ) == 1


# ---------- 6. 자동 이메일 생성 중 개인정보 철회 ----------

def test_automatic_delivery_blocked_after_withdrawal(
    env,
    monkeypatch,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    subscribe(
        client,
        headers,
        child_id,
    )

    original = report_email.build_email

    def build_and_withdraw(*args, **kwargs):

        result = original(*args, **kwargs)

        assert withdraw(
            client,
            headers,
        ).status_code == 200

        return result

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_and_withdraw,
    )

    result = run_due(
        store,
        now=NOW,
        dry_run=False,
    )

    assert result["failed"] == 1

    assert result["sent"] == 0

    sender.assert_not_called()

    assert history(
        store,
        guardian_id,
    )[0]["status"] == "failed"


# ---------- 7. 수동 발송 준비 중 자동 스케줄 실행 ----------

def test_scheduler_does_not_duplicate_inflight_manual(
    env,
    monkeypatch,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    subscribe(
        client,
        headers,
        child_id,
    )

    original = report_email.build_email

    def build_and_run_scheduler(*args, **kwargs):

        # 수동 이메일 준비에 60초 이상 걸린 상황
        clock[0] += 61

        result = run_due(
            store,
            now=NOW,
            dry_run=False,
        )

        assert result["sent"] == 0

        assert result["skipped"] == 1

        sender.assert_not_called()

        return original(*args, **kwargs)

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_and_run_scheduler,
    )

    response = send_manual(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 200

    sender.assert_called_once()

    # 수동 발송이 성공한 이후에도
    # 같은 기간 자동 발송은 생략
    monkeypatch.setattr(
        report_email,
        "build_email",
        original,
    )

    clock[0] += 60

    result = run_due(
        store,
        now=NOW,
        dry_run=False,
    )

    assert result["sent"] == 0

    assert result["skipped"] == 1

    sender.assert_called_once()

    records = history(store, guardian_id)

    assert len(records) == 1

    assert records[0]["source"] == "manual"

    assert records[0]["status"] == "sent"


# ---------- 8. SMTP 성공 후 이력 저장 실패 ----------

def test_successful_delivery_with_pending_history(
    env,
    monkeypatch,
):

    client, store = env

    (
        headers,
        child_id,
        guardian_id,
        sender,
        clock,
    ) = setup_delivery(env, monkeypatch)

    subscribe(
        client,
        headers,
        child_id,
    )

    original = report_email.finish_send

    # SMTP는 성공하지만 최종 이력 저장은 실패
    monkeypatch.setattr(
        report_email,
        "finish_send",
        lambda *args, **kwargs: False,
    )

    response = send_manual(
        client,
        headers,
        child_id,
    )

    # 이메일 자체는 성공했으므로 200 응답 유지
    assert response.status_code == 200

    sender.assert_called_once()

    records = history(store, guardian_id)

    assert len(records) == 1

    assert records[0]["status"] == "pending"

    # 최종 이력 저장 서비스 복구
    monkeypatch.setattr(
        report_email,
        "finish_send",
        original,
    )

    clock[0] += 61

    # 결과가 불확실한 같은 기간은 재발송 제한
    response = send_manual(
        client,
        headers,
        child_id,
    )

    assert response.status_code == 409

    assert response.json()["detail"]["code"] == (
        "REPORT_EMAIL_IN_FLIGHT"
    )

    # 자동 발송 역시 동일 기간 재발송 금지
    result = run_due(
        store,
        now=NOW,
        dry_run=False,
    )

    assert result["sent"] == 0

    assert result["skipped"] == 1

    sender.assert_called_once()

    assert len(
        history(store, guardian_id)
    ) == 1
