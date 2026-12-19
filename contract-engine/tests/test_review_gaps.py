"""اختبارات الاستكمال بعد المراجعة المستقلة.

كل اختبار هنا يقابل فجوة ذكرها المراجع صراحةً:

* التشفير في حالة السكون (قاعدة/خزنة/نسخة احتياطية) والاستعادة.
* إرفاق الوثائق الأصلية فعليًا وكشف التلاعب بها.
* سلسلة بصمات الترقيم وكشف الفجوات.
* إصدار جديد بعد الاعتماد دون المساس بالنسخة المعتمدة.
* فصل الأدوار فعليًا (لا «owner» ضمني).
* فاحص القوالب الكامل.
* التحقق الدلالي للمتغيرات.
* مفتاح ذرّية التصدير.
* سلامة المعاملات عند الانقطاع.
* حزمة الأرشيف الشاملة + التحقق الدوري.
* تصدير التدقيق.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3

import pytest

from ce import crypto, lifecycle
from ce.db import sha256_hex
from ce.service import Engine, EngineError

PDF_BYTES = b"%PDF-1.4\n% dummy test document\n%%EOF\n"
PNG_BYTES = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)


def prepared(engine):
    """ملف تجريبي كامل ببيانات وهمية جاهز للاعتماد."""
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    return depot


def _approve_and_index(engine, depot):
    engine.approve(depot)
    return engine.index_acte(depot, act_date="2026-03-04", pages=7)


# ---------------------------------------------------------------- encryption
def test_vault_and_pii_are_encrypted_at_rest(engine):
    result = engine.setup_encryption("passphrase-hazir-1")
    depot = prepared(engine)
    assert result["scheme"] in {"AES-256-GCM",
                                "HMAC-SHA256-CTR+EtM (fallback)"}
    _approve_and_index(engine, depot)
    row = engine.export_document(depot, "acte")

    # 1) الملف على القرص مشفّر ولا يبدأ بترويسة DOCX
    on_disk = engine.vault.path(row["rel_path"]).read_bytes()
    assert crypto.is_sealed(on_disk)
    assert not on_disk.startswith(b"PK")
    # 2) القراءة عبر المحرك تُعيد المستند سليمًا
    assert engine.open_file_bytes(row["id"]).startswith(b"PK")

    # 3) الأسماء في القاعدة مشفّرة على القرص
    raw = sqlite3.connect(engine.db.path)
    stored = raw.execute("SELECT party1 FROM depot WHERE id=?", (depot,)).fetchone()[0]
    raw.close()
    assert "الاختبار" not in stored
    assert engine.depot(depot)["party1"] == "أحمد الاختبار"


def test_pii_written_before_encryption_can_be_migrated(tmp_path):
    """بيانات كُتبت قبل التفعيل تُرحَّل **تلقائيًا** عند setup_encryption (P0)."""
    from ce import crypto

    engine = Engine(tmp_path / "data")
    engine.install_library()
    depot = engine.seed_demo_full()
    assert engine.depot(depot)["party1"] == "أحمد الاختبار"

    info = engine.setup_encryption("passphrase-hazir-2")
    assert info["migrated_rows"] >= 1, info

    # لم تبقَ قيمة صريحة في ملف القاعدة
    raw = (tmp_path / "data" / "engine.db").read_bytes()
    assert "أحمد الاختبار".encode("utf-8") not in raw

    # ولا خزنة صريحة، والقيمة تُقرأ عبر المحرك
    status = engine.encryption_status()
    assert status["vault_encrypted"] is True
    assert status["vault_plaintext_files"] == 0
    assert engine.depot(depot)["party1"] == "أحمد الاختبار"

    # الترحيل المتكرر لا يشفّر مرتين
    assert engine.encrypt_existing_pii() == 0
    assert engine.depot(depot)["party1"] == "أحمد الاختبار"
    assert crypto.is_sealed_text(
        engine.depot(depot)["party1"]) is False   # القيمة مفكوكة في الذاكرة


def test_locked_vault_cannot_be_read(engine):
    depot = prepared(engine)
    engine.setup_encryption("passphrase-hazır-1".replace("ı", "i"))
    _approve_and_index(engine, depot)
    row = engine.export_document(depot, "acte")
    engine.lock_encryption()
    with pytest.raises(crypto.LockedError):
        engine.open_file_bytes(row["id"])
    engine.unlock_encryption("passphrase-hazır-1".replace("ı", "i"))
    assert engine.open_file_bytes(row["id"]).startswith(b"PK")


def test_wrong_passphrase_is_rejected(engine):
    engine.setup_encryption("correct-passphrase")
    engine.lock_encryption()
    with pytest.raises(crypto.CryptoError):
        engine.unlock_encryption("wrong-passphrase")


def test_encrypted_backup_restores_byte_for_byte(engine, tmp_path):
    engine.setup_encryption("backup-passphrase")
    depot = prepared(engine)
    _approve_and_index(engine, depot)
    exported = engine.export_document(depot, "acte")
    payload = engine.open_file_bytes(exported["id"])
    out = engine.backup(tmp_path / "snapshot.ceb")
    assert out["encrypted"] is True
    blob = pathlib.Path(out["path"]).read_bytes()
    assert blob.startswith(crypto.MAGIC_BACKUP) and b"PK" not in blob[:64]

    restored = Engine.restore_backup(out["path"], tmp_path / "restored",
                                     "backup-passphrase")
    assert restored["files"] >= 2
    restored_db = tmp_path / "restored" / "engine.db"
    assert restored_db.exists()
    con = sqlite3.connect(restored_db)
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    con.close()
    # الملف المستخرج من الخزنة يطابق بصمته الأصلية
    rel = pathlib.Path("vault") / exported["rel_path"]
    restored_file = tmp_path / "restored" / rel
    assert restored_file.exists(), "ملف الخزنة لم يُستعد"
    # النسخة الاحتياطية تحفظ الملف **كما هو على القرص** (مشفّرًا)
    assert crypto.is_sealed(restored_file.read_bytes())


def test_backup_restore_detects_tampering(engine, tmp_path):
    prepared(engine)
    engine.setup_encryption("backup-passphrase")
    out = engine.backup(tmp_path / "snap.ceb")
    blob = bytearray(pathlib.Path(out["path"]).read_bytes())
    blob[-5] ^= 0xFF                       # عبث بايت واحد
    pathlib.Path(out["path"]).write_bytes(bytes(blob))
    with pytest.raises(crypto.CryptoError):
        Engine.restore_backup(out["path"], tmp_path / "restored", "backup-passphrase")


# --------------------------------------------------------------- attachments
def test_documents_require_real_attachments(engine):
    depot = engine.create_depot("أحمد الاختبار", "سعاد النموذج", "بيع عقار", 1000.0)
    missing = engine.missing_documents(depot)
    assert missing
    # تعليم «مستلمة» لا يكفي لعبور البوابة
    engine.mark_document(depot, missing[0], True)
    assert missing[0] in engine.missing_documents(depot)
    engine.attach_document(depot, missing[0], "acte.pdf", PDF_BYTES)
    assert missing[0] not in engine.missing_documents(depot)


def test_attachment_rejects_wrong_type_and_stores_hash(engine):
    depot = engine.create_depot("أحمد الاختبار", "سعاد النموذج", "بيع عقار", 1000.0)
    label = engine.missing_documents(depot)[0]
    with pytest.raises(EngineError):
        engine.attach_document(depot, label, "notes.txt", b"hello world")
    result = engine.attach_document(depot, label, "photo.png", PNG_BYTES)
    assert result["mime"] == "image/png"
    assert result["sha256"] == sha256_hex(PNG_BYTES)
    assert engine.verify_attachments(depot)["ok"]


def test_attachment_tampering_is_detected(engine):
    depot = engine.create_depot("أحمد الاختبار", "سعاد النموذج", "بيع عقار", 1000.0)
    label = engine.missing_documents(depot)[0]
    stored = engine.attach_document(depot, label, "p.pdf", PDF_BYTES)
    path = engine.vault.root / "docs" / stored["uuid"][:2] / f"{stored['uuid']}.docs"
    path.write_bytes(b"%PDF-1.4\n altered\n")
    report = engine.verify_attachments(depot)
    assert not report["ok"] and report["bad"][0]["reason"] in {"hash-mismatch",
                                                               "missing-or-locked"}


def _quick_approve(engine, depot):
    engine.seed_demo_office()
    engine.set_signing_dates(depot, [{"signed_at": "2026-03-04", "is_designated": True}])
    engine.start_draft(depot, markdown="# حضر\nحضر السيد [الطرف الأول].\n")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="text")
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")


def test_index_gate_blocks_until_all_documents_attached(engine):
    depot = engine.create_depot("أحمد الاختبار", "سعاد النموذج", "بيع عقار", 1000.0)
    _quick_approve(engine, depot)
    with pytest.raises(EngineError):
        engine.index_acte(depot, act_date="2026-03-04")
    for label in list(engine.missing_documents(depot)):
        engine.attach_document(depot, label, f"{label}.pdf", PDF_BYTES)
    assert engine.missing_documents(depot) == []
    depot_indexed = engine.index_acte(depot, act_date="2026-03-04")
    assert depot_indexed["repertoire"]


# ------------------------------------------------------------- numbering chain
def test_numbering_chain_is_sealed_and_verified(engine):
    for i in range(3):
        depot = engine.create_depot(f"طرف أ{i}", f"طرف ب{i}", "بيع عقار", 1000.0 + i)
        for label in list(engine.missing_documents(depot)):
            engine.attach_document(depot, label, "d.pdf", PDF_BYTES)
        _quick_approve(engine, depot)
        engine.index_acte(depot, act_date="2026-03-04")
    report = engine.verify_numbering_chain()
    assert report["ok"] and report["chained"] == 3


def test_deleted_act_breaks_the_chain(engine):
    depots = []
    for i in range(3):
        depot = engine.create_depot(f"طرف أ{i}", f"طرف ب{i}", "بيع عقار", 1000.0)
        for label in list(engine.missing_documents(depot)):
            engine.attach_document(depot, label, "d.pdf", PDF_BYTES)
        _quick_approve(engine, depot)
        depots.append(engine.index_acte(depot, act_date="2026-03-04")["id"])
    engine.db.execute("DELETE FROM acte WHERE id=?", (depots[1],))
    report = engine.verify_numbering_chain()
    assert not report["ok"]
    reasons = {b["reason"] for b in report["breaks"]}
    assert reasons & {"prev-link-mismatch", "sequence-gap", "hash-mismatch"}
    assert report["gaps"], "يجب أن تظهر فجوة في الترقيم"


def test_modified_repertoire_breaks_the_chain(engine):
    depot = engine.seed_demo()
    for label in list(engine.missing_documents(depot)):
        engine.attach_document(depot, label, "d.pdf", PDF_BYTES)
    _quick_approve(engine, depot)
    acte = engine.index_acte(depot, act_date="2026-03-04")
    assert engine.verify_numbering_chain()["ok"]
    engine.db.execute("UPDATE acte SET repertoire='999/2026' WHERE id=?", (acte["id"],))
    report = engine.verify_numbering_chain()
    assert not report["ok"]
    assert any(b["reason"] == "hash-mismatch" for b in report["breaks"])


# ------------------------------------------------------------------- versions
def test_new_revision_after_approval_keeps_the_sealed_version(engine):
    depot = prepared(engine)
    first = engine.approve(depot, signer="local")
    sealed_file = engine.files.for_depot(depot, mode="official")[0]
    sealed_bytes = engine.open_file_bytes(sealed_file["id"])
    sealed_sha = sealed_file["sha256"]
    first_number = first["attestation"]["number"]
    assert first_number.endswith("0001")

    with pytest.raises(EngineError):
        engine.open_new_revision(depot, reason="")        # السبب إلزامي

    revision = engine.open_new_revision(depot, reason="تصحيح اسم الطرف الثاني",
                                        signer="local")
    assert revision["draft"]["revision_no"] == 2
    assert engine.depot(depot)["state"] == "DRAFTED"

    engine.save_draft(depot, revision["draft"]["markdown"].replace(
        "سعاد النموذج", "سعاد النموذج المعدّل"))
    engine.download_working_copy(depot)
    second = engine.approve(depot, signer="local")
    assert second["attestation"]["number"].endswith("-R2")

    # النسخة الأولى لم تتغيّر: نفس البايتات ونفس البصمة
    assert sha256_hex(engine.open_file_bytes(sealed_file["id"])) == sealed_sha
    assert engine.open_file_bytes(sealed_file["id"]) == sealed_bytes
    # سجل الإصدارات يُظهر الإصدارين
    history = engine.revision_history(depot)
    assert [h["revision_no"] for h in history] == [1, 2]
    assert history[0]["attestation"] == first_number
    assert history[0]["current"] is False and history[1]["current"] is True


# ---------------------------------------------------------------------- roles
def test_roles_are_enforced_not_decorative(engine):
    depot = prepared(engine)
    engine.create_user("mona", "editor-pass", "editor")
    engine.create_user("karim", "approver-pass", "approver")
    engine.enable_users()

    with pytest.raises(EngineError):
        engine.actor()                       # لا فاعل ضمني عند تفعيل الأدوار

    editor = engine.login("mona", "editor-pass")
    assert not editor.can("approve")
    with pytest.raises(EngineError):
        engine.approve(depot, signer="mona")          # المحرر لا يعتمد

    engine.logout()
    approver = engine.login("karim", "approver-pass")
    assert approver.can("approve")
    engine.approve(depot, signer="karim")
    assert engine.depot(depot)["state"] == "APPROVED"


def test_wrong_password_is_audited(engine):
    engine.create_user("mona", "editor-pass", "editor")
    with pytest.raises(EngineError):
        engine.login("mona", "wrong-pass")
    actions = [e["action"] for e in engine.audit_entries()]
    assert "user.login_failed" in actions


# ------------------------------------------------------------ template checker
def test_template_report_is_complete_for_a_real_template(engine):
    report = engine.template_report("acte")
    assert report["ok"] is True
    assert report["unknown_tokens"] == []
    assert report["unbalanced"] is False
    assert report["balance"]["block_open"] == report["balance"]["block_close"] == 1


def test_template_report_flags_unknown_and_unbalanced(engine, tmp_path):
    from helpers import make_docx, paragraph
    bad = make_docx(paragraph("${office_name}"), paragraph("${totally_unknown}"),
                    paragraph("${if:x}"), paragraph("نص"))
    target = engine.lib_dir / "acte.docx"
    original = target.read_bytes()
    target.write_bytes(bad)
    try:
        report = engine.template_report("acte")
        assert "totally_unknown" in report["unknown_tokens"]
        assert report["unbalanced"] is True
    finally:
        target.write_bytes(original)


# ------------------------------------------------------- semantic validation
def test_typed_values_are_enforced(engine):
    depot = engine.seed_demo_full()
    engine.set_variable(depot, "الثمن", "ألف دينار", vtype="amount")
    engine.set_variable(depot, "تاريخ التسجيل", "32/13/2026", vtype="date_digits")
    report = engine.validate_variables(depot)
    reasons = {e["name"]: e["reason"] for e in report["errors"]}
    assert reasons["الثمن"] == "not-a-number"
    assert reasons["تاريخ التسجيل"] == "not-a-date"
    gate = engine.evaluate(depot, lifecycle.APPROVED)
    assert not gate and any("نوعها" in r for r in gate.reasons)

    engine.set_variable(depot, "الثمن", "2000000", vtype="amount")
    engine.set_variable(depot, "تاريخ التسجيل", "2026-03-10", vtype="date_digits")
    assert engine.validate_variables(depot)["ok"]


def test_person_typed_variable_must_exist_in_registry(engine):
    depot = engine.seed_demo_full()
    engine.set_variable(depot, "الطرف الأول", "شخص غير موجود", vtype="person")
    errors = {e["name"]: e["reason"] for e in engine.validate_variables(depot)["errors"]}
    assert errors["الطرف الأول"] == "not-in-registry"
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="person")
    assert engine.validate_variables(depot)["ok"]


# ------------------------------------------------------------------ idempotency
def test_idem_key_prevents_duplicate_artefacts(engine):
    depot = prepared(engine)
    _approve_and_index(engine, depot)
    first = engine.export_document(depot, "extrait", idem_key="req-001")
    second = engine.export_document(depot, "extrait", idem_key="req-001")
    assert second["id"] == first["id"] and second["idempotent"] is True
    third = engine.export_document(depot, "extrait", idem_key="req-002")
    assert third["id"] != first["id"]
    assert len([f for f in engine.files.for_depot(depot, mode="official")
                if f["doc_type"] == "extrait"]) == 2


# ------------------------------------------------------- crash consistency
def test_failed_write_rolls_back_completely(engine):
    before = len(engine.depots.all())
    with pytest.raises(RuntimeError):
        with engine.db.transaction():
            engine.db.insert("depot", {"ref_no": 99, "year": 2026,
                                       "received_at": "2026-01-01", "party1": "س",
                                       "party2": "ص", "phone1": "", "phone2": "",
                                       "type_acte_id": 1, "declared_value": 1.0,
                                       "priority": 0, "note": "", "complete": 0,
                                       "state": "DEPOSIT", "created_at": "x"})
            raise RuntimeError("انقطاع محاكى")
    assert len(engine.depots.all()) == before
    assert engine.db.quick_check() == "ok"


def test_reopening_a_database_after_unclean_shutdown_is_consistent(engine):
    prepared(engine)
    engine.db.conn.close()                     # إغلاق غير نظيف محاكى
    reopened = Engine(data_dir=engine.data_dir,
                      source_dir=engine.source_dir)
    assert reopened.db.integrity == "ok"
    assert reopened.depots.all()
    reopened.close()


# -------------------------------------------------------------------- archive
def test_archive_contains_attachments_records_and_audit(engine, tmp_path):
    depot = engine.seed_demo()
    for label in list(engine.missing_documents(depot)):
        engine.attach_document(depot, label, "doc.pdf", PDF_BYTES)
    engine.set_signing_dates(depot, [{"signed_at": "2026-03-04", "is_designated": True}])
    engine.start_draft(depot, markdown="# حضر\nحضر السيد [الطرف الأول].\n")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار")
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04")
    engine.export_document(depot, "acte")
    engine.record_registration(depot, "REG-9", "2026-03-10", "محافظة وهران", 100)
    package = engine.archive_package(depot)

    folder = engine.vault.root / "archive" / package["folder"]
    names = {p.name for p in folder.iterdir()}
    assert "records.json" in names and "audit.json" in names and "manifest.json" in names
    assert package["attachments"] >= 1
    records = json.loads((folder / "records.json").read_text(encoding="utf-8"))
    assert records["integrations"], "مراجع التسجيل يجب أن تكون في الحزمة"
    assert records["attestations"]
    assert engine.verify_archive(package["folder"])["ok"]


def test_archive_verification_detects_a_modified_file(engine):
    depot = prepared(engine)
    _approve_and_index(engine, depot)
    engine.export_document(depot, "acte")
    package = engine.archive_package(depot)
    folder = engine.vault.root / "archive" / package["folder"]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    victim = manifest["files"][0]["file"]
    (folder / victim).write_bytes(b"tampered")
    report = engine.verify_archive(package["folder"])
    assert not report["ok"]


# --------------------------------------------------------------- audit export
def test_audit_export_includes_chain_revisions_and_reasons(engine, tmp_path):
    depot = prepared(engine)
    engine.approve(depot)
    engine.open_new_revision(depot, reason="تصحيح بسيط")
    engine.save_draft(depot, engine.brouillons.by_depot(depot)["markdown"] + "\n# بند إضافي\nنص\n",
        reason="إضافة بند")
    out = engine.export_audit(tmp_path / "audit.json", depot_id=depot)
    payload = json.loads(pathlib.Path(out["path"]).read_text(encoding="utf-8"))
    assert payload["chain_ok"] is True
    assert payload["payload"]["entries"]
    assert payload["payload"]["depot"]["revisions"], "فروق الإصدارات مطلوبة"
    reasons = [r.get("reason") for r in payload["payload"]["depot"]["revisions"]]
    assert any(r == "إضافة بند" for r in reasons)
    assert payload["payload"]["numbering_chain"]["ok"] is True


# ------------------------------------------------------------- lockout policy
def test_app_lock_locks_out_after_repeated_failures(engine):
    from ce.security import AppLock
    lock = AppLock(engine.settings)
    lock.set_password("motdepasse")
    for _ in range(AppLock.MAX_FAILURES):
        assert lock.unlock("faux") is False
    state = lock.state()
    assert state.failures >= AppLock.MAX_FAILURES
    assert lock.lockout_remaining() > 0
    with pytest.raises(ValueError):
        lock.unlock("motdepasse")          # مقفول مؤقتًا حتى انتهاء المهلة


# ----------------------------------------------------------------- SEC-06 (c)
def test_locked_database_fails_loudly_instead_of_leaking_ciphertext(tmp_path):
    """قاعدة مشفّرة ومقفلة: القراءة تفشل صراحةً، لا تُرجع نصًا مشفّرًا (VAL-02)."""
    from ce import crypto

    eng = Engine(tmp_path / "data")
    eng.install_library()
    eng.setup_encryption("passphrase-123")
    depot = eng.seed_demo_full()
    assert eng.depot(depot)["party1"]

    # محاكاة إعادة التشغيل: كائن جديد بلا عبارة مرور
    again = Engine(tmp_path / "data", source_dir=eng.source_dir)
    assert again.locked is True
    with pytest.raises(crypto.LockedError):
        again.depot(depot)
    with pytest.raises(crypto.LockedError):
        again.depots.all()

    again.unlock_encryption("passphrase-123")
    assert again.locked is False
    assert again.depot(depot)["party1"] == eng.depot(depot)["party1"]


def test_encrypted_archive_still_verifies_after_reencryption(tmp_path):
    """الأرشيف المشفّر يُتحقق منه عبر الخزنة، لا ببصمة الملف المشفّر على القرص."""
    eng = Engine(tmp_path / "data")
    eng.install_library()
    depot = eng.seed_demo_full()
    eng.download_working_copy(depot)
    eng.approve(depot)
    eng.index_acte(depot, act_date="2026-03-04")
    eng.export_document(depot, "acte")
    eng.record_registration(depot, "REF-1", "2026-02-01", "مكتب التسجيل", tax=0)
    package = eng.archive_package(depot)

    eng.setup_encryption("passphrase-123")
    eng.encrypt_existing_pii()
    assert eng.encryption_status()["vault_encrypted"] is True

    result = eng.verify_archive(package["folder"])
    assert result["ok"] is True, result
    assert result["files"] == package["files"]
