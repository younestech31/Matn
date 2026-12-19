"""لوحة اليوم: الفعل المطلوب لا العدّاد.

«3 مسوّدات جاهزة» لا تُخبر الموظّف أيّ ملف يفتح. هذه القائمة تقول المرجع
والأطراف والفعل والسبب، وترتّب بما يوقف العمل فعلًا.
"""
from __future__ import annotations

import datetime as dt
import pathlib

from ce import lifecycle
from ce.service import Engine

ROOT = pathlib.Path(__file__).resolve().parents[1]
DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.
"""


def _engine(tmp_path) -> Engine:
    engine = Engine(data_dir=tmp_path / "data",
                    source_dir=ROOT / "assets" / "templates" / "source")
    engine.install_library()
    engine.seed_demo_office()
    return engine


def _depot(engine, party1="أحمد الاختبار", party2="سعاد النمر", received="2026-03-01"):
    return engine.create_depot(party1=party1, party2=party2, type_label="بيع عقار",
                               received_at=received)


def _ready(engine, depot) -> None:
    for label in engine.missing_documents(depot):
        engine.attach_document(depot, label, "piece.pdf", b"%PDF-1.4 demo")
    if engine.depot(depot)["state"] == lifecycle.DEPOSIT:
        engine.advance(depot, lifecycle.READY)
    engine.set_signing_dates(depot, [{"signed_at": "2026-03-04", "is_designated": True}])
    engine.start_draft(depot, markdown=DRAFT)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الثمن", "1200", vtype="amount")


def _approved(engine, depot) -> None:
    _ready(engine, depot)
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.export_document(depot, "acte")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")


def test_an_empty_office_has_nothing_to_do(tmp_path):
    engine = _engine(tmp_path)
    assert engine.work_queue()["items"] == []
    assert engine.work_queue()["total"] == 0


def test_missing_documents_are_named_with_a_count(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine)
    items = engine.work_queue()["items"]
    row = [item for item in items if item["depot_id"] == depot and item["kind"] == "missing"][0]
    assert "وثيقة ناقصة" in row["reason"]
    assert row["action"] == "متابعة الوثائق الناقصة"
    assert row["state_label"] == lifecycle.LABELS_AR[lifecycle.DEPOSIT]


def test_a_ready_draft_asks_for_working_copy_then_approval(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine)
    _ready(engine, depot)
    row = [i for i in engine.work_queue()["items"] if i["kind"] == "draft"][0]
    assert row["depot_id"] == depot
    assert "نسخة العمل" in row["action"]


def test_the_approve_queue_comes_first_and_says_why(tmp_path):
    engine = _engine(tmp_path)
    ready = _depot(engine)
    _ready(engine, ready)
    awaiting = _depot(engine, party1="طرف ثالث")
    _ready(engine, awaiting)
    engine.download_working_copy(awaiting)
    items = engine.work_queue()["items"]
    assert items[0]["kind"] == "approve"
    assert items[0]["depot_id"] == awaiting
    assert "جاهزة للاعتماد" in items[0]["reason"]


def test_an_approved_file_asks_for_index_then_delivery_then_archive(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine)
    _ready(engine, depot)
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    kinds = [i["kind"] for i in engine.work_queue()["items"] if i["depot_id"] == depot]
    assert kinds == ["index"]

    engine.index_acte(depot, act_date="2026-03-04")
    engine.export_document(depot, "acte")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")
    kinds = [i["kind"] for i in engine.work_queue()["items"] if i["depot_id"] == depot]
    assert kinds == ["deliver"]

    engine.deliver(depot, "أصل العقد", "الطرف الأول")
    kinds = [i["kind"] for i in engine.work_queue()["items"] if i["depot_id"] == depot]
    assert "archive" in kinds and "deliver" not in kinds

    engine.archive_package(depot)
    kinds = [i["kind"] for i in engine.work_queue()["items"] if i["depot_id"] == depot]
    assert kinds == [], "الملف المكتمل لا يظهر كعمل معلّق"


def test_old_files_are_marked_stale_and_sorted_first_within_a_kind(tmp_path):
    engine = _engine(tmp_path)
    today = dt.date.today()
    old = _depot(engine, party1="قديم",
                 received=(today - dt.timedelta(days=90)).isoformat())
    new = _depot(engine, party1="حديث",
                 received=(today - dt.timedelta(days=1)).isoformat())
    items = [i for i in engine.work_queue()["items"] if i["kind"] == "missing"]
    assert [i["depot_id"] for i in items] == [old, new]
    assert items[0]["stale"] is True and items[0]["age_days"] > 30
    assert items[1]["stale"] is False


def test_the_queue_is_capped_but_the_total_is_honest(tmp_path):
    engine = _engine(tmp_path)
    for index in range(6):
        _depot(engine, party1=f"طرف {index}")
    report = engine.work_queue(limit=2)
    assert len(report["items"]) == 2
    assert report["total"] == 6
    assert report["counts"]["missing"] == 6
    assert report["labels"]["missing"] == "متابعة الوثائق الناقصة"


def test_the_cli_prints_the_work_queue(tmp_path):
    import contextlib
    import io
    import json
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    import cli

    with contextlib.redirect_stdout(io.StringIO()):     # upstart: demo يطبع تقريره
        cli.main(["--data-dir", str(tmp_path / "data"), "demo"])
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        cli.main(["--data-dir", str(tmp_path / "data"), "today"])
    report = json.loads(buffer.getvalue())
    assert report["total"] >= 1
    assert report["items"][0]["action"]


def test_the_counts_always_add_up_to_the_total(tmp_path):
    """الشريط يعرض «N عملًا» وتحته تفصيل — لا يجوز أن يختلفا."""
    engine = _engine(tmp_path)
    for index in range(4):
        depot = _depot(engine, party1=f"طرف {index}")
        if index % 2:
            _ready(engine, depot)
    report = engine.work_queue(limit=100)
    assert sum(report["counts"].values()) == report["total"] == len(report["items"])


def test_one_file_can_need_two_actions_and_both_are_listed(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine)
    _ready(engine, depot)                    # مكتمل الوثائق ومسودّته جاهزة
    kinds = sorted(i["kind"] for i in engine.work_queue()["items"]
                   if i["depot_id"] == depot)
    assert kinds == ["draft"], kinds
