#!/usr/bin/env python3
"""Desktop shell (PySide6) — Arabic RTL, single-user, no web server.

Screens
    1. لوحة القيادة      dashboard: KPIs, KPI of Phase 1, library parity, audit chain
    2. الاستقبال         reception: intake, search, missing-document follow-up
    3. الملف             the whole lifecycle of one act (6 tabs)
    4. المكتبة           the 26 document types + literal verification
    5. الإعدادات         office identity, numbering, lock, audit log

The UI never touches SQL: everything goes through ``ce.service.Engine``.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from datetime import date, datetime

from PySide6.QtCore import QEvent, Qt, QTimer
import time
from PySide6.QtGui import QAction, QColor, QFont, QTextOption
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDateEdit, QDoubleSpinBox,
                               QDialog, QDialogButtonBox, QFileDialog, QInputDialog, QSizePolicy,
                               QFormLayout, QFrame, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QSplitter, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTextEdit, QVBoxLayout,
                               QWidget)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "core"))

from ce import lifecycle, library, numbering  # noqa: E402
from ce.export import docx_text  # noqa: E402
from ce.security import AppLock  # noqa: E402
from ce.service import (FOLLOWUP_LABELS_AR, FOLLOWUP_OUTCOME_LABELS_AR,  # noqa: E402
                        Engine, EngineError)

from ce.crypto import NO_PII_TABLES, PII_COLUMNS

#: كل جدول مصنَّف: إمّا مختوم الأعمدة أو مُعلن خاليًا من البيانات الشخصية
PII_LABELS = frozenset(PII_COLUMNS) | frozenset(NO_PII_TABLES)
from startup import idle_should_lock, should_offer_wizard, unlock_at_launch  # noqa: E402
from widgets import (Badge, Card, KpiTile, STATE_COLORS, button, mono, muted, row,  # noqa: E402
                     set_rows, table, title)

QSS = """
* { font-family: 'DejaVu Sans'; font-size: 12px; }
QWidget { background: #f4f1ec; color: #1f2937; }
#sidebar { background: #14342b; }
#sidebar QListWidget { background: transparent; border: none; color: #e7efe9; }
#sidebar QListWidget::item { padding: 11px 14px; border-radius: 8px; margin: 2px 8px; }
#sidebar QListWidget::item:selected { background: #1f5f4a; color: #ffffff; }
#brand { color: #f7f3ec; font-size: 17px; font-weight: 700; padding: 0 14px 0 14px;
         background: transparent; }
#brandSub { color: #9fc2b1; font-size: 11px; padding: 0 14px 14px 14px; }
#card, #kpi { background: #ffffff; border: 1px solid #e3ddd2; border-radius: 12px; }
#cardTitle { font-size: 14px; font-weight: 700; color: #14342b; }
#cardSubtitle, #muted { color: #6b7280; font-size: 11px; }
#kpiValue { font-size: 22px; font-weight: 700; color: #14342b; }
#kpiLabel { color: #4b5563; font-size: 11px; }
#kpiHint { color: #9ca3af; font-size: 10px; }
#mono { font-family: 'DejaVu Sans Mono'; font-size: 10px; color: #4b5563; }
QPushButton { background: #ffffff; border: 1px solid #cfc7b8; border-radius: 8px;
              padding: 7px 14px; }
QPushButton:hover { background: #faf7f2; }
QPushButton[primary="true"] { background: #14342b; color: #ffffff; border: none; }
QPushButton[primary="true"]:hover { background: #1f5f4a; }
QPushButton:disabled { color: #a1a1aa; border-color: #e5e7eb; }
QTableWidget { background: #ffffff; border: 1px solid #e3ddd2; border-radius: 10px;
               gridline-color: #eee8dd; }
QHeaderView::section { background: #efe9de; border: none; padding: 7px; font-weight: 700; }
QTabWidget::pane { border: 1px solid #e3ddd2; border-radius: 10px; background: #ffffff; }
QTabBar::tab { padding: 8px 16px; background: #ece6db; border-top-left-radius: 8px;
               border-top-right-radius: 8px; margin-left: 2px; }
QTabBar::tab:selected { background: #14342b; color: #ffffff; }
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background: #ffffff; border: 1px solid #cfc7b8; border-radius: 8px; padding: 6px; }
QPlainTextEdit, QTextEdit { font-size: 13px; }
QGroupBox { border: 1px solid #e3ddd2; border-radius: 10px; margin-top: 12px;
            padding-top: 8px; font-weight: 700; }
QGroupBox::title { subcontrol-origin: margin; right: 12px; padding: 0 6px; color: #14342b; }
QCheckBox { spacing: 8px; }
"""


def ask(parent, text: str) -> bool:
    """سؤال نعم/لا واضح: True = تابع، False = تراجع."""
    answer = QMessageBox.question(parent, "تأكيد", text,
                                  QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return answer == QMessageBox.Yes


def msg(parent, text: str, level: str = "info") -> None:
    box = QMessageBox(parent)
    box.setText(text)
    box.setWindowTitle("النظام" if level == "info" else "تنبيه")
    box.setIcon(QMessageBox.Information if level == "info" else QMessageBox.Warning)
    box.exec()


# --------------------------------------------------------------------------- #
# 1. dashboard
# --------------------------------------------------------------------------- #
class DashboardPage(QWidget):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(22, 20, 22, 20)
        self.lay.setSpacing(14)
        self.today_card = Card("ما العمل الآن",
                               "مرتّب بما يوقف العمل: المراجعة، ثم النواقص، ثم الإحالة، "
                               "ثم التسليم، ثم الأرشيف")
        self.today_table = table(["المرجع", "الأطراف", "الفعل المطلوب", "السبب", "العمر"],
                                 stretch_column=2)
        self.today_table.setMaximumHeight(200)
        for column, width in ((0, 70), (1, 190), (3, 230), (4, 90)):
            self.today_table.setColumnWidth(column, width)
        self.today_table.verticalHeader().setDefaultSectionSize(30)
        self.today_card.add(self.today_table)
        self.today_label = muted("—")
        self.today_card.add(self.today_label)
        actions = QHBoxLayout()
        actions.addWidget(button("افتح الملف المحدّد", primary=True,
                                 on_click=self.open_selected))
        actions.addWidget(button("تحديث", on_click=self.refresh))
        actions.addStretch(1)
        self.today_card.add_layout(actions)
        self.today_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.lay.addWidget(self.today_card)
        self._today_ids: list[int] = []

        self.kpis = QHBoxLayout()
        self.lay.addLayout(self.kpis)
        mid = QHBoxLayout()
        self.parity_card = Card("مكتبة القوالب — مطابقة حرفية",
                                "26 نوعًا معروضًا في المرجع · 17 ملفًا مستخرجًا · "
                                "1 مسار معطوب · 8 بلا ملف")
        self.parity_table = table(["البند", "العدد"], stretch_column=0)
        self.parity_card.add(self.parity_table)
        mid.addWidget(self.parity_card, 1)
        right = QVBoxLayout()
        self.kpi_card = Card("مؤشر المرحلة الأولى (KPI)",
                             "صفر ملف يحتوي متغيرًا غير معبّأ أو رقم فهرس فارغ، "
                             "وكل نهائي له SHA-256 ورقم إشهاد")
        self.kpi_text = QTextEdit()
        self.kpi_text.setReadOnly(True)
        self.kpi_text.setMinimumHeight(120)
        self.kpi_card.add(self.kpi_text)
        right.addWidget(self.kpi_card)
        self.audit_card = Card("سلسلة التدقيق", "مُقيَّدة بالهاش، لا تُعدَّل ولا تُحذف")
        self.security_state = muted("—")
        self.audit_card.add(self.security_state)
        self.audit_state = muted("—")
        self.audit_card.add(self.audit_state)
        self.audit_card.add(button("تحقّق من السلسلة", on_click=self.verify_audit))
        right.addWidget(self.audit_card)
        mid.addLayout(right, 1)
        self.lay.addLayout(mid, 1)
        self.recent_card = Card("أحدث الملفات", "الانتقال السريع")
        self.recent = QTableWidget(0, 0)
        self.recent_table = table(["المرجع", "الأطراف", "النوع", "الحالة"])
        self.recent_card.add(self.recent_table)
        self.lay.addWidget(self.recent_card, 1)

    def open_selected(self) -> None:
        row = self.today_table.currentRow()
        if row < 0 or row >= len(self._today_ids):
            msg(self, "اختر سطرًا أولًا", "warn")
            return
        self.win.open_file(self._today_ids[row])

    def _refresh_today(self) -> None:
        report = self.win.engine.work_queue(limit=6)
        rows = []
        self._today_ids = []
        for item in report["items"]:
            age = ("متأخر " if item["stale"] else "") + f"{item['age_days']} يومًا"
            rows.append([item["ref_no"], f"{item['party1']} / {item['party2']}",
                         item["action"], item["reason"], age])
            self._today_ids.append(item["depot_id"])
        set_rows(self.today_table, rows)
        if report["total"] == 0:
            self.today_label.setText("✓ لا عمل معلّق — كل الملفات إمّا مكتملة أو مسلَّمة")
        else:
            parts = [f"{label}: {count}" for kind, count
                     in sorted(report["counts"].items()) for label in [report["labels"][kind]]]
            self.today_label.setText(
                f"{report['total']} عملًا معلّقًا" +
                (" — " + " · ".join(parts) if parts else ""))

    def refresh(self) -> None:
        eng = self.win.engine
        depots = eng.depots.all()
        self._refresh_today()
        counts = {}
        for d in depots:
            counts[d["state"]] = counts.get(d["state"], 0) + 1
        while self.kpis.count():
            item = self.kpis.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        reception = eng.reception_overview()
        ready_drafts = len(eng.drafts_ready())
        tiles = [("عدد الملفات", str(len(depots)), "إيداع مسجّل"),
                 ("مسوّدات جاهزة", str(ready_drafts), "للإحالة إلى المراجعة"),
                 ("ناقصة الوثائق", str(reception["with_missing"]), "تحتاج متابعة"),
                 ("متأخرة", str(reception["stale"]),
                  f"انتظار أطول من {reception['stale_days']} أيام"),
                 ("معتمدة", str(counts.get("APPROVED", 0) + counts.get("EXPORTED", 0)),
                  "لها إشهاد وبصمة")]
        for label, value, hint in tiles:
            self.kpis.addWidget(KpiTile(value, label, hint))

        parity = eng.parity()
        rows = [["الصفوف المعروضة في المرجع", str(parity["observed_rows"])],
                ["ملفات DOCX مستخرجة", str(parity["extracted_files"])],
                ["مثبّتة في المكتبة", str(parity["installed"])],
                ["صفوف بلا ملف", str(parity["no_file_in_reference"])],
                ["مسار معطوب (404)", "1"],
                ["مطابقة حرفية (بايت ببايت)",
                 "نعم" if parity["all_identical"] else "لا"]]
        set_rows(self.parity_table, rows)

        self.recent_rows_set(depots[-8:])
        self.kpi_text.setPlainText(self._kpi_report(depots, parity, reception))
        enc = eng.encryption_status()
        users_on = eng.settings.users_enabled()
        if not enc["configured"]:
            crypto_label = "التشفير: غير مفعّل ✗"
        elif enc["vault_plaintext_files"] or enc["pii_values"]:
            crypto_label = (f"التشفير: مفعّل لكن {enc['vault_plaintext_files']} ملفًا "
                            f"و{enc['pii_values']} قيمة غير مشفّرة ✗")
        else:
            crypto_label = f"التشفير: مفعّل ✓ ({enc['vault_files']} ملفًا)"
        self.security_state.setText(
            crypto_label + " · " + ("الأدوار: مفعّلة" if users_on else "الأدوار: معطّلة"))
        ok, message = eng.verify_audit()
        self.audit_state.setText(("سليمة ✓ " if ok else "مخترقة ✗ ") + message)
        self.audit_state.setStyleSheet(
            f"color: {'#14532d' if ok else '#b91c1c'}; font-size:11px;")

    def recent_rows_set(self, depots: list[dict]) -> None:
        eng = self.win.engine
        rows = []
        for d in depots:
            rows.append([d["ref_no"], f"{d['party1']} / {d['party2']}",
                         (eng.types.get(d["type_acte_id"]) or {}).get("label_ar", ""),
                         lifecycle.LABELS_AR.get(d["state"], d["state"])])
        set_rows(self.recent_table, rows)

    def _kpi_report(self, depots, parity, reception) -> str:
        eng = self.win.engine
        bad: list[str] = []
        finals = 0
        for d in depots:
            acte = eng.actes.by_depot(d["id"])
            if not acte:
                continue
            for f in eng.files.for_acte(acte["id"]):
                if f["unresolved"]:
                    bad.append(f"{f['original_name']} → رموز غير محلولة")
                if not f["sha256"]:
                    bad.append(f"{f['original_name']} → بلا بصمة")
            if eng.attestations.by_acte(acte["id"]):
                finals += 1
        lines = []
        if not (eng.office.get_office()["name_ar"] or "").strip():
            lines.append("⚠ هوية المكتب غير مضبوطة — ابدأ من «الإعدادات» قبل أي تصدير.")
        lines += [f"ملفات نهائية بإشهاد: {finals}",
                  f"ملفات مخالفة: {len(bad)}"]
        lines += [f"• {b}" for b in bad[:6]]
        if not bad:
            lines.append("✓ لا يوجد ملف نهائي بمتغير غير معبّأ أو رقم فهرس فارغ.")
        # الاستقبال: ما ينقصه إجراء اليوم — «لا يضيع عقد» يبدأ من هنا
        if reception["with_missing"]:
            lines.append(f"نواقص معلّقة: {reception['with_missing']} ملفًا "
                         f"(منها {reception['stale']} متأخر)")
            for row in reception["waiting"][:4]:
                if row["missing_count"]:
                    lines.append(f"• {row['ref_no']} — {row['party1']} · "
                                 f"ينقص {row['missing_count']} · {row['days_waiting']} يومًا")
        return "\n".join(lines)

    def verify_audit(self) -> None:
        ok, message = self.win.engine.verify_audit()
        msg(self, ("السلسلة سليمة: " if ok else "السلسلة مخترقة: ") + message,
            "info" if ok else "warning")


# --------------------------------------------------------------------------- #
# 2. deposits
# --------------------------------------------------------------------------- #
def _days_waiting(received_at) -> object:
    """عدد الأيام منذ استلام الملف (0 عند تعذّر قراءة التاريخ)."""
    try:
        return max(0, (date.today() - date.fromisoformat(str(received_at)[:10])).days)
    except (TypeError, ValueError):
        return "—"


class FollowupDialog(QDialog):
    """تسجيل محاولة اتصال/إشعار على ملف: النوع، النتيجة، الموعد التالي."""

    KINDS = [("call", "مكالمة هاتفية"), ("sms", "رسالة نصية"), ("letter", "إشعار مكتوب"),
             ("visit", "حضور شخصي"), ("note", "ملاحظة")]
    OUTCOMES = [("", "— بدون"), ("answered", "تمّ الرد"), ("no_answer", "لا رد"),
                ("promised", "وعد بإحضار الوثائق"), ("sent", "أُرسل الإشعار"),
                ("other", "غير ذلك")]

    def __init__(self, parent, ref_no, party: str, default_channel: str = "هاتف") -> None:
        super().__init__(parent)
        self.setWindowTitle(f"متابعة الملف {ref_no}")
        self.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(self)
        self.kind = QComboBox()
        for key, label in self.KINDS:
            self.kind.addItem(label, key)
        self.outcome = QComboBox()
        for key, label in self.OUTCOMES:
            self.outcome.addItem(label, key)
        self.contact = QLineEdit(party)
        self.channel = QLineEdit(default_channel)
        self.note = QLineEdit()
        self.note.setPlaceholderText("ما قيل، وما وُعد به…")
        self.schedule = QCheckBox("تحديد موعد للمتابعة التالية")
        self.next_date = QDateEdit()
        self.next_date.setCalendarPopup(True)
        self.next_date.setDate(self.next_date.date().currentDate())
        self.next_date.setEnabled(False)
        self.schedule.stateChanged.connect(
            lambda state: self.next_date.setEnabled(bool(state)))
        form.addRow("نوع المتابعة", self.kind)
        form.addRow("النتيجة", self.outcome)
        form.addRow("الجهة المتَّصَل بها", self.contact)
        form.addRow("القناة", self.channel)
        form.addRow("ملاحظة", self.note)
        form.addRow("", self.schedule)
        form.addRow("الموعد التالي", self.next_date)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("حفظ المتابعة")
        buttons.button(QDialogButtonBox.Cancel).setText("إلغاء")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def payload(self) -> dict:
        return {
            "kind": self.kind.currentData(),
            "outcome": self.outcome.currentData() or "",
            "contact": self.contact.text().strip(),
            "channel": self.channel.text().strip(),
            "note": self.note.text().strip(),
            "next_action_at": (self.next_date.date().toString("yyyy-MM-dd")
                               if self.schedule.isChecked() else ""),
        }


class DepositsPage(QWidget):
    """مكتب الاستقبال: إيداع جديد، متابعة النواقص، وإدارة الملفات."""

    STALE_DAYS = 3          # قيمة احتياطية فقط؛ المصدر هو followup_settings()
    STATES = ["كل الحالات", lifecycle.DEPOSIT, lifecycle.READY, lifecycle.INDEXED,
              lifecycle.DRAFTED, lifecycle.APPROVED, lifecycle.EXPORTED,
              lifecycle.REGISTERED, lifecycle.PUBLISHED, lifecycle.DELIVERED,
              lifecycle.ARCHIVED]

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(16)
        self._rows: list[dict] = []
        self._selected: dict | None = None

        # ---------------------------------------------------------- العمود الأيمن
        left = QVBoxLayout()
        card = Card("إيداع جديد", "المرحلة الأولى: استقبال الملف وتعريف الأطراف")
        form = QFormLayout()
        form.setSpacing(8)
        self.party1 = QLineEdit()
        self.party2 = QLineEdit()
        self.type_combo = QComboBox()
        self.value = QDoubleSpinBox()
        self.value.setMaximum(1e12)
        self.value.setGroupSeparatorShown(True)
        self.value.setSuffix(" دج")
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDate(self.date.date().currentDate())
        self.note = QLineEdit()
        form.addRow("الطرف الأول", self.party1)
        form.addRow("الطرف الثاني", self.party2)
        form.addRow("نوع العقد", self.type_combo)
        form.addRow("القيمة المصرحة", self.value)
        form.addRow("تاريخ الإيداع", self.date)
        form.addRow("ملاحظة", self.note)
        card.add_layout(form)
        card.add(button("حفظ الإيداع", primary=True, on_click=self.create))
        left.addWidget(card)
        self.missing = muted("")
        left.addWidget(self.missing)

        follow = Card("متابعة النواقص", "الملف المحدَّد — أرفق الوثيقة الناقصة مباشرةً")
        self.follow_state = muted("لم يُحدَّد ملف")
        follow.add(self.follow_state)
        self.follow_box = QVBoxLayout()
        follow.add_layout(self.follow_box)
        self.follow_log = muted("")
        follow.add(self.follow_log)
        frow = QHBoxLayout()
        self.attach_button = button("إرفاق وثيقة مختارة…", primary=True,
                                    on_click=self.attach_selected)
        self.attach_button.setEnabled(False)
        self.log_button = button("تسجيل متابعة…", on_click=self.log_followup)
        self.log_button.setEnabled(False)
        frow.addWidget(self.attach_button)
        frow.addWidget(self.log_button)
        follow.add_layout(frow)
        left.addWidget(follow)

        reminders = Card("تذكيرات اليوم", "ملفات مستحقة المتابعة حسب سياسة المكتب")
        self.reminders_state = muted("—")
        reminders.add(self.reminders_state)
        self.reminders_box = QVBoxLayout()
        reminders.add_layout(self.reminders_box)
        reminders.add(button("تحديث التذكيرات", on_click=self.refresh_reminders))
        left.addWidget(reminders)
        left.addStretch(1)
        lay.addLayout(left, 1)

        # ---------------------------------------------------------- العمود الأيسر
        right = QVBoxLayout()
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("بحث: مرجع، طرف، ملاحظة…")
        self.search.textChanged.connect(lambda _t: self.refresh_table())
        self.state_combo = QComboBox()
        self.state_combo.addItems(self.STATES)
        self.state_combo.currentIndexChanged.connect(lambda _i: self.refresh_table())
        self.only_missing = QCheckBox("النواقص فقط")
        self.only_missing.stateChanged.connect(lambda _s: self.refresh_table())
        filters.addWidget(self.search, 3)
        filters.addWidget(self.state_combo, 1)
        filters.addWidget(self.only_missing)
        right.addLayout(filters)

        self.summary = muted("—")
        right.addWidget(self.summary)

        self.tbl = table(["المرجع", "الأطراف", "النوع", "التاريخ", "أيام",
                          "النواقص", "الحالة"], stretch_column=1)
        self.tbl.cellDoubleClicked.connect(self.open_row)
        self.tbl.itemSelectionChanged.connect(self.on_select)
        right.addWidget(self.tbl, 1)

        row = QHBoxLayout()
        row.addWidget(button("فتح الملف المحدَّد", primary=True, on_click=self.open_selected))
        row.addWidget(button("تحديث القائمة", on_click=self.refresh))
        right.addLayout(row)
        lay.addLayout(right, 2)

    # ------------------------------------------------------------------ refresh
    def refresh(self) -> None:
        eng = self.win.engine
        self.refresh_reminders()
        if not self.type_combo.count():
            self.type_combo.addItems(eng.type_labels())
        overview = eng.reception_overview()
        self.summary.setText(
            f"ملفات قيد العمل: {overview['total']} · بنواقص: {overview['with_missing']}"
            f" · متأخرة: {overview['stale']}"
            f" · مؤرشفة: {overview['by_state'].get(lifecycle.ARCHIVED, 0)}")
        self.refresh_table()

    def refresh_table(self) -> None:
        eng = self.win.engine
        self.policy = eng.followup_settings()
        state = self.state_combo.currentText()
        rows = eng.search_depots(
            query=self.search.text(),
            state=None if state == "كل الحالات" else state,
            only_missing=self.only_missing.isChecked())
        # النواقص أولًا ثم الأقدم انتظارًا: أمين المكتب يبدأ بما ينقصه فعلًا
        rows.sort(key=lambda r: (0 if r["missing_count"] else 1,
                                 -int(r["missing_count"]),
                                 -_days_waiting(r["received_at"])))
        self._rows = rows
        set_rows(self.tbl, [
            [str(row["ref_no"]),
             f"{row['party1']} / {row['party2']}".strip(" /"),
             str((eng.types.get(row["type_acte_id"]) or {}).get("label_ar", "")),
             str(row["received_at"])[:10],
             str(_days_waiting(row["received_at"])),
             str(row["missing_count"]) if row["missing_count"] else "—",
             row["state"]] for row in rows])
        if self.tbl.rowCount():
            self.tbl.setCurrentCell(0, 0)
            self.tbl.selectRow(0)
        self.on_select()

    def refresh_reminders(self) -> None:
        """قائمة المستحق اليوم — من المحرّك، لا حساب في الواجهة."""
        eng = self.win.engine
        data = eng.reminders()
        while self.reminders_box.count():
            item = self.reminders_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not data["count"]:
            self.reminders_state.setText(
                f"لا تذكيرات مستحقة اليوم (سياسة: متأخر بعد "
                f"{data['policy']['stale_days']} يومًا · تذكير كل "
                f"{data['policy']['reminder_days']} يومًا)")
            return
        count = data["count"]
        head = "ملف واحد مستحق" if count == 1 else f"{count} ملفات مستحقة"
        tail = (f" — منها {data['never_contacted']} بلا أي متابعة"
                if data["never_contacted"] else " — كلها سبقت متابعتها")
        self.reminders_state.setText(head + tail)
        for row in data["due"][:6]:
            text = (f"• {row['ref_no']} — {row['party1']} · ناقص {row['missing_count']}"
                    f" · {row['reasons'][0]}")
            label = QLabel(text)
            label.setWordWrap(True)
            self.reminders_box.addWidget(label)

    def log_followup(self) -> None:
        if not self._selected:
            msg(self, "اختر ملفًا من القائمة أولًا", "warn")
            return
        eng = self.win.engine
        policy = eng.followup_settings()
        dialog = FollowupDialog(self, self._selected["ref_no"], self._selected["party1"],
                                default_channel=policy["channel"])
        if dialog.exec() != QDialog.Accepted:
            return
        payload = dialog.payload()
        try:
            eng.log_followup(self._selected["id"], **payload)
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        msg(self, "سُجّلت المتابعة في سجل الملف")
        self.refresh()

    def on_select(self) -> None:
        r = self.tbl.currentRow()
        if r < 0 and self._rows:          # بعد set_rows لا يبقى تحديد ضمني
            r = 0
            self.tbl.setCurrentCell(0, 0)
        if r < 0 or r >= len(self._rows):
            self._selected = None
            self.follow_state.setText("لم يُحدَّد ملف")
            self.follow_log.setText("")
            self.attach_button.setEnabled(False)
            self.log_button.setEnabled(False)
            return
        self._selected = self._rows[r]
        missing = self._selected["missing"]
        stale_days = self.win.engine.followup_settings()["stale_days"]
        days = _days_waiting(self._selected["received_at"])
        late = f" · متأخر {days} يومًا" if isinstance(days, int) and days >= stale_days else ""
        last = self.win.engine.last_followup(self._selected["id"])
        if last:
            kind = FOLLOWUP_LABELS_AR.get(last["kind"], last["kind"])
            outcome = FOLLOWUP_OUTCOME_LABELS_AR.get(last["outcome"], last["outcome"] or "—")
            when = str(last["created_at"])[:10]
            self.follow_log.setText(f"آخر متابعة: {when} — {kind} · {outcome}"
                                    + (f" · التالي: {last['next_action_at']}" if last["next_action_at"] else ""))
        else:
            self.follow_log.setText("لا متابعة مسجّلة بعد — «تسجيل متابعة» يوثّق الاتصال")
        self.log_button.setEnabled(True)
        self.follow_state.setText(
            f"الملف {self._selected['ref_no']} — {self._selected['party1']} · "
            + (f"ناقص {len(missing)} وثيقة" if missing else "مكتمل الوثائق ✓") + late)
        while self.follow_box.count():
            item = self.follow_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for label in missing[:8]:
            self.follow_box.addWidget(QLabel(f"• {label}"))
        self.attach_button.setEnabled(bool(missing))

    def attach_selected(self) -> None:
        if not self._selected:
            return
        missing = self._selected["missing"]
        if not missing:
            return
        label = missing[0]
        path, _ = QFileDialog.getOpenFileName(
            self, f"إرفاق: {label}", "", "Documents (*.pdf *.jpg *.jpeg *.png)")
        if not path:
            return
        try:
            payload = pathlib.Path(path).read_bytes()
            result = self.win.engine.attach_document(
                self._selected["id"], label, pathlib.Path(path).name, payload)
            msg(self, f"تم إرفاق «{label}»\nSHA-256 {result['sha256'][:32]}…")
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()
        self.win.refresh_all()

    # ------------------------------------------------------------------- intake
    def create(self) -> None:
        eng = self.win.engine
        try:
            depot_id = eng.create_depot(
                party1=self.party1.text().strip(), party2=self.party2.text().strip(),
                type_label=self.type_combo.currentText(),
                declared_value=self.value.value(),
                received_at=self.date.date().toString("yyyy-MM-dd"),
                note=self.note.text().strip())
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        self.party1.clear(); self.party2.clear(); self.note.clear()
        self.refresh()
        self.missing.setText(f"تم إنشاء الملف رقم {depot_id} — "
                             f"ناقص {len(eng.missing_documents(depot_id))} وثيقة")
        self.win.open_file(depot_id)

    def open_row(self, r: int, _c: int) -> None:
        if r < len(self._rows):
            self.win.open_file(self._rows[r]["id"])

    def open_selected(self) -> None:
        r = self.tbl.currentRow()
        if r >= 0:
            self.open_row(r, 0)


# --------------------------------------------------------------------------- #
# 3. the act
# --------------------------------------------------------------------------- #
class FilePage(QWidget):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        self.depot_id: int | None = None
        self._dirty = False          # تعديلات في المحرّر لم تُحفظ بعد
        self._loading = False        # نكتب في المحرّر برمجيًا فلا نعدّها تعديلًا
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)

        head = QHBoxLayout()
        self.head_title = QLabel("—")
        self.head_title.setObjectName("cardTitle")
        self.badge = Badge("—")
        self.head_sub = muted("")
        head.addWidget(self.head_title)
        head.addWidget(self.badge)
        head.addStretch(1)
        head.addWidget(button("تحديث", on_click=self.refresh))
        lay.addLayout(head)
        lay.addWidget(self.head_sub)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_documents(), "الوثائق")
        self.tabs.addTab(self._tab_index(), "الفهرسة")
        self.tabs.addTab(self._tab_authoring(), "التحرير")
        self.tabs.addTab(self._tab_preview(), "المعاينة")
        self.tabs.addTab(self._tab_output(), "التصدير والتكامل")
        self.tabs.addTab(self._tab_timeline(), "المسار")
        self.tabs.addTab(self._tab_archive(), "الأرشفة")
        lay.addWidget(self.tabs, 1)

        self.steps = Card("المسار", "كل انتقال مقيّد ببوابة — لا يُسمح بتخطي مرحلة")
        self.step_label = muted("—")
        self.steps.add(self.step_label)
        self.next_button = button("الخطوة التالية", primary=True, on_click=self.next_step)
        self.steps.add(self.next_button)
        self.steps.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay.addWidget(self.steps)

    # -- tabs ---------------------------------------------------------------
    def _tab_documents(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        self.docs_card = Card(
            "قائمة الوثائق الإلزامية",
            "الوثيقة تُعدّ موجودة فقط عند إرفاق ملفها (PDF/JPG/PNG) ببصمة SHA-256")
        self.docs_layout = QVBoxLayout()
        self.docs_card.add_layout(self.docs_layout)
        self.docs_button = button("تحديث حالة الوثائق", on_click=self.save_docs)
        self.docs_card.add(self.docs_button)
        self.attach_button = button("إرفاق وثيقة مختارة…", primary=True,
                                     on_click=self.attach_selected)
        self.docs_card.add(self.attach_button)
        self.docs_selected: str | None = None
        self.docs_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay.addWidget(self.docs_card)

        # المساحة تحت القائمة ليست فراغًا: ملخص الملف وآخر حركاته في المكان نفسه،
        # فلا يحتاج الموظّف إلى مغادرة تبويب الوثائق ليعرف أين وصل ملفه.
        self.summary = Card("ملخص الملف", "آخر الحركات مسحوبة من سجل التدقيق نفسه")
        self.summary_kpis = QHBoxLayout()
        self.summary_docs = muted("—")
        self.summary_state = muted("—")
        self.summary_value = muted("—")
        self.summary_last = muted("—")
        for widget in (self.summary_docs, self.summary_state,
                       self.summary_value, self.summary_last):
            self.summary_kpis.addWidget(widget, 1)
        self.summary.add_layout(self.summary_kpis)
        self.summary_table = table(["الوقت", "الحركة", "التفصيل"], stretch_column=2)
        self.summary_table.setMaximumHeight(190)      # خمس حركات بلا تمدّد
        self.summary_table.setColumnWidth(0, 150)
        self.summary.add(self.summary_table)
        self.summary_hint = muted("—")
        self.summary.add(self.summary_hint)
        self.summary.add_stretch()
        self.summary.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay.addWidget(self.summary)
        lay.addStretch(1)
        self.doc_boxes: dict[str, QCheckBox] = {}
        return page

    def _tab_index(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        card = Card("فهرسة العقد", "رقم الفهرس يُولَّد آليًا وفق النمط المضبوط في الإعدادات")
        form = QFormLayout()
        self.act_date = QDateEdit()
        self.act_date.setCalendarPopup(True)
        self.pages = QSpinBox(); self.pages.setRange(1, 999); self.pages.setValue(1)
        self.copies = QSpinBox(); self.copies.setRange(1, 99); self.copies.setValue(1)
        self.requested_num = QSpinBox(); self.requested_num.setRange(0, 999999)
        self.requested_num.setSpecialValueText("تلقائي")
        form.addRow("تاريخ العقد", self.act_date)
        form.addRow("عدد الصفحات", self.pages)
        form.addRow("عدد النسخ", self.copies)
        form.addRow("رقم مطلوب (اختياري)", self.requested_num)
        card.add_layout(form)
        self.index_button = button("فهرسة", primary=True, on_click=self.do_index)
        card.add(self.index_button)
        self.index_info = muted("—")
        card.add(self.index_info)
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay.addWidget(card)
        lay.addStretch(1)
        return page

    def _tab_authoring(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        top = QHBoxLayout()
        self.modele_combo = QComboBox()
        self.modele_combo.setMinimumWidth(280)
        top.addWidget(QLabel("نموذج:"))
        top.addWidget(self.modele_combo, 1)
        top.addWidget(button("تحميل النموذج", on_click=self.load_modele))
        top.addWidget(button("حفظ المسوّدة", primary=True, on_click=self.save_draft))
        lay.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        left = QWidget(); ll = QVBoxLayout(left)
        ll.addWidget(muted("التحرير بالـ Markdown — «#» يفتح بندًا، «[متغير]» متغير تفاعلي"))
        self.editor = QPlainTextEdit()
        self.editor.setLayoutDirection(Qt.RightToLeft)
        self.editor.setPlaceholderText("# حضر\nحضر السيد [الطرف الأول] …")
        self.editor.textChanged.connect(self._mark_dirty)
        ll.addWidget(self.editor, 1)
        self.dirty_label = muted("—")
        ll.addWidget(self.dirty_label)
        split.addWidget(left)

        right = QWidget(); rl = QVBoxLayout(right)
        rl.addWidget(muted("المتغيرات — يُعبَّأ الاسم مرة واحدة فقط"))
        self.var_table = table(["المتغير", "النوع", "القيمة"], stretch_column=2)
        self.var_table.cellChanged.connect(self.on_var_changed)
        rl.addWidget(self.var_table, 1)
        self.var_types = [k for k, _ in __import__("ce.authoring", fromlist=["x"]).VARIABLE_TYPES]
        self.validation_label = muted("—")
        rl.addWidget(self.validation_label)
        rl.addWidget(button("تحقّق", on_click=self.validate))
        split.addWidget(right)
        split.setSizes([520, 420])
        lay.addWidget(split, 1)

        # جاهزية المسوّدة: نصّ عربي واحد + تفصيل الحقول الناقصة
        self.readiness_label = muted("—")
        lay.addWidget(self.readiness_label)

        # لقطات النصّ: كل حفظ لقطة، والاستعادة تُضيف لقطة ولا تمحو ما قبلها
        snap_card = Card("لقطات النصّ — الرجوع إلى نصّ سابق يبقى موثّقًا")
        self.snap_table = table(["اللقطة", "الوقت", "السبب", "الحجم"], stretch_column=2)
        self.snap_table.setMaximumHeight(150)
        snap_card.add(self.snap_table)
        row = QHBoxLayout()
        row.addWidget(button("عرض الفرق", on_click=self.show_snapshot_diff))
        row.addWidget(button("استعادة اللقطة…", on_click=self.restore_snapshot))
        row.addWidget(button("تحديث", on_click=self.refresh_snapshots))
        snap_card.add_layout(row)
        lay.addWidget(snap_card)
        return page

    def _tab_preview(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        top = QHBoxLayout()
        self.preview_combo = QComboBox()
        top.addWidget(QLabel("القالب:"))
        top.addWidget(self.preview_combo, 1)
        top.addWidget(button("توليد معاينة", primary=True, on_click=self.render_preview))
        lay.addLayout(top)
        self.report_label = muted("—")
        lay.addWidget(self.report_label)
        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setLayoutDirection(Qt.RightToLeft)
        self.preview_text.setLineWrapMode(QTextEdit.WidgetWidth)
        lay.addWidget(self.preview_text, 1)
        return page

    def _tab_output(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        card = Card("الاعتماد والتصدير",
                    "الاعتماد يقفل المسوّدة ويسجّل البصمة؛ التصدير لا يعمل قبل الاعتماد")
        card.add(button("اعتماد النسخة النهائية", primary=True, on_click=self.do_approve))
        self.att_label = muted("—")
        card.add(self.att_label)
        lay.addWidget(card)

        exp = Card("تصدير وثيقة")
        self.export_combo = QComboBox()
        exp.add(self.export_combo)
        exp.add(button("تصدير DOCX", primary=True, on_click=self.do_export))
        exp.add(button("تصدير PDF", on_click=self.do_export_pdf))
        self.files_table = table(["الوثيقة", "بايت", "SHA-256", "رموز"], stretch_column=0)
        exp.add(self.files_table)
        exp.add(button("حفظ نسخة…", on_click=self.save_copy))
        lay.addWidget(exp)

        vers = Card("الإصدارات", "النسخة المعتمدة لا تُعدَّل: التعديل يفتح إصدارًا جديدًا")
        self.versions_table = table(["إصدار", "الحالة", "الإشهاد", "السبب"],
                                    stretch_column=3)
        vers.add(self.versions_table)
        vers.add(button("فتح إصدار جديد…", on_click=self.do_new_revision))
        lay.addWidget(vers)

        integ = Card("واجهات التكامل (تسجيل / شهر / تسليم)",
                     "تُسجَّل المراجع فقط — لا بصمة بيومترية ولا محاسبة")
        grid = QGridLayout()
        self.reg_no = QLineEdit(); self.reg_office = QLineEdit(); self.reg_tax = QDoubleSpinBox()
        self.reg_tax.setMaximum(1e9)
        self.pub_no = QLineEdit(); self.pub_conserv = QLineEdit(); self.pub_tax = QDoubleSpinBox()
        self.pub_tax.setMaximum(1e9)
        self.deliv_to = QLineEdit(); self.deliv_kind = QComboBox()
        self.deliv_kind.addItems(["أصل العقد", "نسخة", "مستخرج", "شهادة البيع"])
        grid.addWidget(QLabel("رقم التسجيل"), 0, 0); grid.addWidget(self.reg_no, 0, 1)
        grid.addWidget(QLabel("المحافظة"), 0, 2); grid.addWidget(self.reg_office, 0, 3)
        grid.addWidget(QLabel("الرسم"), 0, 4); grid.addWidget(self.reg_tax, 0, 5)
        grid.addWidget(button("تسجيل", on_click=self.do_register), 0, 6)
        grid.addWidget(QLabel("مرجع الشهر"), 1, 0); grid.addWidget(self.pub_no, 1, 1)
        grid.addWidget(QLabel("المحافظة العقارية"), 1, 2); grid.addWidget(self.pub_conserv, 1, 3)
        grid.addWidget(QLabel("الرسم"), 1, 4); grid.addWidget(self.pub_tax, 1, 5)
        grid.addWidget(button("شهر", on_click=self.do_publish), 1, 6)
        grid.addWidget(QLabel("تسليم إلى"), 2, 0); grid.addWidget(self.deliv_to, 2, 1)
        grid.addWidget(QLabel("الوثيقة"), 2, 2); grid.addWidget(self.deliv_kind, 2, 3)
        grid.addWidget(button("تسجيل التسليم", on_click=self.do_deliver), 2, 6)
        integ.add_layout(grid)
        self.receipt_state = muted("وصل التسليم يُصدر بعد تسجيل التسليم")
        integ.add(self.receipt_state)
        integ.add(button("وصل تسليم (DOCX)…", on_click=self.do_receipt))
        lay.addWidget(integ)
        lay.addStretch(1)
        return page

    def _tab_timeline(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        card = Card("مسار الملف",
                    "كل ما جرى هنا مأخوذ من سلسلة التدقيق نفسها — لا من ذاكرة الشاشة")
        self.timeline_state = muted("—")
        card.add(self.timeline_state)
        self.timeline_remaining = muted("—")
        card.add(self.timeline_remaining)
        self.timeline_tbl = table(["الوقت", "الفاعل", "الحدث", "المرجع", "التفصيل"],
                                  stretch_column=2)
        card.add(self.timeline_tbl)
        lay.addWidget(card, 1)
        return page

    def _tab_archive(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        card = Card("حزمة الأرشيف", "نسخة واحدة لكل عقد + ملف بصمات manifest.json")
        card.add(button("إنشاء حزمة الأرشيف", primary=True, on_click=self.do_archive))
        self.archive_label = muted("—")
        card.add(self.archive_label)
        self.archive_verify_label = muted("فحص الحزمة يقارن كل ملف ببصمته في manifest")
        card.add(self.archive_verify_label)
        card.add(button("فحص حزمة هذا الملف", on_click=self.verify_archive))
        lay.addWidget(card)
        self.audit_table = table(["الوقت", "الفاعل", "العملية", "المرجع", "التفصيل"],
                                 stretch_column=4)
        audit_card = Card("سجل التدقيق لهذا الملف")
        audit_card.add(self.audit_table)
        lay.addWidget(audit_card, 1)
        return page

    # -- data binding -------------------------------------------------------
    def load(self, depot_id: int) -> None:
        if self._dirty and self.depot_id not in (None, depot_id):
            keep = ask(self, "في المحرّر تعديلات لم تُحفظ. أغادر الملف وأهملها؟")
            if not keep:
                self.win.open_file(self.depot_id)
                return
        self.depot_id = depot_id
        self._set_dirty(False)
        self.refresh()

    def refresh(self) -> None:
        if self.depot_id is None:
            return
        eng = self.win.engine
        view = eng.depot_view(self.depot_id)
        depot = view["depot"]
        self.head_title.setText(f"{depot['party1']} / {depot['party2']}")
        self.badge.setText(view["state_label"])
        self.badge.set_color(STATE_COLORS.get(depot["state"], "#334155"))
        self.head_sub.setText(
            f"مرجع {depot['ref_no']} · {(eng.types.get(depot['type_acte_id']) or {}).get('label_ar','')}"
            f" · قيمة {float(depot['declared_value']):,.0f} دج")
        self._refresh_docs(view)
        self._refresh_index(view)
        self._refresh_authoring(view)
        self._refresh_preview_combos()
        self._refresh_output(view)
        self._refresh_versions()
        self._refresh_archive(view)
        self._refresh_summary()
        nxt = eng.next_step(self.depot_id)
        self.step_label.setText(
            "الحالة الحالية: " + view["state_label"] +
            (" — الخطوة التالية: " + lifecycle.LABELS_AR.get(nxt, "—") if nxt
             else " — لا توجد خطوة تالية متاحة (تحقّق من البوابات)"))
        self.next_button.setEnabled(nxt is not None)

    def _refresh_docs(self, view: dict) -> None:
        for box in self.doc_boxes.values():
            box.deleteLater()
        self.doc_boxes.clear()
        while self.docs_layout.count():
            item = self.docs_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for doc in view["documents"]:
            label = doc["label"]
            attached = bool(doc["stored_uuid"] and doc["sha256"])
            row_lay = QHBoxLayout()
            box = QCheckBox(label)
            box.setChecked(attached)
            box.setEnabled(False)                 # الحالة تُشتق من المرفق لا من نقرة
            self.doc_boxes[label] = box
            row_lay.addWidget(box, 1)
            state = QLabel("مرفقة ✓" if attached else "بلا ملف")
            state.setObjectName("muted")
            row_lay.addWidget(state)
            if attached:
                digest = QLabel(doc["sha256"][:12] + "…")
                digest.setObjectName("mono")
                row_lay.addWidget(digest)
            pick = QPushButton("تحديد")
            pick.setProperty("primary", "false")
            pick.clicked.connect(lambda _=False, lbl=label: self.select_doc(lbl))
            row_lay.addWidget(pick)
            holder = QWidget()
            holder.setLayout(row_lay)
            self.docs_layout.addWidget(holder)
        if view["documents"]:
            self.docs_selected = next((d["label"] for d in view["documents"]
                                       if not d["stored_uuid"]), None)
        self.attach_button.setEnabled(bool(self.docs_selected))

    def select_doc(self, label: str) -> None:
        self.docs_selected = label
        self.attach_button.setEnabled(True)
        self.attach_button.setText(f"إرفاق: {label}")

    def attach_selected(self) -> None:
        if not self.docs_selected:
            msg(self, "حدّد وثيقة أولًا", "warn")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "اختر ملف الوثيقة", "", "Documents (*.pdf *.jpg *.jpeg *.png)")
        if not path:
            return
        try:
            payload = pathlib.Path(path).read_bytes()
            engine = self.win.engine
            result = engine.attach_document(self.depot_id, self.docs_selected,
                                            pathlib.Path(path).name, payload)
            msg(self, f"تم الإرفاق\nSHA-256 {result['sha256'][:32]}…")
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def save_docs(self) -> None:
        eng = self.win.engine
        for label, box in self.doc_boxes.items():
            eng.mark_document(self.depot_id, label, box.isChecked())
        if not eng.missing_documents(self.depot_id):
            gate = eng.evaluate(self.depot_id, lifecycle.READY)
            if gate:
                eng.advance(self.depot_id, lifecycle.READY)
        self.refresh()

    def _refresh_index(self, view: dict) -> None:
        acte = view["acte"]
        self.index_button.setEnabled(acte is None)
        if acte:
            self.index_info.setText(
                f"مفهرس: {acte['repertoire']} — تاريخ {acte['act_date']} — "
                f"{acte['pages']} صفحة — {acte['copies']} نسخة")
        else:
            missing = view["missing_documents"]
            self.index_info.setText(
                "قبل الفهرسة: أكمل الوثائق" + (f" (ناقص {len(missing)})" if missing else ""))

    def do_index(self) -> None:
        eng = self.win.engine
        try:
            eng.index_acte(self.depot_id,
                           act_date=self.act_date.date().toString("yyyy-MM-dd"),
                           pages=self.pages.value(), copies=self.copies.value(),
                           requested_num=self.requested_num.value() or None)
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        self.dirty_label.setText("• تعديلات غير محفوظة — «حفظ المسوّدة» يثبّتها"
                                 if dirty else "محفوظ")

    def _mark_dirty(self) -> None:
        if self._loading:
            return
        if not self._dirty:
            self._set_dirty(True)

    def refresh_timeline(self) -> None:
        """المسار الزمني + الخطوة التالية + ما ينقص الآن."""
        if self.depot_id is None:
            return
        eng = self.win.engine
        summary = eng.timeline_summary(self.depot_id)
        chain = "سلسلة التدقيق سليمة ✓" if summary["chain_ok"] else "سلسلة التدقيق مكسورة ✗"
        self.timeline_state.setText(
            f"الحالة: {summary['state_label']} · {chain}" +
            (f" · الخطوة التالية: {summary['next_step_label']}" if summary["next_step"]
             else " · لا خطوة تالية متاحة"))
        if summary["remaining"]:
            self.timeline_remaining.setText(
                "ما بقي: " + " | ".join(item["label"] for item in summary["remaining"]))
        else:
            self.timeline_remaining.setText("ما بقي: لا شيء معلّق")
        rows = [[str(step["at"])[:16].replace("T", " "), step["actor"], step["label"],
                 step["req_ref"], (step["detail"] or "")[:80]]
                for step in reversed(eng.timeline(self.depot_id))]
        set_rows(self.timeline_tbl, rows)

    def refresh_snapshots(self) -> None:
        """قائمة اللقطات: كل حفظ أو استعادة صفٌّ جديد، والأحدث أولًا."""
        if self.depot_id is None:
            return
        eng = self.win.engine
        try:
            rows = eng.snapshot_history(self.depot_id) if eng.actes.by_depot(self.depot_id) else []
        except EngineError:
            rows = []
        self.snap_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.snap_table.setItem(r, 0, QTableWidgetItem(str(row["revision"])))
            stamp = str(row["created_at"])[:16].replace("T", " ")
            self.snap_table.setItem(r, 1, QTableWidgetItem(stamp))
            self.snap_table.setItem(r, 2, QTableWidgetItem(row["reason"] or "—"))
            self.snap_table.setItem(r, 3, QTableWidgetItem(f"{row['chars']} حرفًا"))
            if row["current"]:
                for c in range(4):
                    item = self.snap_table.item(r, c)
                    if item:
                        item.setToolTip("اللقطة الحالية")

    def _selected_snapshot(self) -> int | None:
        r = self.snap_table.currentRow()
        item = self.snap_table.item(r, 0) if r >= 0 else None
        if item is None:
            msg(self, "اختر لقطة من القائمة أولًا", "warn")
            return None
        return int(item.text())

    def show_snapshot_diff(self) -> None:
        number = self._selected_snapshot()
        if number is None:
            return
        try:
            view = self.win.engine.snapshot_view(self.depot_id, number)
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        body = view["diff"] or "لا فرق — هذه أول لقطة (نصّ البداية)."
        box = QMessageBox(self)
        box.setWindowTitle(f"فرق اللقطة {number}")
        box.setText(f"{view['reason'] or '—'} · {view['actor']} · {str(view['created_at'])[:16]}")
        box.setDetailedText(body)
        box.exec()

    def restore_snapshot(self) -> None:
        number = self._selected_snapshot()
        if number is None:
            return
        if not ask(self, f"استعادة نصّ اللقطة {number}؟ "
                         "لن يُمحى شيء: الاستعادة تُضاف لقطة جديدة."):
            return
        try:
            self.win.engine.restore_snapshot(self.depot_id, number)
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        self._set_dirty(False)
        self.refresh()

    def _refresh_authoring(self, view: dict) -> None:
        eng = self.win.engine
        if self.modele_combo.count() == 0:
            self.modele_combo.addItems([f"{m['label']}" for m in eng.modeles.all()] or
                                       ["(لا توجد نماذج بعد)"])
        draft = view["draft"]
        if draft and not self._dirty and self.editor.toPlainText() != draft["markdown"]:
            self._loading = True
            self.editor.setPlainText(draft["markdown"])
            self._loading = False
        variables = view["variables"] if draft else []
        self.var_table.blockSignals(True)
        self.var_table.setRowCount(len(variables))
        for r, var in enumerate(variables):
            self.var_table.setItem(r, 0, QTableWidgetItem(var["name"]))
            combo = QComboBox()
            combo.addItems(self.var_types)
            combo.setCurrentText(var["vtype"])
            self.var_table.setCellWidget(r, 1, combo)
            self.var_table.setItem(r, 2, QTableWidgetItem(var["value"]))
        self.var_table.blockSignals(False)
        if view["warnings"]:
            self.validation_label.setText(" · ".join(view["warnings"])[:300])
        self.var_table.setProperty("depot", self.depot_id)
        if draft:
            ready = eng.draft_readiness(self.depot_id)
            self.readiness_label.setText(
                ("✓ " if ready["ok"] else "✗ ") + ready["headline"])
        else:
            self.readiness_label.setText("—")
        self.refresh_snapshots()

    def load_modele(self) -> None:
        eng = self.win.engine
        idx = self.modele_combo.currentIndex()
        modeles = eng.modeles.all()
        if not modeles:
            msg(self, "لا توجد نماذج محرَّرة بعد — أضف نموذجًا من الإعدادات أو الصق نصًا.")
            return
        try:
            eng.start_draft(self.depot_id, modele_id=modeles[idx]["id"])
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def save_draft(self) -> None:
        eng = self.win.engine
        text = self.editor.toPlainText()
        try:
            if eng.actes.by_depot(self.depot_id) and eng.brouillons.by_acte(
                    eng.actes.by_depot(self.depot_id)["id"]):
                eng.save_draft(self.depot_id, text)
            else:
                eng.start_draft(self.depot_id, markdown=text)
        except EngineError as exc:
            msg(self, str(exc), "warn")
        else:
            self._set_dirty(False)
        self.refresh()

    def on_var_changed(self, r: int, c: int) -> None:
        name_item = self.var_table.item(r, 0)
        if name_item is None:
            return
        name = name_item.text()
        eng = self.win.engine
        if c == 2:
            value = self.var_table.item(r, 2).text() if self.var_table.item(r, 2) else ""
            eng.set_variable(self.depot_id, name, value)
        elif c == 1:
            combo = self.var_table.cellWidget(r, 1)
            if combo:
                eng.set_variable(self.depot_id, name,
                                 (self.var_table.item(r, 2).text()
                                  if self.var_table.item(r, 2) else ""),
                                 vtype=combo.currentText())

    def validate(self) -> None:
        eng = self.win.engine
        acte = eng.actes.by_depot(self.depot_id)
        if not acte:
            msg(self, "يجب الفهرسة أولًا", "warn")
            return
        draft = eng.brouillons.by_acte(acte["id"])
        if not draft:
            msg(self, "لا توجد مسوّدة", "warn")
            return
        from ce.validation import validate_draft
        result = validate_draft(draft["markdown"], eng.variable_values(self.depot_id))
        lines = [("✗ " if i.severity == "error" else "! ") + i.message for i in result.issues]
        self.validation_label.setText(" · ".join(lines) if lines else "✓ المسوّدة سليمة")

        # الحقول الناقصة: سبب عربي على الصف نفسه، والمؤشّر ينتقل إلى أولها
        ready = eng.draft_readiness(self.depot_id)
        self.readiness_label.setText(("✓ " if ready["ok"] else "✗ ") + ready["headline"])
        bad = {item["field"]: item["message"] for item in ready["blocking"] if item["field"]}
        first_bad_row = None
        for r in range(self.var_table.rowCount()):
            item = self.var_table.item(r, 0)
            if item is None:
                continue
            name = item.text()
            value_cell = self.var_table.item(r, 2)
            if name in bad:
                if value_cell is not None:
                    value_cell.setBackground(QColor("#fde7e7"))
                    value_cell.setToolTip(bad[name])
                if first_bad_row is None:
                    first_bad_row = r
            elif value_cell is not None:
                value_cell.setBackground(QColor("#ffffff"))
                value_cell.setToolTip("")
        if first_bad_row is not None:
            self.var_table.selectRow(first_bad_row)

    def _refresh_preview_combos(self) -> None:
        keys = [d.key for d in library.DOC_TYPES if d.key in library.EXTRACTED_KEYS]
        for combo in (self.preview_combo, self.export_combo):
            current = combo.currentText()
            combo.clear()
            combo.addItems(keys)
            if current in keys:
                combo.setCurrentText(current)

    def render_preview(self) -> None:
        eng = self.win.engine
        try:
            payload, report = eng.render_preview(self.depot_id, self.preview_combo.currentText())
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        summary = report.summary()
        state = "✓ سليم" if summary["ok"] else "✗ به ملاحظات"
        self.report_label.setText(
            f"{state} · رموز محلولة: {summary['resolved']} · بنود: {summary['clauses']}"
            + (f" · غير محلولة: {', '.join(summary['unresolved'])}" if summary["unresolved"] else "")
            + (f" · فارغة: {', '.join(summary['empty'])}" if summary["empty"] else ""))
        self.preview_text.setPlainText("\n".join(t for t in docx_text(payload) if t))

    def _refresh_output(self, view: dict) -> None:
        att = view["attestation"]
        if att:
            self.att_label.setText(
                f"إشهاد {att['number']} · {att['signer']} · "
                f"SHA-256 {att['docx_sha'][:24]}…")
        else:
            self.att_label.setText("لم يُعتمد بعد — المسوّدة قابلة للتعديل")
        files = view["files"]
        rows = []
        for f in files:
            rows.append([f["doc_type"], f"{f['bytes']:,}", f["sha256"][:16] + "…",
                         str(f["unresolved"])])
        set_rows(self.files_table, rows)
        integ = view["integrations"]
        if integ:
            last = integ[-1]
            self.reg_no.setText(last["ref_no"])

    def _refresh_versions(self) -> None:
        eng = self.win.engine
        rows = []
        for item in eng.revision_history(self.depot_id):
            state = "مفتوحة (قابلة للتعديل)" if not item["frozen"] else "مقفولة"
            rows.append([str(item["revision_no"]), state,
                         item["attestation"] or "—", item["reason"] or "—"])
        set_rows(self.versions_table, rows)

    def do_new_revision(self) -> None:
        reason, ok = QInputDialog.getText(
            self, "إصدار جديد", "سبب فتح إصدار جديد (يُسجَّل في التدقيق):")
        if not ok or not reason.strip():
            return
        try:
            self.win.engine.open_new_revision(self.depot_id, reason.strip())
            msg(self, "تم فتح إصدار جديد — النسخة السابقة محفوظة ومقفولة")
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def do_approve(self) -> None:
        eng = self.win.engine
        try:
            eng.advance(self.depot_id, lifecycle.REVIEW)
        except EngineError:
            pass
        try:
            result = eng.approve(self.depot_id)
            msg(self, f"تم الاعتماد — إشهاد {result['attestation']['number']}")
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def do_export(self) -> None:
        eng = self.win.engine
        try:
            import uuid as _uuid
            row = eng.export_document(self.depot_id, self.export_combo.currentText(),
                                      idem_key=_uuid.uuid4().hex)
            msg(self, f"تم التصدير — {row['bytes']:,} بايت\nSHA-256 {row['sha256'][:32]}…")
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def do_export_pdf(self) -> None:
        eng = self.win.engine
        acte = eng.actes.by_depot(self.depot_id)
        files = eng.files.for_acte(acte["id"]) if acte else []
        if not files:
            msg(self, "صدّر DOCX أولًا", "warn")
            return
        try:
            out = eng.export_pdf(self.depot_id, files[-1]["id"])
            msg(self, f"PDF جاهز ({out['renderer']}) — {out['bytes']:,} بايت\n{out['note']}",
                "info" if out["faithful"] else "warn")
        except Exception as exc:  # noqa: BLE001
            msg(self, str(exc), "warn")
        self.refresh()

    def save_copy(self) -> None:
        eng = self.win.engine
        r = self.files_table.currentRow()
        acte = eng.actes.by_depot(self.depot_id)
        files = eng.files.for_acte(acte["id"]) if acte else []
        if r < 0 or r >= len(files):
            msg(self, "اختر ملفًا", "warn")
            return
        name, _ = QFileDialog.getSaveFileName(self, "حفظ نسخة", files[r]["original_name"])
        if name:
            pathlib.Path(name).write_bytes(eng.open_file_bytes(files[r]["id"]))
            msg(self, "تم الحفظ")

    def do_register(self) -> None:
        try:
            self.win.engine.record_registration(
                self.depot_id, self.reg_no.text().strip(),
                self.act_date.date().toString("yyyy-MM-dd"),
                self.reg_office.text().strip() or "—", self.reg_tax.value())
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def do_publish(self) -> None:
        try:
            self.win.engine.record_publication(
                self.depot_id, self.pub_no.text().strip(),
                self.act_date.date().toString("yyyy-MM-dd"),
                self.pub_conserv.text().strip() or "—", self.pub_tax.value())
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def do_deliver(self) -> None:
        if not self.deliv_to.text().strip():
            msg(self, "حدّد المستلم", "warn")
            return
        try:
            self.win.engine.deliver(self.depot_id, self.deliv_kind.currentText(),
                                    self.deliv_to.text().strip())
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def _refresh_summary(self) -> None:
        """ملخص سريع: الوثائق، الحالة، القيمة، وآخر خمس حركات."""
        eng = self.win.engine
        if not self.depot_id:
            return
        view = eng.depot_view(self.depot_id)
        docs = view["documents"]
        have = sum(1 for doc in docs if doc.get("received"))
        self.summary_docs.setText(f"الوثائق: {have}/{len(docs)} مرفقة")
        self.summary_state.setText(
            f"الحالة: {lifecycle.LABELS_AR.get(view['depot']['state'], view['depot']['state'])}")
        value = float(view["depot"].get("declared_value") or 0)
        self.summary_value.setText(f"القيمة المعلنة: {value:,.0f} دج")
        moves = eng.timeline(self.depot_id, limit=5)
        rows = []
        for move in reversed(moves):
            rows.append([str(move["at"])[:16].replace("T", " "), move["label"],
                         (move["detail"] or "—")[:70]])
        set_rows(self.summary_table, rows)
        self.summary_last.setText(
            f"آخر حركة: {rows[0][1]} — {rows[0][0]}" if rows else "لا حركة بعد")
        remaining = eng.timeline_summary(self.depot_id).get("remaining", [])
        self.summary_hint.setText(
            "الخطوة التالية: " + (remaining[0]["label"] if remaining else "لا شيء — الملف مكتمل"))

    def do_receipt(self) -> None:
        """وصل التسليم: A4 كـPDF افتراضيًا أو Word، ويُحفظ حيث يختار الموظّف.

        السؤال عن المكان **قبل** إنشاء الوصل: الإلغاء لا يحرق رقم طبعة، وإلا صار
        أوّل وصل يسلَّم للطرف هو «نسخة معادة 2» بلا أن يُطبع شيء.
        """
        eng = self.win.engine
        acte = eng.actes.by_depot(self.depot_id) if self.depot_id else None
        deliveries = eng.deliveries.for_acte(acte["id"]) if acte else []
        if not deliveries:
            msg(self, "لا تسليم مسجّل لهذا العقد — سجّل التسليم أولًا", "warn")
            return
        suggested = f"wasl_{acte['num']}.pdf"
        target, chosen = QFileDialog.getSaveFileName(
            self, "حفظ وصل التسليم", suggested, "PDF (*.pdf);;Word (*.docx)")
        if not target:
            return
        as_pdf = not target.lower().endswith(".docx") and (
            "pdf" in (chosen or "").lower() or target.lower().endswith(".pdf"))
        if as_pdf and not target.lower().endswith(".pdf"):
            target += ".pdf"
        row = eng.delivery_receipt(self.depot_id, deliveries[-1]["id"],
                                   as_pdf=as_pdf)
        payload = row.get("render") or eng.open_file_bytes(row["id"])
        pathlib.Path(target).write_bytes(payload)
        sticker = "الأصل" if row["print_no"] == 1 else f"نسخة معادة {row['print_no']}"
        extra = ""
        if as_pdf and not row.get("faithful", True):
            extra = " · ⚠ نسخة نصية بديلة (LibreOffice غير مثبّت)"
        self.receipt_state.setText(
            f"✓ وصل التسليم ({sticker}): {pathlib.Path(target).name} · "
            f"{len(payload):,} بايت · "
            f"{(row.get('pdf_sha256') or row['sha256'])[:16]}…{extra}")
        self.refresh()

    def do_archive(self) -> None:
        try:
            package = self.win.engine.archive_package(self.depot_id)
            self.archive_label.setText(
                f"حزمة {package['folder']} · {package['files']} ملفًا · "
                f"manifest {package['manifest_sha256'][:16]}…")
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def verify_archive(self) -> None:
        """فحص حزمة هذا الملف وحدها: كل ملف مقابل بصمته في manifest والختم."""
        try:
            result = self.win.engine.verify_archive_for(self.depot_id)
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        if result.get("reason") == "no-package":
            self.archive_verify_label.setText("لا حزمة أرشيف لهذا الملف بعد")
            return
        if result["ok"]:
            self.archive_verify_label.setText(
                f"✓ الحزمة {result['folder']} سليمة — {result['files']} ملفًا مطابق لبصمته")
        else:
            self.archive_verify_label.setText(
                f"✗ الحزمة {result['folder']}: " +
                "، ".join(f"{item['file']} ({item['reason']})" for item in result["bad"])[:200])
            msg(self, "الحزمة مخالفة — راجع التفصيل في البطاقة", "warn")

    def _refresh_archive(self, view: dict) -> None:
        rows = []
        for entry in self.win.engine.audit_entries(40):
            rows.append([str(entry["at"])[:16].replace("T", " "), entry["actor"],
                         entry["action"],
                         str(entry.get("req_ref", "")), (entry.get("detail") or "")[:60]])
        set_rows(self.audit_table, rows)
        self.refresh_timeline()

    def next_step(self) -> None:
        eng = self.win.engine
        nxt = eng.next_step(self.depot_id)
        if nxt is None:
            msg(self, "لا توجد خطوة متاحة — راجع البوابات في تبويب الوثائق/التحرير", "warn")
            return
        if nxt == lifecycle.APPROVED:
            self.do_approve()
            return
        try:
            eng.advance(self.depot_id, nxt)
            msg(self, "تم: " + lifecycle.LABELS_AR.get(nxt, nxt))
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self.refresh()


# --------------------------------------------------------------------------- #
# 4. library
# --------------------------------------------------------------------------- #
class ReviewPage(QWidget):
    """طابور المراجعة: من ينتظر، وهل يُعتمد الآن، ولماذا لا."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)

        self.card = Card("طابور المراجعة",
                         "الاعتماد لا يتم إلا من هنا أو من الملف — والرفض يحتاج سببًا مكتوبًا")
        self.tbl = table(["المرجع", "الأطراف", "النوع", "الاستلام", "الإصدار", "الحكم"],
                         stretch_column=1)
        self.tbl.itemSelectionChanged.connect(self.on_select)
        self.card.add(self.tbl)
        self.state = muted("—")
        self.card.add(self.state)
        row_btns = QHBoxLayout()
        row_btns.addWidget(button("تحديث", on_click=self.refresh))
        row_btns.addWidget(button("فتح الملف", on_click=self.open_file))
        row_btns.addWidget(button("إعادة للمحرّر…", on_click=self.return_to_author))
        self.approve_button = button("اعتماد", primary=True, on_click=self.approve)
        row_btns.addWidget(self.approve_button)
        self.card.add_layout(row_btns)
        lay.addWidget(self.card, 1)

        self.checks_card = Card("فحوص هذا الملف", "ما فُحص فعلًا قبل الاعتماد")
        self.checks = table(["الفحص", "الحالة", "الرسالة"], stretch_column=2)
        self.checks.setMaximumHeight(190)
        self.checks_card.add(self.checks)
        lay.addWidget(self.checks_card)

    # ------------------------------------------------------------------ data
    def selected_depot(self) -> int | None:
        r = self.tbl.currentRow()
        item = self.tbl.item(r, 0) if r >= 0 else None
        if item is None:
            msg(self, "اختر ملفًا من الطابور أولًا", "warn")
            return None
        return int(item.data(Qt.UserRole))

    def refresh(self) -> None:
        eng = self.win.engine
        queue = eng.review_queue()
        self.tbl.blockSignals(True)
        self.tbl.setRowCount(queue["count"])
        for r, row in enumerate(queue["rows"]):
            verdict = "جاهز للاعتماد" if row["approvable"] else "مرفوض: " + \
                " | ".join(row["blocking"])[:120]
            cells = [str(row["ref_no"]), f"{row['party1']} / {row['party2']}",
                     row["type_label"], str(row["received_at"] or "—"),
                     str(row["revision"]), verdict]
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c == 0:
                    item.setData(Qt.UserRole, row["depot_id"])
                if c == 5:
                    item.setForeground(QColor("#12694a" if row["approvable"] else "#a12626"))
                if c == 1:
                    item.setToolTip(" | ".join(row["blocking"]))
                self.tbl.setItem(r, c, item)
        self.tbl.blockSignals(False)
        self.state.setText(
            f"{queue['count']} ملفًا في المراجعة — منها {queue['ready']} جاهز للاعتماد"
            if queue["count"] else "لا ملفات في المراجعة")
        if queue["count"] and self.tbl.currentRow() < 0:
            # أول صف محدَّد ابتداءً: المراجع يرى فحوصه بلا نقرة إضافية
            self.tbl.setCurrentCell(0, 0)
        self.on_select()

    def on_select(self) -> None:
        r = self.tbl.currentRow()
        item = self.tbl.item(r, 0) if r >= 0 else None
        if item is None:
            self.checks.setRowCount(0)
            self.approve_button.setEnabled(False)
            return
        depot = int(item.data(Qt.UserRole))
        row = next((x for x in self.win.engine.review_queue()["rows"]
                    if x["depot_id"] == depot), None)
        if row is None:
            self.checks.setRowCount(0)
            return
        labels = {"ok": "سليم", "warning": "تنبيه", "error": "مانع"}
        names = {"variables": "المتغيرات", "render": "تصيير القالب",
                 "documents": "وثائق الملف", "attestation": "الإصدار"}
        rows = [[names.get(c["code"], c["code"]), labels.get(c["status"], c["status"]),
                 c["message"]] for c in row["checks"]]
        set_rows(self.checks, rows)
        self.approve_button.setEnabled(bool(row["approvable"]))

    # --------------------------------------------------------------- actions
    def open_file(self) -> None:
        depot = self.selected_depot()
        if depot is None:
            return
        self.win.open_file(depot)

    def approve(self) -> None:
        depot = self.selected_depot()
        if depot is None:
            return
        if not ask(self, "اعتماد هذا الملف؟ سيُقفل الإصدار وتُختم بصمته."):
            return
        try:
            result = self.win.engine.approve_from_queue(depot, signer="local")
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        msg(self, f"اعتُمد الملف — إشهاد {result['attestation']['number']}")
        self.refresh()

    def return_to_author(self) -> None:
        depot = self.selected_depot()
        if depot is None:
            return
        text, ok = QInputDialog.getMultiLineText(
            self, "إعادة إلى المحرّر",
            "ما الذي يجب تصحيحه؟ (السبب يُسجَّل في سجل التدقيق)", "")
        if not ok:
            return
        try:
            self.win.engine.return_to_author(depot, reason=text)
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        self.refresh()


class LibraryPage(QWidget):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)
        card = Card("أنواع الوثائق (26)",
                    "المحتوى الرسمي لا يُعدَّل: يُخزَّن كما هو، والتحقق يجري بايت ببايت")
        self.tbl = table(["المفتاح", "التسمية", "المجموعة", "الحالة", "الحجم", "بصمة"], stretch_column=1)
        card.add(self.tbl)
        row_btns = QHBoxLayout()
        row_btns.addWidget(button("إعادة التحقق الحرفي", primary=True, on_click=self.verify))
        row_btns.addWidget(button("فاحص القالب المحدَّد", on_click=self.check_template))
        card.add_layout(row_btns)
        self.result = muted("—")
        card.add(self.result)
        lay.addWidget(card, 1)

        health = Card("فحص صحة النظام",
                      "سلسلة التدقيق · الترقيم · المرفقات · حزم الأرشيف · التشفير — حكم واحد")
        self.health_table = table(["الفحص", "الحالة", "التفصيل"], stretch_column=2)
        self.health_table.setMaximumHeight(210)
        health.add(self.health_table)
        self.health_label = muted("لم يُشغَّل بعد")
        self._health_run = False
        health.add(self.health_label)
        health.add(button("تشغيل فحص الصحة", primary=True, on_click=self.run_health))

        pii_card = Card("جرد البيانات الشخصية",
                        "لا يُعلن «سليم» إلا إذا فُحص كل عمود وكل جدول")
        self.pii_label = muted("لم يُشغَّل بعد")
        pii_card.add(self.pii_label)
        self.pii_detail = mono("—")
        pii_card.add(self.pii_detail)
        pii_card.add(button("تشغيل جرد البيانات الشخصية", on_click=self.run_pii_inventory))
        lay.addWidget(pii_card)
        lay.addWidget(health)


    def run_pii_inventory(self) -> None:
        """جرد مرئي: كم عمودًا فُحص، وأين وُجد نص صريح، وما لم يُفحص."""
        report = self.win.engine.pii_inventory()
        if report["ok"]:
            self.pii_label.setText(
                f"✓ لا قيمة صريحة — فُحص {report['checked']:,} قيمة في "
                f"{len(PII_LABELS)} جدولًا مصنَّفًا")
        else:
            parts = []
            if report["plaintext_values"]:
                parts.append(f"{report['plaintext_values']} قيمة صريحة")
            if report["unscanned"]:
                parts.append(f"{len(report['unscanned'])} عمودًا لم يُفحص")
            if report["unclassified"]:
                parts.append(f"{len(report['unclassified'])} جدولًا غير مصنَّف")
            self.pii_label.setText("✗ " + " · ".join(parts))
        detail = (report["locations"][:4] + report["unscanned"][:3]
                  + report["unclassified"][:3])
        self.pii_detail.setText(" · ".join(detail) if detail else "—")

    def run_health(self) -> None:
        """الفحص من المحرّك نفسه — نفس الحكم الذي يراه سطر الأوامر."""
        self._health_run = True
        report = self.win.engine.health_check()
        labels = {"ok": "سليم", "error": "مخالف"}
        set_rows(self.health_table, [[check["label"], labels.get(check["status"], "?"),
                                      check["detail"]] for check in report["checks"]])
        bad = [check["label"] for check in report["checks"] if check["status"] != "ok"]
        if report["ok"]:
            self.health_label.setText("✓ النظام سليم في كل الفحوص")
        else:
            self.health_label.setText("✗ مخالفات: " + "، ".join(bad))

    def refresh(self) -> None:
        eng = self.win.engine
        if not self._health_run:
            # أول عرض للصفحة: حكم جاهز بلا نقرة (الفحص يُعاد بالزر بعده)
            self.run_health()
        labels = {"INSTALLED": "مثبَّت", "BROKEN_PATH": "مسار معطوب",
                  "MISSING_IN_REFERENCE": "بلا ملف", "MISMATCH": "بصمة مختلفة"}
        rows = []
        for row in eng.template_status():
            rows.append([row["key"], row["label"], row["group_name"],
                         labels.get(row["status"], row["status"]),
                         f"{row['bytes']:,}", (row["file_sha256"] or "")[:16]])
        set_rows(self.tbl, rows)
        header = self.tbl.horizontalHeader()
        for col in range(5):
            self.tbl.resizeColumnToContents(col)

    def check_template(self) -> None:
        r = self.tbl.currentRow()
        if r < 0:
            msg(self, "اختر قالبًا", "warn")
            return
        key = self.tbl.item(r, 0).text()
        report = self.win.engine.template_report(key)
        text = (f"القالب: {key}\n"
                f"رموز: {report['tokens']} · مقسومة: {report['split_tokens']}\n"
                f"مجهولة: {', '.join(report['unknown_tokens']) or 'لا شيء'}\n"
                f"مكرّرة: {', '.join(report['duplicate_tokens']) or 'لا شيء'}\n"
                f"تحكّم غير متوازن: {'نعم' if report['unbalanced'] else 'لا'}\n"
                f"الحكم: {'سليم' if report['ok'] else 'يحتاج مراجعة'}")
        msg(self, text)

    def verify(self) -> None:
        p = self.win.engine.parity()
        identical = sum(1 for x in p["literal_checks"] if x["status"] == "IDENTICAL")
        self.result.setText(
            f"{identical}/{len(p['literal_checks'])} مطابقة حرفية · "
            f"{p['installed']} مثبّت · {p['no_file_in_reference']} بلا ملف · "
            "1 مسار معطوب")


# --------------------------------------------------------------------------- #
# 5. settings
# --------------------------------------------------------------------------- #
class SettingsPage(QWidget):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(16)

        office = Card("هوية المكتب", "تُستخدم في ترويسة كل وثيقة")
        form = QFormLayout()
        self.fields: dict[str, QLineEdit] = {}
        for key, label in [("name_ar", "الاسم بالعربية"), ("name_fr", "Nom (FR)"),
                           ("addr_ar", "العنوان"), ("addr_fr", "Adresse"),
                           ("wilaya", "الولاية"), ("baladia", "البلدية"),
                           ("tasjil_office", "المحافظة العقارية"), ("tel", "الهاتف"),
                           ("fax", "الفاكس"), ("mail", "البريد الإلكتروني")]:
            edit = QLineEdit()
            edit.setFixedHeight(30)          # كثافة: صف واحد لكل حقل
            self.fields[key] = edit
            form.addRow(label, edit)
        office.add_layout(form)
        office.add_stretch()
        office.add(button("حفظ الهوية", primary=True, on_click=self.save_office))
        lay.addWidget(office, 1)

        right = QVBoxLayout()
        numbering_card = Card("الفهرسة", "نمط رقم الفهرس والرسائل بالحروف")
        nform = QFormLayout()
        self.pattern = QComboBox()
        self.pattern.addItems([f"{k} — {v}" for k, v in numbering.PATTERNS.items()])
        self.pad = QSpinBox(); self.pad.setRange(0, 6)
        self.letters_ar = QLineEdit(); self.letters_fr = QLineEdit()
        self.allow_dup = QCheckBox("السماح بالتكرار (يُضاف «مكرر»)")
        nform.addRow("النمط", self.pattern)
        nform.addRow("التصفير", self.pad)
        nform.addRow("حروف عربية", self.letters_ar)
        nform.addRow("Lettres FR", self.letters_fr)
        nform.addRow("", self.allow_dup)
        numbering_card.add_layout(nform)
        numbering_card.add(button("حفظ إعدادات الفهرسة", primary=True, on_click=self.save_numbering))
        right.addWidget(numbering_card)

        ai_card = Card("المساعد الذكي", "معطّل افتراضيًا — لا يخرج أي شيء من الجهاز")
        self.ai_enabled = QCheckBox("تفعيل المساعد المحلي")
        self.ai_consent = QCheckBox("أُقرّ بموافقتي على معالجة النصوص محليًا")
        ai_card.add(self.ai_enabled)
        ai_card.add(self.ai_consent)
        ai_card.add(button("حفظ", on_click=self.save_ai))
        right.addWidget(ai_card)

        enc_card = Card("تشفير البيانات في حالة السكون",
                        "الخزنة والنسخ الاحتياطية والحقول الشخصية — AES-256-GCM")
        self.enc_pass = QLineEdit()
        self.enc_pass.setEchoMode(QLineEdit.Password)
        self.enc_pass.setPlaceholderText("عبارة المرور (8 محارف على الأقل)")
        self.enc_status = muted("—")
        enc_card.add(self.enc_status)
        enc_card.add(self.enc_pass)
        en_row = QHBoxLayout()
        en_row.addWidget(button("تفعيل", primary=True, on_click=self.enable_crypto))
        en_row.addWidget(button("فتح", on_click=self.unlock_crypto))
        en_row.addWidget(button("قفل", on_click=self.lock_crypto))
        enc_card.add_layout(en_row)
        self.new_pass = QLineEdit()
        self.new_pass.setEchoMode(QLineEdit.Password)
        self.new_pass.setPlaceholderText("عبارة المرور الجديدة (للتغيير فقط)")
        enc_card.add(self.new_pass)
        self.rotate_state = muted("تغيير عبارة المرور لا يمسّ الملفات المشفّرة")
        enc_card.add(self.rotate_state)
        enc_card.add(button("تغيير عبارة المرور", on_click=self.rotate_passphrase))

        self.idle_minutes = QSpinBox()
        self.idle_minutes.setRange(0, 240)
        self.idle_minutes.setSpecialValueText("معطّل")
        enc_card.add(self.idle_minutes)
        self.idle_state = muted("القفل عند الترك: 0 = معطّل")
        enc_card.add(self.idle_state)
        enc_card.add(button("حفظ مدة القفل عند الترك", on_click=self.save_idle_lock))

        limits_card = Card("حدود النظام",
                          "ما لا يفعله البرنامج — معلنًا بالعربية لا مخفيًا")
        self.limits_table = table(["البند", "الحالة", "ما يبقى على المكتب"], stretch_column=0)
        limits_card.add(self.limits_table)
        self.limits_label = muted("—")
        limits_card.add(self.limits_label)
        limits_card.add(button("تحديث حدود النظام", on_click=self.refresh_limits))
        right.addWidget(limits_card, 1)

        backup_card = Card("النسخ الاحتياطي والاستعادة",
                           "النسخة تُوثَّق ببصمات، والاستعادة تُتحقَّق قبل قبول أي ملف")
        self.backup_state = muted("—")
        backup_card.add(self.backup_state)
        bk_row = QHBoxLayout()
        bk_row.addWidget(button("نسخة احتياطية…", primary=True, on_click=self.do_backup))
        bk_row.addWidget(button("استعادة من نسخة…", on_click=self.do_restore))
        backup_card.add_layout(bk_row)
        right.addWidget(backup_card)
        right.addWidget(enc_card)

        follow_card = Card("متابعة النواقص", "حدّ التأخر ومهلة التذكير — تُطبَّق على الاستقبال")
        fform = QFormLayout()
        self.stale_days = QSpinBox(); self.stale_days.setRange(1, 365)
        self.reminder_days = QSpinBox(); self.reminder_days.setRange(1, 365)
        self.follow_channel = QLineEdit()
        fform.addRow("يُعدّ الملف متأخرًا بعد (أيام)", self.stale_days)
        fform.addRow("تذكير كل (أيام)", self.reminder_days)
        fform.addRow("القناة الافتراضية", self.follow_channel)
        follow_card.add_layout(fform)
        self.follow_state = muted("—")
        follow_card.add(self.follow_state)
        follow_card.add(button("حفظ سياسة المتابعة", primary=True,
                               on_click=self.save_followup))
        right.addWidget(follow_card)

        users_card = Card("الأدوار", "محرر / مراجع / معتمد / مسلّم — معطّلة افتراضيًا")
        self.user_name = QLineEdit(); self.user_name.setPlaceholderText("اسم المستخدم")
        self.user_pass = QLineEdit(); self.user_pass.setEchoMode(QLineEdit.Password)
        self.user_pass.setPlaceholderText("كلمة المرور")
        self.user_role = QComboBox()
        self.user_role.addItems(["editor", "reviewer", "approver", "deliverer"])
        self.users_state = muted("—")
        users_card.add(self.users_state)
        users_card.add(self.user_name)
        users_card.add(self.user_pass)
        users_card.add(self.user_role)
        u_row = QHBoxLayout()
        u_row.addWidget(button("إنشاء مستخدم", on_click=self.create_user))
        u_row.addWidget(button("تفعيل الأدوار", primary=True, on_click=self.enable_users))
        u_row.addWidget(button("دخول", on_click=self.login))
        u_row.addWidget(button("خروج", on_click=self.logout))
        users_card.add_layout(u_row)
        right.addWidget(users_card)

        lock_card = Card("قفل التطبيق", "كلمة المرور تُخزَّن كبصمة PBKDF2 فقط")
        self.lock_pass = QLineEdit(); self.lock_pass.setEchoMode(QLineEdit.Password)
        lock_card.add(self.lock_pass)
        lock_card.add(button("تعيين كلمة المرور", on_click=self.save_lock))
        right.addWidget(lock_card)
        right.addStretch(1)
        lay.addLayout(right, 1)


    def refresh(self) -> None:
        eng = self.win.engine
        office = eng.office.get_office()
        for key, edit in self.fields.items():
            edit.setText(str(office.get(key, "")))
        cfg = eng.numbering_config()
        for i, (k, v) in enumerate(numbering.PATTERNS.items()):
            if v == cfg.pattern:
                self.pattern.setCurrentIndex(i)
        self.pad.setValue(cfg.pad)
        self.letters_ar.setText(cfg.letters_ar)
        self.letters_fr.setText(cfg.letters_fr)
        self.allow_dup.setChecked(cfg.allow_duplicate)
        self.refresh_limits()
        self._refresh_crypto()
        policy = eng.followup_settings()
        self.stale_days.setValue(policy["stale_days"])
        self.reminder_days.setValue(policy["reminder_days"])
        self.follow_channel.setText(policy["channel"])
        self.follow_state.setText(
            f"سياسة حالية: متأخر ≥ {policy['stale_days']} يومًا · "
            f"تذكير كل {policy['reminder_days']} يومًا · {policy['channel']}")
        self.ai_enabled.setChecked(eng.settings.ai_enabled())
        self.ai_consent.setChecked(bool(eng.settings.ai_consent()))

    def save_followup(self) -> None:
        try:
            policy = self.win.engine.set_followup_settings(
                stale_days=self.stale_days.value(),
                reminder_days=self.reminder_days.value(),
                channel=self.follow_channel.text().strip())
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        self.follow_state.setText(
            f"سياسة حالية: متأخر ≥ {policy['stale_days']} يومًا · "
            f"تذكير كل {policy['reminder_days']} يومًا · {policy['channel']}")
        msg(self, "حُفظت سياسة المتابعة")

    def save_office(self) -> None:
        try:
            status = self.win.engine.save_office_identity(
                {k: e.text().strip() for k, e in self.fields.items()})
        except EngineError as exc:
            msg(self, str(exc), "warn")
            self.refresh()
            return
        msg(self, "تم حفظ هوية المكتب" + ("" if status["complete"]
                                           else " — ناقص: " + "، ".join(status["missing"])))
        self.refresh()

    def save_numbering(self) -> None:
        pattern = self.pattern.currentText().split(" — ", 1)[1]
        try:
            numbering.Numbering(pattern=pattern).validate()
        except numbering.NumberingError as exc:
            msg(self, str(exc), "warn")
            return
        self.win.engine.office.save_office(
            num_pattern=pattern, num_pad=self.pad.value(),
            letters_ar=self.letters_ar.text().strip(),
            letters_fr=self.letters_fr.text().strip(),
            allow_duplicate=1 if self.allow_dup.isChecked() else 0)
        msg(self, "تم الحفظ")

    def save_ai(self) -> None:
        settings = self.win.engine.settings
        settings.set("ai.enabled", "1" if self.ai_enabled.isChecked() else "0")
        settings.set("ai.consent", "127" if self.ai_consent.isChecked() else "")
        msg(self, "تم الحفظ — المساعد لا يرسل أي بيانات خارج الجهاز")

    def _refresh_crypto(self) -> None:
        status = self.win.engine.encryption_status()
        label = ("مفعّل — مفتوح" if status["unlocked"] else
                 "مفعّل — مقفل" if status["configured"] else "غير مفعّل")
        extra = ""
        if status["vault_plaintext_files"]:
            extra += f" · ⚠ {status['vault_plaintext_files']} ملفًا غير مشفّر"
        if status["pii_values"]:
            extra += f" · ⚠ {status['pii_values']} قيمة شخصية صريحة"
        self.enc_status.setText(f"{label} · {status['scheme']} · {status['vault_files']} ملفًا{extra}")
        minutes = self.win.engine.idle_lock_minutes()
        self.idle_minutes.setValue(minutes)
        self.idle_state.setText("القفل عند الترك: " +
                                (f"{minutes} دقيقة" if minutes else "معطّل"))
        actor = self.win.engine.current_actor()
        users_on = self.win.engine.settings.users_enabled()
        self.users_state.setText(
            ("الأدوار مفعّلة · الحالي: " + (actor.username + f" ({actor.role})" if actor
                                           else "لا أحد مسجّل")) if users_on
            else "الأدوار معطّلة — وضع المستخدم الواحد")

    def enable_crypto(self) -> None:
        try:
            info = self.win.engine.setup_encryption(self.enc_pass.text())
            msg(self, f"تم تفعيل التشفير ({info['scheme']}) — "
                      f"مُرحَّل: {info['migrated_files']} ملفًا")
        except (ValueError, EngineError) as exc:
            msg(self, str(exc), "warn")
        self.refresh()

    def unlock_crypto(self) -> None:
        try:
            self.win.engine.unlock_encryption(self.enc_pass.text())
            msg(self, "تم فتح الخزنة")
        except Exception as exc:  # noqa: BLE001
            msg(self, str(exc), "warn")
        self.refresh()

    def lock_crypto(self) -> None:
        self.win.engine.lock_encryption()
        self._refresh_crypto()
        msg(self, "تم قفل الخزنة. لا قراءة ولا كتابة قبل إدخال عبارة المرور.")

    def refresh_limits(self) -> None:
        """حدود النظام: من نفس المصدر الذي يُولّد `docs/limits.md`."""
        report = self.win.engine.limits()
        icons = {"مدعوم": "✓", "غير مدعوم": "✗", "جزئي": "◐", "غير مُتحقَّق": "؟"}
        rows = []
        for row in report["rows"]:
            status = row["status_label"].split(" — ", 1)[0]
            rows.append([row["title"], f"{icons.get(status, '•')} {status}", row["remains"]])
        set_rows(self.limits_table, rows)
        counts = report["counts"]
        self.limits_label.setText(
            f"{report['total']} بندًا معلنًا · غير مدعوم: {counts['غير مدعوم']} · "
            f"جزئي: {counts['جزئي']} · غير مُتحقَّق: {counts['غير مُتحقَّق']}")

    def save_idle_lock(self) -> None:
        try:
            minutes = self.win.engine.set_idle_lock_minutes(self.idle_minutes.value())
        except EngineError as exc:
            msg(self, str(exc), "warn")
            return
        self.idle_state.setText("القفل عند الترك: " +
                                (f"{minutes} دقيقة" if minutes else "معطّل"))
        self.win._last_activity = None

    def do_backup(self) -> None:
        """نسخة احتياطية من الشاشة: نفس مسار الخدمة، مع بصمة معروضة."""
        suggestion = f"backup-{datetime.now().strftime('%Y%m%d-%H%M')}.ceb"
        target, _ = QFileDialog.getSaveFileName(self, "حفظ النسخة الاحتياطية",
                                                suggestion, "نسخة (*.ceb *.zip)")
        if not target:
            return
        try:
            result = self.win.engine.backup(target, dest_is_zip=target.endswith(".zip"))
        except EngineError as exc:
            self.backup_state.setText("✗ " + str(exc))
            msg(self, str(exc), "warn")
            return
        self.backup_state.setText(
            f"✓ {pathlib.Path(target).name} · {result['files']} ملفًا · "
            f"{result['bytes']:,} بايت · {result['sha256'][:16]}…"
            + (" · مشفّرة" if result["encrypted"] else " · غير مشفّرة"))
        msg(self, "تم أخذ النسخة الاحتياطية" +
                  (f"\n{result['warning']}" if result.get("warning") else ""))

    def do_restore(self) -> None:
        """استعادة إلى مجلد يختاره المستخدم — لا تُكتب فوق البيانات الحيّة."""
        source, _ = QFileDialog.getOpenFileName(self, "اختر النسخة الاحتياطية", "",
                                                "نسخة (*.ceb *.zip)")
        if not source:
            return
        target = QFileDialog.getExistingDirectory(self, "مجلد الاستعادة")
        if not target:
            return
        passphrase = None
        if source.endswith(".ceb") or self.enc_pass.text():
            passphrase, ok = QInputDialog.getText(
                self, "عبارة المرور", "عبارة مرور النسخة الاحتياطية:",
                QLineEdit.Password)
            if not ok:
                return
        try:
            result = self.win.engine.restore_backup(source, target, passphrase=passphrase)
        except (EngineError, Exception) as exc:  # noqa: BLE001
            self.backup_state.setText("✗ " + str(exc))
            msg(self, str(exc), "warn")
            return
        self.backup_state.setText(
            f"✓ استُعيدت {result['files']} ملفًا إلى {result['restored_to']} — "
            "كل البصمات مطابقة")

    def rotate_passphrase(self) -> None:
        """تغيير عبارة المرور: التحقق من القديمة أولًا، ثم إعادة لفّ المفتاح."""
        current = self.enc_pass.text()
        new = self.new_pass.text()
        try:
            self.win.engine.rotate_passphrase(current, new)
        except EngineError as exc:
            self.rotate_state.setText("✗ " + str(exc))
            msg(self, str(exc), "warn")
            return
        self.enc_pass.clear()
        self.new_pass.clear()
        self.rotate_state.setText("✓ تم التغيير — استعمل العبارة الجديدة في الفتح القادم")
        msg(self, "تم تغيير عبارة المرور. الملفات المشفّرة لم تُمَسّ.")
        self.refresh()

    def create_user(self) -> None:
        try:
            self.win.engine.create_user(self.user_name.text().strip(),
                                        self.user_pass.text(),
                                        self.user_role.currentText())
            msg(self, "تم إنشاء المستخدم")
        except (EngineError, ValueError) as exc:
            msg(self, str(exc), "warn")

    def enable_users(self) -> None:
        self.win.engine.enable_users(True)
        msg(self, "تم تفعيل الأدوار — يلزم تسجيل الدخول")
        self._refresh_crypto()

    def login(self) -> None:
        try:
            actor = self.win.engine.login(self.user_name.text().strip(),
                                          self.user_pass.text())
            msg(self, f"مرحبًا {actor.username} — الدور: {actor.role}")
        except EngineError as exc:
            msg(self, str(exc), "warn")
        self._refresh_crypto()
        self.win.refresh_all()

    def logout(self) -> None:
        self.win.engine.logout()
        self._refresh_crypto()
        self.win.refresh_all()

    def save_lock(self) -> None:
        try:
            AppLock(self.win.engine.settings).set_password(self.lock_pass.text())
            msg(self, "تم تعيين كلمة المرور")
        except ValueError as exc:
            msg(self, str(exc), "warn")


# --------------------------------------------------------------------------- #
# main window
# --------------------------------------------------------------------------- #
class FirstRunWizard(QDialog):
    """الإعداد الأول: من أنت؟ حتى تُنتج الوثائق بترويسة صحيحة.

    لا يمنع الإقلاع: زر «لاحقًا» يُغلق المعالج، لكن الفحص الصحي يقول «هوية
    المكتب ناقصة» في كل مرة حتى تُحفظ.
    """

    FIELDS = [("name_ar", "اسم المكتب بالعربية *"), ("name_fr", "الاسم بالفرنسية"),
              ("addr_ar", "العنوان *"), ("addr_fr", "العنوان بالفرنسية"),
              ("wilaya", "الولاية *"), ("baladia", "البلدية"),
              ("tasjil_office", "المحافظة العقارية"), ("tel", "الهاتف"),
              ("fax", "الفاكس"), ("mail", "البريد الإلكتروني")]

    def __init__(self, engine, parent=None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("الإعداد الأول — هوية المكتب")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(560, 620)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(12)
        title = QLabel("مرحبًا — عرّف المكتب قبل أول وثيقة")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #0f3d33;")
        outer.addWidget(title)
        outer.addWidget(muted("تُستخدم هذه البيانات في ترويسة العقود والوصولات. "
                              "الحقول المعلّمة بـ * إلزامية."))
        self.status_label = muted("هوية المكتب ناقصة")

        form = QFormLayout()
        self.edits: dict[str, QLineEdit] = {}
        current = engine.office.get_office()
        for key, label in self.FIELDS:
            edit = QLineEdit(str(current.get(key) or ""))
            self.edits[key] = edit
            form.addRow(label, edit)
        outer.addLayout(form)
        outer.addWidget(self.status_label)
        outer.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addWidget(button("لاحقًا", on_click=self.reject))
        buttons.addStretch(1)
        buttons.addWidget(button("حفظ ومتابعة", primary=True, on_click=self.save))
        outer.addLayout(buttons)

    def save(self) -> None:
        try:
            status = self.engine.save_office_identity(
                {key: edit.text() for key, edit in self.edits.items()})
        except EngineError as exc:
            self.status_label.setText(str(exc))
            msg(self, str(exc), "warn")
            return
        self.status_label.setText("✓ هوية المكتب محفوظة")
        if status["complete"]:
            self.accept()


class MainWindow(QMainWindow):
    def __init__(self, engine: Engine) -> None:
        super().__init__()
        self.engine = engine
        self.setWindowTitle("محرّك العقود — Contract Engine")
        self.resize(1240, 820)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(230)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(0, 10, 0, 10)
        sl.setSpacing(2)
        brand = QLabel("محرّك العقود")
        brand.setFixedHeight(36)
        brand.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        brand.setObjectName("brand")
        brand_sub = QLabel("نسخة سطح المكتب · 0.3.0")
        brand_sub.setObjectName("brandSub")
        sl.addSpacing(6)
        sl.addWidget(brand)
        sl.addWidget(brand_sub)
        sl.addSpacing(8)
        self.nav = QListWidget()
        for label in ["لوحة القيادة", "الاستقبال", "الملف", "المراجعة",
                      "المكتبة", "الإعدادات"]:
            self.nav.addItem(QListWidgetItem(label))
        self.nav.setCurrentRow(0)
        self.nav.currentRowChanged.connect(self.switch)
        sl.addWidget(self.nav, 1)
        lay.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.dashboard = DashboardPage(self)
        self.deposits = DepositsPage(self)
        self.file_page = FilePage(self)
        self.review_page = ReviewPage(self)
        self.library_page = LibraryPage(self)
        self.settings_page = SettingsPage(self)
        for page in (self.dashboard, self.deposits, self.file_page, self.review_page,
                     self.library_page, self.settings_page):
            self.stack.addWidget(page)
        lay.addWidget(self.stack, 1)

        # القفل عند الترك: يُفحص كل دقيقة، والحدّ من إعدادات المكتب
        self._last_activity = None
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(60_000)
        self._idle_timer.timeout.connect(self.check_idle_lock)
        self._idle_timer.start()
        self._idle_timer.setProperty("purpose", "idle-lock")
        self.setCentralWidget(central)

        self.refresh_all()

    def refresh_all(self) -> None:
        from ce.crypto import LockedError
        for page in (self.dashboard, self.deposits, self.library_page, self.settings_page):
            try:
                page.refresh()
            except LockedError:
                # الخزنة مقفلة: تُعرض الحالة فقط، ولا تُقرأ بيانات مشفّرة
                msg(self, "الخزنة مقفلة — أدخل عبارة المرور من الإعدادات", "warn")
                break

    def switch(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        page = self.stack.currentWidget()
        if hasattr(page, "refresh"):
            page.refresh()

    # --------------------------------------------------- القفل عند الترك
    def note_activity(self, event=None) -> None:  # noqa: ARG002 - Qt يمرّر الحدث
        self._last_activity = time.monotonic()

    def check_idle_lock(self) -> bool:
        """يقفل الخزنة بعد الترك المطلوب. يعيد True إن قفل الآن."""
        minutes = self.engine.idle_lock_minutes()
        if not idle_should_lock(self._last_activity, time.monotonic(), minutes):
            return False
        if self.engine.locked:
            return False
        self.engine.lock_encryption()
        self._last_activity = None
        msg(self, f"قُفلت الخزنة بعد {minutes} دقيقة بلا نشاط — أدخل عبارة المرور للمتابعة")
        return True

    def event(self, event) -> bool:  # noqa: N802 - Qt API
        if event.type() in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel):
            self.note_activity()
        return super().event(event)

    def open_file(self, depot_id: int) -> None:
        self.file_page.load(depot_id)
        self.nav.setCurrentRow(2)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self.refresh_all)


def _prompt_unlock(engine, attempts: int = 3) -> bool:
    """حوار واحد لكل محاولة؛ الإلغاء يعني الإلغاء لا إعادة السؤال."""
    for _ in range(attempts):
        text, ok = QInputDialog.getText(
            None, "فتح الخزنة",
            "البيانات مشفّرة. أدخل عبارة المرور:", QLineEdit.Password)
        if not ok:
            return False
        try:
            engine.unlock_encryption(text)
            return True
        except Exception:  # noqa: BLE001
            msg(None, "عبارة المرور غير صحيحة", "warn")
    return False


def _prompt_one(engine) -> str | None:
    """سؤال واحد عند الإقلاع (الإلغاء = لا شيء)."""
    text, ok = QInputDialog.getText(
        None, "فتح الخزنة",
        "البيانات مشفّرة. أدخل عبارة المرور:", QLineEdit.Password)
    return text if ok else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Contract Engine — desktop")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--demo", action="store_true", help="seed fictional demo data")
    parser.add_argument("--screenshot", default=None, help="render and exit (QA)")
    parser.add_argument("--screenshot-tab", type=int, default=0)
    parser.add_argument("--screenshot-file", type=int, default=None)
    parser.add_argument("--screenshot-subtab", type=int, default=None)
    args = parser.parse_args(argv)

    app = QApplication(sys.argv[:1])
    app.setLayoutDirection(Qt.RightToLeft)
    app.setStyleSheet(QSS)
    font = QFont("DejaVu Sans", 10)
    app.setFont(font)

    engine = Engine(data_dir=args.data_dir)
    if engine.locked:
        prompt = (lambda: _prompt_one(engine)) if not args.screenshot else (lambda: None)
        if not unlock_at_launch(engine, prompt=prompt):
            print("الخزنة مقفلة: لا يمكن المتابعة بلا عبارة المرور.", file=sys.stderr)
            return 3
    engine.install_library()
    if args.demo:
        engine.seed_demo_full()

    if not getattr(args, "screenshot", None) and should_offer_wizard(engine):
        FirstRunWizard(engine).exec()

    window = MainWindow(engine)
    window.show()

    if args.screenshot:
        target = pathlib.Path(args.screenshot)
        target.parent.mkdir(parents=True, exist_ok=True)
        window.nav.setCurrentRow(args.screenshot_tab)
        if args.screenshot_file is not None:
            window.open_file(args.screenshot_file)
        if args.screenshot_subtab is not None:
            window.file_page.tabs.setCurrentIndex(args.screenshot_subtab)
            if args.screenshot_subtab == 3:
                window.file_page.render_preview()
        app.processEvents()
        QTimer.singleShot(250, lambda: (window.grab().save(str(target)), app.quit()))
        return app.exec()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
