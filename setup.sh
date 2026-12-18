#!/bin/sh
set -eu
cd "$(dirname "$0")"
for tool in python3 ffmpeg ffprobe node npm; do
    command -v "$tool" >/dev/null || { echo "Missing $tool. See README.md." >&2; exit 1; }
done
python3 -c 'import sys; sys.exit("Python 3.11+ required") if sys.version_info < (3, 11) else None'
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cd web
npm ci --no-audit --no-fund
npm run build
