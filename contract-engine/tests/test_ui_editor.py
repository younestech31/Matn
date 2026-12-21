"""اختبار سلوكي لمحرّر المسوّدة (Phase 2) — بلا شاشة.

الفحص على السلوك لا على الشكل: جاهزية المسوّدة تظهر بالعربية، ولقطات النصّ
تُسرد وتُستعاد، وتعديلات المحرّر لا تُسقط بصمت عند التحديث أو تبديل الملف.
"""
import os
import pathlib
import sys
import time

import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6", exc_type=ImportError)

from PySide6.QtWidgets import QApplication  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "apps" / "desktop"))

import main as ui  # noqa: E402

DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.

# التزامات الأطراف
يلتزم الطرف الأول [الطرف الأول] بأداء المبلغ.
"""


@pytest.fixture(autouse=True)
def no_blocking_dialogs(monkeypatch):
    """حوارات الحجب (msg/ask) تُستبدل: بلا مستخدم أمام الشاشة."""
    monkeypatch.setattr(ui, "msg", lambda *args, **kwargs: None)
    monkeypatch.setattr(ui, "ask", lambda *args, **kwargs: True)


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


def _file_page(engine, app, demo):
    _, depot_id, _ = demo
    window = ui.MainWindow(engine)
    window.open_file(depot_id)
    return window, window.file_page


def _with_draft(engine, demo):
    _, depot_id, _ = demo
    engine.start_draft(depot_id, markdown=DRAFT)
    return depot_id


def test_readiness_speaks_arabic_and_names_the_empty_fields(engine, app, demo):
    _with_draft(engine, demo)
    window, page = _file_page(engine, app, demo)
    try:
        assert "تحتاج إكمالًا" in page.readiness_label.text()
        assert page.var_table.rowCount() == 3
        page.validate()
        # الحقول الفارغة تُلوَّن ويُشرح سببها للموظّف
        cell = page.var_table.item(0, 2)
        assert cell is not None
        assert "مطلوبة" in (cell.toolTip() or ""), "سبب الرفض غير معروض بالعربية"
        assert page.validation_label.text()
    finally:
        window.close()


def test_readiness_turns_green_when_every_field_is_filled(engine, app, demo):
    depot = _with_draft(engine, demo)
    engine.set_variable(depot, "موضوع العقد", "بيع عقار محبوس", vtype="text")
    engine.set_variable(depot, "الثمن", "٢٬٠٠٠٬٠٠٠٫٠٠", vtype="amount")
    engine.set_variable(depot, "الطرف الأول", "أحمد الاختبار", vtype="person")
    window, page = _file_page(engine, app, demo)
    try:
        page.refresh()
        assert page.readiness_label.text().startswith("✓")
        page.validate()
        assert "سليمة" in page.validation_label.text()
    finally:
        window.close()


def test_unsaved_edits_survive_a_refresh_and_are_flagged(engine, app, demo):
    depot = _with_draft(engine, demo)
    window, page = _file_page(engine, app, demo)
    try:
        page.editor.setPlainText(DRAFT + "\n# بند لم يُحفظ\nنصّ.\n")
        assert "غير محفوظة" in page.dirty_label.text()
        page.refresh()
        assert "بند لم يُحفظ" in page.editor.toPlainText(), "التحديث أسقط تعديلًا غير محفوظ"
        assert "غير محفوظة" in page.dirty_label.text()

        page.save_draft()
        assert "محفوظ" in page.dirty_label.text()
        assert "بند لم يُحفظ" in engine.brouillon_view(depot)["draft"]["markdown"]
    finally:
        window.close()


def test_snapshot_card_lists_saves_and_restores_one(engine, app, demo):
    depot = _with_draft(engine, demo)
    engine.save_draft(depot, DRAFT + "\n# بند ثانٍ\nنصّ.\n", reason="إضافة بند")

    window, page = _file_page(engine, app, demo)
    try:
        page.refresh_snapshots()
        assert page.snap_table.rowCount() == 2
        # الأحدث أولًا: السبب المعلن يظهر في العمود الثالث
        assert page.snap_table.item(0, 2).text() == "إضافة بند"

        page.snap_table.setCurrentCell(1, 0)        # اللقطة 1 = نصّ البداية
        assert page.snap_table.item(1, 0).text() == "1"
        page.restore_snapshot()

        assert engine.brouillon_view(depot)["draft"]["markdown"] == DRAFT
        page.refresh_snapshots()
        assert page.snap_table.rowCount() == 3, "الاستعادة تُضيف لقطة ولا تمحو سجلًا"
        assert page.snap_table.item(0, 2).text() == "استعادة الإصدار 1"
    finally:
        window.close()


def test_dashboard_shows_a_ready_drafts_tile(engine, app, demo):
    depot = _with_draft(engine, demo)
    window = ui.MainWindow(engine)
    try:
        page = window.dashboard
        page.refresh()
        labels = []
        for i in range(page.kpis.count()):
            widget = page.kpis.itemAt(i).widget()
            if widget is not None and hasattr(widget, "label"):
                labels.append((widget.label.text(), widget.value.text()))
        assert ("مسوّدات جاهزة", "0") in labels

        for name, value, vtype in (("موضوع العقد", "بيع عقار محبوس", "text"),
                                   ("الثمن", "1200", "amount"),
                                   ("الطرف الأول", "أحمد الاختبار", "person")):
            engine.set_variable(depot, name, value, vtype=vtype)
        page.refresh()
        labels = [(page.kpis.itemAt(i).widget().label.text(),
                   page.kpis.itemAt(i).widget().value.text())
                  for i in range(page.kpis.count())]
        assert ("مسوّدات جاهزة", "1") in labels, "اللوحة لا تُظهر عمل المحرّر المنتظر"
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# طابور المراجعة (المرحلة الثالثة) — الشاشة
# --------------------------------------------------------------------------- #
REVIEW_DRAFT = """# موضوع العقد
بيع العقار [موضوع العقد] بثمن [الثمن] دج.
"""


def _submitted(engine, demo):
    _, depot_id, _ = demo
    engine.start_draft(depot_id, markdown=REVIEW_DRAFT)
    for name, value, vtype in (("موضوع العقد", "بيع عقار محبوس", "text"),
                               ("الثمن", "1200", "amount")):
        engine.set_variable(depot_id, name, value, vtype=vtype)
    engine.download_working_copy(depot_id)
    return depot_id


def test_review_queue_lists_what_waits_and_enables_approval(engine, app, demo):
    depot = _submitted(engine, demo)
    window = ui.MainWindow(engine)
    try:
        page = window.review_page
        page.refresh()
        assert page.tbl.rowCount() == 1
        assert page.tbl.item(0, 5).text().startswith("جاهز للاعتماد")
        assert "1 ملفًا قيد التحرير" in page.state.text()

        page.tbl.setCurrentCell(0, 0)
        page.on_select()
        assert page.approve_button.isEnabled()
        # بطاقة الفحوص تشرح ما فُحص فعلًا
        assert page.checks.rowCount() >= 4
        assert {page.checks.item(r, 0).text() for r in range(page.checks.rowCount())} >= {
            "المتغيرات", "تصيير القالب", "نسخة العمل", "وثائق الملف", "الإصدار"}

        page.approve()
        assert engine.depot(depot)["state"] == "APPROVED"
        page.refresh()
        assert page.tbl.rowCount() == 0
    finally:
        window.close()


def test_review_screen_refuses_approval_and_explains(monkeypatch, engine, app, demo):
    _, depot_id, _ = demo
    engine.start_draft(depot_id, markdown="نصّ قبل أول بند.\n\n" + REVIEW_DRAFT)
    for name, value, vtype in (("موضوع العقد", "بيع", "text"), ("الثمن", "1", "amount")):
        engine.set_variable(depot_id, name, value, vtype=vtype)
    engine.download_working_copy(depot_id)

    seen = []
    monkeypatch.setattr(ui, "msg", lambda parent, text, level="info": seen.append(text))
    monkeypatch.setattr(ui, "ask", lambda *a, **k: True)
    window = ui.MainWindow(engine)
    try:
        page = window.review_page
        page.refresh()
        assert "بانتظار:" in page.tbl.item(0, 5).text()
        page.tbl.setCurrentCell(0, 0)
        page.on_select()
        assert page.approve_button.isEnabled() is False, "زر الاعتماد يجب أن يُعطَّل"
    finally:
        window.close()


def test_review_screen_downloads_working_copy_and_enables_approve(monkeypatch, engine, app, demo):
    _, depot, _ = demo
    engine.start_draft(depot, markdown=REVIEW_DRAFT)
    for name, value, vtype in (("موضوع العقد", "بيع عقار محبوس", "text"),
                               ("الثمن", "1200", "amount")):
        engine.set_variable(depot, name, value, vtype=vtype)
    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    window = ui.MainWindow(engine)
    try:
        page = window.review_page
        page.refresh()
        page.tbl.setCurrentCell(0, 0)
        page.on_select()
        assert page.approve_button.isEnabled() is False
        page.download_working_copy()
        assert engine.working_copy_status(depot)["up_to_date"] is True
        assert page.approve_button.isEnabled() is True
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# تبويب «المسار» (المرحلتان الرابعة والخامسة) — الشاشة
# --------------------------------------------------------------------------- #
def test_timeline_tab_shows_the_history_and_what_remains(engine, app, demo):
    depot = _submitted(engine, demo)
    window = ui.MainWindow(engine)
    try:
        page = window.file_page
        window.open_file(depot)
        page.refresh()
        assert page.timeline_tbl.rowCount() >= 3
        labels = {page.timeline_tbl.item(r, 2).text()
                  for r in range(page.timeline_tbl.rowCount())}
        assert any("انتقال الحالة" in label for label in labels)
        assert "الخطوة التالية" in page.timeline_state.text()
        assert "سلسلة التدقيق سليمة" in page.timeline_state.text()
        assert page.timeline_remaining.text().startswith("ما بقي")
    finally:
        window.close()


def test_timeline_tab_updates_after_approval(engine, app, demo):
    depot = _submitted(engine, demo)
    window = ui.MainWindow(engine)
    try:
        page = window.file_page
        window.open_file(depot)
        engine.approve(depot, signer="local")
        page.refresh()
        labels = [page.timeline_tbl.item(r, 2).text()
                  for r in range(page.timeline_tbl.rowCount())]
        assert any("اعتماد الإصدار" in label for label in labels), labels
        assert "النسخة الموقّعة مقفولة" in page.timeline_state.text()
        assert "الخطوة التالية" in page.timeline_state.text()
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# تغيير عبارة المرور + وصل التسليم (الشاشة)
# --------------------------------------------------------------------------- #
def test_settings_can_rotate_the_passphrase(engine, app, tmp_path):
    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        engine.setup_encryption("عبارة-قديمة-قوية-111")
        page.enc_pass.setText("عبارة-قديمة-قوية-111")
        page.new_pass.setText("عبارة-جديدة-أقوى-222")
        page.rotate_passphrase()
        assert page.rotate_state.text().startswith("✓")
        assert page.new_pass.text() == "", "الحقل يجب أن يُفرَّغ بعد التغيير"

        # العبارة القديمة لم تعد تفتح
        engine.lock_encryption()
        seen = []
        original_msg = ui.msg
        try:
            ui.msg = lambda parent, text, level="info": seen.append(text)
            page.enc_pass.setText("عبارة-قديمة-قوية-111")
            page.unlock_crypto()
        finally:
            ui.msg = original_msg
        assert any("FAIL" in s or "خطأ" in s or "غير صحيحة" in s or "تلاعب" in s
                   for s in seen), seen
    finally:
        window.close()


def test_settings_refuses_a_short_new_passphrase(monkeypatch, engine, app):
    seen = []
    monkeypatch.setattr(ui, "msg", lambda parent, text, level="info": seen.append(text))
    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        engine.setup_encryption("عبارة-قديمة-قوية-111")
        page.enc_pass.setText("عبارة-قديمة-قوية-111")
        page.new_pass.setText("123")
        page.rotate_passphrase()
        assert page.rotate_state.text().startswith("✗")
        assert seen and "قصيرة" in seen[0]
    finally:
        window.close()


def test_file_page_emits_a_delivery_receipt(monkeypatch, engine, app, demo, tmp_path):
    depot = _submitted(engine, demo)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة العقارية — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة العقارية — وهران")
    engine.deliver(depot, "أصل العقد", "الطرف الأول", ref_no="W-1")

    target = tmp_path / "wasl.docx"
    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    monkeypatch.setattr(ui.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(target), "Word (*.docx)")))
    window = ui.MainWindow(engine)
    try:
        page = window.file_page
        window.open_file(depot)
        page.do_receipt()
        assert target.exists() and target.read_bytes()[:2] == b"PK"
        assert "وصل التسليم" in page.receipt_state.text()
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# فحص الصحة في الشاشة (المصدر نفسه الذي يستهلكه سطر الأوامر)
# --------------------------------------------------------------------------- #
def test_library_page_runs_the_health_check(engine, app):
    window = ui.MainWindow(engine)
    try:
        page = window.library_page
        page.run_health()
        names = {page.health_table.item(r, 0).text()
                 for r in range(page.health_table.rowCount())}
        assert names >= {"سلسلة التدقيق", "سلسلة الترقيم", "مرفقات الملفات",
                         "حزم الأرشيف", "التشفير", "هوية المكتب"}
        # قاعدة غير مشفّرة: الحكم مخالف ويُقال صراحةً
        assert page.health_label.text().startswith("✗")
        assert "التشفير" in page.health_label.text()
    finally:
        window.close()


def test_library_health_turns_green_once_the_vault_is_configured(engine, app):
    engine.save_office_identity({"name_ar": "مكتب الاختبار", "addr_ar": "عنوان",
                                 "wilaya": "وهران"})
    window = ui.MainWindow(engine)
    try:
        engine.setup_encryption("عبارة-مرور-قوية-999")
        page = window.library_page
        page.run_health()
        assert page.health_label.text().startswith("✓"), page.health_label.text()
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# النسخ الاحتياطي من الشاشة (لم يكن متاحًا إطلاقًا)
# --------------------------------------------------------------------------- #
def test_settings_takes_a_backup_and_shows_its_digest(monkeypatch, engine, app, tmp_path):
    engine.seed_demo()
    target = tmp_path / "snap.zip"
    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    monkeypatch.setattr(ui.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(target), "نسخة")))
    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        page.do_backup()
        assert target.exists() and target.stat().st_size > 0
        assert page.backup_state.text().startswith("✓")
        assert "بايت" in page.backup_state.text()
    finally:
        window.close()


def test_settings_restores_a_backup_into_a_chosen_folder(monkeypatch, engine, app, tmp_path):
    engine.seed_demo()
    source = tmp_path / "snap.zip"
    engine.backup(source, dest_is_zip=True)
    restored = tmp_path / "restored"
    restored.mkdir()

    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    monkeypatch.setattr(ui.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(source), "نسخة")))
    monkeypatch.setattr(ui.QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *a, **k: str(restored)))
    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        page.do_restore()
        assert (restored / "engine.db").exists()
        assert page.backup_state.text().startswith("✓")
        assert "كل البصمات مطابقة" in page.backup_state.text()
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# القفل عند الترك في الشاشة
# --------------------------------------------------------------------------- #
def test_window_locks_the_vault_after_the_idle_limit(monkeypatch, engine, app):
    seen = []
    monkeypatch.setattr(ui, "msg", lambda parent, text, level="info": seen.append(text))
    engine.setup_encryption("عبارة-ترك-قوية-321")
    engine.set_idle_lock_minutes(5)
    window = ui.MainWindow(engine)
    try:
        window.note_activity()
        assert window.check_idle_lock() is False, "لا قفل مباشرة بعد نشاط"
        window._last_activity = time.monotonic() - 6 * 60      # ست دقائق ترك
        assert window.check_idle_lock() is True
        assert engine.locked is True
        assert seen and "قُفلت الخزنة" in seen[0]
        assert window.check_idle_lock() is False, "لا قفل مكرّر"
    finally:
        window.close()


def test_idle_lock_is_off_when_the_office_has_not_set_it(engine, app):
    engine.setup_encryption("عبارة-ترك-قوية-654")
    engine.set_idle_lock_minutes(0)
    window = ui.MainWindow(engine)
    try:
        window._last_activity = time.monotonic() - 24 * 3600
        assert window.check_idle_lock() is False
        assert engine.locked is False
    finally:
        window.close()


def test_settings_saves_the_idle_limit(engine, app):
    engine.setup_encryption("عبارة-ترك-قوية-987")
    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        page.refresh()
        assert page.idle_minutes.value() == 15
        page.idle_minutes.setValue(20)
        page.save_idle_lock()
        assert engine.idle_lock_minutes() == 20
        assert "20" in page.idle_state.text()
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# طبعات الوصل وفحص الحزمة من الشاشة
# --------------------------------------------------------------------------- #
def test_receipt_button_reports_a_reprint(monkeypatch, engine, app, demo, tmp_path):
    depot = _submitted(engine, demo)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")
    engine.deliver(depot, "أصل العقد", "الطرف الأول")

    calls = {"n": 0}

    def fake_save(*args, **kwargs):
        calls["n"] += 1
        return (str(tmp_path / f"wasl{calls['n']}.docx"), "Word (*.docx)")

    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    monkeypatch.setattr(ui.QFileDialog, "getSaveFileName", staticmethod(fake_save))
    window = ui.MainWindow(engine)
    try:
        page = window.file_page
        window.open_file(depot)
        page.do_receipt()
        assert "الأصل" in page.receipt_state.text()
        page.do_receipt()
        assert "نسخة معادة 2" in page.receipt_state.text()
    finally:
        window.close()


def test_file_page_verifies_its_own_archive(monkeypatch, engine, app, demo):
    depot = _submitted(engine, demo)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")
    engine.deliver(depot, "أصل العقد", "الطرف الأول")
    package = engine.archive_package(depot)

    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    window = ui.MainWindow(engine)
    try:
        page = window.file_page
        window.open_file(depot)
        page.verify_archive()
        assert "سليمة" in page.archive_verify_label.text()
        assert package["folder"] in page.archive_verify_label.text()

        acte = engine.actes.by_depot(depot)
        victim = engine.archives.for_acte(acte["id"])[0]["rel_path"]
        (engine.vault.root / victim).write_bytes(b"tampered")
        page.verify_archive()
        assert page.archive_verify_label.text().startswith("✗")
    finally:
        window.close()


def test_receipt_dialog_cancel_does_not_burn_a_print_number(monkeypatch, engine, app, demo):
    depot = _submitted(engine, demo)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")

    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    monkeypatch.setattr(ui.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: ("", "")))
    window = ui.MainWindow(engine)
    try:
        window.open_file(depot)
        window.file_page.do_receipt()
        assert engine.receipt_history(depot, delivery) == []
    finally:
        window.close()


def test_receipt_in_pdf_from_the_screen(monkeypatch, engine, app, demo, tmp_path):
    depot = _submitted(engine, demo)
    engine.approve(depot, signer="local")
    engine.index_acte(depot, act_date="2026-03-04")
    engine.record_registration(depot, "REG-1", "2026-03-10", "المحافظة — وهران")
    engine.record_publication(depot, "PUB-1", "2026-03-20", "المحافظة — وهران")
    delivery = engine.deliver(depot, "أصل العقد", "الطرف الأول")
    target = tmp_path / "wasl.pdf"

    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    monkeypatch.setattr(ui.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(target), "PDF (*.pdf)")))
    window = ui.MainWindow(engine)
    try:
        window.open_file(depot)
        window.file_page.do_receipt()
        assert target.read_bytes()[:5] == b"%PDF-"
        assert "الأصل" in window.file_page.receipt_state.text()
        assert len(engine.receipt_history(depot, delivery)) == 1
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# معالج الإعداد الأول
# --------------------------------------------------------------------------- #
def test_first_run_wizard_saves_the_office_identity(tmp_path, app):
    from ce.service import Engine

    engine = Engine(data_dir=tmp_path / "fresh",
                    source_dir=pathlib.Path(ui.__file__).resolve().parents[2]
                    / "assets" / "templates" / "source")
    engine.install_library()
    wizard = ui.FirstRunWizard(engine)
    try:
        for key, value in {"name_ar": "مكتب التوثيق — وهران",
                           "addr_ar": "5 شارع المقاومة، وهران",
                           "wilaya": "وهران", "tel": "041 00 00 00",
                           "mail": "etude@example.dz"}.items():
            wizard.edits[key].setText(value)
        wizard.save()
        status = engine.identity_status()
        assert status["complete"] is True
        assert status["name_ar"] == "مكتب التوثيق — وهران"
        assert "محفوظة" in wizard.status_label.text()
    finally:
        wizard.close()


def test_first_run_wizard_refuses_an_incomplete_identity(tmp_path, app, monkeypatch):
    from ce.service import Engine

    monkeypatch.setattr(ui, "msg", lambda *a, **k: None)
    engine = Engine(data_dir=tmp_path / "fresh2",
                    source_dir=pathlib.Path(ui.__file__).resolve().parents[2]
                    / "assets" / "templates" / "source")
    engine.install_library()
    wizard = ui.FirstRunWizard(engine)
    try:
        wizard.edits["name_ar"].setText("مكتب بلا عنوان")
        wizard.save()
        assert "العنوان" in wizard.status_label.text()
        assert engine.identity_status()["complete"] is False
    finally:
        wizard.close()


def test_settings_card_uses_the_same_validation(monkeypatch, engine, app):
    """بطاقة الإعدادات ليست طريقًا خلفيًا: بريد خاطئ يُرفض هناك أيضًا."""
    seen = []
    monkeypatch.setattr(ui, "msg", lambda parent, text, level="info": seen.append(text))
    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        page.refresh()
        page.fields["name_ar"].setText("مكتب الاختبار")
        page.fields["addr_ar"].setText("عنوان")
        page.fields["wilaya"].setText("وهران")
        page.fields["mail"].setText("bad-mail")
        page.save_office()
        assert seen and "البريد" in seen[-1]
        assert engine.office.get_office()["mail"] != "bad-mail"
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# حدود النظام وجرد البيانات الشخصية في الشاشة
# --------------------------------------------------------------------------- #
def test_settings_shows_the_declared_limits(engine, app):
    from ce import limits

    window = ui.MainWindow(engine)
    try:
        page = window.settings_page
        page.refresh()
        assert page.limits_table.rowCount() == limits.summary()["total"]
        titles = {page.limits_table.item(r, 0).text() for r in range(page.limits_table.rowCount())}
        assert "التوقيع الإلكتروني والبصمة البيومترية" in titles
        statuses = {page.limits_table.item(r, 1).text()
                    for r in range(page.limits_table.rowCount())}
        assert any(text.startswith("✗") for text in statuses), statuses
        assert "بندًا معلنًا" in page.limits_label.text()
    finally:
        window.close()


def test_library_shows_the_pii_inventory_and_catches_a_leak(engine, app):
    engine.setup_encryption("عبارة-جرد-قوية-555")
    window = ui.MainWindow(engine)
    try:
        page = window.library_page
        page.run_pii_inventory()
        assert page.pii_label.text().startswith("✓")
        assert "فُحص" in page.pii_label.text()

        engine.db.conn.execute(
            "INSERT INTO audit_log (at, actor, action, entity, entity_id, req_ref,"
            " detail, prev_hash, entry_hash) VALUES ('2026-01-01','local','x','', '',"
            " '', 'اسم-صريح-9999', '', '')")
        engine.db.conn.commit()
        page.run_pii_inventory()
        assert page.pii_label.text().startswith("✗")
        assert "audit_log.detail" in page.pii_detail.text()
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# ملخص الملف داخل تبويب الوثائق
# --------------------------------------------------------------------------- #
def test_file_page_summarises_the_case_without_leaving_the_tab(engine, app, demo):
    depot = _submitted(engine, demo)
    window = ui.MainWindow(engine)
    try:
        window.open_file(depot)
        page = window.file_page
        view = engine.depot_view(depot)
        have = sum(1 for doc in view["documents"] if doc.get("received"))
        assert f"{have}/{len(view['documents'])}" in page.summary_docs.text()
        assert "القيمة المعلنة" in page.summary_value.text()
        assert page.summary_table.rowCount() >= 1, "آخر الحركات لا تُعرض"
        assert "آخر حركة" in page.summary_last.text()
        assert "الخطوة التالية" in page.summary_hint.text()
    finally:
        window.close()


def test_the_summary_follows_a_new_movement(engine, app, demo):
    depot = _submitted(engine, demo)
    window = ui.MainWindow(engine)
    try:
        window.open_file(depot)
        page = window.file_page
        before = page.summary_table.item(0, 1).text()
        engine.approve(depot, signer="local")     # حركة جديدة تُسجَّل في السجل
        page.refresh()
        assert page.summary_table.rowCount() == 5      # أحدث خمس حركات
        assert page.summary_table.item(0, 1).text() != before
        assert "اعتماد" in page.summary_table.item(0, 1).text()
    finally:
        window.close()


# --------------------------------------------------------------------------- #
# شريط «ما العمل الآن» في لوحة القيادة
# --------------------------------------------------------------------------- #
def test_dashboard_strip_lists_the_next_action(engine, app, demo):
    depot = _submitted(engine, demo)          # مسوّدة مع نسخة عمل تنتظر الاعتماد
    window = ui.MainWindow(engine)
    try:
        page = window.dashboard
        page.refresh()
        assert page.today_table.rowCount() >= 1
        actions = [page.today_table.item(r, 2).text()
                   for r in range(page.today_table.rowCount())]
        assert any("اعتماد" in text for text in actions), actions
        assert "عملًا معلّقًا" in page.today_label.text()
        assert page._today_ids[0] == depot
    finally:
        window.close()


def test_the_strip_opens_the_selected_file(engine, app, demo):
    depot = _submitted(engine, demo)
    window = ui.MainWindow(engine)
    try:
        page = window.dashboard
        page.refresh()
        page.today_table.setCurrentCell(0, 0)
        page.open_selected()
        assert window.file_page.depot_id == depot
    finally:
        window.close()


def test_the_strip_says_so_when_nothing_is_waiting(engine, app):
    window = ui.MainWindow(engine)
    try:
        page = window.dashboard
        page.refresh()
        assert page.today_table.rowCount() == 0
        assert page.today_label.text().startswith("✓")
    finally:
        window.close()
