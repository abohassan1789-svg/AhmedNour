"""شاشة «رصيد أوّل المدّة للبنك» — بتصميم شاشات البيانات الأساسية المعتمدة (الموردون/العملاء/البنك).

```
┌ ترويسة خضراء: 🏁 رصيد أوّل المدّة للبنك ························ المستخدم · التاريخ ┐
│ [تعديل][حفظ][إلغاء][تحديث][📄 كشف حساب البنك][خروج]                         (عرض) │
├ بيانات رصيد أوّل المدّة ─────────────────────────────────────────────────────┤
│ التاريخ* · المبلغ* · في كشف البنك (يدخل / لا يدخل) · آخر تعديل                     │
│ ↩ أثر الرصيد · ⚠ تنبيه: حركات قبل تاريخ الرصيد                                     │
├ أثره في حساب البنك ─────────────────────────────────────────────────────────┤
│ [رصيد أوّل المدّة] [الإيداعات] [المسحوبات] [رصيد البنك]                           │
│ كشف حساب البنك (الأحدث تاريخًا أوّلًا) ومكان «رصيد أول المدة» فيه  [عرض المزيد] │
└───────────────────────────────────────────────────────────────────────────┘
```

* الأكسس: النموذج ``FCASHAW`` على ``TCACHAW1`` (زرّ «رصيد أول للمدة للبنك» ``Command884``): سجلّ واحد، و«تعديل»
  و«حفظ» فقط — فلا «جديد» ولا «حذف» ولا تنقّل. الصورة المعتمدة: ``design_review/bank_opening/mockup.png``.
* الحساب كالأكسس (``UUHissapBank``): يدخل الرصيد الكشف **إذا كان أكبر من صفر فقط**؛ وفي «تعديل» تتحدّث
  البطاقات فورًا بالمبلغ الجديد (معاينة قبل الحفظ).
* فتح الشاشة: السجلّ (ومعه آخر تعديل) استعلام واحد، والحساب وأوّل سطور الكشف والتنبيه.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.bank_opening_service import (
    COUNTED_TEXT,
    NOT_COUNTED_TEXT,
    BankOpeningService,
    counted,
)
from app.services.errors import BusinessError
from app.services.project_service import parse_number
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen
from app.ui.common.data_table import DataTable
from app.ui.common.theme import GREEN, RED, TEXT_MUTED
from app.ui.screens.bank_screen import AMBER, cell
from app.ui.screens.customers_screen import CustomersScreen
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_items_screen import MoveCard
from app.ui.screens.suppliers_screen import fmt_date, fmt_money, wide_column

HEAD_COLUMNS = [("entry_date", "التاريخ"), ("kind", "النوع"), ("number", "الرقم"), ("bian2", "البيان"),
                ("depit", "إيداعات"), ("credit", "مسحوبات"), ("balance", "الرصيد")]
INITIAL_ROWS = 6
MORE_STEP = 5
GHOST_ID = "OPEN:ghost"
GHOST_BG = "#FFFBEB"
GHOST_TEXT = "#92400E"
NOT_EDITED = "— لم يُعدَّل من البرنامج بعد"


def head_cell(key: str, value: Any, row: dict) -> str:
    """تنسيق سطور الكشف كشاشة البنك، و«—» للفراغ في سطر «رصيد أول المدة» الذي لا يظهر في الكشف."""
    if row.get("ghost") and key in ("number", "credit", "balance"):
        return "—"
    return cell(key, value, row)


class BankOpeningScreen(CustomersScreen):
    MODULE = "bank"
    TARGET = "bank_opening_balance"
    ATTACH_ENTITY = "biz.bank_opening_balances"           # المرفقات (المرحلة 8-ب)
    TITLE = "رصيد أوّل المدّة للبنك"
    ICON = "🏁"
    FORM_TITLE = "بيانات رصيد أوّل المدّة"
    COLUMNS = [("id", "الرقم"), ("balance_date", "التاريخ"), ("opening_balance", "المبلغ")]
    INITIAL_ROWS = INITIAL_ROWS
    MORE_STEP = MORE_STEP

    def __init__(self, service: BankOpeningService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or BankOpeningService()
        self.account: dict[str, Any] = {}
        self.head_rows: list[dict] = []
        self.limit = self.INITIAL_ROWS
        self.before: dict | None = None
        BaseScreen.__init__(self, parent)
        self.setMinimumSize(1100, 640)
        self.load_account()
        self.load()

    # ---- البناء ------------------------------------------------------------
    def _build_toolbar(self):  # noqa: ANN201
        bar = BaseScreen._build_toolbar(self)
        layout: QHBoxLayout = bar.layout()
        while layout.count():
            layout.takeAt(0)
        # في الأكسس «تعديل» و«حفظ» فقط (سجلّ واحد): فلا جديد ولا حذف ولا بحث ولا تنقّل.
        for button in (self.new_button, self.delete_button, self.export_button):
            button.hide()
        for button in (self.edit_button, self.save_button, self.cancel_button, self.refresh_button,
                       self.statement_button, self.exit_button):
            layout.addWidget(button)
        layout.addStretch(1)
        layout.addWidget(self.mode_badge)
        return bar

    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.statement_button = self._button("📄 كشف حساب البنك", "export", self.show_statement)
        self.statement_button.setToolTip("كشف حساب البنك (UUHissapBank) بالتصفية والطباعة — كما في شاشة البنك")
        self.statement_button.setVisible(SESSION.can("bank.bank.view"))

    def build_form(self, box: QGroupBox) -> None:
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 12, 16, 10)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.balance_date = NullableDateEdit()
        self.balance_date.dateChanged.connect(lambda _d: self._on_date_changed())
        self.amount = QLineEdit()
        self.amount.setMaxLength(20)
        self.amount.textChanged.connect(lambda _t: self._update_live())
        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setAlignment(RIGHT)
        self.last_edit = QLineEdit()
        self.last_edit.setReadOnly(True)
        self.last_edit.setFocusPolicy(Qt.NoFocus)
        self.last_edit.setStyleSheet("QLineEdit { background:#EEF2F6; }")
        self.impact_label = QLabel("")
        self.impact_label.setObjectName("impact")
        self.impact_label.setWordWrap(True)
        self.impact_label.setAlignment(RIGHT)
        self.impact_label.setStyleSheet(
            "QLabel#impact { background:#F0FAF4; border:1px dashed #9FD8B5; border-radius:6px; padding:5px 12px; "
            "color:#1F4D33; font-weight:800; }")
        self.warning_label = QLabel("")
        self.warning_label.setObjectName("dateWarning")
        self.warning_label.setWordWrap(True)
        self.warning_label.setAlignment(RIGHT)
        self.warning_label.setStyleSheet(
            "QLabel#dateWarning { background:#FFFBEB; border:1px solid #FDE68A; border-radius:6px; "
            f"padding:5px 12px; color:{GHOST_TEXT}; font-weight:800; }}")
        self.warning_label.hide()

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"{text} <span style='color:{RED}'>*</span>" if required else text)
            widget.setAlignment(RIGHT)
            widget.setMinimumWidth(120)
            return widget

        rows = [((label("التاريخ", True), self.balance_date), (label("المبلغ", True), self.amount)),
                ((label("في كشف البنك"), self.status), (label("آخر تعديل"), self.last_edit))]
        for r, pairs in enumerate(rows):
            for c, (lbl, field) in enumerate(pairs):
                grid.addWidget(lbl, r, c * 2)
                grid.addWidget(field, r, c * 2 + 1)
        grid.addWidget(self.impact_label, 2, 0, 1, 4)
        grid.addWidget(self.warning_label, 3, 0, 1, 4)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self._set_status(False)

    def _build_account_box(self) -> QGroupBox:
        box = QGroupBox("أثره في حساب البنك")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 12, 14, 8)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.opening_card = MoveCard("رصيد أوّل المدّة", TEXT_MUTED, "#F8FAFC")
        self.deposits_card = MoveCard("الإيداعات", GREEN)
        self.credit_card = MoveCard("المسحوبات", AMBER)
        self.balance_card = MoveCard("رصيد البنك", GREEN, "#ECFDF3", "#B7E4C7")
        for card in (self.opening_card, self.deposits_card, self.credit_card, self.balance_card):
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        caption = QLabel("📄 كشف حساب البنك (الأحدث تاريخًا أوّلًا) — ومكان «رصيد أول المدة» فيه")
        caption.setStyleSheet(f"color:{GREEN}; font-weight:900;")
        layout.addWidget(caption)
        self.head_table = DataTable(HEAD_COLUMNS, formatter=head_cell)
        wide_column(self.head_table, 3)
        layout.addWidget(self.head_table, 1)
        bottom = QHBoxLayout()
        self.shown_label = QLabel("")
        self.shown_label.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:800;")
        self.more_button = QPushButton(f"⬇ عرض المزيد (+{self.MORE_STEP})")
        self.more_button.setCursor(Qt.PointingHandCursor)
        self.more_button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{GREEN}; border:1px solid #BFE6CF; border-radius:6px; "
            "font-weight:900; padding:5px 16px; } QPushButton:hover { background:#ECFDF3; }")
        self.more_button.clicked.connect(self.show_more)
        bottom.addWidget(self.shown_label)
        bottom.addStretch(1)
        bottom.addWidget(self.more_button)
        layout.addLayout(bottom)
        return box

    # ---- الحالة والأثر ------------------------------------------------------------
    def _amount_value(self) -> float | None:
        """المبلغ المكتوب الآن (دون رسائل)؛ ``None`` للفارغ أو غير الصالح."""
        try:
            value = parse_number(self.amount.text(), "المبلغ")
        except BusinessError:
            return None
        return None if value is None else float(value)

    def _set_status(self, is_counted: bool) -> None:
        color, bg, border = (GREEN, "#ECFDF3", "#B7E4C7") if is_counted else (AMBER, "#FFF7ED", "#FED7AA")
        self.status.setText(COUNTED_TEXT if is_counted else NOT_COUNTED_TEXT)
        self.status.setStyleSheet(
            f"QLabel#status {{ background:{bg}; color:{color}; border:1px solid {border}; border-radius:6px; "
            "padding:5px 12px; font-weight:900; }")

    def _update_live(self) -> None:
        """الحالة والأثر والبطاقات بالمبلغ والتاريخ الحاليين (معاينة فورية في «تعديل»)."""
        if not hasattr(self, "balance_card"):
            return
        amount = self._amount_value()
        is_counted = amount is not None and counted(amount)
        self._set_status(is_counted)
        day = fmt_date(self.balance_date.value()) if self.balance_date.value() else "—"
        self.impact_label.setText(
            f"↩ أثر الرصيد: كشف حساب البنك «رصيد أول المدة» (إيداعات) بتاريخ {day} — يدخل فقط إذا كان المبلغ "
            "أكبر من صفر (كالأكسس)، ويدخل معه الإيداعات ورصيد البنك وكلّ رصيد تراكمي بعده.")
        self._update_cards(amount if is_counted else 0.0)

    def _update_cards(self, new_opening: float) -> None:
        a = self.account or {}
        if not a:
            return
        editing = self.mode in ("new", "edit")
        depit = float(a["depit"]) - float(a["opening"]) + new_opening
        balance = depit - float(a["credit"])
        after = " · بعد الحفظ" if editing else ""
        self.opening_card.set(fmt_money(new_opening),
                              ("يدخل الكشف (أكبر من صفر)" if new_opening > 0 else "غير محتسب (ليس أكبر من صفر)")
                              + after)
        self.deposits_card.set(fmt_money(depit),
                               f"{a['deposits_count']} إيداعًا + رصيد أوّل المدّة {fmt_money(new_opening)}{after}")
        self.credit_card.set(fmt_money(a["credit"]), "مصروفات البنك + المدفوع نقدًا مع الفواتير")
        self.balance_card.set(fmt_money(balance), f"الإيداعات − المسحوبات{after}")
        negative = balance < 0
        self.balance_card.setStyleSheet(
            "QFrame#moveCard { background:%s; border:1px solid %s; border-radius:10px; }"
            % (("#FEF2F2", "#FECACA") if negative else ("#ECFDF3", "#B7E4C7")))
        self.balance_card.value.setStyleSheet(
            f"color:{RED if negative else GREEN}; font-size:22px; font-weight:900; background:transparent;")

    def _on_date_changed(self) -> None:
        self._update_live()
        self._load_warning()

    def _load_warning(self) -> None:
        """تنبيه: سطور في الكشف تاريخها قبل تاريخ الرصيد (فتظهر قبل «رصيد أول المدة»)."""
        day = self.balance_date.value()
        try:
            before = self.service.first_before(day) if day else None
        except Exception:  # noqa: BLE001 — التنبيه لا يوقف الشاشة
            before = None
        self.before = before
        if not before:
            self.warning_label.hide()
            return
        count = before["count"]
        first = (f"{before['kind']} {before['ref_id']} بتاريخ {fmt_date(before['entry_date'])} "
                 f"({fmt_money(before['amount'])})")
        if count == 1:
            text = f"⚠ في كشف البنك سطر واحد تاريخه قبل تاريخ الرصيد: {first} — فيظهر في الكشف قبل «رصيد أول المدة»."
        else:
            lines = "سطران" if count == 2 else (f"{count} سطور" if count <= 10 else f"{count:,} سطرًا")
            text = (f"⚠ في كشف البنك {lines} تاريخها قبل تاريخ الرصيد، أقدمها: {first} — فتظهر في الكشف قبل "
                    "«رصيد أول المدة».")
        self.warning_label.setText(text)
        self.warning_label.show()

    # ---- حساب البنك وأوّل سطور الكشف --------------------------------------------------
    def load_account(self, _record: Any = None) -> None:
        self.limit = self.INITIAL_ROWS
        try:
            self.account = self.service.account_summary()
            self.head_rows = self.service.statement_head(self.limit)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل حساب البنك", exc)
            return
        self._fill_head()
        self._update_live()

    def show_more(self) -> None:
        self.limit += self.MORE_STEP
        try:
            self.head_rows = self.service.statement_head(self.limit)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل كشف البنك", exc)
            return
        self._fill_head()

    def _ghost_row(self) -> dict | None:
        """سطر «رصيد أول المدة» حين لا يدخل الكشف (المبلغ المحفوظ ليس أكبر من صفر): أين كان سيظهر."""
        record = self.current_record or {}
        day = record.get("balance_date")
        if not record or record.get("counted") or day is None:
            return None
        return {"id": GHOST_ID, "ghost": True, "src": "OPEN", "entry_date": day, "kind": "رصيد أول المدة",
                "number": None, "depit": record.get("opening_balance") or 0, "credit": None, "balance": None,
                "bian2": f"رصيد أول المدة — لا يظهر الآن ({fmt_money(record.get('opening_balance') or 0)})، "
                         "ويظهر هنا إذا كان أكبر من صفر"}

    def _fill_head(self) -> None:
        rows = list(self.head_rows)
        total = int((self.account or {}).get("lines_count") or 0)
        ghost = self._ghost_row()
        if ghost is not None:
            day = ghost["entry_date"]
            day = day.date() if hasattr(day, "date") else day
            # الجدول بالأحدث تاريخًا أوّلًا ← مكانه قبل أوّل سطر تاريخه قبله
            index = next((i for i, r in enumerate(rows)
                          if r["entry_date"] is not None
                          and (r["entry_date"].date() if hasattr(r["entry_date"], "date") else r["entry_date"]) < day),
                         None)
            if index is not None:
                rows.insert(index, ghost)
            elif len(rows) >= total:                            # الكشف كلّه معروض: مكانه آخره
                rows.append(ghost)
        self.head_table.set_rows(rows)
        for r, row in enumerate(rows):
            if row.get("ghost"):
                for c in range(self.head_table.columnCount()):
                    item = self.head_table.item(r, c)
                    if item is not None:
                        item.setBackground(QColor(GHOST_BG))
                        item.setForeground(QColor(GHOST_TEXT))
        wide_column(self.head_table, 3)
        shown = len(self.head_rows)
        self.shown_label.setText(f"يُعرض {shown:,} من {total:,} سطرًا · الكشف كاملًا من «كشف حساب البنك»"
                                 if total else "")
        self.more_button.setVisible(shown < total)

    def show_statement(self, _project: Any = None) -> None:
        from app.services.bank_service import BankService
        from app.ui.screens.bank_screen import BankStatementDialog

        if not SESSION.can("bank.bank.view"):
            return
        dialog = BankStatementDialog(self, service=BankService(self.service.db),
                                     can_print=SESSION.can("bank.bank.print"))
        self.statement_dialog = dialog
        dialog.exec()

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.balance_date, self.amount]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return []                                       # سجلّ واحد: لا قائمة ولا تنقّل

    def lookup_rows(self) -> list[dict]:
        return []

    def fetch_record(self, _record_id: Any) -> dict | None:
        return self.service.get()

    def load(self, _record_id: Any = None) -> bool:
        """السجلّ الوحيد (ومعه آخر تعديل) — استعلام واحد."""
        try:
            record = self.service.get()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل السجلّ", exc)
            return False
        if record is None:
            self.show_empty()
            return False
        self.current_id = record["id"]
        self.current_record = record
        self.current_version = int(record["row_version"])
        self.fill_form(record)
        self.set_mode("view")
        self._fill_head()
        return True

    def fill_form(self, record: dict) -> None:
        self.balance_date.blockSignals(True)
        self.balance_date.set_value(record.get("balance_date"))
        self.balance_date.blockSignals(False)
        self.amount.setText(fmt_money(record.get("opening_balance") or 0))
        if record.get("changed_by"):
            self.last_edit.setText(f"{record['changed_by']} — {record['changed_at']:%d/%m/%Y %H:%M}")
        else:
            self.last_edit.setText(NOT_EDITED)
        self._update_live()
        self._load_warning()

    def clear_form(self) -> None:
        self.balance_date.set_value(None)
        self.amount.clear()
        self.last_edit.setText(NOT_EDITED)
        self._update_live()
        self.warning_label.hide()

    def collect(self) -> dict:
        return {"balance_date": self.balance_date.value(), "opening_balance": self.amount.text()}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        saved = self.service.save(record_id, payload, expected_version=self.current_version)
        self.load_account()                                # رصيد البنك يتغيّر بالرصيد
        return saved

    def edit_record(self) -> None:
        if not self.can("edit"):
            return
        if self.current_id is None:                        # الجدول فارغ: يُنشأ السجلّ عند أوّل حفظ
            self.clear_form()
            self.balance_date.set_today()                  # افتراضيًّا اليوم (طلب المستخدم 2026-12-07)
            self.set_mode("edit")
            return
        super().edit_record()

    def save(self) -> None:
        """قبل سؤال الحفظ: التحقّق، ثم تنبيه المبلغ الصفر بتأكيد."""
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

    def set_mode(self, mode: str) -> None:
        BaseScreen.set_mode(self, mode)
        editing = mode in ("new", "edit")
        self.amount.setPlaceholderText("رقم (0 أو أكثر)" if editing else "")
        if editing and self.amount.text():                 # في التعديل: الرقم دون فواصل
            try:
                self.amount.setText(f"{float(self.amount.text().replace(',', '')):g}")
            except ValueError:
                pass
        if not editing and self.current_record:
            self.amount.setText(fmt_money(self.current_record.get("opening_balance") or 0))
        self._update_live()
        if editing:
            self.amount.setFocus()
            self.amount.selectAll()

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        self.edit_button.setEnabled(idle and self.can("edit"))
        self.statement_button.setEnabled(idle)

    def refresh_screen(self) -> None:
        if self.mode == "view":
            self.load_account()
            self.load()

    def open_lookup(self) -> None:
        """لا بحث (F1): سجلّ واحد."""

    def cancel(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        if not self.load():
            self.show_empty()

    def delete(self) -> None:
        """لا حذف: سجلّ واحد (الحذف مخفيّ في الأكسس)."""


__all__ = ["BankOpeningScreen"]
