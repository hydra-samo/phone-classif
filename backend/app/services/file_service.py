import os
import re
import time
from collections import defaultdict
from ..db import db, jdump
from ..config import SCAN_ROOT

EXT_KINDS = {
    'image': {'jpg','jpeg','png','heic','webp','gif','dng','svg','bmp','tif','tiff'},
    'video': {'mp4','mkv','avi','mov','webm','3gp','m4v'},
    'audio': {'mp3','m4a','wav','ogg','opus','flac','aac','mid','amr'},
    'doc': {'pdf','doc','docx','xls','xlsx','ppt','pptx','txt','md','csv','rtf'},
    'archive': {'zip','rar','7z','tar','gz','bz2','xz','apk'},
    'code': {'py','js','ts','tsx','jsx','html','css','json','xml','yml','yaml','sh','sql'},
}

PROJECT_HINTS = ['project','projet','edit','final','montage','hydra','work','school','portfolio','client']


def classify(path: str, is_dir: bool) -> str:
    if is_dir:
        name = path.rsplit('/',1)[-1].lower()
        if any(h in name for h in PROJECT_HINTS): return 'project'
        return 'folder'
    ext = path.rsplit('.',1)[-1].lower() if '.' in path.rsplit('/',1)[-1] else ''
    for kind, exts in EXT_KINDS.items():
        if ext in exts: return kind
    return 'other'


def scan_files(adapter, root: str = SCAN_ROOT, max_depth: int = 7) -> dict:
    started = int(time.time())
    with db() as conn:
        conn.execute("INSERT INTO scans(kind,status,started_at) VALUES(?,?,?)", ("files", "running", started))
        scan_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    rows = adapter.walk_files(root, max_depth=max_depth)
    now = int(time.time())
    with db() as conn:
        conn.execute("DELETE FROM files")
        for r in rows:
            ext = r['name'].rsplit('.',1)[-1].lower() if ('.' in r['name'] and not r['is_dir']) else ''
            kind = classify(r['path'], r['is_dir'])
            conn.execute("INSERT OR REPLACE INTO files(path,parent,name,is_dir,size,mtime,ext,kind,scanned_at) VALUES(?,?,?,?,?,?,?,?,?)",
                         (r['path'], r['parent'], r['name'], 1 if r['is_dir'] else 0, r.get('size',0), r.get('mtime',0), ext, kind, now))
        summary = {"count": len(rows), "root": root}
        conn.execute("UPDATE scans SET status=?,summary=?,finished_at=? WHERE id=?", ("done", jdump(summary), int(time.time()), scan_id))
    return {"scan_id": scan_id, **summary}


def storage_overview(adapter) -> dict:
    df = adapter.df()
    top = adapter.top_level_sizes()
    with db() as conn:
        kinds = conn.execute("SELECT kind, COUNT(*) c, COALESCE(SUM(size),0) s FROM files WHERE is_dir=0 GROUP BY kind ORDER BY s DESC").fetchall()
        total = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(CASE WHEN is_dir=0 THEN size ELSE 0 END),0) s FROM files").fetchone()
        largest = conn.execute("SELECT path,name,size,mtime,kind,ext FROM files WHERE is_dir=0 ORDER BY size DESC LIMIT 30").fetchall()
    return {
        "df": df,
        "top_level": top,
        "kinds": [dict(r) for r in kinds],
        "totals": dict(total) if total else {},
        "largest_files": [dict(r) for r in largest],
    }


def list_files(parent: str = SCAN_ROOT, kind: str = None, qtext: str = None, limit: int = 200, offset: int = 0):
    sql = "SELECT path,parent,name,is_dir,size,mtime,ext,kind FROM files WHERE 1=1"
    args = []
    if parent:
        sql += " AND parent=?"
        args.append(parent.rstrip('/'))
    if kind:
        sql += " AND kind=?"
        args.append(kind)
    if qtext:
        sql += " AND name LIKE ?"
        args.append(f"%{qtext}%")
    sql += " ORDER BY is_dir DESC, size DESC, name ASC LIMIT ? OFFSET ?"
    args += [limit, offset]
    with db() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def find_duplicates(limit: int = 200):
    # heuristic: same name+size or same size+ext for non-trivial files
    with db() as conn:
        rows = conn.execute("""
            SELECT name,size,ext,COUNT(*) c, GROUP_CONCAT(path,'||') paths
            FROM files WHERE is_dir=0 AND size>0
            GROUP BY name,size HAVING c>1
            ORDER BY (size*c) DESC LIMIT ?
        """, (limit,)).fetchall()
    out = []
    for r in rows:
        out.append({"name": r["name"], "size": r["size"], "ext": r["ext"], "count": r["c"], "paths": (r["paths"] or "").split("||")})
    return out


def root_clutter(root: str = SCAN_ROOT):
    with db() as conn:
        rows = conn.execute("SELECT path,name,is_dir,size,mtime,kind,ext FROM files WHERE parent=? ORDER BY is_dir DESC, size DESC", (root.rstrip('/'),)).fetchall()
    items = [dict(r) for r in rows]
    # flag loose files at root
    clutter = []
    for it in items:
        if not it['is_dir'] and it['kind'] in ('image','video','audio','doc','archive','other','code'):
            clutter.append({**it, "suggestion": suggest_root_dest(it)})
    return {"items": items, "clutter": clutter}


def suggest_root_dest(item: dict) -> str:
    k = item.get('kind','other')
    mapping = {'image':'Pictures/Root-Sorted', 'video':'Movies/Root-Sorted', 'audio':'Music/Root-Sorted', 'doc':'Documents/Root-Sorted', 'archive':'Download/Archives', 'code':'Documents/Code'}
    return f"{SCAN_ROOT}/{mapping.get(k,'Documents/Misc')}/{item['name']}"


def cleanup_candidates():
    cands = []
    with db() as conn:
        for p in [f"{SCAN_ROOT}/Pictures/.thumbnails", f"{SCAN_ROOT}/Movies/.thumbnails", f"{SCAN_ROOT}/DCIM/.thumbnails", f"{SCAN_ROOT}/Pictures/.gs"]:
            r = conn.execute("SELECT path,size,is_dir,kind FROM files WHERE path=?", (p,)).fetchone()
            if r:
                cands.append({"type":"cache", "risk":"safe", "reason":"Regenerable cache/thumbnail", **dict(r)})
        # large archives in Download
        rows = conn.execute("SELECT path,name,size,mtime,kind,ext FROM files WHERE parent=? AND is_dir=0 AND ext IN ('zip','rar','7z','apk') ORDER BY size DESC LIMIT 50", (f"{SCAN_ROOT}/Download",)).fetchall()
        for r in rows:
            cands.append({"type":"archive", "risk":"review", "reason":"Installer/archive in Download", **dict(r)})
        # root clutter
        rc = conn.execute("SELECT path,name,size,mtime,kind,ext,is_dir FROM files WHERE parent=? AND is_dir=0", (SCAN_ROOT.rstrip('/'),)).fetchall()
        for r in rc:
            cands.append({"type":"root_clutter", "risk":"review", "reason":"Loose file at storage root", **dict(r)})
    # obvious name duplicates in Download
    for d in find_duplicates(200):
        if any('/Download/' in p for p in d['paths']):
            cands.append({"type":"duplicate", "risk":"review", "reason":f"Duplicate name+size ({d['count']} copies)", "paths": d['paths'], "size": d['size'], "name": d['name']})
    return cands
