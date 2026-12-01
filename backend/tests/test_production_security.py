
"""운영 환경 보안 설정 기반 백엔드 최종 통합 테스트."""

from dataclasses import replace

from app import config

from .test_placement_history import env

from .test_auth import PASSWORD

from .test_account_security_integration import (
    create_child,
    delete_account,
    mock_email_delivery,
    extract_code,
    reset_password,
    NEW_PASSWORD,
)

from .test_consent_withdrawal import (
    accept,
    withdraw,
)

from .test_learning_security_integration import (
    complete_activities,
    start_learning,
    complete_walk,
    keyed,
    DAY,
)


EMAIL = "production-parent@example.com"


# ---------- 운영 환경 보안 설정 ----------

def enable_production_security(monkeypatch):

    monkeypatch.setattr(
        config,
        "settings",
        replace(
            config.settings,
            email_verification_required=True,
            privacy_consent_required=True,
            auth_shared_rate_limit=True,
            learning_completion_required=True,
            placement_level_sync=True,
        ),
    )


# ---------- 이메일 인증 및 로그인 ----------

def signup_verified(client, sent, email_address=EMAIL):

    response = client.post(
        "/auth/signup",
        json={
            "email": email_address,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201
    assert "token" not in response.json()

    token = extract_code(
        sent[-1],
        "인증 코드:",
    )

    # 이메일 인증 전 로그인 금지
    response = client.post(
        "/auth/login",
        json={
            "email": email_address,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 403

    # 이메일 인증
    response = client.post(
        "/auth/verify-email",
        json={
            "email": email_address,
            "password": PASSWORD,
            "token": token,
        },
    )

    assert response.status_code == 200

    # 인증 후 로그인
    response = client.post(
        "/auth/login",
        json={
            "email": email_address,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    result = response.json()

    headers = {
        "Authorization": f"Bearer {result['token']}",
    }

    return headers, result["guardian"]["id"]


# ---------- 1. 운영 환경 전체 서비스 흐름 ----------

def test_production_learning_lifecycle(
    env,
    monkeypatch,
):

    client, store = env

    enable_production_security(monkeypatch)

    sent = mock_email_delivery(monkeypatch)

    headers, guardian_id = signup_verified(
        client,
        sent,
    )

    # 개인정보 동의 전 아동 생성 차단
    from .test_auth import CHILD

    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert response.status_code == 403

    assert store.list_children(guardian_id) == []

    # 개인정보 동의 및 아동 생성
    assert accept(
        client,
        headers,
    ).status_code == 200

    child_id = create_child(
        client,
        headers,
    )

    # 최신 레벨 테스트 결과 저장
    # 난이도 연동 검증을 위한 테스트 데이터
    store.add_placement(
        child_id,
        answers=[],
        level="basic",
    )

    # 클라이언트가 expand를 요청하더라도
    # 최신 레벨 테스트 결과를 적용해야 한다.
    body = {
        "child_id": child_id,
        "topic_id": "joy",
        "level": "expand",
        "day": DAY,
    }

    request_headers = keyed(
        headers,
        "production-walk-001",
    )

    first = client.post(
        "/walks",
        headers=request_headers,
        json=body,
    )

    assert first.status_code == 200
    assert first.json()["level"] == "basic"

    walk_id = first.json()["id"]

    # 동일 요청 재전송
    second = client.post(
        "/walks",
        headers=request_headers,
        json=body,
    )

    assert second.status_code == 200
    assert second.json()["id"] == walk_id
    assert len(store.list_walks(child_id)) == 1

    # 학습 미완료 상태에서 보상 지급 금지
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 409
    assert store.sticker_days(child_id) == []

    # 학습 1·2·3 수행
    complete_activities(
        client,
        headers,
        walk_id,
    )

    # 최초 완료 및 스티커 지급
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 200
    assert response.json()["sticker_given"] is True

    # 완료 요청 재전송
    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 200
    assert response.json()["sticker_given"] is False

    assert store.sticker_days(child_id) == [DAY]

    # 학습 리포트 조회
    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={
            "from_day": DAY,
            "to_day": DAY,
        },
    )

    assert response.status_code == 200
    assert response.json()["sticker_days"] == [DAY]

    # 이메일 리포트 발송
    response = client.post(
        f"/children/{child_id}/report/email",
        headers=headers,
        json={
            "from_day": DAY,
            "to_day": DAY,
        },
    )

    assert response.status_code == 200

    # 이메일 인증 1회 + 리포트 발송 1회
    assert len(sent) == 2

    assert sent[-1]["recipient"] == EMAIL
    assert "학습 리포트" in sent[-1]["subject"]

    guardian = store.get_guardian(guardian_id)

    assert guardian["report_email_history"][0][
        "status"
    ] == "sent"


# ---------- 2. 보호자 데이터 격리 및 동의 철회 ----------

def test_production_access_isolation(
    env,
    monkeypatch,
):

    client, store = env

    enable_production_security(monkeypatch)

    sent = mock_email_delivery(monkeypatch)

    owner, owner_id = signup_verified(
        client,
        sent,
        EMAIL,
    )

    other, other_id = signup_verified(
        client,
        sent,
        "other-production@example.com",
    )

    assert accept(client, owner).status_code == 200
    assert accept(client, other).status_code == 200

    child_id = create_child(client, owner)

    other_child_id = create_child(client, other)

    response = start_learning(
        client,
        owner,
        child_id,
        "isolation-walk",
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    paths = [
        f"/children/{child_id}",
        f"/children/{child_id}/report",
        f"/children/{child_id}/settings",
        f"/children/{child_id}/stickers",
        f"/walks/{walk_id}",
        f"/walks/{walk_id}/progress",
    ]

    for path in paths:

        # 다른 보호자 접근 금지
        response = client.get(
            path,
            headers=other,
        )

        assert response.status_code == 403, path

        # 비로그인 접근 금지
        response = client.get(path)

        assert response.status_code == 401, path

    # 다른 보호자의 산책 완료 요청 차단
    response = complete_walk(
        client,
        other,
        walk_id,
    )

    assert response.status_code == 403

    # 개인정보 동의 철회
    assert withdraw(
        client,
        owner,
    ).status_code == 200

    response = start_learning(
        client,
        owner,
        child_id,
        "withdrawn-walk",
    )

    assert response.status_code == 403

    # 기존 학습에 대한 신규 기록도 제한
    response = client.post(
        f"/lessons/emotion/walks/{walk_id}/answer",
        headers=owner,
        json={
            "selected": ["기뻐요"],
            "used_hint": False,
        },
    )

    assert response.status_code == 403

    # 리포트 이메일 발송 제한
    response = client.post(
        f"/children/{child_id}/report/email",
        headers=owner,
        json={
            "from_day": DAY,
            "to_day": DAY,
        },
    )

    assert response.status_code == 403

    # 기존 데이터 관리 및 조회는 유지
    response = client.get(
        f"/children/{child_id}/report",
        headers=owner,
    )

    assert response.status_code == 200

    assert store.list_attempts(child_id) == []
    assert store.sticker_days(child_id) == []
    assert store.list_walks(other_child_id) == []

    # 이메일 인증 2회 외 추가 발송 없음
    assert len(sent) == 2


# ---------- 3. 비밀번호 재설정·탈퇴·재가입 ----------

def test_production_account_lifecycle(
    env,
    monkeypatch,
):

    client, store = env

    enable_production_security(monkeypatch)

    sent = mock_email_delivery(monkeypatch)

    headers, old_guardian_id = signup_verified(
        client,
        sent,
    )

    assert accept(
        client,
        headers,
    ).status_code == 200

    child_id = create_child(
        client,
        headers,
    )

    response = start_learning(
        client,
        headers,
        child_id,
        "account-walk",
    )

    assert response.status_code == 200

    walk_id = response.json()["id"]

    complete_activities(
        client,
        headers,
        walk_id,
    )

    response = complete_walk(
        client,
        headers,
        walk_id,
    )

    assert response.status_code == 200

    # 비밀번호 재설정 이메일 요청
    response = client.post(
        "/auth/forgot-password",
        json={"email": EMAIL},
    )

    assert response.status_code == 200

    token = extract_code(
        sent[-1],
        "재설정 코드:",
    )

    # 비밀번호 변경
    response = reset_password(
        client,
        token,
        new_password=NEW_PASSWORD,
        email_address=EMAIL,
    )

    assert response.status_code == 200

    # 기존 JWT 무효화
    response = client.get(
        "/me",
        headers=headers,
    )

    assert response.status_code == 401

    # 기존 비밀번호 사용 제한
    response = client.post(
        "/auth/login",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 401

    # 변경된 비밀번호로 로그인
    response = client.post(
        "/auth/login",
        json={
            "email": EMAIL,
            "password": NEW_PASSWORD,
        },
    )

    assert response.status_code == 200

    new_headers = {
        "Authorization": (
            f"Bearer {response.json()['token']}"
        ),
    }

    # 비밀번호 변경 후 학습 기록 유지
    assert store.get_walk(walk_id) is not None
    assert store.sticker_days(child_id) == [DAY]

    # 회원탈퇴
    response = delete_account(
        client,
        new_headers,
        NEW_PASSWORD,
    )

    assert response.status_code == 200

    # 모든 관련 데이터 삭제
    assert store.get_guardian(old_guardian_id) is None
    assert store.find_child(child_id) is None
    assert store.list_walks(child_id) == []
    assert store.list_attempts(child_id) == []
    assert store.list_conversations(child_id) == []
    assert store.sticker_days(child_id) == []

    # 동일 이메일 재가입 및 재인증
    fresh_headers, fresh_guardian_id = signup_verified(
        client,
        sent,
    )

    assert fresh_guardian_id != old_guardian_id

    response = client.get(
        "/children",
        headers=fresh_headers,
    )

    assert response.status_code == 200
    assert response.json() == []

    # 이전 개인정보 동의 상속 금지
    response = client.get(
        "/auth/consent",
        headers=fresh_headers,
    )

    assert response.status_code == 200
    assert response.json()["accepted"] is False

    # 이전 계정의 재설정 코드 사용 금지
    response = reset_password(
        client,
        token,
        email_address=EMAIL,
    )

    assert response.status_code == 400

    # 이전 아동 기록 접근 금지
    response = client.get(
        f"/children/{child_id}/report",
        headers=fresh_headers,
    )

    assert response.status_code == 403
