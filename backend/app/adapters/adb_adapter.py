import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from typing import Optional
from ..config import ADB_SERIAL


@dataclass
class CmdResult:
    ok: bool
    out: str
    err: str
    code: int


class ADBAdapter:
    def __init__(self, serial: str = ADB_SERIAL):
        self.serial = serial

    def _base(self):
        return ["adb", "-s", self.serial]

    def run(self, args: list[str], timeout: int = 60) -> CmdResult:
        try:
            p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
            return CmdResult(p.returncode == 0, p.stdout, p.stderr, p.returncode)
        except Exception as e:
            return CmdResult(False, "", str(e), 1)

    def shell(self, cmd: str, timeout: int = 60) -> CmdResult:
        return self.run(self._base() + ["shell", cmd], timeout=timeout)

    def connect(self) -> CmdResult:
        return self.run(["adb", "connect", self.serial], timeout=15)

    def devices(self) -> CmdResult:
        return self.run(["adb", "devices", "-l"], timeout=15)

    def status(self) -> dict:
        d = self.devices()
        connected = False
        state = "disconnected"
        for line in d.out.splitlines():
            if line.startswith(self.serial):
                connected = "device" in line
                state = "device" if connected else line.split()[1] if len(line.split()) > 1 else "unknown"
        info = {}
        if connected:
            props = {
                "model": "ro.product.model",
                "brand": "ro.product.brand",
                "device": "ro.product.device",
                "android": "ro.build.version.release",
            }
            for k, prop in props.items():
                r = self.shell(f"getprop {prop}", timeout=10)
                info[k] = r.out.strip() if r.ok else ""
        return {"serial": self.serial, "connected": connected, "state": state, "info": info, "raw": d.out}

    def list_dir(self, path: str) -> list[dict]:
        # Use toybox ls -la; parse cautiously
        r = self.shell(f"ls -la {shlex.quote(path)}", timeout=30)
        if not r.ok:
            return []
        items = []
        for line in r.out.splitlines():
            # toybox ls -la: perms links owner group size date time name
            m = re.match(r"^([\-dlcbps])[rwxSsTt\-]{9}\s+\d+\s+\S+\s+\S+\s+(\d+)\s+(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})\s+(.*)$", line)
            if not m:
                continue
            typ, size, date, tm, name = m.groups()
            if name in (".", ".."):
                continue
            # handle symlink "a -> b"
            if " -> " in name:
                name = name.split(" -> ", 1)[0]
            full = path.rstrip("/") + "/" + name
            is_dir = typ == "d"
            mtime = int(time.mktime(time.strptime(f"{date} {tm}", "%Y-%m-%d %H:%M")))
            items.append({"path": full, "name": name, "is_dir": is_dir, "size": int(size), "mtime": mtime})
        return items

    def walk_files(self, root: str, max_depth: int = 6) -> list[dict]:
        # find with limited metadata; toybox find supports -type,-maxdepth,-printf? not always. Use stat.
        r = self.shell(f"find {shlex.quote(root)} -maxdepth {max_depth} -not -path '*/.git/*' -printf '%y\t%s\t%T@\t%p\n' 2>/dev/null | head -n 120000", timeout=300)
        rows = []
        if r.ok and r.out.strip():
            for line in r.out.splitlines():
                parts = line.split("\t", 3)
                if len(parts) != 4:
                    continue
                typ, size, mtime, path = parts
                name = path.rsplit("/", 1)[-1]
                parent = path.rsplit("/", 1)[0] or "/"
                rows.append({"path": path, "parent": parent, "name": name, "is_dir": typ == "d", "size": int(float(size or 0)), "mtime": int(float(mtime or 0))})
            return rows
        # Fallback: find paths only, then stat in chunks is expensive; return paths with unknown metadata
        r2 = self.shell(f"find {shlex.quote(root)} -maxdepth {max_depth} -not -path '*/.git/*' 2>/dev/null | head -n 120000", timeout=300)
        if not r2.ok:
            return []
        for path in r2.out.splitlines():
            if not path:
                continue
            name = path.rsplit("/", 1)[-1]
            parent = path.rsplit("/", 1)[0] or "/"
            rows.append({"path": path, "parent": parent, "name": name, "is_dir": False, "size": 0, "mtime": 0})
        return rows

    def df(self, path: str = "/storage/emulated/0") -> dict:
        r = self.shell(f"df -h {shlex.quote(path)} | tail -n 1", timeout=15)
        if not r.ok:
            return {"raw": r.err}
        parts = r.out.split()
        # Filesystem Size Used Avail Use% Mounted
        if len(parts) >= 6:
            return {"filesystem": parts[0], "size": parts[1], "used": parts[2], "avail": parts[3], "use_pct": parts[4], "mounted": parts[5], "raw": r.out.strip()}
        return {"raw": r.out.strip()}

    def top_level_sizes(self, root: str = "/storage/emulated/0") -> list[dict]:
        r = self.shell(f"du -s {shlex.quote(root)}/* 2>/dev/null | sort -rn | head -n 80", timeout=180)
        items = []
        for line in r.out.splitlines():
            m = re.match(r"^(\d+)\s+(.*)$", line)
            if m:
                kb, path = m.groups()
                items.append({"path": path, "kb": int(kb), "name": path.rsplit('/',1)[-1]})
        return items

    def packages(self, kind: str = "all") -> list[str]:
        flag = {"user": "-3", "system": "-s"}.get(kind, "")
        cmd = f"pm list packages {flag}".strip()
        r = self.shell(cmd, timeout=60)
        pkgs = []
        for line in r.out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.append(line.split(":", 1)[1])
        return sorted(pkgs)

    def package_info(self, pkg: str) -> dict:
        r = self.shell(f"dumpsys package {shlex.quote(pkg)} | grep -E 'versionName=|firstInstallTime=|lastUpdateTime=|lastTimeUsed=|pkgFlags=|application-label:|userId=' | head -n 40", timeout=30)
        info = {"package": pkg}
        for line in r.out.splitlines():
            line = line.strip()
            for key in ["versionName", "firstInstallTime", "lastUpdateTime", "userId"]:
                if line.startswith(key + "=") or f" {key}=" in line:
                    m = re.search(rf"{key}=([^\s]+)", line)
                    if m: info[key] = m.group(1)
            m = re.search(r"lastTimeUsed=([0-9\-: ]+)", line)
            if m: info["lastTimeUsed"] = m.group(1).strip()
            m = re.search(r"application-label:(.*)", line)
            if m: info["label"] = m.group(1).strip()
        return info

    def usage_stats(self) -> str:
        r = self.shell("dumpsys usagestats --packages 2>/dev/null | tail -n 400", timeout=60)
        if r.ok and r.out.strip():
            return r.out
        r = self.shell("dumpsys usagestats 2>/dev/null | grep -B2 -A15 'package=' | tail -n 400", timeout=60)
        return r.out if r.ok else ""

    def move(self, src: str, dst: str) -> CmdResult:
        self.shell(f"mkdir -p {shlex.quote(dst.rsplit('/',1)[0])}", timeout=20)
        return self.shell(f"mv {shlex.quote(src)} {shlex.quote(dst)}", timeout=60)

    def remove(self, path: str) -> CmdResult:
        # safety: refuse obvious dangerous roots
        if path.rstrip('/') in ['', '/storage', '/storage/emulated', '/storage/emulated/0', '/sdcard']:
            return CmdResult(False, '', 'refusing to remove protected path', 2)
        return self.shell(f"rm -rf {shlex.quote(path)}", timeout=120)

    def mkdir(self, path: str) -> CmdResult:
        return self.shell(f"mkdir -p {shlex.quote(path)}", timeout=20)
