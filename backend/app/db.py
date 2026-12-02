import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .config import DB_PATH

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS files (
  id INTEGER PRIMARY KEY,
  path TEXT UNIQUE NOT NULL,
  parent TEXT NOT NULL,
  name TEXT NOT NULL,
  is_dir INTEGER NOT NULL,
  size INTEGER DEFAULT 0,
  mtime INTEGER DEFAULT 0,
  ext TEXT DEFAULT '',
  kind TEXT DEFAULT 'other',
  scanned_at INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_files_parent ON files(parent);
CREATE INDEX IF NOT EXISTS idx_files_kind ON files(kind);
CREATE INDEX IF NOT EXISTS idx_files_ext ON files(ext);
CREATE INDEX IF NOT EXISTS idx_files_size ON files(size);
CREATE TABLE IF NOT EXISTS apps (
  package TEXT PRIMARY KEY,
  label TEXT DEFAULT '',
  kind TEXT DEFAULT 'user',
  version TEXT DEFAULT '',
  last_used INTEGER DEFAULT 0,
  total_time_ms INTEGER DEFAULT 0,
  launch_count INTEGER DEFAULT 0,
  apk_size INTEGER DEFAULT 0,
  data_size INTEGER DEFAULT 0,
  need_score INTEGER DEFAULT 0,
  reasons TEXT DEFAULT '[]',
  scanned_at INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS actions (
  id INTEGER PRIMARY KEY,
  action_type TEXT NOT NULL,
  target TEXT NOT NULL,
  payload TEXT DEFAULT '{}',
  risk TEXT DEFAULT 'review',
  status TEXT DEFAULT 'planned',
  result TEXT DEFAULT '',
  created_at INTEGER NOT NULL,
  executed_at INTEGER
);
CREATE TABLE IF NOT EXISTS scans (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL,
  status TEXT NOT NULL,
  summary TEXT DEFAULT '{}',
  started_at INTEGER NOT NULL,
  finished_at INTEGER
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.executescript(SCHEMA)


def q(conn, sql, args=()):
    return conn.execute(sql, args).fetchall()


def q1(conn, sql, args=()):
    return conn.execute(sql, args).fetchone()


def jdump(v):
    return json.dumps(v, ensure_ascii=False)
