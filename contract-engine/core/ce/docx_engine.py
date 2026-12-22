"""DOCX rendering engine (As-Is behaviour + compatible To-Be control layer).

Two documented behaviours of the reference system are reproduced literally:

* the *content* of an act never lives in the template — the template only holds
  the frame and one repetition loop ``${block}${titre}${clause}${/block}``;
* resolution is **textual** (no Word fields), therefore tokens may be split
  across runs by Word and must be re-assembled before substitution.

On top of that, a *compatible* control layer is added (REQ-TPL-01). It only
activates when a template uses the new markers, so every As-Is template keeps
rendering byte-for-byte identically (see tests/test_asis_parity.py).

Control markers (paragraph-scoped, never inline):
    ${block} … ${/block}          repeat the inner paragraphs for each clause
    ${if:expr} … ${else} … ${/if} conditional paragraphs
    ${each:list} … ${/each}       repeat for each item of a named list
    ${req:name}                   required value: missing => error (REQ-VAL-02)

Decisions taken (ADR-004 / ADR-005):
    * nested ${block} is **not** supported → NESTED_BLOCK error;
    * a clause body containing newlines creates additional paragraphs cloned
      from the placeholder paragraph;
    * block content inherits the formatting of the paragraph it replaces.
"""
from __future__ import annotations

import copy
import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence
from weakref import WeakKeyDictionary
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from .tokens import (EACH_RE, IF_RE, IFNOT_RE, REQ_RE, MergeContext, Token,
                     scan)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

_STANDARD_OOXML_NS: dict[str, str] = {
    "w": W_NS,
    "wpc": "http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "o": "urn:schemas-microsoft-com:office:office",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "v": "urn:schemas-microsoft-com:vml",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "wp14": "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing",
    "w10": "urn:schemas-microsoft-com:office:word",
    "w14": "http://schemas.microsoft.com/office/word/2010/wordml",
    "w15": "http://schemas.microsoft.com/office/word/2012/wordml",
    "w16": "http://schemas.microsoft.com/office/word/2018/wordml",
    "w16cid": "http://schemas.microsoft.com/office/word/2016/wordml/cid",
    "w16se": "http://schemas.microsoft.com/office/word/2015/wordml/symex",
    "w16sdtdh": "http://schemas.microsoft.com/office/word/2020/wordml/sdtdatahash",
    "sl": "http://schemas.openxmlformats.org/schemaLibrary/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "wpg": "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup",
    "cx": "http://schemas.microsoft.com/office/drawing/2014/chartex",
    "cx1": "http://schemas.microsoft.com/office/drawing/2015/9/8/chartex",
    "cx2": "http://schemas.microsoft.com/office/drawing/2015/10/21/chartex",
    "cx3": "http://schemas.microsoft.com/office/drawing/2016/5/9/chartex",
    "cx4": "http://schemas.microsoft.com/office/drawing/2016/5/10/chartex",
    "cx5": "http://schemas.microsoft.com/office/drawing/2016/5/11/chartex",
    "cx6": "http://schemas.microsoft.com/office/drawing/2016/5/12/chartex",
    "cx7": "http://schemas.microsoft.com/office/drawing/2016/5/13/chartex",
    "cx8": "http://schemas.microsoft.com/office/drawing/2016/5/14/chartex",
    "aink": "http://schemas.microsoft.com/office/drawing/2016/ink",
    "am3d": "http://schemas.microsoft.com/office/drawing/2017/model3d",
}
for _prefix, _uri in _STANDARD_OOXML_NS.items():
    ET.register_namespace(_prefix, _uri)


def w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


#: ``xmlns`` declarations of every root parsed from an existing OOXML part.
#: ElementTree drops declarations that no element or attribute uses, yet Word
#: refuses a part whose ``mc:Ignorable`` names an undeclared prefix, so
#: :func:`serialize_xml` writes them back. Weak keys: nothing outlives its tree.
_ROOT_NS: WeakKeyDictionary[ET.Element, tuple[tuple[str, str], ...]] = WeakKeyDictionary()


def parse_xml_preserving_ns(data: bytes) -> ET.Element:
    """Parse an OOXML part, keeping its prefixes and root ``xmlns`` declarations."""
    pending: list[tuple[str, str]] = []
    root: ET.Element | None = None
    for event, payload in ET.iterparse(io.BytesIO(data), events=("start-ns", "start")):
        if event == "start":
            if root is None:
                root = payload
                _ROOT_NS[root] = tuple(pending)
            continue
        prefix, uri = payload
        if root is None:
            pending.append((prefix, uri))
        if prefix and uri:
            try:
                ET.register_namespace(prefix, uri)
            except ValueError:
                pass
    if root is None:  # pragma: no cover - iterparse raises ParseError first
        raise ET.ParseError("empty XML part")
    return root


def serialize_xml(root: ET.Element) -> bytes:
    """Serialize an OOXML tree without losing any namespace its source declared."""
    body = ET.tostring(root, encoding="UTF-8", xml_declaration=False)
    declared = _ROOT_NS.get(root, ())
    if declared:
        end = body.index(b">")
        head = body[:end]
        extra = b"".join(
            f' xmlns:{prefix}="{escape(uri, {chr(34): "&quot;"})}"'.encode("utf-8")
            for prefix, uri in declared
            if prefix and f" xmlns:{prefix}=".encode("utf-8") not in head
        )
        cut = end - 1 if head.endswith(b"/") else end
        body = body[:cut] + extra + body[cut:]
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + body


TEXT_PARTS = re.compile(r"^word/(document|header\d*|footer\d*)\.xml$")

#: Paragraph-level markup tags that are transparent to token re-assembly
#: (preserved untouched in XML, never flush the contiguous text segment).
_PARA_TRANSPARENT_TAGS = frozenset({
    w("pPr"),
    w("proofErr"),
    w("bookmarkStart"), w("bookmarkEnd"),
    w("permStart"), w("permEnd"),
    w("commentRangeStart"), w("commentRangeEnd"),
})

#: Run-level markup tags that are transparent to token re-assembly
#: (preserved untouched in XML, never flush the contiguous text segment).
_RUN_TRANSPARENT_TAGS = frozenset({
    w("rPr"),
    w("lastRenderedPageBreak"),
    w("proofErr"),
})

#: Run-level children that act as structural barriers for token re-assembly.
_RUN_BARRIER_TAGS = frozenset({
    w("tab"), w("br"), w("cr"), w("noBreakHyphen"), w("softHyphen"),
    w("fldChar"), w("instrText"), w("delInstrText"),
    w("drawing"), w("pict"), w("object"), w("sym"),
    w("footnoteReference"), w("endnoteReference"), w("commentReference"),
})

#: Paragraph-level children that act as structural barriers between runs.
_PARA_BARRIER_TAGS = frozenset({
    w("fldSimple"), w("hyperlink"),
    w("ins"), w("del"), w("moveFrom"), w("moveTo"),
    w("oMath"), w("oMathPara"), w("sdt"),
})


class MergeError(Exception):
    """Raised in strict mode when the document cannot be safely produced."""


@dataclass
class Diagnostic:
    code: str
    message: str
    token: str = ""
    part: str = ""
    severity: str = "error"     # error | warning

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "token": self.token,
                "part": self.part, "severity": self.severity}


@dataclass
class RenderReport:
    resolved: int = 0
    by_source: dict[str, int] = field(default_factory=dict)
    unresolved: list[str] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)
    clauses_rendered: int = 0
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors and not self.unresolved and not self.empty

    def add(self, code: str, message: str, severity: str = "error",
            token: str = "", part: str = "") -> None:
        self.diagnostics.append(Diagnostic(code, message, token, part, severity))

    def summary(self) -> dict:
        return {
            "ok": self.ok,
            "resolved": self.resolved,
            "unresolved": sorted(set(self.unresolved)),
            "empty": sorted(set(self.empty)),
            "clauses": self.clauses_rendered,
            "errors": [d.as_dict() for d in self.errors],
            "warnings": [d.as_dict() for d in self.warnings],
        }


# --------------------------------------------------------------------------- #
# paragraph helpers (node-level, field-aware, barrier-preserving)
# --------------------------------------------------------------------------- #
def paragraph_text(p: ET.Element) -> str:
    """Joined text of every ``w:t`` inside the paragraph (runs re-assembled)."""
    return "".join(t.text or "" for t in p.iter(w("t")))


def _set_tnode_text(tnode: ET.Element, text: str) -> None:
    """Write text to a single ``w:t`` element, maintaining ``xml:space`` accurately."""
    tnode.text = text
    if text and text != text.strip():
        tnode.set(XML_SPACE, "preserve")
    elif XML_SPACE in tnode.attrib:
        del tnode.attrib[XML_SPACE]


def _set_run_text(run: ET.Element, text: str) -> None:
    """Legacy single-run text setter preserving non-text siblings inside ``w:r``."""
    tnodes = run.findall(w("t"))
    if not tnodes:
        if text == "":
            return
        t = ET.SubElement(run, w("t"))
        tnodes = [t]
    _set_tnode_text(tnodes[0], text)
    for extra in tnodes[1:]:
        _set_tnode_text(extra, "")


def _paragraph_runs(p: ET.Element) -> list[ET.Element]:
    """Direct runs of the paragraph (ignores runs nested in other paragraphs)."""
    return [r for r in p.findall(w("r"))]


def _editable_text_segments(p: ET.Element) -> list[list[tuple[ET.Element, ET.Element]]]:
    """Return contiguous editable ``(run, w:t)`` segments within a paragraph.

    Strictly skips text inside active Word complex field instructions
    (``begin .. separate``) and starts a new segment across any non-text
    barrier (``w:tab``, ``w:br``, ``w:fldChar``, ``w:instrText``,
    ``w:fldSimple``, ``w:hyperlink``, drawings, bookmarks, etc.) so
    token replacement and normalization can never delete or cross those elements.
    """
    segments: list[list[tuple[ET.Element, ET.Element]]] = []
    current: list[tuple[ET.Element, ET.Element]] = []
    field_stack: list[str] = []  # tracks 'instr' | 'result' per active nested field

    def flush() -> None:
        nonlocal current
        if current:
            segments.append(current)
            current = []

    for child in p:
        tag = child.tag
        if tag in _PARA_TRANSPARENT_TAGS:
            # Proofing marks (w:proofErr), bookmarks, and properties must never
            # split a token across runs; keep them intact in the XML tree.
            continue
        if tag in _PARA_BARRIER_TAGS:
            flush()
            continue
        if tag != w("r"):
            flush()
            continue

        for node in child:
            ntag = node.tag
            if ntag in _RUN_TRANSPARENT_TAGS:
                continue
            if ntag == w("fldChar"):
                ftype = node.get(w("fldCharType"), "")
                flush()
                if ftype == "begin":
                    field_stack.append("instr")
                elif ftype == "separate" and field_stack:
                    field_stack[-1] = "result"
                elif ftype == "end" and field_stack:
                    field_stack.pop()
                continue
            if ntag in _RUN_BARRIER_TAGS:
                flush()
                continue
            if ntag == w("t"):
                if "instr" in field_stack:
                    # Never edit or match tokens inside a Word field instruction.
                    flush()
                    continue
                current.append((child, node))
            else:
                # Unknown non-text run child: treat as a safe barrier.
                flush()
    flush()
    return segments


def _segment_bounds(texts: list[str]) -> list[tuple[int, int]]:
    bounds: list[tuple[int, int]] = []
    cursor = 0
    for t in texts:
        bounds.append((cursor, cursor + len(t)))
        cursor += len(t)
    return bounds


def _locate_offset(bounds: list[tuple[int, int]], texts: list[str], pos: int) -> tuple[int, int]:
    for idx, (s, e) in enumerate(bounds):
        if s <= pos < e or (pos == e and idx == len(bounds) - 1):
            return idx, pos - s
    return len(bounds) - 1, len(texts[-1])


def _apply_span_replacements(
    nodes: list[tuple[ET.Element, ET.Element]],
    texts: list[str],
    replacements: list[tuple[int, int, str]],
) -> None:
    """Apply character-span replacements right-to-left directly on ``w:t`` nodes."""
    if not replacements:
        return
    bounds = _segment_bounds(texts)
    for start, end, value in sorted(replacements, key=lambda x: x[0], reverse=True):
        ri, off = _locate_offset(bounds, texts, start)
        rj, off_end = _locate_offset(bounds, texts, end - 1)
        if ri == rj:
            texts[ri] = texts[ri][:off] + value + texts[ri][off_end + 1:]
        else:
            texts[ri] = texts[ri][:off] + value
            for k in range(ri + 1, rj):
                texts[k] = ""
            texts[rj] = texts[rj][off_end + 1:]
        bounds = _segment_bounds(texts)

    for (_run, tnode), new_text in zip(nodes, texts):
        _set_tnode_text(tnode, new_text)


def replace_in_paragraph(p: ET.Element, text_map: dict[str, str],
                         context: MergeContext, report: RenderReport, part: str,
                         only: set[str] | None = None) -> None:
    """Replace tokens inside one paragraph, preserving run formatting & OOXML.

    Operates strictly on contiguous editable ``w:t`` segments outside Word
    field instructions. Never deletes ``w:r`` nodes, ``w:tab``, ``w:br``,
    ``w:fldChar``, ``w:instrText``, ``w:tabs``, or paragraph RTL properties.
    """
    for seg_nodes in _editable_text_segments(p):
        texts = [tnode.text or "" for _run, tnode in seg_nodes]
        joined = "".join(texts)
        if not joined:
            continue

        report_scan = scan(joined)
        if not report_scan.tokens:
            continue

        replacements: list[tuple[int, int, str]] = []
        for tok in report_scan.tokens:
            if only is not None and tok.name not in only and tok.filters == []:
                continue
            if tok.name in text_map:
                replacements.append((tok.start, tok.end, text_map[tok.name]))
                continue
            if tok.is_control:
                report.add("STRAY_CONTROL",
                           f"control marker {tok.raw} is outside any valid block/if/each",
                           severity="error", token=tok.raw, part=part)
                continue
            res = context.resolve(tok)
            if res.source == "unresolved":
                report.add("UNRESOLVED_TOKEN",
                           f"token {tok.raw} could not be resolved ({tok.syntax})",
                           severity="error", token=tok.raw, part=part)
                report.unresolved.append(tok.name)
                continue
            if res.source == "context" and res.note == "empty-value":
                report.add("EMPTY_VALUE", f"token {tok.raw} resolved to an empty value",
                           severity="warning", token=tok.raw, part=part)
                report.empty.append(tok.name)
            report.resolved += 1
            report.by_source[res.source] = report.by_source.get(res.source, 0) + 1
            replacements.append((tok.start, tok.end, str(res.value)))

        _apply_span_replacements(seg_nodes, texts, replacements)


def _clear_paragraph_content(p: ET.Element, text: str) -> None:
    """Safely replace editable text in a paragraph while preserving non-text OOXML.

    Retains ``w:pPr`` (including ``w:tabs``, ``w:bidi``, spacing, alignment),
    all run formatting (``w:rPr``), ``w:tab``, ``w:br``, and Word fields
    (``w:fldChar``, ``w:instrText``). Only the first editable ``w:t`` receives
    ``text`` and any remaining editable ``w:t`` nodes are emptied in place.
    """
    segments = _editable_text_segments(p)
    flat_nodes = [node for seg in segments for _run, node in seg]
    if flat_nodes:
        _set_tnode_text(flat_nodes[0], text)
        for extra in flat_nodes[1:]:
            _set_tnode_text(extra, "")
        return
    # No editable text node exists yet: append one new run without deleting anything.
    runs = _paragraph_runs(p)
    template_rpr = None
    if runs:
        rpr = runs[0].find(w("rPr"))
        template_rpr = copy.deepcopy(rpr) if rpr is not None else None
    new_run = ET.SubElement(p, w("r"))
    if template_rpr is not None:
        new_run.append(template_rpr)
    t = ET.SubElement(new_run, w("t"))
    _set_tnode_text(t, text)


def _clone_paragraph_with_text(p: ET.Element, text: str) -> ET.Element:
    clone = copy.deepcopy(p)
    _clear_paragraph_content(clone, text)
    return clone


# --------------------------------------------------------------------------- #
# control-layer
# --------------------------------------------------------------------------- #
def _marker(p: ET.Element) -> str | None:
    """Return the control marker name if the paragraph is a pure marker."""
    if p.tag != w("p"):
        return None
    text = paragraph_text(p).strip()
    if not text.startswith("${") or not text.endswith("}"):
        return None
    inner = text[2:-1].strip()
    if inner in {"block", "/block", "else", "/if", "/each", "titre", "clause"}:
        return inner
    if IF_RE.match(inner) or IFNOT_RE.match(inner) or EACH_RE.match(inner) or REQ_RE.match(inner):
        return inner
    return None


def _eval_expr(expr: str, ctx: MergeContext) -> bool:
    """Evaluate ``if`` expressions: ``var``, ``!var``, ``var=value``, ``var!=value``."""
    expr = expr.strip()
    if "!=" in expr:
        left, right = (s.strip() for s in expr.split("!=", 1))
        return str(_value(left, ctx)) != right
    if "=" in expr:
        left, right = (s.strip() for s in expr.split("=", 1))
        return str(_value(left, ctx)) == right
    if expr.startswith("!"):
        return not bool(_value(expr[1:], ctx))
    return bool(_value(expr, ctx))


def _value(name: str, ctx: MergeContext) -> Any:
    tok = Token(raw=f"${{{name}}}", inner=name, name=name, filters=[], start=0, end=0,
                syntax="primary")
    res = ctx.resolve(tok)
    return "" if res.source == "unresolved" else res.value


def _expand_container(container: ET.Element, ctx: MergeContext,
                      clauses: Sequence[dict], report: RenderReport, part: str,
                      depth: int = 0) -> None:
    if depth > 40:
        report.add("NESTING_TOO_DEEP", "control nesting exceeds the supported depth",
                   part=part)
        return
    children = list(container)
    out: list[ET.Element] = []
    i = 0
    frame_ends: set[int] = set()
    while i < len(children):
        el = children[i]
        mk = _marker(el)

        if mk == "block":
            end = _find_end(children, i + 1, "block")
            if end is None:
                report.add("UNCLOSED_BLOCK", "${block} without ${/block}", part=part)
                out.append(el)
                i += 1
                continue
            inner = children[i + 1:end]
            if any(_marker(x) == "block" for x in inner):
                report.add("NESTED_BLOCK", "nested ${block} is not supported (ADR-004)",
                           part=part)
            if not _holds_clause_tokens(inner):
                # The official accounting receipt wraps its whole page in the
                # markers: that is a frame, not a clause loop, so its content
                # stays and only the two marker paragraphs go.
                frame_ends.add(id(children[end]))
                i += 1
                continue
            for clause in clauses:
                out.extend(_expand_block_inner(inner, clause, ctx, report, part))
                report.clauses_rendered += 1
            i = end + 1
            continue

        if id(el) in frame_ends:
            i += 1
            continue

        if mk is not None and (IF_RE.match(mk) or IFNOT_RE.match(mk)):
            negate = bool(IFNOT_RE.match(mk))
            expr = (IFNOT_RE if negate else IF_RE).match(mk).group("expr")  # type: ignore[union-attr]
            end = _find_end(children, i + 1, "if")
            if end is None:
                report.add("UNCLOSED_IF", "${if} without ${/if}", part=part)
                out.append(el)
                i += 1
                continue
            inner = children[i + 1:end]
            else_at = next((k for k, x in enumerate(inner) if _marker(x) == "else"), None)
            taken = _eval_expr(expr, ctx)
            if negate:
                taken = not taken
            if taken:
                branch = inner[:else_at] if else_at is not None else inner
            else:
                branch = inner[else_at + 1:] if else_at is not None else []
            for x in branch:
                out.append(copy.deepcopy(x))
            i = end + 1
            continue

        if mk is not None and EACH_RE.match(mk):
            list_name = EACH_RE.match(mk).group("list")  # type: ignore[union-attr]
            end = _find_end(children, i + 1, "each")
            if end is None:
                report.add("UNCLOSED_EACH", "${each} without ${/each}", part=part)
                out.append(el)
                i += 1
                continue
            inner = children[i + 1:end]
            items = ctx.lists.get(list_name, [])
            for index, item in enumerate(items, start=1):
                item_ctx = dict(item)
                item_ctx.setdefault("index", str(index))
                text_map = {k: str(v) for k, v in item_ctx.items()}
                for x in inner:
                    clone = copy.deepcopy(x)
                    replace_in_paragraph(clone, text_map, ctx, report, part)
                    out.append(clone)
            i = end + 1
            continue

        if mk in {"/block", "/if", "/each", "else", "titre", "clause"}:
            # stray marker: leave it for the text pass to report
            out.append(el)
            i += 1
            continue

        # recurse into tables / cells
        if el.tag in (w("body"), w("tbl"), w("tr"), w("tc"), w("txbxContent"),
                      w("sdt"), w("sdtContent")):
            _expand_container(el, ctx, clauses, report, part, depth + 1)
        out.append(el)
        i += 1

    for el in children:
        container.remove(el)
    for el in out:
        container.append(el)


def _holds_clause_tokens(inner: list[ET.Element]) -> bool:
    return any(token.name in ("titre", "clause")
               for el in inner for p in el.iter(w("p")) for token in scan(paragraph_text(p)).tokens)


def _expand_block_inner(inner: list[ET.Element], clause: dict, ctx: MergeContext,
                        report: RenderReport, part: str) -> list[ET.Element]:
    """Expand one loop iteration.

    Handles both shapes found in the library:
      * separate paragraph markers ``${titre}`` and ``${clause}`` (acte.docx);
      * a combined paragraph ``${titre}: ${clause}`` inside a table cell
        (extrait.docx, attistation.docx, publication.docx).
    """
    title = str(clause.get("title", ""))
    lines = str(clause.get("body", "")).split("\n") or [""]
    produced: list[ET.Element] = []
    for x in inner:
        mk = _marker(x)
        if mk == "titre":
            clone = copy.deepcopy(x)
            replace_in_paragraph(clone, {"titre": title}, ctx, report, part)
            produced.append(clone)
            continue
        if mk == "clause":
            for line in lines:
                clone = copy.deepcopy(x)
                replace_in_paragraph(clone, {"clause": line}, ctx, report, part)
                produced.append(clone)
            continue
        text = paragraph_text(x)
        if "${clause}" in text or "[clause]" in text:
            for line in lines:
                clone = copy.deepcopy(x)
                replace_in_paragraph(clone, {"titre": title, "clause": line},
                                     ctx, report, part)
                produced.append(clone)
            continue
        clone = copy.deepcopy(x)
        if "${titre}" in text or "[titre]" in text:
            replace_in_paragraph(clone, {"titre": title}, ctx, report, part)
        produced.append(clone)
    return produced


def _find_end(children: list[ET.Element], start: int, kind: str) -> int | None:
    closer = f"/{kind}"
    for k in range(start, len(children)):
        mk = _marker(children[k])
        if mk == closer:
            return k
    return None


def _pick_template_paragraph(inner: list[ET.Element], marker: str) -> ET.Element | None:
    for x in inner:
        if _marker(x) == marker:
            return x
    return None


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #
def _may_hold_tokens(data: bytes) -> bool:
    """False when a part cannot contain ``${…}`` or ``[…]`` in any run split."""
    return b"$" in data or b"[" in data


def render(template_bytes: bytes, context: MergeContext,
           clauses: Sequence[dict] | None = None,
           strict: bool = False,
           required: Iterable[str] = ()) -> tuple[bytes, RenderReport]:
    """Render ``template_bytes`` with ``context`` and return (docx_bytes, report)."""
    clauses = list(clauses or [])
    report = RenderReport()
    required = list(required)

    for name in required:
        tok = Token(raw=f"${{req:{name}}}", inner=f"req:{name}", name=name, filters=[],
                    start=0, end=0, syntax="primary")
        res = context.resolve(tok)
        if res.source == "unresolved" or res.value == "":
            report.add("MISSING_REQUIRED", f"required value '{name}' is missing",
                       token=name)
            report.unresolved.append(name)

    zin = zipfile.ZipFile(io.BytesIO(template_bytes))
    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            # A part with nothing to merge is copied through byte for byte.
            if TEXT_PARTS.match(item.filename) and _may_hold_tokens(data):
                root = parse_xml_preserving_ns(data)
                _expand_container(root, context, clauses, report, item.filename)
                # single text pass over every paragraph (headers/footers included)
                for p in root.iter(w("p")):
                    replace_in_paragraph(p, {}, context, report, item.filename)
                data = serialize_xml(root)
            zout.writestr(item, data)
    payload = out_buf.getvalue()
    if strict and not report.ok:
        raise MergeError("; ".join(d.message for d in report.errors) or "unresolved tokens")
    return payload, report


def _normalize_paragraph(p: ET.Element) -> tuple[int, str]:
    """Re-assemble ONLY split token spans inside editable segments of ``p``.

    Never collapses the entire paragraph into a single run; preserves every
    unrelated run's ``w:rPr``, plus ``w:tab``, ``w:br``, ``w:fldChar``,
    ``w:instrText``, ``w:tabs``, and RTL properties.
    """
    split_total = 0
    preview_parts: list[str] = []
    for seg_nodes in _editable_text_segments(p):
        texts = [tnode.text or "" for _run, tnode in seg_nodes]
        joined = "".join(texts)
        if not joined:
            continue
        preview_parts.append(joined)
        report_scan = scan(joined)
        replacements: list[tuple[int, int, str]] = []
        for tok in report_scan.tokens:
            if _runs_covered(tok.start, tok.end, texts) > 1:
                split_total += 1
                replacements.append((tok.start, tok.end, tok.raw))
        if replacements:
            _apply_span_replacements(seg_nodes, texts, replacements)
    return split_total, "".join(preview_parts)


def normalize_template(template_bytes: bytes) -> tuple[bytes, list[dict]]:
    """Re-assemble split tokens and report template health (REQ-TPL-02).

    Word splits ``${office_name}`` across runs on any edit. Each split token
    is re-assembled into the first ``w:t`` node of its span while leaving
    surrounding runs, formatting (``w:rPr``), tabs, line breaks, and Word
    fields untouched.
    """
    findings: list[dict] = []
    zin = zipfile.ZipFile(io.BytesIO(template_bytes))
    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if TEXT_PARTS.match(item.filename):
                root = parse_xml_preserving_ns(data)
                part_findings = []
                for p in root.iter(w("p")):
                    split, preview = _normalize_paragraph(p)
                    if split:
                        part_findings.append({"part": item.filename, "split_tokens": split,
                                              "text": preview[:120]})
                if part_findings:
                    findings.extend(part_findings)
                    data = serialize_xml(root)
            zout.writestr(item, data)
    return out_buf.getvalue(), findings


def _runs_covered(start: int, end: int, texts: list[str]) -> int:
    cursor = 0
    covered = 0
    for t in texts:
        s, e = cursor, cursor + len(t)
        if not (end <= s or start >= e):
            covered += 1
        cursor = e
    return covered


def _collapse_paragraph(p: ET.Element, text: str) -> None:
    """Rewrite a paragraph as a single run, keeping the first run's formatting."""
    _clear_paragraph_content(p, text)


def template_token_stream(template_bytes: bytes) -> list[str]:
    """رموز القالب **بترتيب المستند** (مع التكرار) — لتحليل تداخل الكتل.

    ``template_tokens`` يعيد جردًا مرتّبًا بلا تكرار، وهو غير صالح لفحص البنية لأن
    ترتيب الفتح والإغلاق هو جوهر الفحص.
    """
    zin = zipfile.ZipFile(io.BytesIO(template_bytes))
    names = [n for n in zin.namelist() if TEXT_PARTS.match(n)]
    primary = "word/document.xml"
    ordered = ([primary] if primary in names else []) + [
        n for n in sorted(names) if n != primary]
    stream: list[str] = []
    for name in ordered:
        root = parse_xml_preserving_ns(zin.read(name))
        text = "".join(t.text or "" for t in root.iter(w("t")))
        stream.extend(token.raw for token in scan(text).tokens)
    return stream


def template_tokens(template_bytes: bytes) -> dict:
    """Inventory of a template: tokens per part, paragraphs, tables, loops."""
    zin = zipfile.ZipFile(io.BytesIO(template_bytes))
    inventory: dict = {"parts": {}, "tokens": [], "has_block": False}
    for name in zin.namelist():
        if not TEXT_PARTS.match(name):
            continue
        root = parse_xml_preserving_ns(zin.read(name))
        text = "".join(t.text or "" for t in root.iter(w("t")))
        rep = scan(text)
        inventory["parts"][name] = {
            "paragraphs": len(list(root.iter(w("p")))),
            "tables": len(list(root.iter(w("tbl")))),
            "tokens": [t.raw for t in rep.tokens],
        }
        inventory["tokens"].extend(t.raw for t in rep.tokens)
        if "${block}" in text:
            inventory["has_block"] = True
    inventory["tokens"] = sorted(set(inventory["tokens"]))
    inventory["names"] = sorted({t.name for t in scan("".join(inventory["tokens"])).tokens
                                 if not t.is_control})
    return inventory


def rendered_text_tokens(docx_bytes: bytes) -> dict[str, list[str]]:
    """Inspect a rendered DOCX for ANY surviving visible ``${...}`` or ``[...]`` tokens.

    Reads every editable text segment across ``document.xml``, headers, and
    footers (skipping Word field instruction text ``w:instrText`` so real
    ``PAGE`` / ``NUMPAGES`` / ``IF`` fields never cause false positives).
    Text wrapped in hyperlinks, content controls, tracked insertions or simple
    fields is scanned too: the merge pass leaves it alone, so a token there
    would otherwise reach the client unnoticed.
    """
    dollar_tokens: set[str] = set()
    bracket_vars: set[str] = set()
    zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    for name in zin.namelist():
        if not TEXT_PARTS.match(name):
            continue
        root = parse_xml_preserving_ns(zin.read(name))
        for p in root.iter(w("p")):
            texts = ["".join(tnode.text or "" for _run, tnode in seg_nodes)
                     for seg_nodes in _editable_text_segments(p)]
            texts.extend("".join(t.text or "" for t in child.iter(w("t")))
                         for child in p if child.tag in _PARA_BARRIER_TAGS)
            for joined in texts:
                if not joined:
                    continue
                for tok in scan(joined).tokens:
                    if tok.syntax == "primary":
                        dollar_tokens.add(tok.raw)
                    else:
                        bracket_vars.add(tok.raw)
    return {
        "dollar_tokens": sorted(dollar_tokens),
        "bracket_vars": sorted(bracket_vars),
    }


def rendered_paragraphs(docx_bytes: bytes) -> list[dict[str, Any]]:
    """Return visible text of every paragraph across document, headers, and footers."""
    out: list[dict[str, Any]] = []
    zin = zipfile.ZipFile(io.BytesIO(docx_bytes))
    for name in sorted(n for n in zin.namelist() if TEXT_PARTS.match(n)):
        root = parse_xml_preserving_ns(zin.read(name))
        for idx, p in enumerate(root.iter(w("p"))):
            text = "".join(
                tnode.text or ""
                for seg in _editable_text_segments(p)
                for _run, tnode in seg
            )
            out.append({"part": name, "paragraph_index": idx, "text": text})
    return out

