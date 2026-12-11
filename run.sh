#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "缺少 .venv，请先执行：uv venv --python 3.12 .venv && uv pip install -r requirements.txt" >&2
  exit 1
fi
exec .venv/bin/python app/app.py