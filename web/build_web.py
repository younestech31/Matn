"""Build Matn Desktop Web Shell into one offline, network-free HTML file.

Uses Matn's self-contained visual assets (web/assets/base.css, embedded Arabic
fonts from web/assets/fonts/, and crisp SVG icons from web/assets/icons.js)
with zero dependency on legacy src/. All contract rules run in Python.
"""
from __future__ import annotations

import base64
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
ASSETS = WEB / "assets"
DIST = WEB / "dist" / "index.html"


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


def build_web(out_path: pathlib.Path = DIST) -> pathlib.Path:
    shell = (WEB / "shell.html").read_text("utf-8")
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
    if "</script" in scripts.lower():
        raise ValueError("Script payload contains closing script tag")

    script_sha_b64 = base64.b64encode(hashlib.sha256(scripts.encode("utf-8")).digest()).decode("ascii")

    html = shell
    for marker, payload in [
        ("SCRIPT_HASH", script_sha_b64),
        ("FONTS", inline_fonts()),
        ("STYLES", styles),
        ("SCRIPTS", scripts),
    ]:
        tag = f"/*{marker}*/"
        if html.count(tag) != 1:
            raise ValueError(f"Missing marker {tag} in web/shell.html")
        html = html.replace(tag, payload)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, "utf-8")
    return out_path


if __name__ == "__main__":
    dest = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DIST
    built = build_web(dest)
    # resolve() توسيع مسارات ويندوز القصيرة (RUNNER~1) — وإلا فشل relative_to
    # حين يأتي الهدف من TEMP بالاسم القصير وROOT من __file__ بالاسم الطويل.
    try:
        shown = built.resolve().relative_to(ROOT)
    except ValueError:
        shown = built.resolve()
    print(f"Built {shown} ({built.stat().st_size:,} bytes)")
