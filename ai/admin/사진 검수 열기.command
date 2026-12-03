#!/bin/zsh
set -eu
cd -- "$(dirname -- "$0")"
source ./prepare-env.sh
if ! .venv/bin/python -c 'from PIL import Image' >/dev/null 2>&1; then
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python server.py --open
