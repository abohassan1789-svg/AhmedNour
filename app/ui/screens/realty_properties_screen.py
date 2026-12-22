"""شاشة «تكويد العقارات» — قسم العقارات (المرحلة 11، الخطوة 11-2)، بتصميم شاشات الفواتير (رأس + بنود) المعتمد.

```
🏘 تكويد العقارات                                                        المستخدم · التاريخ
[🔍][جديد][حفظ][تعديل][تحديث][حذف][إلغاء][تصدير إكسل][خروج]          [الأول][السابق] n من N [التالي][الأخير]
📄 بيانات العقار: كود العقار* (تلقائي RE-n ويُعدَّل) · اسم العقار* · نوع العقار* · عنوان العقار · ملاحظات
┌ الكروت ─────────────┐ ┌ ☰ إشعارات العقار ─────────────────────────────────────────────┐
│ إشعارات العقار      │ │ م · بيان الإشعار · تاريخ الاستحقاق · التنبيه قبلها · تاريخ التنبيه · الحالة │
│ متأخرة · نبّه الآن   │ │ (الكتابة مباشرةً في الجدول، والسطر الأخير ✚ لإشعار جديد)                  │
│ العقارات · القادم   │ └───────────────────────────────────────────────────────────────┘
⊕ إضافة إشعار: البيان · تاريخ الاستحقاق · التنبيه قبلها [إضافة] [حذف الإشعار]
```

* **تاريخ التنبيه** افتراضيًّا = تاريخ الاستحقاق (0 يوم)، **ويُعدَّل أيٌّ منهما في الجدول**: تعديل تاريخ التنبيه يحسب
  «التنبيه قبلها»، وتعديل الأيّام يحسب تاريخ التنبيه، وتعديل الاستحقاق يحرّك التنبيه بالأيّام نفسها (قرار المستخدم).
* الإدخال المباشر في الجدول (كالفواتير — ``invoice_lines``): Enter/Tab للخانة التالية، وDelete يحذف الإشعار.
* الصورة المعتمدة: ``design_review/realty_properties/mockup.png``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.realty_customer_service import RealtyCustomerService
from app.ui.dialogs.lookup_dialog import LookupDialog
from app.services.realty_property_service import (
    STATUS_ALERT,
    STATUS_LATE,
    STATUS_SOON,
    STATUS_TODAY,
    RealtyPropertyService,
    days_from_alert,
    days_text,
    enrich,
    parse_days,
    reminders_summary,
)
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen
from app.ui.common.data_table import default_format
from app.ui.common.invoice_lines import EDIT_TRIGGERS, LineDelegate, LinesTable
from app.ui.common.realty_events import notify_reminders_changed
from app.ui.common.theme import FIRST_COLUMN
from app.ui.screens.projects_screen import (
    SI_BLUE,
    SI_BORDER,
    SI_CARD_BORDER,
    SI_GREEN,
    SI_MUTED,
    SI_PAGE,
    SI_RED,
    SI_TEXT,
    InfoCard,
    NullableDateEdit,
    shadow,
    si_button_qss,
)
from app.ui.screens.suppliers_screen import fmt_date

LOOKUP_COLUMNS = [("property_code", "كود العقار"), ("property_name", "اسم العقار"), ("property_type", "نوع العقار"),
                  ("customer_name", "اسم العميل"), ("address", "عنوان العقار"), ("reminders_count", "الإشعارات"), ("next_due", "الاستحقاق القادم")]
LINE_COLUMNS = [("seq", "م"), ("description", "بيان الإشعار"), ("due_date", "تاريخ الاستحقاق"),
                ("alert_days", "التنبيه قبلها (يوم)"), ("alert_date", "تاريخ التنبيه"), ("status_text", "الحالة")]
DESC_COL, DUE_COL, DAYS_COL, ALERT_COL, STATUS_COL = 1, 2, 3, 4, 5
EDITABLE_COLS = (DESC_COL, DUE_COL, DAYS_COL, ALERT_COL)
LINE_WIDTHS = {0: 46, DUE_COL: 130, DAYS_COL: 130, ALERT_COL: 130, STATUS_COL: 130}
DATE_KEYS = {"due_date", "alert_date", "next_due"}
NEW_LINE_TEXT = "اكتب هنا لإضافة إشعار جديد…"
TYPE_PLACEHOLDER = "— اختر النوع —"
CODE_TAKEN_TEXT = "⚠ كود العقار مستخدم في عقار آخر"
LINE_EDITOR_QSS = ("QLineEdit, QComboBox, QDateEdit { border:2px solid #137A38; border-radius:5px; "
                   "background:#FFFFFF; padding:0 6px; font-weight:700; }")
STATUS_COLORS = {STATUS_LATE: ("#B91C1C", "#FEF2F2"), STATUS_TODAY: ("#B45309", "#FFF7ED"),
                 STATUS_ALERT: ("#B45309", "#FFF7ED"), STATUS_SOON: ("#1D4ED8", "#EFF6FF")}


def cell(key: str, value: Any, row: dict) -> str:
    if key in DATE_KEYS:
        return fmt_date(value) if value else ("—" if key == "next_due" else "")
    if key == "alert_days":
        return "" if value is None else str(int(value))
    return default_format(key, value, row)


class PropertyTypesDialog(QDialog):
    """قائمة «أنواع العقارات»: إضافة · تغيير الاسم (ويتغيّر في كلّ عقار يستعمله) · حذف (إن لم يُستعمل)."""

    def __init__(self, service: Any, parent: QWidget | None = None, title: str = "أنواع العقارات",
                 unit: str = "عقار", units: str = "عقار") -> None:
        # ``service``: أيّ خدمة لها types/add_type/rename_type/delete_type (وتستعملها «التذكيرات» 11-4 بـ title/unit).
        super().__init__(parent)
        self.service = service
        self.unit = unit
        self.renamed: dict[str, str] = {}                      # الاسم القديم ← الجديد
        self.rows: list[dict[str, Any]] = []
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(460, 480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        title = QLabel(f"🏷 {title}")
        title.setStyleSheet(f"color:{SI_GREEN}; font-size:18px; font-weight:900;")
        layout.addWidget(title)
        self.list = QListWidget()
        self.list.setStyleSheet("QListWidget { font-weight:800; } QListWidget::item { padding:6px; }")
        self.list.currentRowChanged.connect(self._on_row)
        layout.addWidget(self.list, 1)
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setPlaceholderText("اسم النوع…")
        self.name.returnPressed.connect(self.add)
        layout.addWidget(self.name)
        buttons = QHBoxLayout()
        self.add_button = QPushButton("➕ إضافة")
        self.add_button.setStyleSheet(si_button_qss("green"))
        self.add_button.clicked.connect(self.add)
        self.rename_button = QPushButton("✎ تغيير الاسم")
        self.rename_button.setStyleSheet(si_button_qss("blue"))
        self.rename_button.clicked.connect(self.rename)
        self.delete_button = QPushButton("🗑 حذف")
        self.delete_button.setStyleSheet(si_button_qss("red"))
        self.delete_button.clicked.connect(self.delete)
        close = QPushButton("خروج")
        close.setStyleSheet(si_button_qss("gray"))
        close.clicked.connect(self.accept)
        for button in (self.add_button, self.rename_button, self.delete_button, close):
            button.setFixedHeight(36)
            button.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        hint = QLabel(f"تغيير الاسم يغيّره في كلّ {units} يستعمله؛ والنوع المستعمل لا يُحذف.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
        layout.addWidget(hint)
        self.reload()

    def reload(self, select: str | None = None) -> None:
        try:
            self.rows = self.service.types()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "أنواع العقارات", exc)
            self.rows = []
        self.list.blockSignals(True)
        self.list.clear()
        for row in self.rows:
            used = f"   ({row['used']} {self.unit})" if row["used"] else ""
            self.list.addItem(QListWidgetItem(f"{row['type_name']}{used}"))
        self.list.blockSignals(False)
        index = next((i for i, r in enumerate(self.rows) if r["type_name"] == select), -1)
        self.list.setCurrentRow(index)
        self._on_row(index)

    def _current(self) -> dict[str, Any] | None:
        row = self.list.currentRow()
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def _on_row(self, _row: int) -> None:
        current = self._current()
        self.name.setText(current["type_name"] if current else "")
        self.rename_button.setEnabled(current is not None)
        self.delete_button.setEnabled(current is not None)

    def add(self) -> None:
        try:
            self.service.add_type(self.name.text())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "إضافة نوع", exc)
            return
        self.reload(" ".join(self.name.text().split()))

    def rename(self) -> None:
        current = self._current()
        if current is None:
            return
        new = " ".join(self.name.text().split())
        if new == current["type_name"]:
            return
        try:
            self.service.rename_type(current["id"], new)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تغيير اسم النوع", exc)
            return
        old = next((k for k, v in self.renamed.items() if v == current["type_name"]), current["type_name"])
        self.renamed[old] = new
        self.reload(new)

    def delete(self) -> None:
        current = self._current()
        if current is None:
            return
        if not messages.ask_yes_no(self, "حذف نوع", f"هل تريد حذف النوع «{current['type_name']}» من القائمة؟"):
            return
        try:
            self.service.delete_type(current["id"])
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حذف نوع", exc)
            return
        self.reload()


class RealtyPropertiesScreen(BaseScreen):
    MODULE = "realty"
    TARGET = "realty_properties"
    TITLE = "تكويد العقارات"
    ICON = "🏘"
    SUBTITLE = "بيانات العقار، وإشعاراته الخاصّة به"
    FORM_TITLE = "بيانات العقار"
    COLUMNS = LOOKUP_COLUMNS
    EXIT_LAST = True
    ATTACH_ENTITY = "realty.properties"     # 11-9: زرّ «📎 المرفقات» قبل «خروج» (نظام 8-ب)

    def __init__(self, service: RealtyPropertyService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or RealtyPropertyService()
        self.lines: list[dict[str, Any]] = []
        self._filling = False
        self._rendering_lines = False
        super().__init__(parent)
        self.setMinimumSize(1150, 700)
        if self.table.rows:                      # تُفتح الشاشة على أوّل عقار
            self.load(self.table.rows[0]["id"])
        else:
            self._show_totals()

    # ---- البناء ------------------------------------------------------------
    def _build_ui(self) -> None:
        self.setObjectName("realtyPage")
        self.setStyleSheet(f"QWidget#realtyPage {{ background:{SI_PAGE}; }}")
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 8, 14, 10)
        root.setSpacing(6)
        root.addLayout(self._build_header())
        root.addWidget(self._build_toolbar())
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{SI_CARD_BORDER};")
        root.addWidget(line)
        root.addLayout(self._build_form_section())
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        bottom.addWidget(self._build_lines_card(), 1)          # من اليمين: الإشعارات ثمّ الكروت
        bottom.addWidget(self._build_cards())
        root.addLayout(bottom, 1)
        root.addWidget(self._build_quick_entry())
        self.list_box = self._build_list_box()                 # القائمة للتنقّل فقط (لا تظهر)
        self.list_box.setParent(self)
        self.list_box.hide()

    def _build_header(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title = QLabel(f"{self.ICON} {self.TITLE}")
        title.setStyleSheet("color:#1F2D3D; font-size:24px; font-weight:800;")
        subtitle = QLabel(self.SUBTITLE)
        subtitle.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box)
        layout.addStretch(1)
        meta = QVBoxLayout()
        meta.setSpacing(0)
        for text in (f"👤 المستخدم: {SESSION.username or ''}", f"📅 {dt.date.today():%d/%m/%Y}"):
            label = QLabel(text)
            label.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter | Qt.AlignAbsolute)
            meta.addWidget(label)
        layout.addLayout(meta)
        return layout

    def _build_toolbar(self) -> QFrame:
        bar = super()._build_toolbar()
        bar.setStyleSheet("QFrame#toolbar { background:transparent; border:none; }")
        layout: QHBoxLayout = bar.layout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        self.lookup_button = QPushButton("🔍")
        self.lookup_button.setFixedSize(38, 36)
        self.lookup_button.setCursor(Qt.PointingHandCursor)
        self.lookup_button.setToolTip("بحث عن عقار (F1)")
        self.lookup_button.setStyleSheet(si_button_qss("green").replace("padding:4px 12px", "padding:0"))
        self.lookup_button.clicked.connect(self.open_lookup)
        self.first_button = self._nav_button("«  الأول", self.go_first)
        self.prev_button = self._nav_button("‹  السابق", self.go_prev)
        self.next_button = self._nav_button("التالي  ›", self.go_next)
        self.last_button = self._nav_button("الأخير  »", self.go_last)
        self.position_label = QLabel("")
        self.position_label.setAlignment(Qt.AlignCenter)
        self.position_label.setMinimumWidth(70)
        self.position_label.setStyleSheet("color:#374151; font-size:14px; font-weight:900;")
        while layout.count():
            layout.takeAt(0)
        kinds = [(self.new_button, "green", "➕ جديد"), (self.save_button, "green", "💾 حفظ"),
                 (self.edit_button, "blue", "✎ تعديل"), (self.refresh_button, "blue", "⟳ تحديث"),
                 (self.delete_button, "red", "🗑 حذف"), (self.cancel_button, "white", "✕ إلغاء"),
                 (self.export_button, "gray", "📊 تصدير إكسل"), (self.exit_button, "gray", "⇥ خروج")]
        layout.addWidget(self.lookup_button)
        for button, kind, text in kinds:
            button.setText(text)
            button.setStyleSheet(si_button_qss(kind))
            button.setFixedHeight(36)
            button.setMinimumWidth(button.fontMetrics().horizontalAdvance(text) + 30)
            layout.addWidget(button)
        layout.addStretch(1)
        for widget in (self.first_button, self.prev_button, self.position_label, self.next_button,
                       self.last_button):
            layout.addWidget(widget)
        self.mode_badge.hide()
        return bar

    def _nav_button(self, text: str, slot) -> QPushButton:  # noqa: ANN001
        button = QPushButton(text)
        button.setFixedHeight(36)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{SI_GREEN}; border:1px solid #BFE6CF; border-radius:8px; "
            "font-weight:900; padding:4px 10px; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; }")
        button.clicked.connect(slot)
        return button

    @staticmethod
    def _section_title(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(f"color:{SI_GREEN}; font-size:16px; font-weight:800; background:transparent;")
        return label

    @staticmethod
    def _label(text: str, required: bool = False) -> QLabel:
        widget = QLabel(f"<span style='color:{SI_RED}'>*</span> {text}" if required else text)
        widget.setAlignment(RIGHT)
        widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800; background:transparent;")
        return widget

    def _build_form_section(self) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(self._section_title(f"📄 {self.FORM_TITLE}"))
        head.addStretch(1)
        self.code_warning = QLabel("")
        self.code_warning.setStyleSheet(f"color:{SI_RED}; font-weight:900;")
        self.code_warning.hide()
        head.addWidget(self.code_warning)
        box.addLayout(head)
        self.build_form(None)
        box.addLayout(self.form_grid)
        return box

    def build_form(self, _box) -> None:  # noqa: ANN001 - الشبكة بلا إطار (تصميم الفواتير)
        grid = QGridLayout()
        grid.setContentsMargins(4, 0, 4, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.form_grid = grid
        self.field_css = (
            f"QLineEdit, QComboBox, QDateEdit {{ border:1px solid {SI_BORDER}; border-radius:6px; "
            "background:#FFFFFF; padding:2px 8px; min-height:26px; font-weight:700; }"
            f"QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border:1px solid {SI_GREEN}; }}"
            "QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled { background:#FFFFFF; "
            f"color:{SI_TEXT}; }}")
        self.property_code = QLineEdit()
        self.property_code.setMaxLength(20)
        self.property_code.setLayoutDirection(Qt.LeftToRight)
        self.property_code.setToolTip("تلقائي (RE-1، RE-2…) ويُعدَّل يدويًّا")
        self.property_code.textChanged.connect(self._check_code)
        self.code_tag = QLabel("تلقائي · يُعدَّل")
        self.code_tag.setStyleSheet("background:#ECFDF3; color:#137A38; border:1px solid #B7E4C7; border-radius:4px; "
                                    "padding:1px 6px; font-size:11px; font-weight:800;")
        code_box = QWidget()
        code_row = QHBoxLayout(code_box)
        code_row.setContentsMargins(0, 0, 0, 0)
        code_row.setSpacing(6)
        code_row.addWidget(self.property_code, 1)
        code_row.addWidget(self.code_tag)
        self.property_name = QLineEdit()
        self.property_name.setMaxLength(150)
        # قائمة اختيار عادية، والقائمة نفسها تُعدَّل من الزرّ ✎ بجانبها (طلب المستخدم 2026-12-08).
        self.property_type = QComboBox()
        self.property_type.setLayoutDirection(Qt.RightToLeft)
        self.types_button = QPushButton("✎")
        self.types_button.setFixedSize(30, 30)
        self.types_button.setCursor(Qt.PointingHandCursor)
        self.types_button.setToolTip("تعديل قائمة أنواع العقارات (إضافة · تغيير الاسم · حذف)")
        self.types_button.setStyleSheet(
            f"QPushButton {{ background:{SI_GREEN}; color:#FFFFFF; border:none; border-radius:6px; font-weight:900; }}"
            "QPushButton:disabled { background:#EAECEF; color:#AEB6C0; }")
        self.types_button.clicked.connect(self.edit_types)
        type_box = QWidget()
        type_row = QHBoxLayout(type_box)
        type_row.setContentsMargins(0, 0, 0, 0)
        type_row.setSpacing(4)
        type_row.addWidget(self.property_type, 1)
        type_row.addWidget(self.types_button)
        self.customer_id: int | None = None
        self.customer_name = QLineEdit()
        self.customer_name.setReadOnly(True)
        self.customer_name.setAlignment(RIGHT)
        self.customer_name.setStyleSheet(self.field_css)
        self.customer_lookup = QPushButton("🔍")
        self.customer_lookup.setToolTip("اختيار عميل من عملاء العقارات")
        self.customer_lookup.clicked.connect(self.choose_customer)
        self.customer_clear = QPushButton("×")
        self.customer_clear.setToolTip("إزالة ارتباط العميل بهذا العقار فقط")
        self.customer_clear.clicked.connect(lambda: self._set_customer(None))
        customer_row = QHBoxLayout()
        customer_row.setSpacing(4)
        customer_row.addWidget(self.customer_name, 1)
        for button in (self.customer_clear, self.customer_lookup):
            button.setFixedSize(32, 32)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet(self.types_button.styleSheet())
            customer_row.addWidget(button)
        self.address = QLineEdit()
        self.address.setMaxLength(300)
        self.notes = QLineEdit()
        self.notes.setMaxLength(1000)
        for widget in (self.property_code, self.property_name, self.property_type, self.address, self.notes):
            widget.setStyleSheet(self.field_css)
        # الكود يظهر كاملًا حتى أطول كود تلقائي (RE + 15 رقمًا) — والمليون وما بعده بلا قصّ (طلب المستخدم).
        bold = self.property_code.font()
        bold.setBold(True)
        self.property_code.setFont(bold)
        self.property_code.setMinimumWidth(
            self.property_code.fontMetrics().horizontalAdvance("RE-0000000000000000") + 30)
        for edit in (self.property_name, self.address, self.notes):
            edit.setAlignment(RIGHT)
        grid.addWidget(self._label("كود العقار", True), 0, 0)
        grid.addWidget(code_box, 0, 1)
        grid.addWidget(self._label("اسم العقار", True), 0, 2)
        grid.addWidget(self.property_name, 0, 3)
        grid.addWidget(self._label("نوع العقار", True), 0, 4)
        grid.addWidget(type_box, 0, 5)
        grid.addWidget(self._label("اسم العميل"), 1, 0)
        grid.addLayout(customer_row, 1, 1)
        grid.addWidget(self._label("عنوان العقار"), 1, 2)
        grid.addWidget(self.address, 1, 3, 1, 3)
        grid.addWidget(self._label("ملاحظات"), 2, 0)
        grid.addWidget(self.notes, 2, 1, 1, 5)
        for c, stretch in zip((1, 3, 5), (7, 16, 9)):
            grid.setColumnStretch(c, stretch)
        self._load_types()

    def _card_frame(self) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("siCard")
        frame.setStyleSheet(f"QFrame#siCard {{ background:#FFFFFF; border:1px solid {SI_CARD_BORDER}; "
                            "border-radius:12px; }")
        shadow(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(7)
        return frame, layout

    def _build_cards(self) -> QWidget:
        holder = QWidget()
        holder.setFixedWidth(360)
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.count_card = InfoCard("🔔", "إشعارات العقار", SI_GREEN)
        self.count_card.setStyleSheet("QFrame#infoCard { background:#E8F5EC; border:1px solid #BFE6CF; "
                                      "border-radius:12px; } QLabel { background:transparent; }")
        self.count_card.value.setStyleSheet(f"color:{SI_GREEN}; font-size:25px; font-weight:900;")
        self.late_card = InfoCard("⛔", "متأخرة", SI_RED, "#FEF2F2")
        self.alert_card = InfoCard("⏰", "نبّه الآن", "#B45309", "#FFF7ED")
        self.properties_card = InfoCard("🏘", "العقارات", SI_BLUE, "#EFF6FF")
        self.next_card = InfoCard("📅", "الاستحقاق القادم")
        grid.addWidget(self.count_card, 0, 0, 1, 2)
        grid.addWidget(self.late_card, 1, 0)
        grid.addWidget(self.alert_card, 1, 1)
        grid.addWidget(self.properties_card, 2, 0)
        grid.addWidget(self.next_card, 2, 1)
        grid.setRowStretch(3, 1)
        return holder

    def _build_lines_card(self) -> QFrame:
        frame, layout = self._card_frame()
        head = QHBoxLayout()
        head.addWidget(self._section_title("☰ إشعارات العقار"))
        head.addStretch(1)
        self.lines_hint = QLabel("")
        self.lines_hint.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:800;")
        head.addWidget(self.lines_hint)
        layout.addLayout(head)
        self.lines_table = LinesTable(LINE_COLUMNS, id_key="seq", formatter=cell)
        self.lines_delegate = LineDelegate(self, self.lines_table)
        self.lines_table.setItemDelegate(self.lines_delegate)
        self.lines_table.delete_requested.connect(self.remove_line)
        self.lines_table.setStyleSheet(
            f"QHeaderView::section {{ background:{SI_GREEN}; color:#FFFFFF; font-weight:800; padding:8px 4px; "
            "border:none; }")
        self.lines_table.verticalHeader().setDefaultSectionSize(33)
        self._size_line_columns()
        layout.addWidget(self.lines_table, 1)
        footer = QLabel("🔔 <b style='color:#137A38'>تاريخ التنبيه</b> افتراضيًّا = تاريخ الاستحقاق، ويُعدَّل أيٌّ منهما "
                        "(وتُحسب «التنبيه قبلها» تلقائيًّا) · <b style='color:#137A38'>الحالة</b> تلقائية من تاريخ "
                        "اليوم — للعرض فقط")
        footer.setWordWrap(True)
        footer.setStyleSheet("background:#EAF6EF; border:1px solid #D7EBDF; border-radius:8px; padding:6px 12px; "
                             f"color:{SI_TEXT}; font-size:12px; font-weight:700;")
        layout.addWidget(footer)
        return frame

    def _size_line_columns(self) -> None:
        header = self.lines_table.horizontalHeader()
        header.setStretchLastSection(False)
        for column in range(len(LINE_COLUMNS)):
            if column in LINE_WIDTHS:
                header.setSectionResizeMode(column, QHeaderView.Fixed)
                self.lines_table.setColumnWidth(column, LINE_WIDTHS[column])
            else:
                header.setSectionResizeMode(column, QHeaderView.Stretch)

    def _build_quick_entry(self) -> QFrame:
        frame, layout = self._card_frame()
        layout.setContentsMargins(14, 8, 14, 8)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(self._section_title("⊕ إضافة إشعار"))
        self.desc_input = QLineEdit()
        self.desc_input.setMaxLength(300)
        self.desc_input.setPlaceholderText("اكتب بيان الإشعار…")
        self.due_input = NullableDateEdit()
        self.days_input = QLineEdit("0")
        self.days_input.setMaxLength(4)
        self.days_input.setFixedWidth(70)
        self.days_input.setAlignment(Qt.AlignCenter)
        for widget in (self.desc_input, self.due_input, self.days_input):
            widget.setStyleSheet(self.field_css)
        for edit in (self.desc_input, self.days_input):
            edit.returnPressed.connect(self.add_line)
        self.add_line_button = QPushButton("➕ إضافة")
        self.add_line_button.setStyleSheet(si_button_qss("green"))
        self.add_line_button.clicked.connect(self.add_line)
        self.remove_line_button = QPushButton("🗑 حذف الإشعار")
        self.remove_line_button.setStyleSheet(si_button_qss("white").replace("color:#374151", f"color:{SI_RED}"))
        self.remove_line_button.clicked.connect(self.remove_line)
        for button in (self.add_line_button, self.remove_line_button):
            button.setFixedHeight(36)
            button.setCursor(Qt.PointingHandCursor)

        def label(text: str) -> QLabel:
            widget = QLabel(text)
            widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800;")
            return widget

        row.addWidget(label("بيان الإشعار"))
        row.addWidget(self.desc_input, 5)
        row.addWidget(label("تاريخ الاستحقاق"))
        row.addWidget(self.due_input, 2)
        row.addWidget(label("التنبيه قبلها"))
        row.addWidget(self.days_input)
        row.addWidget(label("يوم"))
        row.addWidget(self.add_line_button)
        row.addWidget(self.remove_line_button)
        layout.addLayout(row)
        return frame

    def _set_customer(self, code: int | None, name: str = "") -> None:
        self.customer_id = code
        self.customer_name.setText(name)
        self.customer_name.setCursorPosition(0)
        self.customer_name.setToolTip(name)
        self.customer_clear.setVisible(self.mode in ("new", "edit") and code is not None)

    def choose_customer(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        try:
            rows = RealtyCustomerService(self.service.db).rows()
        except Exception as exc:
            messages.show_error(self, "تعذّر تحميل عملاء العقارات", exc)
            return
        if not rows:
            messages.info(self, "عملاء العقارات", "لا يوجد عملاء. أضف العميل أولًا من شاشة عملاء العقارات.")
            return
        dialog = LookupDialog("عملاء العقارات", [("id", "كود العميل"), ("customer_name", "اسم العميل")],
                              rows, parent=self)
        dialog.search.setPlaceholderText("ابحث بكود العميل أو اسمه…")
        if self.customer_id is not None:
            dialog.table.select_id(self.customer_id)
        if dialog.exec() and dialog.selected_id is not None:
            row = next(r for r in rows if r["id"] == dialog.selected_id)
            self._set_customer(row["id"], row["customer_name"])

    def _load_types(self, keep: str | None = None) -> None:
        """قائمة الأنواع من جدولها، مع بقاء النوع المختار (أو ``keep``)."""
        current = keep if keep is not None else (self.property_type.currentData() or "")
        try:
            names = self.service.type_names()
        except Exception:  # noqa: BLE001
            names = []
        self.property_type.blockSignals(True)
        self.property_type.clear()
        self.property_type.addItem(TYPE_PLACEHOLDER, None)
        for name in names:
            self.property_type.addItem(name, name)
        self._select_type(current)
        self.property_type.blockSignals(False)

    def _select_type(self, name: str | None) -> None:
        if not name:
            self.property_type.setCurrentIndex(0)
            return
        index = self.property_type.findData(name)
        if index < 0:                                          # نوع قديم لم يعد في القائمة
            self.property_type.addItem(f"{name} (ليس في القائمة)", name)
            index = self.property_type.count() - 1
        self.property_type.setCurrentIndex(index)

    def edit_types(self) -> None:
        """نافذة «أنواع العقارات»: إضافة نوع · تغيير اسمه (ويتغيّر في العقارات) · حذفه إن لم يُستعمل."""
        if not self.service.can_edit_types():
            return
        dialog = PropertyTypesDialog(self.service, self)
        self.types_dialog = dialog
        dialog.exec()
        keep = dialog.renamed.get(self.property_type.currentData() or "", None)
        self._load_types(keep)
        if self.mode == "view" and dialog.renamed and self.current_id is not None:
            self.load(self.current_id)                         # الاسم الجديد يظهر في العقار المعروض

    # ---- الإشعارات --------------------------------------------------------------
    def _new_line(self, description: str = "") -> dict[str, Any]:
        """إشعار جديد: الاستحقاق اليوم، والتنبيه في اليوم نفسه (0 يوم)."""
        return {"description": description, "due_date": dt.date.today(), "alert_days": 0}

    def add_line(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        text = " ".join(self.desc_input.text().split())
        if not text:
            messages.warn(self, "إضافة إشعار", "اكتب بيان الإشعار.")
            self.desc_input.setFocus()
            return
        due = self.due_input.value()
        if due is None:
            messages.warn(self, "إضافة إشعار", "اكتب تاريخ الاستحقاق.")
            return
        try:
            days = parse_days(self.days_input.text())
        except BusinessError as exc:
            messages.warn(self, "إضافة إشعار", str(exc))
            return
        self.lines.append({"description": text, "due_date": due, "alert_days": days})
        self._after_lines_change(select_last=True)
        self.desc_input.clear()
        self.days_input.setText("0")
        self.desc_input.setFocus()

    def remove_line(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        row = self.lines_table.selected_index()
        if not 0 <= row < len(self.lines):
            messages.warn(self, "حذف الإشعار", "اختر الإشعار من الجدول أوّلًا.")
            return
        if not messages.ask_yes_no(self, "الحذف", f"هل تريد حذف الإشعار «{self.lines[row]['description']}»؟"):
            return
        del self.lines[row]
        self._after_lines_change()
        if self.lines:
            self.lines_table.select_index(min(row, len(self.lines) - 1))

    def _apply_cell(self, row: int, col: int, value: Any) -> None:
        """قيمة خانة في الجدول ← الإشعار (والسطر الأخير ✚ يصير إشعارًا جديدًا متى كُتب بيانه)."""
        if self._rendering_lines or self.mode not in ("new", "edit") or col not in EDITABLE_COLS \
                or not 0 <= row <= len(self.lines):
            return
        new = row == len(self.lines)
        if new and (col != DESC_COL or not str(value or "").strip()):
            self._refresh_line_row(row)
            return
        line = self._new_line() if new else dict(self.lines[row])
        try:
            if col == DESC_COL:
                text = " ".join(str(value or "").split())
                if not text:
                    raise BusinessError("بيان الإشعار مطلوب.")
                line["description"] = text
            elif col == DUE_COL:
                if value is None:
                    raise BusinessError("تاريخ الاستحقاق مطلوب.")
                line["due_date"] = value                            # والتنبيه يتحرّك بالأيّام نفسها
            elif col == DAYS_COL:
                line["alert_days"] = parse_days(value)
            elif col == ALERT_COL:
                line["alert_days"] = days_from_alert(line["due_date"], value)
        except BusinessError as exc:
            messages.warn(self, "تعديل الإشعار", str(exc))
            self._refresh_line_row(row)
            return
        if new:
            self.lines.append(line)
        else:
            self.lines[row] = line
        self._refresh_line_row(row)
        if new:
            self._refresh_line_row(len(self.lines))                 # سطر ✚ جديد تحته
        self._show_summary()

    def _line_at(self, row: int) -> dict | None:
        return self.lines[row] if 0 <= row < len(self.lines) else None

    def line_editor(self, parent: QWidget, row: int, col: int) -> QWidget | None:
        if col == DESC_COL:
            editor = QLineEdit(parent)
            editor.setMaxLength(300)
            editor.setAlignment(RIGHT)
        elif col in (DUE_COL, ALERT_COL):
            editor = NullableDateEdit()
            editor.setParent(parent)
        elif col == DAYS_COL:
            editor = QLineEdit(parent)
            editor.setMaxLength(4)
            editor.setAlignment(Qt.AlignCenter)
        else:
            return None
        editor.setStyleSheet(LINE_EDITOR_QSS)
        return editor

    def line_editor_load(self, editor: QWidget, row: int, col: int) -> bool:
        line = self._line_at(row)
        if col == DESC_COL:
            editor.setText((line or {}).get("description") or "")
            editor.selectAll()
        elif col == DUE_COL:
            editor.set_value((line or {}).get("due_date") or dt.date.today())
        elif col == ALERT_COL:
            editor.set_value(enrich(line)["alert_date"] if line else dt.date.today())
        elif col == DAYS_COL:
            editor.setText(str((line or {}).get("alert_days") or 0))
            editor.selectAll()
        else:
            return False
        return True

    def line_editor_commit(self, editor: QWidget, row: int, col: int) -> None:
        if col in (DESC_COL, DAYS_COL):
            value = editor.text()
        elif col in (DUE_COL, ALERT_COL):
            value = editor.value()
        else:
            return
        self._apply_cell(row, col, value)

    def _line_row(self, index: int) -> dict[str, Any]:
        if index >= len(self.lines):
            return {"seq": "✚", "_new": True, "description": NEW_LINE_TEXT, "due_date": None, "alert_days": None,
                    "alert_date": None, "status_text": "", "status": ""}
        return {**enrich(self.lines[index]), "seq": index + 1}

    def _style_line_row(self, r: int, row: dict[str, Any]) -> None:
        table = self.lines_table
        editing = self.mode in ("new", "edit")
        new = bool(row.get("_new"))
        for c in range(len(LINE_COLUMNS)):
            it = table.item(r, c)
            if it is None:
                continue
            it.setTextAlignment((Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter) if c == DESC_COL
                                else Qt.AlignCenter)
            editable = editing and (c == DESC_COL if new else c in EDITABLE_COLS)
            it.setFlags((it.flags() | Qt.ItemIsEditable) if editable else (it.flags() & ~Qt.ItemIsEditable))
            it.setData(Qt.ForegroundRole, None)
            it.setData(Qt.BackgroundRole, None)
            if new:
                it.setBackground(QColor("#FEF3C7" if c == 0 else "#FFFBEB"))
                it.setForeground(QColor("#B45309" if c == 0 else "#9CA3AF"))
            elif c == 0:
                it.setBackground(QColor(FIRST_COLUMN))
        if new:
            table.item(r, DESC_COL).setToolTip("اكتب بيان الإشعار فيصير إشعارًا جديدًا (الاستحقاق اليوم)")
            return
        colors = STATUS_COLORS.get(row.get("status"))
        status_item = table.item(r, STATUS_COL)
        if colors and status_item is not None:
            status_item.setForeground(QColor(colors[0]))
            status_item.setBackground(QColor(colors[1]))
        elif status_item is not None:
            status_item.setForeground(QColor("#4B5563"))

    def _render_lines(self) -> None:
        rows = [self._line_row(i) for i in range(len(self.lines))]
        if self.mode in ("new", "edit"):
            rows.append(self._line_row(len(self.lines)))
        table = self.lines_table
        self._rendering_lines = True
        blocked = table.blockSignals(True)
        try:
            table.set_rows(rows)
            for r, row in enumerate(rows):
                self._style_line_row(r, row)
            self._size_line_columns()
        finally:
            table.blockSignals(blocked)
            self._rendering_lines = False

    def _refresh_line_row(self, r: int) -> None:
        table = self.lines_table
        if self.mode not in ("new", "edit") and r >= len(self.lines):
            return
        row = self._line_row(r)
        blocked = table.blockSignals(True)
        if r >= table.rowCount():
            table.insertRow(r)
        while len(table.rows) <= r:
            table.rows.append({})
        table.rows[r] = row
        for c, (key, _title) in enumerate(LINE_COLUMNS):
            it = table.item(r, c)
            if it is None:
                it = QTableWidgetItem()
                table.setItem(r, c, it)
            it.setText(table.formatter(key, row.get(key), row))
            if c == 0:
                it.setData(Qt.UserRole, row.get("seq"))
        self._style_line_row(r, row)
        table.blockSignals(blocked)

    def _after_lines_change(self, select_last: bool = False) -> None:
        self._render_lines()
        self._show_summary()
        if select_last and self.lines:
            self.lines_table.select_index(len(self.lines) - 1)
            self.lines_table.scrollToItem(self.lines_table.item(len(self.lines) - 1, 0))

    # ---- الكروت -----------------------------------------------------------------
    def _show_summary(self) -> None:
        s = reminders_summary(self.lines)
        nxt = s["next"]
        self.count_card.set(str(s["count"]),
                            f"أقربها: {nxt['description']} — {fmt_date(nxt['due_date'])}" if nxt else "لا إشعار قادم")
        self.late_card.set(str(s["late"]), "فات تاريخ استحقاقها")
        self.alert_card.set(str(s["alert"]), "دخلت فترة التنبيه")
        if nxt:
            left = s["next_in"]
            self.next_card.set(fmt_date(nxt["due_date"]), "اليوم" if left == 0 else f"بعد {days_text(left)}")
        else:
            self.next_card.set("—", "لا استحقاق قادم")
        editing = " · اكتب مباشرةً في الجدول (Enter للخانة التالية) · ✚ لإشعار جديد" if self.mode in ("new", "edit") else ""
        self.lines_hint.setText(f"{s['count']} إشعارات · خاصّة بهذا العقار{editing}")

    def _show_totals(self) -> None:
        try:
            totals = self.service.totals()
        except Exception:  # noqa: BLE001
            totals = {"properties_count": 0, "last_code": None}
        self.properties_card.set(str(totals["properties_count"]),
                                 f"آخر كود: {totals['last_code']}" if totals.get("last_code") else "لا عقارات بعد")

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def format_cell(self, key: str, value: Any, row: dict) -> str:
        return cell(key, value, row)

    def editable_widgets(self) -> list[QWidget]:
        return [self.property_code, self.property_name, self.property_type, self.address, self.notes,
                self.desc_input, self.due_input, self.days_input, self.add_line_button, self.remove_line_button]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_properties()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_properties()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get(int(record_id))

    def fill_form(self, record: dict) -> None:
        self._filling = True
        self.property_code.setText(record.get("property_code") or "")
        self.property_name.setText(record.get("property_name") or "")
        self._set_customer(record.get("customer_id"), record.get("customer_name") or "")
        self._select_type(record.get("property_type") or "")
        self.address.setText(record.get("address") or "")
        self.notes.setText(record.get("notes") or "")
        self._filling = False
        self._set_code_warning("")
        try:
            self.lines = [{k: r[k] for k in ("description", "due_date", "alert_days")}
                          for r in self.service.reminders(int(record["id"]))]
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل إشعارات العقار", exc)
            self.lines = []
        self._render_lines()
        self._show_summary()
        self._show_totals()

    def clear_form(self) -> None:
        self._set_customer(None)
        self._filling = True
        for field in (self.property_code, self.property_name, self.address, self.notes, self.desc_input):
            field.clear()
        self.property_type.setCurrentIndex(0)
        self.days_input.setText("0")
        self._filling = False
        self._set_code_warning("")
        self.lines = []
        self._render_lines()
        self._show_summary()
        self._show_totals()

    def collect(self) -> dict:
        return {"customer_id": self.customer_id, "property_code": self.property_code.text(), "property_name": self.property_name.text(),
                "property_type": self.property_type.currentData() or "", "address": self.address.text(),
                "notes": self.notes.text(), "lines": [dict(l) for l in self.lines]}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        lines = payload.pop("lines")
        if record_id is None:
            saved = self.service.save(payload, lines)
        else:
            saved = self.service.save(payload, lines, int(record_id), expected_version=self.current_version)
        notify_reminders_changed()                      # الجرس يتحدّث فورًا (11-5)
        return saved

    def delete_record(self, record_id: Any) -> None:
        self.service.delete(int(record_id), expected_version=self.current_version)
        notify_reminders_changed()

    def show_property(self, property_id: int) -> bool:
        """«↗ افتح العقار» من لوحة الجرس: يعرض العقار نفسه (إن لم تكن الشاشة في «جديد» أو «تعديل»)."""
        if self.mode in ("new", "edit"):
            return False
        if not self.load(int(property_id)):
            return False
        self.table.select_id(int(property_id))
        self._update_navigation()
        return True

    def save(self) -> None:
        """التحقّق كلّه قبل سؤال الحفظ (ومنه تكرار الكود)."""
        if self.mode in ("new", "edit"):
            try:
                data = self.collect()
                lines = data.pop("lines")
                self.service.check(data, lines, None if self.mode == "new" else self.current_id)
            except BusinessError as exc:
                messages.show_error(self, "تعذّر الحفظ", exc)
                return
        super().save()

    def set_mode(self, mode: str) -> None:
        editing = mode in ("new", "edit")
        if editing and self.mode not in ("new", "edit"):
            self._load_types()
        super().set_mode(mode)
        self.lines_table.setEditTriggers(EDIT_TRIGGERS if editing else QAbstractItemView.NoEditTriggers)
        self.code_tag.setVisible(editing)
        self.customer_lookup.setEnabled(editing and SESSION.can("realty.realty_customers.view"))
        self.customer_clear.setVisible(editing and self.customer_id is not None)
        if mode == "new":
            self._filling = True
            try:
                self.property_code.setText(self.service.next_code())
            except Exception:  # noqa: BLE001
                pass
            self._filling = False
        if editing and self.due_input.value() is None:
            self.due_input.set_today()                          # «إضافة إشعار»: الاستحقاق افتراضيًّا اليوم
        if editing:
            self._render_lines()
            self._show_summary()
            self.property_name.setFocus()
        else:
            self._render_lines()

    def update_extra_buttons(self) -> None:
        self.lookup_button.setEnabled(self.mode == "view")
        self.types_button.setEnabled(self.service.can_edit_types())
        self._update_navigation()

    # ---- التحقّق الفوري ------------------------------------------------------------
    def _check_code(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            self._set_code_warning("")
            return
        try:
            taken = self.service.code_taken(self.property_code.text(),
                                            None if self.mode == "new" else self.current_id)
        except Exception:  # noqa: BLE001
            taken = False
        self._set_code_warning(CODE_TAKEN_TEXT if taken else "")

    def _set_code_warning(self, text: str) -> None:
        self.code_warning.setText(text)
        self.code_warning.setVisible(bool(text))

    # ---- التنقّل -----------------------------------------------------------------
    def _position(self) -> int:
        ids = [r.get("id") for r in self.table.rows]
        return ids.index(self.current_id) if self.current_id in ids else -1

    def _update_navigation(self) -> None:
        if not hasattr(self, "first_button"):
            return
        total = len(self.table.rows)
        index = self._position()
        idle = self.mode == "view"
        self.first_button.setEnabled(idle and total > 0 and index != 0)
        self.prev_button.setEnabled(idle and index > 0)
        self.next_button.setEnabled(idle and total > 0 and index < total - 1)
        self.last_button.setEnabled(idle and total > 0 and index != total - 1)
        self.position_label.setText(f"{index + 1} من {total}" if index >= 0 else f"— من {total}")

    def _go(self, index: int) -> None:
        if self.mode != "view" or not self.table.rows:
            return
        index = max(0, min(index, len(self.table.rows) - 1))
        self.load(self.table.rows[index]["id"])
        self.table.select_index(index)

    def go_first(self) -> None:
        self._go(0)

    def go_prev(self) -> None:
        self._go(self._position() - 1)

    def go_next(self) -> None:
        self._go(self._position() + 1)

    def go_last(self) -> None:
        self._go(len(self.table.rows) - 1)

    def refresh_list(self) -> None:
        super().refresh_list()
        self._update_navigation()

    # ---- المرفقات (11-9) ---------------------------------------------------
    def _install_attachments(self) -> None:
        super()._install_attachments()
        if self.attach_button is not None:          # تضييق الصفّ لا يُكبّر زرّ البحث فيخرج عن حافّة الصفّ
            self.lookup_button.setFixedSize(38, 36)

    def attachment_caption(self) -> str:
        """وصف السجلّ في رأس نافذة المرفقات وفي سجلّ التعديلات."""
        record = self.current_record or {}
        parts = [f"عقار {record.get('property_code') or self.current_id}"]
        parts += [str(record[k]) for k in ("property_name", "property_type") if record.get(k) not in (None, "")]
        return " · ".join(parts)

    def delete(self) -> None:
        if self.current_id is None or not self.can("delete"):
            return
        index = self._position()
        record = self.current_record or {}
        if not messages.ask_yes_no(self, "الحذف", f"هل تريد حذف العقار «{record.get('property_code', '')} — "
                                                 f"{record.get('property_name', '')}» وإشعاراته ({len(self.lines)})؟"
                                                 + self.attachments_delete_note()):
            return
        try:
            self.delete_record(self.current_id)
        except Exception as exc:  # noqa: BLE001
            self.report_error("تعذّر الحذف", exc)
            return
        self.show_empty()
        self.refresh_list()
        self._show_totals()
        if self.table.rows:
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:
            self._go(0)


__all__ = ["RealtyPropertiesScreen", "LINE_COLUMNS"]
