"""شاشة «أصناف المشتريات» — النموذج 1 «مثل شاشة الموردين المعتمدة» باختيار المستخدم دون تعديل (2026-12-01).

```
┌ ترويسة خضراء: 🗂 أصناف المشتريات ························· المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][طباعة][خروج]  [الأول][السابق] 1 من 22 [التالي][الأخير] (عرض) │
├ بيانات الصنف ─────────────────────────────────────────────────────────────┤
│ رقم الصنف (تلقائي) · اسم الصنف* (تنبيه إن تكرّر) · سعر الشراء [آخر شراء: 1.70] │
├ حركة الصنف ───────────────────────────────────────────────────────────────┤
│ [إجمالي الكمية] [إجمالي القيمة] [متوسط السعر] [آخر سعر شراء]   [حركة الصنف] │
│ تبويبات: آخر المشتريات (N) · حسب المورد (N) · حسب المشروع (N)               │
└───────────────────────────────────────────────────────────────────────────┘
```

* **لا جدول أصناف في الشاشة**: زرّ «بحث» أو **F1** يفتح نافذة بحث واسعة (رقم الصنف، اسم الصنف، سعر الشراء،
  آخر سعر شراء) والبحث بأيٍّ منها، والاختيار بالنقر المزدوج أو Enter.
* التنقّل (الأول، السابق، التالي، الأخير + «1 من 22») في شريط الأزرار، بترتيب رقم السجلّ كما في الأكسس.
* حركة الصنف من بنود فواتير الشراء (``PurchaseItemService``). **دون مرفقات** (المرحلة 8-ب).
* الجدول الخفيّ ``self.table`` من الشاشة الأساسية يحمل كلّ الأصناف بالترتيب (للتنقّل) ولا يظهر.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.purchase_item_service import PurchaseItemService, parse_price
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen, align_form_right, export_rows_to_excel
from app.ui.common.data_table import DataTable, default_format
from app.ui.common.theme import (
    BORDER_CARD,
    GREEN,
    GREEN_DARK,
    RED,
    TEXT,
    TEXT_MUTED,
    toolbar_button_style,
)
from app.ui.screens.suppliers_screen import TableDialog, fmt_date, fmt_money, stretch_columns, wide_column

AMBER = "#B45309"
BLUE = "#2563EB"

LOOKUP_COLUMNS = [("serial_no", "رقم الصنف"), ("item_name", "اسم الصنف"), ("wholesale_price", "سعر الشراء"),
                  ("last_price", "آخر سعر شراء")]
INVOICE_COLUMNS = [("invoice_no", "رقم الفاتورة"), ("invoice_date", "التاريخ"), ("supplier_name", "المورد"),
                   ("quantity", "الكمية"), ("price", "السعر"), ("total", "الإجمالي"), ("projects", "المشروع")]
SUPPLIER_COLUMNS = [("supplier_name", "المورد"), ("lines_count", "البنود"), ("quantity", "الكمية"),
                    ("price", "متوسط السعر"), ("total", "الإجمالي"), ("last_date", "آخر شراء")]
PROJECT_COLUMNS = [("project_name", "المشروع"), ("quantity", "الكمية"), ("total", "الإجمالي"),
                   ("last_date", "آخر شراء")]
# تبويبات «حركة الصنف» لا تُحمَّل كاملة (طلب المستخدم 2026-12-01: لتخفّ الشاشة): آخر 15 فاتورة، وآخر 5 موردين،
# وآخر 5 مشاريع؛ وكلّ ضغطة على «عرض المزيد» تزيد 5.
INITIAL_ROWS = {"invoices": 15, "suppliers": 5, "projects": 5}
MORE_STEP = 5
MOVE_COLUMNS = [("invoice_date", "التاريخ"), ("invoice_no", "رقم الفاتورة"), ("supplier_name", "المورد"),
                ("quantity", "الكمية"), ("price", "السعر"), ("total", "الإجمالي"), ("project_name", "المشروع"),
                ("customer_name", "العميل"), ("unit_name", "الوحدة")]
LINE_COLUMNS = [("item_name", "الصنف"), ("quantity", "الكمية"), ("price", "سعر الشراء"), ("total", "الإجمالي"),
                ("customer_name", "العميل"), ("project_name", "المشروع"), ("unit_name", "الوحدة")]
EXPORT_COLUMNS = [("serial_no", "رقم الصنف"), ("item_name", "اسم الصنف"), ("wholesale_price", "سعر الشراء"),
                  ("lines_count", "عدد البنود"), ("invoices_count", "عدد الفواتير"),
                  ("quantity", "إجمالي الكمية المشتراة"), ("amount", "إجمالي قيمة المشتريات"),
                  ("average", "متوسط سعر الشراء"), ("min_price", "أقلّ سعر"), ("max_price", "أعلى سعر"),
                  ("last_price", "آخر سعر شراء"), ("last_date", "تاريخ آخر شراء"),
                  ("share", "النسبة من كلّ المشتريات %")]
MONEY_KEYS = {"wholesale_price", "last_price", "price", "total", "amount", "average", "min_price", "max_price"}
DATE_KEYS = {"invoice_date", "last_date"}
NAME_TAKEN = "اسم الصنف موجود من قبل"


def fmt_qty(value: Any) -> str:
    if value is None:
        return ""
    number = float(value)
    return f"{number:,.0f}" if number == int(number) else f"{number:,.2f}"


def cell(key: str, value: Any, row: dict) -> str:
    """تنسيق خلايا جداول الشاشة: المبالغ بفواصل ومنزلتين، والكميات بفواصل، والتواريخ يوم/شهر/سنة."""
    if key in MONEY_KEYS:
        return "" if value is None else fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value)
    if key == "quantity":
        return fmt_qty(value)
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    if key in ("quantity", "lines_count", "invoices_count", "share"):
        return value
    if key in DATE_KEYS:
        return fmt_date(value)
    return default_format(key, value, row)


def last_column_fills(table: DataTable) -> None:
    """الأعمدة على قدر محتواها، والعمود الأخير (المشروع) يملأ الباقي بتمديد القسم الأخير في الجدول.

    (``wide_column`` على العمود الأخير يجمع بين Stretch وتمديد القسم الأخير، فيظهر شريط تمرير أفقي.)"""
    header = table.horizontalHeader()
    last = table.columnCount() - 1
    for index in range(last):
        header.setSectionResizeMode(index, QHeaderView.ResizeToContents)
    header.setSectionResizeMode(last, QHeaderView.Interactive)
    header.setMinimumSectionSize(110)


class MoveCard(QFrame):
    """بطاقة في «حركة الصنف»: العنوان، والقيمة كبيرة، وسطر توضيح صغير تحتها."""

    def __init__(self, title: str, color: str, bg: str = "#FFFFFF", border: str = BORDER_CARD) -> None:
        super().__init__()
        self.setObjectName("moveCard")
        self.setStyleSheet(f"QFrame#moveCard {{ background:{bg}; border:1px solid {border}; border-radius:10px; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(1)
        self.title = QLabel(title)
        self.title.setStyleSheet(f"color:{TEXT_MUTED}; font-size:13px; font-weight:800; background:transparent;")
        self.value = QLabel("0")
        self.value.setStyleSheet(f"color:{color}; font-size:22px; font-weight:900; background:transparent;")
        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color:{TEXT_MUTED}; font-size:12px; font-weight:800; background:transparent;")
        for label in (self.title, self.value, self.sub):
            label.setAlignment(RIGHT)
            layout.addWidget(label)

    def set(self, value: str, sub: str = "") -> None:
        self.value.setText(value)
        self.sub.setText(sub)


class PurchaseItemsScreen(BaseScreen):
    MODULE = "pur"
    TARGET = "purchase_items"
    ATTACH_ENTITY = "biz.purchase_items"           # المرفقات (المرحلة 8-ب)
    TITLE = "أصناف المشتريات"
    ICON = "🗂"
    FORM_TITLE = "بيانات الصنف"
    NEW_TEXT = "جديد"
    COLUMNS = LOOKUP_COLUMNS
    EXIT_LAST = True
    INITIAL_ROWS = INITIAL_ROWS
    MORE_STEP = MORE_STEP

    def __init__(self, service: PurchaseItemService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or PurchaseItemService()
        self.invoices: list[dict] = []
        self.suppliers: list[dict] = []
        self.projects: list[dict] = []
        self.summary: dict[str, Any] = {}
        self.limits = dict(self.INITIAL_ROWS)
        super().__init__(parent)
        self.setMinimumSize(1100, 680)
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل صنف
            self.load(self.table.rows[0]["id"])

    # ---- البناء ------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        root.addWidget(self._build_header())
        root.addWidget(self._build_toolbar())
        form_box = QGroupBox(self.FORM_TITLE)
        form_box.setObjectName("formBox")
        self.build_form(form_box)
        align_form_right(form_box)
        root.addWidget(form_box)
        root.addWidget(self._build_movement_box(), 1)
        # قائمة الشاشة الأساسية (خانة البحث والجدول) لا تظهر: تحمل الأصناف بالترتيب للتنقّل فقط.
        self.list_box = self._build_list_box()
        self.list_box.setParent(self)
        self.list_box.hide()

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("screenHeader")
        header.setStyleSheet(
            f"QFrame#screenHeader {{ background:{GREEN}; border-radius:7px; }}"
            "QLabel { color:#FFFFFF; background:transparent; }"
            "QLabel#hdrIcon { background:rgba(255,255,255,0.16); border:1px solid rgba(255,255,255,0.3); "
            "border-radius:8px; font-size:24px; }"
            "QLabel#hdrMeta { background:rgba(255,255,255,0.14); border:1px solid rgba(255,255,255,0.26); "
            "border-radius:7px; padding:7px 14px; font-weight:800; }")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(16, 9, 16, 9)
        layout.setSpacing(14)
        icon = QLabel(self.ICON)
        icon.setObjectName("hdrIcon")
        icon.setFixedSize(52, 52)
        icon.setAlignment(Qt.AlignCenter)
        title = QLabel(self.TITLE)
        title.setStyleSheet("font-size:28px; font-weight:900;")
        layout.addWidget(icon)
        layout.addWidget(title)
        layout.addStretch(1)
        self.user_meta = QLabel(f"👤 المستخدم: {SESSION.username or ''}")
        self.date_meta = QLabel(f"📅 {dt.date.today():%d/%m/%Y}")
        for meta in (self.user_meta, self.date_meta):
            meta.setObjectName("hdrMeta")
            layout.addWidget(meta)
        return header

    def _build_toolbar(self) -> QFrame:
        bar = super()._build_toolbar()
        layout: QHBoxLayout = bar.layout()
        self.lookup_button = self._button("بحث (F1)", "primary", self.open_lookup)
        self.lookup_button.setToolTip("نافذة البحث عن صنف (F1)")
        # الأسهم بالاتجاه من اليمين: الأول والسابق إلى اليمين، والتالي والأخير إلى اليسار.
        self.first_button = self._nav_button("▶▶ الأول", self.go_first)
        self.prev_button = self._nav_button("▶ السابق", self.go_prev)
        self.next_button = self._nav_button("التالي ◀", self.go_next)
        self.last_button = self._nav_button("الأخير ◀◀", self.go_last)
        self.position_label = QLabel("")
        self.position_label.setAlignment(Qt.AlignCenter)
        self.position_label.setMinimumWidth(64)
        self.position_label.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:900;")
        # الترتيب المعتمد (كالموردين): جديد، تعديل، حفظ، إلغاء، حذف، تحديث، بحث، تصدير، طباعة، خروج
        # ثم التنقّل وشارة الوضع.
        while layout.count():
            layout.takeAt(0)
        order = [self.new_button, self.edit_button, self.save_button, self.cancel_button, self.delete_button,
                 self.refresh_button, self.lookup_button, self.export_button, self.print_button, self.exit_button]
        for button in order:
            layout.addWidget(button)
        layout.addStretch(1)
        for widget in (self.first_button, self.prev_button, self.position_label, self.next_button,
                       self.last_button):
            layout.addWidget(widget)
        layout.addSpacing(6)
        layout.addWidget(self.mode_badge)
        return bar

    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.print_button = self._button("طباعة", "print", self.print_item)
        self.print_button.setVisible(self.has_action("print"))

    def _nav_button(self, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.setFixedHeight(38)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{GREEN_DARK}; border:1px solid #BFE6CF; border-radius:6px; "
            "font-weight:900; padding:6px 9px; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; }")
        button.clicked.connect(slot)
        return button

    def build_form(self, box: QGroupBox) -> None:
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 12, 16, 10)
        grid.setHorizontalSpacing(14)
        self.number = QLineEdit()
        self.number.setReadOnly(True)
        self.number.setFocusPolicy(Qt.NoFocus)
        self.item_name = QLineEdit()
        self.item_name.setMaxLength(200)
        self.item_name.textChanged.connect(self._check_name)
        self.price = QLineEdit()
        self.price.setMaxLength(20)
        self.price.textChanged.connect(self._check_price)
        # «آخر شراء» داخل حقل السعر من جهة اليسار (للمقارنة؛ لا يُحفظ).
        self.last_purchase = QLabel("")
        self.last_purchase.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.last_purchase.setStyleSheet(f"color:{TEXT_MUTED}; font-size:12px; font-weight:800; "
                                         "background:transparent; border:none;")
        inner = QHBoxLayout(self.price)
        inner.setContentsMargins(8, 0, 8, 0)
        inner.addStretch(1)
        inner.addWidget(self.last_purchase)
        self.name_warning = QLabel("")
        self.price_warning = QLabel("")
        for warning in (self.name_warning, self.price_warning):
            warning.setStyleSheet(f"color:{RED}; font-weight:900;")
            warning.setAlignment(RIGHT)
            warning.hide()

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"{text} <span style='color:{RED}'>*</span>" if required else text)
            widget.setAlignment(RIGHT)
            return widget

        name_cell = QHBoxLayout()                    # الاسم وتنبيه «موجود من قبل» بجانبه
        name_cell.setSpacing(8)
        name_cell.addWidget(self.item_name, 1)
        name_cell.addWidget(self.name_warning)
        price_cell = QHBoxLayout()
        price_cell.setSpacing(8)
        price_cell.addWidget(self.price, 1)
        price_cell.addWidget(self.price_warning)
        # سطر واحد من اليمين: رقم الصنف · اسم الصنف · سعر الشراء
        grid.addWidget(label("رقم الصنف"), 0, 0)
        grid.addWidget(self.number, 0, 1)
        grid.addWidget(label("اسم الصنف", True), 0, 2)
        grid.addLayout(name_cell, 0, 3)
        grid.addWidget(label("سعر الشراء"), 0, 4)
        grid.addLayout(price_cell, 0, 5)
        grid.setColumnStretch(1, 10)
        grid.setColumnStretch(3, 16)
        grid.setColumnStretch(5, 10)

    def _build_movement_box(self) -> QGroupBox:
        box = QGroupBox("حركة الصنف")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.quantity_card = MoveCard("إجمالي الكمية المشتراة", TEXT)
        self.amount_card = MoveCard("إجمالي قيمة المشتريات", GREEN)
        self.average_card = MoveCard("متوسط سعر الشراء", BLUE)
        self.last_card = MoveCard("آخر سعر شراء", AMBER, "#FFFBEB", "#FDE68A")
        for card in (self.quantity_card, self.amount_card, self.average_card, self.last_card):
            cards.addWidget(card, 1)
        self.move_button = QPushButton("📄 حركة الصنف")
        self.move_button.setFixedHeight(44)
        self.move_button.setCursor(Qt.PointingHandCursor)
        self.move_button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{GREEN}; border:1px solid #BFE6CF; border-radius:7px; "
            "font-weight:900; padding:6px 18px; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; }")
        self.move_button.clicked.connect(self.show_movement)
        cards.addWidget(self.move_button)
        layout.addLayout(cards)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(
            f"QTabWidget::pane {{ border:1px solid {BORDER_CARD}; border-radius:6px; top:-1px; }}"
            f"QTabBar::tab {{ background:transparent; color:{TEXT_MUTED}; padding:8px 16px; font-weight:900; "
            "border-bottom:3px solid transparent; }"
            f"QTabBar::tab:selected {{ color:{GREEN}; border-bottom:3px solid {GREEN}; }}")
        self.invoices_table = DataTable(INVOICE_COLUMNS, formatter=cell)
        self.invoices_table.doubleClicked.connect(lambda _i: self.show_invoice_lines())
        self.invoices_table.setToolTip("نقر مزدوج = بنود الفاتورة")
        last_column_fills(self.invoices_table)
        self.suppliers_table = DataTable(SUPPLIER_COLUMNS, formatter=cell)
        stretch_columns(self.suppliers_table)
        self.projects_table = DataTable(PROJECT_COLUMNS, formatter=cell)
        stretch_columns(self.projects_table)
        # تحت كلّ جدول: «يُعرض N من M» وزرّ «عرض المزيد» (يزيد 5 في كلّ ضغطة، ويختفي إذا ظهر الكلّ).
        self.shown_labels: dict[str, QLabel] = {}
        self.more_buttons: dict[str, QPushButton] = {}
        for kind, table in (("invoices", self.invoices_table), ("suppliers", self.suppliers_table),
                            ("projects", self.projects_table)):
            page = QWidget()
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 4)
            page_layout.setSpacing(4)
            page_layout.addWidget(table, 1)
            bottom = QHBoxLayout()
            bottom.setContentsMargins(8, 0, 8, 0)
            shown = QLabel("")
            shown.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:800;")
            more = QPushButton(f"⬇ عرض المزيد (+{self.MORE_STEP})")
            more.setCursor(Qt.PointingHandCursor)
            more.setStyleSheet(
                f"QPushButton {{ background:#FFFFFF; color:{GREEN}; border:1px solid #BFE6CF; border-radius:6px; "
                "font-weight:900; padding:5px 16px; } QPushButton:hover { background:#ECFDF3; }")
            more.clicked.connect(lambda _c=False, k=kind: self.show_more(k))
            bottom.addWidget(shown)
            bottom.addStretch(1)
            bottom.addWidget(more)
            page_layout.addLayout(bottom)
            self.shown_labels[kind] = shown
            self.more_buttons[kind] = more
            self.tabs.addTab(page, "")
        layout.addWidget(self.tabs, 1)
        self._set_tab_titles()
        self._update_more()
        return box

    def _totals(self) -> dict[str, int]:
        """العدد الكلّي في كلّ تبويب (من ملخّص الحركة، لا من الصفوف المعروضة)."""
        s = self.summary or {}
        return {"invoices": int(s.get("invoices_count") or 0), "suppliers": int(s.get("suppliers_count") or 0),
                "projects": int(s.get("projects_count") or 0)}

    def _set_tab_titles(self) -> None:
        totals = self._totals()
        self.tabs.setTabText(0, f"🧾 آخر المشتريات ({totals['invoices']})")
        self.tabs.setTabText(1, f"🚚 حسب المورد ({totals['suppliers']})")
        self.tabs.setTabText(2, f"🏢 حسب المشروع ({totals['projects']})")

    def _update_more(self) -> None:
        totals = self._totals()
        for kind, rows in (("invoices", self.invoices), ("suppliers", self.suppliers), ("projects", self.projects)):
            total = totals[kind]
            self.shown_labels[kind].setText(f"يُعرض {len(rows)} من {total}" if total else "")
            self.more_buttons[kind].setVisible(len(rows) < total)

    def _fetch(self, kind: str, item_id: int) -> list[dict]:
        fetch = {"invoices": self.service.item_invoices, "suppliers": self.service.by_supplier,
                 "projects": self.service.by_project}[kind]
        return fetch(item_id, self.limits[kind])

    def show_more(self, kind: str) -> None:
        """«عرض المزيد»: يزيد صفوف التبويب 5 (من القاعدة، فلا يُحمَّل إلا ما يُعرض)."""
        if self.current_id is None:
            return
        self.limits[kind] += self.MORE_STEP
        try:
            rows = self._fetch(kind, int(self.current_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل حركة الصنف", exc)
            return
        table = {"invoices": self.invoices_table, "suppliers": self.suppliers_table,
                 "projects": self.projects_table}[kind]
        setattr(self, kind, rows)
        table.set_rows(rows)
        self._update_more()

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.item_name, self.price]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_items()

    def lookup_rows(self) -> list[dict]:
        return self.service.lookup_rows()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_item(int(record_id))

    def fill_form(self, record: dict) -> None:
        self.number.setText(str(record.get("serial_no") if record.get("serial_no") is not None else ""))
        self.item_name.setText(record.get("item_name") or "")
        self.price.setText(fmt_money(record.get("wholesale_price")))
        self._set_warning(self.name_warning, "")
        self._set_warning(self.price_warning, "")
        self.load_movement(record)

    def clear_form(self) -> None:
        for field in (self.number, self.item_name, self.price):
            field.clear()
        self._set_warning(self.name_warning, "")
        self._set_warning(self.price_warning, "")
        self.load_movement(None)

    def collect(self) -> dict:
        return {"item_name": self.item_name.text(), "wholesale_price": self.price.text()}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            return self.service.create_item(payload)
        self.service.update_item(int(record_id), payload, expected_version=self.current_version)
        return int(record_id)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_item(int(record_id), expected_version=self.current_version)

    def set_mode(self, mode: str) -> None:
        super().set_mode(mode)
        self.number.setPlaceholderText("تلقائي" if mode == "new" else "")
        if mode == "new":
            try:                                  # رقم الصنف التالي كما يظهر في الأكسس (يُحسب من جديد عند الحفظ)
                self.number.setText(str(self.service.next_serial()))
            except Exception:  # noqa: BLE001
                self.number.clear()
            self.price.setText("0.00")
            self.item_name.setFocus()
        if mode == "edit":
            self.item_name.setFocus()

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        has_record = self.current_id is not None
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and has_record and self.can("print"))
        self.move_button.setEnabled(idle and has_record)
        self._update_navigation()

    # ---- التحقّق الفوري -------------------------------------------------------
    def _check_name(self) -> None:
        if self.mode not in ("new", "edit"):
            self._set_warning(self.name_warning, "")
            return
        try:
            taken = self.service.name_taken(self.item_name.text(), self.current_id)
        except Exception:  # noqa: BLE001 — التحقّق الفوري لا يوقف الكتابة (والحفظ يتحقّق مرّة أخرى)
            taken = False
        self._set_warning(self.name_warning, f"⚠ {NAME_TAKEN}" if taken else "")

    def _check_price(self) -> None:
        if self.mode not in ("new", "edit"):
            self._set_warning(self.price_warning, "")
            return
        try:
            parse_price(self.price.text())
        except BusinessError as exc:
            self._set_warning(self.price_warning, f"⚠ {str(exc).rstrip('.')}")
            return
        self._set_warning(self.price_warning, "")

    @staticmethod
    def _set_warning(widget: QLabel, text: str) -> None:
        widget.setText(text)
        widget.setVisible(bool(text))

    # ---- حركة الصنف --------------------------------------------------------------
    def load_movement(self, record: dict | None) -> None:
        if not record or record.get("id") is None:
            self.summary = {}
            self.invoices, self.suppliers, self.projects = [], [], []
            self.quantity_card.set("0", "")
            self.amount_card.set("0.00", "")
            self.average_card.set("0.00", "")
            self.last_card.set("—", "")
            self.last_purchase.clear()
        else:
            item_id = int(record["id"])
            self.limits = dict(self.INITIAL_ROWS)          # كلّ صنف يُفتح بالعدد الأوّل (15 / 5 / 5)
            try:
                summary = self.service.movement_summary(item_id)
                invoices = self._fetch("invoices", item_id)
                suppliers = self._fetch("suppliers", item_id)
                projects = self._fetch("projects", item_id)
            except Exception as exc:  # noqa: BLE001
                messages.show_error(self, "تعذّر تحميل حركة الصنف", exc)
                return
            self.summary, self.invoices, self.suppliers, self.projects = summary, invoices, suppliers, projects
            self._show_summary(summary)
        self.invoices_table.set_rows(self.invoices)
        self.suppliers_table.set_rows(self.suppliers)
        self.projects_table.set_rows(self.projects)
        self._set_tab_titles()
        self._update_more()

    def _show_summary(self, s: dict[str, Any]) -> None:
        bought = s["lines_count"] > 0
        self.quantity_card.set(fmt_qty(s["quantity"]),
                               f"في {s['lines_count']:,} بندًا" if bought else "لا مشتريات بعد")
        self.amount_card.set(fmt_money(s["amount"]), f"{s['share']}% من كلّ المشتريات" if bought else "")
        self.average_card.set(fmt_money(s["average"]),
                              f"بين {fmt_money(s['min_price'])} و{fmt_money(s['max_price'])}" if bought else "")
        if s["last_price"] is None:
            self.last_card.set("—", "")
            self.last_purchase.clear()
        else:
            self.last_card.set(fmt_money(s["last_price"]),
                               f"بتاريخ {fmt_date(s['last_date'])}" if s["last_date"] else "")
            self.last_purchase.setText(
                f"آخر شراء: <b style='color:{AMBER}'>{fmt_money(s['last_price'])}</b>")

    def show_movement(self) -> None:
        if self.current_id is None:
            return
        try:
            rows = self.service.item_lines(int(self.current_id))
            summary = self.service.movement_summary(int(self.current_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حركة الصنف", exc)
            return
        footer = (f"عدد البنود: {len(rows):,}   ·   الكمية: {fmt_qty(summary['quantity'])}   ·   "
                  f"الإجمالي: {fmt_money(summary['amount'])}   ·   متوسط السعر: {fmt_money(summary['average'])}")
        name = (self.current_record or {}).get("item_name", "")
        self.move_dialog = TableDialog(f"حركة الصنف — {name}", MOVE_COLUMNS, rows, footer, self, size=(1250, 680))
        self.move_dialog.table.formatter = cell
        wide_column(self.move_dialog.table, 6)
        self.move_dialog.table.set_rows(rows)
        self.move_dialog.exec()

    def show_invoice_lines(self) -> None:
        invoice = self.invoices_table.current_row_data()
        if not invoice:
            return
        try:
            lines = self.service.invoice_lines(int(invoice["id"]))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "بنود الفاتورة", exc)
            return
        total = sum(float(line["total"] or 0) for line in lines)
        footer = f"عدد البنود: {len(lines)}   ·   إجمالي الفاتورة: {fmt_money(total)}"
        title = (f"فاتورة شراء رقم {invoice.get('invoice_no') or ''} — {fmt_date(invoice.get('invoice_date'))} "
                 f"— {invoice.get('supplier_name') or ''}")
        self.lines_dialog = TableDialog(title, LINE_COLUMNS, lines, footer, self, size=(1100, 560))
        self.lines_dialog.table.formatter = cell
        self.lines_dialog.table.set_rows(lines)
        wide_column(self.lines_dialog.table, 0)
        self.lines_dialog.exec()

    # ---- التنقّل -----------------------------------------------------------------
    def _position(self) -> int:
        ids = [r.get("id") for r in self.table.rows]
        return ids.index(self.current_id) if self.current_id in ids else -1

    def _update_navigation(self) -> None:
        total = len(self.table.rows)
        index = self._position()
        idle = self.mode == "view"
        self.first_button.setEnabled(idle and total > 0 and index != 0)
        self.prev_button.setEnabled(idle and index > 0)
        self.next_button.setEnabled(idle and total > 0 and index < total - 1)
        self.last_button.setEnabled(idle and total > 0 and index != total - 1)
        self.position_label.setText(f"{index + 1} من {total}" if index >= 0 else f"— من {total}")

    def _go(self, index: int) -> None:
        if self.mode != "view" or not self.table.rows:
            return
        index = max(0, min(index, len(self.table.rows) - 1))
        self.load(self.table.rows[index]["id"])
        self.table.select_index(index)

    def go_first(self) -> None:
        self._go(0)

    def go_prev(self) -> None:
        self._go(self._position() - 1)

    def go_next(self) -> None:
        self._go(self._position() + 1)

    def go_last(self) -> None:
        self._go(len(self.table.rows) - 1)

    def refresh_list(self) -> None:
        super().refresh_list()
        if hasattr(self, "first_button"):
            self._update_navigation()

    def delete(self) -> None:
        index = self._position()
        super().delete()
        if self.current_id is None and self.table.rows:          # بعد الحذف: الصنف التالي (أو الأخير)
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:          # إلغاء «جديد» ← أوّل صنف
            self._go(0)

    # ---- البحث (F1) ---------------------------------------------------------------
    def open_lookup(self) -> None:
        if self.mode != "view":
            return
        from app.ui.dialogs.lookup_dialog import LookupDialog

        try:
            rows = self.lookup_rows()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر البحث", exc)
            return
        dialog = LookupDialog(self.TITLE, LOOKUP_COLUMNS, rows, cell, self)
        dialog.search.setPlaceholderText("🔍 ابحث برقم الصنف أو اسم الصنف أو سعر الشراء أو آخر سعر شراء…")
        dialog.resize(1180, 680)                            # واسعة ومريحة (كما اعتمد المستخدم في الموردين)
        wide_column(dialog.table, 1)                         # اسم الصنف يأخذ العرض الباقي
        dialog.search.textChanged.connect(lambda _t: wide_column(dialog.table, 1))  # بعد كلّ تصفية
        if self.current_id is not None:
            dialog.table.select_id(self.current_id)
        self.lookup_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            self.load(dialog.selected_id)
            self.table.select_id(dialog.selected_id)

    # ---- التصدير والطباعة -------------------------------------------------------
    def export_excel(self) -> None:
        if not self.can("export"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "أصناف المشتريات.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, self.TITLE, EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows)} صنفًا.")
        return True

    def print_html(self) -> str:
        """صفحة الطباعة: بطاقة الصنف، وملخّص حركته، وحسب المورد، وحسب المشروع، وفواتيره."""
        record = self.current_record or {}
        item_id = int(record["id"])
        s = self.service.movement_summary(item_id)
        # الطباعة بكلّ الحركة، لا بما يظهر في التبويبات فقط.
        suppliers, projects = self.service.by_supplier(item_id), self.service.by_project(item_id)
        invoices = self.service.item_invoices(item_id)
        esc = lambda v: html.escape(str(v if v is not None else ""))  # noqa: E731
        fields = [("رقم الصنف", record.get("serial_no")), ("اسم الصنف", record.get("item_name")),
                  ("سعر الشراء", fmt_money(record.get("wholesale_price")))]
        info_rows = "".join(f"<tr><th>{t}</th><td>{esc(v)}</td></tr>" for t, v in fields)
        last = "—" if s["last_price"] is None else f"{fmt_money(s['last_price'])} ({fmt_date(s['last_date'])})"
        sup_rows = "".join(
            f"<tr><td>{esc(r['supplier_name'])}</td><td>{r['lines_count']}</td><td>{fmt_qty(r['quantity'])}</td>"
            f"<td>{fmt_money(r['price'])}</td><td>{fmt_money(r['total'])}</td></tr>" for r in suppliers)
        prj_rows = "".join(
            f"<tr><td>{esc(r['project_name'])}</td><td>{fmt_qty(r['quantity'])}</td>"
            f"<td>{fmt_money(r['total'])}</td></tr>" for r in projects)
        inv_rows = "".join(
            f"<tr><td>{esc(i.get('invoice_no'))}</td><td>{fmt_date(i.get('invoice_date'))}</td>"
            f"<td>{esc(i.get('supplier_name'))}</td><td>{fmt_qty(i.get('quantity'))}</td>"
            f"<td>{fmt_money(i.get('price'))}</td><td>{fmt_money(i.get('total'))}</td></tr>" for i in invoices)
        table = '<table border="1" cellspacing="0" cellpadding="4" width="100%">'
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{GREEN}">بطاقة الصنف</h2>
        {table}{info_rows}</table>
        <h3 style="color:{GREEN}">حركة الصنف</h3>
        {table}
          <tr><th>إجمالي الكمية المشتراة</th><th>إجمالي قيمة المشتريات</th><th>متوسط سعر الشراء</th>
              <th>آخر سعر شراء</th><th>عدد البنود</th><th>عدد الفواتير</th></tr>
          <tr><td>{fmt_qty(s['quantity'])}</td><td>{fmt_money(s['amount'])}</td><td>{fmt_money(s['average'])}</td>
              <td>{last}</td><td>{s['lines_count']}</td><td>{s['invoices_count']}</td></tr></table>
        <h3 style="color:{GREEN}">حسب المورد ({len(suppliers)})</h3>
        {table}<tr><th>المورد</th><th>البنود</th><th>الكمية</th><th>متوسط السعر</th><th>الإجمالي</th></tr>{sup_rows}</table>
        <h3 style="color:{GREEN}">حسب المشروع ({len(projects)})</h3>
        {table}<tr><th>المشروع</th><th>الكمية</th><th>الإجمالي</th></tr>{prj_rows}</table>
        <h3 style="color:{GREEN}">فواتير الشراء ({len(invoices)})</h3>
        {table}<tr><th>رقم الفاتورة</th><th>التاريخ</th><th>المورد</th><th>الكمية</th><th>السعر</th>
          <th>الإجمالي</th></tr>{inv_rows}</table>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def print_item(self) -> None:
        if self.current_id is None or not self.can("print"):
            return
        from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter

        try:
            document = QTextDocument()
            document.setHtml(self.print_html())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "طباعة", exc)
            return
        printer = QPrinter(QPrinter.HighResolution)
        preview = QPrintPreviewDialog(printer, self)
        preview.setWindowTitle("معاينة الطباعة — أصناف المشتريات")
        preview.paintRequested.connect(document.print_)
        preview.resize(1000, 760)
        preview.exec()
