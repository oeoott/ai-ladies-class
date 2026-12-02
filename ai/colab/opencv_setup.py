"""Colab OpenCV 4 setup. Reuse a working install; repair incompatible wheels before requesting one restart."""
import importlib
from pathlib import Path
import subprocess
import sys

OPENCV_REQUIREMENT = 'opencv-python-headless==4.11.0.86'
OPENCV_PACKAGES = ('opencv-python', 'opencv-contrib-python', 'opencv-python-headless', 'opencv-contrib-python-headless')


def _ready(cv):
    try:
        xml = Path(cv.data.haarcascades) / 'haarcascade_frontalface_default.xml'
        return (cv.__version__.startswith('4.') and callable(cv.CascadeClassifier)
                and callable(cv.cvtColor) and xml.is_file() and not cv.CascadeClassifier(str(xml)).empty())
    except Exception:
        return False


def _probe():
    # Check the installed wheel in a fresh interpreter, separate from this notebook's cached cv2.
    script = "import cv2; from pathlib import Path; " + \
        "print('OpenCV', getattr(cv2, '__version__', '?'), getattr(cv2, '__file__', '?')); " + \
        "assert cv2.__version__.startswith('4.'); " + \
        "p = Path(cv2.data.haarcascades) / 'haarcascade_frontalface_default.xml'; " + \
        "assert p.is_file() and callable(cv2.cvtColor) and not cv2.CascadeClassifier(str(p)).empty()"
    result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, timeout=60)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def ensure_opencv():
    loaded = sys.modules.get('cv2')
    if loaded is not None and _ready(loaded):
        return loaded
    ok, detail = _probe()
    if not ok:
        print('얼굴 검출에 맞는 OpenCV 4를 설치합니다.')
        subprocess.check_call([sys.executable, '-m', 'pip', '-q', 'uninstall', '-y', *OPENCV_PACKAGES])
        subprocess.check_call([sys.executable, '-m', 'pip', '-q', 'install', '--no-cache-dir', OPENCV_REQUIREMENT])
        ok, detail = _probe()
    if not ok:
        raise RuntimeError('OpenCV 4 설치 확인 실패. 아래 버전·경로·오류를 확인해 주세요.\n' + detail)
    if loaded is not None:
        raise RuntimeError('OpenCV 4 설치는 확인됐지만 메모리에 이전 cv2가 남아 있어요. '
                           '런타임 → 세션 다시 시작을 한 번 하고 이 설치 셀을 다시 실행해 주세요. '
                           '정상 버전은 다시 지우지 않습니다.')
    importlib.invalidate_caches()
    cv = importlib.import_module('cv2')
    if not _ready(cv):
        raise RuntimeError('다른 cv2 파일을 불러왔어요. cv2.py 이름의 업로드 파일이나 작업 폴더를 확인해 주세요: '
                           + str(getattr(cv, '__file__', None)))
    return cv
