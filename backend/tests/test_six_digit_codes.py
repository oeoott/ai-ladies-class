"""비밀번호 재설정·이메일 인증 코드: 6자리 숫자, 15분, 틀린 입력 5회면 다시 받기."""

import re

from tests.test_password_reset import (  # noqa: F401  (env fixture)
    EMAIL,
    env,
    extract_token,
    forgot,
    reset,
    signup,
    wrong_code,
)
from app.services import email_verification
from app.store import MemoryStore


def test_reset_code_is_six_digits_and_saved_as_hash(env):
    client, db, mail, now = env
    signup(client)
    assert forgot(client).status_code == 200

    code = extract_token(mail)
    assert re.fullmatch(r"[0-9]{6}", code)
    guardian = db.get_guardian_by_email(EMAIL)
    assert guardian["reset_token_hash"] == email_verification.hash_token(code)
    assert code not in str(guardian)


def test_reset_code_expires_after_15_minutes(env):
    client, db, mail, now = env
    signup(client)
    forgot(client)
    code = extract_token(mail)

    now[0] += 15 * 60
    response = reset(client, code)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "CODE_EXPIRED"


def test_five_wrong_reset_codes_invalidate_the_code(env):
    client, db, mail, now = env
    signup(client)
    forgot(client)
    code = extract_token(mail)

    for _ in range(4):
        response = reset(client, wrong_code(code))
        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "INVALID_CODE"

    # 다섯 번째 틀린 입력에서 코드가 지워진다.
    assert reset(client, wrong_code(code)).json()["detail"]["code"] == "CODE_EXPIRED"
    # 맞는 코드도 더는 쓸 수 없다.
    response = reset(client, code)
    assert response.status_code == 400
    assert response.json()["detail"] == {"code": "CODE_EXPIRED", "message": "코드를 다시 받아 주세요."}


def test_a_new_code_starts_the_count_again(env):
    client, db, mail, now = env
    signup(client)
    forgot(client)
    first = extract_token(mail)
    for _ in range(4):
        reset(client, wrong_code(first))

    now[0] += 60
    forgot(client)
    second = extract_token(mail)
    for _ in range(4):
        assert reset(client, wrong_code(second)).json()["detail"]["code"] == "INVALID_CODE"
    assert reset(client, second).status_code == 200


def test_reset_code_must_be_six_digits(env):
    client, db, mail, now = env
    signup(client)
    forgot(client)
    for bad in ("12345", "1234567", "abcdef", "x" * 43):
        assert reset(client, bad).status_code == 422


# ---------- 이메일 인증 코드 (서비스) ----------

NOW = 1_000_000


def _guardian(db):
    return db.create_guardian("verify@example.com", "hash")


def test_verification_code_is_six_digits_and_expires():
    db = MemoryStore()
    guardian = _guardian(db)
    code = email_verification.issue_token(db, guardian["id"], now=NOW)
    assert re.fullmatch(r"[0-9]{6}", code)
    assert db.get_guardian(guardian["id"])["email_token_hash"] == email_verification.hash_token(code)
    assert not email_verification.verify_token(db, guardian["id"], code, now=NOW + 15 * 60)
    assert not email_verification.code_active(db.get_guardian(guardian["id"]), "email_token", NOW + 15 * 60)


def test_five_wrong_verification_codes_invalidate_the_code():
    db = MemoryStore()
    guardian = _guardian(db)
    code = email_verification.issue_token(db, guardian["id"], now=NOW)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"

    for attempt in range(1, 5):
        assert not email_verification.verify_token(db, guardian["id"], wrong, now=NOW + attempt)
        assert db.get_guardian(guardian["id"])["email_token_attempts"] == attempt
        assert email_verification.code_active(db.get_guardian(guardian["id"]), "email_token", NOW + attempt)

    assert not email_verification.verify_token(db, guardian["id"], wrong, now=NOW + 5)
    saved = db.get_guardian(guardian["id"])
    assert saved["email_token_hash"] is None
    assert not email_verification.code_active(saved, "email_token", NOW + 5)
    assert not email_verification.verify_token(db, guardian["id"], code, now=NOW + 6)
