"""شاشة «إعدادات العقارات» — قسم العقارات (المرحلة 11، الخطوة 11-1)، بتصميم شاشات البيانات الأساسية المعتمدة.

```
┌ ترويسة خضراء: ⚙ إعدادات العقارات ··································· المستخدم · التاريخ ┐
│ [تعديل][حفظ][إلغاء][تحديث][📧 إرسال إيميل تجريبي][خروج]                              (عرض) │
├ 🟢 إشعارات الواتساب ─────────────────────┬ حالة الإعدادات ─────────────────────────┤
│ كود الدولة* [974 — قطر] (تلقائيًّا)        │ [الواتساب ✓ مُعَدّ] [الإيميل ✓ مُعَدّ]       │
│ رقم الواتساب المرسَل إليه* [……]            │ آخر تعديل                                 │
├ 📧 إشعارات الإيميل ──────────────────────┼ 🔑 كيف تحصل على «كلمة مرور التطبيقات»؟ ─┤
│ المرسِل* · كلمة مرور التطبيقات* · المرسَل إليه* │ الخطوات 1..5                             │
│ ☑ المرسَل إليه هو المرسِل نفسه · ⚠ تنبيه    │                                           │
└──────────────────────────────────────────┴───────────────────────────────────────────┘
```

* سجلّ واحد: «تعديل» و«حفظ» فقط (لا جديد ولا حذف ولا تنقّل) — كرصيد أوّل المدّة للبنك.
* **كود الدولة تلقائيًّا 974 (قطر)** ويُعدَّل (قرار المستخدم 2026-12-08)، والرقم يُكتب بدون كود الدولة.
* **كلمة مرور التطبيقات** تُكتب في الشاشة فقط ولا تظهر بعد الحفظ؛ وتُحفظ مشفّرة على هذا الجهاز (لا في القاعدة).
  في «تعديل» تُترك فارغة فتبقى المحفوظة كما هي.
* الصورة المعتمدة: ``design_review/realty_settings/mockup.png``.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.services.errors import BusinessError
from app.services.realty_settings_service import (
    DEFAULT_COUNTRY_CODE,
    RealtySettingsService,
    country_name,
    digits_only,
)
from app.ui.common import messages
from app.ui.common.base_screen import RIGHT, BaseScreen, align_form_right
from app.ui.common.theme import GREEN, RED, TEXT_MUTED
from app.ui.screens.customers_screen import CustomersScreen
from app.ui.screens.purchase_items_screen import MoveCard

NOT_EDITED = "— لم يُعدَّل من البرنامج بعد"
PASSWORD_SAVED_TEXT = "🔒 محفوظة مشفّرة على هذا الجهاز"
PASSWORD_MISSING_TEXT = "⚠ غير محفوظة على هذا الجهاز"
HINT_STYLE = ("background:#F0FAF4; border:1px dashed #9FD8B5; border-radius:6px; padding:6px 12px; "
              "color:#1F4D33; font-weight:800;")
WARN_STYLE = ("background:#FFFBEB; border:1px solid #FDE68A; border-radius:6px; padding:6px 12px; "
              "color:#92400E; font-weight:800;")
HELP_STEPS = (
    "افتح <b style='color:#137A38'>حساب Google</b> ← «الأمان».",
    "فعِّل <b style='color:#137A38'>التحقّق بخطوتين</b> (مرّة واحدة).",
    "ابحث عن <b style='color:#137A38'>«كلمات مرور التطبيقات»</b> واكتب اسمًا مثل "
    "<b style='color:#137A38'>A-H CODE</b> ← «إنشاء».",
    "انسخ الـ<b style='color:#137A38'>16 حرفًا</b> والصقها في خانة «كلمة مرور التطبيقات» ← «حفظ».",
    "اضغط <b style='color:#137A38'>«📧 إرسال إيميل تجريبي»</b> لتتأكّد أنّ الإرسال يعمل.",
)


class RealtySettingsScreen(CustomersScreen):
    MODULE = "realty"
    TARGET = "realty_settings"
    TITLE = "إعدادات العقارات"
    ICON = "⚙"
    FORM_TITLE = "🟢 إشعارات الواتساب"
    COLUMNS = [("id", "الرقم")]

    def __init__(self, service: RealtySettingsService | None = None, parent: QWidget | None = None) -> None:
        self.service = service or RealtySettingsService()
        BaseScreen.__init__(self, parent)
        self.setMinimumSize(1100, 640)
        self.load()

    # ---- البناء ------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        root.addWidget(self._build_header())
        root.addWidget(self._build_toolbar())
        content = QHBoxLayout()
        content.setSpacing(10)
        right = QVBoxLayout()                       # من اليمين: الإعدادات
        right.setSpacing(8)
        whatsapp_box = QGroupBox(self.FORM_TITLE)
        whatsapp_box.setObjectName("formBox")
        self.build_form(whatsapp_box)
        align_form_right(whatsapp_box)
        right.addWidget(whatsapp_box)
        email_box = QGroupBox("📧 إشعارات الإيميل")
        email_box.setObjectName("emailBox")
        self._build_email_form(email_box)
        align_form_right(email_box)
        right.addWidget(email_box)
        right.addStretch(1)
        left = QVBoxLayout()                        # يسارًا: الحالة وطريقة كلمة مرور التطبيقات
        left.setSpacing(8)
        left.addWidget(self._build_status_box())
        left.addWidget(self._build_help_box(), 1)
        content.addLayout(right, 135)
        content.addLayout(left, 100)
        root.addLayout(content, 1)
        # قائمة الشاشة الأساسية لا تظهر (سجلّ واحد).
        self.list_box = self._build_list_box()
        self.list_box.setParent(self)
        self.list_box.hide()

    def _build_toolbar(self):  # noqa: ANN201
        bar = BaseScreen._build_toolbar(self)
        layout: QHBoxLayout = bar.layout()
        while layout.count():
            layout.takeAt(0)
        for button in (self.new_button, self.delete_button, self.export_button):
            button.hide()
        for button in (self.edit_button, self.save_button, self.cancel_button, self.refresh_button,
                       self.test_button, self.exit_button):
            layout.addWidget(button)
        layout.addStretch(1)
        layout.addWidget(self.mode_badge)
        return bar

    def add_toolbar_buttons(self, layout: QHBoxLayout) -> None:
        self.test_button = self._button("📧 إرسال إيميل تجريبي", "export", self.send_test_email)
        self.test_button.setToolTip("يرسل إيميلًا تجريبيًّا من «المرسِل» إلى «المرسَل إليه» للتأكّد من الإعدادات")

    @staticmethod
    def _label(text: str, required: bool = False) -> QLabel:
        widget = QLabel(f"{text} <span style='color:{RED}'>*</span>" if required else text)
        widget.setAlignment(RIGHT)
        widget.setMinimumWidth(200)
        return widget

    @staticmethod
    def _note(text: str, style: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        label.setAlignment(RIGHT)
        label.setStyleSheet(f"QLabel {{ {style} }}")
        return label

    def build_form(self, box: QGroupBox) -> None:
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 14, 16, 12)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(9)
        self.country_code = QLineEdit()
        self.country_code.setMaxLength(6)
        self.country_code.setFixedWidth(90)
        self.country_code.setAlignment(Qt.AlignCenter)
        self.country_code.setLayoutDirection(Qt.LeftToRight)
        self.country_code.textChanged.connect(lambda _t: self._update_country())
        self.country_label = QLabel("")
        self.country_label.setStyleSheet(f"color:{GREEN}; font-weight:900;")
        code_hint = QLabel(f"تلقائيًّا <b style='color:{GREEN}'>974 (قطر)</b>، ويُعدَّل إن كان الرقم من دولة أخرى.")
        code_hint.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:800;")
        code_row = QHBoxLayout()
        code_row.setSpacing(10)
        code_row.addWidget(self.country_code)
        code_row.addWidget(self.country_label)
        code_row.addWidget(code_hint)
        code_row.addStretch(1)
        self.whatsapp_number = QLineEdit()
        self.whatsapp_number.setMaxLength(20)
        self.whatsapp_number.setLayoutDirection(Qt.LeftToRight)
        self.whatsapp_number.textChanged.connect(lambda _t: self._update_country())
        self.whatsapp_full = QLabel("")
        self.whatsapp_full.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:800;")
        grid.addWidget(self._label("كود الدولة", True), 0, 0)
        grid.addLayout(code_row, 0, 1)
        grid.addWidget(self._label("رقم الواتساب المرسَل إليه", True), 1, 0)
        grid.addWidget(self.whatsapp_number, 1, 1)
        grid.addWidget(self.whatsapp_full, 2, 1)
        grid.addWidget(self._note(
            "يُرسَل إليه ملف PDF بالإشعارات من <b style='color:#137A38'>واتساب ويب</b> بزرّ واحد. والربط (مسح رمز "
            "QR مرّة واحدة من الهاتف) يكون عند أوّل إرسال في خطوة الإرسال.", HINT_STYLE), 3, 0, 1, 2)
        grid.setColumnStretch(1, 1)

    def _build_email_form(self, box: QGroupBox) -> None:
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 14, 16, 12)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(9)
        self.email_sender = QLineEdit()
        self.email_sender.setMaxLength(254)
        self.email_sender.setLayoutDirection(Qt.LeftToRight)
        self.email_sender.textChanged.connect(lambda _t: self._on_sender_changed())
        self.app_password = QLineEdit()
        self.app_password.setMaxLength(40)
        self.app_password.setEchoMode(QLineEdit.Password)
        self.app_password.setLayoutDirection(Qt.LeftToRight)
        self.password_state = QLabel("")
        self.password_state.setObjectName("passwordState")
        password_row = QHBoxLayout()
        password_row.setSpacing(8)
        password_row.addWidget(self.app_password, 1)
        password_row.addWidget(self.password_state)
        self.email_receiver = QLineEdit()
        self.email_receiver.setMaxLength(254)
        self.email_receiver.setLayoutDirection(Qt.LeftToRight)
        self.same_receiver = QCheckBox("المرسَل إليه هو المرسِل نفسه")
        self.same_receiver.setStyleSheet(f"QCheckBox {{ color:{GREEN}; font-weight:900; }}")
        self.same_receiver.toggled.connect(lambda _c: self._on_sender_changed())
        grid.addWidget(self._label("المرسِل", True), 0, 0)
        grid.addWidget(self.email_sender, 0, 1)
        grid.addWidget(self._label("كلمة مرور التطبيقات", True), 1, 0)
        grid.addLayout(password_row, 1, 1)
        grid.addWidget(self._label("المرسَل إليه", True), 2, 0)
        grid.addWidget(self.email_receiver, 2, 1)
        grid.addWidget(self.same_receiver, 3, 1)
        grid.addWidget(self._note(
            "⚠ كلمة مرور التطبيقات <b>ليست</b> كلمة سرّ الإيميل العادية — 16 حرفًا تأخذها من حساب جوجل (الخطوات "
            "على اليسار). تُكتب هنا فقط وتُحفظ مشفّرة على هذا الجهاز، ولا تظهر بعد الحفظ؛ وفي «تعديل» اتركها "
            "فارغة لتبقى المحفوظة.", WARN_STYLE), 4, 0, 1, 2)
        grid.setColumnStretch(1, 1)

    def _build_status_box(self) -> QGroupBox:
        box = QGroupBox("حالة الإعدادات")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(14, 14, 14, 10)
        layout.setSpacing(8)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.whatsapp_card = MoveCard("الواتساب", GREEN)
        self.email_card = MoveCard("الإيميل", GREEN)
        cards.addWidget(self.whatsapp_card, 1)
        cards.addWidget(self.email_card, 1)
        layout.addLayout(cards)
        self.last_edit = QLabel(NOT_EDITED)
        self.last_edit.setStyleSheet(f"color:{TEXT_MUTED}; font-weight:800;")
        self.last_edit.setAlignment(RIGHT)
        layout.addWidget(self.last_edit)
        return box

    def _build_help_box(self) -> QGroupBox:
        box = QGroupBox("🔑 كيف تحصل على «كلمة مرور التطبيقات» (Gmail)؟")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(16, 16, 16, 10)
        layout.setSpacing(6)
        for i, step in enumerate(HELP_STEPS, 1):
            label = QLabel(f"{i}. {step}")
            label.setWordWrap(True)
            label.setAlignment(RIGHT)
            label.setTextFormat(Qt.RichText)
            layout.addWidget(label)
        layout.addStretch(1)
        return box

    # ---- العرض الحيّ ---------------------------------------------------------
    def _update_country(self) -> None:
        code = digits_only(self.country_code.text()).lstrip("+")
        if code.startswith("00"):
            code = code[2:]
        name = country_name(code)
        self.country_label.setText(f"— {name}" if name else "")
        number = digits_only(self.whatsapp_number.text())
        # الرقم بين علامتَي عزل اتجاه (LRI … PDI) حتى تبقى «+» أوّله في السطر العربي
        self.whatsapp_full.setText(f"يُرسَل إلى: \u2066+{code} {number}\u2069" if code and number else "")

    def _on_sender_changed(self) -> None:
        same = self.same_receiver.isChecked()
        if same:
            self.email_receiver.setText(self.email_sender.text().strip())
        self.email_receiver.setEnabled(self.mode in ("new", "edit") and not same)
        self._paint_password_state()

    def _paint_password_state(self) -> None:
        from app.services.realty_settings_service import has_password

        saved = has_password(self.email_sender.text().strip())
        color, bg, border = ((GREEN, "#ECFDF3", "#B7E4C7") if saved else ("#B45309", "#FFF7ED", "#FED7AA"))
        self.password_state.setText(PASSWORD_SAVED_TEXT if saved else PASSWORD_MISSING_TEXT)
        self.password_state.setStyleSheet(
            f"QLabel#passwordState {{ background:{bg}; color:{color}; border:1px solid {border}; border-radius:5px; "
            "padding:3px 10px; font-weight:900; }")
        editing = self.mode in ("new", "edit")
        self.app_password.setPlaceholderText(
            ("فارغة = تبقى المحفوظة" if saved else "الـ16 حرفًا من حساب جوجل") if editing
            else ("●●●● ●●●● ●●●● ●●●●" if saved else ""))

    def _paint_cards(self, record: dict | None) -> None:
        record = record or {}
        whatsapp_ok = self.service.whatsapp_ready(record)
        email_ok = self.service.email_ready(record)
        self._set_card(self.whatsapp_card, whatsapp_ok,
                       f"+{record.get('whatsapp_full')}" if whatsapp_ok else "الرقم غير محفوظ")
        if email_ok:
            sub = "لم يُجرَّب الإرسال بعد"
            if record.get("email_last_test_at") is not None:
                when = f"{record['email_last_test_at']:%d/%m %H:%M}"
                sub = (f"آخر تجربة ناجحة {when}" if record.get("email_last_test_ok")
                       else f"آخر تجربة فشلت {when}")
        elif record.get("email_sender") and not record.get("password_saved"):
            sub = "كلمة مرور التطبيقات غير محفوظة على هذا الجهاز"
        else:
            sub = "الإيميل غير مكتمل"
        failed = email_ok and record.get("email_last_test_at") is not None and not record.get("email_last_test_ok")
        self._set_card(self.email_card, email_ok and not failed, sub,
                       value="✗ فشلت التجربة" if failed else None)
        if failed and record.get("email_last_test_error"):
            self.email_card.setToolTip(record["email_last_test_error"])
        else:
            self.email_card.setToolTip("")

    @staticmethod
    def _set_card(card: MoveCard, ok: bool, sub: str, value: str | None = None) -> None:
        color, bg, border = ((GREEN, "#ECFDF3", "#B7E4C7") if ok else ("#B45309", "#FFF7ED", "#FED7AA"))
        card.setStyleSheet(f"QFrame#moveCard {{ background:{bg}; border:1px solid {border}; border-radius:10px; }}")
        card.value.setStyleSheet(f"color:{color}; font-size:20px; font-weight:900; background:transparent;")
        card.set(value or ("✓ مُعَدّ" if ok else "✗ غير مُعَدّ"), sub)

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def editable_widgets(self) -> list[QWidget]:
        return [self.country_code, self.whatsapp_number, self.email_sender, self.app_password,
                self.email_receiver, self.same_receiver]

    def fetch_rows(self, _keyword: str) -> list[dict]:
        return []

    def lookup_rows(self) -> list[dict]:
        return []

    def fetch_record(self, _record_id: Any) -> dict | None:
        return self.service.get()

    def load(self, _record_id: Any = None) -> bool:
        try:
            record = self.service.get()
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, "تعذّر تحميل الإعدادات", exc)
            return False
        if record is None:
            self.show_empty()
            return False
        self.current_id = 1
        self.current_record = record
        self.current_version = int(record["row_version"])
        self.fill_form(record)
        self.set_mode("view")
        return True

    def fill_form(self, record: dict) -> None:
        self.country_code.setText(record.get("whatsapp_country_code") or DEFAULT_COUNTRY_CODE)
        self.whatsapp_number.setText(record.get("whatsapp_number") or "")
        self.email_sender.setText(record.get("email_sender") or "")
        self.app_password.clear()
        self.email_receiver.setText(record.get("email_receiver") or "")
        sender = (record.get("email_sender") or "").strip().lower()
        receiver = (record.get("email_receiver") or "").strip().lower()
        self.same_receiver.blockSignals(True)
        self.same_receiver.setChecked(not sender or sender == receiver)
        self.same_receiver.blockSignals(False)
        if record.get("changed_by"):
            self.last_edit.setText(f"آخر تعديل: {record['changed_by']} — {record['changed_at']:%d/%m/%Y %H:%M}")
        else:
            self.last_edit.setText(f"آخر تعديل: {NOT_EDITED}")
        self._update_country()
        self._paint_cards(record)
        self._paint_password_state()

    def clear_form(self) -> None:
        for field in (self.whatsapp_number, self.email_sender, self.app_password, self.email_receiver):
            field.clear()
        self.country_code.setText(DEFAULT_COUNTRY_CODE)
        self._paint_cards(None)

    def collect(self) -> dict:
        return {"whatsapp_country_code": self.country_code.text(), "whatsapp_number": self.whatsapp_number.text(),
                "email_sender": self.email_sender.text(), "app_password": self.app_password.text(),
                "email_receiver": self.email_receiver.text(), "same_receiver": self.same_receiver.isChecked()}

    def save_record(self, payload: dict, _record_id: Any) -> Any:
        return self.service.save(payload, expected_version=self.current_version)

    def save(self) -> None:
        """التحقّق كلّه قبل سؤال الحفظ (الحقول وكلمة مرور التطبيقات)."""
        if self.mode in ("new", "edit"):
            try:
                self.service.check(self.collect())
            except BusinessError as exc:
                messages.show_error(self, "تعذّر الحفظ", exc)
                return
        super().save()

    def edit_record(self) -> None:
        if not self.can("edit"):
            return
        if self.load():
            self.set_mode("edit")

    def set_mode(self, mode: str) -> None:
        BaseScreen.set_mode(self, mode)
        editing = mode in ("new", "edit")
        self.email_receiver.setEnabled(editing and not self.same_receiver.isChecked())
        self.country_code.setPlaceholderText(DEFAULT_COUNTRY_CODE if editing else "")
        self.whatsapp_number.setPlaceholderText("الرقم بدون كود الدولة" if editing else "")
        self.email_sender.setPlaceholderText("example@gmail.com" if editing else "")
        self._paint_password_state()
        if editing:
            self.whatsapp_number.setFocus()

    def update_extra_buttons(self) -> None:
        idle = self.mode == "view"
        self.edit_button.setEnabled(idle and self.can("edit"))
        self.test_button.setEnabled(idle and self.service.email_ready(self.current_record))

    def refresh_screen(self) -> None:
        if self.mode == "view":
            self.load()

    def open_lookup(self) -> None:
        """لا بحث (F1): سجلّ واحد."""

    def cancel(self) -> None:
        if self.mode not in ("new", "edit"):
            return
        if not self.load():
            self.show_empty()

    def delete(self) -> None:
        """لا حذف: سجلّ واحد."""

    # ---- إيميل تجريبي ----------------------------------------------------------
    def send_test_email(self) -> None:
        if self.mode != "view":
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.service.send_test_email()
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            self.load()
            messages.show_error(self, "إيميل تجريبي", exc)
            return
        QApplication.restoreOverrideCursor()
        self.load()
        receiver = (self.current_record or {}).get("email_receiver", "")
        messages.info(self, "إيميل تجريبي", f"أُرسل الإيميل التجريبي إلى {receiver} — افتح الوارد للتأكّد.")


__all__ = ["RealtySettingsScreen"]
