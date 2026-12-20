"""Run Matn's independent local checks (legacy, unified web shell, bridge security, and parity)."""

import os
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile

from build import build
from web.build_web import build_web

BASE = Path(__file__).resolve().parent


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*args, cwd: Path = BASE) -> None:
    print(">", " ".join(map(str, args)), flush=True)
    env = os.environ.copy()
    env.setdefault("CE_ALLOW_FALLBACK_CRYPTO", "1")
    subprocess.run([str(x) for x in args], check=True, cwd=cwd, env=env)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--full",
        action="store_true",
        help="also run browser and OpenAPI checks (optional QA dependencies required)",
    )
    cli.add_argument(
        "--manifest",
        action="store_true",
        help="validate packaged release checksums against SHA256SUMS (release builds only; skip on modified checkouts)",
    )
    args = cli.parse_args()
    if args.manifest:
        entries = (BASE / "SHA256SUMS").read_text("utf-8").splitlines()
        for entry in entries:
            expected, name = entry.split("  ", 1)
            path = (BASE / name).resolve()
            if BASE not in path.parents or sha(path) != expected:
                raise SystemExit(
                    f"Checksum mismatch: {name} (omit --manifest when verifying a modified working tree)"
                )
        print("PASS: checked", len(entries), "packaged files.", flush=True)

    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        app = build(tmp / "Matn-Editor.html")
        if sha(app) != sha(BASE / "Matn-Editor.html"):
            raise SystemExit("Run python3 build.py to regenerate Matn-Editor.html")

        web_out = build_web(BASE / "web" / "dist" / "index.html")
        web_html = web_out.read_text("utf-8")
        if "script-src 'sha256-" not in web_html or "'unsafe-inline'" in web_html.split("style-src", 1)[0]:
            raise SystemExit("CSP check failed: script-src must use SHA-256 hash without unsafe-inline")

        run(
            "node",
            "--test",
            "tests/core.test.js",
            "tests/session.test.js",
            "tests/tree.test.js",
            "tests/features.test.js",
            "tests/test_server_security.js",
        )
        run(sys.executable, "tests/test_engine.py")
        run(sys.executable, "tests/test_ce_parity.py")
        run(sys.executable, "tests/test_bridge_contract.py")
        run(sys.executable, "tests/test_web_e2e.py")
        run(sys.executable, "tests/test_desktop_web_shell.py")
        run(sys.executable, "contract-engine/tests/test_build_package_integration.py")
        run(sys.executable, "tests/ooxml_check.py")
        run(sys.executable, "service/demo.py", "--out", tmp / "worker.docx")
        if importlib.util.find_spec("pytest") is not None:
            run(sys.executable, "-m", "pytest", cwd=BASE / "contract-engine")

        if args.full:
            run(sys.executable, "tests/spec_check.py")
            run(sys.executable, "tests/browser.py", "--app", app, "--artifacts", tmp / "ui")
            data = json.loads((tmp / "ui/browser-results.json").read_text("utf-8"))
            if data["application_sha256"] != sha(app):
                raise SystemExit("UI test ran against a different artifact")
            if sha(tmp / "ui/sale.docx") != sha(tmp / "worker.docx"):
                raise SystemExit("Different browser and worker DOCX bytes")
            print("PASS: browser and worker exported byte-identical sale r1 files.")
    print("PASS: all builds, security checks, and engine parity tests passed.")


if __name__ == "__main__":
    main()
