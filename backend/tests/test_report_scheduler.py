
"""주간·월간 정기 학습 리포트 자동 발송 테스트."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest

from app.deps import KST
from app.services import email, report_email, report_scheduler

from .test_report_email import (
    env,
    create_family,
    send,
)
from .test_report_email_preferences import update_settings


MONDAY = datetime(
    2026, 11, 30, 9, 0,
    tzinfo=KST,
)


def subscribe(
    env,
    frequency="weekly",
    address="parent@example.com",
):

    client, store, sender, clock = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
        address=address,
    )

    response = update_settings(
        client,
        child_id,
        headers,
        enabled=True,
        frequency=frequency,
    )

    assert response.status_code == 200

    return headers, child_id, guardian_id


def run(store, now=MONDAY):

    return report_scheduler.run_due(
        store,
        now,
        dry_run=False,
    )


# ---------- 발송 대상 및 dry-run ----------

def test_subscriber_query_and_dry_run(env):

    client, store, sender, clock = env

    _, _, guardian_id = subscribe(env)

    create_family(
        client,
        store,
        address="disabled@example.com",
    )

    assert store.list_report_subscriber_ids() == [
        guardian_id
    ]

    result = report_scheduler.run_due(
        store,
        MONDAY,
    )

    assert result["would_send"] == 1

    assert result["sent"] == 0

    sender.assert_not_called()

    guardian = store.get_guardian(guardian_id)

    assert not guardian.get("report_email_history")

    assert not guardian.get("report_email_auto_claims")


# ---------- 주간 발송 및 기간 중복 방지 ----------

def test_weekly_schedule_and_deduplication(env):

    client, store, sender, clock = env

    _, child_id, guardian_id = subscribe(env)

    early = MONDAY.replace(hour=8)

    assert run(store, early)["sent"] == 0

    # UTC 00:00은 한국 시간 09:00
    utc_now = MONDAY.astimezone(timezone.utc)

    result = run(store, utc_now)

    assert result["sent"] == 1

    sender.assert_called_once()

    guardian = store.get_guardian(guardian_id)

    record = guardian["report_email_history"][0]

    assert record["source"] == "automatic"

    assert record["status"] == "sent"

    assert record["from_day"] == "2026-11-23"

    assert record["to_day"] == "2026-11-29"

    assert guardian["report_email_auto_claims"][
        f"{child_id}:weekly"
    ] == "2026-11-29"

    # 발송 이력이 제거되어도 기간 중복 방지가 유지된다.
    assert store.update_guardian_if(
        guardian_id,
        {
            "report_email_history":
                guardian["report_email_history"],
        },
        {"report_email_history": []},
    )

    clock[0] += 60

    assert run(store)["sent"] == 0

    sender.assert_called_once()

    # 다음 주에는 새 리포트를 발송할 수 있다.
    next_monday = datetime(
        2026, 12, 7, 9,
        tzinfo=KST,
    )

    assert run(
        store,
        next_monday,
    )["sent"] == 1

    assert sender.call_count == 2


# ---------- 월간 발송 및 윤년 처리 ----------

def test_monthly_schedule_and_leap_year(env):

    client, store, sender, clock = env

    _, _, guardian_id = subscribe(
        env,
        frequency="monthly",
    )

    # 월요일이라도 월간 발송 날짜가 아니면 생략
    assert run(store)["sent"] == 0

    first_of_march = datetime(
        2028, 3, 1, 9,
        tzinfo=KST,
    )

    assert run(
        store,
        first_of_march,
    )["sent"] == 1

    record = store.get_guardian(
        guardian_id
    )["report_email_history"][0]

    assert record["from_day"] == "2028-02-01"

    assert record["to_day"] == "2028-02-29"


# ---------- 발송 권한 재검증 ----------

@pytest.mark.parametrize(
    "invalid_state",
    [
        "unverified",
        "no_consent",
        "deleted_child",
    ],
)
def test_invalid_subscription_is_skipped(
    env,
    invalid_state,
):

    client, store, sender, clock = env

    _, child_id, guardian_id = subscribe(env)

    guardian = store.get_guardian(guardian_id)

    if invalid_state == "unverified":

        assert store.update_guardian_if(
            guardian_id,
            {
                "email_verified_at":
                    guardian.get("email_verified_at"),
            },
            {"email_verified_at": None},
        )

    elif invalid_state == "no_consent":

        assert store.update_guardian_if(
            guardian_id,
            {
                "consent_records":
                    guardian.get("consent_records"),
            },
            {"consent_records": []},
        )

    else:
        store.delete_child(
            guardian_id,
            child_id,
        )

    result = run(store)

    assert result["sent"] == 0

    assert result["skipped"] == 1

    sender.assert_not_called()


# ---------- 기존 수동 발송과 호환 ----------


def test_successful_manual_send_suppresses_auto_period(env):

    client, store, sender, clock = env

    headers, child_id, guardian_id = subscribe(env)

    # 동일 기간의 수동 이메일 발송
    assert send(
        client,
        child_id,
        headers,
    ).status_code == 200

    assert sender.call_count == 1

    # 공통 발송 제한 시간 내에는 자동 발송 생략
    assert run(store)["sent"] == 0

    guardian = store.get_guardian(guardian_id)

    assert not guardian.get("report_email_auto_claims")

    clock[0] += 60

    # 제한 시간이 지나더라도 동일 기간의 수동 발송이
    # 성공했다면 자동 이메일을 중복 발송하지 않는다.
    result = run(store)

    assert result["sent"] == 0

    assert result["skipped"] == 1

    # SMTP 호출은 최초 수동 발송 1회만 발생
    assert sender.call_count == 1

    guardian = store.get_guardian(guardian_id)

    # 불필요한 자동 발송 예약이 생성되지 않아야 한다.
    assert not guardian.get("report_email_auto_claims")

    history = guardian.get("report_email_history") or []

    assert len(history) == 1

    assert history[0]["source"] == "manual"

    assert history[0]["status"] == "sent"



# ---------- 발송 실패 및 자동 재발송 방지 ----------

def test_failed_auto_delivery_is_not_retried(env):

    client, store, sender, clock = env

    _, _, guardian_id = subscribe(env)

    sender.side_effect = email.EmailDeliveryError(
        "Simulated SMTP failure"
    )

    result = run(store)

    assert result["failed"] == 1

    history = store.get_guardian(
        guardian_id
    )["report_email_history"]

    assert history[0]["status"] == "failed"

    sender.side_effect = None

    clock[0] += 60

    assert run(store)["sent"] == 0

    sender.assert_called_once()


# ---------- 발송 결과 미확정 상태 ----------

def test_pending_history_does_not_duplicate_email(
    env,
    monkeypatch,
):

    client, store, sender, clock = env

    _, _, guardian_id = subscribe(env)

    def fail(*args, **kwargs):
        raise RuntimeError(
            "Simulated history update failure"
        )

    monkeypatch.setattr(
        report_email,
        "finish_send",
        fail,
    )

    result = run(store)

    assert result["pending"] == 1

    sender.assert_called_once()

    history = store.get_guardian(
        guardian_id
    )["report_email_history"]

    assert history[0]["status"] == "pending"

    clock[0] += 60

    assert run(store)["sent"] == 0

    sender.assert_called_once()


# ---------- 여러 스케줄러 동시 실행 ----------

def test_concurrent_schedulers_send_once(env):

    client, store, sender, clock = env

    _, _, guardian_id = subscribe(env)

    def execute(_):
        return run(store)

    with ThreadPoolExecutor(max_workers=8) as pool:

        results = list(
            pool.map(execute, range(8))
        )

    assert sum(
        result["sent"]
        for result in results
    ) == 1

    sender.assert_called_once()

    history = store.get_guardian(
        guardian_id
    )["report_email_history"]

    assert len(history) == 1

    assert history[0]["status"] == "sent"


# ---------- 발송 직전 수신 중단 ----------

def test_opt_out_before_smtp_prevents_delivery(
    env,
    monkeypatch,
):

    client, store, sender, clock = env

    _, _, guardian_id = subscribe(env)

    original = report_email.build_email

    def build_then_disable(*args, **kwargs):

        result = original(
            *args,
            **kwargs,
        )

        guardian = store.get_guardian(
            guardian_id
        )

        settings = guardian["report_email_settings"]

        assert store.update_guardian_if(
            guardian_id,
            {"report_email_settings": settings},
            {
                "report_email_settings": {
                    **settings,
                    "enabled": False,
                }
            },
        )

        return result

    monkeypatch.setattr(
        report_email,
        "build_email",
        build_then_disable,
    )

    result = run(store)

    assert result["sent"] == 0

    assert result["failed"] == 1

    sender.assert_not_called()


# ---------- SMTP 비활성화 ----------

def test_scheduler_requires_smtp_for_real_delivery(
    env,
    monkeypatch,
):

    client, store, sender, clock = env

    subscribe(env)

    monkeypatch.setattr(
        email,
        "enabled",
        lambda: False,
    )

    # dry-run은 SMTP 설정 없이도 가능
    assert report_scheduler.run_due(
        store,
        MONDAY,
    )["would_send"] == 1

    with pytest.raises(
        RuntimeError,
        match="SMTP",
    ):
        run(store)

    sender.assert_not_called()
