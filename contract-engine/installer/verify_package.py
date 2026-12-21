#!/usr/bin/env python3
"""التحقق من حزمة التسليم: الصلاحيات، الملفات، والبصمة.

السياق: استخراج ZIP على لينكس لا يحفظ صلاحية التنفيذ (وضع 100644 بدل 100755)،
فيبدو المستودع «معدّلًا» ويُفشل اختبار `test_shipped_entry_points_are_executable`.
لذلك صار إنشاء الحزمة عبر `git archive` (يحفظ الأوضاع من الفهرس)، وهذا السكربت
يتحقق من الأوضاع **داخل الأرشيف** ويستطيع استخراجًا يحفظها أو إصلاح استخراج سابق.

المستخرج لا يثق بالأرشيف: يرفض المسارات المطلقة ومسارات `..` **وكل عنصر**
قبل كتابة أي ملف (انظر `UnsafeArchive`)، لأن أداة التحقق قد تُستدعى على حزمة
وصلت من جهة غير موثوقة.

أمثلة
    python3 installer/verify_package.py build/dist/contract-engine.tar.gz
    python3 installer/verify_package.py build/dist/contract-engine.zip --extract /tmp/x
    python3 installer/verify_package.py --repair /tmp/x
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import stat
import sys
import tarfile
import zipfile

#: نقاط الدخول التي يجب أن تكون قابلة للتنفيذ في الحزمة
ENTRY_POINTS = (
    "apps/desktop/web_main.py",
    "installer/install.sh",
    "installer/build_package.py",
    "installer/verify_package.py",
    "tools/cli.py",
    "tools/extract_library.py",
    "tools/run_tests.py",
    "tools/screenshot_ui.py",
    "tools/verify_library.py",
)


class UnsafeArchive(Exception):
    """اسم عنصر داخل الأرشيف يحاول الخروج من مجلد الاستخراج أو يخالف شكله."""

    def __init__(self, name: str, reason: str) -> None:
        super().__init__(f"مسار غير آمن في الأرشيف ({reason}): {name!r}")
        self.name = name
        self.reason = reason


def _unsafe_reason(name: str) -> str:
    """سبب رفض الاسم، أو نص فارغ إن كان آمنًا. لا يرفع استثناءً."""
    raw = (name or "").replace("\\", "/")
    if not raw or not raw.strip("/"):
        return "empty"
    if len(raw) > 1 and raw[1] == ":":          # C:\evil , C:evil
        return "drive"
    if raw.startswith("/"):                     # /etc/passwd , //host/share
        return "absolute"
    if any(part == ".." for part in raw.split("/")):
        return "traversal"
    return ""


def safe_relative(name: str) -> str:
    """يحوّل اسم عنصر إلى مسار نسبي مُطبَّع، أو يرفضه."""
    reason = _unsafe_reason(name)
    if reason:
        raise UnsafeArchive(name, reason)
    parts = [part for part in name.replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts:                                # "." أو "./"
        raise UnsafeArchive(name, "empty")
    return "/".join(parts)


def _resolve_within(root: pathlib.Path, rel: str) -> pathlib.Path:
    """يتأكد بعد التطبيع أن الملف سيبقى داخل مجلد الاستخراج."""
    base = root.resolve()
    out = (base / rel).resolve()
    if out != base and base not in out.parents:
        raise UnsafeArchive(rel, "escapes-target")
    return out


def _iter_members(archive: pathlib.Path):
    """(الاسم، الوضع، النوع، الحجم) لكل عنصر — النوع: file | dir | special.

    عناصر المجلدات تُمرَّر أيضًا كي تُفحص أسماؤها: مجلد اسمه `../x/` كان يُتجاوز
    قبل التحقق فيحصل الأرشيف على تقرير نظيف رغم احتوائه اسمًا غير آمن.
    """
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                bits = info.external_attr >> 16
                mode, kind = bits & 0o777, bits & 0o170000
                if kind == 0o040000 or (info.is_dir() and kind == 0):
                    yield info.filename, mode, "dir", 0
                    continue
                yield (info.filename, mode,
                       "file" if kind in (0, 0o100000) else "special",
                       info.file_size)
    else:
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                if member.isdir():
                    yield member.name, member.mode & 0o777, "dir", 0
                elif member.isfile():
                    yield member.name, member.mode & 0o777, "file", member.size
                else:                                  # رابط رمزي/صلب، جهاز، أنبوب
                    yield member.name, member.mode & 0o777, "special", 0


def _plan(archive: pathlib.Path, strict: bool = True):
    """مسار واحد للتحقق: يُرجع (الخطة، المشاكل).

    `extract()` يناديها بـstrict=True فترفع `UnsafeArchive`، و`inspect()` بـstrict=False
    فتُرجع المشاكل نفسها في التقرير. هكذا لا يمكن أن يوافق الفحص على أرشيف يرفضه
    المستخرج (روابط، تكرارات بعد التطبيع، مسارات خارجة، مجلدات باسم غير آمن).
    """
    plan: list[tuple[str, int, str, int]] = []
    problems: list[dict] = []
    seen: dict[str, str] = {}
    for raw, mode, kind, size in _iter_members(archive):
        reason = _unsafe_reason(raw)
        if not reason and kind == "special":
            reason = "not-a-regular-file"
        if reason:
            problems.append({"name": raw, "reason": reason})
            continue
        if kind == "dir":                 # المجلدات لا تُستخرج؛ يكفي أن اسمها آمن
            continue
        rel = safe_relative(raw)
        if rel in seen:
            problems.append({"name": raw, "reason": "duplicate-entry"})
            continue
        seen[rel] = raw
        plan.append((rel, mode, raw, size))
    if strict and problems:
        raise UnsafeArchive(problems[0]["name"], problems[0]["reason"])
    return plan, problems


def _strip_prefix(name: str, prefix: str) -> str:
    return name[len(prefix):] if prefix and name.startswith(prefix) else name


def _archive_prefix(names: list[str]) -> str:
    """بادئة المجلد الجذري داخل الأرشيف (git archive --prefix=…)."""
    tops = {n.split("/", 1)[0] for n in names if "/" in n}
    return f"{tops.pop()}/" if len(tops) == 1 else ""


def template_manifest(
    source_dir: pathlib.Path,
    *,
    manifest_name: str = "manifest_source.json",
) -> dict:
    """بصمات مكتبة القوالب داخل الحزمة — تُطابق manifest_matn.json أو manifest_source.json."""
    manifest_path = source_dir.parent / manifest_name
    expected = {}
    if manifest_path.exists():
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = raw.get("files", []) if isinstance(raw, dict) else list(raw)
        for item in entries:
            name = item.get("file") or item.get("name") or item.get("path", "")
            digest = item.get("sha256") or item.get("file_sha256", "")
            if name and digest:
                expected[pathlib.Path(name).name] = digest
    files = sorted(p for p in source_dir.glob("*.docx")) if source_dir.is_dir() else []
    entries = {}
    problems = []
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries[path.name] = {"sha256": digest, "bytes": path.stat().st_size}
        want = expected.get(path.name)
        if want and want != digest:
            problems.append({"file": path.name, "reason": "hash-mismatch"})
    missing = sorted(set(expected) - set(entries))
    for name in missing:
        problems.append({"file": name, "reason": "missing"})
    return {"root": str(source_dir), "manifest": manifest_name, "files": len(entries),
            "entries": entries, "expected": len(expected), "problems": problems,
            "ok": not problems}


def inspect(archive: pathlib.Path) -> dict:
    """تقرير الحزمة — مشتق كليًا من خطة الاستخراج (`_plan`).

    لا توجد قائمة ثانية للملفات: نقطة الدخول لا تظهر في التقرير إلا إذا كانت في خطة
    الاستخراج ملفًا عاديًا سيُكتب فعلًا. (خلل سابق: `S_IFDIR` بلا شرطة مائلة كان
    يُخفى عن `_plan` ويظهر في تقرير الفحص، فيوافق الفحص على أرشيف لا يُستخرج منه شيء.)
    """
    if not archive.exists():
        raise SystemExit(f"لا يوجد ملف: {archive}")
    if archive.name.endswith(".zip"):
        kind = "zip"
    elif archive.suffix in (".gz", ".tgz") or archive.name.endswith(".tar.gz"):
        kind = "tar.gz"
    else:
        raise SystemExit("صيغة غير مدعومة: استخدم .tar.gz أو .zip (ناتج git archive)")

    plan, unsafe = _plan(archive, strict=False)      # نفس قواعد المستخرج، بلا كتابة
    prefix = _archive_prefix([rel for rel, _mode, _raw, _size in plan])
    entries = {_strip_prefix(rel, prefix): {"mode": mode, "bytes": size}
               for rel, mode, _raw, size in plan}

    missing = [p for p in ENTRY_POINTS if p not in entries]
    non_exec = [p for p in ENTRY_POINTS
                if p in entries and not entries[p]["mode"] & stat.S_IXUSR]
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    return {
        "archive": str(archive),
        "kind": kind,
        "prefix": prefix,
        "files": len(entries),
        "sha256": digest,
        "entry_points": {p: oct(entries[p]["mode"]) for p in ENTRY_POINTS if p in entries},
        "missing_entry_points": missing,
        "non_executable_entry_points": non_exec,
        "unsafe_entries": unsafe,
        "ok": not missing and not non_exec and not unsafe,
    }


def extract(archive: pathlib.Path, target: pathlib.Path) -> dict:
    """استخراج يحفظ صلاحيات التنفيذ، ولا يخرج عن `target` مهما كان الأرشيف.

    الترتيب مقصود: تُفحص **كل** أسماء العناصر أولًا (`_plan`)، ثم يُكتب أول ملف.
    أرشيف فيه عنصر واحد خبيث لا يُستخرج منه شيء إطلاقًا.
    """
    if not archive.exists():
        raise SystemExit(f"لا يوجد ملف: {archive}")
    plan, _problems = _plan(archive, strict=True)   # يرفع UnsafeArchive عند أي شك
    for rel, _mode, _raw, _size in plan:
        _resolve_within(target, rel)          # فحص ثانٍ بعد التطبيع، قبل أي كتابة

    target.mkdir(parents=True, exist_ok=True)
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            for rel, mode, raw, _size in plan:
                out = _resolve_within(target, rel)   # يُحفظ المجلد الجذري كما في الأرشيف
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(zf.read(raw))
                if mode:
                    out.chmod(mode)
    else:
        with tarfile.open(archive) as tar:
            for rel, mode, raw, _size in plan:
                out = _resolve_within(target, rel)
                out.parent.mkdir(parents=True, exist_ok=True)
                payload = tar.extractfile(raw)
                out.write_bytes(payload.read() if payload else b"")
                out.chmod(mode)
    return {"extracted_to": str(target), "files": len(plan)}


def _safe_entry_path(root: pathlib.Path, rel: str) -> pathlib.Path:
    """مسار نقطة الدخول بشرط: ملف عادي داخل الجذر، بلا روابط في أي مكوّن.

    `Path.chmod` و`Path.stat` يتبعان الروابط الرمزية؛ لذلك يُفحص كل مكوّن وسيط
    بـ`is_symlink()` قبل أي تغيير صلاحية، ثم يُتحقق أن المسار النهائي داخل الجذر.
    """
    base = root.resolve()
    path = root / rel
    parts = pathlib.PurePosixPath(rel).parts
    for index in range(1, len(parts)):
        parent = root.joinpath(*parts[:index])
        if parent.is_symlink():
            raise UnsafeArchive(rel, "symlink-parent")
    if path.is_symlink():
        raise UnsafeArchive(rel, "symlink")
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(rel)
    resolved = path.resolve()
    if resolved != base and base not in resolved.parents:
        raise UnsafeArchive(rel, "escapes-target")
    return path


def _reject_symlinked_ancestors(path: pathlib.Path) -> None:
    """يرفض مسارًا يصل إلى الجذر عبر مجلد أب هو رابط رمزي.

    الحالة: `/tmp/alias/pkg` حيث `alias` رابط إلى مجلد خارجي و`pkg` مجلد حقيقي.
    `root.is_symlink()` تعود `False`، لكن كل الملفات المعدّلة ستكون في الخارج.
    السياسة: أي إعادة توجيه عبر مكوّن أب مرفوضة افتراضيًا. للاستثناء المعلن
    (أنظمة يكون فيها مجلد مؤقتاتها نفسه رابطًا) يُستخدم
    `CE_ALLOW_SYMLINKED_ANCESTORS=1`.
    """
    if os.environ.get("CE_ALLOW_SYMLINKED_ANCESTORS") == "1":
        return
    absolute = pathlib.Path(os.path.abspath(path))     # يطبّع . و.. بلا حلّ الروابط
    if absolute == pathlib.Path(os.path.realpath(path)):
        return
    current = pathlib.Path(absolute.anchor or ".")
    for part in absolute.parts[1:] if absolute.anchor else absolute.parts:
        current = current / part
        if current.is_symlink():
            raise UnsafeArchive(str(path), f"symlink-ancestor: {current}")
    raise UnsafeArchive(str(path), "symlink-ancestor")


def _checked_root(root: pathlib.Path) -> pathlib.Path:
    """جذر الحزمة نفسه: مجلد حقيقي لا رابط رمزي.

    فحص المكوّنات الداخلية لا يكفي: لو كان `root` رابطًا إلى مجلد خارجي، فإن كل
    نقطة دخول «تبدو» داخل الجذر بينما الملفات المُعدَّلة في مكان آخر.
    """
    if root.is_symlink():
        raise UnsafeArchive(str(root), "symlink-root")
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(str(root))
    _reject_symlinked_ancestors(root)
    return root.resolve()


def repair(root: pathlib.Path) -> dict:
    """يعيد صلاحية التنفيذ لنقاط الدخول ويزيل آثار «معدّل» في git.

    النتيجة `ok` تعني: كل نقاط الدخول موجودة، ملفات عادية داخل الجذر، وقابلة
    للتنفيذ **بعد** الإصلاح. الملفات الصحيحة أصلًا تُذكر في `already_ok`،
    والمرفوضة (رابط رمزي أو خارج الجذر أو منصة لا تدعم إصلاح الأوضاع الآمن)
    في `refused` ولا تُلمس.
    """
    restored, already_ok, missing, refused = [], [], [], []
    try:
        root = _checked_root(pathlib.Path(root))
    except UnsafeArchive as exc:
        return {"root": str(root), "restored": [], "already_ok": [], "missing": [],
                "refused": [{"path": ".", "reason": exc.reason}], "ok": False}
    except FileNotFoundError:
        return {"root": str(root), "restored": [], "already_ok": [],
                "missing": list(ENTRY_POINTS), "refused": [], "ok": False}
    for rel in ENTRY_POINTS:
        try:
            path = _safe_entry_path(root, rel)
        except UnsafeArchive as exc:
            refused.append({"path": rel, "reason": exc.reason})
            continue
        except FileNotFoundError:
            missing.append(rel)
            continue
        # واصف مفتوح بـO_NOFOLLOW: يُغلق نافذة استبدال المسار بين الفحص والتعديل،
        # و`fstat`/`fchmod` يعملان على الـinode نفسه الذي فُحص.
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        except OSError:
            refused.append({"path": rel, "reason": "unreadable"})
            continue
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                refused.append({"path": rel, "reason": "not-a-regular-file"})
                continue
            if info.st_nlink > 1:
                # رابط صلب: chmod هنا يغيّر صلاحية ملف آخر خارج الحزمة
                refused.append({"path": rel, "reason": "hardlink"})
                continue
            if info.st_mode & stat.S_IXUSR:
                already_ok.append(rel)
                continue
            if not hasattr(os, "fchmod"):
                refused.append({"path": rel, "reason": "mode-repair-unsupported"})
                continue
            os.fchmod(fd, (info.st_mode & 0o777) | 0o111)
            restored.append(rel)
        finally:
            os.close(fd)
    return {"root": str(root), "restored": restored, "already_ok": already_ok,
            "missing": missing, "refused": refused,
            "ok": not missing and not refused}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="التحقق من حزمة تسليم محرّك العقود")
    parser.add_argument("archive", nargs="?", help="ملف .tar.gz أو .zip")
    parser.add_argument("--extract", metavar="DIR", default=None)
    parser.add_argument("--repair", metavar="DIR", default=None)
    parser.add_argument("--templates", metavar="DIR", default=None,
                        help="مجلد مكتبة القوالب للتحقق من بصماتها داخل الحزمة")
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args(argv)

    result: dict
    if args.repair:
        result = repair(pathlib.Path(args.repair))
    elif args.templates:
        result = template_manifest(pathlib.Path(args.templates))
    elif args.archive:
        archive = pathlib.Path(args.archive)
        result = inspect(archive)
        if args.extract:
            try:
                result["extract"] = extract(archive, pathlib.Path(args.extract))
            except UnsafeArchive as exc:
                raise SystemExit(f"رُفض الاستخراج — {exc}") from exc
    else:
        parser.error("حدّد أرشيفًا أو --repair")
        return 2

    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json_out:
        pathlib.Path(args.json_out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main())
