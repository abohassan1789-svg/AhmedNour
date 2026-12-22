"""شاشة «عقود إيجار العقارات» — قسم العقارات (المرحلة 11، الخطوة 11-3)، بتصميم شاشات الفواتير (رأس + بنود) المعتمد.

```
📝 عقود إيجار العقارات                                                     المستخدم · التاريخ
[🔍][جديد][حفظ][تعديل][تحديث][حذف][إلغاء][تصدير إكسل][خروج]          [الأول][السابق] n من N [التالي][الأخير]
📄 بيانات العقد: رقم العقد (LE-n) · العقار* [كود][اسم][🔍] · المستأجر* · البداية* · المدّة* سنة · النهاية (تلقائي)
┌ 💳 توزيع الشيكات: طريقة التحصيل* · عدد الشيكات · مبلغ الشيك* · إجمالي العقد                              ┐
│                  تاريخ أوّل شيك* · رقم أوّل شيك* · اسم البنك* · نبّهني قبل الشيك [n] يوم [⚡ توزيع الشيكات] │
┌ ☰ جدول الشيكات ──────────────────────────────────────────────────────┐ ┌ الكروت ──────────┐
│ م · رقم الشيك · تاريخ الشيك · المبلغ · اسم البنك · التنبيه قبله ·       │ │ شيكات العقد       │
│ تاريخ التنبيه · حالة الشيك · التنبيه   (الكتابة مباشرةً، ✚ لشيك إضافي) │ │ محصَّلة · متبقية …│
```

* **العقار** يُختار من نافذة بحث منبثقة بكلّ العقارات (زرّ 🔍) — لا قائمة منسدلة (طلب المستخدم).
* **التوزيع** من الرأس، ثمّ **يُعدَّل أيّ شيك** في الجدول (والخانة المعدَّلة عمّا يوزّعه الرأس صفراء ✎)؛ وإعادة التوزيع
  تسأل قبل مسح التعديلات. وتاريخ التنبيه = تاريخ الشيك − الأيّام، ويُعدَّل أيٌّ منهما كتكويد العقارات.
* بعد الحفظ والحذف يُبلَّغ **الجرس** فورًا (شيكات العقود مصدر له على تاريخ التنبيه، والمحصَّل يخرج منه).
* الصورة المعتمدة: ``design_review/realty_leases/mockup.png``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.realty_lease_service import (
    CHEQUE_STATUSES,
    METHODS,
    STATUS_COLLECTED,
    STATUS_PENDING,
    STATUS_RETURNED,
    RealtyLeaseService,
    add_months,
    cheques_count,
    cheques_summary,
    days_from_alert,
    days_text,
    edited_fields,
    end_date_for,
    enrich_cheque,
    generate_cheques,
    money,
    months_step,
    parse_amount,
    parse_years,
)
from app.services.realty_property_service import (
    STATUS_ALERT,
    STATUS_LATE,
    STATUS_SOON,
    STATUS_TODAY,
    parse_days,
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

LOOKUP_COLUMNS = [("lease_code", "رقم العقد"), ("property_code", "كود العقار"), ("property_name", "اسم العقار"),
                  ("tenant_name", "اسم المستأجر"), ("start_date", "البداية"), ("end_date", "النهاية"),
                  ("cheques_count", "الشيكات"), ("collected_count", "المحصَّلة"), ("next_cheque", "الشيك القادم")]
PROPERTY_COLUMNS = [("property_code", "كود العقار"), ("property_name", "اسم العقار"), ("property_type", "نوع العقار"),
                    ("address", "عنوان العقار"), ("leases_count", "العقود")]
LINE_COLUMNS = [("seq", "م"), ("cheque_no", "رقم الشيك"), ("cheque_date", "تاريخ الشيك"), ("amount", "المبلغ"),
                ("bank_name", "اسم البنك"), ("alert_days", "التنبيه قبله"), ("alert_date", "تاريخ التنبيه"),
                ("status_text", "حالة الشيك"), ("alert_text", "التنبيه")]
NO_COL, DATE_COL, AMOUNT_COL, BANK_COL, DAYS_COL, ALERT_COL, STATUS_COL, PILL_COL = range(1, 9)
EDITABLE_COLS = (NO_COL, DATE_COL, AMOUNT_COL, BANK_COL, DAYS_COL, ALERT_COL, STATUS_COL)
COL_KEYS = {NO_COL: "cheque_no", DATE_COL: "cheque_date", AMOUNT_COL: "amount", BANK_COL: "bank_name",
            DAYS_COL: "alert_days"}
# «رقم الشيك» و«تاريخ الشيك» أعرض، و«اسم البنك» يأخذ الباقي (طلب المستخدم 2026-12-08).
LINE_WIDTHS = {0: 38, NO_COL: 130, DATE_COL: 126, AMOUNT_COL: 98, DAYS_COL: 82, ALERT_COL: 104, STATUS_COL: 100,
               PILL_COL: 108}
DATE_KEYS = {"start_date", "end_date", "next_cheque", "cheque_date", "alert_date"}
NEW_LINE_TEXT = "✚ رقم شيك إضافي…"
CODE_TAKEN_TEXT = "⚠ رقم العقد مستخدم في عقد آخر"
LINE_EDITOR_QSS = ("QLineEdit, QComboBox, QDateEdit { border:2px solid #137A38; border-radius:5px; "
                   "background:#FFFFFF; padding:0 6px; font-weight:700; }")
ALERT_COLORS = {STATUS_LATE: ("#B91C1C", "#FEF2F2"), STATUS_TODAY: ("#B45309", "#FFF7ED"),
                STATUS_ALERT: ("#B45309", "#FFF7ED"), STATUS_SOON: ("#1D4ED8", "#EFF6FF")}
CHEQUE_COLORS = {STATUS_COLLECTED: ("#137A38", "#ECFDF3"), STATUS_RETURNED: ("#B91C1C", "#FEF2F2")}
EDITED_BG, EDITED_FG = "#FFFBEB", "#92400E"
RO_CSS = "background:#F3F4F6; color:#374151;"


def cell(key: str, value: Any, row: dict) -> str:
    if key in DATE_KEYS:
        return fmt_date(value) if value else ("—" if key == "next_cheque" else "")
    if key == "alert_days":
        return "" if value is None else str(int(value))
    if key in ("amount", "cheque_amount", "cheques_total"):
        return money(value) if value not in (None, "") else ""
    return default_format(key, value, row)


class RealtyLeasesScreen(BaseScreen):
    MODULE = "realty"
    TARGET = "realty_leases"
    TITLE = "عقود إيجار العقارات"
    ICON = "📝"
    SUBTITLE = "بيانات العقد، وجدول الشيكات يُوزَّع تلقائيًّا ويُعدَّل"
    FORM_TITLE = "بيانات العقد"
    COLUMNS = LOOKUP_COLUMNS
    EXIT_LAST = True
    ATTACH_ENTITY = "realty.leases"         # 11-9: زرّ «📎 المرفقات» قبل «خروج» (على العقد كلّه)

    def __init__(self, service: RealtyLeaseService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or RealtyLeaseService()
        self.lines: list[dict[str, Any]] = []
        self.property_id: int | None = None
        self._last_header: dict[str, Any] | None = None     # بيانات آخر توزيع (لعدّ المعدَّل عند إعادة التوزيع)
        self._filling = False
        self._rendering_lines = False
        super().__init__(parent)
        self.setMinimumSize(1150, 700)
        if self.table.rows:                      # تُفتح الشاشة على أوّل عقد
            self.load(self.table.rows[0]["id"])
        else:
            self._show_summary()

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
        root.addWidget(self._build_distribution())
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        bottom.addWidget(self._build_lines_card(), 1)          # من اليمين: الشيكات ثمّ الكروت
        bottom.addWidget(self._build_cards())
        root.addLayout(bottom, 1)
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
        self.lookup_button.setToolTip("بحث عن عقد (F1)")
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
    def _section_title(text: str, size: int = 16) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(f"color:{SI_GREEN}; font-size:{size}px; font-weight:800; background:transparent;")
        return label

    @staticmethod
    def _label(text: str, required: bool = False) -> QLabel:
        widget = QLabel(f"<span style='color:{SI_RED}'>*</span> {text}" if required else text)
        widget.setAlignment(RIGHT)
        widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800; background:transparent;")
        return widget

    @staticmethod
    def _tag(text: str = "تلقائي · يُعدَّل") -> QLabel:
        tag = QLabel(text)
        tag.setStyleSheet("background:#ECFDF3; color:#137A38; border:1px solid #B7E4C7; border-radius:4px; "
                          "padding:1px 6px; font-size:11px; font-weight:800;")
        return tag

    @staticmethod
    def _boxed(*widgets: QWidget, stretch_first: bool = True) -> QWidget:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for n, widget in enumerate(widgets):
            row.addWidget(widget, 1 if (n == 0 and stretch_first) else 0)
        return box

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
        ro_css = self.field_css + f"QLineEdit:read-only {{ {RO_CSS} }}"
        # رقم العقد
        self.lease_code = QLineEdit()
        self.lease_code.setMaxLength(20)
        self.lease_code.setLayoutDirection(Qt.LeftToRight)
        self.lease_code.setToolTip("تلقائي (LE-1، LE-2…) ويُعدَّل يدويًّا")
        self.lease_code.textChanged.connect(self._check_code)
        self.code_tag = self._tag()
        bold = self.lease_code.font()
        bold.setBold(True)
        self.lease_code.setFont(bold)
        self.lease_code.setMinimumWidth(self.lease_code.fontMetrics().horizontalAdvance("LE-000000000") + 24)
        # العقار: كوده واسمه للعرض، و🔍 يفتح نافذة بحث منبثقة (لا قائمة منسدلة — طلب المستخدم)
        self.property_code = QLineEdit()
        self.property_code.setReadOnly(True)
        self.property_code.setLayoutDirection(Qt.LeftToRight)
        self.property_code.setAlignment(Qt.AlignCenter)
        self.property_code.setFixedWidth(118)
        self.property_name = QLineEdit()
        self.property_name.setReadOnly(True)
        self.property_name.setAlignment(RIGHT)
        self.property_name.setPlaceholderText("اختر العقار بزرّ 🔍")
        self.property_button = QPushButton("🔍")
        self.property_button.setFixedSize(34, 32)
        self.property_button.setCursor(Qt.PointingHandCursor)
        self.property_button.setToolTip("اختر العقار — نافذة بكلّ العقارات للبحث والاختيار")
        self.property_button.setStyleSheet(
            f"QPushButton {{ background:{SI_GREEN}; color:#FFFFFF; border:none; border-radius:6px; font-weight:900; }}"
            "QPushButton:disabled { background:#EAECEF; color:#AEB6C0; }")
        self.property_button.clicked.connect(self.pick_property)
        # المستأجر والمدّة
        self.customer_name = QLineEdit()
        self.customer_name.setReadOnly(True)
        self.customer_name.setAlignment(RIGHT)
        self.customer_name.setFocusPolicy(Qt.NoFocus)
        self.tenant_name = QLineEdit()
        self.tenant_name.setMaxLength(150)
        self.tenant_name.setAlignment(RIGHT)
        self.start_date = NullableDateEdit()
        self.duration_years = QLineEdit()
        self.duration_years.setMaxLength(2)
        self.duration_years.setFixedWidth(56)
        self.duration_years.setAlignment(Qt.AlignCenter)
        self.end_date = NullableDateEdit()
        self.end_tag = self._tag()
        for widget in (self.lease_code, self.tenant_name, self.start_date, self.duration_years, self.end_date):
            widget.setStyleSheet(self.field_css)
        for widget in (self.property_code, self.property_name, self.customer_name):
            widget.setStyleSheet(ro_css)
        self.start_date.dateChanged.connect(self._start_changed)
        self.duration_years.textChanged.connect(self._duration_changed)

        grid.addWidget(self._label("رقم العقد"), 0, 0)
        grid.addWidget(self._boxed(self.lease_code, self.code_tag), 0, 1)
        grid.addWidget(self._label("العقار", True), 0, 2)
        grid.addWidget(self._boxed(self.property_name, self.property_code, self.property_button), 0, 3, 1, 3)
        grid.addWidget(self._label("اسم العميل"), 0, 6)
        grid.addWidget(self.customer_name, 0, 7)
        grid.addWidget(self._label("اسم المستأجر", True), 1, 0)
        grid.addWidget(self.tenant_name, 1, 1)
        grid.addWidget(self._label("تاريخ بداية العقد", True), 1, 2)
        grid.addWidget(self.start_date, 1, 3)
        grid.addWidget(self._label("مدّة العقد", True), 1, 4)
        grid.addWidget(self._boxed(self.duration_years, self._label("سنة"), stretch_first=False), 1, 5)
        grid.addWidget(self._label("تاريخ نهاية العقد"), 1, 6)
        grid.addWidget(self._boxed(self.end_date, self.end_tag), 1, 7)
        for c, stretch in zip((1, 3, 5, 7), (10, 5, 2, 6)):
            grid.setColumnStretch(c, stretch)

    def _build_distribution(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("distBox")
        frame.setStyleSheet("QFrame#distBox { background:#F0FAF4; border:1px solid #CDEBD8; border-radius:10px; } "
                            "QLabel { background:transparent; }")
        grid = QGridLayout(frame)
        grid.setContentsMargins(12, 6, 12, 6)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self.method = QComboBox()
        self.method.setLayoutDirection(Qt.RightToLeft)
        self.method.addItem("— اختر —", None)
        for code, (name, _months) in METHODS.items():
            self.method.addItem(name, code)
        self.count_view = QLineEdit()
        self.count_view.setReadOnly(True)
        self.count_view.setAlignment(Qt.AlignCenter)
        self.cheque_amount = QLineEdit()
        self.cheque_amount.setMaxLength(16)
        self.cheque_amount.setAlignment(Qt.AlignCenter)
        self.total_view = QLineEdit()
        self.total_view.setReadOnly(True)
        self.total_view.setAlignment(Qt.AlignCenter)
        self.first_cheque_date = NullableDateEdit()
        self.first_cheque_no = QLineEdit()
        self.first_cheque_no.setMaxLength(20)
        self.first_cheque_no.setAlignment(Qt.AlignCenter)
        self.bank_name = QLineEdit()
        self.bank_name.setMaxLength(100)
        self.bank_name.setAlignment(RIGHT)
        self.alert_days = QLineEdit("0")
        self.alert_days.setMaxLength(4)
        self.alert_days.setFixedWidth(56)
        self.alert_days.setAlignment(Qt.AlignCenter)
        self.distribute_button = QPushButton("⚡ توزيع الشيكات")
        self.distribute_button.setFixedHeight(34)
        self.distribute_button.setCursor(Qt.PointingHandCursor)
        self.distribute_button.setStyleSheet(
            "QPushButton { background:#EA580C; color:#FFFFFF; border:none; border-radius:8px; font-weight:900; "
            "padding:4px 14px; } QPushButton:hover { background:#C2410C; } "
            "QPushButton:disabled { background:#EAECEF; color:#AEB6C0; }")
        self.distribute_button.clicked.connect(self.distribute)
        ro_css = self.field_css + f"QLineEdit:read-only {{ {RO_CSS} }}"
        for widget in (self.method, self.cheque_amount, self.first_cheque_date, self.first_cheque_no,
                       self.bank_name, self.alert_days):
            widget.setStyleSheet(self.field_css)
        for widget in (self.count_view, self.total_view):
            widget.setStyleSheet(ro_css)
        self.method.currentIndexChanged.connect(self._update_distribution_info)
        self.cheque_amount.textChanged.connect(self._update_distribution_info)
        for widget in (self.cheque_amount, self.first_cheque_no, self.bank_name, self.alert_days):
            widget.editingFinished.connect(self._header_changed)
        self.first_cheque_date.dateChanged.connect(self._header_changed)
        self.method.currentIndexChanged.connect(self._header_changed)

        grid.addWidget(self._section_title("💳 توزيع الشيكات", 15), 0, 0)
        grid.addWidget(self._label("طريقة التحصيل", True), 0, 1)
        grid.addWidget(self.method, 0, 2)
        grid.addWidget(self._label("عدد الشيكات"), 0, 3)
        grid.addWidget(self.count_view, 0, 4)
        grid.addWidget(self._label("مبلغ الشيك", True), 0, 5)
        grid.addWidget(self.cheque_amount, 0, 6)
        grid.addWidget(self._label("إجمالي العقد"), 0, 7)
        grid.addWidget(self.total_view, 0, 8, 1, 2)
        grid.addWidget(self._label("تاريخ أوّل شيك", True), 1, 1)
        grid.addWidget(self.first_cheque_date, 1, 2)
        grid.addWidget(self._label("رقم أوّل شيك", True), 1, 3)
        grid.addWidget(self.first_cheque_no, 1, 4)
        grid.addWidget(self._label("اسم البنك", True), 1, 5)
        grid.addWidget(self.bank_name, 1, 6)
        grid.addWidget(self._boxed(self._label("نبّهني قبل الشيك"), self.alert_days, self._label("يوم"),
                                   stretch_first=False), 1, 7)
        grid.addWidget(self.distribute_button, 1, 8, 1, 2)
        for c, stretch in zip((2, 4, 6, 8), (3, 4, 6, 3)):
            grid.setColumnStretch(c, stretch)
        return frame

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
        self.cheques_card = InfoCard("💳", "شيكات العقد", SI_GREEN)
        self.cheques_card.setStyleSheet("QFrame#infoCard { background:#E8F5EC; border:1px solid #BFE6CF; "
                                        "border-radius:12px; } QLabel { background:transparent; }")
        self.cheques_card.value.setStyleSheet(f"color:{SI_GREEN}; font-size:21px; font-weight:900;")
        self.collected_card = InfoCard("✓", "محصَّلة", SI_GREEN, "#ECFDF3")
        self.remaining_card = InfoCard("⏳", "متبقية", SI_BLUE, "#EFF6FF")
        self.late_card = InfoCard("⛔", "متأخرة", SI_RED, "#FEF2F2")
        self.next_card = InfoCard("📅", "الشيك القادم", "#B45309", "#FFF7ED")
        self.end_card = InfoCard("🏁", "نهاية العقد")
        grid.addWidget(self.cheques_card, 0, 0, 1, 2)
        grid.addWidget(self.collected_card, 1, 0)
        grid.addWidget(self.remaining_card, 1, 1)
        grid.addWidget(self.late_card, 2, 0)
        grid.addWidget(self.next_card, 2, 1)
        grid.addWidget(self.end_card, 3, 0, 1, 2)
        grid.setRowStretch(4, 1)
        return holder

    def _build_lines_card(self) -> QFrame:
        frame, layout = self._card_frame()
        head = QHBoxLayout()
        head.addWidget(self._section_title("☰ جدول الشيكات"))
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
        self.lines_table.verticalHeader().setDefaultSectionSize(31)
        self._size_line_columns()
        layout.addWidget(self.lines_table, 1)
        footer = QLabel("⚡ <b style='color:#137A38'>التوزيع:</b> كلّ شيك = السابق + مدّة التحصيل (والشهر القصير آخر "
                        "يوم فيه)، والرقم = السابق + 1 — ثمّ <b style='color:#137A38'>تُعدَّل أيّ خانة لأيّ شيك</b> "
                        "(الصفراء ✎ عُدِّلت) · <b style='color:#137A38'>تاريخ التنبيه</b> = تاريخ الشيك − أيّام التنبيه، "
                        "ويُعدَّل أيٌّ منهما · غير المحصَّل يظهر في 🔔 الجرس على تاريخ التنبيه، والمحصَّل يخرج منه · "
                        "المبالغ للعرض فقط")
        footer.setWordWrap(True)
        footer.setStyleSheet("background:#EAF6EF; border:1px solid #D7EBDF; border-radius:8px; padding:5px 12px; "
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
            self.tenant_name.setFocus()

    def _set_property(self, row: dict[str, Any] | None) -> None:
        self.property_id = int(row["id"]) if row else None
        self.property_code.setText((row or {}).get("property_code") or "")
        name = (row or {}).get("customer_name") or ""
        self.customer_name.setText(name)
        self.customer_name.setCursorPosition(0)
        self.customer_name.setToolTip(name)
        self.customer_name.setPlaceholderText("غير مرتبط بعميل" if row and not name else "")
        if row:
            extra = " · ".join(x for x in (row.get("property_type"), row.get("address") or row.get("property_address"))
                               if x)
            self.property_name.setText(row.get("property_name") or "")
            self.property_name.setToolTip(extra)
        else:
            self.property_name.clear()
            self.property_name.setToolTip("")

    # ---- الرأس والتوزيع -------------------------------------------------------------
    def _start_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._auto_end()
        start = self.start_date.value()
        if start is not None and self.first_cheque_date.value() is None:
            self.first_cheque_date.set_value(start)              # أوّل شيك افتراضيًّا = بداية العقد

    def _duration_changed(self) -> None:
        self._update_distribution_info()
        if self._filling or self.mode not in ("new", "edit"):
            return
        self._auto_end()

    def _auto_end(self) -> None:
        """النهاية تلقائيًّا = البداية + المدّة − يوم (وتُعدَّل بعدها يدويًّا)."""
        end = end_date_for(self.start_date.value(), self.duration_years.text().strip() or None)
        if end is not None:
            self.end_date.set_value(end)

    def _header(self) -> dict[str, Any]:
        """بيانات «توزيع الشيكات» من الرأس كما هي الآن."""
        return {"collection_method": self.method.currentData(), "duration_years": self.duration_years.text(),
                "cheque_amount": self.cheque_amount.text(), "first_cheque_date": self.first_cheque_date.value(),
                "first_cheque_no": self.first_cheque_no.text(), "bank_name": self.bank_name.text(),
                "alert_days": self.alert_days.text()}

    def _update_distribution_info(self) -> None:
        method = self.method.currentData()
        years = self.duration_years.text().strip()
        n = cheques_count(years, method)
        if n:
            per = {1: 12, 3: 4, 6: 2, 12: 1}[months_step(method)]
            self.count_view.setText(f"{n} شيكًا")
            self.count_view.setToolTip(f"عدد الشيكات = {years} سنة × {per} ({self.method.currentText()})")
        else:
            self.count_view.setText("")
        try:
            amount = parse_amount(self.cheque_amount.text())
        except BusinessError:
            amount = None
        self.total_view.setText(money(amount * n) if (amount and n) else "")
        self.total_view.setToolTip("إجمالي العقد = مبلغ الشيك × عدد الشيكات — للعرض فقط")

    def _header_changed(self) -> None:
        if not self._filling and self.lines:
            self._render_lines()                           # تلوين المعدَّل يتبع الرأس الحالي

    def distribute(self) -> None:
        """توزيع الشيكات من الرأس — وإن كان في الجدول تعديلات أو حالات (محصَّل/مرتجع) يسأل قبل مسحها."""
        if self.mode not in ("new", "edit"):
            return
        for edit in (self.first_cheque_date,):
            edit.commit_typed()
        try:
            new = generate_cheques(self._header())
        except BusinessError as exc:
            messages.warn(self, "توزيع الشيكات", str(exc))
            return
        if self.lines:
            edited = sum(1 for f in edited_fields(self.lines, self._last_header) if f) if self._last_header else 0
            statuses = sum(1 for l in self.lines if l.get("status") in (STATUS_COLLECTED, STATUS_RETURNED))
            if edited or statuses:
                parts = []
                if edited:
                    parts.append(f"{edited} شيكًا معدَّلًا" if edited > 2 else
                                 ("شيكين معدَّلين" if edited == 2 else "شيكًا واحدًا معدَّلًا"))
                if statuses:
                    parts.append(f"{statuses} حالته «محصَّل» أو «مرتجع»")
                text = (f"في الجدول الآن {len(self.lines)} شيكًا، منها " + " و".join(parts) + ".\n"
                        f"إعادة التوزيع تمسحها وتضع {len(new)} شيكًا جديدًا من بيانات «توزيع الشيكات».\n\n"
                        "هل تريد إعادة توزيع الشيكات؟")
                if not messages.ask_yes_no(self, "إعادة توزيع الشيكات", text):
                    return
        self.lines = new
        self._last_header = self._header()
        self._after_lines_change()
        if self.lines:
            self.lines_table.select_index(0)
            self.lines_table.scrollToTop()

    # ---- الشيكات ------------------------------------------------------------------
    def _new_line(self) -> dict[str, Any]:
        """شيك إضافي: بعد آخر شيك بمدّة التحصيل، وبمبلغ الرأس وبنكه وأيّام تنبيهه."""
        step = months_step(self.method.currentData()) or 1
        last = self.lines[-1] if self.lines else None
        if last is not None and last.get("cheque_date"):
            date = add_months(last["cheque_date"], step)
        else:
            date = self.first_cheque_date.value() or dt.date.today()
        try:
            amount = parse_amount(self.cheque_amount.text())
        except BusinessError:
            amount = (last or {}).get("amount")
        try:
            days = parse_days(self.alert_days.text())
        except BusinessError:
            days = 0
        bank = " ".join(self.bank_name.text().split()) or (last or {}).get("bank_name") or ""
        return {"cheque_no": "", "cheque_date": date, "amount": amount, "bank_name": bank, "alert_days": days,
                "status": STATUS_PENDING}

    def remove_line(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        row = self.lines_table.selected_index()
        if not 0 <= row < len(self.lines):
            messages.warn(self, "حذف الشيك", "اختر الشيك من الجدول أوّلًا.")
            return
        if not messages.ask_yes_no(self, "الحذف", f"هل تريد حذف الشيك رقم «{self.lines[row]['cheque_no']}»؟"):
            return
        del self.lines[row]
        self._after_lines_change()
        if self.lines:
            self.lines_table.select_index(min(row, len(self.lines) - 1))

    def _apply_cell(self, row: int, col: int, value: Any) -> None:
        """قيمة خانة في الجدول ← الشيك (والسطر الأخير ✚ يصير شيكًا إضافيًّا متى كُتب رقمه)."""
        if self._rendering_lines or self.mode not in ("new", "edit") or col not in EDITABLE_COLS \
                or not 0 <= row <= len(self.lines):
            return
        new = row == len(self.lines)
        if new and (col != NO_COL or not str(value or "").strip()):
            self._refresh_line_row(row)
            return
        line = self._new_line() if new else dict(self.lines[row])
        try:
            if col == NO_COL:
                text = " ".join(str(value or "").split())
                if not text:
                    raise BusinessError("رقم الشيك مطلوب.")
                line["cheque_no"] = text[:20]
            elif col == DATE_COL:
                if value is None:
                    raise BusinessError("تاريخ الشيك مطلوب.")
                line["cheque_date"] = value                       # والتنبيه يتحرّك بالأيّام نفسها
            elif col == AMOUNT_COL:
                line["amount"] = parse_amount(value)
            elif col == BANK_COL:
                text = " ".join(str(value or "").split())
                if not text:
                    raise BusinessError("اسم البنك مطلوب.")
                line["bank_name"] = text[:100]
            elif col == DAYS_COL:
                line["alert_days"] = parse_days(value)
            elif col == ALERT_COL:
                line["alert_days"] = days_from_alert(line["cheque_date"], value)
            elif col == STATUS_COL:
                if value not in CHEQUE_STATUSES:
                    return
                line["status"] = value
        except BusinessError as exc:
            messages.warn(self, "تعديل الشيك", str(exc))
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
        if col in (NO_COL, BANK_COL, AMOUNT_COL, DAYS_COL):
            editor = QLineEdit(parent)
            editor.setMaxLength({NO_COL: 20, BANK_COL: 100, AMOUNT_COL: 16, DAYS_COL: 4}[col])
            editor.setAlignment(RIGHT if col == BANK_COL else Qt.AlignCenter)
        elif col in (DATE_COL, ALERT_COL):
            editor = NullableDateEdit()
            editor.setParent(parent)
        elif col == STATUS_COL:
            editor = QComboBox(parent)
            editor.setLayoutDirection(Qt.RightToLeft)
            for code, name in CHEQUE_STATUSES.items():
                editor.addItem(name, code)
        else:
            return None
        editor.setStyleSheet(LINE_EDITOR_QSS)
        return editor

    def line_editor_load(self, editor: QWidget, row: int, col: int) -> bool:
        line = self._line_at(row) or {}
        if col in (NO_COL, BANK_COL):
            editor.setText(str(line.get(COL_KEYS[col]) or ""))
            editor.selectAll()
        elif col == AMOUNT_COL:
            amount = line.get("amount")
            editor.setText("" if amount in (None, "") else f"{Decimal(amount):.2f}")
            editor.selectAll()
        elif col == DAYS_COL:
            editor.setText(str(line.get("alert_days") or 0))
            editor.selectAll()
        elif col == DATE_COL:
            editor.set_value(line.get("cheque_date") or dt.date.today())
        elif col == ALERT_COL:
            editor.set_value(enrich_cheque(line)["alert_date"] if line else dt.date.today())
        elif col == STATUS_COL:
            index = editor.findData(line.get("status") or STATUS_PENDING)
            editor.setCurrentIndex(max(index, 0))
        else:
            return False
        return True

    def line_editor_commit(self, editor: QWidget, row: int, col: int) -> None:
        if col in (NO_COL, BANK_COL, AMOUNT_COL, DAYS_COL):
            value = editor.text()
        elif col in (DATE_COL, ALERT_COL):
            value = editor.value()
        elif col == STATUS_COL:
            value = editor.currentData()
        else:
            return
        self._apply_cell(row, col, value)

    def _line_row(self, index: int) -> dict[str, Any]:
        if index >= len(self.lines):
            return {"seq": "✚", "_new": True, "cheque_no": NEW_LINE_TEXT, "cheque_date": None, "amount": None,
                    "bank_name": "", "alert_days": None, "alert_date": None, "status_text": "", "alert_text": ""}
        return {**enrich_cheque(self.lines[index]), "seq": index + 1}

    def _edited(self) -> list[set[str]]:
        return edited_fields(self.lines, self._header()) if self.lines else []

    def _style_line_row(self, r: int, row: dict[str, Any], edited: set[str] | None = None) -> None:
        table = self.lines_table
        editing = self.mode in ("new", "edit")
        new = bool(row.get("_new"))
        edited = edited or set()
        for c in range(len(LINE_COLUMNS)):
            it = table.item(r, c)
            if it is None:
                continue
            it.setTextAlignment((Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter) if c == BANK_COL
                                else Qt.AlignCenter)
            editable = editing and (c == NO_COL if new else c in EDITABLE_COLS)
            it.setFlags((it.flags() | Qt.ItemIsEditable) if editable else (it.flags() & ~Qt.ItemIsEditable))
            it.setData(Qt.ForegroundRole, None)
            it.setData(Qt.BackgroundRole, None)
            it.setToolTip("")
            if new:
                it.setBackground(QColor("#FEF3C7" if c == 0 else "#FFFBEB"))
                it.setForeground(QColor("#B45309" if c == 0 else "#9CA3AF"))
            elif c == 0:
                it.setBackground(QColor(FIRST_COLUMN))
            elif COL_KEYS.get(c) in edited:
                it.setBackground(QColor(EDITED_BG))
                it.setForeground(QColor(EDITED_FG))
                it.setText(f"{it.text()} ✎")
                it.setToolTip("عُدِّل بعد التوزيع (يختلف عمّا يوزّعه «توزيع الشيكات»)")
        if new:
            table.item(r, NO_COL).setToolTip("اكتب رقم الشيك فيصير شيكًا إضافيًّا بعد آخر شيك")
            return
        colors = CHEQUE_COLORS.get(row.get("status"))
        status_item = table.item(r, STATUS_COL)
        if colors and status_item is not None:
            status_item.setForeground(QColor(colors[0]))
            status_item.setBackground(QColor(colors[1]))
            if row.get("status") == STATUS_COLLECTED:
                status_item.setText(f"✓ {status_item.text()}")
        colors = ALERT_COLORS.get(row.get("alert_status"))
        pill = table.item(r, PILL_COL)
        if colors and pill is not None:
            pill.setForeground(QColor(colors[0]))
            pill.setBackground(QColor(colors[1]))
        elif pill is not None:
            pill.setForeground(QColor("#4B5563"))

    def _render_lines(self) -> None:
        rows = [self._line_row(i) for i in range(len(self.lines))]
        if self.mode in ("new", "edit"):
            rows.append(self._line_row(len(self.lines)))
        edited = self._edited()
        table = self.lines_table
        self._rendering_lines = True
        blocked = table.blockSignals(True)
        try:
            table.set_rows(rows)
            for r, row in enumerate(rows):
                self._style_line_row(r, row, edited[r] if r < len(edited) else None)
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
        edited = self._edited()
        self._style_line_row(r, row, edited[r] if r < len(edited) else None)
        table.blockSignals(blocked)

    def _after_lines_change(self) -> None:
        self._render_lines()
        self._show_summary()

    # ---- الكروت -----------------------------------------------------------------
    def _show_summary(self) -> None:
        s = cheques_summary(self.lines, self.end_date.value())
        method = METHODS.get(self.method.currentData() or "", ("",))[0]
        try:
            per = money(parse_amount(self.cheque_amount.text()))
        except BusinessError:
            per = ""
        self.cheques_card.set(f"{s['count']} شيكًا · {money(s['total'])}" if s["count"] else "لا شيكات",
                              " · ".join(x for x in (method, f"{per} للشيك" if per else "", "للعرض فقط") if x))
        self.collected_card.set(str(s["collected"]), money(s["collected_total"]))
        self.remaining_card.set(str(s["remaining"]), money(s["remaining_total"]))
        first_late = s["first_late"]
        self.late_card.set(str(s["late"]), f"الشيك {first_late['cheque_no']} — {fmt_date(first_late['cheque_date'])}"
                           if first_late else "لا شيك متأخر")
        nxt = s["next"]
        if nxt:
            left = s["next_in"]
            self.next_card.set(fmt_date(nxt["cheque_date"]),
                               f"رقم {nxt['cheque_no']} · " + ("اليوم" if left == 0 else f"بعد {days_text(left)}"))
        else:
            self.next_card.set("—", "لا شيك قادم")
        try:
            active = self.service.active_count()
        except Exception:  # noqa: BLE001
            active = 0
        if s["end"]:
            left = s["end_in"]
            when = ("ينتهي اليوم" if left == 0 else f"باقٍ {days_text(left)}" if left > 0
                    else f"انتهى منذ {days_text(-left)}")
            self.end_card.set(fmt_date(s["end"]), f"{when} · العقود السارية: {active}")
        else:
            self.end_card.set("—", f"العقود السارية: {active}")
        editing = " · اكتب مباشرةً في الجدول (Enter للخانة التالية) · ✚ لشيك إضافي" if self.mode in ("new", "edit") else ""
        self.lines_hint.setText(f"{s['count']} شيكًا{editing}")

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def format_cell(self, key: str, value: Any, row: dict) -> str:
        return cell(key, value, row)

    def editable_widgets(self) -> list[QWidget]:
        return [self.lease_code, self.property_button, self.tenant_name, self.start_date, self.duration_years,
                self.end_date, self.method, self.cheque_amount, self.first_cheque_date, self.first_cheque_no,
                self.bank_name, self.alert_days, self.distribute_button]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_leases()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_leases()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get(int(record_id))

    def fill_form(self, record: dict) -> None:
        self._filling = True
        self.lease_code.setText(record.get("lease_code") or "")
        self._set_property({"id": record["property_id"], "property_code": record.get("property_code"),
                            "property_name": record.get("property_name"), "property_type": record.get("property_type"),
                            "address": record.get("property_address"), "customer_name": record.get("customer_name")})
        self.tenant_name.setText(record.get("tenant_name") or "")
        self.start_date.set_value(record.get("start_date"))
        self.duration_years.setText(str(record.get("duration_years") or ""))
        self.end_date.set_value(record.get("end_date"))
        self.method.setCurrentIndex(max(self.method.findData(record.get("collection_method")), 0))
        amount = record.get("cheque_amount")
        self.cheque_amount.setText("" if amount is None else f"{Decimal(amount):.2f}")
        self.first_cheque_date.set_value(record.get("first_cheque_date"))
        self.first_cheque_no.setText(record.get("first_cheque_no") or "")
        self.bank_name.setText(record.get("bank_name") or "")
        self.alert_days.setText(str(record.get("alert_days") or 0))
        self._filling = False
        self._set_code_warning("")
        self._last_header = self._header()
        try:
            self.lines = [{k: r[k] for k in ("cheque_no", "cheque_date", "amount", "bank_name", "alert_days", "status")}
                          for r in self.service.cheques(int(record["id"]))]
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل شيكات العقد", exc)
            self.lines = []
        self._update_distribution_info()
        self._render_lines()
        self._show_summary()

    def clear_form(self) -> None:
        self._filling = True
        for field in (self.lease_code, self.tenant_name, self.duration_years, self.cheque_amount,
                      self.first_cheque_no, self.bank_name):
            field.clear()
        for edit in (self.start_date, self.end_date, self.first_cheque_date):
            edit.set_value(None)
        self.method.setCurrentIndex(0)
        self.alert_days.setText("0")
        self._set_property(None)
        self._filling = False
        self._set_code_warning("")
        self._last_header = None
        self.lines = []
        self._update_distribution_info()
        self._render_lines()
        self._show_summary()

    def collect(self) -> dict:
        for edit in (self.start_date, self.end_date, self.first_cheque_date):
            edit.commit_typed()
        return {"lease_code": self.lease_code.text(), "property_id": self.property_id,
                "tenant_name": self.tenant_name.text(), "start_date": self.start_date.value(),
                "duration_years": self.duration_years.text(), "end_date": self.end_date.value(),
                **self._header(), "lines": [dict(l) for l in self.lines]}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        lines = payload.pop("lines")
        if record_id is None:
            saved = self.service.save(payload, lines)
        else:
            saved = self.service.save(payload, lines, int(record_id), expected_version=self.current_version)
        notify_reminders_changed()                      # الجرس يتحدّث فورًا (شيكات العقود مصدر له)
        return saved

    def delete_record(self, record_id: Any) -> None:
        self.service.delete(int(record_id), expected_version=self.current_version)
        notify_reminders_changed()

    def show_lease(self, lease_id: int) -> bool:
        """«↗ افتح العقد» من لوحة الجرس: يعرض العقد نفسه (إن لم تكن الشاشة في «جديد» أو «تعديل»)."""
        if self.mode in ("new", "edit"):
            return False
        if not self.load(int(lease_id)):
            return False
        self.table.select_id(int(lease_id))
        self._update_navigation()
        return True

    def save(self) -> None:
        """التحقّق كلّه قبل سؤال الحفظ (ومنه تكرار رقم العقد)."""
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
        super().set_mode(mode)
        self.lines_table.setEditTriggers(EDIT_TRIGGERS if editing else QAbstractItemView.NoEditTriggers)
        self.code_tag.setVisible(editing)
        self.end_tag.setVisible(editing)
        if mode == "new":
            self._filling = True
            try:
                self.lease_code.setText(self.service.next_code())
            except Exception:  # noqa: BLE001
                pass
            self.method.setCurrentIndex(max(self.method.findData("monthly"), 0))
            self.start_date.set_today()
            self.duration_years.setText("1")
            self._filling = False
            self._auto_end()
            self.first_cheque_date.set_value(self.start_date.value())
            self._update_distribution_info()
        self._render_lines()
        self._show_summary()
        if editing:
            self.property_button.setFocus() if self.property_id is None else self.tenant_name.setFocus()

    def update_extra_buttons(self) -> None:
        self.lookup_button.setEnabled(self.mode == "view")
        self._update_navigation()

    # ---- التحقّق الفوري ------------------------------------------------------------
    def _check_code(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            self._set_code_warning("")
            return
        try:
            taken = self.service.code_taken(self.lease_code.text(), None if self.mode == "new" else self.current_id)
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
        parts = [f"عقد إيجار {record.get('lease_code') or self.current_id}"]
        parts += [str(record[k]) for k in ("tenant_name", "property_code", "property_name")
                  if record.get(k) not in (None, "")]
        return " · ".join(parts)

    def delete(self) -> None:
        if self.current_id is None or not self.can("delete"):
            return
        index = self._position()
        record = self.current_record or {}
        if not messages.ask_yes_no(self, "الحذف", f"هل تريد حذف العقد «{record.get('lease_code', '')} — "
                                                 f"{record.get('tenant_name', '')}» وشيكاته ({len(self.lines)})؟"
                                                 + self.attachments_delete_note()):
            return
        try:
            self.delete_record(self.current_id)
        except Exception as exc:  # noqa: BLE001
            self.report_error("تعذّر الحذف", exc)
            return
        self.show_empty()
        self.refresh_list()
        self._show_summary()
        if self.table.rows:
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:
            self._go(0)


__all__ = ["LINE_COLUMNS", "RealtyLeasesScreen"]
