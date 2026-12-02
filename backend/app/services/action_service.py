import json
import shutil
import time
from pathlib import Path
from ..db import db, jdump
from ..config import QUARANTINE_DIR, SCAN_ROOT

PROTECTED = {'/storage','/storage/emulated','/storage/emulated/0','/sdcard','/','/storage/emulated/0/Android','/storage/emulated/0/Android/data','/storage/emulated/0/Android/obb'}


def plan_action(action_type: str, target: str, payload: dict = None, risk: str = 'review') -> dict:
    payload = payload or {}
    if target.rstrip('/') in PROTECTED:
        raise ValueError("Protected path")
    now = int(time.time())
    with db() as conn:
        conn.execute("INSERT INTO actions(action_type,target,payload,risk,status,created_at) VALUES(?,?,?,?,?,?)",
                     (action_type, target, jdump(payload), risk, 'planned', now))
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        row = conn.execute("SELECT * FROM actions WHERE id=?", (aid,)).fetchone()
    return dict(row)


def list_actions(status: str = None, limit: int = 200):
    sql = "SELECT * FROM actions WHERE 1=1"
    args = []
    if status:
        sql += " AND status=?"; args.append(status)
    sql += " ORDER BY id DESC LIMIT ?"; args.append(limit)
    with db() as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try: d['payload'] = json.loads(d.get('payload') or '{}')
        except: d['payload'] = {}
        out.append(d)
    return out


def execute_action(adapter, action_id: int) -> dict:
    with db() as conn:
        row = conn.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
        if not row: raise ValueError("Action not found")
        a = dict(row)
    if a['status'] in ('done','failed'):
        return a
    payload = json.loads(a.get('payload') or '{}')
    atype = a['action_type']
    target = a['target']
    result = {"ok": False}
    try:
        if atype == 'quarantine':
            # Move on device to quarantine folder (on-device path) for safety
            qdir = f"{SCAN_ROOT}/.phone-command-center/quarantine/{int(time.time())}"
            adapter.mkdir(qdir)
            dst = qdir + '/' + target.rsplit('/',1)[-1]
            r = adapter.move(target, dst)
            result = {"ok": r.ok, "out": r.out, "err": r.err, "quarantine_path": dst}
        elif atype == 'delete':
            # Prefer quarantine; direct delete only if explicitly requested
            if payload.get('direct'):
                r = adapter.remove(target)
                result = {"ok": r.ok, "out": r.out, "err": r.err}
            else:
                qdir = f"{SCAN_ROOT}/.phone-command-center/quarantine/{int(time.time())}"
                adapter.mkdir(qdir)
                dst = qdir + '/' + target.rsplit('/',1)[-1]
                r = adapter.move(target, dst)
                result = {"ok": r.ok, "out": r.out, "err": r.err, "quarantine_path": dst, "note": "Deleted via quarantine"}
        elif atype == 'move':
            dst = payload.get('dst')
            if not dst: raise ValueError("move requires payload.dst")
            r = adapter.move(target, dst)
            result = {"ok": r.ok, "out": r.out, "err": r.err, "dst": dst}
        elif atype == 'mkdir':
            r = adapter.mkdir(target)
            result = {"ok": r.ok, "out": r.out, "err": r.err}
        elif atype == 'uninstall':
            r = adapter.shell(f"pm uninstall --user 0 {target}")
            result = {"ok": r.ok, "out": r.out, "err": r.err}
        elif atype == 'disable':
            r = adapter.shell(f"pm disable-user --user 0 {target}")
            result = {"ok": r.ok, "out": r.out, "err": r.err}
        else:
            result = {"ok": False, "err": f"Unknown action {atype}"}
    except Exception as e:
        result = {"ok": False, "err": str(e)}
    status = 'done' if result.get('ok') else 'failed'
    with db() as conn:
        conn.execute("UPDATE actions SET status=?,result=?,executed_at=? WHERE id=?", (status, jdump(result), int(time.time()), action_id))
        row = conn.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
    d = dict(row)
    try: d['payload'] = json.loads(d.get('payload') or '{}')
    except: pass
    try: d['result'] = json.loads(d.get('result') or '{}')
    except: pass
    return d
