"""Deterministic Arabic legal grammar, inflection & linguistic reviewer.

Replaces the legacy browser grammar.js and reviewer.js inside Python using
contract-engine's native [variable] syntax and zero network / zero AI calls.
Every accepted suggestion is applied through Engine.save_draft() so frozen
drafts remain protected and every edit is recorded in revisions + audit_log.
"""
from __future__ import annotations

import re
from typing import Any

from . import authoring, editor_ops, letters

ROLE_FORMS: dict[str, dict[str, dict[str, str]]] = {
    "seller": {
        "m": {"sg": "بائع", "duNom": "بائعان", "duAcc": "بائعين", "plNom": "بائعون", "plAcc": "بائعين"},
        "f": {"sg": "بائعة", "duNom": "بائعتان", "duAcc": "بائعتين", "plNom": "بائعات", "plAcc": "بائعات"},
    },
    "buyer": {
        "m": {"sg": "مشترٍ", "defSg": "مشتري", "duNom": "مشتريان", "duAcc": "مشتريين", "plNom": "مشترون", "plAcc": "مشترين"},
        "f": {"sg": "مشترية", "duNom": "مشتريتان", "duAcc": "مشتريتين", "plNom": "مشتريات", "plAcc": "مشتريات"},
    },
    "owner": {
        "m": {"sg": "مؤجر", "duNom": "مؤجران", "duAcc": "مؤجرين", "plNom": "مؤجرون", "plAcc": "مؤجرين"},
        "f": {"sg": "مؤجرة", "duNom": "مؤجرتان", "duAcc": "مؤجرتين", "plNom": "مؤجرات", "plAcc": "مؤجرات"},
    },
    "tenant": {
        "m": {"sg": "مستأجر", "duNom": "مستأجران", "duAcc": "مستأجرين", "plNom": "مستأجرون", "plAcc": "مستأجرين"},
        "f": {"sg": "مستأجرة", "duNom": "مستأجرتان", "duAcc": "مستأجرتين", "plNom": "مستأجرات", "plAcc": "مستأجرات"},
    },
    "debtor": {
        "m": {"sg": "مدين", "duNom": "مدينان", "duAcc": "مدينين", "plNom": "مدينون", "plAcc": "مدينين"},
        "f": {"sg": "مدينة", "duNom": "مدينتان", "duAcc": "مدينتين", "plNom": "مدينات", "plAcc": "مدينات"},
    },
    "lender": {
        "m": {"sg": "دائن", "duNom": "دائنان", "duAcc": "دائنين", "plNom": "دائنون", "plAcc": "دائنين"},
        "f": {"sg": "دائنة", "duNom": "دائنتان", "duAcc": "دائنتين", "plNom": "دائنات", "plAcc": "دائنات"},
    },
    "guarantor": {
        "m": {"sg": "كفيل", "duNom": "كفيلان", "duAcc": "كفيلين", "plNom": "كفلاء", "plAcc": "كفلاء"},
        "f": {"sg": "كفيلة", "duNom": "كفيلتان", "duAcc": "كفيلتين", "plNom": "كفيلات", "plAcc": "كفيلات"},
    },
    "party": {
        "m": {"sg": "طرف", "duNom": "طرفان", "duAcc": "طرفين", "plNom": "أطراف", "plAcc": "أطراف"},
        "f": {"sg": "طرف", "duNom": "طرفان", "duAcc": "طرفين", "plNom": "أطراف", "plAcc": "أطراف"},
    },
    "agent": {
        "m": {"sg": "وكيل", "duNom": "وكيلان", "duAcc": "وكيلين", "plNom": "وكلاء", "plAcc": "وكلاء"},
        "f": {"sg": "وكيلة", "duNom": "وكيلتان", "duAcc": "وكيلتين", "plNom": "وكيلات", "plAcc": "وكيلات"},
    },
    "present": {
        "m": {"sg": "حاضر", "duNom": "حاضران", "duAcc": "حاضرين", "plNom": "حاضرون", "plAcc": "حاضرين"},
        "f": {"sg": "حاضرة", "duNom": "حاضرتان", "duAcc": "حاضرتين", "plNom": "حاضرات", "plAcc": "حاضرات"},
    },
}

ROLE_LABELS_AR = {
    "seller": "البائع",
    "buyer": "المشتري",
    "owner": "المؤجر",
    "tenant": "المستأجر",
    "debtor": "المدين",
    "lender": "الدائن",
    "guarantor": "الكفيل",
    "party": "الطرف",
    "agent": "الوكيل",
    "present": "الحاضر",
}

SENSITIVE_VTYPES = frozenset({"person", "witness", "legal_person", "amount", "date_letters", "date_digits", "area"})
TOKEN_OR_BOLD_RE = re.compile(r"(\[[^\[\]\n]{1,60}\]|\*\*)")
DUP_PREP_RE = re.compile(r"(^|[\s،؛])(في|من|على|إلى|عن|أن|أو|مع)\s+\2(?=$|[\s،؛.])")


def inflect(
    role_key: str,
    gender: str = "m",
    count: str = "singular",
    grammatical_case: str = "nom",
    definite: bool = True,
) -> str:
    entry = ROLE_FORMS.get(role_key)
    if not entry:
        raise ValueError(f"صفة غير معروفة: {role_key}")
    g_key = "f" if gender == "f" else "m"
    c_key = "acc" if grammatical_case == "acc" else "nom"
    g = entry[g_key]
    if count == "dual":
        form = g["duAcc"] if c_key == "acc" else g["duNom"]
    elif count == "plural":
        form = g["plAcc"] if c_key == "acc" else g["plNom"]
    else:
        form = g["defSg"] if (definite and "defSg" in g) else g["sg"]
    return ("ال" + form) if definite else form


def agree_phrase(
    role_key: str,
    gender: str = "m",
    count: str = "singular",
    grammatical_case: str = "nom",
    definite: bool = True,
) -> str:
    noun = inflect(role_key, gender=gender, count=count, grammatical_case=grammatical_case, definite=definite)
    g_key = "f" if gender == "f" else "m"
    c_key = "acc" if grammatical_case == "acc" else "nom"
    adj_forms = {
        "m": {"sg": "المذكور", "duNom": "المذكوران", "duAcc": "المذكورين", "plNom": "المذكورون", "plAcc": "المذكورين"},
        "f": {"sg": "المذكورة", "duNom": "المذكورتان", "duAcc": "المذكورتين", "plNom": "المذكورات", "plAcc": "المذكورات"},
    }
    pron_forms = {
        "m": {"sg": "إليه", "du": "إليهما", "pl": "إليهم"},
        "f": {"sg": "إليها", "du": "إليهما", "pl": "إليهن"},
    }
    ag = adj_forms[g_key]
    if count == "dual":
        adj = ag["duAcc"] if c_key == "acc" else ag["duNom"]
        pron = pron_forms[g_key]["du"]
    elif count == "plural":
        adj = ag["plAcc"] if c_key == "acc" else ag["plNom"]
        pron = pron_forms[g_key]["pl"]
    else:
        adj = ag["sg"]
        pron = pron_forms[g_key]["sg"]
    return f"{noun} {adj} المشار {pron}"


def tafqeet(kind: str, raw_value: str, grammatical_case: str = "nom") -> str:
    """Convert numbers, amounts, or dates to Arabic legal words using ce.letters."""
    text = str(raw_value or "").strip()
    if not text:
        raise ValueError("أدخل قيمة للتحويل")
    if grammatical_case not in {"nom", "gen"}:
        raise ValueError("حالة الإعراب غير مدعومة")
    if kind == "amount":
        return letters.amount_to_words(text, with_numbers=True, grammatical_case=grammatical_case)
    if kind == "area":
        return letters.area_to_words(text, with_numbers=True, grammatical_case=grammatical_case)
    if kind == "date":
        try:
            return letters.date_to_words(text, grammatical_case=grammatical_case, with_numbers=True)
        except ValueError as exc:
            raise ValueError("تاريخ غير صالح — استعمل YYYY-MM-DD أو DD/MM/YYYY") from exc
    if kind == "year":
        try:
            return letters.year_to_words(text, with_numbers=True)
        except ValueError as exc:
            raise ValueError("تاريخ غير صالح — استعمل YYYY-MM-DD أو DD/MM/YYYY") from exc
    if kind == "number":
        val = letters.parse_decimal(text)
        if val != val.to_integral_value():
            raise ValueError("أدخل عددًا صحيحًا")
        val = int(val)
        return letters.number_to_words(val, grammatical_case, with_numbers=True)
    raise ValueError(f"نوع تفقيط غير مدعوم: {kind}")


def _map_outside_tokens(text: str, fn) -> str:
    parts = TOKEN_OR_BOLD_RE.split(text or "")
    out = []
    for part in parts:
        if not part or part == "**" or (part.startswith("[") and part.endswith("]")):
            out.append(part)
        else:
            out.append(fn(part))
    return "".join(out)


def _clean_spacing(text: str) -> str:
    def fix_seg(seg: str) -> str:
        lines = []
        for line in seg.split("\n"):
            line = re.sub(r" {2,}", " ", line)
            line = re.sub(r" +([،؛.؟!:])", r"\1", line)
            line = re.sub(r"([،؛])(?=[\u0600-\u06FF])", r"\1 ", line)
            lines.append(line)
        return "\n".join(lines)

    return _map_outside_tokens(text, fix_seg)


def _dedup_prepositions(text: str) -> str:
    return _map_outside_tokens(text, lambda seg: DUP_PREP_RE.sub(r"\1\2", seg))


def _check_group_agreement(
    body: str, bound_roles: dict[str, dict[str, Any]]
) -> list[dict[str, str]]:
    """Flag singular terms (البائع / المشتري…) when a bound party is a plural group."""
    notes: list[dict[str, str]] = []
    patterns = [
        ("seller", "البائع", "البائعون / البائعين"),
        ("buyer", "المشتري", "المشترون / المشترين"),
        ("owner", "المؤجر", "المؤجرون / المؤجرين"),
        ("tenant", "المستأجر", "المستأجرون / المستأجرين"),
        ("debtor", "المدين", "المدينون / المدينين"),
        ("lender", "الدائن", "الدائنون / الدائنين"),
    ]
    for _key, singular, suggested in patterns:
        # Check if any bound party referencing this role word is a group
        has_group = any(
            (b.get("snapshot") or {}).get("kind") == "group"
            and singular.replace("ال", "") in str(b.get("role_label") or "")
            for b in bound_roles.values()
        )
        if has_group and singular in body:
            notes.append(
                {
                    "singular": singular,
                    "suggested": suggested,
                    "message": f"تم ربط مجموعة/شركاء بهذا الدور لكن البند يستخدم المفرد «{singular}» — يُنصح بمراجعته إلى «{suggested}».",
                }
            )
    return notes


def analyze(
    markdown: str,
    variables: list[dict[str, Any]] | None = None,
    bound_roles: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run deterministic offline linguistic audit over a contract draft."""
    vtype_by_name = {str(v["name"]): str(v.get("vtype") or "text") for v in (variables or [])}
    clauses = editor_ops.parse_clauses(markdown)
    suggestions: list[dict[str, Any]] = []

    for clause in clauses:
        pos = clause["position"]
        title = clause["title"] or f"البند {pos + 1}"
        body = clause["body"]
        var_names = [m.group(1).strip() for m in editor_ops.VAR_RE.finditer(body)]
        bound_set = set((bound_roles or {}).keys())
        sensitive_labels = sorted(
            {vn for vn in var_names if vtype_by_name.get(vn) in SENSITIVE_VTYPES or vn in bound_set}
        )
        sensitive = bool(sensitive_labels)

        punct_fixed = _clean_spacing(body)
        if punct_fixed != body:
            suggestions.append(
                {
                    "id": f"c{pos}:punctuation",
                    "clause_pos": pos,
                    "clause_title": title,
                    "kind": "punctuation",
                    "severity": "suggest",
                    "title": "ضبط المسافات وعلامات الترقيم العربية",
                    "reason": "إزالة الفراغات المكررة أو السابقة لعلامات الترقيم مع إبقاء [المتغيرات] ثابتة تمامًا.",
                    "before": body,
                    "after": punct_fixed,
                    "sensitive": sensitive,
                    "sensitive_labels": sensitive_labels,
                    "applicable": True,
                }
            )

        dedup_fixed = _dedup_prepositions(body)
        if dedup_fixed != body:
            suggestions.append(
                {
                    "id": f"c{pos}:repetition",
                    "clause_pos": pos,
                    "clause_title": title,
                    "kind": "repetition",
                    "severity": "suggest",
                    "title": "حذف تكرار حرف الجر أو الأداة",
                    "reason": "تم رصد تكرار متجاور (مثل «في في» أو «من من») مع إبقاء [المتغيرات] دون مساس.",
                    "before": body,
                    "after": dedup_fixed,
                    "sensitive": sensitive,
                    "sensitive_labels": sensitive_labels,
                    "applicable": True,
                }
            )

        for note in _check_group_agreement(body, bound_roles or {}):
            suggestions.append(
                {
                    "id": f"c{pos}:agreement:{note['singular']}",
                    "clause_pos": pos,
                    "clause_title": title,
                    "kind": "agreement",
                    "severity": "warn",
                    "title": f"مراجعة المطابقة العددية لـ «{note['singular']}»",
                    "reason": note["message"],
                    "before": body,
                    "after": body,
                    "sensitive": True,
                    "sensitive_labels": sensitive_labels or [note["singular"]],
                    "applicable": False,
                }
            )

    return {
        "count": len(suggestions),
        "applicable_count": sum(1 for s in suggestions if s["applicable"]),
        "sensitive_count": sum(1 for s in suggestions if s["sensitive"]),
        "suggestions": suggestions,
    }


def apply_suggestions(
    markdown: str,
    suggestion_ids: list[str],
    confirmed_sensitive: bool = False,
    variables: list[dict[str, Any]] | None = None,
) -> tuple[str, int]:
    """Apply explicitly selected deterministic suggestions. Refuses sensitive ones without confirmation."""
    report = analyze(markdown, variables=variables)
    wanted = set(suggestion_ids or [])
    clauses = editor_ops.parse_clauses(markdown)
    applied = 0

    for item in report["suggestions"]:
        if item["id"] not in wanted or not item["applicable"]:
            continue
        if item["sensitive"] and not confirmed_sensitive:
            raise ValueError(
                f"الاقتراح في «{item['clause_title']}» يمسّ بندًا حساسًا — يتطلب تأكيدًا صريحًا."
            )
        pos = item["clause_pos"]
        if item["kind"] == "punctuation":
            clauses[pos]["body"] = _clean_spacing(clauses[pos]["body"])
            applied += 1
        elif item["kind"] == "repetition":
            clauses[pos]["body"] = _dedup_prepositions(clauses[pos]["body"])
            applied += 1

    return editor_ops.serialize_clauses(clauses), applied
