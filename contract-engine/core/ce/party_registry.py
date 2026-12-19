"""Unified Party & Representation Registry backed by contract-engine's native `person` table.

Aligns directly with REQ-VAR-01 & REQ-SEC-11 (PII_COLUMNS):
  - Every individual (`kind='natural'`) and legal entity / group (`kind='legal'`)
    is stored as a real row in SQLite `person`, covered by encryption & `pii_inventory()`.
  - Group partner breakdowns (`members`) and legal representative metadata are
    linked by `person.id` (never merging identical names — each entry gets a
    unique integer `person.id`).
  - Binding a party to a draft variable stores an immutable snapshot inside the
    draft, so later registry edits/deletions never rewrite existing contracts.
"""
from __future__ import annotations

import time
from typing import Any

LEGACY_REGISTRY_KEY = "parties.registry"
EXT_KEY_PREFIX = "parties.ext."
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


def _ext_key(person_id: int) -> str:
    return f"{EXT_KEY_PREFIX}{int(person_id)}"


def _load_ext(engine, person_id: int) -> dict[str, Any]:
    data = engine.settings.get_json(_ext_key(person_id), {})
    return data if isinstance(data, dict) else {}


def _save_ext(engine, person_id: int, ext: dict[str, Any]) -> None:
    engine.settings.set_json(_ext_key(person_id), ext)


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


def _row_to_party(engine, row: dict[str, Any]) -> dict[str, Any]:
    pid = int(row["id"])
    ext = _load_ext(engine, pid)
    db_kind = str(row.get("kind") or "natural")
    if db_kind == "natural":
        kind = "individual"
        name = f"{row.get('first_name') or ''} {row.get('last_name') or ''}".strip()
        identifier = str(row.get("id_number") or "")
        address = str(row.get("address") or "")
        capacity = str(ext.get("capacity") or row.get("job") or "")
    else:
        is_group = ext.get("party_kind") == "group" or row.get("legal_form") == "مجموعة / شركاء"
        kind = "group" if is_group else "entity"
        name = str(row.get("legal_name") or "")
        identifier = str(row.get("rc_number") or row.get("nif") or "")
        address = str(row.get("legal_address") or "")
        capacity = str(ext.get("capacity") or row.get("legal_form") or "")
    rec = {
        "id": str(pid),
        "person_id": pid,
        "version": int(ext.get("version") or 1),
        "kind": kind,
        "name": name,
        "identifier": identifier,
        "capacity": capacity,
        "address": address,
        "members": ext.get("members") if kind == "group" else [],
        "representative": ext.get("representative"),
        "storage": "person",
        "updated_at": int(ext.get("updated_at") or 0),
    }
    if not isinstance(rec["members"], list):
        rec["members"] = []
    rec["summary"] = format_summary(rec)
    return rec


def _migrate_legacy_if_needed(engine) -> None:
    legacy = engine.settings.get_json(LEGACY_REGISTRY_KEY, None)
    if not isinstance(legacy, list) or not legacy:
        return
    for item in legacy:
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            try:
                save_party(engine, item, actor="migration")
            except ValueError:
                continue
    engine.settings.set_json(LEGACY_REGISTRY_KEY, [])


def list_parties(engine) -> list[dict[str, Any]]:
    _migrate_legacy_if_needed(engine)
    rows = [dict(r) for r in engine.db.query("SELECT * FROM person ORDER BY id DESC")]
    return [_row_to_party(engine, r) for r in rows]


def _resolve_person_id(party_id: str | int | None) -> int | None:
    if party_id in (None, ""):
        return None
    s = str(party_id).strip()
    if s.startswith("p-"):
        return None
    return int(s)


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

    identifier = _clean_line(payload.get("identifier"), 60)
    capacity = _clean_line(payload.get("capacity"), 60)
    address = _clean_line(payload.get("address"), 140)
    rep = _normalize_rep(payload.get("representative"))
    now = int(time.time())

    if kind == "individual":
        db_fields = {
            "kind": "natural",
            "first_name": name,
            "last_name": "",
            "id_number": identifier,
            "address": address,
            "job": capacity,
        }
    else:
        db_fields = {
            "kind": "legal",
            "legal_name": name,
            "legal_form": "مجموعة / شركاء" if kind == "group" else (capacity or "شخص معنوي"),
            "rc_number": identifier,
            "legal_address": address,
        }

    pid = _resolve_person_id(party_id)
    if pid is not None:
        existing = engine.db.query_one("SELECT * FROM person WHERE id=?", (pid,))
        if not existing:
            raise ValueError("سجل الطرف غير موجود")
        old_ext = _load_ext(engine, pid)
        engine.db.update("person", "id", pid, db_fields)
        version = int(old_ext.get("version") or 1) + 1
        _save_ext(
            engine,
            pid,
            {
                "version": version,
                "party_kind": kind,
                "capacity": capacity,
                "members": members,
                "representative": rep,
                "updated_at": now,
            },
        )
        action = "party.update"
    else:
        # Always insert a brand-new `person` row — identical names NEVER auto-merge
        pid = int(engine.create_person(**db_fields))
        version = 1
        _save_ext(
            engine,
            pid,
            {
                "version": version,
                "party_kind": kind,
                "capacity": capacity,
                "members": members,
                "representative": rep,
                "updated_at": now,
            },
        )
        action = "party.create"

    row = dict(engine.db.query_one("SELECT * FROM person WHERE id=?", (pid,)))
    engine.audit.append(actor, action, "person", pid, f"{kind}:{name}:v{version}", "REQ-VAR-01")
    return _row_to_party(engine, row)


def delete_party(engine, party_id: str, actor: str = "local") -> None:
    pid = _resolve_person_id(party_id)
    if pid is None:
        raise ValueError("سجل الطرف غير موجود")
    existing = engine.db.query_one("SELECT id FROM person WHERE id=?", (pid,))
    if not existing:
        raise ValueError("سجل الطرف غير موجود")
    engine.db.execute("DELETE FROM person WHERE id=?", (pid,))
    engine.settings.set_json(_ext_key(pid), {})
    engine.audit.append(actor, "party.delete", "person", pid, "deleted-snapshots-preserved", "REQ-AUD-01")


def get_draft_bindings(engine, draft_id: int) -> dict[str, dict[str, Any]]:
    data = engine.settings.get_json(f"{BINDINGS_PREFIX}{int(draft_id)}", {})
    return data if isinstance(data, dict) else {}


def bind_party_to_variable(
    engine, depot_id: int, draft_id: int, party_id: str, var_name: str, role_label: str = "", actor: str = "local"
) -> dict[str, Any]:
    pid = _resolve_person_id(party_id)
    row = engine.db.query_one("SELECT * FROM person WHERE id=?", (pid,)) if pid is not None else None
    if not row:
        raise ValueError("اختر طرفًا صالحًا من السجل.")
    party = _row_to_party(engine, dict(row))
    clean_var = str(var_name or "").strip()
    if not clean_var:
        raise ValueError("اختر متغيرًا لربطه بهذا الطرف.")

    summary = party["summary"]
    binding = {
        "var_name": clean_var,
        "party_id": party["id"],
        "person_id": party["person_id"],
        "party_version": int(party.get("version") or 1),
        "kind": party["kind"],
        "role_label": _clean_line(role_label, 70) or party.get("capacity") or "طرف",
        "display_value": summary,
        "snapshot": dict(party),
        "bound_at": int(time.time()),
    }
    bindings = get_draft_bindings(engine, draft_id)
    bindings[clean_var] = binding
    # Rich summaries (groups, IDs, representatives) pass strict REVIEW as text,
    # while arabic_linguist still treats every variable in party_bindings as sensitive.
    engine.set_variable(depot_id, clean_var, summary, vtype="text", actor=actor)
    engine.settings.set_json(f"{BINDINGS_PREFIX}{int(draft_id)}", bindings)
    engine.audit.append(
        actor,
        "party.bind",
        "brouillon",
        draft_id,
        f"{clean_var}=person#{party['person_id']}@v{binding['party_version']}",
        "REQ-DATA-01",
    )
    return binding


def unbind_party(engine, draft_id: int, var_name: str, actor: str = "local") -> None:
    bindings = get_draft_bindings(engine, draft_id)
    if var_name in bindings:
        bindings.pop(var_name, None)
        engine.settings.set_json(f"{BINDINGS_PREFIX}{int(draft_id)}", bindings)
        engine.audit.append(actor, "party.unbind", "brouillon", draft_id, var_name, "REQ-AUD-01")
