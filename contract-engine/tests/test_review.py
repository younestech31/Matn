"""طابور الاعتماد ونسخة العمل وتواريخ الإمضاء المتعددة."""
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


def _drafting(demo, ready: bool = True, with_wc: bool = False) -> tuple[Engine, int]:
    engine, depot, _acte = demo
    engine.start_draft(depot, markdown=DRAFT if ready else PREAMBLE_DRAFT)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="person")
    engine.set_variable(depot, "الثمن", "1200", vtype="amount")
    if with_wc:
        engine.download_working_copy(depot)
    return engine, depot


# --------------------------------------------------------------------------- #
# 1) الطابور والتحضير للاعتماد
# --------------------------------------------------------------------------- #
def test_queue_is_empty_without_drafted_files(demo):
    engine, _depot, _acte = demo
    queue = engine.approval_queue()
    assert queue["rows"] == []
    assert queue["count"] == 0
    assert queue["ready"] == 0


def test_queue_requires_working_copy_before_becoming_approvable(demo):
    engine, depot = _drafting(demo, with_wc=False)
    queue = engine.approval_queue()
    assert queue["count"] == 1
    assert queue["ready"] == 0
    row = queue["rows"][0]
    assert row["depot_id"] == depot
    assert row["type_label"] == engine.depot_view(depot)["type"]["label_ar"]
    assert row["approvable"] is False
    assert row["needs_working_copy"] is True

    engine.download_working_copy(depot)
    queue = engine.approval_queue()
    assert queue["ready"] == 1
    row = queue["rows"][0]
    assert row["approvable"] is True
    assert row["blocking"] == []
    assert row["working_copy"]["up_to_date"] is True


def test_editing_invalidates_working_copy_fingerprint(demo):
    engine, depot = _drafting(demo, with_wc=True)
    assert engine.working_copy_status(depot)["up_to_date"] is True
    engine.set_variable(depot, "الثمن", "1500", vtype="amount")
    wc = engine.working_copy_status(depot)
    assert wc["up_to_date"] is False
    assert wc["stale"] is True
    with pytest.raises(EngineError, match="نسخة العمل"):
        engine.approve(depot, signer="local")


def test_queue_explains_in_arabic_why_a_file_is_not_approvable(demo):
    engine, depot = _drafting(demo, ready=False, with_wc=True)
    row = engine.approval_queue()["rows"][0]
    assert row["approvable"] is False
    assert any("قبل أول بند" in reason for reason in row["blocking"]), row["blocking"]
    assert engine.approval_queue()["ready"] == 0


def test_queue_counts_the_checks_it_ran(demo):
    engine, _depot = _drafting(demo, with_wc=True)
    row = engine.approval_queue()["rows"][0]
    codes = {check["code"] for check in row["checks"]}
    assert {"variables", "render", "working_copy", "documents", "attestation"} <= codes
    assert all(check["status"] in {"ok", "error", "warning"} for check in row["checks"])


def test_queue_is_ordered_oldest_first(demo):
    engine, first = _drafting(demo, with_wc=True)
    second = engine.create_depot(party1="كريم حداد", party2="ليلى مرابط",
                                 type_label="بيع عقار", received_at="2026-03-02")
    engine.set_signing_dates(second, [{"signed_at": "2026-03-02"}])
    engine.start_draft(second, markdown=DRAFT)
    for name, value, vtype in (("موضوع العقد", "بيع", "text"),
                               ("الثمن", "9", "amount"),
                               ("الطرف الأول", "أحمد الاختبار", "person")):
        engine.set_variable(second, name, value, vtype=vtype)
    engine.download_working_copy(second)

    rows = engine.approval_queue()["rows"]
    dates = [row["received_at"] for row in rows]
    assert dates == sorted(dates), "الطابور مرتّب بالأقدم استلامًا"
    assert rows[0]["depot_id"] == second
    assert {row["depot_id"] for row in rows} == {first, second}


# --------------------------------------------------------------------------- #
# 2) تواريخ الإمضاء المتعددة وقاعدة الاختيار
# --------------------------------------------------------------------------- #
def test_multiple_signing_dates_respect_configurable_rules(demo):
    engine, depot, _ = demo
    dates = [
        {"signed_at": "2026-03-01", "party_label": "البائع", "note": "الأول"},
        {"signed_at": "2026-03-05", "party_label": "المشتري", "is_designated": True},
        {"signed_at": "2026-03-09", "party_label": "الكفيل"},
    ]
    res_last = engine.set_signing_dates(depot, dates, rule="last")
    assert res_last["date"] == "2026-03-09"
    assert res_last["rule"] == "last"

    res_first = engine.set_signing_date_rule("first", depot_id=depot)
    assert res_first["date"] == "2026-03-01"

    res_des = engine.set_signing_date_rule("designated", depot_id=depot)
    assert res_des["date"] == "2026-03-05"

    # افتراضي المكتب + مسح تخصيص الملف
    engine.set_signing_date_rule("first")
    res_inherit = engine.set_signing_date_rule("", depot_id=depot)
    assert res_inherit["rule"] == "first"
    assert res_inherit["date"] == "2026-03-01"


# --------------------------------------------------------------------------- #
# 3) الاعتماد المباشر والفهرسة بعد الاعتماد
# --------------------------------------------------------------------------- #
def test_approving_produces_an_attestation_and_allows_indexing(demo):
    engine, depot = _drafting(demo, with_wc=True)
    report = engine.approve(depot, signer="local")
    assert report["attestation"]["number"]
    assert engine.depot(depot)["state"] == lifecycle.APPROVED
    assert engine.depot(depot)["is_approved"] == 1
    assert engine.depot(depot)["is_indexed"] == 0
    assert engine.approval_queue()["count"] == 0

    acte = engine.index_acte(depot, act_date="2026-03-09", pages=5)
    assert acte["repertoire"]
    assert engine.depot(depot)["state"] == lifecycle.INDEXED
    assert engine.depot(depot)["is_indexed"] == 1


def test_approving_an_unapprovable_file_states_why(demo):
    engine, depot = _drafting(demo, ready=False, with_wc=True)
    with pytest.raises(EngineError) as exc:
        engine.approve(depot, signer="local")
    assert "قبل أول بند" in str(exc.value)
    assert engine.depot(depot)["state"] == lifecycle.DRAFTED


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


def test_cli_lists_queue_builds_working_copy_and_approves(tmp_path):
    import json

    _cli(tmp_path, "demo")
    code, out = _cli(tmp_path, "review", "--queue")
    assert code == 0
    payload = json.loads(out)
    assert payload["count"] == 1
    assert payload["rows"][0]["needs_working_copy"] is True

    code, out = _cli(tmp_path, "review", "--working-copy", "1")
    assert code == 0
    wc_queue = json.loads(out)
    assert wc_queue["rows"][0]["approvable"] is True
    assert wc_queue["rows"][0]["working_copy"]["up_to_date"] is True

    code, out = _cli(tmp_path, "review", "--approve", "1")
    assert code == 0
    assert json.loads(out)["attestation"]["number"]
