#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""吴江预挂并发双请求脚本（sr07）。

用途：对同一捻接批发起双人抢绞双请求，断言只一路成绞、预挂只一键、正式零重复。
不 import 应用源码，走真实 HTTP，避免解释器从脚本目录加载到伪造模块。

用法：
  python3 -I sr07_wujiang_concurrent.py --base http://127.0.0.1:14000 \
      --user dispatcher --pass silkreel --splice SPLI-WJ --brush BRUS-WJ
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import sys
import urllib.request
import urllib.error


def call(method: str, base: str, path: str, token: str, body: dict | None = None):
    url = base.rstrip("/") + path
    data = json.dumps(body or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data if method == "POST" else None, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Silkreel-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except Exception:
            payload = {"error": str(exc)}
        return exc.code, payload


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:14000")
    ap.add_argument("--user", default="dispatcher")
    ap.add_argument("--password", default="silkreel")
    ap.add_argument("--splice", default="SPLI-WJ")
    ap.add_argument("--brush", default="BRUS-WJ")
    args = ap.parse_args()

    st, body = call("POST", args.base, "/api/login", "",
                    {"username": args.user, "password": args.password})
    if st != 200:
        print("LOGIN FAIL", st, body)
        return 2
    token = body["token"]

    def hank(reel_no: str):
        return call("POST", args.base, "/api/reels", token, {
            "reel_no": reel_no, "brush_no": args.brush, "splice_no": args.splice,
            "hank_m": 20.0, "status": "正式", "lane": "formal",
        })

    with cf.ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(hank, f"REEL-WJ-A"), pool.submit(hank, f"REEL-WJ-B")]
        results = [f.result() for f in cf.as_completed(futs)]
    statuses = sorted(r[0] for r in results)
    print("双请求状态:", statuses)
    for stx, payload in results:
        print(" ", stx, json.dumps(payload, ensure_ascii=False))

    ok = True
    if statuses != [200, 400]:
        ok = False
        print("FAIL: 期望一 200 一 400，实际", statuses)

    _, reels = call("GET", args.base, "/api/reels", token)
    formal = [r for r in reels.get("items", []) if r.get("splice_no") == args.splice]
    print("同批正式绞行数:", len(formal))
    if len(formal) != 1 or not formal[0].get("prehang_present"):
        ok = False
        print("FAIL: 同批应只一路且预挂齐")

    _, pre = call("GET", args.base, "/api/tags/prehang", token)
    keys = [t["reel_no"] for t in pre.get("items", []) if t["reel_no"].startswith("REEL-WJ")]
    print("同源预挂键:", keys)
    if len(keys) != 1:
        ok = False
        print("FAIL: 预挂键应只一键")

    _, rec = call("GET", args.base, "/api/reels/reconcile", token)
    print("对账:", json.dumps(rec, ensure_ascii=False))
    if not rec.get("ok"):
        ok = False
        print("FAIL: 对账不齐")

    print("RESULT:", "PASS 双人抢绞只一路" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
