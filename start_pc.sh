#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT/backend"
if [ ! -d .venv ]; then python3 -m venv .venv; . .venv/bin/activate; pip install -r requirements.txt; else . .venv/bin/activate; fi
export PCC_HOST="${PCC_HOST:-0.0.0.0}"
export PCC_PORT="${PCC_PORT:-8787}"
export PCC_ADB_SERIAL="${PCC_ADB_SERIAL:-192.168.1.9:38075}"
python -m uvicorn app.main:app --host "$PCC_HOST" --port "$PCC_PORT" &
BACK_PID=$!
cd "$ROOT/frontend"
if [ ! -d node_modules ]; then npm install; fi
npm run dev -- --host 0.0.0.0 --port 5173 &
FRONT_PID=$!
trap 'kill $BACK_PID $FRONT_PID 2>/dev/null || true' EXIT INT TERM
echo "Backend:  http://0.0.0.0:$PCC_PORT"
echo "Frontend: http://0.0.0.0:5173"
wait
