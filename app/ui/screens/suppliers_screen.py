"""شاشة «الموردين» — النموذج 1 «شاشة البيانات الأساسية في المرجع» باختيار المستخدم وتعديله (2026-12-01).

```
┌ ترويسة خضراء: 🚚 الموردين ······························ المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][طباعة][خروج]  [الأول][السابق] 4 من 4 [التالي][الأخير] (عرض) │
├ بيانات المورد ───────────────────────────────────────────────────────────┤
│ رقم · اسم المورد* · رقم الهوية · الرخصة · الهاتف · الإيميل · العنوان        │
├ حساب المورد ─────────────────────────────────────────────────────────────┤
│ [إجمالي المشتريات] [إجمالي المدفوعات] [الرصيد المتبقّي]      [كشف الحساب] │
│ تبويبات: فواتير المورد · ملخّص الحساب                                     │
└──────────────────────────────────────────────────────────────────────────┘
```

* **لا جدول بحث في الشاشة** (قرار المستخدم): زرّ «بحث» أو **F1** يفتح نافذة بحث واسعة بأعمدة رقم المورد،
  واسم المورد، ورقم الهوية، والهاتف، والبحث بأيٍّ منها أثناء الكتابة، والاختيار بالنقر المزدوج أو Enter.
* التنقّل (الأول، السابق، التالي، الأخير + «2 من 4») في شريط الأزرار، بترتيب رقم المورد.
* الحساب بحساب «كشف حساب مورد» في الأكسس نفسه (``SupplierService``).
* **المرفقات (المرحلة 8-ب):** زرّ «📎 المرفقات» في الشريط ونافذة المرفقات الموحّدة (الملفات داخل القاعدة) —
  بدل تبويب المرفقات القديم الذي كان ينسخ الملف إلى مجلّد.
* الجدول الخفيّ ``self.table`` من الشاشة الأساسية يحمل كلّ الموردين بالترتيب (للتنقّل) ولا يظهر.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.supplier_service import SupplierService
from app.ui.common import messages
from app.ui.common.quantity import qty_text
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

LRI, PDI = "⁦", "⁩"            # عزل الأرقام السالبة حتى لا تنقلب الإشارة في النصّ العربي

LOOKUP_COLUMNS = [("id", "رقم المورد"), ("company_name", "اسم المورد"), ("id_number", "رقم الهوية"),
                  ("phone_text", "الهاتف")]
INVOICE_COLUMNS = [("invoice_no", "رقم الفاتورة"), ("invoice_date", "التاريخ"), ("invoice_type", "نوع الفاتورة"),
                   ("payment_type", "نوع الدفع"), ("lines_count", "عدد البنود"), ("lines_total", "الإجمالي")]
SUMMARY_COLUMNS = [("title", "البيان"), ("count", "العدد"), ("debit", "مدين (مشتريات)"),
                   ("credit", "دائن (مدفوعات)"), ("last_date", "آخر حركة")]
STATEMENT_COLUMNS = [("entry_date", "التاريخ"), ("text", "البيان"), ("debit", "مدين"), ("credit", "دائن"),
                     ("balance", "الرصيد")]
LINE_COLUMNS = [("item_name", "الصنف"), ("quantity", "الكمية"), ("price", "سعر الشراء"), ("total", "الإجمالي"),
                ("customer_name", "العميل"), ("project_name", "المشروع"), ("unit_name", "الوحدة")]
EXPORT_COLUMNS = [("id", "رقم المورد"), ("company_name", "اسم المورد"), ("id_number", "رقم الهوية"),
                  ("license_no", "الرخصة"), ("phone_text", "الهاتف"), ("email", "الإيميل"), ("address", "العنوان"),
                  ("invoices_count", "عدد الفواتير"), ("purchases", "إجمالي المشتريات"),
                  ("payments", "إجمالي المدفوعات"), ("balance", "الرصيد")]
MONEY_KEYS = {"lines_total", "debit", "credit", "balance", "purchases", "payments", "total", "price"}
NAME_TAKEN = "اسم المورد موجود من قبل"


def fmt_money(value: Any) -> str:
    number = round(float(value or 0), 2)
    text = f"{number:,.2f}"
    return f"{LRI}{text}{PDI}" if number < 0 else text


def fmt_date(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        value = dt.datetime.fromtimestamp(value)
    return value.strftime("%d/%m/%Y") if hasattr(value, "strftime") else str(value)


def cell(key: str, value: Any, row: dict) -> str:
    """تنسيق خلايا جداول الشاشة: المبالغ بفواصل ومنزلتين، والتواريخ يوم/شهر/سنة."""
    if key in MONEY_KEYS:
        return fmt_money(value)
    if key in ("invoice_date", "entry_date", "last_date"):
        return fmt_date(value)
    if key == "quantity" and value is not None:
        return qty_text(value, grouped=False)
    return default_format(key, value, row)


def stretch_columns(table: DataTable) -> None:
    """أعمدة الجدول تملأ عرضه بالتساوي (ولا يغيّرها ``resizeColumnsToContents``)."""
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)


def wide_column(table: DataTable, column: int) -> None:
    """عمود واحد يأخذ العرض الباقي، والبقيّة على قدر محتواها (مع حدّ أدنى مريح)."""
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    for index in range(table.columnCount()):
        header.setSectionResizeMode(index, QHeaderView.Stretch if index == column else QHeaderView.ResizeToContents)
    header.setMinimumSectionSize(110)


class StatCard(QFrame):
    """بطاقة رقم في ملخّص الحساب (العنوان فوق، والقيمة كبيرة تحته)."""

    def __init__(self, title: str, color: str, bg: str = "#FFFFFF", border: str = BORDER_CARD) -> None:
        super().__init__()
        self.setObjectName("statCard")
        self.setStyleSheet(f"QFrame#statCard {{ background:{bg}; border:1px solid {border}; border-radius:10px; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(2)
        self.title = QLabel(title)
        self.title.setStyleSheet(f"color:{TEXT_MUTED}; font-size:13px; font-weight:800; background:transparent;")
        self.value = QLabel("0.00")
        self.value.setStyleSheet(f"color:{color}; font-size:22px; font-weight:900; background:transparent;")
        for label in (self.title, self.value):
            label.setAlignment(RIGHT)
            layout.addWidget(label)

    def set_value(self, value: Any) -> None:
        self.value.setText(fmt_money(value))


class TableDialog(QDialog):
    """نافذة جدول للعرض (كشف الحساب، وبنود الفاتورة) مع سطر إجماليات."""

    def __init__(self, title: str, columns, rows: list[dict], footer: str = "", parent: QWidget | None = None,
                 size: tuple[int, int] = (1150, 650)) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(*size)
        layout = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setStyleSheet(f"color:{GREEN}; font-size:18px; font-weight:900;")
        layout.addWidget(heading)
        self.table = DataTable(columns, formatter=cell)
        self.table.set_rows(rows)
        layout.addWidget(self.table, 1)
        bottom = QHBoxLayout()
        self.footer = QLabel(footer or f"عدد السجلّات: {len(rows)}")
        self.footer.setStyleSheet(f"color:{TEXT}; font-weight:900;")
        bottom.addWidget(self.footer, 1)
        close = QPushButton("إغلاق")
        close.setStyleSheet(toolbar_button_style("exit"))
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        layout.addLayout(bottom)


class SuppliersScreen(BaseScreen):
    MODULE = "pur"
    TARGET = "suppliers"
    ATTACH_ENTITY = "biz.suppliers"           # المرفقات (المرحلة 8-ب)
    TITLE = "الموردين"
    ICON = "🚚"
    FORM_TITLE = "بيانات المورد"
    NEW_TEXT = "جديد"
    COLUMNS = LOOKUP_COLUMNS
    EXIT_LAST = True

    def __init__(self, service: SupplierService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or SupplierService()
        self.invoices: list[dict] = []
        super().__init__(parent)
        self.setMinimumSize(1100, 680)
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل مورد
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
        root.addWidget(self._build_account_box(), 1)
        # قائمة الشاشة الأساسية (خانة البحث والجدول) لا تظهر: تحمل الموردين بالترتيب للتنقّل فقط.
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
        self.lookup_button.setToolTip("نافذة البحث عن مورد (F1)")
        # الأسهم بالاتجاه من اليمين: الأول والسابق إلى اليمين، والتالي والأخير إلى اليسار.
        self.first_button = self._nav_button("▶▶ الأول", self.go_first)
        self.prev_button = self._nav_button("▶ السابق", self.go_prev)
        self.next_button = self._nav_button("التالي ◀", self.go_next)
        self.last_button = self._nav_button("الأخير ◀◀", self.go_last)
        self.position_label = QLabel("")
        self.position_label.setAlignment(Qt.AlignCenter)
        self.position_label.setMinimumWidth(64)
        self.position_label.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:900;")
        # الترتيب المعتمد في النموذج 1: جديد، تعديل، حفظ، إلغاء، حذف، تحديث، (بحث)، تصدير، طباعة، خروج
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
        self.print_button = self._button("طباعة", "print", self.print_supplier)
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
        grid.setContentsMargins(16, 10, 16, 8)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.number = QLineEdit()
        self.number.setReadOnly(True)
        self.number.setFocusPolicy(Qt.NoFocus)
        self.company_name = QLineEdit()
        self.company_name.setMaxLength(150)
        self.company_name.textChanged.connect(self._check_name)
        self.id_number = QLineEdit()
        self.id_number.setMaxLength(100)
        self.license_no = QLineEdit()
        self.license_no.setMaxLength(100)
        self.phone = QLineEdit()
        self.phone.setMaxLength(20)
        self.email = QLineEdit()
        self.email.setMaxLength(200)
        self.address = QPlainTextEdit()
        self.address.setFixedHeight(58)
        self.name_warning = QLabel("")
        self.name_warning.setStyleSheet(f"color:{RED}; font-weight:900;")
        self.name_warning.setAlignment(RIGHT)
        self.name_warning.hide()

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"{text} <span style='color:{RED}'>*</span>" if required else text)
            widget.setAlignment(RIGHT)
            widget.setMinimumWidth(96)
            return widget

        # الشبكة من اليمين: (تسمية، حقل) ثم (تسمية، حقل)
        name_cell = QHBoxLayout()                    # الاسم وتنبيه «موجود من قبل» بجانبه
        name_cell.setSpacing(8)
        name_cell.addWidget(self.company_name, 1)
        name_cell.addWidget(self.name_warning)
        rows = [((label("رقم"), self.number), (label("اسم المورد", True), name_cell)),
                ((label("رقم الهوية"), self.id_number), (label("الرخصة"), self.license_no)),
                ((label("الهاتف"), self.phone), (label("الإيميل"), self.email))]
        for r, pairs in enumerate(rows):
            for c, (lbl, field) in enumerate(pairs):
                grid.addWidget(lbl, r, c * 2)
                if isinstance(field, QHBoxLayout):
                    grid.addLayout(field, r, c * 2 + 1)
                else:
                    grid.addWidget(field, r, c * 2 + 1)
        grid.addWidget(label("العنوان"), 3, 0, Qt.AlignTop)
        grid.addWidget(self.address, 3, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

    def _build_account_box(self) -> QGroupBox:
        box = QGroupBox("حساب المورد")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.purchases_card = StatCard("إجمالي المشتريات", TEXT)
        self.payments_card = StatCard("إجمالي المدفوعات", "#2563EB")
        self.balance_card = StatCard("الرصيد المتبقّي", RED, "#FEF2F2", "#FECACA")
        for card in (self.purchases_card, self.payments_card, self.balance_card):
            cards.addWidget(card, 1)
        self.statement_button = QPushButton("📄 كشف الحساب")
        self.statement_button.setFixedHeight(44)
        self.statement_button.setCursor(Qt.PointingHandCursor)
        self.statement_button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{GREEN}; border:1px solid #BFE6CF; border-radius:7px; "
            "font-weight:900; padding:6px 18px; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; }")
        self.statement_button.clicked.connect(self.show_statement)
        cards.addWidget(self.statement_button)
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
        stretch_columns(self.invoices_table)
        self.tabs.addTab(self.invoices_table, "")
        self.summary_table = DataTable(SUMMARY_COLUMNS, formatter=cell)
        stretch_columns(self.summary_table)
        summary_page = QWidget()
        summary_layout = QVBoxLayout(summary_page)
        summary_layout.setContentsMargins(6, 6, 6, 6)
        summary_layout.addWidget(self.summary_table, 1)
        self.summary_note = QLabel("")
        self.summary_note.setStyleSheet(f"color:{TEXT}; font-weight:900;")
        summary_layout.addWidget(self.summary_note)
        self.tabs.addTab(summary_page, "⚖ ملخّص الحساب")
        layout.addWidget(self.tabs, 1)
        self._set_tab_titles(0)
        return box

    def _set_tab_titles(self, invoices: int) -> None:
        self.tabs.setTabText(0, f"🧾 فواتير المورد ({invoices})")

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.company_name, self.id_number, self.license_no, self.phone, self.email, self.address]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_suppliers()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_suppliers()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_supplier(int(record_id))

    def fill_form(self, record: dict) -> None:
        self.number.setText(str(record.get("id") or ""))
        self.company_name.setText(record.get("company_name") or "")
        self.id_number.setText(record.get("id_number") or "")
        self.license_no.setText(record.get("license_no") or "")
        self.phone.setText(record.get("phone_text") or "")
        self.email.setText(record.get("email") or "")
        self.address.setPlainText(record.get("address") or "")
        self._set_name_warning("")
        self.load_account(record)

    def clear_form(self) -> None:
        for field in (self.number, self.company_name, self.id_number, self.license_no, self.phone, self.email):
            field.clear()
        self.address.clear()
        self._set_name_warning("")
        self.load_account(None)

    def collect(self) -> dict:
        return {"company_name": self.company_name.text(), "id_number": self.id_number.text(),
                "license_no": self.license_no.text(), "phone": self.phone.text(), "email": self.email.text(),
                "address": self.address.toPlainText()}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            return self.service.create_supplier(payload)
        self.service.update_supplier(int(record_id), payload, expected_version=self.current_version)
        return int(record_id)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_supplier(int(record_id), expected_version=self.current_version)

    def set_mode(self, mode: str) -> None:
        super().set_mode(mode)
        editing = mode in ("new", "edit")
        self.number.setPlaceholderText("تلقائي" if mode == "new" else "")
        self.phone.setPlaceholderText("أرقام فقط" if editing else "")
        self.email.setPlaceholderText("name@example.com" if editing else "")
        if mode == "new":
            self.company_name.setFocus()
        if mode == "edit":
            self.company_name.setFocus()

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        has_record = self.current_id is not None
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and has_record and self.can("print"))
        self.statement_button.setEnabled(idle and has_record)
        self._update_navigation()

    # ---- التحقّق الفوري -------------------------------------------------------
    def _check_name(self) -> None:
        if self.mode not in ("new", "edit"):
            self._set_name_warning("")
            return
        try:
            taken = self.service.name_taken(self.company_name.text(), self.current_id)
        except Exception:  # noqa: BLE001 — التحقّق الفوري لا يوقف الكتابة (والحفظ يتحقّق مرّة أخرى)
            taken = False
        self._set_name_warning(f"⚠ {NAME_TAKEN}" if taken else "")

    def _set_name_warning(self, text: str) -> None:
        self.name_warning.setText(text)
        self.name_warning.setVisible(bool(text))

    # ---- الحساب والفواتير --------------------------------------------
    def load_account(self, record: dict | None) -> None:
        if not record or record.get("id") is None:
            for card in (self.purchases_card, self.payments_card, self.balance_card):
                card.set_value(0)
            self.invoices = []
            self.invoices_table.set_rows([])
            self.summary_table.set_rows([])
            self.summary_note.clear()
            self._set_tab_titles(0)
            return
        supplier_id = int(record["id"])
        try:
            account = self.service.account_summary(supplier_id)
            self.invoices = self.service.supplier_invoices(supplier_id)
            breakdown = self.service.account_breakdown(supplier_id)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل حساب المورد", exc)
            return
        self.purchases_card.set_value(account["purchases"])
        self.payments_card.set_value(account["payments"])
        self.balance_card.set_value(account["balance"])
        self.invoices_table.set_rows(self.invoices)
        self.summary_table.set_rows(breakdown)
        self.summary_note.setText(
            f"إجمالي المشتريات {fmt_money(account['purchases'])} − إجمالي المدفوعات "
            f"{fmt_money(account['payments'])} = الرصيد {fmt_money(account['balance'])}")
        self._set_tab_titles(len(self.invoices))
        self.account = account

    def show_statement(self) -> None:
        if self.current_id is None:
            return
        try:
            rows = self.service.statement(int(self.current_id))
            account = self.service.account_summary(int(self.current_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف الحساب", exc)
            return
        footer = (f"عدد الحركات: {len(rows)}   ·   المشتريات: {fmt_money(account['purchases'])}   ·   "
                  f"المدفوعات: {fmt_money(account['payments'])}   ·   الرصيد: {fmt_money(account['balance'])}")
        name = (self.current_record or {}).get("company_name", "")
        self.statement_dialog = TableDialog(f"كشف حساب المورد — {name}", STATEMENT_COLUMNS, rows, footer, self)
        wide_column(self.statement_dialog.table, 1)
        self.statement_dialog.exec()

    def show_invoice_lines(self) -> None:
        invoice = self.invoices_table.current_row_data()
        if not invoice:
            return
        try:
            lines = self.service.invoice_lines(int(invoice["id"]))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "بنود الفاتورة", exc)
            return
        footer = f"عدد البنود: {len(lines)}   ·   إجمالي الفاتورة: {fmt_money(invoice['lines_total'])}"
        title = (f"فاتورة شراء رقم {invoice.get('invoice_no') or ''} — {fmt_date(invoice.get('invoice_date'))} "
                 f"— {invoice.get('payment_type') or ''}")
        self.lines_dialog = TableDialog(title, LINE_COLUMNS, lines, footer, self, size=(1100, 560))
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
        if self.current_id is None and self.table.rows:          # بعد الحذف: المورد التالي (أو الأخير)
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:          # إلغاء «جديد» ← أوّل مورد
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
        dialog = LookupDialog("الموردين", LOOKUP_COLUMNS, rows, cell, self)
        dialog.search.setPlaceholderText("🔍 ابحث برقم المورد أو اسم المورد أو رقم الهوية أو الهاتف…")
        dialog.resize(1180, 680)                            # واسعة ومريحة (طلب المستخدم)
        wide_column(dialog.table, 1)                         # اسم المورد يأخذ العرض الباقي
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
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "الموردين.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, self.TITLE, EXPORT_COLUMNS, rows,
                                 lambda k, v, r: (round(float(v or 0), 2) if k in MONEY_KEYS
                                                  else default_format(k, v, r)))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows)} مورد.")
        return True

    def print_html(self) -> str:
        """صفحة الطباعة: بيانات المورد، وملخّص حسابه، وفواتيره."""
        record = self.current_record or {}
        account = self.service.account_summary(int(record["id"]))
        esc = lambda v: html.escape(str(v or ""))  # noqa: E731
        fields = [("رقم المورد", record.get("id")), ("اسم المورد", record.get("company_name")),
                  ("رقم الهوية", record.get("id_number")), ("الرخصة", record.get("license_no")),
                  ("الهاتف", record.get("phone_text")), ("الإيميل", record.get("email")),
                  ("العنوان", record.get("address"))]
        info_rows = "".join(f"<tr><th>{t}</th><td>{esc(v)}</td></tr>" for t, v in fields)
        inv_rows = "".join(
            f"<tr><td>{esc(i.get('invoice_no'))}</td><td>{fmt_date(i.get('invoice_date'))}</td>"
            f"<td>{esc(i.get('payment_type'))}</td><td>{fmt_money(i.get('lines_total'))}</td></tr>"
            for i in self.invoices)
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{GREEN}">بيانات المورد</h2>
        <table border="1" cellspacing="0" cellpadding="5" width="100%">{info_rows}</table>
        <h3 style="color:{GREEN}">حساب المورد</h3>
        <table border="1" cellspacing="0" cellpadding="5" width="100%">
          <tr><th>إجمالي المشتريات</th><th>إجمالي المدفوعات</th><th>الرصيد المتبقّي</th></tr>
          <tr><td>{fmt_money(account['purchases'])}</td><td>{fmt_money(account['payments'])}</td>
              <td>{fmt_money(account['balance'])}</td></tr></table>
        <h3 style="color:{GREEN}">فواتير المورد ({len(self.invoices)})</h3>
        <table border="1" cellspacing="0" cellpadding="4" width="100%">
          <tr><th>رقم الفاتورة</th><th>التاريخ</th><th>نوع الدفع</th><th>الإجمالي</th></tr>{inv_rows}</table>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def print_supplier(self) -> None:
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
        preview.setWindowTitle("معاينة الطباعة — الموردين")
        preview.paintRequested.connect(document.print_)
        preview.resize(1000, 760)
        preview.exec()
