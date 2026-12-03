"""عناصر لوحة المؤشرات المشتركة بين «داشبورد 1» (فاتح) و«داشبورد 2» (داكن):

* :class:`Theme` — ألوان كلّ لوحة (النموذج 2 الفاتح، والنموذج 5 الداكن).
* رسوم مرسومة بـ ``QPainter`` (لا مكتبات إضافية): خطّ البطاقة الصغير، وأعمدة الإيداعات والمسحوبات الشهرية،
  والحلقة (توزيع المصروفات)، وأشرطة ربح كلّ مشروع — وكلّها تُنقر فتفتح تفاصيلها.
* :class:`DetailDialog` — نافذة التفاصيل لكلّ بطاقة ورسم: بحث، وتصفية بالجهة والمشروع والتاريخ، وعرض
  «تفصيلي» أو مجمَّع، والإجمالي (= رقم البطاقة)، وExcel وPDF وطباعة.
"""

from __future__ import annotations

import datetime as dt
import html
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.supplier_service import phone_text
from app.ui.common import messages
from app.ui.common.theme import FONT_FAMILY

LRI, PDI = "⁦", "⁩"
MINUS = "−"


# ---- التنسيق ---------------------------------------------------------------------------------
def fmt_int(value: Any) -> str:
    """رقم البطاقة: بفواصل ودون كسور، والسالب بعلامة «−» في أوّله دائمًا."""
    number = int(round(float(value or 0)))
    text = f"{abs(number):,}"
    return f"{LRI}{MINUS}{text}{PDI}" if number < 0 else text


def fmt_money(value: Any) -> str:
    number = round(float(value or 0), 2)
    text = f"{abs(number):,.2f}"
    return f"{LRI}{MINUS}{text}{PDI}" if number < 0 else text


def fmt_date(value: Any) -> str:
    if value is None or value == "":
        return ""
    return value.strftime("%d/%m/%Y") if hasattr(value, "strftime") else str(value)


def plain(text: str) -> str:
    """النصّ دون علامات الاتجاه (للتصدير والطباعة)."""
    return text.replace(LRI, "").replace(PDI, "").replace(MINUS, "-")


def short_millions(value: float) -> str:
    """29,014,013 ← «29.01 م»."""
    v = float(value or 0)
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:,.2f} م"
    if abs(v) >= 1_000:
        return f"{v / 1_000:,.1f} ألف"
    return f"{v:,.0f}"


# ---- الألوان -----------------------------------------------------------------------------------
@dataclass(frozen=True)
class Theme:
    dark: bool
    bg: str
    card: str
    border: str
    text: str
    muted: str
    title: str            # عناوين البطاقات
    header_bg: str
    header_border: str
    header_icon_bg: str
    input_bg: str
    input_border: str
    input_text: str
    chip_on: str
    table_alt: str
    table_line: str
    track: str
    deposits: str
    withdrawals: str
    positive: str
    negative: str
    total_bg: str
    total_border: str
    total_text: str
    footer_bg: str
    card_colors: dict[str, tuple[str, str]] = field(default_factory=dict)   # البطاقة ← (لون، لون التدرّج)
    slice_colors: dict[str, str] = field(default_factory=dict)


LIGHT = Theme(
    dark=False, bg="#EEF2F6", card="#FFFFFF", border="#E5E7EB", text="#111827", muted="#6B7280",
    title="#0F6B30", header_bg="#137A38", header_border="#137A38", header_icon_bg="rgba(255,255,255,0.16)",
    input_bg="#FFFFFF", input_border="#D1D5DB", input_text="#374151", chip_on="#137A38",
    table_alt="#F8FAFC", table_line="#EEF1F4", track="#F1F5F9", deposits="#137A38", withdrawals="#DC2626",
    positive="#137A38", negative="#DC2626", total_bg="#E8F5EC", total_border="#BFE6CF", total_text="#0F6B30",
    footer_bg="#F9FAFB",
    card_colors={"cus_paid": ("#137A38", "#22A05A"), "con_paid": ("#B45309", "#F59E0B"),
                 "wrk_paid": ("#1D4ED8", "#3B82F6"), "sup_paid": ("#6D28D9", "#8B5CF6"),
                 "withdrawals": ("#B91C1C", "#EF4444"), "bank_balance": ("#0F766E", "#14B8A6"),
                 "profit": ("#137A38", "#22A05A"), "profit_neg": ("#991B1B", "#DC2626"),
                 "vouchers": ("#374151", "#6B7280")},
    slice_colors={"con": "#B45309", "wrk": "#2563EB", "sup": "#7C3AED", "emp": "#DB2777", "cus": "#137A38",
                  "other": "#94A3B8"},
)

DARK = Theme(
    dark=True, bg="#0B1220", card="#111A2E", border="#1F2A44", text="#E5E7EB", muted="#94A3B8",
    title="#4ADE80", header_bg="#111A2E", header_border="#1F2A44", header_icon_bg="#137A38",
    input_bg="#0B1220", input_border="#334155", input_text="#CBD5E1", chip_on="#137A38",
    table_alt="#0F172A", table_line="#1F2A44", track="#1E293B", deposits="#22C55E", withdrawals="#F87171",
    positive="#22C55E", negative="#EF4444", total_bg="#E8F5EC", total_border="#BFE6CF", total_text="#0F6B30",
    footer_bg="#0B1220",
    card_colors={"cus_paid": ("#22C55E", "#22C55E"), "con_paid": ("#EA580C", "#EA580C"),
                 "wrk_paid": ("#3B82F6", "#3B82F6"), "sup_paid": ("#8B5CF6", "#8B5CF6"),
                 "withdrawals": ("#EF4444", "#EF4444"), "bank_balance": ("#2DD4BF", "#2DD4BF"),
                 "profit": ("#22C55E", "#22C55E"), "profit_neg": ("#EF4444", "#EF4444"),
                 "vouchers": ("#94A3B8", "#94A3B8")},
    slice_colors={"con": "#22C55E", "wrk": "#60A5FA", "sup": "#FBBF24", "emp": "#F472B6", "cus": "#2DD4BF",
                  "other": "#94A3B8"},
)


def bold_font(px: int, weight: QFont.Weight = QFont.Bold) -> QFont:
    font = QFont(FONT_FAMILY)
    font.setPixelSize(px)
    font.setWeight(weight)
    return font


class ClickFrame(QFrame):
    """إطار يُنقر (البطاقات وأسطر الشرح)."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001 - Qt
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


# ---- الرسوم ------------------------------------------------------------------------------------
class Sparkline(QWidget):
    """خطّ صغير لاتّجاه البطاقة عبر الأشهر (الأقدم يمينًا كاتّجاه القراءة)."""

    def __init__(self, color: str, width: int = 100, height: int = 26, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.color = QColor(color)
        self.values: list[float] = []
        self.setFixedSize(width, height)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_values(self, values: list[float]) -> None:
        self.values = [float(v or 0) for v in values]
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: ANN001 - Qt
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        lo, hi = min(self.values), max(self.values)
        span = (hi - lo) or 1.0
        n = len(self.values)
        points = [QPointF(w - 1 - i * (w - 2) / (n - 1), 2 + (h - 4) * (1 - (v - lo) / span))
                  for i, v in enumerate(self.values)]
        area = QPainterPath(QPointF(points[0].x(), h))
        for pt in points:
            area.lineTo(pt)
        area.lineTo(QPointF(points[-1].x(), h))
        fill = QColor(self.color)
        fill.setAlpha(36)
        p.fillPath(area, fill)
        p.setPen(QPen(self.color, 2))
        for a, b in zip(points, points[1:]):
            p.drawLine(a, b)
        p.end()


class MonthBars(QWidget):
    """أعمدة الإيداعات والمسحوبات لكلّ شهر (أوّل الأشهر يمينًا). النقر على شهر ← تفاصيله."""

    monthClicked = Signal(str)

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.months: list[dict] = []
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(120)

    def set_months(self, months: list[dict]) -> None:
        self.months = list(months)
        self.update()

    def _slots(self) -> list[QRectF]:
        n = len(self.months)
        if not n:
            return []
        w = self.width() - 12
        step = w / n
        return [QRectF(self.width() - 6 - (i + 1) * step, 0, step, self.height()) for i in range(n)]

    def month_at(self, x: float) -> str | None:
        for slot, month in zip(self._slots(), self.months):
            if slot.left() <= x <= slot.right():
                return month["month"]
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001 - Qt
        key = self.month_at(event.position().x())
        month = next((m for m in self.months if m["month"] == key), None)
        self.setToolTip("" if month is None else
                        f"{month['title']}\nالإيداعات: {plain(fmt_int(month['deposits']))}\n"
                        f"المسحوبات: {plain(fmt_int(month['withdrawals']))}")

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001 - Qt
        key = self.month_at(event.position().x())
        if key is not None and event.button() == Qt.LeftButton:
            self.monthClicked.emit(key)

    def paintEvent(self, _event) -> None:  # noqa: ANN001 - Qt
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self.theme
        if not self.months:
            p.setPen(QColor(t.muted))
            p.setFont(bold_font(13))
            p.drawText(self.rect(), Qt.AlignCenter, "لا توجد حركات في الفترة")
            p.end()
            return
        label_h = 18
        top, bottom = 6, self.height() - label_h
        peak = max(max(m["deposits"], m["withdrawals"]) for m in self.months) or 1.0
        p.setFont(bold_font(10 if len(self.months) > 8 else 11))
        dep, wd = QColor(t.deposits), QColor(t.withdrawals)
        for slot, m in zip(self._slots(), self.months):
            bar_w = max(3.0, min(26.0, slot.width() * 0.34))
            gap = 2
            cx = slot.center().x()
            for value, color, x in ((m["deposits"], dep, cx + gap / 2), (m["withdrawals"], wd, cx - gap / 2 - bar_w)):
                h = (bottom - top) * max(0.0, value) / peak
                if value > 0:
                    h = max(h, 2)
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawRoundedRect(QRectF(x, bottom - h, bar_w, h), 2, 2)
            p.setPen(QColor(t.muted))
            name = m["title"].split()[0]
            p.drawText(QRectF(slot.left(), bottom + 2, slot.width(), label_h - 2), Qt.AlignHCenter | Qt.AlignTop,
                       name)
        p.end()


class Donut(QWidget):
    """حلقة توزيع المصروفات، وفي وسطها الإجمالي. النقر على شريحة ← تفاصيلها."""

    sliceClicked = Signal(str)

    def __init__(self, theme: Theme, center_text: str = "إجمالي المصروفات", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.center_text = center_text
        self.slices: list[dict] = []
        self.total = 0.0
        self.setMinimumSize(110, 110)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

    def set_slices(self, slices: list[dict], total: float) -> None:
        self.slices = [s for s in slices if s["amount"] > 0]
        self.total = total
        self.update()

    def _ring(self) -> QRectF:
        side = min(self.width(), self.height()) - 8
        return QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)

    def slice_at(self, x: float, y: float) -> str | None:
        ring = self._ring()
        cx, cy = ring.center().x(), ring.center().y()
        r = math.hypot(x - cx, y - cy)
        if not (ring.width() / 2 * 0.62 <= r <= ring.width() / 2 + 2):
            return None
        angle = (90 - math.degrees(math.atan2(cy - y, x - cx))) % 360     # من الأعلى مع عقارب الساعة
        whole = sum(s["amount"] for s in self.slices) or 1.0
        start = 0.0
        for s in self.slices:
            span = 360 * s["amount"] / whole
            if start <= angle < start + span:
                return s["kind"]
            start += span
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001 - Qt
        kind = self.slice_at(event.position().x(), event.position().y())
        s = next((s for s in self.slices if s["kind"] == kind), None)
        self.setToolTip("" if s is None else f"{s['title']}: {plain(fmt_int(s['amount']))}")

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001 - Qt
        kind = self.slice_at(event.position().x(), event.position().y())
        if kind is not None and event.button() == Qt.LeftButton:
            self.sliceClicked.emit(kind)

    def paintEvent(self, _event) -> None:  # noqa: ANN001 - Qt
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self.theme
        ring = self._ring()
        thick = ring.width() * 0.17
        inner = ring.adjusted(thick / 2, thick / 2, -thick / 2, -thick / 2)
        whole = sum(s["amount"] for s in self.slices)
        if whole <= 0:
            p.setPen(QPen(QColor(t.track), thick))
            p.drawArc(inner, 0, 360 * 16)
        else:
            start = 90.0
            for s in self.slices:
                span = 360 * s["amount"] / whole
                pen = QPen(QColor(t.slice_colors.get(s["kind"], t.muted)), thick)
                pen.setCapStyle(Qt.FlatCap)
                p.setPen(pen)
                p.drawArc(inner, int(start * 16), int(-span * 16))
                start -= span
        # في الوسط: الإجمالي كاملًا (لا «م» مختصرة) بخطّ يسعه داخل الحلقة، وتحته عنوانه.
        hole = inner.adjusted(thick / 2 + 8, 0, -thick / 2 - 8, 0)
        text = plain(fmt_int(self.total))
        size = max(12, min(30, int(hole.width() / 5)))
        font = bold_font(size, QFont.Black)
        while size > 11 and QFontMetrics(font).horizontalAdvance(text) > hole.width():
            size -= 1
            font = bold_font(size, QFont.Black)
        metrics = QFontMetrics(font)
        mid = ring.center()
        value_h = metrics.height()
        p.setFont(font)
        p.setPen(QColor(t.text))
        p.drawText(QRectF(hole.left(), mid.y() - value_h, hole.width(), value_h), Qt.AlignCenter, text)
        p.setPen(QColor(t.muted))
        cap = 12
        while cap > 8 and QFontMetrics(bold_font(cap)).horizontalAdvance(self.center_text) > hole.width():
            cap -= 1
        p.setFont(bold_font(cap))
        p.drawText(QRectF(hole.left(), mid.y() + 2, hole.width(), 20), Qt.AlignCenter, self.center_text)
        p.end()


class ProfitBars(QWidget):
    """«ربح كلّ مشروع»: اسم المشروع يمينًا، وشريط موجب (أخضر) أو سالب (أحمر) حول المنتصف، والقيمة يسارًا."""

    projectClicked = Signal(int)
    ROW_H = 25

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.rows: list[dict] = []
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

    def set_rows(self, rows: list[dict]) -> None:
        self.rows = list(rows)
        self.setMinimumHeight(len(self.rows) * self.ROW_H + 4)
        self.update()

    def row_at(self, y: float) -> dict | None:
        index = int((y - 2) // self.ROW_H)
        return self.rows[index] if 0 <= index < len(self.rows) else None

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001 - Qt
        row = self.row_at(event.position().y())
        self.setToolTip("" if row is None else f"{row['project_title']}\nصافي الربح: {plain(fmt_int(row['safi']))}")

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001 - Qt
        row = self.row_at(event.position().y())
        if row is not None and event.button() == Qt.LeftButton:
            self.projectClicked.emit(int(row["id"]))

    def paintEvent(self, _event) -> None:  # noqa: ANN001 - Qt
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self.theme
        if not self.rows:
            p.setPen(QColor(t.muted))
            p.setFont(bold_font(13))
            p.drawText(self.rect(), Qt.AlignCenter, "لا توجد مشاريع عليها حركة في الفترة")
            p.end()
            return
        w = self.width()
        name_w, value_w = min(170, int(w * 0.38)), 92
        track = QRectF(value_w + 6, 0, max(40, w - name_w - value_w - 16), 13)
        peak = max(abs(r["safi"]) for r in self.rows) or 1.0
        mid = track.left() + track.width() / 2
        for i, r in enumerate(self.rows):
            y = 2 + i * self.ROW_H
            p.setFont(bold_font(12))
            p.setPen(QColor(t.text))
            p.drawText(QRectF(w - name_w, y, name_w - 2, self.ROW_H), Qt.AlignRight | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(r["project_name"] or r["project_title"], Qt.ElideLeft, name_w - 4))
            bar_y = y + (self.ROW_H - 13) / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t.track))
            p.drawRoundedRect(QRectF(track.left(), bar_y, track.width(), 13), 3, 3)
            length = (track.width() / 2) * abs(r["safi"]) / peak
            color = QColor(t.positive if r["safi"] >= 0 else t.negative)
            p.setBrush(color)
            rect = QRectF(mid, bar_y, length, 13) if r["safi"] >= 0 else QRectF(mid - length, bar_y, length, 13)
            p.drawRoundedRect(rect, 3, 3)
            p.setPen(QColor(t.muted))
            p.drawLine(QPointF(mid, bar_y - 1), QPointF(mid, bar_y + 14))
            p.setPen(color)
            p.drawText(QRectF(0, y, value_w, self.ROW_H), Qt.AlignLeft | Qt.AlignVCenter, fmt_int(r["safi"]))
        p.end()


# ---- نافذة التفاصيل ------------------------------------------------------------------------------
MONEY_KEYS = {"amount", "debit", "credit", "r1", "s1", "s2", "s3", "s4", "safi"}
DATE_KEYS = {"entry_date"}
COUNT_KEYS = {"count", "projects_count", "units_count", "docs_count"}


def cell_text(key: str, value: Any) -> str:
    if key in ("debit", "credit") and not value:
        return ""                                   # عمودا «له/عليه» و«إيداع/سحب»: الصفر خانة فارغة
    if key in MONEY_KEYS:
        return fmt_money(value)
    if key in DATE_KEYS:
        return fmt_date(value)
    if key == "phone":
        return phone_text(value)
    if value is None:
        return ""
    return str(value)


@dataclass
class CardSpec:
    """ما تعرضه نافذة التفاصيل لبطاقة: العنوان والأيقونة والأعمدة، وطريقة الإجمالي، والتجميعات."""

    title: str
    icon: str
    columns: list[tuple[str, str]]
    total: str = "amount"                     # مفتاح المبلغ، أو «net» (له/عليه) أو «count»
    unit: str = "حركة"
    groups: list[tuple[str, str]] = field(default_factory=list)   # (المفتاح، «حسب …»)
    net_titles: tuple[str, str, str] = ("الإيداعات", "المسحوبات", "الصافي")
    color: str = "#137A38"
    sum_keys: tuple[str, ...] = ()          # أعمدة تُجمع في الإجمالي (غير المبلغ)
    total_title: str = "الإجمالي"


class DetailDialog(QDialog):
    """نافذة تفاصيل بطاقة: الجدول والبحث والتصفية والتجميع والإجمالي والتصدير والطباعة.

    ``style``: ``drawer`` (درج يسار الشاشة — داشبورد 1) أو ``modal`` (في الوسط — داشبورد 2)."""

    rowActivated = Signal(dict)

    def __init__(self, spec: CardSpec, rows: list[dict], theme: Theme, period_text: str, *,
                 can_print: bool, can_export: bool, style: str = "drawer", parent: QWidget | None = None,
                 subtitle: str = "") -> None:
        super().__init__(parent)
        self.spec, self.theme, self.period_text, self.style = spec, theme, period_text, style
        self.all_rows = list(rows)
        self.view_rows: list[dict] = []
        self.view_columns: list[tuple[str, str]] = list(spec.columns)
        self.group_key: str | None = None
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setModal(True)
        self.setObjectName("detailDialog")
        self.setWindowTitle(f"تفاصيل: {spec.title}")
        self._style_sheet()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self._header(subtitle))
        box.addWidget(self._filters())
        self.table = QTableWidget()
        self.table.setObjectName("detailTable")
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.table.cellDoubleClicked.connect(self._double_clicked)
        body = QWidget()
        body_box = QVBoxLayout(body)
        body_box.setContentsMargins(12, 8, 12, 8)
        body_box.addWidget(self.table)
        box.addWidget(body, 1)
        box.addWidget(self._footer(can_print, can_export))
        self.apply()

    # ---- البناء ----------------------------------------------------------------------------
    def _style_sheet(self) -> None:
        t = self.theme
        self.setStyleSheet(f"""
            QDialog#detailDialog {{ background:{t.card}; border:1px solid {t.border}; }}
            QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:{t.text}; }}
            QFrame#ddHead {{ background:{self.spec.color}; }}
            QFrame#ddHead QLabel {{ color:#FFFFFF; background:transparent; }}
            QFrame#ddFilters {{ background:{t.card}; border-bottom:1px solid {t.border}; }}
            QFrame#ddFoot {{ background:{t.footer_bg}; border-top:1px solid {t.border}; }}
            QLabel {{ background:transparent; font-weight:900; }}
            QLineEdit, QComboBox, QDateEdit {{ background:{t.input_bg}; color:{t.input_text};
                border:1px solid {t.input_border}; border-radius:6px; padding:4px 8px; min-height:22px; }}
            QComboBox QAbstractItemView {{ background:{t.input_bg}; color:{t.input_text}; }}
            QTableWidget#detailTable {{ background:{t.card}; alternate-background-color:{t.table_alt};
                gridline-color:{t.table_line}; border:1px solid {t.border}; color:{t.text};
                selection-background-color:#DDF3E6; selection-color:#111827; }}
            QHeaderView::section {{ background:#137A38; color:#FFFFFF; font-weight:900; padding:5px;
                border:none; border-left:1px solid #0F6B30; }}
            QPushButton#chip {{ background:{t.input_bg}; color:{t.input_text}; border:1px solid {t.input_border};
                border-radius:14px; padding:5px 14px; font-weight:800; }}
            QPushButton#chip:checked {{ background:{t.chip_on}; border-color:{t.chip_on}; color:#FFFFFF; }}
            QLabel#ddTotal {{ background:{t.total_bg}; border:1px solid {t.total_border}; border-radius:8px;
                padding:6px 12px; color:{t.total_text}; font-weight:900; }}
            QLabel#ddMore {{ color:{t.muted}; font-size:12px; font-weight:800; }}
        """)

    def _header(self, subtitle: str) -> QFrame:
        head = QFrame()
        head.setObjectName("ddHead")
        row = QHBoxLayout(head)
        row.setContentsMargins(14, 9, 14, 9)
        icon = QLabel(self.spec.icon)
        icon.setStyleSheet("font-size:20px;")
        title = QLabel(f"تفاصيل: {self.spec.title}")
        title.setStyleSheet("font-size:19px; font-weight:900;")
        self.head_info = QLabel("")
        self.head_info.setStyleSheet("font-size:13px; font-weight:800; color:rgba(255,255,255,0.88);")
        self.subtitle = subtitle
        close = QPushButton("✕")
        close.setCursor(Qt.PointingHandCursor)
        close.setToolTip("إغلاق (Esc)")
        close.setStyleSheet("QPushButton { background:rgba(255,255,255,0.18); color:#FFFFFF; border:none; "
                            "border-radius:6px; padding:3px 11px; font-size:16px; font-weight:900; }"
                            "QPushButton:hover { background:rgba(255,255,255,0.32); }")
        close.clicked.connect(self.reject)
        for w in (icon, title, self.head_info):
            row.addWidget(w)
        row.addStretch(1)
        row.addWidget(close)
        return head

    def _filters(self) -> QFrame:
        from app.ui.screens.projects_screen import NullableDateEdit

        bar = QFrame()
        bar.setObjectName("ddFilters")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(6)
        keys = {k for k, _t in self.spec.columns}
        row.addWidget(QLabel("بحث"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("اسم / شيك / بيان…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(170)
        self.search.textChanged.connect(lambda _t: self.apply())
        row.addWidget(self.search)
        self.party_combo = self.project_combo = None
        self.date_from = self.date_to = None
        party_title = dict(self.spec.columns).get("party_name")
        if party_title and self.spec.total != "count":
            row.addWidget(QLabel(party_title.replace("اسم ", "")))
            self.party_combo = self._combo("party_name")
            row.addWidget(self.party_combo)
        if "project_name" in keys and self.spec.total != "count":
            row.addWidget(QLabel("المشروع"))
            self.project_combo = self._combo("project_name")
            row.addWidget(self.project_combo)
        if "entry_date" in keys:
            self.date_from, self.date_to = NullableDateEdit(), NullableDateEdit()
            for label, edit in (("من", self.date_from), ("إلى", self.date_to)):
                row.addWidget(QLabel(label))
                edit.setMinimumWidth(118)
                edit.dateChanged.connect(lambda _d: self.apply())
                row.addWidget(edit)
        row.addStretch(1)
        self.view_buttons = QButtonGroup(self)
        self.view_buttons.setExclusive(True)
        for index, (key, title) in enumerate([(None, "تفصيلي"), *self.spec.groups]):
            chip = QPushButton(title)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setChecked(index == 0)
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, k=key: self.set_group(k))
            self.view_buttons.addButton(chip, index)
            row.addWidget(chip)
        return bar

    def _combo(self, key: str) -> QComboBox:
        combo = QComboBox()
        combo.setMinimumWidth(150)
        combo.setMaxVisibleItems(20)
        values = sorted({(r.get(key) or "").strip() for r in self.all_rows} - {""})
        combo.addItem("الكلّ", None)
        for value in values:
            combo.addItem(value, value)
        combo.currentIndexChanged.connect(lambda _i: self.apply())
        return combo

    def _footer(self, can_print: bool, can_export: bool) -> QFrame:
        foot = QFrame()
        foot.setObjectName("ddFoot")
        row = QHBoxLayout(foot)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)
        self.total_label = QLabel("")
        self.total_label.setObjectName("ddTotal")
        self.more_label = QLabel("")
        self.more_label.setObjectName("ddMore")
        row.addWidget(self.total_label)
        row.addWidget(self.more_label)
        row.addStretch(1)
        self.excel_button = self._button("📊 Excel", "#137A38", self.export_excel)
        self.pdf_button = self._button("PDF", "#2563EB", self.save_pdf)
        self.print_button = self._button("🖨 طباعة", "#0F766E", self.print_view)
        self.close_button = self._button("إغلاق", "#374151", self.reject)
        self.excel_button.setEnabled(can_export)
        self.pdf_button.setEnabled(can_print)
        self.print_button.setEnabled(can_print)
        for b in (self.excel_button, self.pdf_button, self.print_button, self.close_button):
            row.addWidget(b)
        return foot

    @staticmethod
    def _button(text: str, color: str, slot: Callable[[], None]) -> QPushButton:
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(f"QPushButton {{ background:{color}; color:#FFFFFF; border:none; border-radius:7px; "
                             "padding:7px 14px; font-weight:900; }"
                             "QPushButton:disabled { background:#94A3B8; }")
        button.clicked.connect(slot)
        return button

    # ---- الموضع ----------------------------------------------------------------------------
    def place(self, host: QWidget) -> None:
        """درج على يسار نافذة اللوحة (داشبورد 1)، أو نافذة في وسطها (داشبورد 2)."""
        area = host.window().geometry()
        if self.style == "drawer":
            width = max(760, int(area.width() * 0.68))
            self.setGeometry(area.left(), area.top(), min(width, area.width()), area.height())
        else:
            width, height = max(820, int(area.width() * 0.76)), max(520, int(area.height() * 0.86))
            width, height = min(width, area.width()), min(height, area.height())
            self.setGeometry(area.left() + (area.width() - width) // 2, area.top() + (area.height() - height) // 2,
                             width, height)

    # ---- التصفية والعرض --------------------------------------------------------------------------
    def filtered_rows(self) -> list[dict]:
        rows = self.all_rows
        text = self.search.text().strip().lower()
        if text:
            keys = [k for k, _t in self.spec.columns]
            rows = [r for r in rows if any(text in plain(cell_text(k, r.get(k))).lower() for k in keys)]
        if self.party_combo is not None and self.party_combo.currentData() is not None:
            rows = [r for r in rows if (r.get("party_name") or "").strip() == self.party_combo.currentData()]
        if self.project_combo is not None and self.project_combo.currentData() is not None:
            rows = [r for r in rows if (r.get("project_name") or "").strip() == self.project_combo.currentData()]
        if self.date_from is not None:
            d1, d2 = self.date_from.value(), self.date_to.value()
            if d1 is not None:
                rows = [r for r in rows if r.get("entry_date") is not None and _day(r["entry_date"]) >= d1]
            if d2 is not None:
                rows = [r for r in rows if r.get("entry_date") is not None and _day(r["entry_date"]) <= d2]
        return rows

    def set_group(self, key: str | None) -> None:
        self.group_key = key
        self.apply()

    def money_keys(self) -> list[str]:
        return [k for k, _t in self.spec.columns if k in MONEY_KEYS]

    def apply(self) -> None:
        rows = self.filtered_rows()
        self.filtered = rows
        if self.group_key is None:
            self.view_columns = list(self.spec.columns)
            self.view_rows = rows
        else:
            title = dict(self.spec.groups)[self.group_key].replace("حسب ", "")
            money = self.money_keys()
            groups: dict[str, dict] = {}
            for r in rows:
                name = (r.get(self.group_key) or "").strip() or "—"
                g = groups.setdefault(name, {self.group_key: name, "count": 0, **{k: 0.0 for k in money}})
                g["count"] += 1
                for k in money:
                    g[k] += float(r.get(k) or 0)
            sort_key = money[-1] if money else "count"
            self.view_rows = sorted(groups.values(), key=lambda g: abs(g[sort_key]), reverse=True)
            self.view_columns = [(self.group_key, title), ("count", "عدد الحركات"),
                                 *[(k, t) for k, t in self.spec.columns if k in money]]
        self._fill_table()
        self._update_totals(rows)

    def _fill_table(self) -> None:
        table, cols = self.table, self.view_columns
        table.setUpdatesEnabled(False)
        table.clear()
        table.setColumnCount(len(cols))
        table.setHorizontalHeaderLabels([t for _k, t in cols])
        table.setRowCount(len(self.view_rows))
        neg, pos = QColor(self.theme.negative), QColor(self.theme.positive)
        for r, row in enumerate(self.view_rows):
            for c, (key, _t) in enumerate(cols):
                value = row.get(key)
                item = QTableWidgetItem(cell_text(key, value))
                if key in MONEY_KEYS:
                    item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                    if key == "safi":
                        item.setForeground(neg if float(value or 0) < 0 else pos)
                elif key in ("party_name", "project_name", "project_title", "description", "customer_name",
                             "address"):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                else:
                    item.setTextAlignment(Qt.AlignCenter)
                table.setItem(r, c, item)
        header = table.horizontalHeader()
        stretch = next((i for i, (k, _t) in enumerate(cols) if k in ("description", "address")), None)
        if stretch is None:
            stretch = next((i for i, (k, _t) in enumerate(cols) if k in ("party_name", "project_name")), 0)
        # عرض كلّ عمود = الأكبر من محتواه وعنوانه (بخطّ الترويسة العريض 900 — لا يُقصّ العنوان).
        head_font = QFont(header.font())
        head_font.setWeight(QFont.Black)
        metrics = QFontMetrics(head_font)
        table.resizeColumnsToContents()
        self._widths = []
        for index, (_key, title) in enumerate(cols):
            header.setSectionResizeMode(index, QHeaderView.Interactive)
            self._widths.append(max(table.columnWidth(index), metrics.horizontalAdvance(title) + 40))
        self._stretch = stretch
        self._fit_columns()
        table.setUpdatesEnabled(True)

    def _fit_columns(self) -> None:
        """العمود الرئيس (البيان أو الاسم) يأخذ ما بقي من العرض ولا يقلّ عن محتواه؛ وإن زادت الأعمدة عن
        العرض ظهر شريط التمرير الأفقي بدل قصّ العناوين والأسماء."""
        widths = getattr(self, "_widths", [])
        if not widths:
            return
        spare = self.table.viewport().width() - sum(w for i, w in enumerate(widths) if i != self._stretch)
        for index, width in enumerate(widths):
            self.table.setColumnWidth(index, max(width, spare) if index == self._stretch else width)

    def resizeEvent(self, event) -> None:  # noqa: ANN001 - Qt
        super().resizeEvent(event)
        self._fit_columns()

    def showEvent(self, event) -> None:  # noqa: ANN001 - Qt
        super().showEvent(event)
        self._fit_columns()

    def totals(self, rows: list[dict] | None = None) -> dict[str, float]:
        rows = self.filtered if rows is None else rows
        out = {k: round(sum(float(r.get(k) or 0) for r in rows), 2) for k in self.money_keys()}
        out["count"] = len(rows)
        return out

    def total_text(self, rows: list[dict] | None = None) -> str:
        t = self.totals(rows)
        spec = self.spec
        if spec.total == "count":
            text = f"العدد: {t['count']:,}"
            extra = [f"{title}: {fmt_money(t[k])}" for k, title in spec.columns if k in spec.sum_keys]
            return " · ".join([text, *extra])
        if spec.total == "net":
            a, b, c = spec.net_titles
            return (f"{a}: {fmt_money(t['debit'])} · {b}: {fmt_money(t['credit'])} · "
                    f"{c}: {fmt_money(t['debit'] - t['credit'])}")
        return f"{spec.total_title}: {fmt_money(t[spec.total])}"

    def _update_totals(self, rows: list[dict]) -> None:
        self.total_label.setText(self.total_text(rows))
        more = f"عدد السطور {len(rows):,} {self.spec.unit}"
        if self.group_key is not None:
            more += f" · المجموعات {len(self.view_rows):,}"
        self.more_label.setText(more)
        self.head_info.setText(f"— {len(rows):,} {self.spec.unit} · الفترة: {self.period_text}"
                               + (f" · {self.subtitle}" if self.subtitle else ""))

    def _double_clicked(self, row: int, _col: int) -> None:
        if self.group_key is None and 0 <= row < len(self.view_rows):
            self.rowActivated.emit(self.view_rows[row])

    # ---- التصدير والطباعة ----------------------------------------------------------------------
    def export_excel(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", f"{self.spec.title}.xlsx", "Excel (*.xlsx)")
        if path:
            self.export_to(Path(path))

    def export_to(self, path: Path) -> bool:
        from app.ui.common.base_screen import export_rows_to_excel

        try:
            export_rows_to_excel(path, self.spec.title, self.view_columns, self.view_rows,
                                 lambda k, v, _r: plain(cell_text(k, v)))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر التصدير", exc)
            return False
        messages.info(self, "تصدير Excel", f"صُدِّر {len(self.view_rows):,} سطرًا.")
        return True

    def print_html(self) -> str:
        esc = lambda v: html.escape(str(v))  # noqa: E731
        head = "".join(f"<th>{esc(t)}</th>" for _k, t in self.view_columns)
        body = "".join(
            "<tr>" + "".join(f"<td>{esc(plain(cell_text(k, r.get(k))))}</td>" for k, _t in self.view_columns)
            + "</tr>" for r in self.view_rows)
        filters = []
        if self.search.text().strip():
            filters.append(f"بحث: {self.search.text().strip()}")
        for combo, title in ((self.party_combo, "الجهة"), (self.project_combo, "المشروع")):
            if combo is not None and combo.currentData() is not None:
                filters.append(f"{title}: {combo.currentData()}")
        return f"""
        <html dir="rtl"><body style="font-family:'{FONT_FAMILY}'; font-weight:bold; font-size:9pt;">
        <h2 style="color:#137A38">{esc(self.spec.icon)} تفاصيل: {esc(self.spec.title)}</h2>
        <p>الفترة: {esc(self.period_text)}{(' · ' + esc(' · '.join(filters))) if filters else ''}
           {(' · ' + esc(self.subtitle)) if self.subtitle else ''}</p>
        <table border="1" cellspacing="0" cellpadding="4" width="100%">
          <tr style="background:#137A38; color:#FFFFFF;">{head}</tr>{body}</table>
        <p><b>{esc(plain(self.total_text()))}</b> — عدد السطور {len(self.filtered):,}</p>
        <p>طُبع في {dt.datetime.now():%d/%m/%Y %H:%M}</p>
        </body></html>"""

    def save_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "حفظ PDF", f"{self.spec.title}.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            self.write_pdf(Path(path))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حفظ PDF", exc)
            return
        messages.info(self, "حفظ PDF", f"حُفظت التفاصيل في:\n{path}")

    def write_pdf(self, path: Path) -> None:
        from app.ui.screens.bank_screen import write_html_pdf

        write_html_pdf(self.print_html(), path)

    def print_view(self) -> None:
        from app.ui.screens.bank_screen import preview_html

        preview_html(self, f"تفاصيل: {self.spec.title}", self.print_html(), self.save_pdf)


def _day(value: Any) -> dt.date:
    return value.date() if isinstance(value, dt.datetime) else value


__all__ = ["CardSpec", "ClickFrame", "DARK", "DetailDialog", "Donut", "LIGHT", "MonthBars", "ProfitBars",
           "Sparkline", "Theme", "bold_font", "cell_text", "fmt_date", "fmt_int", "fmt_money", "plain",
           "short_millions"]
