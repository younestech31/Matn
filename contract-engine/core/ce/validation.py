"""Validation gates (REQ-VAL-01, REQ-VAL-02).

The As-Is system happily produced a DOCX where 67 ``[variables]`` were still
unfilled and the index number was empty (study §2.4, E16). Here the same
situation becomes a *blocking* validation result: silent success is replaced by
an explicit failure with the list of what is missing.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .authoring import parse, unresolved_in
from .docx_engine import RenderReport

INDEX_CRITICAL_TOKENS = frozenset({"num_acte", "repertoire", "pages_acte"})
SIGNING_DATE_TOKENS = frozenset({
    "date_acte", "anne2lettre_acte", "jourmois2lettre_acte",
    "date2lettre_acte", "date2lettre_acte_only",
})
ALWAYS_CRITICAL_TOKENS = frozenset({
    "type_acte", "office_name", "office_addr",
    "act_value", "total", "totalLettre", "numtolettre",
})

#: tokens whose emptiness is a blocking defect in strict official documents.
CRITICAL_TOKENS = set(ALWAYS_CRITICAL_TOKENS | INDEX_CRITICAL_TOKENS | SIGNING_DATE_TOKENS)


@dataclass
class Issue:
    code: str
    message: str
    severity: str = "error"      # error | warning
    items: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message,
                "severity": self.severity, "items": self.items}


@dataclass
class ValidationResult:
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def items_of(self, code: str) -> list[str]:
        for i in self.issues:
            if i.code == code:
                return i.items
        return []

    def summary(self) -> dict:
        return {"ok": self.ok,
                "errors": [i.as_dict() for i in self.errors],
                "warnings": [i.as_dict() for i in self.warnings]}


def validate_draft(markdown: str, values: dict[str, str]) -> ValidationResult:
    """Checks applied while authoring / before approval."""
    res = ValidationResult()
    doc = parse(markdown)
    if not doc.clauses:
        res.issues.append(Issue("NO_CLAUSES", "المسوّدة لا تحتوي أي بند (#)"))
    left = unresolved_in(markdown, values)
    if left:
        res.issues.append(Issue("UNFILLED_VARIABLE",
                                f"{len(left)} متغيرًا غير معبّأ", items=left))
    for w in doc.warnings:
        code = w.split(":", 1)[0]
        res.issues.append(Issue(code, w, severity="warning"))
    return res


def validate_render(report: RenderReport, generated_bytes: bytes | None = None,
                    *, require_index: bool = True,
                    require_signing_date: bool = True) -> ValidationResult:
    """Checks applied to a rendered document (the real VAL-01 gate).

    When generating a pre-approval working copy (``require_index=False,
    require_signing_date=False``), index-only tokens and unentered signing date
    tokens remain non-blocking warnings while unresolved draft variables, broken
    template structure, and missing office/act metadata still block cleanly.
    """
    res = ValidationResult()
    critical_set = set(ALWAYS_CRITICAL_TOKENS)
    if require_index:
        critical_set |= INDEX_CRITICAL_TOKENS
    if require_signing_date:
        critical_set |= SIGNING_DATE_TOKENS

    if report.unresolved:
        res.issues.append(Issue("UNRESOLVED_TOKEN",
                                "رموز لم تُحلّ في الوثيقة",
                                items=sorted(set(report.unresolved))))
    if report.empty:
        critical = [n for n in sorted(set(report.empty)) if n in critical_set]
        others = [n for n in sorted(set(report.empty)) if n not in critical_set]
        if critical:
            res.issues.append(Issue("EMPTY_CRITICAL",
                                    "قيم إلزامية فارغة في الوثيقة", items=critical))
        if others:
            res.issues.append(Issue("EMPTY_VALUE",
                                    "رموز فارغة مسموح بها قبل التسجيل أو الفهرسة", items=others,
                                    severity="warning"))
    for d in report.errors:
        res.issues.append(Issue(d.code, d.message, severity="error"))
    for d in report.warnings:
        if d.code not in {"EMPTY_VALUE"}:
            res.issues.append(Issue(d.code, d.message, severity="warning"))
    if generated_bytes is not None and report.unresolved:
        from .docx_engine import template_tokens
        tokens = template_tokens(generated_bytes)["tokens"]
        leftover = [t for t in tokens if not t.startswith("${")]
        if leftover:
            res.issues.append(Issue("LEFTOVER_VARIABLE",
                                    "الوثيقة النهائية تحتوي متغيرات غير معبّأة",
                                    items=leftover))
    return res


def assert_exportable(result: ValidationResult) -> None:
    if not result.ok:
        raise ValueError("; ".join(i.message for i in result.errors))
