"""شاشة «تقرير عقود المقاولين» (المرحلة 9 — التقرير 2) — بقالب تقرير المشتريات المعتمد نفسه (قرار المستخدم 2026-12-02):

```
┌ ترويسة خضراء: 👷 تقرير عقود المقاولين ························ المستخدم · التاريخ ┐
│ المقاول [🔍✕] · من · إلى · المشروع [🔍✕] · وصف البند [بحث نصّي] · نوع الدفع [الكل|أجل|نقدى]        │
│ [🔎 عرض] [👁 معاينة] [🖨 طباعة] [PDF] [Excel] [⚙ الأعمدة] [✖ تفريغ] [خروج]                     │
├ ثلاث كروت: إجمالي العقود · إجمالي المدفوع نقدًا · عدد العقود ───────────────────────────────────┤
│ ┌ البنود: تجميع [المشروع|المقاول|البند|العقد|بدون] ┐  ┌ 🥧 الرسم الدائري [المشروع|المقاول|البند] ┐ │
```

* **الحسابات كما في الأكسس** (``contracts_report_service``): إجمالي السطر = الكمية × السعر، والإجمالي العام =
  مجموع السطور. والمشروع والمالك والوحدة من **البند**.
* المقاول والمشروع بلا قوائم منسدلة: نصّ + 🔍 نافذة بحث منبثقة تُحمَّل عند فتحها فقط (``PickField``)؛ ووصف البند
  نصّ حرّ في العقود فهو بحث نصّي (يحتوي) لا قائمة أصناف.
* الطباعة (التصميم 1) وPDF وExcel واختيار الأعمدة من القالب المشترك. قراءة فقط. الصلاحيات
  ``rep.contracts_report.view/preview/print/export``.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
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

from app.repositories.contracts_report_repository import CASH, CREDIT
from app.security.session import SESSION
from app.services.contracts_report_service import (
    PIE_SLICES,
    ContractsReportService,
    ReportFilters,
    group_rows,
    pie_slices,
)
from app.services.errors import BusinessError
from app.ui.common import messages
from app.ui.common import report_print as rp
from app.ui.common.report_columns import ColumnPrefs, ColumnsDialog, ReportColumn
from app.ui.common.report_excel import SummarySheet, write_report_workbook
from app.ui.common.report_table import begin_fill, fit_rows, style_table
from app.ui.common.theme import FONT_FAMILY
from app.ui.screens.bank_screen import PickField
from app.ui.screens.dashboard_screen import now_text
from app.ui.screens.dashboard_widgets import LIGHT, Donut, fmt_date, fmt_money, plain
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_report_screen import (
    BLUE,
    GREEN,
    GREEN_DARK,
    OTHER_COLOR,
    PALETTE,
    RED,
    KpiCard,
    pie_theme,
)
from app.ui.screens.subcontracts_screen import qty_text


# أعمدة التقرير (المفتاح، العنوان، النوع، تظهر في الشاشة، تظهر في الطباعة/PDF/Excel) — ويختار المستخدم منها (⚙ الأعمدة).
COLUMNS_SPEC = (
    ReportColumn("invoice_date", "التاريخ", "date"),
    ReportColumn("invoice_no", "رقم الفاتورة", "int"),
    ReportColumn("contractor_name", "المقاول", "text"),
    ReportColumn("item_name", "وصف البند", "text"),
    ReportColumn("quantity", "الكمية", "qty"),
    ReportColumn("price", "السعر", "money"),
    ReportColumn("total", "الإجمالي", "money"),
    ReportColumn("project_title", "اسم المشروع", "text"),
    ReportColumn("customer_name", "المالك (العميل)", "text"),
    ReportColumn("unit_name", "الوحدة", "text"),
    ReportColumn("payment_type", "نوع الدفع", "text", screen=False, print=False),
    ReportColumn("cheque_no", "رقم الشيك", "text", screen=False, print=False),
    ReportColumn("amount_paid", "المدفوع (العقد)", "money", screen=False, print=False),
)
COLUMNS = {c.key: c.title for c in COLUMNS_SPEC}
# العمود الذي يُحذف من الجدول عند التجميع به (يظهر في سطر المجموعة).
HIDDEN_BY_GROUP = {"project": {"project_title"}, "contractor": {"contractor_name"}, "item": {"item_name"},
                   "invoice": {"invoice_date", "invoice_no", "contractor_name"}, None: set()}
GROUP_CHOICES = (("project", "المشروع"), ("contractor", "المقاول"), ("item", "البند"), ("invoice", "العقد"),
                 (None, "بدون"))
PIE_CHOICES = (("project", "المشروع"), ("contractor", "المقاول"), ("item", "البند"))
MONEY_COLUMNS = {"price", "total", "amount_paid"}
_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter       # تُحسب مرّة واحدة (أداء)
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter
CENTER_COLUMNS = {"invoice_date", "invoice_no", "quantity", "price", "total"}


def cell_text(key: str, value: Any) -> str:
    if key == "invoice_date":
        return fmt_date(value)
    if key in MONEY_COLUMNS:
        return fmt_money(value)
    if key == "quantity":
        return qty_text(value)
    return "—" if value in (None, "") and key in ("customer_name", "unit_name", "cheque_no") else ("" if value is None else str(value))


class ContractsReportScreen(QWidget):
    TARGET = "contracts_report"
    TITLE = "تقرير عقود المقاولين"
    ICON = "👷"

    def __init__(self, service: ContractsReportService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or ContractsReportService()
        self.data: dict[str, Any] = {"rows": [], "cards": {}}
        self.group_key: str | None = "project"
        self.pie_key = "project"
        self.payment_type: str | None = None
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, COLUMNS_SPEC)
        self.collapsed: set[Any] = set()
        self.group_rows_map: dict[int, Any] = {}          # صفّ الجدول ← مفتاح المجموعة (لسطور العناوين)
        self.setObjectName("contractsReport")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle(f"{self.ICON}  {self.TITLE}")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(self._style())
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(7)
        root.addWidget(self._header())
        root.addWidget(self._filters())
        root.addLayout(self._cards())
        root.addLayout(self._body(), 1)
        root.addWidget(self._footer())
        self.show_report()

    # ---- الصلاحيات --------------------------------------------------------------------------
    def can(self, action: str) -> bool:
        return SESSION.can(self.service.code(action))

    # ---- البناء -----------------------------------------------------------------------------
    @staticmethod
    def _style() -> str:
        return f"""
            QWidget#contractsReport {{ background:#EEF2F6; }}
            QWidget#contractsReport QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:#111827; }}
            QWidget#contractsReport QLabel {{ background:transparent; }}
            QFrame#card {{ background:#FFFFFF; border:1px solid #E5E7EB; border-radius:10px; }}
            QFrame#reportHeader {{ background:{GREEN}; border-radius:10px; }}
            QFrame#reportHeader QLabel {{ color:#FFFFFF; }}
            QLabel#pill {{ border:1px solid rgba(255,255,255,0.35); background:rgba(255,255,255,0.10);
                border-radius:8px; padding:5px 12px; font-size:13px; color:#FFFFFF; }}
            QPushButton#chip {{ background:#FFFFFF; color:#374151; border:1px solid #D1D5DB; border-radius:15px;
                padding:4px 13px; font-weight:800; font-size:12.5px; }}
            QPushButton#chip:checked {{ background:{GREEN}; border-color:{GREEN}; color:#FFFFFF; }}
            QPushButton#seg {{ background:#FFFFFF; color:#374151; border:1px solid #D1D5DB; padding:5px 12px;
                font-weight:800; font-size:12.5px; border-radius:0px; }}
            QPushButton#seg:checked {{ background:{GREEN}; border-color:{GREEN}; color:#FFFFFF; }}
            QDateEdit {{ background:#FFFFFF; color:#374151; border:1px solid #D1D5DB; border-radius:6px;
                padding:4px 8px; min-height:22px; }}
            QLabel#fieldLabel {{ font-weight:900; font-size:13px; }}
            QLabel#cardTitle {{ color:{GREEN_DARK}; font-size:14px; font-weight:900; }}
            QTableWidget {{ background:#FFFFFF; alternate-background-color:#F8FAFC; gridline-color:#EEF1F4;
                border:none; font-size:12px; selection-background-color:#DDF3E6; selection-color:#111827; }}
            QTableWidget QHeaderView::section {{ background:{GREEN}; color:#FFFFFF; font-weight:900; padding:4px;
                border:none; border-left:1px solid {GREEN_DARK}; font-size:12px; }}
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
        sub = QLabel("— عقود مقاولي الباطن")
        sub.setStyleSheet("font-size:12px; opacity:0.9;")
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

    def _field(self, label: str, widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(5)
        text = QLabel(label)
        text.setObjectName("fieldLabel")
        row.addWidget(text)
        row.addWidget(widget)
        return row

    def _pick(self, title: str, kind: str, width: int) -> PickField:
        field = PickField(title, kind, self.service.lookup)
        field.setPlaceholderText("الكلّ")
        field.setFixedWidth(width)
        field.edit.setStyleSheet("QLineEdit { background:#FFFFFF; color:#111827; border:1px solid #D1D5DB; "
                                 "border-radius:6px; padding:3px 8px; min-height:22px; font-size:13px; font-weight:800; }")
        for button in (field.button, field.clear_button):
            button.setFixedSize(30, 30)
        return field

    @staticmethod
    def _button(text: str, color: str, slot) -> QPushButton:  # noqa: ANN001
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(f"QPushButton {{ background:{color}; color:#FFFFFF; border:none; border-radius:7px; "
                             "padding:7px 13px; font-weight:900; font-size:13px; }"
                             "QPushButton:disabled { background:#94A3B8; }")
        button.clicked.connect(slot)
        return button

    def _filters(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        outer = QVBoxLayout(bar)
        outer.setContentsMargins(10, 7, 10, 7)
        outer.setSpacing(6)
        first = QHBoxLayout()
        first.setSpacing(12)
        self.contractor = self._pick("المقاول", "con", 250)
        self.date_from, self.date_to = NullableDateEdit(today=True), NullableDateEdit(today=True)   # افتراضيًّا اليوم
        for edit in (self.date_from, self.date_to):
            edit.setFixedWidth(128)
        self.project = self._pick("المشروع", "prj", 290)
        self.item = QLineEdit()
        self.item.setPlaceholderText("الكلّ — اكتب جزءًا من الوصف")
        self.item.setFixedWidth(250)
        self.item.setClearButtonEnabled(True)
        self.item.setStyleSheet("QLineEdit { background:#FFFFFF; color:#111827; border:1px solid #D1D5DB; "
                                "border-radius:6px; padding:3px 8px; min-height:22px; font-size:13px; "
                                "font-weight:800; }")
        self.item.returnPressed.connect(self.show_report)
        first.addLayout(self._field("المقاول", self.contractor))
        first.addLayout(self._field("من تاريخ", self.date_from))
        first.addLayout(self._field("إلى تاريخ", self.date_to))
        first.addLayout(self._field("المشروع", self.project))
        first.addLayout(self._field("وصف البند", self.item))
        first.addStretch(1)
        second = QHBoxLayout()
        second.setSpacing(8)
        label = QLabel("نوع الدفع")
        label.setObjectName("fieldLabel")
        second.addWidget(label)
        self.type_buttons: dict[str | None, QPushButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for index, (value, text) in enumerate(((None, "الكل"), (CREDIT, "أجل"), (CASH, "نقدى"))):
            button = QPushButton(text)
            button.setObjectName("seg")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _c=False, v=value: self._choose_type(v))
            group.addButton(button)
            second.addWidget(button)
            self.type_buttons[value] = button
        self.type_buttons[None].setChecked(True)
        second.addSpacing(14)
        self.show_button = self._button("🔎 عرض", GREEN, self.show_report)
        self.preview_button = self._button("👁 معاينة", "#0F766E", self.preview)
        self.print_button = self._button("🖨 طباعة", "#374151", self.print_report)
        self.pdf_button = self._button("PDF", BLUE, self.save_pdf)
        self.excel_button = self._button("Excel 📊", "#15803D", self.export_excel)
        self.clear_button = self._button("✖ تفريغ", "#6B7280", self.reset_filters)
        self.columns_button = self._button("⚙ الأعمدة", "#7C3AED", self.choose_columns)
        self.exit_button = self._button("خروج", "#374151", self.close)
        self.preview_button.setEnabled(self.can("preview"))
        self.print_button.setEnabled(self.can("print"))
        self.pdf_button.setEnabled(self.can("print"))
        self.excel_button.setEnabled(self.can("export"))
        for button in (self.show_button, self.preview_button, self.print_button, self.pdf_button, self.excel_button,
                       self.columns_button, self.clear_button):
            second.addWidget(button)
        second.addStretch(1)
        second.addWidget(self.exit_button)
        outer.addLayout(first)
        outer.addLayout(second)
        return bar

    def _cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.card_total = KpiCard("👷", "إجمالي العقود", GREEN)
        self.card_paid = KpiCard("💵", "إجمالي المدفوع نقدًا", RED)
        self.card_invoices = KpiCard("🧾", "عدد العقود", BLUE)
        for card in (self.card_total, self.card_paid, self.card_invoices):
            row.addWidget(card, 1)
        return row

    def _body(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        # البنود
        table_card = QFrame()
        table_card.setObjectName("card")
        box = QVBoxLayout(table_card)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(10, 6, 10, 6)
        bar.setSpacing(6)
        label = QLabel("تجميع:")
        label.setObjectName("fieldLabel")
        bar.addWidget(label)
        self.group_buttons: dict[str | None, QPushButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text in GROUP_CHOICES:
            button = QPushButton(text)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _c=False, k=key: self.set_group(k))
            group.addButton(button)
            bar.addWidget(button)
            self.group_buttons[key] = button
        self.group_buttons[self.group_key].setChecked(True)
        bar.addStretch(1)
        self.collapse_button = self._button("⊟ طيّ الكلّ", "#6B7280", self.toggle_all)
        bar.addWidget(self.collapse_button)
        box.addLayout(bar)
        self.table = QTableWidget()
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        style_table(self.table)                       # حدود بين الأعمدة + التفاف النصّ
        self.table.cellClicked.connect(self._cell_clicked)
        box.addWidget(self.table, 1)
        row.addWidget(table_card, 1)
        # الرسم الدائري
        pie_card = QFrame()
        pie_card.setObjectName("card")
        pie_card.setFixedWidth(330)
        pbox = QVBoxLayout(pie_card)
        pbox.setContentsMargins(10, 8, 10, 8)
        pbox.setSpacing(6)
        title = QLabel("🥧 توزيع العقود")
        title.setObjectName("cardTitle")
        pbox.addWidget(title)
        chips = QHBoxLayout()
        chips.setSpacing(5)
        self.pie_buttons: dict[str, QPushButton] = {}
        pgroup = QButtonGroup(self)
        pgroup.setExclusive(True)
        for key, text in PIE_CHOICES:
            button = QPushButton(text)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _c=False, k=key: self.set_pie(k))
            pgroup.addButton(button)
            chips.addWidget(button)
            self.pie_buttons[key] = button
        self.pie_buttons[self.pie_key].setChecked(True)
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
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color:#6B7280; font-size:12px; font-weight:800;")
        row.addWidget(label)
        row.addWidget(self.total_label)
        row.addStretch(1)
        row.addWidget(self.count_label)
        return bar

    # ---- الفلاتر ----------------------------------------------------------------------------
    def _choose_type(self, value: str | None) -> None:
        self.payment_type = value
        self.show_report()

    def filters(self) -> ReportFilters:
        return ReportFilters(contractor_id=self.contractor.value(), date_from=self.date_from.value(),
                             date_to=self.date_to.value(), project_id=self.project.value(),
                             item_text=self.item.text().strip() or None, payment_type=self.payment_type)

    def reset_filters(self) -> None:
        for field in (self.contractor, self.project):
            field.set_value(None)
        self.item.clear()
        self.date_from.set_today()                   # «تفريغ» يُعيد التاريخ الافتراضي: اليوم
        self.date_to.set_today()
        self.payment_type = None
        self.type_buttons[None].setChecked(True)
        self.show_report()

    # ---- العرض ------------------------------------------------------------------------------
    def show_report(self) -> bool:
        """«عرض»: استعلام واحد بالفلاتر، ثم الكروت والجدول والرسم."""
        try:
            self.data = self.service.run(self.filters())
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
        rows, cards = self.data["rows"], self.data["cards"]
        self.card_total.set(fmt_money(cards["total"]), f"{cards['lines']:,} سطرًا")
        self.card_paid.set(fmt_money(cards["paid"]), f"{cards['cash_invoices']:,} عقد نقدى")
        self.card_invoices.set(f"{cards['invoices']:,}", f"{cards['lines']:,} سطرًا")
        self.total_label.setText(fmt_money(cards["total"]))
        self.count_label.setText(f"{cards['lines']:,} سطرًا · {cards['invoices']:,} عقدًا")
        self.fill_table()
        self.fill_pie()

    # ---- الجدول -----------------------------------------------------------------------------
    def visible_columns(self) -> list[str]:
        """أعمدة الشاشة بما اختاره المستخدم (⚙ الأعمدة)، دون عمود التجميع (يظهر في سطر المجموعة)."""
        hidden = HIDDEN_BY_GROUP[self.group_key]
        keys = [c.key for c in self.prefs.screen_columns() if c.key not in hidden]
        return keys or ["total"]

    def choose_columns(self) -> bool:
        """نافذة «⚙ اختيار الأعمدة»: تُحفظ للمستخدم الحالي ولهذا التقرير، وتسري فورًا على الشاشة."""
        dialog = ColumnsDialog(self.prefs, self.TITLE, self)
        if not dialog.exec():
            return False
        try:
            self.prefs.save()
        except OSError as exc:
            messages.show_error(self, "حفظ الأعمدة", exc)
        self.fill_table()
        return True

    def set_group(self, key: str | None) -> None:
        self.group_key = key
        self.collapsed.clear()
        self.collapse_button.setText("⊟ طيّ الكلّ")
        self.collapse_button.setEnabled(key is not None)
        self.fill_table()

    @staticmethod
    def _item(text: str, key: str = "", bold: bool = False, fg: str | None = None, bg: str | None = None,
              align_right: bool = False) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setTextAlignment(_ALIGN_RIGHT if align_right and key not in CENTER_COLUMNS else _ALIGN_CENTER)
        if fg:
            item.setForeground(QBrush(QColor(fg)))
        if bg:
            item.setBackground(QBrush(QColor(bg)))
        return item

    def fill_table(self) -> None:
        columns = self.visible_columns()
        rows = self.data["rows"]
        begin_fill(self.table)                       # تفريغ سريع قبل التعبئة (أداء)
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([COLUMNS[c] for c in columns])
        self.group_rows_map = {}
        entries: list[tuple[str, Any]] = []
        if self.group_key is None:
            entries = [("row", r) for r in rows]
        else:
            for group in group_rows(rows, self.group_key):
                entries.append(("head", group))
                entries.extend(("row", r) for r in group["rows"])
                entries.append(("sub", group))
        self.table.setRowCount(len(entries))
        self.table.setAlternatingRowColors(self.group_key is None)
        head_bg, sub_bg = "#E3F4E8", "#F0FDF4"
        current: Any = None
        for index, (kind, payload) in enumerate(entries):
            if kind == "head":
                current = payload["id"]
                self.group_rows_map[index] = current
                mark = "▸" if current in self.collapsed else "▾"
                invoice = self.group_key == "invoice"
                first = payload["rows"][0]
                extra = (f" — {first['contractor_name'] or '—'} · {first['payment_type'] or '—'}" if invoice
                         else f" — {payload['invoices']:,} عقدًا")
                text = (f"{mark} {payload['name']}{extra} · {len(payload['rows']):,} سطرًا · "
                        f"الإجمالي {plain(fmt_money(payload['total']))}")
                self.table.setSpan(index, 0, 1, len(columns))
                self.table.setItem(index, 0, self._item(text, bold=True, fg=GREEN_DARK, bg=head_bg, align_right=True))
            elif kind == "sub":
                self._place_sub_total(index, columns, payload, sub_bg)
            else:
                for col, key in enumerate(columns):
                    text = cell_text(key, payload.get(key))
                    fg = None
                    self.table.setItem(index, col, self._item(text, key, fg=fg, align_right=True))
        stretch = columns.index("item_name") if "item_name" in columns else (
            columns.index("project_title") if "project_title" in columns else 0)
        self._apply_collapsed(entries)
        self.table.setUpdatesEnabled(True)
        fit_rows(self.table, stretch)                 # حدود الأعمدة + التفاف النصّ (طلب المستخدم 2026-12-02)
        self._entries = entries

    def _place_sub_total(self, index: int, columns: list[str], group: dict, bg: str) -> None:
        """سطر إجمالي المجموعة: النصّ يمتدّ على ما قبل عمود «الإجمالي»، والمبلغ تحته."""
        if "total" not in columns:                       # أخفى المستخدم عمود الإجمالي من الشاشة
            self.table.setSpan(index, 0, 1, len(columns))
            self.table.setItem(index, 0, self._item(f"إجمالي {group['name']} — {plain(fmt_money(group['total']))}",
                                                    fg=GREEN_DARK, bg=bg, align_right=True))
            return
        total_col = columns.index("total")
        if total_col > 0:
            self.table.setSpan(index, 0, 1, total_col)
        self.table.setItem(index, 0, self._item(f"إجمالي {group['name']}", fg=GREEN_DARK, bg=bg, align_right=True))
        self.table.setItem(index, total_col, self._item(fmt_money(group["total"]), "total", fg=GREEN_DARK, bg=bg))
        for col in range(total_col + 1, len(columns)):
            self.table.setItem(index, col, self._item("", bg=bg))

    def _apply_collapsed(self, entries: list[tuple[str, Any]]) -> None:
        current: Any = None
        for index, (kind, payload) in enumerate(entries):
            if kind == "head":
                current = payload["id"]
            elif kind in ("row", "sub") and self.group_key is not None:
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
        ids = {g["id"] for g in group_rows(self.data["rows"], self.group_key)} if self.group_key else set()
        if self.collapsed >= ids and ids:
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
        self.donut.theme = pie_theme(slices)
        self.donut.set_slices(slices, total)
        self.legend.setRowCount(len(slices))
        for index, s in enumerate(slices):
            color = OTHER_COLOR if s["kind"] == "other" else PALETTE[index % len(PALETTE)]
            name = self._item(s["title"], align_right=True)
            amount = self._item(fmt_money(s["amount"]))
            percent = self._item(f"{s['amount'] / total * 100:.1f}%" if total else "")
            self.legend.setItem(index, 0, name)
            self.legend.setItem(index, 1, amount)
            self.legend.setItem(index, 2, percent)
            name.setIcon(self._dot(color))

    @staticmethod
    def _dot(color: str):  # noqa: ANN205
        pixmap = QPixmap(12, 12)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(0, 0, 12, 12, 3, 3)
        painter.end()
        return QIcon(pixmap)

    # ---- الطباعة والتصدير (مؤقّتة حتى تصاميم الطباعة) --------------------------------------
    def filter_text(self) -> str:
        f = self.filters()
        parts = []
        for field, title in ((self.contractor, "المقاول"), (self.project, "المشروع")):
            if field.value() is not None:
                parts.append(f"{title}: {field.text()}")
        if f.item_text:
            parts.append(f"وصف البند: {f.item_text}")
        if f.date_from or f.date_to:
            parts.append(f"الفترة: {fmt_date(f.date_from) or '…'} إلى {fmt_date(f.date_to) or '…'}")
        if f.payment_type:
            parts.append(f"نوع الدفع: {f.payment_type}")
        return " · ".join(parts) or "كلّ العقود"

    def print_document(self) -> rp.ReportDocument:
        """صفحة الطباعة (التصميم 1): الكروت والأعمدة المختارة «للطباعة» والسطور ومجموع الإجمالي."""
        cards = self.data["cards"]
        columns = self.prefs.print_columns()
        text_kinds = {c.key for c in columns if c.kind == "text"}
        rows = [[plain(cell_text(c.key, r.get(c.key))) for c in columns] for r in self.data["rows"]]
        keys = [c.key for c in columns]
        return rp.ReportDocument(
            title=self.TITLE, subtitle="عقود مقاولي الباطن", filter_text=self.filter_text(),
            cards=[rp.PrintCard("إجمالي العقود", plain(fmt_money(cards["total"])), f"{cards['lines']:,} سطرًا", GREEN),
                   rp.PrintCard("إجمالي المدفوع نقدًا", plain(fmt_money(cards["paid"])),
                                f"{cards['cash_invoices']:,} عقد نقدى", "#B91C1C"),
                   rp.PrintCard("عدد العقود", f"{cards['invoices']:,}", f"{cards['lines']:,} سطرًا", "#1D4ED8")],
            columns=[rp.PrintColumn(c.title, "right" if c.key in text_kinds else "center") for c in columns],
            rows=rows, total_index=keys.index("total") if "total" in keys else None,
            total_text=plain(fmt_money(cards["total"])), user=SESSION.username or "")

    def preview(self) -> None:
        """«معاينة»: يفتح ملفّ PDF مباشرةً في قارئ PDF."""
        try:
            rp.preview_pdf(self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "المعاينة", exc)

    def print_report(self) -> None:
        """«طباعة»: نافذة اختيار الطابعة ثم الطباعة (التصميم 1، A4 أفقي)."""
        try:
            rp.print_dialog(self, self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "الطباعة", exc)

    def save_pdf(self) -> None:
        """«PDF»: يسأل أين يحفظ، ثم يفتح الملفّ بعد الحفظ."""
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
        for key, title, first in (("project", "ملخّص بالمشروع", "المشروع"), ("contractor", "ملخّص بالمقاول", "المقاول"),
                                  ("item", "ملخّص بالبند", "البند")):
            out.append(SummarySheet(title, first, [(g["name"], g["invoices"], len(g["rows"]), g["total"])
                                                   for g in group_rows(self.data["rows"], key)]))
        return out

    def export_to(self, path: Path) -> bool:
        """Excel: ورقة «التقرير» (الأعمدة المختارة «للطباعة / Excel») + ثلاث أوراق ملخّص."""
        cards = self.data["cards"]
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("إجمالي العقود", cards["total"]), ("إجمالي المدفوع نقدًا", cards["paid"]),
                 ("عدد العقود", cards["invoices"]), ("عدد السطور", cards["lines"])],
                self.prefs.print_columns(), self.data["rows"], SESSION.username or "",
                summaries=self.summaries())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(self.data['rows']):,} سطرًا.")
        return True


__all__ = ["ContractsReportScreen"]
