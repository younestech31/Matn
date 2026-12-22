"""Token syntax, scanning and resolution context.

Two layers of tokens exist (study §3.4), plus a third discovered during the
analysis:

1. ``${name}``  — export-bound values resolved when a document is generated.
2. ``[name]``   — interactive variables of the draft, filled by the user.
3. ``[وسم]``    — entity tags resolved automatically from the persons/vehicles
   registry. *Same syntax as (2)*, different resolution source.

The engine therefore does not decide by syntax alone: bracket tokens resolve
against the interactive store first, and against the entity-tag provider second.
Anything left over is reported as UNRESOLVED with a reason — never silently
emptied (REQ-VAL-02).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from . import letters

MISSING = object()

# Control tokens (compatible extension layer, REQ-TPL-01)
CONTROL_KEYS = {"block", "/block", "titre", "clause", "else", "/if", "/each"}
IF_RE = re.compile(r"^if:(?P<expr>.+)$")
IFNOT_RE = re.compile(r"^ifnot:(?P<expr>.+)$")
EACH_RE = re.compile(r"^each:(?P<list>[\w\u0600-\u06FF.]+)$")
REQ_RE = re.compile(r"^req:(?P<name>.+)$")


@dataclass
class Token:
    raw: str
    inner: str            # text between delimiters, before filter split
    name: str             # first segment (the variable name)
    filters: list[str]    # remaining segments after '|'
    start: int
    end: int
    syntax: str           # primary | legacy_brace | brace | bracket

    @property
    def is_control(self) -> bool:
        return self.name in CONTROL_KEYS or bool(
            IF_RE.match(self.inner) or IFNOT_RE.match(self.inner) or EACH_RE.match(self.inner))


@dataclass
class ScanReport:
    tokens: list[Token] = field(default_factory=list)

    @property
    def names(self) -> list[str]:
        seen: list[str] = []
        for t in self.tokens:
            if not t.is_control and t.name not in seen:
                seen.append(t.name)
        return seen


# Order matters: try the longest / most specific syntaxes first.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("primary", re.compile(r"\$\{(?P<inner>[^{}\n]{1,80})\}")),
    ("legacy_brace", re.compile(r"\{\$(?P<inner>[^{}\n]{1,80})\}")),
    ("brace", re.compile(r"(?<!\$)\{(?P<inner>[^{}$\n]{1,80})\}")),
    ("bracket", re.compile(r"\[(?P<inner>[^\[\]\n]{1,60})\]")),
]


def scan(text: str, syntaxes: Iterable[str] = ("primary", "legacy_brace", "brace", "bracket"),
         allow_brackets: bool = True) -> ScanReport:
    """Scan text for tokens of the enabled syntaxes, left to right, non-overlapping."""
    active = {s for s in syntaxes if allow_brackets or s != "bracket"}
    report = ScanReport()
    taken: list[tuple[int, int]] = []
    for kind, pattern in PATTERNS:
        if kind not in active:
            continue
        for m in pattern.finditer(text):
            s, e = m.span()
            if any(not (e <= a or s >= b) for a, b in taken):
                continue
            inner = m.group("inner").strip()
            if not inner:
                continue
            parts = [p.strip() for p in inner.split("|")]
            report.tokens.append(Token(raw=m.group(0), inner=inner, name=parts[0],
                                       filters=parts[1:], start=s, end=e, syntax=kind))
            taken.append((s, e))
    report.tokens.sort(key=lambda t: t.start)
    return report


# --------------------------------------------------------------------------- #
# resolution context
# --------------------------------------------------------------------------- #
@dataclass
class Resolved:
    value: str
    source: str          # context | alias | variable | entity | default | literal
    note: str = ""


class MergeContext:
    """Everything a document can be rendered from.

    ``values`` holds export-bound data (``${…}``); ``variables`` holds the
    interactive draft variables (``[…]``); ``entity_tags`` holds values resolved
    from the persons/vehicles registry.

    Aliases implement the Arabic↔Latin tolerance of the reference system
    (``${تاريخ_اليوم}`` ≡ ``${today_date}``). See ADR-004 for the precedence
    decision: Arabic alias wins when both are present (documented + tested).
    """

    def __init__(self, values: dict[str, Any] | None = None,
                 variables: dict[str, str] | None = None,
                 entity_tags: dict[str, str] | None = None,
                 aliases: dict[str, str] | None = None,
                 lists: dict[str, list[dict]] | None = None) -> None:
        self.values = dict(values or {})
        self.variables = dict(variables or {})
        self.entity_tags = dict(entity_tags or {})
        self.aliases = dict(aliases or {})
        self.lists = dict(lists or {})
        self.arabic_aliases: dict[str, str] = {v: k for k, v in self.aliases.items()}
        # book-keeping for diagnostics
        self.missing: list[str] = []
        self.empty: list[str] = []
        self.used_from: dict[str, str] = {}

    # -- primitive lookup ----------------------------------------------------
    def _lookup(self, name: str) -> tuple[Any, str]:
        if name in self.values:
            return self.values[name], "context"
        if name in self.arabic_aliases:
            key = self.arabic_aliases[name]
            if key in self.values:
                return self.values[key], "alias"
        return MISSING, ""

    def resolve(self, token: Token, strict_variables: bool = True) -> Resolved:
        name = token.name

        # 1) export-bound context (primary / brace / legacy syntaxes)
        if token.syntax != "bracket" or strict_variables is False:
            value, source = self._lookup(name)
            if value is not MISSING and value not in (None, ""):
                return Resolved(self._apply_filters(name, value, token.filters), source)
            if value is not MISSING and value in (None, ""):
                self.empty.append(name)
                return Resolved("", "context", "empty-value")

        # 2) interactive variable (brackets) — filled by the user
        if name in self.variables and self.variables[name] != "":
            return Resolved(self._apply_filters(name, self.variables[name], token.filters),
                            "variable")
        # 3) entity tags from the registry
        if name in self.entity_tags and self.entity_tags[name] != "":
            return Resolved(self.entity_tags[name], "entity")

        # 4) explicit default filter: ${name|default=...}
        for f in token.filters:
            if f.startswith("default="):
                return Resolved(f[len("default="):], "default")

        # 5) unknown
        if token.syntax != "bracket":
            self.missing.append(name)
        return Resolved("", "unresolved", "unresolved")

    # -- filters -------------------------------------------------------------
    def _apply_filters(self, name: str, value: Any, filters: list[str]) -> str:
        out = value
        for f in filters:
            if f.startswith("default="):
                continue
            out = apply_filter(out, f)
        self.used_from[name] = "filtered" if filters else "plain"
        return str(out)


# --------------------------------------------------------------------------- #
# filters
# --------------------------------------------------------------------------- #
#: Single source of truth mapping each tafqeet filter name to the UI "kind"
#: the editor needs (to ask the engine for a live words+digits preview).
#: The web UI must never re-derive this classification — Python owns the
#: contract syntax, so this table lives next to ``apply_filter`` below.
TAFQEET_KINDS: dict[str, str] = {
    "letters": "amount",
    "amount_letters": "amount",
    "amount_words_with_digits": "amount",
    "date_ar": "date",
    "date_letters": "date",
    "date_words_with_digits": "date",
    "year_letters": "year",
    "area": "area",
    "area_letters": "area",
    "area_words_with_digits": "area",
    "number_letters": "number",
    "number_words_with_digits": "number",
}


def tafqeet_kind_for_filter(spec: str) -> str:
    """Return the tafqeet kind (amount/date/year/area/number) for a filter spec, or ``""``."""
    kind = str(spec or "").split("=", 1)[0].strip()
    return TAFQEET_KINDS.get(kind, "")


def apply_filter(value: Any, spec: str) -> str:
    """Apply one filter to a value.

    Every tafqeet filter inside a contract body produces **words + digits**:
    ``amount_letters`` / ``amount_words_with_digits`` → ``ألف دينار جزائري (1,000 دج)``,
    ``date_letters`` / ``date_ar`` / ``date_words_with_digits`` →
    ``الرابع مارس عام ألفان وستة وعشرون (2026-03-04)``,
    ``area_letters`` / ``area_words_with_digits`` → ``... (132.46 م²)``,
    ``number_letters`` / ``number_words_with_digits`` → ``مائة وخمسة وعشرون (125)``.
    ``grammatical_case=gen`` may be passed as the filter argument.
    """
    kind, _, arg = spec.partition("=")
    kind = kind.strip()
    case = arg.strip() or "nom"
    if case not in {"nom", "gen"}:
        raise ValueError("حالة الإعراب غير مدعومة")
    if kind == "money":
        return f"{letters.parse_amount(value):,.2f}"
    if kind == "int":
        return str(int(float(value)))
    if kind in {"letters", "amount_letters", "amount_words_with_digits"}:
        return letters.amount_to_words(value, with_numbers=True, grammatical_case=case)
    if kind in {"date_ar", "date_letters", "date_words_with_digits"}:
        return letters.date_to_words(str(value), grammatical_case=case, with_numbers=True)
    if kind == "year_letters":
        return letters.year_to_words(str(value), with_numbers=True)
    if kind in {"area", "area_letters", "area_words_with_digits"}:
        return letters.area_to_words(value, grammatical_case=case, with_numbers=True)
    if kind in {"number_letters", "number_words_with_digits"}:
        number = letters.parse_decimal(value)
        if number != number.to_integral_value():
            raise ValueError("أدخل عددًا صحيحًا")
        return letters.number_to_words(int(number), case, with_numbers=True)
    if kind == "upper":
        return str(value).upper()
    if kind == "lower":
        return str(value).lower()
    if kind == "trim":
        return str(value).strip()
    if kind == "arabic_digits":
        return str(value).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    if kind == "or":
        return str(value) if str(value) else arg
    # unknown filter → literal marker so it is visible in the output
    return f"[filter:{kind}?]{value}"
