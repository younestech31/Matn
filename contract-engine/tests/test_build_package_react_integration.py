"""Real-git monorepo packaging test for React + Vite + TypeScript in build_package.py.

Verifies that extracting HEAD into a clean temp dir:
  1. Fails clearly if a required React build config (e.g. vite.config.ts) is missing from HEAD.
  2. Fails clearly under MATN_OFFLINE_BUILD=1 when npm cache is empty (npm ci --offline).
  3. Builds both index.html and react-shell.html cleanly via npm ci (online or warmed --offline cache),
     runs Vite + web/build_web.py --with-react-shell, includes both HTML files inside desktop_runtime/,
     enforces strict SHA-256 CSP on react-shell.html, and NEVER includes node_modules in archives.
"""
from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest.mock import patch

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


def _create_react_fixture_repo(repo: pathlib.Path) -> pathlib.Path:
    ce = repo / "contract-engine"
    for sub in ("core", "apps", "installer", "tools"):
        shutil.copytree(
            ROOT / sub,
            ce / sub,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    shutil.copy2(ROOT / "pyproject.toml", ce / "pyproject.toml")
    shutil.copytree(ROOT / "assets" / "templates", ce / "assets" / "templates")

    for rel in vp.ENTRY_POINTS:
        ep = ce / rel
        ep.chmod(ep.stat().st_mode | 0o755)

    shutil.copytree(
        MONO_ROOT / "web",
        repo / "web",
        ignore=shutil.ignore_patterns("dist", "build", "__pycache__", "*.pyc", "node_modules"),
    )
    shutil.copytree(
        MONO_ROOT / "server",
        repo / "server",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    for fname in ("package.json", "package-lock.json", "vite.config.ts", "tsconfig.json", "vitest.config.ts"):
        shutil.copy2(MONO_ROOT / fname, repo / fname)

    _git(repo, "init")
    _git(repo, "add", ".")
    for rel in vp.ENTRY_POINTS:
        _git(repo, "update-index", "--chmod=+x", f"contract-engine/{rel}")
    _git(repo, "commit", "-m", "fixture react monorepo")
    return ce


class BuildPackageReactIntegrationTest(unittest.TestCase):
    def test_missing_react_config_and_empty_offline_cache_fail_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            repo = base / "Matn"
            ce = _create_react_fixture_repo(repo)
            empty_cache = base / "empty-npm-cache"
            empty_cache.mkdir()

            old_root = bp.ROOT
            try:
                bp.ROOT = ce
                # 1. Offline mode with empty cache fails explicitly with npm ci --offline error
                with patch.dict(
                    os.environ,
                    {"MATN_OFFLINE_BUILD": "1", "MATN_NPM_CACHE": str(empty_cache)},
                    clear=False,
                ):
                    with self.assertRaisesRegex(SystemExit, "npm ci --offline"):
                        bp.build(base / "dist-offline-fail")

                # 2. Removing vite.config.ts while web/src is tracked is refused clearly
                (repo / "vite.config.ts").unlink()
                _git(repo, "add", "-A")
                _git(repo, "commit", "-m", "drop vite config")
                with self.assertRaisesRegex(SystemExit, "vite.config.ts"):
                    bp.build(base / "dist-missing-config")
            finally:
                bp.ROOT = old_root

    def test_real_git_react_build_packages_runtime_without_node_modules(self) -> None:
        run_build = os.environ.get("MATN_TEST_REACT_PACKAGE_BUILD", "").strip().lower() in {
            "1", "true", "yes"
        }
        if not run_build:
            self.skipTest(
                "Set MATN_TEST_REACT_PACKAGE_BUILD=1 (with online npm or warmed MATN_NPM_CACHE) to execute full npm ci + Vite packaging"
            )

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            repo = base / "Matn"
            ce = _create_react_fixture_repo(repo)
            out_dir = base / "dist-react"

            old_root = bp.ROOT
            try:
                bp.ROOT = ce
                bp.build(out_dir)
            finally:
                bp.ROOT = old_root

            for archive_name in ("contract-engine.tar.gz", "contract-engine.zip"):
                archive_path = out_dir / archive_name
                self.assertTrue(archive_path.is_file(), archive_name)
                if archive_name.endswith(".zip"):
                    with zipfile.ZipFile(archive_path) as zf:
                        names = zf.namelist()
                        react_html = zf.read("contract-engine/desktop_runtime/web/dist/react-shell.html").decode("utf-8")
                else:
                    with tarfile.open(archive_path) as tar:
                        names = tar.getnames()
                        member = tar.extractfile("contract-engine/desktop_runtime/web/dist/react-shell.html")
                        assert member is not None
                        react_html = member.read().decode("utf-8")

                self.assertIn("contract-engine/desktop_runtime/web/dist/index.html", names)
                self.assertIn("contract-engine/desktop_runtime/web/dist/react-shell.html", names)
                self.assertFalse(
                    any("node_modules" in n for n in names),
                    f"node_modules must never be bundled in {archive_name}",
                )
                csp_match = re.search(
                    r'http-equiv="Content-Security-Policy"[\s\S]*?content="([^"]+)"', react_html
                )
                self.assertIsNotNone(csp_match)
                script_src = csp_match.group(1).split(";", 2)[1]
                self.assertIn("script-src 'sha256-", script_src)
                self.assertNotIn("unsafe-inline", script_src)
                self.assertNotIn("unsafe-eval", script_src)
                self.assertIsNone(
                    re.search(r"""<(?:script[^>]+src|link[^>]+href)\s*=\s*["']https?://""", react_html, re.IGNORECASE)
                )


if __name__ == "__main__":
    unittest.main()
