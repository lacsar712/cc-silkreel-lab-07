# -*- coding: utf-8 -*-
"""sr07 · 丙路径：同捻接批双人抢绞只一路（唯一约束 + 事务）；捻接台已绞徽只认真实成绞。"""
from __future__ import annotations

import sqlite3
import threading

import pytest

from conftest import make_orphan_hank, make_splice


def _payload(reel_no, splice_no="SPLI-C1", brush_no="BRUS-C1"):
    return {
        "reel_no": reel_no,
        "brush_no": brush_no,
        "splice_no": splice_no,
        "hank_m": 20.0,
        "status": "正式",
        "note": "抢绞",
    }


def test_c1_two_workers_same_splice_batch_only_one_hank_wins(ctx):
    make_splice(ctx, "SPLI-C1", "BRUS-C1")
    from services import reels_svc, tags_svc

    barrier = threading.Barrier(2)
    outcomes: list[dict] = []

    def worker(reel_no):
        barrier.wait()
        try:
            item = reels_svc.create_item(_payload(reel_no), f"worker-{reel_no}")
            outcomes.append({"ok": True, "item": item})
        except (sqlite3.IntegrityError, ValueError) as exc:
            outcomes.append({"ok": False, "err": str(exc)})

    t1 = threading.Thread(target=worker, args=("REEL-C1A",))
    t2 = threading.Thread(target=worker, args=("REEL-C1B",))
    t1.start(); t2.start(); t1.join(); t2.join()

    wins = [o for o in outcomes if o["ok"]]
    losses = [o for o in outcomes if not o["ok"]]
    assert len(wins) == 1
    assert len(losses) == 1

    formal = [r for r in reels_svc.list_items() if r["lane"] == "formal"]
    assert len(formal) == 1
    assert len(tags_svc.prehang_collection()) == 1
    assert reels_svc.reconcile()["ok"] is True


def test_c2_same_reel_no_double_request_only_one_persists(ctx):
    make_splice(ctx, "SPLI-C2", "BRUS-C2")
    from services import reels_svc

    barrier = threading.Barrier(2)
    errors: list[Exception] = []

    def worker():
        barrier.wait()
        try:
            reels_svc.create_item(_payload("REEL-C2", "SPLI-C2", "BRUS-C2"), "worker")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start(); t2.start(); t1.join(); t2.join()

    assert len(errors) == 1
    formal = [r for r in reels_svc.list_items() if r["lane"] == "formal"]
    assert len(formal) == 1


def test_c3_http_double_request_one_200_one_400(ctx):
    make_splice(ctx, "SPLI-C3", "BRUS-C3")
    from http_core import handle

    st, body, *_ = handle("POST", "/api/login", {"username": "dispatcher", "password": "silkreel"}, {}, {})
    token = __import__("json").loads(body)["token"]
    headers = {"X-Silkreel-Token": token}

    barrier = threading.Barrier(2)
    results: list[int] = []

    def req(reel_no):
        barrier.wait()
        stx, bx, *_ = handle(
            "POST", "/api/reels",
            {"reel_no": reel_no, "brush_no": "BRUS-C3", "splice_no": "SPLI-C3",
             "hank_m": 20.0, "status": "正式"},
            {}, dict(headers),
        )
        results.append(stx)

    t1 = threading.Thread(target=req, args=("REEL-C3A",))
    t2 = threading.Thread(target=req, args=("REEL-C3B",))
    t1.start(); t2.start(); t1.join(); t2.join()

    assert sorted(results) == [200, 400]
    from services import reels_svc
    formal = [r for r in reels_svc.list_items() if r["lane"] == "formal"]
    assert len(formal) == 1
    assert reels_svc.reconcile()["ok"] is True


def test_c4_splice_hanked_badge_requires_formal_hank_with_prehang(ctx):
    """捻接台详情：正式成绞且预挂齐才亮已绞徽；缺预挂绞行不亮。"""
    make_splice(ctx, "SPLI-C4A", "BRUS-C4A")
    make_splice(ctx, "SPLI-C4B", "BRUS-C4B")
    make_orphan_hank(ctx, "REEL-C4B", "BRUS-C4B", "SPLI-C4B")  # 绞在、预挂空
    from services import reels_svc, splices_svc

    reels_svc.create_item(
        {"reel_no": "REEL-C4A", "brush_no": "BRUS-C4A", "splice_no": "SPLI-C4A",
         "hank_m": 20.0, "status": "正式"},
        "tester",
    )

    rows = splices_svc.list_items()
    by_no = {r["splice_no"]: r for r in rows}
    assert by_no["SPLI-C4A"]["hanked"] is True
    assert by_no["SPLI-C4B"]["hanked"] is False
    assert by_no["SPLI-C4B"]["hank_block_reasons"]


def test_c5_shadow_lane_never_blocks_formal_splice_slot(ctx):
    """影子成绞不占正式捻接批名额：同批仍可正式成绞一次。"""
    make_splice(ctx, "SPLI-C5", "BRUS-C5")
    from services import reels_svc

    shadow = reels_svc.create_item(
        {"reel_no": "REEL-C5S", "brush_no": "BRUS-C5", "splice_no": "SPLI-C5",
         "hank_m": 19.0, "status": "正式"},
        "tester", lane="shadow",
    )
    assert shadow["lane"] == "shadow"

    formal = reels_svc.create_item(
        {"reel_no": "REEL-C5F", "brush_no": "BRUS-C5", "splice_no": "SPLI-C5",
         "hank_m": 19.0, "status": "正式"},
        "tester",
    )
    assert formal["lane"] == "formal" and formal["prehang_present"] is True
    # 第二次正式成绞同批必拒
    with pytest.raises((sqlite3.IntegrityError, ValueError)):
        reels_svc.create_item(
            {"reel_no": "REEL-C5F2", "brush_no": "BRUS-C5", "splice_no": "SPLI-C5",
             "hank_m": 19.0, "status": "正式"},
            "tester",
        )
