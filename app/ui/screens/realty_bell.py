"""«جرس الإشعارات» في الواجهة الرئيسية — المرحلة 11، الخطوة 11-5 (الصورتان المعتمدتان 2026-12-08:
``design_review/realty_bell/mockup.png`` و``pdf_mockup.png``).

* :class:`BellWidget` — الجرس 🔔 في الشريط العلوي بجانب بيانات المستخدم، وعليه **رقم أحمر** = ما دخل فترة التنبيه أو
  تأخّر (متأخر + مستحقّ اليوم + نبّه الآن) ولم يُعلَّم «تمّ»؛ ويصير رماديًّا بلا رقم إن كان صفرًا. يتحدّث تلقائيًّا كلّ
  5 دقائق، **وفورًا** بعد أيّ حفظ أو حذف في الإشعارات (``REALTY_EVENTS``).
* :class:`BellPanel` — لوحة الإشعارات تنسدل من الجرس: المصدر · البحث بين تاريخين **بتاريخ التنبيه** · «المتبقي على
  الاستحقاق» (N يومًا فأقلّ) · التصفية بالحالة · الإشعارات (المهمّ بطاقات، و«قريبًا» للعلم) ولكلّ إشعار «↗ افتح العقار»
  و«✓ تمّ» · وأزرار «إرسال واتساب» و«إرسال إيميل» و«معاينة PDF» لما في القائمة · و«ما عُلِّم تمّ».
* :class:`BellToast` — تنبيه صغير مرّة واحدة بعد الدخول إن كان هناك ما يحتاج الانتباه.
* :func:`build_document` — ملف PDF بتصميم طباعة التقارير المعتمد («مثل السابق» — قرار المستخدم).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services import realty_bell_service as rb
from app.services.errors import BusinessError
from app.services.realty_property_service import STATUS_ALERT, STATUS_LATE, STATUS_LATER, STATUS_SOON, STATUS_TODAY
from app.ui.common import messages
from app.ui.common.realty_events import REALTY_EVENTS, notify_reminders_changed
from app.ui.common.report_print import PrintCard, PrintColumn, ReportDocument, preview_pdf, write_pdf
from app.ui.screens.projects_screen import NullableDateEdit

PANEL_WIDTH = 960                     # نافذة منبثقة في وسط الواجهة (طلب المستخدم 2026-12-08: مساحة أكبر)
PANEL_MAX_HEIGHT = 820
PANEL_MARGIN = 24
TOAST_MS = 12_000
GREEN, GREEN_DARK = "#137A38", "#0F6B30"
STATUS_COLORS = {  # (الحدّ الجانبي، خلفية الشارة، لون الشارة، حدّ الشارة)
    STATUS_LATE: ("#DC2626", "#FEF2F2", "#B91C1C", "#FECACA"),
    STATUS_TODAY: ("#EA580C", "#FFF1E6", "#C2410C", "#FDBA74"),
    STATUS_ALERT: ("#F59E0B", "#FFF7ED", "#B45309", "#FED7AA"),
    STATUS_SOON: ("#2563EB", "#EFF6FF", "#1D4ED8", "#BFDBFE"),
    STATUS_LATER: ("#9CA3AF", "#F3F4F6", "#4B5563", "#E5E7EB"),
}
STATUS_ICONS = {STATUS_LATE: "⛔", STATUS_TODAY: "📌", STATUS_ALERT: "⏰", STATUS_SOON: "🗓", STATUS_LATER: "⌛"}
PRINT_COLORS = {STATUS_LATE: "#DC2626", STATUS_TODAY: "#EA580C", STATUS_ALERT: "#D97706", STATUS_SOON: "#2563EB"}

ServiceFactory = Callable[[], rb.RealtyBellService]

_BELL_QSS = """
QPushButton#bellBtn { background:#F3F4F6; border:2px solid #D1D5DB; border-radius:12px; font-size:22px; }
QPushButton#bellBtn:hover { background:#E5E7EB; }
QPushButton#bellBtn[hot="true"] { background:#FFF7ED; border-color:#F59E0B; }
QPushButton#bellBtn[hot="true"]:hover { background:#FFEDD5; }
QLabel#bellBadge { background:#DC2626; color:#FFFFFF; border:2px solid #FFFFFF; border-radius:12px;
    font-size:13px; font-weight:900; padding:0 5px; }
"""

_PANEL_QSS = f"""
QFrame#bellPanel {{ background:#FFFFFF; border:1px solid #D7DEE7; border-radius:12px; }}
QLabel {{ font-weight:800; color:#111827; background:transparent; }}
QFrame#bellHead {{ background:{GREEN}; border-top-left-radius:11px; border-top-right-radius:11px; }}
QFrame#bellHead QLabel#bellTitle {{ color:#FFFFFF; font-size:18px; font-weight:900; }}
QLabel#bellCount {{ color:#FFFFFF; background:#DC2626; border-radius:9px; padding:1px 9px; font-size:13px; font-weight:900; }}
QPushButton#bellHeadBtn {{ background:rgba(255,255,255,0.16); color:#FFFFFF; border:none; border-radius:7px;
    font-size:15px; font-weight:900; min-width:30px; max-width:30px; min-height:30px; max-height:30px; }}
QPushButton#bellHeadBtn:hover {{ background:rgba(255,255,255,0.30); }}
QPushButton#bellRefresh {{ background:#FFFFFF; color:{GREEN_DARK}; border:none; border-radius:7px; padding:0 12px;
    font-size:14px; font-weight:900; min-height:30px; max-height:30px; }}
QPushButton#bellRefresh:hover {{ background:#ECFDF3; }}
QLabel#bellLbl {{ font-size:13px; color:#374151; }}
QLabel#chipOn {{ background:#ECFDF3; border:1px solid #86D3A4; color:{GREEN_DARK}; border-radius:13px; padding:3px 10px; font-size:12.5px; }}
QLabel#chipOff {{ background:#F9FAFB; border:1px dashed #D1D5DB; color:#9CA3AF; border-radius:13px; padding:3px 10px; font-size:12.5px; }}
QFrame#bellSearch {{ background:#F0FAF4; border-top:1px solid #DDEFE3; border-bottom:1px solid #DDEFE3; }}
QPushButton#bellChoice {{ background:#FFFFFF; border:1px solid #CBD5E1; border-radius:6px; padding:3px 6px; font-size:12.5px;
    font-weight:800; color:#111827; min-height:20px; }}
QPushButton#bellChoice:hover {{ background:#E8F5EC; }}
QPushButton#bellChoice:checked {{ background:{GREEN}; color:#FFFFFF; border-color:{GREEN}; }}
QPushButton#bellGo {{ background:{GREEN}; color:#FFFFFF; border:none; border-radius:6px; padding:4px 11px; font-size:13px; font-weight:900; }}
QPushButton#bellGo:hover {{ background:{GREEN_DARK}; }}
QPushButton#bellClear {{ background:#FFFFFF; color:#4B5563; border:1px solid #D1D5DB; border-radius:6px; padding:4px 9px; font-size:13px; font-weight:800; }}
QLineEdit#bellDays {{ border:1px solid #CBD5E1; border-radius:6px; padding:2px 4px; font-size:12.5px; font-weight:800; background:#FFFFFF; }}
QScrollArea#bellScroll, QWidget#bellList {{ background:#F8FAFC; border:none; }}
QFrame#bellCard {{ background:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; }}
QFrame#bellSmall {{ background:#FFFFFF; border:1px dashed #BFDBFE; border-radius:7px; }}
QLabel#bellDesc {{ font-size:14.5px; font-weight:900; }}
QLabel#bellMeta {{ font-size:12.5px; color:#4B5563; }}
QLabel#bellCode {{ background:#EEF2FF; color:#4338CA; border:1px solid #C7D2FE; border-radius:4px; padding:0 5px; font-size:11.5px; }}
QLabel#bellLeft {{ background:#ECFDF3; color:{GREEN}; border:1px solid #B7E4C7; border-radius:4px; padding:0 6px; font-size:11.5px; }}
QLabel#bellLeftLate {{ background:#FEF2F2; color:#B91C1C; border:1px solid #FECACA; border-radius:4px; padding:0 6px; font-size:11.5px; }}
QLabel#bellAlertDate {{ color:#B45309; font-size:12.5px; }}
QLabel#bellSection {{ color:#1D4ED8; font-size:13px; }}
QLabel#bellEmpty {{ color:#6B7280; font-size:14px; padding:24px 6px; }}
QPushButton#bellAct {{ background:#FFFFFF; color:{GREEN}; border:1px solid #BFE6CF; border-radius:5px; padding:2px 8px; font-size:12px; font-weight:800; }}
QPushButton#bellAct:hover {{ background:#E8F5EC; }}
QPushButton#bellDone {{ background:#FFFFFF; color:#374151; border:1px solid #D1D5DB; border-radius:5px; padding:2px 8px; font-size:12px; font-weight:800; }}
QPushButton#bellDone:hover {{ background:#F3F4F6; }}
QPushButton#bellAct:disabled, QPushButton#bellDone:disabled {{ color:#AEB6C0; border-color:#E5E7EB; }}
QFrame#bellSend {{ background:#FFFFFF; border-top:1px solid #E5E7EB; }}
QPushButton#sendWa, QPushButton#sendEm, QPushButton#sendPv {{ border-radius:7px; padding:7px 12px; font-size:14px; font-weight:900; }}
QPushButton#sendWa {{ background:#25A244; color:#FFFFFF; border:none; }}
QPushButton#sendWa:hover {{ background:#1E8A39; }}
QPushButton#sendEm {{ background:#2563EB; color:#FFFFFF; border:none; }}
QPushButton#sendEm:hover {{ background:#1D4ED8; }}
QPushButton#sendPv {{ background:#FFFFFF; color:#374151; border:1px solid #D1D5DB; }}
QPushButton#sendPv:hover {{ background:#F3F4F6; }}
QPushButton#sendWa:disabled, QPushButton#sendEm:disabled, QPushButton#sendPv:disabled {{ background:#EAECEF; color:#AEB6C0; border:none; }}
QLabel#bellInfo {{ font-size:11.5px; color:#6B7280; }}
QLabel#bellFoot {{ font-size:11.5px; color:#6B7280; }}
QPushButton#bellDismissed {{ background:#F0FAF4; color:{GREEN}; border:1px solid #BFE6CF; border-radius:6px; padding:2px 8px; font-size:12px; font-weight:800; }}
QPushButton#bellDismissed:checked {{ background:{GREEN}; color:#FFFFFF; }}
"""

_TOAST_QSS = """
QFrame#bellToast { background:#FFFFFF; border:1px solid #F59E0B; border-right:6px solid #F59E0B; border-radius:10px; }
QFrame#bellToast QLabel { font-size:14px; font-weight:800; color:#111827; background:transparent; }
QPushButton#toastShow { background:#137A38; color:#FFFFFF; border:none; border-radius:6px; padding:4px 12px; font-size:13px; font-weight:900; }
QPushButton#toastClose { background:transparent; color:#9CA3AF; border:none; font-size:15px; font-weight:900; }
"""


def _restyle(widget: QWidget, name: str, value: Any) -> None:
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _label(text: str, name: str = "bellLbl") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName(name)
    return lbl


def _button(text: str, name: str, slot: Callable | None = None, tip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setObjectName(name)
    btn.setCursor(Qt.PointingHandCursor)
    if tip:
        btn.setToolTip(tip)
    if slot is not None:
        btn.clicked.connect(lambda _c=False: slot())
    return btn


SOURCE_ICONS = {"property": "🏘", "lease": "📝", "manual": "📌"}


def fmt(value: dt.date | None) -> str:
    return f"{value:%d/%m/%Y}" if value else ""


# ---- ملف PDF (تصميم طباعة التقارير المعتمد) --------------------------------------------
def build_document(rows: list[dict[str, Any]], f: rb.BellFilter, user: str = "") -> ReportDocument:
    counts = rb.status_counts(rows)
    properties = len({r.get("property_id") for r in rows if r.get("property_id")})
    cards = [PrintCard("إجمالي الإشعارات", str(counts["all"]), f"في {properties} من العقارات", GREEN),
             PrintCard("⛔ متأخر", str(counts[STATUS_LATE]), "فات تاريخ استحقاقه", PRINT_COLORS[STATUS_LATE]),
             PrintCard("📌 مستحقّ اليوم", str(counts[STATUS_TODAY]), fmt(dt.date.today()), PRINT_COLORS[STATUS_TODAY]),
             PrintCard("⏰ نبّه الآن", str(counts[STATUS_ALERT]), "دخل فترة التنبيه", PRINT_COLORS[STATUS_ALERT]),
             PrintCard("🗓 قريبًا", str(counts[STATUS_SOON] + counts[STATUS_LATER]),
                       f"تنبيهها خلال {rb.SOON_DAYS} يومًا" if not counts[STATUS_LATER] else "قريبًا ولم يحِن",
                       PRINT_COLORS[STATUS_SOON])]
    columns = [PrintColumn("م"), PrintColumn("كود العقار"), PrintColumn("اسم العقار", "right"),
               PrintColumn("نوع العقار"), PrintColumn("بيان الإشعار", "right"), PrintColumn("تاريخ التنبيه"),
               PrintColumn("تاريخ الاستحقاق"), PrintColumn("المتبقي"), PrintColumn("الحالة")]
    lines = [[str(n), str(r.get("property_code") or ""), str(r.get("property_name") or ""),
              str(r.get("property_type") or ""), str(r.get("description") or ""), fmt(r.get("alert_date")),
              fmt(r.get("due_date")), "‏" + r["left_text"], r["status_name"]]   # ‏: «4 أيام» لا تنقلب
             for n, r in enumerate(rows, 1)]
    return ReportDocument(title="إشعارات العقارات", subtitle="تنبيهات «تكويد العقارات» وشيكات «عقود الإيجار» و«التذكيرات والإشعارات»",
                          filter_text=f.describe(),
                          cards=cards, columns=columns, rows=lines, user=user)


def send_pdf_path() -> Path:
    """ملف الإرسال يُحفظ في مجلّد البرنامج (``RealtyAlerts``) باسم فيه التاريخ والوقت — طلب المستخدم 2026-12-08."""
    return rb.pdf_folder() / rb.pdf_file_name()


class TodayDateEdit(NullableDateEdit):
    """خانة تاريخ البحث: **فتح قائمتها وهي فارغة يجيب تاريخ اليوم** (طلب المستخدم 2026-12-08)، والكتابة اليدوية كما هي."""

    def mousePressEvent(self, event) -> None:  # noqa: ANN001 - Qt
        self.commit_typed()
        if self.value() is None and self.isEnabled():
            self.set_today()
        super().mousePressEvent(event)


# ---- الجرس ---------------------------------------------------------------------------------
class BellWidget(QWidget):
    """الجرس في الشريط العلوي: زرّ 🔔 ورقم أحمر، وتحديثه (كلّ 5 دقائق + فورًا بعد أيّ حفظ)."""

    clicked = Signal()
    count_changed = Signal(int)

    def __init__(self, service_factory: ServiceFactory | None = None, parent: QWidget | None = None,
                 interval_ms: int = rb.REFRESH_MINUTES * 60_000) -> None:
        super().__init__(parent)
        self._factory = service_factory or rb.RealtyBellService
        self._service: rb.RealtyBellService | None = None
        self.count = 0
        self.error = ""
        self.setObjectName("bellBox")
        self.setFixedSize(58, 54)
        self.setStyleSheet(_BELL_QSS)
        self.button = QPushButton("🔔", self)
        self.button.setObjectName("bellBtn")
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setGeometry(8, 6, 46, 46)
        self.button.clicked.connect(lambda _c=False: self.clicked.emit())
        self.badge = QLabel("", self)
        self.badge.setObjectName("bellBadge")
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.hide()
        self.timer = QTimer(self, interval=interval_ms)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        REALTY_EVENTS.reminders_changed.connect(self.refresh)
        self._show(0)

    @property
    def service(self) -> rb.RealtyBellService:
        if self._service is None:
            self._service = self._factory()
        return self._service

    def refresh(self) -> int:
        try:
            count = self.service.count()
            self.error = ""
        except Exception as exc:  # noqa: BLE001 — الجرس لا يوقف البرنامج أبدًا
            self.error = str(exc) or exc.__class__.__name__
            count = self.count
        self._show(count)
        return count

    def _show(self, count: int) -> None:
        changed = count != self.count
        self.count = count
        _restyle(self.button, "hot", count > 0)
        if count > 0:
            self.badge.setText(str(count) if count < 100 else "99+")
            self.badge.adjustSize()
            width = max(24, self.badge.sizeHint().width())
            self.badge.setGeometry(0, 0, width, 24)
            self.badge.show()
            self.badge.raise_()
            tip = f"جرس الإشعارات — {count} تحتاج انتباهك"
        else:
            self.badge.hide()
            tip = "جرس الإشعارات — لا شيء يحتاج انتباهك الآن"
        if self.error:
            tip += f"\n(تعذّر التحديث: {self.error})"
        self.button.setToolTip(tip)
        if changed:
            self.count_changed.emit(count)


# ---- لوحة الإشعارات --------------------------------------------------------------------------
class BellPanel(QFrame):
    """اللوحة تنسدل من الجرس (فوق محتوى الواجهة الرئيسية)، وتُغلق بـ ✕ أو Esc أو بالنقر خارجها."""

    def __init__(self, service_factory: ServiceFactory, open_property: Callable[[int], None] | None = None,
                 send_whatsapp: Callable[[str, str, Path], None] | None = None,
                 parent: QWidget | None = None, open_lease: Callable[[int], None] | None = None,
                 open_reminder: Callable[[int], None] | None = None) -> None:
        super().__init__(parent)
        self._factory = service_factory
        self._service: rb.RealtyBellService | None = None
        self.open_property = open_property
        self.open_lease = open_lease                     # «↗ افتح العقد» لشيكات العقود (11-3)
        self.open_reminder = open_reminder               # «↗ افتح التذكير» للتذكيرات اليدوية (11-4)
        self.send_whatsapp_handler = send_whatsapp
        self.filter = rb.BellFilter()
        self.data: dict[str, Any] = {"rows": [], "counts": rb.status_counts([]), "bell": 0, "dismissed": 0}
        self.rows: list[dict[str, Any]] = []
        self.anchor: QWidget | None = None
        self.shade: QWidget | None = None
        self.setObjectName("bellPanel")
        self.setStyleSheet(_PANEL_QSS)
        self.setLayoutDirection(Qt.RightToLeft)
        effect = QGraphicsDropShadowEffect(self)
        effect.setBlurRadius(30)
        effect.setOffset(0, 10)
        effect.setColor(QColor(15, 23, 42, 70))
        self.setGraphicsEffect(effect)
        self._build()
        self.hide()
        REALTY_EVENTS.reminders_changed.connect(self._changed_elsewhere)

    @property
    def service(self) -> rb.RealtyBellService:
        if self._service is None:
            self._service = self._factory()
        return self._service

    # ---- البناء ----------------------------------------------------------------------
    def _build(self) -> None:
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self._build_head())
        box.addWidget(self._row_sources())
        box.addWidget(self._row_search())
        box.addWidget(self._row_days())
        box.addWidget(self._row_status())
        self.scroll = QScrollArea()
        self.scroll.setObjectName("bellScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_host.setObjectName("bellList")
        self.list_box = QVBoxLayout(self.list_host)
        self.list_box.setContentsMargins(12, 8, 12, 8)
        self.list_box.setSpacing(6)
        self.scroll.setWidget(self.list_host)
        box.addWidget(self.scroll, 1)
        box.addWidget(self._row_send())
        box.addWidget(self._row_footer())

    def _build_head(self) -> QFrame:
        head = QFrame()
        head.setObjectName("bellHead")
        line = QHBoxLayout(head)
        line.setContentsMargins(12, 8, 12, 8)
        line.setSpacing(8)
        title = _label("🔔 الإشعارات", "bellTitle")
        line.addWidget(title)
        self.count_label = _label("", "bellCount")
        line.addWidget(self.count_label)
        line.addStretch(1)
        # «⟳ تحديث» بنصّه (طلب المستخدم 2026-12-09): القائمة والرقم الأحمر معًا
        self.refresh_button = _button("⟳ تحديث", "bellRefresh", self.refresh_now,
                                      "تحديث القائمة والرقم الأحمر الآن (ويتحدّث وحده كلّ 5 دقائق وبعد أيّ حفظ)")
        line.addWidget(self.refresh_button)
        line.addWidget(_button("✕", "bellHeadBtn", self.close_panel, "إغلاق (Esc)"))
        return head

    @staticmethod
    def _row(name: str = "") -> tuple[QFrame, QHBoxLayout]:
        frame = QFrame()
        if name:
            frame.setObjectName(name)
        line = QHBoxLayout(frame)
        line.setContentsMargins(12, 5, 12, 5)
        line.setSpacing(6)
        return frame, line

    def _row_sources(self) -> QFrame:
        frame, line = self._row()
        line.addWidget(_label("المصدر:"))
        self.source_chips: dict[str, QLabel] = {}
        for code, name, active in rb.SOURCES:
            icon = SOURCE_ICONS.get(code, "")
            chip = _label(f"{icon} {name}" if active else f"{name} (لاحقًا)", "chipOn" if active else "chipOff")
            self.source_chips[code] = chip
            line.addWidget(chip)
        line.addStretch(1)
        return frame

    def _row_search(self) -> QFrame:
        frame, line = self._row("bellSearch")
        line.addWidget(_label("🔍 تاريخ التنبيه من"))
        self.from_edit = TodayDateEdit()
        self.from_edit.setFixedWidth(130)
        line.addWidget(self.from_edit)
        line.addWidget(_label("إلى"))
        self.to_edit = TodayDateEdit()
        self.to_edit.setFixedWidth(130)
        line.addWidget(self.to_edit)
        self.search_button = _button("بحث", "bellGo", self.search,
                                     "كلّ إشعار تقع فترته (من تاريخ تنبيهه إلى استحقاقه) بين التاريخين")
        line.addWidget(self.search_button)
        self.clear_button = _button("✕ مسح", "bellClear", self.clear_search, "مسح البحث (الكلّ)")
        line.addWidget(self.clear_button)
        line.addStretch(1)
        for edit in (self.from_edit, self.to_edit):
            edit.lineEdit().returnPressed.connect(self.search)
            # اختيار تاريخ من القائمة يُطبّق البحث فورًا (وبالكتابة: Enter أو «بحث»)
            edit.calendarWidget().clicked.connect(lambda _d: QTimer.singleShot(0, self.search))
            edit.calendarWidget().activated.connect(lambda _d: QTimer.singleShot(0, self.search))
        return frame

    def _row_days(self) -> QFrame:
        frame, line = self._row("bellSearch")
        frame.setStyleSheet("QFrame#bellSearch { border-top:none; }")
        days_title = _label("⏳ خلال:")
        days_title.setToolTip("من اليوم إلى N يومًا: ما بلغ تاريخ تنبيهه أو يبلغه خلالها ولم يفت استحقاقه "
                              "(والكلّ افتراضيًّا)")
        days_title.setMinimumWidth(days_title.sizeHint().width())        # لا يُقصّ
        line.setSpacing(4)
        line.addWidget(days_title)
        self.days_group = QButtonGroup(self)
        self.days_group.setExclusive(True)
        self.days_buttons: dict[int | None, QPushButton] = {}
        for text, days in rb.DAYS_CHOICES:
            btn = _button(text, "bellChoice", tip="الكلّ" if days is None else
                          ("ما بلغ تاريخ تنبيهه اليوم ولم يفت استحقاقه" if days == 0
                           else f"ما بلغ تاريخ تنبيهه أو يبلغه خلال {text} ولم يفت استحقاقه"))
            btn.setCheckable(True)
            btn.clicked.connect(lambda _c=False, d=days: self.set_days(d))
            self.days_group.addButton(btn)
            self.days_buttons[days] = btn
            line.addWidget(btn)
        line.addWidget(_label("أو"))
        self.days_edit = QLineEdit()
        self.days_edit.setObjectName("bellDays")
        self.days_edit.setPlaceholderText("…")
        self.days_edit.setFixedWidth(44)
        self.days_edit.setMaxLength(4)
        self.days_edit.setAlignment(Qt.AlignCenter)
        self.days_edit.setToolTip("اكتب عدد الأيّام ثمّ Enter (N يومًا فأقلّ)")
        self.days_edit.returnPressed.connect(self._typed_days)
        line.addWidget(self.days_edit)
        line.addWidget(_label("يوم"))
        line.addStretch(1)
        self.days_buttons[None].setChecked(True)
        return frame

    def _row_status(self) -> QFrame:
        frame, line = self._row()
        line.addWidget(_label("الحالة:"))
        self.status_group = QButtonGroup(self)
        self.status_group.setExclusive(True)
        self.status_buttons: dict[str | None, QPushButton] = {}
        for code in (None, STATUS_LATE, STATUS_TODAY, STATUS_ALERT, STATUS_SOON, STATUS_LATER):
            btn = _button("", "bellChoice")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _c=False, s=code: self.set_status(s))
            self.status_group.addButton(btn)
            self.status_buttons[code] = btn
            line.addWidget(btn)
        line.addStretch(1)
        self.status_buttons[None].setChecked(True)
        return frame

    def _row_send(self) -> QFrame:
        frame, line = self._row("bellSend")
        line.setContentsMargins(12, 8, 12, 6)
        self.wa_button = _button("🟢 إرسال واتساب", "sendWa", self.send_whatsapp,
                                 "يُرسَل ما في القائمة الآن ملفَّ PDF إلى رقم الواتساب في «إعدادات العقارات»")
        self.em_button = _button("📧 إرسال إيميل", "sendEm", self.send_email,
                                 "يُرسَل ما في القائمة الآن ملفَّ PDF إلى الإيميل في «إعدادات العقارات»")
        self.pv_button = _button("📄 معاينة PDF", "sendPv", self.preview, "معاينة ملف PDF قبل الإرسال")
        for btn in (self.wa_button, self.em_button, self.pv_button):
            line.addWidget(btn)
        line.addStretch(1)
        self.info_label = _label("", "bellInfo")
        line.addWidget(self.info_label)
        return frame

    def _row_footer(self) -> QFrame:
        frame, line = self._row("bellSend")
        frame.setStyleSheet("QFrame#bellSend { border-top:none; }")
        line.setContentsMargins(12, 0, 12, 8)
        self.target_label = _label("", "bellFoot")
        line.addWidget(self.target_label)
        line.addStretch(1)
        self.updated_label = _label("", "bellFoot")
        line.addWidget(self.updated_label)
        self.dismissed_button = _button("", "bellDismissed", self.toggle_dismissed,
                                        "عرض ما عُلِّم «تمّ» (وإرجاعه إلى الجرس)")
        self.dismissed_button.setCheckable(True)
        line.addWidget(self.dismissed_button)
        return frame

    # ---- الفتح والإغلاق --------------------------------------------------------------
    def open_centered(self, anchor: QWidget | None = None) -> None:
        """تُفتح **في وسط الواجهة كنافذة منبثقة** فوق ستارة معتمة — من الجرس أو من قسم العقارات (طلب المستخدم)."""
        self.anchor = anchor
        # كلّ فتح يبدأ من «الكلّ» (طلب المستخدم 2026-12-09): بحثٌ قديم من فتحٍ سابق كان يُخفي الإشعار الجديد فيبدو
        # أنّ الجرس لا يتحدّث إلا بعد إغلاق البرنامج وفتحه.
        self._reset_search()
        self.reload()
        if self.shade is None and self.parentWidget() is not None:
            self.shade = QWidget(self.parentWidget())
            self.shade.setObjectName("bellShade")
            self.shade.setStyleSheet("QWidget#bellShade { background:rgba(15,23,42,0.38); }")
            self.shade.setAttribute(Qt.WA_StyledBackground, True)
        self.place()
        if self.shade is not None:
            self.shade.show()
            self.shade.raise_()
        self.show()
        self.raise_()
        QApplication.instance().installEventFilter(self)

    open_below = open_centered               # الاسم القديم

    def place(self) -> None:
        host = self.parentWidget()
        if host is None:
            return
        if self.shade is not None:
            self.shade.setGeometry(host.rect())
        width = max(560, min(PANEL_WIDTH, host.width() - 2 * PANEL_MARGIN))
        height = max(420, min(PANEL_MAX_HEIGHT, host.height() - 2 * PANEL_MARGIN))
        self.setFixedSize(width, height)
        self.move((host.width() - width) // 2, (host.height() - height) // 2)

    def close_panel(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self.hide()
        if self.shade is not None:
            self.shade.hide()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        if not self.isVisible():
            return False
        etype = event.type()
        if etype == QEvent.KeyPress and event.key() == Qt.Key_Escape and isinstance(obj, QWidget) \
                and obj.window() is self.window():
            self.close_panel()
            return True
        if etype == QEvent.MouseButtonPress and isinstance(obj, QWidget) and obj.window() is self.window():
            pos = QCursor.pos()
            if not self.rect().contains(self.mapFromGlobal(pos)):     # النقر على الستارة خارج النافذة يُغلقها
                self.close_panel()
        return False

    # ---- التحميل ---------------------------------------------------------------------
    def refresh_now(self) -> None:
        """«⟳ تحديث» (طلب المستخدم 2026-12-09): القائمة بالبحث الحاليّ، والرقم الأحمر على الجرس معًا."""
        self.reload()
        if isinstance(self.anchor, BellWidget):
            self.anchor.refresh()

    def _changed_elsewhere(self) -> None:
        if self.isVisible():
            self.reload()

    def reload(self) -> bool:
        try:
            self.data = self.service.load(self.filter)
        except BusinessError as exc:
            messages.show_error(self, "جرس الإشعارات", exc)
            return False
        except Exception as exc:  # noqa: BLE001
            self.data = {"rows": [], "counts": rb.status_counts([]), "bell": 0, "dismissed": 0, "error": str(exc)}
        self.rows = list(self.data["rows"])
        self._render()
        return True

    def _render(self) -> None:
        counts, bell = self.data["counts"], self.data["bell"]
        self.count_label.setText(f"{bell} تحتاج انتباهك" if bell else "لا شيء يحتاج انتباهك")
        by_source = self.data.get("by_source") or {"property": bell}
        for code, name, active in rb.SOURCES:
            if active:
                self.source_chips[code].setText(f"{SOURCE_ICONS.get(code, '')} {name}  {by_source.get(code, 0)}")
        names = {None: "الكلّ", **rb.STATUS_NAMES}
        for code, btn in self.status_buttons.items():
            n = counts["all"] if code is None else counts.get(code, 0)
            btn.setText(f"{STATUS_ICONS.get(code, '')} {names[code]} {n}".strip())
            # الحالة التي لا إشعارات فيها لا تظهر (إلا «الكلّ» والمختارة) — فلا يزدحم السطر
            btn.setVisible(code is None or n > 0 or self.filter.status == code)
        self.dismissed_button.setText(f"👁 ما عُلِّم «تمّ» ({self.data.get('dismissed', 0)})")
        self.dismissed_button.setChecked(self.filter.dismissed)
        self._render_list()
        n = len(self.rows)
        self.info_label.setText(f"يُرسَل ما في القائمة الآن\nملفَّ PDF ({n} إشعارًا)" if n != 1 else
                                "يُرسَل ما في القائمة الآن\nملفَّ PDF (إشعار واحد)")
        has_rows = n > 0
        self.wa_button.setEnabled(has_rows and SESSION.can(f"{rb.PERM}.export"))
        self.em_button.setEnabled(has_rows and SESSION.can(f"{rb.PERM}.export"))
        self.pv_button.setEnabled(has_rows and SESSION.can(f"{rb.PERM}.print"))
        self.target_label.setText(self._target_text())
        loaded = self.data.get("loaded_at") or dt.datetime.now()
        self.updated_label.setText(f"آخر تحديث {loaded:%I:%M} {'ص' if loaded.hour < 12 else 'م'}")

    def _target_text(self) -> str:
        try:
            record = self.service._settings()             # noqa: SLF001 — للعرض فقط
        except Exception:  # noqa: BLE001
            return ""
        from app.services.realty_settings_service import full_whatsapp

        number = full_whatsapp(record)
        wa = f"واتساب +{number}" if number else "واتساب: غير مُعَدّ"
        em = f"إيميل {record['email_receiver']}" if record.get("email_receiver") else "إيميل: غير مُعَدّ"
        return f"إلى {wa} · {em}"

    def _clear_list(self) -> None:
        while self.list_box.count():
            item = self.list_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()                       # لا يبقى ظاهرًا حتى يُحذف فعلًا
                widget.setParent(None)
                widget.deleteLater()

    def _render_list(self) -> None:
        self._clear_list()
        if self.data.get("error"):
            self.list_box.addWidget(_label(f"تعذّر تحميل الإشعارات: {self.data['error']}", "bellEmpty"))
        elif not self.rows:
            text = "لا إشعارات مطابقة للبحث." if (self.filter.searching or self.filter.status) else (
                "لا شيء عُلِّم «تمّ»." if self.filter.dismissed else "لا إشعارات الآن — كلّ شيء على ما يرام ✓")
            empty = _label(text, "bellEmpty")
            empty.setAlignment(Qt.AlignCenter)
            self.list_box.addWidget(empty)
        else:
            big = [r for r in self.rows if r["attention"] or self.filter.dismissed]
            small = [r for r in self.rows if not (r["attention"] or self.filter.dismissed)]
            for r in big:
                self.list_box.addWidget(self._card(r))
            if small:
                title = ("🗓 قريبًا — للعلم فقط، لا تدخل في العدد" if not self.filter.searching
                         else "🗓 قريبًا ولم يحِن — للعلم فقط")
                head = _label(title, "bellSection")
                self.list_box.addWidget(head)
                for r in small:
                    self.list_box.addWidget(self._small(r))
        self.list_box.addStretch(1)

    def _pill(self, row: dict[str, Any]) -> QLabel:
        _side, bg, fg, border = STATUS_COLORS[row["status"]]
        pill = QLabel(row["status_name"])
        pill.setStyleSheet(f"background:{bg}; color:{fg}; border:1px solid {border}; border-radius:4px; "
                           "padding:1px 7px; font-size:11.5px; font-weight:900;")
        return pill

    def _actions(self, line: QHBoxLayout, row: dict[str, Any], compact: bool = False) -> None:
        source = row.get("source")
        if source == rb.SOURCE_LEASE:
            open_btn = _button("↗" if compact else "↗ افتح العقد", "bellAct",
                               lambda r=row: self._open(r), "افتح العقد في «عقود إيجار العقارات»")
            open_btn.setEnabled(self.open_lease is not None)
        elif source == rb.SOURCE_MANUAL:
            open_btn = _button("↗" if compact else "↗ افتح التذكير", "bellAct",
                               lambda r=row: self._open(r), "افتح التذكير في «التذكيرات والإشعارات»")
            open_btn.setEnabled(self.open_reminder is not None)
        else:
            open_btn = _button("↗" if compact else "↗ افتح العقار", "bellAct",
                               lambda r=row: self._open(r), "افتح العقار في «تكويد العقارات»")
            open_btn.setEnabled(self.open_property is not None)
        line.addWidget(open_btn)
        can_edit = SESSION.can(f"{rb.PERM}.edit")
        if row["dismissed"]:
            done = _button("↩ إرجاع", "bellDone", lambda r=row: self.restore(r), "إرجاع الإشعار إلى الجرس")
        else:
            done = _button("✓" if compact else "✓ تمّ", "bellDone", lambda r=row: self.dismiss(r),
                           "تمّ — يخرج الإشعار من الجرس (ويُرى من «ما عُلِّم تمّ»)")
        done.setEnabled(can_edit)
        line.addWidget(done)

    def _card(self, row: dict[str, Any], compact: bool = False) -> QFrame:
        """بطاقة الإشعار: الحالة والبيان و**تاريخ التنبيه وتاريخ الاستحقاق معًا** (طلب المستخدم)، ثمّ العقار و«المتبقي»
        على تاريخ التنبيه، و«افتح العقار» و«تمّ». و«قريبًا» بالشكل نفسه بإطار منقّط (``compact``)."""
        side = STATUS_COLORS[row["status"]][0]
        card = QFrame()
        card.setObjectName("bellSmall" if compact else "bellCard")
        if not compact:
            card.setStyleSheet(f"QFrame#bellCard {{ border-right:5px solid {side}; }}")
        box = QVBoxLayout(card)
        box.setContentsMargins(10, 5 if compact else 6, 10, 5 if compact else 6)
        box.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(7)
        top.addWidget(self._pill(row))
        desc = _label(row["description"], "bellMeta" if compact else "bellDesc")
        desc.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        desc.setToolTip(row["description"])
        top.addWidget(desc, 1)
        top.addWidget(_label(f"التنبيه {fmt(row['alert_date'])}", "bellAlertDate"))
        top.addWidget(_label("·", "bellMeta"))
        top.addWidget(_label(f"الاستحقاق {fmt(row['due_date'])}", "bellMeta"))
        box.addLayout(top)
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        code = row.get("property_code") or row.get("reminder_code") or ""     # التذكير العامّ: رقمه
        bottom.addWidget(_label(code, "bellCode"))
        name = _label(row.get("property_name") or "", "bellMeta")
        name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        name.setToolTip(f"{row.get('property_name') or ''} — {row.get('property_type') or ''}")
        bottom.addWidget(name, 1)
        if row.get("source") == rb.SOURCE_LEASE and row.get("amount") is not None:
            bottom.addWidget(_label(f"{float(row['amount']):,.2f} · {row.get('bank_name') or ''}", "bellMeta"))
        late = row["status"] == STATUS_LATE
        bottom.addWidget(_label(row["left_text"], "bellLeftLate" if late else "bellLeft"))
        if row["dismissed"]:
            who = row.get("dismissed_by_name") or row.get("dismissed_by_user") or ""
            bottom.addWidget(_label(f"تمّ{(' — ' + who) if who else ''}", "bellMeta"))
        self._actions(bottom, row)
        box.addLayout(bottom)
        return card

    def _small(self, row: dict[str, Any]) -> QFrame:
        return self._card(row, compact=True)

    # ---- البحث والتصفية --------------------------------------------------------------
    def search(self) -> None:
        for edit in (self.from_edit, self.to_edit):
            edit.commit_typed()
        old = (self.filter.alert_from, self.filter.alert_to)
        self.filter.alert_from, self.filter.alert_to = self.from_edit.value(), self.to_edit.value()
        if not self.reload():
            self.filter.alert_from, self.filter.alert_to = old

    def _reset_search(self, dismissed: bool = False) -> None:
        self.from_edit.set_value(None)
        self.to_edit.set_value(None)
        self.days_edit.clear()
        self.filter = rb.BellFilter(dismissed=dismissed)
        self.days_buttons[None].setChecked(True)
        self.status_buttons[None].setChecked(True)
        self.dismissed_button.setChecked(dismissed)

    def clear_search(self) -> None:
        self._reset_search(self.filter.dismissed)
        self.reload()

    def set_days(self, days: int | None) -> None:
        self.days_edit.clear()
        self.filter.days_left = days
        self.days_buttons[days].setChecked(True)
        self.reload()

    def _typed_days(self) -> None:
        text = self.days_edit.text().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")).strip()
        if not text:
            self.set_days(None)
            return
        if not text.isdigit() or int(text) > 3650:
            messages.warn(self, "جرس الإشعارات", rb.DAYS_INVALID)
            return
        days = int(text)
        self.filter.days_left = days
        button = self.days_buttons.get(days)
        if button is not None:
            button.setChecked(True)
        else:
            self.days_group.setExclusive(False)
            for b in self.days_buttons.values():
                b.setChecked(False)
            self.days_group.setExclusive(True)
        self.reload()

    def set_status(self, status: str | None) -> None:
        self.filter.status = status
        self.status_buttons[status].setChecked(True)
        self.reload()

    def toggle_dismissed(self) -> None:
        self.filter.dismissed = not self.filter.dismissed
        self.filter.status = None
        self.status_buttons[None].setChecked(True)
        self.reload()

    # ---- إجراءات الإشعار -------------------------------------------------------------
    def _open(self, row: dict[str, Any]) -> None:
        if row.get("source") == rb.SOURCE_MANUAL:
            if self.open_reminder is not None:
                self.close_panel()
                self.open_reminder(int(row["id"]))
            return
        if row.get("source") == rb.SOURCE_LEASE:
            if self.open_lease is not None and row.get("lease_id"):
                self.close_panel()
                self.open_lease(int(row["lease_id"]))
            return
        if self.open_property is not None:
            self.close_panel()
            self.open_property(int(row["property_id"]))

    def dismiss(self, row: dict[str, Any]) -> None:
        try:
            self.service.dismiss(int(row["id"]), row.get("source") or rb.SOURCE_PROPERTY)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تمّ", exc)
            return
        notify_reminders_changed()

    def restore(self, row: dict[str, Any]) -> None:
        try:
            self.service.restore(int(row["id"]), row.get("source") or rb.SOURCE_PROPERTY)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "إرجاع", exc)
            return
        notify_reminders_changed()

    # ---- الـPDF والإرسال --------------------------------------------------------------
    def document(self) -> ReportDocument:
        user = (SESSION.user or {}).get("full_name") or SESSION.username
        return build_document(self.rows, self.filter, user)

    def preview(self) -> Path | None:
        if not self.rows:
            messages.warn(self, "معاينة PDF", rb.NOTHING_TO_SEND)
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return preview_pdf(self.document())
        finally:
            QApplication.restoreOverrideCursor()

    def write_send_pdf(self) -> Path:
        path = send_pdf_path()
        write_pdf(self.document(), path)
        return path

    def send_email(self) -> bool:
        if not self.rows:
            messages.warn(self, "إرسال إيميل", rb.NOTHING_TO_SEND)
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.service.email_target()
            path = self.write_send_pdf()
            receiver = self.service.send_email(path, self.rows)
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            messages.show_error(self, "إرسال إيميل", exc)
            return False
        QApplication.restoreOverrideCursor()
        messages.info(self, "إرسال إيميل", f"✅ أُرسل ملف الإشعارات (PDF — {len(self.rows)} إشعارًا) إلى:\n{receiver}")
        return True

    def send_whatsapp(self) -> bool:
        if not self.rows:
            messages.warn(self, "إرسال واتساب", rb.NOTHING_TO_SEND)
            return False
        try:
            number = self.service.whatsapp_number()
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                path = self.write_send_pdf()
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "إرسال واتساب", exc)
            return False
        text = rb.summary_text(self.rows)
        handler = self.send_whatsapp_handler or _default_whatsapp
        self.close_panel()
        handler(number, text, path)
        return True


def _default_whatsapp(number: str, text: str, path: Path) -> None:
    from app.ui.common.whatsapp_web import send_via_whatsapp_web

    send_via_whatsapp_web(number, text, path)


# ---- التنبيه عند الدخول ---------------------------------------------------------------------
class BellToast(QFrame):
    """«لديك N إشعارات عقارات تحتاج انتباهك — عرض» مرّة واحدة بعد الدخول، ويختفي وحده بعد 12 ثانية."""

    show_requested = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("bellToast")
        self.setStyleSheet(_TOAST_QSS)
        self.setLayoutDirection(Qt.RightToLeft)
        effect = QGraphicsDropShadowEffect(self)
        effect.setBlurRadius(20)
        effect.setOffset(0, 6)
        effect.setColor(QColor(15, 23, 42, 50))
        self.setGraphicsEffect(effect)
        line = QHBoxLayout(self)
        line.setContentsMargins(14, 8, 10, 8)
        line.setSpacing(10)
        self.text = QLabel("")
        line.addWidget(self.text, 1)
        show = _button("عرض", "toastShow", self._show_panel)
        line.addWidget(show)
        line.addWidget(_button("✕", "toastClose", self.hide, "إغلاق"))
        self.timer = QTimer(self, singleShot=True, interval=TOAST_MS)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def _show_panel(self) -> None:
        self.hide()
        self.show_requested.emit()

    def popup(self, count: int, right_margin: int = 14) -> None:
        self.text.setText(f"🔔  لديك <b style='color:#DC2626'>{count}</b> إشعارات عقارات تحتاج انتباهك")
        host = self.parentWidget()
        self.setFixedWidth(min(560, host.width() - 40))
        self.adjustSize()
        self.move(host.width() - self.width() - right_margin, host.height() - self.height() - 16)
        self.show()
        self.raise_()
        self.timer.start()


__all__ = ["BellPanel", "BellToast", "BellWidget", "build_document", "send_pdf_path"]
