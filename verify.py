"""Run Matn's independent local checks. Does not install anything or serve HTTP."""

from pathlib import Path
import hashlib, json, subprocess, sys, tempfile, argparse
from build import build

BASE = Path(__file__).resolve().parent


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*args):
    print(">", " ".join(map(str, args)), flush=True)
    subprocess.run([str(x) for x in args], check=True, cwd=BASE)


def main():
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
            raise SystemExit("Run python build.py to regenerate Matn-Editor.html")
        run(
            "node",
            "--test",
            "tests/core.test.js",
            "tests/session.test.js",
            "tests/tree.test.js",
            "tests/features.test.js",
        )
        run(sys.executable, "tests/test_engine.py")
        run(sys.executable, "tests/ooxml_check.py")
        run(sys.executable, "service/demo.py", "--out", tmp / "worker.docx")
        if args.full:
            run(sys.executable, "tests/spec_check.py")
            run(sys.executable, "tests/browser.py", "--app", app, "--artifacts", tmp / "ui")
            data = json.loads((tmp / "ui/browser-results.json").read_text("utf-8"))
            if data["application_sha256"] != sha(app):
                raise SystemExit("UI test ran against a different artifact")
            if sha(tmp / "ui/sale.docx") != sha(tmp / "worker.docx"):
                raise SystemExit("Different browser and worker DOCX bytes")
            print("PASS: browser and worker exported byte-identical sale r1 files.")
    print("PASS: rebuilt HTML matches, all requested checks passed.")


if __name__ == "__main__":
    main()
