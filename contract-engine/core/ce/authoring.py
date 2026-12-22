"""Authoring layer: Markdown contract body → clauses + typed interactive variables.

Reproduces the As-Is authoring rules documented in the reference system
(study §2.4, evidence E13):

1. no preamble before «حضر» — the frame lives in the DOCX template;
2. ``# `` at line start opens a clause (``titre``);
3. ``[اسم المتغير]`` marks an interactive variable;
4. repeating the same variable name = one single fill for every occurrence;
5. no dotted lines / separators (the template handles spacing);
6. «إثباتاً لما ذُكر» is added by the template, not by the author.

The new layer adds *semantic types* (12 kinds, REQ-VAR-01) stored next to the
variable, so amounts/dates can be formatted and written in letters.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from . import letters, tokens

# 12 semantic types observed in the reference "dynamic form" (evidence E14)
VARIABLE_TYPES = [
    ("text", "نص / رقم"),
    ("number", "عدد"),
    ("amount", "مبلغ"),
    ("date_letters", "تاريخ بالحروف"),
    ("date_digits", "تاريخ بالأرقام فقط"),
    ("duration_months", "مدة بالشهور"),
    ("duration_days", "مدة بالأيام"),
    ("area", "مساحة م²"),
    ("nae", "انشطة اقتصادية"),
    ("person", "شخص طبيعي"),
    ("witness", "شاهد"),
    ("legal_person", "شخص معنوي"),
]
VARIABLE_TYPE_KEYS = [k for k, _ in VARIABLE_TYPES]

# heuristics used to pre-guess a type from the variable name — the user can
# always override, and the choice is persisted (ADR-006).
TYPE_HINTS = [
    (("تاريخ", "يوم", "date"), "date_letters"),
    (("مبلغ", "ثمن", "سعر", "رأسمال", "أجرة", "montant", "prix"), "amount"),
    (("مساحة", "surface"), "area"),
    (("عدد", "رقم ", "nombre"), "number"),
    (("مدة", "duree", "durée"), "duration_months"),
    (("شاهد",), "witness"),
    (("شركة", "مؤسسة", "societe"), "legal_person"),
    (("السيد", "الطرف", "بائع", "مشتري", "الشريك", "المصفي"), "person"),
]

# أرقام عربية-هندية وفارسية: تُكتب في لوحات المفاتيح المحلية بلا تحويل
_ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
_EXTENDED_ARABIC_INDIC = "۰۱۲۳۴۵۶۷۸۹"
_DIGIT_MAP = {ord(ch): str(i) for i, ch in enumerate(_ARABIC_INDIC)}
_DIGIT_MAP.update({ord(ch): str(i) for i, ch in enumerate(_EXTENDED_ARABIC_INDIC)})
# فواصل عربية: ٫ عشرية و٬ آلاف
_ARABIC_SEPARATORS = {"\u066b": ".", "\u066c": ","}
_SPACES_RE = re.compile(r"[\s\u00a0\u202f\u2009]+")
_NOT_A_NUMBER_RE = re.compile(r"[^0-9.,]")

CLAUSE_RE = re.compile(r"^#\s+(?P<title>.+?)\s*$")
VARIABLE_RE = re.compile(r"\[(?P<name>[^\[\]\n]{1,60})\]")


@dataclass
class Clause:
    position: int
    title: str
    body: str
    include_default: bool = True

    def as_dict(self) -> dict:
        return {"position": self.position, "title": self.title, "body": self.body,
                "include_default": self.include_default}


@dataclass
class Variable:
    name: str
    occurrences: int = 1
    vtype: str = "text"
    value: str = ""
    clauses: list[int] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"name": self.name, "occurrences": self.occurrences, "vtype": self.vtype,
                "value": self.value, "clauses": self.clauses}


@dataclass
class ParsedDocument:
    markdown: str
    clauses: list[Clause] = field(default_factory=list)
    variables: list[Variable] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def variable_index(self) -> dict[str, Variable]:
        return {v.name: v for v in self.variables}


def guess_type(name: str) -> str:
    lowered = name.strip()
    for needles, vtype in TYPE_HINTS:
        for needle in needles:
            if needle in lowered:
                return vtype
    return "text"


def parse(markdown: str, keep_preamble: bool = False) -> ParsedDocument:
    """Parse a contract body into clauses and unique interactive variables."""
    doc = ParsedDocument(markdown=markdown or "")
    lines = (markdown or "").splitlines()

    bodies: list[list[str]] = []
    current_index: int | None = None
    preamble: list[str] = []
    for line in lines:
        m = CLAUSE_RE.match(line)
        if m:
            doc.clauses.append(Clause(position=len(doc.clauses), title=m.group("title"),
                                      body=""))
            bodies.append([])
            current_index = len(bodies) - 1
            continue
        if current_index is None:
            preamble.append(line)
        else:
            bodies[current_index].append(line)

    for clause, body in zip(doc.clauses, bodies):
        clause.body = "\n".join(body).strip("\n")

    if preamble and any(l.strip() for l in preamble):
        if keep_preamble:
            doc.clauses.insert(0, Clause(position=0, title="",
                                         body="\n".join(preamble).strip()))
            for i, c in enumerate(doc.clauses):
                c.position = i
        else:
            doc.warnings.append(
                "PREAMBLE_PRESENT: نص قبل أول بند (#) — الديباجة يضيفها القالب، "
                "احذفها من النص كما ينصّ دليل الصياغة")

    # variables — deduplicated by name (rule 4), occurrence counter kept for UI
    index: dict[str, Variable] = {}
    for clause in doc.clauses:
        for m in VARIABLE_RE.finditer(clause.body):
            name = m.group("name").split("|", 1)[0].strip()
            if name.startswith("وسم:"):      # explicit entity tag namespace
                continue
            var = index.get(name)
            if var is None:
                var = Variable(name=name, vtype=guess_type(name), occurrences=0)
                index[name] = var
            var.occurrences += 1
            if clause.position not in var.clauses:
                var.clauses.append(clause.position)
    doc.variables = list(index.values())

    for needle, msg in (("------", "SEPARATOR_PRESENT: خطوط منقّطة/فواصل زائدة"),
                        ("......", "SEPARATOR_PRESENT: خطوط منقّطة/فواصل زائدة")):
        if needle in doc.markdown:
            if msg not in doc.warnings:
                doc.warnings.append(msg)
    if "إثباتا لما ذكر" in doc.markdown or "إثباتاً لما ذُكر" in doc.markdown:
        doc.warnings.append("CLOSING_PRESENT: «إثباتاً لما ذكر» مضمنة في القالب الرسمي")
    return doc


def render_clause_body(clause: Clause, values: dict[str, str]) -> str:
    """Substitute interactive variables inside one clause body (fill-once semantics)."""
    def repl(m: re.Match[str]) -> str:
        parts = [p.strip() for p in m.group("name").split("|")]
        value = values.get(parts[0])
        if value is None or value == "":
            return m.group(0)
        try:
            for spec in parts[1:]:
                value = tokens.apply_filter(value, spec)
        except (ValueError, ArithmeticError):
            # Do not feed the invalid token back into the DOCX token resolver.
            # The typed validation gate blocks export and reports the reason.
            return f"⟦خطأ في قيمة {parts[0]}⟧"
        return str(value)
    return VARIABLE_RE.sub(repl, clause.body)


# Combined scan the editor UI renders: bold spans and [variable|filter] chips.
_SEGMENT_RE = re.compile(r"(\*\*[^*\n]+\*\*|\[[^\[\]\n]{1,60}\])")


def body_segments(body: str, values: dict[str, str] | None = None) -> list[dict]:
    """Split a clause body into presentation-ready segments (Python-owned syntax).

    Returns ordered dicts the web UI renders verbatim — it must never re-parse
    ``[name|filter]`` itself:
      * ``{"type": "text", "text": ...}``
      * ``{"type": "strong", "text": ...}``  (``**bold**`` span, markers stripped)
      * ``{"type": "ref", "text": raw, "raw": raw}``  (explicit ``وسم:...`` tag)
      * ``{"type": "variable", "name": ..., "raw": inner, "filters": [...],
             "tafqeet_kind": "amount"|"date"|"year"|"area"|"number"|"",
             "value": filled value or "", "filled": bool}``
    """
    values = values or {}
    segments: list[dict] = []
    pos = 0
    for m in _SEGMENT_RE.finditer(body or ""):
        if m.start() > pos:
            segments.append({"type": "text", "text": body[pos:m.start()]})
        token = m.group(1)
        if token.startswith("**"):
            segments.append({"type": "strong", "text": token[2:-2]})
        else:
            inner = token[1:-1].strip()
            if inner.startswith("وسم:"):
                segments.append({"type": "ref", "text": inner, "raw": inner})
            else:
                parts = [p.strip() for p in inner.split("|")]
                name = parts[0]
                filters = parts[1:]
                value = str(values.get(name) or "")
                kind = tokens.tafqeet_kind_for_filter(filters[0]) if filters else ""
                segments.append({
                    "type": "variable",
                    "name": name,
                    "raw": inner,
                    "filters": filters,
                    "tafqeet_kind": kind,
                    "value": value,
                    "filled": bool(value.strip()),
                })
        pos = m.end()
    if pos < len(body or ""):
        segments.append({"type": "text", "text": body[pos:]})
    return segments


def unresolved_in(markdown: str, values: dict[str, str]) -> list[str]:
    """Names of variables that still appear verbatim in a rendered text."""
    left = []
    for m in VARIABLE_RE.finditer(markdown):
        name = m.group("name").split("|", 1)[0].strip()
        if not (values or {}).get(name) and name not in left:
            left.append(name)
    return left


def to_clauses(markdown: str, values: dict[str, str] | None = None,
               excluded_positions: Iterable[int] = ()) -> list[dict]:
    """Produce the clause list consumed by the DOCX engine.

    ``values`` fills the interactive variables; anything left unfilled stays as
    ``[name]`` in the output so the validation gate can see it (REQ-VAL-01).
    """
    values = values or {}
    excluded = set(excluded_positions)
    doc = parse(markdown, keep_preamble=True)
    out: list[dict] = []
    for clause in doc.clauses:
        if clause.position in excluded:
            continue
        out.append({"title": clause.title,
                    "body": render_clause_body(clause, values),
                    "position": clause.position})
    return out


def preview_markdown(markdown: str, values: dict[str, str]) -> str:
    """Markdown preview with variables filled (used by the review screen)."""
    doc = parse(markdown, keep_preamble=True)
    chunks = []
    for c in doc.clauses:
        if c.title:
            chunks.append(f"# {c.title}")
        chunks.append(render_clause_body(c, values))
    return "\n".join(chunks)


def normalize_digits(text: str) -> str:
    """يحوّل الأرقام العربية-الهندية/الفارسية إلى أرقام غربية (للفحص فقط)."""
    return (text or "").translate(_DIGIT_MAP)


def parse_number(value):
    """Shared localized decimal parser; None retains the legacy validation API."""
    try:
        return letters.parse_decimal(value)
    except (ValueError, TypeError):
        return None
