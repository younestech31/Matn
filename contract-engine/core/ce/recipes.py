"""Document production recipes — strict separation between contract model, DOCX template, and data.

Domain model enforced by Matn:
  1. Contract model (`act_modele` + `clause`): reusable clauses & `[var]` placeholders.
  2. Document template (fixed `.docx` file): layout, tables, headers/footers, tabs, fields.
  3. Transaction data (`build_context`): office identity, parties, property, price, dates, refs.
  4. Production recipe (`DocumentRecipe`): declares WHICH data sources, clause policy,
     and pagination policy belong to each document type.
  5. Output: a new rendered `.docx` stored in the encrypted vault without modifying templates.

Note on terminology:
  - «بيع على التصاميم» (sale off-plan) is a *contract/operation type* (`type_acte`),
    NEVER a document template key. Document templates are administrative/notarial output
    documents (أصل العقد، نسخة العقد، المستخرج، الوضعية الجبائية، إجراء الشهر، الوصولات…).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import library


@dataclass(frozen=True)
class DocumentRecipe:
    """Declares how a specific document template consumes transaction data and clauses."""

    key: str
    label: str
    group: str
    doc_type: str
    include_clauses: bool = False
    clause_mode: str = "none"          # "none" | "full_draft" | "summary_extract"
    data_sources: tuple[str, ...] = ("office", "depot")
    required_tokens: tuple[str, ...] = ()
    pagination_policy: str = "preserve_template"
    # pagination_policy values:
    #   "arabic_ordinal_footer" : apply dynamic Arabic feminine ordinal Word fields in footer
    #   "preserve_template"     : keep template footer untouched (e.g., legal footnote footers)
    #   "none"                  : document has no page numbering (e.g., single-page slip/receipt)
    template_version: str = "1.0"
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "group": self.group,
            "doc_type": self.doc_type,
            "include_clauses": self.include_clauses,
            "clause_mode": self.clause_mode,
            "data_sources": list(self.data_sources),
            "required_tokens": list(self.required_tokens),
            "pagination_policy": self.pagination_policy,
            "template_version": self.template_version,
            "note": self.note,
        }


#: Explicit production recipes for all 26 observed document types.
#: Administrative, fiscal, registry, and receipt documents intentionally set
#: `include_clauses=False` unless their fixed template actually consumes clauses.
DOCUMENT_RECIPES: dict[str, DocumentRecipe] = {
    # ---- Main notarial documents (7)
    "acte": DocumentRecipe(
        key="acte",
        label="أصل العقد",
        group=library.MAIN,
        doc_type="acte",
        include_clauses=True,
        clause_mode="full_draft",
        data_sources=("office", "depot", "acte", "signing_dates", "parties", "draft_clauses", "registration"),
        required_tokens=("office_name", "office_addr", "type_acte", "num_acte", "date_acte"),
        pagination_policy="arabic_ordinal_footer",
        note="أصل العقد الرسمي — يستقبل كامل بنود المسودة المعتمدة مع ترقيم ديناميكي للصفحات.",
    ),
    "reference": DocumentRecipe(
        key="reference",
        label="ملف العقد المرجعي",
        group=library.MAIN,
        doc_type="reference",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot"),
        pagination_policy="preserve_template",
        note="المسار المرجعي غير متوفر (404) — لم يُختلق قالب بديل.",
    ),
    "copie_acte": DocumentRecipe(
        key="copie_acte",
        label="نسخة العقد",
        group=library.MAIN,
        doc_type="copie",
        include_clauses=True,
        clause_mode="full_draft",
        data_sources=("office", "depot", "acte", "signing_dates", "parties", "draft_clauses", "registration"),
        required_tokens=("office_name", "office_addr", "type_acte", "num_acte", "date_acte"),
        pagination_policy="arabic_ordinal_footer",
        note="نسخة طبق الأصل — تستقبل بنود المسودة المعتمدة مع ترقيم ديناميكي للصفحات.",
    ),
    "extrait": DocumentRecipe(
        key="extrait",
        label="المستخرج",
        group=library.MAIN,
        doc_type="extrait",
        include_clauses=True,
        clause_mode="summary_extract",
        data_sources=("office", "depot", "acte", "signing_dates", "parties", "draft_clauses"),
        required_tokens=("office_name", "type_acte", "num_acte", "date_acte"),
        pagination_policy="arabic_ordinal_footer",
        note="المستخرج — يستهلك قالب المستخرج المستقل مع ملخص البنود عند احتوائه ${block}.",
    ),
    "attistation": DocumentRecipe(
        key="attistation",
        label="شهادة البيع",
        group=library.MAIN,
        doc_type="attestation_vente",
        include_clauses=True,
        clause_mode="summary_extract",
        data_sources=("office", "depot", "acte", "signing_dates", "parties", "draft_clauses"),
        required_tokens=("office_name", "type_acte", "date_acte"),
        pagination_policy="arabic_ordinal_footer",
        note="شهادة البيع — تحافظ على تذييلها ومواضع التبويب مع ترقيم ديناميكي للصفحات.",
    ),
    "publication": DocumentRecipe(
        key="publication",
        label="إجراء الشهر",
        group=library.MAIN,
        doc_type="publication",
        include_clauses=True,
        clause_mode="summary_extract",
        data_sources=("office", "depot", "acte", "signing_dates", "parties", "draft_clauses", "registration", "publication"),
        required_tokens=("office_name", "type_acte", "num_acte", "date_acte"),
        pagination_policy="arabic_ordinal_footer",
        note="إجراء الشهر العقاري — يضم بيانات التسجيل والمحافظة العقارية مع ترقيم ديناميكي.",
    ),
    "fiscale": DocumentRecipe(
        key="fiscale",
        label="الوضعية الجبائية",
        group=library.MAIN,
        doc_type="fiscale",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties", "fiscal_paragraphs"),
        required_tokens=("office_name", "num_acte", "act_value", "c_1", "c_2"),
        pagination_policy="preserve_template",
        note="وثيقة جبائية مستقلة — لا تستقبل بنود أصل العقد.",
    ),
    # ---- Additional documents (5)
    "hypoth": DocumentRecipe(
        key="hypoth",
        label="قيد الرهن",
        group=library.ADDITIONAL,
        doc_type="hypotheque",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties"),
        required_tokens=("office_name", "office_addr", "today_date"),
        pagination_policy="arabic_ordinal_footer",
        note="جدول قيد الرهن — لا يستقبل بنود أصل العقد ويحافظ على حقول Word داخل المستند.",
    ),
    "boal": DocumentRecipe(
        key="boal",
        label="BOAL",
        group=library.ADDITIONAL,
        doc_type="boal",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "boal"),
        pagination_policy="none",
        note="إعلان BOAL ثنائي اللغة — لا يستقبل بنود أصل العقد.",
    ),
    "proces_verbal": DocumentRecipe(
        key="proces_verbal",
        label="محضر إجتماع",
        group=library.ADDITIONAL,
        doc_type="proces_verbal",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties"),
        pagination_policy="preserve_template",
        note="بلا قالب رسمي مثبت بعد — لا يُختلق قالب.",
    ),
    "avis_mariage": DocumentRecipe(
        key="avis_mariage",
        label="إخطار بالزواج",
        group=library.ADDITIONAL,
        doc_type="avis",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties"),
        pagination_policy="none",
        note="بلا قالب رسمي مثبت بعد — لا يُختلق قالب.",
    ),
    "proce_verbal": DocumentRecipe(
        key="proce_verbal",
        label="الصيغة التنفيذية",
        group=library.ADDITIONAL,
        doc_type="executoire",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties"),
        required_tokens=("office_name", "num_acte", "date_acte", "c_1", "c_2"),
        pagination_policy="preserve_template",
        note="الصيغة التنفيذية — تحتفظ بتذييل المواد القانونية (601-603 ق.إ.م.إ) ولا تستبدله بالترقيم.",
    ),
    # ---- Receipts, extracts & slips (14)
    "extrait_donation": DocumentRecipe(
        key="extrait_donation",
        label="مستخرج الهبات",
        group=library.OTHERS,
        doc_type="extrait_donation",
        include_clauses=True,
        clause_mode="summary_extract",
        data_sources=("office", "depot", "acte", "parties", "draft_clauses"),
        pagination_policy="arabic_ordinal_footer",
        note="مستخرج الهبات — يحتفظ ببنيته وجداوله ومواضع التبويب.",
    ),
    "extrait_location": DocumentRecipe(
        key="extrait_location",
        label="مستخرج الإيجارات",
        group=library.OTHERS,
        doc_type="extrait_location",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties"),
        pagination_policy="preserve_template",
        note="القالب المرجعي الحالي لا يحتوي رموز تعبئة؛ يُحفظ دون تعديل.",
    ),
    "certificat_achat": DocumentRecipe(
        key="certificat_achat",
        label="شهادة الشراء",
        group=library.OTHERS,
        doc_type="certificat_achat",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties"),
        pagination_policy="none",
        note="بلا قالب رسمي مثبت بعد.",
    ),
    "recu_acte": DocumentRecipe(
        key="recu_acte",
        label="وصل إستلام العقد",
        group=library.OTHERS,
        doc_type="recu_acte",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "parties"),
        pagination_policy="none",
        note="بلا قالب رسمي مثبت بعد.",
    ),
    "recu_depot": DocumentRecipe(
        key="recu_depot",
        label="وصل إستلام الوديعة",
        group=library.OTHERS,
        doc_type="recu_depot",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot"),
        required_tokens=("office_name", "office_addr"),
        pagination_policy="none",
        note="وصل إداري مستقل — لا يستقبل بنود أصل العقد.",
    ),
    "recu_compta": DocumentRecipe(
        key="recu_compta",
        label="وصل حساب العقد",
        group=library.OTHERS,
        doc_type="recu_compta",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte", "accounting"),
        pagination_policy="none",
        note="وصل مالي/حسابي — لا يستقبل بنود أصل العقد (تحتاج بيانات الحسابات).",
    ),
    "br4bis": DocumentRecipe(
        key="br4bis",
        label="طلب PR4BIS",
        group=library.OTHERS,
        doc_type="br4bis",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot"),
        required_tokens=("office_name", "office_addr", "today_date"),
        pagination_policy="preserve_template",
        note="نموذج إداري رسمي (PR4BIS) — يحتفظ بتذييل الملاحظات الرسمية (1)-(4) دون استبدال.",
    ),
    "bordereau": DocumentRecipe(
        key="bordereau",
        label="جدول الإرسال",
        group=library.OTHERS,
        doc_type="bordereau",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "acte"),
        pagination_policy="preserve_template",
        note="بلا قالب رسمي مثبت بعد.",
    ),
    "cheque_client": DocumentRecipe(
        key="cheque_client",
        label="صك زبائن",
        group=library.OTHERS,
        doc_type="cheque_client",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot"),
        pagination_policy="none",
        note="بلا قالب رسمي مثبت بعد.",
    ),
    "cheque_office": DocumentRecipe(
        key="cheque_office",
        label="صك مكتب",
        group=library.OTHERS,
        doc_type="cheque_office",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot"),
        pagination_policy="none",
        note="بلا قالب رسمي مثبت بعد.",
    ),
    "fiche_versement_ar": DocumentRecipe(
        key="fiche_versement_ar",
        label="بطاقة الدفع بالعربية (حساب الزبائن/المكتب)",
        group=library.OTHERS,
        doc_type="fiche_versement_ar",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "accounting"),
        pagination_policy="none",
        note="بطاقة دفع مستقلة — لا تستقبل بنود أصل العقد.",
    ),
    "fiche_versement": DocumentRecipe(
        key="fiche_versement",
        label="بطاقة الدفع بالفرنسية (Fiche de Versement)",
        group=library.OTHERS,
        doc_type="fiche_versement",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "accounting"),
        pagination_policy="none",
        note="بطاقة دفع بالفرنسية — لا تستقبل بنود أصل العقد.",
    ),
    "bulletin_versement": DocumentRecipe(
        key="bulletin_versement",
        label="قسيمة الإيداع (BULLETIN DE VERSEMENT)",
        group=library.OTHERS,
        doc_type="bulletin_versement",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot", "accounting"),
        pagination_policy="none",
        note="قسيمة إيداع مستقلة — لا تستقبل بنود أصل العقد.",
    ),
    "statistiques": DocumentRecipe(
        key="statistiques",
        label="الإحصائيات الفصلية",
        group=library.OTHERS,
        doc_type="statistiques",
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "statistics"),
        pagination_policy="preserve_template",
        note="بلا قالب رسمي مثبت بعد.",
    ),
}


def get_recipe(template_key: str) -> DocumentRecipe:
    """Return the production recipe for ``template_key``, defaulting safely to no-clauses."""
    if template_key in DOCUMENT_RECIPES:
        return DOCUMENT_RECIPES[template_key]
    return DocumentRecipe(
        key=template_key,
        label=template_key,
        group=library.OTHERS,
        doc_type=template_key,
        include_clauses=False,
        clause_mode="none",
        data_sources=("office", "depot"),
        pagination_policy="preserve_template",
        note="وصفة افتراضية لقالب مخصّص غير مسجّل.",
    )


def list_recipes() -> list[dict[str, Any]]:
    """Return serialized production recipes in library display order."""
    ordered = [DOCUMENT_RECIPES[dt.key].as_dict() for dt in library.DOC_TYPES if dt.key in DOCUMENT_RECIPES]
    return ordered
