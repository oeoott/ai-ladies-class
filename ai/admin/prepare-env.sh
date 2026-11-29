# 두 실행 파일이 함께 쓰는 전용 Python 환경 준비.
if ! .venv/bin/python -c 'import sys; assert sys.version_info >= (3,10)' >/dev/null 2>&1; then
  review_python=''
  for candidate in python3.12 python3.13 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; assert sys.version_info >= (3,10)' >/dev/null 2>&1; then
      review_python="$candidate"
      break
    fi
  done
  if [[ -z "$review_python" ]]; then
    print 'Python 3.10 이상이 필요해요. Python 3.12를 설치한 뒤 다시 열어 주세요.'
    read -r '?Enter를 누르면 이 창을 닫아요.'
    exit 1
  fi
  "$review_python" -m venv --clear .venv
fi
