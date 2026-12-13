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


def domain_bundle():
    import json

    files = {
        "contractTypes": "contract-types.json",
        "clauses": "clauses.json",
        "variables": "variables.json",
        "docRoles": "doc-roles.json",
    }
    payload = {}
    for key, fname in files.items():
        payload[key] = json.loads((SRC / "domain" / fname).read_text("utf-8"))
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"globalThis.__MATN_DOMAIN__ = {raw};"


def build(path):
    html = (SRC / "shell.html").read_text("utf-8")
    scripts = [
        "core",
        "grammar",
        "domain",
        "templates",
        "docx",
        "store",
        "storage_adapter",
        "session",
        "icons",
        "tree",
        "parties",
        "reviewer",
        "backup",
        "docx_import",
        "editor",
        "components",
        "app",
    ]
    parts = [(SRC / (s + ".js")).read_text("utf-8") for s in scripts]
    # Inject declarative domain catalog directly before domain.js
    idx = scripts.index("domain")
    parts.insert(idx, domain_bundle())
    joined = "\n;\n".join(parts)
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
