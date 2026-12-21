"""Depot, party registry, document attachments, and intake followup domain service."""
from __future__ import annotations

from datetime import date
import pathlib
from typing import Any

from .. import lifecycle
from ..db import sha256_hex, utcnow
from ..persons import Person, from_row
from .common import (
    FOLLOWUP_KINDS,
    FOLLOWUP_OUTCOMES,
    EngineError,
    _mime_of,
)


class DepotServiceMixin:
    # ------------------------------------------------------------------ types
    def type_labels(self) -> list[str]:
        return [t["label_ar"] for t in self.types.all()]

    def create_type(self, label: str, group_code: str = "") -> int:
        return self.types.ensure(label, group_code)

    DOCS_POLICY_PREFIX = "docs.enforce_type."

    def add_required_document(self, type_label: str, label: str, mandatory: bool = True) -> None:
        type_row = self.types.by_label(type_label)
        if not type_row:
            raise EngineError(f"نوع العقد غير موجود: {type_label}")
        self.docs_required.create(
            type_acte_id=type_row["id"],
            label=label,
            mandatory=1 if mandatory else 0,
            position=self.docs_required.count(),
        )

    def type_docs_enforced(self, type_acte_id: int | None) -> bool:
        if not type_acte_id:
            return False
        return self.settings.get(f"{self.DOCS_POLICY_PREFIX}{int(type_acte_id)}", "0") == "1"

    def docs_policy_list(self) -> list[dict]:
        rows: list[dict] = []
        for item in self.types.all():
            tid = int(item["id"])
            rows.append({
                "type_id": tid,
                "type_label": item["label_ar"],
                "group_code": item.get("group_code") or "",
                "enforce_before_index": self.type_docs_enforced(tid),
                "required_docs": self.docs_required.for_type(tid),
            })
        return rows

    def set_type_docs_policy(
        self, type_label: str, enforce_before_index: bool, actor: str = "local"
    ) -> list[dict]:
        self._require("deposit.edit")
        type_row = self.types.by_label(type_label)
        if not type_row:
            raise EngineError(f"نوع العقد غير موجود: {type_label}")
        flag = "1" if enforce_before_index else "0"
        self.settings.set(f"{self.DOCS_POLICY_PREFIX}{int(type_row['id'])}", flag)
        self.audit.append(
            actor,
            "docs.policy",
            "type_acte",
            type_row["id"],
            f"type={type_label} enforce_before_index={flag}",
            "REQ-VAL-01",
        )
        return self.docs_policy_list()

    def save_required_document(
        self,
        type_label: str,
        label: str,
        mandatory: bool = True,
        doc_id: int | None = None,
        actor: str = "local",
    ) -> list[dict]:
        self._require("deposit.edit")
        type_row = self.types.by_label(type_label)
        if not type_row:
            raise EngineError(f"نوع العقد غير موجود: {type_label}")
        clean_label = str(label or "").strip()
        if not clean_label:
            raise EngineError("اسم الوثيقة المطلوبة فارغ")
        if doc_id is not None:
            existing = self.docs_required.get(int(doc_id))
            if not existing:
                raise EngineError("الوثيقة المطلوبة غير موجودة")
            self.docs_required.update(
                int(doc_id),
                type_acte_id=type_row["id"],
                label=clean_label,
                mandatory=1 if mandatory else 0,
            )
            target_id = int(doc_id)
        else:
            target_id = self.docs_required.create(
                type_acte_id=type_row["id"],
                label=clean_label,
                mandatory=1 if mandatory else 0,
                position=self.docs_required.count(),
            )
        self.audit.append(
            actor,
            "docs.required.save",
            "doc_required",
            target_id,
            f"type={type_label} label={clean_label} mandatory={int(bool(mandatory))}",
            "REQ-VAL-01",
        )
        return self.docs_policy_list()

    def delete_required_document(self, doc_id: int, actor: str = "local") -> list[dict]:
        self._require("deposit.edit")
        existing = self.docs_required.get(int(doc_id))
        if not existing:
            raise EngineError("الوثيقة المطلوبة غير موجودة")
        self.docs_required.delete(int(doc_id))
        self.audit.append(
            actor,
            "docs.required.delete",
            "doc_required",
            int(doc_id),
            f"label={existing['label']}",
            "REQ-VAL-01",
        )
        return self.docs_policy_list()

    # --------------------------------------------------------------- persons
    def create_person(self, **fields: Any) -> int:
        fields.setdefault("created_at", utcnow())
        return self.db.insert("person", fields)

    def person(self, person_id: int) -> Person | None:
        row = self.db.query_one("SELECT * FROM person WHERE id=?", (person_id,))
        return from_row(dict(row)) if row else None

    def persons(self) -> list[dict]:
        return [
            dict(r)
            for r in self.db.query(
                "SELECT id, kind, first_name, last_name, legal_name FROM person ORDER BY id"
            )
        ]

    def find_person_by_full_name(self, name: str) -> Person | None:
        norm = " ".join((name or "").split())
        for row in self.db.query("SELECT * FROM person"):
            p = from_row(dict(row))
            full = f"{p.first_name} {p.last_name}".strip() or p.legal_name
            if full and full == norm:
                return p
        return None

    def person_by_name(self, first: str, last: str) -> Person | None:
        """البحث بالاسم: مطابقة بعد فكّ التشفير، لا `WHERE` على عمود مختوم."""
        if self.keyring.configured:
            for row in self.db.query("SELECT * FROM person ORDER BY id"):
                if str(row["first_name"]) == first and str(row["last_name"]) == last:
                    return from_row(dict(row))
            return None
        row = self.db.query_one(
            "SELECT * FROM person WHERE first_name=? AND last_name=?", (first, last)
        )
        return from_row(dict(row)) if row else None

    # --------------------------------------------------------------- deposits
    def create_depot(
        self,
        party1: str,
        party2: str,
        type_label: str,
        declared_value: float = 0.0,
        received_at: str | None = None,
        actor: str = "local",
        phone1: str = "",
        phone2: str = "",
        note: str = "",
        priority: int = 0,
    ) -> int:
        self._require("deposit.create")
        type_row = self.types.by_label(type_label) or {"id": self.types.ensure(type_label)}
        year = int((received_at or date.today().isoformat())[:4])
        ref_no = self.depots.next_ref(year)
        depot_id = self.depots.create(
            ref_no=ref_no,
            year=year,
            received_at=received_at or date.today().isoformat(),
            party1=party1.strip(),
            party2=party2.strip(),
            phone1=phone1,
            phone2=phone2,
            type_acte_id=type_row["id"],
            declared_value=float(declared_value),
            priority=priority,
            note=note,
            complete=0,
            state=lifecycle.DEPOSIT,
            created_at=utcnow(),
        )
        for doc in self.docs_required.for_type(type_row["id"]):
            self.depot_docs.create(
                depot_id=depot_id,
                label=doc["label"],
                received=0,
                stored_uuid="",
            )
        self.audit.append(
            actor,
            "depot.create",
            "depot",
            depot_id,
            f"type={type_label} value={declared_value}",
            "REQ-STATE-01",
        )
        return depot_id

    def depot(self, depot_id: int) -> dict:
        row = self.depots.get(depot_id)
        if not row:
            raise EngineError(f"ملف الإيداع {depot_id} غير موجود")
        return row

    def mark_document(self, depot_id: int, label: str, received: bool = True) -> None:
        """يعلّم حالة الوثيقة فقط. لا تُسقِط هذه العلامة عُبور البوابة: البوابة تشترط
        مرفقًا فعليًا بـsha256 (انظر attach_document / missing_documents)."""
        row = self.depot_docs.find_one("depot_id=? AND label=?", (depot_id, label))
        if row is None:
            self.depot_docs.create(
                depot_id=depot_id,
                label=label,
                received=1 if received else 0,
                stored_uuid="",
            )
        else:
            self.depot_docs.update(row["id"], received=1 if received else 0)
        self.audit.append(
            "local",
            "depot.document",
            "depot",
            depot_id,
            f"{label}:{'ok' if received else 'missing'}",
            "REQ-VAL-01",
        )

    def missing_documents(self, depot_id: int) -> list[str]:
        """الوثيقة تُعدّ موجودة فقط إذا كان لها **ملف مرفق** ببصمة، لا مجرد علامة."""
        depot = self.depot(depot_id)
        required = self.docs_required.for_type(depot["type_acte_id"])
        attached = {
            d["label"]
            for d in self.depot_docs.for_depot(depot_id)
            if d["stored_uuid"] and d["sha256"]
        }
        return [
            r["label"]
            for r in required
            if r["mandatory"] and r["label"] not in attached
        ]

    def docs_completeness(self, depot_id: int) -> dict:
        """حالة اكتمال ملف الوثائق: اختياري افتراضيًا، وإلزامي قبل الفهرسة إذا فُعّل لنوع العقد."""
        depot = self.depot(depot_id)
        docs = self.depot_docs.for_depot(depot_id)
        attached = [d for d in docs if d.get("stored_uuid") and d.get("sha256")]
        expected = self.docs_required.for_type(depot["type_acte_id"])
        missing = self.missing_documents(depot_id)
        enforced = self.type_docs_enforced(depot["type_acte_id"])
        user_confirmed = bool(depot.get("complete"))
        if user_confirmed:
            status = "user_confirmed"
            label = "الملف مستكمل حسب تأكيد المستخدم"
        elif attached:
            status = "has_attachments"
            label = "توجد وثائق مرفقة"
        else:
            status = "none"
            label = "لا توجد وثائق مرفقة"
        return {
            "status": status,
            "label": label,
            "user_confirmed": user_confirmed,
            "attached_count": len(attached),
            "total_expected": len(expected),
            "docs_enforced": enforced,
            "missing_documents": missing,
            "blocking": bool(enforced and missing),
        }

    def confirm_docs_complete(
        self, depot_id: int, complete: bool = True, actor: str = "local"
    ) -> dict:
        """تأكيد أو إلغاء تأكيد اكتمال الوثائق كمؤشر معلوماتي فقط (لا يغيّر المرحلة)."""
        self._require("deposit.edit")
        self.depot(depot_id)
        flag = 1 if complete else 0
        self.depots.update(depot_id, complete=flag)
        self.audit.append(
            actor,
            "docs.completeness",
            "depot",
            depot_id,
            f"user_confirmed={flag}",
            "REQ-VAL-01",
        )
        return self.docs_completeness(depot_id)

    def depot_view(self, depot_id: int) -> dict:
        depot = self.depot(depot_id)
        type_row = self.types.get(depot["type_acte_id"]) or {}
        acte = self.actes.by_depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        signing = self.resolve_signing_date(depot_id)
        working_copy = self.working_copy_status(depot_id)
        view = {
            "depot": depot,
            "type": type_row,
            "acte": acte,
            "draft": draft,
            "is_approved": bool(depot.get("is_approved")),
            "approved_at": depot.get("approved_at") or "",
            "is_indexed": bool(depot.get("is_indexed")),
            "indexed_at": depot.get("indexed_at") or "",
            "signing": signing,
            "signing_dates": signing["dates"],
            "signing_date_rule": signing["rule"],
            "resolved_signing_date": signing["date"],
            "working_copy": working_copy,
            "documents": self.depot_docs.for_depot(depot_id),
            "missing_documents": self.missing_documents(depot_id),
            "docs_completeness": self.docs_completeness(depot_id),
            "attestation": self.attestations.by_depot(depot_id),
            "files": self.files.for_depot(depot_id),
            "integrations": self.integrations.for_acte(acte["id"]) if acte else [],
            "deliveries": self.deliveries.for_acte(acte["id"]) if acte else [],
            "archives": self.archives.for_acte(acte["id"]) if acte else [],
            "state_label": lifecycle.LABELS_AR.get(depot["state"], depot["state"]),
            "variables": [],
            "clauses": [],
            "warnings": [],
            "excluded": [],
        }
        if draft:
            brouillon = self.brouillon_view(depot_id)
            view.update({
                "variables": brouillon["variables"],
                "clauses": brouillon["clauses"],
                "warnings": brouillon["warnings"],
                "excluded": brouillon["excluded"],
            })
        return view

    # ------------------------------------------------------------------ attachments
    ALLOWED_DOC_MIME = {"application/pdf", "image/jpeg", "image/png"}

    def attach_document(
        self,
        depot_id: int,
        label: str,
        filename: str,
        payload: bytes,
        mime: str = "",
        actor: str = "local",
    ) -> dict:
        """إرفاق الوثيقة الأصلية فعليًا: تُخزَّن مشفّرة ببصمتها وتُربط بالإيداع."""
        self._require("draft.edit")
        if not payload:
            raise EngineError("ملف فارغ")
        mime = mime or _mime_of(filename, payload)
        if mime not in self.ALLOWED_DOC_MIME:
            raise EngineError("صيغة غير مسموحة: يُقبل PDF أو JPG أو PNG فقط")
        stored = self.vault.store(payload, "docs")
        row = self.depot_docs.find_one("depot_id=? AND label=?", (depot_id, label))
        fields = {
            "received": 1,
            "stored_uuid": stored.uuid,
            "sha256": stored.sha256,
            "bytes": stored.bytes,
            "mime": mime,
            "original_name": pathlib.Path(filename).name,
            "attached_at": utcnow(),
        }
        if row is None:
            self.depot_docs.create(depot_id=depot_id, label=label, **fields)
        else:
            self.depot_docs.update(row["id"], **fields)
        self.audit.append(
            actor,
            "docs.attach",
            "depot",
            depot_id,
            f"{label} sha256={stored.sha256[:16]}… bytes={stored.bytes}",
            "REQ-VAL-01",
        )
        return {
            "label": label,
            "uuid": stored.uuid,
            "sha256": stored.sha256,
            "bytes": stored.bytes,
            "mime": mime,
        }

    def detach_document(self, depot_id: int, label: str) -> None:
        self._require("draft.edit")
        row = self.depot_docs.find_one("depot_id=? AND label=?", (depot_id, label))
        if row is None:
            return
        self.depot_docs.update(
            row["id"],
            received=0,
            stored_uuid="",
            sha256="",
            bytes=0,
            mime="",
            original_name="",
            attached_at="",
        )
        self.audit.append("local", "docs.detach", "depot", depot_id, label, "REQ-VAL-01")

    def document_bytes(self, depot_document_id: int) -> bytes:
        row = self.depot_docs.get(depot_document_id)
        if not row or not row["stored_uuid"]:
            raise EngineError("لا يوجد مرفق لهذا السطر")
        return self.vault.read(f"docs/{row['stored_uuid'][:2]}/{row['stored_uuid']}.docs")

    def verify_attachments(self, depot_id: int) -> dict:
        """تحقّق أن كل مرفق موجود على القرص وبصمته مطابقة (كشف تلاعب/تلف)."""
        rows = [d for d in self.depot_docs.for_depot(depot_id) if d["stored_uuid"]]
        checked, bad = 0, []
        for row in rows:
            rel = f"docs/{row['stored_uuid'][:2]}/{row['stored_uuid']}.docs"
            try:
                payload = self.vault.read(rel)
            except Exception:  # noqa: BLE001
                bad.append({"label": row["label"], "reason": "missing-or-locked"})
                continue
            checked += 1
            if row["sha256"] and sha256_hex(payload) != row["sha256"]:
                bad.append({"label": row["label"], "reason": "hash-mismatch"})
        return {"checked": checked, "bad": bad, "ok": not bad}

    # ====================================================================== #
    # مكتب الاستقبال: متابعة الملفات والنواقص (مرحلة المنتج 1)
    # ====================================================================== #
    def search_depots(
        self,
        query: str = "",
        state: str | None = None,
        only_missing: bool = False,
        limit: int = 500,
    ) -> list[dict]:
        """بحث في الملفات بعد فكّ التشفير (الأسماء مشفّرة في القاعدة)."""
        needle = (query or "").strip().lower()
        rows: list[dict] = []
        for depot in self.depots.all(order="received_at DESC, id DESC"):
            if state and depot["state"] != state:
                continue
            missing = self.missing_documents(depot["id"])
            if only_missing and not missing:
                continue
            haystack = " ".join(
                str(depot.get(key) or "")
                for key in ("ref_no", "party1", "party2", "note", "received_at")
            )
            acte = self.actes.by_depot(depot["id"])
            if acte:
                haystack += f" {acte['repertoire']} {acte['num']} {acte['year']}"
            if needle and needle not in haystack.lower():
                continue
            rows.append({
                **depot,
                "missing": missing,
                "missing_count": len(missing),
                "docs_completeness": self.docs_completeness(depot["id"]),
                "acte": acte,
            })
            if len(rows) >= limit:
                break
        return rows

    def followup_settings(self) -> dict:
        """حدّ التأخر ومهلة التذكير والقناة الافتراضية — مصدرها الإعدادات."""
        from .common import DEFAULT_REMINDER_DAYS, DEFAULT_STALE_DAYS

        def _int(key: str, default: int, low: int, high: int) -> int:
            raw = self.settings.get(key, str(default)) or str(default)
            try:
                value = int(raw)
            except ValueError:
                value = default
            return max(low, min(high, value))

        return {
            "stale_days": _int("followup.stale_days", DEFAULT_STALE_DAYS, 1, 365),
            "reminder_days": _int("followup.reminder_days", DEFAULT_REMINDER_DAYS, 1, 365),
            "channel": (self.settings.get("followup.channel", "هاتف") or "هاتف"),
        }

    def set_followup_settings(
        self,
        stale_days: int | None = None,
        reminder_days: int | None = None,
        channel: str | None = None,
    ) -> dict:
        """يضبط سياسة المتابعة. القيم تُقصَر إلى 1..365 بدل قبول أي رقم."""
        actor = self._require("deposit.edit")
        if stale_days is not None:
            if not 1 <= int(stale_days) <= 365:
                raise EngineError("حدّ التأخر يجب أن يكون بين 1 و365 يومًا")
            self.settings.set("followup.stale_days", str(int(stale_days)))
        if reminder_days is not None:
            if not 1 <= int(reminder_days) <= 365:
                raise EngineError("مهلة التذكير يجب أن تكون بين 1 و365 يومًا")
            self.settings.set("followup.reminder_days", str(int(reminder_days)))
        if channel is not None:
            self.settings.set("followup.channel", str(channel).strip()[:40])
        self.audit.append(
            actor.username,
            "followup.settings",
            "system",
            0,
            f"stale={stale_days} reminder={reminder_days} channel={channel}",
            "REQ-LOC-01",
        )
        return self.followup_settings()

    def log_followup(
        self,
        depot_id: int,
        kind: str = "call",
        contact: str = "",
        outcome: str = "",
        note: str = "",
        next_action_at: str = "",
        channel: str = "",
        actor: str | None = None,
    ) -> int:
        """يسجّل محاولة اتصال/إشعار. السجل إضافة فقط: لا تعديل ولا حذف بعده."""
        who = self._require("deposit.create")
        self.depot(depot_id)
        kind = (kind or "note").strip()
        if kind not in FOLLOWUP_KINDS:
            raise EngineError(f"نوع متابعة غير معروف: {kind}")
        outcome = (outcome or "").strip()
        if outcome and outcome not in FOLLOWUP_OUTCOMES:
            raise EngineError(f"نتيجة متابعة غير معروفة: {outcome}")
        if next_action_at:
            try:
                date.fromisoformat(next_action_at[:10])
            except ValueError as exc:
                raise EngineError("موعد المتابعة يجب أن يكون بصيغة YYYY-MM-DD") from exc
        missing = self.missing_documents(depot_id)
        followup_id = self.followups.create(
            depot_id=depot_id,
            kind=kind,
            channel=(channel or self.followup_settings()["channel"]),
            contact=contact.strip()[:120],
            outcome=outcome,
            note=note.strip()[:2000],
            next_action_at=(next_action_at or "")[:10],
            missing_count=len(missing),
            actor=actor or who.username,
            created_at=utcnow(),
        )
        self.audit.append(
            who.username,
            "followup.log",
            "depot",
            depot_id,
            f"{kind}/{outcome or '-'} missing={len(missing)}",
            "REQ-LOC-01",
        )
        self.events.append({
            "event": "followup.log",
            "depot_id": depot_id,
            "kind": kind,
            "outcome": outcome,
        })
        return followup_id

    def followup_history(self, depot_id: int) -> list[dict]:
        return self.followups.for_depot(depot_id)

    def last_followup(self, depot_id: int) -> dict | None:
        return self.followups.last_for_depot(depot_id)

    def reminders(self, as_of: str | None = None) -> dict:
        """تذكيرات النواقص المستحقة اليوم."""
        today = date.fromisoformat(as_of[:10]) if as_of else date.today()
        policy = self.followup_settings()
        rows: list[dict] = []
        for row in self.reception_overview()["waiting"]:
            if not row["missing_count"]:
                continue
            last = self.followups.last_for_depot(row["depot_id"])
            last_at = (last or {}).get("created_at", "")
            days_since = None
            if last_at:
                try:
                    days_since = (today - date.fromisoformat(last_at[:10])).days
                except ValueError:
                    days_since = None
            next_at = (last or {}).get("next_action_at", "")
            reasons: list[str] = []
            due_at = ""
            if next_at and next_at[:10] <= today.isoformat():
                reasons.append("موعد متابعة محدَّد حان")
                due_at = next_at[:10]
            if last_at:
                if days_since is None or days_since >= policy["reminder_days"]:
                    reasons.append(f"مضى {days_since} يومًا على آخر متابعة")
            elif row["days_waiting"] >= policy["reminder_days"]:
                reasons.append(f"لا متابعة مسجّلة منذ {row['days_waiting']} يومًا")
            if not reasons:
                continue
            rows.append({
                **row,
                "last_followup": last,
                "days_since_followup": days_since,
                "reasons": reasons,
                "due_at": due_at,
                "priority": len(row["missing"]) * 10 + row["days_waiting"],
            })
        rows.sort(key=lambda item: (-item["priority"], item["ref_no"]))
        return {
            "as_of": today.isoformat(),
            "policy": policy,
            "due": rows,
            "count": len(rows),
            "never_contacted": sum(1 for row in rows if not row["last_followup"]),
        }

    def reception_overview(self, stale_days: int | None = None) -> dict:
        """لوحة الاستقبال: ما ينتظر عملًا اليوم، مرتّبًا بالأكثر نقصًا ثم الأقدم."""
        if stale_days is None:
            stale_days = self.followup_settings()["stale_days"]
        today = date.today()
        waiting: list[dict] = []
        by_state: dict[str, int] = {}
        for depot in self.depots.all():
            by_state[depot["state"]] = by_state.get(depot["state"], 0) + 1
            if depot["state"] not in (lifecycle.DEPOSIT, lifecycle.READY, lifecycle.DRAFTED):
                continue
            missing = self.missing_documents(depot["id"])
            received = str(depot.get("received_at") or "")
            try:
                age = (today - date.fromisoformat(received[:10])).days
            except ValueError:
                age = 0
            waiting.append({
                "depot_id": depot["id"],
                "ref_no": depot["ref_no"],
                "party1": depot["party1"],
                "party2": depot["party2"],
                "received_at": received,
                "state": depot["state"],
                "missing": missing,
                "missing_count": len(missing),
                "days_waiting": age,
                "stale": age >= stale_days and bool(missing),
                "last_followup": self.followups.last_for_depot(depot["id"]),
            })
        waiting.sort(key=lambda row: (-row["missing_count"], -row["days_waiting"]))
        return {
            "by_state": by_state,
            "waiting": waiting,
            "stale_days": stale_days,
            "total": len(waiting),
            "with_missing": sum(1 for row in waiting if row["missing_count"]),
            "stale": sum(1 for row in waiting if row["stale"]),
        }
