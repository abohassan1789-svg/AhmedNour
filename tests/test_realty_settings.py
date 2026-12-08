"""اختبارات «إعدادات العقارات» — قسم العقارات (المرحلة 11، الخطوة 11-1) على قاعدة اختبار مؤقّتة.

* سجلّ واحد ``realty.settings``: كود الدولة (تلقائيًّا 974) ورقم الواتساب والمرسِل والمرسَل إليه.
* كلمة مرور التطبيقات **لا تُحفظ في القاعدة ولا في سجلّ التعديلات**: مشفّرة في ملف على الجهاز (هنا ملف مؤقّت).
* الإيميل التجريبي بخادم SMTP وهمي (لا اتصال حقيقي).
* القسم في الشريط تحت «التقارير» بخطّ فاصل، وكلّ ما يخصّه داخله.
"""

from __future__ import annotations

import smtplib

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_settings_service as rs
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, ConcurrentEditError, PermissionDenied
from app.services.navigation_service import menu_tree
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

PW = "abcd efgh ijkl mnop"           # قيمة اختبار (ليست كلمة مرور حقيقية)
PW_CLEAN = "abcdefghijklmnop"
VALID = {"whatsapp_country_code": "974", "whatsapp_number": "3312 3456", "email_sender": "box@gmail.com",
         "app_password": PW, "email_receiver": "", "same_receiver": True}


class FakeSMTP:
    """خادم SMTP وهمي يسجّل ما طُلب منه."""

    def __init__(self, log: list, fail: Exception | None = None) -> None:
        self.log, self.fail = log, fail

    def ehlo(self):  # noqa: ANN201
        self.log.append("ehlo")

    def starttls(self, context=None):  # noqa: ANN001, ANN201
        self.log.append("starttls")

    def login(self, user, password):  # noqa: ANN001, ANN201
        self.log.append(("login", user, password))
        if self.fail:
            raise self.fail

    def send_message(self, message):  # noqa: ANN001, ANN201
        self.log.append(("send", message["From"], message["To"], message["Subject"]))

    def quit(self):  # noqa: ANN201
        self.log.append("quit")


@pytest.fixture(autouse=True)
def secret_file(tmp_path, monkeypatch):
    path = tmp_path / "realty_mail.json"
    monkeypatch.setenv(rs.ENV_SECRET_PATH, str(path))
    return path


@pytest.fixture()
def env(qapp, temp_db, monkeypatch):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    shown: list[str] = []
    monkeypatch.setattr(messages, "ask_save", lambda _p: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, _text: True)
    monkeypatch.setattr(messages, "show_saved", lambda _p: shown.append("saved"))
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    monkeypatch.setattr(messages, "ask_conflict", lambda _p, exc: shown.append(str(exc)) or False)
    smtp_log: list = []
    state = {"fail": None}
    service = rs.RealtySettingsService(temp_db, smtp_factory=lambda h, p, t: smtp_log.append((h, p)) or FakeSMTP(
        smtp_log, state["fail"]))
    yield {"db": temp_db, "shown": shown, "service": service, "smtp": smtp_log, "state": state}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.realty_settings_screen import RealtySettingsScreen

    return RealtySettingsScreen(env["service"])


# ---- السجلّ والقسم -----------------------------------------------------------------
def test_section_alone_under_reports_with_separator():
    ids = [s.id for s in reg.SECTIONS]
    assert ids.index("realty") == ids.index("rep") + 1                 # تحت «التقارير»
    realty = reg.section("realty")
    assert realty.separated and not realty.bottom and realty.title == "العقارات"
    assert [s.id for s in reg.SECTIONS if s.separated] == ["realty"]
    codes = {r["permission_code"] for r in reg.build_permission_rows() if r["target_code"] == "realty_settings"}
    assert codes == {"realty.realty_settings.view", "realty.realty_settings.edit", "realty.realty_settings.save"}
    tree = {s["id"]: s for s in menu_tree()}
    assert tree["realty"]["separated"] and not tree["rep"]["separated"]
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "realty_settings" in SCREEN_FACTORIES
    assert FIELD_NAMES["whatsapp_country_code"] == "كود الدولة"
    assert "app_password" not in FIELD_NAMES


def test_rail_draws_a_separator_before_realty(qapp, monkeypatch):
    from PySide6.QtWidgets import QFrame

    from app.ui import main_window as mw

    class FakeAuth:
        def logout(self) -> None:
            pass

    SESSION.start({"id": 1, "username": "u", "full_name": "م", "job_title": "م", "is_admin": True,
                   "full_access": True}, set())
    window = mw.MainWindow(auth_service=FakeAuth(), factories={})
    try:
        separators = [f for f in window.findChildren(QFrame, "railLine") if f.accessibleName() == "فاصل قبل العقارات"]
        assert len(separators) == 1
        window.resize(1366, 768)
        window.show()
        qapp.processEvents()

        def top(widget):  # noqa: ANN001, ANN202
            return widget.mapTo(window, widget.rect().topLeft()).y()

        assert top(window._rail_buttons["rep"]) < top(separators[0]) < top(window._rail_buttons["realty"])
    finally:
        window._quitting = True
        window.close()
        SESSION.clear()


def test_migration_single_row_default_974_and_no_password_column(env):
    db = env["db"]
    rows = db.fetch_all("SELECT * FROM realty.settings")
    assert len(rows) == 1 and rows[0]["id"] == 1 and rows[0]["whatsapp_country_code"] == "974"
    cols = {r["column_name"] for r in db.fetch_all(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'realty' AND table_name = 'settings'")}
    assert not any("password" in c for c in cols)
    with pytest.raises(Exception):
        db.execute("INSERT INTO realty.settings (id) VALUES (2)")      # سجلّ واحد فقط
    # لا تمسّ جداول القسم أيّ مخطّط قائم
    schemas = {r["table_schema"] for r in db.fetch_all(
        "SELECT DISTINCT table_schema FROM information_schema.tables WHERE table_name = 'settings'")}
    assert schemas == {"realty"}


# ---- التحقّق ------------------------------------------------------------------------
def test_cleaning_rules():
    assert rs.clean_country_code("+974") == "974" and rs.clean_country_code("00974") == "974"
    assert rs.clean_country_code("٩٧٤") == "974"
    assert rs.clean_number("3312-3456") == "33123456" and rs.clean_number("٣٣١٢ ٣٤٥٦") == "33123456"
    with pytest.raises(BusinessError, match="كود الدولة مطلوب"):
        rs.clean_country_code(" ")
    with pytest.raises(BusinessError, match="أرقام فقط"):
        rs.clean_country_code("97a")
    with pytest.raises(BusinessError, match="أرقام فقط بدون كود الدولة"):
        rs.clean_number("33x")
    with pytest.raises(BusinessError, match="ليس إيميلًا صحيحًا"):
        rs.clean_email("box@", "المرسِل", rs.SENDER_REQUIRED)
    assert rs.clean_password(PW) == PW_CLEAN
    with pytest.raises(BusinessError, match="16 حرفًا"):
        rs.clean_password("short")
    assert rs.smtp_server("A@Gmail.com")[:2] == ("smtp.gmail.com", 587)
    with pytest.raises(BusinessError, match="غير مدعوم"):
        rs.smtp_server("a@company.qa")
    assert rs.country_name("974") == "قطر"


def test_password_required_on_this_machine(env):
    service = env["service"]
    with pytest.raises(BusinessError, match="كلمة مرور التطبيقات مطلوبة"):
        service.save({**VALID, "app_password": ""})


# ---- الحفظ وكلمة المرور -------------------------------------------------------------
def test_save_stores_password_encrypted_on_machine_not_in_db(env, secret_file):
    service, db = env["service"], env["db"]
    version = service.get()["row_version"]
    service.save(VALID, expected_version=version)
    record = service.get()
    assert record["whatsapp_number"] == "33123456" and record["whatsapp_full"] == "97433123456"
    assert record["email_sender"] == record["email_receiver"] == "box@gmail.com"     # المرسَل إليه = المرسِل
    assert record["password_saved"] and record["provider"] == "Gmail" and record["country_name"] == "قطر"
    assert record["changed_by"] == ADMIN
    text = secret_file.read_text(encoding="utf-8")
    assert PW_CLEAN not in text and "dpapi:" in text                       # مشفّرة، لا نصّ صريح
    assert rs.saved_password("BOX@gmail.com") == PW_CLEAN
    # ولا أثر لها في القاعدة ولا في سجلّ التعديلات
    dump = str(db.fetch_all("SELECT details FROM sec.audit_log WHERE entity = 'realty.settings'"))
    assert PW_CLEAN not in dump and "abcd" not in dump
    # التعديل دون كلمة مرور يُبقي المحفوظة
    service.save({**VALID, "app_password": "", "whatsapp_country_code": "966"},
                 expected_version=record["row_version"])
    assert service.get()["whatsapp_country_code"] == "966" and rs.saved_password("box@gmail.com") == PW_CLEAN
    # تغيير المرسِل يُلزم بكلمة مرور جديدة
    with pytest.raises(BusinessError, match="مطلوبة"):
        service.save({**VALID, "app_password": "", "email_sender": "other@gmail.com"})


def test_separate_receiver_and_concurrency(env):
    service = env["service"]
    version = service.get()["row_version"]
    service.save({**VALID, "same_receiver": False, "email_receiver": "me@outlook.com"}, expected_version=version)
    assert service.get()["email_receiver"] == "me@outlook.com"
    with pytest.raises(ConcurrentEditError):
        service.save(VALID, expected_version=version)                    # بإصدار قديم: سبقه حفظ آخر


def test_permissions(env):
    service = env["service"]
    SESSION.clear()
    with pytest.raises(PermissionDenied):
        service.get()
    with pytest.raises(PermissionDenied):
        service.save(VALID)


# ---- الإيميل التجريبي ---------------------------------------------------------------
def test_send_test_email_success_and_failure(env):
    service, log = env["service"], env["smtp"]
    with pytest.raises(BusinessError, match="أكمل إعدادات الإيميل"):
        service.send_test_email()
    service.save(VALID, expected_version=service.get()["row_version"])
    service.send_test_email()
    assert ("smtp.gmail.com", 587) in log and "starttls" in log
    assert ("login", "box@gmail.com", PW_CLEAN) in log
    assert any(isinstance(x, tuple) and x[0] == "send" and x[2] == "box@gmail.com" for x in log)
    record = service.get()
    assert record["email_last_test_ok"] is True and record["email_last_test_at"] is not None
    env["state"]["fail"] = smtplib.SMTPAuthenticationError(535, b"bad")
    with pytest.raises(BusinessError, match="رفض الإيميل الدخول"):
        service.send_test_email()
    record = service.get()
    assert record["email_last_test_ok"] is False and "كلمة مرور التطبيقات" in record["email_last_test_error"]


# ---- الشاشة -------------------------------------------------------------------------
def test_screen_view_edit_save_and_cards(env):
    screen = make_screen(env)
    try:
        assert screen.mode == "view" and screen.country_code.text() == "974"
        assert screen.country_label.text() == "— قطر"
        assert not screen.new_button.isVisible() and not screen.delete_button.isVisible()
        assert screen.whatsapp_card.value.text() == "✗ غير مُعَدّ"
        assert not screen.test_button.isEnabled()                       # الإيميل غير مكتمل
        assert not screen.whatsapp_number.isEnabled()
        screen.edit_record()
        assert screen.mode == "edit" and screen.whatsapp_number.isEnabled()
        assert not screen.email_receiver.isEnabled()                    # «المرسَل إليه هو المرسِل نفسه»
        screen.whatsapp_number.setText("33123456")
        screen.email_sender.setText("box@gmail.com")
        assert screen.email_receiver.text() == "box@gmail.com"
        assert screen.whatsapp_full.text() == "يُرسَل إلى: \u2066+974 33123456\u2069"
        screen.save()                                                   # دون كلمة مرور ← خطأ
        assert screen.mode == "edit" and "مطلوبة" in env["shown"][-1]
        screen.app_password.setText(PW)
        screen.save()
        assert screen.mode == "view" and "saved" in env["shown"]
        assert screen.app_password.text() == ""                         # لا تظهر بعد الحفظ
        assert screen.password_state.text() == "🔒 محفوظة مشفّرة على هذا الجهاز"
        assert screen.whatsapp_card.value.text() == "✓ مُعَدّ"
        assert screen.email_card.value.text() == "✓ مُعَدّ" and "لم يُجرَّب" in screen.email_card.sub.text()
        assert screen.test_button.isEnabled()
        screen.send_test_email()
        assert "أُرسل الإيميل التجريبي" in env["shown"][-1]
        assert "آخر تجربة ناجحة" in screen.email_card.sub.text()
        assert screen.last_edit.text().startswith(f"آخر تعديل: {ADMIN}")
    finally:
        screen.close()


def test_screen_separate_receiver_and_country_change(env):
    screen = make_screen(env)
    try:
        screen.edit_record()
        screen.country_code.setText("00966")
        assert screen.country_label.text() == "— السعودية"
        screen.whatsapp_number.setText("501234567")
        screen.email_sender.setText("box@gmail.com")
        screen.same_receiver.setChecked(False)
        assert screen.email_receiver.isEnabled()
        screen.email_receiver.setText("me@yahoo.com")
        screen.app_password.setText(PW)
        screen.save()
        record = env["service"].get()
        assert record["whatsapp_country_code"] == "966" and record["email_receiver"] == "me@yahoo.com"
        assert not screen.same_receiver.isChecked()
    finally:
        screen.close()


def test_screen_failed_test_email_card(env):
    env["service"].save(VALID, expected_version=env["service"].get()["row_version"])
    env["state"]["fail"] = OSError("no network")
    screen = make_screen(env)
    try:
        screen.send_test_email()
        assert "تعذّر الاتصال" in env["shown"][-1]
        assert screen.email_card.value.text() == "✗ فشلت التجربة"
        assert "تعذّر الاتصال" in screen.email_card.toolTip()
    finally:
        screen.close()
