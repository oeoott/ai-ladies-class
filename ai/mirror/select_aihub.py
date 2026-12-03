"""AI Hub 「한국인 감정인식을 위한 복합 영상」에서 표정 거울 기준 사진을 고른다.

라벨(JSON)로 사람과 사진을 고르고, 원천 zip에서 고른 사진만 꺼낸다 (zip 전체를 풀지 않는다).
결과 폴더의 사진 이름은 extract_blendshapes.py 규칙({사람}_{감정}.jpg)을 따른다.

- 감정 대응(같은 뜻만, AI Hub 이름 → 마음숲 이름): 기쁨→기쁨(joy), 분노→화남(anger), 슬픔→슬픔(sad), 중립→무표정(neutral).
  보정용 평소 얼굴(rest)은 같은 사람의 다른 중립 사진.
  당황·불안·상처는 마음숲 감정(놀람·두려움·혐오)과 뜻이 달라 쓰지 않는다.
- 고르는 기준: 20세 이상, 어노테이터 3명이 모두 그 감정으로 판정, 얼굴 상자의 짧은 변 MIN_FACE 이상,
  전문인(배우) 우선, 원천 zip에 실제로 있는 사진만. 사람마다 rest + 요청 감정이 다 있어야 한다.
- 파일 이름 맨 앞의 긴 코드를 사람 구분 값으로 쓴다 (같은 코드가 7감정에 모두 나온다).

사진은 실제 사람 얼굴이다. 결과 폴더는 저장소 밖에 둔다 (저장소 안이면 멈춘다). 저장소에는 blendshape 숫자만 넣는다.

    # 고르기 (라벨만, 작음): selection.json을 결과 폴더에 저장
    python ai/mirror/select_aihub.py --labels <라벨 zip 폴더> --emotions joy,anger --persons 12 --out ~/maeum-mirror-photos
    # 원천 zip을 하나씩 받아 꺼내기 → 끝나면 그 zip은 지워도 된다 (디스크 절약)
    python ai/mirror/select_aihub.py --out ~/maeum-mirror-photos --sources <원천 zip 하나>
    python ai/mirror/extract_blendshapes.py ~/maeum-mirror-photos --out docs/ai/mirror/blendshapes.json
"""
import argparse
import json
import re
import shutil
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KO_TO_CODE = {"기쁨": "joy", "분노": "anger", "슬픔": "sad", "중립": "neutral"}
CODE_TO_KO = {v: k for k, v in KO_TO_CODE.items()}
MIN_AGE = 20
MIN_FACE = 400  # 얼굴 상자 짧은 변(px)
ANNOTATORS = ("annot_A", "annot_B", "annot_C")


def entry_name(info: zipfile.ZipInfo) -> str:
    """zip 안 파일 이름. UTF-8 표시가 없으면 한국어 Windows 인코딩(cp949)으로 다시 읽는다."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def load_labels(path: Path) -> list[dict]:
    """라벨 zip 또는 JSON(폴더면 안의 전부). 행마다 원래 감정(_set)을 붙인다."""
    # 폴더면 라벨 zip([라벨]…zip)과 JSON만 (같은 폴더의 원천 zip은 건너뜀)
    files = sorted(f for f in path.glob("*.zip") if "라벨" in f.name) + sorted(path.glob("*.json")) if path.is_dir() else [path]
    rows = []
    for f in files:
        if f.suffix == ".zip":
            with zipfile.ZipFile(f) as z:
                items = [(entry_name(i), z.read(i)) for i in z.infolist() if entry_name(i).endswith(".json")]
        else:
            items = [(f.name, f.read_bytes())]
        for name, data in items:
            label = re.search(r"(기쁨|당황|분노|불안|상처|슬픔|중립)", f.name + name)
            for r in json.loads(data.decode("utf-8")):
                rows.append({**r, "_set": label.group(1) if label else r.get("faceExp_uploader")})
    return rows


def person_of(row: dict) -> str:
    return row["filename"].split("_")[0]


def agreed(row: dict) -> bool:
    return all((row.get(a) or {}).get("faceExp") == row["_set"] for a in ANNOTATORS) and row.get("faceExp_uploader") == row["_set"]


def face_side(row: dict) -> float:
    b = (row.get("annot_A") or {}).get("boxes") or {}
    try:
        return min(b["maxX"] - b["minX"], b["maxY"] - b["minY"])
    except KeyError:
        return 0.0


def usable(row: dict) -> bool:
    return isinstance(row.get("age"), int) and row["age"] >= MIN_AGE and agreed(row) and face_side(row) >= MIN_FACE


def index_sources(sources: list[Path]) -> dict[str, tuple[Path, zipfile.ZipInfo]]:
    """원천 zip의 파일 이름(마지막 부분) → (zip, 항목)."""
    found = {}
    for src in sources:
        with zipfile.ZipFile(src) as z:
            for info in z.infolist():
                if not info.is_dir():
                    found[entry_name(info).rsplit("/", 1)[-1]] = (src, info)
    return found


def choose(rows: list[dict], emotions: list[str], persons: int, available: set[str] | None = None) -> list[dict]:
    """사람마다 {id, person, professional, photos: {rest|감정: 원본 파일 이름}}. 전문인·얼굴 큰 순."""
    by = defaultdict(lambda: defaultdict(list))
    prof = {}
    for r in rows:
        if r["_set"] not in KO_TO_CODE or not usable(r):
            continue
        if available is not None and r["filename"] not in available:
            continue
        by[person_of(r)][r["_set"]].append(r)
        prof[person_of(r)] = r.get("isProf") == "전문인"
    picked = []
    for person, sets in by.items():
        neutral = sorted(sets.get("중립", []), key=face_side, reverse=True)
        need_rest = 2 if "neutral" in emotions else 1  # rest와 neutral은 다른 사진이어야 한다
        if len(neutral) < need_rest or any(not sets.get(CODE_TO_KO[e]) for e in emotions if e != "neutral"):
            continue
        photos = {"rest": neutral[0]["filename"]}
        for e in emotions:
            pool = neutral[1:] if e == "neutral" else sorted(sets[CODE_TO_KO[e]], key=face_side, reverse=True)
            photos[e] = pool[0]["filename"]
        size = min(face_side(r) for s in sets.values() for r in s if r["filename"] in photos.values())
        picked.append({"person": person, "professional": prof[person], "size": size, "photos": photos})
    picked.sort(key=lambda p: (not p["professional"], -p["size"], p["person"]))
    return [{**p, "id": f"a{i + 1:02d}"} for i, p in enumerate(picked[:persons])]


def roles(ids: list[str]) -> dict[str, list[str]]:
    """기준 5명, 별 기준 3명, 나머지는 최종 평가 (mirror-baseline.mjs 인자)."""
    return {"target": ids[:5], "star": ids[5:8], "eval": ids[8:]}


def extract(people: list[dict], index: dict, out: Path) -> tuple[int, list[str]]:
    """고른 사진 중 이 zip들에 있는 것만 꺼낸다. 이미 꺼낸 사진은 건너뛴다. (꺼낸 수, 아직 없는 원본 이름)."""
    done, missing = 0, []
    for p in people:
        for emotion, name in p["photos"].items():
            target = out / f"{p['id']}_{emotion}.jpg"
            if target.exists():
                continue
            if name not in index:
                missing.append(name)
                continue
            src, info = index[name]
            with zipfile.ZipFile(src) as z, z.open(info) as f, open(target, "wb") as w:
                shutil.copyfileobj(f, w)
            done += 1
    return done, missing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AI Hub 감정 사진에서 표정 거울 기준 사진 고르기",
                                 epilog="디스크가 부족하면: 1) --labels와 --out만으로 고르기(selection.json 저장) "
                                        "2) 원천 zip을 하나씩 받아 --out과 --sources로 꺼내고 zip을 지운다.")
    ap.add_argument("--labels", type=Path, help="라벨 zip·JSON 파일 또는 폴더 (out에 selection.json이 있으면 생략)")
    ap.add_argument("--sources", type=Path, nargs="*", default=[], help="원천 zip (하나씩 줘도 된다)")
    ap.add_argument("--emotions", default="joy,anger", help=f"쓸 감정 ({','.join(KO_TO_CODE.values())})")
    ap.add_argument("--persons", type=int, default=10)
    ap.add_argument("--out", type=Path, help="사진을 꺼낼 폴더 (저장소 밖). 고른 목록 selection.json도 여기 둔다")
    a = ap.parse_args(argv)
    emotions = [e.strip() for e in a.emotions.split(",") if e.strip()]
    bad = [e for e in emotions if e not in CODE_TO_KO]
    if bad:
        print(f"이 데이터에 없는 감정: {', '.join(bad)} (쓸 수 있는 것: {', '.join(CODE_TO_KO)})", file=sys.stderr)
        return 2
    if a.out and a.out.resolve().is_relative_to(ROOT):
        print("사진은 실제 얼굴이라 저장소 안에 꺼내지 않아요. 저장소 밖 폴더를 주세요.", file=sys.stderr)
        return 2
    saved = a.out / "selection.json" if a.out else None
    index = index_sources(a.sources) if a.sources else {}
    if saved and saved.exists() and a.labels is None:
        plan = json.loads(saved.read_text(encoding="utf-8"))  # 앞서 고른 목록으로 이어서 꺼낸다
        emotions, people = plan["emotions"], plan["people"]
    elif a.labels is None:
        print("--labels가 필요해요 (out에 selection.json이 없어요).", file=sys.stderr)
        return 2
    else:
        rows = load_labels(a.labels)
        # 원천 zip을 함께 주면 그 안에 있는 사진으로만 고른다. 고르기만 할 때는 라벨 전체에서 고른다
        people = choose(rows, emotions, a.persons, set(index) if index else None)
        print(f"라벨 {len(rows)}개, 고른 사람 {len(people)}명 (요청 {a.persons}명), 감정 rest+{','.join(emotions)}",
              file=sys.stderr)
        if len(people) < 9:
            print("주의: 기준 5 + 별 기준 3 + 평가 1명 이상(9명)이 안 돼요. 원천 zip을 더 주거나 감정을 줄여요.", file=sys.stderr)
    split = roles([p["id"] for p in people])
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps({"emotions": emotions, "roles": split, "people": people},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
        if index:
            done, missing = extract(people, index, a.out)
            print(f"이번에 꺼낸 사진 {done}장, 아직 없는 사진 {len(missing)}장 → {a.out}", file=sys.stderr)
            if not missing:
                print("모든 사진을 꺼냈어요. 원천 zip은 지워도 돼요.", file=sys.stderr)
    print(json.dumps({"emotions": emotions, "roles": split,
                      "people": [{"id": p["id"], "professional": p["professional"]} for p in people]},
                     ensure_ascii=False, indent=1))
    return 0

if __name__ == "__main__":
    sys.exit(main())
