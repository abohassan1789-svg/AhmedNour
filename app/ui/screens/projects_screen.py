"""شاشة «المشاريع» — النموذج 1 من روح شاشة فاتورة المبيعات السعودية في المرجع، بتعديلات المستخدم (2026-12-01).

```
  🏙 المشاريع                                                   المستخدم · التاريخ · الوقت
  بيانات المشروع ووحداته
 [🔍][جديد][حفظ][تعديل][تحديث][حذف][إلغاء][طباعة][تصدير إكسل][خروج] ······ [الأول][السابق] 6 من 40 [التالي][الأخير]
 ────────────────────────────────────────────────────────────────────────────────────────
  📄 بيانات المشروع (شبكة 4 أعمدة بلا إطار)
  رقم · رقم المشروع* · اسم المشروع* · اسم العميل* [🔍]
  تاريخ البداية · تاريخ النهاية · المدّة (تلقائي) · نسبة التكلفة الإضافية
  القيمة الإجمالية · عنوان المشروع ─────────────────────────
 ┌ الكروت (340) ─────────────┐ ┌ وحدات المشروع ─────────────────────────────────┐
 │ مشاريع العميل │ وحدات المشروع │ │ م │ اسم الوحدة │ ملاحظات                         │
 │ دفع العميل على هذا المشروع │ │                                               │
 │ مشتريات المشروع │ تكاليف المقاولين│ │                                               │
 │ تكاليف العمّال │ كشف الحساب   │ │                                               │
 └──────────────────────────┘ └───────────────────────────────────────────────┘
 ┌ إضافة وحدة: اسم الوحدة · ملاحظات · [إضافة إلى المشروع] [سطر جديد] [حذف الوحدة] ┐
```

* الصورة المعتمدة: ``design_review/projects/model_1_revised.png`` (``gallery.html?m=1b``).
* **الوحدات ثلاثة أعمدة فقط** (م تلقائي، اسم الوحدة، ملاحظات) ولا إجماليات في الشاشة. وفي «جديد/تعديل»:
  الإضافة من بطاقة «إضافة وحدة»، و«سطر جديد» يضيف سطرًا فارغًا يُكتب فيه مباشرةً، والنقر المزدوج يعدّل الخلية،
  و«حذف الوحدة» يحذف المحدَّدة (ولا تُحذف وحدة عليها بنود). وتُحفظ الوحدات مع المشروع.
* **الكروت بدل حساب المشروع** (حسابات الأكسس — ``ProjectService.cards``) و«كشف الحساب» زرّ بشكل كارت.
* «بحث» أو **F1** نافذة واسعة (رقم المشروع، الاسم، العميل، القيمة). والتنقّل بترتيب الرقم، وتُفتح على أوّل مشروع.
* **دون مرفقات** (المرحلة 8-ب). والجدول الخفيّ ``self.table`` يحمل المشاريع بالترتيب (للتنقّل) ولا يظهر.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QColor, QTextDocument, QValidator
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.project_service import UNIT_REQUIRED, ProjectService, months_between
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen, export_rows_to_excel
from app.ui.common.data_table import DataTable, default_format
from app.ui.screens.suppliers_screen import TableDialog, fmt_date, fmt_money, wide_column

# ---- ألوان المرجع (فاتورة المبيعات السعودية — saudi_invoice_style.py) --------------------------
SI_GREEN, SI_GREEN_DARK = "#00843D", "#046A31"
SI_BLUE, SI_BLUE_DARK = "#2563EB", "#1D4ED8"
SI_RED, SI_RED_DARK = "#DC2626", "#B91C1C"
SI_GRAY, SI_GRAY_DARK = "#4B5563", "#374151"
SI_BORDER, SI_CARD_BORDER, SI_PAGE = "#D7DEE7", "#E5E7EB", "#F5F7FA"
SI_TEXT, SI_MUTED = "#111827", "#6B7280"
BTN_KINDS = {
    "green": (SI_GREEN, "#FFFFFF", SI_GREEN, SI_GREEN_DARK),
    "blue": (SI_BLUE, "#FFFFFF", SI_BLUE, SI_BLUE_DARK),
    "red": (SI_RED, "#FFFFFF", SI_RED, SI_RED_DARK),
    "white": ("#FFFFFF", "#374151", SI_BORDER, "#F3F4F6"),
    "gray": (SI_GRAY, "#FFFFFF", SI_GRAY, SI_GRAY_DARK),
}
NULL_DATE = QDate(1900, 1, 1)          # التاريخ الفارغ (يظهر خانةً فارغة)

LOOKUP_COLUMNS = [("project_no", "رقم المشروع"), ("project_name", "اسم المشروع"), ("customer_name", "العميل"),
                  ("total_amount", "القيمة الإجمالية")]
UNIT_COLUMNS = [("seq", "م"), ("unit_name", "اسم الوحدة"), ("notes", "ملاحظات")]
STATEMENT_COLUMNS = [("entry_date", "التاريخ"), ("text", "البيان"), ("debit", "مدين"), ("credit", "دائن"),
                     ("balance", "الرصيد")]
EXPORT_COLUMNS = [("id", "الرقم"), ("project_no", "رقم المشروع"), ("project_name", "اسم المشروع"),
                  ("customer_name", "العميل"), ("start_date", "تاريخ البداية"), ("end_date", "تاريخ النهاية"),
                  ("duration_months", "المدّة (بالأشهر)"), ("address", "عنوان المشروع"),
                  ("total_amount", "القيمة الإجمالية"), ("rate_text", "نسبة التكلفة الإضافية"),
                  ("units_count", "عدد الوحدات"), ("customer_projects", "مشاريع العميل"),
                  ("paid", "دفع العميل على المشروع"), ("purchases", "مشتريات المشروع"),
                  ("contractors", "تكاليف المقاولين"), ("workers", "تكاليف العمّال")]
MONEY_KEYS = {"total_amount", "debit", "credit", "balance", "paid", "purchases", "contractors", "workers"}
DATE_KEYS = {"entry_date", "start_date", "end_date"}
NUMBER_TAKEN = "⚠ هذا المشروع موجود من قبل"


def cell(key: str, value: Any, row: dict) -> str:
    if key in MONEY_KEYS:
        return "" if value is None else fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value)
    if key == "duration_months":
        return "" if value is None else f"{float(value):g}"
    return default_format(key, value, row)


def excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in MONEY_KEYS:
        return None if value is None else round(float(value), 2)
    if key in ("duration_months",):
        return None if value is None else float(value)
    if key in ("project_no", "units_count", "customer_projects", "id"):
        return value
    return cell(key, value, row)


def si_button_qss(kind: str) -> str:
    bg, fg, border, hover = BTN_KINDS[kind]
    return (f"QPushButton {{ background:{bg}; color:{fg}; border:1px solid {border}; border-radius:8px; "
            "padding:4px 12px; font-size:14px; font-weight:800; min-height:26px; }"
            f"QPushButton:hover {{ background:{hover}; }}"
            "QPushButton:disabled { background:#EAECEF; color:#AEB6C0; border-color:#EAECEF; }")


def shadow(widget: QWidget) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(14)
    effect.setColor(QColor(15, 23, 42, 22))
    effect.setOffset(0, 2)
    widget.setGraphicsEffect(effect)


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
TYPED_DATE_CHARS = set("0123456789/-.\\٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")


def parse_typed_date(text: str, today: dt.date | None = None) -> dt.date | None:
    """يفهم التاريخ المكتوب يدويًّا (طلب المستخدم 2026-12-07)، اليوم ثمّ الشهر ثمّ السنة:

    ``7/12/2026`` · ``07-12-26`` · ``7.12`` (السنة الحالية) · ``7`` (الشهر والسنة الحاليّان) · ``07122026`` ·
    ``071226`` · ``0712`` — والأرقام العربية مقبولة. يُعيد ``None`` إن لم يكن تاريخًا صحيحًا.
    """
    today = today or dt.date.today()
    raw = (text or "").strip().translate(_ARABIC_DIGITS)
    for sep in "-.\\":
        raw = raw.replace(sep, "/")
    if not raw:
        return None
    if "/" in raw:
        parts = [part for part in raw.split("/") if part]
        if not parts or len(parts) > 3 or not all(part.isdigit() for part in parts):
            return None
    elif raw.isdigit() and len(raw) in (1, 2, 4, 6, 8):
        parts = [raw[:2], raw[2:4], raw[4:]] if len(raw) > 2 else [raw]
        parts = [part for part in parts if part]
    else:
        return None
    day = int(parts[0])
    month = int(parts[1]) if len(parts) > 1 else today.month
    year = int(parts[2]) if len(parts) > 2 else today.year
    if len(parts) > 2 and len(parts[2]) <= 2:
        year += 2000                                        # 26 ← 2026
    try:
        value = dt.date(year, month, day)
    except ValueError:
        return None
    return value if value > NULL_DATE.toPython() else None


class NullableDateEdit(QDateEdit):
    """تاريخ يقبل الفراغ (كحقول التاريخ في الأكسس): أدنى تاريخ يظهر خانةً فارغة، وDelete/Backspace تفرّغه.

    **الكتابة اليدوية** (طلب المستخدم 2026-12-07) مع الاختيار من التقويم: الأرقام والفواصل تُكتب كنصّ حرّ
    (``7/12/2026`` أو ``07122026`` أو ``7/12`` …، انظر :func:`parse_typed_date`)، ويُعتمد التاريخ عند Enter أو Tab أو
    مغادرة الخانة أو قراءة :meth:`value`؛ وEsc تلغي الكتابة، والنصّ غير الصحيح يُعيد التاريخ السابق.
    """

    def __init__(self, today: bool = False) -> None:
        super().__init__()
        self._typed: str | None = None                       # النصّ المكتوب يدويًّا ولم يُعتمد بعد
        # الاتجاه من اليسار قبل صيغة العرض: في الاتجاه من اليمين يعكس Qt ترتيب الأقسام (سنة/شهر/يوم).
        self.setLayoutDirection(Qt.LeftToRight)
        self.setCalendarPopup(True)
        self.setDisplayFormat("dd/MM/yyyy")
        self.setMinimumDate(NULL_DATE)
        self.setSpecialValueText(" ")
        self.setDate(NULL_DATE)
        self.lineEdit().setAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
        self.setToolTip("اكتب التاريخ (يوم/شهر/سنة) أو اختره من القائمة")
        if today:
            self.set_today()

    # ---- الكتابة اليدوية ---------------------------------------------------------------------
    def is_typing(self) -> bool:
        return self._typed is not None

    def _show_typed(self) -> None:
        self.lineEdit().setText(self._typed or "")
        self.lineEdit().setCursorPosition(len(self._typed or ""))

    def commit_typed(self) -> bool:
        """يعتمد النصّ المكتوب: تاريخ صحيح ← يُضبط؛ وغير ذلك ← يعود التاريخ السابق. يُعيد نجاح الاعتماد."""
        if self._typed is None:
            return True
        typed, self._typed = self._typed, None
        value = parse_typed_date(typed) if typed.strip() else None
        if value is None and typed.strip():
            current = self.date()
            self.setDate(current)                             # يُعيد عرض التاريخ السابق
            self.lineEdit().setText(self.textFromDateTime(self.dateTime()) if current != NULL_DATE else " ")
            return False
        self.set_value(value)
        if value is None:
            self.lineEdit().setText(" ")
        return True

    def cancel_typed(self) -> None:
        if self._typed is not None:
            self._typed = None
            current = self.date()
            self.lineEdit().setText(self.textFromDateTime(self.dateTime()) if current != NULL_DATE else " ")

    def validate(self, text: str, pos: int):  # noqa: ANN201 - Qt
        if self._typed is not None:                       # أثناء الكتابة لا يفسّر Qt النصّ ولا يعيد كتابته
            return QValidator.Intermediate, text, pos
        return super().validate(text, pos)

    def keyPressEvent(self, event) -> None:  # noqa: ANN001 - Qt
        key, text = event.key(), event.text()
        if self.isReadOnly() or not self.isEnabled():
            super().keyPressEvent(event)
            return
        if self._typed is None and key in (Qt.Key_Delete, Qt.Key_Backspace) \
                and self.lineEdit().selectedText() == self.text():
            self.setDate(NULL_DATE)
            return
        if text and text in TYPED_DATE_CHARS and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self._typed = (self._typed or "") + text
            self._show_typed()
            return
        if self._typed is not None:
            if key == Qt.Key_Backspace:
                self._typed = self._typed[:-1]
                self._show_typed()
                return
            if key == Qt.Key_Escape:
                self.cancel_typed()
                return
            self.commit_typed()
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: ANN001 - Qt
        self.commit_typed()
        super().focusOutEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: ANN001 - Qt
        self.commit_typed()                                   # قبل فتح التقويم
        super().mousePressEvent(event)

    # ---- القيمة ------------------------------------------------------------------------------
    def value(self) -> dt.date | None:
        self.commit_typed()                                   # ما كُتب ولم يُعتمد بعد (زرّ بلا تركيز مثلًا)
        return None if self.date() == NULL_DATE else self.date().toPython()

    def set_value(self, value: Any) -> None:
        self._typed = None
        if value is None:
            self.setDate(NULL_DATE)
        else:
            value = value.date() if isinstance(value, dt.datetime) else value
            self.setDate(QDate(value.year, value.month, value.day))

    def set_today(self) -> None:
        """التاريخ الافتراضي في البرنامج كلّه = اليوم (طلب المستخدم 2026-12-07)."""
        self.set_value(dt.date.today())


class InfoCard(QFrame):
    """كارت: أيقونة وعنوان، والقيمة كبيرة، وسطر توضيح صغير."""

    def __init__(self, icon: str, title: str, color: str = SI_TEXT, tint: str = "#E8F5EC") -> None:
        super().__init__()
        self.setObjectName("infoCard")
        self.setStyleSheet(f"QFrame#infoCard {{ background:#FFFFFF; border:1px solid {SI_CARD_BORDER}; "
                           "border-radius:12px; } QLabel { background:transparent; }")
        shadow(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(6)
        badge = QLabel(icon)
        badge.setFixedSize(26, 26)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(f"background:{tint}; border-radius:7px; font-size:13px;")
        self.title = QLabel(title)
        self.title.setStyleSheet(f"color:{SI_GRAY}; font-size:13px; font-weight:800;")
        head.addWidget(badge)
        head.addWidget(self.title, 1)
        layout.addLayout(head)
        self.value = QLabel("0")
        self.value.setStyleSheet(f"color:{color}; font-size:22px; font-weight:900;")
        self.sub = QLabel("")
        self.sub.setStyleSheet("color:#9CA3AF; font-size:11px; font-weight:700;")
        for label in (self.value, self.sub):
            label.setAlignment(RIGHT)
            layout.addWidget(label)

    def set(self, value: str, sub: str = "") -> None:
        self.value.setText(value)
        self.sub.setText(sub)


class ProjectsScreen(BaseScreen):
    MODULE = "proj"
    TARGET = "projects"
    ATTACH_ENTITY = "biz.projects"           # المرفقات (المرحلة 8-ب)
    TITLE = "المشاريع"
    ICON = "🏙"
    FORM_TITLE = "بيانات المشروع"
    COLUMNS = LOOKUP_COLUMNS
    EXIT_LAST = True

    def __init__(self, service: ProjectService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or ProjectService()
        self.units: list[dict[str, Any]] = []
        self.card_values: dict[str, Any] = {}
        self._kept_duration: Any = None
        self._filling = False
        super().__init__(parent)
        self.setMinimumSize(1150, 700)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(1000)
        self._tick()
        if self.table.rows:                      # كما في الأكسس: تُفتح الشاشة على أوّل مشروع
            self.load(self.table.rows[0]["id"])

    # ---- البناء ------------------------------------------------------------
    def _build_ui(self) -> None:
        self.setObjectName("projectsPage")
        self.setStyleSheet(f"QWidget#projectsPage {{ background:{SI_PAGE}; }}")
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
        bottom.addWidget(self._build_cards())                 # من اليمين: الكروت ثم الوحدات
        bottom.addWidget(self._build_units_card(), 1)
        root.addLayout(bottom, 1)
        root.addWidget(self._build_quick_entry())
        # قائمة الشاشة الأساسية (خانة البحث والجدول) لا تظهر: تحمل المشاريع بالترتيب للتنقّل فقط.
        self.list_box = self._build_list_box()
        self.list_box.setParent(self)
        self.list_box.hide()

    def _build_header(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        icon = QLabel(self.ICON)
        icon.setStyleSheet("font-size:22px;")
        title = QLabel(self.TITLE)
        title.setStyleSheet("color:#1F2D3D; font-size:24px; font-weight:800;")
        title_row.addWidget(icon)
        title_row.addWidget(title)
        title_row.addStretch(1)
        subtitle = QLabel("بيانات المشروع ووحداته")
        subtitle.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
        title_box.addLayout(title_row)
        title_box.addWidget(subtitle)
        layout.addLayout(title_box)
        layout.addStretch(1)
        meta = QVBoxLayout()
        meta.setSpacing(0)
        self.user_meta = QLabel(f"👤 المستخدم: {SESSION.username or ''}")
        self.date_meta = QLabel(f"📅 {dt.date.today():%d/%m/%Y}")
        self.time_meta = QLabel("")
        for label in (self.user_meta, self.date_meta, self.time_meta):
            label.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:700;")
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter | Qt.AlignAbsolute)
            label.setMinimumWidth(170)
            meta.addWidget(label)
        layout.addLayout(meta)
        return layout

    def _tick(self) -> None:
        now = dt.datetime.now()
        self.time_meta.setText(f"🕘 {now:%I:%M:%S} {'ص' if now.hour < 12 else 'م'}")

    def _build_toolbar(self) -> QFrame:
        bar = super()._build_toolbar()
        bar.setStyleSheet("QFrame#toolbar { background:transparent; border:none; }")
        layout: QHBoxLayout = bar.layout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        self.lookup_button = QPushButton("🔍")
        self.lookup_button.setFixedSize(38, 36)
        self.lookup_button.setCursor(Qt.PointingHandCursor)
        self.lookup_button.setToolTip("بحث عن مشروع (F1)")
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
        # ترتيب المرجع وألوانه: بحث · جديد · حفظ · تعديل · تحديث · حذف · إلغاء · طباعة · تصدير · خروج.
        while layout.count():
            layout.takeAt(0)
        kinds = [(self.new_button, "green", "➕ جديد"), (self.save_button, "green", "💾 حفظ"),
                 (self.edit_button, "blue", "✎ تعديل"), (self.refresh_button, "blue", "⟳ تحديث"),
                 (self.delete_button, "red", "🗑 حذف"), (self.cancel_button, "white", "✕ إلغاء"),
                 (self.print_button, "gray", "🖨 طباعة"), (self.export_button, "gray", "📊 تصدير إكسل"),
                 (self.exit_button, "gray", "⇥ خروج")]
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
        self.mode_badge.hide()                   # لا شارة وضع في الصورة المعتمدة (الحالة تظهر بتفعيل الأزرار)
        return bar

    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.print_button = self._button("طباعة", "print", self.print_project)
        self.print_button.setVisible(self.has_action("print"))

    def _nav_button(self, text: str, slot) -> QPushButton:
        button = QPushButton(text)
        button.setFixedHeight(36)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(
            f"QPushButton {{ background:#FFFFFF; color:{SI_GREEN}; border:1px solid #BFE6CF; border-radius:8px; "
            "font-weight:900; padding:4px 10px; } QPushButton:hover { background:#ECFDF3; }"
            "QPushButton:disabled { color:#CBD5E1; border-color:#E2E8F0; }")
        button.clicked.connect(slot)
        return button

    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(f"color:{SI_GREEN}; font-size:16px; font-weight:800; background:transparent;")
        return label

    def _build_form_section(self) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(self._section_title("📄 بيانات المشروع"))
        head.addStretch(1)
        self.number_warning = QLabel("")
        self.number_warning.setStyleSheet(f"color:{SI_RED}; font-weight:900;")
        self.number_warning.hide()
        head.addWidget(self.number_warning)
        box.addLayout(head)
        self.build_form(None)
        box.addLayout(self.form_grid)
        return box

    def build_form(self, _box) -> None:  # noqa: ANN001 - الشبكة بلا إطار (المرجع)
        grid = QGridLayout()
        grid.setContentsMargins(4, 0, 4, 2)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.form_grid = grid
        field_css = (f"QLineEdit, QComboBox, QDateEdit {{ border:1px solid {SI_BORDER}; border-radius:6px; "
                     "background:#FFFFFF; padding:2px 8px; min-height:26px; font-weight:700; }"
                     f"QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border:1px solid {SI_GREEN}; }}"
                     "QLineEdit:read-only { background:#F4F6F9; }"
                     "QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled { background:#FFFFFF; "
                     f"color:{SI_TEXT}; }}")
        self.number = QLineEdit()
        self.number.setReadOnly(True)
        self.number.setFocusPolicy(Qt.NoFocus)
        self.project_no = QLineEdit()
        self.project_no.setMaxLength(9)
        self.project_no.textChanged.connect(self._check_number)
        self.project_name = QLineEdit()
        self.project_name.setMaxLength(100)
        self.customer = QComboBox()
        self.customer.setLayoutDirection(Qt.RightToLeft)
        self.customer.currentIndexChanged.connect(self._on_customer_changed)
        self.customer_lookup = QPushButton("🔍")
        self.customer_lookup.setFixedSize(30, 30)
        self.customer_lookup.setCursor(Qt.PointingHandCursor)
        self.customer_lookup.setToolTip("بحث عن عميل")
        self.customer_lookup.setStyleSheet(
            f"QPushButton {{ background:{SI_GREEN}; color:#FFFFFF; border:none; border-radius:6px; }}"
            f"QPushButton:hover {{ background:{SI_GREEN_DARK}; }}"
            "QPushButton:disabled { background:#EAECEF; }")
        self.customer_lookup.clicked.connect(self.open_customer_lookup)
        self.start_date = NullableDateEdit()
        self.end_date = NullableDateEdit()
        for edit in (self.start_date, self.end_date):
            edit.dateChanged.connect(self._update_duration)
        self.duration = QLineEdit()
        self.duration.setReadOnly(True)
        self.duration.setFocusPolicy(Qt.NoFocus)
        self.duration.setPlaceholderText("تلقائي من التاريخين")
        self.duration.setStyleSheet("QLineEdit { background:#EEF6F1; }")
        self.rate = QLineEdit()
        self.rate.setMaxLength(12)
        self.total_amount = QLineEdit()
        self.total_amount.setMaxLength(20)
        self.address = QLineEdit()
        self.address.setMaxLength(180)
        for widget in (self.number, self.project_no, self.project_name, self.customer, self.start_date,
                       self.end_date, self.duration, self.rate, self.total_amount, self.address):
            widget.setStyleSheet(widget.styleSheet() + field_css)
        for edit in (self.number, self.project_no, self.project_name, self.duration, self.rate,
                     self.total_amount, self.address):
            edit.setAlignment(RIGHT)

        def label(text: str, required: bool = False) -> QLabel:
            widget = QLabel(f"<span style='color:{SI_RED}'>*</span> {text}" if required else text)
            widget.setAlignment(RIGHT)
            widget.setStyleSheet(f"color:{SI_TEXT}; font-weight:800; background:transparent;")
            return widget

        customer_cell = QWidget()
        customer_layout = QHBoxLayout(customer_cell)
        customer_layout.setContentsMargins(0, 0, 0, 0)
        customer_layout.setSpacing(4)
        customer_layout.addWidget(self.customer, 1)
        customer_layout.addWidget(self.customer_lookup)
        rows = [[(label("رقم"), self.number), (label("رقم المشروع", True), self.project_no),
                 (label("اسم المشروع", True), self.project_name), (label("اسم العميل", True), customer_cell)],
                [(label("تاريخ البداية"), self.start_date), (label("تاريخ النهاية"), self.end_date),
                 (label("المدّة (بالأشهر)"), self.duration), (label("نسبة التكلفة الإضافية"), self.rate)]]
        for r, pairs in enumerate(rows):
            for c, (lbl, field) in enumerate(pairs):
                grid.addWidget(lbl, r, c * 2)
                grid.addWidget(field, r, c * 2 + 1)
        grid.addWidget(label("القيمة الإجمالية"), 2, 0)
        grid.addWidget(self.total_amount, 2, 1)
        grid.addWidget(label("عنوان المشروع"), 2, 2)
        grid.addWidget(self.address, 2, 3, 1, 5)
        for c in (1, 3, 5, 7):
            grid.setColumnStretch(c, 1)
        self._load_customers()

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
        holder.setFixedWidth(340)
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.customer_projects_card = InfoCard("🏙", "مشاريع العميل")
        self.units_card = InfoCard("🏢", "وحدات المشروع", tint="#ECFEFF")
        self.paid_card = InfoCard("💵", "دفع العميل على هذا المشروع", SI_BLUE, "#EFF6FF")
        self.purchases_card = InfoCard("🛒", "مشتريات المشروع", tint="#FFF7ED")
        self.contractors_card = InfoCard("👷", "تكاليف المقاولين", tint="#F5F3FF")
        self.workers_card = InfoCard("🧑‍🔧", "تكاليف العمّال")
        self.statement_button = QPushButton("📄  كشف الحساب")
        self.statement_button.setCursor(Qt.PointingHandCursor)
        self.statement_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.statement_button.setStyleSheet(
            f"QPushButton {{ background:#E8F5EC; color:{SI_GREEN}; border:1px solid #BFE6CF; border-radius:12px; "
            "font-size:17px; font-weight:900; } QPushButton:hover { background:#D9F0E2; }"
            "QPushButton:disabled { background:#F3F4F6; color:#CBD5E1; border-color:#E5E7EB; }")
        self.statement_button.clicked.connect(self.show_statement)
        grid.addWidget(self.customer_projects_card, 0, 0)
        grid.addWidget(self.units_card, 0, 1)
        grid.addWidget(self.paid_card, 1, 0, 1, 2)
        grid.addWidget(self.purchases_card, 2, 0)
        grid.addWidget(self.contractors_card, 2, 1)
        grid.addWidget(self.workers_card, 3, 0)
        grid.addWidget(self.statement_button, 3, 1)
        for r in range(4):
            grid.setRowStretch(r, 1)
        return holder

    def _build_units_card(self) -> QFrame:
        frame, layout = self._card_frame()
        head = QHBoxLayout()
        head.addWidget(self._section_title("☰ وحدات المشروع"))
        head.addStretch(1)
        self.units_count_label = QLabel("")
        self.units_count_label.setStyleSheet(f"color:{SI_MUTED}; font-size:12px; font-weight:800;")
        head.addWidget(self.units_count_label)
        layout.addLayout(head)
        self.units_table = DataTable(UNIT_COLUMNS, formatter=cell)
        self.units_table.setStyleSheet(
            f"QHeaderView::section {{ background:{SI_GREEN}; color:#FFFFFF; font-weight:800; padding:8px 4px; "
            "border:none; }")
        self.units_table.verticalHeader().setDefaultSectionSize(32)
        header = self.units_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.units_table.setColumnWidth(0, 60)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        self.units_table.itemChanged.connect(self._on_unit_edited)
        layout.addWidget(self.units_table, 1)
        return frame

    def _build_quick_entry(self) -> QFrame:
        frame, layout = self._card_frame()
        layout.setContentsMargins(14, 8, 14, 10)
        layout.addWidget(self._section_title("⊕ إضافة وحدة"))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.unit_name_input = QLineEdit()
        self.unit_name_input.setMaxLength(180)
        self.unit_name_input.setPlaceholderText("اكتب اسم الوحدة…")
        self.unit_notes_input = QLineEdit()
        self.unit_notes_input.setMaxLength(150)
        for edit in (self.unit_name_input, self.unit_notes_input):
            edit.setAlignment(RIGHT)
        self.unit_name_input.returnPressed.connect(self.add_unit)
        self.unit_notes_input.returnPressed.connect(self.add_unit)
        name_label = QLabel("اسم الوحدة")
        notes_label = QLabel("ملاحظات")
        for lbl in (name_label, notes_label):
            lbl.setStyleSheet(f"color:{SI_TEXT}; font-weight:800;")
        self.add_unit_button = QPushButton("➕ إضافة إلى المشروع")
        self.add_unit_button.setStyleSheet(si_button_qss("green"))
        self.add_unit_button.clicked.connect(self.add_unit)
        self.new_line_button = QPushButton("✎ سطر جديد")
        self.new_line_button.setStyleSheet(si_button_qss("white"))
        self.new_line_button.setToolTip("إضافة سطر فارغ في جدول الوحدات تكتب فيه مباشرةً")
        self.new_line_button.clicked.connect(self.new_unit_line)
        self.remove_unit_button = QPushButton("🗑 حذف الوحدة")
        self.remove_unit_button.setStyleSheet(si_button_qss("white").replace("color:#374151", f"color:{SI_RED}"))
        self.remove_unit_button.clicked.connect(self.remove_unit)
        for button in (self.add_unit_button, self.new_line_button, self.remove_unit_button):
            button.setFixedHeight(36)
            button.setCursor(Qt.PointingHandCursor)
        row.addWidget(name_label)
        row.addWidget(self.unit_name_input, 3)
        row.addWidget(notes_label)
        row.addWidget(self.unit_notes_input, 4)
        row.addWidget(self.add_unit_button)
        row.addWidget(self.new_line_button)
        row.addWidget(self.remove_unit_button)
        layout.addLayout(row)
        return frame

    # ---- العملاء --------------------------------------------------------------
    def _load_customers(self) -> None:
        selected = self.customer.currentData()
        self.customer.blockSignals(True)
        self.customer.clear()
        self.customer.addItem("— اختر —", None)
        try:
            for row in self.service.customers():
                self.customer.addItem(row["customer_name"] or f"عميل رقم {row['id']}", row["id"])
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل العملاء", exc)
        self._select_customer(selected)
        self.customer.blockSignals(False)

    def _select_customer(self, customer_id: Any) -> None:
        index = self.customer.findData(customer_id) if customer_id else 0
        if index < 0 and customer_id:                     # عميل غير موجود (منقول من الأكسس)
            self.customer.addItem(f"عميل رقم {customer_id} (غير موجود)", customer_id)
            index = self.customer.count() - 1
        self.customer.setCurrentIndex(max(index, 0))

    def _on_customer_changed(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            return
        try:
            count = self.service.customer_projects(self.customer.currentData())
        except Exception:  # noqa: BLE001
            return
        self.customer_projects_card.set(str(count), "مشاريع العميل المختار")

    def open_customer_lookup(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        from app.ui.dialogs.lookup_dialog import LookupDialog

        rows = [{"id": self.customer.itemData(i), "customer_name": self.customer.itemText(i)}
                for i in range(1, self.customer.count())]
        dialog = LookupDialog("العملاء", [("id", "رقم العميل"), ("customer_name", "اسم العميل")], rows,
                              default_format, self)
        dialog.resize(760, 560)
        wide_column(dialog.table, 1)
        self.customer_dialog = dialog
        if dialog.exec() and dialog.selected_id is not None:
            self._select_customer(dialog.selected_id)

    # ---- الوحدات ----------------------------------------------------------------
    def _render_units(self) -> None:
        rows = [{**u, "seq": i + 1} for i, u in enumerate(self.units)]
        self.units_table.blockSignals(True)
        self.units_table.set_rows(rows)
        for r in range(self.units_table.rowCount()):
            item = self.units_table.item(r, 0)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            for c in (1, 2):
                self.units_table.item(r, c).setTextAlignment(Qt.AlignRight | Qt.AlignAbsolute | Qt.AlignVCenter)
        header = self.units_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.units_table.setColumnWidth(0, 60)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        self.units_table.blockSignals(False)
        count = len(self.units)
        self.units_count_label.setText("لا وحدات" if count == 0 else "وحدة واحدة" if count == 1
                                       else f"{count} وحدات")
        self.units_card.set(str(count), "وحدات هذا المشروع")

    def _on_unit_edited(self, item: QTableWidgetItem) -> None:
        if self.mode not in ("new", "edit") or item.column() == 0:
            return
        key = UNIT_COLUMNS[item.column()][0]
        if 0 <= item.row() < len(self.units):
            self.units[item.row()][key] = item.text().strip()

    def _unit_exists(self, name: str, skip: int | None = None) -> bool:
        target = name.strip().lower()
        return any((u.get("unit_name") or "").strip().lower() == target
                   for i, u in enumerate(self.units) if i != skip)

    def add_unit(self) -> None:
        """«إضافة إلى المشروع»: الوحدة من بطاقة «إضافة وحدة» إلى جدول الوحدات (تُحفظ مع المشروع)."""
        if self.mode not in ("new", "edit"):
            return
        name = self.unit_name_input.text().strip()
        if not name:
            messages.warn(self, "إضافة وحدة", UNIT_REQUIRED)
            self.unit_name_input.setFocus()
            return
        if self._unit_exists(name):
            messages.warn(self, "إضافة وحدة", f"الوحدة «{name}» موجودة في المشروع.")
            return
        self.units.append({"id": None, "unit_name": name, "notes": self.unit_notes_input.text().strip()})
        self._render_units()
        self.units_table.select_index(len(self.units) - 1)
        self.unit_name_input.clear()
        self.unit_notes_input.clear()
        self.unit_name_input.setFocus()

    def new_unit_line(self) -> None:
        """«سطر جديد»: سطر فارغ في الجدول يُكتب فيه اسم الوحدة مباشرةً (كما في المرجع)."""
        if self.mode not in ("new", "edit"):
            return
        self.units.append({"id": None, "unit_name": "", "notes": ""})
        self._render_units()
        row = len(self.units) - 1
        self.units_table.select_index(row)
        self.units_table.editItem(self.units_table.item(row, 1))

    def remove_unit(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        row = self.units_table.selected_index()
        if not 0 <= row < len(self.units):
            messages.warn(self, "حذف الوحدة", "اختر الوحدة من الجدول أوّلًا.")
            return
        unit = self.units[row]
        name = unit.get("unit_name") or ""
        if unit.get("id"):
            try:
                usage = self.service.unit_usage(unit["id"])
            except Exception as exc:  # noqa: BLE001
                messages.show_error(self, "حذف الوحدة", exc)
                return
            if usage:
                messages.warn(self, "حذف الوحدة", f"لا يمكن حذف الوحدة «{name}» لأنّ {usage}.")
                return
        if not messages.ask_yes_no(self, "حذف الوحدة", f"هل تريد حذف الوحدة «{name}»؟"):
            return
        del self.units[row]
        self._render_units()

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.project_no, self.project_name, self.customer, self.customer_lookup, self.start_date,
                self.end_date, self.rate, self.total_amount, self.address, self.unit_name_input,
                self.unit_notes_input, self.add_unit_button, self.new_line_button, self.remove_unit_button]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_projects()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_projects()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_project(int(record_id))

    def fill_form(self, record: dict) -> None:
        self._filling = True
        self.number.setText(str(record.get("id") or ""))
        self.project_no.setText(str(record.get("project_no") or ""))
        self.project_name.setText(record.get("project_name") or "")
        self._select_customer(record.get("customer_id"))
        self.start_date.set_value(record.get("start_date"))
        self.end_date.set_value(record.get("end_date"))
        self._kept_duration = record.get("duration_months")
        self.duration.setText(cell("duration_months", self._kept_duration, record))
        self.rate.setText(record.get("rate_text") or "")
        self.total_amount.setText(fmt_money(record.get("total_amount") or 0))
        self.address.setText(record.get("address") or "")
        self._filling = False
        self._set_number_warning("")
        try:
            self.units = [dict(u) for u in self.service.units(int(record["id"]))]
            cards = self.service.cards(int(record["id"]))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل وحدات المشروع", exc)
            self.units, cards = [], {}
        self._render_units()
        self.show_cards(cards)

    def clear_form(self) -> None:
        self._filling = True
        for field in (self.number, self.project_no, self.project_name, self.duration, self.rate, self.total_amount,
                      self.address, self.unit_name_input, self.unit_notes_input):
            field.clear()
        self.customer.setCurrentIndex(0)
        self.start_date.set_value(None)
        self.end_date.set_value(None)
        self._kept_duration = None
        self._filling = False
        self._set_number_warning("")
        self.units = []
        self._render_units()
        self.show_cards({})

    def collect(self) -> dict:
        return {"project_no": self.project_no.text(), "project_name": self.project_name.text(),
                "customer_id": self.customer.currentData(), "start_date": self.start_date.value(),
                "end_date": self.end_date.value(), "address": self.address.text(),
                "total_amount": self.total_amount.text(), "extra_cost_rate": self.rate.text(),
                "units": [dict(u) for u in self.units]}

    def save_record(self, payload: dict, record_id: Any) -> Any:
        units = payload.pop("units")
        if record_id is None:
            return self.service.save_project(payload, units)
        return self.service.save_project(payload, units, int(record_id), expected_version=self.current_version)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_project(int(record_id), expected_version=self.current_version)

    def set_mode(self, mode: str) -> None:
        editing = mode in ("new", "edit")
        if editing and self.mode not in ("new", "edit"):
            self._load_customers()                         # قد يُضاف عميل من شاشة العملاء
        super().set_mode(mode)
        self.units_table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed
            if editing else QAbstractItemView.NoEditTriggers)
        self.number.setPlaceholderText("تلقائي" if mode == "new" else "")
        self.total_amount.setPlaceholderText("0.00" if editing else "")
        self.rate.setPlaceholderText("نسبة مئوية، مثلًا 10" if editing else "")
        if mode == "new" and self.start_date.value() is None:
            self.start_date.set_today()                    # «تاريخ البداية» افتراضيًّا اليوم؛ والنهاية تبقى فارغة
        if mode == "new" and not self.project_no.text():
            try:
                self.project_no.setText(str(self.service.next_number()))    # أكبر رقم + 1 (كما في الأكسس)
            except Exception:  # noqa: BLE001
                pass
        if editing:
            self.project_name.setFocus()

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        has_record = self.current_id is not None
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and has_record and self.can("print"))
        self.statement_button.setEnabled(idle and has_record)
        self._update_navigation()

    # ---- الحسابات الفورية -------------------------------------------------------
    def _update_duration(self) -> None:
        """المدّة = DateDiff("m") من التاريخين؛ وإن لم يكتملا تبقى المدّة المحفوظة."""
        if self._filling:
            return
        months = months_between(self.start_date.value(), self.end_date.value())
        value = months if months is not None else self._kept_duration
        self.duration.setText("" if value is None else f"{float(value):g}")

    def _check_number(self) -> None:
        if self._filling or self.mode not in ("new", "edit"):
            self._set_number_warning("")
            return
        try:
            taken = self.service.number_taken(self.project_no.text(), self.current_id)
        except Exception:  # noqa: BLE001 — التحقّق الفوري لا يوقف الكتابة (والحفظ يتحقّق مرّة أخرى)
            taken = False
        self._set_number_warning(NUMBER_TAKEN if taken else "")

    def _set_number_warning(self, text: str) -> None:
        self.number_warning.setText(text)
        self.number_warning.setVisible(bool(text))

    # ---- الكروت وكشف الحساب -----------------------------------------------------
    def show_cards(self, cards: dict[str, Any]) -> None:
        self.card_values = cards or {}
        c = self.card_values
        customer = self.customer.currentText() if self.customer.currentData() else ""
        self.customer_projects_card.set(str(c.get("customer_projects", 0)),
                                        f"مشاريع «{customer}»" if customer else "")
        self.paid_card.set(fmt_money(c.get("paid", 0)), f"{c.get('payments_count', 0)} دفعة")
        self.purchases_card.set(fmt_money(c.get("purchases", 0)),
                                f"{c.get('purchase_lines', 0)} بندًا في {c.get('purchase_invoices', 0)} فاتورة")
        self.contractors_card.set(fmt_money(c.get("contractors", 0)),
                                  f"{c.get('contractor_lines', 0)} بندًا في {c.get('contractor_invoices', 0)} فاتورة")
        self.workers_card.set(fmt_money(c.get("workers", 0)),
                              f"{c.get('worker_lines', 0)} بندًا في {c.get('worker_entries', 0)} حركة")

    def show_statement(self) -> None:
        """كشف حساب المشروع: القيمة + الأعمال الإضافية − المدفوعات (UnionCus للمشروع) برصيد تراكمي."""
        if self.current_id is None:
            return
        try:
            rows = self.service.statement(int(self.current_id))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "كشف الحساب", exc)
            return
        debit = sum(r["debit"] for r in rows)
        credit = sum(r["credit"] for r in rows)
        footer = (f"عدد الحركات: {len(rows)}   ·   مدين (القيمة والإضافي): {fmt_money(debit)}   ·   "
                  f"دائن (مدفوعات): {fmt_money(credit)}   ·   الرصيد: {fmt_money(debit - credit)}")
        record = self.current_record or {}
        title = f"كشف حساب المشروع — {record.get('project_full_name') or record.get('project_name') or ''}"
        self.statement_dialog = TableDialog(title, STATEMENT_COLUMNS, rows, footer, self, size=(1150, 650))
        self.statement_dialog.table.formatter = cell
        self.statement_dialog.table.set_rows(rows)
        wide_column(self.statement_dialog.table, 1)
        self.statement_dialog.exec()

    # ---- التنقّل -----------------------------------------------------------------
    def _position(self) -> int:
        ids = [r.get("id") for r in self.table.rows]
        return ids.index(self.current_id) if self.current_id in ids else -1

    def _update_navigation(self) -> None:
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
        if hasattr(self, "first_button"):
            self._update_navigation()

    def delete(self) -> None:
        index = self._position()
        super().delete()
        if self.current_id is None and self.table.rows:          # بعد الحذف: المشروع التالي (أو الأخير)
            self._go(min(max(index, 0), len(self.table.rows) - 1))

    def cancel(self) -> None:
        super().cancel()
        if self.current_id is None and self.table.rows:          # إلغاء «جديد» ← أوّل مشروع
            self._go(0)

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
        dialog.search.setPlaceholderText("🔍 ابحث برقم المشروع أو اسمه أو العميل أو القيمة…")
        dialog.resize(1180, 680)                            # واسعة ومريحة (كما اعتمد المستخدم في الموردين)
        wide_column(dialog.table, 1)
        dialog.search.textChanged.connect(lambda _t: wide_column(dialog.table, 1))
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
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "المشاريع.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        try:
            rows = self.service.overview()
            export_rows_to_excel(path, self.TITLE, EXPORT_COLUMNS, rows, excel_cell)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(rows)} مشروعًا.")
        return True

    def print_html(self) -> str:
        """صفحة الطباعة: بيانات المشروع، ووحداته، وكروته."""
        record = self.current_record or {}
        project_id = int(record["id"])
        units = self.service.units(project_id)
        c = self.service.cards(project_id)
        esc = lambda v: html.escape(str(v if v is not None else ""))  # noqa: E731
        fields = [("رقم المشروع", record.get("project_no")), ("اسم المشروع", record.get("project_name")),
                  ("اسم العميل", record.get("customer_name")), ("تاريخ البداية", fmt_date(record.get("start_date"))),
                  ("تاريخ النهاية", fmt_date(record.get("end_date"))),
                  ("المدّة (بالأشهر)", cell("duration_months", record.get("duration_months"), record)),
                  ("نسبة التكلفة الإضافية", record.get("rate_text")),
                  ("القيمة الإجمالية", fmt_money(record.get("total_amount") or 0)),
                  ("عنوان المشروع", record.get("address"))]
        info_rows = "".join(f"<tr><th>{t}</th><td>{esc(v)}</td></tr>" for t, v in fields)
        unit_rows = "".join(f"<tr><td>{i + 1}</td><td>{esc(u['unit_name'])}</td><td>{esc(u['notes'])}</td></tr>"
                            for i, u in enumerate(units))
        table = '<table border="1" cellspacing="0" cellpadding="4" width="100%">'
        return f"""
        <html dir="rtl"><body style="font-family:'Segoe UI'; font-weight:bold;">
        <h2 style="color:{SI_GREEN}">بيانات المشروع</h2>
        {table}{info_rows}</table>
        <h3 style="color:{SI_GREEN}">وحدات المشروع ({len(units)})</h3>
        {table}<tr><th>م</th><th>اسم الوحدة</th><th>ملاحظات</th></tr>{unit_rows}</table>
        <h3 style="color:{SI_GREEN}">بيانات عن المشروع</h3>
        {table}
          <tr><th>مشاريع العميل</th><th>دفع العميل على المشروع</th><th>مشتريات المشروع</th>
              <th>تكاليف المقاولين</th><th>تكاليف العمّال</th></tr>
          <tr><td>{c['customer_projects']}</td><td>{fmt_money(c['paid'])} ({c['payments_count']} دفعة)</td>
              <td>{fmt_money(c['purchases'])}</td><td>{fmt_money(c['contractors'])}</td>
              <td>{fmt_money(c['workers'])}</td></tr></table>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M} — المستخدم: {esc(SESSION.username)}</p>
        </body></html>"""

    def print_project(self) -> None:
        if self.current_id is None or not self.can("print"):
            return
        from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter

        try:
            document = QTextDocument()
            document.setHtml(self.print_html())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "طباعة", exc)
            return
        printer = QPrinter(QPrinter.HighResolution)
        preview = QPrintPreviewDialog(printer, self)
        preview.setWindowTitle("معاينة الطباعة — المشاريع")
        preview.paintRequested.connect(document.print_)
        preview.resize(1000, 760)
        preview.exec()
