# -*- coding: utf-8 -*-
"""联读门闩 · 缫丝茧检台。

第三红独立判定：门闩直接查绞签同源事实（prehang 原语），不依赖任一页面服务的
红绿结果；缺预挂即阻断，进度/复核附页不得刷假齐。
"""
from __future__ import annotations
from typing import Any
from db import connect
from services import prehang, reels_svc, splices_svc, tags_svc


def snapshot(ref: str = "") -> dict[str, Any]:
    with connect() as conn:
        packs = {
        "cocoons": conn.execute("SELECT * FROM cocoon_intake ORDER BY id DESC LIMIT 8").fetchall(),
        "cooks": conn.execute("SELECT * FROM cook_batch ORDER BY id DESC LIMIT 8").fetchall(),
        "brushings": conn.execute("SELECT * FROM brushing_desk ORDER BY id DESC LIMIT 8").fetchall(),
        "deniers": conn.execute("SELECT * FROM denier_test ORDER BY id DESC LIMIT 8").fetchall(),
        "drops": conn.execute("SELECT * FROM drop_end ORDER BY id DESC LIMIT 8").fetchall(),
        "splices": conn.execute("SELECT * FROM splice_desk ORDER BY id DESC LIMIT 8").fetchall(),
        "reels": conn.execute("SELECT * FROM small_reel ORDER BY id DESC LIMIT 8").fetchall(),
        "tags": conn.execute("SELECT * FROM qc_tag ORDER BY id DESC LIMIT 8").fetchall(),
        }
    out = {k: [dict(r) for r in rows] for k, rows in packs.items()}

    hung = prehang.prehang_reel_set()
    hank_by_splice = splices_svc._hank_index()
    out["reels"] = [reels_svc._enrich(r, hung) for r in out["reels"]]
    out["splices"] = [splices_svc._enrich(r, hung, hank_by_splice) for r in out["splices"]]
    out["prehang"] = tags_svc.prehang_collection()
    out["shadow_reels"] = reels_svc.list_shadow()

    checks = []
    for k, rows in out.items():
        if k in {"prehang", "shadow_reels"}:
            continue
        ok = bool(rows)
        checks.append({
            "title": k,
            "ok": ok,
            "detail": ("已有记录" if ok else "尚无记录") + (f" · 引用={ref}" if ref else ""),
        })

    rec = reels_svc.reconcile()
    prehang_ok = rec["ok"]
    detail_parts = []
    if rec["prehang_missing"]:
        detail_parts.append("绞行在预挂无: " + ",".join(rec["prehang_missing"]))
    if rec["orphan_prehang"]:
        detail_parts.append("孤挂: " + ",".join(rec["orphan_prehang"]))
    if rec["shadow_prehang_missing"]:
        detail_parts.append("影子缺预挂: " + ",".join(rec["shadow_prehang_missing"]))
    checks.append({
        "title": "预挂齐套门闩",
        "ok": prehang_ok,
        "detail": ("绞签同源齐套" if prehang_ok else "；".join(detail_parts))
        + (f" · 引用={ref}" if ref else ""),
    })

    from services.rules import rules_bundle
    return {
        "ref": ref,
        "pages": out,
        "rules": rules_bundle(),
        "reconcile": rec,
        "readiness": {
            "summary_zh": "联读齐套概览（预挂缺失即阻断，不刷假齐）",
            "checks": checks,
        },
    }


def triage() -> dict[str, Any]:
    items = []
    snap = snapshot()
    for c in snap["readiness"]["checks"]:
        if not c["ok"]:
            kind = "预挂缺失" if "预挂" in c["title"] else "缺册"
            items.append({"kind": kind, "ref": c["title"], "text": c["detail"]})
    rec = snap["reconcile"]
    for reel_no in rec["prehang_missing"]:
        items.append({
            "kind": "预挂缺失",
            "ref": reel_no,
            "text": "小籰成绞绞行已落但 qc_tag 预挂键空，正式零增并阻断挂签",
        })
    for reel_no in rec["shadow_prehang_missing"]:
        items.append({
            "kind": "影子预挂缺失",
            "ref": reel_no,
            "text": "旁路账册影子绞在、影子预挂无，禁止升正",
        })
    from services.rules import all_rule_entries
    for e in all_rule_entries():
        if e.get("status") in {"草稿", "试焙", "试煮", "试凝", "试拆", "试配", "失败"}:
            items.append({"kind": "规则提示", "ref": e["slug"], "text": e["hint"]})
    return {"count": len(items), "items": items}


def board() -> dict[str, Any]:
    t = triage()
    from services.rules import rules_bundle
    return {"title": '缫丝茧检台', "triage": t, "chain": '鲜茧点收 → 煮茧锅次 → 索绪台 → 纤度检定 → 切断落绪 → 捻接台 → 小籰成绞 → 公检标签', "rules": rules_bundle()}
