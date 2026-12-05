# -*- coding: utf-8 -*-
"""预挂键原语 · 小籰成绞与公检标签的同源事实层。

只提供“读集合 / 同事务写预挂”两类原子能力，页面级红绿判定仍分别留在
reels_svc、tags_svc、reel_gate，禁止任何单点把三红一起救齐。
"""
from __future__ import annotations

from typing import Any

from db import now_iso

PREHANG_STATUS = "预挂"
PREHANG_CODE = "PREHANG"


def prehang_tag_no(reel_no: str) -> str:
    return f"PRE-{reel_no}"


# ---------- 读集合（正式轨） ----------

def prehang_rows(limit: int = 500) -> list[dict[str, Any]]:
    from db import connect
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM qc_tag WHERE status=? ORDER BY id DESC LIMIT ?",
            (PREHANG_STATUS, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def prehang_reel_set() -> set[str]:
    return {r["reel_no"] for r in prehang_rows()}


def formal_hank_rows(limit: int = 500) -> list[dict[str, Any]]:
    from db import connect
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM small_reel ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def missing_prehang_reels() -> list[str]:
    """绞行在、预挂无（定档后禁止形态）。"""
    hung = prehang_reel_set()
    return [r["reel_no"] for r in formal_hank_rows() if r["reel_no"] not in hung]


def orphan_prehang_reels() -> list[str]:
    """预挂在、绞行无（孤挂）。"""
    hank_nos = {r["reel_no"] for r in formal_hank_rows()}
    return [no for no in prehang_reel_set() if no not in hank_nos]


# ---------- 读集合（影子轨） ----------

def shadow_hank_rows() -> list[dict[str, Any]]:
    from db import connect
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM small_reel_shadow WHERE promoted=0 ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def shadow_prehang_keys() -> list[str]:
    from db import connect
    with connect() as conn:
        rows = conn.execute(
            "SELECT reel_no FROM qc_tag_shadow ORDER BY id DESC"
        ).fetchall()
    return [r["reel_no"] for r in rows]


def shadow_missing_prehang_reels() -> list[str]:
    hung = set(shadow_prehang_keys())
    return [r["reel_no"] for r in shadow_hank_rows() if r["reel_no"] not in hung]


# ---------- 同事务写预挂（必须由调用方持有事务连接） ----------

def ensure_prehang(conn, reel_no: str, actor: str, note: str = "") -> int:
    """在调用方事务内向 qc_tag 写预挂键；已存在则幂等复用，返回行 id。"""
    exists = conn.execute(
        "SELECT id FROM qc_tag WHERE reel_no=? AND status=?",
        (reel_no, PREHANG_STATUS),
    ).fetchone()
    if exists:
        return int(exists["id"])
    cur = conn.execute(
        "INSERT INTO qc_tag(tag_no, reel_no, tag_code, status, note, actor, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (
            prehang_tag_no(reel_no), reel_no, PREHANG_CODE, PREHANG_STATUS,
            note or "成绞同事务预挂", actor, now_iso(), now_iso(),
        ),
    )
    return int(cur.lastrowid)


def ensure_shadow_prehang(conn, reel_no: str, actor: str, note: str = "") -> int:
    """在调用方事务内向 qc_tag_shadow 写影子预挂键。"""
    exists = conn.execute(
        "SELECT id FROM qc_tag_shadow WHERE reel_no=?", (reel_no,)
    ).fetchone()
    if exists:
        return int(exists["id"])
    cur = conn.execute(
        "INSERT INTO qc_tag_shadow(tag_no, reel_no, tag_code, status, note, actor, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (
            prehang_tag_no(reel_no), reel_no, PREHANG_CODE, PREHANG_STATUS,
            note or "旁路成绞影子预挂", actor, now_iso(), now_iso(),
        ),
    )
    return int(cur.lastrowid)
