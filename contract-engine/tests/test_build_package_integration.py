"""Real-git monorepo integration test for installer/build_package.py.

Verifies that building from a monorepo layout (Matn/contract-engine + web/ + server/):
  1. Produces flat contract-engine/ archives with NO double-nested contract-engine/contract-engine/.
  2. Passes verify_package.inspect() on both .tar.gz and .zip.
  3. Marks apps/desktop/web_main.py executable in both archives.
  4. Bundles desktop_runtime/web/dist/index.html and desktop_runtime/server/ce_bridge.py from HEAD.
  5. Allows the extracted desktop_runtime/server/ce_bridge.py to import ce.service.Engine
     directly from the extracted contract-engine/core directory.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MONO_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / "installer"))

import build_package as bp  # noqa: E402
import verify_package as vp  # noqa: E402


def _git(cwd: pathlib.Path, *args: str) -> None:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Matn Test")
    env.setdefault("GIT_AUTHOR_EMAIL", "test@example.invalid")
    env.setdefault("GIT_COMMITTER_NAME", "Matn Test")
    env.setdefault("GIT_COMMITTER_EMAIL", "test@example.invalid")
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True)


def _copy_if_file(src: pathlib.Path, dst: pathlib.Path) -> None:
    if src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


class BuildPackageMonorepoIntegrationTest(unittest.TestCase):
    def _assert_incomplete_libraries_are_refused(
        self, repo: pathlib.Path, templates: pathlib.Path, base: pathlib.Path
    ) -> None:
        """Missing, altered, extra or unlisted template: the build must stop."""
        def missing() -> None:
            (templates / "matn" / "boal.docx").unlink()

        def altered() -> None:
            (templates / "matn" / "boal.docx").write_bytes(b"not the official file")

        def extra() -> None:
            (templates / "matn" / "invented.docx").write_bytes(b"PK")

        def no_manifest() -> None:
            (templates / "manifest_matn.json").unlink()

        for damage in (missing, altered, extra, no_manifest):
            with self.subTest(damage=damage.__name__):
                damage()
                _git(repo, "add", "-A")
                _git(repo, "commit", "-m", damage.__name__)
                with self.assertRaisesRegex(SystemExit, "manifest_matn.json"):
                    bp.build(base / f"dist_{damage.__name__}")
                _git(repo, "reset", "--hard", "HEAD~1")

    def test_monorepo_build_has_no_double_nesting_and_bundles_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            repo = base / "Matn"
            ce = repo / "contract-engine"

            # Copy engine files (excluding build/cache artifacts).
            shutil.copytree(
                ROOT / "core",
                ce / "core",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            shutil.copytree(
                ROOT / "apps",
                ce / "apps",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            shutil.copytree(
                ROOT / "installer",
                ce / "installer",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            shutil.copytree(
                ROOT / "tools",
                ce / "tools",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            _copy_if_file(ROOT / "pyproject.toml", ce / "pyproject.toml")

            # Ensure entry points have executable bits in git index.
            for rel in vp.ENTRY_POINTS:
                ep = ce / rel
                self.assertTrue(ep.is_file(), f"missing entry point: {rel}")
                ep.chmod(ep.stat().st_mode | 0o755)

            # Copy self-contained legacy web shell and bridge server (React build is tested separately).
            shutil.copytree(
                MONO_ROOT / "web",
                repo / "web",
                ignore=shutil.ignore_patterns(
                    "dist",
                    "build",
                    "src",
                    "react-shell.html",
                    "dev.html",
                    "__pycache__",
                    "*.pyc",
                ),
            )
            shutil.copytree(
                MONO_ROOT / "server",
                repo / "server",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )

            # The official template library ships from HEAD with its manifest.
            templates = ce / "assets" / "templates"
            shutil.copytree(ROOT / "assets" / "templates", templates)

            _git(repo, "init")
            _git(repo, "add", ".")
            # فهرس Git على Windows يتجاهل بتّات التنفيذ في نظام الملفات
            # (core.filemode=false): نفرض الوضع100755 صراحةً في الفهرس.
            for rel in vp.ENTRY_POINTS:
                _git(repo, "update-index", "--chmod=+x", f"contract-engine/{rel}")
            _git(repo, "commit", "-m", "fixture monorepo")

            out_dir = base / "dist"
            old_root = bp.ROOT
            try:
                bp.ROOT = ce
                report = bp.build(out_dir)
                self._assert_incomplete_libraries_are_refused(repo, templates, base)
            finally:
                bp.ROOT = old_root

            manifest = json.loads((out_dir / "PACKAGE-MANIFEST.json").read_text("utf-8"))
            self.assertEqual(manifest["entrypoint"], "apps/desktop/web_main.py")
            self.assertTrue(manifest["runtime_included"])
            shipped = manifest["template_library"]
            self.assertEqual(shipped["policy"], "official-templates")
            self.assertEqual(shipped["count"], 17)
            self.assertTrue(shipped["complete"])
            rows = json.loads((templates / "manifest_matn.json").read_text("utf-8"))["files"]
            self.assertEqual(shipped["sha256"], {r["file"]: r["original_sha256"] for r in rows})
            self.assertFalse({k for k in manifest if "legacy" in k or "matn_templates" in k})
            self.assertIn("contract-engine.tar.gz", report["archives"])
            self.assertIn("contract-engine.zip", report["archives"])

            for archive_name in ("contract-engine.tar.gz", "contract-engine.zip"):
                archive_path = out_dir / archive_name
                inspected = vp.inspect(archive_path)
                self.assertTrue(inspected["ok"], inspected)
                self.assertEqual(inspected["missing_entry_points"], [])
                self.assertEqual(inspected["non_executable_entry_points"], [])

                if archive_name.endswith(".zip"):
                    with zipfile.ZipFile(archive_path) as zf:
                        names = zf.namelist()
                else:
                    with tarfile.open(archive_path) as tar:
                        names = tar.getnames()
                self.assertFalse(
                    any(n.startswith("contract-engine/contract-engine/") for n in names),
                    f"double-nested prefix found in {archive_name}",
                )
                self.assertEqual(
                    sorted(n for n in names if n.endswith(".docx")),
                    sorted(f"contract-engine/assets/templates/matn/{r['file']}" for r in rows),
                )
                self.assertIn("contract-engine/apps/desktop/web_main.py", names)
                self.assertIn("contract-engine/desktop_runtime/web/dist/index.html", names)
                self.assertIn("contract-engine/desktop_runtime/server/ce_bridge.py", names)
                self.assertIn("contract-engine/desktop_runtime/server/ce_methods.json", names)

            extracted = base / "extracted"
            tar_report = vp.inspect(out_dir / "contract-engine.tar.gz")
            vp.extract(out_dir / "contract-engine.tar.gz", extracted)
            pkg = extracted / "contract-engine"
            entrypoint = pkg / "apps" / "desktop" / "web_main.py"
            archive_mode = int(tar_report["entry_points"]["apps/desktop/web_main.py"], 8)
            self.assertTrue(archive_mode & 0o111)
            if os.name != "nt":
                self.assertTrue(entrypoint.stat().st_mode & 0o111)
            self.assertTrue((pkg / "desktop_runtime" / "web" / "dist" / "index.html").is_file())

            self.assertTrue(vp.template_manifest(pkg / "assets" / "templates" / "matn")["ok"])

            # Smoke-check packaged bridge imports ce.service.Engine from <pkg>/core.
            probe = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import sys, pathlib; "
                        f"sys.path.insert(0, {str(pkg / 'desktop_runtime' / 'server')!r}); "
                        "import ce_bridge; "
                        "assert 'tafqeet' in ce_bridge.ALLOWED_CE_METHODS; "
                        "print(ce_bridge.CE_CORE)"
                    ),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                pathlib.Path(probe.stdout.strip()).resolve(),
                (pkg / "core").resolve(),
            )


if __name__ == "__main__":
    unittest.main()
