# -*- coding: utf-8 -*-
"""sr07 公共夹具：把数据库指向临时目录，保证用例间完全隔离。"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture()
def ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("SILKREEL_DATA", str(tmp_path))
    monkeypatch.setenv("SILKREEL_SYNCHRONOUS", "OFF")  # 慢盘夹具：规避 fsync，不降级生产
    import db as db_mod
    monkeypatch.setattr(db_mod, "DB_PATH", tmp_path / "silkreel.sqlite3")
    db_mod.ensure_db()
    from auth import ensure_users
    ensure_users()
    return SimpleNamespace(db=db_mod, tmp=tmp_path)


def make_splice(ctx, splice_no: str, brush_no: str, status: str = "待捻"):
    conn = ctx.db.connect()
    conn.execute(
        "INSERT INTO splice_desk(splice_no, brush_no, joints, status, note, actor, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (splice_no, brush_no, 3.0, status, "fixture", "tester", "t", "t"),
    )
    conn.commit()
    conn.close()


def make_orphan_hank(ctx, reel_no: str, brush_no: str, splice_no: str, status: str = "正式"):
    """夹具：绞行在、预挂键空（题面事故形态）。"""
    conn = ctx.db.connect()
    conn.execute(
        "INSERT INTO small_reel(reel_no, brush_no, splice_no, hank_m, status, note, actor, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (reel_no, brush_no, splice_no, 21.0, status, "orphan-fixture", "tester", "t", "t"),
    )
    conn.commit()
    conn.close()
