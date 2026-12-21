"""تغيير عبارة المرور، ووصل تسليم قابل للطبع.

عطلان حقيقيان في التشغيل اليومي:

1. `change_passphrase` موجودة في طبقة المفاتيح لكن **لا مسار لها** من الخدمة أو
   الشاشة: مكتب يريد تغيير عبارة المرور بعد مغادرة موظّف لا يجد ما يفعله إلا
   بإعادة التهيئة. والأخطر: تغيير غير مُتحقَّق منه قد يُفقد الملفات.
2. `deliver()` يسجّل صفًّا في القاعدة فقط، ولا يُخرج ورقة يستلمها الطرف. الوصل
   يجب أن يحمل مرجع العقد وبصمته، ويُسجَّل في التدقيق.
"""
from __future__ import annotations

import os
import pathlib

import pytest

from ce.service import Engine, EngineError

PASS_OLD = "عبارة-قديمة-قوية-111"
PASS_NEW = "عبارة-جديدة-أقوى-222"


# --------------------------------------------------------------------------- #
# 1) تغيير عبارة المرور
# --------------------------------------------------------------------------- #
def test_rotating_the_passphrase_keeps_every_file_readable(tmp_path):
    engine = Engine(data_dir=tmp_path / "data")
    engine.seed_demo_office()
    depot = engine.create_depot(party1="أحمد الاختبار", party2="سعاد بن عمر",
                                type_label="بيع عقار", received_at="2026-03-01")
    engine.setup_encryption(PASS_OLD)
    engine.attach_document(depot, "بطاقة التعريف الوطنية للبائع", "id.pdf", b"%PDF-1.4 a")

    result = engine.rotate_passphrase(PASS_OLD, PASS_NEW)
    assert result["rotated"] is True

    engine.lock_encryption()
    with pytest.raises(Exception):
        engine.unlock_encryption(PASS_OLD)
    assert engine.unlock_encryption(PASS_NEW) is True
    # الملفات ما زالت قابلة للفتح بعد التدوير
    assert engine.encryption_status()["vault_plaintext_files"] == 0
    assert engine.pii_inventory()["ok"] is True


def test_rotation_refuses_a_wrong_current_passphrase(tmp_path):
    engine = Engine(data_dir=tmp_path / "data")
    engine.setup_encryption(PASS_OLD)
    with pytest.raises(EngineError):
        engine.rotate_passphrase("عبارة-خاطئة-333", PASS_NEW)
    # العبارة القديمة ما زالت العاملة: الفشل لم يُفسد شيئًا
    engine.lock_encryption()
    assert engine.unlock_encryption(PASS_OLD) is True


def test_rotation_requires_a_long_enough_new_passphrase(tmp_path):
    engine = Engine(data_dir=tmp_path / "data")
    engine.setup_encryption(PASS_OLD)
    with pytest.raises(EngineError):
        engine.rotate_passphrase(PASS_OLD, "123")
    engine.lock_encryption()
    assert engine.unlock_encryption(PASS_OLD) is True


def test_rotation_is_audited_without_writing_the_secret(tmp_path):
    engine = Engine(data_dir=tmp_path / "data")
    engine.setup_encryption(PASS_OLD)
    engine.rotate_passphrase(PASS_OLD, PASS_NEW)
    entries = [e for e in engine.audit_entries(20) if e["action"] == "crypto.rotate"]
    assert entries, "تغيير عبارة المرور يجب أن يُسجَّل"
    detail = entries[0]["detail"]
    assert PASS_OLD not in detail and PASS_NEW not in detail
    assert engine.verify_audit()[0] is True


def test_rotation_requires_a_configured_vault(tmp_path):
    engine = Engine(data_dir=tmp_path / "data")
    with pytest.raises(EngineError):
        engine.rotate_passphrase(PASS_OLD, PASS_NEW)


# --------------------------------------------------------------------------- #
# 2) وصل التسليم
# --------------------------------------------------------------------------- #
DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.
"""


def _approved(tmp_path) -> tuple[Engine, int]:
    engine = Engine(data_dir=tmp_path / "data",
                    source_dir=pathlib.Path(__file__).resolve().parents[1] / "assets" / "templates" / "source")
    engine.install_library()
    engine.seed_demo_office()
    engine.create_person(kind="natural", first_name="أحمد", last_name="الاختبار",
                         father_name="محمد", mother_name="فاطمة",
                         birth_date="1980-05-12", birth_place="وهران")
    depot = engine.create_depot(party1="أحمد الاختبار", party2="سعاد بن عمر",
                                type_label="بيع عقار", received_at="2026-03-01")
    for label in engine.missing_documents(depot):
        engine.attach_document(depot, label, "piece.pdf", b"%PDF-1.4 demo")
    engine.set_signing_dates(depot, [{"signed_at": "2026-03-04", "is_designated": True}])
    engine.start_draft(depot, markdown=DRAFT)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الثمن", "1200", vtype="amount")
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة العقارية — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة العقارية — وهران")
    return engine, depot


def test_delivery_receipt_is_a_real_docx_with_the_facts(tmp_path):
    engine, depot = _approved(tmp_path)
    delivery = engine.deliver(depot, "acte", "الطرف الأول", ref_no="W-9")
    receipt = engine.delivery_receipt(depot, delivery)
    payload = engine.open_file_bytes(receipt["id"])
    assert payload[:2] == b"PK", "الوصل يجب أن يكون DOCX صالحًا"
    assert receipt["sha256"]
    text = receipt["text"]
    acte = engine.actes.by_depot(depot)
    for fact in (str(acte["num"]), "الطرف الأول", "بيع عقار", "W-9"):
        assert fact in text, f"الوصل لا يذكر {fact}"


def test_delivery_receipt_is_stored_and_audited(tmp_path):
    engine, depot = _approved(tmp_path)
    delivery = engine.deliver(depot, "acte", "الطرف الأول")
    receipt = engine.delivery_receipt(depot, delivery)
    engine.audit_entries(60)
    entries = [e for e in engine.audit_entries(60) if e["action"] == "delivery.receipt"]
    assert entries
    assert str(receipt["sha256"])[:12] in entries[0]["detail"]
    # يُحفظ في المكتبة كوثيقة مولَّدة
    acte = engine.actes.by_depot(depot)
    kinds = {row["doc_type"] for row in engine.files.for_acte(acte["id"])}
    assert "wasl_taslim" in kinds


def test_delivery_receipt_refuses_an_unknown_delivery(tmp_path):
    engine, depot = _approved(tmp_path)
    with pytest.raises(EngineError):
        engine.delivery_receipt(depot, 999)


def test_delivery_receipt_refuses_a_delivery_of_another_file(tmp_path):
    engine, depot = _approved(tmp_path)
    other = engine.create_depot(party1="كريم حداد", party2="ليلى مرابط",
                                type_label="بيع عقار", received_at="2026-03-02")
    delivery = engine.deliver(depot, "acte", "الطرف الأول")
    with pytest.raises(EngineError):
        engine.delivery_receipt(other, delivery)


def test_receipt_of_a_missing_delivery_row_is_not_invented(tmp_path):
    """الوصل لا يُصدر بلا تسليم مسجّل: لا وثيقة تُشهد على ما لم يحدث."""
    engine, depot = _approved(tmp_path)
    deliveries = engine.deliveries.for_acte(engine.actes.by_depot(depot)["id"])
    assert deliveries == []
    with pytest.raises(EngineError):
        engine.delivery_receipt(depot, 1)


# --------------------------------------------------------------------------- #
# 3) ثبات الوصل (قابل لإعادة البناء) + سطر الأوامر
# --------------------------------------------------------------------------- #
def test_receipt_builder_is_byte_stable():
    """نفس المدخلات ⇒ نفس البايتات: لا وقت جدار في الترويسة."""
    from ce import receipt
    lines = ["المكتب: مكتب الاختبار — وهران", "رقم العقد: 2026/0001"]
    first = receipt.build_receipt("وصل تسليم وثيقة", lines, footer="توقيع المستلم")
    second = receipt.build_receipt("وصل تسليم وثيقة", lines, footer="توقيع المستلم")
    assert first == second
    assert receipt.extract_text(first).splitlines()[0] == "وصل تسليم وثيقة"


def _cli(tmp_path, *args) -> tuple[int, str]:
    import contextlib
    import io
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
    import cli

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(["--data-dir", str(tmp_path / "data"), *args])
    return code, buffer.getvalue()


def test_cli_rotates_the_passphrase(tmp_path):
    code, out = _cli(tmp_path, "crypto", "--setup", PASS_OLD)
    assert code == 0
    code, out = _cli(tmp_path, "crypto", "--rotate", PASS_OLD, PASS_NEW)
    assert code == 0 and "تم" in out
    code, out = _cli(tmp_path, "crypto", "--unlock", PASS_OLD)
    assert code == 3, "العبارة القديمة يجب ألّا تعمل بعد التدوير"
    code, out = _cli(tmp_path, "crypto", "--unlock", PASS_NEW)
    assert code == 0


def test_cli_emits_a_delivery_receipt(tmp_path):
    import json

    _cli(tmp_path, "demo")
    _cli(tmp_path, "flow", "1", "--out-dir", str(tmp_path / "out"))
    code, out = _cli(tmp_path, "receipt", "1", "--delivery", "1",
                     "--out", str(tmp_path / "wasl.docx"))
    assert code == 0
    payload = json.loads(out)
    assert payload["sha256"]
    assert (tmp_path / "wasl.docx").read_bytes()[:2] == b"PK"


# --------------------------------------------------------------------------- #
# 4) صدق مسار PDF: النسخة البديلة تُعلن ولا تُسلَّم كأصل
# --------------------------------------------------------------------------- #
def test_pdf_export_declares_whether_it_matches_the_template(tmp_path, monkeypatch):
    engine, depot = _approved(tmp_path)
    acte = engine.actes.by_depot(depot)
    engine.export_document(depot, "acte")
    row = engine.files.for_acte(acte["id"])[-1]

    monkeypatch.setattr("ce.export.shutil.which", lambda name: None)
    out = engine.export_pdf(depot, row["id"])
    assert out["renderer"] == "fallback-text-rtl"
    assert out["faithful"] is False
    assert "ليس مطابقًا" in out["note"], out["note"]
    entries = [e for e in engine.audit_entries(30) if e["action"] == "file.pdf"]
    assert entries and "faithful=0" in entries[0]["detail"]


def test_pdf_export_reports_faithfulness_when_libreoffice_is_used(tmp_path, monkeypatch):
    """مسار LibreOffice الحقيقي: أي أداة تحويل تُنتج PDF ⇒ الحكم «مطابق»."""
    engine, depot = _approved(tmp_path)
    acte = engine.actes.by_depot(depot)
    engine.export_document(depot, "acte")
    row = engine.files.for_acte(acte["id"])[-1]

    fake = tmp_path / "bin"
    fake.mkdir()
    if os.name == "nt":
        # ويندوز لا يشغّل سكربتات sh (shebang): ملف .cmd يلتقطه shutil.which
        # عبر PATHEXT ويشغّله CreateProcess عبر cmd.exe.
        script = fake / "soffice.cmd"
        script.write_text(
            "@echo off\r\n"
            "setlocal enabledelayedexpansion\r\n"
            "set out=\r\n"
            "set prev=\r\n"
            "for %%a in (%*) do (\r\n"
            "  if \"!prev!\"==\"--outdir\" set out=%%~a\r\n"
            "  set prev=%%~a\r\n"
            ")\r\n"
            "> \"!out!\\doc.pdf\" echo %%PDF-1.4 fake\r\n",
            encoding="ascii",
        )
    else:
        script = fake / "soffice"
        script.write_text(
            '#!/bin/sh\n'
            'out=""\nprev=""\n'
            'for a in "$@"; do\n  if [ "$prev" = "--outdir" ]; then out="$a"; fi\n  prev="$a"\n'
            'done\n'
            'printf "%%PDF-1.4 fake" > "$out/doc.pdf"\n')
        script.chmod(0o755)
    monkeypatch.setenv(
        "PATH", f"{fake}{os.pathsep}{os.environ.get('PATH', '')}"
    )

    out = engine.export_pdf(depot, row["id"])
    assert out["renderer"] == "libreoffice"
    assert out["faithful"] is True
    assert "مطابق" in out["note"]
