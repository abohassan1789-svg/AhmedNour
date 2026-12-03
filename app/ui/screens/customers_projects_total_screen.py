"""شاشة «إجمالى مشاريع العملاء» (المرحلة 9 — التقرير 9) — بقالب التقارير المعتمد نفسه **بلا رسم بياني**:

```
┌ ترويسة خضراء: 📊 إجمالى مشاريع العملاء ························· المستخدم · التاريخ ┐
│ العميل [🔍✕] · المشروع [🔍✕] · التجميع حسب [العميل | المشروع]                                  │
│ [🔎 عرض] [👁 معاينة] [🖨 طباعة] [PDF] [Excel] [⚙ الأعمدة] [✖ تفريغ] [خروج]                     │
├ أربع كروت: إجمالى تكلفة المشاريع · الأعمال الإضافية · المدفوعات · الرصيد ─────────────────────────┤
│ جدول مجمَّع بحدود ونصّ ملتفّ: م · اسم المشروع · اسم العميل · تكلفة المشروع · الأعمال الإضافية ·    │
│ المدفوعات · الرصيد — لكلّ مجموعة سطر عنوان وسطر «الإجمالى»، وصفّ الإجماليات العام في آخره          │
```

* **الحسابات كما في الأكسس** (``TotalCus``، انظر ``customers_projects_total_repository``): لكلّ (عميل، مشروع)
  الرصيد = تكلفة + إضافي − مدفوعات؛ **بلا رصيد متراكم**. و«م» تسلسل مستمرّ على السطور.
* **التجميع** (طلب المستخدم 2026-12-03): بالعميل (كالأكسس) أو بالمشروع — واحد منهما، والسطور نفسها.
* الفلاتر: العميل والمشروع بنوافذ بحث منبثقة 🔍 (``PickField``) تُحمَّل عند فتحها فقط. قراءة فقط.
* الطباعة (التصميم 1) وPDF وExcel واختيار الأعمدة من القالب المشترك. الصلاحيات
  ``rep.customers_projects_total.view/preview/print/export``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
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
from app.services.customers_projects_total_service import CustomersProjectsTotalService, ReportFilters
from app.services.errors import BusinessError
from app.ui.common import messages
from app.ui.common import report_print as rp
from app.ui.common.report_columns import ColumnPrefs, ColumnsDialog, ReportColumn
from app.ui.common.report_excel import write_report_workbook
from app.ui.common.report_table import begin_fill, fit_rows, style_table
from app.ui.common.theme import FONT_FAMILY
from app.ui.screens.bank_screen import PickField
from app.ui.screens.dashboard_screen import now_text
from app.ui.screens.dashboard_widgets import fmt_int, fmt_money, plain
from app.ui.screens.purchase_report_screen import BLUE, GREEN, GREEN_DARK, RED, KpiCard

AMBER = "#B45309"
GROUP_BG = "#DDF3E6"
TOTAL_BG = "#E8F5EC"

# أعمدة الكشف (المفتاح، العنوان، النوع) — ويختار المستخدم منها (⚙ الأعمدة).
COLUMNS_SPEC = (
    ReportColumn("serial", "م", "int"),
    ReportColumn("project_name", "اسم المشروع", "text"),
    ReportColumn("customer_name", "اسم العميل", "text"),
    ReportColumn("cost", "تكلفة المشروع", "money"),
    ReportColumn("extra", "الأعمال الإضافية", "money"),
    ReportColumn("paid", "المدفوعات", "money"),
    ReportColumn("balance", "الرصيد", "money"),
)
COLUMNS = {c.key: c.title for c in COLUMNS_SPEC}
MONEY_COLUMNS = ("cost", "extra", "paid", "balance")
CENTER_COLUMNS = {"serial", "cost", "extra", "paid", "balance"}
_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter       # تُحسب مرّة واحدة (أداء)
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter
MONEY_COLORS = {"cost": GREEN_DARK, "extra": AMBER, "paid": RED, "balance": BLUE}
GROUP_LABELS = (("customer", "العميل"), ("project", "المشروع"))


def cell_text(key: str, value: Any) -> str:
    if key in MONEY_COLUMNS:
        return fmt_money(value)
    if key == "serial":
        return fmt_int(value).replace(",", "")
    return "" if value is None else str(value)


def first_money(keys: list[str]) -> int | None:
    return min((keys.index(k) for k in MONEY_COLUMNS if k in keys), default=None)


class CustomersProjectsTotalScreen(QWidget):
    TARGET = "customers_projects_total"
    TITLE = "إجمالى مشاريع العملاء"
    ICON = "📊"

    def __init__(self, service: CustomersProjectsTotalService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or CustomersProjectsTotalService()
        self.data: dict[str, Any] = {"rows": [], "items": [], "cards": {}}
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, COLUMNS_SPEC)
        self.group_by = "customer"
        self.setObjectName("customersProjectsTotal")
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
            QWidget#customersProjectsTotal {{ background:#EEF2F6; }}
            QWidget#customersProjectsTotal QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:#111827; }}
            QWidget#customersProjectsTotal QLabel {{ background:transparent; }}
            QFrame#card {{ background:#FFFFFF; border:1px solid #E5E7EB; border-radius:10px; }}
            QFrame#reportHeader {{ background:{GREEN}; border-radius:10px; }}
            QFrame#reportHeader QLabel {{ color:#FFFFFF; }}
            QLabel#pill {{ border:1px solid rgba(255,255,255,0.35); background:rgba(255,255,255,0.10);
                border-radius:8px; padding:5px 12px; font-size:13px; color:#FFFFFF; }}
            QLabel#fieldLabel {{ font-weight:900; font-size:13px; }}
            QPushButton#groupChoice {{ background:#F3F4F6; color:#374151; border:1px solid #D1D5DB; padding:6px 16px;
                font-weight:900; font-size:13px; }}
            QPushButton#groupChoice:checked {{ background:{GREEN}; color:#FFFFFF; border-color:{GREEN_DARK}; }}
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
        sub = QLabel("— لكلّ عميل ومشروع: التكلفة والإضافي والمدفوعات والرصيد")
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

    def _group_choice(self) -> QHBoxLayout:
        """«التجميع حسب»: زرّان متبادلان (العميل | المشروع) — واحد منهما دائمًا، ويعيد العرض فورًا."""
        row = QHBoxLayout()
        row.setSpacing(0)
        self.group_buttons: dict[str, QPushButton] = {}
        self._group_group = QButtonGroup(self)
        self._group_group.setExclusive(True)
        for index, (key, title) in enumerate(GROUP_LABELS):
            button = QPushButton(title)
            button.setObjectName("groupChoice")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            radius = ("border-top-right-radius:7px; border-bottom-right-radius:7px; "
                      "border-top-left-radius:0; border-bottom-left-radius:0;") if index == 0 else (
                      "border-top-left-radius:7px; border-bottom-left-radius:7px; "
                      "border-top-right-radius:0; border-bottom-right-radius:0;")
            button.setStyleSheet(f"QPushButton#groupChoice {{ {radius} }}")
            button.clicked.connect(lambda _checked=False, k=key: self.set_group_by(k))
            self._group_group.addButton(button)
            self.group_buttons[key] = button
            row.addWidget(button)
        self.group_buttons[self.group_by].setChecked(True)
        return row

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
        first.addLayout(self._field("العميل", self.customer))
        first.addLayout(self._field("المشروع", self.project))
        group_label = QLabel("التجميع حسب")
        group_label.setObjectName("fieldLabel")
        first.addWidget(group_label)
        first.addLayout(self._group_choice())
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
        self.card_paid = KpiCard("💵", "إجمالى المدفوعات", RED)
        self.card_balance = KpiCard("🧾", "إجمالى الرصيد", BLUE)
        for card in (self.card_cost, self.card_extra, self.card_paid, self.card_balance):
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
        label = QLabel("إجمالى الرصيد")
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

    # ---- الفلاتر والتجميع -------------------------------------------------------------------
    PICKS = (("customer", "العميل"), ("project", "المشروع"))

    def filters(self) -> ReportFilters:
        return ReportFilters(customer_id=self.customer.value(), project_id=self.project.value(),
                             group_by=self.group_by)

    def set_group_by(self, key: str) -> None:
        """يغيّر التجميع (بالعميل أو بالمشروع) ويعيد العرض بالفلاتر نفسها."""
        self.group_by = key
        self.group_buttons[key].setChecked(True)
        self.show_report()

    def reset_filters(self) -> None:
        for name, _title in self.PICKS:
            getattr(self, name).set_value(None)
        self.group_by = "customer"
        self.group_buttons["customer"].setChecked(True)
        self.show_report()

    # ---- العرض ------------------------------------------------------------------------------
    def show_report(self) -> bool:
        """«عرض»: استعلام واحد بالفلاتر والتجميع، ثم الكروت والجدول."""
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
        self.card_extra.set(fmt_money(cards["extra"]), f"لـ {cards['customers']:,} عميلًا")
        self.card_paid.set(fmt_money(cards["paid"]), "تحصيلات العملاء")
        self.card_balance.set(fmt_money(cards["balance"]), "تكلفة + إضافي − مدفوعات")
        self.total_label.setText(fmt_money(cards["balance"]))
        self.count_label.setText(f"{cards['rows']:,} سطرًا — {cards['customers']:,} عميلًا")
        self.fill_table()

    def visible_columns(self) -> list[str]:
        keys = [c.key for c in self.prefs.screen_columns()]
        return keys or ["balance"]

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
        rows = self.data["rows"]
        cards = self.data["cards"]
        begin_fill(self.table)                       # تفريغ سريع قبل التعبئة (أداء)
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([COLUMNS[c] for c in columns])
        self.table.setRowCount(len(rows) + 1)                 # + صفّ الإجماليات العام
        group_icon = "👤" if self.data["filters"].group_by == "customer" else "🏗"
        for index, row in enumerate(rows):
            kind = row["kind"]
            if kind == "group":                                # عنوان المجموعة: خليّة واحدة بعرض الجدول
                for col in range(len(columns)):
                    self.table.setItem(index, col, self._item("", bg=GROUP_BG))
                self.table.setItem(index, 0, self._item(f"{group_icon}  {row['title']}", fg=GREEN_DARK, bg=GROUP_BG))
                if len(columns) > 1:
                    self.table.setSpan(index, 0, 1, len(columns))
            elif kind == "total":                              # إجمالى المجموعة
                self._place_totals(index, columns, row, row["title"], TOTAL_BG)
            else:
                for col, key in enumerate(columns):
                    fg = MONEY_COLORS.get(key) if key in ("paid", "balance") else None
                    self.table.setItem(index, col, self._item(cell_text(key, row.get(key)), key, fg=fg))
        self._place_totals(len(rows), columns, cards, "الإجماليات", TOTAL_BG)
        self.table.setUpdatesEnabled(True)
        fit_rows(self.table, columns.index("project_name") if "project_name" in columns else 0)

    def _place_totals(self, index: int, columns: list[str], sums: dict[str, Any], label: str, bg: str) -> None:
        """صفّ إجماليات: النصّ يمتدّ على ما قبل أوّل عمود مبلغ، والمبالغ تحت أعمدتها."""
        first = first_money(columns)
        for col in range(len(columns)):
            self.table.setItem(index, col, self._item("", bg=bg))
        if first is None:
            if len(columns) > 1:
                self.table.setSpan(index, 0, 1, len(columns))
            self.table.setItem(index, 0, self._item(label, fg=GREEN_DARK, bg=bg))
            return
        if first > 0:
            self.table.setSpan(index, 0, 1, first)
        self.table.setItem(index, 0, self._item(label, fg=GREEN_DARK, bg=bg))
        for key in MONEY_COLUMNS:
            if key in columns:
                self.table.setItem(index, columns.index(key), self._item(
                    fmt_money(sums.get(key, 0)), key, fg=MONEY_COLORS[key] if key != "cost" else GREEN_DARK, bg=bg))

    # ---- الطباعة والتصدير -------------------------------------------------------------------
    def filter_text(self) -> str:
        parts = []
        for field, title in ((getattr(self, name), title) for name, title in self.PICKS):
            if field.value() is not None:
                parts.append(f"{title}: {field.text()}")
        parts.append("التجميع حسب: " + dict(GROUP_LABELS)[self.group_by])
        return " · ".join(parts)

    def print_document(self) -> rp.ReportDocument:
        """صفحة الطباعة (التصميم 1): الكروت والأعمدة المختارة «للطباعة» والسطور مجمَّعة، وإجماليات المبالغ."""
        cards = self.data["cards"]
        columns = self.prefs.print_columns()
        keys = [c.key for c in columns]
        text_kinds = {c.key for c in columns if c.kind == "text"}
        span = first_money(keys)
        rows: list[list[str]] = []
        styles: dict[int, str] = {}
        for row in self.data["rows"]:
            if row["kind"] == "group":
                styles[len(rows)] = "group"
                rows.append([row["title"]] + [""] * (len(columns) - 1))
            elif row["kind"] == "total":
                if span is None:                                   # بلا أعمدة مبالغ: لا معنى لإجمالي المجموعة
                    continue
                styles[len(rows)] = "subtotal"
                cells = [""] * len(keys)
                for i, key in enumerate(keys):
                    if i >= max(span, 1) and key in MONEY_COLUMNS:
                        cells[i] = plain(fmt_money(row[key]))
                cells[0] = row["title"]
                rows.append(cells)
            else:
                rows.append([plain(cell_text(c.key, row.get(c.key))) for c in columns])
        totals = {k: plain(fmt_money(cards[k])) for k in MONEY_COLUMNS if k in keys}
        positions = {keys.index(k): text for k, text in totals.items()}
        first = min(positions) if positions else None
        return rp.ReportDocument(
            title=self.TITLE, subtitle="لكلّ عميل ومشروع: التكلفة والإضافي والمدفوعات والرصيد",
            filter_text=self.filter_text(),
            cards=[rp.PrintCard("إجمالى تكلفة المشاريع", plain(fmt_money(cards["cost"])),
                                f"{cards['projects']:,} مشروعًا", GREEN),
                   rp.PrintCard("إجمالى الأعمال الإضافية", plain(fmt_money(cards["extra"])),
                                f"لـ {cards['customers']:,} عميلًا", AMBER),
                   rp.PrintCard("إجمالى المدفوعات", plain(fmt_money(cards["paid"])), "تحصيلات العملاء", "#B91C1C"),
                   rp.PrintCard("إجمالى الرصيد", plain(fmt_money(cards["balance"])), "تكلفة + إضافي − مدفوعات",
                                "#1D4ED8")],
            columns=[rp.PrintColumn(c.title, "right" if c.key in text_kinds else "center") for c in columns],
            rows=rows, total_index=first, total_text=positions.get(first, ""),
            extra_totals={i: t for i, t in positions.items() if i != first}, user=SESSION.username or "",
            row_styles=styles, subtotal_span=max(span or 1, 1))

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
        """Excel: ورقة «التقرير» (الأعمدة المختارة «للطباعة / Excel») بسطور العميل/المشروع بترتيب التجميع (دون أسطر
        العناوين والإجماليات الفرعية فتبقى صالحة للفلترة)، وصفّ إجماليات بصيغة SUBTOTAL."""
        cards = self.data["cards"]
        rows = [r for r in self.data["rows"] if r["kind"] == "item"]
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("إجمالى تكلفة المشاريع", cards["cost"]), ("إجمالى الأعمال الإضافية", cards["extra"]),
                 ("إجمالى المدفوعات", cards["paid"]), ("إجمالى الرصيد", cards["balance"])],
                self.prefs.print_columns(), rows, SESSION.username or "", total_key="cost",
                extra_total_keys=("extra", "paid", "balance"))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows):,} سطرًا.")
        return True


__all__ = ["CustomersProjectsTotalScreen"]
