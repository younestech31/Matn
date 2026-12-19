"""Dedicated CRUD manager for reusable contract models (`act_modele` + `clause`).

Strict domain separation (Matn <-> contract-engine):
  - Template (`القالب المرجعي`): fixed official `.docx` shell/layout managed by
    `ce.library` (read-only inside the app, changed only externally/in code).
  - Model (`نموذج العقد`): reusable contract wording made of `# بند` clauses
    and `[متغير]` placeholders stored in `act_modele` + `clause` tables, with
    ZERO variable values and ZERO link to the `.docx` template file.

Editing or deleting a model never mutates existing drafts (`brouillon`), which
keep their own copied Markdown text and frozen/audited revision history.
"""
from __future__ import annotations

from typing import Any

from . import authoring, editor_ops


def _draft_count_map(engine) -> dict[int, int]:
    rows = engine.db.query(
        "SELECT modele_id, COUNT(*) AS cnt FROM brouillon WHERE modele_id IS NOT NULL GROUP BY modele_id"
    )
    return {int(r["modele_id"]): int(r["cnt"]) for r in rows}


def _serialize_summary(row: dict[str, Any], type_map: dict[int, str], drafts_map: dict[int, int]) -> dict[str, Any]:
    markdown = str(row.get("markdown") or "")
    doc = authoring.parse(markdown)
    var_names = [v.name for v in doc.variables]
    mid = int(row["id"])
    return {
        "id": mid,
        "label": str(row.get("label") or ""),
        "type_acte_id": row.get("type_acte_id"),
        "type_label": type_map.get(int(row.get("type_acte_id") or 0), "عام"),
        "direction": str(row.get("direction") or "RTL"),
        "source": str(row.get("source") or "local"),
        "created_at": str(row.get("created_at") or ""),
        "clause_count": len(doc.clauses),
        "variable_count": len(var_names),
        "variables": var_names,
        "drafts_count": drafts_map.get(mid, 0),
        "markdown": markdown,
    }


def list_modeles(engine, query: str = "", type_label: str = "") -> list[dict[str, Any]]:
    type_map = {int(t["id"]): str(t["label_ar"]) for t in engine.types.all()}
    drafts_map = _draft_count_map(engine)
    q = str(query or "").strip().lower()
    t_filter = str(type_label or "").strip()

    items: list[dict[str, Any]] = []
    for row in engine.modeles.all():
        item = _serialize_summary(row, type_map, drafts_map)
        if t_filter and item["type_label"] != t_filter:
            continue
        if q:
            hay = f"{item['label']} {item['type_label']} {item['markdown']}".lower()
            if q not in hay:
                continue
        items.append(item)
    items.sort(key=lambda x: (-x["id"]))
    return items


def get_modele(engine, modele_id: int) -> dict[str, Any]:
    mid = int(modele_id)
    row = engine.modeles.get(mid)
    if not row:
        raise ValueError("نموذج العقد غير موجود")
    type_map = {int(t["id"]): str(t["label_ar"]) for t in engine.types.all()}
    drafts_map = _draft_count_map(engine)
    summary = _serialize_summary(row, type_map, drafts_map)
    summary["clauses"] = editor_ops.parse_clauses(summary["markdown"])
    return summary


def _validate_markdown(markdown: str) -> str:
    text = str(markdown or "").strip()
    if not text:
        raise ValueError("نص النموذج فارغ — أضف بندًا واحدًا على الأقل بصيغة # عنوان البند")
    clauses = editor_ops.parse_clauses(text)
    if not clauses:
        raise ValueError("يجب أن يحتوي النموذج على بند واحد على الأقل بصيغة # عنوان البند")
    return text + "\n"


def _sync_clause_rows(engine, modele_id: int, markdown: str) -> None:
    engine.db.execute("DELETE FROM clause WHERE modele_id=?", (int(modele_id),))
    doc = authoring.parse(markdown)
    for clause in doc.clauses:
        engine.clauses.create(
            modele_id=int(modele_id),
            position=clause.position,
            title=clause.title,
            body=clause.body,
            include_default=1,
        )


def create_modele(
    engine,
    type_label: str,
    label: str,
    markdown: str,
    direction: str = "RTL",
    actor: str = "local",
) -> dict[str, Any]:
    clean_label = str(label or "").strip()
    if not clean_label:
        raise ValueError("أدخل اسم نموذج العقد")
    clean_type = str(type_label or "").strip() or "عام"
    clean_md = _validate_markdown(markdown)
    mid = engine.create_modele(clean_type, clean_label, clean_md, direction=direction or "RTL")
    engine.audit.append(actor, "modele.create", "act_modele", mid, f"{clean_type}:{clean_label}", "REQ-DATA-01")
    return get_modele(engine, mid)


def update_modele(
    engine,
    modele_id: int,
    label: str | None = None,
    type_label: str | None = None,
    markdown: str | None = None,
    actor: str = "local",
) -> dict[str, Any]:
    mid = int(modele_id)
    row = engine.modeles.get(mid)
    if not row:
        raise ValueError("نموذج العقد غير موجود")

    updates: dict[str, Any] = {}
    if label is not None:
        clean_label = str(label).strip()
        if not clean_label:
            raise ValueError("اسم نموذج العقد لا يمكن أن يكون فارغًا")
        updates["label"] = clean_label
    if type_label is not None and str(type_label).strip():
        t_lbl = str(type_label).strip()
        t_row = engine.types.by_label(t_lbl)
        tid = int(t_row["id"]) if t_row else int(engine.types.ensure(t_lbl))
        updates["type_acte_id"] = tid
    clean_md: str | None = None
    if markdown is not None:
        clean_md = _validate_markdown(markdown)
        updates["markdown"] = clean_md

    if updates:
        engine.modeles.update(mid, **updates)
    if clean_md is not None:
        _sync_clause_rows(engine, mid, clean_md)

    engine.audit.append(
        actor,
        "modele.update",
        "act_modele",
        mid,
        str(updates.get("label") or row.get("label") or ""),
        "REQ-DATA-01",
    )
    return get_modele(engine, mid)


def duplicate_modele(engine, modele_id: int, new_label: str = "", actor: str = "local") -> dict[str, Any]:
    src = get_modele(engine, modele_id)
    label = str(new_label or "").strip() or f"{src['label']} (نسخة)"
    return create_modele(
        engine,
        type_label=src["type_label"],
        label=label,
        markdown=src["markdown"],
        direction=src["direction"],
        actor=actor,
    )


def delete_modele(engine, modele_id: int, actor: str = "local") -> None:
    mid = int(modele_id)
    row = engine.modeles.get(mid)
    if not row:
        raise ValueError("نموذج العقد غير موجود")
    drafts_count = _draft_count_map(engine).get(mid, 0)
    if drafts_count > 0:
        raise ValueError(
            f"لا يمكن حذف هذا النموذج لأن {drafts_count} مسوّدة تعتمد عليه مرجعيًا — يمكنك نسخه أو إنشاء نموذج جديد بدلًا من ذلك."
        )
    engine.db.execute("DELETE FROM clause WHERE modele_id=?", (mid,))
    engine.modeles.delete(mid)
    engine.audit.append(actor, "modele.delete", "act_modele", mid, str(row.get("label") or ""), "REQ-AUD-01")


def save_from_draft(
    engine,
    depot_id: int,
    label: str,
    type_label: str = "",
    actor: str = "local",
) -> dict[str, Any]:
    """Save current draft structure (clauses + [var] placeholders only, NO values) as a contract model."""
    acte = engine.actes.by_depot(int(depot_id))
    if not acte:
        raise ValueError("يجب فهرسة العقد أولًا")
    draft = engine.brouillons.by_acte(acte["id"])
    if not draft:
        raise ValueError("لا توجد مسوّدة محفوظة لهذا العقد")
    depot = engine.depot(int(depot_id))
    resolved_type = str(type_label or "").strip()
    if not resolved_type:
        t_row = engine.types.get(depot["type_acte_id"]) if depot else None
        resolved_type = str(t_row["label_ar"]) if t_row else "عام"
    # Only draft['markdown'] is saved — variable values live in separate tables and are NEVER copied.
    return create_modele(engine, resolved_type, label, draft["markdown"], actor=actor)
