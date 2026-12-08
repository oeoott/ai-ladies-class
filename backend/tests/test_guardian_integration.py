
"""보호자 및 아동 관리 전체 통합 테스트."""

from datetime import datetime, timezone
from unittest.mock import Mock

from app.services import email
from app.services.report_scheduler import run_due

from .test_placement_history import (
    env,
    placement_body,
)
from .test_auth import PASSWORD, CHILD
from .test_report import guardian
from .test_report_email import create_family

from .test_consent_withdrawal import (
    accept,
    withdraw,
)

from .test_media_consent import (
    change_consent,
    update_settings,
    get_status as media_status,
)

from .test_privacy_enforcement import (
    enable_privacy,
    start_walk,
    open_walk,
    start_talk,
    assert_denied,
)

from .test_child_settings import DEFAULTS


DAY = "2026-12-01"


# ---------- 공통 함수 ----------

def signup(client):

    response = client.post(
        "/auth/signup",
        json={
            "email": "parent@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201

    return {
        "Authorization": (
            f"Bearer {response.json()['token']}"
        ),
    }


def create_child(client, headers):

    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert response.status_code == 201

    return response.json()["id"]


def delete_child(client, child_id, headers):

    return client.request(
        "DELETE",
        f"/children/{child_id}",
        headers=headers,
        json={
            "password": PASSWORD,
            "confirm": True,
        },
    )


def get_report(client, child_id, headers):

    response = client.get(
        f"/children/{child_id}/report",
        headers=headers,
        params={
            "from": DAY,
            "to": DAY,
        },
    )

    assert response.status_code == 200

    return response.json()


def get_settings(client, child_id, headers):

    response = client.get(
        f"/children/{child_id}/settings",
        headers=headers,
    )

    assert response.status_code == 200

    return response.json()["settings"]


def complete_learning(client, child_id, headers):
    """실제 API를 사용하여 학습 1·2·3을 완료한다."""

    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    # 학습 1. 감정 이미지
    response = client.post(
        f"/lessons/emotion/walks/{walk_id}/answer",
        headers=headers,
        json={
            "selected": ["기뻐요"],
            "used_hint": False,
        },
    )

    assert response.status_code == 200
    assert response.json()["correct"] is True

    # 학습 2. 터치 대체 활동
    response = client.post(
        f"/lessons/mirror/walks/{walk_id}/record",
        headers=headers,
        json={
            "mode": "touch",
            "score": None,
            "skipped": False,
        },
    )

    assert response.status_code == 200

    # 학습 3. 이야기 행동 선택
    response = client.post(
        f"/lessons/story/walks/{walk_id}/action",
        headers=headers,
        json={
            "action_index": 0,
        },
    )

    assert response.status_code == 200

    conversation_id = start_talk(
        client,
        walk_id,
        headers,
    )

    response = client.post(
        f"/conversations/{conversation_id}/turn",
        headers=headers,
        json={
            "choice_index": 0,
            "input_mode": "picture",
        },
    )

    assert response.status_code == 200

    # 대화 종료
    response = client.post(
        f"/conversations/{conversation_id}/end",
        headers=headers,
    )

    assert response.status_code == 200

    # 산책 완료 및 스티커 지급
    response = client.post(
        f"/walks/{walk_id}/complete",
        headers=headers,
    )

    assert response.status_code == 200

    assert response.json()["sticker_given"] is True

    return walk_id, conversation_id


# ---------- 1. 회원가입부터 학습 완료까지 ----------

def test_guardian_onboarding_and_learning(
    env,
    monkeypatch,
):

    client, store = env

    enable_privacy(monkeypatch)

    # 회원가입
    headers = signup(client)

    # 개인정보 미동의 상태에서 아동 생성 차단
    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert_denied(
        response,
        "GENERAL_CONSENT_REQUIRED",
    )

    # 개인정보 처리 동의
    assert accept(
        client, headers
    ).status_code == 200

    # 아동 프로필 생성
    child_id = create_child(
        client,
        headers,
    )

    # 아동 상세 조회
    response = client.get(
        f"/children/{child_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == child_id

    # 기본 학습 환경
    assert get_settings(
        client,
        child_id,
        headers,
    ) == DEFAULTS

    # 감각 환경 설정 변경
    update_settings(
        client,
        child_id,
        headers,
        reduced_motion=True,
        sound_enabled=False,
    )

    # 레벨 테스트 저장
    response = client.post(
        f"/children/{child_id}/placement",
        headers=headers,
        json=placement_body(
            wrong_count=1,
            level="basic",
        ),
    )

    assert response.status_code == 201
    assert response.json()["level"] == "basic"

    # 학습 1·2·3 완료
    complete_learning(
        client,
        child_id,
        headers,
    )

    # 리포트에 실제 학습 기록 반영
    report = get_report(
        client,
        child_id,
        headers,
    )

    summary = report["summary"]

    assert summary["walks_completed"] == 1
    assert summary["emotion_answers"] == 1
    assert summary["emotion_correct"] == 1

    assert summary["mirror_recorded_walks"] == 1
    assert summary["story_turns"] == 1
    assert summary["reward_days"] == 1

    assert report["sticker_days"] == [DAY]

    # 카메라 및 마이크에 동의하지 않아도
    # 터치·그림 선택으로 학습 완료 가능
    media = media_status(
        client,
        child_id,
        headers,
    )

    assert media["camera_eligible"] is False
    assert media["microphone_eligible"] is False


# ---------- 2. 개별 동의 및 환경 설정 통합 ----------

def test_media_consent_settings_and_learning(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    # 환경 설정 활성화
    update_settings(
        client,
        child_id,
        headers,
        camera_enabled=True,
        microphone_enabled=True,
        voice_provider="azure",
    )

    # 설정만으로는 사용 불가
    media = media_status(
        client,
        child_id,
        headers,
    )

    assert media["camera_eligible"] is False
    assert media["microphone_eligible"] is False
    assert media["azure_speech_eligible"] is False

    # 개별 동의
    for scope in (
        "camera",
        "microphone",
        "azure_speech",
    ):

        response = change_consent(
            client,
            child_id,
            headers,
            scope,
        )

        assert response.status_code == 200

    media = media_status(
        client,
        child_id,
        headers,
    )

    assert media["camera_eligible"] is True
    assert media["microphone_eligible"] is True
    assert media["azure_speech_eligible"] is True

    # 실제 산책 생성
    walk_id = open_walk(
        client,
        child_id,
        headers,
    )

    path = (
        f"/lessons/mirror/walks/{walk_id}/record"
    )

    camera_body = {
        "mode": "camera",
        "score": 85,
        "score_version": "v1",
        "end_reason": "locked",
    }

    # 카메라 학습 결과 저장
    response = client.post(
        path,
        headers=headers,
        json=camera_body,
    )

    assert response.status_code == 200

    # 카메라 개별 동의 철회
    response = change_consent(
        client,
        child_id,
        headers,
        "camera",
        accepted=False,
    )

    assert response.status_code == 200

    # 카메라 결과 저장 제한
    response = client.post(
        path,
        headers=headers,
        json=camera_body,
    )

    assert_denied(
        response,
        "CAMERA_CONSENT_REQUIRED",
    )

    # 터치 대체 활동 허용
    response = client.post(
        path,
        headers=headers,
        json={
            "mode": "touch",
            "score": None,
        },
    )

    assert response.status_code == 200

    report = get_report(
        client,
        child_id,
        headers,
    )

    mirror = report["mirror_detail"]

    assert mirror["camera_records"] == 1
    assert mirror["touch_records"] == 1

    # 철회가 다른 개별 동의에 영향을 주지 않음
    media = media_status(
        client,
        child_id,
        headers,
    )

    assert media["camera_eligible"] is False
    assert media["microphone_eligible"] is True
    assert media["azure_speech_eligible"] is True


# ---------- 3. 전체 동의 철회 및 재동의 ----------

def test_withdrawal_and_reconsent_lifecycle(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    update_settings(
        client,
        child_id,
        headers,
        camera_enabled=True,
        microphone_enabled=True,
        voice_provider="azure",
    )

    for scope in (
        "camera",
        "microphone",
        "azure_speech",
    ):

        assert change_consent(
            client,
            child_id,
            headers,
            scope,
        ).status_code == 200

    complete_learning(
        client,
        child_id,
        headers,
    )

    before = get_report(
        client,
        child_id,
        headers,
    )

    # 전체 개인정보 동의 철회
    assert withdraw(
        client, headers
    ).status_code == 200

    # 신규 학습 시작 불가
    assert_denied(
        start_walk(
            client,
            child_id,
            headers,
        ),
        "GENERAL_CONSENT_REQUIRED",
    )

    # 기존 학습 기록은 보존
    after = get_report(
        client,
        child_id,
        headers,
    )

    assert before == after

    # 모든 개별 동의 효력 상실
    media = media_status(
        client,
        child_id,
        headers,
    )

    assert media["general_accepted"] is False

    assert media["camera"] is False
    assert media["microphone"] is False
    assert media["azure_speech"] is False

    # 전체 개인정보 재동의
    assert accept(
        client, headers
    ).status_code == 200

    media = media_status(
        client,
        child_id,
        headers,
    )

    assert media["general_accepted"] is True

    # 이전 개별 동의 자동 복구 방지
    assert media["camera"] is False
    assert media["microphone"] is False
    assert media["azure_speech"] is False

    # 학습 환경 설정 자체는 유지
    settings = get_settings(
        client,
        child_id,
        headers,
    )

    assert settings["camera_enabled"] is True
    assert settings["microphone_enabled"] is True

    # 일반 학습 재개 가능
    assert start_walk(
        client,
        child_id,
        headers,
    ).status_code == 200

    # 카메라 개별 재동의
    response = change_consent(
        client,
        child_id,
        headers,
        "camera",
    )

    assert response.status_code == 200

    assert response.json()["camera_eligible"] is True

    assert response.json()[
        "microphone_eligible"
    ] is False


# ---------- 4. 동의 철회와 이메일 발송 연동 ----------

def test_withdrawal_stops_report_email(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id, guardian_id = create_family(
        client,
        store,
    )

    enable_privacy(monkeypatch)

    # 실제 이메일은 발송하지 않음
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

    # 주간 자동 발송 설정
    settings_path = (
        f"/children/{child_id}/report/email/settings"
    )

    response = client.put(
        settings_path,
        headers=headers,
        json={
            "enabled": True,
            "frequency": "weekly",
        },
    )

    assert response.status_code == 200

    assert response.json()["enabled"] is True

    # 전체 개인정보 동의 철회
    assert withdraw(
        client, headers
    ).status_code == 200

    # 자동 이메일 설정 해제 확인
    current = store.get_guardian(
        guardian_id
    )

    assert current.get(
        "report_email_settings"
    ) is None

    # 수동 발송 차단
    email_path = (
        f"/children/{child_id}/report/email"
    )

    response = client.post(
        email_path,
        headers=headers,
        json={
            "from_day": "2026-11-23",
            "to_day": "2026-11-29",
        },
    )

    assert response.status_code == 403

    # 자동 발송 스케줄러 실행
    result = run_due(
        store,
        now=datetime(
            2026, 11, 30, 0, 0,
            tzinfo=timezone.utc,
        ),
        dry_run=False,
    )

    assert result["sent"] == 0

    sender.assert_not_called()

    # 개인정보 재동의
    assert accept(
        client, headers
    ).status_code == 200

    # 자동 이메일 설정이 복원되지 않음
    response = client.get(
        settings_path,
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["enabled"] is False

    sender.assert_not_called()


# ---------- 5. 아동 삭제 및 신규 프로필 생성 ----------

def test_child_deletion_and_recreation_lifecycle(
    env,
    monkeypatch,
):

    client, store = env

    headers, child_id = guardian(client)

    assert accept(
        client, headers
    ).status_code == 200

    enable_privacy(monkeypatch)

    # 학습 환경 및 개별 동의 저장
    update_settings(
        client,
        child_id,
        headers,
        camera_enabled=True,
        reduced_motion=True,
        sound_enabled=False,
    )

    assert change_consent(
        client,
        child_id,
        headers,
        "camera",
    ).status_code == 200

    # 레벨 테스트
    response = client.post(
        f"/children/{child_id}/placement",
        headers=headers,
        json=placement_body(),
    )

    assert response.status_code == 201

    # 전체 학습 기록 생성
    walk_id, conversation_id = complete_learning(
        client,
        child_id,
        headers,
    )

    me_before = client.get(
        "/me",
        headers=headers,
    ).json()

    # 개인정보 철회
    assert withdraw(
        client, headers
    ).status_code == 200

    # 철회 상태에서도 아동 삭제 가능
    response = delete_child(
        client,
        child_id,
        headers,
    )

    assert response.status_code == 200

    # 아동 및 전체 학습 기록 삭제
    assert store.find_child(child_id) is None

    assert store.list_walks(child_id) == []
    assert store.list_attempts(child_id) == []
    assert store.list_conversations(child_id) == []
    assert store.sticker_days(child_id) == []

    assert store.latest_placement(child_id) is None

    assert store.get_walk(walk_id) is None

    assert store.get_conversation(
        conversation_id
    ) is None

    # 개별 동의 기록 삭제
    current = store.get_guardian_by_email(
        "parent@example.com"
    )

    assert current.get(
        "media_consent_records"
    ) == []

    # 보호자 계정은 유지
    assert client.get(
        "/me",
        headers=headers,
    ).json() == me_before

    # 개인정보 미동의 상태에서
    # 새 아동 프로필 생성 불가
    response = client.post(
        "/children",
        headers=headers,
        json=CHILD,
    )

    assert_denied(
        response,
        "GENERAL_CONSENT_REQUIRED",
    )

    # 재동의 후 신규 아동 생성
    assert accept(
        client, headers
    ).status_code == 200

    new_child_id = create_child(
        client,
        headers,
    )

    assert new_child_id != child_id

    # 이전 아동의 학습 환경 상속 방지
    assert get_settings(
        client,
        new_child_id,
        headers,
    ) == DEFAULTS

    # 이전 아동의 개별 동의 상속 방지
    media = media_status(
        client,
        new_child_id,
        headers,
    )

    assert media["camera"] is False
    assert media["microphone"] is False
    assert media["azure_speech"] is False

    # 이전 아동의 학습 기록 상속 방지
    report = get_report(
        client,
        new_child_id,
        headers,
    )

    summary = report["summary"]

    assert summary["walks_started"] == 0
    assert summary["emotion_answers"] == 0
    assert summary["mirror_recorded_walks"] == 0
    assert summary["story_turns"] == 0
    assert summary["reward_days"] == 0
