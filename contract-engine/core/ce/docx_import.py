"""Safe stdlib DOCX importer converting Word files to contract-engine Markdown.

Ports src/docx_import.js into Python using stdlib zipfile + ElementTree:
  - Enforces zip-bomb limits (5 MB input, 20 MB total extracted, 512 entries).
  - Detects and warns about unsupported Word elements (tables, images, tracked
    changes, comments, headers/footers, footnotes).
  - Preserves [variable] tokens verbatim and maps headings to '# عنوان البند'.
  - Computes a structured diff against the active draft before the user approves.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

from . import docx_pagination, editor_ops

MAX_ZIP_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_ENTRIES = 512

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
WP_NS = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"


def _paragraph_text(p_el: ET.Element) -> str:
    parts: list[str] = []
    for node in p_el.iter():
        if node.tag == f"{W_NS}t" and node.text:
            parts.append(node.text)
        elif node.tag == f"{W_NS}tab":
            parts.append(" ")
        elif node.tag == f"{W_NS}br":
            parts.append("\n")
    return "".join(parts).strip()


def _is_heading(p_el: ET.Element) -> bool:
    ppr = p_el.find(f"{W_NS}pPr")
    if ppr is None:
        return False
    style = ppr.find(f"{W_NS}pStyle")
    if style is None:
        return False
    val = str(style.attrib.get(f"{W_NS}val") or "").lower()
    return bool(re.match(r"^(heading|titre|title|عنوان)[0-9_ -]*$", val))


def parse_docx(
    payload: bytes,
    filename: str = "import.docx",
    current_markdown: str = "",
    *,
    strip_static_page_labels: bool = False,
) -> dict[str, Any]:
    if not payload:
        raise ValueError("ملف Word فارغ")
    if len(payload) > MAX_ZIP_BYTES:
        raise ValueError("يتجاوز ملف Word الحد الأقصى (5 ميغابايت)")

    try:
        zf = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise ValueError("الملف ليس حزمة Word (.docx) صالحة") from exc

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ValueError("يحتوي الملف على عدد مفرط من العناصر الداخلية")
        total = sum(info.file_size for info in infos)
        if total > MAX_TOTAL_BYTES:
            raise ValueError("يتجاوز حجم محتوى الملف بعد فك الضغط الحد المسموح (20 ميغابايت)")
        if "word/document.xml" not in zf.namelist():
            raise ValueError("الملف لا يحتوي مستند Word صالحًا (word/document.xml مفقود)")

        xml_bytes = zf.read("word/document.xml")
        names = set(zf.namelist())

    warnings: list[str] = []
    if any(n.startswith("word/header") for n in names) or any(n.startswith("word/footer") for n in names):
        warnings.append("يحتوي الملف على ترويسات/تذييلات لن تُستورد في متن المسوّدة (القالب الرسمي يتكفل بها).")
    if "word/comments.xml" in names:
        warnings.append("تم رصد تعليقات مراجعة داخل ملف Word وتم تجاهلها.")
    if "word/footnotes.xml" in names or "word/endnotes.xml" in names:
        warnings.append("تم رصد حواشٍ سفلية/ختامية قد تحتاج نقلًا يدويًا.")
    if any(n.startswith("word/media/") for n in names):
        warnings.append("يحتوي الملف على صور/وسائط مدمجة لا تُستورد كنص.")

    root = ET.fromstring(xml_bytes)
    body = root.find(f"{W_NS}body")
    if body is None:
        raise ValueError("بنية مستند Word غير صالحة")

    table_count = len(list(body.iter(f"{W_NS}tbl")))
    if table_count:
        warnings.append(f"تم رصد {table_count} جدولًا — تُستورد كنصوص فقرات متتابعة، يُرجى المراجعة.")
    if list(body.iter(f"{W_NS}ins")) or list(body.iter(f"{W_NS}del")):
        warnings.append("يحتوي الملف على تغييرات متتبّعة (Track Changes) — تأكد من قبولها في Word قبل الاستيراد.")
    if list(body.iter(f"{WP_NS}inline")) or list(body.iter(f"{WP_NS}anchor")):
        if not any("صور" in w for w in warnings):
            warnings.append("تم رصد عناصر رسومية/أشكال داخل النص لا تُستورد.")

    clauses: list[dict[str, str]] = []
    current_title = ""
    current_lines: list[str] = []
    detected_page_labels: list[str] = []
    removed_page_labels: list[str] = []
    had_unheaded_text = False

    def flush() -> None:
        nonlocal current_lines, had_unheaded_text
        text = "\n".join(ln for ln in current_lines if ln.strip()).strip()
        if text or current_title:
            if not current_title and text:
                had_unheaded_text = True
            clauses.append({"title": current_title, "body": text})
        current_lines = []

    def append_line(txt: str) -> None:
        if docx_pagination.is_static_page_label(txt):
            detected_page_labels.append(txt)
            if strip_static_page_labels:
                removed_page_labels.append(txt)
                return
        current_lines.append(txt)

    for child in body:
        if child.tag == f"{W_NS}p":
            txt = _paragraph_text(child)
            if not txt:
                continue
            if _is_heading(child) or txt.startswith("# "):
                if current_lines or current_title:
                    flush()
                # Never fabricate a technical placeholder heading for empty headings.
                current_title = txt.lstrip("#").strip()
            else:
                append_line(txt)
        elif child.tag == f"{W_NS}tbl":
            for p_el in child.iter(f"{W_NS}p"):
                txt = _paragraph_text(p_el)
                if txt:
                    append_line(txt)

    if current_lines or current_title:
        flush()

    if detected_page_labels:
        if strip_static_page_labels:
            warnings.append(
                f"تمت إزالة {len(removed_page_labels)} تسمية ترقيم صفحات قديمة ثابتة من النص المستورد."
            )
        else:
            warnings.append(
                f"تم رصد {len(detected_page_labels)} تسمية ترقيم صفحات ثابتة داخل المتن "
                "(يُفضّل حذفها ليعتمد الترقيم الديناميكي في التذييل)."
            )

    markdown = editor_ops.serialize_clauses(clauses, allow_untitled=True) if clauses else ""
    diff = editor_ops.structured_diff(current_markdown, markdown) if current_markdown else {
        "summary": {"added": len(clauses), "removed": 0, "modified": 0, "unchanged": 0},
        "items": [{"status": "added", "title": c["title"], "before": "", "after": c["body"]} for c in clauses],
        "unified": "",
    }
    return {
        "filename": filename,
        "markdown": markdown,
        "clause_count": len(clauses),
        "warnings": warnings,
        "diff": diff,
        "metadata": {
            "source_filename": filename,
            "had_unheaded_text": had_unheaded_text,
            "detected_page_labels": detected_page_labels,
            "removed_page_labels": removed_page_labels,
        },
    }
