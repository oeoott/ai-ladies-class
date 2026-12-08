
"""보호자 동의 기록 및 버전 관리 테스트."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services import consent
from app.store import MemoryStore, get_store
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


SECRET = "test-secret-0123456789-abcdefghijklmnop"
EMAIL = "parent@example.com"
PASSWORD = "TestPassword123!"


@pytest.fixture(params=["memory", "cosmos"])
def env(request, monkeypatch):
    db = (
        MemoryStore()
        if request.param == "memory"
        else CosmosStore(FakeDatabase())
    )

    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(jwt_secret=SECRET),
    )

    monkeypatch.setattr(
        app,
        "dependency_overrides",
        {get_store: lambda: db},
    )

    with TestClient(app) as client:
        yield client, db


def signup(client, email=EMAIL):
    response = client.post(
        "/auth/signup",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201

    token = response.json()["token"]

    return {
        "Authorization": f"Bearer {token}",
    }


def agree(
    client,
    headers,
    version=None,
    accepted=True,
):
    return client.post(
        "/auth/consent",
        headers=headers,
        json={
            "version": (
                consent.CURRENT_VERSION
                if version is None
                else version
            ),
            "accepted": accepted,
        },
    )


def test_consent_requires_login(env):
    client, db = env

    assert client.get(
        "/auth/consent"
    ).status_code == 401

    assert agree(
        client,
        {},
    ).status_code == 401


def test_initial_consent_status(env):
    client, db = env

    headers = signup(client)

    response = client.get(
        "/auth/consent",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "version": consent.CURRENT_VERSION,
        "accepted": False,
        "accepted_at": None,
        "required": False,
        "items": None,  # 항목별 동의 (동의하기 전에는 없음)
    }


def test_consent_is_saved_and_idempotent(env):
    client, db = env

    headers = signup(client)

    first = agree(client, headers)

    assert first.status_code == 200

    assert first.json()["accepted"] is True
    assert first.json()["accepted_at"] is not None

    guardian = db.get_guardian_by_email(EMAIL)

    assert len(
        guardian["consent_records"]
    ) == 1

    # 같은 동의 요청을 반복해도
    # 최초 동의 시각을 유지한다.
    second = agree(client, headers)

    assert second.status_code == 200
    assert first.json() == second.json()

    guardian = db.get_guardian_by_email(EMAIL)

    assert len(
        guardian["consent_records"]
    ) == 1

    assert client.get(
        "/auth/consent",
        headers=headers,
    ).json() == first.json()


def test_explicit_consent_is_required(env):
    client, db = env

    headers = signup(client)

    assert agree(
        client,
        headers,
        accepted=False,
    ).status_code == 400

    # 문자열 "true"는 명시적인 Boolean 값이 아니다.
    assert agree(
        client,
        headers,
        accepted="true",
    ).status_code == 422

    guardian = db.get_guardian_by_email(EMAIL)

    assert not guardian.get("consent_records")


def test_old_version_is_rejected(env):
    client, db = env

    headers = signup(client)

    response = agree(
        client,
        headers,
        version="old-version",
    )

    assert response.status_code == 409

    guardian = db.get_guardian_by_email(EMAIL)

    assert not guardian.get("consent_records")


def test_new_version_preserves_previous_history(
    env,
    monkeypatch,
):
    client, db = env

    headers = signup(client)

    old_version = consent.CURRENT_VERSION

    assert agree(
        client,
        headers,
    ).status_code == 200

    # 개인정보 동의 문서 개정 상황 재현
    monkeypatch.setattr(
        consent,
        "CURRENT_VERSION",
        "draft-v2",
    )

    response = client.get(
        "/auth/consent",
        headers=headers,
    )

    assert response.json()["accepted"] is False
    assert response.json()["version"] == "draft-v2"

    # 기존 버전으로 요청할 수 없다.
    assert agree(
        client,
        headers,
        version=old_version,
    ).status_code == 409

    # 최신 문서에 다시 동의한다.
    assert agree(
        client,
        headers,
    ).status_code == 200

    guardian = db.get_guardian_by_email(EMAIL)

    records = guardian["consent_records"]

    assert len(records) == 2

    assert [
        record["version"]
        for record in records
    ] == [
        old_version,
        "draft-v2",
    ]


def test_consent_is_isolated_by_guardian(env):
    client, db = env

    first = signup(client, EMAIL)

    second = signup(
        client,
        "other@example.com",
    )

    assert agree(
        client,
        first,
    ).status_code == 200

    # 다른 보호자의 동의 상태에는 영향이 없다.
    response = client.get(
        "/auth/consent",
        headers=second,
    )

    assert response.json()["accepted"] is False

    # 다른 보호자 ID를 지정할 수 없다.
    response = client.post(
        "/auth/consent",
        headers=second,
        json={
            "version": consent.CURRENT_VERSION,
            "accepted": True,
            "guardian_id": "other-guardian",
        },
    )

    assert response.status_code == 422


def test_concurrent_consent_is_not_duplicated(env):
    client, db = env

    signup(client)

    guardian = db.get_guardian_by_email(EMAIL)

    def attempt(_):
        return consent.record_consent(
            db,
            guardian,
            consent.CURRENT_VERSION,
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(attempt, range(8))
        )

    assert all(
        result is not None
        and result["accepted"]
        for result in results
    )

    saved = db.get_guardian_by_email(EMAIL)

    assert len(saved["consent_records"]) == 1

    assert len({
        result["accepted_at"]
        for result in results
    }) == 1


def test_account_deletion_removes_consent(env):
    client, db = env

    headers = signup(client)

    assert agree(
        client,
        headers,
    ).status_code == 200

    guardian = db.get_guardian_by_email(EMAIL)

    response = client.request(
        "DELETE",
        "/me",
        headers=headers,
        json={
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    # 계정과 함께 동의 기록도 삭제된다.
    assert db.get_guardian(
        guardian["id"]
    ) is None

    assert client.get(
        "/auth/consent",
        headers=headers,
    ).status_code == 401

    # 동일한 이메일로 다시 가입하면
    # 이전 동의 기록이 남지 않는다.
    new_headers = signup(client)

    response = client.get(
        "/auth/consent",
        headers=new_headers,
    )

    assert response.json()["accepted"] is False


def test_consent_status_says_whether_this_server_requires_it(env, monkeypatch):
    client, db = env
    headers = signup(client)

    # PRIVACY_CONSENT_REQUIRED 기본값(꺼짐)
    status = client.get("/auth/consent", headers=headers).json()
    assert status == {"version": consent.CURRENT_VERSION, "accepted": False, "accepted_at": None, "items": None,
                      "required": False}

    monkeypatch.setattr(
        config,
        "settings",
        config.Settings(jwt_secret=SECRET, privacy_consent_required=True),
    )
    assert client.get("/auth/consent", headers=headers).json()["required"] is True
    accepted = agree(client, headers).json()
    assert accepted["accepted"] is True
    assert accepted["required"] is True


def test_signup_consent_items_are_recorded_with_time(env):
    """가입 동의 화면: 항목별 동의 여부와 시각을 기존 동의 기록에 함께 남긴다."""
    client, db = env
    headers = signup(client)
    items = {"privacy": True, "guardian": True, "camera": False, "azure_speech": True}
    saved = client.post("/auth/consent", headers=headers,
                        json={"version": consent.CURRENT_VERSION, "accepted": True, "items": items})
    assert saved.status_code == 200
    body = client.get("/auth/consent", headers=headers).json()
    assert body["accepted"] is True
    assert {name: item["accepted"] for name, item in body["items"].items()} == items
    assert all(item["at"] == body["accepted_at"] for item in body["items"].values())


def test_signup_consent_needs_both_required_items(env):
    client, db = env
    headers = signup(client)
    refused = client.post("/auth/consent", headers=headers, json={
        "version": consent.CURRENT_VERSION, "accepted": True,
        "items": {"privacy": True, "guardian": False}})
    assert refused.status_code == 400
    assert client.get("/auth/consent", headers=headers).json()["accepted"] is False
