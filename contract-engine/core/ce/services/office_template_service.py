"""تخصيص قوالب الوثائق لكل مكتب توثيق — Python وحده مصدر الحقيقة.

النموذج:
  * القالب الافتراضي: ملف DOCX الرسمي المشحون مع البرنامج. لا يُعدَّل أبدًا ولا يُستبدل
    بملف المكتب. نسخته المثبّتة في ``<data>/library`` تُصلح من البيان عند الإقلاع فقط.
  * قالب المكتب: نسخة واحدة لكل نوع وثيقة، مخزّنة في الخزنة بمسار ثابت
    ``vault/templates/office/<key>.docx`` (مشفّرة بتشفير الخزنة الحالي عند تفعيله).
    سجلّ تفعيلها (البصمة والحجم وتاريخ الاستيراد) في جدول الإعدادات.
  * القالب الفعّال: قالب المكتب إن وُجد وسَلِم (بصمته تطابق السجل)، وإلا الافتراضي.
    لا يوجد سجل تاريخي ولا إصدارات: الاستيراد يستبدل الملف في مكانه بكتابة ذرّية.

Python يفحص الملف قبل أي استبدال: بنية OOXML، الرموز المعروفة والمجزأة، الإلزامية،
الكتل، ثم تصيير تجريبي بالمحرك نفسه. أي فشل يُبقي قالب المكتب السابق كما هو.
"""
from __future__ import annotations

from .. import library, recipes
from ..crypto import CryptoError, LockedError
from ..db import sha256_hex, utcnow
from ..docx_engine import (
    normalize_template,
    render,
    template_token_stream,
    template_tokens,
)
from ..docx_package import package_problems
from ..docx_pagination import apply_dynamic_pagination
from ..tokens import MergeContext, scan
from ..validation import validate_render
from .common import EngineError

#: أقصى حجم لملف قالب مستورد (القوالب الرسمية كلها دون 30 KiB)
MAX_OFFICE_TEMPLATE_BYTES = 10 * 1024 * 1024

#: سجلّ قوالب المكاتب المفعّلة: {key: {sha256, bytes, imported_at}}
RECORDS_SETTING = "office_templates.records"

_SAMPLE_VALUE = "نموذج"
_SAMPLE_PARTY = {
    "name": _SAMPLE_VALUE, "nom": _SAMPLE_VALUE, "prenom": _SAMPLE_VALUE,
    "id_number": "0", "paragraph": _SAMPLE_VALUE,
}
_SAMPLE_CLAUSES = [{"title": _SAMPLE_VALUE, "body": _SAMPLE_VALUE, "position": 1}]


def office_rel_path(key: str) -> str:
    """المسار الثابت داخل الخزنة لقالب مكتب نوع وثيقة واحد."""
    return f"templates/office/{key}.docx"


def _data_names(raw_tokens: list[str]) -> set[str]:
    """أسماء الحقول (لا الكتل) في قائمة رموز."""
    names: set[str] = set()
    for raw in raw_tokens:
        for tok in scan(raw).tokens:
            if not tok.is_control:
                names.add(tok.name)
    return names


def _token_name(raw: str) -> str:
    return raw.strip("${}").split("|")[0]


class OfficeTemplateServiceMixin:
    # ------------------------------------------------------------ helpers
    @staticmethod
    def _require_official(key: str) -> None:
        if key not in library.OFFICIAL_KEYS:
            raise EngineError(f"لا يوجد قالب رسمي افتراضي لنوع الوثيقة «{key}»")

    def _office_records(self) -> dict[str, dict]:
        return self.settings.get_json(RECORDS_SETTING, {}) or {}

    def _save_office_records(self, records: dict[str, dict]) -> None:
        self.settings.set_json(RECORDS_SETTING, records)

    def default_template_bytes(self, key: str) -> bytes:
        """النسخة الرسمية الأصلية من ملف البرنامج، بعد التحقق من بصمتها."""
        self._require_official(key)
        try:
            return library.verified_original(self.templates_dir, key)
        except ValueError as exc:
            raise EngineError(
                f"القالب الافتراضي «{key}» تالف أو غير مطابق للبيان ({exc}) — أعد التثبيت"
            ) from exc

    def default_installed_bytes(self, key: str) -> bytes:
        """النسخة المثبّتة من القالب الافتراضي في مجلد المكتبة (ما يصيّره المحرك افتراضيًا)."""
        path = self.lib_dir / f"{key}.docx"
        row = self.templates.by_key(key)
        if not path.exists() or (row and row["status"] != "INSTALLED"):
            raise EngineError(f"القالب «{key}» غير مثبّت — راجع المكتبة")
        return path.read_bytes()

    def _office_state(self, key: str) -> tuple[str, bytes | None]:
        """(state, bytes): state ∈ {none, active, damaged}. bytes للحالة active فقط."""
        record = self._office_records().get(key)
        if not record:
            return "none", None
        try:
            data = self.vault.read(office_rel_path(key))
        except LockedError:
            raise
        except (OSError, CryptoError, RuntimeError, PermissionError, ValueError):
            return "damaged", None
        if sha256_hex(data) != record.get("sha256") or len(data) != record.get("bytes"):
            return "damaged", None
        return "active", data

    # ------------------------------------------------------------ selection
    def office_template_bytes(self, key: str) -> bytes | None:
        """قالب المكتب الفعّال إن وُجد وسَلِم، وإلا ``None`` (فيُستخدم الافتراضي)."""
        if key not in library.OFFICIAL_KEYS:
            return None
        state, data = self._office_state(key)
        return data if state == "active" else None

    def effective_template_bytes(self, key: str) -> bytes:
        """القالب الذي يصيّره المحرك الآن: قالب المكتب إن كان سليمًا، وإلا الافتراضي."""
        data = self.office_template_bytes(key)
        return data if data is not None else self.default_installed_bytes(key)

    def template_fingerprint(self, key: str) -> str:
        """بصمة القالب الفعّال (SHA-256 لبايتاته) — تُسجَّل عند الاعتماد وتدخل بصمة نسخة العمل."""
        return sha256_hex(self.effective_template_bytes(key))

    def office_template_fingerprints(self) -> dict[str, str]:
        """بصمات القوالب الفعّالة للأنواع التي لها سجل مكتب فقط.

        تُضاف إلى بصمة المسوّدة، فلا تتغيّر بصمات المكاتب التي لم تخصّص شيئًا.
        """
        return {
            key: self.template_fingerprint(key)
            for key in sorted(self._office_records())
            if key in library.OFFICIAL_KEYS
        }

    # ------------------------------------------------------------ validation
    def validate_office_template(self, key: str, payload: bytes) -> dict:
        """فحص ملف مرشّح قبل تفعيله. لا يكتب شيئًا؛ يعيد التقرير فقط."""
        self._require_official(key)
        problems: list[str] = []
        warnings: list[str] = []
        report = {"key": key, "ok": False, "problems": problems,
                  "warnings": warnings, "tokens": 0, "split_tokens": 0}
        if not payload:
            problems.append("الملف فارغ")
            return report
        if len(payload) > MAX_OFFICE_TEMPLATE_BYTES:
            problems.append("حجم الملف يتجاوز الحد المسموح")
            return report

        # 1–3: DOCX صالح وبنية OOXML سليمة (أجزاء، علاقات، ترميز XML، بصمات ZIP)
        structural = package_problems(payload)
        if structural:
            problems.append("ملف DOCX غير سليم: " + "؛ ".join(structural[:3]))
            return report

        # 4: الرموز المعروفة والمجهولة والمجزأة
        normalized, findings = normalize_template(payload)
        split = sum(f["split_tokens"] for f in findings)
        report["split_tokens"] = split
        if split:
            warnings.append(f"{split} رمزًا مجزأً بين مقاطع Word — يُجمَّع تلقائيًا عند التصيير")
        tokens = set(template_tokens(normalized)["tokens"])
        report["tokens"] = len(tokens)
        default_tokens = set(template_tokens(normalize_template(
            self.default_template_bytes(key))[0])["tokens"])
        default_names = _data_names(sorted(default_tokens))
        office_names = _data_names(sorted(tokens))
        unknown = sorted(
            name for name in office_names - default_names
            if name not in self.KNOWN_EXPORT_TOKENS
        )
        if unknown:
            problems.append("رموز مجهولة لا يعرفها المحرك: " + "، ".join(unknown))

        # 5: الرموز الإلزامية = كل رموز القالب الرسمي (بالمعنى الحرفي) + رموز وصفة الوثيقة
        required = set(default_tokens)
        required_names = set(recipes.get_recipe(key).required_tokens)
        missing = sorted(required - tokens)
        missing_names = sorted(
            name for name in required_names if name not in {_token_name(t) for t in tokens}
        )
        if missing:
            problems.append("رموز إلزامية مفقودة أو مُغيَّرة المعنى: " + "، ".join(missing))
        if missing_names:
            problems.append("حقول تحتاجها وصفة الوثيقة غير موجودة: " + "، ".join(missing_names))

        # 6: كتل التحكم متوازنة ومتداخلة بصورة صحيحة (على النص المجمَّع)
        stream = [t.strip("${}") for t in template_token_stream(normalized)]
        structure = self._structure_problems(stream)
        if structure:
            problems.append("كتل التحكم غير متوازنة (${block} / ${if} / ${each})")

        # 7–8: تصيير تجريبي بمحرك Python ثم فحص النتيجة كما في الاعتماد
        if not problems:
            problems.extend(self._trial_render(key, payload))

        report["ok"] = not problems
        return report

    def _trial_render(self, key: str, payload: bytes) -> list[str]:
        """تصيير الملف المرشّح ببيانات نموذجية بالمسار نفسه الذي يستخدمه التصدير."""
        recipe = recipes.get_recipe(key)
        names = template_tokens(normalize_template(payload)[0])["names"]
        values = {name: _SAMPLE_VALUE for name in names}
        context = MergeContext(
            values=values,
            variables={},
            entity_tags={},
            aliases={},
            lists={"parties": [dict(_SAMPLE_PARTY)]},
        )
        clauses = list(_SAMPLE_CLAUSES) if recipe.include_clauses else []
        try:
            out, report = render(payload, context, clauses)
            if recipe.pagination_policy == "arabic_ordinal_footer":
                out, _meta = apply_dynamic_pagination(out, policy=recipe.pagination_policy)
        except Exception as exc:  # noqa: BLE001 - any engine failure is a refusal
            return [f"فشل التصيير التجريبي: {type(exc).__name__}"]
        problems = [
            f"التصيير التجريبي: {issue.message}"
            for issue in validate_render(report, out, require_index=False,
                                         require_signing_date=False).errors
        ]
        if package_problems(out):
            problems.append("التصيير التجريبي أنتج ملف DOCX غير سليم")
        return problems

    # ------------------------------------------------------------ mutations
    def import_office_template(self, key: str, payload: bytes, actor: str = "local") -> dict:
        """استيراد قالب معدّل: يُفحص كليًا قبل أن يحلّ محلّ قالب المكتب السابق."""
        self._require("admin")
        self._require_official(key)
        report = self.validate_office_template(key, payload)
        if not report["ok"]:
            self.audit.append(actor, "office_template.rejected", "system", 0,
                              f"{key} problems={len(report['problems'])}", "REQ-TPL-02")
            raise EngineError(
                "لم يُفعَّل القالب لأنه لم يجتز الفحص؛ بقي القالب السابق كما هو: "
                + " | ".join(report["problems"])
            )
        digest = sha256_hex(payload)
        # كتابة ذرّية في المسار الثابت: لا ملفات يتيمة ولا نسخ متراكمة
        self.vault.put(office_rel_path(key), payload)
        records = self._office_records()
        records[key] = {"sha256": digest, "bytes": len(payload), "imported_at": utcnow()}
        self._save_office_records(records)
        self.audit.append(actor, "office_template.import", "system", 0,
                          f"{key} sha256={digest[:16]}…", "REQ-TPL-02")
        return {"key": key, "imported": True, "warnings": report["warnings"],
                **self.office_template_status(key)}

    def restore_default_template(self, key: str, actor: str = "local") -> dict:
        """إزالة تخصيص هذا النوع فقط والعودة إلى الافتراضي. لا تمس بقية الأنواع."""
        self._require("admin")
        self._require_official(key)
        records = self._office_records()
        if key in records:
            # السجل أولًا: يتوقف المحرك فورًا عن استخدام التخصيص، ثم يُحذف الملف
            records.pop(key)
            self._save_office_records(records)
            self.vault.delete(office_rel_path(key))
            self.audit.append(actor, "office_template.restore", "system", 0,
                              f"{key} → default", "REQ-TPL-02")
        return {"key": key, "restored": True, **self.office_template_status(key)}

    def download_office_template_bytes(self, key: str) -> bytes:
        """النسخة الفعّالة من المكتب للتنزيل — تُرفض إن لم يوجد تخصيص سليم."""
        self._require_official(key)
        data = self.office_template_bytes(key)
        if data is None:
            raise EngineError("لا يوجد قالب مكتب مفعّل لهذا النوع")
        return data

    # ------------------------------------------------------------ status
    def office_template_status(self, key: str) -> dict:
        self._require_official(key)
        state, _data = self._office_state(key)
        record = self._office_records().get(key) or {}
        return {
            "key": key,
            "office_state": state,
            "office_imported_at": record.get("imported_at", "") if state != "none" else "",
            "source": "office" if state == "active" else "default",
        }

    def office_template_statuses(self) -> dict[str, dict]:
        return {key: self.office_template_status(key) for key in library.OFFICIAL_KEYS}
