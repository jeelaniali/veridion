#!/usr/bin/env sh
# Start the Veridion backend on http://localhost:8000
cd "$(dirname "$0")"
PY=.venv/bin/python
[ -x "$PY" ] || PY=python3
exec "$PY" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 "$@"
