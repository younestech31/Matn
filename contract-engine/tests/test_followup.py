"""متابعة النواقص: سياسة قابلة للضبط، سجل إضافة-فقط، وتذكيرات مستحقة.

المرحلة الأولى من خطة المنتج: «لا يضيع عقد». الملف الناقص يحتاج إجراءً موثّقًا
(من اتصل، متى، وبماذا وعد)، والمكتب يحتاج حدًّا يضبطه هو لا رقمًا مثبتًا في الكود.
"""
from __future__ import annotations

import pathlib
import sqlite3
from datetime import date, timedelta

import pytest

from ce.service import DEFAULT_REMINDER_DAYS, DEFAULT_STALE_DAYS, Engine, EngineError


def _engine(tmp_path) -> Engine:
    return Engine(data_dir=tmp_path / "data")


def _depot(engine, days_ago: int, party1: str = "سعاد بن عمر") -> int:
    received = (date.today() - timedelta(days=days_ago)).isoformat()
    return engine.create_depot(party1=party1, party2="كريم حداد",
                               type_label="بيع عقار", received_at=received)


# --------------------------------------------------------------------------- #
# السياسة
# --------------------------------------------------------------------------- #
def test_followup_policy_has_documented_defaults(tmp_path):
    engine = _engine(tmp_path)
    policy = engine.followup_settings()
    assert policy["stale_days"] == DEFAULT_STALE_DAYS
    assert policy["reminder_days"] == DEFAULT_REMINDER_DAYS
    assert policy["channel"]


def test_stale_threshold_is_configurable_and_changes_the_desk(tmp_path):
    engine = _engine(tmp_path)
    _depot(engine, days_ago=4)
    assert engine.reception_overview()["stale"] == 1        # افتراضي 3

    engine.set_followup_settings(stale_days=10)
    assert engine.reception_overview()["stale"] == 0
    assert engine.reception_overview()["stale_days"] == 10

    engine.set_followup_settings(stale_days=2)
    assert engine.reception_overview()["stale"] == 1


@pytest.mark.parametrize("bad", [0, -3, 366, 10_000])
def test_out_of_range_thresholds_are_refused(tmp_path, bad):
    engine = _engine(tmp_path)
    with pytest.raises(EngineError):
        engine.set_followup_settings(stale_days=bad)
    with pytest.raises(EngineError):
        engine.set_followup_settings(reminder_days=bad)


def test_policy_change_is_audited(tmp_path):
    engine = _engine(tmp_path)
    engine.set_followup_settings(stale_days=5, reminder_days=9, channel="هاتف المكتب")
    entry = [row for row in engine.audit_entries() if row["action"] == "followup.settings"]
    assert entry, "تغيير السياسة لم يُدوَّن"
    assert "stale=5" in entry[-1]["detail"]


# --------------------------------------------------------------------------- #
# السجل
# --------------------------------------------------------------------------- #
def test_log_followup_records_who_what_and_when(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=20)
    engine.log_followup(depot, kind="call", contact="سعاد", outcome="no_answer",
                        note="الهاتف مغلق", next_action_at=(date.today()).isoformat())
    history = engine.followup_history(depot)
    assert len(history) == 1
    row = history[0]
    assert row["kind"] == "call" and row["outcome"] == "no_answer"
    assert row["missing_count"] == len(engine.missing_documents(depot))
    assert row["created_at"]
    assert engine.last_followup(depot)["id"] == row["id"]


def test_followup_history_is_append_only(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=9)
    engine.log_followup(depot, kind="call", outcome="answered")
    engine.log_followup(depot, kind="sms", outcome="sent", note="تذكير ثانٍ")
    assert [row["kind"] for row in engine.followup_history(depot)] == ["call", "sms"]
    assert len([r for r in engine.audit_entries() if r["action"] == "followup.log"]) == 2


@pytest.mark.parametrize("payload", [
    {"kind": "telegram"},
    {"kind": "call", "outcome": "maybe"},
    {"kind": "call", "next_action_at": "2026-13-45"},
])
def test_invalid_followup_payloads_are_refused(tmp_path, payload):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=5)
    with pytest.raises(EngineError):
        engine.log_followup(depot, **payload)
    assert engine.followup_history(depot) == []


def test_followup_on_unknown_depot_is_refused(tmp_path):
    engine = _engine(tmp_path)
    with pytest.raises(EngineError):
        engine.log_followup(999, kind="call")


# --------------------------------------------------------------------------- #
# التذكيرات
# --------------------------------------------------------------------------- #
def test_reminder_is_due_when_no_contact_after_the_grace_period(tmp_path):
    engine = _engine(tmp_path)
    fresh = _depot(engine, days_ago=1, party1="طرف جديد")
    old = _depot(engine, days_ago=DEFAULT_REMINDER_DAYS + 2, party1="طرف قديم")
    due = engine.reminders()
    refs = {row["depot_id"] for row in due["due"]}
    assert refs == {old}, "ملف حديث لا يُطالب به بعد، وملف قديم بلا متابعة يُطالب"
    assert due["never_contacted"] == 1
    assert fresh not in refs


def test_logged_contact_clears_the_reminder(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=DEFAULT_REMINDER_DAYS + 5)
    assert engine.reminders()["count"] == 1
    engine.log_followup(depot, kind="call", outcome="promised")
    assert engine.reminders()["count"] == 0


def test_reminder_returns_after_the_configured_interval(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=30)
    engine.log_followup(depot, kind="call", outcome="no_answer")
    assert engine.reminders()["count"] == 0

    engine.set_followup_settings(reminder_days=1)
    later = (date.today() + timedelta(days=2)).isoformat()
    due = engine.reminders(as_of=later)
    assert due["count"] == 1
    assert "مضى" in due["due"][0]["reasons"][0]


def test_promised_follow_up_date_raises_the_reminder_immediately(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=2)
    due_date = (date.today() + timedelta(days=3)).isoformat()
    engine.log_followup(depot, kind="call", outcome="promised", next_action_at=due_date)
    assert engine.reminders()["count"] == 0, "الموعد المستقبلي لا يُطالب به اليوم"

    future = (date.today() + timedelta(days=4)).isoformat()
    due = engine.reminders(as_of=future)
    assert due["count"] == 1
    assert due["due"][0]["due_at"] == due_date


def test_complete_file_never_appears_in_reminders(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=60)
    for label in engine.missing_documents(depot):
        engine.attach_document(depot, label, "doc.pdf", b"%PDF-1.4 test")
    assert engine.missing_documents(depot) == []
    assert engine.reminders()["count"] == 0


def test_reminders_are_ordered_by_pressure(tmp_path):
    engine = _engine(tmp_path)
    small = engine.create_depot(party1="قليل النواقص", party2="ب", type_label="بيع عقار",
                                received_at=(date.today() - timedelta(days=40)).isoformat())
    # «قليل النواقص»: يُرفق كل النواقص إلا واحدة
    missing = engine.missing_documents(small)
    for label in missing[1:]:
        engine.attach_document(small, label, "doc.pdf", b"%PDF-1.4 test")
    big = _depot(engine, days_ago=40, party1="كثير النواقص")
    assert engine.reminders()["count"] == 2
    first = engine.reminders()["due"][0]
    assert first["depot_id"] == big, "الأكثر نواقصًا يتصدّر"
    assert first["missing_count"] > len(engine.missing_documents(small))


def test_reception_overview_carries_last_followup(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=12)
    engine.log_followup(depot, kind="visit", outcome="answered", note="زار المكتب")
    row = next(r for r in engine.reception_overview()["waiting"] if r["depot_id"] == depot)
    assert row["last_followup"]["outcome"] == "answered"


# --------------------------------------------------------------------------- #
# الترحيل
# --------------------------------------------------------------------------- #
def test_followup_table_exists_with_expected_columns(tmp_path):
    engine = _engine(tmp_path)
    columns = {row[1] for row in engine.db.conn.execute(
        "PRAGMA table_info(depot_followup)").fetchall()}
    assert {"depot_id", "kind", "outcome", "next_action_at", "missing_count",
            "actor", "created_at"} <= columns


def test_followup_rows_survive_reopen(tmp_path):
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=11)
    engine.log_followup(depot, kind="letter", outcome="sent", note="إشعار مكتوب")
    engine.close()

    reopened = Engine(data_dir=tmp_path / "data")
    history = reopened.followup_history(depot)
    assert len(history) == 1 and history[0]["note"] == "إشعار مكتوب"


def test_followup_cannot_be_cascade_orphaned(tmp_path):
    """حذف الملف يحذف سجله معه — لا سجل معلّق بلا ملف."""
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=6)
    engine.log_followup(depot, kind="call")
    with pytest.raises(sqlite3.IntegrityError):
        engine.db.conn.execute("INSERT INTO depot_followup (depot_id, created_at) "
                               "VALUES (9999, '2026-01-01')")
    engine.db.conn.execute("DELETE FROM depot WHERE id = ?", (depot,))
    assert engine.db.conn.execute("SELECT COUNT(*) FROM depot_followup WHERE depot_id = ?", (depot,)).fetchone()[0] == 0


def test_today_hook_pins_the_document_context(tmp_path, monkeypatch):
    """`CE_TODAY` يثبّت تاريخ سياق المستندات — «golden» لا يتغيّر عند منتصف الليل."""
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=3)

    monkeypatch.setenv("CE_TODAY", "2026-03-04")
    fixed = engine.build_context(depot).values["today_date"]
    monkeypatch.setenv("CE_TODAY", "2027-01-09")
    moved = engine.build_context(depot).values["today_date"]

    assert fixed == "2026/03/04"
    assert moved == "2027/01/09"
    monkeypatch.delenv("CE_TODAY")
    assert engine.today() == date.today()


# --------------------------------------------------------------------------- #
# واجهة سطر الأوامر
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


def test_cli_logs_and_lists_followups(tmp_path):
    import json

    code, out = _cli(tmp_path, "demo")
    assert code == 0
    code, out = _cli(tmp_path, "followup", "1", "--kind", "call", "--outcome", "no_answer",
                     "--contact", "الطرف الأول", "--note", "لا رد")
    assert code == 0 and "سُجّلت المتابعة" in out
    payload = json.loads(out[out.index("{"):])
    assert payload["history"][0]["outcome"] == "no_answer"
    assert payload["history"][0]["contact"] == "الطرف الأول"


def test_cli_sets_policy_and_reports_reminders(tmp_path):
    import json

    _cli(tmp_path, "demo")
    code, out = _cli(tmp_path, "followup", "--policy", "5", "12")
    assert code == 0
    assert json.loads(out)["stale_days"] == 5
    code, out = _cli(tmp_path, "reminders", "--as-of", "2026-12-19")
    assert code == 0
    payload = json.loads(out)
    assert payload["policy"]["reminder_days"] == 12
    assert payload["as_of"] == "2026-12-19"


def test_cli_refuses_invalid_policy(tmp_path):
    _cli(tmp_path, "demo")
    code, out = _cli(tmp_path, "followup", "--policy", "0", "12")
    assert code == 2, "سياسة غير صالحة يجب أن تفشل برمز خطأ"
    assert "حدّ التأخر" in out


def test_followup_contact_and_note_are_encrypted_like_any_pii(tmp_path):
    """«الجهة المتَّصَل بها» و«الملاحظة» بيانات شخصية: تُشفَّر ولا تظهر في الملف."""
    engine = _engine(tmp_path)
    engine.setup_encryption("عبارة-مرور-قوية-123")
    depot = _depot(engine, days_ago=8)
    engine.log_followup(depot, kind="call", contact="سعاد بن عمر",
                        note="رقم الهاتف 0555000111")

    assert engine.db.plaintext_pii()["locations"] == [], "قيمة PII صريحة في ملف القاعدة"
    raw = pathlib.Path(engine.db.path).read_bytes()
    wal = pathlib.Path(str(engine.db.path) + "-wal")
    if wal.exists():
        raw += wal.read_bytes()
    for literal in ("سعاد بن عمر".encode("utf-8"), b"0555000111"):
        assert literal not in raw, "نص المتابعة مخزَّن بلا تشفير"
    # ويُقرأ صحيحًا بعد فكّ التشفير
    assert engine.followup_history(depot)[0]["note"] == "رقم الهاتف 0555000111"


def test_followup_rows_written_before_encryption_are_migrated(tmp_path):
    """صفوف المتابعة القديمة تُشفَّر عند تفعيل الخزنة مثل أي عمود PII."""
    engine = _engine(tmp_path)
    depot = _depot(engine, days_ago=14)
    engine.log_followup(depot, kind="visit", contact="كريم حداد", note="زيارة للمكتب")

    engine.setup_encryption("عبارة-مرور-قوية-456")
    assert engine.db.plaintext_pii()["locations"] == [], "بقيت قيمة متابعة غير مشفّرة بعد الترحيل"
    assert engine.followup_history(depot)[0]["contact"] == "كريم حداد"
