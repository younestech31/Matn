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
            name = m.group("name").strip()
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
        return values.get(m.group("name").strip(), m.group(0))
    return VARIABLE_RE.sub(repl, clause.body)


def unresolved_in(markdown: str, values: dict[str, str]) -> list[str]:
    """Names of variables that still appear verbatim in a rendered text."""
    left = []
    for m in VARIABLE_RE.finditer(markdown):
        name = m.group("name").strip()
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


def parse_number(value: str) -> float | None:
    """يقرأ المبلغ كما يكتبه الموظّف، ويعيد ``None`` لما ليس رقمًا.

    القواعد معلنة لأن الغموض حقيقي: في «1,5» الفاصلة عشرية (واحد فاصلة خمسة)،
    وفي «2,000» فاصلة آلاف (ألفان)، والفصل يُحسم بعدّ الخانات: خانة أو خانتان
    بعد الفاصلة ⇒ عشرية، ثلاث خانات في كل مجموعة ⇒ آلاف. وإذا وُجد الفاصلان
    معًا فالأخير هو العشري («2.000.000,50» و«2,000,000.50» كلاهما صحيح).
    """
    if value is None:
        return None
    text = normalize_digits(str(value)).strip()
    for arabic, western in _ARABIC_SEPARATORS.items():
        text = text.replace(arabic, western)
    text = _SPACES_RE.sub("", text)
    if not text:
        return None
    negative = text.startswith("-")
    text = text.lstrip("+-") if negative or text.startswith("+") else text
    if not text or _NOT_A_NUMBER_RE.search(text):
        return None

    if "," in text and "." in text:
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        text = text.replace(thousands, "").replace(decimal, ".")
    elif "," in text:
        parts = text.split(",")
        if len(parts) == 2 and 0 < len(parts[1]) <= 2:
            text = f"{parts[0]}.{parts[1]}"
        elif all(len(part) == 3 and part.isdigit() for part in parts[1:]):
            text = "".join(parts)
        else:
            return None
    elif text.count(".") > 1:
        parts = text.split(".")
        if all(len(part) == 3 and part.isdigit() for part in parts[1:]):
            text = "".join(parts)
        else:
            return None

    try:
        number = float(text)
    except ValueError:
        return None
    return -number if negative else number
