"""Azure Cosmos DB 저장소 (azure-cosmos SDK). STORE=cosmos일 때 쓴다.

컨테이너와 파티션 키
- guardian_emails /id       (id = 소문자로 정리한 이메일. 이메일마다 문서 하나 → 중복 가입 막기)
- guardians      /id        (보호자 계정)
- device_links   /id        (id = 기기 child_id. 기기마다 문서 하나 → 처음 연결한 프로필만 가져간다)
- children       /guardian_id (고유 키 /guardian_id: 보호자 파티션에 문서 하나 → 보호자당 아이 1명.
                  보호자 id와 아이 id로 바로 읽어 소유를 확인한다)
- walks, attempts, conversations, stickers   /child_id (아이 기록)

Cosmos의 id와 고유 키는 논리 파티션 안에서만 중복을 막는다. 그래서 중복을 막을 값(이메일,
child_id_날짜)을 id로 쓰고, 그 값이 곧 파티션이 되거나(guardian_emails) 같은 파티션에 들어가게(stickers) 한다.

stickers 문서 id는 child_id_날짜다. 같은 파티션에 같은 id는 하나만 만들어지므로
동시에 완료 요청이 와도 스티커는 한 장만 생긴다.

conversations 파티션에는 대화 문서 말고 하루 모델 호출 수 문서도 있다
(id = usage_날짜, kind = usage, count). 늘릴 때는 etag가 같을 때만 바꾸는 조건부 교체로 한다.
대화 턴 저장(update_conversation)도 etag 조건부 교체라 동시 요청이 서로 덮어쓰지 않는다.
"""
import logging
from urllib.parse import urlparse

from azure.core import MatchConditions
from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.exceptions import (CosmosAccessConditionFailedError, CosmosResourceExistsError,
                                     CosmosResourceNotFoundError)

from . import config
from .schemas import Walk
from .store import (Store, device_claim, empty_counts, latest, new_conversation, new_id, normalize_email, now_iso,
                    placement_doc, sticker_id)
from azure.core import MatchConditions
from azure.cosmos.exceptions import (
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
    CosmosAccessConditionFailedError,
    CosmosHttpResponseError,
)

log = logging.getLogger("maeum.store")

USAGE = "usage"  # conversations 파티션 안의 하루 모델 호출 수 문서 kind
CAS_TRIES = 8  # 조건부 교체가 다른 요청과 부딪혔을 때 다시 읽고 해 보는 횟수


def usage_id(day: str) -> str:
    return f"usage_{day}"


def _is_usage(doc: dict) -> bool:
    return doc.get("kind") == USAGE

CONTAINERS = {
    "guardian_emails": {"partition_key": "/id"},
    "device_links": {"partition_key": "/id"},
    "guardians": {"partition_key": "/id"},
    "children": {"partition_key": "/guardian_id", "unique_keys": ["/guardian_id"]},
    "walks": {"partition_key": "/child_id"},
    "attempts": {"partition_key": "/child_id"},
    "conversations": {"partition_key": "/child_id"},
    "stickers": {"partition_key": "/child_id"},
    "auth_attempts": {"partition_key": "/id", "default_ttl": -1,},
}


def is_local_emulator(endpoint: str) -> bool:
    """로컬 에뮬레이터는 자체 서명 인증서라 Python SDK가 검증하지 못한다. 이 PC 주소일 때만 검증을 끈다."""
    return urlparse(endpoint).hostname in ("localhost", "127.0.0.1")


def _clean(doc: dict | None) -> dict | None:
    """Cosmos가 붙이는 _rid, _etag, _ts 같은 값을 뺀다."""
    return None if doc is None else {k: v for k, v in doc.items() if not k.startswith("_")}


class CosmosStore(Store):
    def __init__(self, database) -> None:
        """database: azure.cosmos DatabaseProxy (테스트에서는 같은 메서드를 가진 가짜)."""
        self._c = {}
        for name, spec in CONTAINERS.items():
            kwargs = {}
            if "default_ttl" in spec:
                kwargs["default_ttl"] = spec["default_ttl"]
            if spec.get("unique_keys"):  # 고유 키는 컨테이너를 만들 때만 정할 수 있다
                kwargs["unique_key_policy"] = {"uniqueKeys": [{"paths": spec["unique_keys"]}]}
            self._c[name] = database.create_container_if_not_exists(
                id=name, partition_key=PartitionKey(path=spec["partition_key"]), **kwargs)

    
    def create_walk_once(self, walk):

        try:

            saved = self._c["walks"].create_item(
                walk.model_dump(mode="json")
            )

            return Walk.model_validate(
                _clean(saved)
            )

        except CosmosResourceExistsError:

            current = self._read(
                "walks",
                walk.id,
                walk.child_id,
            )

            return (
                Walk.model_validate(current)
                if current is not None
                else None
            )

    def add_attempt_once(self, row):

        try:

            saved = self._c["attempts"].create_item(row)

            return _clean(saved)

        except CosmosResourceExistsError:

            return self._read(
                "attempts",
                row["id"],
                row["child_id"],
            )


    
    # ---------- 인증 시도 제한 ----------

    def get_auth_attempt(self, key):

        return self._read(
            "auth_attempts",
            key,
            key,
        )

    def update_auth_attempt_if(
        self,
        key,
        expected_revision,
        changes,
    ):

        container = self._c["auth_attempts"]

        updated = {
            **changes,
            "id": key,
        }

        # 아직 제한 문서가 없는 경우
        if expected_revision is None:

            try:

                container.create_item(updated)

                return True

            except CosmosResourceExistsError:

                return False

        # 이미 존재하는 제한 문서 수정
        try:

            current = container.read_item(
                item=key,
                partition_key=key,
            )

            if current["revision"] != expected_revision:

                return False

            container.replace_item(
                item=key,
                body=updated,
                etag=current["_etag"],
                match_condition=(
                    MatchConditions.IfNotModified
                ),
            )

            return True

        except (
            CosmosResourceNotFoundError,
            CosmosAccessConditionFailedError,
        ):

            return False


    @classmethod
    def from_settings(cls, settings: config.Settings) -> "CosmosStore":
        if not settings.cosmos_enabled:
            raise RuntimeError("STORE=cosmos에는 COSMOS_ENDPOINT, COSMOS_KEY, COSMOS_DATABASE가 필요해요.")
        client = CosmosClient(settings.cosmos_endpoint, credential=settings.cosmos_key,
                              connection_verify=not is_local_emulator(settings.cosmos_endpoint))
        return cls(client.create_database_if_not_exists(id=settings.cosmos_database))

    # --- 공통 ---
    def _query(self, container: str, partition_key: str | None = None, **equals) -> list[dict]:
        where = " AND ".join(f"c.{name} = @{name}" for name in equals)
        query = "SELECT * FROM c" + (f" WHERE {where}" if where else "")
        params = [{"name": f"@{name}", "value": value} for name, value in equals.items()]
        if partition_key is None:
            items = self._c[container].query_items(query=query, parameters=params, enable_cross_partition_query=True)
        else:
            items = self._c[container].query_items(query=query, parameters=params, partition_key=partition_key)
        return [_clean(item) for item in items]

    def _read(self, container: str, item_id: str, partition_key: str) -> dict | None:
        try:
            return _clean(self._c[container].read_item(item=item_id, partition_key=partition_key))
        except CosmosResourceNotFoundError:
            return None

    # --- 보호자 ---
    def create_guardian(self, email, password_hash):
        email = normalize_email(email)
        doc = {"id": new_id(), "email": email, "password_hash": password_hash, "created_at": now_iso()}
        try:  # 이메일 문서를 먼저 만든다. 같은 이메일이면 여기서 409
            self._c["guardian_emails"].create_item({"id": email, "guardian_id": doc["id"], "created_at": doc["created_at"]})
        except CosmosResourceExistsError:
            return None
        try:
            self._c["guardians"].create_item(doc)
        except Exception:
            # 계정 저장이 실패하면 이메일 문서를 지워 같은 이메일로 다시 가입할 수 있게 한다
            try:
                self._c["guardian_emails"].delete_item(item=email, partition_key=email)
            except Exception as error:  # 지우기도 실패하면 로그만 남기고 원래 오류를 올린다 (이메일은 적지 않음)
                log.error("이메일 문서 정리 실패: %s", type(error).__name__)
            raise
        return doc

    def get_guardian(self, guardian_id):
        return self._read("guardians", guardian_id, guardian_id)

    def get_guardian_by_email(self, email):
        email = normalize_email(email)
        link = self._read("guardian_emails", email, email)
        return self.get_guardian(link["guardian_id"]) if link else None

    def list_report_subscriber_ids(self) -> list[str]:
        items = self._c["guardians"].query_items(
            query=(
                "SELECT c.id, c.report_email_settings "
                "FROM c "
                "WHERE c.report_email_settings.enabled = @enabled"
            ),
            parameters=[
                {
                    "name": "@enabled",
                    "value": True,
                }
            ],
            enable_cross_partition_query=True,
        )

        return [
            item["id"]
            for item in items
            if (
                item.get("report_email_settings")
                or {}
            ).get("enabled") is True
        ]

    def update_guardian_if(self, guardian_id, expected, changes):
        """Cosmos DB의 조건부 보호자 정보 업데이트."""

        container = self._c["guardians"]

        try:
            current = container.read_item(
                item=guardian_id,
                partition_key=guardian_id,
            )

        except CosmosResourceNotFoundError:
            return False

        if any(
            current.get(key) != value
            for key, value in expected.items()
        ):
            return False

        updated = _clean(current)
        updated.update(changes)

        try:
            container.replace_item(
                item=guardian_id,
                body=updated,
                etag=current["_etag"],
                match_condition=MatchConditions.IfNotModified,
            )

        except CosmosHttpResponseError as error:
            # 삭제되었거나 다른 요청이 먼저 수정한 경우
            if error.status_code in (404, 412):
                return False

            raise

        return True


    # --- 아이 프로필 ---
    def create_child(self, guardian_id, **profile):
        doc = {"id": new_id(), "guardian_id": guardian_id, **profile, "created_at": now_iso()}
        try:
            self._c["children"].create_item(doc)
        except CosmosResourceExistsError:  # 고유 키(/guardian_id): 이미 아이가 있다
            return None
        return doc

    def get_child(self, guardian_id, child_id):
        return self._read("children", child_id, guardian_id)

    def find_child(self, child_id):
        found = self._query("children", id=child_id)
        return found[0] if found else None

    def list_children(self, guardian_id):
        return self._query("children", partition_key=guardian_id)

    def save_child(self, child):
        self._c["children"].upsert_item(child)

    def update_child_if(
        self,
        guardian_id,
        child_id,
        expected,
        changes,
    ):

        protected = {
            "id",
            "guardian_id",
            "created_at",
        }

        if protected.intersection(changes):
            raise ValueError(
                "아동 문서의 식별 정보는 변경할 수 없어요."
            )

        container = self._c["children"]

        try:

            # ETag를 포함한 최신 문서 조회
            current = container.read_item(
                item=child_id,
                partition_key=guardian_id,
            )

            if current["guardian_id"] != guardian_id:
                return None

            if any(
                current.get(key) != value
                for key, value in expected.items()
            ):
                return None

            updated = {
                **_clean(current),
                **changes,
            }

            # upsert 대신 replace 사용
            saved = container.replace_item(
                item=child_id,
                body=updated,
                etag=current["_etag"],
                match_condition=(
                    MatchConditions.IfNotModified
                ),
            )

            return _clean(saved)

        except (
            CosmosResourceNotFoundError,
            CosmosAccessConditionFailedError,
        ):

            # 삭제되었거나 다른 요청이 먼저 수정한 경우
            return None


    # --- 산책 ---
    def create_walk(self, **data):
        walk = Walk(id=new_id(), **data)
        self.save_walk(walk)
        return walk

    def get_walk(self, walk_id):
        found = self._query("walks", id=walk_id)
        return Walk.model_validate(found[0]) if found else None

    def save_walk(self, walk):
        self._c["walks"].upsert_item(walk.model_dump(mode="json"))

    
    def update_walk_if(
        self,
        expected,
        changes,
    ):

        if set(changes) - {"step", "status"}:

            raise ValueError(
                "변경할 수 없는 산책 정보예요."
            )

        container = self._c["walks"]

        try:

            # ETag가 포함된 최신 산책 문서 조회
            current = container.read_item(
                item=expected.id,
                partition_key=expected.child_id,
            )

            current_walk = Walk.model_validate(
                _clean(current)
            )

            # 기존 요청의 산책 정보가 오래된 경우
            if current_walk != expected:
                return None

            # 이미 종료된 산책은 수정 금지
            if current_walk.status != "inProgress":
                return None

            # 진행 단계 역행 금지
            if (
                changes.get(
                    "step",
                    current_walk.step,
                )
                < current_walk.step
            ):
                return None

            updated = {
                **_clean(current),
                **changes,
            }

            # 저장 전 데이터 형식 검증
            Walk.model_validate(updated)

            # 기존 문서만 조건부 수정
            saved = container.replace_item(
                item=expected.id,
                body=updated,
                etag=current["_etag"],
                match_condition=(
                    MatchConditions.IfNotModified
                ),
            )

            return Walk.model_validate(
                _clean(saved)
            )

        except (
            CosmosResourceNotFoundError,
            CosmosAccessConditionFailedError,
        ):

            # 삭제되었거나 다른 요청이 먼저 수정한 경우
            return None


    def list_walks(self, child_id):
        return [Walk.model_validate(d) for d in self._query("walks", partition_key=child_id)]

    # --- 학습 기록 ---
    def add_attempt(self, walk, kind, **data):
        row = {"id": new_id(), "child_id": walk.child_id, "walk_id": walk.id, "kind": kind,
               "created_at": now_iso(), **data}
        self._c["attempts"].create_item(row)
        return row

    def list_attempts(self, child_id):
        return self._query("attempts", partition_key=child_id)

    def add_placement(self, child_id, answers, level, created_at=None):
        row = placement_doc(child_id, answers, level, created_at)
        self._c["attempts"].create_item(row)
        return row

    def latest_placement(self, child_id):
        return latest(self._query("attempts", partition_key=child_id, kind="placement"))

    # --- 대화 ---
    def create_conversation(self, walk, friend="lion"):
        conv = new_conversation(walk, friend)
        self._c["conversations"].create_item(conv)
        return conv

    def get_conversation(self, conversation_id):
        found = [d for d in self._query("conversations", id=conversation_id) if not _is_usage(d)]
        return found[0] if found else None

    def save_conversation(self, conv):
        self._c["conversations"].upsert_item(conv)

    def update_conversation(self, conv):
        container = self._c["conversations"]
        try:
            raw = container.read_item(item=conv["id"], partition_key=conv["child_id"])
        except CosmosResourceNotFoundError:
            return False
        if raw.get("rev", 0) != conv.get("rev", 0):
            return False
        body = {**conv, "rev": conv.get("rev", 0) + 1}
        try:
            container.replace_item(item=conv["id"], body=body, etag=raw["_etag"],
                                   match_condition=MatchConditions.IfNotModified)
        except (CosmosAccessConditionFailedError, CosmosResourceNotFoundError):
            return False
        conv["rev"] = body["rev"]
        return True

    def list_conversations(self, child_id):
        return [d for d in self._query("conversations", partition_key=child_id) if not _is_usage(d)]

    # --- 하루 모델 호출 수 ---
    def _add_usage(self, child_id: str, day: str, n: int, limit: int | None) -> bool:
        """usage 문서의 count에 n을 더한다. limit이 있고 넘게 되면 더하지 않고 False."""
        container = self._c["conversations"]
        for _ in range(CAS_TRIES):
            try:
                raw = container.read_item(item=usage_id(day), partition_key=child_id)
            except CosmosResourceNotFoundError:
                if limit is not None and n > limit:
                    return False
                try:
                    container.create_item({"id": usage_id(day), "child_id": child_id, "kind": USAGE,
                                           "day": day, "count": n})
                    return True
                except CosmosResourceExistsError:  # 다른 요청이 먼저 만들었다 → 다시 읽는다
                    continue
            if limit is not None and raw.get("count", 0) + n > limit:
                return False
            try:
                container.replace_item(item=raw["id"], body={**_clean(raw), "count": raw.get("count", 0) + n},
                                       etag=raw["_etag"], match_condition=MatchConditions.IfNotModified)
                return True
            except CosmosAccessConditionFailedError:  # 그사이 다른 요청이 늘렸다 → 다시 읽는다
                continue
        log.warning("하루 호출 수를 늘리지 못함 (계속 부딪힘)")
        return False  # 정하지 못하면 부르지 않는 쪽으로

    def _merge_usage(self, from_child_id: str, to_child_id: str, source: dict) -> None:
        """기기 파티션의 usage 문서(source)를 프로필의 같은 날짜 문서에 더한다.
        더한 원본은 프로필 문서의 merged_from에 남겨, 더한 뒤 원본 삭제가 실패해 다시 옮겨도 두 번 더하지 않는다.
        정하지 못하면 예외를 던진다 (부르는 쪽이 원본을 지우지 않고 실패로 끝나며, 다시 하면 이어서 한다)."""
        container, day, n = self._c["conversations"], source["day"], source.get("count", 0)
        for _ in range(CAS_TRIES):
            try:
                raw = container.read_item(item=usage_id(day), partition_key=to_child_id)
            except CosmosResourceNotFoundError:
                try:
                    container.create_item({"id": usage_id(day), "child_id": to_child_id, "kind": USAGE, "day": day,
                                           "count": n, "merged_from": [from_child_id]})
                    return
                except CosmosResourceExistsError:
                    continue
            merged = raw.get("merged_from") or []
            if from_child_id in merged:  # 앞선 시도에서 이미 더했다
                return
            body = {**_clean(raw), "count": raw.get("count", 0) + n, "merged_from": [*merged, from_child_id]}
            try:
                container.replace_item(item=raw["id"], body=body, etag=raw["_etag"],
                                       match_condition=MatchConditions.IfNotModified)
                return
            except CosmosAccessConditionFailedError:
                continue
        raise RuntimeError("하루 호출 수를 옮기지 못함 (계속 부딪힘)")

    def reserve_generation(self, child_id, day, limit):
        return self._add_usage(child_id, day, 1, limit)

    def generations_on(self, child_id, day):
        doc = self._read("conversations", usage_id(day), child_id)
        return doc.get("count", 0) if doc else 0

    # --- 기기 기록 연결 ---
    def claim_device(self, device_child_id, guardian_id, child_id):
        doc = device_claim(device_child_id, guardian_id, child_id)
        try:
            self._c["device_links"].create_item(doc)
        except CosmosResourceExistsError:  # 이미 누가 연결했다: 덮어쓰지 않고 그 연결을 돌려준다
            return self._read("device_links", device_child_id, device_child_id)
        return doc

    def get_device_claim(self, device_child_id):
        return self._read("device_links", device_child_id, device_child_id)

    def _delete(self, container, item_id, partition_key):
        try:
            self._c[container].delete_item(item=item_id, partition_key=partition_key)
        except CosmosResourceNotFoundError:  # 앞선 시도에서 이미 지웠다
            pass

    def move_child_records(self, from_child_id, to_child_id):
        """파티션을 넘는 트랜잭션이 없으므로 문서마다 '프로필 파티션에 같은 id로 upsert → 기기 파티션에서 삭제'.
        중간에 실패해도 다시 부르면 기기 파티션에 남은 문서만 다시 옮긴다."""
        moved = empty_counts()
        for name in ("walks", "attempts", "conversations"):
            for doc in self._query(name, partition_key=from_child_id):
                if _is_usage(doc):  # 하루 호출 수는 프로필의 같은 날짜 수에 더한다 (한 번만)
                    self._merge_usage(from_child_id, to_child_id, doc)  # 실패하면 예외 → 원본을 지우지 않음
                    self._delete(name, doc["id"], from_child_id)
                    continue
                self._c[name].upsert_item({**doc, "child_id": to_child_id})
                self._delete(name, doc["id"], from_child_id)
                moved[name] += 1
        for doc in self._query("stickers", partition_key=from_child_id):
            target = {**doc, "id": sticker_id(to_child_id, doc["day"]), "child_id": to_child_id}
            try:
                self._c["stickers"].create_item(target)
                moved["stickers"] += 1
            except CosmosResourceExistsError:  # 프로필에 같은 날짜가 있다 (또는 앞선 시도에서 옮겼다)
                moved["stickers_merged"] += 1
            self._delete("stickers", doc["id"], from_child_id)
        return moved

    # --- 탈퇴 (문서마다 지운다. 앞선 시도에서 지운 문서는 _delete가 넘어간다) ---
    def delete_child_records(self, child_id):
        deleted = {}
        for name in ("walks", "attempts", "conversations", "stickers"):
            docs = self._query(name, partition_key=child_id)
            for doc in docs:
                self._delete(name, doc["id"], child_id)
            deleted[name] = sum(1 for d in docs if not _is_usage(d))
        return deleted

    def list_device_claims(self, child_id):
        return self._query("device_links", child_id=child_id)  # 기기 id 파티션이라 교차 파티션

    def delete_device_claim(self, device_child_id):
        self._delete("device_links", device_child_id, device_child_id)

    def delete_child(self, guardian_id, child_id):
        self._delete("children", child_id, guardian_id)

    def delete_guardian(self, guardian_id, email):
        email = normalize_email(email)
        link = self._read("guardian_emails", email, email)
        if link and link["guardian_id"] == guardian_id:
            self._delete("guardian_emails", email, email)
        self._delete("guardians", guardian_id, guardian_id)

    # --- 스티커 ---
    def give_sticker(self, child_id, day):
        doc = {"id": sticker_id(child_id, day), "child_id": child_id, "day": str(day), "created_at": now_iso()}
        try:
            self._c["stickers"].create_item(doc)  # upsert가 아니라 create: 이미 있으면 409
        except CosmosResourceExistsError:
            return False
        return True

    def sticker_days(self, child_id):
        return sorted(d["day"] for d in self._query("stickers", partition_key=child_id))
