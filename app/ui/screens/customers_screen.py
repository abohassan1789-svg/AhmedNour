"""شاشة «العملاء» — بتصميم شاشة الموردين المعتمدة نفسه، ويختلف المحتوى فقط (قرار المستخدم 2026-12-01).

```
┌ ترويسة خضراء: 👥 العملاء ································ المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][طباعة][خروج]  [الأول][السابق] 2 من 17 [التالي][الأخير] (عرض) │
├ بيانات العميل ───────────────────────────────────────────────────────────┤
│ رقم · اسم العميل* · رقم الهوية · الرخصة · الهاتف · الإيميل · العنوان        │
├ حساب العميل ─────────────────────────────────────────────────────────────┤
│ [تكلفة المشاريع] [الأعمال الإضافية] [إجمالي المدفوعات] [الرصيد]  [كشف الحساب] │
│ تبويبات: مشاريع العميل · المدفوعات · الأعمال الإضافية · ملخّص الحساب          │
└──────────────────────────────────────────────────────────────────────────┘
```

* الصورة المعتمدة: ``design_review/customers/mockup.png``.
* **لا جدول عملاء في الشاشة**: زرّ «بحث» أو **F1** يفتح نافذة بحث واسعة (رقم العميل، اسم العميل، رقم الهوية،
  الهاتف) والبحث بأيٍّ منها، والاختيار بالنقر المزدوج أو Enter.
* التنقّل بترتيب رقم العميل كما في الأكسس. والحساب بحساب ``UnionCus`` في الأكسس (``CustomerService``).
* تبويبات الحساب تُحمَّل جزئيًّا مع «عرض المزيد (+5)» (كما طلب المستخدم في أصناف المشتريات).
* **دون مرفقات** (المرحلة 8-ب). والجدول الخفيّ ``self.table`` يحمل العملاء بالترتيب (للتنقّل) ولا يظهر.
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
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.customer_service import CustomerService
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen, align_form_right, export_rows_to_excel
from app.ui.common.data_table import DataTable, default_format
from app.ui.common.theme import BORDER_CARD, GREEN, GREEN_DARK, RED, TEXT, TEXT_MUTED
from app.ui.screens.purchase_items_screen import MoveCard, last_column_fills
from app.ui.screens.suppliers_screen import TableDialog, fmt_date, fmt_money, stretch_columns, wide_column

BLUE = "#2563EB"
PURPLE = "#6D28D9"

LOOKUP_COLUMNS = [("id", "رقم العميل"), ("customer_name", "اسم العميل"), ("id_number", "رقم الهوية"),
                  ("phone_text", "الهاتف")]
PROJECT_COLUMNS = [("project_no", "رقم المشروع"), ("project_name", "اسم المشروع"), ("cost", "تكلفة المشروع"),
                   ("extra", "الأعمال الإضافية"), ("paid", "المدفوعات"), ("balance", "الرصيد"),
                   ("last_payment", "آخر دفعة")]
PAYMENT_COLUMNS = [("transaction_date", "التاريخ"), ("cheque_no", "رقم الشيك"), ("amount", "المبلغ"),
                   ("project_name", "المشروع"), ("description", "البيان")]
EXTRA_COLUMNS = [("entry_date", "التاريخ"), ("amount", "المبلغ"), ("project_name", "المشروع"),
                 ("description", "البيان")]
SUMMARY_COLUMNS = [("title", "البيان"), ("count", "العدد"), ("debit", "مدين (تكلفة وإضافي)"),
                   ("credit", "دائن (مدفوعات)"), ("last_date", "آخر حركة")]
STATEMENT_COLUMNS = [("entry_date", "التاريخ"), ("project_name", "المشروع"), ("text", "البيان"),
                     ("debit", "مدين"), ("credit", "دائن"), ("balance", "الرصيد")]
EXPORT_COLUMNS = [("id", "رقم العميل"), ("customer_name", "اسم العميل"), ("id_number", "رقم الهوية"),
                  ("license_no", "الرخصة"), ("phone_text", "الهاتف"), ("email", "الإيميل"), ("address", "العنوان"),
                  ("projects_count", "عدد المشاريع"), ("cost", "تكلفة المشاريع"), ("extra", "الأعمال الإضافية"),
                  ("paid", "إجمالي المدفوعات"), ("balance", "الرصيد")]
MONEY_KEYS = {"cost", "extra", "paid", "balance", "amount", "debit", "credit"}
DATE_KEYS = {"transaction_date", "entry_date", "last_payment", "last_date"}
# تحميل جزئي للتبويبات: آخر 5 مشاريع، وآخر 15 دفعة، وآخر 15 عملًا إضافيًّا؛ وكلّ ضغطة «عرض المزيد» تزيد 5.
INITIAL_ROWS = {"projects": 5, "payments": 15, "extra": 15}
MORE_STEP = 5
NAME_TAKEN = "اسم العميل موجود من قبل"


def cell(key: str, value: Any, row: dict) -> str:
    """تنسيق خلايا جداول الشاشة: المبالغ بفواصل ومنزلتين، والتواريخ يوم/شهر/سنة."""
    if key in MONEY_KEYS:
        return "" if value is None else fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value) if value is not None else "—" if key == "last_payment" else ""
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    if key == "projects_count":
        return value
    return default_format(key, value, row)


class CustomersScreen(BaseScreen):
    MODULE = "proj"
    TARGET = "customers"
    ATTACH_ENTITY = "biz.customers"           # المرفقات (المرحلة 8-ب)
    TITLE = "العملاء"
    ICON = "👥"
    FORM_TITLE = "بيانات العميل"
    NEW_TEXT = "جديد"
    COLUMNS = LOOKUP_COLUMNS
    EXIT_LAST = True
    INITIAL_ROWS = INITIAL_ROWS
    MORE_STEP = MORE_STEP
    # ما يختلف في الشاشات التي ترث هذا التصميم بالحقول نفسها (المقاولون): الاسم وحقله وتنبيهه والبحث.
    NAME_LABEL = "اسم العميل"
    NAME_KEY = "customer_name"
    NAME_TAKEN_TEXT = NAME_TAKEN
    LOOKUP_HINT = "🔍 ابحث برقم العميل أو اسم العميل أو رقم الهوية أو الهاتف…"
    ACCOUNT_ERROR = "تعذّر تحميل حساب العميل"

    def __init__(self, service: CustomerService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or CustomerService()
        self.projects: list[dict] = []
        self.payments: list[dict] = []
        self.extra: list[dict] = []
        self.account: dict[str, Any] = {}
        self.limits = dict(self.INITIAL_ROWS)
        super().__init__(parent)
        self.setMinimumSize(1100, 680)
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل عميل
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
        # قائمة الشاشة الأساسية (خانة البحث والجدول) لا تظهر: تحمل العملاء بالترتيب للتنقّل فقط.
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
        self.lookup_button.setToolTip(f"نافذة البحث (F1) — {self.TITLE}")
        # الأسهم بالاتجاه من اليمين: الأول والسابق إلى اليمين، والتالي والأخير إلى اليسار.
        self.first_button = self._nav_button("▶▶ الأول", self.go_first)
        self.prev_button = self._nav_button("▶ السابق", self.go_prev)
        self.next_button = self._nav_button("التالي ◀", self.go_next)
        self.last_button = self._nav_button("الأخير ◀◀", self.go_last)
        self.position_label = QLabel("")
        self.position_label.setAlignment(Qt.AlignCenter)
        self.position_label.setMinimumWidth(64)
        self.position_label.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:900;")
        # ترتيب الموردين المعتمد: جديد، تعديل، حفظ، إلغاء، حذف، تحديث، بحث، تصدير، طباعة، خروج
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
        self.print_button = self._button("طباعة", "print", self.print_customer)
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
        self.customer_name = QLineEdit()
        self.customer_name.setMaxLength(120)
        self.customer_name.textChanged.connect(self._check_name)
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

        # الشبكة من اليمين: (تسمية، حقل) ثم (تسمية، حقل) — ترتيب حقول الموردين نفسه.
        name_cell = QHBoxLayout()                    # الاسم وتنبيه «موجود من قبل» بجانبه
        name_cell.setSpacing(8)
        name_cell.addWidget(self.customer_name, 1)
        name_cell.addWidget(self.name_warning)
        rows = [((label("رقم"), self.number), (label(self.NAME_LABEL, True), name_cell)),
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
        box = QGroupBox("حساب العميل")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.cost_card = MoveCard("تكلفة المشاريع", TEXT)
        self.extra_card = MoveCard("الأعمال الإضافية", PURPLE)
        self.paid_card = MoveCard("إجمالي المدفوعات", BLUE)
        self.balance_card = MoveCard("الرصيد المتبقّي", RED, "#FEF2F2", "#FECACA")
        for card in (self.cost_card, self.extra_card, self.paid_card, self.balance_card):
            cards.addWidget(card, 1)
        self.statement_button = QPushButton("📄 كشف الحساب")
        self.statement_button.setFixedHeight(44)
        self.statement_button.setCursor(Qt.PointingHandCursor)
        self.statement_button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{GREEN}; border:1px solid #BFE6CF; border-radius:7px; "
            "font-weight:900; padding:6px 18px; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; }")
        self.statement_button.clicked.connect(lambda: self.show_statement())
        cards.addWidget(self.statement_button)
        layout.addLayout(cards)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(
            f"QTabWidget::pane {{ border:1px solid {BORDER_CARD}; border-radius:6px; top:-1px; }}"
            f"QTabBar::tab {{ background:transparent; color:{TEXT_MUTED}; padding:8px 16px; font-weight:900; "
            "border-bottom:3px solid transparent; }"
            f"QTabBar::tab:selected {{ color:{GREEN}; border-bottom:3px solid {GREEN}; }}")
        self.projects_table = DataTable(PROJECT_COLUMNS, formatter=cell)
        self.projects_table.doubleClicked.connect(lambda _i: self.show_project_statement())
        self.projects_table.setToolTip("نقر مزدوج = كشف حساب المشروع")
        wide_column(self.projects_table, 1)
        self.payments_table = DataTable(PAYMENT_COLUMNS, formatter=cell)
        last_column_fills(self.payments_table)
        self.extra_table = DataTable(EXTRA_COLUMNS, formatter=cell)
        last_column_fills(self.extra_table)
        # تحت كلّ جدول: «يُعرض N من M» وزرّ «عرض المزيد» (يزيد 5 في كلّ ضغطة، ويختفي إذا ظهر الكلّ).
        self.shown_labels: dict[str, QLabel] = {}
        self.more_buttons: dict[str, QPushButton] = {}
        for kind, table in (("projects", self.projects_table), ("payments", self.payments_table),
                            ("extra", self.extra_table)):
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
        self._set_tab_titles()
        self._update_more()
        return box

    def _totals(self) -> dict[str, int]:
        """العدد الكلّي في كلّ تبويب (من ملخّص الحساب، لا من الصفوف المعروضة)."""
        a = self.account or {}
        return {"projects": int(a.get("groups_count") or 0), "payments": int(a.get("payments_count") or 0),
                "extra": int(a.get("extra_count") or 0)}

    def _set_tab_titles(self) -> None:
        totals = self._totals()
        self.tabs.setTabText(0, f"🏗 مشاريع العميل ({totals['projects']})")
        self.tabs.setTabText(1, f"💵 المدفوعات ({totals['payments']})")
        self.tabs.setTabText(2, f"➕ الأعمال الإضافية ({totals['extra']})")

    def _update_more(self) -> None:
        totals = self._totals()
        for kind, rows in (("projects", self.projects), ("payments", self.payments), ("extra", self.extra)):
            total = totals[kind]
            self.shown_labels[kind].setText(f"يُعرض {len(rows)} من {total}" if total else "")
            self.more_buttons[kind].setVisible(len(rows) < total)

    def _fetch(self, kind: str, customer_id: int) -> list[dict]:
        fetch = {"projects": self.service.by_project, "payments": self.service.payments,
                 "extra": self.service.extra_works}[kind]
        return fetch(customer_id, self.limits[kind])

    def _table(self, kind: str) -> DataTable:
        return {"projects": self.projects_table, "payments": self.payments_table, "extra": self.extra_table}[kind]

    def show_more(self, kind: str) -> None:
        """«عرض المزيد»: يزيد صفوف التبويب 5 (من القاعدة، فلا يُحمَّل إلا ما يُعرض)."""
        if self.current_id is None:
            return
        self.limits[kind] += self.MORE_STEP
        try:
            rows = self._fetch(kind, int(self.current_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, self.ACCOUNT_ERROR, exc)
            return
        setattr(self, kind, rows)
        self._table(kind).set_rows(rows)
        self._update_more()

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.customer_name, self.id_number, self.license_no, self.phone, self.email, self.address]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_customers()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_customers()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_customer(int(record_id))

    def fill_form(self, record: dict) -> None:
        self.number.setText(str(record.get("id") or ""))
        self.customer_name.setText(record.get(self.NAME_KEY) or "")
        self.id_number.setText(record.get("id_number") or "")
        self.license_no.setText(record.get("license_no") or "")
        self.phone.setText(record.get("phone_text") or "")
        self.email.setText(record.get("email") or "")
        self.address.setPlainText(record.get("address") or "")
        self._set_name_warning("")
        self.load_account(record)

    def clear_form(self) -> None:
        for field in (self.number, self.customer_name, self.id_number, self.license_no, self.phone, self.email):
            field.clear()
        self.address.clear()
        self._set_name_warning("")
        self.load_account(None)

    def collect(self) -> dict:
        return {self.NAME_KEY: self.customer_name.text(), "id_number": self.id_number.text(),
                "license_no": self.license_no.text(), "phone": self.phone.text(), "email": self.email.text(),
                "address": self.address.toPlainText()}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            return self.service.create_customer(payload)
        self.service.update_customer(int(record_id), payload, expected_version=self.current_version)
        return int(record_id)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_customer(int(record_id), expected_version=self.current_version)

    def set_mode(self, mode: str) -> None:
        super().set_mode(mode)
        editing = mode in ("new", "edit")
        self.number.setPlaceholderText("تلقائي" if mode == "new" else "")
        self.phone.setPlaceholderText("أرقام فقط" if editing else "")
        self.email.setPlaceholderText("name@example.com" if editing else "")
        if editing:
            self.customer_name.setFocus()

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
            taken = self.service.name_taken(self.customer_name.text(), self.current_id)
        except Exception:  # noqa: BLE001 — التحقّق الفوري لا يوقف الكتابة (والحفظ يتحقّق مرّة أخرى)
            taken = False
        self._set_name_warning(f"⚠ {self.NAME_TAKEN_TEXT}" if taken else "")

    def _set_name_warning(self, text: str) -> None:
        self.name_warning.setText(text)
        self.name_warning.setVisible(bool(text))

    # ---- الحساب -----------------------------------------------------------------
    def load_account(self, record: dict | None) -> None:
        if not record or record.get("id") is None:
            self.account = {}
            self.projects, self.payments, self.extra = [], [], []
            for card in (self.cost_card, self.extra_card, self.paid_card, self.balance_card):
                card.set("0.00", "")
            self.summary_table.set_rows([])
            self.summary_note.clear()
        else:
            customer_id = int(record["id"])
            self.limits = dict(self.INITIAL_ROWS)          # كلّ عميل يُفتح بالعدد الأوّل (5 / 15 / 15)
            try:
                account = self.service.account_summary(customer_id)
                projects = self._fetch("projects", customer_id)
                payments = self._fetch("payments", customer_id)
                extra = self._fetch("extra", customer_id)
                breakdown = self.service.account_breakdown(customer_id)
            except Exception as exc:  # noqa: BLE001
                messages.show_error(self, "تعذّر تحميل حساب العميل", exc)
                return
            self.account, self.projects, self.payments, self.extra = account, projects, payments, extra
            self.cost_card.set(fmt_money(account["cost"]), f"{account['projects_count']} مشروع")
            self.extra_card.set(fmt_money(account["extra"]), f"{account['extra_count']} عمل إضافي")
            self.paid_card.set(fmt_money(account["paid"]), f"{account['payments_count']} دفعة")
            self.balance_card.set(fmt_money(account["balance"]), "التكلفة + الإضافي − المدفوعات")
            self.summary_table.set_rows(breakdown)
            self.summary_note.setText(
                f"تكلفة المشاريع {fmt_money(account['cost'])} + الأعمال الإضافية {fmt_money(account['extra'])} "
                f"− المدفوعات {fmt_money(account['paid'])} = الرصيد {fmt_money(account['balance'])}")
        for kind in ("projects", "payments", "extra"):
            self._table(kind).set_rows(getattr(self, kind))
        self._set_tab_titles()
        self._update_more()

    def show_statement(self, project: dict | None = None) -> None:
        """كشف حساب العميل كلّه، أو كشف مشروع واحد (النقر المزدوج في «مشاريع العميل»)."""
        if self.current_id is None:
            return
        project_id = None if project is None else int(project.get("project_id") or 0)
        try:
            rows = self.service.statement(int(self.current_id), project_id)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف الحساب", exc)
            return
        debit = sum(r["debit"] for r in rows)
        credit = sum(r["credit"] for r in rows)
        footer = (f"عدد الحركات: {len(rows)}   ·   مدين (تكلفة وإضافي): {fmt_money(debit)}   ·   "
                  f"دائن (مدفوعات): {fmt_money(credit)}   ·   الرصيد: {fmt_money(debit - credit)}")
        name = (self.current_record or {}).get("customer_name", "")
        title = f"كشف حساب العميل — {name}"
        if project is not None:
            title += f" — {project.get('project_name') or ''}"
        self.statement_dialog = TableDialog(title, STATEMENT_COLUMNS, rows, footer, self, size=(1250, 680))
        self.statement_dialog.table.formatter = cell
        self.statement_dialog.table.set_rows(rows)
        wide_column(self.statement_dialog.table, 2)
        self.statement_dialog.exec()

    def show_project_statement(self) -> None:
        project = self.projects_table.current_row_data()
        if project:
            self.show_statement(project)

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
        if self.current_id is None and self.table.rows:          # بعد الحذف: العميل التالي (أو الأخير)
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:          # إلغاء «جديد» ← أوّل عميل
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
        dialog = LookupDialog(self.TITLE, self.COLUMNS, rows, cell, self)
        dialog.search.setPlaceholderText(self.LOOKUP_HINT)
        dialog.resize(1180, 680)                            # واسعة ومريحة (كما اعتمد المستخدم في الموردين)
        wide_column(dialog.table, 1)                         # اسم العميل يأخذ العرض الباقي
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
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "العملاء.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, self.TITLE, EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows)} عميلًا.")
        return True

    def print_html(self) -> str:
        """صفحة الطباعة: بيانات العميل، وحسابه، ومشاريعه، ومدفوعاته — كلّها لا ما يظهر في التبويبات فقط."""
        record = self.current_record or {}
        customer_id = int(record["id"])
        a = self.service.account_summary(customer_id)
        projects = self.service.by_project(customer_id)
        payments = self.service.payments(customer_id)
        extra = self.service.extra_works(customer_id)
        esc = lambda v: html.escape(str(v if v is not None else ""))  # noqa: E731
        fields = [("رقم العميل", record.get("id")), ("اسم العميل", record.get("customer_name")),
                  ("رقم الهوية", record.get("id_number")), ("الرخصة", record.get("license_no")),
                  ("الهاتف", record.get("phone_text")), ("الإيميل", record.get("email")),
                  ("العنوان", record.get("address"))]
        info_rows = "".join(f"<tr><th>{t}</th><td>{esc(v)}</td></tr>" for t, v in fields)
        prj_rows = "".join(
            f"<tr><td>{esc(r.get('project_no'))}</td><td>{esc(r['project_name'])}</td><td>{fmt_money(r['cost'])}</td>"
            f"<td>{fmt_money(r['extra'])}</td><td>{fmt_money(r['paid'])}</td><td>{fmt_money(r['balance'])}</td>"
            f"</tr>" for r in projects)
        pay_rows = "".join(
            f"<tr><td>{fmt_date(r['transaction_date'])}</td><td>{esc(r['cheque_no'])}</td>"
            f"<td>{fmt_money(r['amount'])}</td><td>{esc(r['project_name'])}</td><td>{esc(r['description'])}</td>"
            f"</tr>" for r in payments)
        ext_rows = "".join(
            f"<tr><td>{fmt_date(r['entry_date'])}</td><td>{fmt_money(r['amount'])}</td>"
            f"<td>{esc(r['project_name'])}</td><td>{esc(r['description'])}</td></tr>" for r in extra)
        table = '<table border="1" cellspacing="0" cellpadding="4" width="100%">'
        extra_part = (f"<h3 style='color:{GREEN}'>الأعمال الإضافية ({len(extra)})</h3>{table}<tr><th>التاريخ</th>"
                      f"<th>المبلغ</th><th>المشروع</th><th>البيان</th></tr>{ext_rows}</table>") if extra else ""
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{GREEN}">بيانات العميل</h2>
        {table}{info_rows}</table>
        <h3 style="color:{GREEN}">حساب العميل</h3>
        {table}
          <tr><th>تكلفة المشاريع</th><th>الأعمال الإضافية</th><th>إجمالي المدفوعات</th><th>الرصيد المتبقّي</th></tr>
          <tr><td>{fmt_money(a['cost'])}</td><td>{fmt_money(a['extra'])}</td><td>{fmt_money(a['paid'])}</td>
              <td>{fmt_money(a['balance'])}</td></tr></table>
        <h3 style="color:{GREEN}">مشاريع العميل ({len(projects)})</h3>
        {table}<tr><th>رقم المشروع</th><th>اسم المشروع</th><th>تكلفة المشروع</th><th>الأعمال الإضافية</th>
          <th>المدفوعات</th><th>الرصيد</th></tr>{prj_rows}</table>
        <h3 style="color:{GREEN}">المدفوعات ({len(payments)})</h3>
        {table}<tr><th>التاريخ</th><th>رقم الشيك</th><th>المبلغ</th><th>المشروع</th><th>البيان</th></tr>{pay_rows}</table>
        {extra_part}
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def print_customer(self) -> None:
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
        preview.setWindowTitle(f"معاينة الطباعة — {self.TITLE}")
        preview.paintRequested.connect(document.print_)
        preview.resize(1000, 760)
        preview.exec()
