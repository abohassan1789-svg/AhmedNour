"""شاشة «تقرير المشتريات» (المرحلة 9 — التقرير 1) — النموذج 5 الذي اختاره المستخدم (2026-12-02) مع فلتر الصنف:

```
┌ ترويسة خضراء: 🧾 تقرير المشتريات ····························· المستخدم · التاريخ ┐
│ المورد [🔍✕] · من · إلى · المشروع [🔍✕] · الصنف [🔍✕] · نوع الفاتورة [الكل|مشتريات|مرتجع مشتريات]   │
│ [🔎 عرض] [👁 معاينة] [🖨 طباعة] [PDF] [Excel] [✖ تفريغ] [خروج]                                   │
├ ثلاث كروت: إجمالي المشتريات · إجمالي مرتجع المشتريات · عدد الفواتير ───────────────────────────┤
│ ┌ البنود: تجميع [المشروع|الصنف|الفاتورة|بدون] ┐  ┌ 🥧 الرسم الدائري [المشروع|الصنف|المورد] ┐ │
│ │ ▾ مشروع — 24 فاتورة · 153 سطرًا · الإجمالي   │  │ حلقة + جدول القيم والنسب                │ │
│ │   التاريخ · الفاتورة · الصنف · الكمية · السعر · الإجمالي · المالك · الوحدة │  └──────────────────────────┘ │
│ └ إجمالي المشروع ┘                                                                               │
```

* **الحسابات كما في الأكسس** (``purchase_report_service``): إجمالي السطر = الكمية × السعر، والإجمالي العام =
  ``Sum([total])``. والمشروع والمالك والوحدة من **البند** (تطوير مُعتمَد بنموذجه).
* خانات المورد والمشروع والصنف بلا قوائم منسدلة: نصّ + 🔍 نافذة بحث منبثقة تُحمَّل عند فتحها فقط (``PickField``).
* المجموعات تُطوى وتُفتح بالنقر على سطرها. والمعاينة والطباعة وPDF **مؤقّتة** حتى تصاميم الطباعة العشرة (القاعدة 14).
* قراءة فقط: لا تعديل في أيّ بيانات. والصلاحيات ``rep.purchase_report.view/preview/print/export``.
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
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.repositories.purchase_report_repository import PURCHASE, RETURN
from app.security.session import SESSION
from app.services.purchase_report_service import (
    PIE_SLICES,
    PurchaseReportService,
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
from app.ui.screens.dashboard_widgets import LIGHT, Donut, fmt_date, fmt_int, fmt_money, plain
from app.ui.screens.projects_screen import NullableDateEdit

GREEN, GREEN_DARK, RED, BLUE, VIOLET = "#137A38", "#0F6B30", "#DC2626", "#2563EB", "#7C3AED"
PALETTE = ["#137A38", "#2563EB", "#D97706", "#7C3AED", "#0891B2", "#DC2626"]
OTHER_COLOR = "#9CA3AF"

# أعمدة التقرير (المفتاح، العنوان، النوع، تظهر في الشاشة، تظهر في الطباعة/PDF/Excel) — ويختار المستخدم منها (⚙ الأعمدة).
COLUMNS_SPEC = (
    ReportColumn("invoice_date", "التاريخ", "date"),
    ReportColumn("invoice_no", "رقم الفاتورة", "int"),
    ReportColumn("invoice_type", "النوع", "text", screen=False, print=False),
    ReportColumn("supplier_name", "المورد", "text", screen=False, print=False),
    ReportColumn("item_name", "اسم الصنف", "text"),
    ReportColumn("quantity", "الكمية", "int"),
    ReportColumn("price", "السعر", "money"),
    ReportColumn("total", "الإجمالي", "money"),
    ReportColumn("project_title", "اسم المشروع", "text"),
    ReportColumn("customer_name", "المالك (العميل)", "text"),
    ReportColumn("unit_name", "الوحدة", "text"),
    ReportColumn("payment_type", "نوع الدفع", "text", screen=False, print=False),
)
COLUMNS = {c.key: c.title for c in COLUMNS_SPEC}
# العمود الذي يُحذف من الجدول عند التجميع به (يظهر في سطر المجموعة).
HIDDEN_BY_GROUP = {"project": {"project_title"}, "item": {"item_name"}, "invoice": {"invoice_date", "invoice_no"},
                   None: set()}
GROUP_CHOICES = (("project", "المشروع"), ("item", "الصنف"), ("invoice", "الفاتورة"), (None, "بدون"))
PIE_CHOICES = (("project", "المشروع"), ("item", "الصنف"), ("supplier", "المورد"))
MONEY_COLUMNS = {"price", "total"}
_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter       # تُحسب مرّة واحدة (أداء)
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter
CENTER_COLUMNS = {"invoice_date", "invoice_no", "quantity", "price", "total"}


def cell_text(key: str, value: Any) -> str:
    if key == "invoice_date":
        return fmt_date(value)
    if key in MONEY_COLUMNS:
        return fmt_money(value)
    if key == "quantity":
        return fmt_int(value)
    return "—" if value in (None, "") and key in ("customer_name", "unit_name") else ("" if value is None else str(value))


def pie_theme(slices: list[dict]):
    colors = {s["kind"]: (OTHER_COLOR if s["kind"] == "other" else PALETTE[i % len(PALETTE)])
              for i, s in enumerate(slices)}
    return dataclasses.replace(LIGHT, slice_colors=colors)


class KpiCard(QFrame):
    """كارت ملخّص: عنوان وقيمة كبيرة وسطر صغير، بشريط لونيّ في أعلاه."""

    def __init__(self, icon: str, title: str, color: str) -> None:
        super().__init__()
        self.setObjectName("kpi")
        self.setStyleSheet(f"QFrame#kpi {{ background:#FFFFFF; border:1px solid #E5E7EB; border-top:4px solid {color};"
                           "border-radius:10px; }")
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 8, 14, 8)
        box.setSpacing(0)
        top = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setStyleSheet("color:#6B7280; font-size:12px; font-weight:800;")
        mark = QLabel(icon)
        mark.setStyleSheet("font-size:22px;")
        top.addWidget(self.title, 1)
        top.addWidget(mark)
        self.value = QLabel("0.00")
        self.value.setStyleSheet(f"color:{color}; font-size:22px; font-weight:900;")
        self.sub = QLabel("")
        self.sub.setStyleSheet("color:#6B7280; font-size:11px; font-weight:800;")
        box.addLayout(top)
        box.addWidget(self.value)
        box.addWidget(self.sub)

    def set(self, value: str, sub: str) -> None:
        self.value.setText(value)
        self.sub.setText(sub)


class PurchaseReportScreen(QWidget):
    TARGET = "purchase_report"
    TITLE = "تقرير المشتريات"
    ICON = "🧾"

    def __init__(self, service: PurchaseReportService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or PurchaseReportService()
        self.data: dict[str, Any] = {"rows": [], "cards": {}}
        self.group_key: str | None = "project"
        self.pie_key = "project"
        self.invoice_type: str | None = None
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, COLUMNS_SPEC)
        self.collapsed: set[Any] = set()
        self.group_rows_map: dict[int, Any] = {}          # صفّ الجدول ← مفتاح المجموعة (لسطور العناوين)
        self.setObjectName("purchaseReport")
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
            QWidget#purchaseReport {{ background:#EEF2F6; }}
            QWidget#purchaseReport QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:#111827; }}
            QWidget#purchaseReport QLabel {{ background:transparent; }}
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
        sub = QLabel("— مشتريات ومرتجع مشتريات")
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
        self.supplier = self._pick("المورد", "sup", 250)
        self.date_from, self.date_to = NullableDateEdit(today=True), NullableDateEdit(today=True)   # افتراضيًّا اليوم
        for edit in (self.date_from, self.date_to):
            edit.setFixedWidth(128)
        self.project = self._pick("المشروع", "prj", 290)
        self.item = self._pick("الصنف", "itm", 250)
        first.addLayout(self._field("المورد", self.supplier))
        first.addLayout(self._field("من تاريخ", self.date_from))
        first.addLayout(self._field("إلى تاريخ", self.date_to))
        first.addLayout(self._field("المشروع", self.project))
        first.addLayout(self._field("الصنف", self.item))
        first.addStretch(1)
        second = QHBoxLayout()
        second.setSpacing(8)
        label = QLabel("نوع الفاتورة")
        label.setObjectName("fieldLabel")
        second.addWidget(label)
        self.type_buttons: dict[str | None, QPushButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for index, (value, text) in enumerate(((None, "الكل"), (PURCHASE, "مشتريات"), (RETURN, "مرتجع مشتريات"))):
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
        self.card_purchases = KpiCard("🛒", "إجمالي المشتريات", GREEN)
        self.card_returns = KpiCard("↩️", "إجمالي مرتجع المشتريات", RED)
        self.card_invoices = KpiCard("🧾", "عدد الفواتير", BLUE)
        for card in (self.card_purchases, self.card_returns, self.card_invoices):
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
        title = QLabel("🥧 توزيع المشتريات")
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
        self.invoice_type = value
        self.show_report()

    def filters(self) -> ReportFilters:
        return ReportFilters(supplier_id=self.supplier.value(), date_from=self.date_from.value(),
                             date_to=self.date_to.value(), project_id=self.project.value(),
                             item_id=self.item.value(), invoice_type=self.invoice_type)

    def reset_filters(self) -> None:
        for field in (self.supplier, self.project, self.item):
            field.set_value(None)
        self.date_from.set_today()                   # «تفريغ» يُعيد التاريخ الافتراضي: اليوم
        self.date_to.set_today()
        self.invoice_type = None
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
        self.card_purchases.set(fmt_money(cards["purchases"]), f"{cards['purchase_invoices']:,} فاتورة")
        self.card_returns.set(fmt_money(cards["returns"]), f"{cards['return_invoices']:,} فاتورة")
        self.card_invoices.set(f"{cards['invoices']:,}", f"{cards['lines']:,} سطرًا")
        self.total_label.setText(fmt_money(cards["total"]))
        self.count_label.setText(f"{cards['lines']:,} سطرًا · {cards['invoices']:,} فاتورة")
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
                extra = (f" — {first['supplier_name'] or '—'} · {first['invoice_type']}" if invoice
                         else f" — {payload['invoices']:,} فاتورة")
                text = (f"{mark} {payload['name']}{extra} · {len(payload['rows']):,} سطرًا · "
                        f"الإجمالي {plain(fmt_money(payload['total']))}")
                self.table.setSpan(index, 0, 1, len(columns))
                self.table.setItem(index, 0, self._item(text, bold=True, fg=GREEN_DARK, bg=head_bg, align_right=True))
            elif kind == "sub":
                self._place_sub_total(index, columns, payload, sub_bg)
            else:
                for col, key in enumerate(columns):
                    text = cell_text(key, payload.get(key))
                    fg = RED if payload.get("is_return") and key in MONEY_COLUMNS else None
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
        for field, title in ((self.supplier, "المورد"), (self.project, "المشروع"), (self.item, "الصنف")):
            if field.value() is not None:
                parts.append(f"{title}: {field.text()}")
        if f.date_from or f.date_to:
            parts.append(f"الفترة: {fmt_date(f.date_from) or '…'} إلى {fmt_date(f.date_to) or '…'}")
        if f.invoice_type:
            parts.append(f"النوع: {f.invoice_type}")
        return " · ".join(parts) or "كلّ المشتريات"

    def print_document(self) -> rp.ReportDocument:
        """صفحة الطباعة (التصميم 1): الكروت والأعمدة المختارة «للطباعة» والسطور ومجموع الإجمالي."""
        cards = self.data["cards"]
        columns = self.prefs.print_columns()
        text_kinds = {c.key for c in columns if c.kind == "text"}
        rows = [[plain(cell_text(c.key, r.get(c.key))) for c in columns] for r in self.data["rows"]]
        keys = [c.key for c in columns]
        return rp.ReportDocument(
            title=self.TITLE, subtitle="مشتريات ومرتجع مشتريات", filter_text=self.filter_text(),
            cards=[rp.PrintCard("إجمالي المشتريات", plain(fmt_money(cards["purchases"])),
                                f"{cards['purchase_invoices']:,} فاتورة", GREEN),
                   rp.PrintCard("إجمالي مرتجع المشتريات", plain(fmt_money(cards["returns"])),
                                f"{cards['return_invoices']:,} فاتورة", "#B91C1C"),
                   rp.PrintCard("عدد الفواتير", f"{cards['invoices']:,}", f"{cards['lines']:,} سطرًا", "#1D4ED8")],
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
        for key, title, first in (("project", "ملخّص بالمشروع", "المشروع"), ("item", "ملخّص بالصنف", "الصنف"),
                                  ("supplier", "ملخّص بالمورد", "المورد")):
            out.append(SummarySheet(title, first, [(g["name"], g["invoices"], len(g["rows"]), g["total"])
                                                   for g in group_rows(self.data["rows"], key)]))
        return out

    def export_to(self, path: Path) -> bool:
        """Excel: ورقة «التقرير» (الأعمدة المختارة «للطباعة / Excel») + ثلاث أوراق ملخّص."""
        cards = self.data["cards"]
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("إجمالي المشتريات", cards["purchases"]), ("إجمالي مرتجع المشتريات", cards["returns"]),
                 ("عدد الفواتير", cards["invoices"]), ("عدد السطور", cards["lines"])],
                self.prefs.print_columns(), self.data["rows"], SESSION.username or "",
                summaries=self.summaries())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(self.data['rows']):,} سطرًا.")
        return True


__all__ = ["PurchaseReportScreen"]
