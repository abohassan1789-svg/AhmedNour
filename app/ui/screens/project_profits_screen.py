"""شاشة «أرباح المشاريع» (المرحلة 10-أ) — بقالب التقارير المعتمد نفسه (الأكسس: ``FMO3amil``):

```
┌ ترويسة خضراء: 💰 أرباح المشاريع ································· المستخدم · التاريخ ┐
│ المشروع [🔍✕] · من · إلى · نسبة التكلفة الإضافية للمشروع المحدَّد (للعرض فقط)                │
│ [🔎 عرض] [👁 معاينة] [🖨 طباعة] [PDF] [Excel] [⚙ الأعمدة] [✖ تفريغ] [خروج]                  │
├ ست كروت: مدفوعات العملاء · المشتريات · المصروفات · حساب المقاولين · حساب العمال · صافي الربح ───┤
│ جدول المشاريع بحدود ونصّ ملتفّ + صفّ الإجماليات                                              │
│ تفاصيل المشروع المحدَّد (يُحمَّل عند اختيار صفّه): التاريخ · البند · الجهة · البيان · له · عليه │
```

* **المعادلة كالأكسس حرفيًّا** (``FMO3amil``): صافي الربح = مدفوعات العملاء − المشتريات − المصروفات − حساب المقاولين −
  حساب العمّال، بالفترة، دون «نسبة التكلفة الإضافية» (تُعرض للعلم فقط)؛ انظر ``project_profits_repository``.
* **تطوير:** الأكسس يعرض مشروعًا واحدًا؛ هنا كلّ المشاريع (أو المشروع المحدَّد) وتفاصيل المشروع عند اختياره.
* الفلاتر: المشروع بنافذة بحث منبثقة 🔍 (تُحمَّل عند فتحها فقط) ومن/إلى تاريخ. قراءة فقط.
* الطباعة (التصميم 1) وPDF وExcel واختيار الأعمدة من القالب المشترك. الصلاحيات
  ``proj.project_profits.view/preview/print/export``.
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
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.project_profits_service import ProjectProfitsService, ReportFilters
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

# أعمدة الجدول (المفتاح، العنوان، النوع، تظهر في الشاشة، تظهر في الطباعة/PDF/Excel) — ويختار المستخدم منها (⚙ الأعمدة).
COLUMNS_SPEC = (
    ReportColumn("serial", "م", "int"),
    ReportColumn("project_name", "اسم المشروع", "text"),
    ReportColumn("customer_name", "اسم العميل", "text"),
    ReportColumn("r1", "مدفوعات العملاء", "money"),
    ReportColumn("s1", "المشتريات", "money"),
    ReportColumn("s2", "المصروفات", "money"),
    ReportColumn("s3", "حساب المقاولين", "money"),
    ReportColumn("s4", "حساب العمال", "money"),
    ReportColumn("safi", "صافي الربح", "money"),
    ReportColumn("lines_count", "عدد الحركات", "int", screen=False, print=False),
)
COLUMNS = {c.key: c.title for c in COLUMNS_SPEC}
MONEY_COLUMNS = {"r1", "s1", "s2", "s3", "s4", "safi"}
TOTAL_KEYS = ("r1", "s1", "s2", "s3", "s4", "safi")
CENTER_COLUMNS = {"serial", "lines_count", *MONEY_COLUMNS}
COLUMN_COLORS = {"r1": BLUE, "s1": AMBER, "s2": AMBER, "s3": AMBER, "s4": AMBER, "safi": GREEN_DARK}
DASH_WHEN_EMPTY = {"customer_name"}

DETAIL_HEADERS = ("التاريخ", "البند", "الجهة", "البيان", "له (إيراد)", "عليه (تكلفة)")
DETAIL_KEYS = ("entry_date", "kind", "party_name", "description", "debit", "credit")
DETAIL_WIDTHS = (110, 140, 200, 0, 130, 130)

_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter       # تُحسب مرّة واحدة (أداء)
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter


def cell_text(key: str, value: Any) -> str:
    if key in MONEY_COLUMNS:
        return fmt_money(value)
    if key == "serial":
        return str(int(value or 0))
    if key == "lines_count":
        return fmt_int(value)
    if value in (None, ""):
        return "—" if key in DASH_WHEN_EMPTY else ""
    return str(value)


def rate_text(rate: float) -> str:
    """«نسبة التكلفة الإضافية» (كسر عشري) نسبةً مئوية: 0.1 ← «10%»."""
    percent = round(float(rate or 0) * 100, 2)
    return f"{percent:g}%"


class ProjectProfitsScreen(QWidget):
    TARGET = "project_profits"
    TITLE = "أرباح المشاريع"
    ICON = "💰"
    SUBTITLE = "مدفوعات العملاء − المشتريات − المصروفات − حساب المقاولين − حساب العمال"

    def __init__(self, service: ProjectProfitsService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or ProjectProfitsService()
        self.data: dict[str, Any] = {"rows": [], "cards": {}}
        self.detail: dict[str, Any] = {"project_id": None, "lines": [], "extra_cost_rate": 0.0}
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, COLUMNS_SPEC)
        self.setObjectName("projectProfits")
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
        root.addWidget(self._table_card(), 3)
        root.addWidget(self._detail_card(), 2)
        root.addWidget(self._footer())
        self.show_report()

    # ---- الصلاحيات --------------------------------------------------------------------------
    def can(self, action: str) -> bool:
        return SESSION.can(self.service.code(action))

    # ---- البناء -----------------------------------------------------------------------------
    @staticmethod
    def _style() -> str:
        return f"""
            QWidget#projectProfits {{ background:#EEF2F6; }}
            QWidget#projectProfits QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:#111827; }}
            QWidget#projectProfits QLabel {{ background:transparent; }}
            QFrame#card {{ background:#FFFFFF; border:1px solid #E5E7EB; border-radius:10px; }}
            QFrame#reportHeader {{ background:{GREEN}; border-radius:10px; }}
            QFrame#reportHeader QLabel {{ color:#FFFFFF; }}
            QLabel#pill {{ border:1px solid rgba(255,255,255,0.35); background:rgba(255,255,255,0.10);
                border-radius:8px; padding:5px 12px; font-size:13px; color:#FFFFFF; }}
            QDateEdit {{ background:#FFFFFF; color:#374151; border:1px solid #D1D5DB; border-radius:6px;
                padding:4px 8px; min-height:22px; }}
            QLabel#fieldLabel {{ font-weight:900; font-size:13px; }}
            QLabel#sectionTitle {{ font-weight:900; font-size:14px; color:{GREEN_DARK}; }}
            QLabel#tag {{ background:#E8F5EC; border:1px solid #BFE6CF; border-radius:10px; padding:1px 10px;
                font-size:12px; color:{GREEN_DARK}; }}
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
        sub = QLabel(f"— {self.SUBTITLE}")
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
        self.project = self._pick("المشروع", "prj", 320)
        self.date_from, self.date_to = NullableDateEdit(today=True), NullableDateEdit(today=True)   # افتراضيًّا اليوم
        for edit in (self.date_from, self.date_to):
            edit.setFixedWidth(128)
        self.rate_label = QLabel("")
        self.rate_label.setStyleSheet(f"color:{AMBER}; font-size:12px; font-weight:800;")
        first.addLayout(self._field("المشروع", self.project))
        first.addLayout(self._field("من تاريخ", self.date_from))
        first.addLayout(self._field("إلى تاريخ", self.date_to))
        first.addWidget(self.rate_label)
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
        self.card_r1 = KpiCard("💵", "مدفوعات العملاء", BLUE)
        self.card_s1 = KpiCard("🧾", "المشتريات", AMBER)
        self.card_s2 = KpiCard("💸", "المصروفات", AMBER)
        self.card_s3 = KpiCard("🧱", "حساب المقاولين", AMBER)
        self.card_s4 = KpiCard("👷", "حساب العمال", AMBER)
        self.card_safi = KpiCard("📈", "صافي الربح", GREEN)
        for card in (self.card_r1, self.card_s1, self.card_s2, self.card_s3, self.card_s4, self.card_safi):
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
        self.table.currentCellChanged.connect(self._row_changed)
        box.addWidget(self.table, 1)
        return card

    def _detail_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        box.setContentsMargins(8, 6, 8, 6)
        box.setSpacing(4)
        head = QHBoxLayout()
        self.detail_title = QLabel("📋 تفاصيل المشروع المحدَّد")
        self.detail_title.setObjectName("sectionTitle")
        self.detail_count = QLabel("")
        self.detail_count.setObjectName("tag")
        self.detail_count.setVisible(False)
        hint = QLabel("اختر صفًّا في الجدول لعرض تفاصيله — الإيراد «له» والتكاليف «عليه»")
        hint.setStyleSheet("color:#6B7280; font-size:12px; font-weight:800;")
        head.addWidget(self.detail_title)
        head.addWidget(self.detail_count)
        head.addStretch(1)
        head.addWidget(hint)
        self.detail_table = QTableWidget()
        self.detail_table.verticalHeader().setVisible(False)
        self.detail_table.verticalHeader().setDefaultSectionSize(25)
        self.detail_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.detail_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.detail_table.setAlternatingRowColors(True)
        style_table(self.detail_table)
        self.detail_table.setWordWrap(False)
        self.detail_table.setColumnCount(len(DETAIL_HEADERS))
        self.detail_table.setHorizontalHeaderLabels(list(DETAIL_HEADERS))
        header = self.detail_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Fixed)
        header.setSectionResizeMode(DETAIL_KEYS.index("description"), QHeaderView.Stretch)   # البيان يأخذ الباقي
        for key, width in zip(DETAIL_KEYS, DETAIL_WIDTHS):
            if key != "description":
                self.detail_table.setColumnWidth(DETAIL_KEYS.index(key), width)
        box.addLayout(head)
        box.addWidget(self.detail_table, 1)
        return card

    def _footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("card")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 6, 12, 6)
        label = QLabel("صافي الربح")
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
    def filters(self) -> ReportFilters:
        return ReportFilters(project_id=self.project.value(), date_from=self.date_from.value(),
                             date_to=self.date_to.value())

    def reset_filters(self) -> None:
        self.project.set_value(None)
        self.date_from.set_today()                   # «تفريغ» يُعيد التاريخ الافتراضي: اليوم
        self.date_to.set_today()
        self.show_report()

    # ---- العرض ------------------------------------------------------------------------------
    def show_report(self) -> bool:
        """«عرض»: استعلام واحد بالفلاتر، ثم الكروت والجدول؛ وتُحمَّل تفاصيل أوّل مشروع."""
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
        self.card_r1.set(fmt_money(cards["r1"]), f"{cards['rows']:,} مشروعًا")
        self.card_s1.set(fmt_money(cards["s1"]), "فواتير الشراء")
        self.card_s2.set(fmt_money(cards["s2"]), "عامل الشركة")
        self.card_s3.set(fmt_money(cards["s3"]), "عقود المقاولين")
        self.card_s4.set(fmt_money(cards["s4"]), "حساب العمّال")
        self.card_safi.set(fmt_money(cards["safi"]), f"{cards['winners']:,} رابح · {cards['losers']:,} خاسر")
        self.total_label.setText(fmt_money(cards["safi"]))
        self.count_label.setText(f"{cards['rows']:,} مشروعًا — {cards['active']:,} منها بحركة")
        self.fill_table()
        self.clear_detail()
        if self.data["rows"]:
            self.table.blockSignals(True)
            self.table.setCurrentCell(0, 0)           # أوّل مشروع محدَّد، وتُحمَّل تفاصيله مرّة واحدة
            self.table.blockSignals(False)
            self.load_detail(self.data["rows"][0])

    def visible_columns(self) -> list[str]:
        keys = [c.key for c in self.prefs.screen_columns()]
        return keys or ["safi"]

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

    @staticmethod
    def _color(key: str, row: dict[str, Any]) -> str | None:
        if key == "safi":
            return RED if row["safi"] < 0 else GREEN_DARK
        return COLUMN_COLORS.get(key)

    def fill_table(self) -> None:
        columns = self.visible_columns()
        rows = self.data["rows"]
        cards = self.data["cards"]
        begin_fill(self.table)                       # تفريغ سريع قبل التعبئة (أداء)
        self.table.blockSignals(True)
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([COLUMNS[c] for c in columns])
        self.table.setRowCount(len(rows) + 1)                 # + صفّ الإجماليات
        for index, row in enumerate(rows):
            for col, key in enumerate(columns):
                self.table.setItem(index, col, self._item(cell_text(key, row.get(key)), key,
                                                          fg=self._color(key, row)))
        self._place_totals(len(rows), columns, cards)
        self.table.setUpdatesEnabled(True)
        fit_rows(self.table, columns.index("project_name") if "project_name" in columns else 0)
        self.table.blockSignals(False)

    def _place_totals(self, index: int, columns: list[str], cards: dict[str, Any]) -> None:
        """صفّ الإجماليات: النصّ يمتدّ على ما قبل أوّل عمود مجموع، والمبالغ تحت أعمدتها."""
        bg = "#E3F4E8"
        first = min((columns.index(k) for k in TOTAL_KEYS if k in columns), default=None)
        label = f"الإجماليات — {cards.get('rows', 0):,} مشروعًا"
        for col in range(len(columns)):
            self.table.setItem(index, col, self._item("", bg=bg))
        if first is None:
            self.table.setSpan(index, 0, 1, len(columns))
            self.table.setItem(index, 0, self._item(label, fg=GREEN_DARK, bg=bg))
            return
        if first > 0:
            self.table.setSpan(index, 0, 1, first)
        self.table.setItem(index, 0, self._item(label, fg=GREEN_DARK, bg=bg))
        for key in TOTAL_KEYS:
            if key in columns:
                color = (RED if cards.get(key, 0) < 0 else GREEN_DARK) if key == "safi" else COLUMN_COLORS[key]
                self.table.setItem(index, columns.index(key), self._item(
                    fmt_money(cards.get(key, 0)), key, fg=color, bg=bg))

    # ---- تفاصيل المشروع المحدَّد ------------------------------------------------------------
    def _row_changed(self, row: int, _col: int, _prev_row: int, _prev_col: int) -> None:
        rows = self.data["rows"]
        if 0 <= row < len(rows):
            self.load_detail(rows[row])

    def clear_detail(self) -> None:
        self.detail = {"project_id": None, "lines": [], "extra_cost_rate": 0.0}
        self.detail_table.setRowCount(0)
        self.detail_title.setText("📋 تفاصيل المشروع المحدَّد")
        self.detail_count.setVisible(False)
        self.rate_label.setText("")

    def load_detail(self, row: dict[str, Any]) -> bool:
        """سطور المشروع المختار (استعلام واحد) ونسبته الإضافية للعلم."""
        if self.detail.get("project_id") == row["id"]:
            return True
        try:
            self.detail = self.service.details(row["id"], self.filters())
        except BusinessError as exc:
            messages.warn(self, self.TITLE, str(exc))
            return False
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, self.TITLE, exc)
            return False
        lines = self.detail["lines"]
        self.detail_title.setText(f"📋 تفاصيل المشروع المحدَّد: {row['project_name']}")
        self.detail_count.setText(f"{len(lines):,} سطرًا")
        self.detail_count.setVisible(True)
        self.rate_label.setText(f"نسبة التكلفة الإضافية للمشروع المحدَّد: {rate_text(self.detail['extra_cost_rate'])} "
                                "(للعرض فقط كالأكسس — لا تدخل الحساب)")
        table = self.detail_table
        table.setUpdatesEnabled(False)
        table.setRowCount(len(lines))
        for index, line in enumerate(lines):
            for col, key in enumerate(DETAIL_KEYS):
                if key in ("debit", "credit"):
                    value = line[key]
                    text = fmt_money(value) if value else ""
                    color = BLUE if key == "debit" else AMBER
                    item = self._item(text, "money", fg=color)
                elif key == "entry_date":
                    item = self._item(fmt_date(line[key]), "serial")
                else:
                    item = self._item("" if line.get(key) is None else str(line[key]), key)
                table.setItem(index, col, item)
        table.setUpdatesEnabled(True)
        return True

    # ---- الطباعة والتصدير -------------------------------------------------------------------
    def filter_text(self) -> str:
        f = self.filters()
        parts = []
        if self.project.value() is not None:
            parts.append(f"المشروع: {self.project.text()}")
        if f.date_from or f.date_to:
            parts.append(f"الفترة: {fmt_date(f.date_from) or '…'} إلى {fmt_date(f.date_to) or '…'}")
        return " · ".join(parts) or "كلّ المشاريع"

    def print_document(self) -> rp.ReportDocument:
        """صفحة الطباعة (التصميم 1): الكروت الستّة والأعمدة المختارة «للطباعة» والسطور وإجماليات المبالغ."""
        cards = self.data["cards"]
        columns = self.prefs.print_columns()
        keys = [c.key for c in columns]
        text_kinds = {c.key for c in columns if c.kind == "text"}
        rows = [[plain(cell_text(c.key, r.get(c.key))) for c in columns] for r in self.data["rows"]]
        totals = {k: plain(fmt_money(cards[k])) for k in TOTAL_KEYS if k in keys}
        positions = {keys.index(k): text for k, text in totals.items()}
        first = min(positions) if positions else None
        return rp.ReportDocument(
            title=self.TITLE, subtitle=self.SUBTITLE, filter_text=self.filter_text(),
            cards=[rp.PrintCard("مدفوعات العملاء", plain(fmt_money(cards["r1"])), f"{cards['rows']:,} مشروعًا", BLUE),
                   rp.PrintCard("المشتريات", plain(fmt_money(cards["s1"])), "فواتير الشراء", AMBER),
                   rp.PrintCard("المصروفات", plain(fmt_money(cards["s2"])), "عامل الشركة", AMBER),
                   rp.PrintCard("حساب المقاولين", plain(fmt_money(cards["s3"])), "عقود المقاولين", AMBER),
                   rp.PrintCard("حساب العمال", plain(fmt_money(cards["s4"])), "حساب العمّال", AMBER),
                   rp.PrintCard("صافي الربح", plain(fmt_money(cards["safi"])),
                                f"{cards['winners']:,} رابح · {cards['losers']:,} خاسر", GREEN)],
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
        """Excel: ورقة «التقرير» (الأعمدة المختارة «للطباعة / Excel») بصفّ إجماليات لكلّ المبالغ."""
        cards = self.data["cards"]
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("مدفوعات العملاء", cards["r1"]), ("المشتريات", cards["s1"]), ("المصروفات", cards["s2"]),
                 ("حساب المقاولين", cards["s3"]), ("حساب العمال", cards["s4"]), ("صافي الربح", cards["safi"])],
                self.prefs.print_columns(), self.data["rows"], SESSION.username or "", total_key="r1",
                extra_total_keys=("s1", "s2", "s3", "s4", "safi"))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(self.data['rows']):,} مشروعًا.")
        return True


__all__ = ["ProjectProfitsScreen"]
