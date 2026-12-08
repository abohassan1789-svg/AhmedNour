"""شاشة «التذكيرات والإشعارات» — قسم العقارات (المرحلة 11، الخطوة 11-4)، **شاشة إدخال عادية** (قرار المستخدم 2026-12-08).

```
⏰ التذكيرات والإشعارات                                                   المستخدم · التاريخ
[🔍][جديد][حفظ][تعديل][تحديث][حذف][إلغاء][تصدير إكسل][خروج]          [الأول][السابق] n من N [التالي][الأخير]
📄 بيانات التذكير: رقم التذكير* (تلقائي RM-n) · بيان التذكير* · نوع التذكير* [✎]
                  تاريخ الاستحقاق* · التنبيه قبلها [ ] يوم · تاريخ التنبيه · الحالة [✓ تمّ]
                  العقار (اختياري) [🔍][✕] · ملاحظات
┌ ☰ كلّ التذكيرات (للعرض، يتحدّث بعد الحفظ) ──────────────────┐ ┌ الكروت ──────────────┐
│ بحث · النوع · الحالة                                         │ │ التذكيرات            │
│ رقم · البيان · العقار · النوع · الاستحقاق · التنبيه · الحالة  │ │ متأخرة · نبّه الآن    │
└──────────────────────────────────────────────────────────────┘ │ القادمة · تمّت        │
```

* **البيانات أعلى تُدخَل، وتحتها جدول كلّ التذكيرات للعرض فقط يتحدّث تلقائيًّا بعد «حفظ»**، والنقر على سطر يفتحه
  أعلاه (لا كتابة مباشرة في الجدول — طلب المستخدم: «شاشة إدخال عادية… مش زي جدول تفصيلي»).
* **مرّة واحدة لكلّ تذكير بلا تكرار** (قراره). والعقار اختياري بنافذة بحث منبثقة (الفارغ = «عامّ»).
* **تاريخ التنبيه** افتراضيًّا = تاريخ الاستحقاق (0 يوم)، ويُعدَّل أيٌّ منهما: تعديل تاريخ التنبيه يحسب «التنبيه قبلها»،
  وتعديل الأيّام يحسب تاريخ التنبيه، وتعديل الاستحقاق يحرّك التنبيه بالأيّام نفسها.
* **«✓ تمّ» / «↶ إرجاع»** بجانب الحالة (وفي الجرس أيضًا)؛ وما تمّ يبقى هنا رماديًّا ويخرج من الجرس.
* الصورة المعتمدة: ``design_review/realty_reminders/mockup.png``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.realty_property_service import (
    STATUS_ALERT,
    STATUS_LATE,
    STATUS_SOON,
    STATUS_TODAY,
    days_from_alert,
    days_text,
    parse_days,
)
from app.services.realty_reminder_service import STATUS_DONE, RealtyReminderService, enrich, summary
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen
from app.ui.common.data_table import DataTable, default_format
from app.ui.common.realty_events import notify_reminders_changed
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
from app.ui.screens.realty_properties_screen import PropertyTypesDialog
from app.ui.screens.suppliers_screen import fmt_date

LIST_COLUMNS = [("reminder_code", "رقم التذكير"), ("description", "بيان التذكير"), ("property_text", "العقار"),
                ("reminder_type", "نوع التذكير"), ("due_date", "تاريخ الاستحقاق"), ("alert_date", "تاريخ التنبيه"),
                ("status_text", "الحالة")]
DESC_COL, PROPERTY_COL, STATUS_COL = 1, 2, 6
LIST_WIDTHS = {0: 100, 3: 130, 4: 122, 5: 122, STATUS_COL: 130}
PROPERTY_COLUMNS = [("property_code", "كود العقار"), ("property_name", "اسم العقار"), ("property_type", "نوع العقار"),
                    ("address", "عنوان العقار"), ("reminders_count", "التذكيرات")]
DATE_KEYS = {"due_date", "alert_date"}
TYPE_PLACEHOLDER = "— اختر النوع —"
ALL = "الكلّ"
CODE_TAKEN_TEXT = "⚠ رقم التذكير مستخدم في تذكير آخر"
GENERAL_TEXT = "— عامّ (بلا عقار) —"
# تصفية الجدول بالحالة: (النصّ، الحالات)
STATUS_FILTERS: tuple[tuple[str, tuple[str, ...] | None], ...] = (
    (ALL, None), ("لم يتمّ", ("late", "today", "alert", "soon", "later")), ("متأخرة", (STATUS_LATE,)),
    ("نبّه الآن", (STATUS_ALERT, STATUS_TODAY)), ("القادمة", (STATUS_SOON, "later")), ("تمّت", (STATUS_DONE,)))
STATUS_COLORS = {STATUS_LATE: ("#B91C1C", "#FEF2F2", "#FECACA"), STATUS_TODAY: ("#B45309", "#FFF7ED", "#FED7AA"),
                 STATUS_ALERT: ("#B45309", "#FFF7ED", "#FED7AA"), STATUS_SOON: ("#1D4ED8", "#EFF6FF", "#BFDBFE"),
                 STATUS_DONE: ("#137A38", "#ECFDF3", "#B7E4C7")}
PLAIN_STATUS = ("#4B5563", "#F3F4F6", "#E5E7EB")
RO_CSS = "background:#F9FAFB; color:#374151;"


def cell(key: str, value: Any, row: dict) -> str:
    if key in DATE_KEYS:
        return fmt_date(value) if value else ""
    return default_format(key, value, row)


class RealtyRemindersScreen(BaseScreen):
    MODULE = "realty"
    TARGET = "realty_reminders"
    TITLE = "التذكيرات والإشعارات"
    ICON = "⏰"
    SUBTITLE = "تذكيرات أخرى غير الإيجار — مرّة واحدة لكلّ تذكير، وتظهر في جرس الإشعارات على تاريخ التنبيه"
    FORM_TITLE = "بيانات التذكير"
    COLUMNS = LIST_COLUMNS
    EXIT_LAST = True

    def __init__(self, service: RealtyReminderService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or RealtyReminderService()
        self.all_rows: list[dict[str, Any]] = []
        self.property_id: int | None = None
        self._filling = False
        super().__init__(parent)
        self.setMinimumSize(1150, 700)
        if self.table.rows:                      # تُفتح الشاشة على أوّل تذكير
            self.load(self.table.rows[0]["id"])
        else:
            self._show_cards()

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
        bottom.addWidget(self._build_list_card(), 1)          # من اليمين: الجدول ثمّ الكروت
        bottom.addWidget(self._build_cards())
        root.addLayout(bottom, 1)
        self._load_types()                                      # ومعها قائمة «النوع» في بحث الجدول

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
        self.lookup_button.setToolTip("بحث عن تذكير (F1)")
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

    @staticmethod
    def _boxed(*widgets: QWidget, stretch: int | None = 0) -> QWidget:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for n, widget in enumerate(widgets):
            row.addWidget(widget, 1 if n == stretch else 0)
        return box

    @staticmethod
    def _small_button(text: str, tip: str, color: str = SI_GREEN) -> QPushButton:
        button = QPushButton(text)
        button.setFixedSize(32, 30)
        button.setCursor(Qt.PointingHandCursor)
        button.setToolTip(tip)
        button.setStyleSheet(
            f"QPushButton {{ background:{color}; color:#FFFFFF; border:none; border-radius:6px; font-weight:900; }}"
            "QPushButton:disabled { background:#EAECEF; color:#AEB6C0; }")
        return button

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

    def build_form(self, _box) -> None:  # noqa: ANN001 - الشبكة بلا إطار (تصميم شاشات العقارات)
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
        ro_css = self.field_css + f"QLineEdit:read-only {{ {RO_CSS} }}"
        # رقم التذكير
        self.reminder_code = QLineEdit()
        self.reminder_code.setMaxLength(20)
        self.reminder_code.setLayoutDirection(Qt.LeftToRight)
        self.reminder_code.setToolTip("تلقائي (RM-1، RM-2…) ويُعدَّل يدويًّا")
        self.reminder_code.textChanged.connect(self._check_code)
        bold = self.reminder_code.font()
        bold.setBold(True)
        self.reminder_code.setFont(bold)
        self.reminder_code.setMinimumWidth(self.reminder_code.fontMetrics().horizontalAdvance("RM-000000000") + 24)
        self.code_tag = QLabel("تلقائي · يُعدَّل")
        self.code_tag.setStyleSheet("background:#ECFDF3; color:#137A38; border:1px solid #B7E4C7; border-radius:4px; "
                                    "padding:1px 6px; font-size:11px; font-weight:800;")
        self.description = QLineEdit()
        self.description.setMaxLength(300)
        self.description.setAlignment(RIGHT)
        # نوع التذكير: قائمة اختيار عادية، والقائمة نفسها تُعدَّل من الزرّ ✎ (كأنواع العقارات)
        self.reminder_type = QComboBox()
        self.reminder_type.setLayoutDirection(Qt.RightToLeft)
        self.types_button = self._small_button("✎", "تعديل قائمة أنواع التذكيرات (إضافة · تغيير الاسم · حذف)")
        self.types_button.clicked.connect(self.edit_types)
        # الاستحقاق والتنبيه
        self.due_date = NullableDateEdit()
        self.alert_days = QLineEdit("0")
        self.alert_days.setMaxLength(4)
        self.alert_days.setFixedWidth(64)
        self.alert_days.setAlignment(Qt.AlignCenter)
        self.alert_date = NullableDateEdit()
        self.due_date.dateChanged.connect(self._due_changed)
        self.alert_days.textEdited.connect(self._days_changed)
        self.alert_date.dateChanged.connect(self._alert_changed)
        # الحالة و«✓ تمّ»
        self.status_pill = QLabel("")
        self.status_hint = QLabel("")
        self.status_hint.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
        status_box = QFrame()
        status_box.setObjectName("statusBox")
        status_box.setStyleSheet(f"QFrame#statusBox {{ {RO_CSS} border:1px solid {SI_BORDER}; border-radius:6px; }}")
        status_row = QHBoxLayout(status_box)
        status_row.setContentsMargins(8, 2, 8, 2)
        status_row.setSpacing(8)
        status_row.addWidget(self.status_pill)
        status_row.addWidget(self.status_hint, 1)
        self.done_button = QPushButton("✓ تمّ")
        self.done_button.setFixedHeight(32)
        self.done_button.setCursor(Qt.PointingHandCursor)
        self.done_button.clicked.connect(self.toggle_done)
        # العقار (اختياري): كوده واسمه للعرض، و🔍 يفتح نافذة بحث منبثقة، و✕ يجعله «عامًّا»
        self.property_name = QLineEdit()
        self.property_name.setReadOnly(True)
        self.property_name.setAlignment(RIGHT)
        self.property_name.setPlaceholderText(GENERAL_TEXT)
        self.property_code = QLineEdit()
        self.property_code.setReadOnly(True)
        self.property_code.setLayoutDirection(Qt.LeftToRight)
        self.property_code.setAlignment(Qt.AlignCenter)
        self.property_code.setFixedWidth(118)
        self.property_hint = QLabel("اختياري: اختر عقارًا بزرّ 🔍 أو اتركه فارغًا (تذكير عامّ)")
        self.property_hint.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
        self.property_button = self._small_button("🔍", "اختر العقار — نافذة بكلّ العقارات للبحث والاختيار")
        self.property_button.clicked.connect(self.pick_property)
        self.clear_property_button = self._small_button("✕", "بلا عقار (تذكير عامّ)", SI_RED)
        self.clear_property_button.clicked.connect(lambda: self._set_property(None))
        self.notes = QLineEdit()
        self.notes.setMaxLength(1000)
        self.notes.setAlignment(RIGHT)
        for widget in (self.reminder_code, self.description, self.reminder_type, self.due_date, self.alert_days,
                       self.alert_date, self.notes):
            widget.setStyleSheet(self.field_css)
        for widget in (self.property_name, self.property_code):
            widget.setStyleSheet(ro_css)

        grid.addWidget(self._label("رقم التذكير", True), 0, 0)
        grid.addWidget(self._boxed(self.reminder_code, self.code_tag, stretch=0), 0, 1)
        grid.addWidget(self._label("بيان التذكير", True), 0, 2)
        grid.addWidget(self.description, 0, 3)
        grid.addWidget(self._label("نوع التذكير", True), 0, 4)
        grid.addWidget(self._boxed(self.reminder_type, self.types_button), 0, 5)
        grid.addWidget(self._label("تاريخ الاستحقاق", True), 1, 0)
        grid.addWidget(self.due_date, 1, 1)
        grid.addWidget(self._label("التنبيه قبلها"), 1, 2)
        grid.addWidget(self._boxed(self.alert_days, self._label("يوم"), self._label("    تاريخ التنبيه"),
                                   self.alert_date, QWidget(), stretch=4), 1, 3)
        grid.addWidget(self._label("الحالة"), 1, 4)
        grid.addWidget(self._boxed(status_box, self.done_button), 1, 5)
        grid.addWidget(self._label("العقار"), 2, 0)
        grid.addWidget(self._boxed(self.property_name, self.property_code, self.property_hint, self.property_button,
                                   self.clear_property_button), 2, 1, 1, 5)
        grid.addWidget(self._label("ملاحظات"), 3, 0)
        grid.addWidget(self.notes, 3, 1, 1, 5)
        for c, stretch in zip((1, 3, 5), (6, 16, 9)):
            grid.setColumnStretch(c, stretch)
        self.alert_date.setFixedWidth(150)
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

    def _build_list_card(self) -> QFrame:
        """«كلّ التذكيرات»: للعرض فقط، ويتحدّث بعد الحفظ؛ والنقر على سطر يفتحه أعلاه. ومعه البحث (اقتراح معتمد)."""
        frame, layout = self._card_frame()
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self._section_title("☰ كلّ التذكيرات"))
        head.addStretch(1)
        small_css = self.field_css.replace("min-height:26px", "min-height:22px")
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍 البيان أو العقار أو الرقم…")
        self.search.setFixedWidth(230)
        self.search.setStyleSheet(small_css)
        self.search.textChanged.connect(self.refresh_list)
        self.type_filter = QComboBox()
        self.type_filter.setMinimumWidth(130)
        self.type_filter.setStyleSheet(small_css)
        self.status_filter = QComboBox()
        self.status_filter.setMinimumWidth(120)
        self.status_filter.setStyleSheet(small_css)
        for text, _codes in STATUS_FILTERS:
            self.status_filter.addItem(text)
        for label, widget in (("بحث", self.search), ("النوع", self.type_filter), ("الحالة", self.status_filter)):
            head.addWidget(self._label(label))
            head.addWidget(widget)
        self.type_filter.currentIndexChanged.connect(self.refresh_list)
        self.status_filter.currentIndexChanged.connect(self.refresh_list)
        layout.addLayout(head)
        self.table = DataTable(self.COLUMNS, formatter=self.format_cell)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.setStyleSheet(
            f"QHeaderView::section {{ background:{SI_GREEN}; color:#FFFFFF; font-weight:800; padding:7px 4px; "
            "border:none; }")
        self.table.verticalHeader().setDefaultSectionSize(30)
        layout.addWidget(self.table, 1)
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("background:#EAF6EF; border:1px solid #D7EBDF; border-radius:8px; "
                                       f"padding:5px 12px; color:{SI_TEXT}; font-size:12px; font-weight:700;")
        layout.addWidget(self.count_label)
        return frame

    def _build_cards(self) -> QWidget:
        holder = QWidget()
        holder.setFixedWidth(340)
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.count_card = InfoCard("🔔", "التذكيرات", SI_GREEN)
        self.count_card.setStyleSheet("QFrame#infoCard { background:#E8F5EC; border:1px solid #BFE6CF; "
                                      "border-radius:12px; } QLabel { background:transparent; }")
        self.count_card.value.setStyleSheet(f"color:{SI_GREEN}; font-size:25px; font-weight:900;")
        self.count_card.sub.setWordWrap(True)
        self.late_card = InfoCard("⛔", "متأخرة", SI_RED, "#FEF2F2")
        self.alert_card = InfoCard("⏰", "نبّه الآن", "#B45309", "#FFF7ED")
        self.coming_card = InfoCard("📅", "القادمة", SI_BLUE, "#EFF6FF")
        self.done_card = InfoCard("✓", "تمّت", "#4B5563", "#F3F4F6")
        grid.addWidget(self.count_card, 0, 0, 1, 2)
        grid.addWidget(self.late_card, 1, 0)
        grid.addWidget(self.alert_card, 1, 1)
        grid.addWidget(self.coming_card, 2, 0)
        grid.addWidget(self.done_card, 2, 1)
        grid.setRowStretch(3, 1)
        return holder

    # ---- قائمة الأنواع ---------------------------------------------------------------
    def _load_types(self, keep: str | None = None) -> None:
        current = keep if keep is not None else (self.reminder_type.currentData() or "")
        try:
            names = self.service.type_names()
        except Exception:  # noqa: BLE001
            names = []
        self.reminder_type.blockSignals(True)
        self.reminder_type.clear()
        self.reminder_type.addItem(TYPE_PLACEHOLDER, None)
        for name in names:
            self.reminder_type.addItem(name, name)
        self._select_type(current)
        self.reminder_type.blockSignals(False)
        if hasattr(self, "type_filter"):
            chosen = self.type_filter.currentData()
            self.type_filter.blockSignals(True)
            self.type_filter.clear()
            self.type_filter.addItem(ALL, None)
            for name in names:
                self.type_filter.addItem(name, name)
            index = self.type_filter.findData(chosen) if chosen else 0
            self.type_filter.setCurrentIndex(max(index, 0))
            self.type_filter.blockSignals(False)

    def _select_type(self, name: str | None) -> None:
        if not name:
            self.reminder_type.setCurrentIndex(0)
            return
        index = self.reminder_type.findData(name)
        if index < 0:                                          # نوع قديم لم يعد في القائمة
            self.reminder_type.addItem(f"{name} (ليس في القائمة)", name)
            index = self.reminder_type.count() - 1
        self.reminder_type.setCurrentIndex(index)

    def edit_types(self) -> None:
        """نافذة «أنواع التذكيرات»: إضافة نوع · تغيير اسمه (ويتغيّر في التذكيرات) · حذفه إن لم يُستعمل."""
        if not self.service.can_edit_types():
            return
        dialog = PropertyTypesDialog(self.service, self, title="أنواع التذكيرات", unit="تذكير", units="تذكير")
        self.types_dialog = dialog
        dialog.exec()
        keep = dialog.renamed.get(self.reminder_type.currentData() or "", None)
        self._load_types(keep)
        if dialog.renamed:
            self.refresh_list()
            if self.mode == "view" and self.current_id is not None:
                self.load(self.current_id)

    # ---- العقار ------------------------------------------------------------------
    def pick_property(self) -> None:
        """نافذة «اختيار العقار» المنبثقة: كلّ العقارات، والبحث أثناء الكتابة، والاختيار بالنقر المزدوج أو Enter."""
        if self.mode not in ("new", "edit"):
            return
        from app.ui.dialogs.lookup_dialog import LookupDialog

        try:
            rows = self.service.properties()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "اختيار العقار", exc)
            return
        dialog = LookupDialog("العقارات", PROPERTY_COLUMNS, rows, default_format, self)
        dialog.setWindowTitle("اختيار العقار")
        dialog.search.setPlaceholderText("🔍 ابحث بكود العقار أو اسمه أو نوعه أو عنوانه…")
        if self.property_id is not None:
            dialog.table.select_id(self.property_id)
        self.property_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            row = next((r for r in rows if r["id"] == dialog.selected_id), None)
            self._set_property(row)

    def _set_property(self, row: dict[str, Any] | None) -> None:
        self.property_id = int(row["id"]) if row else None
        self.property_code.setText((row or {}).get("property_code") or "")
        self.property_name.setText((row or {}).get("property_name") or "")
        self.property_name.setToolTip(" · ".join(x for x in ((row or {}).get("property_type"),
                                                            (row or {}).get("address")) if x))
        self.property_code.setVisible(row is not None)
        self.property_hint.setVisible(row is None)

    # ---- الاستحقاق والتنبيه ----------------------------------------------------------
    def _set_alert(self) -> None:
        """تاريخ التنبيه = الاستحقاق − الأيّام (يُعرض دون أن يُعيد حساب الأيّام)."""
        due = self.due_date.value()
        try:
            days = parse_days(self.alert_days.text())
        except BusinessError:
            return
        self._filling, filling = True, self._filling
        self.alert_date.set_value(None if due is None else due - dt.timedelta(days=days))
        self._filling = filling
        self._show_status()

    def _due_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._set_alert()                                     # التنبيه يتحرّك بالأيّام نفسها

    def _days_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._set_alert()

    def _alert_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        due, alert = self.due_date.value(), self.alert_date.value()
        if due is None or alert is None:
            return
        try:
            days = days_from_alert(due, alert)
        except BusinessError as exc:
            messages.warn(self, "تاريخ التنبيه", str(exc))
            self._set_alert()
            return
        self._filling, filling = True, self._filling
        self.alert_days.setText(str(days))
        self._filling = filling
        self._show_status()

    # ---- الحالة و«✓ تمّ» ---------------------------------------------------------------
    def _current_view_row(self) -> dict[str, Any]:
        """ما في البيانات الآن (للحالة): من السجلّ في العرض، أو ممّا يُكتب في «جديد/تعديل»."""
        record = dict(self.current_record or {}) if self.mode != "new" else {}
        if self.mode in ("new", "edit"):
            try:
                days = parse_days(self.alert_days.text())
            except BusinessError:
                days = 0
            record.update({"due_date": self.due_date.value(), "alert_days": days})
        return enrich(record) if record.get("due_date") else {}

    def _show_status(self) -> None:
        row = self._current_view_row()
        status = row.get("status")
        fg, bg, border = STATUS_COLORS.get(status, PLAIN_STATUS)
        self.status_pill.setText(row.get("status_text") or "—")
        self.status_pill.setStyleSheet(f"background:{bg}; color:{fg}; border:1px solid {border}; border-radius:4px; "
                                       "padding:1px 8px; font-size:12px; font-weight:900;")
        hint = ""
        if status == STATUS_DONE:
            who = row.get("done_by_name") or row.get("done_by_user") or ""
            hint = f"خرج من الجرس{(' — ' + who) if who else ''}"
        elif row.get("due_date"):
            left = (row["due_date"] - dt.date.today()).days
            hint = ("الاستحقاق اليوم" if left == 0 else
                    f"الاستحقاق بعد {days_text(left)}" if left > 0 else f"فات الاستحقاق بـ {days_text(-left)}")
        self.status_hint.setText(hint)
        done = status == STATUS_DONE
        self.done_button.setText("↶ إرجاع" if done else "✓ تمّ")
        self.done_button.setToolTip("إرجاع التذكير إلى الجرس" if done
                                    else "تمّ — يخرج التذكير من الجرس ويبقى هنا رماديًّا")
        self.done_button.setStyleSheet(si_button_qss("white" if done else "green"))

    def toggle_done(self) -> None:
        if self.mode != "view" or self.current_id is None or not self.can("edit"):
            return
        done = (self.current_record or {}).get("done_at") is None
        try:
            self.service.set_done(int(self.current_id), done)
        except Exception as exc:  # noqa: BLE001
            self.report_error("تمّ" if done else "إرجاع", exc)
            return
        notify_reminders_changed()                      # الجرس يتحدّث فورًا
        self.refresh_list()
        self.load(self.current_id)

    # ---- الكروت والجدول ------------------------------------------------------------------
    def _show_cards(self) -> None:
        s = summary(self.all_rows)
        nxt = s["next"]
        last = next((r["reminder_code"] for r in sorted(
            (r for r in self.all_rows if str(r.get("reminder_code", "")).upper().startswith("RM-")
             and str(r["reminder_code"])[3:].isdigit()), key=lambda r: int(str(r["reminder_code"])[3:]),
            reverse=True)), None)
        parts = []
        if last:
            parts.append(f"آخر رقم: {last}")
        parts.append(f"أقربها: {nxt['description']} — {fmt_date(nxt['due_date'])}" if nxt else "لا تذكير قادم")
        self.count_card.set(str(s["count"]), " · ".join(parts))
        self.late_card.set(str(s["late"]), "فات تاريخ استحقاقها")
        self.alert_card.set(str(s["alert"]), "بلغت تاريخ التنبيه")
        self.coming_card.set(str(s["coming"]), "لم يحِن تنبيهها بعد")
        self.done_card.set(str(s["done"]), "خرجت من الجرس")

    def _filtered(self, keyword: str) -> list[dict[str, Any]]:
        rows = self.all_rows
        words = keyword.strip().lower()
        if words:
            rows = [r for r in rows if words in " ".join(str(r.get(k) or "") for k in (
                "reminder_code", "description", "property_code", "property_name", "reminder_type", "notes")).lower()]
        kind = self.type_filter.currentData() if hasattr(self, "type_filter") else None
        if kind:
            rows = [r for r in rows if (r.get("reminder_type") or "").upper() == kind.upper()]
        index = self.status_filter.currentIndex() if hasattr(self, "status_filter") else 0
        codes = STATUS_FILTERS[index][1] if 0 <= index < len(STATUS_FILTERS) else None
        if codes:
            rows = [r for r in rows if r["status"] in codes]
        return rows

    def _style_table(self) -> None:
        table = self.table
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        for column in range(len(LIST_COLUMNS)):
            if column in LIST_WIDTHS:
                header.setSectionResizeMode(column, QHeaderView.Fixed)
                table.setColumnWidth(column, LIST_WIDTHS[column])
            else:
                header.setSectionResizeMode(column, QHeaderView.Stretch)
        for r, row in enumerate(table.rows):
            done = row.get("status") == STATUS_DONE
            for c in range(len(LIST_COLUMNS)):
                item = table.item(r, c)
                if item is None:
                    continue
                if c in (DESC_COL, PROPERTY_COL):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
                if done and c != STATUS_COL:
                    item.setForeground(QColor("#9CA3AF"))
                if c == PROPERTY_COL and not row.get("property_id"):
                    item.setForeground(QColor("#9CA3AF"))
            status_item = table.item(r, STATUS_COL)
            if status_item is not None:
                fg, bg, _border = STATUS_COLORS.get(row.get("status"), PLAIN_STATUS)
                status_item.setForeground(QColor(fg))
                status_item.setBackground(QColor(bg))

    def refresh_list(self) -> None:
        try:
            self.all_rows = self.service.list_reminders()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل التذكيرات", exc)
            self.all_rows = []
        super().refresh_list()
        self._style_table()
        shown, total = len(self.table.rows), len(self.all_rows)
        filtered = f"المعروض {shown} من {total}" if shown != total else f"{total} تذكيرات"
        self.count_label.setText(f"🔄 {filtered} · الجدول للعرض فقط ويتحدّث تلقائيًّا بعد «حفظ» · النقر على سطر "
                                 "يفتحه أعلاه · تاريخ التنبيه افتراضيًّا = الاستحقاق ويُعدَّل أيٌّ منهما · "
                                 "«✓ تمّ» يُخرجه من الجرس")
        self._show_cards()
        self._update_navigation()

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def format_cell(self, key: str, value: Any, row: dict) -> str:
        return cell(key, value, row)

    def editable_widgets(self) -> list[QWidget]:
        return [self.reminder_code, self.description, self.reminder_type, self.due_date, self.alert_days,
                self.alert_date, self.property_button, self.clear_property_button, self.notes]

    def fetch_rows(self, keyword: str) -> list[dict]:
        return self._filtered(keyword)

    def lookup_rows(self) -> list[dict]:
        return self.all_rows

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get(int(record_id))

    def fill_form(self, record: dict) -> None:
        self._filling = True
        self.reminder_code.setText(record.get("reminder_code") or "")
        self.description.setText(record.get("description") or "")
        self._select_type(record.get("reminder_type") or "")
        self.due_date.set_value(record.get("due_date"))
        self.alert_days.setText(str(int(record.get("alert_days") or 0)))
        self.alert_date.set_value(record.get("alert_date"))
        self._set_property({"id": record["property_id"], "property_code": record.get("property_code"),
                            "property_name": record.get("property_name"),
                            "property_type": record.get("property_type")} if record.get("property_id") else None)
        self.notes.setText(record.get("notes") or "")
        self._filling = False
        self._set_code_warning("")

    def clear_form(self) -> None:
        self._filling = True
        for field in (self.reminder_code, self.description, self.notes):
            field.clear()
        self.reminder_type.setCurrentIndex(0)
        self.due_date.set_value(None)
        self.alert_days.setText("0")
        self.alert_date.set_value(None)
        self._set_property(None)
        self._filling = False
        self._set_code_warning("")

    def collect(self) -> dict:
        return {"reminder_code": self.reminder_code.text(), "description": self.description.text(),
                "reminder_type": self.reminder_type.currentData() or "", "due_date": self.due_date.value(),
                "alert_days": self.alert_days.text(), "property_id": self.property_id, "notes": self.notes.text()}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            saved = self.service.save(payload)
        else:
            saved = self.service.save(payload, int(record_id), expected_version=self.current_version)
        notify_reminders_changed()                      # الجرس يتحدّث فورًا (11-5)
        return saved

    def delete_record(self, record_id: Any) -> None:
        self.service.delete(int(record_id), expected_version=self.current_version)
        notify_reminders_changed()

    def show_reminder(self, reminder_id: int) -> bool:
        """«↗ افتح التذكير» من لوحة الجرس: يعرض التذكير نفسه (إن لم تكن الشاشة في «جديد» أو «تعديل»)."""
        if self.mode in ("new", "edit"):
            return False
        if self.table.current_id() != int(reminder_id) and not any(r["id"] == int(reminder_id)
                                                                   for r in self.table.rows):
            self.search.clear()                          # التذكير خارج التصفية الحالية ← تُلغى التصفية
            self.type_filter.setCurrentIndex(0)
            self.status_filter.setCurrentIndex(0)
        if not self.load(int(reminder_id)):
            return False
        self.table.blockSignals(True)
        self.table.select_id(int(reminder_id))
        self.table.blockSignals(False)
        self._update_navigation()
        return True

    def save(self) -> None:
        """التحقّق كلّه قبل سؤال الحفظ (ومنه تكرار الرقم)."""
        if self.mode in ("new", "edit"):
            try:
                self.service.check(self.collect(), None if self.mode == "new" else self.current_id)
            except BusinessError as exc:
                messages.show_error(self, "تعذّر الحفظ", exc)
                return
        super().save()

    def set_mode(self, mode: str) -> None:
        editing = mode in ("new", "edit")
        if editing and self.mode not in ("new", "edit"):
            self._load_types()
        super().set_mode(mode)
        self.code_tag.setVisible(editing)
        for widget in (self.type_filter, self.status_filter):
            widget.setEnabled(not editing)
        if mode == "new":
            self._filling = True
            try:
                self.reminder_code.setText(self.service.next_code())
            except Exception:  # noqa: BLE001
                pass
            self.due_date.set_today()                         # الاستحقاق افتراضيًّا اليوم، والتنبيه في اليوم نفسه
            self.alert_days.setText("0")
            self.alert_date.set_today()
            self._filling = False
        if editing:
            self.description.setFocus()
        self._show_status()

    def update_extra_buttons(self) -> None:
        self.lookup_button.setEnabled(self.mode == "view")
        self.types_button.setEnabled(self.service.can_edit_types())
        has = self.mode == "view" and self.current_id is not None
        self.done_button.setVisible(self.current_id is not None or self.mode == "new")
        self.done_button.setEnabled(has and self.can("edit"))
        self._update_navigation()

    # ---- التحقّق الفوري ------------------------------------------------------------
    def _check_code(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            self._set_code_warning("")
            return
        try:
            taken = self.service.code_taken(self.reminder_code.text(),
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
        self.table.blockSignals(True)
        self.table.select_index(index)
        self.table.blockSignals(False)
        self._update_navigation()

    def go_first(self) -> None:
        self._go(0)

    def go_prev(self) -> None:
        self._go(self._position() - 1)

    def go_next(self) -> None:
        self._go(self._position() + 1)

    def go_last(self) -> None:
        self._go(len(self.table.rows) - 1)

    def load(self, record_id: Any) -> bool:
        ok = super().load(record_id)
        self._update_navigation()
        return ok

    def delete(self) -> None:
        if self.current_id is None or not self.can("delete"):
            return
        index = self._position()
        record = self.current_record or {}
        if not messages.ask_yes_no(self, "الحذف", f"هل تريد حذف التذكير «{record.get('reminder_code', '')} — "
                                                 f"{record.get('description', '')}»؟"):
            return
        try:
            self.delete_record(self.current_id)
        except Exception as exc:  # noqa: BLE001
            self.report_error("تعذّر الحذف", exc)
            return
        self.show_empty()
        self.refresh_list()
        if self.table.rows:
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:
            self._go(0)


__all__ = ["LIST_COLUMNS", "RealtyRemindersScreen", "STATUS_FILTERS"]
