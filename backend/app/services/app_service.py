import re
import time
from ..db import db, jdump

ESSENTIAL = ('auth','bank','pay','wallet','mail','messag','phone','dial','sms','contact','security','password','2fa','otp','keyboard')
DUP_ROLES = {
    'video_player': ['videoplayer','vlc','mxtech','player'],
    'browser': ['browser','chrome','firefox','brave'],
    'vpn': ['vpn'],
    'file_manager': ['filemanager','files','explorer'],
}


def _parse_usage(raw: str) -> dict:
    usage = {}
    # try to parse "package=... lastTimeUsed=... totalTimeUsed=... launchCount=..."
    blocks = re.split(r'\n(?=\s*package=|\s*Package )', raw)
    for b in blocks:
        pkg = None
        m = re.search(r'package=([A-Za-z0-9_.]+)', b)
        if not m: 
            m = re.search(r'Package\s+\[([A-Za-z0-9_.]+)\]', b)
        if m: pkg = m.group(1)
        if not pkg: continue
        ltu = re.search(r'lastTimeUsed="?([0-9\-: ]+)"?', b)
        ttu = re.search(r'totalTime(Used|InForeground)="?([0-9]+)"?', b)
        lc = re.search(r'(launchCount|appLaunchCount)=([0-9]+)', b)
        rec = usage.get(pkg, {"last_used": 0, "total_time_ms": 0, "launch_count": 0})
        if ltu:
            s = ltu.group(1).strip()
            # formats: 2026-12-02 10:00:00 or epoch ms
            if re.match(r'^\d{13,}$', s):
                rec['last_used'] = max(rec['last_used'], int(s[:13]))
            else:
                try:
                    rec['last_used'] = max(rec['last_used'], int(time.mktime(time.strptime(s[:19], '%Y-%m-%d %H:%M:%S'))*1000))
                except: pass
        if ttu: rec['total_time_ms'] = max(rec['total_time_ms'], int(ttu.group(2)))
        if lc: rec['launch_count'] = max(rec['launch_count'], int(lc.group(2)))
        usage[pkg] = rec
    return usage


def score_app(pkg: str, kind: str, last_used_ms: int, total_time_ms: int, launch_count: int) -> tuple[int, list[str]]:
    score = 50
    reasons = []
    now = int(time.time()*1000)
    days = (now - last_used_ms) / 86400000 if last_used_ms else 9999
    if last_used_ms == 0:
        score -= 20; reasons.append("No usage data / never used")
    elif days <= 7:
        score += 40; reasons.append(f"Used in last 7 days ({int(days)}d ago)")
    elif days <= 30:
        score += 25; reasons.append(f"Used in last 30 days ({int(days)}d ago)")
    elif days <= 90:
        score += 10; reasons.append(f"Used in last 90 days ({int(days)}d ago)")
    elif days <= 180:
        score -= 20; reasons.append(f"Unused >90 days ({int(days)}d ago)")
    else:
        score -= 35; reasons.append(f"Unused >180 days ({int(days)}d ago)")
    lp = pkg.lower()
    if any(k in lp for k in ESSENTIAL):
        score += 15; reasons.append("Looks essential/security/communication")
    if kind == 'system':
        score += 10; reasons.append("System app (treat carefully)")
    if launch_count > 50:
        score += 10; reasons.append(f"High launch count ({launch_count})")
    for role, keys in DUP_ROLES.items():
        if any(k in lp for k in keys):
            reasons.append(f"Possible duplicate role: {role}")
            score -= 5
            break
    score = max(0, min(100, score))
    return score, reasons


def scan_apps(adapter) -> dict:
    started = int(time.time())
    with db() as conn:
        conn.execute("INSERT INTO scans(kind,status,started_at) VALUES(?,?,?)", ("apps", "running", started))
        scan_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    user = adapter.packages('user')
    system = adapter.packages('system')
    raw_usage = adapter.usage_stats()
    usage = _parse_usage(raw_usage)
    now = int(time.time())
    with db() as conn:
        conn.execute("DELETE FROM apps")
        for kind, pkgs in [('user', user), ('system', system)]:
            for pkg in pkgs:
                u = usage.get(pkg, {})
                score, reasons = score_app(pkg, kind, u.get('last_used',0), u.get('total_time_ms',0), u.get('launch_count',0))
                conn.execute("""INSERT OR REPLACE INTO apps(package,label,kind,version,last_used,total_time_ms,launch_count,apk_size,data_size,need_score,reasons,scanned_at)
                                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                             (pkg, '', kind, '', u.get('last_used',0), u.get('total_time_ms',0), u.get('launch_count',0), 0, 0, score, jdump(reasons), now))
        summary = {"user": len(user), "system": len(system), "total": len(user)+len(system)}
        conn.execute("UPDATE scans SET status=?,summary=?,finished_at=? WHERE id=?", ("done", jdump(summary), int(time.time()), scan_id))
    return {"scan_id": scan_id, **summary}


def list_apps(kind: str = None, qtext: str = None, sort: str = "need", limit: int = 500):
    sql = "SELECT package,label,kind,version,last_used,total_time_ms,launch_count,apk_size,data_size,need_score,reasons,scanned_at FROM apps WHERE 1=1"
    args = []
    if kind in ('user','system'):
        sql += " AND kind=?"; args.append(kind)
    if qtext:
        sql += " AND package LIKE ?"; args.append(f"%{qtext}%")
    order = {
        'need': 'need_score ASC, last_used ASC',
        'need_desc': 'need_score DESC, last_used DESC',
        'recent': 'last_used DESC',
        'name': 'package ASC',
    }.get(sort, 'need_score ASC')
    sql += f" ORDER BY {order} LIMIT ?"
    args.append(limit)
    with db() as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try: d['reasons'] = __import__('json').loads(d.get('reasons') or '[]')
        except: d['reasons'] = []
        out.append(d)
    return out
