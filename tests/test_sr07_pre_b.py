# -*- coding: utf-8 -*-
"""sr07 · 乙路径：成绞意图进旁路账册，双写两轨影子绞与影子预挂；正式零改；升正后标签改读预挂集合。"""
from __future__ import annotations

from conftest import make_splice


def _payload(reel_no="REEL-B1", brush_no="BRUS-B1", splice_no="SPLI-B1"):
    return {
        "reel_no": reel_no,
        "brush_no": brush_no,
        "splice_no": splice_no,
        "hank_m": 18.0,
        "status": "正式",
        "note": "乙路径旁路成绞",
    }


def _formal_counts(ctx):
    conn = ctx.db.connect()
    reels = conn.execute("SELECT COUNT(*) AS c FROM small_reel").fetchone()["c"]
    tags = conn.execute("SELECT COUNT(*) AS c FROM qc_tag").fetchone()["c"]
    conn.close()
    return reels, tags


def test_b1_shadow_intent_dual_writes_shadow_tables_touches_nothing_formal(ctx):
    make_splice(ctx, "SPLI-B1", "BRUS-B1")
    from services import reels_svc

    assert _formal_counts(ctx) == (0, 0)
    item = reels_svc.create_item(_payload(), "tester", lane="shadow")

    assert item["lane"] == "shadow"
    assert item["promoted"] is False
    shadow = reels_svc.list_shadow()
    assert len(shadow) == 1 and shadow[0]["reel_no"] == "REEL-B1"
    # 影子两轨同事务齐套
    from services import prehang
    assert prehang.shadow_prehang_keys() == ["REEL-B1"]

    # 正式零改
    assert _formal_counts(ctx) == (0, 0)
    from services import tags_svc
    assert tags_svc.prehang_collection() == []  # 影子预挂未升正，正式读集合不含
    assert reels_svc.summarize()["formal_count"] == 0


def test_b2_shadow_dual_write_is_atomic(ctx, monkeypatch):
    """影子预挂写失败时影子绞行一并回滚。"""
    make_splice(ctx, "SPLI-B2", "BRUS-B2")
    from services import prehang, reels_svc

    def boom(conn, reel_no, actor, note=""):
        raise RuntimeError("影子预挂写口故障")

    monkeypatch.setattr(prehang, "ensure_shadow_prehang", boom)
    import pytest
    with pytest.raises(Exception):
        reels_svc.create_item(_payload("REEL-B2", "BRUS-B2", "SPLI-B2"), "tester", lane="shadow")

    assert reels_svc.list_shadow() == []
    assert prehang.shadow_prehang_keys() == []
    assert _formal_counts(ctx) == (0, 0)


def test_b3_promotion_moves_both_tracks_and_tag_reads_prehang_set(ctx):
    make_splice(ctx, "SPLI-B3", "BRUS-B3")
    from services import reels_svc, tags_svc, prehang

    item = reels_svc.create_item(_payload("REEL-B3", "BRUS-B3", "SPLI-B3"), "tester", lane="shadow")
    assert tags_svc.taggable_verdict("REEL-B3")["taggable"] is False  # 未升正不可挂签

    promoted = reels_svc.promote_shadow(item["id"], "reviewer")
    assert promoted["lane"] == "formal"
    assert promoted["promoted"] is True
    assert promoted["status"] == "正式"

    # 影子清空、正式两轨齐套
    assert reels_svc.list_shadow() == []
    assert prehang.shadow_prehang_keys() == []
    assert "REEL-B3" in {t["reel_no"] for t in tags_svc.prehang_collection()}

    # 升正后标签改读预挂集合：可挂签绿，且真实挂签成功
    verdict = tags_svc.taggable_verdict("REEL-B3")
    assert verdict["taggable"] is True
    tag = tags_svc.create_item(
        {"tag_no": "TAG-B3", "reel_no": "REEL-B3", "tag_code": "QC-B3", "status": "正式"},
        "reviewer",
    )
    assert tag["reel_no"] == "REEL-B3"

    # 定档后禁止绞行有、预挂无
    rec = reels_svc.reconcile()
    assert rec["ok"] is True
    assert rec["prehang_missing"] == []


def test_b4_reconcile_flags_orphan_shadow_pair_and_formal_zero_change(ctx):
    """旁路账册同样禁止单轨：影子绞在、影子预挂无必须报红。"""
    make_splice(ctx, "SPLI-B4", "BRUS-B4")
    from services import reels_svc
    reels_svc.create_item(_payload("REEL-B4", "BRUS-B4", "SPLI-B4"), "tester", lane="shadow")

    # 手工删掉影子预挂，制造单轨影子
    conn = ctx.db.connect()
    conn.execute("DELETE FROM qc_tag_shadow WHERE reel_no=?", ("REEL-B4",))
    conn.commit()
    conn.close()

    rec = reels_svc.reconcile()
    assert rec["ok"] is False
    assert "REEL-B4" in rec["shadow_prehang_missing"]
    # 正式表依旧零改
    assert _formal_counts(ctx) == (0, 0)
