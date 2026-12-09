"""شاشة «الإيصال» (سند صرف) — بتصميم شاشات البيانات الأساسية المعتمدة (الموردون/العملاء/البنك)، ويختلف المحتوى فقط.

```
┌ ترويسة خضراء: 🧾 الإيصال (سند صرف) ······························ المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][🖨 طباعة][خروج]  [الأول][السابق] 739 من 739 [التالي][الأخير] (عرض) │
├ بيانات السند ─────────────────────────────────────────────────────────────────┤
│ رقم السند* (تلقائي: أكبر رقم + 1) · التاريخ* · دفعنا إلى* [✕][🔍] · المبلغ*              │
│ نوع الدفع [نقدًا|شيك] · مسحوب على (للشيك فقط) · وذلك عن [🔍] · المبلغ كتابةً (تفقيط الأكسس) │
│ ℹ السند مستقلّ كالأكسس                                                                  │
├ الإيصالات ────────────────────────────────────────────────────────────────────┤
│ [إيصالات المستلم] [إيصالات الشهر] [كلّ الإيصالات] [حسب نوع الدفع]                       │
│ تبويبات: إيصالات المستلم · آخر الإيصالات · حسب المستلم · حسب الشهر                       │
└───────────────────────────────────────────────────────────────────────────────┘
```

* الأكسس: النموذج ``SanadSup`` «ايصال» على ``tbSanad`` (زرّ «الإيصال» ``Command910``). الصورة المعتمدة:
  ``design_review/receipt/mockup.png``.
* «دفعنا إلى» و«وذلك عن» نصّ يُكتب مباشرةً + 🔍 نافذة بحث منبثقة بالأسماء/البيانات السابقة (كقائمة ``txtcus`` في
  الأكسس، وطلب المستخدم: نوافذ بحث لا قوائم منسدلة). ونوع الدفع زرّان «نقدًا» / «شيك»، و«مسحوب على» للشيك فقط.
* **«المبلغ كتابةً»** يتحدّث مع المبلغ بدالّة الأكسس ``NoToTxt`` (``tafqit``) — النصّ نفسه الذي سيُطبع في السند.
* **طباعة السند (المرحلة 9-ب):** بالتصميم 2 «كحلي ومرجاني» بقرار المستخدم (2026-12-03، بدل «تصميم الأكسس بالضبط») عبر نافذة «ما الذي يظهر في الطباعة؟» ثم معاينة / طباعة / حفظ PDF.
* قائمة السندات (للتنقّل و F1) تُحمَّل باستعلام واحد عند الفتح وبعد الحفظ والحذف والتحديث، ومنها تُحسب البطاقات
  والتبويبات ونوافذ البحث دون استعلامات؛ فالتنقّل بين السندات = استعلام واحد (مهمّ عبر الشبكة).
* **دون مرفقات** (المرحلة 8-ب). والجدول الخفيّ ``self.table`` يحمل السندات بالترتيب ولا يظهر.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.receipt_service import (
    CASH,
    CHEQUE,
    DESCRIPTION_MAX,
    DRAWN_ON_MAX,
    PAID_TO_MAX,
    ReceiptService,
)
from app.ui.common import html_print, messages
from app.ui.common.print_choices import (
    PDF,
    PREVIEW,
    ChoiceItem,
    ChoiceSection,
    PrintChoiceDialog,
    PrintChoices,
)
from app.ui.common.voucher_print import VoucherPrint, build_voucher_html
from app.ui.common.base_screen import RIGHT, BaseScreen, export_rows_to_excel
from app.ui.common.data_table import DataTable, default_format
from app.ui.common.theme import BORDER_CARD, GREEN, GREEN_DARK, RED, TEXT, TEXT_MUTED
from app.ui.screens.customers_screen import BLUE, CustomersScreen
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_items_screen import MoveCard
from app.ui.screens.suppliers_screen import fmt_date, fmt_money, wide_column

TEAL = "#0F766E"
LOOKUP_COLUMNS = [("voucher_no", "رقم السند"), ("voucher_date", "التاريخ"), ("paid_to", "دفعنا إلى"),
                  ("amount", "المبلغ"), ("method_text", "نوع الدفع"), ("drawn_on", "مسحوب على"),
                  ("description", "وذلك عن")]
VOUCHER_COLUMNS = [("voucher_no", "رقم السند"), ("voucher_date", "التاريخ"), ("amount", "المبلغ"),
                   ("method_text", "نوع الدفع"), ("drawn_on", "مسحوب على"), ("description", "وذلك عن")]
LATEST_COLUMNS = [("voucher_no", "رقم السند"), ("voucher_date", "التاريخ"), ("paid_to", "دفعنا إلى"),
                  ("amount", "المبلغ"), ("method_text", "نوع الدفع"), ("description", "وذلك عن")]
PAYEE_COLUMNS = [("name", "دفعنا إلى"), ("count", "عدد الإيصالات"), ("total", "المجموع"), ("last_date", "آخر إيصال")]
MONTH_COLUMNS = [("month_text", "الشهر"), ("count", "عدد الإيصالات"), ("cash_total", "نقدًا"), ("cheque_total", "شيك"),
                 ("total", "المجموع")]
DESCRIPTION_COLUMNS = [("description", "وذلك عن"), ("count", "عدد المرّات"), ("last_date", "آخر مرّة")]
EXPORT_COLUMNS = [("voucher_no", "رقم السند"), ("voucher_date", "التاريخ"), ("paid_to", "دفعنا إلى"),
                  ("amount", "المبلغ"), ("words", "المبلغ كتابةً"), ("method_text", "نوع الدفع"),
                  ("drawn_on", "مسحوب على"), ("description", "وذلك عن")]
MONEY_KEYS = {"amount", "total", "cash_total", "cheque_total"}
DATE_KEYS = {"voucher_date", "last_date"}
# تحميل جزئي للتبويبات (5 ثم +5، وآخر الإيصالات 15)؛ والبيانات كلّها من قائمة السندات فلا استعلامات.
INITIAL_ROWS = {"payee": 5, "latest": 15, "payees": 5, "months": 5}
MORE_STEP = 5
NUMBER_HINT = "تلقائي: أكبر رقم + 1"
CHEQUE_ONLY = "— للشيك فقط (البنك ورقم الشيك) —"
WORDS_TAG = "تفقيط الأكسس — كما يُطبع في السند"
PRINT_SECTIONS = (ChoiceSection("fields", "بيانات السند", "🧾", (
    ChoiceItem("voucher_no", "رقم السند"), ChoiceItem("voucher_date", "التاريخ"), ChoiceItem("paid_to", "دفعنا إلى"),
    ChoiceItem("method", "نقدًا / شيك"), ChoiceItem("drawn_on", "مسحوبًا على"), ChoiceItem("amount", "المبلغ", True),
    ChoiceItem("words", "المبلغ كتابةً"), ChoiceItem("description", "وذلك عبارة عن"),
    ChoiceItem("signatures", "التوقيعات"))),)
INFO_TEXT = ("ℹ <b style='color:#137A38'>السند مستقلّ كالأكسس:</b> لا يدخل كشف حساب البنك ولا حسابات المقاولين "
             "والعمّال والموردين والعملاء — و<b style='color:#137A38'>طباعته بتصميم الأكسس بالضبط</b> "
             "(سند صرف / Payment Voucher) في مرحلة الطباعة.")


def cell(key: str, value: Any, row: dict) -> str:
    """تنسيق الخلايا: المبالغ بفواصل ومنزلتين، والتواريخ يوم/شهر/سنة، و«—» لـ«مسحوب على» الفارغ."""
    if key in MONEY_KEYS:
        return "" if value is None else fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value) if value is not None else ""
    if key == "drawn_on" and not value:
        return "—"
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    return default_format(key, value, row)


class TextPickField(QWidget):
    """نصّ يُكتب مباشرةً + ✕ للمسح + 🔍 نافذة بحث منبثقة بالقيم السابقة (``rows()`` دون استعلام)؛ والاختيار يضع
    ``row[value_key]`` في الخانة. ``changed`` عند كلّ تغيّر في النصّ."""

    changed = Signal()

    def __init__(self, title: str, columns: list[tuple[str, str]], value_key: str,
                 rows: Callable[[], list[dict]], hint: str, max_length: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title, self.columns, self.value_key, self.rows, self.hint = title, columns, value_key, rows, hint
        self.dialog = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setMaxLength(max_length)
        self.edit.textChanged.connect(lambda _t: self.changed.emit())
        self.clear_button = QPushButton("✕")
        self.clear_button.setFixedSize(30, 34)
        self.clear_button.setCursor(Qt.PointingHandCursor)
        self.clear_button.setToolTip(f"مسح {title}")
        self.clear_button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{RED}; border:1px solid #F3C4C4; border-radius:6px; "
            "font-weight:900; } QPushButton:hover { background:#FEF2F2; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; background:#F8FAFC; }")
        self.clear_button.clicked.connect(self.edit.clear)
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

    def pick(self) -> bool:
        if not self.isEnabled():
            return False
        from app.ui.dialogs.lookup_dialog import LookupDialog

        rows = self.rows()
        dialog = LookupDialog(self.title, self.columns, rows, cell, self)
        dialog.search.setPlaceholderText(self.hint)
        dialog.resize(1180, 680)
        wide_column(dialog.table, 0)
        dialog.search.textChanged.connect(lambda _t: wide_column(dialog.table, 0))
        current = self.text()
        if current:
            dialog.table.select_id(current)
        self.dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            row = next((r for r in rows if r["id"] == dialog.selected_id), None)
            if row is not None:
                self.setText(str(row.get(self.value_key) or ""))
                return True
        return False

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, text: str) -> None:  # noqa: N802
        self.edit.setText(text or "")
        self.edit.setCursorPosition(0)

    def clear(self) -> None:
        self.edit.clear()

    def setPlaceholderText(self, text: str) -> None:  # noqa: N802
        self.edit.setPlaceholderText(text)


def _method_style(color: str, bg: str) -> str:
    return (f"QPushButton {{ background:#F7F9FB; color:{TEXT_MUTED}; border:1px solid #D7DEE7; border-radius:6px; "
            "font-weight:900; padding:6px 10px; }"
            f"QPushButton:checked, QPushButton:checked:disabled {{ background:{bg}; color:{color}; "
            f"border:2px solid {color}; }}"
            "QPushButton:disabled { color:#A0A8B4; }")


class ReceiptScreen(CustomersScreen):
    MODULE = "bank"
    TARGET = "receipt"
    ATTACH_ENTITY = "biz.payment_vouchers"           # المرفقات (المرحلة 8-ب)
    TITLE = "الإيصال (سند صرف)"
    ICON = "🧾"
    FORM_TITLE = "بيانات السند"
    COLUMNS = LOOKUP_COLUMNS
    INITIAL_ROWS = INITIAL_ROWS
    MORE_STEP = MORE_STEP
    KINDS = ("payee", "latest", "payees", "months")

    def __init__(self, service: ReceiptService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or ReceiptService()
        self.summary: dict[str, Any] = {}
        self.groups: dict[str, list[dict]] = {k: [] for k in self.KINDS}    # كلّ صفوف التبويب
        self.limits = dict(self.INITIAL_ROWS)
        self._filling = False
        BaseScreen.__init__(self, parent)
        self.setMinimumSize(1100, 700)
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل سند
            self.load(self.table.rows[0]["id"])

    # ---- البناء ------------------------------------------------------------
    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.print_button = self._button("🖨 طباعة", "print", self.print_voucher)
        self.print_button.setToolTip("طباعة سند الصرف: معاينة / طباعة / حفظ PDF")
        self.print_button.setVisible(self.has_action("print"))

    def build_form(self, box: QGroupBox) -> None:
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 10, 16, 8)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(7)
        self.voucher_no = QLineEdit()
        self.voucher_no.setMaxLength(9)
        self.number_tag = QLabel(NUMBER_HINT)
        self.number_tag.setStyleSheet(
            f"background:#ECFDF3; color:{GREEN}; border:1px solid #B7E4C7; border-radius:4px; padding:2px 8px; "
            "font-size:12px; font-weight:900;")
        self.voucher_date = NullableDateEdit()
        self.paid_to = TextPickField("دفعنا إلى", PAYEE_COLUMNS, "name", self.payee_choices,
                                     "🔍 ابحث بالاسم…", PAID_TO_MAX)
        self.paid_to.changed.connect(self._on_paid_to_changed)
        self.amount = QLineEdit()
        self.amount.setMaxLength(20)
        self.amount.textChanged.connect(lambda _t: self._update_words())
        self.cash_button = QPushButton("💵 نقدًا")
        self.cash_button.setStyleSheet(_method_style(GREEN, "#ECFDF3"))
        self.cheque_button = QPushButton("🏦 شيك")
        self.cheque_button.setStyleSheet(_method_style(BLUE, "#EFF6FF"))
        self.method_group = QButtonGroup(self)
        self.method_group.setExclusive(True)
        for button in (self.cash_button, self.cheque_button):
            button.setCheckable(True)
            button.setFixedHeight(34)
            button.setCursor(Qt.PointingHandCursor)
            self.method_group.addButton(button)
        self.method_group.buttonToggled.connect(lambda _b, _c: self._apply_method())
        self.drawn_on = QLineEdit()
        self.drawn_on.setMaxLength(DRAWN_ON_MAX)
        self.description = TextPickField("وذلك عن", DESCRIPTION_COLUMNS, "description", self.description_choices,
                                         "🔍 ابحث في البيانات السابقة…", DESCRIPTION_MAX)
        self.words = QLabel("")
        self.words.setObjectName("words")
        self.words.setAlignment(RIGHT | Qt.AlignVCenter)
        self.words.setStyleSheet(
            "QLabel#words { background:#F0FAF4; border:1px dashed #9FD8B5; border-radius:6px; padding:4px 12px; "
            "color:#1F4D33; font-weight:900; font-size:14px; }")
        self.words_tag = QLabel(WORDS_TAG)
        self.words_tag.setStyleSheet(
            "background:#FFF7ED; color:#B45309; border:1px solid #FED7AA; border-radius:4px; padding:2px 8px; "
            "font-size:12px; font-weight:900;")
        self.info = QLabel(INFO_TEXT)
        self.info.setObjectName("info")
        self.info.setWordWrap(True)
        self.info.setAlignment(RIGHT)
        self.info.setStyleSheet(
            "QLabel#info { background:#F8FAFC; border:1px solid #E2E8F0; border-radius:6px; padding:3px 12px; "
            f"color:{TEXT}; font-weight:800; font-size:12px; }}")

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"{text} <span style='color:{RED}'>*</span>" if required else text)
            widget.setAlignment(RIGHT)
            widget.setMinimumWidth(110)
            return widget

        number_cell = QHBoxLayout()
        number_cell.setSpacing(8)
        number_cell.addWidget(self.voucher_no, 1)
        number_cell.addWidget(self.number_tag)
        method_cell = QHBoxLayout()
        method_cell.setSpacing(6)
        method_cell.addWidget(self.cash_button, 1)
        method_cell.addWidget(self.cheque_button, 1)
        words_cell = QHBoxLayout()
        words_cell.setSpacing(8)
        words_cell.addWidget(self.words, 1)
        words_cell.addWidget(self.words_tag)
        rows = [((label("رقم السند", True), number_cell), (label("التاريخ", True), self.voucher_date)),
                ((label("دفعنا إلى", True), self.paid_to), (label("المبلغ", True), self.amount)),
                ((label("نوع الدفع"), method_cell), (label("مسحوب على"), self.drawn_on))]
        for r, pairs in enumerate(rows):
            for c, (lbl, field) in enumerate(pairs):
                grid.addWidget(lbl, r, c * 2)
                if isinstance(field, QHBoxLayout):
                    grid.addLayout(field, r, c * 2 + 1)
                else:
                    grid.addWidget(field, r, c * 2 + 1)
        grid.addWidget(label("وذلك عن"), 3, 0)
        grid.addWidget(self.description, 3, 1, 1, 3)
        grid.addWidget(label("المبلغ كتابةً"), 4, 0)
        grid.addLayout(words_cell, 4, 1, 1, 3)
        grid.addWidget(self.info, 5, 0, 1, 4)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

    def _build_account_box(self) -> QGroupBox:
        box = QGroupBox("الإيصالات")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.payee_card = MoveCard("إيصالات المستلم", GREEN, "#ECFDF3", "#B7E4C7")
        self.month_card = MoveCard("إيصالات الشهر", BLUE)
        self.all_card = MoveCard("كلّ الإيصالات", TEXT)
        self.method_card = MoveCard("حسب نوع الدفع", TEAL)
        for card in (self.payee_card, self.month_card, self.all_card, self.method_card):
            cards.addWidget(card, 1)
        layout.addLayout(cards)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(
            f"QTabWidget::pane {{ border:1px solid {BORDER_CARD}; border-radius:6px; top:-1px; }}"
            f"QTabBar::tab {{ background:transparent; color:{TEXT_MUTED}; padding:8px 16px; font-weight:900; "
            "border-bottom:3px solid transparent; }"
            f"QTabBar::tab:selected {{ color:{GREEN}; border-bottom:3px solid {GREEN}; }}")
        self.payee_table = DataTable(VOUCHER_COLUMNS, formatter=cell)
        wide_column(self.payee_table, 5)
        self.latest_table = DataTable(LATEST_COLUMNS, formatter=cell)
        wide_column(self.latest_table, 5)
        self.payees_table = DataTable(PAYEE_COLUMNS, formatter=cell)
        wide_column(self.payees_table, 0)
        self.months_table = DataTable(MONTH_COLUMNS, formatter=cell)
        wide_column(self.months_table, 0)
        for table, tip in ((self.payee_table, "نقر مزدوج = فتح السند"), (self.latest_table, "نقر مزدوج = فتح السند"),
                           (self.payees_table, "نقر مزدوج = فتح آخر سند لهذا الاسم")):
            table.setToolTip(tip)
            table.doubleClicked.connect(lambda _i, t=table: self._open_row(t))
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
        layout.addWidget(self.tabs, 1)
        self._set_tab_titles()
        return box

    # ---- القوائم والتبويبات (من قائمة السندات — دون استعلامات) -------------------------------
    def vouchers(self) -> list[dict]:
        return list(self.table.rows)

    def payee_choices(self) -> list[dict]:
        """نافذة البحث في «دفعنا إلى»: الأسماء السابقة (كقائمة ``txtcus`` في الأكسس)."""
        return self.service.by_payee(self.vouchers())

    def description_choices(self) -> list[dict]:
        return self.service.descriptions(self.vouchers())

    def _table(self, kind: str) -> DataTable:
        return {"payee": self.payee_table, "latest": self.latest_table, "payees": self.payees_table,
                "months": self.months_table}[kind]

    def _set_tab_titles(self) -> None:
        g = self.groups
        self.tabs.setTabText(0, f"👤 إيصالات المستلم ({len(g['payee'])})")
        self.tabs.setTabText(1, f"🧾 آخر الإيصالات ({len(g['latest']):,})")
        self.tabs.setTabText(2, f"👥 حسب المستلم ({len(g['payees'])})")
        self.tabs.setTabText(3, f"📅 حسب الشهر ({len(g['months'])})")

    def _show(self, kind: str) -> None:
        rows = self.groups[kind]
        shown = rows[: self.limits[kind]]
        self._table(kind).set_rows(shown)
        total = len(rows)
        text = f"يُعرض {len(shown):,} من {total:,}" if total else ""
        if kind == "payee" and total:
            text += f" · المجموع {fmt_money(sum(r['amount'] for r in rows))} · نقر مزدوج = فتح السند"
        self.shown_labels[kind].setText(text)
        self.more_buttons[kind].setVisible(len(shown) < total)

    def show_more(self, kind: str) -> None:
        self.limits[kind] += self.MORE_STEP
        self._show(kind)
        self._highlight_current()

    def _load_lists(self) -> None:
        """البطاقات العامّة والتبويبات العامّة — بعد كلّ تحميل لقائمة السندات."""
        rows = self.vouchers()
        s = self.service.summarize(rows)
        self.summary = s
        span = (f" · {fmt_date(s['first_date'])} – {fmt_date(s['last_date'])}" if s["first_date"] else "")
        self.all_card.set(fmt_money(s["total"]), f"{s['count']:,} إيصالًا{span}")
        self.method_card.set(f"💵 {fmt_money(s['cash_total'])} ({s['cash_count']})",
                             f"🏦 شيك {fmt_money(s['cheque_total'])} ({s['cheque_count']}) · غير محدّد "
                             f"{fmt_money(s['unset_total'])} ({s['unset_count']})")
        self.groups["latest"] = self.service.newest_first(rows)      # بالأحدث تاريخًا لا برقم السند (طلب المستخدم)
        self.groups["payees"] = self.service.by_payee(rows)
        self.groups["months"] = self.service.by_month(rows)
        for kind in ("latest", "payees", "months"):
            self.limits[kind] = self.INITIAL_ROWS[kind]
            self._show(kind)
        self._set_tab_titles()

    def _load_record_groups(self, record: dict | None) -> None:
        """بطاقتا المستلم والشهر وتبويب «إيصالات المستلم» للسند المعروض."""
        rows = self.vouchers()
        name = (record or {}).get("paid_to")
        payee = self.service.payee_rows(rows, name) if record else []
        self.groups["payee"] = payee
        self.limits["payee"] = self.INITIAL_ROWS["payee"]
        if payee:
            last = max((r["voucher_date"] for r in payee if r.get("voucher_date")), default=None)
            self.payee_card.title.setText(f"إيصالات «{name}»")
            self.payee_card.set(fmt_money(sum(r["amount"] for r in payee)),
                                f"{len(payee)} إيصالات · آخرها {fmt_date(last)}" if last else f"{len(payee)} إيصالات")
        else:
            self.payee_card.title.setText("إيصالات المستلم")
            self.payee_card.set("0.00", "")
        day = (record or {}).get("voucher_date")
        month = self.service.month_rows(rows, day) if record else []
        self.month_card.title.setText(f"إيصالات شهر {day:%m-%Y}" if hasattr(day, "strftime") else "إيصالات الشهر")
        self.month_card.set(fmt_money(sum(r["amount"] for r in month)), f"{len(month)} إيصالًا" if record else "")
        self._show("payee")
        self._set_tab_titles()

    def _highlight_current(self) -> None:
        for table in (self.payee_table, self.latest_table):
            table.blockSignals(True)
            if self.current_id is None or not table.select_id(self.current_id):
                table.clearSelection()
            table.blockSignals(False)

    def _open_row(self, table: DataTable) -> None:
        row = table.current_row_data()
        if not row or self.mode != "view":
            return
        voucher_id = row.get("last_id") if table is self.payees_table else row.get("id")
        if voucher_id is not None and voucher_id != self.current_id:
            self.load(int(voucher_id))
            self.table.select_id(int(voucher_id))

    # ---- نوع الدفع و«المبلغ كتابةً» -----------------------------------------------------
    def method(self) -> str | None:
        if self.cash_button.isChecked():
            return CASH
        if self.cheque_button.isChecked():
            return CHEQUE
        return None

    def _set_method(self, method: str | None) -> None:
        self.method_group.setExclusive(False)
        self.cash_button.setChecked(method == CASH)
        self.cheque_button.setChecked(method == CHEQUE)
        self.method_group.setExclusive(True)
        self._apply_method()

    def _apply_method(self) -> None:
        """«مسحوب على» للشيك فقط (البيانات: لا «مسحوب على» إلا في الشيكات)."""
        cheque = self.method() == CHEQUE
        editing = self.mode in ("new", "edit")
        if editing and not cheque and not self._filling:
            self.drawn_on.clear()
        self.drawn_on.setEnabled(editing and cheque)
        self.drawn_on.setPlaceholderText("" if cheque or self.drawn_on.text() else CHEQUE_ONLY)

    def _update_words(self) -> None:
        if not hasattr(self, "words"):
            return
        try:
            text = self.service.words(self.amount.text())
        except Exception:  # noqa: BLE001 — العرض الفوري لا يوقف الكتابة
            text = ""
        self.words.setText(text)

    def _on_paid_to_changed(self) -> None:
        """في «جديد/تعديل»: بطاقة المستلم وتبويبه للاسم المكتوب الآن (معاينة قبل الحفظ)."""
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._load_record_groups({"paid_to": self.paid_to.text(), "voucher_date": self.voucher_date.value()})

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.voucher_no, self.voucher_date, self.paid_to, self.amount, self.cash_button, self.cheque_button,
                self.drawn_on, self.description]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_vouchers()

    def lookup_rows(self) -> list[dict]:
        return list(self.table.rows) or self.service.list_vouchers()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_voucher(int(record_id))

    def refresh_list(self) -> None:
        super().refresh_list()
        if hasattr(self, "tabs"):
            self._load_lists()
            self._highlight_current()

    def fill_form(self, record: dict) -> None:
        self._filling = True
        try:
            self.voucher_no.setText(str(record.get("voucher_no") or ""))
            self.voucher_date.set_value(record.get("voucher_date"))
            self.paid_to.setText(record.get("paid_to") or "")
            self.amount.setText(fmt_money(record.get("amount") or 0))
            self._set_method(record.get("payment_method"))
            self.drawn_on.setText(record.get("drawn_on") or "")
            self.description.setText(record.get("description") or "")
        finally:
            self._filling = False
        self._apply_method()
        self._update_words()
        self._load_record_groups(record)
        self._highlight_current()

    def clear_form(self) -> None:
        self._filling = True
        try:
            for edit in (self.voucher_no, self.amount, self.drawn_on):
                edit.clear()
            self.voucher_date.set_value(None)
            self.paid_to.clear()
            self.description.clear()
            self._set_method(None)
        finally:
            self._filling = False
        self._update_words()
        self._load_record_groups(None)
        self._highlight_current()

    def new_record(self) -> None:
        super().new_record()
        if self.mode != "new":
            return
        try:
            self.voucher_no.setText(str(self.service.next_number()))     # DMax(number1) + 1 كالأكسس
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "رقم السند", exc)
        self.voucher_date.set_value(dt.date.today())                       # كـ ``Date()`` في الأكسس
        self._set_method(CASH)                                              # الجديد «نقدًا» (722 من 739)
        self.paid_to.edit.setFocus()

    def collect(self) -> dict:
        return {"voucher_no": self.voucher_no.text(), "voucher_date": self.voucher_date.value(),
                "paid_to": self.paid_to.text(), "amount": self.amount.text(), "payment_method": self.method(),
                "drawn_on": self.drawn_on.text(), "description": self.description.text()}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            return self.service.create_voucher(payload)
        self.service.update_voucher(int(record_id), payload, expected_version=self.current_version)
        return int(record_id)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_voucher(int(record_id), expected_version=self.current_version)

    def delete(self) -> None:
        """الحذف بتأكيد «هل تريد حذف السند؟» (رسالة الأكسس: «هل تريد  حذف السند»)."""
        if self.current_id is None or not self.can("delete"):
            return
        if not messages.ask_yes_no(self, "تأكيد الحذف", "هل تريد حذف السند؟" + self.attachments_delete_note()):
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
        self.amount.setPlaceholderText("رقم أكبر من صفر" if editing else "")
        self.paid_to.setPlaceholderText("اكتب الاسم أو اختر من 🔍" if editing else "")
        if editing and self.amount.text():                   # في التعديل: الرقم دون فواصل
            try:
                self.amount.setText(f"{float(self.amount.text().replace(',', '')):g}")
            except ValueError:
                pass
        self._apply_method()
        if editing and mode == "edit":
            self.amount.setFocus()

    # ---- الطباعة (HTML ← PDF) بتصميم تقرير الأكسس sanadSup بالضبط (قرار المستخدم 2026-12-07) ----------------
    PRINT_ID = "payment_voucher"
    PRINT_TITLE = "سند صرف"

    def print_choices(self) -> PrintChoices:
        return PrintChoices(self.PRINT_ID, SESSION.username, PRINT_SECTIONS)

    def print_document(self, choices: PrintChoices | None = None) -> VoucherPrint:
        """مستند القالب للسند الحالي وفق ``choices`` (الخانات المحدَّدة فقط)."""
        choices = choices or self.print_choices()
        record = self.current_record or {}
        show = choices.shown
        number = str(record.get("voucher_no") or "")
        day = record.get("voucher_date")
        return VoucherPrint(                               # الترويسة نصّ تقرير الأكسس الثابت (قرار المستخدم 2026-12-07)
            number=number, amount=fmt_money(record.get("amount") or 0), footer_title=f"{self.PRINT_TITLE} رقم {number}",
            title=self.PRINT_TITLE, show_number=show("voucher_no"),
            date=(f"{day:%d-%m-%Y}" if day else "") if show("voucher_date") else None,   # «Short Date» كالأكسس
            paid_to=str(record.get("paid_to") or "") if show("paid_to") else None,
            method=str(record.get("payment_method") or "") if show("method") else None,   # «نقدا»/«شيك» كالأكسس
            drawn_on=str(record.get("drawn_on") or "").strip() or None if show("drawn_on") else None,
            words=self.service.words(record.get("amount")) if show("words") else None,
            description=str(record.get("description") or "").strip() or None if show("description") else None,
            signatures=show("signatures"), printed_by=SESSION.username or "")

    def print_html(self, choices: PrintChoices | None = None) -> str:
        return build_voucher_html(self.print_document(choices))

    def pdf_name(self) -> str:
        return f"{self.PRINT_TITLE} {(self.current_record or {}).get('voucher_no', '')}.pdf"

    def print_voucher(self) -> None:
        """«طباعة»: نافذة «ما الذي يظهر في الطباعة؟» ثم المعاينة أو الطباعة أو حفظ PDF."""
        if self.current_id is None or self.mode != "view" or not self.can("print"):
            return
        number = (self.current_record or {}).get("voucher_no", "")
        choices = self.print_choices()
        dialog = PrintChoiceDialog(choices, subtitle=f"{self.PRINT_TITLE} رقم {number} — اختر البيانات ثم اضغط «معاينة»",
                                   parent=self, locked_note="«المبلغ»")
        self.print_dialog = dialog
        html_print.warm_up()                                   # المحرّك يُهيَّأ أثناء اختيارك
        if dialog.exec() and dialog.action:
            self.run_print(dialog.action, choices)

    def run_print(self, action: str, choices: PrintChoices | None = None) -> None:
        number = (self.current_record or {}).get("voucher_no", "")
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

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and self.current_id is not None and self.can("print"))
        for kind in self.KINDS:
            self._table(kind).setEnabled(idle)
        self._update_navigation()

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
            "🔍 ابحث برقم السند أو التاريخ أو الاسم أو المبلغ أو نوع الدفع أو «مسحوب على» أو البيان…")
        dialog.resize(1250, 700)
        wide_column(dialog.table, 6)
        dialog.search.textChanged.connect(lambda _t: wide_column(dialog.table, 6))
        if self.current_id is not None:
            dialog.table.select_id(self.current_id)
        self.lookup_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            self.load(dialog.selected_id)
            self.table.select_id(dialog.selected_id)

    # ---- التصدير ---------------------------------------------------------------------
    def export_excel(self) -> None:
        if not self.can("export"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "الإيصالات.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = [{**r, "words": self.service.words(r["amount"])} for r in self.service.overview()]
            export_rows_to_excel(path, "الإيصالات", EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows)} سندًا.")
        return True


__all__ = ["ReceiptScreen", "TextPickField"]
