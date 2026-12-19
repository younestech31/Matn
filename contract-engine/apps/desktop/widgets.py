"""Reusable Qt widgets for the desktop shell (RTL, Arabic-first)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

STATE_COLORS = {
    "DEPOSIT": "#8a6d3b",
    "READY": "#1f6f8b",
    "INDEXED": "#2c6e49",
    "DRAFTED": "#2c6e49",
    "REVIEW": "#a1561b",
    "APPROVED": "#14532d",
    "EXPORTED": "#14532d",
    "REGISTERED": "#334155",
    "PUBLISHED": "#334155",
    "DELIVERED": "#334155",
    "ARCHIVED": "#4b5563",
}


class Card(QFrame):
    """A titled surface used everywhere in the shell."""

    def __init__(self, title: str = "", subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(10)
        if title:
            head = QLabel(title)
            head.setObjectName("cardTitle")
            self.body.addWidget(head)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("cardSubtitle")
            sub.setWordWrap(True)
            self.body.addWidget(sub)

    def add(self, widget: QWidget) -> QWidget:
        self.body.addWidget(widget)
        return widget

    def add_layout(self, layout) -> None:
        self.body.addLayout(layout)

    def add_stretch(self) -> None:
        """يطالب بالفراغ في نهاية البطاقة، فلا تتمدد الحقول لتملأ ارتفاعها."""
        self.body.addStretch(1)


class Badge(QLabel):
    def __init__(self, text: str = "", color: str = "#334155", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("badge")
        self.setAlignment(Qt.AlignCenter)
        self.set_color(color)

    def set_color(self, color: str) -> None:
        self.setStyleSheet(
            f"background:{color}22; color:{color}; border:1px solid {color}55;"
            "border-radius:10px; padding:3px 10px; font-weight:600;")


class KpiTile(QFrame):
    def __init__(self, value: str, label: str, hint: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("kpi")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(2)
        self.value = QLabel(value)
        self.value.setObjectName("kpiValue")
        self.label = QLabel(label)
        self.label.setObjectName("kpiLabel")
        lay.addWidget(self.value)
        lay.addWidget(self.label)
        if hint:
            self.hint = QLabel(hint)
            self.hint.setObjectName("kpiHint")
            self.hint.setWordWrap(True)
            lay.addWidget(self.hint)


def title(text: str, size: int = 15, bold: bool = True) -> QLabel:
    label = QLabel(text)
    f = QFont()
    f.setPointSize(size)
    f.setBold(bold)
    label.setFont(f)
    return label


def muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    return label


def row(*widgets, spacing: int = 8, stretch_last: bool = False) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    for i, wdg in enumerate(widgets):
        if wdg is None:
            lay.addStretch(1)
            continue
        lay.addWidget(wdg)
    if stretch_last:
        lay.addStretch(1)
    return lay


def button(text: str, primary: bool = False, on_click=None) -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setProperty("primary", "true" if primary else "false")
    btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    if on_click:
        btn.clicked.connect(on_click)
    return btn


def table(headers: list[str], rows: list[list[str]] = (), stretch_column: int = -1) -> QTableWidget:
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.verticalHeader().setVisible(False)
    tbl.setAlternatingRowColors(True)
    tbl.setSelectionBehavior(QTableWidget.SelectRows)
    tbl.setEditTriggers(QTableWidget.NoEditTriggers)
    tbl.setShowGrid(False)
    if stretch_column >= 0:
        tbl.horizontalHeader().setStretchLastSection(True)
    set_rows(tbl, rows)
    return tbl


def set_rows(tbl: QTableWidget, rows: list[list[str]]) -> None:
    tbl.setRowCount(len(rows))
    for r, values in enumerate(rows):
        for c, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            tbl.setItem(r, c, item)


def mono(text: str) -> QLabel:
    label = QLabel(text)
    f = QFont("DejaVu Sans Mono")
    f.setPointSize(9)
    label.setFont(f)
    label.setObjectName("mono")
    return label
