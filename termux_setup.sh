#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
# Phone Command Center - on-device (Termux) mode
# Run inside Termux on your Android phone.

pkg update -y || true
pkg install -y python git nodejs-lts || pkg install -y python git nodejs

REPO_URL="${REPO_URL:-https://github.com/hydra-samo/phone-classif.git}"
APP_DIR="$HOME/phone-classif"

if [ ! -d "$APP_DIR/.git" ]; then
  git clone "$REPO_URL" "$APP_DIR"
else
  cd "$APP_DIR" && git pull --ff-only || true
fi

cd "$APP_DIR/frontend"
if [ ! -d node_modules ]; then npm install; fi
npm run build

cd "$APP_DIR/backend"
if [ ! -d .venv ]; then python -m venv .venv; fi
. .venv/bin/activate
pip install -r requirements.txt

export PCC_ADAPTER=local
export PCC_SCAN_ROOT=/storage/emulated/0
export PCC_HOST=127.0.0.1
export PCC_PORT=8787

echo ""
echo "Phone Command Center running on-device:"
echo "  http://127.0.0.1:8787"
echo ""
python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
