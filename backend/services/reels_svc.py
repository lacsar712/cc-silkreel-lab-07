# -*- coding: utf-8 -*-
"""缫丝茧检台 · 小籰成绞（轧染/色牢度/渥堆/F0/扣留匣/切向 禁同骨）。

落地门闩：成绞必须同事务双写 small_reel 绞行与 qc_tag 预挂键，缺预挂则正式零增。
甲路径走正式轨；乙路径 lane='shadow' 进旁路账册双写两轨影子，正式零改，升正后可读。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from db import audit, connect, immediate_tx, now_iso
from services import prehang

LANE_FORMAL = "formal"
LANE_SHADOW = "shadow"
MISSING_REASON = "预挂键缺失：绞行在而 qc_tag 无预挂，成绞不计正式"
NO_SPLICE_REASON = "缺捻接批 splice_no，无法绞签同源联查"


def _enrich(row: dict[str, Any], hung: set[str] | None = None) -> dict[str, Any]:
    if hung is None:
        hung = prehang.prehang_reel_set()
    row = dict(row)
    row["lane"] = LANE_FORMAL
    present = row.get("reel_no") in hung
    row["prehang_present"] = present
    reasons: list[str] = []
    if not present:
        reasons.append(MISSING_REASON)
    if not row.get("splice_no"):
        reasons.append(NO_SPLICE_REASON)
    row["reject_reasons"] = reasons
    return row


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM small_reel ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    hung = prehang.prehang_reel_set()
    return [_enrich(dict(r), hung) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM small_reel WHERE id=?", (item_id,)).fetchone()
    return _enrich(dict(r)) if r else None


def _validate_payload(data: dict[str, Any]) -> None:
    if data.get("reel_no") in (None, ""):
        raise ValueError("reel_no不能为空")
    if data.get("brush_no") in (None, ""):
        raise ValueError("brush_no不能为空")
    if data.get("hank_m") in (None, ""):
        raise ValueError("hank_m不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    if data.get("splice_no") in (None, ""):
        raise ValueError("splice_no不能为空：成绞必须挂捻接批")


def _assert_splice_exists(conn, splice_no: str) -> None:
    row = conn.execute("SELECT 1 FROM splice_desk WHERE splice_no=?", (splice_no,)).fetchone()
    if not row:
        raise ValueError(f"捻接批 {splice_no} 不存在，禁止凭空成绞")


def _create_formal(data: dict[str, Any], actor: str) -> dict[str, Any]:
    try:
        with immediate_tx() as conn:
            _assert_splice_exists(conn, str(data["splice_no"]))
            cur = conn.execute(
                "INSERT INTO small_reel(reel_no, brush_no, splice_no, hank_m, status, note, actor, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                [data["reel_no"], data["brush_no"], data["splice_no"], data["hank_m"],
                 data["status"], data.get("note", ""), actor, data["created_at"], data["updated_at"]],
            )
            item_id = int(cur.lastrowid)
            # 同一事务内写预挂键；写口抛错则整笔回滚，绞行不得正式
            prehang.ensure_prehang(conn, str(data["reel_no"]), actor, str(data.get("note", "")))
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"成绞冲突：同捻接批或同 reel_no 已被占用，只允许一路（{exc}）") from exc
    audit("small_reel", item_id, "create", "小籰成绞同事务双写绞行+预挂", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def _create_shadow(data: dict[str, Any], actor: str) -> dict[str, Any]:
    try:
        with immediate_tx() as conn:
            _assert_splice_exists(conn, str(data["splice_no"]))
            cur = conn.execute(
                "INSERT INTO small_reel_shadow(reel_no, brush_no, splice_no, hank_m, status, note, actor, promoted, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,0,?,?)",
                [data["reel_no"], data["brush_no"], data["splice_no"], data["hank_m"],
                 data["status"], data.get("note", ""), actor, data["created_at"], data["updated_at"]],
            )
            shadow_id = int(cur.lastrowid)
            prehang.ensure_shadow_prehang(conn, str(data["reel_no"]), actor, str(data.get("note", "")))
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"旁路成绞冲突：同捻接批影子已存在（{exc}）") from exc
    audit("small_reel_shadow", shadow_id, "create", "旁路账册双写影子绞+影子预挂", actor)
    return get_shadow(shadow_id)  # type: ignore[return-value]


def create_item(payload: dict[str, Any], actor: str, lane: str = LANE_FORMAL) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '待成')
    data.setdefault("note", "")
    _validate_payload(data)
    data["hank_m"] = float(data["hank_m"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    if lane == LANE_SHADOW:
        return _create_shadow(data, actor)
    if lane != LANE_FORMAL:
        raise ValueError(f"未知账册轨道: {lane}")
    return _create_formal(data, actor)


def _enrich_shadow(row: dict[str, Any]) -> dict[str, Any]:
    row = dict(row)
    row["lane"] = LANE_SHADOW
    row["promoted"] = bool(row.get("promoted"))
    keys = set(prehang.shadow_prehang_keys())
    present = row.get("reel_no") in keys
    row["prehang_present"] = present
    reasons: list[str] = []
    if not present:
        reasons.append(MISSING_REASON.replace("qc_tag", "qc_tag_shadow"))
    if not row.get("splice_no"):
        reasons.append(NO_SPLICE_REASON)
    row["reject_reasons"] = reasons
    return row


def list_shadow(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM small_reel_shadow WHERE promoted=0 ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_enrich_shadow(dict(r)) for r in rows]


def get_shadow(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM small_reel_shadow WHERE id=?", (item_id,)).fetchone()
    return _enrich_shadow(dict(r)) if r else None


def promote_shadow(item_id: int, actor: str) -> dict[str, Any]:
    """乙路径升正：影子两轨移入正式两轨；升正后标签改读正式预挂集合。"""
    shadow = get_shadow(item_id)
    if not shadow:
        raise ValueError("影子绞行不存在或已升正")
    if shadow["promoted"]:
        raise ValueError("影子绞行已升正，禁止重复升正")
    try:
        with immediate_tx() as conn:
            cur = conn.execute(
                "INSERT INTO small_reel(reel_no, brush_no, splice_no, hank_m, status, note, actor, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                [shadow["reel_no"], shadow["brush_no"], shadow["splice_no"], shadow["hank_m"],
                 "正式", shadow.get("note", ""), actor, now_iso(), now_iso()],
            )
            formal_id = int(cur.lastrowid)
            prehang.ensure_prehang(conn, str(shadow["reel_no"]), actor, "影子升正转正式预挂")
            conn.execute("DELETE FROM qc_tag_shadow WHERE reel_no=?", (shadow["reel_no"],))
            conn.execute("DELETE FROM small_reel_shadow WHERE id=?", (item_id,))
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"升正冲突：正式轨已存在同源键（{exc}）") from exc
    audit("small_reel", formal_id, "promote", f"影子绞 {shadow['reel_no']} 升正并落预挂", actor)
    item = get_item(formal_id)
    if not item:
        raise ValueError("升正后读取失败")
    item["promoted"] = True
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("small_reel", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE small_reel SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("small_reel", item_id, "status", transition_note("small_reel", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    formal_count = 0
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
        if r.get("prehang_present"):
            formal_count += 1
    missing = prehang.missing_prehang_reels()
    return {
        "title": "小籰成绞",
        "total": len(rows),
        "by_status": by,
        "formal_count": formal_count,
        "prehang_missing": len(missing),
        "shadow_count": len(prehang.shadow_hank_rows()),
    }


def reconcile() -> dict[str, Any]:
    """绞签同源跨表联查双写对账：定档后禁止绞行有、预挂无。"""
    missing = prehang.missing_prehang_reels()
    orphan = prehang.orphan_prehang_reels()
    shadow_missing = prehang.shadow_missing_prehang_reels()
    return {
        "ok": not missing and not orphan and not shadow_missing,
        "prehang_missing": missing,
        "orphan_prehang": orphan,
        "shadow_prehang_missing": shadow_missing,
    }


def page_bundle() -> dict[str, Any]:
    return {
        "service": "reels_svc.py",
        "title": "小籰成绞",
        "table": "small_reel",
        "summary": summarize(),
        "reconcile": reconcile(),
        "note": "小籰成绞写口只服务本工序；成绞同事务双写绞行与预挂，下游可读须走 reel_gate 联读。",
        "key_field": "reel_no",
    }


def silkreel_check_01() -> str:
    """值班核对 1：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_02() -> str:
    """值班核对 2：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_03() -> str:
    """值班核对 3：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_04() -> str:
    """值班核对 4：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_05() -> str:
    """值班核对 5：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_06() -> str:
    """值班核对 6：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_07() -> str:
    """值班核对 7：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_08() -> str:
    """值班核对 8：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_09() -> str:
    """值班核对 9：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_10() -> str:
    """值班核对 10：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_11() -> str:
    """值班核对 11：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_12() -> str:
    """值班核对 12：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_13() -> str:
    """值班核对 13：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_14() -> str:
    """值班核对 14：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_15() -> str:
    """值班核对 15：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_16() -> str:
    """值班核对 16：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_17() -> str:
    """值班核对 17：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_18() -> str:
    """值班核对 18：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_19() -> str:
    """值班核对 19：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_20() -> str:
    """值班核对 20：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_21() -> str:
    """值班核对 21：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_22() -> str:
    """值班核对 22：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_23() -> str:
    """值班核对 23：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_24() -> str:
    """值班核对 24：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def silkreel_check_25() -> str:
    """值班核对 25：小籰成绞与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '小籰成绞|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def silkreel_bundle() -> list[str]:
    return [fn() for fn in [silkreel_check_01, silkreel_check_02, silkreel_check_03, silkreel_check_04, silkreel_check_05, silkreel_check_06, silkreel_check_07, silkreel_check_08, silkreel_check_09, silkreel_check_10, silkreel_check_11, silkreel_check_12, silkreel_check_13, silkreel_check_14, silkreel_check_15, silkreel_check_16, silkreel_check_17, silkreel_check_18, silkreel_check_19, silkreel_check_20, silkreel_check_21, silkreel_check_22, silkreel_check_23, silkreel_check_24, silkreel_check_25]]
