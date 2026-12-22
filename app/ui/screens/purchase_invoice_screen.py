"""شاشة «المشتريات» (فاتورة شراء) — النموذج 1 من روح فاتورة المبيعات السعودية، بتعديلات المستخدم (2026-12-01).

```
  🛒 المشتريات                                                    المستخدم · التاريخ · الوقت
  فاتورة شراء — بيانات الفاتورة وبنودها على المشاريع
 [🔍][جديد][حفظ][تعديل][تحديث][حذف][إلغاء][طباعة][تصدير إكسل][خروج] ······ [الأول][السابق] 28 من 73 [التالي][الأخير]
 ────────────────────────────────────────────────────────────────────────────────────────
  📄 بيانات الفاتورة (سطران بخمسة أعمدة)
  رقم الفاتورة* · التاريخ* · اسم المورد* [🔍] · اسم المشروع [🔍] · الوحدة
  نوع الفاتورة · نوع الدفع* · رقم الشيك · قيمة الدفعة · ملاحظات
 ┌ الكروت (340) ────────────────┐ ┌ بنود الفاتورة ──────────────────────────────────────┐
 │ إجمالي الفاتورة               │ │ م │ الصنف │ الكمية │ السعر │ الإجمالي │ المشروع │ العميل │ الوحدة │
 │ مشاريع الفاتورة │ المدفوع      │ │                                                      │
 │ رصيد المورد                   │ │                                                      │
 │ المشتريات اليومية │ الإجمالي   │ │ إجمالي البنود ······················ ⚠ وحدة من مشروع آخر │
 │ المرتجع │ كشف حساب المورد     │ └──────────────────────────────────────────────────────┘
 └──────────────────────────────┘
 ┌ إضافة صنف: الصنف [🔍 F2] · الكمية · السعر · [إضافة إلى الفاتورة] [حذف الصنف] · تلميح ┐
```

* الصورتان المعتمدتان: ``design_review/purchase_invoice/model_1_revised.png`` (``gallery.html?m=1b``)
  و``item_search_multi.png`` (``?m=1s``).
* **المشروع والوحدة في الرأس** (المشروع قائمة + بحث كالمورد، والوحدة من وحدات المشروع المختار) ويُطبَّقان على
  الأصناف التي تُضاف؛ ويبقى لكلّ بند مشروعه وعميله (تلقائي من المشروع) ووحدته في الجدول. ويُحفظ مشروع الرأس
  وعميله في حقلي الرأس الموجودين (``TypeShop`` و``z11`` في الأكسس).
* **ثلاث طرق للإضافة (طلب المستخدم 2026-12-05):** (1) **الإدخال المباشر في جدول البنود** — في «جديد/تعديل» تُكتب
  الخانات في الجدول نفسه: الصنف والمشروع والوحدة **قوائم فيها بحث**، والكمية والسعر نصّ؛ والعميل تلقائي من
  المشروع، والوحدة من وحدات مشروع البند؛ و**السطر الأخير ✚** لبند جديد (بمشروع الرأس ووحدته)؛ و Enter / Tab
  للخانة التالية، و Delete لحذف البند (``app/ui/common/invoice_lines.py``). (2) «إضافة صنف» (الصنف والكمية
  والسعر). (3) **نافذة البحث عن الأصناف** (زرّ البحث بجانب الصنف أو **F2**) بتحديد عدّة أصناف بـ **Ctrl** /
  **Shift**، **ولكلّ صنف محدَّد مشروعه (قائمة فيها بحث) وعميله (تلقائي) ووحدته** — قيمتها الأولى مشروع الرأس
  ووحدته (``app/ui/dialogs/items_pick_dialog.py``) — ثم «إضافة المحدَّد (N)»: تُضاف بكمية 1 وآخر سعر شراء.
* «بحث» أو **F1** نافذة واسعة (رقم الفاتورة، التاريخ، المورد، الإجمالي، البنود). والتنقّل بترتيب الرقم
  (الفواتير المحفوظة كـ ``Q_PurshesHead``)، وتُفتح على أوّل فاتورة. **دون مرفقات** (المرحلة 8-ب).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.repositories.supplier_repository import CASH, CREDIT
from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.purchase_invoice_service import (
    INVOICE_TYPES,
    PAYMENT_TYPES,
    PurchaseInvoiceService,
    invoice_summary,
    line_price,
    line_quantity,
)
from app.ui.common import messages
from app.ui.common.quantity import qty_text
from app.ui.common.base_screen import RIGHT, BaseScreen, export_rows_to_excel
from app.ui.common import html_print
from app.ui.common.data_table import default_format
from app.ui.common.invoice_lines import EDIT_TRIGGERS, LineDelegate, LinesTable
from app.ui.common.search_combo import MISSING, SearchCombo
from app.ui.common.theme import FIRST_COLUMN
from app.ui.common.invoice_print import InvoicePrint, PrintCol, build_invoice_html
from app.ui.common.print_choices import PDF, PREVIEW, ChoiceItem, ChoiceSection, PrintChoiceDialog, PrintChoices
from app.ui.screens.projects_screen import (
    SI_BLUE,
    SI_BORDER,
    SI_CARD_BORDER,
    SI_GRAY,
    SI_GREEN,
    SI_GREEN_DARK,
    SI_MUTED,
    SI_PAGE,
    SI_RED,
    SI_TEXT,
    InfoCard,
    NullableDateEdit,
    shadow,
    si_button_qss,
)
from app.ui.screens.suppliers_screen import TableDialog, fmt_date, fmt_money, wide_column

LOOKUP_COLUMNS = [("invoice_no", "رقم الفاتورة"), ("invoice_date", "التاريخ"), ("supplier_name", "المورد"),
                  ("lines_total", "الإجمالي"), ("lines_count", "البنود")]
LINE_COLUMNS = [("seq", "م"), ("item_name", "الصنف"), ("quantity", "الكمية"), ("price", "سعر الشراء"),
                ("total", "الإجمالي"), ("project_name", "اسم المشروع"), ("customer_name", "اسم العميل (تلقائي)"),
                ("unit_text", "الوحدة")]
ITEM_COLUMNS = [("serial_no", "م"), ("item_code", "كود الصنف"), ("item_name", "اسم الصنف"),
                ("last_price", "آخر سعر شراء"), ("times_bought", "مرّات الشراء")]
STATEMENT_COLUMNS = [("entry_date", "التاريخ"), ("text", "البيان"), ("debit", "مدين"), ("credit", "دائن"),
                     ("balance", "الرصيد")]
EXPORT_COLUMNS = [("id", "الرقم"), ("invoice_no", "رقم الفاتورة"), ("invoice_date", "التاريخ"),
                  ("supplier_name", "المورد"), ("invoice_type", "نوع الفاتورة"), ("payment_type", "نوع الدفع"),
                  ("cheque_no", "رقم الشيك"), ("amount_paid", "قيمة الدفعة"), ("lines_count", "عدد البنود"),
                  ("lines_total", "إجمالي الفاتورة"), ("notes", "ملاحظات")]
MONEY_KEYS = {"price", "total", "lines_total", "amount_paid", "debit", "credit", "balance", "last_price", "net_total"}
DATE_KEYS = {"invoice_date", "entry_date"}
ITEM_COL, QTY_COL, PRICE_COL, PROJECT_COL, CUSTOMER_COL, UNIT_COL = 1, 2, 3, 5, 6, 7
NO_PROJECT, NO_UNIT = "— بلا مشروع —", "— بلا وحدة —"
NEW_LINE_TEXT = "اكتب هنا لإضافة بند جديد…"
ITEM_PICK_REQUIRED = "اختر الصنف من القائمة."
LINE_EDITOR_QSS = ("QLineEdit, QComboBox { border:2px solid #137A38; border-radius:5px; background:#FFFFFF; "
                   "padding:0 6px; font-weight:700; }")

# ---- الطباعة (المرحلة 9-ب): نافذة «ما الذي يظهر في الطباعة؟» وأعمدة قالب الفواتير ---------------------
PRINT_FIELDS = (ChoiceItem("invoice_no", "رقم الفاتورة"), ChoiceItem("invoice_date", "التاريخ"),
                ChoiceItem("supplier", "اسم المورد"), ChoiceItem("invoice_type", "نوع الفاتورة"),
                ChoiceItem("payment_type", "نوع الدفع"), ChoiceItem("amount_paid", "قيمة الدفعة"),
                ChoiceItem("notes", "ملاحظات الفاتورة"), ChoiceItem("words", "المبلغ بالحروف"))
PRINT_COLUMNS = (PrintCol("seq", "م", "center"), PrintCol("item_name", "الصنف"), PrintCol("quantity", "الكمية", "center"),
                 PrintCol("price", "سعر الشراء", "center"), PrintCol("total", "الإجمالى", "center"),
                 PrintCol("project_name", "المشروع"), PrintCol("customer_name", "العميل"),
                 PrintCol("unit_name", "الوحدة", "center"), PrintCol("notes", "ملاحظات البند"))
PRINT_LOCKED = {"seq", "total"}                      # «م» والإجمالى ظاهران دائمًا


def print_sections(fields: tuple[ChoiceItem, ...], columns: tuple[PrintCol, ...]) -> tuple[ChoiceSection, ...]:
    """قسما نافذة الطباعة: «بيانات الفاتورة» (خانات الرأس) و«أعمدة البنود»."""
    return (ChoiceSection("fields", "بيانات الفاتورة", "📋", fields),
            ChoiceSection("columns", "أعمدة البنود", "📑",
                          tuple(ChoiceItem(f"col_{c.key}", c.title, c.key in PRINT_LOCKED) for c in columns)))


PRINT_SECTIONS = print_sections(PRINT_FIELDS, PRINT_COLUMNS)
NUMBER_TAKEN = "⚠ رقم الفاتورة مستخدم في فاتورة أخرى"
OTHER_PROJECT_UNIT = "وحدة من مشروع آخر (كما في الأكسس)"


def cell(key: str, value: Any, row: dict) -> str:
    if key == "quantity":
        return qty_text(value, grouped=False)
    if key in MONEY_KEYS:
        return "—" if value is None and key == "last_price" else ("" if value is None else fmt_money(value))
    if key in DATE_KEYS:
        return fmt_date(value)
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    if key in ("id", "invoice_no", "lines_count"):
        return value
    return cell(key, value, row)


def other_project_unit(line: dict) -> bool:
    """وحدة البند تتبع مشروعًا غير مشروعه (قائمة الوحدات غير مصفّاة في الأكسس)."""
    unit_project = line.get("unit_project_id")
    return bool(line.get("unit_id")) and unit_project is not None and unit_project != (line.get("project_id") or 0)


class PurchaseInvoiceScreen(BaseScreen):
    MODULE = "pur"
    TARGET = "purchase_invoice"
    ATTACH_ENTITY = "biz.purchase_invoices"           # المرفقات (المرحلة 8-ب)
    TITLE = "المشتريات"
    ICON = "🛒"
    FORM_TITLE = "بيانات الفاتورة"
    COLUMNS = LOOKUP_COLUMNS
    EXIT_LAST = True
    # ما يتغيّر في الشاشات الوارثة بالتصميم نفسه (عقود مقاولي الباطن):
    SUBTITLE = "فاتورة شراء — بيانات الفاتورة وبنودها على المشاريع"
    LINE_COLUMNS = LINE_COLUMNS
    LINE_WIDTHS = {0: 46, 2: 74, 3: 100, 4: 110}
    EDITABLE_COLS = (ITEM_COL, QTY_COL, PRICE_COL, PROJECT_COL, UNIT_COL)   # الإدخال المباشر في الجدول
    ITEM_SEARCH_HINT = "🔍 ابحث بكود الصنف أو اسمه…"
    PICK_PRICE_TEXT = "آخر سعر شراء"
    LOOKUP_HINT = "🔍 ابحث برقم الفاتورة أو التاريخ أو المورد أو الإجمالي…"
    PRINT_TITLE = "فاتورة شراء"
    FORMATTER = staticmethod(cell)
    LINES_TITLE = "بنود الفاتورة"

    def __init__(self, service: PurchaseInvoiceService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or PurchaseInvoiceService()
        self.lines: list[dict[str, Any]] = []
        self.items_by_id: dict[int, dict[str, Any]] = {}
        self.projects_by_id: dict[int, dict[str, Any]] = {}
        self.all_units: list[dict[str, Any]] = []
        self._filling = False
        self._rendering_lines = False
        super().__init__(parent)
        self.setMinimumSize(1150, 700)
        self.items_shortcut = QShortcut(QKeySequence("F2"), self)
        self.items_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self.items_shortcut.activated.connect(self.open_items_lookup)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(1000)
        self._tick()
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل فاتورة
            self.load(self.table.rows[0]["id"])

    # ---- البناء ------------------------------------------------------------
    def _build_ui(self) -> None:
        self.setObjectName("purchasePage")
        self.setStyleSheet(f"QWidget#purchasePage {{ background:{SI_PAGE}; }}")
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 8, 14, 10)
        root.setSpacing(6)
        root.addLayout(self._build_header())
        root.addWidget(self._build_toolbar())
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{SI_CARD_BORDER};")
        root.addWidget(line)
        root.addLayout(self._build_form_section())
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        bottom.addWidget(self._build_cards())                 # من اليمين: الكروت ثم البنود
        bottom.addWidget(self._build_lines_card(), 1)
        root.addLayout(bottom, 1)
        root.addWidget(self._build_quick_entry())
        self._load_lists()
        # قائمة الشاشة الأساسية لا تظهر: تحمل الفواتير المحفوظة بالترتيب للتنقّل فقط.
        self.list_box = self._build_list_box()
        self.list_box.setParent(self)
        self.list_box.hide()

    def _build_header(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        icon = QLabel(self.ICON)
        icon.setStyleSheet("font-size:22px;")
        title = QLabel(self.TITLE)
        title.setStyleSheet("color:#1F2D3D; font-size:24px; font-weight:800;")
        title_row.addWidget(icon)
        title_row.addWidget(title)
        title_row.addStretch(1)
        subtitle = QLabel(self.SUBTITLE)
        subtitle.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
        title_box.addLayout(title_row)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box)
        layout.addStretch(1)
        meta = QVBoxLayout()
        meta.setSpacing(0)
        self.user_meta = QLabel(f"👤 المستخدم: {SESSION.username or ''}")
        self.date_meta = QLabel(f"📅 {dt.date.today():%d/%m/%Y}")
        self.time_meta = QLabel("")
        for label in (self.user_meta, self.date_meta, self.time_meta):
            label.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter | Qt.AlignAbsolute)
            label.setMinimumWidth(170)
            meta.addWidget(label)
        layout.addLayout(meta)
        return layout

    def _tick(self) -> None:
        now = dt.datetime.now()
        self.time_meta.setText(f"🕘 {now:%I:%M:%S} {'ص' if now.hour < 12 else 'م'}")

    def _build_toolbar(self) -> QFrame:
        bar = super()._build_toolbar()
        bar.setStyleSheet("QFrame#toolbar { background:transparent; border:none; }")
        layout: QHBoxLayout = bar.layout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        self.lookup_button = QPushButton("🔍")
        self.lookup_button.setFixedSize(38, 36)
        self.lookup_button.setCursor(Qt.PointingHandCursor)
        self.lookup_button.setToolTip("بحث عن فاتورة (F1)")
        self.lookup_button.setStyleSheet(si_button_qss("green").replace("padding:4px 12px", "padding:0"))
        self.lookup_button.clicked.connect(self.open_lookup)
        self.first_button = self._nav_button("«  الأول", self.go_first)
        self.prev_button = self._nav_button("‹  السابق", self.go_prev)
        self.next_button = self._nav_button("التالي  ›", self.go_next)
        self.last_button = self._nav_button("الأخير  »", self.go_last)
        self.position_label = QLabel("")
        self.position_label.setAlignment(Qt.AlignCenter)
        self.position_label.setMinimumWidth(70)
        self.position_label.setStyleSheet("color:#374151; font-size:14px; font-weight:900;")
        while layout.count():
            layout.takeAt(0)
        kinds = [(self.new_button, "green", "➕ جديد"), (self.save_button, "green", "💾 حفظ"),
                 (self.edit_button, "blue", "✎ تعديل"), (self.refresh_button, "blue", "⟳ تحديث"),
                 (self.delete_button, "red", "🗑 حذف"), (self.cancel_button, "white", "✕ إلغاء"),
                 (self.print_button, "gray", "🖨 طباعة"), (self.export_button, "gray", "📊 تصدير إكسل"),
                 (self.exit_button, "gray", "⇥ خروج")]
        layout.addWidget(self.lookup_button)
        for button, kind, text in kinds:
            button.setText(text)
            button.setStyleSheet(si_button_qss(kind))
            button.setFixedHeight(36)
            button.setMinimumWidth(button.fontMetrics().horizontalAdvance(text) + 30)
            layout.addWidget(button)
        layout.addStretch(1)
        for widget in (self.first_button, self.prev_button, self.position_label, self.next_button,
                       self.last_button):
            layout.addWidget(widget)
        self.mode_badge.hide()
        return bar

    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.print_button = self._button("طباعة", "print", self.print_invoice)
        self.print_button.setVisible(self.has_action("print"))

    def _nav_button(self, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.setFixedHeight(36)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{SI_GREEN}; border:1px solid #BFE6CF; border-radius:8px; "
            "font-weight:900; padding:4px 10px; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; }")
        button.clicked.connect(slot)
        return button

    @staticmethod
    def _section_title(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(f"color:{SI_GREEN}; font-size:16px; font-weight:800; background:transparent;")
        return label

    @staticmethod
    def _search_button(tip: str, slot) -> QPushButton:
        button = QPushButton("🔍")
        button.setFixedSize(30, 30)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip(tip)
        button.setStyleSheet(
            f"QPushButton {{ background:{SI_GREEN}; color:#FFFFFF; border:none; border-radius:6px; }}"
            f"QPushButton:hover {{ background:{SI_GREEN_DARK}; }}"
            "QPushButton:disabled { background:#EAECEF; }")
        button.clicked.connect(slot)
        return button

    @staticmethod
    def _with_button(field: QWidget, button: QPushButton) -> QWidget:
        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(field, 1)
        layout.addWidget(button)
        return holder

    def _build_form_section(self) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(self._section_title(f"📄 {self.FORM_TITLE}"))
        head.addStretch(1)
        self.number_warning = QLabel("")
        self.number_warning.setStyleSheet(f"color:{SI_RED}; font-weight:900;")
        self.number_warning.hide()
        head.addWidget(self.number_warning)
        box.addLayout(head)
        self.build_form(None)
        box.addLayout(self.form_grid)
        return box

    def build_form(self, _box) -> None:  # noqa: ANN001 - الشبكة بلا إطار (المرجع)
        grid = QGridLayout()
        grid.setContentsMargins(4, 0, 4, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.form_grid = grid
        self.field_css = (
            f"QLineEdit, QComboBox, QDateEdit {{ border:1px solid {SI_BORDER}; border-radius:6px; "
            "background:#FFFFFF; padding:2px 8px; min-height:26px; font-weight:700; }"
            f"QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border:1px solid {SI_GREEN}; }}"
            "QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled { background:#FFFFFF; "
            f"color:{SI_TEXT}; }}")
        self.invoice_no = QLineEdit()
        self.invoice_no.setMaxLength(9)
        self.invoice_no.textChanged.connect(self._check_number)
        self.invoice_date = NullableDateEdit()
        self.invoice_date.dateChanged.connect(self._on_date_changed)
        self.supplier = QComboBox()
        self.supplier.currentIndexChanged.connect(self._on_supplier_changed)
        self.supplier_lookup = self._search_button("بحث عن مورد", self.open_supplier_lookup)
        self.project = QComboBox()
        self.project.currentIndexChanged.connect(self._on_project_changed)
        self.project_lookup = self._search_button("بحث عن مشروع", self.open_project_lookup)
        self.unit = QComboBox()
        self.invoice_type = QComboBox()
        for name in INVOICE_TYPES:
            self.invoice_type.addItem(name, name)
        self.payment_type = QComboBox()
        self.payment_type.addItem("", None)
        for name in PAYMENT_TYPES:
            self.payment_type.addItem(name, name)
        self.payment_type.currentIndexChanged.connect(self._on_payment_changed)
        self.cheque_no = QLineEdit()
        self.cheque_no.setMaxLength(120)
        self.amount_paid = QLineEdit()
        self.amount_paid.setMaxLength(20)
        self.notes = QLineEdit()
        self.notes.setMaxLength(150)
        for combo in (self.supplier, self.project, self.unit, self.invoice_type, self.payment_type):
            combo.setLayoutDirection(Qt.RightToLeft)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(6)
        for widget in (self.invoice_no, self.invoice_date, self.supplier, self.project, self.unit,
                       self.invoice_type, self.payment_type, self.cheque_no, self.amount_paid, self.notes):
            widget.setStyleSheet(widget.styleSheet() + self.field_css)
        for edit in (self.invoice_no, self.cheque_no, self.amount_paid, self.notes):
            edit.setAlignment(RIGHT)

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"<span style='color:{SI_RED}'>*</span> {text}" if required else text)
            widget.setAlignment(RIGHT)
            widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800; background:transparent;")
            return widget

        rows = [[(label("رقم الفاتورة", True), self.invoice_no), (label("التاريخ", True), self.invoice_date),
                 (label("اسم المورد", True), self._with_button(self.supplier, self.supplier_lookup)),
                 (label("اسم المشروع"), self._with_button(self.project, self.project_lookup)),
                 (label("الوحدة"), self.unit)],
                [(label("نوع الفاتورة"), self.invoice_type), (label("نوع الدفع", True), self.payment_type),
                 (label("رقم الشيك"), self.cheque_no), (label("قيمة الدفعة"), self.amount_paid),
                 (label("ملاحظات"), self.notes)]]
        for r, pairs in enumerate(rows):
            for c, (lbl, field) in enumerate(pairs):
                grid.addWidget(lbl, r, c * 2)
                grid.addWidget(field, r, c * 2 + 1)
        for c, stretch in zip((1, 3, 5, 7, 9), (8, 9, 12, 15, 9)):      # المشروع أعرض (كما في الصورة)
            grid.setColumnStretch(c, stretch)

    def _card_frame(self) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("siCard")
        frame.setStyleSheet(f"QFrame#siCard {{ background:#FFFFFF; border:1px solid {SI_CARD_BORDER}; "
                            "border-radius:12px; }")
        shadow(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(7)
        return frame, layout

    def _build_cards(self) -> QWidget:
        holder = QWidget()
        holder.setFixedWidth(340)
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.total_card = InfoCard("🧾", "إجمالي الفاتورة", SI_GREEN)
        self.total_card.setStyleSheet("QFrame#infoCard { background:#E8F5EC; border:1px solid #BFE6CF; "
                                      "border-radius:12px; } QLabel { background:transparent; }")
        self.total_card.value.setStyleSheet(f"color:{SI_GREEN}; font-size:25px; font-weight:900;")
        self.projects_card = InfoCard("🏙", "مشاريع الفاتورة", tint="#ECFEFF")
        self.paid_card = InfoCard("💵", "المدفوع (نقدى)")
        self.balance_card = InfoCard("👤", "رصيد المورد", SI_BLUE, "#EFF6FF")
        self.day_card = InfoCard("📅", "المشتريات اليومية")
        self.all_card = InfoCard("🛒", "إجمالي المشتريات", tint="#FFF7ED")
        self.return_card = InfoCard("↩", "المرتجع (اليوم / الكلّ)", tint="#F5F3FF")
        self.statement_button = QPushButton("📄  كشف حساب\nالمورد")
        self.statement_button.setCursor(Qt.PointingHandCursor)
        self.statement_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.statement_button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{SI_GREEN}; border:1px solid #BFE6CF; border-radius:12px; "
            "font-size:15px; font-weight:900; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { background:#F3F4F6; color:#CBD5E1; border-color:#E5E7EB; }")
        self.statement_button.clicked.connect(self.show_statement)
        grid.addWidget(self.total_card, 0, 0, 1, 2)
        grid.addWidget(self.projects_card, 1, 0)
        grid.addWidget(self.paid_card, 1, 1)
        grid.addWidget(self.balance_card, 2, 0, 1, 2)
        grid.addWidget(self.day_card, 3, 0)
        grid.addWidget(self.all_card, 3, 1)
        grid.addWidget(self.return_card, 4, 0)
        grid.addWidget(self.statement_button, 4, 1)
        for r in range(5):
            grid.setRowStretch(r, 1)
        return holder

    def _build_lines_card(self) -> QFrame:
        frame, layout = self._card_frame()
        head = QHBoxLayout()
        head.addWidget(self._section_title(f"☰ {self.LINES_TITLE}"))
        head.addStretch(1)
        self.lines_hint = QLabel("")
        self.lines_hint.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:800;")
        head.addWidget(self.lines_hint)
        layout.addLayout(head)
        self.lines_table = LinesTable(self.LINE_COLUMNS, id_key="seq", formatter=self.FORMATTER)
        self.lines_delegate = LineDelegate(self, self.lines_table)
        self.lines_table.setItemDelegate(self.lines_delegate)
        self.lines_table.delete_requested.connect(self.remove_line)
        self.lines_table.setStyleSheet(
            f"QHeaderView::section {{ background:{SI_GREEN}; color:#FFFFFF; font-weight:800; padding:8px 4px; "
            "border:none; }")
        self.lines_table.verticalHeader().setDefaultSectionSize(33)
        self.lines_table.itemChanged.connect(self._on_line_edited)
        self._size_line_columns()
        layout.addWidget(self.lines_table, 1)
        footer = QFrame()
        footer.setObjectName("linesFooter")
        footer.setFixedHeight(38)
        footer.setStyleSheet("QFrame#linesFooter { background:#EAF6EF; border:1px solid #D7EBDF; border-radius:8px; }"
                             "QLabel { background:transparent; font-weight:800; }")
        row = QHBoxLayout(footer)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(16)
        caption = QLabel("إجمالي البنود")
        caption.setStyleSheet("color:#0B3B23;")
        self.footer_total = QLabel("0.00")
        self.footer_total.setStyleSheet(f"color:{SI_TEXT}; font-size:15px; font-weight:900;")
        self.footer_counts = QLabel("")
        self.footer_counts.setStyleSheet(f"color:{SI_GRAY}; font-size:12px;")
        self.footer_warning = QLabel(f"⚠ {OTHER_PROJECT_UNIT}")
        self.footer_warning.setStyleSheet("color:#B45309; font-size:12px;")
        row.addWidget(caption)
        row.addWidget(self.footer_total)
        row.addWidget(self.footer_counts)
        row.addStretch(1)
        row.addWidget(self.footer_warning)
        layout.addWidget(footer)
        return frame

    def _size_line_columns(self) -> None:
        header = self.lines_table.horizontalHeader()
        header.setStretchLastSection(False)
        widths = self.LINE_WIDTHS
        for column in range(len(self.LINE_COLUMNS)):
            if column in widths:
                header.setSectionResizeMode(column, QHeaderView.Fixed)
                self.lines_table.setColumnWidth(column, widths[column])
            else:
                header.setSectionResizeMode(column, QHeaderView.Stretch)

    def _build_quick_entry(self) -> QFrame:
        frame, layout = self._card_frame()
        layout.setContentsMargins(14, 8, 14, 8)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self._section_title("⊕ إضافة صنف"))
        self.item = QComboBox()
        self.item.setLayoutDirection(Qt.RightToLeft)
        self.item.setMinimumContentsLength(14)
        self.item.currentIndexChanged.connect(self._on_item_changed)
        self.item_lookup = self._search_button("بحث عن الأصناف — تحديد عدّة أصناف بـ Ctrl / Shift (F2)",
                                               self.open_items_lookup)
        self.quantity_input = QLineEdit("1")
        self.quantity_input.setMaxLength(20)
        self.price_input = QLineEdit()
        self.price_input.setMaxLength(20)
        self.price_input.setPlaceholderText("آخر سعر")
        for edit in (self.quantity_input, self.price_input):
            edit.setAlignment(RIGHT)
            edit.returnPressed.connect(self.add_line)
        for widget in (self.item, self.quantity_input, self.price_input):
            widget.setStyleSheet(self.field_css)
        self.add_line_button = QPushButton("➕ إضافة إلى الفاتورة")
        self.add_line_button.setStyleSheet(si_button_qss("green"))
        self.add_line_button.clicked.connect(self.add_line)
        self.remove_line_button = QPushButton("🗑 حذف الصنف")
        self.remove_line_button.setStyleSheet(si_button_qss("white").replace("color:#374151", f"color:{SI_RED}"))
        self.remove_line_button.clicked.connect(self.remove_line)
        for button in (self.add_line_button, self.remove_line_button):
            button.setFixedHeight(36)
            button.setCursor(Qt.PointingHandCursor)
        hint = QLabel("<b style='color:#00843D'>🔍 البحث (F2)</b>: تحديد عدّة أصناف بـ Ctrl أو Shift<br>"
                      "تُضاف بمشروع الرأس ووحدته، ولكلّ بند مشروعه")
        hint.setStyleSheet(f"color:{SI_MUTED}; font-size:11px; font-weight:700;")

        def label(text: str) -> QLabel:
            widget = QLabel(text)
            widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800;")
            return widget

        row.addWidget(label("الصنف"))
        row.addWidget(self._with_button(self.item, self.item_lookup), 5)
        row.addWidget(label("الكمية"))
        row.addWidget(self.quantity_input, 1)
        row.addWidget(label("السعر"))
        row.addWidget(self.price_input, 2)
        row.addWidget(self.add_line_button)
        row.addWidget(self.remove_line_button)
        row.addWidget(hint)
        layout.addLayout(row)
        return frame

    # ---- القوائم (الموردون، المشاريع، الوحدات، الأصناف) ------------------------
    def _load_lists(self) -> None:
        try:
            suppliers = self.service.suppliers()
            projects = self.service.projects()
            self.all_units = self.service.units()
            items = self.service.items()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل القوائم", exc)
            suppliers, projects, items = [], [], []
        self.projects_by_id = {p["id"]: p for p in projects}
        self.items_by_id = {i["id"]: i for i in items}
        self._fill_combo(self.supplier, [(s["id"], s["company_name"] or f"مورد رقم {s['id']}") for s in suppliers])
        self._fill_combo(self.project, [(p["id"], self._project_text(p)) for p in projects])
        self._fill_combo(self.item, [(i["id"], i["item_name"] or f"صنف رقم {i['id']}") for i in items],
                         placeholder="اختر صنفًا…")
        self._fill_units()

    @staticmethod
    def _project_text(project: dict) -> str:
        return project.get("project_full_name") or f"{project.get('project_no')} - {project.get('project_name') or ''}"

    @staticmethod
    def _fill_combo(combo: QComboBox, rows: list[tuple[Any, str]], placeholder: str = "— اختر —") -> None:
        selected = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(placeholder, None)
        for value, text in rows:
            combo.addItem(text, value)
        index = combo.findData(selected) if selected is not None else 0
        combo.setCurrentIndex(max(index, 0))
        combo.blockSignals(False)

    @staticmethod
    def _select(combo: QComboBox, value: Any, missing: str = "") -> None:
        index = combo.findData(value) if value else 0
        if index < 0 and value:                              # مرجع غير موجود (منقول من الأكسس)
            combo.addItem(missing.format(value) if missing else str(value), value)
            index = combo.count() - 1
        combo.setCurrentIndex(max(index, 0))

    def _fill_units(self, selected: Any = None) -> None:
        """الوحدة من وحدات المشروع المختار في الرأس."""
        project_id = self.project.currentData()
        units = [u for u in self.all_units if project_id and u["project_id"] == project_id]
        self._fill_combo(self.unit, [(u["id"], u["unit_name"]) for u in units],
                         placeholder="— بلا وحدة —" if project_id else "—")
        if selected:
            self._select(self.unit, selected)

    def _on_project_changed(self) -> None:
        self._fill_units()

    def _on_supplier_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._show_supplier(self.supplier.currentData())

    def _on_date_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._show_indicators(self.invoice_date.value())

    def _on_payment_changed(self) -> None:
        """«نقدى» يفتح رقم الشيك وقيمة الدفعة ويقترحها = الإجمالي؛ و«أجل» يقفلهما (``op_type1_AfterUpdate``)."""
        cash = self.payment_type.currentData() == CASH
        editing = self.mode in ("new", "edit")
        for widget in (self.cheque_no, self.amount_paid):
            widget.setEnabled(editing and cash)
        if self._filling or not editing:
            return
        if cash:
            if not self.amount_paid.text().strip() or self._number(self.amount_paid.text()) == 0:
                self.amount_paid.setText(fmt_money(invoice_summary(self.lines)["total"]))
        else:
            self.cheque_no.clear()
            self.amount_paid.setText("0.00")

    @staticmethod
    def _number(text: str) -> float:
        try:
            return float(line_price(text))
        except BusinessError:
            return 0.0

    def _on_item_changed(self) -> None:
        item = self.items_by_id.get(self.item.currentData())
        last = item.get("last_price") if item else None
        self.price_input.setText("" if last is None else fmt_money(last))

    # ---- نوافذ البحث ----------------------------------------------------------
    def _wide_lookup(self, title: str, columns, rows, placeholder: str, **kwargs):  # noqa: ANN001, ANN003
        from app.ui.dialogs.lookup_dialog import LookupDialog

        dialog = LookupDialog(title, columns, rows, self.FORMATTER, self, **kwargs)
        dialog.search.setPlaceholderText(placeholder)
        dialog.resize(1180, 680)                            # واسعة ومريحة (كنوافذ F1 في الشاشات المبنيّة)
        return dialog

    def open_supplier_lookup(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        rows = [{"id": self.supplier.itemData(i), "company_name": self.supplier.itemText(i)}
                for i in range(1, self.supplier.count())]
        dialog = self._wide_lookup("الموردين", [("id", "رقم المورد"), ("company_name", "اسم المورد")], rows,
                                   "🔍 ابحث برقم المورد أو اسمه…")
        wide_column(dialog.table, 1)
        self.supplier_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            self._select(self.supplier, dialog.selected_id)

    def open_project_lookup(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        rows = list(self.projects_by_id.values())
        dialog = self._wide_lookup("المشاريع", [("project_no", "رقم المشروع"), ("project_name", "اسم المشروع"),
                                                ("customer_name", "العميل")], rows,
                                   "🔍 ابحث برقم المشروع أو اسمه أو العميل…")
        wide_column(dialog.table, 1)
        if self.project.currentData():
            dialog.table.select_id(self.project.currentData())
        self.project_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            self._select(self.project, dialog.selected_id)

    def _pick_items(self, title: str, columns, rows: list[dict], placeholder: str) -> list[tuple[Any, dict]]:  # noqa: ANN001
        """نافذة الأصناف بتحديد متعدّد ولكلّ صنف مشروعه وعميله ووحدته ← ``[(id الصفّ، {project_id, unit_id})]``."""
        from app.ui.dialogs.items_pick_dialog import ItemsPickDialog

        dialog = ItemsPickDialog(title, columns, rows, self.FORMATTER, self,
                                 projects=list(self.projects_by_id.values()), units=self.all_units,
                                 project_text=self._project_text, default_project=self.project.currentData() or 0,
                                 default_unit=self.unit.currentData() or 0)
        dialog.search.setPlaceholderText(placeholder)
        project = self.projects_by_id.get(self.project.currentData())
        context = QLabel(
            f"الصنف الذي تحدّده يأخذ مشروع الرأس «{self._project_text(project) if project else 'بلا مشروع'}» "
            f"ووحدته «{self.unit.currentText() if self.unit.currentData() else 'بلا وحدة'}» — ويمكن تغيير "
            "المشروع والوحدة لكلّ صنف في سطره، والعميل تلقائي"
            f"  ·  الكمية 1 والسعر {self.PICK_PRICE_TEXT} — يُعدَّلان في الجدول")
        context.setWordWrap(True)
        context.setStyleSheet("background:#EAF6EF; border:1px solid #D7EBDF; border-radius:8px; padding:6px 12px; "
                              "color:#0B3B23; font-weight:800;")
        dialog.layout().insertWidget(1, context)
        dialog.table.clearSelection()
        dialog._update_choose_text()
        self.items_dialog = dialog
        if dialog.exec() and dialog.selected_ids:
            return [(row_id, dict(dialog.choice(row_id))) for row_id in dialog.selected_ids]
        return []

    def open_items_lookup(self) -> None:
        """نافذة البحث عن الأصناف: تحديد عدّة أصناف بـ Ctrl / Shift، ولكلّ صنف مشروعه ووحدته، ثم «إضافة المحدَّد (N)»."""
        if self.mode not in ("new", "edit"):
            return
        picked = self._pick_items("الأصناف — تحديد متعدّد", ITEM_COLUMNS, list(self.items_by_id.values()),
                                  "🔍 ابحث بكود الصنف أو اسمه…")
        for item_id, choice in picked:
            item = self.items_by_id.get(item_id) or {}
            self._append_line(item_id, 1, float(item.get("last_price") or 0), choice["project_id"], choice["unit_id"])
        if picked:
            self._after_lines_change(select_last=True)

    # ---- البنود -------------------------------------------------------------------
    def _unit(self, project_id: Any, unit_id: Any) -> dict | None:
        return next((u for u in self.all_units if u["id"] == unit_id and u["project_id"] == project_id), None)

    def _line_place(self, project_id: Any = MISSING, unit_id: Any = MISSING) -> dict[str, Any]:
        """مشروع البند وعميله ووحدته — الافتراضي مشروع الرأس ووحدته، والعميل = عميل المشروع (``Cuspr``)."""
        if project_id is MISSING:
            project_id, unit_id = self.project.currentData(), self.unit.currentData()
        project = self.projects_by_id.get(project_id) if project_id else None
        unit = self._unit(project["id"], unit_id) if (project and unit_id and unit_id is not MISSING) else None
        return {"project_id": project["id"] if project else 0,
                "project_name": self._project_text(project) if project else "",
                "customer_id": (project or {}).get("customer_id") or 0,
                "customer_name": (project or {}).get("customer_name") or "",
                "unit_id": unit["id"] if unit else 0, "unit_name": (unit["unit_name"] or "") if unit else "",
                "unit_project_id": project["id"] if unit else None}

    def _append_line(self, item_id: int, quantity: float, price: float, project_id: Any = MISSING,
                     unit_id: Any = MISSING) -> None:
        """بند جديد بمشروعه ووحدته (الافتراضي مشروع الرأس ووحدته)، والعميل = عميل المشروع (``Cuspr``)."""
        item = self.items_by_id.get(item_id) or {}
        self.lines.append({"id": None, "item_id": item_id, "item_name": item.get("item_name") or "",
                           "quantity": quantity, "price": price, **self._line_place(project_id, unit_id)})

    def add_line(self) -> None:
        """«إضافة إلى الفاتورة»: الصنف والكمية والسعر من «إضافة صنف»، بمشروع الرأس ووحدته."""
        if self.mode not in ("new", "edit"):
            return
        item_id = self.item.currentData()
        if not item_id:
            messages.warn(self, "إضافة صنف", "اختر الصنف (أو ابحث عن عدّة أصناف بـ F2).")
            self.item.setFocus()
            return
        try:
            quantity = line_quantity(self.quantity_input.text())
            price = line_price(self.price_input.text())
        except BusinessError as exc:
            messages.warn(self, "إضافة صنف", str(exc))
            return
        self._append_line(item_id, quantity, price)
        self._after_lines_change(select_last=True)
        self.item.setCurrentIndex(0)
        self.quantity_input.setText("1")
        self.price_input.clear()
        self.item.setFocus()

    def remove_line(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        row = self.lines_table.selected_index()
        if not 0 <= row < len(self.lines):
            messages.warn(self, "حذف الصنف", "اختر الصنف من جدول البنود أوّلًا.")
            return
        if not messages.ask_yes_no(self, "الحذف", "هل تريد  حذف الصنف"):
            return
        del self.lines[row]
        self._after_lines_change()
        if self.lines:
            self.lines_table.select_index(min(row, len(self.lines) - 1))

    # ---- الإدخال المباشر في جدول البنود (طلب المستخدم 2026-12-05) -----------------------
    def _new_line(self) -> dict[str, Any]:
        """البند الذي يبدأ في السطر الأخير ✚: كمية 1 بمشروع الرأس ووحدته."""
        return {"id": None, "item_id": 0, "item_name": "", "quantity": 1, "price": 0.0, **self._line_place()}

    def _parse_quantity(self, value: Any) -> Any:
        return line_quantity(value)

    def _parse_price(self, value: Any) -> Any:
        return line_price(value)

    def _set_line_item(self, line: dict, value: Any) -> None:
        """الصنف من قائمة الأصناف؛ وتغييره يضع آخر سعر شراء له (إن وُجد)."""
        item = self.items_by_id.get(value) if value not in (None, MISSING) else None
        if item is None:
            raise BusinessError(ITEM_PICK_REQUIRED)
        if line.get("item_id") != item["id"]:
            line.update(item_id=item["id"], item_name=item.get("item_name") or "")
            if item.get("last_price") is not None:
                line["price"] = float(item["last_price"])

    def _item_value_from_text(self, text: str) -> Any:
        name = " ".join((text or "").split())
        return next((i for i, item in self.items_by_id.items() if (item.get("item_name") or "") == name), MISSING)

    def _set_line_project(self, line: dict, project_id: Any) -> None:
        """مشروع البند ← عميله تلقائيًّا، وتُمسح الوحدة (تتبع المشروع)."""
        if (project_id or 0) != (line.get("project_id") or 0):
            line.update(self._line_place(project_id or 0, 0))

    def _set_line_unit(self, line: dict, unit_id: Any) -> None:
        unit = self._unit(line.get("project_id"), unit_id) if unit_id else None
        line.update(unit_id=unit["id"] if unit else 0, unit_name=(unit["unit_name"] or "") if unit else "",
                    unit_project_id=line.get("project_id") if unit else None)

    def _apply_cell(self, row: int, col: int, value: Any) -> None:
        """قيمة خانة في جدول البنود ← البند (والسطر الأخير ✚ يصير بندًا جديدًا متى اختير صنفه)."""
        if self._rendering_lines or self.mode not in ("new", "edit") or col not in self.EDITABLE_COLS                 or not 0 <= row <= len(self.lines):
            return                          # أثناء إعادة رسم الجدول يُغلق المحرّر المفتوح: لا يُعدّ تعديلًا
        new = row == len(self.lines)
        if new and (col != ITEM_COL or value in (None, "", MISSING)):
            self._refresh_line_row(row)
            return
        line = self._new_line() if new else dict(self.lines[row])
        try:
            if col == ITEM_COL:
                self._set_line_item(line, value)
            elif col == QTY_COL:
                line["quantity"] = self._parse_quantity(value)
            elif col == PRICE_COL:
                line["price"] = self._parse_price(value)
            elif col == PROJECT_COL:
                self._set_line_project(line, value)
            elif col == UNIT_COL:
                self._set_line_unit(line, value)
        except BusinessError as exc:
            messages.warn(self, "تعديل البند", str(exc))
            self._refresh_line_row(row)
            return
        if new:
            self.lines.append(line)
        else:
            self.lines[row] = line
        self._refresh_line_row(row)
        if new:
            self._refresh_line_row(len(self.lines))                 # سطر ✚ جديد تحته
        self._after_totals_change()

    def _on_line_edited(self, item: QTableWidgetItem) -> None:
        """تغيير نصّ خانة في الجدول (الصنف أو الكمية أو السعر) ← البند يُحسب من جديد."""
        col = item.column()
        if self.mode not in ("new", "edit") or col not in (ITEM_COL, QTY_COL, PRICE_COL):
            return
        value = self._item_value_from_text(item.text()) if col == ITEM_COL else item.text()
        self._apply_cell(item.row(), col, value)

    # محرّرات الخانات (يطلبها ``LineDelegate``)
    def _line_at(self, row: int) -> dict | None:
        return self.lines[row] if 0 <= row < len(self.lines) else None

    def _item_editor(self, parent: QWidget) -> QWidget:
        combo = SearchCombo(parent, self.ITEM_SEARCH_HINT)
        combo.set_items([(i["id"], i["item_name"] or f"صنف رقم {i['id']}", i.get("item_code") or "")
                         for i in self.items_by_id.values()])
        return combo

    def _item_editor_load(self, editor: QWidget, line: dict | None) -> None:
        editor.set_value(line.get("item_id") if line else None)

    def _item_editor_value(self, editor: QWidget) -> Any:
        return editor.value()

    def line_editor(self, parent: QWidget, row: int, col: int) -> QWidget | None:
        if col == ITEM_COL:
            editor = self._item_editor(parent)
        elif col in (QTY_COL, PRICE_COL):
            editor = QLineEdit(parent)
            editor.setMaxLength(20)
            editor.setAlignment(RIGHT)
        elif col == PROJECT_COL:
            editor = SearchCombo(parent, "🔍 ابحث برقم المشروع أو اسمه أو العميل…")
            editor.set_items([(0, NO_PROJECT, "")] + [(p["id"], self._project_text(p), p.get("customer_name") or "")
                                                      for p in self.projects_by_id.values()])
        elif col == UNIT_COL:
            line = self._line_at(row) or {}
            editor = SearchCombo(parent, "🔍 ابحث في الوحدات…")
            editor.set_items([(0, NO_UNIT, "")] + [(u["id"], u["unit_name"] or f"وحدة رقم {u['id']}", "")
                                                   for u in self.all_units
                                                   if line.get("project_id") and u["project_id"] == line["project_id"]])
        else:
            return None
        editor.setStyleSheet(LINE_EDITOR_QSS)
        return editor

    def line_editor_load(self, editor: QWidget, row: int, col: int) -> bool:
        line = self._line_at(row)
        if col == ITEM_COL:
            self._item_editor_load(editor, line)
        elif col in (QTY_COL, PRICE_COL):
            key = "quantity" if col == QTY_COL else "price"
            editor.setText(self.FORMATTER(key, line.get(key), line) if line else "")
            editor.selectAll()
        elif col == PROJECT_COL:
            editor.set_value((line or {}).get("project_id") or 0)
        elif col == UNIT_COL:
            unit_id = (line or {}).get("unit_id") or 0
            editor.set_value(unit_id if editor.findData(unit_id) >= 0 else 0)
        else:
            return False
        if isinstance(editor, SearchCombo):
            editor.lineEdit().selectAll()
        return True

    def line_editor_commit(self, editor: QWidget, row: int, col: int) -> None:
        if col == ITEM_COL:
            value = self._item_editor_value(editor)
        elif col in (QTY_COL, PRICE_COL):
            value = editor.text()
        elif col in (PROJECT_COL, UNIT_COL):
            value = editor.value()
            if value is MISSING:                                   # نصّ لا يطابق خيارًا ← لا تغيير
                self._refresh_line_row(row)
                return
        else:
            return
        self._apply_cell(row, col, value)

    # عرض البنود
    def _after_totals_change(self) -> None:
        self._show_summary()
        if self.payment_type.currentData() == CASH and self.mode in ("new", "edit"):
            self.amount_paid.setText(fmt_money(invoice_summary(self.lines)["total"]))
        self.footer_warning.setVisible(any(other_project_unit(line) for line in self.lines))

    def _after_lines_change(self, select_last: bool = False) -> None:
        self._render_lines()
        self._after_totals_change()
        if select_last and self.lines:
            self.lines_table.select_index(len(self.lines) - 1)
            self.lines_table.scrollToItem(self.lines_table.item(len(self.lines) - 1, 0))

    def _line_row(self, index: int) -> dict[str, Any]:
        """صفّ الجدول للبند رقم ``index``؛ وبعد آخر بند سطر ✚ (في «جديد/تعديل»)."""
        if index >= len(self.lines):
            return {"seq": "✚", "_new": True, "item_name": NEW_LINE_TEXT, "quantity": None, "price": None,
                    "total": None, "project_name": "", "customer_name": "", "unit_text": "", "_warn": False}
        line = self.lines[index]
        unit = line.get("unit_name") or ""
        warn = other_project_unit(line)
        return {**line, "seq": index + 1, "total": float(line.get("quantity") or 0) * float(line.get("price") or 0),
                "unit_text": (f"⚠ {unit}" if warn else unit) or "—", "_warn": warn}

    def _style_line_row(self, r: int, row: dict[str, Any]) -> None:
        table = self.lines_table
        editing = self.mode in ("new", "edit")
        new = bool(row.get("_new"))
        for c in range(len(self.LINE_COLUMNS)):
            it = table.item(r, c)
            if it is None:
                continue
            it.setTextAlignment((Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter) if c in (1, 5, 6, 7)
                                else Qt.AlignCenter)
            editable = editing and (c == ITEM_COL if new else c in self.EDITABLE_COLS)
            it.setFlags((it.flags() | Qt.ItemIsEditable) if editable else (it.flags() & ~Qt.ItemIsEditable))
            it.setData(Qt.ForegroundRole, None)
            it.setData(Qt.BackgroundRole, None)
            it.setToolTip("")
            if new:
                it.setBackground(QColor("#FEF3C7" if c == 0 else "#FFFBEB"))
                it.setForeground(QColor("#B45309" if c == 0 else "#9CA3AF"))
            elif c == 0:
                it.setBackground(QColor(FIRST_COLUMN))
        if new:
            table.item(r, ITEM_COL).setToolTip("اكتب الصنف (أو اختره من القائمة) فيصير بندًا جديدًا بمشروع الرأس ووحدته")
            return
        if row["_warn"]:
            table.item(r, UNIT_COL).setForeground(QColor("#B45309"))
            table.item(r, UNIT_COL).setToolTip(OTHER_PROJECT_UNIT)
        table.item(r, CUSTOMER_COL).setForeground(QColor("#0E7490"))           # العميل التلقائي

    def _render_lines(self) -> None:
        rows = [self._line_row(i) for i in range(len(self.lines))]
        if self.mode in ("new", "edit"):
            rows.append(self._line_row(len(self.lines)))                       # السطر الأخير ✚ لبند جديد
        table = self.lines_table
        self._rendering_lines = True
        blocked = table.blockSignals(True)
        try:
            table.set_rows(rows)
            for r, row in enumerate(rows):
                self._style_line_row(r, row)
            self._size_line_columns()
        finally:
            table.blockSignals(blocked)
            self._rendering_lines = False
        self.footer_warning.setVisible(any(r["_warn"] for r in rows))

    def _refresh_line_row(self, r: int) -> None:
        """تحديث سطر واحد في مكانه (لا يُعاد رسم الجدول أثناء الكتابة فيه)."""
        table = self.lines_table
        if self.mode not in ("new", "edit") and r >= len(self.lines):
            return
        row = self._line_row(r)
        blocked = table.blockSignals(True)
        if r >= table.rowCount():
            table.insertRow(r)
        while len(table.rows) <= r:
            table.rows.append({})
        table.rows[r] = row
        for c, (key, _title) in enumerate(self.LINE_COLUMNS):
            it = table.item(r, c)
            if it is None:
                it = QTableWidgetItem()
                table.setItem(r, c, it)
            it.setText(table.formatter(key, row.get(key), row))
            if c == 0:
                it.setData(Qt.UserRole, row.get("seq"))
        self._style_line_row(r, row)
        table.blockSignals(blocked)                       # لا يُفكّ حجبٌ وضعه من استدعاه

    def _show_summary(self) -> None:
        s = invoice_summary(self.lines)
        self.footer_total.setText(fmt_money(s["total"]))
        self.footer_counts.setText(f"{s['lines']} بندًا · {s['items']} أصناف · {s['projects']} مشاريع")
        self.lines_hint.setText(f"{s['lines']} بندًا · كلّ بند بمشروعه وعميله ووحدته"
                                + (" · اكتب مباشرةً في الجدول (Enter للخانة التالية) · ✚ لبند جديد"
                                   if self.mode in ("new", "edit") else ""))
        self.total_card.set(fmt_money(s["total"]), f"{s['lines']} بندًا · {s['items']} أصناف · {s['projects']} مشاريع")
        self.projects_card.set(str(s["projects"]), f"لـ {s['customers']} عملاء")
        cash = self.payment_type.currentData() == CASH
        paid = self._number(self.amount_paid.text()) if cash else 0.0
        self.paid_card.set(fmt_money(paid), "نقدى" if cash else f"الفاتورة «{self.payment_type.currentText() or '—'}»")

    def _show_supplier(self, supplier_id: Any) -> None:
        try:
            account = self.service.supplier_account(supplier_id)
        except Exception:  # noqa: BLE001
            account = {"balance": 0, "purchases": 0, "payments": 0}
        name = self.supplier.currentText() if supplier_id else ""
        self.balance_card.title.setText(f"رصيد المورد «{name}»" if name else "رصيد المورد")
        self.balance_card.set(fmt_money(account["balance"]),
                              f"مشتريات {fmt_money(account['purchases'])} − مدفوعات {fmt_money(account['payments'])}")

    def _show_indicators(self, day: Any) -> None:
        try:
            ind = self.service.indicators(day)
        except Exception:  # noqa: BLE001
            ind = {"day_total": 0, "day_count": 0, "all_total": 0, "all_count": 0, "return_day": 0, "return_all": 0,
                   "return_count": 0}
        self.day_card.set(fmt_money(ind["day_total"]), f"بتاريخ {fmt_date(day)}" if day else "")
        self.all_card.set(fmt_money(ind["all_total"]), f"{ind['all_count']} فاتورة")
        self.return_card.set(f"{fmt_money(ind['return_day'])} / {fmt_money(ind['return_all'])}",
                             "لا مرتجع مسجَّل" if not ind["return_count"] else f"{ind['return_count']} فاتورة")

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.invoice_no, self.invoice_date, self.supplier, self.supplier_lookup, self.project,
                self.project_lookup, self.unit, self.invoice_type, self.payment_type, self.notes, self.item,
                self.item_lookup, self.quantity_input, self.price_input, self.add_line_button,
                self.remove_line_button]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_invoices()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_invoices()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_invoice(int(record_id))

    def fill_form(self, record: dict) -> None:
        self._filling = True
        self.invoice_no.setText(str(record.get("invoice_no") or ""))
        self.invoice_date.set_value(record.get("invoice_date"))
        self._select(self.supplier, record.get("supplier_id"), "مورد رقم {} (غير موجود)")
        self._select(self.project, record.get("project_id"), "مشروع رقم {} (غير موجود)")
        self._fill_units()
        self._select(self.invoice_type, record.get("invoice_type") or INVOICE_TYPES[0], "{}")
        self._select(self.payment_type, record.get("payment_type"), "{}")
        self.cheque_no.setText(record.get("cheque_no") or "")
        self.amount_paid.setText(fmt_money(record.get("amount_paid") or 0))
        self.notes.setText(record.get("notes") or "")
        self._filling = False
        self._set_number_warning("")
        try:
            self.lines = [dict(l) for l in self.service.lines(int(record["id"]))]
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل بنود الفاتورة", exc)
            self.lines = []
        self._render_lines()
        self._show_summary()
        self._show_supplier(record.get("supplier_id"))
        self._show_indicators(record.get("invoice_date"))

    def clear_form(self) -> None:
        self._filling = True
        for field in (self.invoice_no, self.cheque_no, self.notes, self.price_input):
            field.clear()
        self.amount_paid.setText("0.00")
        self.quantity_input.setText("1")
        for combo in (self.supplier, self.project, self.item, self.payment_type):
            combo.setCurrentIndex(0)
        self.invoice_type.setCurrentIndex(0)
        self._fill_units()
        self.invoice_date.set_value(None)
        self._filling = False
        self._set_number_warning("")
        self.lines = []
        self._render_lines()
        self._show_summary()
        self._show_supplier(None)
        self._show_indicators(None)

    def collect(self) -> dict:
        return {"invoice_no": self.invoice_no.text(), "invoice_date": self.invoice_date.value(),
                "supplier_id": self.supplier.currentData(), "invoice_type": self.invoice_type.currentData(),
                "payment_type": self.payment_type.currentData(), "cheque_no": self.cheque_no.text(),
                "amount_paid": self.amount_paid.text(), "notes": self.notes.text(),
                "project_id": self.project.currentData(), "lines": [dict(l) for l in self.lines]}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        lines = payload.pop("lines")
        if record_id is None:
            return self.service.save_invoice(payload, lines)
        return self.service.save_invoice(payload, lines, int(record_id), expected_version=self.current_version)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_invoice(int(record_id), expected_version=self.current_version)

    def set_mode(self, mode: str) -> None:
        editing = mode in ("new", "edit")
        if editing and self.mode not in ("new", "edit"):
            self._load_lists()                              # قد يُضاف مورد أو صنف أو مشروع من شاشته
        super().set_mode(mode)
        self.lines_table.setEditTriggers(EDIT_TRIGGERS if editing else QAbstractItemView.NoEditTriggers)
        if not editing:
            self._render_lines()                                 # بلا السطر الأخير ✚ في العرض
        self._on_payment_changed()
        if mode == "new":
            self._filling = True
            if not self.invoice_no.text():
                try:
                    self.invoice_no.setText(self._next_number_text())        # أكبر رقم + 1 (كما في الأكسس)
                except Exception:  # noqa: BLE001
                    pass
            if self.invoice_date.value() is None:
                self.invoice_date.set_value(dt.date.today())                    # افتراضيًّا Date()
            if self.payment_type.currentData() is None:
                self._select(self.payment_type, CREDIT)                         # افتراضيًّا «أجل»
            self._filling = False
            self._on_payment_changed()
            self._show_indicators(self.invoice_date.value())
        if editing:
            self._render_lines()
            self._show_summary()
            self.supplier.setFocus()

    def _next_number_text(self) -> str:
        return str(self.service.next_number())

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        has_record = self.current_id is not None
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and has_record and self.can("print"))
        self.statement_button.setEnabled(bool(self.supplier.currentData()))
        self._update_navigation()

    # ---- التحقّق الفوري ------------------------------------------------------------
    def _check_number(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            self._set_number_warning("")
            return
        try:
            taken = self.service.number_taken(self.invoice_no.text(), self.current_id)
        except Exception:  # noqa: BLE001 — التحقّق الفوري لا يوقف الكتابة (والحفظ يتحقّق مرّة أخرى)
            taken = False
        self._set_number_warning(NUMBER_TAKEN if taken else "")

    def _set_number_warning(self, text: str) -> None:
        self.number_warning.setText(text)
        self.number_warning.setVisible(bool(text))

    # ---- كشف حساب المورد ----------------------------------------------------------
    def show_statement(self) -> None:
        supplier_id = self.supplier.currentData()
        if not supplier_id:
            return
        try:
            rows = self.service.supplier_statement(int(supplier_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف حساب المورد", exc)
            return
        debit = sum(r["debit"] for r in rows)
        credit = sum(r["credit"] for r in rows)
        footer = (f"عدد الحركات: {len(rows)}   ·   مدين (مشتريات): {fmt_money(debit)}   ·   "
                  f"دائن (مدفوعات): {fmt_money(credit)}   ·   الرصيد: {fmt_money(debit - credit)}")
        title = f"كشف حساب المورد — {self.supplier.currentText()}"
        self.statement_dialog = TableDialog(title, STATEMENT_COLUMNS, rows, footer, self, size=(1150, 650))
        self.statement_dialog.table.formatter = cell
        self.statement_dialog.table.set_rows(rows)
        wide_column(self.statement_dialog.table, 1)
        self.statement_dialog.exec()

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
        if self.current_id is None or not self.can("delete"):
            return
        index = self._position()
        record = self.current_record or {}
        if not messages.ask_yes_no(self, "الحذف", f"هل تريد  حذف الفاتوره رقم {record.get('invoice_no', '')} "
                                                 f"وبنودها ({len(self.lines)})؟" + self.attachments_delete_note()):
            return
        try:
            self.delete_record(self.current_id)
        except Exception as exc:  # noqa: BLE001
            self.report_error("تعذّر الحذف", exc)
            return
        self.show_empty()
        self.refresh_list()
        if self.table.rows:                                      # بعد الحذف: الفاتورة التالية (أو الأخيرة)
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:          # إلغاء «جديد» ← أوّل فاتورة
            self._go(0)

    # ---- البحث (F1) ---------------------------------------------------------------
    def open_lookup(self) -> None:
        if self.mode != "view":
            return
        try:
            rows = self.lookup_rows()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر البحث", exc)
            return
        dialog = self._wide_lookup(self.TITLE, self.COLUMNS, rows, self.LOOKUP_HINT)
        wide_column(dialog.table, 2)
        dialog.search.textChanged.connect(lambda _t: wide_column(dialog.table, 2))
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
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "فواتير الشراء.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, "فواتير الشراء", EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّرت {len(rows)} فاتورة.")
        return True

    # ---- الطباعة (HTML ← PDF) ------------------------------------------------------
    # قالب واحد مشترك (``invoice_print.py``) تستعمله هذه الشاشة وورثتها (عقود مقاولي الباطن وحساب العمّال)؛
    # وتتغيّر الأعمدة والخانات عبر هذه الخصائص والخطّافات فقط.
    PRINT_ID = "purchase_invoice"
    PRINT_SECTIONS = PRINT_SECTIONS
    PRINT_COLUMNS = PRINT_COLUMNS
    PRINT_TOTAL_LABEL = "إجمالى الفاتورة"
    PRINT_NUMBER_KEY = "invoice_no"                  # رقم الفاتورة في السجلّ (في العقود والحركات هو ``id``)

    def print_choices(self) -> PrintChoices:
        """اختيار المستخدم الحالي لما يظهر في هذه الطباعة (الكلّ افتراضيًّا)."""
        return PrintChoices(self.PRINT_ID, SESSION.username, self.PRINT_SECTIONS)

    def print_cards(self, record: dict) -> list[tuple[str, str, Any]]:
        """خانات رأس الطباعة بالترتيب: (المفتاح في النافذة، التسمية، القيمة)."""
        return [("supplier", "اسم المورد", record.get("supplier_name")),
                ("invoice_type", "نوع الفاتورة", record.get("invoice_type")),
                ("payment_type", "نوع الدفع", record.get("payment_type")),
                ("amount_paid", "قيمة الدفعة", fmt_money(record.get("amount_paid") or 0))]

    def print_quantity(self, value: Any) -> str:
        return qty_text(value, grouped=False)

    def print_notes(self, record: dict) -> str | None:
        return (str(record.get("notes") or "").strip() or None)

    def print_document(self, choices: PrintChoices | None = None) -> InvoicePrint:
        """مستند القالب المشترك للسجلّ الحالي وفق ``choices`` (الخانات والأعمدة المحدَّدة فقط)."""
        choices = choices or self.print_choices()
        record = self.current_record or {}
        lines = self.service.lines(int(record["id"]))
        total = sum(float(l["total"] or 0) for l in lines)
        show = choices.shown
        cards = [(label, value) for key, label, value in self.print_cards(record) if show(key)]
        columns = [c for c in self.PRINT_COLUMNS if show(f"col_{c.key}")]
        formats = {"seq": lambda l, i: str(i), "quantity": lambda l, i: self.print_quantity(l["quantity"]),
                   "price": lambda l, i: fmt_money(l["price"] or 0), "total": lambda l, i: fmt_money(l["total"] or 0)}
        rows = []
        for index, line in enumerate(lines, 1):
            rows.append({c.key: (formats[c.key](line, index) if c.key in formats else str(line.get(c.key) or ""))
                         for c in columns})
        number = str(record.get(self.PRINT_NUMBER_KEY) or "")
        return InvoicePrint(
            title=self.PRINT_TITLE, footer_title=f"{self.PRINT_TITLE} رقم {number}",
            number=number if show("invoice_no") else None,
            date=fmt_date(record.get("invoice_date")) if show("invoice_date") else None,
            cards=cards, columns=columns, rows=rows, total_label=self.PRINT_TOTAL_LABEL, total=fmt_money(total),
            words=self.service.amount_words(total) if show("words") else None,
            notes=self.print_notes(record) if show("notes") else None,
            printed_by=SESSION.username or "")

    def print_html(self, choices: PrintChoices | None = None) -> str:
        return build_invoice_html(self.print_document(choices))

    def print_invoice(self) -> None:
        """«طباعة»: نافذة «ما الذي يظهر في الطباعة؟» ثم المعاينة أو الطباعة أو حفظ PDF."""
        if self.current_id is None or not self.can("print"):
            return
        number = (self.current_record or {}).get(self.PRINT_NUMBER_KEY, "")
        choices = self.print_choices()
        dialog = PrintChoiceDialog(choices, subtitle=f"{self.PRINT_TITLE} رقم {number} — اختر البيانات ثم اضغط «معاينة»",
                                   parent=self)
        self.print_dialog = dialog
        html_print.warm_up()                                   # المحرّك يُهيَّأ أثناء اختيارك
        if dialog.exec() and dialog.action:
            self.run_print(dialog.action, choices)

    def pdf_name(self) -> str:
        return f"{self.PRINT_TITLE} {(self.current_record or {}).get(self.PRINT_NUMBER_KEY, '')}.pdf"

    def run_print(self, action: str, choices: PrintChoices | None = None) -> None:
        number = (self.current_record or {}).get(self.PRINT_NUMBER_KEY, "")
        title = f"{self.PRINT_TITLE} {number}"
        try:
            page = self.print_html(choices)
            if action == PREVIEW:
                html_print.preview_pdf(title, page)
            elif action == PDF:
                html_print.save_pdf_dialog(self, title, page, self.pdf_name())
            else:
                html_print.print_dialog(self, title, page)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "طباعة", exc)
