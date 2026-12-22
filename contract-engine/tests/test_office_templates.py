"""تخصيص قوالب المكاتب: Python مصدر الحقيقة، والافتراضي لا يُمسّ.

تغطي حالات القبول 1–12 من المواصفة (الحالة 13 — عدم وجود منطق DOCX في JavaScript —
في tests/test_frontend_architecture.py). الاختبارات تستخدم الملفات الرسمية الحقيقية
وتعدّل نسخًا منها فقط داخل مجلد مؤقت.
"""
from __future__ import annotations

import io
import pathlib
import zipfile

import pytest

from ce import library
from ce.db import sha256_hex
from ce.docx_engine import normalize_template
from ce.docx_package import package_problems
from ce.export import docx_text
from ce.service import Engine, EngineError, default_templates_dir
from ce.services.office_template_service import office_rel_path
from helpers import make_docx
from test_flow import approve_and_index, prepare

MATN_DIR = default_templates_dir()
MARKER = "مكتب توثيق تجريبي — نص ثابت من القالب المعدّل"


# --------------------------------------------------------------------------- #
# helpers: صنع نسخ معدّلة من القالب الرسمي (نص ثابت فقط، والرموز تبقى كما هي)
# --------------------------------------------------------------------------- #
def _official(key: str) -> bytes:
    return (MATN_DIR / f"{key}.docx").read_bytes()


def _edited(key: str, marker: str = MARKER, *, drop: str = "", add: str = "") -> bytes:
    """نسخة من القالب الرسمي بفقرة نصية إضافية؛ ``drop``/``add`` لتجارب الفشل.

    تُعاد تجميع الرموز المجزأة أولًا (كما يفعل Word عند التحرير) حتى تظهر الرموز
    متصلة في XML فيمكن حذفها أو تغييرها بدقة.
    """
    raw = normalize_template(_official(key))[0]
    zin = zipfile.ZipFile(io.BytesIO(raw))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                text = data.decode("utf-8")
                if drop:
                    assert drop in text, f"الرمز {drop} غير موجود في القالب الأصلي"
                    text = text.replace(drop, "", 1)
                para = (f'<w:p><w:r><w:t xml:space="preserve">{marker}</w:t></w:r>'
                        f'<w:r><w:t xml:space="preserve">{add}</w:t></w:r></w:p>')
                head = text.index("<w:body>") + len("<w:body>")
                text = text[:head] + para + text[head:]
                data = text.encode("utf-8")
            zout.writestr(item, data)
    return out.getvalue()


def _vault_office_files(eng: Engine) -> list[str]:
    root = eng.vault.root / "templates" / "office"
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) \
        if root.exists() else []


def _rendered_text(eng: Engine, depot: int, key: str = "acte") -> str:
    payload, _report = eng.render_preview(depot, key)
    return "\n".join(docx_text(payload))


def _default_sha(key: str) -> str:
    return sha256_hex(_official(key))


# --------------------------------------------------------------------------- #
# 1. تثبيت جديد يستخدم القالب الافتراضي
# --------------------------------------------------------------------------- #
def test_fresh_install_uses_default_template(engine):
    for key in library.OFFICIAL_KEYS:
        status = engine.office_template_status(key)
        assert status["office_state"] == "none" and status["source"] == "default"
    assert engine.effective_template_bytes("acte") == (engine.lib_dir / "acte.docx").read_bytes()
    assert engine.template_fingerprint("acte") == _default_sha("acte")
    assert _vault_office_files(engine) == []
    assert engine.settings.get_json("office_templates.records", {}) == {}


# --------------------------------------------------------------------------- #
# 2. استيراد قالب مكتب صالح يجعله القالب الفعّال
# --------------------------------------------------------------------------- #
def test_valid_import_becomes_effective_and_default_stays_intact(engine):
    edited = _edited("acte")
    result = engine.import_office_template("acte", edited)
    assert result["imported"] is True
    assert result["office_state"] == "active" and result["source"] == "office"
    assert engine.effective_template_bytes("acte") == edited
    # الملف في الخزنة في المسار الثابت، والمكتبة الافتراضية لم تتغير بايت
    assert _vault_office_files(engine) == ["acte.docx"]
    assert (engine.vault.root / office_rel_path("acte")).is_file()
    assert (engine.lib_dir / "acte.docx").read_bytes() == _official("acte")
    assert engine.default_template_bytes("acte") == _official("acte")


# --------------------------------------------------------------------------- #
# 3. التصيير يستخدم قالب المكتب فعلًا
# --------------------------------------------------------------------------- #
def test_rendering_uses_office_template(engine):
    depot, _ = prepare(engine)
    assert MARKER not in _rendered_text(engine, depot)
    engine.import_office_template("acte", _edited("acte"))
    assert MARKER in _rendered_text(engine, depot)


# --------------------------------------------------------------------------- #
# 4. استيراد قالب آخر يستبدل السابق بدل إنشاء سجل إصدارات
# --------------------------------------------------------------------------- #
def test_second_import_replaces_previous_without_history(engine):
    first = _edited("acte", "النص الأول للمكتب")
    second = _edited("acte", "النص الثاني للمكتب")
    engine.import_office_template("acte", first)
    engine.import_office_template("acte", second)
    engine.import_office_template("acte", second)  # إعادة الاستيراد نفسه لا تنشئ شيئًا
    assert _vault_office_files(engine) == ["acte.docx"]
    records = engine.settings.get_json("office_templates.records", {})
    assert list(records) == ["acte"]
    assert records["acte"]["sha256"] == sha256_hex(second)
    assert engine.effective_template_bytes("acte") == second
    # لا يوجد أي ملف مؤقت أو يتيم في مجلد الخزنة
    leftovers = [p.name for p in (engine.vault.root / "templates").rglob("*")
                 if p.is_file() and p.name != "acte.docx"]
    assert leftovers == []


# --------------------------------------------------------------------------- #
# 5. استعادة الافتراضي تجعل المحرك يستخدم الملف الأصلي
# --------------------------------------------------------------------------- #
def test_restore_default_returns_engine_to_original(engine):
    depot, _ = prepare(engine)
    engine.import_office_template("acte", _edited("acte"))
    assert MARKER in _rendered_text(engine, depot)

    result = engine.restore_default_template("acte")
    assert result["office_state"] == "none"
    assert engine.effective_template_bytes("acte") == _official("acte")
    assert engine.template_fingerprint("acte") == _default_sha("acte")
    assert not (engine.vault.root / office_rel_path("acte")).exists()
    assert MARKER not in _rendered_text(engine, depot)
    # الاستعادة مرة ثانية لا تفشل (لا شيء لإزالته)
    assert engine.restore_default_template("acte")["office_state"] == "none"


# --------------------------------------------------------------------------- #
# 6. تخصيص نوع وثيقة لا يؤثر على بقية الأنواع
# --------------------------------------------------------------------------- #
def test_customising_one_type_leaves_others_untouched(engine):
    engine.import_office_template("acte", _edited("acte"))
    assert engine.office_template_status("extrait")["office_state"] == "none"
    assert engine.effective_template_bytes("extrait") == _official("extrait")
    assert engine.template_fingerprint("extrait") == _default_sha("extrait")
    assert engine.office_template_fingerprints() == {"acte": engine.template_fingerprint("acte")}


# --------------------------------------------------------------------------- #
# 7. فشل استيراد DOCX تالف لا يمس القالب الفعّال
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bad", [
    b"not a zip at all",
    b"",
    "missing_required",   # يحذف رمزًا إلزاميًا من القالب الرسمي
    "unknown_token",      # يضيف رمزًا لا يعرفه المحرك
    "broken_block",       # يكسر توازن كتلة التحكم
])
def test_failed_import_keeps_effective_template(engine, bad):
    good = _edited("acte", "قالب سليم سابق")
    engine.import_office_template("acte", good)
    before_bytes = engine.effective_template_bytes("acte")
    before_record = engine.settings.get_json("office_templates.records", {})["acte"]

    if bad == "missing_required":
        payload = _edited("acte", drop="${office_name}")
    elif bad == "unknown_token":
        payload = _edited("acte", add="${xx_not_a_known_field}")
    elif bad == "broken_block":
        payload = _edited("acte", drop="${/block}")
    else:
        payload = bad

    with pytest.raises(EngineError) as exc:
        engine.import_office_template("acte", payload)
    assert "بقي القالب السابق" in str(exc.value)
    assert engine.effective_template_bytes("acte") == before_bytes == good
    assert engine.settings.get_json("office_templates.records", {})["acte"] == before_record
    assert _vault_office_files(engine) == ["acte.docx"]


def test_failed_first_import_keeps_default(engine):
    with pytest.raises(EngineError):
        engine.import_office_template("acte", b"PK-broken")
    assert engine.office_template_status("acte")["office_state"] == "none"
    assert engine.effective_template_bytes("acte") == _official("acte")
    assert _vault_office_files(engine) == []


def test_damaged_office_file_falls_back_to_default_and_is_reported(engine):
    engine.import_office_template("acte", _edited("acte"))
    (engine.vault.root / office_rel_path("acte")).write_bytes(b"tampered on disk")
    status = engine.office_template_status("acte")
    assert status["office_state"] == "damaged"
    assert engine.effective_template_bytes("acte") == _official("acte")
    # الاستعادة تُصلح الحالة التالفة
    engine.restore_default_template("acte")
    assert engine.office_template_status("acte")["office_state"] == "none"


# --------------------------------------------------------------------------- #
# 8. حذف تخصيص نوع وثيقة لا يحذف بقية التخصيصات
# --------------------------------------------------------------------------- #
def test_restore_one_type_keeps_other_customisations(engine):
    engine.import_office_template("acte", _edited("acte"))
    engine.import_office_template("extrait", _edited("extrait"))
    engine.restore_default_template("acte")
    assert engine.office_template_status("extrait")["office_state"] == "active"
    assert engine.effective_template_bytes("extrait") == _edited("extrait")
    assert _vault_office_files(engine) == ["extrait.docx"]
    assert list(engine.settings.get_json("office_templates.records", {})) == ["extrait"]


# --------------------------------------------------------------------------- #
# 9. تحديث المكتبة الأصلية لا يمس قوالب المكتب
# --------------------------------------------------------------------------- #
def test_library_reinstall_does_not_touch_office_templates(engine):
    edited = _edited("acte")
    engine.import_office_template("acte", edited)
    vault_before = (engine.vault.root / office_rel_path("acte")).read_bytes()
    records_before = engine.settings.get_json("office_templates.records", {})

    # محاكاة تلف النسخة المثبّتة من الافتراضي ثم إعادة تثبيت (ما يفعله تحديث البرنامج)
    (engine.lib_dir / "acte.docx").write_bytes(b"corrupted default copy")
    result = engine.install_library()
    assert result.complete
    assert (engine.lib_dir / "acte.docx").read_bytes() == _official("acte")

    assert (engine.vault.root / office_rel_path("acte")).read_bytes() == vault_before
    assert engine.settings.get_json("office_templates.records", {}) == records_before
    assert engine.effective_template_bytes("acte") == edited
    # ولا يلمس التثبيت الافتراضي أي شيء في الخزنة
    engine.install_library()
    assert _vault_office_files(engine) == ["acte.docx"]


def test_default_template_cannot_be_replaced_by_office_file(engine):
    """قوالب المكتب تُكتب في الخزنة فقط؛ مجلد المكتبة الافتراضية لا يتغير بالاستيراد."""
    before = {key: (engine.lib_dir / f"{key}.docx").read_bytes() for key in library.OFFICIAL_KEYS}
    engine.import_office_template("acte", _edited("acte"))
    engine.import_office_template("extrait", _edited("extrait"))
    after = {key: (engine.lib_dir / f"{key}.docx").read_bytes() for key in library.OFFICIAL_KEYS}
    assert before == after
    assert not list(engine.lib_dir.glob("*.docx.tmp"))


# --------------------------------------------------------------------------- #
# 10. النسخ الاحتياطي والاستعادة يحافظان على التخصيص
# --------------------------------------------------------------------------- #
def test_backup_and_restore_keep_office_template(tmp_path):
    src = Engine(data_dir=tmp_path / "office", auto_vault=False, enforce_license=False)
    src.install_library()
    edited = _edited("acte")
    src.import_office_template("acte", edited)
    backup = tmp_path / "backup.zip"
    src.backup(backup)
    src.close()

    restored_dir = tmp_path / "restored"
    Engine.restore_backup(backup, restored_dir)
    eng = Engine(data_dir=restored_dir, auto_vault=False, enforce_license=False)
    try:
        eng.install_library()
        assert eng.office_template_status("acte")["office_state"] == "active"
        assert eng.effective_template_bytes("acte") == edited
        assert _vault_office_files(eng) == ["acte.docx"]
    finally:
        eng.close()


# --------------------------------------------------------------------------- #
# 11. تغيير القالب يغيّر بصمة نسخة العمل ويجعل النسخة القديمة غير محدثة
# --------------------------------------------------------------------------- #
def test_template_change_makes_working_copy_stale(engine):
    depot, _ = prepare(engine)
    engine.download_working_copy(depot)
    before = engine.working_copy_status(depot)
    assert before["up_to_date"] is True
    fingerprint_before = engine.draft_fingerprint(depot)

    engine.import_office_template("acte", _edited("acte"))
    assert engine.draft_fingerprint(depot) != fingerprint_before
    stale = engine.working_copy_status(depot)
    assert stale["up_to_date"] is False and stale["status"] == "stale"
    assert "قالب المكتب" in stale["reason"]

    # إعادة إنشاء نسخة العمل تستخدم القالب الجديد وتعيد التحديث
    engine.download_working_copy(depot)
    fresh = engine.working_copy_status(depot)
    assert fresh["up_to_date"] is True
    assert fresh["abs_path"]
    assert MARKER in "\n".join(docx_text(pathlib.Path(fresh["abs_path"]).read_bytes()))

    # استعادة الافتراضي تجعل النسخة الحالية قديمة من جديد
    engine.restore_default_template("acte")
    assert engine.working_copy_status(depot)["up_to_date"] is False


def test_fingerprint_unchanged_without_customisation(engine):
    """لا تخصيص = بصمة المسوّدة كما كانت قبل الميزة (لا تنكسر نسخ العمل القائمة)."""
    depot, _ = prepare(engine)
    assert engine.office_template_fingerprints() == {}
    base = engine.draft_fingerprint(depot)
    engine.import_office_template("acte", _edited("acte"))
    engine.restore_default_template("acte")
    assert engine.draft_fingerprint(depot) == base


# --------------------------------------------------------------------------- #
# 12. الوثائق المعتمدة سابقًا لا تتغير بعد تعديل القالب
# --------------------------------------------------------------------------- #
def test_approved_acte_is_frozen_when_template_changes(engine):
    depot, _ = prepare(engine)
    approve_and_index(engine, depot)
    attestation = engine.attestations.by_depot(depot)
    stored_before = engine.vault.read(attestation["doc_path"])
    assert sha256_hex(stored_before) == attestation["docx_sha"]
    assert attestation["template_sha"] == _default_sha("acte")

    engine.import_office_template("acte", _edited("acte"))

    # الأصل المعتمد في الخزنة لم يتغير بايتًا، وبصمته كما سُجّلت
    assert engine.vault.read(attestation["doc_path"]) == stored_before
    assert sha256_hex(engine.vault.read(attestation["doc_path"])) == attestation["docx_sha"]
    # تصدير أصل العقد بقالب مختلف عمّا اعتُمد به مرفوض صراحةً
    with pytest.raises(EngineError) as exc:
        engine.export_document(depot, "acte")
    assert "تغيّر بعد اعتماد" in str(exc.value)
    # بقية أنواع الوثائق لا تتأثر بقالب الأصل
    assert engine.export_document(depot, "extrait")["sha256"]

    # استعادة القالب الذي اعتُمد به تعيد التصدير
    engine.restore_default_template("acte")
    assert engine.export_document(depot, "acte")["sha256"]


def test_legacy_attestation_without_pin_is_checked_against_default(engine):
    """الاعتمادات القديمة (قبل الترحيل 0008) قيمة تثبيتها فارغة: تُقارن بالافتراضي."""
    depot, _ = prepare(engine)
    approve_and_index(engine, depot)
    attestation = engine.attestations.by_depot(depot)
    assert attestation["template_sha"] == _default_sha("acte")
    engine.db.conn.execute("DROP TRIGGER IF EXISTS attestation_no_update")
    engine.db.conn.execute("UPDATE attestation SET template_sha='' WHERE id=?", (attestation["id"],))
    assert engine.attestations.by_depot(depot)["template_sha"] == ""
    engine.export_document(depot, "acte")  # بالافتراضي: مسموح
    engine.import_office_template("acte", _edited("acte"))
    with pytest.raises(EngineError):
        engine.export_document(depot, "acte")


# --------------------------------------------------------------------------- #
# فحوص إضافية على الفاحص نفسه
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("key", library.OFFICIAL_KEYS)
def test_every_official_template_passes_its_own_import_check(engine, key):
    report = engine.validate_office_template(key, _official(key))
    assert report["ok"], report["problems"]


def test_validation_is_read_only(engine):
    before = engine.settings.get_json("office_templates.records", {})
    engine.validate_office_template("acte", _edited("acte"))
    assert engine.settings.get_json("office_templates.records", {}) == before
    assert _vault_office_files(engine) == []


def test_only_official_types_accept_office_templates(engine):
    with pytest.raises(EngineError):
        engine.import_office_template("reference", _edited("acte"))
    with pytest.raises(EngineError):
        engine.restore_default_template("proces_verbal")


def test_imported_file_is_structurally_valid_package(engine):
    engine.import_office_template("acte", _edited("acte"))
    assert package_problems(engine.effective_template_bytes("acte")) == []


def test_make_docx_helper_is_not_a_template(engine):
    """قالب بلا رموز إلزامية (ملف DOCX عشوائي من المساعدات) يُرفض."""
    with pytest.raises(EngineError):
        engine.import_office_template("acte", make_docx("<w:p/>"))


def test_office_template_is_encrypted_on_disk_when_vault_is_encrypted(tmp_path):
    """تشفير الخزنة مفعّل: قالب المكتب يُخزَّن مشفرًا (لا ZIP/DOCX صريح) ويُقرأ سليمًا."""
    from ce import crypto

    eng = Engine(data_dir=tmp_path / "enc")
    try:
        eng.install_library()
        eng.setup_encryption("passphrase-office-template")
        edited = _edited("acte")
        eng.import_office_template("acte", edited)
        stored = (eng.vault.root / office_rel_path("acte")).read_bytes()
        assert crypto.is_sealed(stored)
        assert not stored.startswith(b"PK")
        assert eng.effective_template_bytes("acte") == edited
        assert eng.encryption_status()["vault_plaintext_files"] == 0
    finally:
        eng.close()
