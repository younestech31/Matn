"""نسخة معادة من وصل التسليم: تُطبع، لكنها **تُعلن** أنها نسخة معادة.

العطل قبل: كل نداء لـ`delivery_receipt` كان يُنشئ ملفًا جديدًا بلا أثر يدلّ على
أنه طبع ثانٍ — ثلاث نسخ متطابقة في المكتب، ولا أحد يعرف أيّها الأصل. الوصل
يُطبع للطرف، فهو مستند قابل لإعادة الطبع، لكن يجب أن يحمل رقمه.
"""
from __future__ import annotations

import pathlib

import pytest

from ce import lifecycle
from ce.service import Engine, EngineError

DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.
"""


def _approved(tmp_path) -> tuple[Engine, int]:
    engine = Engine(data_dir=tmp_path / "data",
                    source_dir=pathlib.Path(__file__).resolve().parents[1]
                    / "assets" / "templates" / "source")
    engine.install_library()
    engine.seed_demo_office()
    engine.create_person(kind="natural", first_name="أحمد", last_name="الاختبار",
                         father_name="محمد", mother_name="فاطمة",
                         birth_date="1980-05-12", birth_place="وهران")
    depot = engine.create_depot(party1="أحمد الاختبار", party2="سعاد النمر",
                                type_label="بيع عقار", received_at="2026-03-01")
    for label in engine.missing_documents(depot):
        engine.attach_document(depot, label, "piece.pdf", b"%PDF-1.4 demo")
    if engine.depot(depot)["state"] == lifecycle.DEPOSIT:
        engine.advance(depot, lifecycle.READY)
    engine.set_signing_dates(depot, [{"signed_at": "2026-03-04", "is_designated": True}])
    engine.start_draft(depot, markdown=DRAFT)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الثمن", "1200", vtype="amount")
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")
    return engine, depot


def test_first_receipt_is_numbered_one_and_says_so(tmp_path):
    engine, depot = _approved(tmp_path)
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    first = engine.delivery_receipt(depot, delivery)
    assert first["print_no"] == 1
    assert first["reprint"] is False
    assert "نسخة معادة" not in first["text"]


def test_a_second_print_is_stamped_as_a_reprint(tmp_path):
    engine, depot = _approved(tmp_path)
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    engine.delivery_receipt(depot, delivery)
    second = engine.delivery_receipt(depot, delivery)
    assert second["print_no"] == 2
    assert second["reprint"] is True
    assert "نسخة معادة" in second["text"]
    assert "2" in second["text"].split("نسخة معادة", 1)[1]


def test_every_print_is_stored_and_listed_with_its_digest(tmp_path):
    engine, depot = _approved(tmp_path)
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    a = engine.delivery_receipt(depot, delivery)
    b = engine.delivery_receipt(depot, delivery)
    prints = engine.receipt_history(depot, delivery)
    assert [row["print_no"] for row in prints] == [1, 2]
    assert {row["sha256"] for row in prints} == {a["sha256"], b["sha256"]}
    assert all(row["at"] for row in prints)


def test_a_reprint_is_audited_differently_from_the_first_print(tmp_path):
    engine, depot = _approved(tmp_path)
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    engine.delivery_receipt(depot, delivery)
    engine.delivery_receipt(depot, delivery)
    actions = [e["action"] for e in engine.audit_entries(60)]
    assert actions.count("delivery.receipt") == 1
    assert actions.count("delivery.receipt_reprint") == 1
    reprint = [e for e in engine.audit_entries(60)
               if e["action"] == "delivery.receipt_reprint"][0]
    assert "print_no=2" in reprint["detail"]
    assert engine.verify_audit()[0] is True


def test_reprint_records_the_numbering_of_the_original(tmp_path):
    engine, depot = _approved(tmp_path)
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    first = engine.delivery_receipt(depot, delivery)
    second = engine.delivery_receipt(depot, delivery)
    assert first["issued_at"] != "" and second["issued_at"] != ""
    assert "الأصل" in second["text"] or "الطبعة الأولى" in second["text"]


def test_receipt_history_of_an_unknown_delivery_is_refused(tmp_path):
    engine, depot = _approved(tmp_path)
    with pytest.raises(EngineError):
        engine.receipt_history(depot, 4242)


def test_reprints_of_two_deliveries_are_counted_separately(tmp_path):
    engine, depot = _approved(tmp_path)
    first = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    second = engine.deliver(depot, "نسخة", "الطرف الثاني")
    engine.delivery_receipt(depot, first)
    r1 = engine.delivery_receipt(depot, second)
    r2 = engine.delivery_receipt(depot, second)
    assert r1["print_no"] == 1 and r2["print_no"] == 2
    assert len(engine.receipt_history(depot, first)) == 1
    assert len(engine.receipt_history(depot, second)) == 2


# --------------------------------------------------------------------------- #
# فحص حزمة الأرشيف من الشاشة وسطر الأوامر (كان في الفحص الشامل وحده)
# --------------------------------------------------------------------------- #
def test_verify_archive_of_a_file_names_its_folder(tmp_path):
    engine, depot = _approved(tmp_path)
    engine.deliver(depot, "أصل العقد", "الطرف الأول")
    package = engine.archive_package(depot)
    result = engine.verify_archive_for(depot)
    assert result["folder"] == package["folder"]
    assert result["ok"] is True
    assert result["files"] == package["files"]


def test_verify_archive_for_a_file_without_package_is_explicit(tmp_path):
    engine, depot = _approved(tmp_path)
    result = engine.verify_archive_for(depot)
    assert result["ok"] is False
    assert result["reason"] == "no-package"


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


def test_cli_prints_then_stamps_a_reprint(tmp_path):
    import json

    _cli(tmp_path, "demo")
    _cli(tmp_path, "flow", "1", "--out-dir", str(tmp_path / "out"))
    code, out = _cli(tmp_path, "receipt", "1", "--delivery", "1",
                     "--out", str(tmp_path / "a.docx"))
    assert json.loads(out)["print_no"] == 1
    code, out = _cli(tmp_path, "receipt", "1", "--delivery", "1",
                     "--out", str(tmp_path / "b.docx"))
    payload = json.loads(out)
    assert payload["print_no"] == 2 and payload["reprint"] is True

    code, out = _cli(tmp_path, "receipt", "1", "--delivery", "1", "--history")
    prints = json.loads(out)
    assert [row["print_no"] for row in prints] == [1, 2]
