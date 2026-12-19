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
from xml.etree import ElementTree as ET

from .tokens import (MISSING, EACH_RE, IF_RE, IFNOT_RE, REQ_RE, MergeContext, Token,
                     scan)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
ET.register_namespace("w", W_NS)


def w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


TEXT_PARTS = re.compile(r"^word/(document|header\d*|footer\d*)\.xml$")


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
# paragraph helpers
# --------------------------------------------------------------------------- #
def paragraph_text(p: ET.Element) -> str:
    """Joined text of every ``w:t`` inside the paragraph (runs re-assembled)."""
    return "".join(t.text or "" for t in p.iter(w("t")))


def _set_run_text(run: ET.Element, text: str) -> None:
    tnodes = list(run.iter(w("t")))
    if not tnodes:
        if text == "":
            return
        t = ET.SubElement(run, w("t"))
        tnodes = [t]
    tnodes[0].text = text
    if text != text.strip():
        tnodes[0].set(XML_SPACE, "preserve")
    for extra in tnodes[1:]:
        extra.text = ""


def _paragraph_runs(p: ET.Element) -> list[ET.Element]:
    """Direct runs of the paragraph (ignores runs nested in other paragraphs)."""
    return [r for r in p.findall(w("r"))]


def replace_in_paragraph(p: ET.Element, text_map: dict[str, str],
                         context: MergeContext, report: RenderReport, part: str,
                         only: set[str] | None = None) -> None:
    """Replace tokens inside one paragraph, preserving run formatting.

    ``text_map`` maps token name → literal replacement (used by the control
    layer for ``titre``/``clause``/``item``). Remaining tokens are resolved
    through ``context``.
    """
    runs = _paragraph_runs(p)
    if not runs:
        return
    texts = []
    for r in runs:
        texts.append("".join(t.text or "" for t in r.findall(w("t"))))
    joined = "".join(texts)
    if not joined:
        return

    report_scan = scan(joined)
    if not report_scan.tokens:
        return

    # char offset -> (run index, offset in run)
    bounds: list[tuple[int, int]] = []
    cursor = 0
    for t in texts:
        bounds.append((cursor, cursor + len(t)))
        cursor += len(t)

    def locate(pos: int) -> tuple[int, int]:
        for idx, (s, e) in enumerate(bounds):
            if s <= pos < e or (pos == e and idx == len(bounds) - 1):
                return idx, pos - s
        return len(bounds) - 1, len(texts[-1])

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
        if tok.name in text_map:
            replacements.append((tok.start, tok.end, text_map[tok.name]))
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

    # apply right-to-left so offsets stay valid
    for start, end, value in sorted(replacements, key=lambda x: x[0], reverse=True):
        ri, off = locate(start)
        rj, off_end = locate(end - 1)
        first = texts[ri]
        if ri == rj:
            end_off = off_end + 1
            texts[ri] = first[:off] + value + first[end_off:]
        else:
            texts[ri] = first[:off] + value
            for k in range(ri + 1, rj):
                texts[k] = ""
            last = texts[rj]
            texts[rj] = last[off_end + 1:]
        # refresh bounds
        cursor = 0
        bounds = []
        for t in texts:
            bounds.append((cursor, cursor + len(t)))
            cursor += len(t)

    for run, text in zip(runs, texts):
        _set_run_text(run, text)


def _clear_paragraph_content(p: ET.Element, text: str) -> None:
    """Replace the whole paragraph text, keeping the first run's formatting."""
    runs = _paragraph_runs(p)
    template_rpr = None
    if runs:
        rpr = runs[0].find(w("rPr"))
        template_rpr = copy.deepcopy(rpr) if rpr is not None else None
    for r in runs:
        p.remove(r)
    new_run = ET.SubElement(p, w("r"))
    if template_rpr is not None:
        new_run.append(template_rpr)
    t = ET.SubElement(new_run, w("t"))
    t.text = text
    if text != text.strip():
        t.set(XML_SPACE, "preserve")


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
            for clause in clauses:
                out.extend(_expand_block_inner(inner, clause, ctx, report, part))
                report.clauses_rendered += 1
            i = end + 1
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
            produced.append(_clone_paragraph_with_text(x, title))
            continue
        if mk == "clause":
            for line in lines:
                produced.append(_clone_paragraph_with_text(x, line))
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
            if TEXT_PARTS.match(item.filename):
                root = ET.fromstring(data)
                _expand_container(root, context, clauses, report, item.filename)
                # single text pass over every paragraph (headers/footers included)
                for p in root.iter(w("p")):
                    replace_in_paragraph(p, {}, context, report, item.filename)
                data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
            zout.writestr(item, data)
    payload = out_buf.getvalue()
    if strict and not report.ok:
        raise MergeError("; ".join(d.message for d in report.errors) or "unresolved tokens")
    return payload, report


def normalize_template(template_bytes: bytes) -> tuple[bytes, list[dict]]:
    """Re-assemble split tokens and report template health (REQ-TPL-02).

    Word splits ``${office_name}`` across runs on any edit. Instead of asking
    the user to "type the token in one shot", the checker rebuilds every
    paragraph: tokens that span runs are rewritten as a single run segment.
    """
    findings: list[dict] = []
    zin = zipfile.ZipFile(io.BytesIO(template_bytes))
    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if TEXT_PARTS.match(item.filename):
                root = ET.fromstring(data)
                for p in root.iter(w("p")):
                    runs = _paragraph_runs(p)
                    if not runs:
                        continue
                    texts = ["".join(t.text or "" for t in r.findall(w("t"))) for r in runs]
                    joined = "".join(texts)
                    report_scan = scan(joined)
                    split = 0
                    for tok in report_scan.tokens:
                        # walk runs to know how many runs the token covers
                        covered = _runs_covered(tok.start, tok.end, texts)
                        if covered > 1:
                            split += 1
                    if split:
                        _collapse_paragraph(p, joined)
                        findings.append({"part": item.filename, "split_tokens": split,
                                         "text": joined[:120]})
                data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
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
        root = ET.fromstring(zin.read(name))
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
        root = ET.fromstring(zin.read(name))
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
