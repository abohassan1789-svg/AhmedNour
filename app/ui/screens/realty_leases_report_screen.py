"""شاشة «تقرير الإيجارات» (قسم العقارات — المرحلة 11، الخطوة 11-7) — بقالب التقارير المعتمد «مثل السابق»
(قرار المستخدم 2026-12-08؛ الصورة المعتمدة ``design_review/realty_leases_report/mockup.png``):

```
┌ ترويسة خضراء: 🧾 تقرير الإيجارات ···································· المستخدم · التاريخ ┐
│ العقار [🔍✕] · المستأجر · من · إلى (بتاريخ الشيك) · البنك ▾ · طريقة التحصيل ▾                      │
│ عرض [الشيكات|العقود] · حالة الشيك [الكلّ|لم يُحصَّل|محصَّل|مرتجع|متأخر] · عرض · معاينة · طباعة …   │
├ خمسة كروت: إجمالي الشيكات · المحصَّل · غير المحصَّل · المرتجع · المتأخر ─────────────────────────┤
│ ┌ تجميع [العقد|العقار|المستأجر|الشهر|بدون] ┐  ┌ 🥧 توزيع الشيكات [الحالة|العقار|البنك] ┐          │
```

* سطر لكلّ شيك؛ و«عرض: العقود» سطر لكلّ عقد بإجماليات شيكاته (بالفلاتر نفسها).
* **المتأخر** = لم يُحصَّل وفات تاريخه (جزء من «غير المحصَّل»). والمبالغ **للعرض فقط**.
* الطباعة (التصميم 1) وPDF وExcel واختيار الأعمدة من القالب المشترك. قراءة فقط. الصلاحيات
  ``realty.realty_leases_report.view/preview/print/export``.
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
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.repositories.realty_leases_report_repository import COLLECTED, LATE, PENDING, RETURNED
from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.realty_lease_service import METHODS
from app.services.realty_leases_report_service import (
    PIE_SLICES,
    RealtyLeasesReportService,
    ReportFilters,
    count_text,
    group_rows,
    lease_rows,
    pie_slices,
)
from app.ui.common import messages
from app.ui.common import report_print as rp
from app.ui.common.report_columns import ColumnPrefs, ColumnsDialog, ReportColumn
from app.ui.common.report_excel import SummarySheet, write_report_workbook
from app.ui.common.report_table import begin_fill, fit_rows, style_table
from app.ui.common.theme import FONT_FAMILY
from app.ui.screens.bank_screen import PickField
from app.ui.screens.dashboard_screen import now_text
from app.ui.screens.dashboard_widgets import LIGHT, Donut, fmt_date, fmt_int, fmt_money, plain
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_report_screen import OTHER_COLOR, PALETTE, KpiCard, PurchaseReportScreen

GREEN, GREEN_DARK, RED, BLUE, VIOLET, AMBER = "#137A38", "#0F6B30", "#DC2626", "#2563EB", "#7C3AED", "#B45309"
# لون حالة الشيك (الجدول والرسم الدائري)
STATE_COLORS = {COLLECTED: GREEN, PENDING: BLUE, LATE: "#D97706", RETURNED: RED}
STATE_TEXT_COLORS = {COLLECTED: GREEN_DARK, PENDING: "#1D4ED8", LATE: AMBER, RETURNED: "#B91C1C"}

VIEW_CHEQUES, VIEW_LEASES = "cheques", "leases"
# أعمدة «الشيكات» (المفتاح، العنوان، النوع، الشاشة، الطباعة) — ويختار المستخدم منها (⚙ الأعمدة).
CHEQUE_COLUMNS = (
    ReportColumn("lease_code", "رقم العقد", "text"),
    ReportColumn("property_code", "كود العقار", "text"),
    ReportColumn("property_name", "اسم العقار", "text"),
    ReportColumn("customer_name", "اسم العميل", "text"),
    ReportColumn("tenant_name", "المستأجر", "text"),
    ReportColumn("cheque_no", "رقم الشيك", "text"),
    ReportColumn("cheque_date", "تاريخ الشيك", "date"),
    ReportColumn("amount", "المبلغ", "money"),
    ReportColumn("bank_name", "اسم البنك", "text"),
    ReportColumn("alert_date", "تاريخ التنبيه", "date"),
    ReportColumn("state_text", "حالة الشيك", "text"),
    ReportColumn("method_name", "طريقة التحصيل", "text", screen=False, print=False),
)
# أعمدة «العقود» (سطر لكلّ عقد)
LEASE_COLUMNS = (
    ReportColumn("lease_code", "رقم العقد", "text"),
    ReportColumn("property_title", "العقار", "text"),
    ReportColumn("customer_name", "اسم العميل", "text"),
    ReportColumn("tenant_name", "المستأجر", "text"),
    ReportColumn("start_date", "البداية", "date"),
    ReportColumn("end_date", "النهاية", "date"),
    ReportColumn("method_name", "طريقة التحصيل", "text"),
    ReportColumn("cheques", "عدد الشيكات", "int"),
    ReportColumn("amount", "الإجمالي", "money"),
    ReportColumn("collected", "المحصَّل", "money"),
    ReportColumn("pending", "غير المحصَّل", "money"),
    ReportColumn("returned", "المرتجع", "money"),
    ReportColumn("late", "المتأخر", "money"),
)
TITLES = {c.key: c.title for c in CHEQUE_COLUMNS}
LEASE_TITLES = {c.key: c.title for c in LEASE_COLUMNS}
MONEY_KEYS = {"amount", "collected", "pending", "returned", "late"}
DATE_KEYS = {"cheque_date", "alert_date", "start_date", "end_date"}
CENTER_KEYS = DATE_KEYS | MONEY_KEYS | {"cheque_no", "cheques", "lease_code", "property_code", "state_text"}
LEASE_TOTAL_KEYS = ("collected", "pending", "returned", "late")
# العمود الذي يُحذف من الجدول عند التجميع به (يظهر في سطر المجموعة)
HIDDEN_BY_GROUP = {"lease": {"lease_code"}, "property": {"property_code", "property_name"}, "tenant": {"tenant_name"},
                   "month": set(), None: set()}
GROUP_CHOICES = (("lease", "العقد"), ("property", "العقار"), ("tenant", "المستأجر"), ("month", "الشهر"), (None, "بدون"))
PIE_CHOICES = (("status", "الحالة"), ("property", "العقار"), ("bank", "البنك"))
STATUS_CHOICES = ((None, "الكلّ"), (PENDING, "لم يُحصَّل"), (COLLECTED, "محصَّل"), (RETURNED, "مرتجع"), (LATE, "متأخر"))
VIEW_CHOICES = ((VIEW_CHEQUES, "الشيكات"), (VIEW_LEASES, "العقود"))
_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter


def cell_text(key: str, value: Any) -> str:
    if key in DATE_KEYS:
        return fmt_date(value)
    if key in MONEY_KEYS:
        return fmt_money(value)
    if key == "cheques":
        return fmt_int(value)
    return "" if value is None else str(value)


def pie_theme(key: str, slices: list[dict]):
    if key == "status":
        colors = {s["kind"]: STATE_COLORS[s["kind"]] for s in slices}
    else:
        colors = {s["kind"]: (OTHER_COLOR if s["kind"] == "other" else PALETTE[i % len(PALETTE)])
                  for i, s in enumerate(slices)}
    return dataclasses.replace(LIGHT, slice_colors=colors)


def breakdown_text(g: dict[str, Any]) -> str:
    """تفصيل إجمالي المجموعة: المحصَّل · غير المحصَّل (ومنه المتأخر) · المرتجع."""
    parts = [f"محصَّل {plain(fmt_money(g[COLLECTED]))}", f"غير محصَّل {plain(fmt_money(g[PENDING]))}"]
    if g[LATE]:
        parts.append(f"منه متأخر {plain(fmt_money(g[LATE]))}")
    parts.append(f"مرتجع {plain(fmt_money(g[RETURNED]))}")
    return " · ".join(parts)


class NameFilter(QWidget):
    """كتابة جزء من الاسم أو اختيار اسم محدد من نافذة البحث."""
    def __init__(self, report, kind, title, columns):
        super().__init__(report)
        self.report = report
        self.kind, self.title, self.columns = kind, title, columns
        self.selected_id = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("الكلّ — اكتب جزءًا من الاسم")
        self.edit.setStyleSheet(report.property.edit.styleSheet())
        self.edit.returnPressed.connect(report.show_report)
        row.addWidget(self.edit, 1)
        self.clear_button = QPushButton("✕")
        self.button = QPushButton("🔍")
        for button, source, hint in ((self.clear_button, report.property.clear_button, "مسح"),
                                     (self.button, report.property.button, "بحث")):
            button.setFixedSize(30, 30)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(f"{hint} — {title}")
            button.setStyleSheet(source.styleSheet())
            row.addWidget(button)
        self.button.clicked.connect(self.pick)
        self.clear_button.clicked.connect(self.clear)
        self.edit.textChanged.connect(self._typed)
        self.clear_button.setEnabled(False)

    def _typed(self, text):
        self.selected_id = None
        self.clear_button.setEnabled(bool(text))

    def clear(self):
        self.edit.clear()
        self.report.show_report()

    def pick(self):
        from app.ui.dialogs.lookup_dialog import LookupDialog

        try:
            rows = self.report.service.lookup(self.kind)
        except Exception as exc:
            messages.show_error(self, "تعذّر تحميل القائمة", exc)
            return
        dialog = LookupDialog(self.title, self.columns, rows, parent=self)
        dialog.search.setPlaceholderText("ابحث بالكود أو الاسم…" if self.kind == "realty_customer" else "ابحث باسم المستأجر…")
        if self.selected_id is not None:
            dialog.table.select_id(self.selected_id)
        if dialog.exec() and dialog.selected_id is not None:
            row = next(r for r in rows if r["id"] == dialog.selected_id)
            self.edit.setText(row[self.columns[-1][0]])
            self.edit.setCursorPosition(0)
            self.selected_id = row["id"]
            self.report.show_report()


class RealtyLeasesReportScreen(QWidget):
    TARGET = "realty_leases_report"
    TITLE = "تقرير الإيجارات"
    ICON = "🧾"
    SUBTITLE = "شيكات عقود إيجار العقارات (المبالغ للعرض فقط)"

    def __init__(self, service: RealtyLeasesReportService | None = None, today: dt.date | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or RealtyLeasesReportService()
        self.today = today                                  # للاختبار؛ None = اليوم
        self.data: dict[str, Any] = {"rows": [], "cards": {}}
        self.view = VIEW_CHEQUES
        self.group_key: str | None = "lease"
        self.pie_key = "status"
        self.status: str | None = None
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, CHEQUE_COLUMNS)
        self.lease_prefs = ColumnPrefs(f"{self.TARGET}.leases", SESSION.username, LEASE_COLUMNS)
        self.collapsed: set[Any] = set()
        self.group_rows_map: dict[int, Any] = {}
        self._entries: list[tuple[str, Any]] = []
        self.setObjectName("purchaseReport")              # نمط قالب التقارير نفسه
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle(f"{self.ICON}  {self.TITLE}")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(PurchaseReportScreen._style() + self._extra_style())
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(7)
        root.addWidget(self._header())
        root.addWidget(self._filters())
        root.addLayout(self._cards())
        root.addLayout(self._body(), 1)
        root.addWidget(self._footer())
        self.load_banks()
        self.show_report()

    # ---- الصلاحيات --------------------------------------------------------------------------
    def can(self, action: str) -> bool:
        return SESSION.can(self.service.code(action))

    @property
    def active_prefs(self) -> ColumnPrefs:
        return self.lease_prefs if self.view == VIEW_LEASES else self.prefs

    # ---- البناء -----------------------------------------------------------------------------
    @staticmethod
    def _extra_style() -> str:
        return """
            QLineEdit#textFilter, QComboBox#comboFilter { background:#FFFFFF; color:#111827; border:1px solid #D1D5DB;
                border-radius:6px; padding:3px 8px; min-height:22px; font-size:13px; font-weight:800; }
        """

    def _header(self) -> QFrame:
        head = QFrame()
        head.setObjectName("reportHeader")
        head.setFixedHeight(52)
        row = QHBoxLayout(head)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(10)
        icon = QLabel(self.ICON)
        icon.setFixedSize(36, 36)
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("background:rgba(255,255,255,0.16); border-radius:8px; font-size:19px;")
        title = QLabel(self.TITLE)
        title.setStyleSheet("font-size:22px; font-weight:900;")
        sub = QLabel(f"— {self.SUBTITLE}")
        sub.setStyleSheet("font-size:12px;")
        row.addWidget(icon)
        row.addWidget(title)
        row.addWidget(sub)
        row.addStretch(1)
        user = QLabel(f"👤 المستخدم: {SESSION.username or ''}")
        user.setObjectName("pill")
        self.clock = QLabel(now_text())
        self.clock.setObjectName("pill")
        row.addWidget(user)
        row.addWidget(self.clock)
        return head

    @staticmethod
    def _label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    def _segment(self, row: QHBoxLayout, choices, current, slot) -> dict:  # noqa: ANN001
        buttons: dict = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for value, text in choices:
            button = QPushButton(text)
            button.setObjectName("seg")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _c=False, v=value: slot(v))
            group.addButton(button)
            row.addWidget(button)
            buttons[value] = button
        buttons[current].setChecked(True)
        return buttons

    def _filters(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        outer = QVBoxLayout(bar)
        outer.setContentsMargins(10, 7, 10, 7)
        outer.setSpacing(6)
        first = QHBoxLayout()
        first.setSpacing(8)
        self.property = PurchaseReportScreen._pick(self, "العقار", "rlt", 300)
        self.property.setMinimumWidth(220)
        self.property.setMaximumWidth(16777215)
        self.customer_pick = NameFilter(self, "realty_customer", "عملاء العقارات",
                                        [("id", "كود العميل"), ("customer_name", "اسم العميل")])
        self.tenant_pick = NameFilter(self, "tenant", "المستأجرون", [("tenant_name", "اسم المستأجر")])
        self.customer, self.tenant = self.customer_pick.edit, self.tenant_pick.edit
        for title, field in (("العقار", self.property), ("اسم العميل", self.customer_pick),
                             ("المستأجر", self.tenant_pick)):
            first.addWidget(self._label(title))
            first.addWidget(field, 1)
        self.date_from, self.date_to = NullableDateEdit(), NullableDateEdit()
        for edit in (self.date_from, self.date_to):
            edit.setMinimumWidth(124)
        self.bank = QComboBox()
        self.bank.setObjectName("comboFilter")
        self.bank.setMinimumWidth(190)
        self.method = QComboBox()
        self.method.setObjectName("comboFilter")
        self.method.setMinimumWidth(145)
        self.method.addItem("الكلّ", None)
        for code, (name, _step) in METHODS.items():
            self.method.addItem(name, code)
        self.method.currentIndexChanged.connect(lambda _i: self.show_report())
        self.bank.currentIndexChanged.connect(lambda _i: self._bank_changed())
        details = QHBoxLayout()
        details.setSpacing(8)
        for title, field in (("من تاريخ", self.date_from), ("إلى تاريخ", self.date_to),
                             ("البنك", self.bank), ("طريقة التحصيل", self.method)):
            details.addWidget(self._label(title))
            details.addWidget(field, 1)
        second = QHBoxLayout()
        second.setSpacing(0)
        second.addWidget(self._label("عرض  "))
        self.view_buttons = self._segment(second, VIEW_CHOICES, self.view, self.set_view)
        second.addSpacing(14)
        second.addWidget(self._label("حالة الشيك  "))
        self.status_buttons = self._segment(second, STATUS_CHOICES, None, self._choose_status)
        second.addSpacing(14)
        button = PurchaseReportScreen._button
        self.show_button = button("🔎 عرض", GREEN, self.show_report)
        self.preview_button = button("👁 معاينة", "#0F766E", self.preview)
        self.print_button = button("🖨 طباعة", "#374151", self.print_report)
        self.pdf_button = button("PDF", BLUE, self.save_pdf)
        self.excel_button = button("Excel 📊", "#15803D", self.export_excel)
        self.columns_button = button("⚙ الأعمدة", VIOLET, self.choose_columns)
        self.clear_button = button("✖ تفريغ", "#6B7280", self.reset_filters)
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
        outer.addLayout(details)
        outer.addLayout(second)
        return bar

    def _cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.card_total = KpiCard("🧾", "إجمالي الشيكات", GREEN)
        self.card_collected = KpiCard("✅", "المحصَّل", BLUE)
        self.card_pending = KpiCard("⏳", "غير المحصَّل", VIOLET)
        self.card_returned = KpiCard("↩️", "المرتجع", RED)
        self.card_late = KpiCard("⛔", "المتأخر", AMBER)
        for card in (self.card_total, self.card_collected, self.card_pending, self.card_returned, self.card_late):
            row.addWidget(card, 1)
        return row

    def _chips(self, bar: QHBoxLayout, choices, current, slot) -> dict:  # noqa: ANN001
        buttons: dict = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text in choices:
            button = QPushButton(text)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _c=False, k=key: slot(k))
            group.addButton(button)
            bar.addWidget(button)
            buttons[key] = button
        buttons[current].setChecked(True)
        return buttons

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
        self.group_label = self._label("تجميع:")
        bar.addWidget(self.group_label)
        self.group_buttons = self._chips(bar, GROUP_CHOICES, self.group_key, self.set_group)
        bar.addStretch(1)
        self.collapse_button = PurchaseReportScreen._button("⊟ طيّ الكلّ", "#6B7280", self.toggle_all)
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
        title = QLabel("🥧 توزيع الشيكات")
        title.setObjectName("cardTitle")
        pbox.addWidget(title)
        chips = QHBoxLayout()
        chips.setSpacing(5)
        self.pie_buttons = self._chips(chips, PIE_CHOICES, self.pie_key, self.set_pie)
        chips.addStretch(1)
        pbox.addLayout(chips)
        self.donut = Donut(LIGHT, "الإجمالي")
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
        row.addWidget(pie_card)
        return row

    def _footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 6, 12, 6)
        label = QLabel("الإجمالي العام")
        label.setStyleSheet("font-weight:900; font-size:14px;")
        self.total_label = QLabel("0.00")
        self.total_label.setStyleSheet(f"background:#E8F5EC; border:1px solid #BFE6CF; border-radius:8px; "
                                       f"padding:4px 14px; color:{GREEN_DARK}; font-size:16px; font-weight:900;")
        note = QLabel("«متأخر» = لم يُحصَّل وفات تاريخ الشيك · المبالغ للعرض فقط")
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
    def load_banks(self) -> None:
        """قائمة «البنك»: الكلّ + البنوك المستعملة في الشيكات (ويبقى المختار إن وُجد)."""
        current = self.bank.currentData()
        try:
            banks = self.service.banks()
        except Exception:  # noqa: BLE001
            banks = []
        self.bank.blockSignals(True)
        self.bank.clear()
        self.bank.addItem("الكلّ", None)
        for name in banks:
            self.bank.addItem(name, name)
        index = self.bank.findData(current) if current else 0
        self.bank.setCurrentIndex(max(index, 0))
        self.bank.blockSignals(False)

    def _bank_changed(self) -> None:
        self.show_report()

    def _choose_status(self, value: str | None) -> None:
        self.status = value
        self.show_report()

    def filters(self) -> ReportFilters:
        return ReportFilters(property_id=self.property.value(), tenant_text=self.tenant.text().strip() or None,
                             customer_text=self.customer.text().strip() or None,
                             customer_id=self.customer_pick.selected_id,
                             tenant_exact=self.tenant_pick.selected_id is not None,
                             date_from=self.date_from.value(), date_to=self.date_to.value(),
                             bank_name=self.bank.currentData(), method=self.method.currentData(), status=self.status)

    def reset_filters(self) -> None:
        self.property.set_value(None)
        self.customer.clear()
        self.tenant.clear()
        self.date_from.set_value(None)
        self.date_to.set_value(None)
        for combo in (self.bank, self.method):
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self.status = None
        self.status_buttons[None].setChecked(True)
        self.show_report()

    # ---- العرض ------------------------------------------------------------------------------
    def show_report(self) -> bool:
        """«عرض»: استعلام واحد بالفلاتر، ثم الكروت والجدول والرسم."""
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

    def populate(self) -> None:
        c = self.data["cards"]
        self.card_total.set(fmt_money(c["total"]), f"{count_text(c['count'])} · {count_text(c['leases'], 'عقد', 'عقدان', 'عقود', 'عقدًا')}")
        self.card_collected.set(fmt_money(c[COLLECTED]), count_text(c["collected_count"]))
        self.card_pending.set(fmt_money(c[PENDING]), count_text(c["pending_count"]))
        self.card_returned.set(fmt_money(c[RETURNED]), count_text(c["returned_count"]))
        self.card_late.set(fmt_money(c[LATE]), f"{count_text(c['late_count'])} — فات تاريخها ولم تُحصَّل")
        self.total_label.setText(fmt_money(c["total"]))
        self.count_label.setText(f"{count_text(c['count'])} · {count_text(c['leases'], 'عقد', 'عقدان', 'عقود', 'عقدًا')}")
        self.fill_table()
        self.fill_pie()

    # ---- العرض: الشيكات | العقود والتجميع ----------------------------------------------------
    def set_view(self, view: str) -> None:
        self.view = view
        grouped = view == VIEW_CHEQUES
        for button in self.group_buttons.values():
            button.setEnabled(grouped)
        self.group_label.setEnabled(grouped)
        self.collapse_button.setEnabled(grouped and self.group_key is not None)
        self.collapsed.clear()
        self.fill_table()

    def set_group(self, key: str | None) -> None:
        self.group_key = key
        self.collapsed.clear()
        self.collapse_button.setText("⊟ طيّ الكلّ")
        self.collapse_button.setEnabled(key is not None)
        self.fill_table()

    @property
    def effective_group(self) -> str | None:
        return self.group_key if self.view == VIEW_CHEQUES else None

    def visible_columns(self) -> list[str]:
        """أعمدة الشاشة بما اختاره المستخدم (⚙ الأعمدة)، دون عمود التجميع (يظهر في سطر المجموعة)."""
        hidden = HIDDEN_BY_GROUP[self.effective_group]
        keys = [c.key for c in self.active_prefs.screen_columns() if c.key not in hidden]
        return keys or ["amount"]

    def view_rows(self) -> list[dict[str, Any]]:
        return lease_rows(self.data["rows"]) if self.view == VIEW_LEASES else self.data["rows"]

    def choose_columns(self) -> bool:
        """«⚙ الأعمدة» للعرض الحالي (الشيكات أو العقود): تُحفظ للمستخدم ولهذا التقرير وتسري فورًا."""
        prefs = self.active_prefs
        title = self.TITLE + (" — العقود" if self.view == VIEW_LEASES else "")
        if not ColumnsDialog(prefs, title, self).exec():
            return False
        try:
            prefs.save()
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

    def _row_color(self, row: dict[str, Any], key: str) -> str | None:
        if key == "state_text":
            return STATE_TEXT_COLORS.get(row.get("state"))
        if self.view == VIEW_LEASES and key in ("late", "returned") and row.get(key):
            return AMBER if key == "late" else "#B91C1C"
        return None

    def fill_table(self) -> None:
        columns = self.visible_columns()
        rows = self.view_rows()
        group = self.effective_group
        begin_fill(self.table)
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([TITLES[c] if self.view == VIEW_CHEQUES else LEASE_TITLES[c]
                                              for c in columns])
        self.group_rows_map = {}
        entries: list[tuple[str, Any]] = []
        if group is None:
            entries = [("row", r) for r in rows]
        else:
            for g in group_rows(rows, group):
                entries.append(("head", g))
                entries.extend(("row", r) for r in g["rows"])
                entries.append(("sub", g))
        self.table.setRowCount(len(entries))
        self.table.setAlternatingRowColors(group is None)
        head_bg, sub_bg = "#E3F4E8", "#F0FDF4"
        for index, (kind, payload) in enumerate(entries):
            if kind == "head":
                self.group_rows_map[index] = payload["id"]
                mark = "▸" if payload["id"] in self.collapsed else "▾"
                text = (f"{mark} {payload['name']} · {count_text(payload['count'])} · "
                        f"الإجمالي {plain(fmt_money(payload['total']))}")
                self.table.setSpan(index, 0, 1, len(columns))
                self.table.setItem(index, 0, self._item(text, fg=GREEN_DARK, bg=head_bg, align_right=True))
            elif kind == "sub":
                self._place_sub_total(index, columns, payload, group, sub_bg)
            else:
                for col, key in enumerate(columns):
                    text = cell_text(key, payload.get(key))
                    self.table.setItem(index, col, self._item(text, key, fg=self._row_color(payload, key),
                                                              align_right=True))
        stretch_key = next((k for k in ("bank_name", "property_name", "property_title", "tenant_name")
                            if k in columns), None)
        self._apply_collapsed(entries)
        self.table.setUpdatesEnabled(True)
        fit_rows(self.table, columns.index(stretch_key) if stretch_key else 0)
        self._entries = entries

    @staticmethod
    def _short_name(group: str | None, g: dict[str, Any]) -> str:
        first = g["rows"][0]
        if group == "lease":
            return first["lease_code"]
        if group == "property":
            return first["property_code"]
        return g["name"]

    def _place_sub_total(self, index: int, columns: list[str], g: dict, group: str | None, bg: str) -> None:
        """إجمالي المجموعة: النصّ قبل عمود «المبلغ»، والمبلغ تحته، وتفصيل الحالات بعده."""
        label = f"إجمالي {self._short_name(group, g)}"
        if "amount" not in columns:
            self.table.setSpan(index, 0, 1, len(columns))
            self.table.setItem(index, 0, self._item(f"{label} — {plain(fmt_money(g['total']))} · {breakdown_text(g)}",
                                                    fg=GREEN_DARK, bg=bg, align_right=True))
            return
        col = columns.index("amount")
        if col > 0:
            self.table.setSpan(index, 0, 1, col)
            self.table.setItem(index, 0, self._item(label, fg=GREEN_DARK, bg=bg, align_right=True))
        self.table.setItem(index, col, self._item(fmt_money(g["total"]), "amount", fg=GREEN_DARK, bg=bg))
        rest = len(columns) - col - 1
        if rest > 1:
            self.table.setSpan(index, col + 1, 1, rest)
        if rest > 0:
            self.table.setItem(index, col + 1, self._item(breakdown_text(g), fg=GREEN_DARK, bg=bg, align_right=True))

    def _apply_collapsed(self, entries: list[tuple[str, Any]]) -> None:
        current: Any = None
        for index, (kind, payload) in enumerate(entries):
            if kind == "head":
                current = payload["id"]
            elif kind in ("row", "sub") and self.effective_group is not None:
                self.table.setRowHidden(index, current in self.collapsed)

    def _cell_clicked(self, row: int, _col: int) -> None:
        group_id = self.group_rows_map.get(row)
        if group_id is None:
            return
        if group_id in self.collapsed:
            self.collapsed.discard(group_id)
        else:
            self.collapsed.add(group_id)
        self.fill_table()
        self.table.selectRow(row)

    def toggle_all(self) -> None:
        group = self.effective_group
        ids = {g["id"] for g in group_rows(self.data["rows"], group)} if group else set()
        if ids and self.collapsed >= ids:
            self.collapsed.clear()
            self.collapse_button.setText("⊟ طيّ الكلّ")
        else:
            self.collapsed = set(ids)
            self.collapse_button.setText("⊞ فتح الكلّ")
        self.fill_table()

    # ---- الرسم الدائري ----------------------------------------------------------------------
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
            self.legend.setItem(index, 1, self._item(fmt_money(s["amount"])))
            self.legend.setItem(index, 2, self._item(f"{s['amount'] / total * 100:.1f}%" if total else ""))
            name.setIcon(PurchaseReportScreen._dot(theme.slice_colors.get(s["kind"], OTHER_COLOR)))

    # ---- الطباعة والتصدير -------------------------------------------------------------------
    def filter_text(self) -> str:
        f = self.filters()
        parts = []
        if f.property_id is not None:
            parts.append(f"العقار: {self.property.text()}")
        if f.customer_text:
            parts.append(f"اسم العميل: {f.customer_text}" if f.customer_id else f"اسم العميل يحتوي: {f.customer_text}")
        if f.tenant_text:
            parts.append(f"المستأجر: {f.tenant_text}" if f.tenant_exact else f"المستأجر يحتوي: {f.tenant_text}")
        if f.date_from or f.date_to:
            parts.append(f"تاريخ الشيك: {fmt_date(f.date_from) or '…'} إلى {fmt_date(f.date_to) or '…'}")
        if f.bank_name:
            parts.append(f"البنك: {f.bank_name}")
        if f.method:
            parts.append(f"طريقة التحصيل: {self.method.currentText()}")
        if f.status:
            parts.append(f"حالة الشيك: {dict(STATUS_CHOICES)[f.status]}")
        if self.view == VIEW_LEASES:
            parts.append("عرض: العقود")
        return " · ".join(parts) or "كلّ الشيكات"

    def print_cards(self) -> list[rp.PrintCard]:
        c = self.data["cards"]
        leases = count_text(c["leases"], "عقد", "عقدان", "عقود", "عقدًا")
        return [rp.PrintCard("إجمالي الشيكات", plain(fmt_money(c["total"])), f"{count_text(c['count'])} · {leases}", GREEN),
                rp.PrintCard("المحصَّل", plain(fmt_money(c[COLLECTED])), count_text(c["collected_count"]), "#1D4ED8"),
                rp.PrintCard("غير المحصَّل", plain(fmt_money(c[PENDING])), count_text(c["pending_count"]), VIOLET),
                rp.PrintCard("المرتجع", plain(fmt_money(c[RETURNED])), count_text(c["returned_count"]), "#B91C1C"),
                rp.PrintCard("المتأخر", plain(fmt_money(c[LATE])), count_text(c["late_count"]), AMBER)]

    def print_document(self) -> rp.ReportDocument:
        """صفحة الطباعة (التصميم 1): الكروت والأعمدة المختارة «للطباعة» والسطور وإجمالي المبلغ."""
        if self.filters() != self.data.get("filters") and not self.show_report():
            raise BusinessError("تعذّر تحديث بيانات التقرير قبل الطباعة.")
        c = self.data["cards"]
        columns = self.active_prefs.print_columns()
        keys = [col.key for col in columns]
        rows = [[plain(cell_text(k, r.get(k))) for k in keys] for r in self.view_rows()]
        extra: dict[int, str] = {}
        if self.view == VIEW_LEASES:
            extra = {keys.index(k): plain(fmt_money(c[k])) for k in LEASE_TOTAL_KEYS if k in keys}
        return rp.ReportDocument(
            title=self.TITLE, subtitle=self.SUBTITLE, filter_text=self.filter_text(),
            cards=self.print_cards(), right_wrap_details=True,
            columns=[rp.PrintColumn(col.title, "center" if col.key in CENTER_KEYS else "right") for col in columns],
            rows=rows, total_index=keys.index("amount") if "amount" in keys else None,
            total_text=plain(fmt_money(c["total"])), extra_totals=extra, user=SESSION.username or "")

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
        for key, title, first in (("lease", "ملخّص بالعقد", "العقد"), ("property", "ملخّص بالعقار", "العقار"),
                                  ("month", "ملخّص بالشهر", "الشهر")):
            out.append(SummarySheet(title, first, [(g["name"], g["leases"], g["count"], g["total"])
                                                   for g in group_rows(self.data["rows"], key)],
                                    count_titles=("عدد العقود", "عدد الشيكات")))
        return out

    def export_to(self, path: Path) -> bool:
        """Excel: ورقة «التقرير» (الأعمدة المختارة «للطباعة / Excel») + ثلاث أوراق ملخّص."""
        if self.filters() != self.data.get("filters") and not self.show_report():
            return False
        c = self.data["cards"]
        rows = self.view_rows()
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("إجمالي الشيكات", c["total"]), ("المحصَّل", c[COLLECTED]), ("غير المحصَّل", c[PENDING]),
                 ("المرتجع", c[RETURNED]), ("المتأخر", c[LATE]), ("عدد الشيكات", c["count"])],
                self.active_prefs.print_columns(), rows, SESSION.username or "", total_key="amount",
                extra_total_keys=LEASE_TOTAL_KEYS if self.view == VIEW_LEASES else (),
                summaries=self.summaries())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        what = count_text(len(rows), "عقد", "عقدان", "عقود", "عقدًا") if self.view == VIEW_LEASES else count_text(len(rows))
        messages.info(self, "تصدير Excel", f"صُدِّر {what}.")
        return True


__all__ = ["CHEQUE_COLUMNS", "LEASE_COLUMNS", "RealtyLeasesReportScreen", "VIEW_CHEQUES", "VIEW_LEASES"]
