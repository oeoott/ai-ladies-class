"""실제 모델 대신 가짜 엔진으로 로컬 검수 API의 저장·보존 동작을 확인한다."""
import http.client
import importlib.util
import io
import json
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote

import pytest

Image = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("maeum_photo_admin_tested", ROOT / "admin" / "server.py")
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)


def image_bytes():
    stream = io.BytesIO()
    Image.new("RGB", (160, 180), "#e0e9d7").save(stream, "PNG")
    return stream.getvalue()


def fake_engine():
    def classify(_):
        return [{"label": key, "score": .94 if key == "happy" else .01} for key in admin.pt.MODEL_LABELS]
    return lambda image: [(10, 10, 100, 100)], classify, {"id": "fake", "revision": "test"}


@pytest.fixture
def site(tmp_path):
    server = admin.make_server(tmp_path, 0, fake_engine)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def request(method, path, data=None, headers=None, token=True):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode() if data is not None else None
        h = {"Content-Type": "application/json"}
        if token:
            h["X-Review-Token"] = server.app.token
        h.update(headers or {})
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        conn.request(method, path, raw, h)
        response = conn.getresponse()
        body = response.read()
        result = json.loads(body) if response.getheader("Content-Type", "").startswith("application/json") else body
        code, response_headers = response.status, dict(response.getheaders())
        conn.close()
        return code, result, response_headers

    yield server.app, request
    server.shutdown()
    server.server_close()
    thread.join()
    server.app.store.db.close()


def add(request, name="test_joy.png"):
    status, photo, _ = request("POST", "/api/photos?name=" + quote(name), image_bytes())
    assert status == 201
    return photo


def wait_done(app):
    deadline = time.monotonic() + 5
    while app.state()["job"]["running"] and time.monotonic() < deadline:
        time.sleep(.01)
    assert not app.state()["job"]["running"]


def test_http_upload_manual_confirm_export_and_persistence(site, tmp_path):
    app, request = site
    photo = add(request, "사진_joy.png")
    assert photo["record"]["confirmedTag"] is None
    assert photo["record"]["reviewReasons"] == ["notAnalyzed"]
    payload = {"version": photo["version"], "intended": "joy", "tag": "sad", "reviewer": "검수자", "note": "직접 확인"}
    status, saved, _ = request("POST", "/api/review/" + photo["id"], payload)
    assert status == 200
    assert saved["record"]["confirmedTag"] == "sad" and saved["record"]["aiTag"] is None
    other = add(request, "next_sad.png")
    status, document, headers = request("GET", "/api/export")
    assert status == 200 and document["format"] == "photo-tags-v1"
    assert document["summary"]["confirmed"] == 1 and document["summary"]["photos"] == 2
    assert document["records"][1]["confirmedTag"] is None
    assert "attachment" in headers["Content-Disposition"]
    restored = admin.Store(tmp_path)
    assert restored.get(photo["id"])["record"]["reviewNote"] == "직접 확인"
    assert restored.get(other["id"])["record"]["confirmedTag"] is None
    restored.db.close()


def test_analysis_never_confirms_and_keeps_existing_review(site):
    app, request = site
    photo = add(request)
    app.store.edit(photo["id"], {"version": 1, "intended": "sad", "tag": "sad", "reviewer": "A"})
    assert request("POST", "/api/analyze", {})[0] == 202
    wait_done(app)
    updated = app.store.get(photo["id"])
    assert updated["record"]["aiTag"] == "joy"
    assert updated["record"]["confirmedTag"] == "sad"
    assert updated["record"]["intended"] == "sad" and updated["record"]["reviewReasons"] == ["mismatch"]
    assert updated["analyzed"]
    assert request("POST", "/api/analyze", {})[0] == 400  # 새 사진만


def test_review_during_analysis_is_not_overwritten(site):
    app, request = site
    started, release = threading.Event(), threading.Event()
    detect, classify, info = fake_engine()

    def delayed(image):
        started.set()
        assert release.wait(3)
        return classify(image)

    app.engine_loader = lambda: (detect, delayed, info)
    photo = add(request)
    app.analyze()
    assert started.wait(2)
    try:
        app.store.edit(photo["id"], {"version": 1, "intended": "fear", "tag": "reject", "reviewer": "B"})
        assert request("POST", "/api/analyze", {})[0] == 409
    finally:
        release.set()
    wait_done(app)
    result = app.store.get(photo["id"])["record"]
    assert result["confirmedTag"] == "reject" and result["confirmedBy"] == "B"
    assert result["intended"] == "fear"


def test_failed_engine_leaves_photos_pending_and_retryable(site):
    app, request = site

    def fail():
        raise admin.Problem("모델 설치가 필요해요.")

    app.engine_loader = fail
    photo = add(request)
    app.analyze()
    wait_done(app)
    assert app.state()["job"]["error"] == "모델 설치가 필요해요."
    assert not app.store.get(photo["id"])["analyzed"]
    app.engine_loader = fake_engine
    app.analyze()
    wait_done(app)
    assert app.store.get(photo["id"])["record"]["aiTag"] == "joy"


def test_no_face_does_not_invent_emotion(site):
    app, request = site

    def should_not_run(_):
        raise AssertionError("noFace면 분류기에 넣지 않는다")

    app.engine_loader = lambda: (lambda _: [], should_not_run, {"id": "fake"})
    photo = add(request)
    app.analyze()
    wait_done(app)
    record = app.store.get(photo["id"])["record"]
    assert record["error"] == "noFace" and record["aiScores"] is None and record["aiTag"] is None
    assert record["confirmedTag"] is None


def test_upload_rejects_bad_files_traversal_and_duplicate_without_overwrite(site):
    app, request = site
    photo = add(request)
    before = (app.store.images / (photo["id"] + ".jpg")).read_bytes()
    assert request("POST", "/api/photos?name=test_joy.png", image_bytes())[0] == 409
    assert request("POST", "/api/photos?name=" + quote("../escape.png"), image_bytes())[0] == 400
    assert request("POST", "/api/photos?name=broken.png", b"not an image")[0] == 400
    assert request("POST", "/api/photos?name=script.html", image_bytes())[0] == 400
    assert before == (app.store.images / (photo["id"] + ".jpg")).read_bytes()
    status, content, headers = request("GET", "/api/image/" + photo["id"])
    assert status == 200 and headers["Content-Type"] == "image/jpeg"
    assert Image.open(io.BytesIO(content)).size == (160, 180)
    assert len(app.store.all()) == 1


def test_revision_conflict_and_review_validation(site):
    app, request = site
    photo = add(request)
    path = "/api/review/" + photo["id"]
    payload = {"version": 1, "intended": None, "tag": "joy", "reviewer": "  "}
    assert request("POST", path, payload)[0] == 400
    payload["reviewer"] = "A"
    payload["tag"] = None
    assert request("POST", path, payload)[0] == 400
    payload["tag"] = "joy"
    assert request("POST", path, payload)[0] == 200
    assert request("POST", path, payload)[0] == 409
    latest = app.store.get(photo["id"])
    assert request("POST", path, {"version": latest["version"], "intended": None, "action": "unconfirm"})[0] == 200
    assert app.store.get(photo["id"])["record"]["confirmedTag"] is None


def test_local_host_origin_and_token_protect_mutations(site):
    app, request = site
    assert request("GET", "/", headers={"Host": "other.example"})[0] == 403
    assert request("POST", "/api/analyze", {}, token=False)[0] == 403
    assert request("POST", "/api/analyze", {}, headers={"Origin": "https://other.example"})[0] == 403
    status, page, headers = request("GET", "/")
    assert status == 200 and b"__REVIEW_TOKEN__" not in page
    assert app.token.encode() in page
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert request("GET", "/../server.py")[0] == 404
    assert request("POST", "/api/analyze", b"[1]")[0] == 400
