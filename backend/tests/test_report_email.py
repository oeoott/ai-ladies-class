
"""보호자 학습 리포트 이메일 발송 테스트."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import MagicMock

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services import consent, email, report_email
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


SECRET = "test-secret-0123456789-abcdefghijklmnop"

START = date(2026, 11, 23)
END = date(2026, 11, 29)

BODY = {
    "from_day": START.isoformat(),
    "to_day": END.isoformat(),
}


# ---------- 테스트 환경 ----------

@pytest.fixture(params=["memory", "cosmos"])
def env(request, monkeypatch):

    store = (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )

    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(
            jwt_secret=SECRET,
            email_verification_required=False,
        ),
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: store},
    )

    # 실제 SMTP 호출 방지
    sender = MagicMock()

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

    # 발송 제한 시간 제어
    clock = [1_000_000]

    monkeypatch.setattr(
        report_email,
        "_now",
        lambda: clock[0],
    )

    with TestClient(app) as client:
        yield client, store, sender, clock


def create_family(
    client,
    store,
    address="parent@example.com",
    verified=True,
    consented=True,
):
    response = client.post(
        "/auth/signup",
        json={
            "email": address,
            "password": "TestPassword123!",
        },
    )

    assert response.status_code == 201

    data = response.json()

    guardian_id = data["guardian"]["id"]

    headers = {
        "Authorization": f"Bearer {data['token']}",
    }

    # 이메일 인증 완료 상태를 테스트용으로 설정
    if verified:
        assert store.update_guardian_if(
            guardian_id,
            {"email_verified_at": None},
            {"email_verified_at": 999_999},
        )

    # 기존 개인정보 동의 API 사용
    if consented:
        response = client.post(
            "/auth/consent",
            headers=headers,
            json={
                "version": consent.CURRENT_VERSION,
                "accepted": True,
            },
        )

        assert response.status_code == 200

    response = client.post(
        "/children",
        headers=headers,
        json={
            "nickname": "하늘",
            "character": "rabbit",
        },
    )

    assert response.status_code == 201

    child_id = response.json()["id"]

    return headers, child_id, guardian_id


def send(
    client,
    child_id,
    headers=None,
    body=None,
):
    return client.post(
        f"/children/{child_id}/report/email",
        headers=headers,
        json=BODY if body is None else body,
    )


# ---------- 정상 이메일 발송 ----------

def test_report_email_sent_to_guardian(env):

    client, store, sender, clock = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    walk = store.create_walk(
        child_id=child_id,
        topic_id="joy",
        level="basic",
        day=START,
        review=False,
    )

    walk.status = "completed"

    store.save_walk(walk)

    store.add_attempt(
        walk,
        "emotion",
        correct=True,
        used_hint=False,
        selected=["PRIVATE_SELECTED_WORD"],
    )

    conv = store.create_conversation(walk)

    conv["turn"] = 1

    conv["turns"] = [
        {
            "said": "PRIVATE_CHILD_MESSAGE",
            "reply": "PRIVATE_AI_REPLY",
            "input_mode": "picture",
            "resolved_by": "button",
        }
    ]

    store.save_conversation(conv)

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    assert response.json()["status"] == "sent"

    sender.assert_called_once()

    sent = sender.call_args.kwargs

    assert sent["recipient"] == "parent@example.com"

    assert "[마음숲]" in sent["subject"]

    assert START.isoformat() in sent["subject"]

    assert "[학습 참여]" in sent["body"]
    assert "[감정 탐색]" in sent["body"]
    assert "[이전 기간 비교]" in sent["body"]

    assert "정답률은 100%" in sent["body"]

    # 아동의 응답 원문 및 대화 원문은 제외
    assert "PRIVATE_SELECTED_WORD" not in sent["body"]
    assert "PRIVATE_CHILD_MESSAGE" not in sent["body"]
    assert "PRIVATE_AI_REPLY" not in sent["body"]

    assert "임상적 상태" in sent["body"]

    assert (
        store.get_guardian(guardian_id)[
            "report_email_requested_at"
        ]
        == clock[0]
    )


# ---------- 접근 권한 ----------

def test_report_email_requires_owner(env):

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

    assert send(
        client,
        child_id,
    ).status_code == 401

    assert send(
        client,
        child_id,
        other,
    ).status_code == 403

    sender.assert_not_called()


def test_unverified_guardian_cannot_send(env):

    client, store, sender, _ = env

    headers, child_id, _ = create_family(
        client,
        store,
        verified=False,
    )

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 403

    assert "이메일 인증" in response.json()["detail"]

    sender.assert_not_called()


def test_guardian_consent_is_required(env):

    client, store, sender, _ = env

    headers, child_id, _ = create_family(
        client,
        store,
        consented=False,
    )

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 403

    assert "동의" in response.json()["detail"]

    sender.assert_not_called()


# ---------- 잘못된 요청 ----------

@pytest.mark.parametrize(
    "body",
    [
        {
            **BODY,
            "recipient": "other@example.com",
        },
        {
            "from_day": "2026-11-29",
            "to_day": "2026-11-23",
        },
        {
            "from_day": "2025-01-01",
            "to_day": "2026-11-30",
        },
        {
            "from_day": "0001-01-01",
            "to_day": "0001-01-05",
        },
    ],
)
def test_invalid_email_request(env, body):

    client, store, sender, _ = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    response = send(
        client,
        child_id,
        headers,
        body,
    )

    assert response.status_code == 422

    sender.assert_not_called()

    assert store.get_guardian(
        guardian_id
    ).get("report_email_requested_at") is None


# ---------- SMTP 장애 ----------

def test_smtp_unavailable(env, monkeypatch):

    client, store, sender, _ = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    monkeypatch.setattr(
        email,
        "enabled",
        lambda: False,
    )

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 503

    sender.assert_not_called()

    assert store.get_guardian(
        guardian_id
    ).get("report_email_requested_at") is None


def test_email_delivery_failure_and_retry(env):

    client, store, sender, clock = env

    headers, child_id, _ = create_family(
        client,
        store,
    )

    sender.side_effect = email.EmailDeliveryError(
        "Simulated SMTP failure"
    )

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 503

    # 실패했더라도 반복 요청 제한은 유지
    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 429

    assert sender.call_count == 1

    # SMTP 복구 및 제한 시간 경과
    sender.side_effect = None

    clock[0] += 60

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    assert sender.call_count == 2


# ---------- 반복 발송 제한 ----------

def test_report_email_cooldown(env):

    client, store, sender, clock = env

    headers, child_id, _ = create_family(
        client,
        store,
    )

    assert send(
        client,
        child_id,
        headers,
    ).status_code == 200

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 429

    assert response.headers["Retry-After"] == "60"

    clock[0] += 30

    response = send(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 429

    assert response.headers["Retry-After"] == "30"

    clock[0] += 30

    assert send(
        client,
        child_id,
        headers,
    ).status_code == 200

    assert sender.call_count == 2


def test_cooldown_is_isolated_by_guardian(env):

    client, store, sender, _ = env

    first, first_child, _ = create_family(
        client,
        store,
        address="first@example.com",
    )

    second, second_child, _ = create_family(
        client,
        store,
        address="second@example.com",
    )

    assert send(
        client,
        first_child,
        first,
    ).status_code == 200

    assert send(
        client,
        second_child,
        second,
    ).status_code == 200

    assert sender.call_count == 2

    recipients = {
        call.kwargs["recipient"]
        for call in sender.call_args_list
    }

    assert recipients == {
        "first@example.com",
        "second@example.com",
    }


# ---------- 동시 발송 요청 ----------


def test_concurrent_report_email_reservations(env):

    client, store, sender, _ = env

    _, child_id, guardian_id = create_family(
        client,
        store,
    )

    guardian = store.get_guardian(
        guardian_id
    )

    def reserve(_):

        try:
            report_email.reserve_send(
                store=store,
                guardian=guardian,
                child_id=child_id,
                start=START,
                end=END,
            )

            return True

        except (
            report_email.ReportEmailConflict,
            report_email.ReportEmailCooldown,
        ):
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:

        results = list(
            pool.map(reserve, range(8))
        )

    assert results.count(True) == 1

    assert results.count(False) == 7

    # 동시 요청에서도 발송 이력은 하나만 생성된다.
    latest = store.get_guardian(
        guardian_id
    )

    history = latest["report_email_history"]

    assert len(history) == 1

    assert history[0]["status"] == "pending"

