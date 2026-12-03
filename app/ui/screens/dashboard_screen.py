"""لوحة المؤشرات: «داشبورد 1» (النموذج 2 — البطاقات الملوّنة الكبيرة) و«داشبورد 2» (النموذج 5 — الداكن).

قرار المستخدم (2026-12-02): لوحتان مستقلّتان في قسم «📊 لوحة المؤشرات»، يختار المستخدم أيّهما عند الاستعمال.
والمشترك بينهما:

* شريط علويّ (العنوان والمستخدم والتاريخ)، وشريط الفترة: الكلّ · هذه السنة · هذا الشهر · فترة محدّدة (من/إلى)،
  وتحديث · طباعة · PDF · خروج.
* **كلّ بطاقة ورسم يُنقر فيفتح نافذة تفاصيله** (:class:`DetailDialog`) — سطورها تُحمَّل عند فتحها فقط.
* **خانة المشروع** في الشريط العلويّ (طلب المستخدم 2026-12-02): نصّ للعرض + 🔍 نافذة بحث منبثقة + ✕ للمسح (كخانات
  شاشة البنك)؛ واختيار مشروع يصفّي كلّ المبالغ والرسوم ونوافذ التفاصيل به، والمسح يعيد «كلّ المشاريع».
* «إجمالي المصروفات» = مسحوبات كشف البنك، وتُوضَّح مصادرها (مصروفات البنك + الدفعات النقدية مع الفواتير) وتوزيعها.
* قراءة فقط: لا تعديل في أيّ بيانات، ولا حقول جديدة. والأرقام والمعادلات من ``DashboardService``.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.security.session import SESSION
from app.services.dashboard_service import (
    OUTFLOW_TITLES,
    PERIOD_ALL,
    PERIOD_CUSTOM,
    PERIOD_MONTH,
    PERIOD_TITLES,
    PERIOD_YEAR,
    DashboardService,
    month_title,
    period_text,
    resolve_period,
)
from app.ui.common import messages
from app.ui.common.theme import FONT_FAMILY
from app.ui.screens.dashboard_widgets import (
    DARK,
    LIGHT,
    CardSpec,
    ClickFrame,
    DetailDialog,
    Donut,
    MonthBars,
    ProfitBars,
    Sparkline,
    Theme,
    fmt_int,
    plain,
)

# ---- مواصفات نوافذ التفاصيل --------------------------------------------------------------------
DATE = ("entry_date", "التاريخ")
DESC = ("description", "البيان")
CHEQUE = ("cheque_no", "رقم الشيك")
PROJECT = ("project_name", "اسم المشروع")


def _payments(title: str, icon: str, party: str, with_kind: bool = True) -> CardSpec:
    columns = [DATE, *([("kind", "النوع")] if with_kind else []), PROJECT, ("party_name", f"اسم {party}"), CHEQUE,
               DESC, ("amount", "المبلغ")]
    return CardSpec(title, icon, columns, unit="دفعة",
                    groups=[("party_name", f"حسب {party}"), ("project_name", "حسب المشروع")])


def _bank(title: str, icon: str, key: str = "credit", amount_title: str = "المبلغ") -> CardSpec:
    return CardSpec(title, icon, [DATE, ("kind", "النوع"), PROJECT, ("party_name", "الجهة"), CHEQUE, DESC,
                                  (key, amount_title)], total=key, unit="حركة",
                    groups=[("party_name", "حسب الجهة"), ("project_name", "حسب المشروع"), ("kind", "حسب النوع")])


def _net(title: str, icon: str) -> CardSpec:
    return CardSpec(title, icon, [DATE, ("kind", "النوع"), PROJECT, ("party_name", "الجهة"), CHEQUE, DESC,
                                  ("debit", "إيداع"), ("credit", "سحب")], total="net", unit="حركة",
                    groups=[("kind", "حسب النوع"), ("party_name", "حسب الجهة"), ("project_name", "حسب المشروع")])


def _people(title: str, icon: str, name: str, docs: str, unit: str) -> CardSpec:
    return CardSpec(title, icon, [("id", "الرقم"), ("party_name", name), ("phone", "الهاتف"), ("address", "العنوان"),
                                  ("docs_count", docs)], total="count", unit=unit)


SPECS: dict[str, CardSpec] = {
    "cus_paid": _payments("مدفوعات العملاء", "💰", "العميل", with_kind=False),
    "con_paid": _payments("مدفوعات المقاولين", "🧱", "المقاول"),
    "wrk_paid": _payments("مدفوعات العمّال", "👷", "العامل"),
    "sup_paid": _payments("مدفوعات الموردين", "📦", "المورد"),
    "withdrawals": _bank("إجمالي المصروفات (المسحوبات)", "📉", "credit", "المبلغ"),
    "deposits": _bank("الإيداعات", "📥", "debit", "المبلغ"),
    "outflow": _bank("توزيع المصروفات", "🍩", "credit", "المبلغ"),
    "bank_balance": _net("رصيد البنك", "🏦"),
    "month": _net("الإيداعات والمسحوبات", "📊"),
    "vouchers": CardSpec("سندات الصرف", "🧾", [DATE, ("voucher_no", "رقم السند"), ("party_name", "المصروف له"),
                                              ("kind", "طريقة الدفع"), ("drawn_on", "مسحوب على"), DESC,
                                              ("amount", "المبلغ")], unit="سند",
                         groups=[("party_name", "حسب المصروف له"), ("kind", "حسب طريقة الدفع")]),
    "buy": CardSpec("إجمالي المشتريات", "🛒", [DATE, ("kind", "النوع"), PROJECT, ("party_name", "المورد"),
                                              ("cheque_no", "الفاتورة"), DESC, ("amount", "المبلغ")], unit="فاتورة",
                    groups=[("party_name", "حسب المورد"), ("project_name", "حسب المشروع")]),
    "contracts": CardSpec("إجمالي عقود المقاولين", "📝", [DATE, ("kind", "النوع"), PROJECT,
                                                          ("party_name", "المقاول"), ("cheque_no", "العقد"),
                                                          ("description", "البند"), ("amount", "المبلغ")],
                          unit="عقد", groups=[("party_name", "حسب المقاول"), ("project_name", "حسب المشروع")]),
    "labor": CardSpec("إجمالي حساب العمّال", "🧮", [DATE, ("kind", "النوع"), PROJECT, ("party_name", "العامل"),
                                                   ("cheque_no", "الحركة"), ("description", "البند"),
                                                   ("amount", "المبلغ")], unit="حركة",
                      groups=[("party_name", "حسب العامل"), ("project_name", "حسب المشروع")]),
    "extra": CardSpec("إجمالي الأعمال الإضافية", "➕", [DATE, PROJECT, ("party_name", "العميل"), DESC,
                                                       ("amount", "المبلغ")], unit="عملًا",
                      groups=[("party_name", "حسب العميل"), ("project_name", "حسب المشروع")]),
    "profit": CardSpec("أرباح المشاريع", "📈",
                       [("project_no", "رقم"), ("project_name", "المشروع"), ("customer_name", "العميل"),
                        ("r1", "مدفوعات العميل"), ("s1", "المشتريات"), ("s2", "المصروفات"), ("s3", "المقاولون"),
                        ("s4", "العمّال"), ("safi", "صافي الربح")], total="safi", total_title="صافي الربح",
                       unit="مشروع", groups=[("customer_name", "حسب العميل")]),
    "project": CardSpec("ربح المشروع", "🏗",
                        [DATE, ("kind", "البند"), ("party_name", "الجهة"), ("cheque_no", "المرجع"), DESC,
                         ("debit", "له (إيراد)"), ("credit", "عليه (تكلفة)")], total="net", unit="سطر",
                        net_titles=("مدفوعات العميل", "التكاليف", "صافي الربح"),
                        groups=[("kind", "حسب البند"), ("party_name", "حسب الجهة")]),
    "customers": CardSpec("العملاء", "👤", [("id", "الرقم"), ("party_name", "اسم العميل"), ("phone", "الهاتف"),
                                           ("address", "العنوان"), ("projects_count", "عدد المشاريع")],
                          total="count", unit="عميل"),
    "projects": CardSpec("المشاريع", "🏗", [("project_no", "رقم المشروع"), ("project_name", "اسم المشروع"),
                                            ("party_name", "اسم العميل"), ("units_count", "الوحدات"),
                                            ("entry_date", "تاريخ البداية"), ("amount", "قيمة المشروع")],
                         total="count", unit="مشروع", sum_keys=("amount",), groups=[("party_name", "حسب العميل")]),
    "contractors": _people("المقاولون", "🧱", "اسم المقاول", "عدد العقود", "مقاول"),
    "suppliers": _people("الموردون", "📦", "اسم المورد", "عدد الفواتير", "مورد"),
    "workers": _people("العمّال", "👷", "اسم العامل", "عدد الحركات", "عامل"),
}

TILE_TITLES = {"cus_paid": ("💰", "مدفوعات العملاء"), "con_paid": ("🧱", "مدفوعات المقاولين"),
               "wrk_paid": ("👷", "مدفوعات العمّال"), "sup_paid": ("📦", "مدفوعات الموردين"),
               "withdrawals": ("📉", "إجمالي المصروفات"), "bank_balance": ("🏦", "رصيد البنك"),
               "profit": ("📈", "صافي ربح المشاريع"), "vouchers": ("🧾", "سندات الصرف")}
# الإجماليات الأربعة (طلب المستخدم 2026-12-02): (الأيقونة، العنوان، مفتاح المبلغ، مفتاح العدد، وحدة العدد، اللون)
TOTAL_CARDS = {"buy": ("🛒", "إجمالي المشتريات", "buy_total", "buy_count", "فاتورة", "#0891B2"),
               "contracts": ("📝", "إجمالي عقود المقاولين", "contracts_total", "contracts_count", "عقدًا", "#D97706"),
               "labor": ("🧮", "إجمالي حساب العمّال", "labor_total", "labor_count", "حركة", "#2563EB"),
               "extra": ("➕", "إجمالي الأعمال الإضافية", "extra_total", "extra_count", "عملًا", "#7C3AED")}
COUNT_TITLES = {"customers": ("👤", "العملاء"), "projects": ("🏗", "المشاريع"), "contractors": ("🧱", "المقاولون"),
                "suppliers": ("📦", "الموردون"), "workers": ("👷", "العمّال")}
PROFIT_COLUMNS = [("project_no", "رقم"), ("project_name", "المشروع"), ("customer_name", "العميل"),
                  ("r1", "مدفوعات العميل"), ("s1", "المشتريات"), ("s2", "المصروفات"), ("s3", "المقاولون"),
                  ("s4", "العمّال"), ("safi", "صافي الربح")]


def now_text(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    hour = now.hour % 12 or 12
    return f"📅 {now:%d/%m/%Y}   {hour}:{now:%M} {'ص' if now.hour < 12 else 'م'}"


def plural(count: int, word: str) -> str:
    return f"{count:,} {word}"


class DashboardScreen(QWidget):
    """الأساس المشترك بين اللوحتين: الشريطان، والفترة، والتحميل، ونوافذ التفاصيل، والطباعة."""

    TARGET = "dashboard_1"
    TITLE = "داشبورد 1"
    ICON = "📊"
    THEME: Theme = LIGHT
    POPUP_STYLE = "drawer"

    def __init__(self, service: DashboardService | None = None, today: dt.date | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service or DashboardService(self.TARGET)
        self.today = today
        self.theme = self.THEME
        self.data: dict[str, Any] = {}
        self.dialog: DetailDialog | None = None
        self.choice = PERIOD_ALL
        self.setObjectName("dashboard")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle(f"{self.ICON}  {self.TITLE} — لوحة المؤشرات")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._apply_style()
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(7)
        root.addWidget(self._header())
        root.addWidget(self._period_bar())
        self.body = QWidget()
        self.body.setObjectName("dashBody")
        body_box = QVBoxLayout(self.body)
        body_box.setContentsMargins(0, 0, 0, 0)
        body_box.setSpacing(8)
        self.build_body(body_box)
        root.addWidget(self.body, 1)
        self._clock = QTimer(self)
        self._clock.timeout.connect(lambda: self.clock.setText(now_text()))
        self._clock.start(30_000)
        self.refresh()

    # ---- الصلاحيات --------------------------------------------------------------------------
    def can(self, action: str) -> bool:
        return SESSION.can(self.service.code(action))

    # ---- المظهر -----------------------------------------------------------------------------
    def _apply_style(self) -> None:
        t = self.theme
        self.setStyleSheet(f"""
            QWidget#dashboard {{ background:{t.bg}; }}
            QWidget#dashboard QWidget {{ font-family:'{FONT_FAMILY}'; font-weight:700; color:{t.text}; }}
            QWidget#dashboard QLabel {{ background:transparent; }}
            QFrame#card {{ background:{t.card}; border:1px solid {t.border}; border-radius:10px; }}
            QFrame#dashHeader {{ background:{t.header_bg}; border:1px solid {t.header_border}; border-radius:10px; }}
            QFrame#dashHeader QLabel {{ color:#FFFFFF; }}
            QLabel#pill {{ border:1px solid rgba(255,255,255,0.35); background:rgba(255,255,255,0.10);
                border-radius:8px; padding:5px 12px; font-size:13px; color:#FFFFFF; }}
            QFrame#periodBar {{ background:{t.card}; border:1px solid {t.border}; border-radius:10px; }}
            QPushButton#chip {{ background:{t.input_bg}; color:{t.input_text}; border:1px solid {t.input_border};
                border-radius:15px; padding:5px 14px; font-weight:800; font-size:13px; }}
            QPushButton#chip:checked {{ background:{t.chip_on}; border-color:{t.chip_on}; color:#FFFFFF; }}
            QDateEdit {{ background:{t.input_bg}; color:{t.input_text}; border:1px solid {t.input_border};
                border-radius:6px; padding:4px 8px; min-height:22px; }}
            QLabel#cardTitle {{ color:{t.title}; font-size:14px; font-weight:900; }}
            QLabel#hint {{ color:{t.muted}; font-size:11px; font-weight:800; }}
            QLabel#muted {{ color:{t.muted}; font-size:11px; font-weight:800; }}
            QTableWidget#profitTable {{ background:{t.card}; alternate-background-color:{t.table_alt};
                gridline-color:{t.table_line}; border:none; color:{t.text}; font-size:12px;
                selection-background-color:#DDF3E6; selection-color:#111827; }}
            QTableWidget#profitTable QHeaderView::section {{ background:#137A38; color:#FFFFFF; font-weight:900;
                padding:4px; border:none; border-left:1px solid #0F6B30; font-size:12px; }}
            QScrollArea {{ background:transparent; border:none; }}
            QScrollArea > QWidget > QWidget {{ background:transparent; }}
        """)

    def card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        return frame

    def _header(self) -> QFrame:
        head = QFrame()
        head.setObjectName("dashHeader")
        head.setFixedHeight(52)
        row = QHBoxLayout(head)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(10)
        icon = QLabel(self.ICON)
        icon.setFixedSize(36, 36)
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet(f"background:{self.theme.header_icon_bg}; border-radius:8px; font-size:19px;")
        title = QLabel("لوحة المؤشرات")
        title.setStyleSheet("font-size:22px; font-weight:900;")
        badge = QLabel(self.TITLE)
        badge.setObjectName("pill")
        row.addWidget(icon)
        row.addWidget(title)
        row.addWidget(badge)
        row.addStretch(1)
        row.addWidget(self._project_filter())
        row.addStretch(1)
        user = QLabel(f"👤 المستخدم: {SESSION.username or ''}")
        user.setObjectName("pill")
        self.clock = QLabel(now_text())
        self.clock.setObjectName("pill")
        row.addWidget(user)
        row.addWidget(self.clock)
        return head

    def _project_filter(self) -> QFrame:
        """«🏗 المشروع»: كلّ المشاريع، أو مشروع واحد من نافذة البحث المنبثقة (تُحمَّل عند فتحها فقط)."""
        from app.ui.screens.bank_screen import PickField

        t = self.theme
        box = QFrame()
        box.setObjectName("projectFilter")
        box.setStyleSheet("QFrame#projectFilter { background:rgba(255,255,255,0.12); "
                          "border:1px solid rgba(255,255,255,0.35); border-radius:8px; }")
        row = QHBoxLayout(box)
        row.setContentsMargins(10, 2, 4, 2)
        row.setSpacing(6)
        label = QLabel("🏗 المشروع")
        label.setStyleSheet("color:#FFFFFF; font-size:13px; font-weight:900; background:transparent; border:none;")
        self.project = PickField("المشروع", "prj", self.service.lookup)
        self.project.setPlaceholderText("كلّ المشاريع")
        self.project.setFixedWidth(330)
        bg, fg, border = ((t.input_bg, t.input_text, t.input_border) if t.dark else ("#FFFFFF", "#111827", "#FFFFFF"))
        self.project.edit.setStyleSheet(f"QLineEdit {{ background:{bg}; color:{fg}; border:1px solid {border}; "
                                        "border-radius:6px; padding:3px 8px; min-height:22px; font-size:13px; "
                                        "font-weight:800; }")
        for button in (self.project.button, self.project.clear_button):
            button.setFixedSize(32, 30)
        self.project.changed.connect(self.refresh)
        row.addWidget(label)
        row.addWidget(self.project)
        return box

    def project_id(self) -> int | None:
        return self.project.value()

    @staticmethod
    def _clear_layout(layout) -> None:  # noqa: ANN001
        """يفرّغ تخطيطًا ويزيل عناصره فورًا (لا ينتظر ``deleteLater`` فتبقى ظاهرة بعد التحديث)."""
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _period_bar(self) -> QFrame:
        from app.ui.screens.projects_screen import NullableDateEdit

        bar = QFrame()
        bar.setObjectName("periodBar")
        bar.setFixedHeight(48)
        row = QHBoxLayout(bar)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(6)
        label = QLabel("الفترة")
        label.setStyleSheet("font-weight:900; font-size:13px;")
        row.addWidget(label)
        self.chips = QButtonGroup(self)
        self.chips.setExclusive(True)
        self.chip_buttons: dict[str, QPushButton] = {}
        for key in (PERIOD_ALL, PERIOD_YEAR, PERIOD_MONTH, PERIOD_CUSTOM):
            chip = QPushButton(PERIOD_TITLES[key])
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, k=key: self.choose_period(k))
            self.chips.addButton(chip)
            self.chip_buttons[key] = chip
            row.addWidget(chip)
        self.chip_buttons[PERIOD_ALL].setChecked(True)
        row.addSpacing(10)
        self.date_from, self.date_to = NullableDateEdit(), NullableDateEdit()
        for text, edit in (("من", self.date_from), ("إلى", self.date_to)):
            lab = QLabel(text)
            lab.setStyleSheet("font-weight:900; font-size:13px;")
            row.addWidget(lab)
            edit.setFixedWidth(128)
            edit.dateChanged.connect(self._dates_edited)
            row.addWidget(edit)
        row.addStretch(1)
        self.refresh_button = self._button("⟳ تحديث", "#137A38", self.refresh)
        self.print_button = self._button("🖨 طباعة", "#0F766E", self.print_dashboard)
        self.pdf_button = self._button("PDF", "#2563EB", self.save_pdf)
        self.exit_button = self._button("خروج", "#374151", self.close)
        self.print_button.setEnabled(self.can("print"))
        self.pdf_button.setEnabled(self.can("print"))
        for b in (self.refresh_button, self.print_button, self.pdf_button, self.exit_button):
            row.addWidget(b)
        return bar

    @staticmethod
    def _button(text: str, color: str, slot) -> QPushButton:  # noqa: ANN001
        button = QPushButton(text)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(f"QPushButton {{ background:{color}; color:#FFFFFF; border:none; border-radius:7px; "
                             "padding:7px 14px; font-weight:900; font-size:13px; }"
                             "QPushButton:disabled { background:#94A3B8; }")
        button.clicked.connect(slot)
        return button

    # ---- الفترة ----------------------------------------------------------------------------
    def choose_period(self, key: str) -> None:
        """اختيار فترة جاهزة يملأ «من/إلى» ويحدّث اللوحة؛ و«فترة محدّدة» تنتظر التاريخين ثم «تحديث»."""
        self.choice = key
        self.chip_buttons[key].setChecked(True)
        if key != PERIOD_CUSTOM:
            d1, d2 = resolve_period(key, today=self.today)
            self._setting_dates = True
            self.date_from.set_value(d1)
            self.date_to.set_value(d2)
            self._setting_dates = False
            self.refresh()

    def _dates_edited(self, _date) -> None:  # noqa: ANN001
        if getattr(self, "_setting_dates", False):
            return
        self.choice = PERIOD_CUSTOM
        self.chip_buttons[PERIOD_CUSTOM].setChecked(True)

    def period(self):  # noqa: ANN201
        return resolve_period(self.choice, self.date_from.value(), self.date_to.value(), today=self.today)

    # ---- التحميل ----------------------------------------------------------------------------
    def refresh(self) -> bool:
        try:
            self.data = self.service.overview(self.period(), self.project_id())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "لوحة المؤشرات", exc)
            return False
        self.clock.setText(now_text())
        self.populate(self.data)
        return True

    def tile_values(self) -> dict[str, tuple[float, str]]:
        """(القيمة، السطر الصغير) لكلّ بطاقة مبلغ."""
        s, pt = self.data["summary"], self.data["profit_totals"]
        d2 = self.data["period"][1]
        one = self.data.get("project_id") is not None
        if one:
            tail = ["رابح" if pt["safi"] > 0 else "خاسر" if pt["safi"] < 0 else
                    ("بلا ربح" if pt["active"] else "بلا حركة")]
        else:
            tail = [f"{pt['winners']} رابح", f"{pt['losers']} خاسر"]
            if pt["even"]:
                tail.append(f"{pt['even']} متعادل")
            tail.append(f"{pt['idle']} بلا حركة")
        balance_sub = "الإيداعات − المسحوبات" if d2 is None else f"حتى {d2:%d/%m/%Y}"
        return {
            "cus_paid": (s["cus_paid"], plural(s["cus_paid_count"], "دفعة")),
            "con_paid": (s["con_paid"], plural(s["con_paid_count"], "دفعة")),
            "wrk_paid": (s["wrk_paid"], plural(s["wrk_paid_count"], "دفعة")),
            "sup_paid": (s["sup_paid"], plural(s["sup_paid_count"], "دفعة")),
            "withdrawals": (s["withdrawals"], plural(s["withdrawals_count"], "حركة صرف")),
            "bank_balance": (s["bank_balance"], ("للمشروع · " if one else "") + balance_sub),
            "profit": (pt["safi"], " · ".join(tail)),
            "vouchers": (s["vouchers"], plural(s["vouchers_count"], "سندًا")
                         + (" · كلّ المشاريع (السند بلا مشروع)" if one else "")),
        }

    def expense_lines(self) -> list[tuple[str, float]]:
        """مصادر «إجمالي المصروفات» (مسحوبات كشف البنك) — للتوضيح."""
        s = self.data["summary"]
        return [("مصروفات من البنك (شيكات وتحويلات)", s["out_bank"]),
                ("دفعات نقدية مع عقود المقاولين", s["out_con_cash"]),
                ("دفعات نقدية مع حساب العمّال", s["out_wrk_cash"]),
                ("دفعات نقدية مع فواتير المشتريات", s["out_pur_cash"])]

    def expense_tooltip(self) -> str:
        s = self.data["summary"]
        lines = [f"{title}: {plain(fmt_int(value))}" for title, value in self.expense_lines()]
        return ("إجمالي المصروفات = كلّ المسحوبات في كشف حساب البنك:\n" + "\n".join(lines)
                + f"\nالإجمالي: {plain(fmt_int(s['withdrawals']))} في {s['withdrawals_count']:,} حركة"
                + "\nانقر للتفاصيل")

    def count_values(self) -> dict[str, tuple[int, str]]:
        s, pt = self.data["summary"], self.data["profit_totals"]
        return {
            "customers": (s["customers"], f"لهم {s['customers_projects']:,} مشروعًا"),
            "projects": (s["projects"], f"{s['units']:,} وحدة · {pt['active']:,} عليها حركة"),
            "contractors": (s["contractors"], plural(s["contractor_invoices"], "عقدًا")),
            "suppliers": (s["suppliers"], plural(s["purchase_invoices"], "فاتورة شراء")),
            "workers": (s["workers"], plural(s["worker_entries"], "حركة حساب")),
        }

    def spark_series(self) -> dict[str, list[float]]:
        months = self.data["all_months"][-12:]
        running, balance = 0.0, []
        for m in self.data["all_months"]:
            running += m["deposits"] - m["withdrawals"]
            balance.append(running)
        return {"cus_paid": [m["cus"] for m in months], "con_paid": [m["con"] for m in months],
                "wrk_paid": [m["wrk"] for m in months], "sup_paid": [m["sup"] for m in months],
                "withdrawals": [m["withdrawals"] for m in months], "bank_balance": balance[-12:]}

    def active_profit(self) -> list[dict]:
        return [r for r in self.data["profit"] if r["lines_count"] > 0]

    # ---- الإجماليات الأربعة: المشتريات · عقود المقاولين · حساب العمّال · الأعمال الإضافية --------------------
    def build_totals(self, box: QVBoxLayout) -> None:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.totals: dict[str, TotalCard] = {}
        for key, (icon, title, _a, _c, _u, color) in TOTAL_CARDS.items():
            card = TotalCard(icon, title, color, self.theme)
            card.clicked.connect(lambda k=key: self.open_card(k))
            self.totals[key] = card
            row.addWidget(card)
        box.addLayout(row, 0)

    def fill_totals(self) -> None:
        s = self.data["summary"]
        for key, (_i, _t, amount, count, unit, _c) in TOTAL_CARDS.items():
            self.totals[key].set(s[amount], plural(s[count], unit))

    # ---- ما يبنيه كلّ نموذج ---------------------------------------------------------------------
    def build_body(self, box: QVBoxLayout) -> None:
        raise NotImplementedError

    def populate(self, data: dict[str, Any]) -> None:
        raise NotImplementedError

    # ---- نوافذ التفاصيل -----------------------------------------------------------------------
    def open_card(self, card: str, key: Any = None) -> DetailDialog | None:
        """نافذة تفاصيل بطاقة أو رسم (سطورها تُحمَّل الآن فقط)."""
        period = self.data.get("period", (None, None))
        spec = SPECS[card]
        subtitle = ""
        try:
            if card == "profit":
                rows = [dict(r) for r in self.data["profit"]]
            else:
                rows = self.service.details(card, period, key, self.project_id())
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, spec.title, exc)
            return None
        if card == "month":
            subtitle = month_title(str(key))
        elif card == "outflow":
            subtitle = OUTFLOW_TITLES.get(str(key), str(key))
        elif card == "project":
            row = next((r for r in self.data["profit"] if r["id"] == key), None)
            if row is not None:
                subtitle = f"{row['project_title']} — {row.get('customer_name') or ''}"
                spec = CardSpec(**{**spec.__dict__, "title": f"ربح المشروع: {row['project_name']}"})
        ptext = period_text(period)
        if self.project_id() is not None and card not in ("vouchers", "project") and spec.total != "count":
            subtitle = " · ".join(x for x in (subtitle, f"المشروع: {self.project.text()}") if x)
        if card == "bank_balance":
            ptext = "حتى " + (f"{period[1]:%d/%m/%Y}" if period[1] else "اليوم")
        elif card in SPECS and spec.total == "count":
            ptext = "كلّ السجلّات"
        color = self.theme.card_colors.get(card, ("#137A38", ""))[0] if not self.theme.dark else "#137A38"
        spec = CardSpec(**{**spec.__dict__, "color": color})
        dialog = DetailDialog(spec, rows, self.theme, ptext, can_print=self.can("print"),
                              can_export=self.can("export"), style=self.POPUP_STYLE, parent=self, subtitle=subtitle)
        if card == "profit":
            dialog.rowActivated.connect(lambda r: self.open_card("project", r["id"]))
        dialog.place(self)
        self.dialog = dialog
        dialog.open()
        return dialog

    # ---- طباعة اللوحة وحفظها PDF (صورة الشاشة كما هي) -----------------------------------------------
    def _paint_on(self, printer) -> None:  # noqa: ANN001
        pixmap = self.grab()
        page = printer.pageLayout().paintRectPixels(printer.resolution())
        scaled = pixmap.size().scaled(page.width(), page.height(), Qt.KeepAspectRatio)
        painter = QPainter(printer)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(QRectF(0, 0, scaled.width(), scaled.height()).toRect(), pixmap)
        painter.end()

    def _printer(self):  # noqa: ANN202
        from PySide6.QtGui import QPageLayout
        from PySide6.QtPrintSupport import QPrinter

        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageOrientation(QPageLayout.Landscape)
        return printer

    def write_pdf(self, path: Path) -> None:
        from PySide6.QtPrintSupport import QPrinter

        printer = self._printer()
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(str(path))
        self._paint_on(printer)

    def save_pdf(self) -> None:
        if not self.can("print"):
            return
        path, _ = QFileDialog.getSaveFileName(self, "حفظ PDF", f"لوحة المؤشرات - {self.TITLE}.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            self.write_pdf(Path(path))
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "حفظ PDF", exc)
            return
        messages.info(self, "حفظ PDF", f"حُفظت لوحة المؤشرات في:\n{path}")

    def print_dashboard(self) -> None:
        if not self.can("print"):
            return
        from PySide6.QtPrintSupport import QPrintPreviewDialog

        printer = self._printer()
        preview = QPrintPreviewDialog(printer, self)
        preview.setWindowTitle(f"معاينة الطباعة — لوحة المؤشرات ({self.TITLE})")
        preview.paintRequested.connect(self._paint_on)
        preview.resize(1100, 760)
        preview.exec()


# =====================================================================================================
# داشبورد 1 — النموذج 2: البطاقات الملوّنة الكبيرة
# =====================================================================================================
class GradientTile(ClickFrame):
    """بطاقة ملوّنة متدرّجة: العنوان، والرقم كبيرًا، وسطر صغير، وأيقونة باهتة، وخطّ صغير."""

    def __init__(self, icon: str, title: str, colors: tuple[str, str]) -> None:
        super().__init__()
        self.setObjectName("tile")
        self.set_colors(colors)
        self.setMinimumHeight(92)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 8, 14, 6)
        box.setSpacing(0)
        top = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setStyleSheet("color:#FFFFFF; font-size:14px; font-weight:800;")
        self.icon = QLabel(icon)
        self.icon.setStyleSheet("font-size:28px; color:rgba(255,255,255,0.55);")
        top.addWidget(self.title)
        top.addStretch(1)
        top.addWidget(self.icon, 0, Qt.AlignTop)
        box.addLayout(top)
        self.value = QLabel("0")
        self.value.setStyleSheet("color:#FFFFFF; font-size:27px; font-weight:900;")
        self.sub = QLabel("")
        self.sub.setStyleSheet("color:rgba(255,255,255,0.92); font-size:11px; font-weight:800;")
        bottom = QHBoxLayout()
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addWidget(self.value)
        texts.addWidget(self.sub)
        bottom.addLayout(texts, 1)
        self.spark = Sparkline("#FFFFFF", 100, 26)
        bottom.addWidget(self.spark, 0, Qt.AlignBottom | Qt.AlignLeft)
        box.addLayout(bottom)
        for label in (self.title, self.value, self.sub, self.icon):
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_colors(self, colors: tuple[str, str]) -> None:
        a, b = colors
        self.setStyleSheet(f"QFrame#tile {{ border-radius:12px; border:none; background:qlineargradient("
                           f"x1:1, y1:0, x2:0, y2:1, stop:0 {a}, stop:1 {b}); }}")

    def set(self, value: float, sub: str, spark: list[float] | None = None) -> None:
        self.value.setText(fmt_int(value))
        self.sub.setText(sub)
        self.spark.setVisible(bool(spark) and len(spark) > 1)
        self.spark.set_values(spark or [])


class CountCard(ClickFrame):
    """بطاقة عدد (داشبورد 1): أيقونة في دائرة، والاسم، والعدد كبيرًا، وسطر صغير."""

    def __init__(self, icon: str, title: str, theme: Theme) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setMinimumHeight(62)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(10)
        badge = QLabel(icon)
        badge.setFixedSize(40, 40)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet("background:#E8F5EC; border-radius:20px; font-size:21px;")
        texts = QVBoxLayout()
        texts.setSpacing(0)
        name = QLabel(title)
        name.setObjectName("muted")
        self.value = QLabel("0")
        self.value.setStyleSheet(f"color:{theme.title}; font-size:23px; font-weight:900;")
        self.sub = QLabel("")
        self.sub.setObjectName("muted")
        for w in (name, self.value, self.sub):
            texts.addWidget(w)
            w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        row.addWidget(badge)
        row.addLayout(texts, 1)

    def set(self, value: int, sub: str) -> None:
        self.value.setText(f"{value:,}")
        self.sub.setText(sub)


def card_title(text: str, hint: str = "") -> tuple[QHBoxLayout, QLabel]:
    row = QHBoxLayout()
    row.setContentsMargins(12, 8, 12, 2)
    title = QLabel(text)
    title.setObjectName("cardTitle")
    row.addWidget(title)
    row.addStretch(1)
    hint_label = QLabel(hint)
    hint_label.setObjectName("hint")
    row.addWidget(hint_label)
    return row, hint_label


def legend(items: list[tuple[str, str]]) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(12)
    for color, text in items:
        box = QLabel()
        box.setFixedSize(11, 11)
        box.setStyleSheet(f"background:{color}; border-radius:2px;")
        label = QLabel(text)
        label.setObjectName("muted")
        row.addWidget(box)
        row.addWidget(label)
    row.addStretch(1)
    return row


class TotalCard(ClickFrame):
    """بطاقة إجمالي (المشتريات · عقود المقاولين · حساب العمّال · الأعمال الإضافية): شريط لونيّ يمينًا، والعنوان،
    والرقم كبيرًا بلون البطاقة، وسطر العدد."""

    def __init__(self, icon: str, title: str, color: str, theme: Theme) -> None:
        super().__init__()
        self.setObjectName("totalCard")
        self.setMinimumHeight(50)
        self.setStyleSheet(f"QFrame#totalCard {{ background:{theme.card}; border:1px solid {theme.border}; "
                           f"border-right:5px solid {color}; border-radius:10px; }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 3, 12, 3)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        head = QLabel(f"{icon}  {title}")
        head.setStyleSheet(f"color:{theme.muted}; font-size:12px; font-weight:800;")
        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color:{theme.muted}; font-size:11px; font-weight:800;")
        texts.addWidget(head)
        texts.addWidget(self.sub)
        self.value = QLabel("0")
        self.value.setStyleSheet(f"color:{color}; font-size:23px; font-weight:900;")
        for w in (head, self.sub, self.value):
            w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        row.addLayout(texts, 1)
        row.addWidget(self.value)

    def set(self, value: float, sub: str) -> None:
        self.value.setText(fmt_int(value))
        self.sub.setText(sub)


class Dashboard1Screen(DashboardScreen):
    """«داشبورد 1» — النموذج 2: ثماني بطاقات ملوّنة كبيرة، وخمس بطاقات أعداد، وجدول أرباح المشاريع،
    وأعمدة الإيداعات والمسحوبات الشهرية. والتفاصيل في درج على يسار الشاشة."""

    TARGET = "dashboard_1"
    TITLE = "داشبورد 1"
    ICON = "📊"
    THEME = LIGHT
    POPUP_STYLE = "drawer"
    TILES = ("cus_paid", "con_paid", "wrk_paid", "sup_paid", "withdrawals", "bank_balance", "profit", "vouchers")

    def build_body(self, box: QVBoxLayout) -> None:
        grid = QGridLayout()
        grid.setSpacing(9)
        self.tiles: dict[str, GradientTile] = {}
        for index, key in enumerate(self.TILES):
            icon, title = TILE_TITLES[key]
            tile = GradientTile(icon, title, self.theme.card_colors[key])
            tile.clicked.connect(lambda k=key: self.open_card(k))
            self.tiles[key] = tile
            grid.addWidget(tile, index // 4, index % 4)
        box.addLayout(grid, 0)
        self.build_totals(box)
        counts = QHBoxLayout()
        counts.setSpacing(8)
        self.counts: dict[str, CountCard] = {}
        for key, (icon, title) in COUNT_TITLES.items():
            card = CountCard(icon, title, self.theme)
            card.clicked.connect(lambda k=key: self.open_card(k))
            self.counts[key] = card
            counts.addWidget(card)
        box.addLayout(counts, 0)
        low = QHBoxLayout()
        low.setSpacing(9)
        # أرباح المشاريع
        profit_card = self.card()
        pbox = QVBoxLayout(profit_card)
        pbox.setContentsMargins(0, 0, 0, 6)
        pbox.setSpacing(2)
        head = ClickFrame()
        head_row, self.profit_hint = card_title("🏗 أرباح المشاريع", "")
        head.setLayout(head_row)
        head.clicked.connect(lambda: self.open_card("profit"))
        pbox.addWidget(head)
        self.profit_table = QTableWidget()
        self.profit_table.setObjectName("profitTable")
        self.profit_table.setColumnCount(len(PROFIT_COLUMNS))
        self.profit_table.setHorizontalHeaderLabels([t for _k, t in PROFIT_COLUMNS])
        self.profit_table.verticalHeader().setVisible(False)
        self.profit_table.verticalHeader().setDefaultSectionSize(24)
        self.profit_table.setAlternatingRowColors(True)
        self.profit_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.profit_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.profit_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.profit_table.setShowGrid(False)
        self.profit_table.setCursor(Qt.PointingHandCursor)
        self.profit_table.setToolTip("انقر على المشروع لتفاصيل ربحه")
        self.profit_table.cellClicked.connect(self._profit_clicked)
        header = self.profit_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        wrap = QHBoxLayout()
        wrap.setContentsMargins(8, 0, 8, 0)
        wrap.addWidget(self.profit_table)
        pbox.addLayout(wrap, 1)
        low.addWidget(profit_card, 155)
        # الإيداعات والمسحوبات
        bars_card = self.card()
        bbox = QVBoxLayout(bars_card)
        bbox.setContentsMargins(0, 0, 0, 6)
        head_row, self.bars_hint = card_title("📊 الإيداعات والمسحوبات", "انقر على الشهر للتفاصيل")
        bbox.addLayout(head_row)
        leg = legend([(self.theme.deposits, "الإيداعات"), (self.theme.withdrawals, "المسحوبات")])
        leg.setContentsMargins(12, 0, 12, 0)
        bbox.addLayout(leg)
        self.bars = MonthBars(self.theme)
        self.bars.monthClicked.connect(lambda m: self.open_card("month", m))
        bwrap = QHBoxLayout()
        bwrap.setContentsMargins(6, 4, 6, 0)
        bwrap.addWidget(self.bars)
        bbox.addLayout(bwrap, 1)
        low.addWidget(bars_card, 100)
        box.addLayout(low, 1)

    def populate(self, data: dict[str, Any]) -> None:
        sparks = self.spark_series()
        self.fill_totals()
        for key, (value, sub) in self.tile_values().items():
            if key == "profit":
                self.tiles[key].set_colors(self.theme.card_colors["profit" if value >= 0 else "profit_neg"])
            self.tiles[key].set(value, sub, sparks.get(key))
        self.tiles["withdrawals"].setToolTip(self.expense_tooltip())
        for key, (value, sub) in self.count_values().items():
            self.counts[key].set(value, sub)
        rows = self.active_profit()
        self.profit_rows = rows
        self.profit_hint.setText(f"{len(rows):,} مشروعًا عليها حركة · انقر للتفاصيل")
        table = self.profit_table
        table.setRowCount(len(rows))
        pos, neg = self.theme.positive, self.theme.negative
        for r, row in enumerate(rows):
            for c, (key, _t) in enumerate(PROFIT_COLUMNS):
                value = row.get(key)
                text = fmt_int(value) if key in ("r1", "s1", "s2", "s3", "s4", "safi") else str(value or "")
                item = QTableWidgetItem(text)
                if key in ("project_name", "customer_name"):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                elif key == "project_no":
                    item.setTextAlignment(Qt.AlignCenter)
                else:
                    item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                if key == "safi":
                    item.setForeground(QColor(neg if float(value or 0) < 0 else pos))
                table.setItem(r, c, item)
        months = data["months"]
        years = ""
        if months:
            first, last = months[0]["month"][:4], months[-1]["month"][:4]
            years = (first if first == last else f"{first} – {last}") + " · "
        self.bars_hint.setText(f"{years}انقر على الشهر للتفاصيل")
        self.bars.set_months(months)

    def _profit_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self.profit_rows):
            self.open_card("project", self.profit_rows[row]["id"])


# =====================================================================================================
# داشبورد 2 — النموذج 5: الداكن
# =====================================================================================================
class DarkTile(ClickFrame):
    """بطاقة داكنة بشريط لونيّ في أعلاها: الأيقونة والعنوان، والرقم بلون البطاقة، وسطر صغير، وخطّ صغير."""

    def __init__(self, icon: str, title: str, color: str, theme: Theme) -> None:
        super().__init__()
        self.setObjectName("darkTile")
        self.theme = theme
        self.setMinimumHeight(84)
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 9, 12, 6)
        box.setSpacing(0)
        head = QLabel(f"{icon}  {title}")
        head.setStyleSheet(f"color:{theme.muted}; font-size:13px; font-weight:800;")
        self.value = QLabel("0")
        self.sub = QLabel("")
        self.sub.setObjectName("muted")
        self.spark = Sparkline(color, 90, 26)
        for w in (head, self.value, self.sub):
            box.addWidget(w)
            w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        box.addWidget(self.spark, 0, Qt.AlignLeft)
        self.set_color(color)

    def set_color(self, color: str) -> None:
        t = self.theme
        self.setStyleSheet(f"QFrame#darkTile {{ background:{t.card}; border:1px solid {t.border}; "
                           f"border-top:3px solid {color}; border-radius:10px; }}")
        self.value.setStyleSheet(f"color:{color}; font-size:23px; font-weight:900;")
        self.spark.color = QColor(color)
        self.spark.update()

    def set(self, value: float, sub: str, spark: list[float] | None = None) -> None:
        self.value.setText(fmt_int(value))
        self.sub.setText(sub)
        self.spark.setVisible(bool(spark) and len(spark) > 1)
        self.spark.set_values(spark or [])


class DarkCount(ClickFrame):
    """بطاقة عدد داكنة: الاسم والسطر الصغير يمينًا، والعدد كبيرًا أخضر يسارًا."""

    def __init__(self, icon: str, title: str, theme: Theme, value_color: str | None = None) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setMinimumHeight(46)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 3, 12, 3)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        name = QLabel(f"{icon} {title}")
        name.setStyleSheet(f"color:{theme.muted}; font-size:12px; font-weight:800;")
        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color:{theme.text}; font-size:11px; font-weight:800;")
        texts.addWidget(name)
        texts.addWidget(self.sub)
        self.value = QLabel("0")
        self.value.setStyleSheet(f"color:{value_color or theme.title}; font-size:23px; font-weight:900;")
        for w in (name, self.sub, self.value):
            w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        row.addLayout(texts, 1)
        row.addWidget(self.value)

    def set(self, value: Any, sub: str, money: bool = False) -> None:
        self.value.setText(fmt_int(value) if money else f"{value:,}")
        self.sub.setText(sub)


class Dashboard2Screen(DashboardScreen):
    """«داشبورد 2» — النموذج 5 (الداكن): ستّ بطاقات بخطوط صغيرة، وأعداد مع رصيد البنك، وأعمدة الإيداعات
    والمسحوبات، وحلقة توزيع المصروفات، وأشرطة ربح كلّ مشروع. والتفاصيل في نافذة وسط الشاشة."""

    TARGET = "dashboard_2"
    TITLE = "داشبورد 2"
    ICON = "📊"
    THEME = DARK
    POPUP_STYLE = "modal"
    TILES = ("cus_paid", "con_paid", "wrk_paid", "sup_paid", "withdrawals", "profit")
    PROFIT_ROWS = (7, 5)        # أعلى 7 أرباحًا وأكبر 5 خسائر (والكلّ في نافذة التفاصيل)

    def build_body(self, box: QVBoxLayout) -> None:
        t = self.theme
        tiles = QHBoxLayout()
        tiles.setSpacing(8)
        self.tiles: dict[str, DarkTile] = {}
        for key in self.TILES:
            icon, title = TILE_TITLES[key]
            tile = DarkTile(icon, title, t.card_colors[key][0], t)
            tile.clicked.connect(lambda k=key: self.open_card(k))
            self.tiles[key] = tile
            tiles.addWidget(tile)
        box.addLayout(tiles, 0)
        self.build_totals(box)
        counts = QHBoxLayout()
        counts.setSpacing(8)
        self.counts: dict[str, DarkCount] = {}
        for key, (icon, title) in COUNT_TITLES.items():
            card = DarkCount(icon, title, t)
            card.clicked.connect(lambda k=key: self.open_card(k))
            self.counts[key] = card
            counts.addWidget(card)
        self.bank_card = DarkCount("🏦", "رصيد البنك", t, t.card_colors["bank_balance"][0])
        self.bank_card.clicked.connect(lambda: self.open_card("bank_balance"))
        counts.addWidget(self.bank_card, 1)
        box.addLayout(counts, 0)
        low = QHBoxLayout()
        low.setSpacing(8)
        # ربح كلّ مشروع
        profit_card = self.card()
        pbox = QVBoxLayout(profit_card)
        pbox.setContentsMargins(0, 0, 0, 8)
        head = ClickFrame()
        head_row, self.profit_hint = card_title("📈 ربح كلّ مشروع", "")
        head.setLayout(head_row)
        head.clicked.connect(lambda: self.open_card("profit"))
        pbox.addWidget(head)
        self.profit_bars = ProfitBars(t)
        self.profit_bars.projectClicked.connect(lambda pid: self.open_card("project", pid))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.profit_bars)
        wrap = QHBoxLayout()
        wrap.setContentsMargins(8, 4, 8, 0)
        wrap.addWidget(scroll)
        pbox.addLayout(wrap, 1)
        # توزيع المصروفات
        donut_card = self.card()
        dbox = QVBoxLayout(donut_card)
        dbox.setContentsMargins(0, 0, 0, 8)
        donut_head = ClickFrame()
        head_row, _hint = card_title("🍩 توزيع المصروفات", "حسب الجهة · انقر للتفاصيل")
        donut_head.setLayout(head_row)
        donut_head.clicked.connect(lambda: self.open_card("withdrawals"))
        dbox.addWidget(donut_head)
        self.donut = Donut(t)
        self.donut.sliceClicked.connect(lambda k: self.open_card("outflow", k))
        dbox.addWidget(self.donut, 1)
        self.legend_box = QVBoxLayout()
        self.legend_box.setContentsMargins(12, 4, 12, 0)
        self.legend_box.setSpacing(2)
        dbox.addLayout(self.legend_box)
        # مصادر المصروفات: من أين جاء الإجمالي (مسحوبات كشف البنك)
        self.sources = ClickFrame()
        self.sources.setObjectName("sources")
        self.sources.setStyleSheet(f"QFrame#sources {{ border-top:1px solid {t.border}; }}")
        self.sources.clicked.connect(lambda: self.open_card("withdrawals"))
        self.sources_box = QVBoxLayout(self.sources)
        self.sources_box.setContentsMargins(12, 6, 12, 0)
        self.sources_box.setSpacing(1)
        dbox.addWidget(self.sources)
        # الإيداعات والمسحوبات
        bars_card = self.card()
        bbox = QVBoxLayout(bars_card)
        bbox.setContentsMargins(0, 0, 0, 6)
        head_row, self.bars_hint = card_title("📊 الإيداعات والمسحوبات", "")
        bbox.addLayout(head_row)
        leg = legend([(t.deposits, "الإيداعات"), (t.withdrawals, "المسحوبات")])
        leg.setContentsMargins(12, 0, 12, 0)
        bbox.addLayout(leg)
        self.bars = MonthBars(t)
        self.bars.monthClicked.connect(lambda m: self.open_card("month", m))
        bwrap = QHBoxLayout()
        bwrap.setContentsMargins(6, 4, 6, 0)
        bwrap.addWidget(self.bars)
        bbox.addLayout(bwrap, 1)
        # بترتيب النموذج من اليمين: الأعمدة، ثم الحلقة، ثم ربح كلّ مشروع.
        low.addWidget(bars_card, 100)
        low.addWidget(donut_card, 62)
        low.addWidget(profit_card, 77)
        box.addLayout(low, 1)

    def populate(self, data: dict[str, Any]) -> None:
        t = self.theme
        sparks = self.spark_series()
        self.fill_totals()
        values = self.tile_values()
        for key in self.TILES:
            value, sub = values[key]
            if key == "profit":
                self.tiles[key].set_color(t.card_colors["profit" if value >= 0 else "profit_neg"][0])
            self.tiles[key].set(value, sub, sparks.get(key))
        for key, (value, sub) in self.count_values().items():
            self.counts[key].set(value, sub)
        balance, sub = values["bank_balance"]
        self.bank_card.set(balance, sub, money=True)
        # ربح كلّ مشروع: أعلى الأرباح وأكبر الخسائر
        rows = self.active_profit()
        top, bottom = self.PROFIT_ROWS
        if len(rows) > top + bottom:
            shown = rows[:top] + rows[-bottom:]
            self.profit_hint.setText(f"أعلى {top} وأكبر {bottom} خسائر من {len(rows)} · الكلّ ▸")
        else:
            shown = rows
            self.profit_hint.setText(f"{len(rows)} مشروعًا · التفاصيل ▸")
        self.profit_bars.set_rows(shown)
        # توزيع المصروفات
        outflow = data["outflow"]
        total = data["summary"]["withdrawals"]
        self.donut.set_slices(outflow, total)
        self._clear_layout(self.legend_box)
        for s in outflow:
            if s["amount"] <= 0:
                continue
            line = ClickFrame()
            row = QHBoxLayout(line)
            row.setContentsMargins(0, 1, 0, 1)
            box = QLabel()
            box.setFixedSize(11, 11)
            box.setStyleSheet(f"background:{t.slice_colors.get(s['kind'], t.muted)}; border-radius:2px;")
            name = QLabel(s["title"])
            name.setStyleSheet("font-size:13px; font-weight:900;")
            amount = QLabel(fmt_int(s["amount"]))
            amount.setStyleSheet("font-size:13px; font-weight:900;")
            pct = QLabel(f"{100 * s['amount'] / total:.1f}%" if total else "")
            pct.setStyleSheet(f"color:{t.muted}; font-size:12px;")
            for w in (box, name, amount, pct):
                w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            row.addWidget(box)
            row.addWidget(name, 1)
            row.addWidget(amount)
            row.addSpacing(10)
            row.addWidget(pct)
            line.clicked.connect(lambda k=s["kind"]: self.open_card("outflow", k))
            self.legend_box.addWidget(line)
        self._clear_layout(self.sources_box)
        caption = QLabel("مصدر الإجمالي (مسحوبات كشف البنك):")
        caption.setStyleSheet(f"color:{t.muted}; font-size:11px; font-weight:900;")
        caption.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.sources_box.addWidget(caption)
        for title, value in self.expense_lines():
            if not value:
                continue
            line = QLabel(f"{title}: {fmt_int(value)}")
            line.setStyleSheet(f"color:{t.text}; font-size:11px; font-weight:800;")
            line.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.sources_box.addWidget(line)
        self.sources.setToolTip(self.expense_tooltip())
        self.tiles["withdrawals"].setToolTip(self.expense_tooltip())
        self.donut.setToolTip(self.expense_tooltip())
        months = data["months"]
        if months:
            first, last = months[0]["month"][:4], months[-1]["month"][:4]
            self.bars_hint.setText(first if first == last else f"{first} – {last}")
        else:
            self.bars_hint.setText("")
        self.bars.set_months(months)


__all__ = ["Dashboard1Screen", "Dashboard2Screen", "DashboardScreen", "SPECS"]
