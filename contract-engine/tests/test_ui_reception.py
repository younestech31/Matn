"""اختبار سلوكي لشاشة الاستقبال (Phase 1) — يبني النافذة بلا شاشة.

لا يفحص الشكل، بل السلوك: القائمة تعكس البيانات، الفلترة تُضيّق،
و«متابعة النواقص» تسرد ما ينقص الملف المحدَّد فعلًا.
"""
import os
import pathlib
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6", exc_type=ImportError)   # بيئة بلا واجهة: تخطٍّ معلن

from PySide6.QtWidgets import QApplication  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "apps" / "desktop"))

import main as ui  # noqa: E402


@pytest.fixture(autouse=True)
def no_blocking_dialogs(monkeypatch):
    """`msg()` يفتح QMessageBox.exec() فيتوقّف التشغيل بلا مستخدم — يُستبدل في الاختبار."""
    monkeypatch.setattr(ui, "msg", lambda *args, **kwargs: None)


@pytest.fixture(scope="module")
def app():
    instance = QApplication.instance() or QApplication([])
    yield instance


def _page(engine, app):
    window = ui.MainWindow(engine)
    page = window.deposits
    page.refresh()
    return window, page


def test_reception_lists_files_and_shows_missing_documents(engine, app):
    complete = engine.create_depot(party1="أحمد الأختبار", party2="سعاد بن عمر",
                                   type_label="بيع عقار", declared_value=1000)
    # الوثيقة تُعدّ موجودة فقط بمرفق فعلي ببصمة — لا بمجرد علامة
    for label in engine.missing_documents(complete):
        engine.attach_document(complete, label, "bid.pdf", b"%PDF-1.4 test")
    incomplete = engine.create_depot(party1="كريم حداد", party2="ليلى مرابط",
                                     type_label="بيع عقار", declared_value=500)

    window, page = _page(engine, app)
    try:
        assert page.tbl.rowCount() == 2
        # الناقص أولًا: أمين المكتب يرى ما يحتاج إجراءً قبل غيره
        assert page.tbl.item(0, 0).text() == str(engine.depot(incomplete)["ref_no"])
        page.tbl.setCurrentCell(0, 0)
        page.on_select()
        missing = engine.missing_documents(incomplete)
        assert missing
        assert page.attach_button.isEnabled()
        shown = " ".join(page.follow_box.itemAt(i).widget().text()
                         for i in range(page.follow_box.count()))
        for label in missing:
            assert label in shown
        # الملف المكتمل لا يعرض نواقص
        page.tbl.setCurrentCell(1, 0)
        page.on_select()
        assert "مكتمل" in page.follow_state.text()
        assert not page.attach_button.isEnabled() or page.follow_box.count() == 0
    finally:
        window.close()


def test_reception_search_and_missing_only_filter(engine, app):
    first = engine.create_depot(party1="أحمد الأختبار", party2="سعاد بن عمر",
                                type_label="بيع عقار")
    second = engine.create_depot(party1="كريم حداد", party2="ليلى مرابط",
                                 type_label="بيع عقار")
    window, page = _page(engine, app)
    try:
        page.search.setText("سعاد")
        page.refresh_table()
        assert page.tbl.rowCount() == 1
        assert page.tbl.item(0, 0).text() == str(engine.depot(first)["ref_no"])

        page.search.setText("")
        page.only_missing.setChecked(True)
        page.refresh_table()
        assert {page.tbl.item(r, 0).text() for r in range(page.tbl.rowCount())} == {
            str(engine.depot(first)["ref_no"]), str(engine.depot(second)["ref_no"])}

        page.only_missing.setChecked(False)
        page.state_combo.setCurrentText("DRAFTED")
        page.refresh_table()
        assert page.tbl.rowCount() == 0
    finally:
        window.close()


def test_followup_reminders_card_lists_due_files(engine, app):
    from datetime import date, timedelta
    from ce.service import DEFAULT_REMINDER_DAYS

    old = engine.create_depot(
        party1="طرف قديم", party2="طرف ثانٍ", type_label="بيع عقار",
        received_at=(date.today() - timedelta(days=DEFAULT_REMINDER_DAYS + 5)).isoformat())
    window, page = _page(engine, app)
    try:
        assert "مستحق" in page.reminders_state.text()
        shown = " ".join(page.reminders_box.itemAt(i).widget().text()
                         for i in range(page.reminders_box.count()))
        assert str(engine.depot(old)["ref_no"]) in shown
        # تسجيل متابعة يرفع التذكير من القائمة
        engine.log_followup(old, kind="call", outcome="promised")
        page.refresh_reminders()
        assert "لا تذكيرات مستحقة" in page.reminders_state.text()
    finally:
        window.close()


def test_followup_log_button_requires_a_selection_and_shows_history(engine, app):
    depot = engine.create_depot(party1="أحمد الأختبار", party2="سعاد بن عمر",
                                type_label="بيع عقار")
    window, page = _page(engine, app)
    try:
        page.tbl.setCurrentCell(0, 0)
        page.on_select()
        assert page.log_button.isEnabled()
        assert "لا متابعة مسجّلة" in page.follow_log.text()
        engine.log_followup(depot, kind="sms", outcome="sent", note="تذكير أول")
        page.refresh_table()
        page.tbl.setCurrentCell(0, 0)
        page.on_select()
        assert "آخر متابعة" in page.follow_log.text()
        assert "رسالة نصية" in page.follow_log.text()
    finally:
        window.close()


def test_settings_page_saves_the_stale_threshold(engine, app):
    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        page.refresh()
        assert page.stale_days.value() == engine.followup_settings()["stale_days"]
        page.stale_days.setValue(11)
        page.reminder_days.setValue(21)
        page.save_followup()
        policy = engine.followup_settings()
        assert policy["stale_days"] == 11 and policy["reminder_days"] == 21
        assert "11" in page.follow_state.text()
    finally:
        window.close()
