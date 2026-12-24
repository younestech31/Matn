"""Build Matn Desktop Web Shell into offline, network-free single HTML files.

Strict separation of responsibilities:
  - Vite (`npm run build:ui`) compiles React/TypeScript into web/build/matn-ui.js (IIFE)
    and web/build/matn-ui.css.
  - This script ONLY packages already-built assets (fonts, CSS, JS) into single HTML
    bundles with safe inline `</script` escaping and strict SHA-256 CSP headers.
  - It NEVER runs npm, installs dependencies, or invokes Vite automatically.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
ASSETS = WEB / "assets"
DIST = WEB / "dist" / "index.html"
REACT_DIST = WEB / "dist" / "react-shell.html"
VITE_BUILD_DIR = WEB / "build"
VITE_JS = VITE_BUILD_DIR / "matn-ui.js"
VITE_CSS = VITE_BUILD_DIR / "matn-ui.css"

_CLOSING_SCRIPT_RE = re.compile(r"</(script)", re.IGNORECASE)
_EXTERNAL_TAG_RE = re.compile(
    r"""<(?:script[^>]+src|link[^>]+href)\s*=\s*["']https?://""",
    re.IGNORECASE,
)


def escape_inline_script(js: str) -> str:
    """Escape `</script` (case-insensitive) inside inline JS without changing semantics.

    Replaces `</script` with `<\\/script`, preserving exact casing. In JavaScript
    strings, template literals, and comments, `<\\/script` evaluates to `</script`
    while preventing HTML's raw-text `<script>` parser from closing early.
    """
    escaped = _CLOSING_SCRIPT_RE.sub(r"<\/\1", js)
    if _CLOSING_SCRIPT_RE.search(escaped):
        raise ValueError("Inline script payload still contains unescaped closing script tag")
    return escaped


def inline_fonts() -> str:
    chunks: list[str] = []
    fonts_dir = ASSETS / "fonts"
    for family in ("amiri", "ibm"):
        raw = (fonts_dir / f"{family}.css").read_text("utf-8")

        def replace_url(match: re.Match[str]) -> str:
            item = fonts_dir / match.group(1).split("/")[-1]
            encoded = base64.b64encode(item.read_bytes()).decode("ascii")
            return f"url(data:font/woff2;base64,{encoded})"

        for face in re.findall(r"@font-face\s*\{.*?\}", raw, re.S):
            paths = re.findall(r"url\(([^)]+)\)", face)
            if len(paths) != 1:
                continue
            if not (fonts_dir / paths[0].split("/")[-1]).is_file():
                continue
            chunks.append(re.sub(r"url\(([^)]+)\)", replace_url, face))
    if len(chunks) != 12:
        raise ValueError(f"Expected 12 embedded font faces, found {len(chunks)}")
    for notice in sorted(fonts_dir.glob("*-OFL.txt")):
        chunks.append(
            "/* " + notice.name + "\n" + notice.read_text("utf-8").replace("*/", "* /") + "\n*/"
        )
    return "\n".join(chunks)


def _package_html(
    shell_path: pathlib.Path,
    styles: str,
    raw_scripts: str,
    out_path: pathlib.Path,
) -> pathlib.Path:
    shell = shell_path.read_text("utf-8")
    if _EXTERNAL_TAG_RE.search(shell):
        raise ValueError(f"Shell template contains forbidden external URL reference: {shell_path}")

    scripts = escape_inline_script(raw_scripts)
    # Hash the exact final UTF-8 bytes embedded between <script> and </script>.
    script_bytes = scripts.encode("utf-8")
    script_sha_b64 = base64.b64encode(hashlib.sha256(script_bytes).digest()).decode("ascii")

    html = shell
    for marker, payload in [
        ("SCRIPT_HASH", script_sha_b64),
        ("FONTS", inline_fonts()),
        ("STYLES", styles),
        ("SCRIPTS", scripts),
    ]:
        tag = f"/*{marker}*/"
        if html.count(tag) != 1:
            raise ValueError(f"Missing marker {tag} in {shell_path}")
        html = html.replace(tag, payload)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, "utf-8")
    return out_path


def build_web(out_path: pathlib.Path = DIST) -> pathlib.Path:
    """Package the existing Vanilla JS production UI into web/dist/index.html."""
    styles = "\n".join([
        (ASSETS / "base.css").read_text("utf-8"),
        (WEB / "css" / "ce.css").read_text("utf-8"),
    ])
    scripts = "\n;\n".join([
        (ASSETS / "icons.js").read_text("utf-8"),
        (WEB / "js" / "bridge.js").read_text("utf-8"),
        (WEB / "js" / "ui.js").read_text("utf-8"),
        (WEB / "js" / "features" / "drafting.js").read_text("utf-8"),
        (WEB / "js" / "features" / "linguistics.js").read_text("utf-8"),
        (WEB / "js" / "features" / "parties.js").read_text("utf-8"),
        (WEB / "js" / "features" / "models_backup.js").read_text("utf-8"),
        (WEB / "js" / "features.js").read_text("utf-8"),
        (WEB / "js" / "state.js").read_text("utf-8"),
        (WEB / "js" / "views" / "dashboard.js").read_text("utf-8"),
        (WEB / "js" / "views" / "reception.js").read_text("utf-8"),
        (WEB / "js" / "views" / "editor_lifecycle.js").read_text("utf-8"),
        (WEB / "js" / "views" / "editor_workspace.js").read_text("utf-8"),
        (WEB / "js" / "views" / "editor_events.js").read_text("utf-8"),
        (WEB / "js" / "views" / "editor.js").read_text("utf-8"),
        (WEB / "js" / "views" / "models.js").read_text("utf-8"),
        (WEB / "js" / "views" / "settings.js").read_text("utf-8"),
        (WEB / "js" / "views" / "modals.js").read_text("utf-8"),
        (WEB / "js" / "app.js").read_text("utf-8"),
    ])
    return _package_html(WEB / "shell.html", styles, scripts, out_path)


def build_react_shell(
    out_path: pathlib.Path = REACT_DIST,
    js_path: pathlib.Path = VITE_JS,
    css_path: pathlib.Path = VITE_CSS,
) -> pathlib.Path:
    """Package the prebuilt Vite IIFE bundle into a single offline HTML file."""
    missing = [str(p) for p in (js_path, css_path) if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            "Missing Vite build output: "
            + ", ".join(missing)
            + ". Run `npm run build:ui` before packaging HTML (build_web.py does not invoke Vite)."
        )
    raw_js = js_path.read_text("utf-8")
    styles = css_path.read_text("utf-8")
    return _package_html(WEB / "react-shell.html", styles, raw_js, out_path)


def _display_path(built: pathlib.Path) -> pathlib.Path:
    try:
        return built.resolve().relative_to(ROOT)
    except ValueError:
        return built.resolve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Package Matn UI assets into offline HTML files.")
    parser.add_argument("out_path", nargs="?", help="Optional output path for index.html (or react-shell.html when --react-shell is set).")
    parser.add_argument("--react-shell", action="store_true", help="Package only the prebuilt Vite React shell bundle.")
    parser.add_argument("--with-react-shell", action="store_true", help="Package both index.html and react-shell.html.")
    args = parser.parse_args(argv)

    if args.react_shell and args.with_react_shell:
        parser.error("Use either --react-shell or --with-react-shell, not both.")

    if args.react_shell:
        dest = pathlib.Path(args.out_path) if args.out_path else REACT_DIST
        built = build_react_shell(dest)
        print(f"Built {_display_path(built)} ({built.stat().st_size:,} bytes)")
        return 0

    dest = pathlib.Path(args.out_path) if args.out_path else DIST
    built = build_web(dest)
    print(f"Built {_display_path(built)} ({built.stat().st_size:,} bytes)")

    if args.with_react_shell:
        react_dest = dest.parent / "react-shell.html"
        built_react = build_react_shell(react_dest)
        print(f"Built {_display_path(built_react)} ({built_react.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
