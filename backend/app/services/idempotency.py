
"""학습 요청 재전송 및 중복 저장 방지."""

import hashlib
import json

from typing import Annotated

from fastapi import Header, HTTPException

from ..schemas import Walk
from ..store import Store, now_iso


IdempotencyKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9._-]+$",
    ),
]


def _make_id(*parts: str) -> str:

    encoded = json.dumps(
        parts,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def _conflict():

    return HTTPException(
        status_code=409,
        detail={
            "code": "IDEMPOTENCY_CONFLICT",
            "message": (
                "같은 요청 키에 다른 정보가 사용되었어요. "
                "다시 시도해 주세요."
            ),
        },
    )


# ---------- 산책 생성 ----------

def create_walk(
    store: Store,
    key: str | None,
    **data,
) -> Walk:

    # 기존 프론트엔드 호환
    if key is None:
        return store.create_walk(**data)

    walk_id = _make_id(
        "walk:v1",
        data["child_id"],
        key,
    )

    requested = Walk(
        id=walk_id,
        **data,
    )

    saved = store.create_walk_once(
        requested
    )

    if saved is None:
        raise _conflict()

    # 동일한 키에 다른 산책 정보 사용 금지
    fields = (
        "child_id",
        "topic_id",
        "level",
        "day",
        "review",
        "replay",
        "replay_step",
    )

    if any(
        getattr(saved, field)
        != getattr(requested, field)
        for field in fields
    ):
        raise _conflict()

    return saved


# ---------- 학습 기록 저장 ----------

def add_attempt(
    store: Store,
    walk: Walk,
    kind: str,
    key: str | None,
    **data,
) -> dict:

    # 기존 요청 방식 유지
    if key is None:

        return store.add_attempt(
            walk,
            kind,
            **data,
        )

    attempt_id = _make_id(
        "attempt:v1",
        walk.child_id,
        walk.id,
        kind,
        key,
    )

    requested = {
        "id": attempt_id,
        "child_id": walk.child_id,
        "walk_id": walk.id,
        "kind": kind,
        "created_at": now_iso(),
        **data,
    }

    saved = store.add_attempt_once(
        requested
    )

    if saved is None:
        raise _conflict()

    # 최초 기록의 생성 시간은 유지하면서
    # 나머지 요청 데이터가 일치하는지 확인한다.
    for field, value in requested.items():

        if field == "created_at":
            continue

        if saved.get(field) != value:
            raise _conflict()

    return saved
