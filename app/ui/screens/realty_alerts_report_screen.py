"""شاشة «تقرير الإشعارات» (قسم العقارات — المرحلة 11، الخطوة 11-7) — بقالب التقارير المعتمد «مثل السابق»
(قرار المستخدم 2026-12-08؛ الصورة المعتمدة ``design_review/realty_alerts_report/mockup.png``):

```
┌ ترويسة خضراء: 🔔 تقرير الإشعارات ··································· المستخدم · التاريخ ┐
│ المصدر [الكلّ|العقارات|الإيجارات|التذكيرات] · العقار [🔍✕] · تاريخ التنبيه من · إلى · ما تمّ [يظهر|لا يظهر] │
│ الحالة [الكلّ|متأخر|مستحقّ اليوم|نبّه الآن|قريبًا|لم يحِن] · عرض · معاينة · طباعة · PDF · Excel …         │
├ خمسة كروت: الإشعارات · متأخرة · مستحقّ اليوم ونبّه الآن · قريبًا · تمّت ──────────────────────────────┤
│ ┌ تجميع [العقار|المصدر|الحالة|الشهر|بدون] ┐  ┌ 🥧 توزيع الإشعارات [الحالة|المصدر|العقار] (بالعدد) ┐    │
```

* المصادر الثلاثة كالجرس، والحالة و«المتبقي» على تاريخ التنبيه؛ وما عُلِّم «تمّ» رماديّ ومعه متى وبواسطة مَن.
* «المبلغ» لشيكات الإيجار فقط وللعرض. قراءة فقط. الصلاحيات ``realty.realty_alerts_report.view/preview/print/export``.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.repositories.realty_bell_repository import SOURCE_LEASE, SOURCE_MANUAL, SOURCE_PROPERTY
from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.realty_alerts_report_service import (
    PIE_SLICES,
    STATE_DONE,
    RealtyAlertsReportService,
    ReportFilters,
    alerts_text,
    group_rows,
    pie_slices,
)
from app.services.realty_property_service import (
    STATUS_ALERT,
    STATUS_LATE,
    STATUS_LATER,
    STATUS_SOON,
    STATUS_TODAY,
)
from app.ui.common import messages
from app.ui.common import report_print as rp
from app.ui.common.report_columns import ColumnPrefs, ColumnsDialog, ReportColumn
from app.ui.common.report_excel import SummarySheet, write_report_workbook
from app.ui.common.report_table import begin_fill, fit_rows, style_table
from app.ui.screens.dashboard_screen import now_text
from app.ui.screens.dashboard_widgets import LIGHT, Donut, fmt_date, fmt_money, plain
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_report_screen import OTHER_COLOR, PALETTE, KpiCard, PurchaseReportScreen
from app.ui.screens.realty_leases_report_screen import RealtyLeasesReportScreen

GREEN, GREEN_DARK, RED, BLUE, AMBER, GRAY = "#137A38", "#0F6B30", "#DC2626", "#2563EB", "#B45309", "#6B7280"
STATE_COLORS = {STATUS_LATE: RED, STATUS_TODAY: "#991B1B", STATUS_ALERT: "#D97706", STATUS_SOON: BLUE,
                STATUS_LATER: "#9CA3AF", STATE_DONE: GREEN}
STATE_TEXT_COLORS = {STATUS_LATE: "#B91C1C", STATUS_TODAY: "#991B1B", STATUS_ALERT: AMBER, STATUS_SOON: "#1D4ED8",
                     STATUS_LATER: "#4B5563", STATE_DONE: GREEN_DARK}
SOURCE_COLORS = {SOURCE_PROPERTY: GREEN, SOURCE_LEASE: BLUE, SOURCE_MANUAL: "#7C3AED"}
DONE_TEXT = "#9CA3AF"

COLUMNS_SPEC = (
    ReportColumn("source_name", "المصدر", "text"),
    ReportColumn("property_code", "كود العقار", "text"),
    ReportColumn("property_name", "اسم العقار", "text"),
    ReportColumn("description_text", "بيان الإشعار", "text"),
    ReportColumn("due_date", "تاريخ الاستحقاق", "date"),
    ReportColumn("alert_date", "تاريخ التنبيه", "date"),
    ReportColumn("left", "المتبقي", "text"),
    ReportColumn("state_text", "الحالة", "text"),
    ReportColumn("amount", "المبلغ", "money"),
    ReportColumn("done_text", "تمّ (متى · بواسطة)", "text"),
    ReportColumn("property_type", "نوع العقار", "text", screen=False, print=False),
    ReportColumn("bank_name", "اسم البنك", "text", screen=False, print=False),
)
TITLES = {c.key: c.title for c in COLUMNS_SPEC}
DATE_KEYS = {"due_date", "alert_date"}
CENTER_KEYS = DATE_KEYS | {"source_name", "property_code", "left", "state_text", "amount", "done_text"}
HIDDEN_BY_GROUP = {"property": {"property_code", "property_name"}, "source": {"source_name"},
                   "status": {"state_text"}, "month": set(), None: set()}
GROUP_CHOICES = (("property", "العقار"), ("source", "المصدر"), ("status", "الحالة"), ("month", "الشهر"),
                 (None, "بدون"))
PIE_CHOICES = (("status", "الحالة"), ("source", "المصدر"), ("property", "العقار"))
SOURCE_CHOICES = ((None, "الكلّ"), (SOURCE_PROPERTY, "🏘 العقارات"), (SOURCE_LEASE, "📝 الإيجارات"),
                  (SOURCE_MANUAL, "📌 التذكيرات"))
STATUS_CHOICES = ((None, "الكلّ"), (STATUS_LATE, "متأخر"), (STATUS_TODAY, "مستحقّ اليوم"), (STATUS_ALERT, "نبّه الآن"),
                  (STATUS_SOON, "قريبًا"), (STATUS_LATER, "لم يحِن"))
DONE_CHOICES = ((True, "يظهر"), (False, "لا يظهر"))
_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter


def cell_text(key: str, value: Any) -> str:
    if key in DATE_KEYS:
        return fmt_date(value)
    if key == "amount":
        return "" if value is None else fmt_money(value)
    return "" if value is None else str(value)


def pie_theme(key: str, slices: list[dict]):
    if key == "status":
        colors = {s["kind"]: STATE_COLORS[s["kind"]] for s in slices}
    elif key == "source":
        colors = {s["kind"]: SOURCE_COLORS[s["kind"]] for s in slices}
    else:
        colors = {s["kind"]: (OTHER_COLOR if s["kind"] == "other" else PALETTE[i % len(PALETTE)])
                  for i, s in enumerate(slices)}
    return dataclasses.replace(LIGHT, slice_colors=colors)


class RealtyAlertsReportScreen(QWidget):
    TARGET = "realty_alerts_report"
    TITLE = "تقرير الإشعارات"
    ICON = "🔔"
    SUBTITLE = "إشعارات تكويد العقارات · شيكات الإيجارات · التذكيرات (على تاريخ التنبيه كالجرس)"

    def __init__(self, service: RealtyAlertsReportService | None = None, today: dt.date | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or RealtyAlertsReportService()
        self.today = today                                  # للاختبار؛ None = اليوم
        self.data: dict[str, Any] = {"rows": [], "cards": {}}
        self.group_key: str | None = "property"
        self.pie_key = "status"
        self.source: str | None = None
        self.status: str | None = None
        self.show_done = True
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, COLUMNS_SPEC)
        self.collapsed: set[Any] = set()
        self.group_rows_map: dict[int, Any] = {}
        self._entries: list[tuple[str, Any]] = []
        self.setObjectName("purchaseReport")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle(f"{self.ICON}  {self.TITLE}")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(PurchaseReportScreen._style())
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(7)
        root.addWidget(self._header())
        root.addWidget(self._filters())
        root.addLayout(self._cards())
        root.addLayout(self._body(), 1)
        root.addWidget(self._footer())
        self.show_report()

    # المشترك مع «تقرير الإيجارات»
    _header = RealtyLeasesReportScreen._header
    _label = staticmethod(RealtyLeasesReportScreen._label)
    _segment = RealtyLeasesReportScreen._segment
    _chips = RealtyLeasesReportScreen._chips

    def can(self, action: str) -> bool:
        return SESSION.can(self.service.code(action))

    # ---- البناء -----------------------------------------------------------------------------
    def _filters(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        outer = QVBoxLayout(bar)
        outer.setContentsMargins(10, 7, 10, 7)
        outer.setSpacing(6)
        first = QHBoxLayout()
        first.setSpacing(0)
        first.addWidget(self._label("المصدر  "))
        self.source_buttons = self._segment(first, SOURCE_CHOICES, None, self._choose_source)
        first.addSpacing(12)
        self.property = PurchaseReportScreen._pick(self, "العقار", "rlt", 240)
        first.addWidget(self._label("العقار  "))
        first.addWidget(self.property)
        first.addSpacing(12)
        self.alert_from, self.alert_to = NullableDateEdit(), NullableDateEdit()
        for edit in (self.alert_from, self.alert_to):
            edit.setFixedWidth(124)
        first.addWidget(self._label("تاريخ التنبيه من  "))
        first.addWidget(self.alert_from)
        first.addSpacing(6)
        first.addWidget(self._label("إلى  "))
        first.addWidget(self.alert_to)
        first.addSpacing(12)
        first.addWidget(self._label("ما تمّ  "))
        self.done_buttons = self._segment(first, DONE_CHOICES, True, self._choose_done)
        first.addStretch(1)
        second = QHBoxLayout()
        second.setSpacing(0)
        second.addWidget(self._label("الحالة  "))
        self.status_buttons = self._segment(second, STATUS_CHOICES, None, self._choose_status)
        second.addSpacing(14)
        button = PurchaseReportScreen._button
        self.show_button = button("🔎 عرض", GREEN, self.show_report)
        self.preview_button = button("👁 معاينة", "#0F766E", self.preview)
        self.print_button = button("🖨 طباعة", "#374151", self.print_report)
        self.pdf_button = button("PDF", BLUE, self.save_pdf)
        self.excel_button = button("Excel 📊", "#15803D", self.export_excel)
        self.columns_button = button("⚙ الأعمدة", "#7C3AED", self.choose_columns)
        self.clear_button = button("✖ تفريغ", GRAY, self.reset_filters)
        self.exit_button = button("خروج", "#374151", self.close)
        self.preview_button.setEnabled(self.can("preview"))
        self.print_button.setEnabled(self.can("print"))
        self.pdf_button.setEnabled(self.can("print"))
        self.excel_button.setEnabled(self.can("export"))
        for b in (self.show_button, self.preview_button, self.print_button, self.pdf_button, self.excel_button,
                  self.columns_button, self.clear_button):
            second.addWidget(b)
            second.addSpacing(6)
        second.addStretch(1)
        second.addWidget(self.exit_button)
        outer.addLayout(first)
        outer.addLayout(second)
        return bar

    def _cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.card_total = KpiCard("🔔", "الإشعارات", GREEN)
        self.card_late = KpiCard("⛔", "متأخرة", RED)
        self.card_now = KpiCard("⏰", "مستحقّ اليوم ونبّه الآن", AMBER)
        self.card_soon = KpiCard("📅", "قريبًا", BLUE)
        self.card_done = KpiCard("✓", "تمّت", "#4B5563")
        for card in (self.card_total, self.card_late, self.card_now, self.card_soon, self.card_done):
            row.addWidget(card, 1)
        return row

    def _body(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        table_card = QFrame()
        table_card.setObjectName("card")
        box = QVBoxLayout(table_card)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(10, 6, 10, 6)
        bar.setSpacing(6)
        bar.addWidget(self._label("تجميع:"))
        self.group_buttons = self._chips(bar, GROUP_CHOICES, self.group_key, self.set_group)
        bar.addStretch(1)
        self.collapse_button = PurchaseReportScreen._button("⊟ طيّ الكلّ", GRAY, self.toggle_all)
        bar.addWidget(self.collapse_button)
        box.addLayout(bar)
        self.table = QTableWidget()
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        style_table(self.table)
        self.table.cellClicked.connect(self._cell_clicked)
        box.addWidget(self.table, 1)
        row.addWidget(table_card, 1)
        pie_card = QFrame()
        pie_card.setObjectName("card")
        pie_card.setFixedWidth(330)
        pbox = QVBoxLayout(pie_card)
        pbox.setContentsMargins(10, 8, 10, 8)
        pbox.setSpacing(6)
        title = QLabel("🥧 توزيع الإشعارات (بالعدد)")
        title.setObjectName("cardTitle")
        pbox.addWidget(title)
        chips = QHBoxLayout()
        chips.setSpacing(5)
        self.pie_buttons = self._chips(chips, PIE_CHOICES, self.pie_key, self.set_pie)
        chips.addStretch(1)
        pbox.addLayout(chips)
        self.donut = Donut(LIGHT, "إشعارًا")
        self.donut.setFixedHeight(168)
        pbox.addWidget(self.donut)
        self.legend = QTableWidget()
        self.legend.setColumnCount(3)
        self.legend.horizontalHeader().setVisible(False)
        self.legend.verticalHeader().setVisible(False)
        self.legend.verticalHeader().setDefaultSectionSize(24)
        self.legend.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.legend.setSelectionMode(QAbstractItemView.NoSelection)
        self.legend.setShowGrid(False)
        self.legend.setFocusPolicy(Qt.NoFocus)
        hdr = self.legend.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        pbox.addWidget(self.legend, 1)
        note = QLabel("«المبلغ» لشيكات الإيجار فقط؛ والشيكات المحصَّلة ليست إشعارات (كالجرس).")
        note.setWordWrap(True)
        note.setStyleSheet("color:#4B5563; font-size:11.5px; font-weight:800;")
        pbox.addWidget(note)
        row.addWidget(pie_card)
        return row

    def _footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 6, 12, 6)
        label = QLabel("عدد الإشعارات")
        label.setStyleSheet("font-weight:900; font-size:14px;")
        self.total_label = QLabel("0")
        self.total_label.setStyleSheet(f"background:#E8F5EC; border:1px solid #BFE6CF; border-radius:8px; "
                                       f"padding:4px 14px; color:{GREEN_DARK}; font-size:16px; font-weight:900;")
        note = QLabel("«المتبقي» والحالة على تاريخ التنبيه كالجرس")
        note.setStyleSheet("color:#6B7280; font-size:12px; font-weight:800;")
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color:#6B7280; font-size:12px; font-weight:800;")
        row.addWidget(label)
        row.addWidget(self.total_label)
        row.addSpacing(10)
        row.addWidget(note)
        row.addStretch(1)
        row.addWidget(self.count_label)
        return bar

    # ---- الفلاتر ----------------------------------------------------------------------------
    def _choose_source(self, value: str | None) -> None:
        self.source = value
        self.show_report()

    def _choose_status(self, value: str | None) -> None:
        self.status = value
        self.show_report()

    def _choose_done(self, value: bool) -> None:
        self.show_done = value
        self.show_report()

    def filters(self) -> ReportFilters:
        return ReportFilters(source=self.source, property_id=self.property.value(), alert_from=self.alert_from.value(),
                             alert_to=self.alert_to.value(), status=self.status, show_done=self.show_done)

    def reset_filters(self) -> None:
        self.property.set_value(None)
        self.alert_from.set_value(None)
        self.alert_to.set_value(None)
        self.source, self.status, self.show_done = None, None, True
        self.source_buttons[None].setChecked(True)
        self.status_buttons[None].setChecked(True)
        self.done_buttons[True].setChecked(True)
        self.show_report()

    # ---- العرض ------------------------------------------------------------------------------
    def show_report(self) -> bool:
        try:
            self.data = self.service.run(self.filters(), today=self.today)
        except BusinessError as exc:
            messages.warn(self, self.TITLE, str(exc))
            return False
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, self.TITLE, exc)
            return False
        self.clock.setText(now_text())
        self.collapsed.clear()
        self.collapse_button.setText("⊟ طيّ الكلّ")
        self.populate()
        return True

    def source_text(self) -> str:
        by = self.data["cards"]["by_source"]
        return (f"🏘 {by[SOURCE_PROPERTY]:,} · 📝 {by[SOURCE_LEASE]:,} · 📌 {by[SOURCE_MANUAL]:,}")

    def populate(self) -> None:
        c = self.data["cards"]
        self.card_total.set(f"{c['count']:,}", self.source_text())
        self.card_late.set(f"{c['late']:,}", "فات تاريخ استحقاقها")
        self.card_now.set(f"{c['now']:,}", "بلغت تاريخ التنبيه — في الجرس")
        self.card_soon.set(f"{c['soon']:,}", "التنبيه خلال 60 يومًا")
        self.card_done.set(f"{c['done']:,}", "عُلِّمت «تمّ» — خرجت من الجرس")
        self.total_label.setText(f"{c['count']:,}")
        self.count_label.setText(f"في الجرس الآن: {c['in_bell']:,} · مبالغ الشيكات في القائمة: "
                                 f"{plain(fmt_money(c['amount']))}")
        self.fill_table()
        self.fill_pie()

    def set_group(self, key: str | None) -> None:
        self.group_key = key
        self.collapsed.clear()
        self.collapse_button.setText("⊟ طيّ الكلّ")
        self.collapse_button.setEnabled(key is not None)
        self.fill_table()

    def visible_columns(self) -> list[str]:
        hidden = HIDDEN_BY_GROUP[self.group_key]
        keys = [c.key for c in self.prefs.screen_columns() if c.key not in hidden]
        return keys or ["description_text"]

    def choose_columns(self) -> bool:
        if not ColumnsDialog(self.prefs, self.TITLE, self).exec():
            return False
        try:
            self.prefs.save()
        except OSError as exc:
            messages.show_error(self, "حفظ الأعمدة", exc)
        self.fill_table()
        return True

    @staticmethod
    def _item(text: str, key: str = "", fg: str | None = None, bg: str | None = None,
              align_right: bool = False) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setTextAlignment(_ALIGN_RIGHT if align_right and key not in CENTER_KEYS else _ALIGN_CENTER)
        if fg:
            item.setForeground(QBrush(QColor(fg)))
        if bg:
            item.setBackground(QBrush(QColor(bg)))
        return item

    @staticmethod
    def _row_color(row: dict[str, Any], key: str) -> str | None:
        if key == "state_text":
            return STATE_TEXT_COLORS[row["state"]]
        if row["state"] == STATE_DONE:
            return DONE_TEXT
        if key == "source_name":
            return SOURCE_COLORS[row["source"]]
        return None

    def fill_table(self) -> None:
        columns = self.visible_columns()
        rows = self.data["rows"]
        group = self.group_key
        begin_fill(self.table)
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([TITLES[c] for c in columns])
        self.group_rows_map = {}
        entries: list[tuple[str, Any]] = []
        if group is None:
            entries = [("row", r) for r in rows]
        else:
            for g in group_rows(rows, group):
                entries.append(("head", g))
                entries.extend(("row", r) for r in g["rows"])
        self.table.setRowCount(len(entries))
        self.table.setAlternatingRowColors(group is None)
        for index, (kind, payload) in enumerate(entries):
            if kind == "head":
                self.group_rows_map[index] = payload["id"]
                mark = "▸" if payload["id"] in self.collapsed else "▾"
                text = f"{mark} {payload['name']} · {alerts_text(payload['count'])} · في الجرس {payload['in_bell']:,}"
                if payload["amount"]:
                    text += f" · مبالغ الشيكات {plain(fmt_money(payload['amount']))}"
                self.table.setSpan(index, 0, 1, len(columns))
                self.table.setItem(index, 0, self._item(text, fg=GREEN_DARK, bg="#E3F4E8", align_right=True))
            else:
                for col, key in enumerate(columns):
                    self.table.setItem(index, col, self._item(cell_text(key, payload.get(key)), key,
                                                              fg=self._row_color(payload, key), align_right=True))
        self._apply_collapsed(entries)
        self.table.setUpdatesEnabled(True)
        stretch = columns.index("description_text") if "description_text" in columns else 0
        fit_rows(self.table, stretch)
        self._entries = entries

    def _apply_collapsed(self, entries: list[tuple[str, Any]]) -> None:
        current: Any = None
        for index, (kind, payload) in enumerate(entries):
            if kind == "head":
                current = payload["id"]
            elif self.group_key is not None:
                self.table.setRowHidden(index, current in self.collapsed)

    def _cell_clicked(self, row: int, _col: int) -> None:
        group_id = self.group_rows_map.get(row, ...)
        if group_id is ...:
            return
        if group_id in self.collapsed:
            self.collapsed.discard(group_id)
        else:
            self.collapsed.add(group_id)
        self.fill_table()
        self.table.selectRow(row)

    def toggle_all(self) -> None:
        ids = {g["id"] for g in group_rows(self.data["rows"], self.group_key)} if self.group_key else set()
        if ids and self.collapsed >= ids:
            self.collapsed.clear()
            self.collapse_button.setText("⊟ طيّ الكلّ")
        else:
            self.collapsed = set(ids)
            self.collapse_button.setText("⊞ فتح الكلّ")
        self.fill_table()

    def set_pie(self, key: str) -> None:
        self.pie_key = key
        self.fill_pie()

    def fill_pie(self) -> None:
        slices = pie_slices(self.data["rows"], self.pie_key, PIE_SLICES)
        total = sum(s["amount"] for s in slices)
        theme = pie_theme(self.pie_key, slices)
        self.donut.theme = theme
        self.donut.set_slices(slices, total)
        self.legend.setRowCount(len(slices))
        for index, s in enumerate(slices):
            name = self._item(s["title"], align_right=True)
            self.legend.setItem(index, 0, name)
            self.legend.setItem(index, 1, self._item(f"{s['amount']:,}"))
            self.legend.setItem(index, 2, self._item(f"{s['amount'] / total * 100:.1f}%" if total else ""))
            name.setIcon(PurchaseReportScreen._dot(theme.slice_colors.get(s["kind"], OTHER_COLOR)))

    # ---- الطباعة والتصدير -------------------------------------------------------------------
    def filter_text(self) -> str:
        f = self.filters()
        parts = []
        if f.source:
            parts.append(f"المصدر: {dict(SOURCE_CHOICES)[f.source].split(' ', 1)[1]}")
        if f.property_id is not None:
            parts.append(f"العقار: {self.property.text()}")
        if f.alert_from or f.alert_to:
            parts.append(f"تاريخ التنبيه: {fmt_date(f.alert_from) or '…'} إلى {fmt_date(f.alert_to) or '…'}")
        if f.status:
            parts.append(f"الحالة: {dict(STATUS_CHOICES)[f.status]}")
        if not f.show_done:
            parts.append("دون ما تمّ")
        return " · ".join(parts) or "كلّ الإشعارات"

    def print_document(self) -> rp.ReportDocument:
        c = self.data["cards"]
        columns = self.prefs.print_columns()
        keys = [col.key for col in columns]
        rows = [[plain(cell_text(k, r.get(k))) for k in keys] for r in self.data["rows"]]
        return rp.ReportDocument(
            title=self.TITLE, subtitle=self.SUBTITLE, filter_text=self.filter_text(),
            cards=[rp.PrintCard("الإشعارات", f"{c['count']:,}", self.source_text(), GREEN),
                   rp.PrintCard("متأخرة", f"{c['late']:,}", "فات تاريخ استحقاقها", "#B91C1C"),
                   rp.PrintCard("مستحقّ اليوم ونبّه الآن", f"{c['now']:,}", "في الجرس", AMBER),
                   rp.PrintCard("قريبًا", f"{c['soon']:,}", "التنبيه خلال 60 يومًا", "#1D4ED8"),
                   rp.PrintCard("تمّت", f"{c['done']:,}", "خرجت من الجرس", "#4B5563")],
            columns=[rp.PrintColumn(col.title, "center" if col.key in CENTER_KEYS else "right") for col in columns],
            rows=rows, total_label="مبالغ الشيكات", total_index=keys.index("amount") if "amount" in keys else None,
            total_text=plain(fmt_money(c["amount"])), user=SESSION.username or "")

    def preview(self) -> None:
        try:
            rp.preview_pdf(self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "المعاينة", exc)

    def print_report(self) -> None:
        try:
            rp.print_dialog(self, self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "الطباعة", exc)

    def save_pdf(self) -> None:
        try:
            rp.save_pdf_dialog(self, self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حفظ PDF", exc)

    def write_pdf(self, path: Path) -> int:
        return rp.write_pdf(self.print_document(), path)

    def export_excel(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", f"{self.TITLE}.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def summaries(self) -> list[SummarySheet]:
        out = []
        for key, title, first in (("property", "ملخّص بالعقار", "العقار"), ("source", "ملخّص بالمصدر", "المصدر"),
                                  ("status", "ملخّص بالحالة", "الحالة")):
            out.append(SummarySheet(title, first, [(g["name"], g["count"], g["in_bell"], g["amount"])
                                                   for g in group_rows(self.data["rows"], key)],
                                    count_titles=("عدد الإشعارات", "في الجرس")))
        return out

    def export_to(self, path: Path) -> bool:
        c = self.data["cards"]
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("الإشعارات", c["count"]), ("متأخرة", c["late"]), ("مستحقّ اليوم ونبّه الآن", c["now"]),
                 ("قريبًا", c["soon"]), ("تمّت", c["done"]), ("مبالغ الشيكات", c["amount"])],
                self.prefs.print_columns(), self.data["rows"], SESSION.username or "", total_key="amount",
                total_label="مبالغ الشيكات", summaries=self.summaries())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {alerts_text(len(self.data['rows']))}.")
        return True


__all__ = ["COLUMNS_SPEC", "RealtyAlertsReportScreen"]
