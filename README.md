# Phone Command Center

Local web app for auditing, sorting, and cleaning an Android phone from **PC** and **phone browser** (LAN). Built around your wireless-ADB workflow.

## What’s included (MVP1-5)

- **MVP1 – Dashboard/visibility**: device status, storage overview, top-level sizes, file type breakdown, largest files, app inventory.
- **MVP2 – Cleanup queue**: cleanup candidates (thumbnails/cache/root clutter/download archives), duplicate heuristic (name+size), root-clutter move suggestions, staged action queue, quarantine-first execution.
- **MVP3 – App intelligence**: user/system app scan, usage-stats parsing, transparent need score (0-100) with reasons, uninstall/disable actions staged through queue.
- **MVP4 – Phone/dual mode foundation**: responsive UI, PWA manifest, `PCC_ADAPTER=local` scaffold for on-device/Termux mode, same API shape.
- **MVP5 – LAN remote**: backend binds `0.0.0.0`, CORS enabled, frontend dev server can be exposed on LAN; open from phone browser on same Wi-Fi.

## Project layout

```text
phone-command-center/
  backend/    FastAPI + SQLite + ADB/local adapters
  frontend/   Vite + React + TypeScript responsive UI
  data/       created at runtime (db, cache, quarantine)
```

## Prerequisites

- Python 3.10+ (you have 3.14)
- Node 20+ / npm (you have Node 26 / npm 12)
- `adb` on PC, phone wireless debugging paired/connected

## Run (PC Mode, recommended)

### 1) Backend

```bash
cd phone-command-center/backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
# optional: export PCC_ADB_SERIAL=192.168.1.9:38075
export PCC_HOST=0.0.0.0
export PCC_PORT=8787
python -m uvicorn app.main:app --host 0.0.0.0 --port 8787
```

### 2) Frontend (dev)

```bash
cd phone-command-center/frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```

Open on PC: `http://127.0.0.1:5173`  
Open on phone (same Wi-Fi): `http://<pc-lan-ip>:5173` (API proxied to 8787 in dev).

### Production-style (single server)

```bash
cd frontend && npm run build
cd ../backend && . .venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8787
# open http://<pc-lan-ip>:8787
```

## Run (Phone/Local Mode scaffold, MVP4)

For on-device execution (Termux or local agent environment with filesystem access):

```bash
export PCC_ADAPTER=local
export PCC_SCAN_ROOT=/storage/emulated/0
python -m uvicorn app.main:app --host 0.0.0.0 --port 8787
```

> Note: local app package/usage intelligence needs Android-specific integration (Shizuku/PackageManager). ADB mode is the fully functional MVP right now.

## Environment variables

| Var | Default | Purpose |
|---|---|---|
| `PCC_ADAPTER` | `adb` | `adb` or `local` |
| `PCC_ADB_SERIAL` | `192.168.1.9:38075` | ADB device serial/IP:port |
| `PCC_HOST` | `0.0.0.0` | Backend bind host |
| `PCC_PORT` | `8787` | Backend port |
| `PCC_SCAN_ROOT` | `/storage/emulated/0` | Scan root |
| `PCC_DB_PATH` | `backend/data/pcc.db` | SQLite path |

## Safety model

- **Read-only scan first**. Nothing is deleted/moved until you queue and execute an action.
- **Quarantine-first deletes**: file delete/quarantine actions move items to `/storage/emulated/0/.phone-command-center/quarantine/<timestamp>/` on device.
- **Protected paths blocked**: storage roots / Android data/obb guarded.
- **System apps**: disable/uninstall actions are staged and marked risky; review before executing.
- **Action log** stored in SQLite (`actions` table).

## API quick map

- `GET /api/device` – device status
- `POST /api/device/connect` – adb connect
- `POST /api/scan/files` – index files
- `POST /api/scan/apps` – index apps + usage stats
- `GET /api/overview` – df, top-level sizes, kinds, largest files
- `GET /api/files?parent=&kind=&q=` – browse indexed files
- `GET /api/files/duplicates` – name+size duplicate heuristic
- `GET /api/files/root-clutter` – root loose-file suggestions
- `GET /api/files/cleanup-candidates` – cleanup queue candidates
- `GET /api/apps?kind=user&sort=need` – app inventory + need score
- `GET/POST /api/actions...` – plan/execute action queue

## Next improvements

- Real duplicate hashing (size+partial+full hash) over ADB.
- App label/icon/size enrichment via `dumpsys package`/`pm path`.
- On-device Shizuku adapter for true Phone Mode.
- Auth token for LAN exposure (`PCC_TOKEN`).
- Undo/quarantine restore UI.
- Background incremental rescans and notifications.
