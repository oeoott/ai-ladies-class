"""두들 로컬 사진 검수. 127.0.0.1 전용이며 아동용 앱·Azure 설정을 읽지 않는다."""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import secrets
import shutil
import sqlite3
import sys
import threading
import unicodedata
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tagging"))
import photo_tagging as pt

# 두들 앱과 같은 제목 글꼴(Jua, OFL)과 로고 틀
BINARY_STATIC = {"/fonts/jua.woff": ("fonts/Jua-Regular.woff", "font/woff"),
                 "/brand-frame.png": ("brand-frame.png", "image/png")}
MAX_UPLOAD = 25 * 1024 * 1024
MAX_PIXELS = 20_000_000
REVIEW_KEYS = tuple(pt.empty_review())


class Problem(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def pending_record(name):
    intended, source = pt.intended_emotion(name)
    return {"file": name, "intended": intended, "intendedSource": source,
            "faces": None, "faceBox": None, "aiTag": None, "aiScores": None, "error": None,
            "reviewReasons": ["notAnalyzed"], "aiNeedsReview": True, **pt.empty_review()}


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.images = self.root / "images"
        self.images.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.root / "reviews.sqlite3", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE IF NOT EXISTS photos (id TEXT PRIMARY KEY, name TEXT UNIQUE, record TEXT, version INTEGER NOT NULL DEFAULT 1, analyzed INTEGER NOT NULL DEFAULT 0)")
        self.db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        self.db.commit()

    def _photo(self, row):
        if row is None:
            raise Problem("사진을 찾을 수 없어요.", 404)
        return {"id": row["id"], "version": row["version"], "analyzed": bool(row["analyzed"]),
                "record": json.loads(row["record"])}

    def get(self, ident):
        with self.lock:
            return self._photo(self.db.execute("SELECT * FROM photos WHERE id=?", (ident,)).fetchone())

    def all(self):
        with self.lock:
            return [self._photo(row) for row in self.db.execute("SELECT * FROM photos ORDER BY rowid")]

    def add(self, name, raw):
        from PIL import Image, ImageOps, UnidentifiedImageError

        name = unicodedata.normalize("NFC", name)
        if (not name or len(name) > 240 or Path(name).name != name or "/" in name or "\\" in name
                or any(ord(c) < 32 for c in name) or Path(name).suffix.lower() not in pt.EXTENSIONS):
            raise Problem("JPG·PNG·WEBP 사진 파일을 골라 주세요.")
        if not raw or len(raw) > MAX_UPLOAD:
            raise Problem("사진은 한 장에 25MB까지 올릴 수 있어요.", 413)
        try:
            with Image.open(io.BytesIO(raw)) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise Problem("사진을 2천만 화소 이하로 줄여서 올려 주세요.")
                image.load()
                # 휴대폰 사진 방향을 맞추고 EXIF 등 원본 메타데이터는 저장하지 않는다.
                normalized = ImageOps.exif_transpose(image).convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise Problem("사진 파일을 읽지 못했어요. 다른 파일로 다시 올려 주세요.") from None
        with self.lock:
            if self.db.execute("SELECT 1 FROM photos WHERE name=?", (name,)).fetchone():
                raise Problem(f"'{name}'은 이미 있어요. 이름을 바꾸거나 기존 사진을 검수해 주세요.", 409)
            ident = uuid.uuid4().hex
            target = self.images / (ident + ".jpg")
            try:
                normalized.save(target, "JPEG", quality=95)
                with self.db:
                    self.db.execute("INSERT INTO photos(id,name,record) VALUES(?,?,?)",
                                    (ident, name, json.dumps(pending_record(name), ensure_ascii=False)))
            except Exception:
                target.unlink(missing_ok=True)
                raise
            return self.get(ident)

    def edit(self, ident, data):
        with self.lock:
            photo = self.get(ident)
            if data.get("version") != photo["version"]:
                raise Problem("다른 작업에서 사진 정보가 바뀌었어요. 새로 불러온 뒤 다시 저장해 주세요.", 409)
            record = photo["record"]
            intended = data.get("intended")
            if intended not in (*pt.EMOTIONS, None):
                raise Problem("목표 감정을 다시 골라 주세요.")
            record["intended"], record["intendedSource"] = intended, "metadata" if intended else None
            if photo["analyzed"]:
                record["reviewReasons"] = pt.review_reasons(record, pt.ReviewConfig())
                record["aiNeedsReview"] = bool(record["reviewReasons"])
            action = data.get("action", "review")
            if action == "review":
                reviewer, note, tag = data.get("reviewer", ""), data.get("note", ""), data.get("tag")
                if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 100:
                    raise Problem("검수자 이름을 100자 이내로 입력해 주세요.")
                if not isinstance(note, str) or len(note) > 2000:
                    raise Problem("메모는 2,000자 이내로 적어 주세요.")
                if tag not in (*pt.EMOTIONS, "reject"):
                    raise Problem("최종 감정 또는 '사용하지 않음'을 골라 주세요.")
                record = pt.confirm(record, tag, reviewer.strip(), note.strip() or None)
            elif action == "unconfirm":
                record.update(pt.empty_review())
            elif action != "intended":
                raise Problem("지원하지 않는 작업이에요.")
            with self.db:
                self.db.execute("UPDATE photos SET record=?,version=version+1 WHERE id=?",
                                (json.dumps(record, ensure_ascii=False), ident))
            return self.get(ident)

    def analyzed(self, ident, record):
        with self.lock:
            current = self.get(ident)["record"]
            # 분석 중 사람이 확정하거나 목표 감정을 바꿔도 그 내용을 보존한다.
            record.update({key: current[key] for key in (*REVIEW_KEYS, "intended", "intendedSource")})
            record["reviewReasons"] = pt.review_reasons(record, pt.ReviewConfig())
            record["aiNeedsReview"] = bool(record["reviewReasons"])
            with self.db:
                self.db.execute("UPDATE photos SET record=?,analyzed=1,version=version+1 WHERE id=?",
                                (json.dumps(record, ensure_ascii=False), ident))

    def model_info(self, info=None):
        with self.lock:
            if info is not None:
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO settings VALUES('model',?)", (json.dumps(info),))
            row = self.db.execute("SELECT value FROM settings WHERE key='model'").fetchone()
            return json.loads(row[0]) if row else {"id": pt.MODEL_ID, "revision": None, "loaded": False}

    def export(self):
        return pt.build_document([p["record"] for p in self.all()], pt.ReviewConfig(), self.model_info())


def load_engine():
    missing = [name for name in ("torch", "transformers", "cv2") if importlib.util.find_spec(name) is None]
    if missing:
        raise Problem("AI 분석 도구가 아직 설치되지 않았어요. 실행 안내의 'AI 도구 설치'를 한 번 진행해 주세요. 사진 검수와 저장은 계속할 수 있어요.")
    classify, info = pt.hf_classifier(device=-1)
    return pt.opencv_detector(), classify, info


class App:
    def __init__(self, root, engine_loader=load_engine):
        self.store = Store(root)
        self.token = secrets.token_urlsafe(32)
        self.engine_loader, self.engine = engine_loader, None
        self.job_lock = threading.Lock()
        self.job = {"running": False, "done": 0, "total": 0, "message": "", "error": None}

    def state(self):
        photos = self.store.all()
        with self.job_lock:
            job = dict(self.job)
        deps = all(importlib.util.find_spec(n) is not None for n in ("torch", "transformers", "cv2"))
        return {"photos": photos, "emotions": pt.LABELS_KO, "job": job,
                "modelReady": self.engine is not None, "dependenciesReady": deps,
                "freeMB": shutil.disk_usage(self.store.root).free // (1024 * 1024)}

    def analyze(self, ident=None):
        targets = [self.store.get(ident)] if ident else [p for p in self.store.all() if not p["analyzed"]]
        if not targets:
            raise Problem("새로 분석할 사진이 없어요. 다시 분석하려면 사진을 골라 주세요.")
        with self.job_lock:
            if self.job["running"]:
                raise Problem("이미 분석 중이에요. 잠시 기다려 주세요.", 409)
            self.job = {"running": True, "done": 0, "total": len(targets), "message": "AI 모델을 준비하고 있어요. 처음에는 내려받는 시간이 필요해요.", "error": None}
        threading.Thread(target=self._work, args=(targets,), daemon=True).start()

    def _work(self, targets):
        try:
            if self.engine is None:
                self.engine = self.engine_loader()
                self.store.model_info(self.engine[2])
            detect, classify, _ = self.engine
            for photo in targets:
                with self.job_lock:
                    self.job["message"] = photo["record"]["file"] + " 분석 중"
                record = self.store.get(photo["id"])["record"]
                meta = {"intendedEmotion": record["intended"]} if record["intended"] else None
                try:
                    image = pt.load_rgb(self.store.images / (photo["id"] + ".jpg"))
                    result = pt.tag_image(record["file"], image, detect, classify, pt.ReviewConfig(), meta)
                except Exception:
                    result = {**pending_record(record["file"]), "error": "fileError"}
                self.store.analyzed(photo["id"], result)
                with self.job_lock:
                    self.job["done"] += 1
            with self.job_lock:
                self.job["message"] = "분석을 마쳤어요. 사진마다 최종 감정을 확인해 주세요."
        except Exception as error:
            with self.job_lock:
                self.job["error"] = error.message if isinstance(error, Problem) else "AI 모델을 불러오지 못했어요. 인터넷 연결·남은 저장 공간과 실행 안내를 확인한 뒤 다시 분석해 주세요."
        finally:
            with self.job_lock:
                self.job["running"] = False


class Handler(BaseHTTPRequestHandler):
    server_version = "MaeumReview/1"

    def log_message(self, *_):
        pass  # 사진 이름·검수 메모를 터미널에 기록하지 않는다.

    def reply(self, status, content, mime="application/json; charset=utf-8", extra=None):
        if not isinstance(content, bytes):
            content = (json.dumps(content, ensure_ascii=False) if not isinstance(content, str) else content).encode()
        self.send_response(status)
        headers = {"Content-Type": mime, "Content-Length": str(len(content)), "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                   "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}
        headers.update(extra or {})
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def guarded(self, mutate=False):
        # DNS 리바인딩과 다른 사이트에서 보내는 로컬 API 변경 요청을 거부한다.
        allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        host = self.headers.get("Host", "")
        if host not in allowed:
            raise Problem("127.0.0.1 주소로 페이지를 열어 주세요.", 403)
        if mutate:
            origin = self.headers.get("Origin")
            if origin and origin not in {"http://" + h for h in allowed}:
                raise Problem("다른 사이트에서는 검수 내용을 바꿀 수 없어요.", 403)
            if not secrets.compare_digest(self.headers.get("X-Review-Token", ""), self.server.app.token):
                raise Problem("페이지를 새로고침한 뒤 다시 시도해 주세요.", 403)

    def do_GET(self):
        try:
            self.guarded()
            route = urlsplit(self.path).path
            app = self.server.app
            if route == "/api/state":
                return self.reply(200, app.state())
            if route == "/api/export":
                return self.reply(200, app.store.export(), extra={"Content-Disposition": 'attachment; filename="photo_tags_local.json"'})
            if route.startswith("/api/image/"):
                ident = route.rsplit("/", 1)[-1]
                app.store.get(ident)
                return self.reply(200, (app.store.images / (ident + ".jpg")).read_bytes(), "image/jpeg")
            static = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8")}
            if route in BINARY_STATIC:
                name, mime = BINARY_STATIC[route]
                return self.reply(200, (HERE / "static" / name).read_bytes(), mime,
                                  extra={"Cache-Control": "max-age=86400"})
            if route not in static:
                raise Problem("페이지를 찾을 수 없어요.", 404)
            name, mime = static[route]
            body = (HERE / "static" / name).read_text(encoding="utf-8")
            if name == "index.html":
                body = body.replace("__REVIEW_TOKEN__", app.token)
            self.reply(200, body, mime)
        except Problem as error:
            self.reply(error.status, {"error": error.message})
        except (OSError, sqlite3.Error):
            self.reply(500, {"error": "저장 파일을 읽지 못했어요. 남은 공간과 폴더 접근 권한을 확인해 주세요."})

    def do_POST(self):
        try:
            self.guarded(mutate=True)
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise Problem("요청 크기를 확인하지 못했어요.") from None
            if length <= 0 or length > MAX_UPLOAD:
                raise Problem("파일은 25MB까지 올릴 수 있어요.", 413)
            raw = self.rfile.read(length)
            url = urlsplit(self.path)
            app = self.server.app
            if url.path == "/api/photos":
                name = parse_qs(url.query).get("name", [""])[0]
                return self.reply(201, app.store.add(name, raw))
            if length > 20_000:
                raise Problem("요청이 너무 커요.", 413)
            try:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError()
            except (ValueError, UnicodeDecodeError):
                raise Problem("입력 내용을 확인하지 못했어요.") from None
            if url.path == "/api/analyze":
                app.analyze(data.get("id"))
                return self.reply(202, {"ok": True})
            if url.path.startswith("/api/review/"):
                return self.reply(200, app.store.edit(url.path.rsplit("/", 1)[-1], data))
            raise Problem("지원하지 않는 작업이에요.", 404)
        except Problem as error:
            self.reply(error.status, {"error": error.message})
        except (OSError, sqlite3.Error):
            self.reply(507, {"error": "저장하지 못했어요. 남은 공간과 폴더 접근 권한을 확인한 뒤 다시 시도해 주세요."})


def make_server(root, port=5174, engine_loader=load_engine):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = App(root, engine_loader)
    return server


def main():
    parser = argparse.ArgumentParser(description="두들 로컬 사진 검수")
    parser.add_argument("--port", type=int, default=5174)
    parser.add_argument("--open", action="store_true", help="기본 브라우저에서 열기")
    parser.add_argument("--data-dir", type=Path, default=Path.home() / "Library" / "Application Support" / "MaeumPhotoReview")
    args = parser.parse_args()
    try:
        server = make_server(args.data_dir, args.port)
    except OSError:
        parser.exit(1, "페이지를 시작하지 못했어요. 같은 주소에 켜진 서버와 저장 공간을 확인해 주세요.\n")
    print(f"두들 사진 검수: http://127.0.0.1:{server.server_port}/", flush=True)
    print("종료하려면 이 창에서 Control+C를 누르세요. 검수 내용은 컴퓨터에 남아요.", flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{server.server_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
