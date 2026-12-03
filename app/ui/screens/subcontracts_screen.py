"""شاشة «عقود مقاولي الباطن» — بتصميم شاشة المشتريات المعتمدة نفسه، والاختلاف في البنود فقط (قرار المستخدم 2026-12-02).

```
  📑 عقود مقاولي الباطن                                            المستخدم · التاريخ · الوقت
  حساب مقاول — بيانات الفاتورة وبنودها على المشاريع
 [🔍][جديد][حفظ][تعديل][تحديث][حذف][إلغاء][طباعة][تصدير إكسل][خروج] ····· [الأول][السابق] 374 من 827 [التالي][الأخير]
 ─────────────────────────────────────────────────────────────────────────────────────────
  📄 بيانات الفاتورة (سطران بخمسة أعمدة)
  رقم الفاتورة (تلقائي) · التاريخ* · اسم المقاول* [🔍] · اسم المشروع [🔍] · الوحدة
  نوع الحركة · نوع الدفع* · رقم الشيك · قيمة الدفعة · الحالة
 ┌ الكروت (340) ─────────────────┐ ┌ بنود الفاتورة ────────────────────────────────────────┐
 │ إجمالي الفاتورة                │ │ م │ البند │ الكمية │ السعر │ الإجمالي │ المشروع │ العميل │ الوحدة │
 │ مشاريع الفاتورة │ المدفوع       │ │                                                        │
 │ رصيد المقاول                   │ │                                                        │
 │ عقود اليوم │ إجمالي العقود       │ │ إجمالي البنود ······················· ⚠ وحدة من مشروع آخر │
 │ عقود المقاول │ كشف حساب المقاول  │ └────────────────────────────────────────────────────────┘
 └───────────────────────────────┘
 ┌ إضافة بند: البند (نصّ حرّ + اقتراح) [🔍 F2] · الكمية · السعر · [إضافة إلى الفاتورة] [حذف البند] · تلميح ┐
```

* الصورة المعتمدة: ``design_review/subcontracts/mockup.png`` (``gallery.html?m=1``).
* ترث ``PurchaseInvoiceScreen`` (الترويسة، والشريط، والتنقّل، وبطاقة البنود وتذييلها، وعلامة الوحدة من مشروع آخر،
  ونافذة F1، والحذف والإلغاء، ومعاينة الطباعة)، وتختلف في:
  - **الرأس:** رقم الفاتورة هو ``id`` (تلقائي، للعرض كما في الأكسس) · اسم المقاول · نوع الحركة («حساب مقاول»)
    · **الحالة** مكان خانة «حفظ الفاتورة» (``t1``)؛ والمشروع والوحدة في الرأس كالمشتريات.
  - **البند نصّ حرّ** (``item_id`` نصّ في الأكسس) مع **اقتراح أثناء الكتابة** من بنود المقاول السابقة و**آخر سعر**
    للبند نفسه عند المقاول؛ والكمية عشرية؛ وفي «جديد/تعديل» يُعدَّل البند والكمية والسعر بالنقر المزدوج.
    و**F2** (أو زرّ البحث) يفتح بنود المقاول السابقة بتحديد متعدّد (Ctrl / Shift).
  - **الكروت:** حساب المقاول (``HissapAgent``) وكشفه (بتصفية المشروع والتاريخ كشاشة المقاولين)، وعقود اليوم
    وإجمالي العقود (من قائمة التنقّل نفسها، فلا استعلام إضافيًّا لكلّ فاتورة).
  - **الطباعة:** «فاتورة مقاول» (بدل ``PrintSalles``) مع «حفظ PDF» من نافذة المعاينة (بدل «معاينه + Pdf»).
* فتح فاتورة = الرأس + البنود + حساب المقاول (3 استعلامات على الفهارس). **دون مرفقات** (المرحلة 8-ب).
* **النصوص وصاحب الفاتورة خصائص للصنف** (``TEXTS``، ``OWNER_KEY``، ``OWNER_NAME``، ``EXPORT_COLUMNS``…) — فترثها
  شاشة «حساب العمال» (``worker_account_screen``) ويختلف المحتوى فقط.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidgetItem,
    QToolBar,
    QWidget,
)

from app.repositories.contractor_repository import CASH
from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.subcontract_service import (
    ITEM_REQUIRED,
    PAYMENT_TYPES,
    SubcontractService,
    indicators,
    invoice_summary,
    line_item,
    line_price,
    line_quantity,
)
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, export_rows_to_excel
from app.ui.screens.projects_screen import SI_BLUE, SI_GREEN, SI_MUTED, SI_RED, SI_TEXT, InfoCard, si_button_qss
from app.ui.screens.purchase_invoice_screen import PurchaseInvoiceScreen, cell as purchase_cell
from app.ui.screens.suppliers_screen import fmt_date, fmt_money, wide_column

LOOKUP_COLUMNS = [("invoice_no", "رقم الفاتورة"), ("invoice_date", "التاريخ"), ("contractor_name", "المقاول"),
                  ("payment_type", "نوع الدفع"), ("lines_total", "الإجمالي"), ("lines_count", "البنود")]
LINE_COLUMNS = [("seq", "م"), ("item_name", "البند"), ("quantity", "الكمية"), ("price", "السعر"),
                ("total", "الإجمالي"), ("project_name", "اسم المشروع"), ("customer_name", "اسم العميل (تلقائي)"),
                ("unit_text", "الوحدة")]
ITEM_COLUMNS = [("item_name", "البند"), ("last_price", "آخر سعر"), ("last_date", "آخر تاريخ"),
                ("times_used", "مرّات الاستخدام")]
EXPORT_COLUMNS = [("invoice_no", "رقم الفاتورة"), ("invoice_date", "التاريخ"), ("contractor_name", "المقاول"),
                  ("invoice_type", "نوع الحركة"), ("payment_type", "نوع الدفع"), ("cheque_no", "رقم الشيك"),
                  ("amount_paid", "قيمة الدفعة"), ("lines_count", "عدد البنود"), ("lines_total", "إجمالي الفاتورة"),
                  ("saved_text", "حفظ الفاتورة")]
ITEM_COL, QTY_COL, PRICE_COL = 1, 2, 3
STATUS_SAVED, STATUS_UNSAVED, STATUS_NEW = "محفوظة", "غير محفوظة", "جديدة"


def qty_text(value: Any) -> str:
    """الكمية بفواصل الآلاف ودون أصفار زائدة (1,077 · 2.5)."""
    if value is None or value == "":
        return ""
    text = f"{float(value):,.2f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def cell(key: str, value: Any, row: dict) -> str:
    if key == "quantity":
        return qty_text(value)
    if key == "last_date":
        return fmt_date(value)
    return purchase_cell(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in ("amount_paid", "lines_total"):
        return None if value is None else round(float(value), 2)
    if key in ("invoice_no", "lines_count"):
        return value
    return cell(key, value, row)


class SubcontractsScreen(PurchaseInvoiceScreen):
    MODULE = "con"
    TARGET = "subcontracts"
    ATTACH_ENTITY = "biz.contractor_invoices"           # المرفقات (المرحلة 8-ب)
    TITLE = "عقود مقاولي الباطن"
    ICON = "📑"
    COLUMNS = LOOKUP_COLUMNS
    SUBTITLE = "حساب مقاول — بيانات الفاتورة وبنودها على المشاريع"
    LINE_COLUMNS = LINE_COLUMNS
    LINE_WIDTHS = {0: 42, 2: 82, 3: 96, 4: 112}
    EDITABLE_COLS = (ITEM_COL, QTY_COL, PRICE_COL)
    LOOKUP_HINT = "🔍 ابحث برقم الفاتورة أو التاريخ أو المقاول أو الإجمالي…"
    PRINT_TITLE = "فاتورة مقاول"
    FORMATTER = staticmethod(cell)
    ITEM_COLUMNS = ITEM_COLUMNS
    EXPORT_COLUMNS = EXPORT_COLUMNS
    OWNER_KEY = "contractor_id"
    OWNER_NAME = "contractor_name"
    # النصوص التي تتغيّر في «حساب العمال»:
    TEXTS = {
        "number": "رقم الفاتورة", "owner": "اسم المقاول", "owner_lookup_tip": "بحث عن مقاول",
        "owner_missing": "مقاول رقم {} (غير موجود)", "owner_unnamed": "مقاول رقم {}",
        "owners_title": "المقاولين", "owner_id_col": "رقم المقاول", "owners_hint": "🔍 ابحث برقم المقاول أو اسمه…",
        "total_card": "إجمالي الفاتورة", "projects_card": "مشاريع الفاتورة", "balance_card": "رصيد المقاول",
        "balance_icon": "👷", "day_card": "عقود اليوم", "all_card": "إجمالي العقود", "all_icon": "📑",
        "owner_card": "عقود المقاول", "statement_button": "📄  كشف حساب\nالمقاول",
        "item_label": "البند", "item_placeholder": "اكتب البند… (اقتراح من بنود المقاول)",
        "items_tip": "بنود المقاول السابقة — تحديد عدّة بنود بـ Ctrl / Shift (F2)",
        "add_line": "➕ إضافة إلى الفاتورة",
        "quick_hint": "<b style='color:#00843D'>🔍 البحث (F2)</b>: بنود المقاول السابقة، تحديد بـ Ctrl أو Shift<br>"
                      "البند نصّ حرّ باقتراح أثناء الكتابة؛ يُضاف بمشروع الرأس",
        "items_title": "بنود المقاول", "items_owner_first": "اختر المقاول أوّلًا لعرض بنوده السابقة.",
        "items_dialog": "بنود المقاول «{name}» السابقة — تحديد متعدّد",
        "item_or_f2": "(أو ابحث في بنود المقاول بـ F2).", "edit_item": "البند",
        "paid_of": "الفاتورة «{type}»", "owner_balance": "رصيد المقاول «{name}»",
        "owner_count": "فاتورة / بندًا · {debit}", "day_count": "{n} فاتورة بتاريخ {day}",
        "all_count": "{n} فاتورة لكلّ المقاولين", "lines_error": "تعذّر تحميل بنود الفاتورة",
        "statement": "كشف حساب مقاول — {name}", "statement_error": "كشف حساب المقاول",
        "statement_debit": "إجمالي حساب المقاول",
        "export_file": "عقود مقاولي الباطن.xlsx", "export_sheet": "عقود مقاولي الباطن", "exported": "صُدِّرت {n} فاتورة.",
        "print_heading": "فاتورة مقاول — Contractor Invoice", "pdf_name": "فاتورة مقاول {id} - {name}.pdf",
        "pdf_saved": "تم حفظ الفاتورة في:\n{path}",
    }

    def __init__(self, service: SubcontractService | None = None, parent: QWidget | None = None) -> None:
        self.item_rows: list[dict[str, Any]] = []
        self.item_prices: dict[str, float] = {}
        self._auto_price = False
        super().__init__(service or SubcontractService(), parent)

    # ---- البناء ------------------------------------------------------------
    def build_form(self, _box) -> None:  # noqa: ANN001 - الشبكة بلا إطار (المرجع)
        grid = QGridLayout()
        grid.setContentsMargins(4, 0, 4, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.form_grid = grid
        self.field_css = (
            f"QLineEdit, QComboBox, QDateEdit {{ border:1px solid #D7DEE7; border-radius:6px; "
            "background:#FFFFFF; padding:2px 8px; min-height:26px; font-weight:700; }"
            f"QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border:1px solid {SI_GREEN}; }}"
            "QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled { background:#FFFFFF; "
            f"color:{SI_TEXT}; }}")
        from app.ui.screens.projects_screen import NullableDateEdit

        self.invoice_no = QLineEdit()                       # رقم الفاتوره = id (للعرض، كـ txtMATNAME)
        self.invoice_no.setReadOnly(True)
        self.invoice_no.setPlaceholderText("تلقائي")
        self.invoice_date = NullableDateEdit()
        self.invoice_date.dateChanged.connect(self._on_date_changed)
        self.supplier = QComboBox()                         # اسم المقاول (الاسم من الشاشة الأمّ)
        self.supplier.currentIndexChanged.connect(self._on_supplier_changed)
        self.contractor = self.supplier
        self.supplier_lookup = self._search_button(self.TEXTS["owner_lookup_tip"], self.open_supplier_lookup)
        self.project = QComboBox()
        self.project.currentIndexChanged.connect(self._on_project_changed)
        self.project_lookup = self._search_button("بحث عن مشروع", self.open_project_lookup)
        self.unit = QComboBox()
        self.invoice_type = QComboBox()
        for name in self.service.INVOICE_TYPES:            # «حساب مقاول» / «حساب عمال»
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
        self.status = QLineEdit()                           # «حفظ الفاتورة» (t1) — للعرض
        self.status.setReadOnly(True)
        self.status.setFocusPolicy(Qt.NoFocus)
        for combo in (self.supplier, self.project, self.unit, self.invoice_type, self.payment_type):
            combo.setLayoutDirection(Qt.RightToLeft)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(6)
        for widget in (self.invoice_no, self.invoice_date, self.supplier, self.project, self.unit,
                       self.invoice_type, self.payment_type, self.cheque_no, self.amount_paid, self.status):
            widget.setStyleSheet(widget.styleSheet() + self.field_css)
        self.invoice_no.setStyleSheet(self.field_css + "QLineEdit { background:#F4F6F9; color:#4B5563; }")
        for edit in (self.invoice_no, self.cheque_no, self.amount_paid, self.status):
            edit.setAlignment(RIGHT)

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"<span style='color:{SI_RED}'>*</span> {text}" if required else text)
            widget.setAlignment(RIGHT)
            widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800; background:transparent;")
            return widget

        rows = [[(label(self.TEXTS["number"]), self.invoice_no), (label("التاريخ", True), self.invoice_date),
                 (label(self.TEXTS["owner"], True), self._with_button(self.supplier, self.supplier_lookup)),
                 (label("اسم المشروع"), self._with_button(self.project, self.project_lookup)),
                 (label("الوحدة"), self.unit)],
                [(label("نوع الحركة"), self.invoice_type), (label("نوع الدفع", True), self.payment_type),
                 (label("رقم الشيك"), self.cheque_no), (label("قيمة الدفعة"), self.amount_paid),
                 (label("الحالة"), self.status)]]
        for r, pairs in enumerate(rows):
            for c, (lbl, field) in enumerate(pairs):
                grid.addWidget(lbl, r, c * 2)
                grid.addWidget(field, r, c * 2 + 1)
        for c, stretch in zip((1, 3, 5, 7, 9), (8, 9, 12, 15, 9)):
            grid.setColumnStretch(c, stretch)

    def _set_status(self, text: str) -> None:
        self.status.setText(f"✔ {text}" if text == STATUS_SAVED else text)
        color = {STATUS_SAVED: (SI_GREEN, "#E8F5EC"), STATUS_UNSAVED: ("#B45309", "#FFFBEB")}.get(
            text, (SI_MUTED, "#F4F6F9"))
        self.status.setStyleSheet(self.field_css + f"QLineEdit {{ color:{color[0]}; background:{color[1]}; }}")

    def _build_cards(self) -> QWidget:
        holder = QWidget()
        holder.setFixedWidth(340)
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        texts = self.TEXTS
        self.total_card = InfoCard("🧾", texts["total_card"], SI_GREEN)
        self.total_card.setStyleSheet("QFrame#infoCard { background:#E8F5EC; border:1px solid #BFE6CF; "
                                      "border-radius:12px; } QLabel { background:transparent; }")
        self.total_card.value.setStyleSheet(f"color:{SI_GREEN}; font-size:25px; font-weight:900;")
        self.projects_card = InfoCard("🏙", texts["projects_card"], tint="#ECFEFF")
        self.paid_card = InfoCard("💵", "المدفوع (نقدى)")
        self.balance_card = InfoCard(texts["balance_icon"], texts["balance_card"], SI_BLUE, "#EFF6FF")
        self.day_card = InfoCard("📅", texts["day_card"])
        self.all_card = InfoCard(texts["all_icon"], texts["all_card"], tint="#FFF7ED")
        self.contractor_card = InfoCard("📋", texts["owner_card"], tint="#F5F3FF")
        self.owner_card = self.contractor_card
        self.statement_button = QPushButton(texts["statement_button"])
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
        grid.addWidget(self.contractor_card, 4, 0)
        grid.addWidget(self.statement_button, 4, 1)
        for r in range(5):
            grid.setRowStretch(r, 1)
        return holder

    def _build_quick_entry(self):  # noqa: ANN201 - QFrame
        frame, layout = self._card_frame()
        layout.setContentsMargins(14, 8, 14, 8)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self._section_title("⊕ إضافة بند"))
        self.item_input = QLineEdit()                       # البند: نصّ حرّ (Sallesdata.item_id Text(180))
        self.item_input.setMaxLength(180)
        self.item_input.setPlaceholderText(self.TEXTS["item_placeholder"])
        self.item_model = QStringListModel(self)
        self.item_completer = QCompleter(self.item_model, self)
        self.item_completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.item_completer.setFilterMode(Qt.MatchContains)
        self.item_completer.setMaxVisibleItems(12)
        self.item_input.setCompleter(self.item_completer)
        self.item_input.textChanged.connect(self._on_item_text)
        self.item_input.returnPressed.connect(lambda: self.quantity_input.setFocus())
        self.item = self.item_input                         # الاسم المستخدم في الشاشة الأمّ
        self.item_lookup = self._search_button(self.TEXTS["items_tip"], self.open_items_lookup)
        self.quantity_input = QLineEdit("1")
        self.quantity_input.setMaxLength(14)
        self.price_input = QLineEdit()
        self.price_input.setMaxLength(20)
        self.price_input.setPlaceholderText("آخر سعر")
        self.price_input.textEdited.connect(lambda _t: setattr(self, "_auto_price", False))
        for edit in (self.item_input, self.quantity_input, self.price_input):
            edit.setAlignment(RIGHT)
            edit.setStyleSheet(self.field_css)
        for edit in (self.quantity_input, self.price_input):
            edit.returnPressed.connect(self.add_line)
        self.add_line_button = QPushButton(self.TEXTS["add_line"])
        self.add_line_button.setStyleSheet(si_button_qss("green"))
        self.add_line_button.clicked.connect(self.add_line)
        self.remove_line_button = QPushButton("🗑 حذف البند")
        self.remove_line_button.setStyleSheet(si_button_qss("white").replace("color:#374151", f"color:{SI_RED}"))
        self.remove_line_button.clicked.connect(self.remove_line)
        for button in (self.add_line_button, self.remove_line_button):
            button.setFixedHeight(36)
            button.setCursor(Qt.PointingHandCursor)
        hint = QLabel(self.TEXTS["quick_hint"])
        hint.setStyleSheet(f"color:{SI_MUTED}; font-size:11px; font-weight:700;")

        def label(text: str) -> QLabel:
            widget = QLabel(text)
            widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800;")
            return widget

        row.addWidget(label(self.TEXTS["item_label"]))
        row.addWidget(self._with_button(self.item_input, self.item_lookup), 6)
        row.addWidget(label("الكمية"))
        row.addWidget(self.quantity_input, 1)
        row.addWidget(label("السعر"))
        row.addWidget(self.price_input, 2)
        row.addWidget(self.add_line_button)
        row.addWidget(self.remove_line_button)
        row.addWidget(hint)
        layout.addLayout(row)
        return frame

    # ---- القوائم (المقاولون، المشاريع، الوحدات) ---------------------------------
    def _load_lists(self) -> None:
        try:
            contractors = self.service.owners()
            projects = self.service.projects()
            self.all_units = self.service.units()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل القوائم", exc)
            contractors, projects = [], []
        self.projects_by_id = {p["id"]: p for p in projects}
        self._fill_combo(self.supplier, [(c["id"], c[self.OWNER_NAME] or self.TEXTS["owner_unnamed"].format(c["id"]))
                                         for c in contractors])
        self._fill_combo(self.project, [(p["id"], self._project_text(p)) for p in projects])
        self._fill_units()

    def _load_item_suggestions(self) -> None:
        """بنود المقاول المختار السابقة (للاقتراح وآخر سعر ونافذة F2) — في «جديد/تعديل» فقط."""
        try:
            self.item_rows = self.service.item_suggestions(self.supplier.currentData())
        except Exception:  # noqa: BLE001 — الاقتراح مساعدة لا توقف الإدخال
            self.item_rows = []
        self.item_prices = {r["item_name"]: float(r["last_price"] or 0) for r in self.item_rows}
        self.item_model.setStringList([r["item_name"] for r in self.item_rows])

    def _on_supplier_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._show_supplier(self.supplier.currentData())
        self._load_item_suggestions()

    def _on_item_text(self, text: str) -> None:
        """بند سابق للمقاول ← يُقترح آخر سعر له (ويُعدَّل)؛ وبند جديد يُفرّغ السعر المقترح."""
        price = self.item_prices.get(" ".join(text.split()))
        if price is not None:
            self.price_input.setText(fmt_money(price))
            self._auto_price = True
        elif self._auto_price:
            self.price_input.clear()
            self._auto_price = False

    # ---- نوافذ البحث ----------------------------------------------------------
    def open_supplier_lookup(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        rows = [{"id": self.supplier.itemData(i), self.OWNER_NAME: self.supplier.itemText(i)}
                for i in range(1, self.supplier.count())]
        dialog = self._wide_lookup(self.TEXTS["owners_title"], [("id", self.TEXTS["owner_id_col"]),
                                                                (self.OWNER_NAME, self.TEXTS["owner"])], rows,
                                   self.TEXTS["owners_hint"])
        wide_column(dialog.table, 1)
        self.supplier_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            self._select(self.supplier, dialog.selected_id)

    def open_items_lookup(self) -> None:
        """بنود المقاول السابقة: تحديد عدّة بنود بـ Ctrl / Shift ثم «إضافة المحدَّد (N)»."""
        if self.mode not in ("new", "edit"):
            return
        if not self.supplier.currentData():
            messages.warn(self, self.TEXTS["items_title"], self.TEXTS["items_owner_first"])
            return
        dialog = self._wide_lookup(self.TEXTS["items_dialog"].format(name=self.supplier.currentText()),
                                   self.ITEM_COLUMNS, list(self.item_rows), "🔍 ابحث باسم البند…",
                                   multi=True, choose_text="➕ إضافة المحدَّد ({n})")
        wide_column(dialog.table, 0)
        project = self.projects_by_id.get(self.project.currentData())
        context = QLabel(
            f"تُضاف بمشروع الرأس «{self._project_text(project) if project else 'بلا مشروع'}» ووحدته "
            f"«{self.unit.currentText() if self.unit.currentData() else 'بلا وحدة'}» (والعميل تلقائي)"
            "  ·  الكمية 1 والسعر آخر سعر — يُعدَّلان في الجدول")
        context.setStyleSheet("background:#EAF6EF; border:1px solid #D7EBDF; border-radius:8px; padding:6px 12px; "
                              "color:#0B3B23; font-weight:800;")
        dialog.layout().insertWidget(1, context)
        dialog.table.clearSelection()
        dialog._update_choose_text()
        self.items_dialog = dialog
        if dialog.exec() and dialog.selected_ids:
            by_id = {r["id"]: r for r in self.item_rows}
            for row_id in dialog.selected_ids:
                row = by_id.get(row_id) or {}
                if row:
                    self._append_line(row["item_name"], 1.0, float(row.get("last_price") or 0))
            self._after_lines_change(select_last=True)

    # ---- البنود -------------------------------------------------------------------
    def _append_line(self, item_name: str, quantity: float, price: float) -> None:  # type: ignore[override]
        """بند جديد بمشروع الرأس ووحدته، والعميل = عميل المشروع (``Cuspr``)."""
        project = self.projects_by_id.get(self.project.currentData())
        unit_id = self.unit.currentData()
        self.lines.append({
            "id": None, "item_name": item_name, "quantity": quantity, "price": price,
            "project_id": project["id"] if project else 0,
            "project_name": self._project_text(project) if project else "",
            "customer_id": (project or {}).get("customer_id") or 0,
            "customer_name": (project or {}).get("customer_name") or "",
            "unit_id": unit_id or 0, "unit_name": self.unit.currentText() if unit_id else "",
            "unit_project_id": project["id"] if (project and unit_id) else None})

    def add_line(self) -> None:
        """«إضافة إلى الفاتورة»: البند (نصّ) والكمية والسعر، بمشروع الرأس ووحدته."""
        if self.mode not in ("new", "edit"):
            return
        try:
            item_name = line_item(self.item_input.text())
        except BusinessError as exc:
            messages.warn(self, "إضافة بند", str(exc) if str(exc) != ITEM_REQUIRED
                          else f"{ITEM_REQUIRED} {self.TEXTS['item_or_f2']}")
            self.item_input.setFocus()
            return
        try:
            quantity = line_quantity(self.quantity_input.text())
            price = line_price(self.price_input.text())
        except BusinessError as exc:
            messages.warn(self, "إضافة بند", str(exc))
            return
        self._append_line(item_name, quantity, price)
        self._after_lines_change(select_last=True)
        self.item_input.clear()
        self.quantity_input.setText("1")
        self.price_input.clear()
        self._auto_price = False
        self.item_input.setFocus()

    def remove_line(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        row = self.lines_table.selected_index()
        if not 0 <= row < len(self.lines):
            messages.warn(self, "حذف البند", "اختر البند من جدول البنود أوّلًا.")
            return
        if not messages.ask_yes_no(self, "الحذف", "هل تريد  حذف الصنف"):
            return
        del self.lines[row]
        self._after_lines_change()
        if self.lines:
            self.lines_table.select_index(min(row, len(self.lines) - 1))

    def _on_line_edited(self, item: QTableWidgetItem) -> None:
        """تعديل البند أو الكمية أو السعر في الجدول (النقر المزدوج) ← يُعاد حساب الإجمالي."""
        if self.mode not in ("new", "edit") or item.column() not in self.EDITABLE_COLS:
            return
        row = item.row()
        if not 0 <= row < len(self.lines):
            return
        try:
            if item.column() == ITEM_COL:
                self.lines[row]["item_name"] = line_item(item.text())
            elif item.column() == QTY_COL:
                self.lines[row]["quantity"] = line_quantity(item.text())
            else:
                self.lines[row]["price"] = line_price(item.text())
        except BusinessError as exc:
            messages.warn(self, "تعديل البند", str(exc))
        self._after_lines_change()
        self.lines_table.select_index(row)

    def _size_line_columns(self) -> None:
        """أسماء البنود طويلة (حتى 180 حرفًا): البند يأخذ النصيب الأكبر من العرض الباقي، وبعده المشروع."""
        from PySide6.QtWidgets import QHeaderView

        table = self.lines_table
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        fixed = sum(self.LINE_WIDTHS.values())
        free = max(table.viewport().width() - fixed, 400)
        shares = {ITEM_COL: 0.36, 5: 0.24, 6: 0.22, 7: 0.18}
        for column in range(len(self.LINE_COLUMNS)):
            if column == 7:                                 # الوحدة تأخذ الباقي فلا يظهر تمرير أفقي
                header.setSectionResizeMode(column, QHeaderView.Stretch)
                continue
            header.setSectionResizeMode(column, QHeaderView.Fixed)
            width = self.LINE_WIDTHS.get(column) or int(free * shares[column])
            table.setColumnWidth(column, width)

    def resizeEvent(self, event) -> None:  # noqa: ANN001, N802
        super().resizeEvent(event)
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, self._size_line_columns)

    def _render_lines(self) -> None:
        super()._render_lines()
        table = self.lines_table
        table.blockSignals(True)                            # التلميح لا يُعدّ تعديلًا للبند
        for r in range(table.rowCount()):                   # الاسم الكامل للبند الطويل في التلميح
            item = table.item(r, ITEM_COL)
            if item is not None:
                item.setToolTip(item.text())
        table.blockSignals(False)

    def _show_summary(self) -> None:
        s = invoice_summary(self.lines)
        self.footer_total.setText(fmt_money(s["total"]))
        self.footer_counts.setText(f"{s['lines']} بندًا · {s['projects']} مشاريع · {s['customers']} عملاء")
        self.lines_hint.setText(f"{s['lines']} بندًا · كلّ بند بمشروعه وعميله ووحدته"
                                + (f" · نقر مزدوج لتعديل {self.TEXTS['edit_item']} والكمية والسعر"
                                   if self.mode in ("new", "edit") else ""))
        self.total_card.set(fmt_money(s["total"]), f"{s['lines']} بندًا · {s['projects']} مشاريع")
        self.projects_card.set(str(s["projects"]), f"لـ {s['customers']} عملاء")
        cash = self.payment_type.currentData() == CASH
        paid = self._number(self.amount_paid.text()) if cash else 0.0
        self.paid_card.set(fmt_money(paid), "نقدى" if cash
                           else self.TEXTS["paid_of"].format(type=self.payment_type.currentText() or "—"))

    def _show_supplier(self, contractor_id: Any) -> None:
        """رصيد المقاول (``HissapAgent``) وعقوده — استعلام واحد."""
        try:
            account = self.service.owner_account(contractor_id)
        except Exception:  # noqa: BLE001
            account = {"balance": 0, "debit": 0, "cash_paid": 0, "bank_paid": 0, "invoices_count": 0,
                       "lines_count": 0}
        name = self.supplier.currentText() if contractor_id else ""
        self.balance_card.title.setText(self.TEXTS["owner_balance"].format(name=name) if name
                                        else self.TEXTS["balance_card"])
        self.balance_card.set(fmt_money(account["balance"]),
                              f"حساب {fmt_money(account['debit'])} − نقدي {fmt_money(account['cash_paid'])} − "
                              f"بنك {fmt_money(account['bank_paid'])}")
        self.contractor_card.set(f"{account['invoices_count']} / {account['lines_count']}",
                                 self.TEXTS["owner_count"].format(debit=fmt_money(account["debit"])))

    def _show_indicators(self, day: Any) -> None:
        ind = indicators(self.table.rows, day)
        self.day_card.set(fmt_money(ind["day_total"]),
                          self.TEXTS["day_count"].format(n=ind["day_count"], day=fmt_date(day)) if day else "")
        self.all_card.set(fmt_money(ind["all_total"]), self.TEXTS["all_count"].format(n=ind["all_count"]))

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.invoice_date, self.supplier, self.supplier_lookup, self.project, self.project_lookup,
                self.unit, self.invoice_type, self.payment_type, self.item_input, self.item_lookup,
                self.quantity_input, self.price_input, self.add_line_button, self.remove_line_button]

    def fill_form(self, record: dict) -> None:
        self._filling = True
        self.invoice_no.setText(str(record.get("id") or ""))
        self.invoice_date.set_value(record.get("invoice_date"))
        self._select(self.supplier, record.get(self.OWNER_KEY), self.TEXTS["owner_missing"])
        self._select(self.project, record.get("project_id"), "مشروع رقم {} (غير موجود)")
        self._fill_units()
        self._select(self.invoice_type, record.get("invoice_type") or self.service.INVOICE_TYPES[0], "{}")
        self._select(self.payment_type, record.get("payment_type"), "{}")
        self.cheque_no.setText(record.get("cheque_no") or "")
        self.amount_paid.setText(fmt_money(record.get("amount_paid") or 0))
        self._set_status(STATUS_SAVED if record.get("is_saved") else STATUS_UNSAVED)
        self._filling = False
        try:
            self.lines = [dict(l) for l in self.service.lines(int(record["id"]))]
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, self.TEXTS["lines_error"], exc)
            self.lines = []
        self._render_lines()
        self._show_summary()
        self._show_supplier(record.get(self.OWNER_KEY))
        self._show_indicators(record.get("invoice_date"))

    def clear_form(self) -> None:
        self._filling = True
        for field in (self.invoice_no, self.cheque_no, self.price_input, self.item_input):
            field.clear()
        self.amount_paid.setText("0.00")
        self.quantity_input.setText("1")
        for combo in (self.supplier, self.project, self.payment_type):
            combo.setCurrentIndex(0)
        self.invoice_type.setCurrentIndex(0)
        self._fill_units()
        self.invoice_date.set_value(None)
        self._set_status(STATUS_NEW)
        self._filling = False
        self.lines = []
        self.item_rows, self.item_prices = [], {}
        self.item_model.setStringList([])
        self._render_lines()
        self._show_summary()
        self._show_supplier(None)
        self._show_indicators(None)

    def collect(self) -> dict:
        return {"invoice_date": self.invoice_date.value(), self.OWNER_KEY: self.supplier.currentData(),
                "invoice_type": self.invoice_type.currentData(), "payment_type": self.payment_type.currentData(),
                "cheque_no": self.cheque_no.text(), "amount_paid": self.amount_paid.text(),
                "project_id": self.project.currentData(), "lines": [dict(l) for l in self.lines]}

    def _next_number_text(self) -> str:
        return ""                                     # الرقم = id يُعطى عند الحفظ (ترقيم تلقائي كالأكسس)

    def set_mode(self, mode: str) -> None:
        entering = mode in ("new", "edit") and self.mode not in ("new", "edit")
        super().set_mode(mode)
        if mode == "new":
            self._set_status(STATUS_NEW)
        if entering:
            self._load_item_suggestions()

    # ---- كشف حساب المقاول --------------------------------------------------------
    def show_statement(self) -> None:
        """كشف حساب المقاول (``HissapAgent``) بتصفية المشروع والتاريخ — النافذة نفسها في شاشة المقاولين."""
        contractor_id = self.supplier.currentData()
        if not contractor_id:
            return
        from app.ui.screens.contractors_screen import StatementDialog

        try:
            projects = self.service.statement_projects(int(contractor_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, self.TEXTS["statement_error"], exc)
            return
        self.statement_dialog = StatementDialog(
            self, self.TEXTS["statement"].format(name=self.supplier.currentText()), projects,
            loader=lambda project_id, date_from, date_to: self.service.owner_statement(
                int(contractor_id), project_id, date_from, date_to),
            debit_label=self.TEXTS["statement_debit"])
        self.statement_dialog.exec()

    # ---- التصدير والطباعة -------------------------------------------------------
    def export_excel(self) -> None:
        if not self.can("export"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", self.TEXTS["export_file"], "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = [{**r, "saved_text": "نعم" if r.get("is_saved") else "لا"} for r in self.export_rows()]
            export_rows_to_excel(path, self.TEXTS["export_sheet"], self.EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", self.TEXTS["exported"].format(n=len(rows)))
        return True

    def export_rows(self) -> list[dict]:
        return self.service.overview()

    def print_html(self) -> str:
        """«فاتورة مقاول» (بدل التقرير ``PrintSalles``): الرأس بالعربية والإنجليزية، والبنود بمشاريعها، والإجمالى."""
        record = self.current_record or {}
        lines = self.service.lines(int(record["id"]))
        esc = lambda v: html.escape(str(v if v is not None else ""))  # noqa: E731
        fields = self.print_fields(record)
        info_rows = "".join(f"<tr><th>{a}</th><td>{esc(v)}</td><th>{b}</th></tr>" for a, b, v in fields)
        body = "".join(
            f"<tr><td>{i + 1}</td><td>{esc(l['item_name'])}</td><td>{qty_text(l['quantity'])}</td>"
            f"<td>{fmt_money(l['price'])}</td><td>{fmt_money(l['total'])}</td><td>{esc(l['project_name'])}</td>"
            f"<td>{esc(l['unit_name'])}</td></tr>" for i, l in enumerate(lines))
        total = sum(float(l["total"] or 0) for l in lines)
        table = '<table border="1" cellspacing="0" cellpadding="4" width="100%">'
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{SI_GREEN}; text-align:center">{esc(self.TEXTS["print_heading"])}</h2>
        {table}{info_rows}</table>
        <h3 style="color:{SI_GREEN}">البنود ({len(lines)})</h3>
        {table}<tr><th>م<br>No</th><th>البيان<br>Description</th><th>الكمية<br>Quantity</th><th>السعر<br>Price</th>
        <th>الإجمالي<br>SubTotal</th><th>المشروع</th><th>الوحدة</th></tr>{body}</table>
        <h3>الإجمالى — Total: {fmt_money(total)}</h3>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def print_fields(self, record: dict) -> list[tuple[str, str, Any]]:
        """بيانات رأس الطباعة: (العنوان بالعربية، بالإنجليزية، القيمة)."""
        fields = [("رقم الفاتورة", "Invoice No", record.get("id")),
                  ("التاريخ", "Date", fmt_date(record.get("invoice_date"))),
                  ("إسم المقاول", "Contractor Name", record.get("contractor_name")),
                  ("المشروع", "Project", record.get("project_name") or "—"),
                  ("نوع الدفع", "Payment", record.get("payment_type"))]
        if record.get("payment_type") == CASH:
            fields += [("رقم الشيك", "Cheque No", record.get("cheque_no")),
                       ("قيمة الدفعة", "Amount Paid", fmt_money(record.get("amount_paid") or 0))]
        return fields

    def pdf_name(self) -> str:
        record = self.current_record or {}
        name = "".join(ch for ch in str(record.get(self.OWNER_NAME) or "") if ch not in '\\/:*?"<>|').strip()
        return self.TEXTS["pdf_name"].format(id=record.get("id", ""), name=name)

    def write_pdf(self, path: Path) -> None:
        """يحفظ «فاتورة مقاول» PDF (بدل «معاينه + Pdf» في الأكسس)."""
        from PySide6.QtPrintSupport import QPrinter

        document = QTextDocument()
        document.setHtml(self.print_html())
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(str(path))
        document.print_(printer)

    def save_pdf(self) -> None:
        if self.current_id is None or not self.can("print"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "حفظ PDF", self.pdf_name(), "PDF (*.pdf)")
        if not path:
            return
        try:
            self.write_pdf(Path(path))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حفظ PDF", exc)
            return
        messages.info(self, "حفظ PDF", self.TEXTS["pdf_saved"].format(path=path))

    def print_invoice(self) -> None:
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
        preview.setWindowTitle(f"معاينة الطباعة — {self.PRINT_TITLE}")
        preview.paintRequested.connect(document.print_)
        bar = preview.findChild(QToolBar)
        if bar is not None:
            bar.addSeparator()
            bar.addAction("📄 حفظ PDF", self.save_pdf)
        preview.resize(1000, 760)
        self.preview_dialog = preview
        preview.exec()


__all__ = ["SubcontractsScreen", "qty_text"]
