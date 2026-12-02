import os
import shutil
import time
from pathlib import Path
from dataclasses import dataclass

@dataclass
class CmdResult:
    ok: bool
    out: str
    err: str
    code: int

class LocalAdapter:
    """MVP4 scaffold: scan the local filesystem when running on-device (Termux/phone)."""
    def __init__(self, root='/storage/emulated/0'):
        self.serial = 'local'
        self.root = root

    def status(self):
        return {"serial": "local", "connected": os.path.exists(self.root), "state": "local", "info": {"model": "local-device"}, "raw": ""}

    def connect(self):
        return CmdResult(True, 'local', '', 0)

    def df(self, path='/storage/emulated/0'):
        try:
            import shutil
            u = shutil.disk_usage(path)
            return {"size": f"{u.total//(1024**3)}G", "used": f"{u.used//(1024**3)}G", "avail": f"{u.free//(1024**3)}G", "use_pct": f"{int(u.used*100/u.total)}%", "mounted": path, "raw": str(u)}
        except Exception as e:
            return {"raw": str(e)}

    def top_level_sizes(self, root='/storage/emulated/0'):
        items = []
        try:
            for p in Path(root).iterdir():
                size = 0
                if p.is_file(): size = p.stat().st_size
                else:
                    for sp in p.rglob('*'):
                        try:
                            if sp.is_file(): size += sp.stat().st_size
                        except: pass
                items.append({"path": str(p), "kb": size//1024, "name": p.name})
        except Exception: pass
        return sorted(items, key=lambda x: x['kb'], reverse=True)[:80]

    def walk_files(self, root='/storage/emulated/0', max_depth=7):
        rows = []
        base = Path(root)
        for p in base.rglob('*'):
            try:
                rel = p.relative_to(base)
                if len(rel.parts) > max_depth: continue
                st = p.stat()
                rows.append({"path": str(p), "parent": str(p.parent), "name": p.name, "is_dir": p.is_dir(), "size": 0 if p.is_dir() else st.st_size, "mtime": int(st.st_mtime)})
                if len(rows) >= 120000: break
            except Exception: pass
        return rows

    def packages(self, kind='all'):
        return []  # MVP4: integrate with Android PackageManager/Shizuku on-device

    def usage_stats(self):
        return ''

    def move(self, src, dst):
        try:
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(src, dst)
            return CmdResult(True, dst, '', 0)
        except Exception as e:
            return CmdResult(False, '', str(e), 1)

    def remove(self, path):
        try:
            p = Path(path)
            if p.is_dir(): shutil.rmtree(p)
            else: p.unlink()
            return CmdResult(True, '', '', 0)
        except Exception as e:
            return CmdResult(False, '', str(e), 1)

    def mkdir(self, path):
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
            return CmdResult(True, '', '', 0)
        except Exception as e:
            return CmdResult(False, '', str(e), 1)
