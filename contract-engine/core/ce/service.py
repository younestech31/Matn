"""Service facade — the only entry point used by the UI, the CLI and the tests.

The UI never touches repositories, SQL or the engine directly: it calls
``Engine`` methods, which in turn orchestrate gates, rendering, storage and the
audit trail. This is what keeps the core independent from the desktop framework
(ADR-001).
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import re
import shutil
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Iterable

from . import (approval, authoring, crypto, library, letters, lifecycle, numbering, receipt_pdf, tokens,
               receipt, security)
from .ai import Assistant
from . import db as db_module
from .db import Database, app_data_dir, sha256_hex, utcnow
from .docx_engine import (MergeContext, RenderReport, normalize_template, render,
                          template_token_stream, template_tokens)
from .crypto import CryptoError
from .export import Vault, docx_text, generated_name_is_opaque, safe_human_name, to_pdf
from .lifecycle import Actor, GateResult
from .persons import Person, entity_tags, from_row
from .repos import (ArchiveSealRepo, NumberingHeadRepo, ActeRepo, ArchiveRepo, AttestationRepo, AuditRepo, BrouillonRepo,
                    BrouillonVariableRepo, ClauseRepo, DeliveryRepo, DepotDocumentRepo,
                    DepotRepo, DocRequiredRepo, FollowupRepo, GeneratedFileRepo,
                    IntegrationRepo,
                    ModeleRepo, OfficeRepo, RevisionRepo, RolePermissionRepo,
                    SettingsRepo, SigningDateRepo, TemplateRepo, TypeActeRepo, UserRepo)
from .tokens import MergeContext as _Ctx  # noqa: F401  (re-export for typing users)
from . import validation
from .validation import ValidationResult, validate_draft, validate_render

#: افتراضيات متابعة النواقص — قابلة للضبط من «الإعدادات» (تُخزَّن في settings)
DEFAULT_STALE_DAYS = 3          # بعدها يُعدّ الملف «متأخرًا»
DEFAULT_REMINDER_DAYS = 7       # بعدها يُستحق تذكير إن لم يقع اتصال
FOLLOWUP_KINDS = ("call", "sms", "letter", "visit", "note")
FOLLOWUP_OUTCOMES = ("answered", "no_answer", "promised", "sent", "other")
FOLLOWUP_LABELS_AR = {"call": "مكالمة هاتفية", "sms": "رسالة نصية", "letter": "إشعار مكتوب",
                      "visit": "حضور شخصي", "note": "ملاحظة"}
FOLLOWUP_OUTCOME_LABELS_AR = {"answered": "تمّ الرد", "no_answer": "لا رد",
                              "promised": "وعد بإحضار الوثائق", "sent": "أُرسل الإشعار",
                              "other": "غير ذلك"}

SIGNING_DATE_RULES = ("last", "first", "designated")
SIGNING_DATE_RULE_LABELS_AR = {
    "last": "آخر تاريخ إمضاء",
    "first": "أول تاريخ إمضاء",
    "designated": "التاريخ المعيّن (المحدَّد)",
}


#: الواجبات الثلاثة لهوية المكتب، بأسمائها العربية (لا رموز في وجه الموظّف).
IDENTITY_REQUIRED = ("name_ar", "addr_ar", "wilaya")
IDENTITY_LABELS = {
    "name_ar": "اسم المكتب بالعربية", "addr_ar": "العنوان", "wilaya": "الولاية",
    "name_fr": "الاسم بالفرنسية", "addr_fr": "العنوان بالفرنسية",
    "baladia": "البلدية", "tasjil_office": "المحافظة العقارية",
    "tel": "الهاتف", "fax": "الفاكس", "mail": "البريد الإلكتروني",
}


class EngineError(RuntimeError):
    pass


#: ملف PDF وهمي صغير يُستخدم للمرفقات التجريبية (بيانات اختبار فقط)
DEMO_PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n"
            b"%%EOF\n")


class Engine:
    def __init__(self, data_dir: pathlib.Path | str | None = None,
                 source_dir: pathlib.Path | str | None = None,
                 auto_vault: bool = False) -> None:
        self.data_dir = pathlib.Path(data_dir) if data_dir else app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.source_dir = pathlib.Path(source_dir) if source_dir else (
            pathlib.Path(__file__).resolve().parents[2] / "assets" / "templates" / "source")
        self.lib_dir = self.data_dir / "library"
        new_office = not any(self.data_dir.iterdir())
        self.db = Database(self.data_dir / "engine.db")

        self.keyring = crypto.Keyring(SettingsRepo(self.db))
        self.db.keyring = self.keyring
        self.vault = Vault(self.data_dir / "vault", keyring=self.keyring)
        self._actor: Actor | None = None
        self.events: list[dict] = []
        self.office = OfficeRepo(self.db)
        self.settings = SettingsRepo(self.db)
        self.auto_vault_status = "not_configured"
        auto_id = self.settings.get("security.auto_vault.id")
        auto_state = self.settings.get("security.auto_vault.state")
        if auto_id and auto_state == "pending":
            raise EngineError("إعداد تشفير المكتب لم يكتمل؛ البيانات لم تُحذف. تواصل مع الدعم قبل المتابعة")
        if auto_id and self.keyring.configured:
            from . import system_secrets
            try:
                self.keyring.unlock(system_secrets.load(auto_id))
                self.auto_vault_status = "active"
            except (system_secrets.SecretStoreUnavailable, crypto.CryptoError):
                # Never fall back to plaintext after encryption was configured.
                self.auto_vault_status = "locked"
        self.users = UserRepo(self.db)
        self.roles = RolePermissionRepo(self.db)
        self.types = TypeActeRepo(self.db)
        self.docs_required = DocRequiredRepo(self.db)
        self.depots = DepotRepo(self.db)
        self.depot_docs = DepotDocumentRepo(self.db)
        self.followups = FollowupRepo(self.db)
        self.signing_dates_repo = SigningDateRepo(self.db)
        self.actes = ActeRepo(self.db)
        self.modeles = ModeleRepo(self.db)
        self.clauses = ClauseRepo(self.db)
        self.brouillons = BrouillonRepo(self.db)
        self.variables = BrouillonVariableRepo(self.db)
        self.revisions = RevisionRepo(self.db)
        self.attestations = AttestationRepo(self.db)
        self.files = GeneratedFileRepo(self.db)
        self.integrations = IntegrationRepo(self.db)
        self.deliveries = DeliveryRepo(self.db)
        self.archives = ArchiveRepo(self.db)
        self.archive_seals = ArchiveSealRepo(self.db)
        self.numbering_heads = NumberingHeadRepo(self.db)
        self.templates = TemplateRepo(self.db)
        self.audit = AuditRepo(self.db)
        self.assistant = Assistant(self.settings, self.audit)

        if not self.locked:
            self.seed_baseline()
        if auto_vault and new_office and not self.keyring.configured:
            self._setup_auto_vault()
        elif auto_vault and not self.keyring.configured:
            self.auto_vault_status = "unavailable"

    def _setup_auto_vault(self) -> None:
        """Initialize a new office only; never migrate existing user data implicitly."""
        import secrets
        from . import system_secrets
        if not crypto.HAVE_AESGCM:
            self.auto_vault_status = "unavailable"
            return
        account = system_secrets.new_id()
        recovery = secrets.token_urlsafe(32)
        try:
            system_secrets.store(account, recovery)
        except system_secrets.SecretStoreUnavailable:
            self.auto_vault_status = "unavailable"
            return
        # Persist the account before any encryption, so interruptions can never
        # silently replace a key or cause encrypted data to be treated as plain.
        self.settings.set("security.auto_vault.id", account)
        self.settings.set("security.auto_vault.state", "pending")
        try:
            self.setup_encryption(recovery)
            self.settings.set("security.auto_vault.recovery_pending", "1")
            self.settings.set("security.auto_vault.state", "active")
        except Exception as exc:
            raise EngineError("تعذّر إكمال إعداد التشفير التلقائي؛ البيانات لم تُحذف. لا تعِد التهيئة قبل فحص الحالة") from exc
        self.auto_vault_status = "active"

    # ------------------------------------------------------------------ setup
    def seed_baseline(self) -> None:
        """Idempotent baseline: office row + default document checklists."""
        self.office.get_office()
        if self.settings.get("followup.stale_days") is None:
            self.settings.set("followup.stale_days", str(DEFAULT_STALE_DAYS))
        if self.settings.get("followup.reminder_days") is None:
            self.settings.set("followup.reminder_days", str(DEFAULT_REMINDER_DAYS))
        if self.settings.get("followup.channel") is None:
            self.settings.set("followup.channel", "هاتف")
        if self.settings.get("signing.date_rule") is None:
            self.settings.set("signing.date_rule", "last")
        if not self.types.all():
            for label, group in (("بيع عقار", "8"), ("إتمام بيع", "8"),
                                 ("إيجار سكني", "10>1"), ("إقرار بدين", "11"),
                                 ("وكالة خاصة", "8")):
                self.types.ensure(label, group)
        if self.docs_required.count() == 0:
            defaults = {
                "بيع عقار": ["شهادة ميلاد البائع", "بطاقة التعريف الوطنية للبائع",
                             "شهادة ميلاد المشتري", "بطاقة التعريف الوطنية للمشتري",
                             "عقد الملكية / الدفتر العقاري", "الشهادة السلبية"],
                "إتمام بيع": ["شهادة ميلاد البائع", "بطاقة التعريف الوطنية للبائع",
                              "وعد بالبيع"],
                "إيجار سكني": ["شهادة ميلاد المؤجر", "بطاقة التعريف الوطنية للمؤجر",
                               "شهادة ميلاد المستأجر", "بطاقة التعريف الوطنية للمستأجر"],
            }
            for type_label, docs in defaults.items():
                type_row = self.types.by_label(type_label)
                for position, doc in enumerate(docs):
                    self.docs_required.create(type_acte_id=type_row["id"], label=doc,
                                              mandatory=1, position=position)

    def actor(self, username: str | None = None) -> Actor:
        """الفاعل الحالي؛ لا يُفترض «owner» عندما تكون الأدوار مفعّلة."""
        if self._actor is not None:
            return self._actor
        if self.settings.users_enabled():
            raise EngineError("الأدوار مفعّلة: يجب تسجيل الدخول قبل أي عملية")
        return Actor(username=username or "local", role="owner", users_enabled=False)

    # ------------------------------------------------------------------ types
    def type_labels(self) -> list[str]:
        return [t["label_ar"] for t in self.types.all()]

    def create_type(self, label: str, group_code: str = "") -> int:
        return self.types.ensure(label, group_code)

    def add_required_document(self, type_label: str, label: str, mandatory: bool = True) -> None:
        type_row = self.types.by_label(type_label)
        self.docs_required.create(type_acte_id=type_row["id"], label=label,
                                  mandatory=1 if mandatory else 0, position=self.docs_required.count())

    # --------------------------------------------------------------- persons
    def create_person(self, **fields: Any) -> int:
        fields.setdefault("created_at", utcnow())
        return self.db.insert("person", fields)

    def person(self, person_id: int) -> Person | None:
        row = self.db.query_one("SELECT * FROM person WHERE id=?", (person_id,))
        return from_row(dict(row)) if row else None

    def persons(self) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT id, kind, first_name, last_name, legal_name FROM person ORDER BY id")]

    def find_person_by_full_name(self, name: str) -> Person | None:
        norm = " ".join((name or "").split())
        for row in self.db.query("SELECT * FROM person"):
            p = from_row(dict(row))
            full = f"{p.first_name} {p.last_name}".strip() or p.legal_name
            if full and full == norm:
                return p
        return None

    # --------------------------------------------------------------- deposits
    def create_depot(self, party1: str, party2: str, type_label: str,
                     declared_value: float = 0.0, received_at: str | None = None,
                     actor: str = "local", phone1: str = "", phone2: str = "",
                     note: str = "", priority: int = 0) -> int:
        self._require("deposit.create")
        type_row = self.types.by_label(type_label) or {"id": self.types.ensure(type_label)}
        year = int((received_at or date.today().isoformat())[:4])
        ref_no = self.depots.next_ref(year)
        depot_id = self.depots.create(
            ref_no=ref_no, year=year,
            received_at=received_at or date.today().isoformat(),
            party1=party1.strip(), party2=party2.strip(),
            phone1=phone1, phone2=phone2, type_acte_id=type_row["id"],
            declared_value=float(declared_value), priority=priority,
            note=note, complete=0, state=lifecycle.DEPOSIT, created_at=utcnow())
        for position, doc in enumerate(self.docs_required.for_type(type_row["id"])):
            self.depot_docs.create(depot_id=depot_id, label=doc["label"],
                                   received=0, stored_uuid="")
        self.audit.append(actor, "depot.create", "depot", depot_id,
                          f"type={type_label} value={declared_value}", "REQ-STATE-01")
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
            self.depot_docs.create(depot_id=depot_id, label=label,
                                   received=1 if received else 0, stored_uuid="")
        else:
            self.depot_docs.update(row["id"], received=1 if received else 0)
        self.audit.append("local", "depot.document", "depot", depot_id,
                          f"{label}:{'ok' if received else 'missing'}", "REQ-VAL-01")

    def missing_documents(self, depot_id: int) -> list[str]:
        """الوثيقة تُعدّ موجودة فقط إذا كان لها **ملف مرفق** ببصمة، لا مجرد علامة."""
        depot = self.depot(depot_id)
        required = self.docs_required.for_type(depot["type_acte_id"])
        attached = {d["label"] for d in self.depot_docs.for_depot(depot_id)
                    if d["stored_uuid"] and d["sha256"]}
        return [r["label"] for r in required
                if r["mandatory"] and r["label"] not in attached]

    def docs_completeness(self, depot_id: int) -> dict:
        """مؤشر معلوماتي فقط لاكتمال ملف الوثائق — لا يمنع أي انتقال في دورة الحياة."""
        depot = self.depot(depot_id)
        docs = self.depot_docs.for_depot(depot_id)
        attached = [d for d in docs if d.get("stored_uuid") and d.get("sha256")]
        expected = self.docs_required.for_type(depot["type_acte_id"])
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
            "blocking": False,
        }

    def confirm_docs_complete(self, depot_id: int, complete: bool = True,
                              actor: str = "local") -> dict:
        """تأكيد أو إلغاء تأكيد اكتمال الوثائق كمؤشر معلوماتي فقط (لا يغيّر المرحلة)."""
        self._require("deposit.edit")
        self.depot(depot_id)
        flag = 1 if complete else 0
        self.depots.update(depot_id, complete=flag)
        self.audit.append(actor, "docs.completeness", "depot", depot_id,
                          f"user_confirmed={flag}", "REQ-VAL-01")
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
            "variables": [], "clauses": [], "warnings": [], "excluded": [],
        }
        if draft:
            brouillon = self.brouillon_view(depot_id)
            view_extra = {"variables": brouillon["variables"],
                          "clauses": brouillon["clauses"],
                          "warnings": brouillon["warnings"],
                          "excluded": brouillon["excluded"]}
            view.update(view_extra)
        return view

    # ------------------------------------------------------- signing dates
    def signing_date_rule(self, depot_id: int | None = None) -> str:
        default_rule = (self.settings.get("signing.date_rule", "last") or "last").strip()
        if default_rule not in SIGNING_DATE_RULES:
            default_rule = "last"
        if depot_id is None:
            return default_rule
        depot = self.depot(depot_id)
        override = (depot.get("signing_date_rule") or "").strip()
        return override if override in SIGNING_DATE_RULES else default_rule

    def set_signing_date_rule(self, rule: str, depot_id: int | None = None,
                              actor: str = "local") -> dict:
        clean = (rule or "").strip()
        if depot_id is None:
            if clean not in SIGNING_DATE_RULES:
                raise EngineError(f"قاعدة تاريخ الإمضاء غير معروفة: {rule}")
            self.settings.set("signing.date_rule", clean)
            self.audit.append(actor, "signing.rule_default", "system", 0, clean, "REQ-DATA-01")
            return {"rule": clean, "label": SIGNING_DATE_RULE_LABELS_AR[clean]}
        if clean not in ("", *SIGNING_DATE_RULES):
            raise EngineError(f"قاعدة تاريخ الإمضاء غير معروفة: {rule}")
        self._require("draft.edit")
        draft = self.brouillons.by_depot(depot_id)
        if draft and draft["frozen"]:
            raise EngineError("المسوّدة مقفولة بعد الاعتماد — افتح إصدارًا جديدًا لتعديل قاعدة التاريخ")
        self.depots.set_signing_date_rule(depot_id, clean)
        resolved = self.resolve_signing_date(depot_id)
        self.depots.update(depot_id, signature_at=resolved["date"] or "")
        self.audit.append(actor, "signing.rule", "depot", depot_id,
                          resolved["rule"], "REQ-DATA-01")
        return resolved

    def signing_dates(self, depot_id: int) -> list[dict]:
        return self.signing_dates_repo.for_depot(depot_id)

    def set_signing_dates(self, depot_id: int, dates: list[dict],
                          rule: str | None = None, actor: str = "local") -> dict:
        """يضبط سلسلة تواريخ الإمضاء المرتّبة (1، 2، 3…) لملف الإيداع."""
        self._require("draft.edit")
        self.depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if draft and draft["frozen"]:
            raise EngineError("المسوّدة مقفولة بعد الاعتماد — افتح إصدارًا جديدًا لتعديل تواريخ الإمضاء")
        cleaned: list[dict] = []
        designated_seen = False
        for idx, item in enumerate(dates or [], start=1):
            raw_date = authoring.normalize_digits(str(item.get("signed_at") or "").strip())
            if not raw_date:
                raise EngineError(f"تاريخ الإمضاء #{idx} فارغ")
            parsed: date | None = None
            for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
                try:
                    parsed = datetime.strptime(raw_date[:10], fmt).date()
                    break
                except ValueError:
                    continue
            if parsed is None:
                raise EngineError(f"تاريخ الإمضاء #{idx} غير صالح: {raw_date}")
            is_des = bool(item.get("is_designated")) and not designated_seen
            if is_des:
                designated_seen = True
            cleaned.append({
                "seq": idx,
                "signed_at": parsed.isoformat(),
                "party_label": str(item.get("party_label") or "").strip()[:120],
                "note": str(item.get("note") or "").strip()[:300],
                "is_designated": 1 if is_des else 0,
            })
        if rule is not None:
            clean_rule = (rule or "").strip()
            if clean_rule not in ("", *SIGNING_DATE_RULES):
                raise EngineError(f"قاعدة تاريخ الإمضاء غير معروفة: {rule}")
            self.depots.set_signing_date_rule(depot_id, clean_rule)
        self.signing_dates_repo.replace_for_depot(depot_id, cleaned)
        resolved = self.resolve_signing_date(depot_id)
        self.depots.update(depot_id, signature_at=resolved["date"] or "")
        self.audit.append(actor, "signing.dates_set", "depot", depot_id,
                          f"count={len(cleaned)} rule={resolved['rule']} effective={resolved['date'] or '-'}",
                          "REQ-DATA-01")
        return resolved

    def resolve_signing_date(self, depot_id: int) -> dict:
        depot = self.depot(depot_id)
        dates = self.signing_dates_repo.for_depot(depot_id)
        default_rule = self.signing_date_rule(None)
        override_rule = (depot.get("signing_date_rule") or "").strip()
        rule = override_rule if override_rule in SIGNING_DATE_RULES else default_rule
        selected: dict | None = None
        missing_designated = False
        if dates:
            if rule == "first":
                selected = dates[0]
            elif rule == "designated":
                selected = next((d for d in dates if int(d.get("is_designated") or 0) == 1), None)
                if selected is None:
                    missing_designated = True
            else:
                selected = dates[-1]
        if selected is not None:
            return {
                "date": selected["signed_at"],
                "rule": rule,
                "rule_label": SIGNING_DATE_RULE_LABELS_AR.get(rule, rule),
                "office_default_rule": default_rule,
                "override_rule": override_rule,
                "source": "signing_date",
                "selected": selected,
                "dates": dates,
                "missing_designated": False,
            }
        acte = self.actes.by_depot(depot_id)
        if not missing_designated and acte and (acte.get("act_date") or "").strip():
            return {
                "date": str(acte["act_date"]),
                "rule": rule,
                "rule_label": SIGNING_DATE_RULE_LABELS_AR.get(rule, rule),
                "office_default_rule": default_rule,
                "override_rule": override_rule,
                "source": "acte",
                "selected": None,
                "dates": dates,
                "missing_designated": False,
            }
        return {
            "date": "",
            "rule": rule,
            "rule_label": SIGNING_DATE_RULE_LABELS_AR.get(rule, rule),
            "office_default_rule": default_rule,
            "override_rule": override_rule,
            "source": "",
            "selected": None,
            "dates": dates,
            "missing_designated": missing_designated,
        }

    # ------------------------------------------------------------- indexing
    def numbering_config(self) -> numbering.Numbering:
        office = self.office.get_office()
        return numbering.Numbering(pattern=office["num_pattern"], pad=int(office["num_pad"]),
                                   letters_ar=office["letters_ar"],
                                   letters_fr=office["letters_fr"],
                                   allow_duplicate=bool(office["allow_duplicate"]))

    def index_acte(self, depot_id: int, act_date: str | None = None, pages: int = 1,
                   copies: int = 1, requested_num: int | None = None,
                   value2: float = 0.0, monthly: float = 0.0, months: int = 0,
                   actor: str = "local") -> dict:
        """فهرسة العقد في السجل الرسمي: ممنوعة قبل اعتماد المسوّدة (is_indexed => is_approved)."""
        depot = self.depot(depot_id)
        if not depot.get("is_approved"):
            raise EngineError("لا يمكن الفهرسة قبل اعتماد المسوّدة وتوقيعها")
        if depot.get("is_indexed") or self.actes.by_depot(depot_id):
            raise EngineError("هذا الملف مفهرس مسبقًا")
        gate = self.evaluate(depot_id, lifecycle.INDEXED)
        if not gate:
            raise EngineError("لا يمكن الفهرسة: " + " | ".join(gate.reasons))
        effective_date = (act_date or self.resolve_signing_date(depot_id)["date"]
                          or date.today().isoformat())
        cfg = self.numbering_config()
        year = int(effective_date[:4])
        num, bis = numbering.assign(
            lambda y, n, b: self.actes.exists_repertoire(y, n, b), year, cfg, requested_num)
        acte_id = self.actes.create(
            depot_id=depot_id, num=num, year=year,
            act_date=effective_date, pages=pages, copies=copies,
            type_acte_id=depot["type_acte_id"], value2=value2, monthly=monthly,
            months=months, repertoire=cfg.format(num, year, bis), bis=bis,
            state=lifecycle.INDEXED, created_at=utcnow())
        self._seal_chain(acte_id)
        self.depots.set_indexed(depot_id)
        # ربط الصفوف الموجودة بالعقد الجديد دون لمس محتوى المسوّدة المعتمدة
        self.brouillons.bind_acte(depot_id, acte_id)
        self.files.bind_acte(depot_id, acte_id)
        self._set_state(depot_id, lifecycle.INDEXED, self.actor(actor), reason="فهرسة")
        self.audit.append(actor, "acte.index", "acte", acte_id,
                          f"repertoire={cfg.format(num, year, bis)}", "REQ-NUM-01")
        return self.actes.get(acte_id)

    # -------------------------------------------------------------- authoring
    def modele_labels(self) -> list[dict]:
        return self.modeles.all()

    def create_modele(self, type_label: str, label: str, markdown: str,
                      direction: str = "RTL") -> int:
        type_row = self.types.by_label(type_label) or {"id": self.types.ensure(type_label)}
        modele_id = self.modeles.create(type_acte_id=type_row["id"], label=label,
                                        markdown=markdown, direction=direction,
                                        source="local", created_at=utcnow())
        doc = authoring.parse(markdown)
        for clause in doc.clauses:
            self.clauses.create(modele_id=modele_id, position=clause.position,
                                title=clause.title, body=clause.body, include_default=1)
        return modele_id

    def start_draft(self, depot_id: int, modele_id: int | None = None,
                    markdown: str | None = None, actor: str = "local") -> dict:
        self._require("draft.edit")
        depot = self.depot(depot_id)
        if markdown is None:
            modele = self.modeles.get(modele_id) if modele_id else None
            if modele is None:
                raise EngineError("اختر نموذجًا أو ألصق نصًا")
            markdown = modele["markdown"]
        draft = self.brouillons.ensure_by_depot(
            depot_id, modele_id, markdown,
            direction=(self.modeles.get(modele_id) or {}).get("direction", "RTL")
            if modele_id else "RTL")
        self._sync_variables(draft["id"], markdown)
        if not self.revisions.for_brouillon(draft["id"]):
            self.revisions.append(draft["id"], actor, markdown, "", "بداية التحرير")
        self.audit.append(actor, "draft.start", "brouillon", draft["id"],
                          f"modele={modele_id}", "REQ-DATA-01")
        if depot["state"] in (lifecycle.DEPOSIT, lifecycle.READY, lifecycle.INDEXED):
            self._set_state(depot_id, lifecycle.DRAFTED, self.actor(actor), reason="تحرير")
        return self.brouillon_view(depot_id)

    def brouillon_view(self, depot_id: int) -> dict:
        depot = self.depot(depot_id)
        acte = self.actes.by_depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            raise EngineError("لا توجد مسوّدة")
        stored = {v["name"]: v for v in self.variables.for_brouillon(draft["id"])}
        doc = authoring.parse(draft["markdown"])
        variables = []
        for var in doc.variables:
            row = stored.get(var.name)
            variables.append({
                "name": var.name,
                "vtype": (row or {}).get("vtype") or var.vtype,
                "value": (row or {}).get("value", ""),
                "occurrences": var.occurrences,
                "clauses": var.clauses,
            })
        return {
            "depot": depot,
            "acte": acte,
            "draft": draft,
            "clauses": [c.as_dict() for c in doc.clauses],
            "variables": variables,
            "warnings": doc.warnings,
            "excluded": self.exclusions(depot_id),
            "working_copy": self.working_copy_status(depot_id),
            "signing": self.resolve_signing_date(depot_id),
        }

    def _sync_variables(self, brouillon_id: int, markdown: str) -> None:
        doc = authoring.parse(markdown)
        existing = {v["name"]: v for v in self.variables.for_brouillon(brouillon_id)}
        for var in doc.variables:
            row = existing.get(var.name)
            self.variables.upsert(brouillon_id, var.name,
                                  (row or {}).get("vtype") or var.vtype,
                                  (row or {}).get("value", ""))

    def save_draft(self, depot_id: int, markdown: str, actor: str = "local",
                   reason: str = "") -> dict:
        self._require("draft.edit")
        draft = self.brouillons.by_depot(depot_id)
        if draft is None:
            raise EngineError("لا توجد مسوّدة")
        if draft["frozen"]:
            raise EngineError("المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — "
                              "افتح إصدارًا جديدًا أولًا")
        self.brouillons.save_markdown(draft["id"], markdown)
        self._sync_variables(draft["id"], markdown)
        diff = _simple_diff(draft["markdown"], markdown)
        self.revisions.append(draft["id"], actor, markdown, diff, reason or "حفظ")
        self.audit.append(actor, "draft.save", "brouillon", draft["id"],
                          f"chars={len(markdown)} diff_lines={len(diff.splitlines())}",
                          "REQ-AUD-01")
        if self.depot(depot_id)["state"] in (lifecycle.DEPOSIT, lifecycle.READY, lifecycle.INDEXED):
            self._set_state(depot_id, lifecycle.DRAFTED, self.actor(actor), reason="تحرير")
        return self.brouillon_view(depot_id)

    # ------------------------------------------------------------ إصدارات النص
    def _draft_row(self, depot_id: int) -> dict:
        self.depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            raise EngineError(VARIABLE_REASON_AR["no-draft"])
        return draft

    def _snapshot_rows(self, draft: dict) -> list[dict]:
        """اللقطة 1 هي النصّ الابتدائي؛ الترقيم بحسب ترتيب الإضافة لا الوقت."""
        rows = self.revisions.for_brouillon(draft["id"])
        rows.sort(key=lambda r: (str(r["created_at"]), int(r["id"])))
        return rows

    def snapshot_history(self, depot_id: int, limit: int = 50) -> list[dict]:
        draft = self._draft_row(depot_id)
        rows = self._snapshot_rows(draft)
        total = len(rows)
        out = []
        for index, row in enumerate(rows, start=1):
            out.append({
                "revision": index,
                "actor": row["actor"],
                "created_at": row["created_at"],
                "reason": row["reason"] or "",
                "chars": len(row["snapshot_md"] or ""),
                "diff_lines": len((row["diff"] or "").splitlines()),
                "current": index == total,
            })
        out.reverse()
        return out[:limit]

    def snapshot_view(self, depot_id: int, revision: int) -> dict:
        draft = self._draft_row(depot_id)
        rows = self._snapshot_rows(draft)
        if not 1 <= int(revision) <= len(rows):
            raise EngineError(f"لا يوجد إصدار رقم {revision} (المتاح: 1..{len(rows)})")
        row = rows[int(revision) - 1]
        return {"revision": int(revision), "actor": row["actor"],
                "created_at": row["created_at"], "reason": row["reason"] or "",
                "markdown": row["snapshot_md"] or "", "diff": row["diff"] or ""}

    def restore_snapshot(self, depot_id: int, revision: int,
                         actor: str = "local") -> dict:
        """يعيد نصّ إصدار سابق **كإصدار جديد** — السجل لا يُعاد كتابته."""
        self._require("draft.edit")
        draft = self._draft_row(depot_id)
        if draft["frozen"]:
            raise EngineError("المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — "
                              "افتح إصدارًا جديدًا أولًا")
        snapshot = self.snapshot_view(depot_id, revision)
        reason = f"استعادة الإصدار {int(revision)}"
        diff = _simple_diff(draft["markdown"], snapshot["markdown"])
        self.brouillons.save_markdown(draft["id"], snapshot["markdown"])
        self._sync_variables(draft["id"], snapshot["markdown"])
        self.revisions.append(draft["id"], actor, snapshot["markdown"], diff, reason)
        self.audit.append(actor, "draft.restore", "brouillon", draft["id"],
                          f"revision={int(revision)}", "REQ-AUD-01")
        return self.brouillon_view(depot_id)

    def set_variable(self, depot_id: int, name: str, value: str,
                     vtype: str | None = None, actor: str = "local") -> None:
        self._require("draft.edit")
        draft = self._draft_row(depot_id)
        if draft["frozen"]:
            raise EngineError("المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — "
                              "افتح إصدارًا جديدًا أولًا")
        existing = {v["name"]: v for v in self.variables.for_brouillon(draft["id"])}
        current = existing.get(name, {})
        if vtype is None:
            vtype = current.get("vtype") or authoring.guess_type(name)
        self.variables.upsert(draft["id"], name, vtype, value)
        self.audit.append(actor, "variable.set", "brouillon", draft["id"],
                          f"{name}({vtype})", "REQ-VAR-01")

    def variable_values(self, depot_id: int) -> dict[str, str]:
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return {}
        return {v["name"]: v["value"] for v in self.variables.for_brouillon(draft["id"])}

    def set_exclusions(self, depot_id: int, positions: Iterable[int]) -> None:
        self._require("draft.edit")
        draft = self._draft_row(depot_id)
        if draft["frozen"]:
            raise EngineError("المسوّدة مقفولة بعد الاعتماد (REQ-VER-01) — "
                              "افتح إصدارًا جديدًا أولًا")
        self.settings.set_json(f"draft.excluded.{draft['id']}", sorted(int(p) for p in positions))

    def exclusions(self, depot_id: int) -> list[int]:
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return []
        return self.settings.get_json(f"draft.excluded.{draft['id']}", [])

    # --------------------------------------- working copy & fingerprint
    def _compute_draft_fingerprint(self, depot_id: int, draft: dict | None = None) -> str:
        """بصمة حتمية تجمع النص والمتغيرات والاستثناءات وتواريخ الإمضاء وبيانات الأطراف."""
        depot = self.depot(depot_id)
        draft = draft or self.brouillons.by_depot(depot_id)
        if not draft:
            return ""
        vars_payload = sorted(
            [
                {"name": v["name"], "vtype": v["vtype"], "value": v["value"]}
                for v in self.variables.for_brouillon(draft["id"])
            ],
            key=lambda x: x["name"],
        )
        signing = self.resolve_signing_date(depot_id)
        dates_payload = [
            {
                "seq": int(d["seq"]),
                "signed_at": d["signed_at"],
                "party_label": d.get("party_label") or "",
                "is_designated": int(d.get("is_designated") or 0),
            }
            for d in signing["dates"]
        ]
        canonical = {
            "revision_no": int(draft.get("revision_no") or 1),
            "markdown": draft.get("markdown") or "",
            "variables": vars_payload,
            "exclusions": sorted(int(p) for p in self.exclusions(depot_id)),
            "signing_dates": dates_payload,
            "signing_date_rule": signing["rule"],
            "depot": {
                "party1": depot.get("party1") or "",
                "party2": depot.get("party2") or "",
                "declared_value": float(depot.get("declared_value") or 0),
                "type_acte_id": depot.get("type_acte_id"),
            },
        }
        encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")
        return sha256_hex(encoded)

    def draft_fingerprint(self, depot_id: int) -> str:
        return self._compute_draft_fingerprint(depot_id)

    def working_copy_status(self, depot_id: int) -> dict:
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return {
                "downloaded": False,
                "up_to_date": False,
                "stale": False,
                "fingerprint": "",
                "working_copy_fingerprint": "",
                "working_copy_docx_sha": "",
                "working_copy_at": "",
                "file": None,
                "reason": "لا توجد مسوّدة بعد",
            }
        current_fp = self._compute_draft_fingerprint(depot_id, draft)
        recorded_fp = draft.get("working_copy_fingerprint") or ""
        downloaded = bool(recorded_fp)
        up_to_date = bool(recorded_fp and recorded_fp == current_fp)
        stale = bool(recorded_fp and recorded_fp != current_fp)
        working_files = self.files.for_depot(depot_id, mode="working")
        latest_file = working_files[-1] if working_files else None
        if up_to_date:
            reason = ""
        elif stale:
            reason = "تم تعديل المسوّدة أو المتغيرات أو تواريخ الإمضاء بعد تحميل نسخة العمل — أعد تحميل نسخة العمل للمطابقة قبل الاعتماد"
        else:
            reason = "لم تُحمَّل نسخة العمل للمراجعة بعد — حمّل أصل العقد للمراجعة أولًا"
        return {
            "downloaded": downloaded,
            "up_to_date": up_to_date,
            "stale": stale,
            "fingerprint": current_fp,
            "working_copy_fingerprint": recorded_fp,
            "working_copy_docx_sha": draft.get("working_copy_docx_sha") or "",
            "working_copy_at": draft.get("working_copy_at") or "",
            "file": latest_file,
            "reason": reason,
        }

    def download_working_copy(self, depot_id: int, template_key: str = "acte",
                              actor: str = "local") -> dict:
        """يولّد نسخة عمل للمراجعة (DOCX من قالب أصل العقد) قبل الاعتماد ودون تجميد المسوّدة."""
        self._require("draft.edit")
        depot = self.depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            raise EngineError("لا توجد مسوّدة لتحميل نسخة العمل")
        if draft["frozen"]:
            raise EngineError("هذا الإصدار معتمَد ومقفل — استعمل التصدير الرسمي أو افتح إصدارًا جديدًا")
        readiness = self.validate_variables(depot_id)
        unfilled = authoring.unresolved_in(draft["markdown"], self.variable_values(depot_id))
        typed_bad = [e for e in readiness["errors"] if e["reason"] != "empty"]
        if unfilled or typed_bad:
            msgs = []
            if unfilled:
                msgs.append("متغيرات غير معبّأة: " + "، ".join(unfilled))
            if typed_bad:
                msgs.append("قيم غير صالحة: " + "، ".join(f"{e['name']} ({e['message']})" for e in typed_bad))
            raise EngineError("أكمل حقول المسوّدة قبل تحميل نسخة العمل: " + " | ".join(msgs))
        payload, report = self.render_preview(depot_id, template_key, mode="working")
        result = validate_render(report, payload, require_index=False, require_signing_date=False)
        if not result.ok:
            raise EngineError("نسخة العمل غير صالحة: " + " | ".join(i.message for i in result.errors))
        stored = self.vault.store(payload, "docx")
        fp = self._compute_draft_fingerprint(depot_id, draft)
        downloaded_at = utcnow()
        acte = self.actes.by_depot(depot_id)
        human_name = safe_human_name(
            depot["party1"], f"working_{template_key}",
            int(acte["num"]) if acte else int(depot["ref_no"]),
            int(acte["year"]) if acte else int(depot["year"]),
        )
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"] if acte else None,
            doc_type=f"working_{template_key}",
            mode="working",
            uuid=stored.uuid,
            rel_path=stored.rel_path,
            original_name=human_name,
            bytes=stored.bytes,
            sha256=stored.sha256,
            template_key=template_key,
            unresolved=len(report.unresolved),
            attested=0,
            created_at=downloaded_at,
            created_by=actor,
        )
        self.brouillons.record_working_copy(draft["id"], fp, stored.sha256, downloaded_at)
        self.audit.append(
            actor, "draft.working_copy", "brouillon", draft["id"],
            f"{template_key} rev={draft.get('revision_no', 1)} fp={fp[:16]} sha256={stored.sha256[:16]}",
            "REQ-VER-01",
        )
        return {
            "id": file_id,
            **stored.as_dict(),
            "doc_type": f"working_{template_key}",
            "mode": "working",
            "original_name": human_name,
            "working_copy_fingerprint": fp,
            "working_copy_at": downloaded_at,
            "up_to_date": True,
            "frozen": False,
            "report": report.summary(),
        }

    # ------------------------------------------------------------- rendering
    def _office_values(self) -> dict[str, str]:
        o = self.office.get_office()
        return {
            "office_name": o["name_ar"], "office_name_fr": o["name_fr"],
            "office_addr": o["addr_ar"], "office_addr_fr": o["addr_fr"],
            "office_wilaya": o["wilaya"], "office_baladia": o["baladia"],
            "office_tasjil": o["tasjil_office"], "office_tel": o["tel"],
            "office_fax": o["fax"], "office_mail": o["mail"],
            "notaire_name": o["name_ar"], "notaire_title": f"الأستاذ/ {o['name_ar']}",
            "notaire_qualite": f"موثق بـ {o['wilaya']}",
            "office_tel_fax": f"{o['tel']} / {o['fax']}".strip(" /"),
        }

    def today(self) -> date:
        """تاريخ اليوم المرجعي لسياق المستندات.

        قابل للتثبيت بـ`CE_TODAY=YYYY-MM-DD` (اختبارات/تدقيق): كان الاعتماد على
        `date.today()` يجعل ملفات «golden» تتغيّر عند منتصف الليل فيفشل اختبار
        استقرار الإخراج بلا أي تغيير حقيقي في القوالب.
        """
        pinned = os.environ.get("CE_TODAY", "").strip()
        if pinned:
            try:
                return date.fromisoformat(pinned[:10])
            except ValueError:
                pass
        return date.today()

    def build_context(self, depot_id: int, *, mode: str = "official") -> MergeContext:
        depot = self.depot(depot_id)
        acte = self.actes.by_depot(depot_id)
        type_row = self.types.get(depot["type_acte_id"]) or {}
        today = self.today()
        signing = self.resolve_signing_date(depot_id)
        act_date = signing["date"] or (acte["act_date"] if acte else "")
        values = self._office_values()
        declared_val = Decimal(str(depot["declared_value"] or 0))
        khoms = (declared_val / 5).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        values.update({
            "type_acte": type_row.get("label_ar", ""),
            "nom_acte": type_row.get("label_ar", ""),
            "c_1": depot["party1"], "c_2": depot["party2"],
            "party_1": depot["party1"], "party_2": depot["party2"],
            "parties": f"بين {depot['party1']} و {depot['party2']}".strip(),
            "act_value": f"{declared_val:,.2f}",
            "declared_value": f"{declared_val:,.2f}",
            "act_value_letters": letters.amount_to_words(declared_val, with_numbers=True),
            "prix_vente": letters.amount_to_words(declared_val, with_numbers=True),
            "khoms_value": letters.amount_to_words(khoms, with_numbers=True),
            "valeur_khoms": letters.amount_to_words(khoms, with_numbers=True),
            "total": f"{declared_val:,.2f} دج",
            "total_chiffre": f"{declared_val:,.2f}",
            "numtolettre": letters.amount_to_words(declared_val, with_numbers=True),
            "totalLettre": letters.amount_to_words(declared_val, with_numbers=True),
            "today_date": today.strftime("%Y/%m/%d"),
            "today_iso": today.isoformat(),
            "today_year": str(today.year),
            "date": today.strftime("%Y/%m/%d"),
            "client_name": depot["party1"],
            "client_n": "",
            "adresse": self.office.get_office()["addr_ar"],
            "boal_text_ar": "", "boal_text_fr": "",
            "tasjil_acte": "", "tasjil_date": "", "tasjil_tax": "",
            "pub_conserv": "", "pub_conserv_wilaya": "", "pub_tax": "",
        })
        if act_date:
            values.update({
                "date_acte": _fmt_date(act_date),
                "act_date": _fmt_date(act_date),
                "date2lettre_acte": letters.day_month_year_with_digits(act_date),
                "date2lettre_acte_only": letters.date_to_words(act_date, with_numbers=True),
                "anne2lettre_acte": letters.year_to_words(act_date, with_numbers=True),
                "jourmois2lettre_acte": f"{letters.day_month_to_words(act_date)} "
                                        f"({_fmt_date(act_date)})",
            })
        elif mode == "working":
            values.update({
                "date_acte": "[تاريخ الإمضاء]",
                "act_date": "[تاريخ الإمضاء]",
                "date2lettre_acte": "[تاريخ الإمضاء]",
                "date2lettre_acte_only": "[تاريخ الإمضاء]",
                "anne2lettre_acte": "[السنة عند الإمضاء]",
                "jourmois2lettre_acte": "[اليوم والشهر عند الإمضاء]",
            })
        else:
            values.update({
                "date_acte": "",
                "act_date": "",
                "date2lettre_acte": "",
                "date2lettre_acte_only": "",
                "anne2lettre_acte": "",
                "jourmois2lettre_acte": "",
            })

        if acte:
            values.update({
                "num_acte": acte["repertoire"],
                "n_anne": str(acte["num"]),
                "n_anne_year": acte["repertoire"],
                "repertoire": f"{acte['year']}/{acte['num']}",
                "repertoire_ar": f"{acte['num']}/{acte['year']}",
                "repertoire_paren": f"({acte['year']}/{acte['num']})",
                "pages_acte": str(acte["pages"]),
                "pages2lettre_acte": f"{letters.number_to_words(acte['pages'])} "
                                     f"({acte['pages']})",
            })
            values.update(self._fiscal_paragraphs(depot, acte, type_row))
            registration = self.integrations.for_acte(acte["id"], "registration")
            if registration:
                reg = registration[-1]
                values.update({
                    "tasjil_acte": f"مسجل بـ{reg['office_name']} تحت رقم {reg['ref_no']}",
                    "tasjil_date": _fmt_date(reg["ref_date"]),
                    "tasjil_tax": f"{reg['tax']:,.2f}",
                })
            publication = self.integrations.for_acte(acte["id"], "publication")
            if publication:
                pub = publication[-1]
                values.update({
                    "pub_conserv": pub["office_name"], "pub_conserv_wilaya": pub["office_name"],
                    "pub_tax": f"{pub['tax']:,.2f}",
                })
        else:
            if mode == "working":
                values.update({
                    "num_acte": "[يُخصَّص عند الفهرسة]",
                    "n_anne": "[قيد الفهرسة]",
                    "n_anne_year": f"[ملف رقم {depot['ref_no']}/{depot['year']}]",
                    "repertoire": "[غير مفهرس بعد]",
                    "repertoire_ar": "[غير مفهرس بعد]",
                    "repertoire_paren": "(غير مفهرس بعد)",
                    "pages_acte": "—",
                    "pages2lettre_acte": "—",
                })
            else:
                values.update({
                    "num_acte": "",
                    "n_anne": "",
                    "n_anne_year": "",
                    "repertoire": "",
                    "repertoire_ar": "",
                    "repertoire_paren": "",
                    "pages_acte": "",
                    "pages2lettre_acte": "",
                })
            values.update(self._fiscal_paragraphs(depot, None, type_row))

        entity_tags_map: dict[str, str] = {}
        for index, name in enumerate((depot["party1"], depot["party2"]), start=1):
            person = self.find_person_by_full_name(name)
            if person:
                entity_tags_map.update(entity_tags(person, prefix=f"party{index}."))
        lists = {"parties": self._party_list(depot)}
        aliases = {
            "today_date": "تاريخ_اليوم", "num_acte": "رقم_العقد", "type_acte": "نوع_العقد",
            "office_name": "اسم_المكتب", "office_addr": "عنوان_المكتب",
            "c_1": "الطرف_الأول", "c_2": "الطرف_الثاني", "act_value": "قيمة_العقد",
        }
        draft = self.brouillons.by_depot(depot_id)
        variables = self.variable_values(depot_id) if draft else {}
        return MergeContext(values=values, variables=variables,
                            entity_tags=entity_tags_map, aliases=aliases, lists=lists)

    def _party_list(self, depot: dict) -> list[dict]:
        out = []
        for name in [depot["party1"], depot["party2"]]:
            if not name:
                continue
            person = self.find_person_by_full_name(name)
            out.append({"name": name,
                        "nom": person.last_name if person else "",
                        "prenom": person.first_name if person else "",
                        "id_number": person.id_number if person else "",
                        "paragraph": person.paragraph() if person else name})
        return out

    def _fiscal_paragraphs(self, depot: dict, acte: dict | None, type_row: dict) -> dict:
        """Derived composite paragraphs."""
        seller = self.find_person_by_full_name(depot["party1"])
        buyer = self.find_person_by_full_name(depot["party2"])
        ref_line = (f"مرجع العقد {acte['repertoire']} بتاريخ {_fmt_date(acte['act_date'])}"
                    if acte else f"إيداع رقم {depot['ref_no']}/{depot['year']}")
        return {
            "fiscal_par1": f"عقد {type_row.get('label_ar','')} — "
                           f"القيمة المصرحة {float(depot['declared_value']):,.2f} دج",
            "fiscal_par2": ref_line,
            "fiscal_par3": seller.paragraph() if seller else "",
            "fiscal_par4": buyer.paragraph() if buyer else "",
            "fiscal_par5": letters.amount_to_words(depot["declared_value"], with_numbers=True),
        }

    def template_bytes(self, key: str) -> bytes:
        path = self.lib_dir / f"{key}.docx"
        if not path.exists():
            raise EngineError(f"القالب «{key}» غير مثبّت — راجع المكتبة")
        return path.read_bytes()

    def render_preview(self, depot_id: int, template_key: str = "acte",
                       mode: str = "official") -> tuple[bytes, RenderReport]:
        context = self.build_context(depot_id, mode=mode)
        clauses = self._clauses_for(depot_id)
        return render(self.template_bytes(template_key), context, clauses)

    def _clauses_for(self, depot_id: int) -> list[dict]:
        draft = self.brouillons.by_depot(depot_id)
        markdown = draft["markdown"] if draft else ""
        return authoring.to_clauses(markdown, self.variable_values(depot_id),
                                    excluded_positions=self.exclusions(depot_id))

    # --------------------------------------------------------------- lifecycle
    def lifecycle_context(self, depot_id: int) -> dict:
        depot = self.depot(depot_id)
        acte = self.actes.by_depot(depot_id)
        draft = self.brouillons.by_depot(depot_id)
        variables = self.variable_values(depot_id) if draft else {}
        doc = authoring.parse(draft["markdown"]) if draft else None
        unfilled = authoring.unresolved_in(draft["markdown"], variables) if draft else []
        attestation = self.attestations.by_depot(depot_id)
        official_files = self.files.for_depot(depot_id, mode="official")
        regs = self.integrations.for_acte(acte["id"], "registration") if acte else []
        pubs = self.integrations.for_acte(acte["id"], "publication") if acte else []
        deliveries = self.deliveries.for_acte(acte["id"]) if acte else []
        archives = self.archives.for_acte(acte["id"]) if acte else []
        signing = self.resolve_signing_date(depot_id)
        wc_status = self.working_copy_status(depot_id)
        render_unresolved: list[str] = []
        render_empty: list[str] = []
        if draft:
            _, report = self.render_preview(depot_id, mode="official")
            render_res = validate_render(
                report,
                require_index=bool(acte),
                require_signing_date=bool(signing["date"]),
            )
            render_unresolved = render_res.items_of("UNRESOLVED_TOKEN")
            render_empty = render_res.items_of("EMPTY_CRITICAL")
        typed = self.validate_variables(depot_id) if draft else {"errors": []}
        attachments = self.verify_attachments(depot_id)
        rev_no = int(draft["revision_no"] or 1) if draft else 1
        rev_attested = bool(
            draft and any(int(a["revision_no"]) == rev_no
                          for a in self.attestations.all_for_depot(depot_id))
        )
        return {
            "missing_documents": self.missing_documents(depot_id),
            "typed_errors": [f"{e['name']}: {e['message']}"
                             for e in typed["errors"] if e["reason"] != "empty"],
            "attachments_bad": [b["label"] for b in attachments["bad"]],
            "type_acte_id": depot["type_acte_id"],
            "declared_value": depot["declared_value"],
            "party1": depot["party1"],
            "is_approved": bool(depot.get("is_approved")),
            "is_indexed": bool(depot.get("is_indexed")),
            "draft_markdown": draft["markdown"] if draft else "",
            "clause_count": len(doc.clauses) if doc else 0,
            "draft_warnings": doc.warnings if doc else [],
            "unfilled_variables": unfilled,
            "preamble_present": bool(doc and any(w.startswith("PREAMBLE_PRESENT")
                                                 for w in doc.warnings)),
            "render_unresolved": render_unresolved,
            "render_empty": render_empty,
            "working_copy_verified": bool(wc_status["up_to_date"]),
            "working_copy_reason": wc_status["reason"],
            "attestation_exists": attestation is not None,
            "revision_no": rev_no,
            "revision_attested": rev_attested,
            "generated_ok": any(f["unresolved"] == 0 for f in official_files),
            "registration_ref": bool(regs),
            "publication_ref": bool(pubs),
            "delivery_ref": bool(deliveries),
            "archive_ref": bool(archives),
        }

    def evaluate(self, depot_id: int, target: str, actor: Actor | None = None) -> GateResult:
        lc = lifecycle.Lifecycle(lambda: self.lifecycle_context(depot_id))
        return lc.evaluate(self.depot(depot_id)["state"], target, actor or self.actor())

    def next_step(self, depot_id: int, actor: Actor | None = None) -> str | None:
        lc = lifecycle.Lifecycle(lambda: self.lifecycle_context(depot_id))
        return lc.best_next(self.depot(depot_id)["state"], actor or self.actor())

    def advance(self, depot_id: int, target: str, actor: Actor | None = None,
                force: bool = False, reason: str = "") -> None:
        actor = actor or self.actor()
        depot = self.depot(depot_id)
        if target == lifecycle.APPROVED:
            raise EngineError("الاعتماد يتم عبر approve() لأنه يولّد الإشهاد والبصمة")
        if target == lifecycle.INDEXED and not depot.get("is_approved"):
            raise EngineError("لا يمكن الفهرسة قبل اعتماد المسوّدة وتوقيعها")
        gate = self.evaluate(depot_id, target, actor)
        if not gate:
            if not force:
                raise EngineError("انتقال مرفوض: " + " | ".join(gate.reasons))
            if not (reason or "").strip():
                raise EngineError(
                    "تجاوز بوابة مرفوض بلا سبب مكتوب (REQ-AUD-01): " +
                    " | ".join(gate.reasons))
            self.audit.append(actor.label, "state.override", "depot", depot_id,
                              f"{depot['state']} → {target}: {reason}", "REQ-AUD-01")
        self._set_state(depot_id, target, actor, reason)

    def _set_state(self, depot_id: int, target: str, actor: Actor | None = None,
                   reason: str = "") -> None:
        """Write the state and mirror it on the act (no gate evaluation)."""
        actor = actor or self.actor()
        depot = self.depot(depot_id)
        self.depots.set_state(depot_id, target)
        acte = self.actes.by_depot(depot_id)
        if acte:
            self.actes.update(acte["id"], state=target)
        self.audit.append(actor.label, "state.transition", "depot", depot_id,
                          f"{depot['state']} → {target} {reason}".strip(),
                          "REQ-STATE-01")

    # ---------------------------------------------------------------- approval
    def _require(self, permission: str) -> Actor:
        actor = self.actor()
        if not actor.can(permission):
            self.audit.append("local", "permission.denied", "system", 0,
                              f"{actor.username} ({actor.role}) -> {permission}",
                              "REQ-ROLE-01")
            raise EngineError(
                f"صلاحية مرفوضة: الدور «{actor.role}» لا يملك «{permission}»")
        return actor

    def _current_revision(self, depot_id: int) -> int:
        draft = self.brouillons.by_depot(depot_id)
        return int(draft["revision_no"] or 1) if draft else 1

    def _current_revision_attested(self, depot_id: int) -> bool:
        revision = self._current_revision(depot_id)
        return any(int(a["revision_no"]) == revision
                   for a in self.attestations.all_for_depot(depot_id))

    def approve(self, depot_id: int, signer: str = "local", notes: str = "") -> dict:
        """VER-01/VER-02: verify working copy fingerprint, freeze the draft, seal the hash."""
        self._require("approve")
        depot = self.depot(depot_id)
        current_draft = self.brouillons.by_depot(depot_id)
        if not current_draft:
            raise EngineError("لا توجد مسوّدة لهذا الملف")
        current_revision = int(current_draft["revision_no"] or 1)
        already = [a for a in self.attestations.all_for_depot(depot_id)
                   if int(a["revision_no"]) == current_revision]
        if already:
            raise EngineError(
                f"الإصدار {current_revision} معتمَد مسبقًا (REQ-VER-01) — "
                "افتح إصدارًا جديدًا للتعديل")
        gate = self.evaluate(depot_id, lifecycle.APPROVED)
        if not gate:
            raise EngineError("لا يمكن الاعتماد: " + " | ".join(gate.reasons))
        acte = self.actes.by_depot(depot_id)
        signing = self.resolve_signing_date(depot_id)
        payload, report = self.render_preview(depot_id, "acte", mode="official")
        result = validate_render(
            report, payload,
            require_index=bool(acte),
            require_signing_date=bool(signing["date"]),
        )
        if not result.ok:
            raise EngineError("الوثيقة غير صالحة: " +
                              " | ".join(i.message for i in result.errors))
        stored = self.vault.store(payload, "docx")
        row = approval.build(
            depot, acte, current_draft["markdown"], payload, stored.rel_path,
            signer, notes, revision=current_revision, brouillon_id=current_draft["id"],
        )
        self.attestations.create(**row)
        num_for_name = int(acte["num"]) if acte else int(depot["ref_no"])
        year_for_name = int(acte["year"]) if acte else int(depot["year"])
        self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"] if acte else None,
            doc_type="acte",
            mode="official",
            uuid=stored.uuid,
            rel_path=stored.rel_path,
            original_name=safe_human_name(depot["party1"], "acte", num_for_name, year_for_name),
            bytes=stored.bytes,
            sha256=stored.sha256,
            template_key="acte",
            unresolved=len(report.unresolved),
            attested=1,
            created_at=utcnow(),
            created_by=signer,
        )
        self.brouillons.freeze(current_draft["id"])
        self.depots.set_approved(depot_id)
        self._set_state(depot_id, lifecycle.APPROVED, self.actor(signer), reason=row["number"])
        self.audit.append(
            signer, "acte.attest", "depot", depot_id,
            f"{row['number']} sha256={stored.sha256[:16]}…", "REQ-VER-01",
        )
        return {"attestation": self.attestations.by_depot(depot_id), "file": stored.as_dict()}

    # ----------------------------------------------------------------- export
    def export_document(self, depot_id: int, template_key: str,
                        doc_type: str | None = None,
                        idem_key: str = "") -> dict:
        self._require("export")
        depot = self.depot(depot_id)
        if not depot.get("is_approved") or not self._current_revision_attested(depot_id):
            revision = self._current_revision(depot_id)
            raise EngineError(
                f"التصدير ممنوع: الإصدار {revision} غير معتمد "
                "(اعتماد إصدار سابق لا يجيز تصدير إصدار أحدث) — REQ-VER-01")
        acte = self.actes.by_depot(depot_id)
        if not depot.get("is_indexed") or not acte:
            raise EngineError("يجب فهرسة العقد المعتمد في السجل قبل تصدير الوثائق الرسمية")
        payload, report = self.render_preview(depot_id, template_key, mode="official")
        result = validate_render(report, payload, require_index=True, require_signing_date=True)
        if not result.ok:
            raise EngineError("الوثيقة تحتوي مشاكل تمنع التصدير: " +
                              " | ".join(i.message for i in result.errors))
        key = doc_type or (library.BY_KEY.get(template_key).doc_type
                           if template_key in library.BY_KEY else template_key)
        if idem_key:
            existing = self.files.find_one("depot_id=? AND idem_key=?",
                                           (depot_id, idem_key))
            if existing is not None:
                self.audit.append("local", "file.export.idem_key", "acte", acte["id"],
                                  f"key={idem_key} reuse uuid={existing['uuid']}",
                                  "REQ-OPS-01")
                return {"id": existing["id"], "uuid": existing["uuid"],
                        "rel_path": existing["rel_path"], "bytes": existing["bytes"],
                        "sha256": existing["sha256"], "doc_type": existing["doc_type"],
                        "report": report.summary(), "idempotent": True,
                        "idem_key": idem_key}

        digest = sha256_hex(payload)
        for existing in ([] if idem_key else self.files.for_depot(depot_id, mode="official")):
            if existing["sha256"] == digest and existing["doc_type"] == key:
                self.audit.append("local", "file.export.idempotent", "acte", acte["id"],
                                  f"{template_key} reuse uuid={existing['uuid']}",
                                  "REQ-OPS-01")
                if self.depot(depot_id)["state"] in (lifecycle.APPROVED, lifecycle.INDEXED):
                    self._set_state(depot_id, lifecycle.EXPORTED, reason="تصدير")
                return {"id": existing["id"], "uuid": existing["uuid"],
                        "rel_path": existing["rel_path"], "bytes": existing["bytes"],
                        "sha256": existing["sha256"], "doc_type": key,
                        "report": report.summary(), "idempotent": True}
        stored = self.vault.store(payload, "docx")
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"], doc_type=key, mode="official",
            uuid=stored.uuid, rel_path=stored.rel_path,
            original_name=safe_human_name(depot["party1"], key,
                                          acte["num"], acte["year"]),
            bytes=stored.bytes, sha256=stored.sha256, template_key=template_key,
            unresolved=len(report.unresolved), attested=1 if template_key == "acte" else 0,
            created_at=utcnow(), created_by="local", idem_key=idem_key)
        self.audit.append("local", "file.export", "acte", acte["id"],
                          f"{template_key} uuid={stored.uuid} sha256={stored.sha256[:16]}…",
                          "REQ-SEC-01")
        if self.depot(depot_id)["state"] in (lifecycle.APPROVED, lifecycle.INDEXED):
            self._set_state(depot_id, lifecycle.EXPORTED, reason="تصدير")
        return {"id": file_id, **stored.as_dict(), "doc_type": key,
                "report": report.summary(), "idem_key": idem_key, "idempotent": False}

    def export_pdf(self, depot_id: int, generated_id: int) -> dict:
        acte = self.actes.by_depot(depot_id)
        row = self.files.get(generated_id)
        if not row or int(row["depot_id"]) != int(depot_id):
            raise EngineError("ملف غير موجود لهذا العقد")
        pdf, renderer = to_pdf(self.vault.read(row["rel_path"]))
        stored = self.vault.store(pdf, "pdf")
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"] if acte else None,
            doc_type=row["doc_type"] + "_pdf",
            mode=row.get("mode") or "official",
            uuid=stored.uuid,
            rel_path=stored.rel_path,
            original_name=row["original_name"].replace(".docx", ".pdf"),
            bytes=stored.bytes, sha256=stored.sha256, template_key=row["template_key"],
            unresolved=0, attested=row["attested"], created_at=utcnow(), created_by="local")
        faithful = renderer == "libreoffice"
        entity = "acte" if acte else "depot"
        entity_id = acte["id"] if acte else depot_id
        self.audit.append("local", "file.pdf", entity, entity_id,
                          f"renderer={renderer} faithful={int(faithful)} uuid={stored.uuid}",
                          "REQ-SEC-01")
        return {"id": file_id, "renderer": renderer, "faithful": faithful,
                "note": ("PDF مطابق للقالب (LibreOffice)" if faithful
                         else "PDF بنسخة نصية بديلة — التنسيق ليس مطابقًا للقالب، "
                              "لا تُسلّمه كأصل رسمي بلا تنبيه"),
                **stored.as_dict()}

    def open_file_bytes(self, generated_id: int) -> bytes:
        row = self.files.get(generated_id)
        if not row:
            raise EngineError("ملف غير موجود")
        if not generated_name_is_opaque(row["rel_path"]):
            raise EngineError("مسار غير مطابق لسياسة التخزين (SEC-01)")
        return self.vault.read(row["rel_path"])

    # ---------------------------------------------------------- integrations
    def record_registration(self, depot_id: int, ref_no: str, ref_date: str,
                            office_name: str, tax: float = 0.0, note: str = "") -> int:
        self._require("integrate")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        ref_id = self.integrations.create(
            acte_id=acte["id"], kind="registration", ref_no=ref_no, ref_date=ref_date,
            office_name=office_name, tax=float(tax), note=note, created_at=utcnow())
        self.audit.append("local", "integration.registration", "acte", acte["id"],
                          f"{ref_no} {office_name}", "REQ-LEG-01")
        self._try_advance(depot_id, lifecycle.REGISTERED)
        return ref_id

    def record_publication(self, depot_id: int, ref_no: str, ref_date: str,
                           conservancy: str, tax: float = 0.0, note: str = "") -> int:
        self._require("integrate")
        acte = self.actes.by_depot(depot_id)
        ref_id = self.integrations.create(
            acte_id=acte["id"], kind="publication", ref_no=ref_no, ref_date=ref_date,
            office_name=conservancy, tax=float(tax), note=note, created_at=utcnow())
        self.audit.append("local", "integration.publication", "acte", acte["id"],
                          f"{ref_no} {conservancy}", "REQ-LEG-01")
        self._try_advance(depot_id, lifecycle.PUBLISHED)
        return ref_id

    def deliver(self, depot_id: int, doc_kind: str, recipient: str,
                ref_no: str = "", note: str = "") -> int:
        self._require("deliver")
        acte = self.actes.by_depot(depot_id)
        delivery_id = self.deliveries.create(
            acte_id=acte["id"], doc_kind=doc_kind, ref_no=ref_no, recipient=recipient,
            delivered_at=utcnow(), state="DELIVERED", note=note)
        self.audit.append("local", "delivery.register", "acte", acte["id"],
                          f"{doc_kind} → {recipient}", "REQ-LEG-01")
        self._try_advance(depot_id, lifecycle.DELIVERED)
        return delivery_id

    def delivery_receipt(self, depot_id: int, delivery_id: int,
                         actor: str = "local",
                         as_pdf: bool = False) -> dict:
        """وصل تسليم قابل للطبع: من استلم، ماذا، متى، وبأي بصمة.

        لا يُصدر بلا صفّ تسليم مسجّل لهذا العقد — لا وثيقة تُشهد على ما لم يحدث.
        """
        self._require("deliver")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        delivery = self.deliveries.get(delivery_id)
        if not delivery or delivery["acte_id"] != acte["id"]:
            raise EngineError(f"لا يوجد تسليم رقم {delivery_id} لهذا العقد")
        office = self.office.get_office()
        depot = self.depot(depot_id)
        attestation = self.attestations.by_acte(acte["id"])
        lines = [
            f"المكتب: {office['name_ar']} — {office['wilaya']}",
            f"رقم العقد: {acte['year']}/{int(acte['num']):04d}"
            + (f" (ملحق {int(acte['bis'])})" if acte.get("bis") else ""),
            f"تاريخ العقد: {_fmt_date(acte['act_date'])}",
            f"نوع العقد: {self.depot_view(depot_id)['type'].get('label_ar') or '—'}",
            f"الأطراف: {depot['party1']} / {depot['party2']}",
            f"الوثيقة المسلَّمة: {delivery['doc_kind']}",
            f"المستلم: {delivery['recipient']}",
            f"تاريخ التسليم: {str(delivery['delivered_at'])[:19].replace('T', ' ')}",
            f"مرجع التسليم: {delivery['ref_no'] or '—'}",
        ]
        if attestation:
            lines.append(f"بصمة النسخة المعتمدة: {attestation['docx_sha'][:32]}…")
        if delivery.get("note"):
            lines.append(f"ملاحظة: {delivery['note']}")
        lines.append("توقيع المستلم: ................................")
        previous = self._receipt_prints(acte["id"], delivery_id)
        print_no = len(previous) + 1
        issued_at = utcnow()
        if print_no > 1:
            # نسخة معادة: تحمل رقمها وتاريخ الطبعة الأولى، فلا تُخلط بالأصل
            origin = self.files.get(previous[0]["id"])
            lines.append(f"نسخة معادة رقم {print_no} — الأصل طُبع في "
                         f"{str(origin['created_at'])[:19].replace('T', ' ')}")
        payload = receipt.build_receipt(
            "وصل تسليم وثيقة" + ("" if print_no == 1 else f" (نسخة معادة {print_no})"),
            lines,
            footer="يُسلَّم هذا الوصل مع الوثيقة، ويُحفظ أصلُه في ملف العقد.")
        stored = self.vault.store(payload, "docx")
        file_id = self.files.create(
            depot_id=depot_id,
            acte_id=acte["id"], doc_type="wasl_taslim", mode="official", uuid=stored.uuid,
            rel_path=stored.rel_path, original_name=f"wasl_{acte['num']}.docx",
            bytes=stored.bytes, sha256=stored.sha256, template_key="",
            unresolved=0, attested=1, created_at=issued_at, created_by=actor)
        action = "delivery.receipt" if print_no == 1 else "delivery.receipt_reprint"
        self.audit.append(actor, action, "acte", acte["id"],
                          f"delivery={delivery_id} print_no={print_no} "
                          f"sha256={stored.sha256[:16]}", "REQ-LEG-01")
        result = {"id": file_id, "sha256": stored.sha256, "bytes": stored.bytes,
                  "text": receipt.extract_text(payload), "print_no": print_no,
                  "reprint": print_no > 1, "issued_at": issued_at,
                  "filename": f"wasl_{acte['num']}.docx"}
        if as_pdf:
            # الوصل وثيقتنا نحن، لا تحويلٌ لقالب Word: يُرسم على A4 بتصميم
            # مطبعي مباشرةً، فلا حاجة إلى LibreOffice ولا «نسخة بديلة».
            pdf = receipt_pdf.render_pdf(self.receipt_meta(
                depot_id, delivery_id, print_no=print_no, issued_at=issued_at))
            renderer, faithful = "receipt-a4", True
            result.update({
                "render": pdf, "renderer": renderer, "faithful": faithful,
                "pdf_sha256": sha256_hex(pdf), "pdf_bytes": len(pdf),
                "filename": f"wasl_{acte['num']}.pdf",
                "note": "وصل A4 مصمَّم (ترويسة المكتب، جدول حقول، خانتا توقيع) — لا حاجة إلى Word"})
            self.audit.append(actor, "delivery.receipt_pdf", "acte", acte["id"],
                              f"delivery={delivery_id} print_no={print_no} "
                              f"renderer={renderer} faithful={int(faithful)}", "REQ-LEG-04")
        return result

    def receipt_meta(self, depot_id: int, delivery_id: int, *,
                     print_no: int = 1, issued_at: str = "") -> dict:
        """بيانات الوصل كما تُرسم على الورق (منفصلة عن الرسم لتُختبر)."""
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        delivery = self.deliveries.get(delivery_id)
        if not delivery or delivery["acte_id"] != acte["id"]:
            raise EngineError(f"لا يوجد تسليم رقم {delivery_id} لهذا العقد")
        office = self.office.get_office()
        depot = self.depot(depot_id)
        attestation = self.attestations.by_acte(acte["id"])
        office_line = " · ".join(part for part in (
            office.get("addr_ar"), office.get("tasjil_office"),
            f"الهاتف {office['tel']}" if office.get("tel") else "",
            office.get("mail")) if part)
        fields = [
            ("رقم العقد", f"{acte['year']}/{int(acte['num']):04d}"
             + (f" (ملحق {int(acte['bis'])})" if acte.get("bis") else "")),
            ("تاريخ العقد", _fmt_date(acte["act_date"])),
            ("نوع العقد", self.depot_view(depot_id)["type"].get("label_ar") or "—"),
            ("الأطراف", f"{depot['party1']} / {depot['party2']}"),
            ("الوثيقة المسلَّمة", delivery["doc_kind"]),
            ("المستلم", delivery["recipient"]),
            ("تاريخ التسليم", str(delivery["delivered_at"])[:19].replace("T", " ")),
            ("مرجع التسليم", delivery["ref_no"] or "—"),
        ]
        if attestation:
            fields.append(("بصمة النسخة المعتمدة", attestation["docx_sha"][:32]))
        if delivery.get("note"):
            fields.append(("ملاحظة التسليم", delivery["note"]))
        digest = (attestation or {}).get("docx_sha", "")[:32] or acte.get("chain_hash", "")[:32]
        return {
            "office_name": office.get("name_ar") or "",
            "office_line": office_line,
            "document_title": "وصل تسليم وثيقة",
            "subtitle": "" if print_no == 1 else f"نسخة معادة رقم {print_no}",
            "statement": "أقرّ أنا الموقّع أدناه باستلام الوثيقة الموصوفة أعلاه، "
                         "وأتحمّل مسؤولية حفظها.",
            "fields": fields,
            "note": "يُسلَّم هذا الوصل مع الوثيقة، ويُحفظ أصلُه في ملف العقد.",
            "signature_labels": ["توقيع المستلم", "خاتم المكتب"],
            "footer": "لا يُعتدّ بهذا الوصل بلا توقيع المستلم. "
                      "أي كشط أو تعديل يُبطله.",
            "print_no": print_no,
            "digest": digest,
            "issued_at": str(issued_at)[:16].replace("T", " "),
        }

    def _receipt_prints(self, acte_id: int, delivery_id: int | None = None) -> list[dict]:
        """طبعات الوصولات لهذا العقد (ويمكن حصرها في تسليم واحد).

        الربط بين الطبعة وتسليمها يأتي من سطر التدقيق نفسه (`delivery=…`)، فإذا
        ضاع التدقيق لا يُنسب وصل إلى تسليم آخر بالحدس.
        """
        rows = [row for row in self.files.for_acte(acte_id)
                if row["doc_type"] == "wasl_taslim"]
        if not rows:
            return []
        owners: dict[str, str] = {}
        for entry in self.audit.entries(2000):
            if entry["action"] not in {"delivery.receipt", "delivery.receipt_reprint"}:
                continue
            detail = entry["detail"] or ""
            digest = re.search(r"sha256=([0-9a-f]{16})", detail)
            owner = re.search(r"delivery=(\d+)", detail)
            if digest:
                owners[digest.group(1)] = owner.group(1) if owner else ""
        if delivery_id is not None:
            wanted = str(int(delivery_id))
            rows = [row for row in rows
                    if owners.get(str(row["sha256"])[:16]) == wanted]
        rows.sort(key=lambda row: (str(row["created_at"]), int(row["id"])))
        return rows

    def receipt_history(self, depot_id: int, delivery_id: int) -> list[dict]:
        """كل طبعات وصل تسليم معيّن: رقمها، وقتها، وبصمتها."""
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        delivery = self.deliveries.get(delivery_id)
        if not delivery or delivery["acte_id"] != acte["id"]:
            raise EngineError(f"لا يوجد تسليم رقم {delivery_id} لهذا العقد")
        out = []
        for index, row in enumerate(self._receipt_prints(acte["id"], delivery_id), start=1):
            out.append({"print_no": index, "id": row["id"], "at": row["created_at"],
                        "sha256": row["sha256"], "bytes": row["bytes"],
                        "reprint": index > 1})
        return out

    def verify_archive_for(self, depot_id: int) -> dict:
        """فحص حزمة أرشيف ملف واحد من دون فحص المكتب كله."""
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        folder = f"{acte['year']}/{int(acte['num']):04d}"
        if not (self.vault.root / "archive" / folder / "manifest.json").exists():
            return {"folder": folder, "ok": False, "reason": "no-package",
                    "files": 0, "bad": []}
        return self.verify_archive(folder)

    def archive_package(self, depot_id: int) -> dict:
        """REQ-DOC-01 / ARCH-01: حزمة أرشيف واحدة تشمل كل مكوّنات العقد.

        المحتوى: الوثائق المولَّدة + **المرفقات الأصلية** + مراجع التسجيل والشهر +
        سجلات التسليم + الإعتمادات + فروق الإصدارات + سجل التدقيق + manifest بالبصمات.
        (البحث النصّي عبر OCR غير منفَّذ — مذكور كفجوة، لا يُدّعى.)
        """
        self._require("archive")
        acte = self.actes.by_depot(depot_id)
        if not acte:
            raise EngineError("لا يوجد عقد مفهرس")
        attachments = self.verify_attachments(depot_id)
        if not attachments["ok"]:
            raise EngineError("أرشفة مرفوضة: مرفق مفقود أو بصمته مختلفة")
        folder = f"{acte['year']}/{acte['num']:04d}"
        target_dir = self.vault.root / "archive" / folder
        target_dir.mkdir(parents=True, exist_ok=True)
        manifest: list[dict] = []

        def _write(name: str, payload: bytes, kind: str) -> None:
            digest = self.vault.put(f"archive/{folder}/{name}", payload)
            manifest.append({"file": name, "kind": kind, "sha256": digest,
                             "bytes": len(payload)})
            self.archives.create(acte_id=acte["id"], folder=folder,
                                 rel_path=f"archive/{folder}/{name}", sha256=digest,
                                 created_at=utcnow())

        # 1) الوثائق المولَّدة (الرسمية)
        for row in self.files.for_depot(depot_id, mode="official"):
            payload = self.vault.read(row["rel_path"])
            _write(f"doc_{row['doc_type']}_{row['uuid'][:8]}.docx", payload, "generated")

        # 2) المرفقات الأصلية
        for doc in self.depot_docs.for_depot(depot_id):
            if not doc["stored_uuid"]:
                continue
            payload = self.document_bytes(doc["id"])
            ext = {"application/pdf": "pdf", "image/jpeg": "jpg",
                   "image/png": "png"}.get(doc["mime"], "bin")
            _write(f"src_{doc['id']}_{doc['stored_uuid'][:8]}.{ext}", payload, "attachment")

        # 3) السجلات (تسجيل/شهر/تسليم/إعتماد/إصدارات/تدقيق)
        records = {
            "acte": {k: acte[k] for k in ("id", "num", "year", "bis", "act_date",
                                          "pages", "repertoire")},
            "integrations": self.integrations.for_acte(acte["id"]),
            "deliveries": self.deliveries.for_acte(acte["id"]),
            "attestations": self.attestations.all_for_acte(acte["id"]),
            "revisions": self.revision_history(depot_id),
            "documents": self.depot_docs.for_depot(depot_id),
            "numbering": {"chain_seq": acte["chain_seq"],
                          "chain_hash": acte["chain_hash"],
                          "chain_prev": acte["chain_prev"]},
        }
        _write("records.json", json.dumps(records, ensure_ascii=False, indent=2,
                                         default=str).encode("utf-8"), "records")

        audit_rows = self.db.query(
            "SELECT * FROM audit_log WHERE entity='acte' AND entity_id=? ORDER BY id",
            (str(acte["id"]),))
        audit_ok, audit_msg = self.verify_audit()
        _write("audit.json", json.dumps(
            {"chain_ok": audit_ok, "message": audit_msg,
             "entries": [dict(r) for r in audit_rows]},
            ensure_ascii=False, indent=2).encode("utf-8"), "audit")

        manifest_payload = json.dumps(
            {"acte": acte["repertoire"], "files": manifest,
             "attachments_ok": attachments["ok"]},
            ensure_ascii=False, indent=2).encode("utf-8")
        manifest_sha = self.vault.put(f"archive/{folder}/manifest.json", manifest_payload)
        # ختم مستقل عن ملف الـmanifest: بصمته محفوظة في القاعدة وفي سجل التدقيق،
        # فالعبث بالـmanifest نفسه لا يمرّ (ARCH-01).
        self.archive_seals.create(acte_id=acte["id"], folder=folder,
                                  manifest_sha256=manifest_sha, files=len(manifest),
                                  created_at=utcnow())
        self.audit.append("local", "archive.package", "acte", acte["id"],
                          f"folder={folder} files={len(manifest)} manifest={manifest_sha[:16]}",
                          "REQ-DOC-01")
        self._try_advance(depot_id, lifecycle.ARCHIVED)
        return {"folder": folder, "files": len(manifest),
                "attachments": sum(1 for m in manifest if m["kind"] == "attachment"),
                "generated": sum(1 for m in manifest if m["kind"] == "generated"),
                "manifest_sha256": manifest_sha}

    def verify_archive(self, folder: str) -> dict:
        """تحقّق دوري من سلامة الأرشيف (ARCH-01): كل ملف مقابل بصمته في manifest."""
        target_dir = self.vault.root / "archive" / folder
        manifest_path = target_dir / "manifest.json"
        if not manifest_path.exists():
            raise EngineError("لا توجد حزمة أرشيف بهذا المسار")
        # البصمات محسوبة على النص الصريح؛ لذلك تُقرأ الملفات عبر الخزنة (تفكّ التشفير)
        manifest_raw = self.vault.read(f"archive/{folder}/manifest.json")
        manifest = json.loads(manifest_raw.decode("utf-8"))
        bad = []
        for item in manifest["files"]:
            try:
                payload = self.vault.read(f"archive/{folder}/{item['file']}")
            except FileNotFoundError:
                bad.append({"file": item["file"], "reason": "missing"})
                continue
            except Exception as exc:  # noqa: BLE001
                bad.append({"file": item["file"], "reason": f"unreadable: {exc}"})
                continue
            if sha256_hex(payload) != item["sha256"]:
                bad.append({"file": item["file"], "reason": "hash-mismatch"})
        seal = self.archive_seals.find_one("folder=?", (folder,))
        if seal is None:
            bad.append({"file": "manifest.json", "reason": "no-seal"})
        elif sha256_hex(manifest_raw) != seal["manifest_sha256"]:
            bad.append({"file": "manifest.json", "reason": "manifest-mismatch"})
        elif len(manifest["files"]) != int(seal["files"]):
            bad.append({"file": "manifest.json", "reason": "file-count-mismatch"})
        return {"folder": folder, "files": len(manifest["files"]),
                "bad": bad, "ok": not bad,
                "sealed": seal is not None,
                "manifest_sha256": sha256_hex(manifest_raw)}

    def _try_advance(self, depot_id: int, target: str) -> None:
        gate = self.evaluate(depot_id, target)
        if gate:
            self.advance(depot_id, target)

    # ---------------------------------------------------------------- library
    def install_library(self) -> library.InstallResult:
        return library.install(self.db, self.source_dir, self.lib_dir, self.templates)

    def parity(self) -> dict:
        return library.parity_report(self.templates, self.source_dir, self.lib_dir)

    def template_status(self) -> list[dict]:
        return self.templates.all()


    # ------------------------------------------------------------------ LEG-01
    def compliance_status(self, window_days: int | None = None) -> dict:
        """Legal deadlines as a tracked obligation, not a decorative reminder.

        The reference system only shows alerts; here every indexed act gets a
        day counter and a risk flag once the registration/publication window is
        exceeded (window configurable, default from settings, 30 days).
        """
        window = window_days or int(self.settings.get("legal.window_days", "30") or 30)
        today = date.today()
        rows: list[dict] = []
        for acte in self.actes.all():
            try:
                act_date = date.fromisoformat(str(acte["act_date"])[:10])
            except ValueError:
                continue
            age = (today - act_date).days
            registered = bool(self.integrations.for_acte(acte["id"], "registration"))
            published = bool(self.integrations.for_acte(acte["id"], "publication"))
            at_risk = age > window and not registered
            rows.append({
                "acte_id": acte["id"], "repertoire": acte["repertoire"],
                "act_date": acte["act_date"], "days_elapsed": age,
                "registered": registered, "published": published,
                "at_risk": at_risk, "window_days": window,
                "remaining": max(0, window - age),
            })
        return {"window_days": window,
                "at_risk": [r for r in rows if r["at_risk"]],
                "items": rows}

    def monthly_report(self) -> dict:
        """Monthly compliance report (LEG-01): per month, counts + at-risk list."""
        status = self.compliance_status()
        monthly: dict[str, dict] = {}
        for row in status["items"]:
            month = str(row["act_date"])[:7]
            bucket = monthly.setdefault(month, {"acts": 0, "registered": 0,
                                                "published": 0, "at_risk": 0})
            bucket["acts"] += 1
            bucket["registered"] += 1 if row["registered"] else 0
            bucket["published"] += 1 if row["published"] else 0
            bucket["at_risk"] += 1 if row["at_risk"] else 0
        return {"window_days": status["window_days"],
                "months": dict(sorted(monthly.items())),
                "at_risk": status["at_risk"]}

    # ------------------------------------------------------------------ AUD-01
    def export_audit(self, dest: pathlib.Path | str, depot_id: int | None = None) -> dict:
        """تصدير تدقيقي قابل للتحقق: السلسلة + الإصدارات + فروق النصوص والأسباب."""
        dest = pathlib.Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        entries = [dict(r) for r in self.db.query(
            "SELECT * FROM audit_log ORDER BY id")]
        payload: dict = {
            "exported_at": utcnow(),
            "entries": entries,
            "chain": dict(zip(("ok", "message"), self.verify_audit())),
            "numbering_chain": self.verify_numbering_chain(),
        }
        if depot_id is not None:
            acte = self.actes.by_depot(depot_id)
            draft_ids = [d["id"] for d in self.brouillons.versions_by_depot(depot_id)]
            revisions = []
            for draft_id in draft_ids:
                for row in self.db.query(
                        "SELECT * FROM revision WHERE brouillon_id=? ORDER BY id",
                        (draft_id,)):
                    revisions.append(dict(row))
            if draft_ids or acte:
                payload["depot"] = {
                    "acte": dict(acte) if acte else None,
                    "attestations": self.attestations.all_for_depot(depot_id),
                    "revisions": revisions,
                    "history": self.revision_history(depot_id),
                }
        blob = json.dumps(payload, ensure_ascii=False, indent=2,
                          default=str).encode("utf-8")
        envelope = {
            "format": "ce-audit-1",
            "entries": len(entries),
            "sha256": sha256_hex(blob),
            "chain_ok": payload["chain"]["ok"],
        }
        dest.write_text(json.dumps({**envelope, "payload": payload},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
        self.audit.append("local", "audit.export", "system", 0,
                          f"file={dest.name} sha256={envelope['sha256'][:16]}…",
                          "REQ-AUD-01")
        return {"path": str(dest), "entries": len(entries),
                "sha256": envelope["sha256"], "chain_ok": envelope["chain_ok"]}

    # ------------------------------------------------------------ VAR-03 index
    def clause_index(self) -> list[dict]:
        """Central clause index over the literal texts (REQ-VAR-03).

        The index is built from the stored clause rows; the text itself is never
        normalised or rewritten — it is copied verbatim, so a search hit is
        byte-identical to the source clause.
        """
        rows = [dict(r) for r in self.db.query(
            "SELECT c.id, c.modele_id, c.position, c.title, c.body, m.label AS modele "
            "FROM clause c LEFT JOIN act_modele m ON m.id = c.modele_id "
            "ORDER BY m.label, c.position")]
        return rows

    def search_clauses(self, query: str, limit: int = 50) -> list[dict]:
        q = (query or "").strip()
        if not q:
            return []
        rows = [dict(r) for r in self.db.query(
            "SELECT c.id, c.modele_id, c.position, c.title, c.body, m.label AS modele "
            "FROM clause c LEFT JOIN act_modele m ON m.id = c.modele_id "
            "WHERE c.title LIKE ? OR c.body LIKE ? ORDER BY m.label, c.position LIMIT ?",
            (f"%{q}%", f"%{q}%", limit))]
        return rows

    def clause_usage(self, text: str) -> int:
        """How often a clause text is reused across modèles (verbatim count)."""
        return sum(1 for row in self.clause_index() if row["body"] == text)

    # ------------------------------------------------------------------ OPS-01
    COUNTED_TABLES = ("depot", "acte", "brouillon", "brouillon_variable",
                      "revision", "depot_document", "generated_file",
                      "attestation", "signing_date", "delivery", "integration_ref",
                      "audit_log")

    def _db_snapshot(self) -> tuple[bytes, dict]:
        """لقطة **متسقة** من القاعدة عبر SQLite Online Backup API.

        نسخ ملف `engine.db` بـ``read_bytes`` يفقد كل ما لم يُدمج بعد من ملف WAL
        (وضع WAL هو الافتراضي هنا)، وقد يُنتج نسخة بلا جداول إطلاقًا. الـBackup API
        يقرأ عبر معاملة قارئ واحدة، فتشمل اللقطة كل المعاملات المثبَّتة.
        """
        import sqlite3
        memory = sqlite3.connect(":memory:")
        try:
            self.db.conn.backup(memory)
            counts: dict[str, int] = {}
            for table in self.COUNTED_TABLES:
                try:
                    counts[table] = int(
                        memory.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                except sqlite3.Error:
                    counts[table] = -1          # جدول غير موجود في هذه القاعدة
            try:
                payload = memory.serialize()
            except AttributeError:              # pragma: no cover - Python < 3.11
                import tempfile
                with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as fh:
                    tmp = pathlib.Path(fh.name)
                disk = sqlite3.connect(tmp)
                try:
                    memory.backup(disk)
                finally:
                    disk.close()
                payload = tmp.read_bytes()
                tmp.unlink(missing_ok=True)
        finally:
            memory.close()
        return payload, counts

    def backup(self, dest: pathlib.Path | str, dest_is_zip: bool = False) -> dict:
        """نسخة احتياطية: قاعدة (لقطة متسقة) + خزنة + manifest بالبصمات.

        إذا كان التشفير مفعّلًا فالنسخة **دائمًا** مشفّرة: لا تُوفَّر نسخة ZIP
        صريحة، لأنها كانت واجهة تجاوز واضحة لتشفير النسخ (P1 في الجولة الثالثة).
        """
        import io as _io
        import zipfile
        dest = pathlib.Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        manifest: list[dict] = []
        buffer = _io.BytesIO()
        payload, counts = self._db_snapshot()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("engine.db", payload)
            manifest.append({"path": "engine.db", "sha256": sha256_hex(payload),
                             "bytes": len(payload)})
            for path in sorted(self.vault.root.rglob("*")):
                if path.is_symlink():
                    raise EngineError("لا يمكن نسخ الخزنة مع وجود رابط رمزي: " + str(path))
                if not path.is_file():
                    continue
                payload = path.read_bytes()
                rel = path.relative_to(self.data_dir).as_posix()
                zf.writestr(rel, payload)
                manifest.append({"path": rel, "sha256": sha256_hex(payload),
                                 "bytes": len(payload)})
            zf.writestr("manifest.json", json.dumps(
                {"files": manifest, "counts": counts,
                 "schema_version": db_module.SCHEMA_VERSION,
                 "created_at": utcnow()}, ensure_ascii=False, indent=2))
        inner = buffer.getvalue()

        if self.keyring.configured and dest_is_zip:
            raise EngineError(
                "التشفير مفعّل: لا تُنشأ نسخة ZIP غير مشفّرة. "
                "النسخة الاحتياطية تُكتب دائمًا حاوية .ceb مشفّرة "
                "(لا يوجد مسار تصدير صريح في هذه النسخة).")
        if not self.keyring.configured:
            dest.write_bytes(inner)
            encrypted = False
        else:
            salt = base64.b64decode(self.settings.get("crypto.kdf_salt"))
            wrapped = base64.b64decode(self.settings.get("crypto.wrapped_dek"))
            iterations = int(str(self.settings.get("crypto.kdf")).split("$")[1])
            container = crypto.pack_backup_container(
                self.keyring.require_unlocked(), salt, wrapped, iterations, inner,
                {"files": len(manifest), "created_at": utcnow(),
                 "scheme_db": "field-level"})
            dest.write_bytes(container)
            encrypted = True
        self.audit.append("local", "system.backup", "system", 0,
                          f"{dest.name} files={len(manifest)} encrypted={int(encrypted)}",
                          "REQ-OPS-01")
        warning = None if encrypted else (
            "نسخة غير مشفّرة: التشفير غير مفعّل أصلًا في هذه القاعدة")
        return {"path": str(dest), "files": len(manifest), "encrypted": encrypted,
                "warning": warning,
                "bytes": dest.stat().st_size, "sha256": sha256_hex(dest.read_bytes()),
                "counts": counts}

    @staticmethod
    def restore_backup(src: pathlib.Path | str, target_dir: pathlib.Path | str,
                       passphrase: str | None = None) -> dict:
        """Validate the complete archive in an isolated staging directory before publication."""
        import io
        import stat
        import tempfile
        import zipfile

        src = pathlib.Path(src)
        target = pathlib.Path(target_dir)
        if target.is_symlink() or (target.exists() and (not target.is_dir() or any(target.iterdir()))):
            raise EngineError("مجلد الاستعادة يجب أن يكون جديدًا أو فارغًا، ولا يجوز الكتابة فوق بيانات موجودة")
        # Prevent unlimited memory or decompression use on imported backups.
        max_archive, max_file, max_total, max_entries = 1024**3, 2 * 1024**3, 4 * 1024**3, 10000
        if src.stat().st_size > max_archive:
            raise EngineError("حجم النسخة يتجاوز الحد المسموح للاستعادة")
        blob = src.read_bytes()
        if crypto.is_sealed(blob) or blob.startswith(crypto.MAGIC_BACKUP):
            if not passphrase:
                raise EngineError("نسخة مشفّرة: عبارة المرور مطلوبة")
            inner, header = crypto.unpack_backup_container(blob, passphrase)
        else:
            inner, header = blob, {"format": "plain"}

        def safe_name(name: str) -> bool:
            if not isinstance(name, str) or not name or "\\" in name or "\x00" in name:
                return False
            parts = name.split("/")
            return (all(part not in {"", ".", ".."} and ":" not in part for part in parts)
                    and (name in {"engine.db", "manifest.json"} or
                         (len(parts) >= 2 and parts[0] == "vault")))

        try:
            with zipfile.ZipFile(io.BytesIO(inner)) as zf:
                entries = zf.infolist()
                names = [entry.filename for entry in entries]
                if not entries or len(entries) > max_entries or len(set(names)) != len(names):
                    raise EngineError("أعضاء النسخة مكررة أو تتجاوز الحد المسموح")
                if "manifest.json" not in names or "engine.db" not in names:
                    raise EngineError("النسخة لا تحتوي ملف البيانات أو بيان المحتويات")
                total = 0
                for entry in entries:
                    mode = (entry.external_attr >> 16) & 0xFFFF
                    file_type = stat.S_IFMT(mode)
                    if (not safe_name(entry.filename) or entry.is_dir() or
                            file_type not in (0, stat.S_IFREG) or entry.flag_bits & 1):
                        raise EngineError("تحتوي النسخة مسارًا أو نوع ملف غير آمن")
                    total += entry.file_size
                    if entry.file_size > max_file or total > max_total:
                        raise EngineError("حجم محتويات النسخة يتجاوز الحد المسموح للاستعادة")
                info = zf.getinfo("manifest.json")
                if info.file_size > 8 * 1024 * 1024:
                    raise EngineError("بيان محتويات النسخة كبير جدًا")
                parsed = json.loads(zf.read(info))
                if isinstance(parsed, dict):
                    manifest = parsed.get("files", [])
                    expected_counts = parsed.get("counts", {})
                    schema_version = parsed.get("schema_version", "")
                else:
                    manifest, expected_counts, schema_version = parsed, {}, ""
                if not isinstance(manifest, list) or not isinstance(expected_counts, dict):
                    raise EngineError("بيان محتويات النسخة غير صالح")
                if any(k not in Engine.COUNTED_TABLES or (v is not None and type(v) is not int)
                       for k, v in expected_counts.items()):
                    raise EngineError("عدادات النسخة غير صالحة")
                files = {}
                for item in manifest:
                    if not isinstance(item, dict):
                        raise EngineError("بيان محتويات النسخة غير صالح")
                    name, digest = item.get("path"), item.get("sha256")
                    if (not safe_name(name) or name == "manifest.json" or name in files or
                            not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                        raise EngineError("بيان محتويات النسخة يتضمن ملفًا غير صالح أو مكررًا")
                    files[name] = item
                if "engine.db" not in files or set(names) != set(files) | {"manifest.json"}:
                    raise EngineError("أعضاء النسخة لا تطابق بيان المحتويات")

                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(prefix=".matn-restore-", dir=target.parent) as tmp:
                    stage = pathlib.Path(tmp) / "contents"
                    stage.mkdir()
                    (stage / "manifest.json").write_bytes(zf.read(info))
                    import hashlib
                    for name, item in files.items():
                        dest = stage.joinpath(*name.split("/"))
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        digest = hashlib.sha256()
                        with zf.open(name) as source, dest.open("xb") as output:
                            while True:
                                chunk = source.read(1024 * 1024)
                                if not chunk:
                                    break
                                digest.update(chunk)
                                output.write(chunk)
                        if digest.hexdigest() != item["sha256"]:
                            raise EngineError(f"نسخة تالفة: الملف {name} لا يطابق بصمته")
                        if "bytes" in item and (type(item["bytes"]) is not int or item["bytes"] != dest.stat().st_size):
                            raise EngineError(f"نسخة تالفة: حجم الملف {name} غير مطابق")
                    content = Engine._verify_restored_content(stage, expected_counts)
                    if not content["ok"]:
                        raise EngineError("النسخة المستعادة لا تطابق محتوى النسخة عند أخذها: " +
                                          " | ".join(content["problems"]))
                    if target.is_symlink() or (target.exists() and (not target.is_dir() or any(target.iterdir()))):
                        raise EngineError("مجلد الاستعادة لم يعد فارغًا")
                    if target.exists():
                        target.rmdir()
                    os.replace(stage, target)
        except (zipfile.BadZipFile, UnicodeError, json.JSONDecodeError, KeyError, OSError) as exc:
            raise EngineError("النسخة الاحتياطية غير صالحة أو تعذرت استعادتها") from exc
        return {"restored_to": str(target), "files": len(manifest),
                "counts": content["counts"], "schema_version": schema_version,
                "header": {k: v for k, v in header.items() if k != "wrapped_dek"}}

    @staticmethod
    def _verify_restored_content(target: pathlib.Path, expected: dict) -> dict:
        """يتحقق من **المحتوى** (عقود/مسودات/متغيرات/مراجعات/مرفقات) لا من الأسماء."""
        import sqlite3
        problems: list[str] = []
        counts: dict[str, int] = {}
        db_file = target / "engine.db"
        if not db_file.exists():
            return {"ok": False, "counts": {}, "problems": ["engine.db مفقود"]}
        con = sqlite3.connect(db_file)
        try:
            check = con.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                problems.append(f"integrity_check: {check}")
            for table, want in expected.items():
                if want is None or want < 0:
                    continue
                try:
                    got = int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                except sqlite3.Error as exc:
                    problems.append(f"{table}: {exc}")
                    continue
                counts[table] = got
                if got != want:
                    problems.append(f"{table}: المتوقع {want} والموجود {got}")
        finally:
            con.close()
        return {"ok": not problems, "counts": counts, "problems": problems}

    def system_info(self) -> dict:
        office = self.office.get_office()
        return {
            "data_dir": str(self.data_dir),
            "vault": self.vault.usage(),
            "office_configured": bool(office["name_ar"]),
            "users_enabled": self.settings.users_enabled(),
            "ai_enabled": self.settings.ai_enabled(),
            "db_bytes": (self.data_dir / "engine.db").stat().st_size
            if (self.data_dir / "engine.db").exists() else 0,
        }


    # ====================================================================== #
    # مكتب الاستقبال: متابعة الملفات والنواقص (مرحلة المنتج 1)
    # ====================================================================== #
    def search_depots(self, query: str = "", state: str | None = None,
                      only_missing: bool = False, limit: int = 500) -> list[dict]:
        """بحث في الملفات بعد فكّ التشفير (الأسماء مشفّرة في القاعدة).

        البحث لا يجري في SQL على الأعمدة المشفّرة — النص المخزَّن ليس النص الظاهر.
        لذلك تُقرأ الصفوف عبر الطبقة (500 كحدّ)، ثم يُبحث في الذاكرة.
        """
        needle = (query or "").strip().lower()
        rows: list[dict] = []
        for depot in self.depots.all(order="received_at DESC, id DESC"):
            if state and depot["state"] != state:
                continue
            missing = self.missing_documents(depot["id"])
            if only_missing and not missing:
                continue
            haystack = " ".join(str(depot.get(key) or "") for key in
                                ("ref_no", "party1", "party2", "note", "received_at"))
            acte = self.actes.by_depot(depot["id"])
            if acte:
                haystack += f" {acte['repertoire']} {acte['num']} {acte['year']}"
            if needle and needle not in haystack.lower():
                continue
            rows.append({**depot, "missing": missing,
                         "missing_count": len(missing),
                         "docs_completeness": self.docs_completeness(depot["id"]),
                         "acte": acte})
            if len(rows) >= limit:
                break
        return rows

    # ------------------------------------------------------------------ متابعة النواقص
    def followup_settings(self) -> dict:
        """حدّ التأخر ومهلة التذكير والقناة الافتراضية — مصدرها الإعدادات."""
        def _int(key: str, default: int, low: int, high: int) -> int:
            raw = self.settings.get(key, str(default)) or str(default)
            try:
                value = int(raw)
            except ValueError:
                value = default
            return max(low, min(high, value))
        return {"stale_days": _int("followup.stale_days", DEFAULT_STALE_DAYS, 1, 365),
                "reminder_days": _int("followup.reminder_days", DEFAULT_REMINDER_DAYS, 1, 365),
                "channel": (self.settings.get("followup.channel", "هاتف") or "هاتف")}

    def set_followup_settings(self, stale_days: int | None = None,
                              reminder_days: int | None = None,
                              channel: str | None = None) -> dict:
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
        self.audit.append(actor.username, "followup.settings", "system", 0,
                          f"stale={stale_days} reminder={reminder_days} channel={channel}",
                          "REQ-LOC-01")
        return self.followup_settings()

    def log_followup(self, depot_id: int, kind: str = "call", contact: str = "",
                     outcome: str = "", note: str = "", next_action_at: str = "",
                     channel: str = "", actor: str | None = None) -> int:
        """يسجّل محاولة اتصال/إشعار. السجل إضافة فقط: لا تعديل ولا حذف بعده."""
        who = self._require("deposit.create")
        depot = self.depot(depot_id)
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
            depot_id=depot_id, kind=kind, channel=(channel or self.followup_settings()["channel"]),
            contact=contact.strip()[:120], outcome=outcome, note=note.strip()[:2000],
            next_action_at=(next_action_at or "")[:10],
            missing_count=len(missing), actor=actor or who.username, created_at=utcnow())
        self.audit.append(who.username, "followup.log", "depot", depot_id,
                          f"{kind}/{outcome or '-'} missing={len(missing)}",
                          "REQ-LOC-01")
        self.events.append({"event": "followup.log", "depot_id": depot_id,
                            "kind": kind, "outcome": outcome})
        return followup_id

    def followup_history(self, depot_id: int) -> list[dict]:
        return self.followups.for_depot(depot_id)

    def last_followup(self, depot_id: int) -> dict | None:
        return self.followups.last_for_depot(depot_id)

    def reminders(self, as_of: str | None = None) -> dict:
        """تذكيرات النواقص المستحقة اليوم.

        الاستحقاق بثلاثة أسباب، والأسبق يفوز: موعد متابعة محدَّد حان، أو انقضاء مهلة
        التذكير منذ آخر اتصال، أو ملف متأخر بلا أي اتصال مسجَّل.
        """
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
            rows.append({**row, "last_followup": last, "days_since_followup": days_since,
                         "reasons": reasons, "due_at": due_at,
                         "priority": len(row["missing"]) * 10 + row["days_waiting"]})
        rows.sort(key=lambda item: (-item["priority"], item["ref_no"]))
        return {"as_of": today.isoformat(), "policy": policy,
                "due": rows, "count": len(rows),
                "never_contacted": sum(1 for row in rows if not row["last_followup"])}

    # ====================================================================== #
    # فحص الجاهزية والاعتماد المباشر (بدون مرحلة REVIEW إلزامية)
    # ====================================================================== #
    def _readiness_checks(self, depot_id: int) -> list[dict]:
        """الفحوص الحيّة المستمرة التي تسبق الاعتماد، كل واحد بحالته ورسالته العربية."""
        ctx = self.lifecycle_context(depot_id)
        checked = []

        if ctx["unfilled_variables"] or ctx["typed_errors"]:
            message = "; ".join(filter(None, [
                ("متغيرات غير معبّأة: " + "، ".join(ctx["unfilled_variables"]))
                if ctx["unfilled_variables"] else "",
                ("قيم لا تطابق نوعها: " + "، ".join(ctx["typed_errors"]))
                if ctx["typed_errors"] else ""]))
            checked.append({"code": "variables", "status": "error", "message": message})
        else:
            checked.append({"code": "variables", "status": "ok",
                            "message": "كل المتغيرات معبّأة وصحيحة النوع"})

        render_issue = "; ".join(filter(None, [
            ("رموز قالب غير محلولة: " + "، ".join(ctx["render_unresolved"]))
            if ctx["render_unresolved"] else "",
            ("قيم فارغة في رموز إلزامية: " + "، ".join(ctx["render_empty"]))
            if ctx["render_empty"] else "",
            "نص قبل أول بند (#) — يُضاف في القالب" if ctx["preamble_present"] else ""]))
        checked.append({"code": "render", "status": "error" if render_issue else "ok",
                        "message": render_issue or "القالب يُصيَّر بلا رموز معلّقة"})

        if ctx["working_copy_verified"]:
            checked.append({"code": "working_copy", "status": "ok",
                            "message": "نسخة العمل محمَّلة ومطابقة لآخر تعديل"})
        else:
            checked.append({"code": "working_copy", "status": "error",
                            "message": ctx["working_copy_reason"] or "نسخة العمل غير محمّلة"})

        attachments = self.verify_attachments(depot_id)
        documents = []
        if ctx["missing_documents"]:
            documents.append("وثائق ناقصة (مطلوبة عند الفهرسة): " + "، ".join(ctx["missing_documents"]))
        if attachments["bad"]:
            documents.append("مرفقات غير سليمة: " +
                             "، ".join(b["label"] for b in attachments["bad"]))
        checked.append({"code": "documents", "status": "warning" if documents else "ok",
                        "message": "; ".join(documents) or "كل الوثائق المطلوبة مرفقة ببصمة"})

        if ctx["revision_attested"]:
            checked.append({"code": "attestation", "status": "ok",
                            "message": f"الإصدار {ctx['revision_no']} معتمَد ومجمَّد"})
        else:
            checked.append({"code": "attestation", "status": "warning",
                            "message": "الإصدار الحالي قيد التحرير ولم يُعتمَد بعد"})
        return checked

    def approval_queue(self) -> dict:
        """المسوّدات المحرَّرة وحالتها من حيث الجاهزية ونسخة العمل والاعتماد."""
        rows = []
        for depot in self.depots.all():
            if depot["state"] != lifecycle.DRAFTED or depot.get("is_approved"):
                continue
            draft = self.brouillons.by_depot(depot["id"])
            if not draft:
                continue
            gate = self.evaluate(depot["id"], lifecycle.APPROVED)
            checks = self._readiness_checks(depot["id"])
            ctx = self.lifecycle_context(depot["id"])
            wc = self.working_copy_status(depot["id"])
            draft_errors = [c for c in checks if c["code"] in {"variables", "render"} and c["status"] == "error"]
            rows.append({
                "depot_id": depot["id"],
                "ref_no": depot["ref_no"],
                "party1": depot["party1"],
                "party2": depot["party2"],
                "type_label": self.depot_view(depot["id"])["type"].get("label_ar") or "—",
                "received_at": depot["received_at"],
                "revision": ctx["revision_no"],
                "approvable": gate.ok,
                "needs_working_copy": (not draft_errors) and (not wc["up_to_date"]),
                "working_copy": wc,
                "blocking": list(gate.reasons),
                "checks": checks,
                "warnings": len([c for c in checks if c["status"] == "warning"]),
            })
        rows.sort(key=lambda r: (str(r["received_at"] or ""), r["depot_id"]))
        return {"rows": rows, "count": len(rows),
                "ready": len([r for r in rows if r["approvable"]])}

    # ====================================================================== #
    # المسار الزمني للملف (المرحلتان الرابعة والخامسة)
    # ====================================================================== #
    def _timeline_entities(self, depot_id: int) -> list[tuple[str, str]]:
        """كيانات هذا الملف في سلسلة التدقيق: الإيداع، المسوّدة، العقد."""
        pairs = [("depot", str(depot_id))]
        draft = self.brouillons.by_depot(depot_id)
        if draft:
            pairs.append(("brouillon", str(draft["id"])))
        acte = self.actes.by_depot(depot_id)
        if acte:
            pairs.append(("acte", str(acte["id"])))
        return pairs

    def timeline(self, depot_id: int, limit: int = 200) -> list[dict]:
        """ما جرى على هذا الملف، من سلسلة التدقيق نفسها، بترتيب الحدوث."""
        wanted = set(self._timeline_entities(depot_id))
        entries = [e for e in self.audit.entries(2000)
                   if (e["entity"], str(e["entity_id"])) in wanted]
        entries.sort(key=lambda e: e["id"])
        labels = TIMELINE_LABELS
        state_labels = lifecycle.LABELS_AR
        out = []
        for entry in entries[-limit:]:
            label = labels.get(entry["action"], entry["action"])
            detail = entry["detail"] or ""
            if entry["action"] in {"state.transition", "state.override"} and "→" in detail:
                target = detail.split("→", 1)[1].strip().split(" ")[0]
                label = f"{label}: {state_labels.get(target, target)}"
            out.append({"id": entry["id"], "at": entry["at"], "actor": entry["actor"],
                        "action": entry["action"], "label": label, "detail": detail,
                        "entity": entry["entity"], "entity_id": entry["entity_id"],
                        "req_ref": entry["req_ref"]})
        return out

    def timeline_summary(self, depot_id: int) -> dict:
        """ماذا بقي: الخطوة التالية المعلنة، وما ينقص الملف الآن."""
        depot = self.depot(depot_id)
        state = depot["state"]
        remaining = []
        if not depot.get("is_indexed"):
            missing = self.missing_documents(depot_id)
            if missing:
                remaining.append({"code": "documents",
                                  "label": "مرفقات اختيارية غير مرفوعة: " + "، ".join(missing)})
        draft = self.brouillons.by_depot(depot_id)
        if state in (lifecycle.DEPOSIT, lifecycle.READY, lifecycle.DRAFTED) and draft:
            ready = self.draft_readiness(depot_id)
            remaining.append({"code": "draft", "label": ready["headline"]})
        checks = self._readiness_checks(depot_id) if draft else []
        for check in checks:
            if check["status"] == "error":
                remaining.append({"code": check["code"], "label": check["message"]})
        next_step = self.next_step(depot_id)
        chain_ok, _message = self.verify_audit()
        return {"depot_id": depot_id, "state": state,
                "state_label": lifecycle.LABELS_AR.get(state, state),
                "is_approved": bool(depot.get("is_approved")),
                "is_indexed": bool(depot.get("is_indexed")),
                "next_step": next_step,
                "next_step_label": lifecycle.LABELS_AR.get(next_step, next_step) if next_step else "",
                "remaining": remaining, "chain_ok": chain_ok,
                "steps": len(self.timeline(depot_id))}

    def drafts_ready(self) -> list[dict]:
        """مسوّدات اكتملت حقولها — قائمة عمل المحرّر."""
        out = []
        for depot in self.depots.all():
            if depot["state"] != lifecycle.DRAFTED or depot.get("is_approved"):
                continue
            if not self.brouillons.by_depot(depot["id"]):
                continue
            ready = self.draft_readiness(depot["id"])
            if ready["ok"]:
                out.append({"depot_id": depot["id"], "ref_no": depot["ref_no"],
                            "party1": depot["party1"], "party2": depot["party2"],
                            "headline": ready["headline"]})
        return out

    def work_queue(self, limit: int = 8) -> dict:
        """ما ينتظر عملًا الآن — الفعل بالعربية مع المرجع والسبب."""
        from . import today as today_module
        return today_module.summary(self, limit=limit)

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
                "depot_id": depot["id"], "ref_no": depot["ref_no"],
                "party1": depot["party1"], "party2": depot["party2"],
                "received_at": received, "state": depot["state"],
                "missing": missing, "missing_count": len(missing),
                "days_waiting": age, "stale": age >= stale_days and bool(missing),
                "last_followup": self.followups.last_for_depot(depot["id"]),
            })
        waiting.sort(key=lambda row: (-row["missing_count"], -row["days_waiting"]))
        return {"by_state": by_state, "waiting": waiting,
                "stale_days": stale_days,
                "total": len(waiting),
                "with_missing": sum(1 for row in waiting if row["missing_count"]),
                "stale": sum(1 for row in waiting if row["stale"])}

    # ====================================================================== #
    # تشفير في حالة السكون (ADR-011)
    # ====================================================================== #
    def setup_encryption(self, passphrase: str) -> dict:
        """تفعيل التشفير لأول مرة: يولّد مفتاح بيانات ويلفّه بعبارة المرور."""
        if self.keyring.configured:
            raise EngineError("التشفير مفعّل مسبقًا — استخدم unlock_encryption")
        self.keyring.setup(passphrase)
        migrated_files = self.vault.reencrypt_all()
        # الترحيل الإلزامي: صفوف كُتبت قبل التفعيل كانت نصوصًا واضحة في القاعدة
        migrated_rows = self.encrypt_existing_pii()
        remaining = self.vault.inventory()["plaintext"]
        if remaining:
            raise EngineError(
                "ترحيل غير مكتمل: ملفات ما زالت غير مشفّرة: " + ", ".join(remaining[:5]))
        self.audit.append(
            "local", "crypto.setup", "system", 0,
            f"scheme={crypto.scheme_name()} files={migrated_files} rows={migrated_rows}",
            "SEC-06")
        return {"scheme": crypto.scheme_name(), "migrated_files": migrated_files,
                "migrated_rows": migrated_rows}

    def unlock_encryption(self, passphrase: str) -> bool:
        """فتح الخزنة — والمحاولة الفاشلة تُسجَّل أيضًا (SEC-06).

        السجل يحفظ **الحدث** لا السرّ: من جرّب على جهاز المكتب يترك أثرًا،
        ولا تُكتب عبارة المرور ولا بصمتها في أي حالة.
        """
        try:
            self.keyring.unlock(passphrase)
        except Exception:
            self.audit.append("local", "crypto.unlock_failed", "system", 0,
                              "wrong passphrase", "SEC-06")
            raise
        self.audit.append("local", "crypto.unlock", "system", 0, "ok", "SEC-06")
        return True

    # ------------------------------------------------------ القفل عند الترك
    def idle_lock_minutes(self) -> int:
        """دقائق الترك قبل القفل التلقائي؛ 0 = معطّل (افتراض المكتب)."""
        raw = self.settings.get("security.idle_lock_minutes") or "0"
        try:
            return max(0, int(raw))
        except ValueError:
            return 0

    def set_idle_lock_minutes(self, minutes: int) -> int:
        value = int(minutes)
        if value < 0 or value > 240:
            raise EngineError("مدة القفل عند الترك بين 0 و240 دقيقة (0 = معطّل)")
        self.settings.set("security.idle_lock_minutes", str(value))
        self.audit.append("local", "security.idle_lock", "system", 0,
                          f"minutes={value}", "SEC-06")
        return value

    #: جداول تمنع المُشغِّلات تعديل صفوفها (الإشهاد — REQ-VER-01)، فتُرحَّل بإعادة
    #: بناء الجدول لا بتحديث صفوفه.
    IMMUTABLE_PII_TABLES = ("attestation", "audit_log")

    def encrypt_existing_pii(self) -> int:
        """ترحيل بيانات كُتبت قبل تفعيل التشفير (نصوص واضحة في القاعدة).

        يُنفَّذ عبر SQL مباشر لأن طبقة الحماية تفترض قيمة مشفّرة عند التحديث.
        الجداول ذات المُشغِّلات المانعة تُعاد بناؤها: نسخ القيم مختومة إلى جدول
        جديد، ثم استبدال القديم، ثم إعادة إنشاء المُشغِّلات نفسها من تعريفها
        المخزَّن — فلا تُفقد الحصانة ولا البيانات.
        """
        from .crypto import PII_COLUMNS
        self.keyring.require_unlocked()
        migrated = 0
        for table, cols in PII_COLUMNS.items():
            present = {row[1] for row in
                       self.db.conn.execute(f"PRAGMA table_info('{table}')")}
            if not present:
                continue
            readable = [col for col in cols if col in present]
            if table == "audit_log":
                migrated += self._reseal_audit_chain(readable)
                continue
            if table in self.IMMUTABLE_PII_TABLES:
                migrated += self._reseal_immutable(table, readable)
                continue
            for row in self.db.conn.execute(
                    f"SELECT id, {', '.join(readable)} FROM {table}"):
                updates = {}
                for col in readable:
                    value = row[col]
                    if isinstance(value, str) and value and not crypto.is_sealed_text(value):
                        updates[col] = self.keyring.encrypt_text(value, f"{table}.{col}")
                if updates:
                    assignments = ", ".join(f"{k}=?" for k in updates)
                    self.db.conn.execute(
                        f"UPDATE {table} SET {assignments} WHERE id=?",
                        (*updates.values(), row["id"]))
                    migrated += 1
        self.audit.append("local", "crypto.migrate_pii", "system", 0,
                          f"rows={migrated}", "SEC-06")
        return migrated

    def _reseal_audit_chain(self, cols: list[str]) -> int:
        """يختم تفاصيل سجل التدقيق القديمة ويُعيد ربط السلسلة على المخزَّن.

        السطور القديمة كانت بصماتها محسوبة على النص الصريح؛ بعد الختم لا بد من
        إعادة حساب البصمة و`prev_hash` بالترتيب نفسه، وإلا بدا السجل مخترقًا بعد
        ترقية مشروعة. تُسجَّل العملية نفسها في السجل بعد إتمامها.
        """
        rows = self.db.raw_rows("SELECT * FROM audit_log ORDER BY id")
        if not rows:
            return 0
        pending = [row for row in rows if isinstance(row["detail"], str) and row["detail"]
                   and not crypto.is_sealed_text(row["detail"])]
        if not pending:
            return 0
        triggers = [row[0] for row in self.db.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='audit_log'")
            if row[0]]
        for sql in triggers:
            name = sql.split("TRIGGER", 1)[1].split()[0].strip('"')
            self.db.conn.execute(f'DROP TRIGGER IF EXISTS "{name}"')
        prev = "GENESIS"
        for row in rows:
            detail = row["detail"]
            if isinstance(detail, str) and detail and not crypto.is_sealed_text(detail):
                detail = self.keyring.encrypt_text(detail, "audit_log.detail")
            payload = (f"{prev}|{row['at']}|{row['actor']}|{row['action']}|"
                       f"{row['entity']}|{row['entity_id']}|{detail}|{row['req_ref']}")
            entry = sha256_hex(payload.encode("utf-8"))
            self.db.conn.execute(
                "UPDATE audit_log SET detail=?, prev_hash=?, entry_hash=? WHERE id=?",
                (detail, prev, entry, row["id"]))
            prev = entry
        for sql in triggers:
            self.db.conn.execute(sql)
        return len(pending)

    def _reseal_immutable(self, table: str, cols: list[str]) -> int:
        """يعيد بناء جدول محصَّن بختم أعمدة PII، ويُعيد مُشغِّلاته كما كانت."""
        if not cols:
            return 0
        rows = self.db.conn.execute(f"SELECT * FROM {table}").fetchall()
        pending = [row for row in rows
                   if any(isinstance(row[col], str) and row[col]
                          and not crypto.is_sealed_text(row[col]) for col in cols)]
        if not pending:
            return 0
        ddl = self.db.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
            (table,)).fetchone()[0]
        triggers = [row[0] for row in self.db.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name=?",
            (table,)).fetchall() if row[0]]
        tmp = f"_{table}_reseal"
        self.db.conn.execute(f"DROP TABLE IF EXISTS {tmp}")
        self.db.conn.execute(
            ddl.replace(f'CREATE TABLE "{table}"', f'CREATE TABLE "{tmp}"', 1)
               .replace(f"CREATE TABLE {table}", f"CREATE TABLE {tmp}", 1)
               .replace(f"CREATE TABLE IF NOT EXISTS {table}",
                        f"CREATE TABLE IF NOT EXISTS {tmp}", 1))
        names = [row[1] for row in self.db.conn.execute(f"PRAGMA table_info('{tmp}')")]
        marks = ", ".join("?" for _ in names)
        self.db.conn.execute("PRAGMA foreign_keys=OFF")
        try:
            for row in rows:
                values = []
                for name in names:
                    value = row[name]
                    if name in cols and isinstance(value, str) and value \
                            and not crypto.is_sealed_text(value):
                        value = self.keyring.encrypt_text(value, f"{table}.{name}")
                    values.append(value)
                self.db.conn.execute(
                    f"INSERT INTO {tmp} ({', '.join(names)}) VALUES ({marks})", values)
            self.db.conn.execute(f"DROP TABLE {table}")
            self.db.conn.execute(f"ALTER TABLE {tmp} RENAME TO {table}")
            for sql in triggers:
                self.db.conn.execute(sql)
        finally:
            self.db.conn.execute("PRAGMA foreign_keys=ON")
        return len(pending)

    @property
    def locked(self) -> bool:
        """هل القاعدة مشفّرة ومقفلة الآن (تحتاج عبارة المرور قبل أي قراءة)؟"""
        return self.keyring.configured and not self.keyring.unlocked

    def lock_encryption(self) -> None:
        self.keyring.lock()

    def rotate_passphrase(self, current: str, new: str,
                          actor: str = "local") -> dict:
        """تغيير عبارة المرور مع التحقق: لا يُقبل التدوير إن لم تُفتح القديمة.

        الترتيب مقصود: التحقق أولًا، ثم إعادة لفّ مفتاح البيانات — فشل التحقق
        لا يترك الخزنة في حالة نصف مدوَّرة.
        """
        if self.settings.get("security.auto_vault.id"):
            raise EngineError("لا يمكن تغيير رمز الاسترداد من إعدادات الخزنة القديمة")
        if not self.keyring.configured:
            raise EngineError("التشفير غير مفعّل — لا عبارة مرور لتغييرها")
        if len((new or "").strip()) < 8:
            raise EngineError("عبارة المرور الجديدة قصيرة: 8 محارف على الأقل")
        try:
            self.keyring.change_passphrase(current, new)
        except (ValueError, CryptoError) as exc:
            raise EngineError("عبارة المرور الحالية غير صحيحة") from exc
        self.keyring.lock()
        try:
            self.keyring.unlock(new)
        except (ValueError, CryptoError) as exc:      # pragma: no cover - دفاع
            raise EngineError("تعذّر التحقق من عبارة المرور الجديدة") from exc
        self.audit.append(actor, "crypto.rotate", "system", 0,
                          f"scheme={crypto.scheme_name()} files_untouched=1", "SEC-06")
        return {"rotated": True, "scheme": crypto.scheme_name()}

    # ====================================================================== #
    # فحص الصحة (مصدر واحد لكل الواجهات)
    # ====================================================================== #
    def _archive_folders(self) -> list[str]:
        root = self.vault.root / "archive"
        if not root.exists():
            return []
        return sorted(p.relative_to(root).as_posix()
                      for p in root.rglob("*")
                      if p.is_dir() and (p / "manifest.json").exists())

    def health_check(self, allow_unencrypted: bool = False) -> dict:
        """حكم واحد على النظام: السلسلة، الترقيم، المرفقات، الأرشيف، التشفير.

        ``allow_unencrypted`` لبيانات العرض فقط: يجعل «غير مفعّل» معلومة لا فشلًا،
        ولا يغيّر أي فحص آخر. الشاشة وسطر الأوامر يستهلكان هذا الحكم نفسه.
        """
        report: dict[str, Any] = {}
        checks: list[dict] = []

        def note(name: str, label: str, ok: bool, detail: str = "") -> None:
            checks.append({"name": name, "label": label,
                           "status": "ok" if ok else "error", "detail": detail})

        audit_ok, audit_msg = self.verify_audit()
        report["audit_chain"] = {"ok": audit_ok, "detail": audit_msg}
        note("audit_chain", "سلسلة التدقيق", audit_ok, audit_msg)

        chain = self.verify_numbering_chain()
        report["numbering_chain"] = chain
        note("numbering_chain", "سلسلة الترقيم", bool(chain["ok"]),
             f"{len(chain.get('issues', []))} ملاحظة" if not chain["ok"] else "")

        problems: list[dict] = []
        for depot in self.depots.all():
            result = self.verify_attachments(depot["id"])
            for problem in result.get("problems", []):
                problems.append({"depot": depot["id"], **problem})
        report["attachments"] = {"ok": not problems, "problems": problems}
        note("attachments", "مرفقات الملفات", not problems,
             f"{len(problems)} مرفقًا مخالفًا" if problems else "")

        archives = []
        for folder in self._archive_folders():
            result = self.verify_archive(folder)
            archives.append({"folder": folder, **result})
        identity = self.identity_status()
        report["identity"] = identity
        note("identity", "هوية المكتب", bool(identity["complete"]),
             "ناقص: " + "، ".join(identity["missing"]) if identity["missing"]
             else identity["name_ar"])

        report["archives"] = archives
        archives_ok = all(item["ok"] for item in archives)
        note("archives", "حزم الأرشيف", archives_ok,
             f"{len([a for a in archives if not a['ok']])} حزمة مخالفة"
             if not archives_ok else f"{len(archives)} حزمة سليمة")

        status = self.encryption_status()
        report["encryption"] = status
        if not status["configured"]:
            enc_ok = allow_unencrypted
            report["encryption_verdict"] = (
                "غير مفعّل — مسموح لبيانات العرض فقط" if allow_unencrypted
                else "غير مفعّل: لا يجوز إصدار حكم سليم على قاعدة غير مشفّرة")
        elif (status["vault_plaintext_files"] or status["pii_values"]
              or status["pii_unscanned"] or status["pii_unclassified"]):
            parts = []
            if status["vault_plaintext_files"]:
                parts.append(f"{status['vault_plaintext_files']} ملفًا غير مشفّر: "
                             + ", ".join(status["vault_plaintext_sample"]))
            if status["pii_values"]:
                parts.append(f"{status['pii_values']} قيمة شخصية صريحة في القاعدة: "
                             + ", ".join(status["pii_plaintext"][:5]))
            if status["pii_unscanned"]:
                parts.append("ما لم يُفحص: " + ", ".join(status["pii_unscanned"][:5]))
            if status["pii_unclassified"]:
                parts.append("جداول غير مصنَّفة: "
                             + ", ".join(status["pii_unclassified"][:5]))
            enc_ok = False
            report["encryption_verdict"] = " | ".join(parts)
        else:
            enc_ok = True
            report["encryption_verdict"] = "مفعّل وكل ملفات الخزنة مشفّرة"
        note("encryption", "التشفير", enc_ok, report["encryption_verdict"])

        report["roles_enabled"] = self.settings.users_enabled()
        report["checks"] = checks
        report["ok"] = all(check["status"] == "ok" for check in checks)
        return report

    def pii_inventory(self) -> dict:
        """جرد أعمدة PII: قيمة صريحة أو عمود لم يُفحص أو جدول غير مصنَّف = خرق.

        القاعدة التي أُغلقت بها ثغرة المراجعة: الجرد **لا ينجح** إن لم يفحص كل
        شيء. غياب الخطأ ليس دليل سلامة.
        """
        report = self.db.plaintext_pii()
        locations = [f"{item['table']}.{item['column']}#{item['row']}"
                     for item in report["locations"][:20]]
        ok = not report["locations"] and not report["unscanned"] \
            and not report["unclassified"]
        return {"plaintext_values": len(report["locations"]),
                "locations": locations,
                "unscanned": report["unscanned"],
                "unclassified": report["unclassified"],
                "checked": report["checked"],
                "ok": ok}

    def encryption_status(self) -> dict:
        """حالة حقيقية: تُفحص الملفات على القرص وأعمدة PII، لا مجرّد علم التفعيل."""
        inventory = self.vault.inventory()
        pii = self.pii_inventory()
        return {
            "configured": self.keyring.configured,
            "unlocked": self.keyring.unlocked,
            "scheme": crypto.scheme_name(),
            "vault_encrypted": inventory["encrypted"],
            "vault_files": inventory["files"],
            "vault_plaintext_files": len(inventory["plaintext"]),
            "vault_plaintext_sample": inventory["plaintext"][:10],
            "pii_values": pii["plaintext_values"],
            "pii_plaintext": pii["locations"],
            "pii_unscanned": pii["unscanned"],
            "pii_unclassified": pii["unclassified"],
            "pii_checked": pii["checked"],
            "pii_ok": pii["ok"],
        }

    # ====================================================================== #
    # مرفقات الوثائق الأصلية (REQ-VAL-01 / DOC-01)
    # ====================================================================== #
    ALLOWED_DOC_MIME = {"application/pdf", "image/jpeg", "image/png"}

    def attach_document(self, depot_id: int, label: str, filename: str,
                        payload: bytes, mime: str = "", actor: str = "local") -> dict:
        """إرفاق الوثيقة الأصلية فعليًا: تُخزَّن مشفّرة ببصمتها وتُربط بالإيداع."""
        self._require("draft.edit")
        if not payload:
            raise EngineError("ملف فارغ")
        mime = mime or _mime_of(filename, payload)
        if mime not in self.ALLOWED_DOC_MIME:
            raise EngineError("صيغة غير مسموحة: يُقبل PDF أو JPG أو PNG فقط")
        stored = self.vault.store(payload, "docs")
        row = self.depot_docs.find_one("depot_id=? AND label=?", (depot_id, label))
        fields = {"received": 1, "stored_uuid": stored.uuid, "sha256": stored.sha256,
                  "bytes": stored.bytes, "mime": mime,
                  "original_name": pathlib.Path(filename).name,
                  "attached_at": utcnow()}
        if row is None:
            self.depot_docs.create(depot_id=depot_id, label=label, **fields)
        else:
            self.depot_docs.update(row["id"], **fields)
        self.audit.append(actor, "docs.attach", "depot", depot_id,
                          f"{label} sha256={stored.sha256[:16]}… bytes={stored.bytes}",
                          "REQ-VAL-01")
        return {"label": label, "uuid": stored.uuid, "sha256": stored.sha256,
                "bytes": stored.bytes, "mime": mime}

    def detach_document(self, depot_id: int, label: str) -> None:
        self._require("draft.edit")
        row = self.depot_docs.find_one("depot_id=? AND label=?", (depot_id, label))
        if row is None:
            return
        self.depot_docs.update(row["id"], received=0, stored_uuid="", sha256="",
                               bytes=0, mime="", original_name="", attached_at="")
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
    # سلسلة بصمات الترقيم (REQ-NUM-01)
    # ====================================================================== #
    def _seal_chain(self, acte_id: int) -> dict:
        acte = self.actes.get(acte_id)
        tip = self.actes.chain_tip()
        seq = int(tip["chain_seq"]) + 1 if tip else 1
        prev = tip["chain_hash"] if tip else "GENESIS"
        payload = "|".join([prev, str(acte["year"]), str(acte["num"]), str(acte["bis"]),
                            str(acte["act_date"]), acte["repertoire"]])
        digest = sha256_hex(payload.encode("utf-8"))
        self.actes.update(acte_id, chain_prev=prev, chain_hash=digest, chain_seq=seq)
        # نقطة تحقق مستقلة: عدد العقود وآخر تسلسل وبصمته. بلا هذه النقطة، حذف
        # **آخر** عقد لا يترك أي أثر داخل السلسلة نفسها (P1).
        self.numbering_heads.upsert_year(int(acte["year"]), seq, digest)
        self.audit.append(
            "local", "numbering.chain", "acte", acte_id,
            f"seq={seq} hash={digest[:16]}… head={self.numbering_heads.count_for_year(int(acte['year']))}",
            "REQ-NUM-01")
        return {"seq": seq, "chain_hash": digest, "chain_prev": prev}

    def verify_numbering_chain(self) -> dict:
        """يكشف الحذف/الإدراج/إعادة الترتيب في تسلسل أرقام العقود، ويُظهر الفجوات."""
        rows = self.actes.chained()
        breaks: list[dict] = []
        prev_hash = "GENESIS"
        expected_seq = 1
        for row in rows:
            recomputed = sha256_hex("|".join([
                str(row["chain_prev"]), str(row["year"]), str(row["num"]),
                str(row["bis"]), str(row["act_date"]), row["repertoire"]]).encode("utf-8"))
            if row["chain_prev"] != prev_hash:
                breaks.append({"acte_id": row["id"], "reason": "prev-link-mismatch",
                               "repertoire": row["repertoire"]})
            if recomputed != row["chain_hash"]:
                breaks.append({"acte_id": row["id"], "reason": "hash-mismatch",
                               "repertoire": row["repertoire"]})
            if int(row["chain_seq"]) != expected_seq:
                breaks.append({"acte_id": row["id"], "reason": "sequence-gap",
                               "expected": expected_seq, "found": row["chain_seq"]})
            prev_hash = row["chain_hash"]
            expected_seq = int(row["chain_seq"]) + 1
        gaps: list[dict] = []
        years = sorted({int(r["year"]) for r in self.actes.all()})
        for year in years:
            nums = sorted({int(r["num"]) for r in self.actes.all() if int(r["year"]) == year})
            if not nums:
                continue
            missing = [n for n in range(1, max(nums) + 1) if n not in nums]
            if missing:
                gaps.append({"year": year, "missing": missing})
        # مقارنة بنقاط التحقق المستقلة: حذف آخر عقد (أو أي عقد) يظهر هنا
        heads = []
        for head in self.numbering_heads.all():
            year = int(head["year"])
            acts = [r for r in self.actes.all() if int(r["year"]) == year]
            actual_acts = len(acts)
            actual_max = max((int(r["chain_seq"]) for r in acts), default=0)
            tail = next((r for r in acts if int(r["chain_seq"]) == int(head["last_seq"])), None)
            heads.append({"year": year, "expected_acts": int(head["acts"]),
                          "actual_acts": actual_acts,
                          "expected_last_seq": int(head["last_seq"]),
                          "actual_last_seq": actual_max,
                          "head_hash_ok": bool(tail and tail["chain_hash"] == head["last_hash"])})
            if actual_acts != int(head["acts"]):
                breaks.append({"year": year, "reason": "head-act-count-mismatch",
                               "expected": int(head["acts"]), "found": actual_acts})
            if actual_max != int(head["last_seq"]):
                breaks.append({"year": year, "reason": "head-seq-truncated",
                               "expected": int(head["last_seq"]), "found": actual_max})
            elif tail is None or tail["chain_hash"] != head["last_hash"]:
                breaks.append({"year": year, "reason": "head-hash-mismatch"})
        return {"ok": not breaks and not gaps, "chained": len(rows),
                "breaks": breaks, "gaps": gaps, "heads": heads}

    # ====================================================================== #
    # إصدار جديد بعد الاعتماد (REQ-VER-02)
    # ====================================================================== #
    def open_new_revision(self, depot_id: int, reason: str,
                          signer: str = "local") -> dict:
        self._require("draft.edit")
        self.depot(depot_id)
        attestations = self.attestations.all_for_depot(depot_id)
        if not attestations:
            raise EngineError("لا يمكن فتح إصدار قبل الاعتماد الأول")
        if not (reason or "").strip():
            raise EngineError("سبب فتح الإصدار الجديد مطلوب (REQ-AUD-01)")
        draft = self.brouillons.open_new_revision_by_depot(depot_id, reason.strip())
        self._set_state(depot_id, lifecycle.DRAFTED, self.actor(signer),
                        reason=f"إصدار {draft['revision_no']}: {reason.strip()}")
        self.audit.append(signer, "draft.new_revision", "brouillon", draft["id"],
                          f"rev={draft['revision_no']} reason={reason.strip()} "
                          f"previous_attestation={attestations[-1]['number']}",
                          "REQ-VER-02")
        return self.brouillon_view(depot_id)

    def revision_history(self, depot_id: int) -> list[dict]:
        attestations = {a["revision_no"]: a for a in self.attestations.all_for_depot(depot_id)}
        out = []
        for draft in self.brouillons.versions_by_depot(depot_id):
            att = attestations.get(draft["revision_no"])
            out.append({
                "revision_no": draft["revision_no"],
                "frozen": bool(draft["frozen"]),
                "current": draft["superseded_by"] is None,
                "reason": draft["reason"],
                "updated_at": draft["updated_at"],
                "working_copy_at": draft.get("working_copy_at") or None,
                "attestation": att["number"] if att else None,
                "brouillon_sha": att["brouillon_sha"] if att else None,
                "docx_sha": att["docx_sha"] if att else None,
            })
        return out

    # ====================================================================== #
    # الأدوار والصلاحيات (REQ-ROLE-01)
    # ====================================================================== #
    def enable_users(self, enabled: bool = True) -> None:
        self._require("admin")
        self.settings.set("users.enabled", "1" if enabled else "0")
        self.audit.append("local", "users.toggle", "system", 0,
                          f"enabled={int(enabled)}", "REQ-ROLE-01")

    def create_user(self, username: str, password: str, role: str,
                    display_name: str = "") -> int:
        self._require("admin")
        if role not in lifecycle.ROLE_PERMISSIONS:
            raise EngineError(f"دور غير معروف: {role}")
        existing = self.users.by_username(username)
        if existing:
            raise EngineError("اسم المستخدم مستعمل")
        user_id = self.users.create(
            username=username, display_name=display_name or username,
            password_hash=security.hash_password(password), role=role,
            enabled=1, created_at=utcnow())
        self.audit.append("local", "user.create", "app_user", user_id,
                          f"{username}/{role}", "REQ-ROLE-01")
        return user_id

    def login(self, username: str, password: str) -> Actor:
        row = self.users.by_username(username)
        if row is None or not row["enabled"]:
            raise EngineError("مستخدم غير موجود أو معطّل")
        if not security.verify_password(password, row["password_hash"]):
            self.audit.append(username, "user.login_failed", "app_user", row["id"], "",
                              "REQ-ROLE-01")
            raise EngineError("كلمة المرور غير صحيحة")
        self._actor = Actor(username=username, role=row["role"], users_enabled=True)
        self.audit.append(username, "user.login", "app_user", row["id"], row["role"],
                          "REQ-ROLE-01")
        return self._actor

    def logout(self) -> None:
        if self._actor:
            self.audit.append(self._actor.username, "user.logout", "app_user", 0, "",
                              "REQ-ROLE-01")
        self._actor = None

    def current_actor(self) -> Actor | None:
        return self._actor

    def can(self, permission: str) -> bool:
        return self.actor().can(permission)

    # ====================================================================== #
    # فاحص القوالب الكامل (REQ-TPL-02)
    # ====================================================================== #
    KNOWN_EXPORT_TOKENS = {
        "office_name", "office_name_fr", "office_addr", "office_addr_fr", "office_wilaya",
        "office_baladia", "office_tasjil", "office_tel", "office_fax", "office_mail",
        "notaire_name", "notaire_title", "notaire_qualite", "office_tel_fax",
        "type_acte", "nom_acte", "c_1", "c_2", "party_1", "party_2", "parties",
        "act_value", "declared_value", "today_date", "today_iso", "today_year", "date",
        "num_acte", "n_anne", "n_anne_year", "repertoire", "repertoire_ar",
        "repertoire_paren", "date_acte", "act_date", "pages_acte", "pages2lettre_acte",
        "date2lettre_acte", "date2lettre_acte_only", "anne2lettre_acte",
        "jourmois2lettre_acte", "act_value_letters", "prix_vente", "khoms_value",
        "valeur_khoms", "total", "total_chiffre", "totalLettre",
        "tasjil_acte", "tasjil_date", "tasjil_tax", "pub_conserv", "pub_conserv_wilaya",
        "pub_tax", "pub_journal", "pub_general", "boal_text_ar", "boal_text_fr",
        "client_name", "client_n", "adresse", "numtolettre", "tva", "espece", "cheque",
        "Motif", "ministere", "unite_travail", "name", "id_f", "index", "index2",
        "sm_f", "taba3", "at3ab", "chahr", "champre", "consultation", "autre",
        "frais_dossier", "fiscal_par1", "fiscal_par2", "fiscal_par3", "fiscal_par4",
        "fiscal_par5", "letters_ar",
    }
    CONTROL_TOKENS = {"block", "/block", "titre", "clause", "else", "/if", "/each"}

    def template_report(self, key: str) -> dict:
        """تقرير فاحص كامل: مقسوم/مجهول/مكرّر/غير مستخدم/بنية الكتل."""
        return self._report_from_bytes(self.template_bytes(key), key)

    def check_template_bytes(self, payload: bytes, name: str = "<bytes>") -> dict:
        """فحص قالب **قبل** تثبيته: نفس الفاحص على بايتات خام (يُستخدم في CLI)."""
        return self._report_from_bytes(payload, name)

    def _report_from_bytes(self, raw: bytes, key: str) -> dict:
        payload, findings = normalize_template(raw)
        inventory = template_tokens(raw)
        tokens = inventory["tokens"]
        names = []
        for raw_token in tokens:
            name = raw_token.strip("${}").split("|")[0]
            names.append(name)
        stream = [t.strip("${}") for t in template_token_stream(raw)]
        control = [n for n in names if n in self.CONTROL_TOKENS or
                   n.startswith(("if:", "ifnot:", "each:", "req:"))]
        data_names = [n for n in names if n not in control]
        duplicates = sorted({n for n in data_names if data_names.count(n) > 1})
        unknown = sorted({n for n in data_names if n not in self.KNOWN_EXPORT_TOKENS})
        structure = self._structure_problems(stream)
        balance = {
            "block_open": names.count("block"), "block_close": names.count("/block"),
            "if_open": sum(1 for n in names if n.startswith(("if:", "ifnot:"))),
            "if_close": names.count("/if"),
            "else": names.count("else"),
            "each_open": sum(1 for n in names if n.startswith("each:")),
            "each_close": names.count("/each"),
        }
        unbalanced = bool(structure)
        return {
            "key": key,
            "tokens": len(tokens),
            "control_tokens": sorted(set(control)),
            "split_tokens": sum(f["split_tokens"] for f in findings),
            "unknown_tokens": unknown,
            "duplicate_tokens": duplicates,
            "unused_tokens": [],          # يُملأ عبر template_report_for_depot
            "balance": balance,
            "structure": structure,
            "unbalanced": unbalanced,
            "ok": not unknown and not unbalanced,
        }

    @staticmethod
    def _structure_problems(names: list[str]) -> list[dict]:
        """تحليل بنيوي لترتيب الكتل وتداخلها، لا مجرد عدّ فتح وإغلاق.

        ``${/if}`` قبل ``${if:x}``، أو ``${/each}`` داخل ``${if}``، أو كتلة غير مغلقة:
        كلها أخطاء بنيوية يرفضها الفاحص حتى لو تساوت الأعداد.
        """
        stack: list[str] = []
        problems: list[dict] = []

        def opener(name: str) -> str:
            if name.startswith(("if:", "ifnot:")):
                return "if"
            if name.startswith("each:"):
                return "each"
            if name == "block":
                return "block"
            return ""

        closers = {"/if": "if", "/each": "each", "/block": "block"}

        for position, name in enumerate(names):
            if name == "else":
                if not stack or stack[-1] != "if":
                    problems.append({"reason": "else-outside-if", "position": position,
                                     "token": name})
                continue
            if name in closers:
                expected = closers[name]
                if not stack:
                    problems.append({"reason": "close-without-open",
                                     "position": position, "token": name})
                elif stack[-1] != expected:
                    problems.append({"reason": "mismatched-nesting", "position": position,
                                     "token": name, "open": stack[-1]})
                    stack.pop()
                else:
                    stack.pop()
                continue
            k = opener(name)
            if k:
                stack.append(k)
        if stack:
            problems.append({"reason": "unclosed-block", "open": list(stack)})
        return problems

    def template_report_for_depot(self, depot_id: int, key: str) -> dict:
        report = self.template_report(key)
        ctx = self.build_context(depot_id)
        provided = set(ctx.values) | set(ctx.variables) | set(ctx.entity_tags)
        report["unused_tokens"] = sorted(
            {n for n in ctx.values if isinstance(ctx.values[n], str) and
             n not in report.get("_used", set())} - self._template_names(key))
        report["missing_in_context"] = sorted(
            n for n in self._template_names(key)
            if n not in self.KNOWN_EXPORT_TOKENS and n not in provided)
        return report

    def _template_names(self, key: str) -> set[str]:
        inventory = template_tokens(self.template_bytes(key))
        names = set()
        for raw_token in inventory["tokens"]:
            names.add(raw_token.strip("${}").split("|")[0])
        return names - self.CONTROL_TOKENS

    # ====================================================================== #
    # التحقق الدلالي للمتغيرات (REQ-VAR-01)
    # ====================================================================== #
    def validate_variables(self, depot_id: int) -> dict:
        """يفرض النوع: مبلغ رقمي، تاريخ مقروء، شخص من السجل، مساحة موجبة…"""
        draft = self.brouillons.by_depot(depot_id)
        if not draft:
            return {"errors": [], "warnings": [], "ok": False,
                    "reason": VARIABLE_REASON_AR["no-draft"], "message": VARIABLE_REASON_AR["no-draft"]}
        rows = self.variables.for_brouillon(draft["id"])
        errors, warnings = [], []
        for row in rows:
            name, vtype, value = row["name"], row["vtype"], (row["value"] or "").strip()
            reason = "empty" if not value else _check_typed_value(vtype, value, self)
            if reason:
                errors.append({"name": name, "vtype": vtype, "reason": reason,
                               "field": name, "message": VARIABLE_REASON_AR.get(reason, reason)})
        # A tafqeet filter must be valid even when a legacy variable is typed text.
        filter_kinds = {
            "letters": "amount", "amount_letters": "amount", "amount_words_with_digits": "amount",
            "area": "area", "area_letters": "area", "area_words_with_digits": "area",
            "date_ar": "date", "date_letters": "date", "date_words_with_digits": "date", "year_letters": "year",
            "number_letters": "number", "number_words_with_digits": "number",
        }
        for token in tokens.scan(draft["markdown"], syntaxes=("bracket",)).tokens:
            kinds = [filter_kinds[f.split("=", 1)[0].strip()] for f in token.filters
                     if f.split("=", 1)[0].strip() in filter_kinds]
            if not kinds:
                continue
            row = next((r for r in rows if r["name"] == token.name), None)
            if row and row["value"] and not any(e["name"] == token.name for e in errors):
                try:
                    for spec in token.filters:
                        if spec.split("=", 1)[0].strip() in filter_kinds:
                            tokens.apply_filter(row["value"], spec)
                except ValueError as exc:
                    errors.append({"name": token.name, "field": token.name, "vtype": row["vtype"],
                                   "reason": f"{kinds[0]}-filter", "message": str(exc)})
        return {"errors": errors, "warnings": warnings, "ok": not errors}

    def draft_readiness(self, depot_id: int) -> dict:
        """فحص الجاهزية المستمر للمسوّدة — نسخة العمل والاعتماد بدون مرحلة وسيطة."""
        draft = self.brouillons.by_depot(depot_id)
        working_copy = self.working_copy_status(depot_id)
        signing = self.resolve_signing_date(depot_id)
        if not draft:
            message = VARIABLE_REASON_AR["no-draft"]
            return {"ok": False, "approvable": False,
                    "blocking": [{"field": "", "name": "", "code": "no-draft", "message": message}],
                    "warnings": [], "headline": message,
                    "working_copy": working_copy, "signing": signing, "checks": []}
        blocking = []
        doc = authoring.parse(draft["markdown"])
        if not doc.clauses:
            blocking.append({"field": "", "name": "", "code": "no-clauses",
                             "message": VARIABLE_REASON_AR["no-clauses"]})
        for error in self.validate_variables(depot_id)["errors"]:
            blocking.append({"field": error["field"], "name": error["field"],
                             "code": error["reason"], "message": error["message"]})
        warnings = [{"field": "", "code": w.split(":", 1)[0], "message": w}
                    for w in doc.warnings]
        approvable = bool(self.evaluate(depot_id, lifecycle.APPROVED))
        if blocking:
            count = len(blocking)
            headline = ("حقل واحد يحتاج إكمالًا" if count == 1
                        else f"{count} حقول تحتاج إكمالًا")
        elif approvable:
            headline = "المسوّدة ونسخة العمل جاهزتان للاعتماد"
        elif working_copy["stale"]:
            headline = "تغيّرت المسوّدة — أعد تحميل نسخة العمل للمراجعة قبل الاعتماد"
        else:
            headline = "المسوّدة مكتملة — حمّل نسخة العمل للمراجعة قبل الاعتماد"
        return {"ok": not blocking, "approvable": approvable,
                "blocking": blocking, "warnings": warnings, "headline": headline,
                "working_copy": working_copy, "signing": signing,
                "checks": self._readiness_checks(depot_id)}

    # -------------------------------------------------------------- utilities
    def audit_entries(self, limit: int = 100) -> list[dict]:
        return self.audit.entries(limit)

    def verify_audit(self) -> tuple[bool, str]:
        return self.audit.verify_chain()

    # ====================================================================== #
    # هوية المكتب (الإعداد الأول)
    # ====================================================================== #
    IDENTITY_FIELDS = ("name_ar", "name_fr", "addr_ar", "addr_fr", "wilaya",
                       "baladia", "tasjil_office", "tel", "fax", "mail")

    def limits(self) -> dict:
        """حدود النظام المعلنة (المصدر الوحيد: `ce.limits`)."""
        from . import limits as limits_module
        return limits_module.summary()

    def identity_status(self) -> dict:
        """هل يعرّف المكتب نفسه؟ وما الناقص بأسمائه العربية؟"""
        office = self.office.get_office()
        missing = [IDENTITY_LABELS[key] for key in IDENTITY_REQUIRED
                   if not str(office.get(key) or "").strip()]
        return {"complete": not missing, "missing": missing,
                "name_ar": office.get("name_ar") or "",
                "name_fr": office.get("name_fr") or "",
                "wilaya": office.get("wilaya") or ""}

    def save_office_identity(self, fields: dict, actor: str = "local") -> dict:
        """يحفظ الهوية بعد التحقّق منها، ويرفض الحفظ الناقص أو المشوّه.

        الحفظ جزئي مقصود (معالج ثم إعدادات): القيمة الفارغة لا تمسح ما سبق،
        لكن الواجبات الثلاثة تُفحص على المحصّلة النهائية لا على المدخلات.
        """
        clean = {key: str(fields.get(key, "") or "").strip()
                 for key in self.IDENTITY_FIELDS if key in fields}
        merged = dict(self.office.get_office())
        merged.update(clean)

        missing = [IDENTITY_LABELS[key] for key in IDENTITY_REQUIRED
                   if not str(merged.get(key) or "").strip()]
        if missing:
            raise EngineError("هوية المكتب ناقصة: " + "، ".join(missing))

        mail = str(merged.get("mail") or "").strip()
        if mail and ("@" not in mail or mail.startswith("@") or mail.endswith("@")
                     or " " in mail):
            raise EngineError("البريد الإلكتروني غير صالح (يجب أن يحتوي @ بلا فراغ)")
        for key in ("tel", "fax"):
            value = str(merged.get(key) or "").strip()
            if value and not re.fullmatch(r"[0-9+()\-\s.]{4,}", value):
                raise EngineError(f"{IDENTITY_LABELS[key]} غير صالح: أرقام ورموز فقط")

        self.office.save_office(**clean)
        self.audit.append(actor, "office.identity_saved", "office", 1,
                          "fields=" + ",".join(sorted(clean)) if clean else "fields=none",
                          "REQ-OPS-06")
        return self.identity_status()

    def seed_demo_office(self) -> None:
        """Fictional office identity so a fresh install can render (dummy data)."""
        if self.office.get_office()["name_ar"]:
            return
        self.office.save_office(
            name_ar="مكتب التوثيق النموذجي", name_fr="Office Notarial de Test",
            addr_ar="12 شارع الاختبار، وهران", addr_fr="12 rue du Test, Oran",
            wilaya="وهران", baladia="وهران", tasjil_office="المحافظة العقارية — وهران",
            tel="000 00 00 00", fax="000 00 00 01", mail="test@example.invalid",
            letters_ar="ج م ص", letters_fr="J M S")

    def seed_demo(self) -> int:
        """Fictional demo data (never real party names — study rule)."""
        self.seed_demo_office()
        person = self.person_by_name("أحمد", "الاختبار")
        if person is None:
            self.create_person(kind="natural", first_name="أحمد", last_name="الاختبار",
                               father_name="محمد", mother_name="فاطمة",
                               birth_date="1980-05-12", birth_place="وهران",
                               id_number="0000000001", job="تاجر",
                               address="حي الاختبار، وهران")
        person2 = self.person_by_name("سعاد", "النموذج")
        if person2 is None:
            self.create_person(kind="natural", first_name="سعاد", last_name="النموذج",
                               father_name="علي", mother_name="خديجة",
                               birth_date="1985-09-03", birth_place="الجزائر",
                               id_number="0000000002", job="مهندسة",
                               address="حي النموذج، الجزائر")
        depot_id = self.create_depot(party1="أحمد الاختبار", party2="سعاد النموذج",
                                     type_label="بيع عقار", declared_value=2_000_000.0)
        for doc in [d["label"] for d in self.depot_docs.for_depot(depot_id)]:
            self.attach_document(depot_id, doc, f"{doc}.pdf", DEMO_PDF)
        return depot_id


    #: Fictional demo modèle (never a real office text — study rule: no copying).
    DEMO_MODELE = """# حضر
حضر السيد [الطرف الأول]، و السيد [الطرف الثاني]، و ذلك بخصوص [موضوع العقد].
# التصريح
يصرح الطرفان بأنهما يملكان الأهلية القانونية للتعاقد، و أنهما غير خاضعين لأي مانع شرعي أو قانوني.
# موضوع العقد
بموجب هذا العقد يلتزم الطرف الأول بـ[التزام الطرف الأول] لفائدة الطرف الثاني.
# الثمن
حُدِّد ثمن هذا العقد بمبلغ [الثمن] دج، و قد أقر الطرف الثاني بقبضه كاملًا.
# التزامات الأطراف
يلتزم الطرفان بتنفيذ كل ما نص عليه هذا العقد، و بما يقتضيه العرف و القانون.
# الاختصاص
كل نزاع ينشأ عن تنفيذ هذا العقد يعرض على الجهة القضائية المختصة.
"""

    def seed_demo_full(self) -> int:
        """Demo file taken cleanly to a filled DRAFTED contract ready for working-copy & approval."""
        depot_id = self.seed_demo()
        type_label = (self.types.get(self.depot(depot_id)["type_acte_id"]) or {}).get("label_ar", "")
        modele_id = self.create_modele(type_label, "نموذج تجريبي — بيع عقار",
                                       self.DEMO_MODELE)
        self.start_draft(depot_id, modele_id=modele_id)
        for name, value in {
            "الطرف الأول": "أحمد الاختبار",
            "الطرف الثاني": "سعاد النموذج",
            "موضوع العقد": "بيع عقار محبوس مخصص للسكن",
            "التزام الطرف الأول": "نقل ملكية العقار و تسليمه خاليًا من كل عيب",
            "الثمن": "2 000 000,00",
            "المهنة": "تاجر",
            "سنة الإيداع": "2026",
            "تاريخ التسجيل": "2026/03/10",
            "رقم التسجيل": "000000",
            "المحافظة العقارية": "وهران",
        }.items():
            vtype = "text" if name in {"التزام الطرف الأول", "موضوع العقد"} else None
            self.set_variable(depot_id, name, value, vtype=vtype)
        self.set_signing_dates(depot_id, [{"signed_at": "2026-03-04", "party_label": "الطرفان معًا", "is_designated": True}])
        self.save_draft(depot_id, self.DEMO_MODELE)
        return depot_id

    def person_by_name(self, first: str, last: str) -> Person | None:
        """البحث بالاسم: مطابقة بعد فكّ التشفير، لا `WHERE` على عمود مختوم.

        العمود المختوم لا يطابق نصًّا صريحًا أبدًا، فكان البحث يفشل بصمت عند
        تفعيل التشفير (ومنادوه ينشئ شخصًا مكرّرًا بدل أن يجده).
        """
        if self.keyring.configured:
            for row in self.db.query("SELECT * FROM person ORDER BY id"):
                if str(row["first_name"]) == first and str(row["last_name"]) == last:
                    return from_row(dict(row))
            return None
        row = self.db.query_one(
            "SELECT * FROM person WHERE first_name=? AND last_name=?", (first, last))
        return from_row(dict(row)) if row else None

    def close(self) -> None:
        self.db.close()


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
#: كل حدث في التدقيق له اسم عربي يُقرأ في مسار الملف — لا شيء «غير معروف».
TIMELINE_LABELS = {
    "depot.create": "إنشاء الإيداع",
    "depot.document": "وثيقة الملف",
    "docs.attach": "إرفاق وثيقة",
    "docs.detach": "حذف وثيقة",
    "state.transition": "انتقال الحالة",
    "state.override": "تجاوز بوابة (بسبب مكتوب)",
    "draft.start": "بداية التحرير",
    "draft.save": "حفظ المسوّدة",
    "draft.working_copy": "تحميل نسخة العمل للمراجعة",
    "draft.restore": "استعادة لقطة نصّ",
    "draft.new_revision": "فتح إصدار جديد",
    "variable.set": "تعبئة متغيّر",
    "signing.dates_set": "تحديث تواريخ الإمضاء",
    "signing.rule": "تغيير قاعدة تاريخ الإمضاء",
    "signing.rule_default": "ضبط القاعدة الافتراضية لتاريخ الإمضاء",
    "acte.index": "فهرسة العقد",
    "acte.attest": "اعتماد الإصدار الموقّع وختم بصمته",
    "file.export": "تصدير وثيقة",
    "file.export.idem_key": "تصدير بوثيقة إعادة",
    "file.export.idempotent": "تصدير مكرّر (منع التكرار)",
    "file.pdf": "توليد PDF",
    "integration.registration": "تسجيل مرجع الشهر العقاري",
    "integration.publication": "تسجيل مرجع الشهر",
    "delivery.register": "تسليم إلى الطرف",
    "archive.package": "أرشفة حزمة العقد",
    "followup.log": "متابعة نواقص",
    "followup.settings": "تغيير سياسة المتابعة",
    "audit.export": "تصدير سلسلة التدقيق",
}


#: كل سبب رفض له نصّ عربي يظهر للموظّف — لا يُعرض الرمز الإنجليزي في الواجهة.
VARIABLE_REASON_AR = {
    "empty": "القيمة مطلوبة",
    "not-a-number": "ليست رقمًا صالحًا",
    "amount-precision": "المبلغ يتجاوز خانتين عشريتين",
    "amount-range": "المبلغ يتجاوز الحد المدعوم للتفقيط",
    "amount-filter": "المبلغ غير صالح للتفقيط",
    "area-filter": "المساحة غير صالحة للتفقيط",
    "date-filter": "التاريخ غير صالح للتفقيط — استعمل YYYY-MM-DD أو DD/MM/YYYY",
    "year-filter": "السنة غير صالحة للتفقيط",
    "number-filter": "العدد غير صالح للتفقيط",
    "negative-amount": "المبلغ لا يكون سالبًا",
    "not-positive": "يجب أن تكون القيمة أكبر من صفر",
    "not-a-date": "تاريخ غير صالح — استعمل 2026-03-04 أو 04/03/2026",
    "not-in-registry": "الاسم غير مسجّل في سجل الأشخاص — أضِفه أولًا",
    "not-in-nae-list": "النشاط غير مدرج في قائمة الأنشطة المعتمدة",
    "no-draft": "لا توجد مسوّدة لهذا الملف — ابدأ التحرير من نموذج",
    "no-clauses": "المسوّدة لا تحتوي أي بند (#)",
}


def _check_typed_value(vtype: str, value: str, engine: "Engine") -> str:
    """يتحقق أن القيمة تطابق نوعها الدلالي (REQ-VAR-01). يعيد سبب الرفض أو ''."""
    number = authoring.parse_number(value)
    if vtype in {"amount"}:
        if number is None:
            return "not-a-number"
        if number < 0:
            return "negative-amount"
        try:
            letters.amount_to_words(value)
        except ValueError as exc:
            return "amount-range" if "الحد المدعوم" in str(exc) else "amount-precision"
        return ""
    if vtype == "number":
        return "" if number is not None else "not-a-number"
    if vtype == "area":
        if number is None:
            return "not-a-number"
        return "" if number > 0 else "not-positive"
    if vtype in {"date_letters", "date_digits"}:
        digits = authoring.normalize_digits(value.strip())
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                datetime.strptime(digits, fmt)
                return ""
            except ValueError:
                continue
        return "not-a-date"
    if vtype in {"duration_months", "duration_days"}:
        return "" if number is not None and number >= 0 else "not-a-number"
    if vtype in {"person", "witness", "legal_person"}:
        if engine.find_person_by_full_name(value) is None:
            return "not-in-registry"
        return ""
    if vtype == "nae":
        allowed = engine.settings.get_json("nae.list", None)
        if allowed and value not in allowed:
            return "not-in-nae-list"
        return ""
    return ""


def _mime_of(filename: str, payload: bytes) -> str:
    ext = pathlib.Path(filename).suffix.lower()
    if ext == ".pdf" or payload[:4] == b"%PDF":
        return "application/pdf"
    if ext in {".jpg", ".jpeg"} or payload[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if ext == ".png" or payload[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    return "application/octet-stream"


def _fmt_date(value: str) -> str:
    if not value:
        return ""
    try:
        return date.fromisoformat(value[:10]).strftime("%Y/%m/%d")
    except ValueError:
        return value


def _simple_diff(old: str, new: str) -> str:
    import difflib
    return "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(),
                                          lineterm="", n=1))
