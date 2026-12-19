"""المرحلة الثانية — محرّر المسوّدة: أرقام عربية، رسائل عربية، وسجل إصدارات.

ثلاثة أعطاب حقيقية يتناولها هذا الملف:

1. كتابة المبالغ كما يكتبها الناس في الجزائر («2 000 000,00» أو «٢٬٠٠٠٬٠٠٠٫٠٠»)
   كانت تُرفض أو — الأسوأ — تُقرأ خطأً: الفاصلة كانت تُحذف فيصير «1,5» خمسة عشر.
2. رسائل التحقّق كانت رموزًا إنجليزية (`not-a-number`) تظهر للموظّف كما هي.
3. لا سبيل لرؤية ما تغيّر بين حفظين، ولا للعودة إلى نصّ سابق يبقى موثّقًا.
"""
from __future__ import annotations

import pathlib

import pytest

from ce import authoring
from ce import lifecycle
from ce.service import VARIABLE_REASON_AR, Engine, EngineError

DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن قدره [الثمن] دج.

# التزامات الأطراف
يلتزم الطرف الأول [الطرف الأول] بأداء المبلغ المذكور.
"""


def _engine(tmp_path) -> Engine:
    engine = Engine(data_dir=tmp_path / "data")
    engine.seed_demo_office()
    return engine


def _editing(demo) -> tuple[Engine, int]:
    """ملف مفهرس (من البيانات التجريبية) ومسوّدة نصّها معروف."""
    engine, depot, _acte = demo
    engine.start_draft(depot, markdown=DRAFT)
    return engine, depot


# --------------------------------------------------------------------------- #
# 1) الأرقام كما تُكتب فعلًا
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("typed, expected", [
    ("2000000", 2_000_000.0),
    ("2 000 000", 2_000_000.0),
    ("2\u00a0000\u00a0000,00", 2_000_000.0),          # مسافة غير فاصلة + فاصلة عشرية
    ("2 000 000.50", 2_000_000.5),
    ("2.000.000,50", 2_000_000.5),                     # نمط جزائري/فرنسي
    ("٢٬٠٠٠٬٠٠٠٫٠٠", 2_000_000.0),                    # أرقام هندية وفواصل عربية
    ("١٢٠٠", 1200.0),
    ("1,5", 1.5),                                      # الفاصلة العشرية لا تُحذف
    ("0.5", 0.5),
])
def test_amounts_are_read_the_way_people_type_them(typed, expected):
    assert authoring.parse_number(typed) == pytest.approx(expected)


@pytest.mark.parametrize("junk", ["", "  ", "abc", "12abc", "1,2,3", "-", "١٢abc"])
def test_junk_is_not_a_number(junk):
    assert authoring.parse_number(junk) is None


def test_arabic_indic_digits_are_shown_as_western_digits_for_checks():
    assert authoring.normalize_digits("٢٠٢٦/٠٣/٠٤") == "2026/03/04"
    assert authoring.normalize_digits("۱۲۳") == "123"          # فارسية كذلك


def test_amount_variable_accepts_arabic_digits_and_refuses_junk(demo):
    engine, depot = _editing(demo)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس مخصص للسكن", vtype="text")
    engine.set_variable(depot, "الثمن", "٢٬٠٠٠٬٠٠٠٫٠٠", vtype="amount")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="person")
    assert engine.validate_variables(depot)["ok"] is True

    engine.set_variable(depot, "الثمن", "مليونان", vtype="amount")
    result = engine.validate_variables(depot)
    assert result["ok"] is False
    assert [e["reason"] for e in result["errors"]] == ["not-a-number"]


def test_a_decimal_comma_does_not_quietly_become_a_bigger_amount(demo):
    """«1,5» أُلف وخمسمائة أم خمسة عشر؟ الحكم: واحد فاصلة خمسة."""
    engine, depot = _editing(demo)
    engine.set_variable(depot, "الثمن", "1,5", vtype="amount")
    reasons = {e["name"]: e["reason"] for e in engine.validate_variables(depot)["errors"]}
    assert "الثمن" not in reasons, "الفاصلة العشرية يجب أن تُقبل"
    engine.set_variable(depot, "الثمن", "1.5.2", vtype="amount")
    reasons = {e["name"]: e["reason"] for e in engine.validate_variables(depot)["errors"]}
    assert reasons["الثمن"] == "not-a-number"


# --------------------------------------------------------------------------- #
# 2) الرسائل العربية
# --------------------------------------------------------------------------- #
def test_every_validation_reason_has_an_arabic_message():
    """لا يظهر رمز إنجليزي للموظّف: كل سبب في الكود له نصّ عربي معلن."""
    reasons = {"empty", "not-a-number", "negative-amount", "not-positive",
               "not-a-date", "not-in-registry", "not-in-nae-list"}
    assert reasons <= set(VARIABLE_REASON_AR)
    for reason in reasons:
        message = VARIABLE_REASON_AR[reason]
        assert message.strip() and message != reason
        assert any("\u0600" <= ch <= "\u06ff" for ch in message), "النص ليس عربيًا"


def test_validation_errors_carry_the_arabic_message(demo):
    engine, depot = _editing(demo)
    engine.set_variable(depot, "الثمن", "مليونان", vtype="amount")
    errors = {e["name"]: e for e in engine.validate_variables(depot)["errors"]}
    error = errors["الثمن"]
    assert error["message"] == VARIABLE_REASON_AR["not-a-number"]
    assert error["field"] == "الثمن"


def test_readiness_tells_the_clerk_what_is_missing_in_arabic(demo):
    engine, depot = _editing(demo)
    ready = engine.draft_readiness(depot)
    assert ready["ok"] is False
    assert {i["name"] for i in ready["blocking"]} == {"موضوع العقد", "الثمن", "الطرف الأول"}
    assert all(i["message"].strip() for i in ready["blocking"])
    assert "3" in ready["headline"]

    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس مخصص للسكن")
    engine.set_variable(depot, "الثمن", "٢٬٠٠٠٬٠٠٠٫٠٠", vtype="amount")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="person")
    assert engine.draft_readiness(depot)["ok"] is True


def test_readiness_ignores_missing_files_for_other_stages(demo):
    """جاهزية المسوّدة تخصّ التحرير وحده: لا تخلطها بنواقص الملف."""
    engine, depot = _editing(demo)
    engine.detach_document(depot, engine.missing_documents(depot)[0]
                           if engine.missing_documents(depot) else "بطاقة التعريف الوطنية للبائع")
    for name in ("موضوع العقد", "الثمن", "الطرف الأول"):
        engine.set_variable(depot, name, "قيمة", vtype="text")
    assert engine.missing_documents(depot), "الملف يجب أن يبقى ناقصًا"
    ready = engine.draft_readiness(depot)
    assert ready["ok"] is True, "نقص الوثائق لا يمنع جاهزية المسوّدة"


# --------------------------------------------------------------------------- #
# 3) سجل الإصدارات
# --------------------------------------------------------------------------- #
def test_snapshot_history_lists_every_save_without_duplicating_content(demo):
    engine, depot = _editing(demo)
    engine.save_draft(depot, DRAFT + "\n# بند مضاف\nنصّ جديد.\n", reason="إضافة بند")
    history = engine.snapshot_history(depot)
    assert len(history) >= 2
    numbers = [h["revision"] for h in history]
    assert numbers == sorted(numbers, reverse=True)
    newest = history[0]
    assert newest["reason"] == "إضافة بند"
    assert "snapshot_md" not in newest, "القائمة تُظهر الملخّص لا النصّ كاملًا"


def test_snapshot_view_returns_the_snapshot_and_its_diff(demo):
    engine, depot = _editing(demo)
    engine.save_draft(depot, DRAFT + "\n# بند مضاف\nنصّ جديد.\n")
    number = engine.snapshot_history(depot)[0]["revision"]
    view = engine.snapshot_view(depot, number)
    assert "بند مضاف" in view["markdown"]
    assert view["diff"]
    assert any(line.startswith("+") for line in view["diff"].splitlines())


def test_restoring_an_older_revision_appends_rather_than_rewrites(demo):
    engine, depot = _editing(demo)
    original = engine.brouillon_view(depot)["draft"]["markdown"]
    engine.save_draft(depot, original + "\n# بند حُذف لاحقًا\nنصّ.\n")
    older = [r for r in engine.snapshot_history(depot) if r["revision"] == 1][0]

    count_before = len(engine.snapshot_history(depot))
    engine.restore_snapshot(depot, older["revision"])
    history = engine.snapshot_history(depot)
    assert len(history) == count_before + 1
    assert history[0]["reason"] == "استعادة الإصدار 1"
    assert engine.brouillon_view(depot)["draft"]["markdown"] == original
    # الأصل محفوظ: الإصدارات السابقة باقية كما هي
    assert engine.snapshot_view(depot, 1)["markdown"] == original


def test_restore_is_audited_and_refused_when_the_draft_is_frozen(demo):
    engine, depot = _editing(demo)
    for name in ("موضوع العقد", "الثمن", "الطرف الأول"):
        engine.set_variable(depot, name, "قيمة", vtype="text")
    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    with pytest.raises(EngineError):
        engine.restore_snapshot(depot, 1)
    assert engine.brouillon_view(depot)["draft"]["frozen"]


def test_restore_of_an_unknown_revision_fails_loudly(demo):
    engine, depot = _editing(demo)
    with pytest.raises(EngineError) as exc:
        engine.restore_snapshot(depot, 99)
    assert "99" in str(exc.value)


def test_restore_records_actor_and_is_visible_in_the_audit_chain(demo):
    engine, depot = _editing(demo)
    engine.save_draft(depot, DRAFT + "\n# زائد\nنصّ.\n")
    engine.restore_snapshot(depot, 1)
    entries = [e for e in engine.audit_entries(50) if e["action"] == "draft.restore"]
    assert entries, "الاستعادة لم تُسجَّل في سلسلة التدقيق"
    assert engine.verify_audit()[0] is True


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


def test_cli_reports_readiness_and_snapshots(tmp_path):
    import json

    _cli(tmp_path, "demo")
    code, out = _cli(tmp_path, "draft", "1", "--check")
    assert code == 0
    ready = json.loads(out)["readiness"]
    assert "headline" in ready
    assert ready["ok"] is True, "نمط العرض يجب أن يكون جاهزًا"

    code, out = _cli(tmp_path, "draft", "1", "--history")
    history = json.loads(out)["history"]
    numbers = [h["revision"] for h in history]
    assert numbers == sorted(numbers, reverse=True)


def test_cli_restores_a_snapshot_and_keeps_the_history(tmp_path):
    import json

    _cli(tmp_path, "demo")                      # يحرّر مسوّدة جاهزة
    code, out = _cli(tmp_path, "draft", "1", "--history")
    before = len(json.loads(out)["history"])
    code, out = _cli(tmp_path, "draft", "1", "--restore", "1")
    assert code == 0 and json.loads(out)["history"][0]["reason"] == "استعادة الإصدار 1"
    code, out = _cli(tmp_path, "draft", "1", "--history")
    after = json.loads(out)["history"]
    assert len(after) == before + 1
    assert after[0]["reason"] == "استعادة الإصدار 1"


def test_approval_gate_speaks_arabic_not_reason_codes(demo):
    """رفض الاعتماد يجب أن يُقرأ: «الثمن: ليست رقمًا صالحًا» لا «not-a-number»."""
    engine, depot = _editing(demo)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="person")
    engine.set_variable(depot, "الثمن", "مليونان", vtype="amount")

    gate = engine.evaluate(depot, lifecycle.APPROVED)
    assert gate.ok is False
    message = " | ".join(gate.reasons)
    assert "الثمن" in message
    assert "ليست رقمًا صالحًا" in message
    assert "not-a-number" not in message
    with pytest.raises(EngineError) as exc:
        engine.approve(depot, signer="local")
    assert "ليست رقمًا صالحًا" in str(exc.value)


def test_approval_gate_still_blocks_an_unfilled_draft(demo):
    engine, depot = _editing(demo)
    gate = engine.evaluate(depot, lifecycle.APPROVED)
    assert gate.ok is False
    assert any("غير معبّأة" in reason for reason in gate.reasons)


def test_drafts_ready_lists_only_complete_drafts(demo):
    """قائمة عمل المحرّر: مسوّدة اكتملت تُدرج، وناقصة لا تُدرج، والمعتمدة تخرج."""
    engine, depot = _editing(demo)
    assert engine.drafts_ready() == []

    for name, value, vtype in (("موضوع العقد", "بيع عقار محبوس", "text"),
                               ("الثمن", "٢٬٠٠٠٬٠٠٠٫٠٠", "amount"),
                               ("الطرف الأول", "أحمد الاختبار", "person")):
        engine.set_variable(depot, name, value, vtype=vtype)
    ready = engine.drafts_ready()
    assert [row["depot_id"] for row in ready] == [depot]
    assert "نسخة العمل" in ready[0]["headline"]

    engine.download_working_copy(depot)
    engine.approve(depot, signer="local")
    assert engine.drafts_ready() == [], "المعتمدة تخرج من قائمة المحرّر"
