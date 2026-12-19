"""Party & representation registry with immutable per-draft binding snapshots.

Ports src/parties.js directly into contract-engine using Engine.settings JSON
storage (zero destructive schema migration) and audit_log tracking:
  - Supports individual, group (>=2 members/partners), and legal entity.
  - Identical names ALWAYS keep distinct IDs and NEVER auto-merge.
  - Binding a party to a draft variable stores an immutable snapshot inside the
    draft, so later registry edits never silently rewrite existing contracts.
"""
from __future__ import annotations

import time
import uuid
from typing import Any

REGISTRY_KEY = "parties.registry"
BINDINGS_PREFIX = "parties.bindings."

KINDS = ("individual", "group", "entity")
KIND_LABELS_AR = {
    "individual": "شخص طبيعي",
    "group": "مجموعة / شركاء",
    "entity": "شخص معنوي (شركة/مؤسسة)",
}


def _clean_line(val: Any, limit: int = 140) -> str:
    text = str(val or "").replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return " ".join(text.split())[:limit]


def _normalize_members(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = _clean_line(item.get("name"), 90)
        if not name:
            continue
        out.append(
            {
                "name": name,
                "identifier": _clean_line(item.get("identifier"), 60),
                "share": _clean_line(item.get("share"), 40),
            }
        )
    return out


def _normalize_rep(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    name = _clean_line(raw.get("name"), 90)
    if not name:
        return None
    return {
        "name": name,
        "role": _clean_line(raw.get("role"), 60) or "ممثّل قانوني",
        "basis": _clean_line(raw.get("basis"), 120),
    }


def format_summary(party: dict[str, Any]) -> str:
    base = str(party.get("name") or "")
    kind = party.get("kind")
    members = party.get("members") or []
    ident = str(party.get("identifier") or "")
    if kind == "group" and members:
        parts = []
        for m in members:
            label = m["name"]
            if m.get("identifier"):
                label += f" ({m['identifier']})"
            if m.get("share"):
                label += f" [{m['share']}]"
            parts.append(label)
        base = f"{base}: " + "، ".join(parts)
    elif ident:
        base += f" ({ident})"
    rep = party.get("representative")
    if isinstance(rep, dict) and rep.get("name"):
        basis = f" بموجب {rep['basis']}" if rep.get("basis") else ""
        base += f" — يمثّله {rep['name']} ({rep.get('role') or 'ممثّل'}{basis})"
    return base[:400]


def list_parties(engine) -> list[dict[str, Any]]:
    rows = engine.settings.get_json(REGISTRY_KEY, [])
    return rows if isinstance(rows, list) else []


def save_party(engine, payload: dict[str, Any], party_id: str | None = None, actor: str = "local") -> dict[str, Any]:
    kind = str(payload.get("kind") or "individual")
    if kind not in KINDS:
        kind = "individual"
    name = _clean_line(payload.get("name"), 120)
    if not name:
        raise ValueError("أدخل اسم الطرف أو الجهة.")
    members = _normalize_members(payload.get("members")) if kind == "group" else []
    if kind == "group" and len(members) < 2:
        raise ValueError("حالة التعدّد (المجموعة) تتطلب تسمية شريكين على الأقل.")

    rows = list_parties(engine)
    now = int(time.time())
    if party_id:
        idx = next((i for i, r in enumerate(rows) if r.get("id") == party_id), None)
        if idx is None:
            raise ValueError("سجل الطرف غير موجود")
        existing = rows[idx]
        record = {
            "id": existing["id"],
            "version": int(existing.get("version") or 1) + 1,
            "kind": kind,
            "name": name,
            "identifier": _clean_line(payload.get("identifier"), 60),
            "capacity": _clean_line(payload.get("capacity"), 60),
            "address": _clean_line(payload.get("address"), 140),
            "members": members,
            "representative": _normalize_rep(payload.get("representative")),
            "updated_at": now,
        }
        rows[idx] = record
        action = "party.update"
    else:
        # Distinct UUID guarantees identical names never auto-merge
        record = {
            "id": f"p-{uuid.uuid4().hex[:12]}",
            "version": 1,
            "kind": kind,
            "name": name,
            "identifier": _clean_line(payload.get("identifier"), 60),
            "capacity": _clean_line(payload.get("capacity"), 60),
            "address": _clean_line(payload.get("address"), 140),
            "members": members,
            "representative": _normalize_rep(payload.get("representative")),
            "updated_at": now,
        }
        rows.append(record)
        action = "party.create"

    engine.settings.set_json(REGISTRY_KEY, rows)
    engine.audit.append(actor, action, "party", record["id"], f"{kind}:{name}:v{record['version']}", "REQ-DATA-01")
    return {**record, "summary": format_summary(record)}


def delete_party(engine, party_id: str, actor: str = "local") -> None:
    rows = list_parties(engine)
    kept = [r for r in rows if r.get("id") != party_id]
    if len(kept) == len(rows):
        raise ValueError("سجل الطرف غير موجود")
    engine.settings.set_json(REGISTRY_KEY, kept)
    engine.audit.append(actor, "party.delete", "party", party_id, "deleted-from-registry-snapshots-preserved", "REQ-AUD-01")


def get_draft_bindings(engine, draft_id: int) -> dict[str, dict[str, Any]]:
    data = engine.settings.get_json(f"{BINDINGS_PREFIX}{int(draft_id)}", {})
    return data if isinstance(data, dict) else {}


def bind_party_to_variable(
    engine, depot_id: int, draft_id: int, party_id: str, var_name: str, role_label: str = "", actor: str = "local"
) -> dict[str, Any]:
    rows = list_parties(engine)
    party = next((r for r in rows if r.get("id") == party_id), None)
    if party is None:
        raise ValueError("اختر طرفًا صالحًا من السجل.")
    clean_var = str(var_name or "").strip()
    if not clean_var:
        raise ValueError("اختر متغيرًا لربطه بهذا الطرف.")

    summary = format_summary(party)
    snapshot = dict(party)
    binding = {
        "var_name": clean_var,
        "party_id": party["id"],
        "party_version": int(party.get("version") or 1),
        "kind": party["kind"],
        "role_label": _clean_line(role_label, 70) or party.get("capacity") or "طرف",
        "display_value": summary,
        "snapshot": snapshot,
        "bound_at": int(time.time()),
    }
    bindings = get_draft_bindings(engine, draft_id)
    bindings[clean_var] = binding
    # Store rich formatted summary as text so REVIEW gate accepts group/rep descriptions
    # while arabic_linguist still treats every variable in party_bindings as sensitive.
    engine.set_variable(depot_id, clean_var, summary, vtype="text", actor=actor)
    engine.settings.set_json(f"{BINDINGS_PREFIX}{int(draft_id)}", bindings)
    engine.audit.append(actor, "party.bind", "brouillon", draft_id, f"{clean_var}={party['id']}@v{binding['party_version']}", "REQ-DATA-01")
    return binding


def unbind_party(engine, draft_id: int, var_name: str, actor: str = "local") -> None:
    bindings = get_draft_bindings(engine, draft_id)
    if var_name in bindings:
        bindings.pop(var_name, None)
        engine.settings.set_json(f"{BINDINGS_PREFIX}{int(draft_id)}", bindings)
        engine.audit.append(actor, "party.unbind", "brouillon", draft_id, var_name, "REQ-AUD-01")
