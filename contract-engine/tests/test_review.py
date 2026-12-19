"""المرحلة الثالثة — طابور المراجعة: ما ينتظر المراجع، ولماذا لا يُعتمد بعد.

المراجع في النظام المرجعي كان يفتح كل ملف على حدة ليعرف إن كان جاهزًا للاعتماد.
هنا الطابور يقول له مقدّمًا: هذا جاهز، وذاك مرفوض لسببٍ عربي مكتوب، وهذا معتمَد
مسبقًا. والإعادة للمحرّر ليست زرًّا صامتًا: سبب مكتوب إلزامي، ومُدقَّق.
"""
from __future__ import annotations

import pathlib

import pytest

from ce import lifecycle
from ce.service import Engine, EngineError

DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.

# التزامات الأطراف
يلتزم الطرف الأول [الطرف الأول] بأداء المبلغ.
"""


PREAMBLE_DRAFT = "حضر السيد …\n\n" + DRAFT


def _reviewing(demo, ready: bool = True) -> tuple[Engine, int]:
    """ملف أُحيل للمراجعة — بمسوّدة كاملة أو بنصّ قبل أول بند بحسب ``ready``."""
    engine, depot, _acte = demo
    engine.start_draft(depot, markdown=DRAFT if ready else PREAMBLE_DRAFT)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="person")
    engine.set_variable(depot, "الثمن", "1200", vtype="amount")
    engine.advance(depot, lifecycle.REVIEW)
    return engine, depot


# --------------------------------------------------------------------------- #
# 1) الطابور
# --------------------------------------------------------------------------- #
def test_queue_is_empty_without_review_files(demo):
    engine, _depot, _acte = demo
    queue = engine.review_queue()
    assert queue["rows"] == []
    assert queue["count"] == 0
    assert queue["ready"] == 0


def test_queue_says_which_files_can_be_approved(demo):
    engine, depot = _reviewing(demo)
    queue = engine.review_queue()
    assert queue["count"] == 1
    assert queue["ready"] == 1
    row = queue["rows"][0]
    assert row["depot_id"] == depot
    assert row["approvable"] is True
    assert row["blocking"] == []
    assert row["revision"] >= 1


def test_queue_explains_in_arabic_why_a_file_is_not_approvable(demo):
    engine, depot = _reviewing(demo, ready=False)
    row = engine.review_queue()["rows"][0]
    assert row["approvable"] is False
    assert any("قبل أول بند" in reason for reason in row["blocking"]), row["blocking"]
    assert engine.review_queue()["ready"] == 0


def test_queue_counts_the_checks_it_ran(demo):
    """المراجع يرى ما فُحص لا ما لم يُفحص: عدّاد لكل فحص، وحالته."""
    engine, _depot = _reviewing(demo)
    row = engine.review_queue()["rows"][0]
    codes = {check["code"] for check in row["checks"]}
    assert {"variables", "render", "documents", "attestation"} <= codes
    assert all(check["status"] in {"ok", "error", "warning"} for check in row["checks"])


def test_queue_is_ordered_oldest_first(demo):
    engine, first = _reviewing(demo)
    second = engine.create_depot(party1="كريم حداد", party2="ليلى مرابط",
                                 type_label="بيع عقار", received_at="2026-03-02")
    for label in engine.missing_documents(second):
        engine.attach_document(second, label, "d.pdf", b"%PDF-1.4 x")
    if engine.depot(second)["state"] == lifecycle.DEPOSIT:
        engine.advance(second, lifecycle.READY)
    engine.index_acte(second, act_date="2026-03-02")
    engine.start_draft(second, markdown=DRAFT)
    for name, value, vtype in (("موضوع العقد", "بيع", "text"),
                               ("الثمن", "9", "amount"),
                               ("الطرف الأول", "أحمد الاختبار", "person")):
        engine.set_variable(second, name, value, vtype=vtype)
    engine.advance(second, lifecycle.REVIEW)

    rows = engine.review_queue()["rows"]
    dates = [row["received_at"] for row in rows]
    assert dates == sorted(dates), "الطابور مرتّب بالأقدم استلامًا"
    assert rows[0]["depot_id"] == second, "الملف الأقدم استلامًا يُراجَع أولًا"
    assert {row["depot_id"] for row in rows} == {first, second}


# --------------------------------------------------------------------------- #
# 2) الإعادة للمحرّر: سبب إلزامي
# --------------------------------------------------------------------------- #
def test_returning_to_the_author_requires_a_written_reason(demo):
    engine, depot = _reviewing(demo)
    with pytest.raises(EngineError) as exc:
        engine.return_to_author(depot, reason="   ")
    assert "سبب" in str(exc.value)
    assert engine.depot(depot)["state"] == lifecycle.REVIEW


def test_returning_sends_the_file_back_and_clears_the_queue(demo):
    engine, depot = _reviewing(demo)
    engine.return_to_author(depot, reason="رقم البطاقة ناقص في بند الأطراف")
    assert engine.depot(depot)["state"] == lifecycle.DRAFTED
    assert engine.review_queue()["count"] == 0


def test_returning_is_audited_with_the_reason(demo):
    engine, depot = _reviewing(demo)
    reason = "الاسم الثلاثي غير مطابق لوثيقة التعريف"
    engine.return_to_author(depot, reason=reason)
    entries = [e for e in engine.audit_entries(50) if e["action"] == "review.return"]
    assert entries and reason in entries[0]["detail"]
    assert engine.verify_audit()[0] is True


def test_returning_a_file_that_is_not_in_review_is_refused(demo):
    engine, depot, _acte = demo
    engine.start_draft(depot, markdown=DRAFT)
    with pytest.raises(EngineError) as exc:
        engine.return_to_author(depot, reason="سبب")
    assert "المراجعة" in str(exc.value)


# --------------------------------------------------------------------------- #
# 3) الاعتماد من الطابور
# --------------------------------------------------------------------------- #
def test_approving_from_the_queue_produces_an_attestation_and_leaves_the_queue(demo):
    engine, depot = _reviewing(demo)
    report = engine.approve_from_queue(depot, signer="local")
    assert report["attestation"]["number"]
    assert engine.depot(depot)["state"] == lifecycle.APPROVED
    assert engine.review_queue()["count"] == 0


def test_approving_an_unapprovable_file_states_why(demo):
    engine, depot = _reviewing(demo, ready=False)
    with pytest.raises(EngineError) as exc:
        engine.approve_from_queue(depot)
    assert "قبل أول بند" in str(exc.value)
    assert engine.depot(depot)["state"] == lifecycle.REVIEW


# --------------------------------------------------------------------------- #
# 4) سطر الأوامر
# --------------------------------------------------------------------------- #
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


def test_cli_lists_the_review_queue(tmp_path):
    import json

    _cli(tmp_path, "demo")
    _cli(tmp_path, "review", "--submit", "1")
    code, out = _cli(tmp_path, "review", "--queue")
    assert code == 0
    payload = json.loads(out)
    assert payload["count"] == 1
    assert payload["rows"][0]["approvable"] is True


def test_cli_returns_a_file_with_a_reason(tmp_path):
    import json

    _cli(tmp_path, "demo")
    _cli(tmp_path, "review", "--submit", "1")
    code, out = _cli(tmp_path, "review", "--return", "1", "--reason", "   ")
    assert code == 2, "الإعادة بلا سبب يجب أن تفشل"
    assert "سبب" in out

    code, out = _cli(tmp_path, "review", "--return", "1", "--reason", "رقم البطاقة ناقص")
    assert code == 0
    code, out = _cli(tmp_path, "review", "--queue")
    assert json.loads(out)["count"] == 0
