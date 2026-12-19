"""وصل التسليم على A4 بلا Word — ويبقى **طبعًا واحدًا** لا طبعين.

المشكلة العملية: الوصل يُطبع للطرف على ورق. الذي لا يملك Word يفتح DOCX
مشوّهًا. وبعض الأنظمة كانت تعدّ الـPDF «طبعة» جديدة فتُفسد الترقيم. هنا:
تحويل الـDOCX إلى PDF لا يزيد رقم الطبعة، ويُعلن أي مُصيِّر استُخدم.
"""
from __future__ import annotations

import pathlib

from ce import lifecycle
from ce.service import Engine

DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.
"""


def _delivered(tmp_path):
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
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    return engine, depot, delivery


def test_a_pdf_receipt_is_a_real_pdf(tmp_path):
    engine, depot, delivery = _delivered(tmp_path)
    row = engine.delivery_receipt(depot, delivery, as_pdf=True)
    assert row["render"][:5] == b"%PDF-"
    assert row["filename"].endswith(".pdf")
    assert row["renderer"] == "receipt-a4"


def test_pdf_rendering_does_not_create_a_second_print(tmp_path):
    engine, depot, delivery = _delivered(tmp_path)
    first = engine.delivery_receipt(depot, delivery, as_pdf=True)
    assert first["print_no"] == 1 and first["reprint"] is False
    assert len(engine.receipt_history(depot, delivery)) == 1


def test_the_receipt_is_designed_not_a_text_fallback(tmp_path):
    """الوصل وثيقتنا: يُرسم A4 بتصميم، فلا «نسخة بديلة» ولا حاجة إلى Word."""
    engine, depot, delivery = _delivered(tmp_path)
    row = engine.delivery_receipt(depot, delivery, as_pdf=True)
    assert row["renderer"] == "receipt-a4"
    assert row["faithful"] is True
    assert "مصمَّم" in row["note"]
    assert "A4" in row["note"]


def test_a_reprint_in_pdf_keeps_saying_it_is_a_reprint(tmp_path):
    engine, depot, delivery = _delivered(tmp_path)
    engine.delivery_receipt(depot, delivery)
    row = engine.delivery_receipt(depot, delivery, as_pdf=True)
    assert row["print_no"] == 2
    assert "نسخة معادة" in row["text"]


def test_the_pdf_print_is_audited_and_the_chain_stays_sound(tmp_path):
    engine, depot, delivery = _delivered(tmp_path)
    engine.delivery_receipt(depot, delivery, as_pdf=True)
    actions = [e["action"] for e in engine.audit_entries(80)]
    assert "delivery.receipt_pdf" in actions
    entry = [e for e in engine.audit_entries(80)
             if e["action"] == "delivery.receipt_pdf"][0]
    assert "print_no=1" in entry["detail"]
    assert engine.verify_audit()[0] is True


def test_pdf_receipt_bytes_are_deterministic_in_shape(tmp_path):
    """الاختبار يقيس ما يمكن قياسه: PDF صالح، ولا صفحة فارغة."""
    engine, depot, delivery = _delivered(tmp_path)
    row = engine.delivery_receipt(depot, delivery, as_pdf=True)
    payload = row["render"]
    assert payload.rstrip().endswith(b"%%EOF")
    assert b"/Type /Page" in payload or b"/Type/Page" in payload


def _cli(tmp_path, *args):
    import contextlib
    import io
    import json
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
    import cli

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(["--data-dir", str(tmp_path / "data"), *args])
    return code, buffer.getvalue()


def test_cli_writes_a_pdf_receipt(tmp_path):
    import json

    _cli(tmp_path, "demo")
    _cli(tmp_path, "flow", "1", "--out-dir", str(tmp_path / "out"))
    target = tmp_path / "wasl.pdf"
    code, out = _cli(tmp_path, "receipt", "1", "--delivery", "1",
                     "--pdf", "--out", str(target))
    assert code == 0
    payload = json.loads(out)
    assert payload["print_no"] == 1
    assert payload["written"].endswith(".pdf")
    assert target.read_bytes()[:5] == b"%PDF-"


def test_the_receipt_carries_the_office_identity_and_the_parties(tmp_path):
    engine, depot, delivery = _delivered(tmp_path)
    meta = engine.receipt_meta(depot, delivery, print_no=1, issued_at="2026-03-04T10:12")
    office = engine.office.get_office()
    assert meta["office_name"] == office["name_ar"]
    assert office["wilaya"] in meta["office_line"]
    values = dict(meta["fields"])
    assert values["المستلم"] == "الطرف الأول"
    assert "أحمد الاختبار" in values["الأطراف"]
    assert meta["subtitle"] == ""
    assert meta["issued_at"] == "2026-03-04 10:12"


def test_a_reprint_carries_its_number_in_the_title_band(tmp_path):
    engine, depot, delivery = _delivered(tmp_path)
    meta = engine.receipt_meta(depot, delivery, print_no=3)
    assert "نسخة معادة" in meta["subtitle"] and "3" in meta["subtitle"]


def test_numbers_inside_arabic_text_keep_their_order():
    """بدون عزل الأرقام يخرج الهاتف «00 00 00 041» — ترتيب مقلوب."""
    from ce import receipt_pdf

    shaped = receipt_pdf._shape("الهاتف 041 00 00 00")
    assert "041 00 00 00" in shaped
    assert not shaped.startswith("00 00 00")


def test_long_values_wrap_on_word_boundaries():
    from ce import receipt_pdf

    lines = receipt_pdf._wrap("كلمة " * 40, 30)
    assert all(len(line) <= 30 for line in lines)
    assert len(lines) > 1
    assert all(line.strip() for line in lines)


def test_the_statement_and_the_handwriting_area_are_part_of_the_sheet():
    """الفراغ بين الجدول والتوقيع مُستثمر: بيان استلام + سطور بخط اليد."""
    from ce import receipt_pdf

    meta = {"office_name": "مكتب", "office_line": "", "document_title": "وصل",
            "statement": "أقرّ بالاستلام", "fields": [("رقم العقد", "2026/0001")],
            "note": "", "signature_labels": ["توقيع المستلم"],
            "footer": "لا يُعتدّ به بلا توقيع", "print_no": 1,
            "digest": "x" * 32, "issued_at": "2026-03-04 10:12"}
    payload = receipt_pdf.render_pdf(meta)
    assert payload[:5] == b"%PDF-"
    assert b"/Count 1" in payload           # صفحة واحدة
    assert payload.rstrip().endswith(b"%%EOF")
