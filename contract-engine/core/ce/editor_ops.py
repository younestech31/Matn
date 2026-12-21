"""Clause-level editing, variable refactoring, conditional rules & structured diffs.

Operates strictly on contract-engine's native Markdown syntax:
    # عنوان البند
    نص البند مع [اسم المتغير]

Every mutation produces new Markdown that callers save via Engine.save_draft(),
preserving frozen-draft locks (REQ-VER-01) and snapshot/audit chains (REQ-AUD-01).
"""
from __future__ import annotations

import difflib
import re
from typing import Any

from . import authoring

CLAUSE_HEAD_RE = re.compile(r"^#\s+(.+?)\s*$")
VAR_RE = re.compile(r"\[([^\[\]\n]{1,60})\]")

ALIGN_VALUES = ("right", "center", "left", "justify")
RULE_OPS = ("nonempty", "empty", "eq", "neq", "gt", "gte", "lt", "lte")


def serialize_clauses(clauses: list[dict[str, Any]], *, allow_untitled: bool = False) -> str:
    """Serialize ordered clause dicts back into clean contract-engine Markdown."""
    blocks: list[str] = []
    for clause in clauses:
        raw_title = str(clause.get("title") or "").replace("\n", " ").strip()
        body = str(clause.get("body") or "").strip("\n")
        if not raw_title and allow_untitled:
            if body:
                blocks.append(body)
            continue
        title = raw_title or "بند جديد"
        if body:
            blocks.append(f"# {title}\n{body}")
        else:
            blocks.append(f"# {title}")
    return "\n\n".join(blocks).strip() + ("\n" if blocks else "")


def parse_clauses(markdown: str) -> list[dict[str, Any]]:
    doc = authoring.parse(markdown or "")
    return [c.as_dict() for c in doc.clauses]


def add_clause(markdown: str, title: str, body: str = "", after_pos: int | None = None) -> str:
    clauses = parse_clauses(markdown)
    new_item = {"title": title.strip() or "بند جديد", "body": body.strip("\n")}
    if after_pos is None or after_pos < 0 or after_pos >= len(clauses):
        clauses.append(new_item)
    else:
        clauses.insert(after_pos + 1, new_item)
    return serialize_clauses(clauses)


def update_clause(markdown: str, pos: int, title: str | None = None, body: str | None = None) -> str:
    clauses = parse_clauses(markdown)
    if not 0 <= pos < len(clauses):
        raise ValueError(f"رقم البند غير صالح: {pos}")
    if title is not None:
        clauses[pos]["title"] = title.replace("\n", " ").strip() or clauses[pos]["title"]
    if body is not None:
        clauses[pos]["body"] = body.strip("\n")
    return serialize_clauses(clauses)


def duplicate_clause(markdown: str, pos: int) -> str:
    clauses = parse_clauses(markdown)
    if not 0 <= pos < len(clauses):
        raise ValueError(f"رقم البند غير صالح: {pos}")
    src = clauses[pos]
    clauses.insert(pos + 1, {"title": f"{src['title']} (نسخة)", "body": src["body"]})
    return serialize_clauses(clauses)


def delete_clause(markdown: str, pos: int) -> str:
    clauses = parse_clauses(markdown)
    if not 0 <= pos < len(clauses):
        raise ValueError(f"رقم البند غير صالح: {pos}")
    if len(clauses) <= 1:
        raise ValueError("لا يمكن حذف آخر بند في العقد")
    clauses.pop(pos)
    return serialize_clauses(clauses)


def move_clause(markdown: str, from_pos: int, to_pos: int) -> str:
    clauses = parse_clauses(markdown)
    if not 0 <= from_pos < len(clauses) or not 0 <= to_pos < len(clauses):
        raise ValueError("موضع البند خارج النطاق")
    if from_pos == to_pos:
        return serialize_clauses(clauses)
    item = clauses.pop(from_pos)
    clauses.insert(to_pos, item)
    return serialize_clauses(clauses)


def rename_variable(markdown: str, old_name: str, new_name: str) -> tuple[str, int]:
    """Rename [old_name] -> [new_name] everywhere in draft. Returns (markdown, count)."""
    old_clean = old_name.strip()
    new_clean = new_name.strip()
    if not old_clean or not new_clean:
        raise ValueError("اسم المتغير لا يمكن أن يكون فارغًا")
    if any(ch in new_clean for ch in "[]|\n"):
        raise ValueError("اسم المتغير لا يجب أن يحتوي أقواسًا مربعة أو أسطرًا جديدة")
    if old_clean == new_clean:
        return markdown, 0
    count = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal count
        inner = match.group(1).strip()
        name, sep, filters = inner.partition("|")
        if name.strip() == old_clean:
            count += 1
            return f"[{new_clean}{sep}{filters}]"
        return match.group(0)

    updated = VAR_RE.sub(repl, markdown or "")
    return updated, count


def remove_variable(markdown: str, name: str, replace_with: str = "") -> tuple[str, int]:
    """Remove [name] placeholder from draft, optionally replacing with static text."""
    target = name.strip()
    if not target:
        raise ValueError("اسم المتغير مطلوب")
    count = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal count
        if match.group(1).split("|", 1)[0].strip() == target:
            count += 1
            return replace_with
        return match.group(0)

    updated = VAR_RE.sub(repl, markdown or "")
    return updated, count


def variable_occurrences(markdown: str, name: str) -> list[dict[str, Any]]:
    """Return every clause index & snippet where [name] appears."""
    target = name.strip()
    out: list[dict[str, Any]] = []
    for clause in parse_clauses(markdown):
        body = clause["body"]
        for idx, m in enumerate(VAR_RE.finditer(body)):
            if m.group(1).split("|", 1)[0].strip() == target:
                start = max(0, m.start() - 28)
                end = min(len(body), m.end() + 28)
                snippet = body[start:end].replace("\n", " ")
                out.append(
                    {
                        "clause_pos": clause["position"],
                        "clause_title": clause["title"],
                        "occurrence_in_clause": idx,
                        "snippet": snippet,
                    }
                )
    return out


def _to_number(raw: Any):
    return authoring.parse_number(raw)


def evaluate_rule(rule: dict[str, Any] | None, values: dict[str, str]) -> bool:
    """Return True if clause should be VISIBLE under the given conditional rule."""
    if not rule or not isinstance(rule, dict):
        return True
    var_name = str(rule.get("var") or "").strip()
    op = str(rule.get("op") or "nonempty").strip()
    expected = str(rule.get("value") or "").strip()
    if not var_name:
        return True
    actual = str(values.get(var_name) or "").strip()
    if op == "nonempty":
        return bool(actual)
    if op == "empty":
        return not actual
    if op == "eq":
        return actual == expected
    if op == "neq":
        return actual != expected
    a_num = _to_number(actual)
    b_num = _to_number(expected)
    if a_num is None or b_num is None:
        return False
    if op == "gt":
        return a_num > b_num
    if op == "gte":
        return a_num >= b_num
    if op == "lt":
        return a_num < b_num
    if op == "lte":
        return a_num <= b_num
    return True


def effective_exclusions(
    markdown: str,
    manual_excluded: list[int],
    rules: dict[str, dict[str, Any]],
    values: dict[str, str],
) -> tuple[list[int], list[int]]:
    """Combine manual exclusions + conditional clause rules.

    Returns (combined_excluded_positions, rule_hidden_positions).
    """
    manual = {int(p) for p in manual_excluded}
    rule_hidden: set[int] = set()
    for clause in parse_clauses(markdown):
        pos = clause["position"]
        rule = rules.get(str(pos))
        if rule and not evaluate_rule(rule, values):
            rule_hidden.add(pos)
    combined = sorted(manual | rule_hidden)
    return combined, sorted(rule_hidden)


def structured_diff(before_md: str, after_md: str) -> dict[str, Any]:
    """Produce clause-aware structured diff between two Markdown drafts."""
    before_clauses = parse_clauses(before_md)
    after_clauses = parse_clauses(after_md)
    before_map = {c["title"]: c for c in before_clauses}

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for c in after_clauses:
        title = c["title"]
        seen.add(title)
        prev = before_map.get(title)
        if prev is None:
            items.append({"status": "added", "title": title, "before": "", "after": c["body"]})
        elif prev["body"].strip() != c["body"].strip():
            items.append({"status": "modified", "title": title, "before": prev["body"], "after": c["body"]})
        else:
            items.append({"status": "unchanged", "title": title, "before": prev["body"], "after": c["body"]})
    for c in before_clauses:
        if c["title"] not in seen:
            items.append({"status": "removed", "title": c["title"], "before": c["body"], "after": ""})

    unified = "\n".join(
        difflib.unified_diff(
            (before_md or "").splitlines(),
            (after_md or "").splitlines(),
            fromfile="السابق",
            tofile="الحالي",
            lineterm="",
        )
    )
    summary = {
        "added": sum(1 for x in items if x["status"] == "added"),
        "removed": sum(1 for x in items if x["status"] == "removed"),
        "modified": sum(1 for x in items if x["status"] == "modified"),
        "unchanged": sum(1 for x in items if x["status"] == "unchanged"),
    }
    return {"summary": summary, "items": [x for x in items if x["status"] != "unchanged"], "unified": unified}
