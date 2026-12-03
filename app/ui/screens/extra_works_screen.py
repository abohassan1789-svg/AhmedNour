"""شاشة «الأعمال الإضافية للمشاريع» — بتصميم شاشة الموردين المعتمدة (الصورة ``design_review/extra_works/mockup.png``).

```
┌ ترويسة خضراء: ➕ الأعمال الإضافية للمشاريع ··················· المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][طباعة][خروج]  [الأول][السابق] 1 من N [التالي][الأخير] (عرض) │
├ بيانات العمل الإضافي ──────────────────────────────────────────────────────────┤
│ رقم · التاريخ* · اسم المشروع* [🔍] · اسم العميل (تلقائي من المشروع) · القيمة* · البيان │
├ حساب المشروع ─────────────────────────────────────────────────────────────────┤
│ [قيمة المشروع] [الأعمال الإضافية] [إجمالي المدفوعات] [الرصيد]  [كشف حساب المشروع] │
│ تبويبات: الأعمال الإضافية للمشروع · الأعمال الإضافية للعميل · مدفوعات المشروع       │
└───────────────────────────────────────────────────────────────────────────────┘
```

* الأكسس: النموذج ``FCUSADD`` على ``CustomerAdd``. وبقرار المستخدم (2026-12-02) «اسم المالك» صار **«اسم العميل»**،
  ويُملأ تلقائيًّا بعميل المشروع (كـ ``z2_AfterUpdate``) ولا يُكتب يدويًّا.
* ترث الترويسة وشريط الأزرار والتنقّل و«عرض المزيد» من شاشة العملاء (التصميم نفسه)، ويختلف المحتوى.
* «حساب المشروع» يتبع المشروع المختار (وفي «جديد/تعديل» يتحدّث فور تغيير المشروع).
* **دون مرفقات** (المرحلة 8-ب). والجدول الخفيّ ``self.table`` يحمل الأعمال بالترتيب (للتنقّل) ولا يظهر.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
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
from app.services.errors import BusinessError
from app.services.extra_work_service import DESCRIPTION_MAX, ExtraWorkService
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen, align_form_right, export_rows_to_excel
from app.ui.common.data_table import DataTable, default_format
from app.ui.common.theme import BORDER_CARD, GREEN, GREEN_DARK, RED, TEXT, TEXT_MUTED
from app.ui.screens.customers_screen import BLUE, PURPLE, CustomersScreen
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_items_screen import MoveCard, last_column_fills
from app.ui.screens.suppliers_screen import TableDialog, fmt_date, fmt_money, wide_column

LOOKUP_COLUMNS = [("id", "الرقم"), ("entry_date", "التاريخ"), ("project_name", "المشروع"),
                  ("customer_name", "العميل"), ("amount", "القيمة"), ("description", "البيان")]
WORK_COLUMNS = [("entry_date", "التاريخ"), ("id", "الرقم"), ("amount", "القيمة"), ("description", "البيان")]
CUSTOMER_WORK_COLUMNS = [("entry_date", "التاريخ"), ("id", "الرقم"), ("project_name", "المشروع"),
                         ("amount", "القيمة"), ("description", "البيان")]
PAYMENT_COLUMNS = [("transaction_date", "التاريخ"), ("cheque_no", "رقم الشيك"), ("amount", "المبلغ"),
                   ("description", "البيان")]
STATEMENT_COLUMNS = [("entry_date", "التاريخ"), ("text", "البيان"), ("debit", "مدين"), ("credit", "دائن"),
                     ("balance", "الرصيد")]
EXPORT_COLUMNS = [("id", "الرقم"), ("entry_date", "التاريخ"), ("project_no", "رقم المشروع"),
                  ("project_name", "المشروع"), ("customer_name", "العميل"), ("amount", "القيمة"),
                  ("description", "البيان")]
MONEY_KEYS = {"amount", "debit", "credit", "balance"}
DATE_KEYS = {"entry_date", "transaction_date"}
# تحميل جزئي للتبويبات: آخر 15 في كلّ تبويب، وكلّ ضغطة «عرض المزيد» تزيد 5.
INITIAL_ROWS = {"works": 15, "customer": 15, "payments": 15}
MORE_STEP = 5
CUSTOMER_HINT = "تلقائي من المشروع"


def cell(key: str, value: Any, row: dict) -> str:
    """تنسيق خلايا الشاشة: المبالغ بفواصل ومنزلتين، والتواريخ يوم/شهر/سنة."""
    if key in MONEY_KEYS:
        return "" if value is None else fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value) if value is not None else ""
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    return default_format(key, value, row)


class ExtraWorksScreen(CustomersScreen):
    MODULE = "proj"
    TARGET = "extra_works"
    ATTACH_ENTITY = "biz.project_extra_works"           # المرفقات (المرحلة 8-ب)
    TITLE = "الأعمال الإضافية للمشاريع"
    ICON = "➕"
    FORM_TITLE = "بيانات العمل الإضافي"
    COLUMNS = LOOKUP_COLUMNS
    INITIAL_ROWS = INITIAL_ROWS
    MORE_STEP = MORE_STEP

    def __init__(self, service: ExtraWorkService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or ExtraWorkService()
        self.works: list[dict] = []
        self.customer: list[dict] = []
        self.payments: list[dict] = []
        self.account: dict[str, Any] = {}
        self.limits = dict(self.INITIAL_ROWS)
        self.projects_by_id: dict[int, dict] = {}
        self._filling = False
        BaseScreen.__init__(self, parent)
        self.setMinimumSize(1100, 680)
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل سجلّ
            self.load(self.table.rows[0]["id"])

    # ---- البناء ------------------------------------------------------------
    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.print_button = self._button("طباعة", "print", self.print_work)
        self.print_button.setVisible(self.has_action("print"))

    def build_form(self, box: QGroupBox) -> None:
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 10, 16, 8)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.number = QLineEdit()
        self.number.setReadOnly(True)
        self.number.setFocusPolicy(Qt.NoFocus)
        self.entry_date = NullableDateEdit()
        self.project = QComboBox()
        self.project.setMinimumContentsLength(24)
        self.project.currentIndexChanged.connect(self._on_project_changed)
        self.project_lookup = QPushButton("🔍")
        self.project_lookup.setFixedSize(36, 34)
        self.project_lookup.setCursor(Qt.PointingHandCursor)
        self.project_lookup.setToolTip("بحث عن مشروع")
        self.project_lookup.setStyleSheet(
            f"QPushButton {{ background:{GREEN}; color:#FFFFFF; border:none; border-radius:6px; }}"
            f"QPushButton:hover {{ background:{GREEN_DARK}; }} QPushButton:disabled {{ background:#E2E8F0; }}")
        self.project_lookup.clicked.connect(self.open_project_lookup)
        self.customer_name = QLineEdit()                 # «اسم العميل» — تلقائي من المشروع (للعرض)
        self.customer_name.setReadOnly(True)
        self.customer_name.setFocusPolicy(Qt.NoFocus)
        self.customer_name.setPlaceholderText(CUSTOMER_HINT)
        self.customer_name.setToolTip(CUSTOMER_HINT)
        self.customer_name.setStyleSheet("QLineEdit { background:#EEF2F6; }")
        self.amount = QLineEdit()
        self.amount.setMaxLength(20)
        self.description = QPlainTextEdit()
        self.description.setFixedHeight(58)
        self.description.setToolTip(f"حتى {DESCRIPTION_MAX} حرفًا")

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"{text} <span style='color:{RED}'>*</span>" if required else text)
            widget.setAlignment(RIGHT)
            widget.setMinimumWidth(150)
            return widget

        project_cell = QHBoxLayout()
        project_cell.setSpacing(6)
        project_cell.addWidget(self.project, 1)
        project_cell.addWidget(self.project_lookup)
        grid.addWidget(label("رقم"), 0, 0)
        grid.addWidget(self.number, 0, 1)
        grid.addWidget(label("التاريخ", True), 0, 2)
        grid.addWidget(self.entry_date, 0, 3)
        grid.addWidget(label("اسم المشروع", True), 1, 0)
        grid.addLayout(project_cell, 1, 1)
        grid.addWidget(label("اسم العميل"), 1, 2)
        grid.addWidget(self.customer_name, 1, 3)
        grid.addWidget(label("قيمة العمل الإضافي", True), 2, 0)
        grid.addWidget(self.amount, 2, 1)
        grid.addWidget(label("البيان"), 3, 0, Qt.AlignTop)
        grid.addWidget(self.description, 3, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self._load_projects()

    def _build_account_box(self) -> QGroupBox:
        box = QGroupBox("حساب المشروع")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.value_card = MoveCard("قيمة المشروع", TEXT)
        self.extra_card = MoveCard("الأعمال الإضافية", PURPLE)
        self.paid_card = MoveCard("إجمالي المدفوعات", BLUE)
        self.balance_card = MoveCard("الرصيد المتبقّي", RED, "#FEF2F2", "#FECACA")
        for card in (self.value_card, self.extra_card, self.paid_card, self.balance_card):
            cards.addWidget(card, 1)
        self.statement_button = QPushButton("📄 كشف حساب المشروع")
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
        self.works_table = DataTable(WORK_COLUMNS, formatter=cell)
        self.works_table.doubleClicked.connect(lambda _i: self._open_row(self.works_table))
        self.works_table.setToolTip("نقر مزدوج = عرض العمل الإضافي")
        last_column_fills(self.works_table)
        self.customer_table = DataTable(CUSTOMER_WORK_COLUMNS, formatter=cell)
        self.customer_table.doubleClicked.connect(lambda _i: self._open_row(self.customer_table))
        self.customer_table.setToolTip("نقر مزدوج = عرض العمل الإضافي")
        last_column_fills(self.customer_table)
        self.payments_table = DataTable(PAYMENT_COLUMNS, formatter=cell)
        last_column_fills(self.payments_table)
        self.shown_labels: dict[str, QLabel] = {}
        self.more_buttons: dict[str, QPushButton] = {}
        for kind, table in (("works", self.works_table), ("customer", self.customer_table),
                            ("payments", self.payments_table)):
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

    # ---- المشاريع ---------------------------------------------------------------
    def _load_projects(self) -> None:
        try:
            projects = self.service.projects()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل المشاريع", exc)
            projects = []
        self.projects_by_id = {int(p["id"]): p for p in projects}
        selected = self.project.currentData()
        self.project.blockSignals(True)
        self.project.clear()
        self.project.addItem("— اختر المشروع —", None)
        for p in projects:
            self.project.addItem(self._project_text(p), int(p["id"]))
        index = self.project.findData(selected) if selected is not None else 0
        self.project.setCurrentIndex(max(index, 0))
        self.project.blockSignals(False)

    @staticmethod
    def _project_text(project: dict) -> str:
        return project.get("project_full_name") or f"{project.get('project_no')} - {project.get('project_name') or ''}"

    def _select_project(self, project_id: Any, label: str = "") -> None:
        self.project.blockSignals(True)
        index = self.project.findData(int(project_id)) if project_id else 0
        if index < 0 and project_id:                       # مرجع غير موجود (منقول من الأكسس)
            self.project.addItem(label or f"مشروع رقم {project_id} (غير موجود)", int(project_id))
            index = self.project.count() - 1
        self.project.setCurrentIndex(max(index, 0))
        self.project.blockSignals(False)

    def _on_project_changed(self) -> None:
        """تغيير المشروع في «جديد/تعديل»: العميل = عميل المشروع، و«حساب المشروع» يتبعه فورًا."""
        if self._filling or self.mode not in ("new", "edit"):
            return
        project = self.projects_by_id.get(self.project.currentData())
        self.customer_name.setText((project or {}).get("customer_name") or "")
        self.load_account(self.project.currentData())

    def open_project_lookup(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        from app.ui.dialogs.lookup_dialog import LookupDialog

        rows = list(self.projects_by_id.values())
        dialog = LookupDialog("المشاريع", [("project_no", "رقم المشروع"), ("project_name", "اسم المشروع"),
                                           ("customer_name", "العميل")], rows, cell, self)
        dialog.search.setPlaceholderText("🔍 ابحث برقم المشروع أو اسمه أو العميل…")
        dialog.resize(1180, 680)
        wide_column(dialog.table, 1)
        if self.project.currentData():
            dialog.table.select_id(self.project.currentData())
        self.project_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            self.project.setCurrentIndex(max(self.project.findData(int(dialog.selected_id)), 0))

    # ---- التبويبات ---------------------------------------------------------------
    def _totals(self) -> dict[str, int]:
        a = self.account or {}
        return {"works": int(a.get("extra_count") or 0), "customer": int(a.get("customer_extra_count") or 0),
                "payments": int(a.get("payments_count") or 0)}

    def _set_tab_titles(self) -> None:
        totals = self._totals()
        self.tabs.setTabText(0, f"➕ الأعمال الإضافية للمشروع ({totals['works']})")
        self.tabs.setTabText(1, f"👥 الأعمال الإضافية للعميل ({totals['customer']})")
        self.tabs.setTabText(2, f"💵 مدفوعات المشروع ({totals['payments']})")

    def _update_more(self) -> None:
        totals = self._totals()
        for kind in ("works", "customer", "payments"):
            rows, total = getattr(self, kind), totals[kind]
            text = f"يُعرض {len(rows)} من {total}" if total else ""
            if kind == "works" and total:
                text += f"   ·   الإجمالي {fmt_money((self.account or {}).get('extra') or 0)}"
            self.shown_labels[kind].setText(text)
            self.more_buttons[kind].setVisible(len(rows) < total)

    def _account_project(self) -> int | None:
        return (self.account or {}).get("project_id")

    def _fetch(self, kind: str, _record_id: int | None = None) -> list[dict]:
        project_id = self._account_project()
        if not project_id:
            return []
        if kind == "works":
            return self.service.project_works(project_id, self.limits[kind])
        if kind == "customer":
            return self.service.customer_works(self.account.get("customer_id"), self.limits[kind])
        return self.service.project_payments(project_id, self.limits[kind])

    def _table(self, kind: str) -> DataTable:
        return {"works": self.works_table, "customer": self.customer_table, "payments": self.payments_table}[kind]

    def show_more(self, kind: str) -> None:
        if not self._account_project():
            return
        self.limits[kind] += self.MORE_STEP
        try:
            rows = self._fetch(kind)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل حساب المشروع", exc)
            return
        setattr(self, kind, rows)
        self._table(kind).set_rows(rows)
        self._update_more()

    def _open_row(self, table: DataTable) -> None:
        row = table.current_row_data()
        if row and self.mode == "view" and row.get("id") != self.current_id:
            self.load(row["id"])
            self.table.select_id(row["id"])

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.entry_date, self.project, self.project_lookup, self.amount, self.description]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_works()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_works()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_work(int(record_id))

    def fill_form(self, record: dict) -> None:
        self._filling = True
        try:
            self.number.setText(str(record.get("id") or ""))
            self.entry_date.set_value(record.get("entry_date"))
            self._select_project(record.get("project_id"), record.get("project_name") or "")
            self.customer_name.setText(record.get("customer_name") or "")
            self.amount.setText(fmt_money(record.get("amount") or 0))
            self.description.setPlainText(record.get("description") or "")
        finally:
            self._filling = False
        self.load_account(record.get("project_id"))

    def clear_form(self) -> None:
        self._filling = True
        try:
            self.number.clear()
            self.entry_date.set_value(None)
            self._select_project(None)
            self.customer_name.clear()
            self.amount.clear()
            self.description.clear()
        finally:
            self._filling = False
        self.load_account(None)

    def new_record(self) -> None:
        super().new_record()
        if self.mode == "new":
            self.entry_date.set_value(dt.date.today())       # كـ ``Date()`` في الأكسس

    def collect(self) -> dict:
        return {"entry_date": self.entry_date.value(), "project_id": self.project.currentData(),
                "amount": self.amount.text(), "description": self.description.toPlainText()}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            return self.service.create_work(payload)
        self.service.update_work(int(record_id), payload, expected_version=self.current_version)
        return int(record_id)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_work(int(record_id), expected_version=self.current_version)

    def delete(self) -> None:
        """الحذف بتأكيد «هل تريد حذف العمل الإضافي؟» (رسالة الأكسس: «هل تريد حذف العملية»)."""
        if self.current_id is None or not self.can("delete"):
            return
        if not messages.ask_yes_no(self, "تأكيد الحذف", "هل تريد حذف العمل الإضافي؟" + self.attachments_delete_note()):
            return
        index = self._position()
        try:
            self.delete_record(self.current_id)
        except Exception as exc:  # noqa: BLE001
            self.report_error("تعذّر الحذف", exc)
            return
        self.show_empty()
        self.refresh_list()
        if self.table.rows:                                  # بعد الحذف: التالي (أو الأخير)
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def set_mode(self, mode: str) -> None:
        BaseScreen.set_mode(self, mode)
        editing = mode in ("new", "edit")
        self.number.setPlaceholderText("تلقائي" if mode == "new" else "")
        self.amount.setPlaceholderText("رقم أكبر من صفر" if editing else "")
        if editing and self.amount.text():                   # في التعديل: الرقم دون فواصل
            try:
                self.amount.setText(f"{float(self.amount.text().replace(',', '')):g}")
            except ValueError:
                pass
        if editing:
            self.project.setFocus()

    def refresh_screen(self) -> None:
        if self.mode == "view":
            self._load_projects()
        super().refresh_screen()

    def save(self) -> None:
        # تنبيه مبكّر قبل سؤال الحفظ (والخدمة تتحقّق مرّة أخرى داخل المعاملة).
        if self.mode in ("new", "edit"):
            try:
                self.service._clean(self.collect())
            except BusinessError as exc:
                messages.show_error(self, "تعذّر الحفظ", exc)
                return
        super().save()

    # ---- حساب المشروع -------------------------------------------------------------
    def load_account(self, project_id: Any) -> None:
        self.limits = dict(self.INITIAL_ROWS)
        try:
            account = self.service.project_account(int(project_id) if project_id else None)
            self.account = account
            works = self._fetch("works")
            customer = self._fetch("customer")
            payments = self._fetch("payments")
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل حساب المشروع", exc)
            return
        self.works, self.customer, self.payments = works, customer, payments
        if account.get("project_id"):
            self.value_card.set(fmt_money(account["value"]), self._project_text(account))
            self.extra_card.set(fmt_money(account["extra"]), f"{account['extra_count']} عمل إضافي")
            self.paid_card.set(fmt_money(account["paid"]), f"{account['payments_count']} دفعة")
            self.balance_card.set(fmt_money(account["balance"]), "القيمة + الإضافي − المدفوعات")
        else:
            for card in (self.value_card, self.extra_card, self.paid_card, self.balance_card):
                card.set("0.00", "")
        for kind in ("works", "customer", "payments"):
            self._table(kind).set_rows(getattr(self, kind))
        if self.current_id is not None:
            self.works_table.select_id(self.current_id)
        self._set_tab_titles()
        self._update_more()
        if hasattr(self, "statement_button"):
            self.update_extra_buttons()

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and self.current_id is not None and self.can("print"))
        self.statement_button.setEnabled(bool(self._account_project()))
        self._update_navigation()

    def show_statement(self, _project: dict | None = None) -> None:
        """كشف حساب المشروع المختار (UnionCus للمشروع) بالرصيد التراكمي."""
        project_id = self._account_project()
        if not project_id:
            return
        try:
            rows = self.service.project_statement(int(project_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف حساب المشروع", exc)
            return
        debit = sum(r["debit"] for r in rows)
        credit = sum(r["credit"] for r in rows)
        footer = (f"عدد الحركات: {len(rows)}   ·   مدين (قيمة وإضافي): {fmt_money(debit)}   ·   "
                  f"دائن (مدفوعات): {fmt_money(credit)}   ·   الرصيد: {fmt_money(debit - credit)}")
        title = f"كشف حساب المشروع — {self._project_text(self.account)}"
        self.statement_dialog = TableDialog(title, STATEMENT_COLUMNS, rows, footer, self, size=(1150, 680))
        self.statement_dialog.table.formatter = cell
        self.statement_dialog.table.set_rows(rows)
        wide_column(self.statement_dialog.table, 1)
        self.statement_dialog.exec()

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
        dialog.search.setPlaceholderText("🔍 ابحث بالرقم أو التاريخ أو المشروع أو العميل أو القيمة أو البيان…")
        dialog.resize(1180, 680)
        wide_column(dialog.table, 5)                          # البيان يأخذ العرض الباقي
        dialog.search.textChanged.connect(lambda _t: wide_column(dialog.table, 5))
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
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "الأعمال الإضافية.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, self.TITLE, EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows)} عملًا إضافيًّا.")
        return True

    def print_html(self) -> str:
        """صفحة الطباعة: بيانات العمل الإضافي، وحساب مشروعه، وكلّ أعماله الإضافية."""
        record = self.current_record or {}
        a = self.service.project_account(record.get("project_id"))
        works = self.service.project_works(int(record["project_id"])) if record.get("project_id") else []
        esc = lambda v: html.escape(str(v if v is not None else ""))  # noqa: E731
        fields = [("الرقم", record.get("id")), ("التاريخ", fmt_date(record.get("entry_date"))),
                  ("اسم المشروع", record.get("project_name")), ("اسم العميل", record.get("customer_name")),
                  ("قيمة العمل الإضافي", fmt_money(record.get("amount") or 0)), ("البيان", record.get("description"))]
        info_rows = "".join(f"<tr><th>{t}</th><td>{esc(v)}</td></tr>" for t, v in fields)
        work_rows = "".join(
            f"<tr><td>{fmt_date(r['entry_date'])}</td><td>{esc(r['id'])}</td><td>{fmt_money(r['amount'])}</td>"
            f"<td>{esc(r['description'])}</td></tr>" for r in works)
        table = '<table border="1" cellspacing="0" cellpadding="4" width="100%">'
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{GREEN}">بيانات العمل الإضافي</h2>
        {table}{info_rows}</table>
        <h3 style="color:{GREEN}">حساب المشروع</h3>
        {table}
          <tr><th>قيمة المشروع</th><th>الأعمال الإضافية</th><th>إجمالي المدفوعات</th><th>الرصيد المتبقّي</th></tr>
          <tr><td>{fmt_money(a['value'])}</td><td>{fmt_money(a['extra'])}</td><td>{fmt_money(a['paid'])}</td>
              <td>{fmt_money(a['balance'])}</td></tr></table>
        <h3 style="color:{GREEN}">الأعمال الإضافية للمشروع ({len(works)})</h3>
        {table}<tr><th>التاريخ</th><th>الرقم</th><th>القيمة</th><th>البيان</th></tr>{work_rows}</table>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def print_work(self) -> None:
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
        preview.setWindowTitle("معاينة الطباعة — الأعمال الإضافية")
        preview.paintRequested.connect(document.print_)
        preview.resize(1000, 760)
        preview.exec()
