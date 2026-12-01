
"""아동별 카메라·마이크·Azure Speech 동의 관리."""

from datetime import datetime, timezone

from ..schemas import (
    MediaConsentScope,
    MediaConsentOut,
    MediaConsentHistoryOut,
)
from ..store import Store
from . import consent
from .child_settings import get_learning_settings


CURRENT_VERSION = "draft-media-v1"

RECORDS_KEY = "media_consent_records"


class MediaConsentConflict(Exception):
    """동의 정보 또는 보호자 상태 변경 충돌."""


class GeneralConsentRequired(Exception):
    """전체 개인정보 처리 동의 필요."""


# ---------- 전체 동의 상태 확인 ----------

def _general_revision(guardian: dict) -> int:
    """전체 개인정보 동의 기록의 현재 세대."""

    return len(
        guardian.get("consent_records") or []
    )


# ---------- 개별 동의 상태 조회 ----------

def get_media_consent(
    guardian: dict,
    child: dict,
) -> MediaConsentOut:

    general = consent.get_status(
        guardian
    )

    general_accepted = general["accepted"]

    child_id = child["id"]

    revision = _general_revision(
        guardian
    )

    records = guardian.get(
        RECORDS_KEY
    ) or []

    states = {
        "camera": False,
        "microphone": False,
        "azure_speech": False,
    }

    seen = set()

    if general_accepted:

        for record in reversed(records):

            if record.get("child_id") != child_id:
                continue

            if record.get("version") != CURRENT_VERSION:
                continue

            if record.get("general_version") != general["version"]:
                continue

            if record.get("general_revision") != revision:
                continue

            scope = record.get("scope")

            if scope not in states or scope in seen:
                continue

            states[scope] = (
                record.get("accepted") is True
            )

            seen.add(scope)

    # Phase 9-B의 학습 환경 설정 재사용
    settings = get_learning_settings(
        child
    )

    camera_eligible = (
        general_accepted
        and states["camera"]
        and settings.camera_enabled
    )

    microphone_eligible = (
        general_accepted
        and states["microphone"]
        and settings.microphone_enabled
    )

    azure_speech_eligible = (
        microphone_eligible
        and states["azure_speech"]
        and settings.voice_provider == "azure"
    )

    return MediaConsentOut(
        child_id=child_id,
        version=CURRENT_VERSION,
        general_accepted=general_accepted,

        camera=states["camera"],
        microphone=states["microphone"],
        azure_speech=states["azure_speech"],

        camera_eligible=camera_eligible,
        microphone_eligible=microphone_eligible,
        azure_speech_eligible=azure_speech_eligible,
    )


# ---------- 개별 동의 및 철회 저장 ----------

def record_media_consent(
    store: Store,
    guardian: dict,
    child_id: str,
    scope: MediaConsentScope,
    accepted: bool,
) -> MediaConsentOut:

    guardian_id = guardian["id"]

    for _ in range(3):

        current = store.get_guardian(
            guardian_id
        )

        child = store.get_child(
            guardian_id,
            child_id,
        )

        if current is None or child is None:
            raise MediaConsentConflict()

        if current.get(
            "auth_version", 0
        ) != guardian.get("auth_version", 0):

            raise MediaConsentConflict()

        general = consent.get_status(
            current
        )

        if accepted and not general["accepted"]:

            raise GeneralConsentRequired()

        status = get_media_consent(
            current,
            child,
        )

        # 동일 상태의 반복 요청은 저장하지 않음
        if getattr(status, scope) == accepted:

            return status

        records = list(
            current.get(RECORDS_KEY) or []
        )

        records.append({
            "child_id": child_id,

            "version": CURRENT_VERSION,

            "general_version": general["version"],

            "general_revision": _general_revision(
                current
            ),

            "scope": scope,

            "accepted": accepted,

            "recorded_at": datetime.now(
                timezone.utc
            ).isoformat(),
        })

        # 전체 동의 또는 개별 동의가 변경되었다면
        # 이전 문서를 그대로 덮어쓰지 않음
        expected = {
            RECORDS_KEY: current.get(
                RECORDS_KEY
            ),

            "consent_records": current.get(
                "consent_records"
            ),

            "auth_version": current.get(
                "auth_version"
            ),
        }

        changes = {
            RECORDS_KEY: records,
        }

        updated = store.update_guardian_if(
            guardian_id,
            expected=expected,
            changes=changes,
        )

        if updated:

            return get_media_consent(
                {
                    **current,
                    **changes,
                },
                child,
            )

    raise MediaConsentConflict()


# ---------- 개별 동의 이력 조회 ----------

def get_media_consent_history(
    guardian: dict,
    child_id: str,
    limit: int = 50,
) -> MediaConsentHistoryOut:

    records = [
        record
        for record in (
            guardian.get(RECORDS_KEY) or []
        )
        if record.get("child_id") == child_id
    ]

    items = [
        {
            "version": record["version"],
            "scope": record["scope"],
            "accepted": record["accepted"],
            "recorded_at": record["recorded_at"],
        }
        for record in list(
            reversed(records)
        )[:limit]
    ]

    return MediaConsentHistoryOut(
        child_id=child_id,
        total=len(records),
        items=items,
    )
