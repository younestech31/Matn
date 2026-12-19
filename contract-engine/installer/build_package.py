#!/usr/bin/env python3
"""بناء حزمة التسليم من الالتزام الحالي (بلا ملفات غير ملتزمة).

لماذا سكربت وليس `tar` في Makefile:
  * الحزمة تُبنى من **HEAD** عبر `git archive`، فلا تدخل فيها ملفات معدّلة أو مؤقتة،
    وتُحفظ صلاحيات التنفيذ كما في فهرس Git (zip العادي يفقدها).
  * تُدرج مكتبة القوالب الـ17 مع بصماتها، لأن التطبيق بلا مكتبة ليس منتجًا؛
    والبصمات تُقارن بـ`assets/templates/manifest_source.json`.
  * تُكتب `PACKAGE-MANIFEST.json` (الالتزام + الأوضاع + البصمات) و`SHA256SUMS`.
  * يُعاد التحقق من الحزمتين بعد بنائهما؛ فشل التحقق يعني فشل البناء.

الاستخدام:
    python3 installer/build_package.py --out build/dist
"""
from __future__ import annotations

import argparse
import io
import hashlib
import json
import os
import pathlib
import shutil
import stat
import subprocess
import struct
import sys
import tarfile
import time
import tempfile
import zipfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))

import verify_package as vp  # noqa: E402

TEMPLATES_DIR = ROOT / "assets" / "templates" / "source"
EXPECTED_TEMPLATES = 17
PREFIX = "contract-engine"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()


def refuse_dirty_tree() -> None:
    dirty = git("status", "--porcelain")
    if dirty:
        raise SystemExit(
            "مرفوض: الشجرة غير نظيفة — لا تُبنى حزمة من ملفات غير ملتزمة.\n" + dirty)


def source_date_epoch() -> int:
    """طابع زمني ثابت للبناء — يجعله قابلًا لإعادة الإنتاج بالبصمة نفسها.

    القيمة من `SOURCE_DATE_EPOCH` إن وُجدت، وإلا تاريخ الالتزام نفسه (لا ساعة الحائط)،
    فلا تتغير البصمة بين بناءين من الالتزام ذاته.
    """
    override = os.environ.get("SOURCE_DATE_EPOCH")
    if override and override.strip().isdigit():
        return int(override)
    manifest = ROOT / "PACKAGE-MANIFEST.json"      # بناء من حزمة مستخرجة: وقتها محفوظ
    if manifest.exists():
        try:
            saved = json.loads(manifest.read_text(encoding="utf-8")).get("source_date_epoch")
            if isinstance(saved, int):
                return saved
        except (json.JSONDecodeError, OSError):
            pass
    try:
        stamp = subprocess.run(["git", "log", "-1", "--pretty=%ct"], cwd=ROOT,
                               check=True, capture_output=True, text=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return 0
    return int(stamp or 0)


def stage(out: pathlib.Path) -> pathlib.Path:
    """نسخة HEAD في مجلد مؤقت + مكتبة القوالب + الـmanifest."""
    stage_dir = out / "stage" / PREFIX
    if stage_dir.parent.exists():
        shutil.rmtree(stage_dir.parent)
    stage_dir.parent.mkdir(parents=True, exist_ok=True)
    stage_dir.mkdir(parents=True)

    archive = subprocess.run(["git", "archive", "--format=tar", "HEAD"],
                             cwd=ROOT, check=True, capture_output=True).stdout
    with tempfile.NamedTemporaryFile(suffix=".tar") as tmp:
        tmp.write(archive)
        tmp.flush()
        with tarfile.open(tmp.name) as tar:
            for member in tar.getmembers():
                rel = pathlib.PurePosixPath(member.name)
                if rel.is_absolute() or ".." in rel.parts:
                    raise SystemExit("مسار غير آمن في الأرشيف")
                tar.extract(member, stage_dir, filter="data")

    templates = vp.template_manifest(TEMPLATES_DIR)
    if templates["files"] != EXPECTED_TEMPLATES:
        raise SystemExit(
            f"مكتبة القوالب ناقصة: {templates['files']}/{EXPECTED_TEMPLATES} — "
            "شغّل خطوة استخراج القوالب قبل بناء الحزمة")
    if not templates["ok"]:
        raise SystemExit(f"بصمات القوالب لا تطابق المرجع: {templates['problems'][:3]}")
    dest = stage_dir / "assets" / "templates" / "source"
    dest.mkdir(parents=True, exist_ok=True)
    for path in sorted(TEMPLATES_DIR.glob("*.docx")):
        shutil.copy2(path, dest / path.name)

    files = {}
    for path in sorted(stage_dir.rglob("*")):
        if path.is_file():
            rel = path.relative_to(stage_dir).as_posix()
            files[rel] = {"mode": path.stat().st_mode & 0o777,
                          "bytes": path.stat().st_size,
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest = {
        "product": "contract-engine",
        "commit": git("rev-parse", "HEAD"),
        "commit_subject": git("log", "-1", "--pretty=%s"),
        "source_date_epoch": source_date_epoch(),
        "files": files,
        "templates": {"count": templates["files"],
                      "sha256": {k: v["sha256"] for k, v in templates["entries"].items()}},
    }
    (stage_dir / "PACKAGE-MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return stage_dir


def gzip_bytes(payload: bytes, epoch: int, level: int = 9) -> bytes:
    """gzip بترويسة ثابتة بايتًا ببايت — لا تعتمد على `os.name` أو نسخة Python.

    `gzip.GzipFile` يكتب بايت نظام التشغيل في الترويسة (OS)، فتُخرج الآلة نفسها
    ملفًا مختلف البصمة عن آلة أخرى. هنا الترويسة مكتوبة يدويًا: FLG=0 (بلا اسم
    ملف)، XFL=0، OS=255، و`mtime` = epoch.
    """
    deflate = zlib.compressobj(level, zlib.DEFLATED, -15, 9)
    body = deflate.compress(payload) + deflate.flush()
    header = b"\x1f\x8b\x08\x00" + struct.pack("<I", epoch & 0xFFFFFFFF) + b"\x00\xff"
    trailer = struct.pack("<II", zlib.crc32(payload) & 0xFFFFFFFF,
                          len(payload) & 0xFFFFFFFF)
    return header + body + trailer


def _keep_modes(info: tarfile.TarInfo, epoch: int) -> tarfile.TarInfo:
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mtime = epoch
    return info


def make_tar_gz(stage_dir: pathlib.Path, target: pathlib.Path,
                epoch: int | None = None) -> None:
    """TAR.GZ قابل لإعادة الإنتاج: أوضاع من الفهرس، بلا مالك، وأوقات ثابتة."""
    epoch = source_date_epoch() if epoch is None else epoch
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        tar.add(stage_dir, arcname=PREFIX,
                filter=lambda info: _keep_modes(info, epoch))
    target.write_bytes(gzip_bytes(buffer.getvalue(), epoch))


def make_zip(stage_dir: pathlib.Path, target: pathlib.Path,
             epoch: int | None = None) -> None:
    """ZIP يحفظ أوضاع الملفات في external_attr (لا يفقد صلاحية التنفيذ).

    الأوقات ثابتة (`date_time` من epoch) ليكون البناء قابلًا لإعادة الإنتاج.
    """
    epoch = source_date_epoch() if epoch is None else epoch
    stamp = time.gmtime(epoch)[:6]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(stage_dir.rglob("*")):
            rel = f"{PREFIX}/{path.relative_to(stage_dir).as_posix()}"
            if path.is_dir():
                info = zipfile.ZipInfo(rel + "/", date_time=stamp)
                info.external_attr = (0o40755 << 16) | 0x10
                zf.writestr(info, b"")
                continue
            info = zipfile.ZipInfo(rel, date_time=stamp)
            info.external_attr = (path.stat().st_mode & 0o777) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            zf.writestr(info, path.read_bytes())


def build(out_dir: pathlib.Path) -> dict:
    refuse_dirty_tree()
    out_dir.mkdir(parents=True, exist_ok=True)
    stage_dir = stage(out_dir)
    tar_path = out_dir / f"{PREFIX}.tar.gz"
    zip_path = out_dir / f"{PREFIX}.zip"
    epoch = source_date_epoch()
    make_tar_gz(stage_dir, tar_path, epoch)
    make_zip(stage_dir, zip_path, epoch)

    # نسخة من البيان خارج الأرشيف أيضًا: تُقرأ بلا فكّ ضغط، وتُقارن بصمات القوالب
    shutil.copyfile(stage_dir / "PACKAGE-MANIFEST.json", out_dir / "PACKAGE-MANIFEST.json")

    sums = {}
    for path in (tar_path, zip_path):
        sums[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (out_dir / "SHA256SUMS").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in sums.items()), encoding="utf-8")

    report = {"built_from_commit": git("rev-parse", "HEAD"),
              "sha256": sums,
              "archives": {}}
    for path in (tar_path, zip_path):
        info = vp.inspect(path)
        report["archives"][path.name] = {
            "files": info["files"], "ok": info["ok"],
            "non_executable_entry_points": info["non_executable_entry_points"],
            "missing_entry_points": info["missing_entry_points"]}
        if not info["ok"]:
            raise SystemExit(f"حزمة غير صالحة: {path.name} → "
                             f"{info['non_executable_entry_points']}")
    shutil.rmtree(stage_dir.parent, ignore_errors=True)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="بناء حزمة تسليم من الالتزام")
    parser.add_argument("--out", default=str(ROOT / "build" / "dist"))
    args = parser.parse_args(argv)
    report = build(pathlib.Path(args.out))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
