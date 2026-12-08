"""شاشة «البنك» — بتصميم شاشات البيانات الأساسية المعتمدة (الموردون/العملاء/العمّال)، ويختلف المحتوى فقط.

```
┌ ترويسة خضراء: 🏦 البنك ··································· المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][طباعة][خروج]  [الأول][السابق] 956 من 960 [التالي][الأخير] (عرض) │
├ بيانات الحركة ────────────────────────────────────────────────────────────────┤
│ رقم · التاريخ* · نوع الحركة* [إيداع|مصروف] · رقم الشيك · المبلغ* · بيان الحركة          │
│ اسم المشروع [✕][🔍] · اسم العميل (تلقائي) · المقاول [🔍] · المورد [🔍] · العامل [🔍] · عامل الشركة │
│ ↩ أثر الحركة: الحسابات التي تدخلها الحركة وبيانها كما في الأكسس                        │
├ حساب البنك ───────────────────────────────────────────────────────────────────┤
│ [الإيداعات] [مصروفات البنك] [المدفوع نقدًا مع الفواتير] [رصيد البنك]  [كشف حساب البنك] │
│ تبويبات: كشف البنك · حسب الجهة · حسب المشروع · حسب الشهر · ملخّص الحساب               │
└───────────────────────────────────────────────────────────────────────────────┘
```

* الأكسس: النموذج ``FFinasial`` على ``TbFinansial`` (زرّ «البنك» ``Command889``). الصورة المعتمدة:
  ``design_review/bank/mockup.png``.
* نوع الحركة زرّان «إيداع» / «مصروف» بدل خانة «مصروف» (افتراضيًّا مصروف كالأكسس)؛ وفي «إيداع» تُعطَّل خانات
  المقاول والمورد والعامل وعامل الشركة. والعميل تلقائي من المشروع (``z4_AfterUpdate``).
* **المشروع والمقاول والعامل والمورد بلا قوائم منسدلة** (طلب المستخدم 2026-12-02، ``PickField``): نصّ للعرض
  + 🔍 يفتح نافذة بحث منبثقة تُحمَّل قائمتها عند فتحها فقط (استعلام واحد)، و✕ للمسح؛ فلا تُحمَّل أيّ قائمة عند
  فتح الشاشة. و«عامل الشركة» وحده قائمة منسدلة (سجلّ واحد) تُحمَّل عند أوّل «جديد/تعديل».
* «حساب البنك» = ``UUHissapBank`` (``BankService``)، وهو للبنك كلّه لا للحركة: يُحمَّل عند الفتح وبعد الحفظ
  والحذف والتحديث فقط — فالتنقّل بين الحركات = استعلام واحد (مهمّ عبر الشبكة).
* **دون مرفقات** (المرحلة 8-ب). والجدول الخفيّ ``self.table`` يحمل الحركات بالترتيب (للتنقّل و F1) ولا يظهر.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.bank_service import CHEQUE_MAX, DESCRIPTION_MAX, BankService, impact
from app.services.errors import BusinessError
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen, align_form_right, export_rows_to_excel
from app.ui.common.data_table import DataTable, default_format
from app.ui.common.theme import BORDER_CARD, GREEN, GREEN_DARK, RED, TEXT, TEXT_MUTED, toolbar_button_style
from app.ui.screens.customers_screen import PURPLE, CustomersScreen
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_items_screen import MoveCard
from app.ui.screens.suppliers_screen import fmt_date, fmt_money, stretch_columns, wide_column

AMBER = "#B45309"
LOOKUP_COLUMNS = [("id", "الرقم"), ("transaction_date", "التاريخ"), ("kind", "النوع"), ("cheque_no", "رقم الشيك"),
                  ("amount", "المبلغ"), ("project_name", "المشروع"), ("party_name", "الجهة"),
                  ("description", "البيان")]
STATEMENT_COLUMNS = [("number", "الرقم"), ("entry_date", "التاريخ"), ("kind", "النوع"), ("nch", "رقم الشيك"),
                     ("party_name", "الجهة"), ("project_name", "المشروع"), ("bian2", "البيان"),
                     ("depit", "إيداعات"), ("credit", "مسحوبات"), ("balance", "الرصيد")]
# أعمدة تقرير «كشف حساب البنك» (AccBank) في نافذة الكشف.
REPORT_COLUMNS = [("entry_date", "التاريخ"), ("nch", "رقم الشيك"), ("project_name", "اسم المشروع"),
                  ("contractor_name", "اسم المقاول"), ("supplier_name", "اسم المورد"), ("worker_name", "اسم العامل"),
                  ("bian2", "البيان"), ("depit", "ايداعات"), ("credit", "مسحوبات"), ("balance", "الرصيد")]
PARTY_COLUMNS = [("party_type", "نوع الجهة"), ("party_name", "الجهة"), ("count", "عدد الحركات"),
                 ("depit", "إيداعات"), ("credit", "مسحوبات"), ("net", "الصافي"), ("last_date", "آخر حركة")]
PROJECT_COLUMNS = [("project_name", "المشروع"), ("count", "عدد الحركات"), ("depit", "إيداعات"),
                   ("credit", "مسحوبات"), ("net", "الصافي"), ("last_date", "آخر حركة")]
MONTH_COLUMNS = [("month_text", "الشهر"), ("count", "عدد الحركات"), ("depit", "إيداعات"), ("credit", "مسحوبات"),
                 ("net", "الصافي"), ("balance", "رصيد آخر الشهر")]
SUMMARY_COLUMNS = [("title", "البيان"), ("count", "العدد"), ("depit", "إيداعات"), ("credit", "مسحوبات"),
                   ("last_date", "آخر حركة")]
EXPORT_COLUMNS = [("id", "الرقم"), ("transaction_date", "التاريخ"), ("kind", "النوع"), ("cheque_no", "رقم الشيك"),
                  ("amount", "المبلغ"), ("project_name", "المشروع"), ("customer_name", "العميل"),
                  ("contractor_name", "المقاول"), ("supplier_name", "المورد"), ("worker_name", "العامل"),
                  ("employee_name", "عامل الشركة"), ("description", "البيان")]
MONEY_KEYS = {"amount", "depit", "credit", "balance", "net"}
DATE_KEYS = {"transaction_date", "entry_date", "last_date"}
DEPOSIT_SOURCES = ("OPEN", "DEP")
# تحميل جزئي للتبويبات (كما طلب المستخدم: آخر 15 حركة، و5 مجموعات)، وكلّ ضغطة «عرض المزيد» تزيد 5.
INITIAL_ROWS = {"statement": 15, "parties": 5, "projects": 5, "months": 5}
MORE_STEP = 5
CUSTOMER_HINT = "تلقائي من المشروع"
EXPENSE_ONLY = "— للمصروف فقط —"
ALL_TEXT = "— الكلّ —"
# نوافذ البحث المنبثقة: النوع ← (العنوان، الأعمدة، نصّ البحث، العمود العريض).
PICK_LOOKUPS: dict[str, tuple[str, list[tuple[str, str]], str, int]] = {
    "prj": ("المشاريع", [("project_no", "رقم المشروع"), ("name", "اسم المشروع"), ("customer_name", "العميل")],
            "🔍 ابحث برقم المشروع أو اسمه أو العميل…", 1),
    "con": ("المقاولون", [("id", "رقم المقاول"), ("name", "اسم المقاول")], "🔍 ابحث برقم المقاول أو اسمه…", 1),
    "sup": ("الموردون", [("id", "رقم المورد"), ("name", "اسم المورد")], "🔍 ابحث برقم المورد أو اسمه…", 1),
    "wrk": ("العمّال", [("id", "رقم العامل"), ("name", "اسم العامل")], "🔍 ابحث برقم العامل أو اسمه…", 1),
    "cus": ("العملاء", [("id", "رقم العميل"), ("name", "اسم العميل")], "🔍 ابحث برقم العميل أو اسمه…", 1),
    # الوحدات (التقرير التفصيلي للمشروع، 10-أ): وحدات المشروع المختار، أو كلّ الوحدات بمشاريعها.
    "unt": ("الوحدات", [("id", "رقم الوحدة"), ("name", "اسم الوحدة"), ("project_name", "المشروع")],
            "🔍 ابحث باسم الوحدة أو المشروع…", 1),
    # العقارات (قسم العقارات — تقريرا 11-7): كود العقار واسمه ونوعه.
    "rlt": ("العقارات", [("property_code", "كود العقار"), ("name", "اسم العقار"), ("property_type", "نوع العقار")],
            "🔍 ابحث بكود العقار أو اسمه أو نوعه…", 1),
}


def cell(key: str, value: Any, row: dict) -> str:
    """تنسيق الخلايا: المبالغ بفواصل ومنزلتين، والتواريخ يوم/شهر/سنة، و«—» للعمود الذي لا يخصّ سطر الكشف."""
    if key in ("depit", "credit") and "src" in row:
        deposit_row = row["src"] in DEPOSIT_SOURCES
        if (key == "depit") != deposit_row:
            return "—"
    if key in MONEY_KEYS:
        return "" if value is None else fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value) if value is not None else ""
    if key in ("cheque_no", "nch", "party_name", "project_name", "description") and not value:
        return "—" if key != "description" else ""
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    return default_format(key, value, row)


class SearchCombo(QComboBox):
    """قائمة بالبحث أثناء الكتابة (يطابق أيّ جزء من الاسم)، والقيمة = رقم العنصر المختار (أو ``None``)."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMinimumContentsLength(18)
        completer = self.completer()
        completer.setFilterMode(Qt.MatchContains)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        self.lineEdit().editingFinished.connect(self._sync)
        self.addItem("", None)

    def set_items(self, rows: list[tuple[int, str]]) -> None:
        selected = self.currentData()
        self.blockSignals(True)
        self.clear()
        self.addItem("", None)
        for ref_id, name in rows:
            self.addItem(name or f"رقم {ref_id}", int(ref_id))
        index = self.findData(selected) if selected is not None else 0
        self.setCurrentIndex(max(index, 0))
        self.blockSignals(False)

    def _sync(self) -> None:
        text = self.currentText().strip()
        index = self.findText(text, Qt.MatchExactly) if text else 0
        if index >= 0 and index != self.currentIndex() and self.itemText(self.currentIndex()) != text:
            self.setCurrentIndex(index)

    def selected_id(self) -> int | None:
        """الرقم المختار دون رسائل (للعرض الفوري)؛ والنصّ الذي لا يطابق عنصرًا = ``None``."""
        text = self.currentText().strip()
        if not text:
            return None
        if self.currentIndex() > 0 and self.itemText(self.currentIndex()) == text:
            return self.itemData(self.currentIndex())
        index = self.findText(text, Qt.MatchExactly)
        return self.itemData(index) if index > 0 else None

    def value(self) -> int | None:
        """الرقم المختار؛ والنصّ المكتوب الذي لا يطابق اسمًا في القائمة خطأ واضح."""
        text = self.currentText().strip()
        if not text:
            return None
        ref_id = self.selected_id()
        if ref_id is None:
            raise BusinessError(f"{self.title}: اختر اسمًا من القائمة («{text}» غير موجود فيها).")
        return int(ref_id)

    def set_value(self, ref_id: Any, label: str = "") -> None:
        self.blockSignals(True)
        if not ref_id:
            self.setCurrentIndex(0)
            self.setEditText("")
        else:
            index = self.findData(int(ref_id))
            if index < 0:                                     # مرجع غير موجود (منقول من الأكسس)
                self.addItem(label or f"رقم {ref_id} (غير موجود)", int(ref_id))
                index = self.count() - 1
            self.setCurrentIndex(index)
        self.blockSignals(False)


class PickField(QWidget):
    """خانة اختيار بلا قائمة منسدلة (طلب المستخدم): نصّ للعرض فقط + 🔍 يفتح نافذة البحث المنبثقة + ✕ للمسح.

    القائمة لا تُحمَّل إلا عند فتح النافذة (``loader(kind)`` = استعلام واحد)، والنقر على النصّ أو Enter يفتحها
    أيضًا، وDelete يمسح الاختيار. ``row`` صفّ الاختيار من النافذة (للمشروع: عميله)، و``changed`` عند تغيّر
    الاختيار من المستخدم فقط (لا عند عرض سجلّ)."""

    changed = Signal()

    def __init__(self, title: str, kind: str, loader, parent: QWidget | None = None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.title, self.kind, self.loader = title, kind, loader
        self.ref_id: int | None = None
        self.row: dict | None = None
        self.dialog = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setReadOnly(True)
        self.edit.setCursor(Qt.PointingHandCursor)
        self.edit.setToolTip(f"{title}: انقر أو اضغط Enter للبحث · Delete للمسح")
        self.edit.installEventFilter(self)
        self.clear_button = QPushButton("✕")
        self.clear_button.setFixedSize(30, 34)
        self.clear_button.setCursor(Qt.PointingHandCursor)
        self.clear_button.setToolTip(f"مسح {title}")
        self.clear_button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{RED}; border:1px solid #F3C4C4; border-radius:6px; "
            "font-weight:900; } QPushButton:hover { background:#FEF2F2; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; background:#F8FAFC; }")
        self.clear_button.clicked.connect(self.clear)
        self.button = QPushButton("🔍")
        self.button.setFixedSize(36, 34)
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setToolTip(f"بحث — {title}")
        self.button.setStyleSheet(
            f"QPushButton {{ background:{GREEN}; color:#FFFFFF; border:none; border-radius:6px; }}"
            f"QPushButton:hover {{ background:{GREEN_DARK}; }} QPushButton:disabled {{ background:#E2E8F0; }}")
        self.button.clicked.connect(self.pick)
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.clear_button)
        layout.addWidget(self.button)
        self._sync_clear()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self.edit and self.isEnabled():
            if event.type() == QEvent.MouseButtonRelease:
                self.pick()
                return True
            if event.type() == QEvent.KeyPress:
                if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_F4):
                    self.pick()
                    return True
                if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                    self.clear()
                    return True
        return super().eventFilter(watched, event)

    def _sync_clear(self) -> None:
        self.clear_button.setEnabled(self.ref_id is not None)

    def _set(self, ref_id: Any, label: str, row: dict | None) -> None:
        self.ref_id = int(ref_id) if ref_id else None
        self.row = row if self.ref_id is not None else None
        self.edit.setText((label or f"رقم {ref_id} (غير موجود)") if self.ref_id is not None else "")
        self.edit.setCursorPosition(0)
        self._sync_clear()

    def set_value(self, ref_id: Any, label: str = "") -> None:
        """عرض اختيار محفوظ (دون إشارة ``changed``)؛ و0/``None`` = لا شيء كما في الأكسس."""
        self._set(ref_id, label, None)

    def choose(self, row: dict) -> None:
        """اختيار صفّ (من نافذة البحث) ← إشارة ``changed``."""
        self._set(row["id"], row.get("name") or "", row)
        self.changed.emit()

    def clear(self) -> None:
        if self.ref_id is None and not self.edit.text():
            return
        self._set(None, "", None)
        self.changed.emit()

    def pick(self) -> bool:
        """نافذة البحث المنبثقة: تُحمَّل قائمتها الآن فقط، والنقر المزدوج أو Enter يختار."""
        if not self.isEnabled():
            return False
        from app.ui.dialogs.lookup_dialog import LookupDialog

        try:
            rows = self.loader(self.kind)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل القائمة", exc)
            return False
        title, columns, hint, wide = PICK_LOOKUPS[self.kind]
        dialog = LookupDialog(title, columns, rows, cell, self)
        dialog.search.setPlaceholderText(hint)
        dialog.resize(1180, 680)
        wide_column(dialog.table, wide)
        if self.ref_id is not None:
            dialog.table.select_id(self.ref_id)
        self.dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            row = next((r for r in rows if r["id"] == dialog.selected_id), None)
            if row is not None:
                self.choose(row)
                return True
        return False

    # واجهة مشتركة مع ``SearchCombo``
    def selected_id(self) -> int | None:
        return self.ref_id

    def value(self) -> int | None:
        return self.ref_id

    def text(self) -> str:
        return self.edit.text().strip()

    currentText = text  # noqa: N815

    def setPlaceholderText(self, text: str) -> None:  # noqa: N802
        self.edit.setPlaceholderText(text)


def _type_style(color: str, bg: str) -> str:
    return (f"QPushButton {{ background:#F7F9FB; color:{TEXT_MUTED}; border:1px solid #D7DEE7; border-radius:6px; "
            "font-weight:900; padding:6px 10px; }"
            f"QPushButton:checked, QPushButton:checked:disabled {{ background:{bg}; color:{color}; "
            f"border:2px solid {color}; }}"
            "QPushButton:disabled { color:#A0A8B4; }")


class BankScreen(CustomersScreen):
    MODULE = "bank"
    TARGET = "bank"
    ATTACH_ENTITY = "biz.bank_transactions"           # المرفقات (المرحلة 8-ب)
    TITLE = "البنك"
    ICON = "🏦"
    FORM_TITLE = "بيانات الحركة"
    COLUMNS = LOOKUP_COLUMNS
    INITIAL_ROWS = INITIAL_ROWS
    MORE_STEP = MORE_STEP
    KINDS = ("statement", "parties", "projects", "months")

    def __init__(self, service: BankService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or BankService()
        self.account: dict[str, Any] = {}
        self.rows: dict[str, list[dict]] = {k: [] for k in self.KINDS}
        self.limits = dict(self.INITIAL_ROWS)
        self._employees_loaded = False
        self._filling = False
        BaseScreen.__init__(self, parent)
        self.setMinimumSize(1100, 700)
        self.load_account()
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل حركة
            self.load(self.table.rows[0]["id"])

    # ---- البناء ------------------------------------------------------------
    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.print_button = self._button("طباعة", "print", self.print_transaction)
        self.print_button.setVisible(self.has_action("print"))

    def build_form(self, box: QGroupBox) -> None:
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 10, 16, 8)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(7)
        self.number = QLineEdit()
        self.number.setReadOnly(True)
        self.number.setFocusPolicy(Qt.NoFocus)
        self.transaction_date = NullableDateEdit()
        self.deposit_button = QPushButton("⬇ إيداع")
        self.deposit_button.setStyleSheet(_type_style(GREEN, "#ECFDF3"))
        self.expense_button = QPushButton("⬆ مصروف")
        self.expense_button.setStyleSheet(_type_style(RED, "#FEF2F2"))
        self.type_group = QButtonGroup(self)
        self.type_group.setExclusive(True)
        for button in (self.deposit_button, self.expense_button):
            button.setCheckable(True)
            button.setFixedHeight(34)
            button.setCursor(Qt.PointingHandCursor)
            self.type_group.addButton(button)
        self.type_group.buttonToggled.connect(lambda _b, _c: self._apply_type())
        self.cheque_no = QLineEdit()
        self.cheque_no.setMaxLength(CHEQUE_MAX)
        self.amount = QLineEdit()
        self.amount.setMaxLength(20)
        self.description = QLineEdit()
        self.description.setMaxLength(DESCRIPTION_MAX)
        self.project = PickField("اسم المشروع", "prj", self.service.lookup)
        self.project.changed.connect(self._on_project_changed)
        self.project_lookup = self.project.button
        self.customer_name = QLineEdit()                 # «اسم العميل» — تلقائي من المشروع (للعرض)
        self.customer_name.setReadOnly(True)
        self.customer_name.setFocusPolicy(Qt.NoFocus)
        self.customer_name.setPlaceholderText(CUSTOMER_HINT)
        self.customer_name.setToolTip(CUSTOMER_HINT)
        self.customer_name.setStyleSheet("QLineEdit { background:#EEF2F6; }")
        self.contractor = PickField("اسم المقاول", "con", self.service.lookup)
        self.supplier = PickField("اسم المورد", "sup", self.service.lookup)
        self.worker = PickField("اسم العامل", "wrk", self.service.lookup)
        self.employee = SearchCombo("عامل الشركة")           # سجلّ واحد: قائمة منسدلة تُحمَّل عند «جديد/تعديل»
        self.party_fields: dict[str, Any] = {"contractor_id": self.contractor, "supplier_id": self.supplier,
                                             "worker_id": self.worker, "company_employee_id": self.employee}
        for field in (self.contractor, self.supplier, self.worker):
            field.changed.connect(self._update_impact)
        self.employee.currentIndexChanged.connect(lambda _i: self._update_impact())
        for edit in (self.description, self.cheque_no):
            edit.textChanged.connect(lambda _t: self._update_impact())
        self.impact_label = QLabel("")
        self.impact_label.setObjectName("impact")
        self.impact_label.setWordWrap(True)
        self.impact_label.setAlignment(RIGHT)
        self.impact_label.setStyleSheet(
            "QLabel#impact { background:#F0FAF4; border:1px dashed #9FD8B5; border-radius:6px; padding:5px 12px; "
            "color:#1F4D33; font-weight:800; }")

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"{text} <span style='color:{RED}'>*</span>" if required else text)
            widget.setAlignment(RIGHT)
            widget.setMinimumWidth(110)
            return widget

        type_cell = QHBoxLayout()
        type_cell.setSpacing(6)
        type_cell.addWidget(self.deposit_button, 1)
        type_cell.addWidget(self.expense_button, 1)
        rows = [((label("رقم"), self.number), (label("التاريخ", True), self.transaction_date)),
                ((label("نوع الحركة", True), type_cell), (label("رقم الشيك"), self.cheque_no)),
                ((label("المبلغ", True), self.amount), (label("بيان الحركة"), self.description)),
                ((label("اسم المشروع"), self.project), (label("اسم العميل"), self.customer_name)),
                ((label("اسم المقاول"), self.contractor), (label("اسم المورد"), self.supplier)),
                ((label("اسم العامل"), self.worker), (label("عامل الشركة"), self.employee))]
        for r, pairs in enumerate(rows):
            for c, (lbl, field) in enumerate(pairs):
                grid.addWidget(lbl, r, c * 2)
                if isinstance(field, QHBoxLayout):
                    grid.addLayout(field, r, c * 2 + 1)
                else:
                    grid.addWidget(field, r, c * 2 + 1)
        grid.addWidget(self.impact_label, len(rows), 0, 1, 4)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

    def _build_account_box(self) -> QGroupBox:
        box = QGroupBox("حساب البنك")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.deposits_card = MoveCard("الإيداعات", GREEN)
        self.expenses_card = MoveCard("مصروفات البنك", AMBER)
        self.cash_card = MoveCard("المدفوع نقدًا مع الفواتير", PURPLE)
        self.balance_card = MoveCard("رصيد البنك", GREEN, "#ECFDF3", "#B7E4C7")
        for card in (self.deposits_card, self.expenses_card, self.cash_card, self.balance_card):
            cards.addWidget(card, 1)
        self.statement_button = QPushButton("📄 كشف حساب البنك")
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
        self.statement_table = DataTable(STATEMENT_COLUMNS, formatter=cell)
        self.statement_table.doubleClicked.connect(lambda _i: self._open_statement_row())
        self.statement_table.setToolTip("نقر مزدوج = فتح حركة البنك")
        wide_column(self.statement_table, 6)
        self.parties_table = DataTable(PARTY_COLUMNS, formatter=cell)
        wide_column(self.parties_table, 1)
        self.projects_table = DataTable(PROJECT_COLUMNS, formatter=cell)
        wide_column(self.projects_table, 0)
        self.months_table = DataTable(MONTH_COLUMNS, formatter=cell)
        stretch_columns(self.months_table)
        self.shown_labels: dict[str, QLabel] = {}
        self.more_buttons: dict[str, QPushButton] = {}
        for kind in self.KINDS:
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
        self.summary_note.setWordWrap(True)
        summary_layout.addWidget(self.summary_note)
        self.tabs.addTab(summary_page, "⚖ ملخّص الحساب")
        layout.addWidget(self.tabs, 1)
        self._set_tab_titles()
        self._update_more()
        return box

    # ---- القوائم (عند الطلب فقط) ------------------------------------------------------
    def _load_employees(self) -> None:
        """قائمة «عامل الشركة» (سجلّ واحد) تُحمَّل عند أوّل «جديد/تعديل» لا عند فتح الشاشة."""
        if self._employees_loaded:
            return
        try:
            rows = self.service.lookup("emp")
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل القائمة", exc)
            return
        self.employee.set_items([(r["id"], r["name"]) for r in rows])
        self._employees_loaded = True

    def _on_project_changed(self) -> None:
        """تغيير المشروع في «جديد/تعديل»: العميل = عميل المشروع (``z4_AfterUpdate`` في الأكسس)."""
        if self._filling or self.mode not in ("new", "edit"):
            return
        self.customer_name.setText((self.project.row or {}).get("customer_name") or "")
        self._update_impact()

    def open_project_lookup(self) -> None:
        if self.mode in ("new", "edit"):
            self.project.pick()

    # ---- نوع الحركة وأثرها ----------------------------------------------------------
    def is_expense(self) -> bool | None:
        if self.expense_button.isChecked():
            return True
        if self.deposit_button.isChecked():
            return False
        return None

    def _set_type(self, is_expense: bool | None) -> None:
        self.type_group.setExclusive(False)
        self.deposit_button.setChecked(is_expense is False)
        self.expense_button.setChecked(is_expense is True)
        self.type_group.setExclusive(True)
        self._apply_type()

    def _apply_type(self) -> None:
        """الإيداع لا جهة له غير العميل: خانات المقاول والمورد والعامل وعامل الشركة للمصروف فقط."""
        expense = self.is_expense() is not False
        editing = self.mode in ("new", "edit")
        for field in self.party_fields.values():
            if editing and not expense and not self._filling:
                field.set_value(None)
            field.setEnabled(editing and expense)
            placeholder = "" if expense else EXPENSE_ONLY
            if isinstance(field, PickField):
                field.setPlaceholderText(placeholder)
            else:
                field.lineEdit().setPlaceholderText(placeholder)
        self._update_impact()

    def form_record(self) -> dict[str, Any]:
        """ما في النموذج الآن (للأثر في الحسابات) — دون رسائل خطأ."""
        record: dict[str, Any] = {"is_expense": self.is_expense(), "description": self.description.text(),
                                  "cheque_no": self.cheque_no.text(), "project_id": self.project.selected_id(),
                                  "project_name": self.project.text(),
                                  "customer_id": 1 if self.customer_name.text().strip() else 0,
                                  "customer_name": self.customer_name.text().strip()}
        for key, field in self.party_fields.items():
            record[key] = field.selected_id()
        record["contractor_name"] = self.contractor.text()
        record["supplier_name"] = self.supplier.text()
        record["worker_name"] = self.worker.text()
        return record

    def _update_impact(self) -> None:
        if not hasattr(self, "impact_label"):
            return
        record = self.form_record()
        if record["is_expense"] is None:
            self.impact_label.setText("↩ أثر الحركة: اختر نوع الحركة (إيداع أو مصروف).")
            return
        self.impact_label.setText("↩ أثر الحركة: " + " · ".join(impact(record)))

    # ---- التبويبات ---------------------------------------------------------------
    def _totals(self) -> dict[str, int]:
        a = self.account or {}
        return {"statement": int(a.get("lines_count") or 0), "parties": int(a.get("parties_count") or 0),
                "projects": int(a.get("projects_count") or 0), "months": int(a.get("months_count") or 0)}

    def _set_tab_titles(self) -> None:
        totals = self._totals()
        self.tabs.setTabText(0, f"📄 كشف البنك ({totals['statement']:,})")
        self.tabs.setTabText(1, f"👥 حسب الجهة ({totals['parties']})")
        self.tabs.setTabText(2, f"🏗 حسب المشروع ({totals['projects']})")
        self.tabs.setTabText(3, f"📅 حسب الشهر ({totals['months']})")

    def _update_more(self) -> None:
        totals = self._totals()
        for kind in self.KINDS:
            rows, total = self.rows[kind], totals[kind]
            self.shown_labels[kind].setText(f"يُعرض {len(rows):,} من {total:,}" if total else "")
            self.more_buttons[kind].setVisible(len(rows) < total)

    def _fetch(self, kind: str, _record_id: int | None = None) -> list[dict]:
        limit = self.limits[kind]
        if kind == "statement":
            return self.service.statement_page(limit)
        return {"parties": self.service.by_party, "projects": self.service.by_project,
                "months": self.service.by_month}[kind](limit)

    def _table(self, kind: str) -> DataTable:
        return {"statement": self.statement_table, "parties": self.parties_table,
                "projects": self.projects_table, "months": self.months_table}[kind]

    def show_more(self, kind: str) -> None:
        self.limits[kind] += self.MORE_STEP
        try:
            rows = self._fetch(kind)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل حساب البنك", exc)
            return
        self.rows[kind] = rows
        self._table(kind).set_rows(rows)
        self._highlight_current()
        self._update_more()

    def _highlight_current(self) -> None:
        self.statement_table.blockSignals(True)
        if self.current_id is None or not self.statement_table.select_id(self.current_id):
            self.statement_table.clearSelection()
        self.statement_table.blockSignals(False)

    def _open_statement_row(self) -> None:
        row = self.statement_table.current_row_data()
        if row and self.mode == "view" and row.get("src") in ("DEP", "EXP") and row["ref_id"] != self.current_id:
            self.load(int(row["ref_id"]))
            self.table.select_id(int(row["ref_id"]))

    # ---- حساب البنك -------------------------------------------------------------
    def load_account(self, _record: Any = None) -> None:
        """بطاقات «حساب البنك» وتبويباته — للبنك كلّه (UUHissapBank)، لا للحركة المعروضة."""
        self.limits = dict(self.INITIAL_ROWS)
        try:
            account = self.service.account_summary()
            rows = {kind: self._fetch(kind) for kind in self.KINDS}
            breakdown = self.service.breakdown()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل حساب البنك", exc)
            return
        self.account, self.rows = account, rows
        opening = f" · رصيد أوّل المدّة {fmt_money(account['opening'])}"
        self.deposits_card.set(fmt_money(account["deposits"]), f"{account['deposits_count']} إيداعًا{opening}")
        self.expenses_card.set(fmt_money(account["expenses"]), f"{account['expenses_count']} حركة مصروف")
        self.cash_card.set(fmt_money(account["cash"]),
                           f"{account['cash_count']} فاتورة: مقاولون {account['cash_contractors_count']} · "
                           f"عمّال {account['cash_workers_count']} · مشتريات {account['cash_purchases_count']}")
        self.balance_card.set(fmt_money(account["balance"]), "الإيداعات − المسحوبات")
        for kind in self.KINDS:
            self._table(kind).set_rows(rows[kind])
        wide_column(self.statement_table, 6)
        self.summary_table.set_rows(breakdown)
        self.summary_note.setText(
            f"الإيداعات {fmt_money(account['depit'])} (رصيد أوّل المدّة + إيداعات البنك) − المسحوبات "
            f"{fmt_money(account['credit'])} (مصروفات البنك + المدفوع نقدًا مع الفواتير) = رصيد البنك "
            f"{fmt_money(account['balance'])}")
        self._set_tab_titles()
        self._update_more()
        self._highlight_current()

    def show_statement(self, _project: Any = None) -> None:
        dialog = BankStatementDialog(self)
        self.statement_dialog = dialog
        dialog.exec()

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.transaction_date, self.deposit_button, self.expense_button, self.cheque_no, self.amount,
                self.description, self.project, *self.party_fields.values()]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_transactions()

    def lookup_rows(self) -> list[dict]:
        return list(self.table.rows) or self.service.list_transactions()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_transaction(int(record_id))

    def fill_form(self, record: dict) -> None:
        self._filling = True
        try:
            self.number.setText(str(record.get("id") or ""))
            self.transaction_date.set_value(record.get("transaction_date"))
            self._set_type(bool(record.get("is_expense")))
            self.cheque_no.setText(record.get("cheque_no") or "")
            self.amount.setText(fmt_money(record.get("amount") or 0))
            self.description.setText(record.get("description") or "")
            self.project.set_value(record.get("project_id"), record.get("project_name") or "")
            self.customer_name.setText(record.get("customer_name") or "")
            names = {"contractor_id": "contractor_name", "supplier_id": "supplier_name", "worker_id": "worker_name",
                     "company_employee_id": "employee_name"}
            for key, field in self.party_fields.items():
                field.set_value(record.get(key), record.get(names[key]) or "")
        finally:
            self._filling = False
        self._update_impact()
        self._highlight_current()

    def clear_form(self) -> None:
        self._filling = True
        try:
            self.number.clear()
            self.transaction_date.set_value(None)
            self._set_type(None)
            for edit in (self.cheque_no, self.amount, self.description, self.customer_name):
                edit.clear()
            self.project.set_value(None)
            for field in self.party_fields.values():
                field.set_value(None)
        finally:
            self._filling = False
        self._update_impact()
        self._highlight_current()

    def new_record(self) -> None:
        super().new_record()
        if self.mode == "new":
            self.transaction_date.set_value(dt.date.today())    # كـ ``Date()`` في الأكسس
            self._set_type(True)                                 # خانة «مصروف» افتراضيًّا نعم في الشاشة

    def collect(self) -> dict:
        data: dict[str, Any] = {"transaction_date": self.transaction_date.value(), "is_expense": self.is_expense(),
                                "amount": self.amount.text(), "cheque_no": self.cheque_no.text(),
                                "description": self.description.text(), "project_id": self.project.value()}
        for key, field in self.party_fields.items():
            data[key] = field.value()
        return data

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            saved = self.service.create_transaction(payload)
        else:
            self.service.update_transaction(int(record_id), payload, expected_version=self.current_version)
            saved = int(record_id)
        self.load_account()                                    # الحساب للبنك كلّه: يتحدّث بعد كلّ حفظ
        return saved

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_transaction(int(record_id), expected_version=self.current_version)
        self.load_account()

    def delete(self) -> None:
        """الحذف بتأكيد «هل تريد حذف حركة البنك؟» (رسالة الأكسس: «هل تريد حذف العملية»)."""
        if self.current_id is None or not self.can("delete"):
            return
        if not messages.ask_yes_no(self, "تأكيد الحذف", "هل تريد حذف حركة البنك؟" + self.attachments_delete_note()):
            return
        index = self._position()
        try:
            self.delete_record(self.current_id)
        except Exception as exc:  # noqa: BLE001
            self.report_error("تعذّر الحذف", exc)
            return
        self.show_empty()
        self.refresh_list()
        if self.table.rows:                                  # بعد الحذف: التالية (أو الأخيرة)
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
            self._load_employees()
        self._apply_type()
        if editing:
            self.amount.setFocus()

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and self.current_id is not None and self.can("print"))
        self.statement_button.setEnabled(idle)
        self._update_navigation()

    def refresh_screen(self) -> None:
        if self.mode == "view":
            self._employees_loaded = False                    # تُعاد قائمة عامل الشركة عند «جديد/تعديل» التالي
            self.load_account()
        super().refresh_screen()

    def save(self) -> None:
        """قبل سؤال الحفظ: التحقّق (والخدمة تتحقّق مرّة أخرى داخل المعاملة)، ثم التنبيهات بتأكيد."""
        if self.mode in ("new", "edit"):
            try:
                data = self.collect()
                self.service._clean(data)
            except BusinessError as exc:
                messages.show_error(self, "تعذّر الحفظ", exc)
                return
            for text in self.service.warnings(data):
                if not messages.ask_yes_no(self, "تنبيه", f"{text}\n\nهل تريد المتابعة؟"):
                    return
        super().save()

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
        dialog.search.setPlaceholderText(
            "🔍 ابحث بالرقم أو التاريخ أو النوع أو رقم الشيك أو المبلغ أو المشروع أو الجهة أو البيان…")
        dialog.resize(1250, 700)
        wide_column(dialog.table, 7)                          # البيان يأخذ العرض الباقي
        dialog.search.textChanged.connect(lambda _t: wide_column(dialog.table, 7))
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
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "البنك.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, self.TITLE, EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّرت {len(rows)} حركة بنك.")
        return True

    def print_html(self) -> str:
        """«إشعار حركة بنك»: بيانات الحركة، وأثرها في الحسابات، ورصيد البنك (لم تكن في الأكسس)."""
        record = self.current_record or {}
        esc = lambda v: html.escape(str(v if v not in (None, "") else "—"))  # noqa: E731
        kind = "مصروف" if record.get("is_expense") else "إيداع"
        fields = [("رقم الحركة", record.get("id")), ("التاريخ", fmt_date(record.get("transaction_date"))),
                  ("نوع الحركة", kind), ("رقم الشيك", record.get("cheque_no")),
                  ("المبلغ", fmt_money(record.get("amount") or 0)), ("بيان الحركة", record.get("description")),
                  ("اسم المشروع", record.get("project_name")), ("اسم العميل", record.get("customer_name"))]
        if record.get("is_expense"):
            fields += [("اسم المقاول", record.get("contractor_name")), ("اسم المورد", record.get("supplier_name")),
                       ("اسم العامل", record.get("worker_name")), ("عامل الشركة", record.get("employee_name"))]
        info_rows = "".join(f"<tr><th width='28%'>{t}</th><td>{esc(v)}</td></tr>" for t, v in fields)
        effect = "".join(f"<li>{esc(t)}</li>" for t in impact(record))
        a = self.account or {}
        table = '<table border="1" cellspacing="0" cellpadding="5" width="100%">'
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{GREEN}">إشعار حركة بنك — {esc(kind)}</h2>
        {table}{info_rows}</table>
        <h3 style="color:{GREEN}">أثر الحركة في الحسابات</h3>
        <ul>{effect}</ul>
        <h3 style="color:{GREEN}">حساب البنك</h3>
        {table}
          <tr><th>الإيداعات</th><th>المسحوبات</th><th>رصيد البنك</th></tr>
          <tr><td>{fmt_money(a.get('depit'))}</td><td>{fmt_money(a.get('credit'))}</td>
              <td>{fmt_money(a.get('balance'))}</td></tr></table>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def pdf_name(self) -> str:
        record = self.current_record or {}
        kind = "مصروف" if record.get("is_expense") else "إيداع"
        return f"إشعار حركة بنك {record.get('id', '')} - {kind}.pdf"

    def write_pdf(self, path: Path, page: str | None = None) -> None:
        write_html_pdf(page if page is not None else self.print_html(), path)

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
        messages.info(self, "حفظ PDF", f"حُفظ إشعار حركة البنك في:\n{path}")

    def print_transaction(self) -> None:
        if self.current_id is None or not self.can("print"):
            return
        try:
            page = self.print_html()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "طباعة", exc)
            return
        self.preview_dialog = preview_html(self, "إشعار حركة بنك", page, self.save_pdf)


def write_html_pdf(page: str, path: Path) -> None:
    from PySide6.QtPrintSupport import QPrinter

    document = QTextDocument()
    document.setHtml(page)
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(str(path))
    document.print_(printer)


def preview_html(parent: QWidget, title: str, page: str, save_pdf) -> QWidget:  # noqa: ANN001
    """معاينة الطباعة مع «📄 حفظ PDF» في شريطها."""
    from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter

    document = QTextDocument()
    document.setHtml(page)
    printer = QPrinter(QPrinter.HighResolution)
    preview = QPrintPreviewDialog(printer, parent)
    preview.setWindowTitle(f"معاينة الطباعة — {title}")
    preview.paintRequested.connect(document.print_)
    bar = preview.findChild(QToolBar)
    if bar is not None:
        bar.addSeparator()
        bar.addAction("📄 حفظ PDF", save_pdf)
    preview.resize(1000, 760)
    preview.exec()
    return preview


class BankStatementDialog(QDialog):
    """«كشف حساب البنك» (AccBank ← HissapPank ← UUHissapBank): التصفية بالتاريخ والمشروع والعميل والمقاول
    والمورد والعامل، وأعمدة التقرير، ورصيد تراكمي، والإيداعات والمسحوبات والمتبقّي، والطباعة وPDF.
    والتصفية بالجهات نصّ + 🔍 نافذة بحث منبثقة تُحمَّل عند فتحها فقط (كخانات الشاشة)."""

    def __init__(self, screen: QWidget, service: BankService | None = None, can_print: bool | None = None) -> None:
        """``screen`` الشاشة الأمّ؛ و``service``/``can_print`` لمن يفتحها من شاشة أخرى (رصيد أوّل المدّة للبنك)."""
        super().__init__(screen)
        self.screen = screen
        self.service = service or screen.service
        self.can_print = screen.can("print") if can_print is None else can_print
        self.rows: list[dict] = []
        self.setWindowTitle("كشف حساب البنك")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1320, 720)
        layout = QVBoxLayout(self)
        heading = QLabel("كشف حساب البنك")
        heading.setStyleSheet(f"color:{GREEN}; font-size:18px; font-weight:900;")
        layout.addWidget(heading)
        filters = QFrame()
        filters.setObjectName("filters")
        filters.setStyleSheet(f"QFrame#filters {{ background:#FFFFFF; border:1px solid {BORDER_CARD}; "
                              "border-radius:7px; }")
        grid = QGridLayout(filters)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setHorizontalSpacing(10)
        self.date_from = NullableDateEdit()
        self.date_to = NullableDateEdit()
        loader = self.service.lookup
        self.project = PickField("المشروع", "prj", loader)
        self.customer = PickField("العميل", "cus", loader)
        self.contractor = PickField("المقاول", "con", loader)
        self.supplier = PickField("المورد", "sup", loader)
        self.worker = PickField("العامل", "wrk", loader)
        for field in (self.project, self.customer, self.contractor, self.supplier, self.worker):
            field.setPlaceholderText(ALL_TEXT)
        pairs = [("من تاريخ", self.date_from), ("إلى تاريخ", self.date_to), ("المشروع", self.project),
                 ("العميل", self.customer), ("المقاول", self.contractor), ("المورد", self.supplier),
                 ("العامل", self.worker)]
        for index, (text, widget) in enumerate(pairs):
            lbl = QLabel(text)
            lbl.setAlignment(RIGHT)
            grid.addWidget(lbl, index // 4, (index % 4) * 2)
            grid.addWidget(widget, index // 4, (index % 4) * 2 + 1)
        buttons = QHBoxLayout()
        self.show_button = QPushButton("عرض")
        self.show_button.setStyleSheet(toolbar_button_style("primary"))
        self.show_button.clicked.connect(self.reload)
        self.clear_button = QPushButton("مسح التصفية")
        self.clear_button.setStyleSheet(toolbar_button_style("refresh"))
        self.clear_button.clicked.connect(self.clear_filters)
        self.print_button = QPushButton("🖨 طباعة")
        self.print_button.setStyleSheet(toolbar_button_style("print"))
        self.print_button.clicked.connect(self.print_statement)
        self.print_button.setEnabled(self.can_print)
        for button in (self.show_button, self.clear_button, self.print_button):
            button.setFixedHeight(36)
            buttons.addWidget(button)
        grid.addLayout(buttons, 1, 6, 1, 2)
        layout.addWidget(filters)
        self.table = DataTable(REPORT_COLUMNS, formatter=cell)
        layout.addWidget(self.table, 1)
        self.footer = QLabel("")
        self.footer.setStyleSheet(f"color:{TEXT}; font-weight:900; font-size:14px;")
        layout.addWidget(self.footer)
        align_form_right(filters)
        self.reload()

    def filters(self) -> dict[str, Any]:
        return {"date_from": self.date_from.value(), "date_to": self.date_to.value(),
                "project_id": self.project.value(), "customer_id": self.customer.value(),
                "contractor_id": self.contractor.value(), "supplier_id": self.supplier.value(),
                "worker_id": self.worker.value()}

    def clear_filters(self) -> None:
        for edit in (self.date_from, self.date_to):
            edit.set_value(None)
        for field in (self.project, self.customer, self.contractor, self.supplier, self.worker):
            field.set_value(None)
        self.reload()

    def reload(self) -> None:
        try:
            self.rows = self.service.statement(self.filters())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف حساب البنك", exc)
            return
        self.table.set_rows(self.rows)
        wide_column(self.table, 6)
        depit = sum(r["depit"] for r in self.rows)
        credit = sum(r["credit"] for r in self.rows)
        self.totals = (depit, credit)
        self.footer.setText(f"عدد الحركات: {len(self.rows):,}   ·   الإيداعات: {fmt_money(depit)}   ·   "
                            f"المسحوبات: {fmt_money(credit)}   ·   المتبقى: {fmt_money(depit - credit)}")

    def print_html(self) -> str:
        esc = lambda v: html.escape(str(v if v not in (None, "") else ""))  # noqa: E731
        f = self.filters()
        names = [("من تاريخ", fmt_date(f["date_from"])), ("إلى تاريخ", fmt_date(f["date_to"])),
                 ("المشروع", self.project.text()), ("العميل", self.customer.text()),
                 ("المقاول", self.contractor.text()), ("المورد", self.supplier.text()),
                 ("العامل", self.worker.text())]
        criteria = " · ".join(f"{t}: {esc(v)}" for t, v in names if v) or "الكلّ"
        lines = "".join(
            "<tr>" + "".join(f"<td>{esc(cell(k, r.get(k), r))}</td>" for k, _t in REPORT_COLUMNS) + "</tr>"
            for r in self.rows)
        head = "".join(f"<th>{t}</th>" for _k, t in REPORT_COLUMNS)
        depit, credit = self.totals
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold; font-size:9pt;">
        <h2 style="color:{GREEN}">كشف حساب البنك</h2>
        <p>عوامل البحث: {criteria}</p>
        <table border="1" cellspacing="0" cellpadding="4">
          <tr><th>الإيداعات</th><td>{fmt_money(depit)}</td></tr>
          <tr><th>المسحوبات</th><td>{fmt_money(credit)}</td></tr>
          <tr><th>المتبقى</th><td>{fmt_money(depit - credit)}</td></tr></table><br>
        <table border="1" cellspacing="0" cellpadding="3" width="100%"><tr>{head}</tr>{lines}</table>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def save_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "حفظ PDF", "كشف حساب البنك.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            write_html_pdf(self.print_html(), Path(path))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حفظ PDF", exc)
            return
        messages.info(self, "حفظ PDF", f"حُفظ كشف حساب البنك في:\n{path}")

    def print_statement(self) -> None:
        if not self.can_print:
            return
        self.preview_dialog = preview_html(self, "كشف حساب البنك", self.print_html(), self.save_pdf)


__all__ = ["BankScreen", "BankStatementDialog", "PickField", "SearchCombo"]
