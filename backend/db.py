# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

DATA = Path(os.environ.get("SILKREEL_DATA") or "/data")
DB_PATH = DATA / "silkreel.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cocoon_intake(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intake_no TEXT NOT NULL,
  yard TEXT NOT NULL,
  kg REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cook_batch(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cook_no TEXT NOT NULL,
  intake_no TEXT NOT NULL,
  pot_c REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS brushing_desk(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  brush_no TEXT NOT NULL,
  cook_no TEXT NOT NULL,
  ends_n REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS denier_test(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  denier_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  denier REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS drop_end(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  drop_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  breaks_n REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS splice_desk(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  splice_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  joints REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS small_reel(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reel_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  splice_no TEXT NOT NULL DEFAULT '',
  hank_m REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_small_reel_reel_no ON small_reel(reel_no);
CREATE TABLE IF NOT EXISTS small_reel_shadow(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reel_no TEXT NOT NULL,
  brush_no TEXT NOT NULL,
  splice_no TEXT NOT NULL DEFAULT '',
  hank_m REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  promoted INTEGER NOT NULL DEFAULT 0,
  created_at TEXT,
  updated_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_small_reel_shadow_reel_no ON small_reel_shadow(reel_no);
CREATE UNIQUE INDEX IF NOT EXISTS ux_small_reel_shadow_splice ON small_reel_shadow(splice_no) WHERE splice_no <> '';
CREATE TABLE IF NOT EXISTS qc_tag(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tag_no TEXT NOT NULL,
  reel_no TEXT NOT NULL,
  tag_code TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_qc_tag_reel_prehang ON qc_tag(reel_no) WHERE status='预挂';
CREATE TABLE IF NOT EXISTS qc_tag_shadow(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tag_no TEXT NOT NULL,
  reel_no TEXT NOT NULL,
  tag_code TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_qc_tag_shadow_reel_no ON qc_tag_shadow(reel_no);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
"""

# 依赖 splice_no 列的索引须在旧库迁移加列之后再建，避免 no such column
POST_MIGRATION_INDEXES = [
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_small_reel_splice_formal ON small_reel(splice_no) WHERE splice_no <> ''",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    # 测试夹具可用 SILKREEL_SYNCHRONOUS=OFF 规避慢盘 fsync；生产默认 FULL 不降级
    sync = (os.environ.get("SILKREEL_SYNCHRONOUS") or "FULL").strip()
    if sync.upper() in {"OFF", "NORMAL", "FULL"}:
        conn.execute(f"PRAGMA synchronous={sync.upper()}")
    return conn


@contextmanager
def immediate_tx() -> Iterator[sqlite3.Connection]:
    """立即写锁事务：双人抢绞时第二路在 BEGIN 处即串行等待，约束冲突整笔回滚。"""
    conn = connect()
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def _column_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        # 旧库平滑迁移：small_reel 增加捻接批外键列
        if "splice_no" not in _column_names(conn, "small_reel"):
            conn.execute("ALTER TABLE small_reel ADD COLUMN splice_no TEXT NOT NULL DEFAULT ''")
        # 迁移完成后再建依赖新列的索引
        for ddl in POST_MIGRATION_INDEXES:
            conn.execute(ddl)
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
