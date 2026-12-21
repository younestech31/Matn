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


TECHNICAL_ARTIFACT_MARKERS = ("النص المستورد", "بند مستورد", "⟦خطأ في قيمة")


def validate_render(report: RenderReport, generated_bytes: bytes | None = None,
                    *, require_index: bool = True,
                    require_signing_date: bool = True,
                    check_static_page_labels: bool = True) -> ValidationResult:
    """Checks applied to a rendered document (the mandatory post-render VAL-01 gate).

    Always inspects ``generated_bytes`` itself when supplied — even if
    ``report.unresolved`` looks empty — so no split ``${...}`` token, unfilled
    ``[...]`` variable, technical importer placeholder, or stale static page
    label can leak silently into an official contract.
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
    if generated_bytes is not None:
        from .docx_engine import rendered_paragraphs, rendered_text_tokens
        from .docx_pagination import detect_static_page_labels

        found = rendered_text_tokens(generated_bytes)
        if found["dollar_tokens"]:
            res.issues.append(Issue(
                "LEFTOVER_TOKEN",
                "الوثيقة الناتجة تحتوي رموز قالب غير مستبدلة (${...})",
                items=found["dollar_tokens"],
            ))
        bracket_vars = list(found["bracket_vars"])
        if bracket_vars and (not require_index or not require_signing_date):
            allowed: set[str] = set()
            if not require_index:
                allowed |= {"[يُخصَّص عند الفهرسة]", "[قيد الفهرسة]", "[غير مفهرس بعد]"}
            if not require_signing_date:
                allowed |= {"[تاريخ الإمضاء]", "[السنة عند الإمضاء]", "[اليوم والشهر عند الإمضاء]"}
            bracket_vars = [
                tok for tok in bracket_vars
                if tok not in allowed and not (not require_index and tok.startswith("[ملف رقم "))
            ]
        if bracket_vars:
            res.issues.append(Issue(
                "LEFTOVER_VARIABLE",
                "الوثيقة النهائية تحتوي متغيرات غير معبّأة",
                items=bracket_vars,
            ))

        leaked: list[str] = []
        for para in rendered_paragraphs(generated_bytes):
            txt = para["text"]
            for marker in TECHNICAL_ARTIFACT_MARKERS:
                if marker in txt and marker not in leaked:
                    leaked.append(marker)
        if leaked:
            res.issues.append(Issue(
                "TECHNICAL_ARTIFACT",
                "تسرّبت عبارة تقنية غير مسموح بها داخل الوثيقة الرسمية",
                items=leaked,
            ))

        if check_static_page_labels:
            static_labels = detect_static_page_labels(generated_bytes)
            if static_labels:
                res.issues.append(Issue(
                    "STATIC_PAGE_LABEL",
                    "توجد تسميات ترقيم صفحات ثابتة قديمة داخل متن الوثيقة",
                    severity="error" if require_index else "warning",
                    items=[hit["text"] for hit in static_labels],
                ))
    return res


def format_issue(issue: Issue) -> str:
    """Format a validation issue including its exact offending items when available."""
    if issue.items:
        return f"{issue.message} [{'، '.join(issue.items)}]"
    return issue.message


def assert_exportable(result: ValidationResult) -> None:
    if not result.ok:
        raise ValueError("; ".join(format_issue(i) for i in result.errors))
