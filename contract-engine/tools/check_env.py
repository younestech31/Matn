#!/usr/bin/env python3
"""فحص بيئة الاختبار: هل الإصدارات المثبتة هي المطلوبة بالضبط؟

«بيئة موحّدة» لا تعني «الحزم موجودة» فقط: pytest 9.0.2 مع 9.0.3 المطلوب، أو
cryptography 46 مع 51، تجربة مختلفة. هذا الفحص يقارن الإصدارات بسطور
`requirements-test.txt` (تثبيت بـ`==`) ويسمّي كل عدم تطابق.

    python3 tools/check_env.py            # تقرير
    python3 tools/check_env.py --strict    # يخرج بالرمز 1 إذا نقص شيء أو اختلف إصدار
"""
from __future__ import annotations

import argparse
import importlib.metadata as metadata
from importlib.metadata import PackageNotFoundError
import json
import pathlib
import platform
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_REQUIREMENTS = ROOT / "requirements-test.txt"
PIN = re.compile(r"^\s*([A-Za-z0-9_.\-]+)\s*==\s*([^\s#;]+)")


def required_versions(path: pathlib.Path | None = None) -> dict[str, str]:
    """الإصدارات المطلوبة من ملف المتطلبات (سطور `==` فقط)."""
    path = pathlib.Path(path or DEFAULT_REQUIREMENTS)
    wanted: dict[str, str] = {}
    if not path.exists():
        return wanted
    for line in path.read_text(encoding="utf-8").splitlines():
        match = PIN.match(line)
        if match:
            wanted[match.group(1)] = match.group(2)
    return wanted


def probe(required: dict[str, str] | None = None,
          requirements_path: pathlib.Path | None = None) -> dict:
    """يقارن المطلوب بالمثبّت. لا يُعدّ «لم أفحص شيئًا» بيئة مطابقة.

    ملف متطلبات غائب أو خالٍ من سطور `==` = خطأ في الفحص نفسه، لا نجاح.
    """
    wanted = dict(required if required is not None else required_versions(requirements_path))
    installed, missing, mismatched = {}, [], []
    for name, want in wanted.items():
        try:
            have = metadata.version(name)
        except PackageNotFoundError:
            missing.append(name)
            continue
        installed[name] = have
        if have != want:
            mismatched.append({"package": name, "required": want, "installed": have})
    source = pathlib.Path(requirements_path or DEFAULT_REQUIREMENTS)
    if required is None and not wanted:
        problem = "missing-file" if not source.exists() else "no-pins"
        return {
            "python": sys.version.split()[0],
            "platform": f"{platform.system()}/{platform.machine()}",
            "sqlite": sqlite3.sqlite_version,
            "requirements": str(source),
            "requirements_error": problem,
            "required": {}, "installed": {}, "missing": [], "mismatched": [],
            "ok": False,
        }
    return {
        "python": sys.version.split()[0],
        "platform": f"{platform.system()}/{platform.machine()}",
        "sqlite": sqlite3.sqlite_version,
        "requirements": str(source),
        "required": wanted,
        "installed": installed,
        "missing": missing,
        "mismatched": mismatched,
        "ok": not missing and not mismatched,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="فحص بيئة اختبار محرّك العقود")
    parser.add_argument("--strict", action="store_true",
                        help="يخرج بالرمز 1 عند نقص حزمة أو اختلاف إصدار")
    parser.add_argument("--requirements", default=str(DEFAULT_REQUIREMENTS))
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args(argv)

    report = probe(requirements_path=pathlib.Path(args.requirements))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        pathlib.Path(args.json_out).write_text(text, encoding="utf-8")
    print(text)

    if report["ok"]:
        print("✓ بيئة مطابقة للمتطلبات المثبتة: يمكن جمع المجموعة كلها.",
              file=sys.stderr)
        return 0
    parts = []
    if report.get("requirements_error"):
        detail = ("ملف المتطلبات غير موجود: " if report["requirements_error"] == "missing-file"
                  else "ملف المتطلبات بلا أي إصدار مثبّت بـ==: ")
        parts.append(detail + str(report.get("requirements")))
    if report["missing"]:
        parts.append("ناقص: " + ", ".join(report["missing"]))
    for item in report["mismatched"]:
        parts.append(f"{item['package']}: مثبّت {item['installed']} والمطلوب "
                     f"{item['required']}")
    print("✗ " + " · ".join(parts) +
          " — ثبّت بالأمر: python3 -m pip install -r requirements-test.txt",
          file=sys.stderr)
    return 1 if args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
