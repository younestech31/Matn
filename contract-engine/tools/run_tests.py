#!/usr/bin/env python3
"""تشغيل المجموعة كاملة على دفعات (shards) — لبيئات ذات حدّ تنفيذ قصير.

المجموعة تنتهي في ثوانٍ على جهاز عادي، لكن بعض بيئات المراجعة تقطع التنفيذ.
العدد يُقرأ من جمع pytest نفسه، لا يُثبَّت هنا (كي لا يشيخ الرقم في الوصف). هذا السكربت يقسّم الاختبارات إلى دفعات مستقلة، ويعطي ملخّصًا
واحدًا (JSON) + رمز خروج، ويمكن تحديد مهلة لكل دفعة.

أمثلة
    python3 tools/run_tests.py                     # دفعتان، ملخّص فقط
    python3 tools/run_tests.py --shards 6 --timeout 120 --json out.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]


def collect() -> list[str]:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "--collect-only", "-q",
         "-o", "addopts=", "-p", "no:cacheprovider"],
        cwd=ROOT, capture_output=True, text=True)
    ids = [line.strip() for line in result.stdout.splitlines() if "::" in line]
    if not ids:
        raise SystemExit("لم يُجمع أي اختبار:\n" + result.stdout[-800:] + result.stderr[-800:])
    return ids


def run_shard(ids: list[str], index: int, timeout: int | None) -> dict:
    started = time.time()
    cmd = [sys.executable, "-m", "pytest", "-q", "-o", "addopts=",
           "-p", "no:cacheprovider", *ids]
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                              timeout=timeout)
        code, out = proc.returncode, proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        code, out = 124, f"انتهت المهلة ({timeout}s)"
    tail = [line for line in out.strip().splitlines() if line.strip()][-1:] or [""]
    return {"shard": index, "tests": len(ids), "exit": code,
            "seconds": round(time.time() - started, 2), "summary": tail[0][:160],
            "failed": [line.split(" ")[1] for line in out.splitlines()
                       if line.startswith("FAILED ")][:20]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="تشغيل المجموعة على دفعات")
    parser.add_argument("--shards", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=0, help="مهلة كل دفعة (ثانية)")
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args(argv)

    ids = collect()
    shards = [[] for _ in range(max(1, args.shards))]
    for position, test_id in enumerate(ids):
        shards[position % len(shards)].append(test_id)

    results = [run_shard(shard, index, args.timeout or None)
               for index, shard in enumerate(shards, 1)]
    report = {"collected": len(ids), "shards": len(shards),
              "failed": sorted({t for r in results for t in r["failed"]}),
              "results": results,
              "ok": all(r["exit"] == 0 for r in results)}

    print(f"المجموعة: {report['collected']} اختبارًا في {len(shards)} دفعة "
          f"— {'سليمة' if report['ok'] else 'فاشلة'}")
    for row in results:
        mark = "ok  " if row["exit"] == 0 else "FAIL"
        print(f"  {mark} دفعة {row['shard']}: {row['tests']:3d} اختبارًا "
              f"في {row['seconds']:5.1f}s — {row['summary']}")
    if report["failed"]:
        for test_id in report["failed"]:
            print(f"  × {test_id}")
    if args.json_out:
        pathlib.Path(args.json_out).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
