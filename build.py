"""Create one network-free HTML file. Python 3.10+, standard library only."""

from pathlib import Path
import sys, base64, re

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"


def fonts():
    chunks = []
    for family in ("amiri", "ibm"):
        raw = (SRC / "fonts" / f"{family}.css").read_text("utf-8")

        def inline(m):
            item = SRC / "fonts" / m.group(1).split("/")[-1]
            data = base64.b64encode(item.read_bytes()).decode("ascii")
            return f"url(data:font/woff2;base64,{data})"

        for face in re.findall(r"@font-face\s*\{.*?\}", raw, re.S):
            paths = re.findall(r"url\(([^)]+)\)", face)
            if len(paths) != 1:
                raise ValueError("unexpected font CSS")
            if not (SRC / "fonts" / paths[0].split("/")[-1]).is_file():
                continue
            chunks.append(re.sub(r"url\(([^)]+)\)", inline, face))
    if len(chunks) != 12:
        raise ValueError("Font set is incomplete")
    for notice in sorted((SRC / "fonts").glob("*-OFL.txt")):
        chunks.append(
            "/* " + notice.name + "\n" + notice.read_text("utf-8").replace("*/", "* /") + "\n*/"
        )
    return "\n".join(chunks)


def build(path):
    html = (SRC / "shell.html").read_text("utf-8")
    scripts = [
        "core",
        "templates",
        "docx",
        "store",
        "session",
        "icons",
        "tree",
        "grammar",
        "parties",
        "reviewer",
        "backup",
        "docx_import",
        "editor",
        "components",
        "app",
    ]
    joined = "\n;\n".join((SRC / (s + ".js")).read_text("utf-8") for s in scripts)
    assert "</script" not in joined.lower()
    for marker, payload in [
        ("FONTS", fonts()),
        ("STYLES", (SRC / "ui.css").read_text("utf-8")),
        ("SCRIPTS", joined),
    ]:
        tag = "/*" + marker + "*/"
        if html.count(tag) != 1:
            raise ValueError(tag)
        html = html.replace(tag, payload)
    assert "fonts.gstatic.com" not in html and 'src="http' not in html
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, "utf-8")
    return path


if __name__ == "__main__":
    name = build(sys.argv[1] if len(sys.argv) > 1 else ROOT / "Matn-Editor.html")
    print(f"{name.name} ({name.stat().st_size:,} bytes)")
