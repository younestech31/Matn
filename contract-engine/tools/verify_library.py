#!/usr/bin/env python3
"""فاحص مكتبة القوالب الرسمية: الـ17 ملفًا مقابل manifest_matn.json بايتًا ببايت.

لا يكتب هذا السكربت أي قالب؛ ملفات ``assets/templates/matn`` رسمية ولا يولّدها شيء.
يرجع 1 إن نقص ملف، أو اختلف حجمه أو بصمته، أو وُجد DOCX زائد، أو حزمة OOXML تالفة.

    python3 tools/verify_library.py                    # التقرير الكامل
    python3 tools/verify_library.py --quiet            # الحكم فقط (المثبّت)
    python3 tools/verify_library.py --write-inventory  # إعادة توليد inventory.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from ce import library  # noqa: E402
from ce.docx_engine import template_tokens  # noqa: E402
from ce.docx_package import package_problems  # noqa: E402
from ce.docx_pagination import inspect_template_layout  # noqa: E402

TEMPLATES = ROOT / "assets" / "templates" / "matn"
INVENTORY = TEMPLATES.parent / "inventory.json"


def inventory() -> dict:
    """جرد بنيوي للمكتبة الموحّدة، مشتق من الملفات نفسها."""
    out = {}
    for key in library.OFFICIAL_KEYS:
        raw = (TEMPLATES / f"{key}.docx").read_bytes()
        tokens = template_tokens(raw)
        layout = inspect_template_layout(raw)
        out[key] = {
            "paragraphs": sum(p["paragraphs"] for p in tokens["parts"].values()),
            "tables": sum(p["tables"] for p in tokens["parts"].values()),
            "sections": layout["section_count"],
            "parts": sorted(tokens["parts"]),
            "page_fields_in_footer": any(f["has_page_field"] for f in layout["footers"]),
            "tokens": tokens["tokens"],
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="فحص مكتبة القوالب الرسمية")
    parser.add_argument("--quiet", action="store_true", help="الحكم والمشاكل فقط")
    parser.add_argument("--write-inventory", action="store_true",
                        help="إعادة توليد inventory.json من الملفات الرسمية")
    args = parser.parse_args(argv)

    report = library.check_library(TEMPLATES)
    for name in report["files"]:
        faults = package_problems((TEMPLATES / name).read_bytes())
        if faults:
            report["problems"].setdefault(pathlib.Path(name).stem, "; ".join(faults))
    if not report["problems"]:
        if args.write_inventory:
            INVENTORY.write_text(
                json.dumps(inventory(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        elif not INVENTORY.is_file() or json.loads(
                INVENTORY.read_text(encoding="utf-8")) != inventory():
            report["problems"]["inventory.json"] = "stale: run --write-inventory"
    report["complete"] = not report["problems"]

    if args.quiet:
        print(f"{report['verified']}/{report['expected']} قالبًا رسميًا مطابقًا للبيان")
        for name, reason in report["problems"].items():
            print(f"{name}: {reason}", file=sys.stderr)
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
