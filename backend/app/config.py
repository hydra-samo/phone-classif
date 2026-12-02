from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("PCC_DB_PATH", BASE_DIR / "data" / "pcc.db"))
CACHE_DIR = Path(os.getenv("PCC_CACHE_DIR", BASE_DIR / "data" / "cache"))
QUARANTINE_DIR = Path(os.getenv("PCC_QUARANTINE_DIR", BASE_DIR / "data" / "quarantine"))
ADB_SERIAL = os.getenv("PCC_ADB_SERIAL", "192.168.1.9:38075")
ADAPTER = os.getenv("PCC_ADAPTER", "adb")  # adb | local
HOST = os.getenv("PCC_HOST", "0.0.0.0")
PORT = int(os.getenv("PCC_PORT", "8787"))
SCAN_ROOT = os.getenv("PCC_SCAN_ROOT", "/storage/emulated/0")
APP_TOKEN = os.getenv("PCC_TOKEN", "")  # optional LAN token

for p in [DB_PATH.parent, CACHE_DIR, QUARANTINE_DIR]:
    p.mkdir(parents=True, exist_ok=True)
