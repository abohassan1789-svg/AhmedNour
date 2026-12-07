"""شاشة «المقاولين» (تكويد المقاولين) — بتصميم شاشة العملاء المعتمدة نفسه، ويختلف المحتوى فقط
(قرار المستخدم 2026-12-02؛ الصورة المعتمدة ``design_review/contractors/mockup.png``).

```
┌ ترويسة خضراء: 👷 المقاولين ································ المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][طباعة][خروج]  [الأول][السابق] 3 من 51 [التالي][الأخير] (عرض) │
├ بيانات المقاول ───────────────────────────────────────────────────────────┤
│ رقم · اسم المقاول* · رقم الهوية · الرخصة · الهاتف · الإيميل · العنوان       │
├ حساب المقاول ─────────────────────────────────────────────────────────────┤
│ [إجمالي حساب المقاول] [المدفوع نقدًا] [مدفوعات البنك] [الرصيد]  [كشف الحساب] │
│ تبويبات: عقود المقاول · المدفوعات · حسب المشروع · ملخّص الحساب             │
└──────────────────────────────────────────────────────────────────────────┘
```

* الأكسس: النموذج ``Fagent`` على ``TbAgent`` (زرّ «المقاولين» في Main) — حقول العملاء نفسها، فترث الشاشة
  شاشة العملاء كلّها (الترويسة، والأزرار، والحقول، والتحقّق الفوري، والتنقّل، و«عرض المزيد»، والبحث F1).
* الحساب = «كشف حساب مقاول» (``HissapAgent``) في الأكسس حرفيًّا (``ContractorService``).
* **فتح مقاول = 5 استعلامات** (المقاول، وحسابه كلّه، وثلاثة تبويبات بـ ``LIMIT``) — للعمل عبر الشبكة.
* **دون مرفقات** (المرحلة 8-ب). والجدول الخفيّ ``self.table`` يحمل المقاولين بالترتيب (للتنقّل) ولا يظهر.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.contractor_service import NAME_EXISTS, ContractorService
from app.ui.common import messages
from app.ui.common.base_screen import BaseScreen, export_rows_to_excel
from app.ui.common.data_table import DataTable, default_format
from app.ui.common.theme import BORDER_CARD, GREEN, RED, TEXT, TEXT_MUTED, toolbar_button_style
from app.ui.screens.customers_screen import BLUE, PURPLE, CustomersScreen
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_items_screen import MoveCard, last_column_fills
from app.ui.screens.suppliers_screen import TableDialog, fmt_date, fmt_money, stretch_columns, wide_column

LOOKUP_COLUMNS = [("id", "رقم المقاول"), ("contractor_name", "اسم المقاول"), ("id_number", "رقم الهوية"),
                  ("phone_text", "الهاتف")]
INVOICE_COLUMNS = [("id", "رقم الحركة"), ("invoice_date", "التاريخ"), ("payment_type", "نوع الدفع"),
                   ("projects", "المشروع"), ("lines_count", "البنود"), ("lines_total", "القيمة"),
                   ("amount_paid", "المدفوع نقدًا")]
PAYMENT_COLUMNS = [("entry_date", "التاريخ"), ("kind_name", "النوع"), ("cheque_no", "رقم الشيك / العقد"),
                   ("amount", "المبلغ"), ("project_name", "المشروع"), ("description", "البيان")]
PROJECT_COLUMNS = [("project_no", "رقم المشروع"), ("project_name", "اسم المشروع"), ("debit", "الأعمال (مدين)"),
                   ("credit", "المدفوع (دائن)"), ("balance", "الرصيد"), ("last_date", "آخر حركة")]
SUMMARY_COLUMNS = [("title", "البيان"), ("count_text", "العدد"), ("debit", "مدين"), ("credit", "دائن"),
                   ("last_date", "آخر حركة")]
LINE_COLUMNS = [("item_name", "البند"), ("quantity", "الكمية"), ("price", "السعر"), ("total", "الإجمالي"),
                ("project_name", "المشروع"), ("customer_name", "العميل"), ("unit_name", "الوحدة")]
# أعمدة تقرير «كشف حساب مقاول» (RepAgent) نفسها، ومعها الرصيد التراكمي.
STATEMENT_COLUMNS = [("ref_id", "رقم الحركة"), ("entry_date", "التاريخ"), ("type_name", "نوع الحركة"),
                     ("project_name", "اسم المشروع"), ("customer_name", "اسم العميل"), ("text", "البيان"),
                     ("unit_name", "الوحدة"), ("quantity", "الكمية"), ("price", "السعر"), ("debit", "القيمة"),
                     ("credit", "التحصيلات"), ("balance", "الرصيد")]
EXPORT_COLUMNS = [("id", "رقم المقاول"), ("contractor_name", "اسم المقاول"), ("id_number", "رقم الهوية"),
                  ("license_no", "الرخصة"), ("phone_text", "الهاتف"), ("email", "الإيميل"), ("address", "العنوان"),
                  ("invoices_count", "عدد العقود"), ("debit", "إجمالي حساب المقاول"),
                  ("cash_paid", "المدفوع نقدًا"), ("bank_paid", "مدفوعات البنك"), ("balance", "الرصيد")]
MONEY_KEYS = {"lines_total", "amount_paid", "amount", "debit", "credit", "balance", "price", "total", "cash_paid",
              "bank_paid"}
DATE_KEYS = {"invoice_date", "entry_date", "last_date"}
KINDS = ("invoices", "payments", "projects")
# تحميل جزئي للتبويبات: آخر 15 عقدًا، وآخر 15 دفعة، وآخر 5 مشاريع؛ وكلّ ضغطة «عرض المزيد» تزيد 5.
INITIAL_ROWS = {"invoices": 15, "payments": 15, "projects": 5}
MORE_STEP = 5
ALL_PROJECTS = "كلّ المشاريع"


def cell(key: str, value: Any, row: dict) -> str:
    """تنسيق خلايا الشاشة: المبالغ بفواصل ومنزلتين، والتواريخ يوم/شهر/سنة، و«—» للفارغ في المدفوع والسعر."""
    if key == "amount_paid" and not value:
        return "—"
    if key in MONEY_KEYS:
        return "" if value is None else fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value) if value is not None else ""
    if key == "quantity":
        return "" if value is None else (f"{value:g}" if isinstance(value, float) else str(value))
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    if key == "invoices_count":
        return value
    return default_format(key, value, row)


class StatementDialog(TableDialog):
    """كشف حساب المقاول بتصفية التقرير: المشروع، ومن تاريخ، وإلى تاريخ (كعوامل البحث في «كشف حساب مقاول»)."""

    def __init__(self, screen: "ContractorsScreen", title: str, projects: list[dict],
                 project_id: int | None = None, loader=None,  # noqa: ANN001
                 debit_label: str = "إجمالي حساب المقاول") -> None:
        super().__init__(title, STATEMENT_COLUMNS, [], "", screen, size=(1360, 700))
        self.screen = screen
        self.debit_label = debit_label             # «إجمالى حساب المقاولين» / «إجمالى حساب العمال» في التقرير
        # مصدر الحركات (المشروع، من تاريخ، إلى تاريخ)؛ افتراضيًّا مقاول الشاشة المعروض.
        self.loader = loader or (lambda project_id, date_from, date_to: screen.service.statement(
            int(screen.current_id), project_id, date_from, date_to))
        self.table.formatter = cell
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.project = QComboBox()
        self.project.setMinimumContentsLength(26)
        self.project.addItem(ALL_PROJECTS, None)
        for p in projects:
            self.project.addItem(p["project_name"] if p.get("project_no") is None
                                 else f"{p['project_no']} - {p['project_name']}", int(p["project_id"]))
        if project_id is not None:
            self.project.setCurrentIndex(max(0, self.project.findData(int(project_id))))
        self.date_from = NullableDateEdit(today=True)          # افتراضيًّا اليوم
        self.date_to = NullableDateEdit(today=True)
        show = QPushButton("عرض")
        show.setStyleSheet(toolbar_button_style("new"))
        show.clicked.connect(self.reload)
        clear = QPushButton("مسح التصفية")
        clear.setStyleSheet(toolbar_button_style("cancel"))
        clear.clicked.connect(self.clear_filters)
        for widget in (QLabel("اسم المشروع:"), self.project, QLabel("من تاريخ:"), self.date_from,
                       QLabel("إلى تاريخ:"), self.date_to, show, clear):
            bar.addWidget(widget)
        bar.addStretch(1)
        self.layout().insertLayout(1, bar)
        self.reload()

    def clear_filters(self) -> None:
        self.project.setCurrentIndex(0)
        self.date_from.set_today()                   # «تفريغ» يُعيد التاريخ الافتراضي: اليوم
        self.date_to.set_today()
        self.reload()

    def reload(self) -> None:
        try:
            rows = self.loader(self.project.currentData(), self.date_from.value(), self.date_to.value())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف الحساب", exc)
            return
        self.table.set_rows(rows)
        wide_column(self.table, 5)
        # اثنا عشر عمودًا: حدّ أدنى أصغر حتى يظهر عمود الرصيد دون تمرير أفقي.
        self.table.horizontalHeader().setMinimumSectionSize(64)
        debit = sum(r["debit"] for r in rows)
        credit = sum(r["credit"] for r in rows)
        # ملخّص الحساب كما في التقرير: إجمالى حساب المقاولين · إجمالى التحصيلات · المتبقى.
        self.footer.setText(f"عدد الحركات: {len(rows)}   ·   {self.debit_label}: {fmt_money(debit)}   ·   "
                            f"إجمالي التحصيلات: {fmt_money(credit)}   ·   المتبقّي: {fmt_money(debit - credit)}")


class ContractorsScreen(CustomersScreen):
    MODULE = "con"
    TARGET = "contractors"
    ATTACH_ENTITY = "biz.contractors"           # المرفقات (المرحلة 8-ب)
    TITLE = "المقاولين"
    ICON = "👷"
    FORM_TITLE = "بيانات المقاول"
    COLUMNS = LOOKUP_COLUMNS
    INITIAL_ROWS = INITIAL_ROWS
    MORE_STEP = MORE_STEP
    NAME_LABEL = "اسم المقاول"
    NAME_KEY = "contractor_name"
    NAME_TAKEN_TEXT = NAME_EXISTS.rstrip(".")
    LOOKUP_HINT = "🔍 ابحث برقم المقاول أو اسم المقاول أو رقم الهوية أو الهاتف…"
    ACCOUNT_ERROR = "تعذّر تحميل حساب المقاول"
    INVOICE_COLUMNS = INVOICE_COLUMNS
    PAYMENT_COLUMNS = PAYMENT_COLUMNS
    EXPORT_COLUMNS = EXPORT_COLUMNS
    # نصوص إطار الحساب ونوافذه والطباعة والتصدير — يغيّرها صنف العمّال (``WorkersScreen``) ويبقى السلوك واحدًا.
    TEXTS = {
        "account": "حساب المقاول", "debit_card": "إجمالي حساب المقاول", "cash_card": "المدفوع نقدًا مع الفواتير",
        "bank_card": "مدفوعات البنك", "invoices_tab": "🧾 عقود المقاول", "payments_tab": "💵 المدفوعات",
        "projects_tab": "🏗 حسب المشروع", "invoice_tip": "نقر مزدوج = بنود العقد",
        "project_tip": "نقر مزدوج = كشف حساب المقاول في هذا المشروع",
        "note": "إجمالي حساب المقاول {debit} − المدفوع نقدًا {cash} − مدفوعات البنك {bank} = المتبقّي {balance}",
        "statement": "كشف حساب مقاول — {name}", "lines_error": "بنود العقد",
        "invoice_total": "إجمالي العقد", "invoice_title": "عقد رقم {id}",
        "export_file": "المقاولين.xlsx", "exported": "صُدِّر {n} مقاولًا.",
        "print_info": "بيانات المقاول", "print_number": "رقم المقاول", "print_cash": "المدفوع نقدًا",
        "print_ref": "رقم الشيك / العقد", "print_invoices": "عقود المقاول", "print_payments": "المدفوعات",
    }

    def __init__(self, service: ContractorService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or ContractorService()
        self.invoices: list[dict] = []
        self.payments: list[dict] = []
        self.projects: list[dict] = []
        self.account: dict[str, Any] = {}
        self.limits = dict(self.INITIAL_ROWS)
        BaseScreen.__init__(self, parent)
        self.contractor_name = self.customer_name          # الحقل نفسه من شاشة العملاء باسمه هنا
        self.setMinimumSize(1100, 680)
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل مقاول
            self.load(self.table.rows[0]["id"])

    # ---- البناء ------------------------------------------------------------
    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.print_button = self._button("طباعة", "print", self.print_customer)
        self.print_button.setVisible(self.has_action("print"))

    def _build_account_box(self) -> QGroupBox:
        t = self.TEXTS
        box = QGroupBox(t["account"])
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.debit_card = MoveCard(t["debit_card"], TEXT)
        self.cash_card = MoveCard(t["cash_card"], PURPLE)
        self.bank_card = MoveCard(t["bank_card"], BLUE)
        self.balance_card = MoveCard("الرصيد المتبقّي", RED, "#FEF2F2", "#FECACA")
        for card in (self.debit_card, self.cash_card, self.bank_card, self.balance_card):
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
        self.invoices_table = DataTable(self.INVOICE_COLUMNS, formatter=cell)
        self.invoices_table.doubleClicked.connect(lambda _i: self.show_invoice_lines())
        self.invoices_table.setToolTip(t["invoice_tip"])
        wide_column(self.invoices_table, 3)
        self.payments_table = DataTable(self.PAYMENT_COLUMNS, formatter=cell)
        last_column_fills(self.payments_table)
        self.projects_table = DataTable(PROJECT_COLUMNS, formatter=cell)
        self.projects_table.doubleClicked.connect(lambda _i: self.show_project_statement())
        self.projects_table.setToolTip(t["project_tip"])
        wide_column(self.projects_table, 1)
        self.shown_labels: dict[str, QLabel] = {}
        self.more_buttons: dict[str, QPushButton] = {}
        for kind in KINDS:
            page = QWidget()
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 4)
            page_layout.setSpacing(4)
            page_layout.addWidget(self._table(kind), 1)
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
        """العدد الكلّي في كلّ تبويب (من حساب المقاول، لا من الصفوف المعروضة)."""
        a = self.account or {}
        return {"invoices": int(a.get("invoices_count") or 0), "payments": int(a.get("payments_count") or 0),
                "projects": int(a.get("groups_count") or 0)}

    def _set_tab_titles(self) -> None:
        totals = self._totals()
        self.tabs.setTabText(0, f"{self.TEXTS['invoices_tab']} ({totals['invoices']})")
        self.tabs.setTabText(1, f"{self.TEXTS['payments_tab']} ({totals['payments']})")
        self.tabs.setTabText(2, f"{self.TEXTS['projects_tab']} ({totals['projects']})")

    def _update_more(self) -> None:
        totals = self._totals()
        for kind in KINDS:
            rows, total = getattr(self, kind), totals[kind]
            self.shown_labels[kind].setText(f"يُعرض {len(rows)} من {total}" if total else "")
            self.more_buttons[kind].setVisible(len(rows) < total)

    def _fetch(self, kind: str, contractor_id: int) -> list[dict]:
        fetch = {"invoices": self.service.invoices, "payments": self.service.payments,
                 "projects": self.service.by_project}[kind]
        return fetch(contractor_id, self.limits[kind])

    def _table(self, kind: str) -> DataTable:
        return {"invoices": self.invoices_table, "payments": self.payments_table,
                "projects": self.projects_table}[kind]

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_contractors()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_contractors()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_contractor(int(record_id))

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            return self.service.create_contractor(payload)
        self.service.update_contractor(int(record_id), payload, expected_version=self.current_version)
        return int(record_id)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_contractor(int(record_id), expected_version=self.current_version)

    # ---- الحساب -----------------------------------------------------------------
    def load_account(self, record: dict | None) -> None:
        if not record or record.get("id") is None:
            self.account = {}
            self.invoices, self.payments, self.projects = [], [], []
            for card in (self.debit_card, self.cash_card, self.bank_card, self.balance_card):
                card.set("0.00", "")
            self.summary_table.set_rows([])
            self.summary_note.clear()
        else:
            contractor_id = int(record["id"])
            self.limits = dict(self.INITIAL_ROWS)          # كلّ مقاول يُفتح بالعدد الأوّل (15 / 15 / 5)
            try:
                account = self.service.account_summary(contractor_id)       # البطاقات والملخّص والأعداد معًا
                loaded = {kind: self._fetch(kind, contractor_id) for kind in KINDS}
            except Exception as exc:  # noqa: BLE001
                messages.show_error(self, self.ACCOUNT_ERROR, exc)
                return
            self.account = account
            self.invoices, self.payments, self.projects = (loaded[k] for k in KINDS)
            subs = self.card_subs(account)
            self.debit_card.set(fmt_money(account["debit"]), subs["debit"])
            self.cash_card.set(fmt_money(account["cash_paid"]), subs["cash"])
            self.bank_card.set(fmt_money(account["bank_paid"]), subs["bank"])
            self.balance_card.set(fmt_money(account["balance"]), "الحساب − النقدي − البنك")
            self.summary_table.set_rows([{**row, "count_text": self.breakdown_text(row)}
                                         for row in account["breakdown"]])
            self.summary_note.setText(self.TEXTS["note"].format(
                debit=fmt_money(account["debit"]), cash=fmt_money(account["cash_paid"]),
                bank=fmt_money(account["bank_paid"]), balance=fmt_money(account["balance"])))
        for kind in KINDS:
            self._table(kind).set_rows(getattr(self, kind))
        self._set_tab_titles()
        self._update_more()

    def card_subs(self, account: dict[str, Any]) -> dict[str, str]:
        """السطر الصغير تحت أرقام البطاقات (الأعداد)."""
        return {"debit": f"{account['invoices_count']} عقد · {account['lines_count']} بند",
                "cash": f"{account['cash_paid_count']} فاتورة نقدية", "bank": f"{account['bank_count']} شيك"}

    def breakdown_text(self, row: dict[str, Any]) -> str:
        """عمود «العدد» في ملخّص الحساب."""
        if row["id"] in ("credit_invoice", "cash_invoice"):
            return f"{row['count']} بند في {row['invoices']} عقد"
        if row["id"] == "cash_paid":
            return f"{row['count']} عقد نقدي"
        return f"{row['count']} شيك"

    def show_statement(self, project: dict | None = None) -> None:
        """كشف حساب المقاول كلّه، أو مشروع واحد (النقر المزدوج في «حسب المشروع»)، مع تصفية بالتاريخ."""
        if self.current_id is None:
            return
        try:
            projects = self.service.statement_projects(int(self.current_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف الحساب", exc)
            return
        name = (self.current_record or {}).get(self.NAME_KEY, "")
        project_id = None if project is None else int(project.get("project_id") or 0)
        self.statement_dialog = StatementDialog(self, self.TEXTS["statement"].format(name=name), projects,
                                                project_id, debit_label=self.TEXTS["debit_card"])
        self.statement_dialog.exec()

    def show_invoice_lines(self) -> None:
        invoice = self.invoices_table.current_row_data()
        if not invoice:
            return
        try:
            lines = self.service.invoice_lines(int(invoice["id"]))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, self.TEXTS["lines_error"], exc)
            return
        footer = (f"عدد البنود: {len(lines)}   ·   {self.TEXTS['invoice_total']}: {fmt_money(invoice['lines_total'])}"
                  + (f"   ·   المدفوع نقدًا: {fmt_money(invoice['amount_paid'])}" if invoice["amount_paid"] else ""))
        title = (f"{self.TEXTS['invoice_title'].format(id=invoice['id'])} — {fmt_date(invoice.get('invoice_date'))} — "
                 f"{invoice.get('payment_type') or ''}")
        self.lines_dialog = TableDialog(title, LINE_COLUMNS, lines, footer, self, size=(1150, 560))
        self.lines_dialog.table.formatter = cell
        self.lines_dialog.table.set_rows(lines)
        wide_column(self.lines_dialog.table, 0)
        self.lines_dialog.exec()

    # ---- التصدير والطباعة -------------------------------------------------------
    def export_excel(self) -> None:
        if not self.can("export"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", self.TEXTS["export_file"], "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, self.TITLE, self.EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", self.TEXTS["exported"].format(n=len(rows)))
        return True

    def print_html(self) -> str:
        """صفحة الطباعة: بيانات المقاول، وحسابه، وكلّ عقوده ومدفوعاته وحسابه حسب المشروع."""
        t = self.TEXTS
        record = self.current_record or {}
        contractor_id = int(record["id"])
        a = self.service.account_summary(contractor_id)
        invoices = self.service.invoices(contractor_id)
        payments = self.service.payments(contractor_id)
        projects = self.service.by_project(contractor_id)
        esc = lambda v: html.escape(str(v if v is not None else ""))  # noqa: E731
        fields = [(t["print_number"], record.get("id")), (self.NAME_LABEL, record.get(self.NAME_KEY)),
                  ("رقم الهوية", record.get("id_number")), ("الرخصة", record.get("license_no")),
                  ("الهاتف", record.get("phone_text")), ("الإيميل", record.get("email")),
                  ("العنوان", record.get("address"))]
        info_rows = "".join(f"<tr><th>{t}</th><td>{esc(v)}</td></tr>" for t, v in fields)
        inv_rows = "".join(
            f"<tr><td>{r['id']}</td><td>{fmt_date(r['invoice_date'])}</td><td>{esc(r['payment_type'])}</td>"
            f"<td>{esc(r['projects'])}</td><td>{r['lines_count']}</td><td>{fmt_money(r['lines_total'])}</td>"
            f"<td>{cell('amount_paid', r['amount_paid'], r)}</td></tr>" for r in invoices)
        pay_rows = "".join(
            f"<tr><td>{fmt_date(r['entry_date'])}</td><td>{esc(r['kind_name'])}</td><td>{esc(r['cheque_no'])}</td>"
            f"<td>{fmt_money(r['amount'])}</td><td>{esc(r['project_name'])}</td><td>{esc(r['description'])}</td>"
            f"</tr>" for r in payments)
        prj_rows = "".join(
            f"<tr><td>{esc(r.get('project_no'))}</td><td>{esc(r['project_name'])}</td><td>{fmt_money(r['debit'])}</td>"
            f"<td>{fmt_money(r['credit'])}</td><td>{fmt_money(r['balance'])}</td></tr>" for r in projects)
        table = '<table border="1" cellspacing="0" cellpadding="4" width="100%">'
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{GREEN}">{t["print_info"]}</h2>
        {table}{info_rows}</table>
        <h3 style="color:{GREEN}">{t["account"]}</h3>
        {table}
          <tr><th>{t["debit_card"]}</th><th>{t["print_cash"]}</th><th>{t["bank_card"]}</th><th>الرصيد المتبقّي</th></tr>
          <tr><td>{fmt_money(a['debit'])}</td><td>{fmt_money(a['cash_paid'])}</td><td>{fmt_money(a['bank_paid'])}</td>
              <td>{fmt_money(a['balance'])}</td></tr></table>
        <h3 style="color:{GREEN}">{t["print_invoices"]} ({len(invoices)})</h3>
        {table}<tr><th>رقم الحركة</th><th>التاريخ</th><th>نوع الدفع</th><th>المشروع</th><th>البنود</th>
          <th>القيمة</th><th>المدفوع نقدًا</th></tr>{inv_rows}</table>
        <h3 style="color:{GREEN}">{t["print_payments"]} ({len(payments)})</h3>
        {table}<tr><th>التاريخ</th><th>النوع</th><th>{t["print_ref"]}</th><th>المبلغ</th><th>المشروع</th>
          <th>البيان</th></tr>{pay_rows}</table>
        <h3 style="color:{GREEN}">حسب المشروع ({len(projects)})</h3>
        {table}<tr><th>رقم المشروع</th><th>اسم المشروع</th><th>الأعمال (مدين)</th><th>المدفوع (دائن)</th>
          <th>الرصيد</th></tr>{prj_rows}</table>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""


__all__ = ["ContractorsScreen", "StatementDialog"]
