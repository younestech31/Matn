"""اختبارات قبول مستقلة — تحاكي تجارب المراجعة التشغيلية، لا الوحدة الوظيفية.

كل اختبار هنا يقابل ملاحظة P0/P1 من مراجعة النسخة السابقة، ويُشغَّل كما لو أن
المستخدم يعمل على قاعدة بيانات حقيقية: اتصال مفتوح، خزنة مقفلة، ترقية من إصدار
سابق، ثم حذف/تعديل ملفات على القرص.
"""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3

import pytest

from ce import crypto
import ce.db as db_module
from ce.db import Database, MIGRATIONS_DIR, sha256_hex
from ce.service import DEMO_PDF, Engine, EngineError


# --------------------------------------------------------------------------- #
# أدوات مساعدة
# --------------------------------------------------------------------------- #
def _engine(tmp_path: pathlib.Path) -> Engine:
    engine = Engine(tmp_path / "data")
    engine.install_library()
    return engine


def _approved(engine: Engine, *, encrypt_first: bool = False) -> int:
    if encrypt_first:
        engine.setup_encryption("passphrase-acceptance")
    depot = engine.seed_demo_full()
    engine.download_working_copy(depot)
    engine.approve(depot)
    engine.index_acte(depot, act_date="2026-03-04", pages=7)
    engine.export_document(depot, "acte")
    return depot


def _open(path: pathlib.Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


# --------------------------------------------------------------------------- #
# P0-1 — النسخة الاحتياطية والبرنامج يعمل (WAL)
# --------------------------------------------------------------------------- #
def test_backup_snapshot_includes_rows_that_only_exist_in_the_wal(tmp_path):
    """قاعدة مفتوحة ومعاملات في ملف -wal: اللقطة يجب أن تشملها.

    السيناريو الذي فشل في المراجعة: `read_bytes("engine.db")` أعطى نسخة بلا جداول
    لأن كل شيء كان ما زال في ملف WAL.
    """
    eng = _engine(tmp_path)
    eng.seed_demo_full()
    db_path = tmp_path / "data" / "engine.db"

    # اتصال ثانٍ يمنع الـcheckpoint ويُبقي الصفوف الجديدة في WAL فقط
    writer = _open(db_path)
    writer.execute("PRAGMA wal_autocheckpoint = 0")
    with writer:
        writer.execute(
            "INSERT INTO depot (ref_no, year, received_at, party1, party2, state, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (990001, 2026, "2026-01-05", "طرف من الـWAL", "", "DEPOSIT", "2026-01-05T00:00:00Z"))
    live = _open(db_path).execute("SELECT COUNT(*) FROM depot").fetchone()[0]

    out = eng.backup(tmp_path / "snap.ceb")
    assert out["counts"]["depot"] == live

    restored = Engine.restore_backup(tmp_path / "snap.ceb", tmp_path / "restored",
                                     passphrase=None)
    assert restored["counts"]["depot"] == live
    con = _open(tmp_path / "restored" / "engine.db")
    try:
        names = [r["party1"] for r in con.execute("SELECT party1 FROM depot")]
        assert "طرف من الـWAL" in names, "الصف الذي كان في WAL لم يصل إلى النسخة"
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        con.close()
        writer.close()


def test_restore_reproduces_contracts_variables_attachments_and_revisions(tmp_path):
    """الاستعادة تُقاس بالمحتوى: عقود، متغيرات، مرفقات، إصدارات — لا بالبصمات."""
    eng = _engine(tmp_path)
    eng.setup_encryption("passphrase-acceptance")
    depot = _approved(eng)
    eng.open_new_revision(depot, "تصحيح بند")
    eng.save_draft(depot, "# المادة الأولى\nنص معدّل [الثمن] دج.")
    eng.set_variable(depot, "الثمن", "1500", vtype="text")

    out = eng.backup(tmp_path / "full.ceb")
    expected = {
        "depot": eng.db.conn.execute("SELECT COUNT(*) FROM depot").fetchone()[0],
        "brouillon": eng.db.conn.execute("SELECT COUNT(*) FROM brouillon").fetchone()[0],
        "brouillon_variable": eng.db.conn.execute(
            "SELECT COUNT(*) FROM brouillon_variable").fetchone()[0],
        "revision": eng.db.conn.execute("SELECT COUNT(*) FROM revision").fetchone()[0],
        "depot_document": eng.db.conn.execute(
            "SELECT COUNT(*) FROM depot_document").fetchone()[0],
        "attestation": eng.db.conn.execute("SELECT COUNT(*) FROM attestation").fetchone()[0],
    }
    assert expected["brouillon_variable"] >= 1 and expected["revision"] >= 1

    result = Engine.restore_backup(tmp_path / "full.ceb", tmp_path / "restored",
                                   passphrase="passphrase-acceptance")
    for table, want in expected.items():
        assert result["counts"][table] == want, f"{table} لم يُستعد كما كان"
    for table, want in expected.items():
        assert out["counts"][table] == want

    con = _open(tmp_path / "restored" / "engine.db")
    try:
        assert con.execute("SELECT COUNT(*) FROM brouillon WHERE revision_no=2").fetchone()[0] >= 1
        names = {r["name"] for r in con.execute("SELECT name FROM brouillon_variable")}
        assert "الثمن" in names, "متغيرات المسوّدة لم تُستعد"
        assert con.execute("SELECT COUNT(*) FROM revision").fetchone()[0] >= 1
        assert con.execute(
            "SELECT COUNT(*) FROM revision WHERE snapshot_md<>''").fetchone()[0] >= 1
    finally:
        con.close()


def test_restore_rejects_a_snapshot_whose_content_was_lost(tmp_path):
    """نسخة تحمل manifest سليمًا لكن قاعدة فارغة يجب أن تُرفض (لا استعادة صامتة)."""
    import io
    import zipfile

    eng = _engine(tmp_path)
    eng.seed_demo_full()
    empty = sqlite3.connect(":memory:")
    # Allocate a SQLite database page while leaving no application tables.
    empty.execute("CREATE TABLE temporary_marker (id INTEGER)")
    empty.execute("DROP TABLE temporary_marker")
    payload = empty.serialize()
    empty.close()
    manifest = {"files": [{"path": "engine.db", "sha256": sha256_hex(payload),
                           "bytes": len(payload)}],
                "counts": {"depot": 1}, "schema_version": "4", "created_at": "now"}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("engine.db", payload)
        zf.writestr("manifest.json", json.dumps(manifest))
    (tmp_path / "broken.zip").write_bytes(buffer.getvalue())

    with pytest.raises(EngineError, match="لا تطابق محتوى النسخة"):
        Engine.restore_backup(tmp_path / "broken.zip", tmp_path / "restored")


# --------------------------------------------------------------------------- #
# P0-2 — الأرشيف يُشفَّر، والتقرير لا يكذب
# --------------------------------------------------------------------------- #
def test_archive_files_are_encrypted_on_disk(tmp_path):
    eng = _engine(tmp_path)
    eng.setup_encryption("passphrase-acceptance")
    depot = _approved(eng, encrypt_first=False)
    eng.record_registration(depot, "REF-1", "2026-02-01", "مكتب التسجيل")
    package = eng.archive_package(depot)

    folder = pathlib.Path(eng.vault.root) / "archive" / package["folder"]
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    assert files, "الحزمة فارغة"
    for path in files:
        blob = path.read_bytes()
        assert crypto.is_sealed(blob), f"{path.name} مخزّن بلا تشفير"
        assert not blob.startswith(b"PK") and not blob.startswith(b"%PDF")
        assert "أحمد".encode("utf-8") not in blob

    status = eng.encryption_status()
    assert status["vault_plaintext_files"] == 0
    assert status["vault_encrypted"] is True
    assert eng.verify_archive(package["folder"])["ok"] is True


def test_encryption_status_and_check_do_not_lie_on_a_plain_database(tmp_path):
    """قاعدة غير مشفّرة: التقرير يقول ذلك، ولا يُصدر check حكمًا سليمًا."""
    eng = _engine(tmp_path)
    eng.seed_demo_full()
    status = eng.encryption_status()
    assert status["configured"] is False
    assert status["vault_encrypted"] is False


def test_check_cli_refuses_a_clean_verdict_when_encryption_is_off(tmp_path):
    import subprocess
    import sys

    root = pathlib.Path(__file__).resolve().parents[1]
    data = tmp_path / "cli"
    subprocess.run([sys.executable, str(root / "tools" / "cli.py"),
                    "--data-dir", str(data), "demo"],
                   check=True, capture_output=True)
    strict = subprocess.run([sys.executable, str(root / "tools" / "cli.py"),
                             "--data-dir", str(data), "check"],
                            capture_output=True, text=True)
    assert strict.returncode == 2, strict.stdout
    assert json.loads(strict.stdout)["ok"] is False
    lenient = subprocess.run([sys.executable, str(root / "tools" / "cli.py"),
                              "--data-dir", str(data), "check", "--allow-unencrypted"],
                             capture_output=True, text=True)
    assert lenient.returncode == 0, lenient.stdout


# --------------------------------------------------------------------------- #
# P0-3 — لا ملف يتيم عند قفل الخزنة
# --------------------------------------------------------------------------- #
def test_locked_vault_refuses_writes_before_creating_any_file(tmp_path):
    eng = _engine(tmp_path)
    eng.setup_encryption("passphrase-acceptance")
    depot = eng.seed_demo_full()
    before = sorted(p for p in pathlib.Path(eng.vault.root).rglob("*") if p.is_file())

    eng.lock_encryption()
    with pytest.raises(crypto.LockedError):
        eng.attach_document(depot, "شهادة ميلاد البائع", "x.pdf", DEMO_PDF)
    with pytest.raises(crypto.LockedError):
        eng.export_document(depot, "acte")

    after = sorted(p for p in pathlib.Path(eng.vault.root).rglob("*") if p.is_file())
    assert after == before, "خُلق ملف على القرص أثناء قفل الخزنة (ملف يتيم غير مشفّر)"
    assert not list(pathlib.Path(eng.vault.root).rglob("*.part"))


# --------------------------------------------------------------------------- #
# P0-4 — ترقية قاعدة قديمة لا تحذف بيانات المستخدم
# --------------------------------------------------------------------------- #
def _build_v2_database(path: pathlib.Path) -> dict:
    """قاعدة بإصدار المخطط 2 (قبل 0003) فيها مسودة ومتغيّر وسجل مراجعة."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, isolation_level=None)
    con.execute("PRAGMA foreign_keys = ON")
    try:
        con.executescript((MIGRATIONS_DIR / "0001_init.sql").read_text(encoding="utf-8"))
        con.executescript((MIGRATIONS_DIR / "0002_persons.sql").read_text(encoding="utf-8"))
        con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('schema_version','2')")
        con.execute(
            "INSERT INTO depot (ref_no, year, received_at, party1, party2, state, created_at) "
            "VALUES (1, 2026, '2026-01-02', 'طرف أول', 'طرف ثان', 'DRAFTED', '2026-01-02')")
        con.execute(
            "INSERT INTO acte (depot_id, num, year, act_date, pages, copies, state, created_at) "
            "VALUES (1, 1, 2026, '2026-01-02', 2, 2, 'DRAFTED', '2026-01-02')")
        con.execute(
            "INSERT INTO brouillon (acte_id, markdown, frozen, updated_at) "
            "VALUES (1, '# المادة الأولى\nنص', 0, '2026-01-02')")
        con.execute(
            "INSERT INTO brouillon_variable (brouillon_id, name, vtype, value) "
            "VALUES (1, 'الثمن', 'amount', '1000')")
        con.execute(
            "INSERT INTO revision (brouillon_id, actor, created_at, snapshot_md, diff, reason) "
            "VALUES (1, 'local', '2026-01-02', '# المادة الأولى\nنص', '+نص', 'صياغة أولى')")
    finally:
        con.close()
    return {"brouillon": 1, "brouillon_variable": 1, "revision": 1}


def test_migration_from_v2_keeps_draft_variables_and_revisions(tmp_path):
    db_path = tmp_path / "old" / "engine.db"
    expected = _build_v2_database(db_path)

    db = Database(db_path)                       # يرقّي كل ما بعد الإصدار 2
    try:
        for table, want in expected.items():
            got = db.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert got == want, f"{table}: {got} != {want} (فُقدت بيانات عند الترقية)"
        value = db.conn.execute(
            "SELECT value FROM brouillon_variable WHERE name='الثمن'").fetchone()[0]
        assert value == "1000"
        assert db.conn.execute(
            "SELECT reason FROM revision").fetchone()[0] == "صياغة أولى"
        assert db.conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == db_module.SCHEMA_VERSION
    finally:
        db.conn.close()


# --------------------------------------------------------------------------- #
# P1 — بوابة التصدير مرتبطة بالإصدار الحالي
# --------------------------------------------------------------------------- #
def test_export_of_a_new_unapproved_revision_is_blocked(tmp_path):
    eng = _engine(tmp_path)
    depot = _approved(eng)
    eng.open_new_revision(depot, "تعديل بعد الاعتماد")
    eng.save_draft(depot, "# المادة الأولى\nنص جديد [الثمن] دج.")
    with pytest.raises(EngineError, match="غير معتمد"):
        eng.export_document(depot, "extrait")


# --------------------------------------------------------------------------- #
# P1 — الصلاحيات على العمليات لا على الانتقالات فقط
# --------------------------------------------------------------------------- #
def test_permissions_are_enforced_on_operations(tmp_path):
    eng = _engine(tmp_path)
    depot = eng.seed_demo_full()
    eng.create_user("mona", "password-123", "deliverer")
    eng.create_user("sami", "password-123", "editor")
    eng.create_user("lina", "password-123", "approver")
    eng.enable_users(True)

    eng.login("mona", "password-123")
    with pytest.raises(EngineError, match="صلاحية مرفوضة"):
        eng.set_variable(depot, "الثمن", "500")
    with pytest.raises(EngineError, match="صلاحية مرفوضة"):
        eng.save_draft(depot, "# نص")
    with pytest.raises(EngineError, match="صلاحية مرفوضة"):
        eng.attach_document(depot, "شهادة ميلاد البائع", "x.pdf", DEMO_PDF)
    with pytest.raises(EngineError, match="صلاحية مرفوضة"):
        eng.approve(depot)
    eng.logout()

    eng.login("sami", "password-123")
    eng.set_variable(depot, "الثمن", "700")          # مسموح للمحرّر
    with pytest.raises(EngineError, match="صلاحية مرفوضة"):
        eng.approve(depot)
    with pytest.raises(EngineError, match="صلاحية مرفوضة"):
        eng.archive_package(depot)
    eng.logout()

    eng.login("lina", "password-123")
    with pytest.raises(EngineError, match="صلاحية مرفوضة"):
        eng.save_draft(depot, "# نص")
    eng.logout()


# --------------------------------------------------------------------------- #
# P1 — حذف آخر عقد من السلسلة يُكشف
# --------------------------------------------------------------------------- #
def test_deleting_the_last_act_is_detected(tmp_path):
    eng = _engine(tmp_path)
    depot = _approved(eng)
    assert depot
    report = eng.verify_numbering_chain()
    assert report["ok"] is True
    head = eng.numbering_heads.by_year(2026)
    assert head is not None and int(head["acts"]) == 1

    # حذف مباشر على مستوى SQL: لا شيء في السلسلة نفسها يبقى ليشهد على الحذف،
    # لذلك تُقارن القاعدة بنقطة التحقق المستقلة (numbering_head).
    eng.db.conn.execute("DELETE FROM acte")
    report = eng.verify_numbering_chain()
    assert report["ok"] is False, "حذف آخر عقد لم يُكشف"
    reasons = {b["reason"] for b in report["breaks"]}
    assert "head-act-count-mismatch" in reasons or "head-seq-truncated" in reasons


# --------------------------------------------------------------------------- #
# P1 — ترتيب الكتل في فاحص القوالب
# --------------------------------------------------------------------------- #
def _fake_docx(text: str) -> bytes:
    import io
    import zipfile

    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.wordprocessingml.document.main+xml"/></Types>')
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document)
    return buffer.getvalue()


def test_template_checker_detects_close_before_open(tmp_path):
    eng = _engine(tmp_path)
    report = eng.check_template_bytes(_fake_docx("${/if}${if:x} نص ${/if}"), "bad.docx")
    assert report["unbalanced"] is True
    assert report["ok"] is False
    assert any(p["reason"] == "close-without-open" for p in report["structure"])


def test_template_checker_detects_mismatched_nesting_and_unclosed(tmp_path):
    eng = _engine(tmp_path)
    nested = eng.check_template_bytes(_fake_docx("${if:x} ${each:items} ${/if} ${/each}"),
                                      "nested.docx")
    assert any(p["reason"] == "mismatched-nesting" for p in nested["structure"])
    assert nested["ok"] is False
    unclosed = eng.check_template_bytes(_fake_docx("${if:x} بلا إغلاق"), "open.docx")
    assert any(p["reason"] == "unclosed-block" for p in unclosed["structure"])
    good = eng.check_template_bytes(_fake_docx("${if:x} نص ${else} آخر ${/if}"), "good.docx")
    assert good["ok"] is True and good["unbalanced"] is False


# --------------------------------------------------------------------------- #
# P1 — سلامة الأرشيف مربوطة بختم مستقل عن الـmanifest
# --------------------------------------------------------------------------- #
def test_archive_manifest_tampering_is_detected_by_the_independent_seal(tmp_path):
    eng = _engine(tmp_path)
    depot = _approved(eng)
    package = eng.archive_package(depot)
    folder = package["folder"]

    # تعديل ملف عادي داخل الحزمة
    payload = json.loads(eng.vault.read(f"archive/{folder}/records.json"))
    payload["acte"]["num"] = 999
    eng.vault.put(f"archive/{folder}/records.json",
                  json.dumps(payload, ensure_ascii=False).encode())
    assert eng.verify_archive(folder)["ok"] is False

    # إعادة بناء حزمة سليمة ثم العبث بالـmanifest نفسه
    fresh = _engine(tmp_path / "second")
    depot2 = _approved(fresh)
    package2 = fresh.archive_package(depot2)
    manifest = json.loads(fresh.vault.read(f"archive/{package2['folder']}/manifest.json"))
    manifest["files"] = [f for f in manifest["files"] if f["file"] != "records.json"]
    fresh.vault.put(f"archive/{package2['folder']}/manifest.json",
                    json.dumps(manifest, ensure_ascii=False).encode())
    result = fresh.verify_archive(package2["folder"])
    assert result["ok"] is False
    assert any(b["reason"] == "manifest-mismatch" for b in result["bad"])


# --------------------------------------------------------------------------- #
# P0 — لا تخفيض صامت إلى آلية تشفير بديلة
# --------------------------------------------------------------------------- #
def test_encryption_refuses_a_silent_downgrade(monkeypatch):
    monkeypatch.setattr(crypto, "HAVE_AESGCM", False)
    monkeypatch.setattr(crypto, "ALLOW_FALLBACK", False)
    with pytest.raises(crypto.CryptoError, match="مكتبة التشفير"):
        crypto.require_strong_crypto()
    with pytest.raises(crypto.CryptoError, match="مكتبة التشفير"):
        crypto.seal(b"k" * 32, b"data")

    # السماح الصريح فقط يفتح البديل، ويُعلن نفسه في كل تقرير
    monkeypatch.setattr(crypto, "ALLOW_FALLBACK", True)
    crypto.require_strong_crypto()
    blob = crypto.seal(b"k" * 32, b"data")
    assert blob[3:4] == b"\x02"
    assert crypto.scheme_name() == "HMAC-SHA256-CTR+EtM (fallback)"
    assert crypto.open_sealed(b"k" * 32, blob) == b"data"


def test_setup_encryption_is_mandatory_and_migrates_immediately(tmp_path, monkeypatch):
    eng = _engine(tmp_path)
    eng.seed_demo_full()
    monkeypatch.setattr(crypto, "HAVE_AESGCM", False)
    monkeypatch.setattr(crypto, "ALLOW_FALLBACK", False)
    with pytest.raises(crypto.CryptoError):
        eng.setup_encryption("passphrase-acceptance")
    assert eng.encryption_status()["configured"] is False


# --------------------------------------------------------------------------- #
# الجولة الثالثة — P0: لا كتابة PII صريحة والخزنة مقفلة، والفحص يكتشفها
# --------------------------------------------------------------------------- #
def test_no_plaintext_pii_can_be_written_while_the_vault_is_locked(tmp_path):
    eng = _engine(tmp_path)
    eng.setup_encryption("passphrase-acceptance")
    depot = eng.seed_demo_full()
    assert eng.pii_inventory()["ok"] is True, eng.pii_inventory()

    eng.lock_encryption()
    with pytest.raises(crypto.LockedError):
        eng.db.update("depot", "id", depot, {"party1": "PLAINTEXT_WHILE_LOCKED"})
    with pytest.raises(crypto.LockedError):
        eng.db.insert("brouillon_variable",
                      {"brouillon_id": 1, "name": "x", "vtype": "text", "value": "صريح"})
    with pytest.raises(crypto.LockedError):
        eng.db.upsert("brouillon_variable",
                      {"brouillon_id": 1, "name": "x", "vtype": "text", "value": "صريح"},
                      conflict=("brouillon_id", "name"), update=("value",))

    # لا أثر للقيمة في القاعدة ولا في ملف WAL
    eng.db.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for suffix in ("", "-wal"):
        blob = (tmp_path / "data" / f"engine.db{suffix}").read_bytes()
        assert b"PLAINTEXT_WHILE_LOCKED" not in blob


def test_pii_inventory_detects_a_raw_sql_bypass_and_check_fails(tmp_path):
    """حتى لو تجاوز أحدهم الطبقة بـSQL خام: الجرد يكشفه و`check` يفشل."""
    import os
    import subprocess
    import sys

    root = pathlib.Path(__file__).resolve().parents[1]
    data = tmp_path / "cli"
    subprocess.run([sys.executable, str(root / "tools" / "cli.py"),
                    "--data-dir", str(data), "demo"], check=True, capture_output=True)
    eng = Engine(data)
    eng.setup_encryption("passphrase-acceptance")
    depot = eng.depots.all()[0]["id"]
    eng.db.conn.execute("UPDATE depot SET party1='RAW_SQL_LEAK' WHERE id=?", (depot,))

    inventory = eng.pii_inventory()
    assert inventory["ok"] is False
    assert any("depot.party1" in loc for loc in inventory["locations"])
    status = eng.encryption_status()
    assert status["pii_values"] >= 1
    assert status["vault_encrypted"] is True      # الملفات سليمة — والفشل من القاعدة

    env = dict(os.environ, CE_PASSPHRASE="passphrase-acceptance")
    run = subprocess.run([sys.executable, str(root / "tools" / "cli.py"),
                          "--data-dir", str(data), "check"],
                         capture_output=True, text=True, env=env)
    assert run.returncode == 2, run.stdout
    payload = json.loads(run.stdout)
    assert payload["ok"] is False
    assert "قيمة شخصية صريحة" in payload["encryption_verdict"]


# --------------------------------------------------------------------------- #
# الجولة الثالثة — P1: حدود الخزنة وربط التشفير بالمسار
# --------------------------------------------------------------------------- #
def test_vault_refuses_relative_traversal_and_symlink_escapes(tmp_path):
    eng = _engine(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()

    for bad in ("../vault_escape_probe/outside.bin", "/etc/passwd",
                "docx/../../x.bin", "docx/./x.bin"):
        with pytest.raises(PermissionError):
            eng.vault.put(bad, b"OUTSIDE_VAULT_TEST")
    assert not (tmp_path / "data" / "vault_escape_probe").exists()

    link = eng.vault.root / "docx" / "escape"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside)
    with pytest.raises(PermissionError):
        eng.vault.put("docx/escape/evil.bin", b"OUTSIDE_VAULT_TEST")
    with pytest.raises(PermissionError):
        eng.vault.read("docx/escape/evil.bin")
    assert list(outside.iterdir()) == []


def test_encryption_is_bound_to_the_full_path_not_the_kind(tmp_path):
    """نقل ملف من مسار إلى آخر داخل الخزنة يُبطله (AAD = المسار الكامل)."""
    eng = _engine(tmp_path)
    eng.setup_encryption("passphrase-acceptance")
    first = eng.vault.store(b"FIRST-BLOB", "docx")
    second = eng.vault.store(b"SECOND-BLOB", "docx")

    stolen = eng.vault.path(first.rel_path).read_bytes()
    eng.vault.path(second.rel_path).write_bytes(stolen)      # استبدال مباشر على القرص

    assert eng.vault.read(first.rel_path) == b"FIRST-BLOB"
    with pytest.raises(crypto.CryptoError):
        eng.vault.read(second.rel_path)


# --------------------------------------------------------------------------- #
# الجولة الثالثة — P1: لا مسار نسخة احتياطية غير مشفّرة
# --------------------------------------------------------------------------- #
def test_backup_refuses_a_plaintext_zip_when_encryption_is_on(tmp_path):
    eng = _engine(tmp_path)
    eng.setup_encryption("passphrase-acceptance")
    eng.seed_demo_full()
    target = tmp_path / "plain.zip"
    with pytest.raises(EngineError, match="ZIP غير مشفّرة"):
        eng.backup(target, dest_is_zip=True)
    assert not target.exists()

    sealed = eng.backup(tmp_path / "sealed.ceb")
    assert sealed["encrypted"] is True
    assert pathlib.Path(sealed["path"]).read_bytes().startswith(crypto.MAGIC_BACKUP)


def test_backup_without_encryption_is_explicitly_flagged(tmp_path):
    eng = _engine(tmp_path)
    eng.seed_demo_full()
    out = eng.backup(tmp_path / "plain.zip", dest_is_zip=True)
    assert out["encrypted"] is False
    assert out["warning"], "نسخة غير مشفّرة يجب أن تُعلن نفسها"


# --------------------------------------------------------------------------- #
# الجولة الثالثة — P2: صلاحيات التنفيذ في حزمة التوزيع
# --------------------------------------------------------------------------- #
def test_shipped_entry_points_are_executable():
    import subprocess

    root = pathlib.Path(__file__).resolve().parents[1]
    entries = ("installer/install.sh", "apps/desktop/web_main.py", "tools/cli.py",
               "tools/verify_library.py", "tools/screenshot_ui.py",
               "tools/extract_library.py")
    if os.name == "nt":
        repo = root.parent
        for rel in entries:
            result = subprocess.run(
                ["git", "-C", str(repo), "ls-files", "--stage", "--",
                 f"contract-engine/{rel}"],
                check=True, capture_output=True, text=True, encoding="utf-8")
            fields = result.stdout.split(maxsplit=3)
            assert fields and int(fields[0], 8) & 0o111, (
                f"{rel} lacks executable mode in the Git index")
    for rel in entries:
        path = root / rel
        if os.name != "nt":
            assert path.stat().st_mode & 0o111, f"{rel} بلا صلاحية تنفيذ في الحزمة"
        first = path.read_bytes().split(b"\n", 1)[0]
        assert first.startswith(b"#!"), f"{rel} بلا shebang"


def test_production_kdf_default_is_strong_and_stored_value_wins(tmp_path):
    """الاختبارات تخفّض دورات KDF للسرعة، والإنتاج لا: 600,000 تبقى الافتراضي."""
    import subprocess
    import sys

    root = pathlib.Path(__file__).resolve().parents[1]
    env = {k: v for k, v in os.environ.items() if k != "CE_KDF_ITERATIONS"}
    out = subprocess.run([sys.executable, "-c",
                          "import sys; sys.path.insert(0,'core');"
                          "from ce import crypto; print(crypto.KDF_ITERATIONS)"],
                         cwd=root, capture_output=True, text=True, env=env)
    assert out.stdout.strip() == "600000", out.stdout + out.stderr

    # والقيمة المخزَّنة هي المرجع: قاعدة أُنشئت بدورات منخفضة تُفتح رغم تغيّر البيئة
    eng = _engine(tmp_path)
    eng.setup_encryption("passphrase-acceptance")
    eng.seed_demo_full()
    stored = eng.settings.get("crypto.kdf")
    assert stored and int(stored.split("$")[1]) >= 1000
    again = Engine(tmp_path / "data", source_dir=eng.source_dir)
    assert again.locked is True
    again.unlock_encryption("passphrase-acceptance")
    assert again.depots.all()
