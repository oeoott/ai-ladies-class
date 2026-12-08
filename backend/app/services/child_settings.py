
"""아동별 학습 환경 설정 관리."""

from ..schemas import (
    ChildLearningSettings,
    ChildSettingsOut,
)
from ..store import Store

from .child_updates import update_child_fields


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
    store,
    child,
    body,
):

    patch = body.model_dump(
        exclude_unset=True,
    )

    if not patch:

        updated = update_child_fields(
            store=store,
            guardian_id=child["guardian_id"],
            child_id=child["id"],
            build_changes=lambda current: {},
        )

        return build_settings_response(updated)

    def build_changes(current):

        # 기존 요청의 child가 아니라
        # 최신 문서의 환경 설정을 가져온다.
        settings = get_learning_settings(
            current
        ).model_dump()

        merged = {
            **settings,
            **patch,
        }

        if settings == merged:
            return {}

        return {
            SETTINGS_KEY: merged,
        }

    updated = update_child_fields(
        store=store,
        guardian_id=child["guardian_id"],
        child_id=child["id"],
        build_changes=build_changes,
    )

    return build_settings_response(updated)




def reset_learning_settings(
    store,
    child,
):

    defaults = ChildLearningSettings().model_dump()

    updated = update_child_fields(
        store=store,
        guardian_id=child["guardian_id"],
        child_id=child["id"],
        build_changes=lambda current: {
            SETTINGS_KEY: defaults,
        },
    )

    return build_settings_response(updated)
