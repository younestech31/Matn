"""Shared constants, errors, and helper functions for Matn Engine services."""
from __future__ import annotations

from datetime import date, datetime
import pathlib
from typing import TYPE_CHECKING

from .. import authoring, letters

if TYPE_CHECKING:
    from ..service import Engine

#: افتراضيات متابعة النواقص — قابلة للضبط من «الإعدادات» (تُخزَّن في settings)
DEFAULT_STALE_DAYS = 3          # بعدها يُعدّ الملف «متأخرًا»
DEFAULT_REMINDER_DAYS = 7       # بعدها يُستحق تذكير إن لم يقع اتصال
FOLLOWUP_KINDS = ("call", "sms", "letter", "visit", "note")
FOLLOWUP_OUTCOMES = ("answered", "no_answer", "promised", "sent", "other")
FOLLOWUP_LABELS_AR = {
    "call": "مكالمة هاتفية",
    "sms": "رسالة نصية",
    "letter": "إشعار مكتوب",
    "visit": "حضور شخصي",
    "note": "ملاحظة",
}
FOLLOWUP_OUTCOME_LABELS_AR = {
    "answered": "تمّ الرد",
    "no_answer": "لا رد",
    "promised": "وعد بإحضار الوثائق",
    "sent": "أُرسل الإشعار",
    "other": "غير ذلك",
}

SIGNING_DATE_RULES = ("last", "first", "designated")
SIGNING_DATE_RULE_LABELS_AR = {
    "last": "آخر تاريخ إمضاء",
    "first": "أول تاريخ إمضاء",
    "designated": "التاريخ المعيّن (المحدَّد)",
}

#: الواجبات الثلاثة لهوية المكتب، بأسمائها العربية (لا رموز في وجه الموظّف).
IDENTITY_REQUIRED = ("name_ar", "addr_ar", "wilaya")
IDENTITY_LABELS = {
    "name_ar": "اسم المكتب بالعربية",
    "addr_ar": "العنوان",
    "wilaya": "الولاية",
    "name_fr": "الاسم بالفرنسية",
    "addr_fr": "العنوان بالفرنسية",
    "baladia": "البلدية",
    "tasjil_office": "المحافظة العقارية",
    "tel": "الهاتف",
    "fax": "الفاكس",
    "mail": "البريد الإلكتروني",
}


class EngineError(RuntimeError):
    pass


#: ملف PDF وهمي صغير يُستخدم للمرفقات التجريبية (بيانات اختبار فقط)
DEMO_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n"
    b"%%EOF\n"
)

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
    "license.activated": "تفعيل ترخيص الجهاز",
    "license.deactivated": "إلغاء تفعيل الترخيص للنقل",
    "license.blocked": "منع عملية تجارية بسبب الترخيص",
    "docs.policy": "تحديث سياسة إلزامية الوثائق",
    "docs.required.save": "حفظ وثيقة مطلوبة لنوع عقد",
    "docs.required.delete": "حذف وثيقة مطلوبة لنوع عقد",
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

    return "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=1))
