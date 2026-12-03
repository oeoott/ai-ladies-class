"""ai/tagging/photo_tagging.py를 담아 Colab 노트북 photo_tagging.ipynb를 만든다.
모듈을 고친 뒤에는 `python ai/colab/build_notebook.py`를 다시 실행한다 (테스트가 둘이 같은지 확인함)."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE = HERE.parent / "tagging" / "photo_tagging.py"
OUT = HERE / "photo_tagging.ipynb"
SETUP = HERE / "opencv_setup.py"
REVIEW = HERE / "photo_review.py"


def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def code(text):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.strip("\n").splitlines(keepends=True)}


CELLS = [
    md("""
# 마음숲 학습 1 — 감정 카드 사진 태깅 (trpakov/vit-face-expression)

생성한 **가상 성인 얼굴 사진**에 7감정 태그를 **추천**하고, 사람이 검수해 JSON으로 내려받는다.

| 감정 코드 | anger | disgust | fear | joy | neutral | sad | surprise |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 이름 | 화남 | 혐오 | 두려움 | 기쁨 | 무표정 | 슬픔 | 놀람 |

- 모델 라벨(angry·happy 등)은 위 코드로 바꾼다 (happy → joy, angry → anger). 실행할 때 모델 config의 라벨을 다시 확인한다.
- 넣지 않는 것: 삽화·캐릭터·상황 그림, 실제 아동 사진.
- **모델 추천(aiTag)·생성 의도(intended)·사람 검수(confirmedTag)는 서로 다른 칸이다.** 검수 전 결과를 확정으로 쓰지 않는다.
- **모델 점수로 퀴즈 난이도를 정하지 않는다.** 난이도는 팀·특수교사가 검수 후 정한다.
- 이 모델은 FER2013으로 학습됐다. 여기 결과는 성인 사진에 대한 추천이고 **아동 대상 성능 검증이 아니다.**

순서: 1 설치 → 2 도구 → 3 모델 → 4 검수 화면 열기. 이후에는 화면의 버튼으로 작업한다.
"""),
    md("## 1. 설치 (런타임: CPU로 충분, GPU면 더 빠름)\n"
       "얼굴 검출기는 OpenCV 4를 사용한다. OpenCV 5에서는 필요한 Haar 검출 기능이 기본 패키지에서 빠졌다.\n"
       "정상인 OpenCV 4는 그대로 사용하고, 호환되지 않으면 4.11.0.86을 설치·검사한다.\n"
       "설치 성공 후 이전 cv2가 메모리에 남은 경우에만 **세션 다시 시작을 한 번** 하고 이 셀을 다시 실행한다."),
    "OPENCV_SETUP_CELL",
    md("## 2. 도구 준비와 불러오기\n"
       "이 셀 하나가 내장된 도구 파일을 만들고 불러온다. 별도로 photo_tagging을 설치·업로드할 필요가 없다.\n"
       "런타임에 다시 연결했거나 작업 폴더가 바뀌어도 이 셀을 다시 실행하면 된다.\n"
       "도구는 저장소 `ai/tagging/photo_tagging.py`와 같다. 고치려면 저장소 파일을 고치고 `ai/colab/build_notebook.py`로 노트북을 다시 만든다."),
    None,  # 도구 소스 + 파일 생성 + 가져오기를 한 셀에서 실행

    md("## 3. 모델 불러오기\n라벨이 예상과 다르면 여기서 멈춘다."),
    code("""
classify, model_info = pt.hf_classifier()  # 특정 버전으로 고정하려면 revision="커밋 해시"
detect = pt.opencv_detector()
model_info
"""),
    md("""
## 4. 검수 화면 열기
아래 셀을 실행하면 노트북 안에 마음숲 검수 페이지가 열린다. 이후에는 화면에서 작업한다.

1. **사진 추가**로 가상 성인 사진을 올린다. 파일 이름의 의도한 감정도 표시된다 (`p01_joy.png`).
2. **새 사진 분석**을 누른다. 기존에 검수한 결과는 유지하고 새 사진만 분석한다.
3. 사진과 AI 추천을 살펴보고 검수자 이름·최종 감정을 고른 뒤 **검수 저장 · 다음**을 누른다. 제외할 사진은 '사용하지 않음'을 고른다.
4. **JSON 내려받기**로 보관한다. 미검수 사진은 미확정으로 포함되며, AI 추천이 자동 확정되지는 않는다.

이 Colab 런타임에서 처리하며 별도 공개 웹주소나 관리자 서버를 만들지 않는다.
기존 PHOTO_DIR·records·metadata가 있으면 이어서 표시한다. 런타임 종료 전 JSON과 사진을 따로 보관한다.
"""),
    "REVIEW_PAGE_CELL",
    md("""
## 전달 절차
1. 내려받은 `photo_tags_*.json`을 AI 담당에게 전달한다 (사진 원본은 팀 드라이브, 저장소에 넣지 않음).
2. AI 담당은 `docs/ai/tagging/`에 결과를 두고, **confirmedTag가 있고 reject가 아닌 사진만** 콘텐츠 후보로 쓴다.
3. 앱에 넣을 때는 `docs/ai/HANDOFF-AI.md` '학습 1 — 앱 콘텐츠 반영'을 따르고 `docs/ai/content/asset-manifest.json`에 기록한다 (`python ai/content/asset_manifest.py`).
4. 요약의 agreeWithIntended(추천과 의도의 일치)는 정확도가 아니다. 사람 검수 후 agreeWithConfirmed를 본다.
"""),
]


def build() -> dict:
    source = MODULE.read_text(encoding="utf-8")
    bootstrap = """# 노트북에 포함된 도구를 복원한다. 작업 폴더나 이전 셀의 파일에 의존하지 않는다.
import importlib.util
import sys
import tempfile
from pathlib import Path

MODULE_SOURCE = """ + repr(source) + """
MODULE_PATH = Path(tempfile.gettempdir()) / 'maeum-photo-tagging' / 'photo_tagging.py'
MODULE_PATH.parent.mkdir(parents=True, exist_ok=True)
MODULE_PATH.write_text(MODULE_SOURCE, encoding='utf-8')
spec = importlib.util.spec_from_file_location('photo_tagging', MODULE_PATH)
pt = importlib.util.module_from_spec(spec)
sys.modules['photo_tagging'] = pt
spec.loader.exec_module(pt)
config = pt.ReviewConfig(min_top_score=0.5, require_intended=True)
print('태깅 도구 준비 완료. 다음 모델 셀을 실행해 주세요.')
config
"""
    setup = ("import subprocess, sys\n"
             "subprocess.check_call([sys.executable, '-m', 'pip', '-q', 'install', "
             "'transformers', 'torch', 'pillow', 'ipywidgets', 'matplotlib'])\n"
             + SETUP.read_text(encoding="utf-8")
             + "\ncv2 = ensure_opencv()\nprint('OpenCV 준비 완료:', cv2.__version__)\n")
    review = """# 위 3번 셀에서 불러온 모델을 재사용한다.
import importlib.util, sys, tempfile
from pathlib import Path
if not all(name in globals() for name in ('pt', 'detect', 'classify', 'config', 'model_info')):
    raise RuntimeError('먼저 1. 설치 → 2. 도구 → 3. 모델 셀을 실행해 주세요.')
UI_SOURCE = """ + repr(REVIEW.read_text(encoding='utf-8')) + """
UI_PATH = Path(tempfile.gettempdir()) / 'maeum-photo-tagging' / 'photo_review.py'
UI_PATH.parent.mkdir(parents=True, exist_ok=True)
UI_PATH.write_text(UI_SOURCE, encoding='utf-8')
ui_spec = importlib.util.spec_from_file_location('photo_review', UI_PATH)
ui = importlib.util.module_from_spec(ui_spec)
sys.modules['photo_review'] = ui
ui_spec.loader.exec_module(ui)
review_page = ui.open_review_page(detect, classify, config, model_info,
    folder=globals().get('PHOTO_DIR'), records=globals().get('records'), metadata=globals().get('metadata'))
"""
    cells = [code(setup) if c == 'OPENCV_SETUP_CELL' else code(review) if c == 'REVIEW_PAGE_CELL'
             else code(bootstrap) if c is None else c for c in CELLS]
    for index, cell in enumerate(cells):
        cell["id"] = f"maeum-{index:02d}"
    return {"cells": cells, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"},
                                         "language_info": {"name": "python"}, "colab": {"provenance": []}},
            "nbformat": 4, "nbformat_minor": 5}


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(OUT)
