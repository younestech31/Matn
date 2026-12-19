#!/usr/bin/env python3
"""تقرير المطابقة الحرفية: المستخرج الأصلي مقابل النسخة المثبَّتة (بايتًا ببايت)."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from ce import library  # noqa: E402
from ce.db import sha256_hex  # noqa: E402

SOURCE = ROOT / "assets" / "templates" / "source"
MANIFEST = ROOT / "assets" / "templates" / "manifest_source.json"


def main() -> int:
    manifest = {row["key"]: row for row in json.loads(MANIFEST.read_text())}
    rows = []
    failures = 0
    for key in library.EXTRACTED_KEYS:
        path = SOURCE / f"{key}.docx"
        if not path.exists():
            rows.append({"key": key, "status": "MISSING"})
            failures += 1
            continue
        data = path.read_bytes()
        digest = sha256_hex(data)
        expected = manifest.get(key, {}).get("sha256")
        status = "IDENTICAL" if digest == expected else "MISMATCH"
        failures += 0 if status == "IDENTICAL" else 1
        rows.append({"key": key, "bytes": len(data), "sha256": digest,
                     "status": status})
    report = {
        "source_dir": str(SOURCE),
        "files": len(rows),
        "identical": sum(1 for r in rows if r["status"] == "IDENTICAL"),
        "mismatched": failures,
        "counts": {
            "observed_rows": len(library.DOC_TYPES),
            "downloadable": sum(1 for d in library.DOC_TYPES if d.downloadable),
            "extracted": len(library.EXTRACTED_KEYS),
            "no_file": sum(1 for d in library.DOC_TYPES if not d.downloadable),
        },
        "rows": rows,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
