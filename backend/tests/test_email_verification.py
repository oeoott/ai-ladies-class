
"""이메일 인증 토큰 및 저장소 연동 테스트."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services import email_verification as verification
from app.store import MemoryStore
from app.store_cosmos import CosmosStore

from .fake_cosmos import FakeDatabase


NOW = 1_000_000
EMAIL = "verification@example.com"


@pytest.fixture(params=["memory", "cosmos"])
def db(request):
    if request.param == "memory":
        return MemoryStore()

    return CosmosStore(FakeDatabase())


@pytest.fixture
def guardian(db):
    return db.create_guardian(
        EMAIL,
        "test-password-hash",
    )


def test_issue_stores_only_token_hash(db, guardian):
    guardian_id = guardian["id"]

    token = verification.issue_token(
        db, guardian_id, now=NOW
    )

    saved = db.get_guardian(guardian_id)

    assert token is not None
    assert token != saved["email_token_hash"]

    assert saved["email_token_hash"] == (
        verification.hash_token(token)
    )

    assert saved["email_token_expires_at"] == NOW + 900

    assert not verification.is_verified(saved)


def test_token_can_only_be_used_once(db, guardian):
    guardian_id = guardian["id"]

    token = verification.issue_token(
        db, guardian_id, now=NOW
    )

    assert verification.verify_token(
        db, guardian_id, token, now=NOW + 1
    )

    saved = db.get_guardian(guardian_id)

    assert verification.is_verified(saved)
    assert saved["email_token_hash"] is None
    assert saved["email_token_expires_at"] is None

    assert not verification.verify_token(
        db, guardian_id, token, now=NOW + 2
    )


def test_expired_token_is_rejected(db, guardian):
    guardian_id = guardian["id"]

    token = verification.issue_token(
        db, guardian_id, now=NOW
    )

    assert not verification.verify_token(
        db, guardian_id, token, now=NOW + 900
    )

    assert not verification.is_verified(
        db.get_guardian(guardian_id)
    )


def test_invalid_token_is_rejected(db, guardian):
    guardian_id = guardian["id"]

    verification.issue_token(
        db, guardian_id, now=NOW
    )

    assert not verification.verify_token(
        db,
        guardian_id,
        "invalid-token",
        now=NOW + 1,
    )

    assert not verification.is_verified(
        db.get_guardian(guardian_id)
    )


def test_resend_interval_and_old_token(db, guardian):
    guardian_id = guardian["id"]

    first_token = verification.issue_token(
        db, guardian_id, now=NOW
    )

    # 60초 이전에는 재발급 불가
    assert verification.issue_token(
        db, guardian_id, now=NOW + 59
    ) is None

    second_token = verification.issue_token(
        db, guardian_id, now=NOW + 60
    )

    assert second_token is not None
    assert first_token != second_token

    # 재발급 이전 토큰은 무효
    assert not verification.verify_token(
        db, guardian_id, first_token, now=NOW + 61
    )

    assert verification.verify_token(
        db, guardian_id, second_token, now=NOW + 61
    )


def test_verified_guardian_cannot_issue_again(db, guardian):
    guardian_id = guardian["id"]

    token = verification.issue_token(
        db, guardian_id, now=NOW
    )

    assert verification.verify_token(
        db, guardian_id, token, now=NOW + 1
    )

    assert verification.issue_token(
        db, guardian_id, now=NOW + 100
    ) is None


def test_deleted_guardian_is_not_recreated(db, guardian):
    guardian_id = guardian["id"]

    token = verification.issue_token(
        db, guardian_id, now=NOW
    )

    db.delete_guardian(guardian_id, EMAIL)

    assert not verification.verify_token(
        db, guardian_id, token, now=NOW + 1
    )

    assert verification.issue_token(
        db, guardian_id, now=NOW + 100
    ) is None

    assert db.get_guardian(guardian_id) is None


def test_concurrent_verification_succeeds_only_once(db, guardian):
    guardian_id = guardian["id"]

    token = verification.issue_token(
        db, guardian_id, now=NOW
    )

    def verify(_):
        return verification.verify_token(
            db, guardian_id, token, now=NOW + 1
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(verify, range(8)))

    assert sum(results) == 1

    assert verification.is_verified(
        db.get_guardian(guardian_id)
    )
