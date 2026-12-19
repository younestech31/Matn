"""إغلاق تسرّب البيانات الشخصية (P0): لا اسم موكل في القاعدة كنص صريح.

إعادة إنتاج المراجعة كانت صحيحة تمامًا: اسم المستلم في `audit_log.detail`، واسم
المرفق في `depot_document.original_name`، وسبب المراجعة في `revision.reason`،
واسم الطرف في `generated_file.original_name` — كلها نص صريح، ومع ذلك
`pii_inventory()` أعادت `ok=True` و`health_check()` قال سليم.

هذا الملف يثبت العكس: علامات اختبار مميّزة تمرّ في كل المسارات، ثم يُفتح ملف
SQLite **خامًا** ويُبحث عنها في كل جدول وكل عمود.
"""
from __future__ import annotations

import pathlib
import sqlite3

import pytest

from ce import lifecycle
from ce.service import Engine, EngineError

ROOT = pathlib.Path(__file__).resolve().parents[1]
PASS = "عبارة-قوية-للغاية-777"

#: علامات لا تُوجد في أي بيانات عرض — إن ظهرت فالتسريب قائم
MARK_PARTY = "زليخة-بن-عمران-ماركر"
MARK_RECIPIENT = "مستلم-خاص-ماركر-3311"
MARK_FILE = "شهادة-ملكية-ماركر-1234.pdf"
MARK_REASON = "سبب-المراجعة-ماركر-9988"
MARK_NOTE = "ملاحظة-عميل-ماركر-5522"
MARKERS = (MARK_PARTY, MARK_RECIPIENT, MARK_FILE, MARK_REASON, MARK_NOTE)


def _full_case(tmp_path, *, encrypt: bool = True) -> Engine:
    engine = Engine(data_dir=tmp_path / "data",
                    source_dir=ROOT / "assets" / "templates" / "source")
    engine.install_library()
    engine.seed_demo_office()
    if encrypt:
        engine.setup_encryption(PASS)
    depot = engine.create_depot(party1=MARK_PARTY, party2="سعاد النمر",
                                type_label="بيع عقار", received_at="2026-03-01",
                                note=MARK_NOTE)
    for label in engine.missing_documents(depot):
        engine.attach_document(depot, label, MARK_FILE, b"%PDF-1.4 demo")
    if engine.depot(depot)["state"] == lifecycle.DEPOSIT:
        engine.advance(depot, lifecycle.READY)
    engine.set_signing_dates(depot, [{"signed_at": "2026-03-04", "is_designated": True}])
    engine.start_draft(depot, markdown="# موضوع\nبيع [الثمن] دج.\n")
    engine.set_variable(depot, "الثمن", "1200", vtype="amount")
    engine.save_draft(depot, markdown="# موضوع\nبيع 1200 دج.\n", reason=MARK_REASON)
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")
    engine.export_document(depot, "acte")
    engine.deliver(depot, "أصل العقد", MARK_RECIPIENT, note=MARK_NOTE)
    return engine


def _raw_hits(db_path: pathlib.Path) -> list[str]:
    """كل موضع يحمل علامة كنص — يُقرأ من الملف الخام لا من طبقة الخدمة."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    hits: list[str] = []
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info('{table}')")]
            for row in conn.execute(f"SELECT * FROM '{table}'"):
                for col in cols:
                    value = row[col]
                    if not isinstance(value, str):
                        continue
                    for marker in MARKERS:
                        if marker in value:
                            hits.append(f"{table}.{col}={value[:60]!r}")
    finally:
        conn.close()
    return hits


def test_no_client_data_reaches_the_raw_database(tmp_path):
    """الاختبار الذي طلبته المراجعة حرفيًا: علامات مميّزة ⇒ صفر ظهور خام."""
    engine = _full_case(tmp_path)
    db_path = engine.db.path
    engine.close()

    hits = _raw_hits(db_path)
    assert hits == [], "تسرّب نص صريح في القاعدة: " + " | ".join(hits[:6])


def test_the_same_case_without_encryption_is_flagged_not_ignored(tmp_path):
    """ضبط سالب: بلا تشفير لا يُدّعى السلامة — الجرد يقول إن هناك قيمًا صريحة."""
    engine = _full_case(tmp_path, encrypt=False)
    inventory = engine.pii_inventory()
    assert inventory["ok"] is False
    assert inventory["plaintext_values"] > 0
    report = engine.health_check()
    assert report["ok"] is False


def test_the_audit_trail_still_says_who_received_the_document(tmp_path):
    """التشفير لا يعمي السجل: الموظّف المفتوح له الخزنة يرى الاسم كما كتبه."""
    engine = _full_case(tmp_path)
    entries = engine.audit_entries(200)
    delivery = [e for e in entries if e["action"] == "delivery.register"]
    assert delivery and MARK_RECIPIENT in delivery[0]["detail"]


def test_the_audit_chain_verifies_while_the_vault_is_locked(tmp_path):
    """السلسلة تُحسب على المخزَّن، فتُتحقّق بلا عبارة مرور (لا تُفكّ ولا تُكشف)."""
    engine = _full_case(tmp_path)
    engine.lock_encryption()
    ok, detail = engine.verify_audit()
    assert ok is True, detail


def test_tampering_with_a_sealed_detail_is_still_detected(tmp_path):
    engine = _full_case(tmp_path)
    db_path = engine.db.path
    engine.close()
    conn = sqlite3.connect(db_path)
    # المهاجم الذي يملك القرص يستطيع إسقاط المُشغِّل — الاختبار يحاكيه
    conn.execute("DROP TRIGGER attestation_no_update") if False else None
    for (name,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='audit_log'"):
        conn.execute(f'DROP TRIGGER "{name}"')
    conn.execute("UPDATE audit_log SET detail=? WHERE action='delivery.register'",
                 ("مستلم آخر",))
    conn.commit()
    conn.close()

    reopened = Engine(data_dir=tmp_path / "data",
                      source_dir=ROOT / "assets" / "templates" / "source")
    try:
        reopened.unlock_encryption(PASS)
        ok, detail = reopened.verify_audit()
        assert ok is False and "chain" in detail
    finally:
        reopened.close()


# --------------------------------------------------------------------------- #
# الجرد لا يتجاوز ما لم يستطع فحصه
# --------------------------------------------------------------------------- #
def test_a_hand_written_plaintext_value_is_reported(tmp_path):
    engine = _full_case(tmp_path)
    engine.db.conn.execute(
        "INSERT INTO audit_log (at, actor, action, entity, entity_id, req_ref, detail,"
        " prev_hash, entry_hash) VALUES ('2026-01-01','local','x','', '', '',"
        " 'اسم-مسرّب-9999', '', '')")
    engine.db.conn.commit()
    inventory = engine.pii_inventory()
    assert inventory["ok"] is False
    assert any("audit_log.detail" in loc for loc in inventory["locations"])


def test_an_unclassified_table_fails_the_inventory(tmp_path):
    """جدول جديد من ترحيل قادم لا يمرّ صامتًا: يُطلب تصنيفه صراحةً."""
    engine = _full_case(tmp_path)
    engine.db.conn.execute("CREATE TABLE sneaky (id INTEGER PRIMARY KEY, secret TEXT)")
    engine.db.conn.commit()
    inventory = engine.pii_inventory()
    assert inventory["ok"] is False
    assert "sneaky" in inventory["unclassified"]
    report = engine.health_check()
    encryption = [c for c in report["checks"] if c["name"] == "encryption"][0]
    assert encryption["status"] == "error"
    assert "sneaky" in encryption["detail"]


def test_a_missing_covered_column_fails_instead_of_passing_silently(tmp_path):
    """العمود المفقود يعني أن الفحص لم يفحص شيئًا — فشل لا نجاح."""
    engine = _full_case(tmp_path)
    engine.db.conn.execute("ALTER TABLE depot_document DROP COLUMN original_name")
    engine.db.conn.commit()
    inventory = engine.pii_inventory()
    assert inventory["ok"] is False
    assert any("depot_document.original_name" in item
               for item in inventory["unscanned"])


# --------------------------------------------------------------------------- #
# الترحيل يحمي البيانات القديمة أيضًا
# --------------------------------------------------------------------------- #
def test_old_plaintext_rows_are_sealed_by_the_migration(tmp_path):
    """قاعدة كُتبت قبل التفعيل: الترحيل يختمها، والعلامات تختفي من الملف الخام."""
    engine = _full_case(tmp_path, encrypt=False)
    db_path = engine.db.path
    assert _raw_hits(db_path), "الضبط: البيانات القديمة صريحة قبل الترحيل"
    engine.setup_encryption(PASS)
    engine.close()

    hits = _raw_hits(db_path)
    assert hits == [], "بقيت قيم صريحة بعد الترحيل: " + " | ".join(hits[:6])


def test_the_migration_reports_what_it_sealed(tmp_path):
    engine = _full_case(tmp_path, encrypt=False)
    info = engine.setup_encryption(PASS)
    assert info["migrated_files"] >= 0
    actions = [e["action"] for e in engine.audit_entries(80)]
    assert "crypto.migrate_pii" in actions


def test_sql_default_values_are_sealed_too(tmp_path):
    """قيمة DEFAULT النصية تُملأ بعد طبقة التشفير — فتُختم قبل الإدراج.

    `create_person` بلا `nationality` كان يُنشئ صفًّا تملأ SQLite جنسيته بعد
    التشفير، فتبقى «جزائرية» نصًّا صريحًا في عمود مختوم.
    """
    engine = Engine(data_dir=tmp_path / "data",
                    source_dir=ROOT / "assets" / "templates" / "source")
    engine.install_library()
    engine.setup_encryption(PASS)
    engine.create_person(kind="natural", first_name="أحمد", last_name="الاختبار",
                         father_name="محمد", mother_name="فاطمة",
                         birth_date="1980-05-12", birth_place="وهران")
    db_path = engine.db.path
    engine.close()
    conn = sqlite3.connect(db_path)
    try:
        nationality = conn.execute("SELECT nationality FROM person").fetchone()[0]
    finally:
        conn.close()
    assert nationality != "جزائرية", "الجنسية الافتراضية كُتبت صريحة"


def test_an_ordinary_event_cannot_be_recorded_while_locked(tmp_path):
    """لا سطر تدقيق بنص صريح في عمود مختوم: الحدث العادي يُرفض والخزنة مقفلة."""
    from ce.crypto import LockedError

    engine = _full_case(tmp_path)
    engine.lock_encryption()
    with pytest.raises(LockedError):
        engine.audit.append("local", "delivery.register", "acte", 1, "اسم شخص")
    # وحادثة الفتح مسموحة لأنها بلا بيانات شخصية، وتُحفظ بلا تفصيل
    from ce.crypto import CryptoError
    with pytest.raises(CryptoError):
        engine.unlock_encryption("عبارة-خاطئة-تمامًا")
    row = [e for e in engine.audit_entries(20)
           if e["action"] == "crypto.unlock_failed"][0]
    assert row["detail"] == ""
    assert engine.pii_inventory()["ok"] is True
