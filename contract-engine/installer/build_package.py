#!/usr/bin/env python3
"""بناء حزمة التسليم من الالتزام الحالي (بلا ملفات غير ملتزمة).

لماذا سكربت وليس `tar` في Makefile:
  * الحزمة تُبنى من **HEAD** عبر `git archive`، فلا تدخل فيها ملفات معدّلة أو مؤقتة،
    وتُحفظ صلاحيات التنفيذ كما في فهرس Git (zip العادي يفقدها).
  * تُدرج مكتبة القوالب الرسمية الـ17 مع بصماتها، لأن التطبيق بلا مكتبة ليس منتجًا؛
    والبناء يُرفض إن نقص ملف أو خالف `assets/templates/manifest_matn.json`.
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

sys.path.insert(0, str(ROOT / "core"))

import verify_package as vp  # noqa: E402
from ce import library  # noqa: E402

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


def _extract_git_tar(repo_root: pathlib.Path, treeish: str, dest: pathlib.Path,
                     paths: tuple[str, ...] = (),
                     modes: dict[pathlib.Path, int] | None = None) -> None:
    cmd = ["git", "archive", "--format=tar", treeish, *paths]
    archive = subprocess.run(cmd, cwd=repo_root, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        base = dest.resolve()
        for member in tar.getmembers():
            rel = pathlib.PurePosixPath(member.name)
            if rel.is_absolute() or ".." in rel.parts:
                raise SystemExit("مسار غير آمن في الأرشيف")
            if not (member.isfile() or member.isdir()):
                raise SystemExit("عنصر غير عادي في الأرشيف")
            out = (base / member.name).resolve()
            if out != base and base not in out.parents:
                raise SystemExit("مسار يخرج عن مجلد الاستخراج")
            if modes is not None:
                modes[out] = member.mode & 0o777
            if hasattr(tarfile, "data_filter"):
                tar.extract(member, dest, filter="data")
            elif member.isdir():
                out.mkdir(parents=True, exist_ok=True)
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                src = tar.extractfile(member)
                out.write_bytes(src.read() if src else b"")
                out.chmod(member.mode & 0o777)


def _stage_desktop_runtime(repo_root: pathlib.Path, stage_dir: pathlib.Path) -> bool:
    """Build and bundle unified web UI + bridge from HEAD into desktop_runtime/."""
    tracked = set(
        subprocess.run(
            ["git", "ls-tree", "--name-only", "HEAD"],
            cwd=repo_root, check=True, capture_output=True, text=True,
        ).stdout.splitlines()
    )
    if not {"web", "server"}.issubset(tracked):
        return False

    tracked_web = set(
        subprocess.run(
            ["git", "ls-tree", "--name-only", "HEAD", "web/"],
            cwd=repo_root, check=True, capture_output=True, text=True,
        ).stdout.splitlines()
    )
    has_react_ui = "web/src" in tracked_web
    react_required = ("package.json", "package-lock.json", "vite.config.ts", "tsconfig.json")
    react_optional = ("vitest.config.ts",)

    if has_react_ui:
        missing_configs = [f for f in react_required if f not in tracked]
        if missing_configs:
            raise SystemExit(
                "مرفوض: ملفات بناء واجهة React ناقصة من HEAD: " + ", ".join(missing_configs)
            )

    extract_paths = ["web", "server"]
    if has_react_ui:
        extract_paths.extend(react_required)
        extract_paths.extend(f for f in react_optional if f in tracked)

    with tempfile.TemporaryDirectory() as td:
        work = pathlib.Path(td)
        _extract_git_tar(repo_root, "HEAD", work, tuple(extract_paths))
        build_script = work / "web" / "build_web.py"
        if not build_script.is_file():
            return False

        build_args = [sys.executable, str(build_script)]
        if has_react_ui:
            npm_bin = shutil.which("npm")
            if not npm_bin:
                raise SystemExit(
                    "مرفوض: أداة npm غير متوفرة لبناء واجهة React من HEAD."
                )
            offline = os.environ.get("MATN_OFFLINE_BUILD", "").strip().lower() in {
                "1", "true", "yes"
            }
            npm_cmd = [npm_bin, "ci", "--no-audit", "--no-fund"]
            if offline:
                npm_cmd.append("--offline")
            npm_cache = os.environ.get("MATN_NPM_CACHE", "").strip()
            if npm_cache:
                npm_cmd.extend(["--cache", npm_cache])

            install_proc = subprocess.run(
                npm_cmd, cwd=work, capture_output=True, text=True
            )
            if install_proc.returncode != 0:
                mode_label = "npm ci --offline" if offline else "npm ci"
                raise SystemExit(
                    f"فشل تثبيت اعتماديات الواجهة عبر {mode_label} "
                    f"(exit={install_proc.returncode}):\n"
                    f"--- stdout ---\n{install_proc.stdout}\n"
                    f"--- stderr ---\n{install_proc.stderr}"
                )

            vite_proc = subprocess.run(
                [npm_bin, "run", "build:ui"], cwd=work, capture_output=True, text=True
            )
            if vite_proc.returncode != 0:
                raise SystemExit(
                    f"فشل بناء حزمة React عبر Vite (exit={vite_proc.returncode}):\n"
                    f"--- stdout ---\n{vite_proc.stdout}\n"
                    f"--- stderr ---\n{vite_proc.stderr}"
                )
            build_args.append("--with-react-shell")
        else:
            built_html = work / "web" / "dist" / "index.html"
            build_args.append(str(built_html))

        built_html = work / "web" / "dist" / "index.html"
        proc = subprocess.run(
            build_args,
            cwd=work, capture_output=True, text=True,
        )
        if proc.returncode != 0:
            # أظهر مخرجات بناء الواجهة الفرعية كاملة — رسالة الخطأ الأصلية وحدها
            # لا تكشف سبب الفشل داخل build_web.py.
            raise SystemExit(
                "فشل بناء الواجهة الموحّدة داخل web/build_web.py "
                f"(exit={proc.returncode}):\n--- stdout ---\n{proc.stdout}\n"
                f"--- stderr ---\n{proc.stderr}"
            )

        runtime_web_dist = stage_dir / "desktop_runtime" / "web" / "dist"
        runtime_server = stage_dir / "desktop_runtime" / "server"
        runtime_web_dist.mkdir(parents=True, exist_ok=True)
        runtime_server.mkdir(parents=True, exist_ok=True)
        shutil.copy2(built_html, runtime_web_dist / "index.html")
        built_react_html = work / "web" / "dist" / "react-shell.html"
        if built_react_html.is_file():
            shutil.copy2(built_react_html, runtime_web_dist / "react-shell.html")
        for fname in ("ce_bridge.py", "ce_methods.json"):
            src = work / "server" / fname
            if src.is_file():
                shutil.copy2(src, runtime_server / fname)
    return True


def stage(out: pathlib.Path) -> tuple[pathlib.Path, dict[pathlib.Path, int]]:
    """نسخة HEAD في مجلد مؤقت + الواجهة الموحّدة + الـmanifest.

    المكتبة الرسمية جزء من HEAD، فتُفحص **النسخة التي ستُشحن فعلًا**: أي ملف ناقص أو
    مختلف أو زائد عن الـ17 يوقف البناء، ولا يوجد خيار لتجاوز ذلك.
    """
    stage_dir = out / "stage" / PREFIX
    if stage_dir.parent.exists():
        shutil.rmtree(stage_dir.parent)
    stage_dir.parent.mkdir(parents=True, exist_ok=True)
    stage_dir.mkdir(parents=True)

    repo_root = pathlib.Path(git("rev-parse", "--show-toplevel")).resolve()
    root_resolved = ROOT.resolve()
    staged_modes: dict[pathlib.Path, int] = {}
    if root_resolved != repo_root:
        rel_root = root_resolved.relative_to(repo_root).as_posix()
        _extract_git_tar(repo_root, f"HEAD:{rel_root}", stage_dir, modes=staged_modes)
        runtime_included = _stage_desktop_runtime(repo_root, stage_dir)
    else:
        _extract_git_tar(repo_root, "HEAD", stage_dir, modes=staged_modes)
        runtime_included = False

    templates = library.check_library(stage_dir / "assets" / "templates" / "matn")
    if not templates["complete"]:
        raise SystemExit(
            "مرفوض: مكتبة القوالب الرسمية غير مكتملة أو لا تطابق manifest_matn.json: "
            + "، ".join(f"{name} ({reason})" for name, reason in templates["problems"].items()))

    files = {}
    for path in sorted(stage_dir.rglob("*")):
        if path.is_file():
            rel = path.relative_to(stage_dir).as_posix()
            mode = staged_modes.get(path.resolve(), path.stat().st_mode & 0o777)
            if rel in vp.ENTRY_POINTS and not mode & 0o111:
                # نقاط الدخول تبقى قابلة للتنفيذ في الحزمة مهما كانت منصّة البناء
                # (فهرس Git بلا بت تنفيذ أو نظام ملفات لا يعرف Unix modes).
                mode |= 0o111
                staged_modes[path.resolve()] = mode
            files[rel] = {"mode": mode,
                          "bytes": path.stat().st_size,
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest = {
        "product": "contract-engine",
        "entrypoint": "apps/desktop/web_main.py",
        "runtime_included": runtime_included,
        "commit": git("rev-parse", "HEAD"),
        "commit_subject": git("log", "-1", "--pretty=%s"),
        "source_date_epoch": source_date_epoch(),
        "files": files,
        "template_library": {
            "policy": "official-templates",
            "path": "assets/templates/matn",
            "count": len(templates["files"]),
            "complete": templates["complete"],
            "sha256": {name: info["sha256"] for name, info in templates["files"].items()},
        },
    }
    (stage_dir / "PACKAGE-MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return stage_dir, staged_modes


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
                epoch: int | None = None,
                modes: dict[pathlib.Path, int] | None = None) -> None:
    """TAR.GZ قابل لإعادة الإنتاج: أوضاع من الفهرس، بلا مالك، وأوقات ثابتة."""
    epoch = source_date_epoch() if epoch is None else epoch
    buffer = io.BytesIO()

    def preserve_mode(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info = _keep_modes(info, epoch)
        if modes is not None:
            relative = pathlib.PurePosixPath(info.name).parts[1:]
            path = stage_dir.joinpath(*relative).resolve()
            if path in modes:
                info.mode = modes[path]
        return info

    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        tar.add(stage_dir, arcname=PREFIX, filter=preserve_mode)
    target.write_bytes(gzip_bytes(buffer.getvalue(), epoch))


def make_zip(stage_dir: pathlib.Path, target: pathlib.Path,
             epoch: int | None = None,
             modes: dict[pathlib.Path, int] | None = None) -> None:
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
            mode = (modes or {}).get(path.resolve(), path.stat().st_mode & 0o777)
            info.external_attr = mode << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            zf.writestr(info, path.read_bytes())


def build(out_dir: pathlib.Path) -> dict:
    refuse_dirty_tree()
    out_dir.mkdir(parents=True, exist_ok=True)
    stage_dir, staged_modes = stage(out_dir)
    tar_path = out_dir / f"{PREFIX}.tar.gz"
    zip_path = out_dir / f"{PREFIX}.zip"
    epoch = source_date_epoch()
    make_tar_gz(stage_dir, tar_path, epoch, staged_modes)
    make_zip(stage_dir, zip_path, epoch, staged_modes)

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
            raise SystemExit(
                f"حزمة غير صالحة: {path.name} → "
                f"missing={info['missing_entry_points']} "
                f"non_exec={info['non_executable_entry_points']} "
                f"unsafe={info['unsafe_entries']}"
            )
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
