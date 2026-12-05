# -*- coding: utf-8 -*-
"""sr07 · 甲路径：缺预挂整笔回滚；三红分立（reels_svc / tags_svc / reel_gate）。

红因（修复前）：
- reels_svc.create_item 只写 small_reel，不写 qc_tag 预挂键；
- tags_svc 不读预挂集合，绞行在而预挂空也能挂签（假绿）；
- reel_gate 不做同源联查，联读永远“可继续”（假齐）。
"""
from __future__ import annotations

from conftest import make_orphan_hank, make_splice


def _formal_payload(reel_no="REEL-A1", brush_no="BRUS-A1", splice_no="SPLI-A1"):
    return {
        "reel_no": reel_no,
        "brush_no": brush_no,
        "splice_no": splice_no,
        "hank_m": 22.5,
        "status": "正式",
        "note": "甲路径成绞",
    }


def test_a1_formal_hank_dual_writes_row_and_prehang_key_same_txn(ctx):
    """同事务双写：绞行与预挂键同时落库，正式计数 +1。"""
    make_splice(ctx, "SPLI-A1", "BRUS-A1")
    from services import reels_svc, tags_svc
    before = reels_svc.summarize()

    item = reels_svc.create_item(_formal_payload(), "tester")

    assert item["status"] == "正式"
    assert item["prehang_present"] is True
    keys = {t["reel_no"] for t in tags_svc.prehang_collection()}
    assert "REEL-A1" in keys
    after = reels_svc.summarize()
    assert after["formal_count"] == before["formal_count"] + 1
    # 绞签同源对账：无缺挂、无孤挂
    rec = reels_svc.reconcile()
    assert rec["ok"] is True
    assert rec["prehang_missing"] == []
    assert rec["orphan_prehang"] == []


def test_a2_fixture_orphan_hank_is_red_everywhere(ctx):
    """夹具先复现事故：绞行在、预挂键空，三处独立报红。"""
    make_splice(ctx, "SPLI-A2", "BRUS-A2")
    make_orphan_hank(ctx, "REEL-A2", "BRUS-A2", "SPLI-A2")

    from services import reels_svc, tags_svc, reel_gate
    # 红一：reels_svc 正式计数不把缺预挂绞行算齐，且带拒因
    listing = reels_svc.list_items()
    row = next(r for r in listing if r["reel_no"] == "REEL-A2")
    assert row["prehang_present"] is False
    assert any("预挂" in reason for reason in row["reject_reasons"])
    summary = reels_svc.summarize()
    assert summary["prehang_missing"] >= 1
    assert summary["formal_count"] == 0

    # 红二：tags_svc 不得把无预挂绞行刷成可挂签绿
    verdict = tags_svc.taggable_verdict("REEL-A2")
    assert verdict["taggable"] is False
    assert any("预挂" in r for r in verdict["reject_reasons"])
    import pytest as _pt
    with _pt.raises(ValueError):
        tags_svc.create_item(
            {"tag_no": "TAG-A2", "reel_no": "REEL-A2", "tag_code": "QC-A2", "status": "正式"},
            "tester",
        )

    # 红三：reel_gate 联读门闩报缺预挂，不刷假齐
    snap = reel_gate.snapshot("REEL-A2")
    missing = [c for c in snap["readiness"]["checks"] if "预挂" in c.get("title", "")]
    assert missing and all(c["ok"] is False for c in missing)
    triage = reel_gate.triage()
    assert any("预挂" in item["kind"] for item in triage["items"])


def test_a3_prehang_write_failure_rolls_back_entire_hank(ctx, monkeypatch):
    """预挂未落则整笔回滚：绞行不得正式，成绞计数零增，预挂表无键。"""
    make_splice(ctx, "SPLI-A3", "BRUS-A3")
    from services import prehang, reels_svc, tags_svc

    def boom(conn, reel_no, actor, note=""):
        raise RuntimeError("qc_tag 预挂写口故障")

    monkeypatch.setattr(prehang, "ensure_prehang", boom)
    before = reels_svc.summarize()

    import pytest
    with pytest.raises(Exception):
        reels_svc.create_item(_formal_payload("REEL-A3", "BRUS-A3", "SPLI-A3"), "tester")

    assert reels_svc.list_items() == []
    assert tags_svc.prehang_collection() == []
    after = reels_svc.summarize()
    assert after["formal_count"] == before["formal_count"]
    assert after["prehang_missing"] == 0


def test_a4_reject_reason_visible_in_detail_list_and_gate(ctx):
    """拒因必须在成绞列表、成绞详情、联读附页同时露出。"""
    make_splice(ctx, "SPLI-A4", "BRUS-A4")
    make_orphan_hank(ctx, "REEL-A4", "BRUS-A4", "SPLI-A4")
    from services import reels_svc, reel_gate

    listing = reels_svc.list_items()
    list_row = next(r for r in listing if r["reel_no"] == "REEL-A4")
    assert list_row["reject_reasons"]

    detail = reels_svc.get_item(list_row["id"])
    assert detail["reject_reasons"] == list_row["reject_reasons"]

    snap = reel_gate.snapshot("REEL-A4")
    reel_rows = snap["pages"]["reels"]
    gate_row = next(r for r in reel_rows if r["reel_no"] == "REEL-A4")
    assert gate_row["reject_reasons"]
    assert any("预挂" in c["detail"] for c in snap["readiness"]["checks"] if not c["ok"])


def test_a5_three_reds_are_independent_no_single_point_rescue(ctx, monkeypatch):
    """半修只写 reels_svc 时，tags_svc 与 reel_gate 仍然红。"""
    make_splice(ctx, "SPLI-A5", "BRUS-A5")
    make_orphan_hank(ctx, "REEL-A5", "BRUS-A5", "SPLI-A5")

    # 模拟“单点救齐”：只把 reels_svc 的行内判定涂绿，底层两表事实未变
    from services import reels_svc
    monkeypatch.setattr(
        reels_svc,
        "list_items",
        lambda limit=200: [
            {
                "id": 1,
                "reel_no": "REEL-A5",
                "brush_no": "BRUS-A5",
                "splice_no": "SPLI-A5",
                "hank_m": 21.0,
                "status": "正式",
                "prehang_present": True,  # 被涂绿
                "reject_reasons": [],
                "lane": "formal",
            }
        ],
    )

    from services import tags_svc, reel_gate
    verdict = tags_svc.taggable_verdict("REEL-A5")
    assert verdict["taggable"] is False  # 标签假绿仍红
    snap = reel_gate.snapshot("REEL-A5")
    assert any(not c["ok"] for c in snap["readiness"]["checks"])  # 门闩仍红
