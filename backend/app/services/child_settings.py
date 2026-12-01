
"""아동별 학습 환경 설정 관리."""

from ..schemas import (
    ChildLearningSettings,
    ChildSettingsOut,
)
from ..store import Store


SETTINGS_KEY = "learning_settings"


def get_learning_settings(
    child: dict,
) -> ChildLearningSettings:
    """저장된 학습 설정을 반환한다.

    이전 프로필에 설정이 없으면
    기본값을 사용한다.
    """

    saved = child.get(
        SETTINGS_KEY
    ) or {}

    return ChildLearningSettings.model_validate(
        saved
    )


def build_settings_response(
    child: dict,
) -> ChildSettingsOut:
    """외부 API에서 사용할 설정 응답."""

    return ChildSettingsOut(
        child_id=child["id"],
        settings=get_learning_settings(
            child
        ),
    )


def update_learning_settings(
    store: Store,
    child: dict,
    body: ChildLearningSettings,
) -> ChildSettingsOut:
    """요청에 포함된 설정만 변경한다."""

    current = get_learning_settings(
        child
    )

    changes = body.model_dump(
        exclude_unset=True
    )

    # 빈 수정 요청이면 기존 설정만 반환
    if not changes:

        return ChildSettingsOut(
            child_id=child["id"],
            settings=current,
        )

    merged = {
        **current.model_dump(),
        **changes,
    }

    # 합쳐진 결과도 다시 검증
    updated = ChildLearningSettings.model_validate(
        merged
    )

    # 동일한 설정을 반복 저장하지 않음
    if updated == current:

        return ChildSettingsOut(
            child_id=child["id"],
            settings=current,
        )

    updated_child = {
        **child,
        SETTINGS_KEY: updated.model_dump(),
    }

    store.save_child(
        updated_child
    )

    return ChildSettingsOut(
        child_id=child["id"],
        settings=updated,
    )


def reset_learning_settings(
    store: Store,
    child: dict,
) -> ChildSettingsOut:
    """학습 환경 설정을 기본값으로 초기화한다."""

    defaults = ChildLearningSettings()

    updated_child = {
        **child,
        SETTINGS_KEY: defaults.model_dump(),
    }

    store.save_child(
        updated_child
    )

    return ChildSettingsOut(
        child_id=child["id"],
        settings=defaults,
    )
