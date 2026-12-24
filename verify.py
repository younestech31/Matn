"""Run Matn's independent local checks (unified web shell, bridge security, and parity)."""

import os
from pathlib import Path
import argparse
import hashlib
import importlib.util
import subprocess
import sys
import tempfile

from web.build_web import VITE_CSS, VITE_JS, build_react_shell, build_web

BASE = Path(__file__).resolve().parent


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*args, cwd: Path = BASE) -> None:
    print(">", " ".join(map(str, args)), flush=True)
    # Strict by default: no fallback crypto unless the developer opts in explicitly.
    env = os.environ.copy()
    subprocess.run([str(x) for x in args], check=True, cwd=cwd, env=env)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--strict",
        action="store_true",
        help="release gate: fail if ruff, pytest, or required Python test dependencies are missing (cannot combine with --dev-fallback)",
    )
    cli.add_argument(
        "--require-webengine",
        action="store_true",
        help="also require PySide6.QtWebEngineWidgets so desktop shell tests cannot skip",
    )
    cli.add_argument(
        "--dev-fallback",
        action="store_true",
        help="development only: allow the non-AEAD fallback cipher when cryptography is missing (sets CE_ALLOW_FALLBACK_CRYPTO=1)",
    )
    args = cli.parse_args()
    if args.strict and args.dev_fallback:
        raise SystemExit("ERROR: --strict cannot be combined with --dev-fallback")
    if args.strict:
        required_modules = ("ruff", "pytest", "cryptography", "PySide6", "fpdf", "arabic_reshaper", "bidi")
        missing = [mod for mod in required_modules if importlib.util.find_spec(mod) is None]
        if missing:
            raise SystemExit(
                "STRICT MODE FAILED: missing required verification packages: "
                + ", ".join(missing)
                + " (pip install -r contract-engine/requirements-test.txt)"
            )
    if args.require_webengine:
        if importlib.util.find_spec("PySide6.QtWebEngineWidgets") is None:
            raise SystemExit(
                "STRICT MODE FAILED: PySide6.QtWebEngineWidgets is required when --require-webengine is set"
            )
    if args.dev_fallback:
        os.environ["CE_ALLOW_FALLBACK_CRYPTO"] = "1"
        print("WARNING: --dev-fallback enabled; not a release configuration.", flush=True)

    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)

        web_out = build_web(BASE / "web" / "dist" / "index.html")
        targets = [web_out]
        if VITE_JS.is_file() and VITE_CSS.is_file():
            targets.append(build_react_shell(BASE / "web" / "dist" / "react-shell.html"))
        elif args.strict:
            raise SystemExit(
                "STRICT MODE FAILED: prebuilt Vite bundle missing (run `npm run build:ui` first)."
            )
        else:
            print("SKIP: web/build/matn-ui.{js,css} not found (run `npm run build:ui` to package react-shell.html)", flush=True)

        for target in targets:
            web_html = target.read_text("utf-8")
            script_src_part = web_html.split("style-src", 1)[0]
            if (
                "script-src 'sha256-" not in script_src_part
                or "'unsafe-inline'" in script_src_part
                or "'unsafe-eval'" in script_src_part
            ):
                raise SystemExit(
                    f"CSP check failed for {target.name}: script-src must use SHA-256 hash without unsafe-inline or unsafe-eval"
                )

        run(
            "node",
            "--test",
            "tests/test_server_security.js",
            "tests/test_bridge_qwebchannel.js",
            "tests/test_react_http_bridge.js",
        )
        run(sys.executable, "tests/test_engine.py")
        run(sys.executable, "tests/test_ce_parity.py")
        run(sys.executable, "tests/test_qa_licensing.py")
        run(sys.executable, "tests/test_bridge_contract.py")
        run(sys.executable, "tests/test_web_e2e.py")
        run(sys.executable, "tests/test_desktop_web_shell.py")
        run(sys.executable, "tests/test_react_shell_qwebengine.py")
        run(sys.executable, "tests/test_build_web_csp.py")
        run(sys.executable, "tests/test_docx_ooxml_and_pagination.py")
        run(sys.executable, "contract-engine/tests/test_build_package_integration.py")
        run(sys.executable, "contract-engine/tests/test_build_package_react_integration.py")
        run(sys.executable, "service/demo.py", "--out", tmp / "worker.docx")
        if importlib.util.find_spec("ruff") is not None:
            run(sys.executable, "-m", "ruff", "check", ".", cwd=BASE)
        elif args.strict:
            raise SystemExit("STRICT MODE FAILED: ruff is not installed")
        else:
            print("SKIP: ruff not installed (pip install -r contract-engine/requirements-test.txt)", flush=True)
        if importlib.util.find_spec("pytest") is not None:
            run(sys.executable, "-m", "pytest", cwd=BASE / "contract-engine")
        elif args.strict:
            raise SystemExit("STRICT MODE FAILED: pytest is not installed")
        else:
            print("SKIP: pytest not installed (pip install -r contract-engine/requirements-test.txt)", flush=True)

    print("PASS: all builds, security checks, and engine parity tests passed.")


if __name__ == "__main__":
    main()
