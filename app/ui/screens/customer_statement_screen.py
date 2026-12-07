"""شاشة «كشف حساب عميل» (المرحلة 9 — التقرير 8) — بقالب التقارير المعتمد نفسه **بلا رسم بياني** (قرار المستخدم 2026-12-02):

```
┌ ترويسة خضراء: 👤 كشف حساب عميل ································· المستخدم · التاريخ ┐
│ العميل [🔍✕] · المشروع [🔍✕] · من · إلى                                                        │
│ [🔎 عرض] [👁 معاينة] [🖨 طباعة] [PDF] [Excel] [⚙ الأعمدة] [✖ تفريغ] [خروج]                     │
├ أربع كروت: إجمالى تكلفة المشاريع · الأعمال الإضافية · التحصيلات · المتبقى ───────────────────────┤
│ جدول بحدود ونصّ ملتفّ: رقم الحركة · التاريخ · اسم المشروع · اسم العميل · البيان ·                │
│ تكلفة المشروع · الأعمال الإضافية · المدفوعات · الرصيد التراكمي  (وصفّ الإجماليات في آخره)          │
```

* **الحسابات كما في الأكسس** (``UnionCus``، انظر ``customer_statement_repository``): المتبقّي = تكلفة + إضافي − مدفوعات
  (قد يكون سالبًا). و«رقم الحركة» تسلسل 1، 2، 3 … كالأكسس.
* **«الرصيد التراكمي»** (طلب المستخدم 2026-12-05، كعمود ``ACCCUS`` في الأكسس): الرصيد بعد كلّ حركة بترتيب السطور
  المعروض (يحسبه ``add_running_balance`` في الخدمة)، والسالب بالأحمر؛ وفي صفّ الإجماليات آخر رصيد (= «المتبقى»).
* كلّ سطر يُظهر مبلغ نوعه فقط: التكلفة (حتى لو صفرًا) للمشروع، والإضافي للعمل الإضافي، والمدفوعات للدفعة.
* الفلاتر: العميل والمشروع بنوافذ بحث منبثقة 🔍 (``PickField``) تُحمَّل عند فتحها فقط، ومن/إلى تاريخ. قراءة فقط.
* الطباعة (التصميم 1) وPDF وExcel واختيار الأعمدة من القالب المشترك. الصلاحيات
  ``rep.customer_statement.view/preview/print/export``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.customer_statement_service import CustomerStatementService, ReportFilters
from app.services.errors import BusinessError
from app.services.running_balance import KEY as BALANCE_KEY
from app.services.running_balance import TITLE as BALANCE_TITLE
from app.services.running_balance import PREVIOUS_KIND, shown_rows
from app.ui.common.report_previous import (
    PREVIOUS_BG,
    PREVIOUS_COLOR,
    PREVIOUS_FG,
    balance_sub,
    previous_cells,
    previous_sub,
)
from app.ui.common import messages
from app.ui.common import report_print as rp
from app.ui.common.report_columns import ColumnPrefs, ColumnsDialog, ReportColumn
from app.ui.common.report_excel import write_report_workbook
from app.ui.common.report_table import begin_fill, fit_rows, style_table
from app.ui.common.theme import FONT_FAMILY
from app.ui.screens.bank_screen import PickField
from app.ui.screens.dashboard_screen import now_text
from app.ui.screens.dashboard_widgets import fmt_date, fmt_int, fmt_money, plain
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_report_screen import BLUE, GREEN, GREEN_DARK, RED, KpiCard

AMBER = "#B45309"

# أعمدة الكشف (المفتاح، العنوان، النوع، تظهر في الشاشة، تظهر في الطباعة/PDF/Excel) — ويختار المستخدم منها (⚙ الأعمدة).
COLUMNS_SPEC = (
    ReportColumn("serial", "رقم الحركة", "int"),
    ReportColumn("entry_date", "التاريخ", "date"),
    ReportColumn("project_name", "اسم المشروع", "text"),
    ReportColumn("customer_name", "اسم العميل", "text"),
    ReportColumn("bian", "البيان", "text"),
    ReportColumn("cheque_no", "رقم الشيك", "text", screen=False, print=False),
    ReportColumn("cost", "تكلفة المشروع", "money"),
    ReportColumn("extra", "الأعمال الإضافية", "money"),
    ReportColumn("paid", "المدفوعات", "money"),
    ReportColumn(BALANCE_KEY, BALANCE_TITLE, "money"),
)
COLUMNS = {c.key: c.title for c in COLUMNS_SPEC}
PREVIOUS_TEXT_KEY = "bian"          # سطر «رصيد سابق» يُكتب وصفه في عمود البيان
MONEY_COLUMNS = {"cost", "extra", "paid"}
# المبلغ الذي يُظهره كلّ نوع حركة (الباقي يبقى فارغًا): تكلفة المشروع / عمل إضافي / دفعة.
KIND_OF = {"cost": "cost", "extra": "extra", "paid": "payment"}
CENTER_COLUMNS = {"serial", "entry_date", "cheque_no", "cost", "extra", "paid", BALANCE_KEY}
_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter       # تُحسب مرّة واحدة (أداء)
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter
DASH_WHEN_EMPTY = {"project_name", "customer_name", "cheque_no"}
TOTAL_KEYS = ("cost", "extra", "paid")
TOTAL_COLORS = {"cost": GREEN_DARK, "extra": AMBER, "paid": RED}


def cell_text(key: str, value: Any, kind: str | None = None) -> str:
    if key == "entry_date":
        return fmt_date(value)
    if key == BALANCE_KEY:
        return fmt_money(value)
    if key in MONEY_COLUMNS:
        # كلّ سطر يُظهر مبلغ نوعه فقط (والتكلفة تظهر ولو صفرًا)
        return fmt_money(value) if kind in (None, KIND_OF[key]) else ""
    if key == "serial":
        return fmt_int(value).replace(",", "")
    return "—" if value in (None, "") and key in DASH_WHEN_EMPTY else ("" if value is None else str(value))


class CustomerStatementScreen(QWidget):
    TARGET = "customer_statement"
    TITLE = "كشف حساب عميل"
    ICON = "👤"

    def __init__(self, service: CustomerStatementService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or CustomerStatementService()
        self.data: dict[str, Any] = {"rows": [], "cards": {}}
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, COLUMNS_SPEC)
        self.setObjectName("customerStatement")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle(f"{self.ICON}  {self.TITLE}")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(self._style())
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(7)
        root.addWidget(self._header())
        root.addWidget(self._filters())
        root.addLayout(self._cards())
        root.addWidget(self._table_card(), 1)
        root.addWidget(self._footer())
        self.show_report()

    # ---- الصلاحيات --------------------------------------------------------------------------
    def can(self, action: str) -> bool:
        return SESSION.can(self.service.code(action))

    # ---- البناء -----------------------------------------------------------------------------
    @staticmethod
    def _style() -> str:
        return f"""
            QWidget#customerStatement {{ background:#EEF2F6; }}
            QWidget#customerStatement QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:#111827; }}
            QWidget#customerStatement QLabel {{ background:transparent; }}
            QFrame#card {{ background:#FFFFFF; border:1px solid #E5E7EB; border-radius:10px; }}
            QFrame#reportHeader {{ background:{GREEN}; border-radius:10px; }}
            QFrame#reportHeader QLabel {{ color:#FFFFFF; }}
            QLabel#pill {{ border:1px solid rgba(255,255,255,0.35); background:rgba(255,255,255,0.10);
                border-radius:8px; padding:5px 12px; font-size:13px; color:#FFFFFF; }}
            QDateEdit {{ background:#FFFFFF; color:#374151; border:1px solid #D1D5DB; border-radius:6px;
                padding:4px 8px; min-height:22px; }}
            QLabel#fieldLabel {{ font-weight:900; font-size:13px; }}
            QTableWidget {{ background:#FFFFFF; alternate-background-color:#F8FAFC; border:none; font-size:12px;
                selection-background-color:#DDF3E6; selection-color:#111827; }}
            QTableWidget QHeaderView::section {{ background:{GREEN}; color:#FFFFFF; font-weight:900; padding:4px;
                border:none; border-left:1px solid {GREEN_DARK}; font-size:12px; }}
        """

    def _header(self) -> QFrame:
        head = QFrame()
        head.setObjectName("reportHeader")
        head.setFixedHeight(52)
        row = QHBoxLayout(head)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(10)
        icon = QLabel(self.ICON)
        icon.setFixedSize(36, 36)
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("background:rgba(255,255,255,0.16); border-radius:8px; font-size:19px;")
        title = QLabel(self.TITLE)
        title.setStyleSheet("font-size:22px; font-weight:900;")
        sub = QLabel("— تكلفة المشاريع والأعمال الإضافية والمدفوعات والمتبقي")
        sub.setStyleSheet("font-size:12px; opacity:0.9;")
        row.addWidget(icon)
        row.addWidget(title)
        row.addWidget(sub)
        row.addStretch(1)
        user = QLabel(f"👤 المستخدم: {SESSION.username or ''}")
        user.setObjectName("pill")
        self.clock = QLabel(now_text())
        self.clock.setObjectName("pill")
        row.addWidget(user)
        row.addWidget(self.clock)
        return head

    @staticmethod
    def _field(label: str, widget: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(5)
        text = QLabel(label)
        text.setObjectName("fieldLabel")
        row.addWidget(text)
        row.addWidget(widget)
        return row

    def _pick(self, title: str, kind: str, width: int) -> PickField:
        field = PickField(title, kind, self.service.lookup)
        field.setPlaceholderText("الكلّ")
        field.setFixedWidth(width)
        field.edit.setStyleSheet("QLineEdit { background:#FFFFFF; color:#111827; border:1px solid #D1D5DB; "
                                 "border-radius:6px; padding:3px 8px; min-height:22px; font-size:13px; font-weight:800; }")
        for button in (field.button, field.clear_button):
            button.setFixedSize(30, 30)
        return field

    @staticmethod
    def _button(text: str, color: str, slot) -> QPushButton:  # noqa: ANN001
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(f"QPushButton {{ background:{color}; color:#FFFFFF; border:none; border-radius:7px; "
                             "padding:7px 13px; font-weight:900; font-size:13px; }"
                             "QPushButton:disabled { background:#94A3B8; }")
        button.clicked.connect(slot)
        return button

    def _filters(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        outer = QVBoxLayout(bar)
        outer.setContentsMargins(10, 7, 10, 7)
        outer.setSpacing(6)
        first = QHBoxLayout()
        first.setSpacing(12)
        self.customer = self._pick("العميل", "cus", 300)
        self.project = self._pick("المشروع", "prj", 300)
        self.date_from, self.date_to = NullableDateEdit(), NullableDateEdit()
        for edit in (self.date_from, self.date_to):
            edit.setFixedWidth(128)
        first.addLayout(self._field("العميل", self.customer))
        first.addLayout(self._field("المشروع", self.project))
        first.addLayout(self._field("من تاريخ", self.date_from))
        first.addLayout(self._field("إلى تاريخ", self.date_to))
        first.addStretch(1)
        second = QHBoxLayout()
        second.setSpacing(8)
        self.show_button = self._button("🔎 عرض", GREEN, self.show_report)
        self.preview_button = self._button("👁 معاينة", "#0F766E", self.preview)
        self.print_button = self._button("🖨 طباعة", "#374151", self.print_report)
        self.pdf_button = self._button("PDF", BLUE, self.save_pdf)
        self.excel_button = self._button("Excel 📊", "#15803D", self.export_excel)
        self.clear_button = self._button("✖ تفريغ", "#6B7280", self.reset_filters)
        self.columns_button = self._button("⚙ الأعمدة", "#7C3AED", self.choose_columns)
        self.exit_button = self._button("خروج", "#374151", self.close)
        self.preview_button.setEnabled(self.can("preview"))
        self.print_button.setEnabled(self.can("print"))
        self.pdf_button.setEnabled(self.can("print"))
        self.excel_button.setEnabled(self.can("export"))
        for button in (self.show_button, self.preview_button, self.print_button, self.pdf_button, self.excel_button,
                       self.columns_button, self.clear_button):
            second.addWidget(button)
        second.addStretch(1)
        second.addWidget(self.exit_button)
        outer.addLayout(first)
        outer.addLayout(second)
        return bar

    def _cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.card_cost = KpiCard("🏗", "إجمالى تكلفة المشاريع", GREEN)
        self.card_extra = KpiCard("➕", "إجمالى الأعمال الإضافية", AMBER)
        self.card_paid = KpiCard("💵", "إجمالى التحصيلات", RED)
        self.card_balance = KpiCard("🧾", "المتبقى", BLUE)
        self.card_previous = KpiCard("⏮", "رصيد سابق", PREVIOUS_COLOR)
        for card in (self.card_previous, self.card_cost, self.card_extra, self.card_paid, self.card_balance):
            row.addWidget(card, 1)
        return row

    def _table_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget()
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        style_table(self.table)                       # حدود بين الأعمدة + التفاف النصّ
        box.addWidget(self.table, 1)
        return card

    def _footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 6, 12, 6)
        label = QLabel("المتبقى")
        label.setStyleSheet("font-weight:900; font-size:14px;")
        self.total_label = QLabel("0.00")
        self.total_label.setStyleSheet(f"background:#E8F5EC; border:1px solid #BFE6CF; border-radius:8px; "
                                       f"padding:4px 14px; color:{GREEN_DARK}; font-size:16px; font-weight:900;")
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color:#6B7280; font-size:12px; font-weight:800;")
        row.addWidget(label)
        row.addWidget(self.total_label)
        row.addStretch(1)
        row.addWidget(self.count_label)
        return bar

    # ---- الفلاتر ----------------------------------------------------------------------------
    PICKS = (("customer", "العميل"), ("project", "المشروع"))

    def filters(self) -> ReportFilters:
        return ReportFilters(customer_id=self.customer.value(), project_id=self.project.value(),
                             date_from=self.date_from.value(), date_to=self.date_to.value())

    def reset_filters(self) -> None:
        for name, _title in self.PICKS:
            getattr(self, name).set_value(None)
        self.date_from.set_value(None)
        self.date_to.set_value(None)
        self.show_report()

    # ---- العرض ------------------------------------------------------------------------------
    def show_report(self) -> bool:
        """«عرض»: استعلام واحد بالفلاتر، ثم الكروت والجدول."""
        try:
            self.data = self.service.run(self.filters())
        except BusinessError as exc:
            messages.warn(self, self.TITLE, str(exc))
            return False
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, self.TITLE, exc)
            return False
        self.clock.setText(now_text())
        self.populate()
        return True

    def populate(self) -> None:
        cards = self.data["cards"]
        self.card_cost.set(fmt_money(cards["cost"]), f"{cards['projects']:,} مشروعًا")
        self.card_extra.set(fmt_money(cards["extra"]), f"{cards['extras']:,} عمل إضافي")
        self.card_paid.set(fmt_money(cards["paid"]), f"{cards['payments']:,} دفعة")
        self.card_previous.set(fmt_money(cards["previous"]), previous_sub(cards))
        self.card_balance.set(fmt_money(cards["balance"]), balance_sub(cards, "تكلفة + إضافي − مدفوعات"))
        self.total_label.setText(fmt_money(cards["balance"]))
        self.count_label.setText(f"{cards['rows']:,} حركة")
        self.fill_table()

    def visible_columns(self) -> list[str]:
        keys = [c.key for c in self.prefs.screen_columns()]
        return keys or ["cost"]

    def choose_columns(self) -> bool:
        """نافذة «⚙ اختيار الأعمدة»: تُحفظ للمستخدم الحالي ولهذا التقرير، وتسري فورًا على الشاشة."""
        dialog = ColumnsDialog(self.prefs, self.TITLE, self)
        if not dialog.exec():
            return False
        try:
            self.prefs.save()
        except OSError as exc:
            messages.show_error(self, "حفظ الأعمدة", exc)
        self.fill_table()
        return True

    @staticmethod
    def _item(text: str, key: str = "", fg: str | None = None, bg: str | None = None) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setTextAlignment(_ALIGN_CENTER if key in CENTER_COLUMNS else _ALIGN_RIGHT)
        if fg:
            item.setForeground(QBrush(QColor(fg)))
        if bg:
            item.setBackground(QBrush(QColor(bg)))
        return item

    def fill_table(self) -> None:
        columns = self.visible_columns()
        rows = shown_rows(self.data)                 # «رصيد سابق» أوّلًا إن وُجد
        cards = self.data["cards"]
        begin_fill(self.table)                       # تفريغ سريع قبل التعبئة (أداء)
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([COLUMNS[c] for c in columns])
        self.table.setRowCount(len(rows) + 1)                 # + صفّ الإجماليات
        for index, row in enumerate(rows):
            if row.get("kind") == PREVIOUS_KIND:
                self._place_previous(index, columns, row)
                continue
            kind = row.get("kind")
            for col, key in enumerate(columns):
                fg = RED if key == "paid" and kind == "payment" else None
                if key == BALANCE_KEY:
                    fg = RED if (row.get(key) or 0) < 0 else BLUE
                self.table.setItem(index, col, self._item(cell_text(key, row.get(key), kind), key, fg=fg))
        self._place_totals(len(rows), columns, cards)
        self.table.setUpdatesEnabled(True)
        fit_rows(self.table, columns.index("bian") if "bian" in columns else 0)

    def _place_previous(self, index: int, columns: list[str], row: dict[str, Any]) -> None:
        """سطر «رصيد سابق» (طلب المستخدم 2026-12-07): التاريخ والوصف والرصيد الذي يبدأ منه الرصيد التراكمي."""
        for col, (key, text) in enumerate(zip(columns, previous_cells(columns, row, PREVIOUS_TEXT_KEY))):
            fg = (RED if (row.get(key) or 0) < 0 else BLUE) if key == BALANCE_KEY else PREVIOUS_FG
            self.table.setItem(index, col, self._item(text, key, fg=fg, bg=PREVIOUS_BG))

    def _place_totals(self, index: int, columns: list[str], cards: dict[str, Any]) -> None:
        """صفّ الإجماليات: النصّ يمتدّ على ما قبل أوّل عمود مجموع، والمبالغ تحت أعمدتها."""
        bg = "#E3F4E8"
        first = min((columns.index(k) for k in (*TOTAL_KEYS, BALANCE_KEY) if k in columns), default=None)
        for col in range(len(columns)):
            self.table.setItem(index, col, self._item("", bg=bg))
        if first is None:
            self.table.setSpan(index, 0, 1, len(columns))
            self.table.setItem(index, 0, self._item("الإجماليات", fg=GREEN_DARK, bg=bg))
            return
        if first > 0:
            self.table.setSpan(index, 0, 1, first)
        self.table.setItem(index, 0, self._item("الإجماليات", fg=GREEN_DARK, bg=bg))
        for key in TOTAL_KEYS:
            if key in columns:
                self.table.setItem(index, columns.index(key), self._item(
                    fmt_money(cards.get(key, 0)), key, fg=TOTAL_COLORS[key], bg=bg))
        if BALANCE_KEY in columns:                    # آخر رصيد تراكمي = «المتبقى»
            balance = cards.get("balance", 0)        # المتبقي = رصيد سابق + المدين − الدائن = آخر رصيد تراكمي
            self.table.setItem(index, columns.index(BALANCE_KEY), self._item(
                fmt_money(balance), BALANCE_KEY, fg=RED if balance < 0 else BLUE, bg=bg))

    # ---- الطباعة والتصدير -------------------------------------------------------------------
    def filter_text(self) -> str:
        f = self.filters()
        parts = []
        for field, title in ((getattr(self, name), title) for name, title in self.PICKS):
            if field.value() is not None:
                parts.append(f"{title}: {field.text()}")
        if f.date_from or f.date_to:
            parts.append(f"الفترة: {fmt_date(f.date_from) or '…'} إلى {fmt_date(f.date_to) or '…'}")
        return " · ".join(parts) or "كلّ الحركات"

    def print_document(self) -> rp.ReportDocument:
        """صفحة الطباعة (التصميم 1): الكروت والأعمدة المختارة «للطباعة» والسطور وإجماليات التكلفة والإضافي والمدفوعات."""
        cards = self.data["cards"]
        columns = self.prefs.print_columns()
        keys = [c.key for c in columns]
        text_kinds = {c.key for c in columns if c.kind == "text"}
        rows = [[plain(cell_text(c.key, r.get(c.key), r.get("kind"))) for c in columns] for r in self.data["rows"]]
        if self.data.get("previous_row"):                # سطر «رصيد سابق» أوّل الطباعة
            rows.insert(0, [plain(t) for t in previous_cells(keys, self.data["previous_row"], PREVIOUS_TEXT_KEY)])
        totals = {k: plain(fmt_money(cards[k])) for k in TOTAL_KEYS if k in keys}
        if BALANCE_KEY in keys:                       # آخر رصيد تراكمي = «المتبقى»
            totals[BALANCE_KEY] = plain(fmt_money(cards["closing"]))
        positions = {keys.index(k): text for k, text in totals.items()}
        first = min(positions) if positions else None
        return rp.ReportDocument(
            title=self.TITLE, subtitle="تكلفة المشاريع والأعمال الإضافية والمدفوعات والمتبقي",
            filter_text=self.filter_text(),
            cards=[rp.PrintCard("رصيد سابق", plain(fmt_money(cards["previous"])), previous_sub(cards),
                                PREVIOUS_COLOR),
                   rp.PrintCard("إجمالى تكلفة المشاريع", plain(fmt_money(cards["cost"])),
                                f"{cards['projects']:,} مشروعًا", GREEN),
                   rp.PrintCard("إجمالى الأعمال الإضافية", plain(fmt_money(cards["extra"])),
                                f"{cards['extras']:,} عمل إضافي", AMBER),
                   rp.PrintCard("إجمالى التحصيلات", plain(fmt_money(cards["paid"])),
                                f"{cards['payments']:,} دفعة", "#B91C1C"),
                   rp.PrintCard("المتبقى", plain(fmt_money(cards["balance"])), balance_sub(cards, "تكلفة + إضافي − مدفوعات"), "#1D4ED8")],
            columns=[rp.PrintColumn(c.title, "right" if c.key in text_kinds else "center") for c in columns],
            rows=rows, total_index=first, total_text=positions.get(first, ""),
            extra_totals={i: t for i, t in positions.items() if i != first}, user=SESSION.username or "")

    def preview(self) -> None:
        """«معاينة»: يفتح ملفّ PDF مباشرةً في قارئ PDF."""
        try:
            rp.preview_pdf(self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "المعاينة", exc)

    def print_report(self) -> None:
        """«طباعة»: نافذة اختيار الطابعة ثم الطباعة (التصميم 1، A4 أفقي)."""
        try:
            rp.print_dialog(self, self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "الطباعة", exc)

    def save_pdf(self) -> None:
        """«PDF»: يسأل أين يحفظ، ثم يفتح الملفّ بعد الحفظ."""
        try:
            rp.save_pdf_dialog(self, self.print_document())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حفظ PDF", exc)

    def write_pdf(self, path: Path) -> int:
        return rp.write_pdf(self.print_document(), path)

    def export_excel(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", f"{self.TITLE}.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        """Excel: ورقة «التقرير» (الأعمدة المختارة «للطباعة / Excel») بصفّ إجماليات للتكلفة والإضافي والمدفوعات."""
        cards = self.data["cards"]
        rows = [{**r, **{k: (r[k] if r.get("kind") == KIND_OF[k] else None) for k in MONEY_COLUMNS}}
                for r in shown_rows(self.data)]
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("إجمالى تكلفة المشاريع", cards["cost"]), ("إجمالى الأعمال الإضافية", cards["extra"]),
                 ("إجمالى التحصيلات", cards["paid"]), ("المتبقى", cards["balance"]),
                 ("رصيد سابق", cards["previous"])],
                self.prefs.print_columns(), rows, SESSION.username or "", total_key="cost",
                extra_total_keys=("extra", "paid"), total_values={BALANCE_KEY: cards["closing"]})
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows):,} حركة.")
        return True


__all__ = ["CustomerStatementScreen"]
