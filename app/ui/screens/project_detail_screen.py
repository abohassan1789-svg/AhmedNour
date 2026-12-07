"""شاشة «التقرير التفصيلي للمشروع» (المرحلة 10-أ) — بقالب التقارير المعتمد (الأكسس: ``AccProject``):

```
┌ ترويسة خضراء: 📑 التقرير التفصيلي للمشروع ························ المستخدم · التاريخ ┐
│ المشروع [🔍✕] · العميل [🔍✕] · الوحدة [🔍✕] · من · إلى                                       │
│ [🔎 عرض] [👁 معاينة] [🖨 طباعة] [PDF] [Excel] [⚙ الأعمدة] [✖ تفريغ] · نسبة التكلفة الإضافية [خروج] │
├ خمس كروت: الإيرادات · المصروفات · قيمة التكلفة الإضافية · صافي المصروفات · الربح ──────────────┤
│ شريط «حسب النوع»: عقود مقاولين · فواتير مشتريات · حساب عمال · مصروفات · مدفوعات عملاء         │
│ جدول السطور بحدود ونصّ ملتفّ + صفّ الإجماليات                                                │
└ عدد السطور ······································································ الربح ┘
```

* **الحساب كتقرير الأكسس حرفيًّا** (انظر ``project_detail_service``): الربح = الإيرادات − (المصروفات + المصروفات ×
  نسبة التكلفة الإضافية للمشروع المختار).
* **تطوير:** فلاتر بنافذة بحث 🔍 (تُحمَّل عند فتحها فقط)، وعمود «الجهة»، واسم الوحدة الصحيح، وشريط «حسب النوع».
* الطباعة (التصميم 1) وPDF وExcel واختيار الأعمدة من القالب المشترك. الصلاحيات
  ``proj.project_detail.view/preview/print/export``. قراءة فقط.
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
from app.services.project_detail_service import ProjectDetailService, ReportFilters
from app.ui.common import messages
from app.ui.common import report_print as rp
from app.ui.common.report_columns import ColumnPrefs, ColumnsDialog, ReportColumn
from app.ui.common.report_excel import write_report_workbook
from app.ui.common.report_table import begin_fill, fit_rows, style_table
from app.ui.common.theme import FONT_FAMILY
from app.ui.screens.bank_screen import PickField
from app.ui.screens.dashboard_screen import now_text
from app.ui.screens.dashboard_widgets import fmt_date, fmt_money, plain
from app.ui.screens.projects_screen import NullableDateEdit
from app.ui.screens.purchase_report_screen import BLUE, GREEN, GREEN_DARK, RED, KpiCard
from app.ui.screens.subcontracts_screen import qty_text

AMBER = "#B45309"
PURPLE = "#7C3AED"

# أعمدة الجدول (أعمدة تقرير الأكسس + «م» و«الجهة» تطويرًا) — ويختار المستخدم منها (⚙ الأعمدة).
COLUMNS_SPEC = (
    ReportColumn("serial", "م", "int"),
    ReportColumn("entry_date", "التاريخ", "date"),
    ReportColumn("project_name", "اسم المشروع", "text"),
    ReportColumn("customer_name", "اسم العميل", "text"),
    ReportColumn("unit_name", "الوحدة", "text"),
    ReportColumn("description", "البيان", "text"),
    ReportColumn("party_name", "الجهة", "text"),
    ReportColumn("item_name", "اسم الصنف", "text"),
    ReportColumn("quantity", "الكمية", "qty"),
    ReportColumn("price", "السعر", "money"),
    ReportColumn("revenue", "إيرادات", "money"),
    ReportColumn("expense", "مصروفات", "money"),
)
COLUMNS = {c.key: c.title for c in COLUMNS_SPEC}
MONEY_COLUMNS = {"price", "revenue", "expense"}
TOTAL_KEYS = ("revenue", "expense")
CENTER_COLUMNS = {"serial", "entry_date", "quantity", *MONEY_COLUMNS}
COLUMN_COLORS = {"revenue": BLUE, "expense": AMBER}
# أعمدة المبالغ والكمية تُترك فارغة عند الصفر (كما في صورة الموافقة)، و«—» لاسم الصنف في دفعات العملاء.
BLANK_ZERO = {"quantity", "price", "revenue", "expense"}
ORPHAN_COLOR = "#B91C1C"       # «بدون مشروع» و«مشروع رقم N (غير موجود)» في عمود المشروع
PART_ICONS = {"con": "🧱", "pur": "🧾", "exp": "💸", "pay": "💵", "wrk": "👷"}

_ALIGN_RIGHT = Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter       # تُحسب مرّة واحدة (أداء)
_ALIGN_CENTER = Qt.AlignCenter | Qt.AlignVCenter


def cell_text(key: str, value: Any) -> str:
    if key == "serial":
        return str(int(value or 0))
    if key == "entry_date":
        return fmt_date(value)
    if key in BLANK_ZERO and not value:
        return ""
    if key in MONEY_COLUMNS:
        return fmt_money(value)
    if key == "quantity":
        return qty_text(value)
    if value in (None, ""):
        return "—" if key == "item_name" else ""
    return str(value)


def rate_text(rate: float) -> str:
    """«نسبة التكلفة الإضافية» (كسر عشري) نسبةً مئوية: 0.1 ← «10%»."""
    return f"{round(float(rate or 0) * 100, 2):g}%"


class ProjectDetailScreen(QWidget):
    TARGET = "project_detail"
    TITLE = "التقرير التفصيلي للمشروع"
    ICON = "📑"
    SUBTITLE = "كلّ حركات المشروع: عقود المقاولين والمشتريات والمصروفات وحساب العمال ومدفوعات العملاء"

    def __init__(self, service: ProjectDetailService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or ProjectDetailService()
        self.data: dict[str, Any] = {"rows": [], "cards": {}, "parts": [], "rate": 0.0}
        self.prefs = ColumnPrefs(self.TARGET, SESSION.username, COLUMNS_SPEC)
        self.setObjectName("projectDetail")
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
        root.addLayout(self._parts_strip())
        root.addWidget(self._orphans_note())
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
            QWidget#projectDetail {{ background:#EEF2F6; }}
            QWidget#projectDetail QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:#111827; }}
            QWidget#projectDetail QLabel {{ background:transparent; }}
            QFrame#card {{ background:#FFFFFF; border:1px solid #E5E7EB; border-radius:10px; }}
            QFrame#reportHeader {{ background:{GREEN}; border-radius:10px; }}
            QFrame#reportHeader QLabel {{ color:#FFFFFF; }}
            QLabel#pill {{ border:1px solid rgba(255,255,255,0.35); background:rgba(255,255,255,0.10);
                border-radius:8px; padding:5px 12px; font-size:13px; color:#FFFFFF; }}
            QLabel#partChip {{ background:#FFFFFF; border:1px solid #E5E7EB; border-radius:13px; padding:4px 12px;
                font-size:12px; }}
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
        sub = QLabel(f"— {self.SUBTITLE}")
        sub.setStyleSheet("font-size:12px;")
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
        field = PickField(title, kind, self._lookup)
        field.setPlaceholderText("الكلّ")
        field.setFixedWidth(width)
        field.edit.setStyleSheet("QLineEdit { background:#FFFFFF; color:#111827; border:1px solid #D1D5DB; "
                                 "border-radius:6px; padding:3px 8px; min-height:22px; font-size:13px; font-weight:800; }")
        for button in (field.button, field.clear_button):
            button.setFixedSize(30, 30)
        return field

    def _lookup(self, kind: str) -> list[dict[str, Any]]:
        """قائمة نافذة البحث: الوحدات تُقصَر على المشروع المختار إن وُجد."""
        return self.service.lookup(kind, self.project.value() if kind == "unt" else None)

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
        self.project = self._pick("المشروع", "prj", 300)
        self.customer = self._pick("العميل", "cus", 230)
        self.unit = self._pick("الوحدة", "unt", 200)
        self.project.changed.connect(self._project_changed)
        self.date_from, self.date_to = NullableDateEdit(today=True), NullableDateEdit(today=True)   # افتراضيًّا اليوم
        for edit in (self.date_from, self.date_to):
            edit.setFixedWidth(128)
        first.addLayout(self._field("المشروع", self.project))
        first.addLayout(self._field("العميل", self.customer))
        first.addLayout(self._field("الوحدة", self.unit))
        first.addLayout(self._field("من", self.date_from))
        first.addLayout(self._field("إلى", self.date_to))
        first.addStretch(1)
        second = QHBoxLayout()
        second.setSpacing(8)
        self.show_button = self._button("🔎 عرض", GREEN, self.show_report)
        self.preview_button = self._button("👁 معاينة", "#0F766E", self.preview)
        self.print_button = self._button("🖨 طباعة", "#374151", self.print_report)
        self.pdf_button = self._button("PDF", BLUE, self.save_pdf)
        self.excel_button = self._button("Excel 📊", "#15803D", self.export_excel)
        self.columns_button = self._button("⚙ الأعمدة", PURPLE, self.choose_columns)
        self.clear_button = self._button("✖ تفريغ", "#6B7280", self.reset_filters)
        self.exit_button = self._button("خروج", "#374151", self.close)
        self.preview_button.setEnabled(self.can("preview"))
        self.print_button.setEnabled(self.can("print"))
        self.pdf_button.setEnabled(self.can("print"))
        self.excel_button.setEnabled(self.can("export"))
        for button in (self.show_button, self.preview_button, self.print_button, self.pdf_button, self.excel_button,
                       self.columns_button, self.clear_button):
            second.addWidget(button)
        self.rate_label = QLabel("")
        self.rate_label.setStyleSheet(f"color:{AMBER}; font-size:12px; font-weight:800;")
        second.addSpacing(10)
        second.addWidget(self.rate_label)
        second.addStretch(1)
        second.addWidget(self.exit_button)
        outer.addLayout(first)
        outer.addLayout(second)
        return bar

    def _cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.card_revenue = KpiCard("💵", "إجمالى الإيرادات", BLUE)
        self.card_expense = KpiCard("🧾", "إجمالى المصروفات", AMBER)
        self.card_extra = KpiCard("➕", "قيمة التكلفة الإضافية", PURPLE)
        self.card_net = KpiCard("📉", "صافي المصروفات", RED)
        self.card_profit = KpiCard("📈", "الربح", GREEN)
        for card in (self.card_revenue, self.card_expense, self.card_extra, self.card_net, self.card_profit):
            row.addWidget(card, 1)
        return row

    def _parts_strip(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(6)
        self.part_chips: dict[str, QLabel] = {}
        for part in ("con", "pur", "wrk", "exp", "pay"):
            chip = QLabel("")
            chip.setObjectName("partChip")
            chip.setTextFormat(Qt.RichText)
            self.part_chips[part] = chip
            row.addWidget(chip)
        row.addStretch(1)
        return row

    def _orphans_note(self) -> QLabel:
        """تنبيه بالسطور بلا مشروع أو على مشروع غير موجود (طلب المستخدم 2026-12-03) — يظهر عند وجودها فقط."""
        note = QLabel("")
        note.setObjectName("orphansNote")
        note.setWordWrap(True)
        note.setStyleSheet(f"QLabel#orphansNote {{ background:#FEF3C7; border:1px solid #FCD34D; border-radius:8px; "
                           f"padding:5px 12px; color:#92400E; font-size:12px; font-weight:800; }}")
        note.setVisible(False)
        self.orphans_label = note
        return note

    def orphans_text(self) -> str:
        """نصّ التنبيه (للشاشة والطباعة/Excel)؛ فارغ إن لم توجد سطور بلا مشروع."""
        o = self.data.get("orphans") or {}
        if not o.get("count"):
            return ""
        parts = []
        if o["none"]["count"]:
            parts.append(f"بدون مشروع: {o['none']['count']:,} سطرًا")
        if o["missing"]["count"]:
            numbers = "، ".join(str(p) for p in o["missing"]["projects"])
            parts.append(f"على مشروع غير موجود ({numbers}): {o['missing']['count']:,} سطرًا")
        return (f"منها {o['count']:,} سطرًا بلا مشروع صحيح ({' · '.join(parts)}) — إيرادات {plain(fmt_money(o['revenue']))}"
                f" · مصروفات {plain(fmt_money(o['expense']))}؛ تدخل هذا التقرير كالأكسس ولا تدخل «أرباح المشاريع»")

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
        label = QLabel("الربح")
        label.setStyleSheet("font-weight:900; font-size:14px;")
        self.total_label = QLabel("0.00")
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color:#6B7280; font-size:12px; font-weight:800;")
        row.addWidget(label)
        row.addWidget(self.total_label)
        row.addStretch(1)
        row.addWidget(self.count_label)
        return bar

    # ---- الفلاتر ----------------------------------------------------------------------------
    def filters(self) -> ReportFilters:
        return ReportFilters(project_id=self.project.value(), customer_id=self.customer.value(),
                             unit_id=self.unit.value(), date_from=self.date_from.value(), date_to=self.date_to.value())

    def _project_changed(self) -> None:
        """تغيّر المشروع: تُمسح الوحدة إن كانت لمشروع آخر (قائمة الوحدات تتبع المشروع المختار)."""
        row = self.unit.row
        project_id = self.project.value()
        if self.unit.value() is not None and project_id is not None and row and row.get("project_id") != project_id:
            self.unit.set_value(None)

    def reset_filters(self) -> None:
        for field in (self.project, self.customer, self.unit):
            field.set_value(None)
        self.date_from.set_today()                   # «تفريغ» يُعيد التاريخ الافتراضي: اليوم
        self.date_to.set_today()
        self.show_report()

    # ---- العرض ------------------------------------------------------------------------------
    def show_report(self) -> bool:
        """«عرض»: استعلام واحد بالفلاتر، ثم الكروت والشريط والجدول."""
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

    def card_values(self) -> list[tuple[str, str, str, str]]:
        """(العنوان، القيمة، السطر الصغير، اللون) للكروت الخمسة — للشاشة والطباعة معًا."""
        c = self.data["cards"]
        rate = rate_text(c["rate"])
        profit_color = RED if c["profit"] < 0 else GREEN
        return [("إجمالى الإيرادات", fmt_money(c["revenue"]), "مدفوعات العملاء", BLUE),
                ("إجمالى المصروفات", fmt_money(c["expense"]), "مقاولون + مشتريات + مصروفات + عمال", AMBER),
                ("قيمة التكلفة الإضافية", fmt_money(c["extra"]), f"المصروفات × {rate}", PURPLE),
                ("صافي المصروفات", fmt_money(c["net"]), "المصروفات + التكلفة الإضافية", RED),
                ("الربح", fmt_money(c["profit"]), "الإيرادات − صافي المصروفات", profit_color)]

    def populate(self) -> None:
        cards = self.data["cards"]
        values = self.card_values()
        for card, (_title, value, sub, color) in zip(
                (self.card_revenue, self.card_expense, self.card_extra, self.card_net, self.card_profit), values):
            card.set(value, sub)
        profit_color = values[-1][3]
        self.card_profit.value.setStyleSheet(f"color:{profit_color}; font-size:22px; font-weight:900;")
        for part in self.data["parts"]:
            color = BLUE if part["part"] == "pay" else AMBER
            self.part_chips[part["part"]].setText(
                f"{PART_ICONS[part['part']]} {part['title']} &nbsp;<span style='color:#6B7280'>{part['count']:,} سطرًا</span>"
                f" &nbsp;<span style='color:{color}'>{fmt_money(part['amount'])}</span>")
        if self.project.value() is None:
            self.rate_label.setText("نسبة التكلفة الإضافية: تُطبَّق عند اختيار مشروع (كتقرير الأكسس)")
        else:
            self.rate_label.setText(f"نسبة التكلفة الإضافية للمشروع: {rate_text(cards['rate'])} — "
                                    "تدخل حساب الربح كتقرير الأكسس")
        tone = RED if cards["profit"] < 0 else GREEN_DARK
        self.total_label.setText(fmt_money(cards["profit"]))
        self.total_label.setStyleSheet(f"background:#E8F5EC; border:1px solid #BFE6CF; border-radius:8px; "
                                       f"padding:4px 14px; color:{tone}; font-size:16px; font-weight:900;")
        self.count_label.setText(f"{cards['rows']:,} سطرًا — مرتَّبة بالتاريخ")
        note = self.orphans_text()
        self.orphans_label.setText(f"⚠ {note}" if note else "")
        self.orphans_label.setVisible(bool(note))
        self.fill_table()

    def visible_columns(self) -> list[str]:
        keys = [c.key for c in self.prefs.screen_columns()]
        return keys or ["expense"]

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
        self.table.setRowCount(len(rows) + 1)                 # + صفّ الإجماليات
        colors = [COLUMN_COLORS.get(key) for key in columns]
        for index, row in enumerate(rows):
            orphan = row.get("project_state", "ok") != "ok"
            for col, key in enumerate(columns):
                fg = ORPHAN_COLOR if orphan and key == "project_name" else colors[col]
                self.table.setItem(index, col, self._item(cell_text(key, row.get(key)), key, fg=fg))
        self._place_totals(len(rows), columns, cards)
        self.table.setUpdatesEnabled(True)
        wide = next((columns.index(k) for k in ("item_name", "description", "project_name") if k in columns), 0)
        fit_rows(self.table, wide)
        self._fit_total_columns(columns, cards)

    def _fit_total_columns(self, columns: list[str], cards: dict[str, Any]) -> None:
        """عمودا الإيرادات والمصروفات بعرض إجماليّهما (أعرض قيمة فيهما)؛ فقياس الرأس بعيّنة من الصفوف قد لا يبلغ
        صفّ الإجماليات في آخر الجدول فيقصّه."""
        header = self.table.horizontalHeader()
        metrics = self.table.fontMetrics()
        for key in TOTAL_KEYS:
            if key in columns:
                col = columns.index(key)
                width = max(metrics.horizontalAdvance(fmt_money(cards.get(key, 0))),
                            metrics.horizontalAdvance(COLUMNS[key])) + 30
                header.setSectionResizeMode(col, QHeaderView.Fixed)
                self.table.setColumnWidth(col, width)

    def _place_totals(self, index: int, columns: list[str], cards: dict[str, Any]) -> None:
        """صفّ الإجماليات: النصّ يمتدّ على ما قبل أوّل عمود مجموع، والمبالغ تحت أعمدتها."""
        bg = "#E3F4E8"
        totals = {"revenue": cards.get("revenue", 0), "expense": cards.get("expense", 0)}
        first = min((columns.index(k) for k in TOTAL_KEYS if k in columns), default=None)
        label = f"الإجماليات — {cards.get('rows', 0):,} سطرًا"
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
                self.table.setItem(index, columns.index(key), self._item(
                    fmt_money(totals[key]), key, fg=COLUMN_COLORS[key], bg=bg))

    # ---- الطباعة والتصدير -------------------------------------------------------------------
    def filter_text(self) -> str:
        f = self.filters()
        parts = []
        if self.project.value() is not None:
            parts.append(f"المشروع: {self.project.text()}")
        if self.customer.value() is not None:
            parts.append(f"العميل: {self.customer.text()}")
        if self.unit.value() is not None:
            parts.append(f"الوحدة: {self.unit.text()}")
        if f.date_from or f.date_to:
            parts.append(f"الفترة: {fmt_date(f.date_from) or '…'} إلى {fmt_date(f.date_to) or '…'}")
        rate = rate_text(self.data["cards"].get("rate", 0)) if self.data.get("cards") else "0%"
        parts.append(f"نسبة التكلفة الإضافية: {rate}")
        text = " · ".join(parts) if len(parts) > 1 else f"كلّ المشاريع · {parts[0]}"
        note = self.orphans_text()
        return f"{text} — {note}" if note else text

    def print_document(self) -> rp.ReportDocument:
        """صفحة الطباعة (التصميم 1): الكروت الخمسة والأعمدة المختارة «للطباعة» والسطور وإجماليات المبالغ."""
        cards = self.data["cards"]
        columns = self.prefs.print_columns()
        keys = [c.key for c in columns]
        text_kinds = {c.key for c in columns if c.kind == "text"}
        rows = [[plain(cell_text(c.key, r.get(c.key))) for c in columns] for r in self.data["rows"]]
        totals = {"revenue": cards["revenue"], "expense": cards["expense"]}
        positions = {keys.index(k): plain(fmt_money(totals[k])) for k in TOTAL_KEYS if k in keys}
        first = min(positions) if positions else None
        return rp.ReportDocument(
            title=self.TITLE, subtitle=self.SUBTITLE, filter_text=self.filter_text(),
            cards=[rp.PrintCard(title, plain(value), sub, color) for title, value, sub, color in self.card_values()],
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
        """Excel: ورقة «التقرير» (الأعمدة المختارة «للطباعة / Excel») بصفّ إجماليات للإيرادات والمصروفات."""
        cards = self.data["cards"]
        try:
            write_report_workbook(
                path, self.TITLE, self.filter_text(),
                [("إجمالى الإيرادات", cards["revenue"]), ("إجمالى المصروفات", cards["expense"]),
                 ("قيمة التكلفة الإضافية", cards["extra"]), ("صافي المصروفات", cards["net"]),
                 ("الربح", cards["profit"])],
                self.prefs.print_columns(), self.data["rows"], SESSION.username or "", total_key="revenue",
                extra_total_keys=("expense",))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(self.data['rows']):,} سطرًا.")
        return True


__all__ = ["ProjectDetailScreen"]
