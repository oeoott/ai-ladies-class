"""AI Hub 기준 사진 고르기: 가짜 라벨·가짜 zip으로만 검사한다 (실제 사진 없음)."""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mirror"))
import select_aihub as sel  # noqa: E402


def row(person, ko, n, age=30, prof="전문인", side=800, agree=True):
    box = {"minX": 0, "minY": 0, "maxX": side, "maxY": side}
    label = ko if agree else "당황"
    return {"filename": f"{person}_여_{age}_{ko}_실외_2020-{n:03d}.jpg", "gender": "여", "age": age, "isProf": prof,
            "faceExp_uploader": ko, "_set": ko,
            "annot_A": {"boxes": box, "faceExp": ko}, "annot_B": {"boxes": box, "faceExp": ko},
            "annot_C": {"boxes": box, "faceExp": label}}


def full(person, **kw):
    return [row(person, "중립", 1, **kw), row(person, "중립", 2, **kw), row(person, "기쁨", 3, **kw),
            row(person, "분노", 4, **kw), row(person, "슬픔", 5, **kw)]


def test_picks_adults_with_agreed_labels_and_big_faces_and_separate_rest():
    rows = full("pro") + full("amateur", prof="일반인") + full("teen", age=10) + full("small", side=200) \
        + full("argued", agree=False)
    people = sel.choose(rows, ["joy", "anger", "neutral"], 10)
    assert [p["person"] for p in people] == ["pro", "amateur"]  # 전문인 먼저, 10대·작은 얼굴·판정 불일치 제외
    pro = people[0]
    assert pro["id"] == "a01" and set(pro["photos"]) == {"rest", "joy", "anger", "neutral"}
    assert pro["photos"]["rest"] != pro["photos"]["neutral"]


def test_needs_every_requested_feeling_and_only_photos_in_the_given_zips():
    rows = full("p1") + [r for r in full("p2") if r["_set"] != "분노"]
    assert [p["person"] for p in sel.choose(rows, ["joy", "anger"], 10)] == ["p1"]
    available = {r["filename"] for r in full("p2")}
    assert sel.choose(rows, ["joy"], 10, available)[0]["person"] == "p2"


def test_zip_names_without_the_utf8_flag_are_read_as_korean_windows_encoding():
    name = "a_여_30_기쁨_실외.jpg"
    legacy = zipfile.ZipInfo(name.encode("cp949").decode("cp437"))  # zipfile이 UTF-8 표시 없는 이름을 읽은 모양
    legacy.flag_bits = 0
    assert sel.entry_name(legacy) == name
    modern = zipfile.ZipInfo(name)
    modern.flag_bits = 0x800
    assert sel.entry_name(modern) == name


def test_roles_split_target_star_eval():
    ids = [f"a{i:02d}" for i in range(1, 11)]
    assert sel.roles(ids) == {"target": ids[:5], "star": ids[5:8], "eval": ids[8:]}


def test_extracts_only_chosen_photos_with_korean_names_outside_the_repo(tmp_path):
    rows = full("p1") + full("p2")
    labels = tmp_path / "[라벨]EMOIMG_test.json"
    labels.write_text(json.dumps([{k: v for k, v in r.items() if k != "_set"} for r in rows], ensure_ascii=False),
                      encoding="utf-8")
    source = tmp_path / "src.zip"
    with zipfile.ZipFile(source, "w") as z:
        for r in rows:
            z.writestr("EMOIMG/" + r["filename"], b"jpg:" + r["filename"].encode())
    # 라벨 파일 이름에 감정이 없으면 업로더 감정으로 나눈다
    assert {r["_set"] for r in sel.load_labels(labels)} == {"중립", "기쁨", "분노", "슬픔"}
    out = tmp_path / "photos"
    assert sel.main(["--labels", str(labels), "--sources", str(source), "--emotions", "joy", "--out", str(out)]) == 0
    assert sorted(f.name for f in out.glob("*.jpg")) == ["a01_joy.jpg", "a01_rest.jpg", "a02_joy.jpg", "a02_rest.jpg"]
    assert (out / "a01_joy.jpg").read_bytes().startswith(b"jpg:")
    assert json.loads((out / "selection.json").read_text(encoding="utf-8"))["roles"]["target"] == ["a01", "a02"]
    inside = sel.ROOT / "ai" / "tmp-photos"
    assert sel.main(["--labels", str(labels), "--sources", str(source), "--out", str(inside)]) == 2
    assert not inside.exists()
    assert sel.main(["--labels", str(labels), "--emotions", "surprise"]) == 2  # 이 데이터에 없는 감정


def test_plan_first_then_extract_one_zip_at_a_time(tmp_path):
    rows = full("p1") + full("p2")
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps([{k: v for k, v in r.items() if k != "_set"} for r in rows], ensure_ascii=False),
                      encoding="utf-8")
    out = tmp_path / "photos"
    assert sel.main(["--labels", str(labels), "--emotions", "joy,anger", "--out", str(out)]) == 0
    assert (out / "selection.json").exists() and not list(out.glob("*.jpg"))  # 고르기만
    for ko in ("기쁨", "분노", "중립"):  # 감정마다 zip 하나씩 (받고 꺼내고 지우기)
        zpath = tmp_path / f"{ko}.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            for r in rows:
                if r["_set"] == ko:
                    z.writestr(r["filename"], b"x")
        assert sel.main(["--out", str(out), "--sources", str(zpath)]) == 0
        zpath.unlink()
    assert sorted(f.name for f in out.glob("*.jpg")) == [
        "a01_anger.jpg", "a01_joy.jpg", "a01_rest.jpg", "a02_anger.jpg", "a02_joy.jpg", "a02_rest.jpg"]
    assert sel.main(["--out", str(tmp_path / "empty")]) == 2  # 목록도 라벨도 없음
