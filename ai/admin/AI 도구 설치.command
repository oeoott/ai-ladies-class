#!/bin/zsh
set -eu
cd -- "$(dirname -- "$0")"
source ./prepare-env.sh
.venv/bin/python -c 'import shutil; from pathlib import Path; free=shutil.disk_usage(Path.home()).free; assert free >= 3*1024**3, "AI 도구와 모델을 받으려면 우선 여유 공간을 3GB 이상 확보해 주세요."'
.venv/bin/python -m pip install --no-cache-dir -r requirements-ai.txt
print '설치를 마쳤어요. 열려 있는 사진 검수 실행 창을 종료한 뒤 다시 열어 주세요.'
read -r '?Enter를 누르면 이 창을 닫아요.'
