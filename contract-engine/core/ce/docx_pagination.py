"""Dynamic Arabic feminine ordinal pagination using genuine OOXML Word fields.

Mandatory specification:
  * Single-page document : «الصفحة الأولى والأخيرة»
  * Two-page document    : «الصفحة الأولى ../..» then «الصفحة الثانية والأخيرة»
  * Three-page document  : «الصفحة الأولى ../..», «الصفحة الثانية ../..», «الصفحة الثالثة والأخيرة»
  * N-page document      : pages < N show «الصفحة <ordinal_feminine> ../..»,
                           page N shows «الصفحة <ordinal_feminine> والأخيرة».

Technical design decisions:
  * Relies on Word's actual layout engine via real OOXML complex fields
    (`w:fldChar`, `w:instrText`) using `PAGE`, `NUMPAGES`, and `IF` — NEVER
    `acte.pages` from SQLite and NEVER manual page breaks / blank lines.
  * Does NOT rely on `PAGE \\* OrdText` (unreliable/unverified for Arabic
    feminine ordinals in Microsoft Word). Instead uses flat sequential
    `{ IF { PAGE } = k "<ordinal>" "" }` fields with **maximum nesting depth 2**
    (well under Microsoft Word's ~20-level field nesting ceiling), plus a clean
    numeric fallback `{ IF { PAGE } > max_pages "{ PAGE }" "" }` beyond range.
  * Writes `<w:updateFields w:val="true"/>` in `word/settings.xml` so Word
    automatically refreshes fields on open / print / PDF export.
  * IMPORTANT: The built-in Python field evaluator (`evaluate_word_fields`)
    validates field syntax and structure ONLY — it does NOT replace actual
    rendering verification inside Microsoft Word on Windows and/or LibreOffice.
  * Never mutates source templates on disk — operates strictly on DOCX bytes.
"""
from __future__ import annotations

import copy
import io
import re
import zipfile
from typing import Any
from xml.etree import ElementTree as ET

from . import letters
from .docx_engine import (
    XML_SPACE,
    _apply_span_replacements,
    parse_xml_preserving_ns,
    serialize_xml,
    w,
)
from .docx_package import ensure_part

DEFAULT_MAX_ORDINAL_PAGES = 60

REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

FOOTER_PART_RE = re.compile(r"^word/footer\d*\.xml$")
HEADER_PART_RE = re.compile(r"^word/header\d*\.xml$")


_PPR_ORDER = (
    "pStyle",
    "keepNext",
    "keepLines",
    "pageBreakBefore",
    "framePr",
    "widowControl",
    "numPr",
    "suppressLineNumbers",
    "pBdr",
    "shd",
    "tabs",
    "suppressAutoHyphens",
    "kinsoku",
    "wordWrap",
    "overflowPunct",
    "topLinePunct",
    "autoSpaceDE",
    "autoSpaceDN",
    "bidi",
    "adjustRightInd",
    "snapToGrid",
    "spacing",
    "ind",
    "contextualSpacing",
    "mirrorIndents",
    "suppressOverlap",
    "jc",
    "textDirection",
    "textAlignment",
    "textboxTightWrap",
    "outlineLvl",
    "divId",
    "cnfStyle",
    "rPr",
    "sectPr",
    "pPrChange",
)
_PPR_RANK = {w(tag): float(idx) for idx, tag in enumerate(_PPR_ORDER)}
_PPR_UNKNOWN_RANK = _PPR_RANK[w("rPr")] - 0.5


def _order_ppr_children(ppr: ET.Element) -> None:
    """Reorder direct children of ``w:pPr`` to satisfy ECMA-376 ``CT_PPr`` sequence.

    In particular, ``w:bidi`` must precede ``w:jc``, and ``w:rPr`` must remain
    after paragraph formatting properties (never appended after ``w:rPr``).
    """
    children = list(ppr)
    ordered = [
        el for _rank, _idx, el in sorted(
            ((_PPR_RANK.get(el.tag, _PPR_UNKNOWN_RANK), idx, el) for idx, el in enumerate(children)),
            key=lambda item: (item[0], item[1]),
        )
    ]
    for el in children:
        ppr.remove(el)
    for el in ordered:
        ppr.append(el)


_JC_MIRROR = {"left": "right", "start": "end", "right": "left", "end": "start"}


def _is_on(flag: ET.Element) -> bool:
    return flag.get(w("val"), "1") not in ("0", "false", "off")


def _style_is_rtl(styles: ET.Element | None, style_id: str | None) -> bool:
    """Whether a paragraph style (or the default one) resolves to ``w:bidi``."""
    if styles is None:
        return False
    by_id = {s.get(w("styleId")): s for s in styles.findall(w("style"))
             if s.get(w("type")) == "paragraph"}
    style = by_id.get(style_id)
    if style is None:
        style = next((s for s in by_id.values()
                      if s.get(w("default")) in ("1", "true", "on")), None)
    seen: set[int] = set()
    while style is not None and id(style) not in seen:
        seen.add(id(style))
        flag = style.find(f"{w('pPr')}/{w('bidi')}")
        if flag is not None:
            return _is_on(flag)
        parent = style.find(w("basedOn"))
        style = by_id.get(parent.get(w("val"))) if parent is not None else None
    flag = styles.find(f"{w('docDefaults')}/{w('pPrDefault')}/{w('pPr')}/{w('bidi')}")
    return flag is not None and _is_on(flag)


def _make_ppr_rtl(ppr: ET.Element, styles: ET.Element | None = None) -> None:
    """Turn a left-to-right ``w:pPr`` right-to-left while keeping its visual side.

    In a ``w:bidi`` paragraph Word reads ``jc="right"`` as the *trailing* edge,
    i.e. the left side of the page. Adding ``w:bidi`` alone would therefore move
    a right-aligned footer across the page, so explicit sides are mirrored too —
    unless the paragraph already inherits ``w:bidi`` from its style, as the
    official contract footers do; those keep their ``jc`` untouched.
    """
    bidi = ppr.find(w("bidi"))
    if bidi is not None and _is_on(bidi):
        return
    pstyle = ppr.find(w("pStyle"))
    already_rtl = bidi is None and _style_is_rtl(
        styles, pstyle.get(w("val")) if pstyle is not None else None)
    if bidi is None:
        ET.SubElement(ppr, w("bidi"))
    else:
        bidi.attrib.pop(w("val"), None)
    jc = ppr.find(w("jc"))
    if jc is not None and not already_rtl:
        side = jc.get(w("val"), "")
        jc.set(w("val"), _JC_MIRROR.get(side, side))


def _make_rpr(base_rpr: ET.Element | None = None, *, rtl: bool = True) -> ET.Element:
    rpr = copy.deepcopy(base_rpr) if base_rpr is not None else ET.Element(w("rPr"))
    if rtl and rpr.find(w("rtl")) is None:
        after = {w(tag) for tag in ("cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")}
        at = next((i for i, el in enumerate(rpr) if el.tag in after), len(rpr))
        rpr.insert(at, ET.Element(w("rtl")))
    if rtl and rpr.find(w("lang")) is None:
        lang = ET.SubElement(rpr, w("lang"))
        lang.set(w("bidi"), "ar-DZ")
    return rpr


def _make_field_control_rpr(base_rpr: ET.Element | None = None) -> ET.Element:
    """Copy base visual font/size styling for LTR numeric/control runs WITHOUT w:rtl.

    Putting ``<w:rtl/>`` inside ``fldChar``, ``instrText``, or numeric cached
    ``PAGE``/``NUMPAGES`` runs disrupts bidirectional parsing and digit layout
    in Microsoft Word and LibreOffice Writer.
    """
    rpr = copy.deepcopy(base_rpr) if base_rpr is not None else ET.Element(w("rPr"))
    for tag in ("rtl", "cs"):
        el = rpr.find(w(tag))
        if el is not None:
            rpr.remove(el)
    return rpr


def _make_text_run(text: str, base_rpr: ET.Element | None = None) -> ET.Element:
    """Create a visible RTL Arabic text run inheriting ``base_rpr``."""
    r = ET.Element(w("r"))
    r.append(_make_rpr(base_rpr, rtl=True))
    t = ET.SubElement(r, w("t"))
    t.text = text
    if text != text.strip():
        t.set(XML_SPACE, "preserve")
    return r


def _make_ltr_text_run(text: str, base_rpr: ET.Element | None = None) -> ET.Element:
    """Create a visible LTR text run (used for numeric ``PAGE``/``NUMPAGES`` values)."""
    r = ET.Element(w("r"))
    if base_rpr is not None:
        rpr = _make_field_control_rpr(base_rpr)
        if len(rpr):
            r.append(rpr)
    t = ET.SubElement(r, w("t"))
    t.text = text
    if text != text.strip():
        t.set(XML_SPACE, "preserve")
    return r


def _make_fldchar_run(kind: str, *, dirty: bool = False) -> ET.Element:
    """Create a compact ``w:fldChar`` control run with no redundant ``w:rPr`` or ``w:rtl``."""
    r = ET.Element(w("r"))
    fc = ET.SubElement(r, w("fldChar"))
    fc.set(w("fldCharType"), kind)
    if kind == "begin" and dirty:
        fc.set(w("dirty"), "true")
    return r


def _make_instr_run(instr: str, base_rpr: ET.Element | None = None) -> ET.Element:
    """Create a compact ``w:instrText`` run, never carrying ``w:rtl``.

    ``base_rpr`` is given only for instructions holding the quoted text of an
    ``IF``: Word formats the refreshed result after that text, so without it the
    label would lose the template's bold, underline and size on first update.
    """
    r = ET.Element(w("r"))
    if base_rpr is not None:
        rpr = _make_field_control_rpr(base_rpr)
        if len(rpr):
            r.append(rpr)
    it = ET.SubElement(r, w("instrText"))
    it.set(XML_SPACE, "preserve")
    it.text = instr
    return r


def _simple_field_runs(
    field_name: str,
    cached_value: str,
    base_rpr: ET.Element | None = None,
    *,
    dirty: bool = False,
) -> list[ET.Element]:
    runs: list[ET.Element] = [
        _make_fldchar_run("begin", dirty=dirty),
        _make_instr_run(f" {field_name} "),
        _make_fldchar_run("separate"),
    ]
    if cached_value:
        runs.append(_make_ltr_text_run(cached_value, base_rpr))
    runs.append(_make_fldchar_run("end"))
    return runs


def _if_field_runs(
    left_field: str,
    op: str,
    right_spec: str,
    true_text: str,
    false_text: str,
    *,
    cached_value: str = "",
    base_rpr: ET.Element | None = None,
    true_is_page_field: bool = False,
) -> list[ET.Element]:
    """Emit a compact, valid OOXML complex IF field with nesting depth strictly equal to 2.

    Marks ``w:dirty="true"`` strictly on the outer ``IF`` field's ``begin``
    (paired with ``<w:updateFields w:val="true"/>`` in ``word/settings.xml``),
    so Microsoft Word recalculates the entire field tree cleanly without
    redundant dirty flags on inner nested ``PAGE``/``NUMPAGES`` fields.
    """
    runs: list[ET.Element] = [
        _make_fldchar_run("begin", dirty=True),
        _make_instr_run(" IF "),
    ]
    runs.extend(_simple_field_runs(left_field, "1", base_rpr, dirty=False))
    runs.append(_make_instr_run(f" {op} "))
    if right_spec == "NUMPAGES":
        runs.extend(_simple_field_runs("NUMPAGES", "1", base_rpr, dirty=False))
        runs.append(_make_instr_run(f' "{true_text}" "{false_text}" ', base_rpr))
    elif true_is_page_field:
        runs.append(_make_instr_run(f'{right_spec} "'))
        runs.extend(_simple_field_runs("PAGE", "1", base_rpr, dirty=False))
        runs.append(_make_instr_run(f'" "{false_text}" '))
    else:
        runs.append(_make_instr_run(f'{right_spec} "{true_text}" "{false_text}" ', base_rpr))
    runs.append(_make_fldchar_run("separate"))
    if cached_value:
        runs.append(_make_text_run(cached_value, base_rpr))
    runs.append(_make_fldchar_run("end"))
    return runs


def build_pagination_runs(
    *,
    max_pages: int = DEFAULT_MAX_ORDINAL_PAGES,
    base_rpr: ET.Element | None = None,
) -> list[ET.Element]:
    """Build real OOXML runs for dynamic Arabic feminine ordinal pagination.

    Produces:
      «الصفحة » + {IF {PAGE}=1 "الأولى" ""} ... {IF {PAGE}=N "<ord>" ""}
      + {IF {PAGE}>N "{PAGE}" ""} + « » + {IF {PAGE}<{NUMPAGES} "../.." "والأخيرة"}

    NOTE: LibreOffice Writer has known limitations re-evaluating nested
    ``{ IF { PAGE } = k }`` conditional fields per page inside footers (it may
    evaluate ``PAGE`` once with page 1's value across all pages). Physical
    rendering verification must be performed in Microsoft Word on Windows.
    """
    if not isinstance(max_pages, int) or isinstance(max_pages, bool) or max_pages < 1:
        raise ValueError("max_pages يجب أن يكون عددًا صحيحًا موجبًا")
    runs: list[ET.Element] = [_make_text_run("الصفحة ", base_rpr)]
    for page_num in range(1, max_pages + 1):
        ordinal = letters.page_ordinal_feminine(page_num, max_supported=max(999, max_pages))
        cached = ordinal if page_num == 1 else ""
        runs.extend(
            _if_field_runs(
                "PAGE", "=", str(page_num), ordinal, "",
                cached_value=cached, base_rpr=base_rpr,
            )
        )
    # Clean numeric fallback only if a document exceeds max_pages.
    runs.extend(
        _if_field_runs(
            "PAGE", ">", str(max_pages), "", "",
            cached_value="", base_rpr=base_rpr, true_is_page_field=True,
        )
    )
    runs.append(_make_text_run(" ", base_rpr))
    runs.extend(
        _if_field_runs(
            "PAGE", "<", "NUMPAGES", "../..", "والأخيرة",
            cached_value="والأخيرة", base_rpr=base_rpr,
        )
    )
    return runs


def build_pagination_paragraph(
    *,
    max_pages: int = DEFAULT_MAX_ORDINAL_PAGES,
    base_ppr: ET.Element | None = None,
    base_rpr: ET.Element | None = None,
) -> ET.Element:
    """Create a schema-ordered RTL paragraph containing the dynamic pagination fields."""
    p = ET.Element(w("p"))
    ppr = copy.deepcopy(base_ppr) if base_ppr is not None else ET.Element(w("pPr"))
    _make_ppr_rtl(ppr)
    if base_ppr is None:
        jc = ET.SubElement(ppr, w("jc"))
        jc.set(w("val"), "center")
    _order_ppr_children(ppr)
    p.append(ppr)
    for run in build_pagination_runs(max_pages=max_pages, base_rpr=base_rpr):
        p.append(run)
    return p


# --------------------------------------------------------------------------- #
# OOXML field AST parser & deterministic evaluator (for automated verification)
# --------------------------------------------------------------------------- #
def _parse_field_tokens(nodes: list[tuple[str, str]]) -> tuple[list[tuple[str, Any]], int]:
    """Parse flat (kind, value) stream into nested field nodes and max nesting depth."""
    root_items: list[tuple[str, Any]] = []
    stack: list[dict[str, Any]] = []
    max_depth = 0

    for kind, value in nodes:
        if kind == "begin":
            frame = {"instr": [], "result": []}
            stack.append(frame)
            max_depth = max(max_depth, len(stack))
        elif kind == "separate":
            if stack:
                stack[-1]["phase"] = "result"
        elif kind == "end":
            if stack:
                done = stack.pop()
                node = ("field", done["instr"])
                if stack:
                    phase = stack[-1].get("phase", "instr")
                    stack[-1][phase].append(node)
                else:
                    root_items.append(node)
        elif kind == "instr":
            if stack:
                stack[-1].setdefault("phase", "instr")
                if stack[-1]["phase"] == "instr":
                    stack[-1]["instr"].append(("text", value))
        elif kind == "text":
            if stack:
                if stack[-1].get("phase") == "result":
                    stack[-1]["result"].append(("text", value))
            else:
                root_items.append(("text", value))
    return root_items, max_depth


def _eval_instr_items(items: list[tuple[str, Any]], *, page: int, numpages: int) -> str:
    """Evaluate a parsed Word field instruction list for ``(page, numpages)``."""
    parts: list[str] = []
    for kind, payload in items:
        if kind == "text":
            parts.append(payload)
        elif kind == "field":
            parts.append(_eval_instr_items(payload, page=page, numpages=numpages))
    expr = "".join(parts).strip()
    upper = expr.upper()

    if re.fullmatch(r"PAGE(?:\s+\\.*)?", upper):
        return str(page)
    if re.fullmatch(r"NUMPAGES(?:\s+\\.*)?", upper):
        return str(numpages)

    m_if = re.match(
        r'^IF\s+(-?\d+)\s*(=|<>|!=|<|<=|>|>=)\s*(-?\d+)\s+"([^"]*)"\s+"([^"]*)"$',
        expr,
        flags=re.IGNORECASE,
    )
    if m_if:
        left = int(m_if.group(1))
        op = m_if.group(2)
        right = int(m_if.group(3))
        t_val, f_val = m_if.group(4), m_if.group(5)
        matched = {
            "=": left == right,
            "<>": left != right,
            "!=": left != right,
            "<": left < right,
            "<=": left <= right,
            ">": left > right,
            ">=": left >= right,
        }[op]
        return t_val if matched else f_val
    return ""


def _paragraph_field_stream(p: ET.Element) -> list[tuple[str, str]]:
    stream: list[tuple[str, str]] = []
    for r in p.findall(w("r")):
        for child in r:
            if child.tag == w("fldChar"):
                ftype = child.get(w("fldCharType"), "")
                if ftype in ("begin", "separate", "end"):
                    stream.append((ftype, ""))
            elif child.tag == w("instrText"):
                stream.append(("instr", child.text or ""))
            elif child.tag == w("t"):
                stream.append(("text", child.text or ""))
    return stream


def evaluate_word_fields(paragraph: ET.Element, *, page: int, numpages: int) -> str:
    """Evaluate all real OOXML Word fields inside ``paragraph`` for ``(page, numpages)``."""
    parsed, _depth = _parse_field_tokens(_paragraph_field_stream(paragraph))
    out: list[str] = []
    for kind, payload in parsed:
        if kind == "text":
            out.append(payload)
        elif kind == "field":
            out.append(_eval_instr_items(payload, page=page, numpages=numpages))
    return "".join(out)


def field_nesting_depth(paragraph: ET.Element) -> int:
    """Return the maximum nested Word field depth in ``paragraph``."""
    _parsed, depth = _parse_field_tokens(_paragraph_field_stream(paragraph))
    return depth


# --------------------------------------------------------------------------- #
# Per-template layout inspector & non-destructive pagination applier
# --------------------------------------------------------------------------- #
def _read_rels_map(zf: zipfile.ZipFile, rels_path: str) -> dict[str, dict[str, str]]:
    if rels_path not in zf.namelist():
        return {}
    root = ET.fromstring(zf.read(rels_path))
    out: dict[str, dict[str, str]] = {}
    for rel in root.findall(f"{{{REL_NS}}}Relationship"):
        rid = rel.get("Id", "")
        if rid:
            out[rid] = {
                "type": rel.get("Type", ""),
                "target": rel.get("Target", ""),
            }
    return out


def inspect_template_layout(docx_bytes: bytes) -> dict[str, Any]:
    """Audit sections, headers/footers, Different First Page, tabs, and fields of a DOCX."""
    zf = zipfile.ZipFile(io.BytesIO(docx_bytes))
    names = zf.namelist()
    rels = _read_rels_map(zf, "word/_rels/document.xml.rels")
    doc_root = ET.fromstring(zf.read("word/document.xml"))

    sections: list[dict[str, Any]] = []
    for idx, sp in enumerate(doc_root.iter(w("sectPr")), start=1):
        pg_num_el = sp.find(w("pgNumType"))
        pg_num_start = pg_num_el.get(w("start")) if pg_num_el is not None else None
        footer_refs = []
        for fr in sp.findall(w("footerReference")):
            rid = fr.get(f"{{{R_NS}}}id", "")
            footer_refs.append({
                "type": fr.get(w("type"), "default"),
                "rid": rid,
                "target": rels.get(rid, {}).get("target", ""),
            })
        header_refs = []
        for hr in sp.findall(w("headerReference")):
            rid = hr.get(f"{{{R_NS}}}id", "")
            header_refs.append({
                "type": hr.get(w("type"), "default"),
                "rid": rid,
                "target": rels.get(rid, {}).get("target", ""),
            })
        sections.append({
            "index": idx,
            "different_first_page": sp.find(w("titlePg")) is not None,
            "pg_num_start": pg_num_start,
            "continuous_numbering": pg_num_start is None,
            "headers": header_refs,
            "footers": footer_refs,
            "inherits_previous_footer": (idx > 1 and not footer_refs),
        })

    footers: list[dict[str, Any]] = []
    for fname in sorted(n for n in names if FOOTER_PART_RE.match(n)):
        froot = ET.fromstring(zf.read(fname))
        instrs = ["".join(el.itertext()).strip() for el in froot.iter(w("instrText"))]
        text = "".join(t.text or "" for t in froot.iter(w("t")))
        footers.append({
            "part": fname,
            "text": text,
            "has_page_field": any("PAGE" in i.upper() for i in instrs),
            "has_numpages_field": any("NUMPAGES" in i.upper() for i in instrs),
            "has_arabic_ordinal_if": ("الأولى" in "".join(instrs) and "والأخيرة" in "".join(instrs)),
            "tabs": len(list(froot.iter(w("tab")))),
            "tab_stops": len(list(froot.iter(w("tabs")))),
        })

    update_fields = False
    if "word/settings.xml" in names:
        sroot = ET.fromstring(zf.read("word/settings.xml"))
        uf = sroot.find(w("updateFields"))
        if uf is not None:
            val = uf.get(w("val"), "true").lower()
            update_fields = val in {"true", "1", "on"}

    return {
        "section_count": len(sections),
        "sections": sections,
        "has_footer": bool(footers),
        "footers": footers,
        "update_fields_on_open": update_fields,
        "document_tabs": len(list(doc_root.iter(w("tab")))),
        "document_tab_stops": len(list(doc_root.iter(w("tabs")))),
        "document_line_breaks": len(list(doc_root.iter(w("br")))),
        "document_fields": len(list(doc_root.iter(w("fldChar")))) + len(list(doc_root.iter(w("fldSimple")))),
    }


#: ``CT_Settings`` children that must follow ``w:updateFields`` (ECMA-376 order).
_AFTER_UPDATE_FIELDS = frozenset(w(tag) for tag in (
    "hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids",
    "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
    "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown",
    "smartTagType", "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags",
    "decimalSymbol", "listSeparator",
))


def _ensure_update_fields_setting(settings_bytes: bytes | None) -> bytes:
    """Set ``w:updateFields`` at its schema position, leaving every other setting."""
    root = (ET.Element(w("settings")) if settings_bytes is None
            else parse_xml_preserving_ns(settings_bytes))
    uf = root.find(w("updateFields"))
    if uf is None:
        uf = ET.Element(w("updateFields"))
        # Extension settings (w14:, w15:, m:…) also come after it.
        at = next((i for i, el in enumerate(root)
                   if el.tag in _AFTER_UPDATE_FIELDS or not el.tag.startswith(w(""))),
                  len(root))
        root.insert(at, uf)
    uf.set(w("val"), "true")
    return serialize_xml(root)


_PAGE_INSTR_RE = re.compile(r"^\s*(PAGE|NUMPAGES)(?![A-Z])", re.IGNORECASE)
#: Words that only make sense around the old «1 من 3 صفحة» numbering.
_BETWEEN_FIELDS_RE = re.compile(r"\s*(?:من(?:\s+أصل)?|of|sur|de)?[\s./\\|-]*", re.IGNORECASE)
_AFTER_FIELDS_RE = re.compile(r"\s*(?:صفحات|صفحة|pages?)(?!\w)", re.IGNORECASE)
_BEFORE_FIELDS_RE = re.compile(
    r"(?<!\w)(?:(?:ال)?صفحة(?:\s+رقم)?|page)\s*:?\s*$", re.IGNORECASE)
_TEXT_RUN_CHILDREN = frozenset({w("rPr"), w("t"), w("lastRenderedPageBreak")})


def _split_field_runs(container: ET.Element) -> None:
    """Give every field character its own run, so fields can be cut out whole."""
    for run in container.findall(w("r")):
        nodes = [el for el in run if el.tag != w("rPr")]
        if len(nodes) < 2 or not any(el.tag == w("fldChar") for el in nodes):
            continue
        rpr = run.find(w("rPr"))
        at = list(container).index(run)
        container.remove(run)
        for offset, node in enumerate(nodes):
            piece = ET.Element(w("r"), dict(run.attrib))
            if rpr is not None:
                piece.append(copy.deepcopy(rpr))
            piece.append(node)
            container.insert(at + offset, piece)


def _top_level_fields(container: ET.Element) -> list[tuple[str, list[ET.Element]]] | None:
    """Outermost fields as ``(own instruction, elements)``; ``None`` if unbalanced."""
    fields: list[tuple[str, list[ET.Element]]] = []
    depth = 0
    in_instr = False
    instr = ""
    members: list[ET.Element] = []
    for child in container:
        if child.tag == w("fldSimple") and depth == 0:
            fields.append((child.get(w("instr"), ""), [child]))
            continue
        kind = ""
        if child.tag == w("r"):
            fc = child.find(w("fldChar"))
            kind = fc.get(w("fldCharType"), "") if fc is not None else ""
        if kind == "begin":
            depth += 1
            if depth == 1:
                instr, members, in_instr = "", [], True
        if depth:
            members.append(child)
            if depth == 1 and in_instr:
                instr += "".join(el.text or "" for el in child.iter(w("instrText")))
        if kind == "separate" and depth == 1:
            in_instr = False
        elif kind == "end":
            if not depth:
                return None
            depth -= 1
            if not depth:
                fields.append((instr, members))
    return None if depth else fields


def _strip_text(runs: list[ET.Element], pattern: re.Pattern[str], *, whole: bool = False) -> None:
    """Delete the matched characters from adjacent text runs, dropping emptied runs."""
    nodes = [(run, t) for run in runs for t in run.findall(w("t"))]
    texts = [t.text or "" for _run, t in nodes]
    joined = "".join(texts)
    match = (pattern.fullmatch(joined) if whole else pattern.search(joined))
    if match and match.end() > match.start():
        _apply_span_replacements(nodes, texts, [(match.start(), match.end(), "")])


def _text_runs_from(children: list[ET.Element], start: int, step: int) -> list[ET.Element]:
    """Plain text runs contiguous with ``start``, in document order."""
    out: list[ET.Element] = []
    index = start
    while 0 <= index < len(children):
        child = children[index]
        if child.tag == w("r"):
            if not {el.tag for el in child} <= _TEXT_RUN_CHILDREN:
                break
            out.append(child)
        elif child.tag not in (w("proofErr"), w("bookmarkStart"), w("bookmarkEnd")):
            break
        index += step
    return out if step > 0 else out[::-1]


def _replace_page_fields(container: ET.Element, *, max_pages: int) -> bool:
    """Swap the PAGE/NUMPAGES numbering of one run container for the ordinal label.

    Everything else in the container — other text, tabs, drawings, unrelated
    fields such as ``DATE`` or a custom ``IF`` — stays where it was.
    """
    if any("والأخيرة" in (el.text or "") for el in container.iter(w("instrText"))):
        return True  # already carries the ordinal label
    _split_field_runs(container)
    fields = _top_level_fields(container) or []
    numbering = [(m.group(1).upper(), members) for instr, members in fields
                 if (m := _PAGE_INSTR_RE.match(instr))]
    if not any(name == "PAGE" for name, _members in numbering):
        return False

    children = list(container)
    position = {id(el): i for i, el in enumerate(children)}
    first = position[id(numbering[0][1][0])]
    last = position[id(numbering[-1][1][-1])]
    base_rpr = next((rpr for _name, members in numbering for el in members
                     if (rpr := el.find(f".//{w('rPr')}")) is not None), None)

    around: list[ET.Element] = []
    for (_a, left), (_b, right) in zip(numbering, numbering[1:]):
        start, stop = position[id(left[-1])] + 1, position[id(right[0])]
        between = _text_runs_from(children[:stop], start, 1)
        if between and position[id(between[-1])] >= stop - 1:
            _strip_text(between, _BETWEEN_FIELDS_RE, whole=True)
            around += between
    after = _text_runs_from(children, last + 1, 1)
    before = _text_runs_from(children, first - 1, -1)
    if after:
        lead = "".join(t.text or "" for run in after for t in run.findall(w("t")))
        if _AFTER_FIELDS_RE.match(lead):
            _strip_text(after, _AFTER_FIELDS_RE)
    if before:
        _strip_text(before, _BEFORE_FIELDS_RE)
    around += after + before

    for offset, run in enumerate(build_pagination_runs(max_pages=max_pages, base_rpr=base_rpr)):
        container.insert(first + offset, run)
    for _name, members in numbering:
        for el in members:
            container.remove(el)
    for run in around:
        if not any(t.text for t in run.findall(w("t"))):
            container.remove(run)
    return True


def _holds_only_label(p: ET.Element) -> bool:
    """True when the paragraph has nothing visible besides the ordinal label."""
    allowed = {w("rPr"), w("t"), w("fldChar"), w("instrText"), w("lastRenderedPageBreak")}
    if any(el.tag not in allowed for run in p.findall(w("r")) for el in run):
        return False
    if any(el.tag not in (w("pPr"), w("r"), w("proofErr"), w("bookmarkStart"), w("bookmarkEnd"))
           for el in p):
        return False
    return evaluate_word_fields(p, page=1, numpages=1).strip() == letters.format_page_label(1, 1)


def _replace_footer_pagination(footer_bytes: bytes, *, max_pages: int,
                               styles: ET.Element | None = None) -> tuple[bytes, bool]:
    """Replace the page numbering inside a footer part, wherever its paragraph sits."""
    root = parse_xml_preserving_ns(footer_bytes)
    replaced = False
    for p in list(root.iter(w("p"))):
        for container in [p, *p.iter(w("sdtContent"))]:
            if not _replace_page_fields(container, max_pages=max_pages):
                continue
            replaced = True
            if container is p and _holds_only_label(p):
                # A paragraph that also holds other content keeps its direction.
                ppr = p.find(w("pPr"))
                if ppr is None:
                    ppr = ET.Element(w("pPr"))
                    p.insert(0, ppr)
                _make_ppr_rtl(ppr, styles)
                _order_ppr_children(ppr)
    return (serialize_xml(root) if replaced else footer_bytes), replaced


def _add_footer_relationship_and_ref(
    files: dict[str, bytes],
    *,
    footer_name: str,
    footer_bytes: bytes,
) -> None:
    rel_id = ensure_part(files, footer_name, footer_bytes, "footer")
    # Only the first section is linked: later ones inherit it and keep counting.
    doc_root = parse_xml_preserving_ns(files["word/document.xml"])
    sect = next(doc_root.iter(w("sectPr")), None)
    if sect is None:
        body = doc_root.find(w("body"))
        sect = ET.SubElement(body if body is not None else doc_root, w("sectPr"))
    ref = ET.Element(w("footerReference"))
    ref.set(w("type"), "default")
    ref.set(f"{{{R_NS}}}id", rel_id)
    sect.insert(0, ref)
    files["word/document.xml"] = serialize_xml(doc_root)


def apply_dynamic_pagination(
    docx_bytes: bytes,
    *,
    policy: str = "arabic_ordinal_footer",
    max_pages: int = DEFAULT_MAX_ORDINAL_PAGES,
    create_footer_if_missing: bool = False,
) -> tuple[bytes, dict[str, Any]]:
    """Apply dynamic Arabic feminine ordinal pagination without modifying templates on disk.

    Respects per-template ``policy``:
      - ``"preserve_template"`` / ``"none"``: returns ``docx_bytes`` unchanged.
      - ``"arabic_ordinal_footer"``: replaces the PAGE/NUMPAGES numbering of each footer
        (keeping other text, tabs, fields, legal notes, tables and section settings intact),
        optionally creating a clean footer when ``create_footer_if_missing=True``,
        and sets ``<w:updateFields w:val="true"/>`` in ``word/settings.xml``.
    """
    if policy != "arabic_ordinal_footer":
        return docx_bytes, {"applied": False, "reason": f"policy={policy}", "updated_footers": []}

    zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    infos = zin.infolist()
    files: dict[str, bytes] = {item.filename: zin.read(item.filename) for item in infos}

    styles = (parse_xml_preserving_ns(files["word/styles.xml"])
              if "word/styles.xml" in files else None)
    updated_footers: list[str] = []
    for item in infos:
        if FOOTER_PART_RE.match(item.filename):
            new_bytes, changed = _replace_footer_pagination(
                files[item.filename], max_pages=max_pages, styles=styles)
            if changed:
                files[item.filename] = new_bytes
                updated_footers.append(item.filename)

    if not updated_footers and create_footer_if_missing:
        idx = 1
        while f"word/footer{idx}.xml" in files:
            idx += 1
        footer_name = f"footer{idx}.xml"
        ftr = ET.Element(w("ftr"))
        ftr.append(build_pagination_paragraph(max_pages=max_pages))
        _add_footer_relationship_and_ref(files, footer_name=footer_name, footer_bytes=serialize_xml(ftr))
        updated_footers.append(f"word/{footer_name}")

    if not updated_footers:
        return docx_bytes, {"applied": False, "reason": "no PAGE field in any footer",
                            "updated_footers": []}
    ensure_part(files, "settings.xml",
                _ensure_update_fields_setting(files.get("word/settings.xml")), "settings")

    out_buf = io.BytesIO()
    seen: set[str] = set()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in infos:
            zout.writestr(item, files[item.filename])
            seen.add(item.filename)
        for fname, payload in files.items():
            if fname not in seen:
                zout.writestr(fname, payload)

    return out_buf.getvalue(), {
        "applied": True,
        "policy": policy,
        "max_pages": max_pages,
        "updated_footers": updated_footers,
        "update_fields_enabled": True,
    }


# --------------------------------------------------------------------------- #
# Strict detector & opt-in cleaner for standalone legacy static page labels
# --------------------------------------------------------------------------- #
#: Matches ONLY a standalone paragraph whose ENTIRE trimmed text is a hardcoded
#: Arabic page label (e.g. «الصفحة الثانية ../..», «الصفحة السادسة عشرة والأخيرة»,
#: «الصفحة 2 ../..», or «1 من 1 صفحة»). Never matches legal sentences that merely
#: mention the word «الصفحة».
STATIC_PAGE_LABEL_RE = re.compile(
    r"^(?:"
    r"الصفحة\s+(?:[\u0621-\u064A]+\s+){1,5}(?:\.\./\.\.|والأخيرة|الأخيرة)"
    r"|الصفحة\s+\d+\s*(?:\.\./\.\.|والأخيرة|الأخيرة|من\s+\d+)"
    r"|\d+\s+من\s+\d+\s+صفحة"
    r")$"
)


def is_static_page_label(text: str) -> bool:
    """Return True iff ``text`` is an exact standalone legacy static page label."""
    normalized = re.sub(r"\s+", " ", (text or "").strip())
    return bool(normalized and STATIC_PAGE_LABEL_RE.fullmatch(normalized))


def detect_static_page_labels(docx_bytes: bytes) -> list[dict[str, Any]]:
    """Audit a DOCX for standalone hardcoded page labels inside body XML.

    Skips paragraphs that contain active Word fields (``w:fldChar``/``w:fldSimple``)
    so dynamic pagination footers are never mistaken for hardcoded text.
    """
    hits: list[dict[str, Any]] = []
    zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    if "word/document.xml" not in zf_names(zin):
        return hits
    root = parse_xml_preserving_ns(zin.read("word/document.xml"))
    for idx, p in enumerate(root.iter(w("p"))):
        if any(True for _ in p.iter(w("fldChar"))) or any(True for _ in p.iter(w("fldSimple"))):
            continue
        text = "".join(t.text or "" for t in p.iter(w("t"))).strip()
        if is_static_page_label(text):
            hits.append({"part": "word/document.xml", "paragraph_index": idx, "text": text})
    return hits


def zf_names(zin: zipfile.ZipFile) -> set[str]:
    return set(zin.namelist())


def strip_static_page_labels(docx_bytes: bytes) -> tuple[bytes, list[dict[str, Any]]]:
    """Explicit opt-in removal of ONLY exact standalone static page-label paragraphs.

    Never modifies paragraphs that contain Word fields or legal prose, and
    returns ``(new_docx_bytes, removed_records)`` for complete auditability.
    """
    zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    infos = zin.infolist()
    removed: list[dict[str, Any]] = []
    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in infos:
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                root = parse_xml_preserving_ns(data)
                para_index = 0
                for parent in list(root.iter()):
                    for child in list(parent):
                        if child.tag != w("p"):
                            continue
                        cur_idx = para_index
                        para_index += 1
                        has_field = (
                            any(True for _ in child.iter(w("fldChar")))
                            or any(True for _ in child.iter(w("fldSimple")))
                        )
                        if has_field:
                            continue
                        text = "".join(t.text or "" for t in child.iter(w("t"))).strip()
                        if is_static_page_label(text):
                            parent.remove(child)
                            removed.append({
                                "part": item.filename,
                                "paragraph_index": cur_idx,
                                "text": text,
                            })
                data = serialize_xml(root)
            zout.writestr(item, data)
    return out_buf.getvalue(), removed

