
"""수동 및 자동 리포트 이메일 발송 충돌 테스트."""

from datetime import date, datetime, timezone
from unittest.mock import Mock

import pytest

from app.services import email, report_email

from app.services.report_scheduler import run_due

from .test_placement_history import env
from .test_report_email import create_family


START = date(2026, 11, 23)
END = date(2026, 11, 29)

OTHER_START = date(2026, 11, 16)
OTHER_END = date(2026, 11, 22)


# ---------- 공통 헬퍼 ----------

def setup_family(env, monkeypatch):

    client, store = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    response = client.put(
        f"/children/{child_id}/report/email/settings",
        headers=headers,
        json={
            "enabled": True,
            "frequency": "weekly",
        },
    )

    assert response.status_code == 200, response.text

    clock = [1800000000]

    monkeypatch.setattr(
        report_email,
        "_now",
        lambda: clock[0],
    )

    return headers, child_id, guardian_id, clock


def reserve(
    store,
    guardian_id,
    child_id,
    source="manual",
    start=START,
    end=END,
):

    guardian = store.get_guardian(
        guardian_id
    )

    return report_email.reserve_send(
        store=store,
        guardian=guardian,
        child_id=child_id,
        start=start,
        end=end,
        source=source,
        frequency=(
            "weekly"
            if source == "automatic"
            else None
        ),
    )


def history(store, guardian_id):

    guardian = store.get_guardian(
        guardian_id
    )

    return guardian.get(
        "report_email_history"
    ) or []


# ---------- 1. 수동 발송 중 추가 발송 제한 ----------

def test_pending_manual_blocks_additional_sends(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id, clock = setup_family(
        env,
        monkeypatch,
    )

    reserve(
        store,
        guardian_id,
        child_id,
    )

    # 기존 60초 제한이 지난 이후
    clock[0] += 61

    for source in ("manual", "automatic"):

        with pytest.raises(
            report_email.ReportEmailInFlight
        ):

            reserve(
                store,
                guardian_id,
                child_id,
                source=source,
            )

    records = history(
        store,
        guardian_id,
    )

    assert len(records) == 1

    assert records[0]["status"] == "pending"


# ---------- 2. 자동 발송 중 수동 API 요청 제한 ----------

def test_pending_automatic_blocks_manual_api(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id, clock = setup_family(
        env,
        monkeypatch,
    )

    reserve(
        store,
        guardian_id,
        child_id,
        source="automatic",
    )

    clock[0] += 61

    send_email = Mock()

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

    response = client.post(
        f"/children/{child_id}/report/email",
        headers=headers,
        json={
            "from_day": START.isoformat(),
            "to_day": END.isoformat(),
        },
    )

    assert response.status_code == 409

    assert response.json()["detail"]["code"] == (
        "REPORT_EMAIL_IN_FLIGHT"
    )

    send_email.assert_not_called()

    assert len(
        history(store, guardian_id)
    ) == 1


# ---------- 3. 수동 발송 성공 후 자동 발송 생략 ----------

def test_successful_manual_suppresses_automatic(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id, clock = setup_family(
        env,
        monkeypatch,
    )

    request_id = reserve(
        store,
        guardian_id,
        child_id,
    )

    assert report_email.finish_send(
        store,
        guardian_id,
        request_id,
        "sent",
    )

    clock[0] += 61

    with pytest.raises(
        report_email.ReportEmailAlreadyClaimed
    ):

        reserve(
            store,
            guardian_id,
            child_id,
            source="automatic",
        )

    send_email = Mock()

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

    # 월요일 오전 9시 KST
    now = datetime(
        2026, 11, 30, 0, 0,
        tzinfo=timezone.utc,
    )

    stats = run_due(
        store,
        now=now,
        dry_run=True,
    )

    assert stats["would_send"] == 0

    assert stats["skipped"] == 1

    stats = run_due(
        store,
        now=now,
        dry_run=False,
    )

    assert stats["sent"] == 0

    assert stats["skipped"] == 1

    send_email.assert_not_called()

    assert len(
        history(store, guardian_id)
    ) == 1


# ---------- 4. 수동 발송 실패 이후 자동 발송 허용 ----------

def test_failed_manual_allows_automatic(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id, clock = setup_family(
        env,
        monkeypatch,
    )

    first = reserve(
        store,
        guardian_id,
        child_id,
    )

    assert report_email.finish_send(
        store,
        guardian_id,
        first,
        "failed",
    )

    clock[0] += 61

    second = reserve(
        store,
        guardian_id,
        child_id,
        source="automatic",
    )

    assert second != first

    records = history(
        store,
        guardian_id,
    )

    assert len(records) == 2

    assert records[0]["status"] == "pending"

    assert records[1]["status"] == "failed"


# ---------- 5. 자동 발송 성공 후 의도적 수동 재발송 ----------

def test_successful_automatic_allows_manual_resend(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id, clock = setup_family(
        env,
        monkeypatch,
    )

    first = reserve(
        store,
        guardian_id,
        child_id,
        source="automatic",
    )

    assert report_email.finish_send(
        store,
        guardian_id,
        first,
        "sent",
    )

    clock[0] += 61

    second = reserve(
        store,
        guardian_id,
        child_id,
        source="manual",
    )

    assert second != first

    assert len(
        history(store, guardian_id)
    ) == 2


# ---------- 6. 오래된 pending 이력 처리 ----------

def test_old_pending_does_not_block_other_period_forever(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id, clock = setup_family(
        env,
        monkeypatch,
    )

    first = reserve(
        store,
        guardian_id,
        child_id,
    )

    clock[0] += 61

    # 다른 기간도 기존 발송 진행 중에는 제한
    with pytest.raises(
        report_email.ReportEmailInFlight
    ):

        reserve(
            store,
            guardian_id,
            child_id,
            start=OTHER_START,
            end=OTHER_END,
        )

    clock[0] += (
        report_email.PENDING_GRACE_SECONDS
    )

    # 동일 기간은 결과가 불확실하므로
    # 시간이 지나도 재발송하지 않는다.
    with pytest.raises(
        report_email.ReportEmailInFlight
    ):

        reserve(
            store,
            guardian_id,
            child_id,
        )

    # 다른 기간은 새로운 발송 허용
    second = reserve(
        store,
        guardian_id,
        child_id,
        start=OTHER_START,
        end=OTHER_END,
    )

    assert first != second

    records = history(
        store,
        guardian_id,
    )

    assert len(records) == 2

    # 기존 pending을 임의로 failed 처리하지 않음
    assert records[1]["status"] == "pending"


# ---------- 7. 동시 발송 예약 CAS 충돌 ----------

def test_stale_guardian_cannot_reserve_second_delivery(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id, clock = setup_family(
        env,
        monkeypatch,
    )

    stale_guardian = store.get_guardian(
        guardian_id
    )

    first = reserve(
        store,
        guardian_id,
        child_id,
    )

    # 다른 요청이 이전 보호자 정보를 이용해
    # 동시에 발송 예약을 시도한 상황
    with pytest.raises(
        report_email.ReportEmailConflict
    ):

        report_email.reserve_send(
            store=store,
            guardian=stale_guardian,
            child_id=child_id,
            start=START,
            end=END,
            source="automatic",
            frequency="weekly",
        )

    records = history(
        store,
        guardian_id,
    )

    assert len(records) == 1

    assert records[0]["id"] == first
