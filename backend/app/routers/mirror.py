"""학습 2: 표정 거울.

영상과 얼굴 특징은 브라우저에서만 처리하고, 서버는 결과만 기록한다.
점수(score)는 AI 담당의 유사도 기준이 확정되기 전까지 null로 받는다.
"""
from fastapi import APIRouter, Depends

from ..content import emotions
from ..deps import open_walk
from ..schemas import MirrorLesson, MirrorRecord, TopicId, Walk
from ..store import Store, get_store

from ..deps import current_guardian
from ..services import privacy

from ..services.walk_updates import advance_walk_step

from ..services import idempotency
from ..services.idempotency import IdempotencyKey


router = APIRouter(prefix="/lessons/mirror", tags=["학습 2 표정 거울"])


@router.get("/{topic_id}", response_model=MirrorLesson)
def lesson(topic_id: TopicId):
    f = emotions()[topic_id]
    return MirrorLesson(topic_id=topic_id, label=f["label"], motion=f["motion"])


@router.post("/walks/{walk_id}/record")
def record(
    body: MirrorRecord,
    walk: Walk = Depends(open_walk),
    store: Store = Depends(get_store),
    guardian: dict | None = Depends(current_guardian),
    idempotency_key: IdempotencyKey = None,
):

    privacy.require_mirror_access(
        store,
        guardian,
        walk.child_id,
        body,
    )

    row = idempotency.add_attempt(
        store,
        walk,
        "mirror",
        idempotency_key,
        **body.model_dump(),
    )

    walk = advance_walk_step(
        store,
        walk,
        2,
    )

    return {
        "saved": row["id"],
        "step": walk.step,
    }
