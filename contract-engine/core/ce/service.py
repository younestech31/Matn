"""Service facade — the only entry point used by the UI, the CLI and the tests.

The UI never touches repositories, SQL or the engine directly: it calls
``Engine`` methods, which compose focused domain mixins under ``ce.services``.
This keeps the core independent from any desktop or web framework (ADR-001).
"""
from __future__ import annotations

import pathlib
import sys

from . import crypto, db as db_module, licensing
from .ai import Assistant
from .db import Database, app_data_dir, sha256_hex, utcnow
from .export import Vault
from .lifecycle import Actor
from .repos import (
    ActeRepo,
    ArchiveRepo,
    ArchiveSealRepo,
    AttestationRepo,
    AuditRepo,
    BrouillonRepo,
    BrouillonVariableRepo,
    ClauseRepo,
    DeliveryRepo,
    DepotDocumentRepo,
    DepotRepo,
    DocRequiredRepo,
    FollowupRepo,
    GeneratedFileRepo,
    IntegrationRepo,
    ModeleRepo,
    NumberingHeadRepo,
    OfficeRepo,
    RevisionRepo,
    RolePermissionRepo,
    SettingsRepo,
    SigningDateRepo,
    TemplateRepo,
    TypeActeRepo,
    UserRepo,
    WorkingCopyRepo,
)
from .services import (
    DEFAULT_REMINDER_DAYS,
    DEFAULT_STALE_DAYS,
    DEMO_PDF,
    FOLLOWUP_KINDS,
    FOLLOWUP_LABELS_AR,
    FOLLOWUP_OUTCOME_LABELS_AR,
    FOLLOWUP_OUTCOMES,
    IDENTITY_LABELS,
    IDENTITY_REQUIRED,
    SIGNING_DATE_RULE_LABELS_AR,
    SIGNING_DATE_RULES,
    TIMELINE_LABELS,
    VARIABLE_REASON_AR,
    ApprovalServiceMixin,
    BackupServiceMixin,
    DepotServiceMixin,
    DocumentServiceMixin,
    DraftServiceMixin,
    EngineError,
    NumberingServiceMixin,
    OfficeTemplateServiceMixin,
    SecurityServiceMixin,
    _check_typed_value,
    _fmt_date,
    _mime_of,
    _simple_diff,
)
from .tokens import MergeContext as _Ctx

__all__ = [
    "DEFAULT_REMINDER_DAYS",
    "DEFAULT_STALE_DAYS",
    "DEMO_PDF",
    "Engine",
    "EngineError",
    "FOLLOWUP_KINDS",
    "FOLLOWUP_LABELS_AR",
    "FOLLOWUP_OUTCOME_LABELS_AR",
    "FOLLOWUP_OUTCOMES",
    "IDENTITY_LABELS",
    "IDENTITY_REQUIRED",
    "SIGNING_DATE_RULE_LABELS_AR",
    "SIGNING_DATE_RULES",
    "TIMELINE_LABELS",
    "VARIABLE_REASON_AR",
    "_Ctx",
    "_check_typed_value",
    "_fmt_date",
    "_mime_of",
    "_simple_diff",
    "db_module",
    "default_templates_dir",
    "sha256_hex",
    "utcnow",
]


def default_templates_dir() -> pathlib.Path:
    """مجلد مكتبة القوالب الرسمية الوحيدة، وبيانها ``manifest_matn.json`` بجانبه.

    التطوير: ``contract-engine/assets/templates/matn`` (مسار الشجرة).
    التجميد: ``sys._MEIPASS/assets/templates/matn`` كما يضمّنه ملف spec.
    """
    if getattr(sys, "frozen", False):
        root = pathlib.Path(getattr(sys, "_MEIPASS", ""))
    else:
        root = pathlib.Path(__file__).resolve().parents[2]
    return root / "assets" / "templates" / "matn"


class Engine(
    DepotServiceMixin,
    DraftServiceMixin,
    ApprovalServiceMixin,
    NumberingServiceMixin,
    DocumentServiceMixin,
    BackupServiceMixin,
    SecurityServiceMixin,
    OfficeTemplateServiceMixin,
):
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

    def __init__(
        self,
        data_dir: pathlib.Path | str | None = None,
        templates_dir: pathlib.Path | str | None = None,
        auto_vault: bool = False,
        enforce_license: bool | None = None,
    ) -> None:
        self.data_dir = pathlib.Path(data_dir) if data_dir else app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.enforce_license = licensing.license_enforcement_enabled(enforce_license)
        self.templates_dir = (
            pathlib.Path(templates_dir) if templates_dir else default_templates_dir()
        )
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
            self.db.close()
            raise EngineError(
                "إعداد تشفير المكتب لم يكتمل؛ البيانات لم تُحذف. تواصل مع الدعم قبل المتابعة"
            )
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
        self.working_copies = WorkingCopyRepo(self.db)
        self.audit = AuditRepo(self.db)
        self.assistant = Assistant(self.settings, self.audit)

        try:
            if not self.locked:
                self.seed_baseline()
            if auto_vault and new_office and not self.keyring.configured:
                self._setup_auto_vault()
            elif auto_vault and not self.keyring.configured:
                self.auto_vault_status = "unavailable"
        except BaseException:
            # فشل الإقلاع بعد فتح قاعدة البيانات: أغلق الاتصال قبل الرمي —
            # وإلا يبقى الملف مقفلًا على Windows فلا يُحذف مجلد البيانات.
            self.db.close()
            raise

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
            for label, group in (
                ("بيع عقار", "8"),
                ("إتمام بيع", "8"),
                ("إيجار سكني", "10>1"),
                ("إقرار بدين", "11"),
                ("وكالة خاصة", "8"),
            ):
                self.types.ensure(label, group)
        if self.docs_required.count() == 0:
            defaults = {
                "بيع عقار": [
                    "شهادة ميلاد البائع",
                    "بطاقة التعريف الوطنية للبائع",
                    "شهادة ميلاد المشتري",
                    "بطاقة التعريف الوطنية للمشتري",
                    "عقد الملكية / الدفتر العقاري",
                    "الشهادة السلبية",
                ],
                "إتمام بيع": [
                    "شهادة ميلاد البائع",
                    "بطاقة التعريف الوطنية للبائع",
                    "وعد بالبيع",
                ],
                "إيجار سكني": [
                    "شهادة ميلاد المؤجر",
                    "بطاقة التعريف الوطنية للمؤجر",
                    "شهادة ميلاد المستأجر",
                    "بطاقة التعريف الوطنية للمستأجر",
                ],
            }
            for type_label, docs in defaults.items():
                type_row = self.types.by_label(type_label)
                for position, doc in enumerate(docs):
                    self.docs_required.create(
                        type_acte_id=type_row["id"],
                        label=doc,
                        mandatory=1,
                        position=position,
                    )

    def actor(self, username: str | None = None) -> Actor:
        """الفاعل الحالي؛ لا يُفترض «owner» عندما تكون الأدوار مفعّلة."""
        if self._actor is not None:
            return self._actor
        if self.settings.users_enabled():
            raise EngineError("الأدوار مفعّلة: يجب تسجيل الدخول قبل أي عملية")
        return Actor(username=username or "local", role="owner", users_enabled=False)

    def seed_demo_office(self) -> None:
        """Fictional office identity so a fresh install can render (dummy data)."""
        if self.office.get_office()["name_ar"]:
            return
        self.office.save_office(
            name_ar="مكتب التوثيق النموذجي",
            name_fr="Office Notarial de Test",
            addr_ar="12 شارع الاختبار، وهران",
            addr_fr="12 rue du Test, Oran",
            wilaya="وهران",
            baladia="وهران",
            tasjil_office="المحافظة العقارية — وهران",
            tel="000 00 00 00",
            fax="000 00 00 01",
            mail="test@example.invalid",
            letters_ar="ج م ص",
            letters_fr="J M S",
        )

    def seed_demo(self) -> int:
        """Fictional demo data (never real party names — study rule)."""
        self.seed_demo_office()
        person = self.person_by_name("أحمد", "الاختبار")
        if person is None:
            self.create_person(
                kind="natural",
                first_name="أحمد",
                last_name="الاختبار",
                father_name="محمد",
                mother_name="فاطمة",
                birth_date="1980-05-12",
                birth_place="وهران",
                id_number="0000000001",
                job="تاجر",
                address="حي الاختبار، وهران",
            )
        person2 = self.person_by_name("سعاد", "النموذج")
        if person2 is None:
            self.create_person(
                kind="natural",
                first_name="سعاد",
                last_name="النموذج",
                father_name="علي",
                mother_name="خديجة",
                birth_date="1985-09-03",
                birth_place="الجزائر",
                id_number="0000000002",
                job="مهندسة",
                address="حي النموذج، الجزائر",
            )
        depot_id = self.create_depot(
            party1="أحمد الاختبار",
            party2="سعاد النموذج",
            type_label="بيع عقار",
            declared_value=2_000_000.0,
        )
        for doc in [d["label"] for d in self.depot_docs.for_depot(depot_id)]:
            self.attach_document(depot_id, doc, f"{doc}.pdf", DEMO_PDF)
        return depot_id

    def seed_demo_full(self) -> int:
        """Demo file taken cleanly to a filled DRAFTED contract ready for working-copy & approval."""
        depot_id = self.seed_demo()
        type_label = (
            self.types.get(self.depot(depot_id)["type_acte_id"]) or {}
        ).get("label_ar", "")
        modele_id = self.create_modele(
            type_label, "نموذج تجريبي — بيع عقار", self.DEMO_MODELE
        )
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
        self.set_signing_dates(
            depot_id,
            [{"signed_at": "2026-03-04", "party_label": "الطرفان معًا", "is_designated": True}],
        )
        self.save_draft(depot_id, self.DEMO_MODELE)
        return depot_id

    def close(self) -> None:
        self.db.close()
