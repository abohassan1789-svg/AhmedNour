"""اختبارات «جرس الإشعارات» — قسم العقارات (المرحلة 11، الخطوة 11-5) على قاعدة اختبار مؤقّتة.

* الرقم الأحمر = متأخر + مستحقّ اليوم + نبّه الآن (دون ما عُلِّم «تمّ»)، و«قريبًا» خارج العدد.
* البحث بتاريخ التنبيه بين تاريخين، و«المتبقي» = N يومًا فأقلّ (قرار المستخدم)، والتصفية بالحالة.
* «✓ تمّ» و«إرجاع» (السكريبت 0010) دون مساس بجدول الإشعارات، ويعود الإشعار إن تغيّر تاريخ استحقاقه.
* الإيميل بملف PDF مرفق (خادم SMTP وهمي)، ورقم الواتساب ونصّ الرسالة، والصلاحيات.
* الواجهة: الجرس في الشريط العلوي، واللوحة، والتحديث الفوري بعد الحفظ في «تكويد العقارات»، وملف الـPDF.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_bell_service as rb
from app.services import realty_property_service as rp
from app.services import realty_settings_service as rs
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

TODAY = dt.date.today()
D = dt.timedelta
PW = "abcd efgh ijkl mnop"


class FakeSMTP:
    def __init__(self, log: list) -> None:
        self.log = log

    def ehlo(self):  # noqa: ANN201
        self.log.append("ehlo")

    def starttls(self, context=None):  # noqa: ANN001, ANN201
        self.log.append("starttls")

    def login(self, user, password):  # noqa: ANN001, ANN201
        self.log.append(("login", user, password))

    def send_message(self, message):  # noqa: ANN001, ANN201
        self.log.append(message)

    def quit(self):  # noqa: ANN201
        self.log.append("quit")


@pytest.fixture(autouse=True)
def secret_file(tmp_path, monkeypatch):
    path = tmp_path / "realty_mail.json"
    monkeypatch.setenv(rs.ENV_SECRET_PATH, str(path))
    monkeypatch.setenv("AHN_REALTY_PDF_DIR", str(tmp_path / "RealtyAlerts"))
    return path


@pytest.fixture()
def env(qapp, temp_db, monkeypatch):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    shown: list[str] = []
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, _text: True)
    yield {"db": temp_db, "shown": shown, "props": rp.RealtyPropertyService(temp_db),
           "bell": rb.RealtyBellService(temp_db)}
    SESSION.clear()


def line(text, due, days=0):  # noqa: ANN001, ANN201
    return {"description": text, "due_date": due, "alert_days": days}


def seed(env):  # noqa: ANN001, ANN201
    """عقاران وإشعاراتهما بحالاتها كلّها."""
    props = env["props"]
    a = props.save({"property_code": "RE-3", "property_name": "عمارة الوعب", "property_type": "عمارة سكنية"}, [
        line("كهرماء", TODAY - D(7), 10),          # متأخر
        line("التأمين", TODAY + D(2), 5),          # نبّه الآن — باقٍ يومان
        line("المصعد", TODAY + D(33), 7),          # قريبًا
        line("الدفاع المدني", TODAY + D(200), 30),  # لم يحِن
    ])
    b = props.save({"property_code": "RE-7", "property_name": "فيلا اللقطيفية", "property_type": "فيلا"}, [
        line("الحراسة", TODAY),                    # مستحقّ اليوم
        line("الرخصة", TODAY + D(4), 10),          # نبّه الآن — باقٍ 4 أيام
        line("الإنترنت", TODAY + D(3)),            # قريبًا (لم يدخل التنبيه) — باقٍ 3 أيام
    ])
    return a, b


def by_text(rows):  # noqa: ANN001, ANN201
    return [r["description"] for r in rows]


# ---- السجلّ والسكريبت ----------------------------------------------------------------
def test_registered_with_permissions():
    assert [t.code for t in reg.section("realty").targets()] == ["realty_customers", "realty_properties", "realty_leases",
                                                                 "realty_reminders", "realty_leases_report",
                                                                 "realty_alerts_report", "realty_bell",
                                                                 "realty_settings"]
    codes = {r["permission_code"] for r in reg.build_permission_rows() if r["target_code"] == "realty_bell"}
    assert codes == {f"realty.realty_bell.{a}" for a in ("view", "edit", "print", "export")}


def test_migration_adds_only_dismissals_table(env):
    db = env["db"]
    tables = {r["table_name"] for r in db.fetch_all(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'realty'")}
    assert "reminder_dismissals" in tables
    cols = {r["column_name"] for r in db.fetch_all(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'realty' "
        "AND table_name = 'property_reminders'")}
    assert cols == {"id", "property_id", "line_no", "description", "due_date", "alert_days"}   # لم يُمسّ


# ---- التصنيف والعدد ------------------------------------------------------------------
def test_bell_count_and_default_list(env):
    seed(env)
    data = env["bell"].load()
    # الرقم الأحمر: كهرماء (متأخر) + الحراسة (اليوم) + التأمين والرخصة (نبّه الآن)
    assert data["bell"] == 4 == env["bell"].count()
    assert by_text(data["rows"]) == ["كهرماء", "الحراسة", "التأمين", "الرخصة", "الإنترنت", "المصعد"]
    assert data["counts"]["all"] == 6 and data["counts"]["soon"] == 2 and data["counts"]["later"] == 0
    first = data["rows"][0]
    assert first["status"] == "late" and first["left_text"] == "متأخر 7 أيام"
    assert first["property_code"] == "RE-3" and first["alert_date"] == TODAY - D(17)
    assert data["rows"][1]["left_text"] == "الاستحقاق اليوم"
    assert data["rows"][2]["left_text"] == "الاستحقاق بعد يومين"                 # «نبّه الآن»
    assert data["rows"][4]["left_text"] == "التنبيه بعد 3 أيام"                  # «قريبًا» على تاريخ التنبيه


def test_status_filter(env):
    seed(env)
    rows = env["bell"].load(rb.BellFilter(status="alert"))["rows"]
    assert by_text(rows) == ["التأمين", "الرخصة"]


def test_search_by_alert_date_range_includes_not_yet(env):
    seed(env)
    f = rb.BellFilter(alert_from=TODAY + D(150), alert_to=TODAY + D(180))
    rows = env["bell"].load(f)["rows"]
    assert by_text(rows) == ["الدفاع المدني"]                  # تاريخ تنبيهه بعد 170 يومًا (لم يحِن)
    f = rb.BellFilter(alert_from=TODAY - D(20), alert_to=TODAY - D(5))
    assert set(by_text(env["bell"].load(f)["rows"])) == {"كهرماء", "الرخصة"}
    with pytest.raises(BusinessError, match="بعد"):
        env["bell"].load(rb.BellFilter(alert_from=TODAY, alert_to=TODAY - D(1)))


def test_days_left_on_alert_date_n_or_less(env):
    """«خلال N يومًا» = من اليوم إلى N: ما بلغ تاريخ تنبيهه أو يبلغه خلالها ولم يفت استحقاقه (طلب المستخدم
    2026-12-09: «نبّه الآن» يظهر فيه، لا ما يبدأ تنبيهه خلال الفترة وحده)؛ والمتأخر لا يدخل."""
    seed(env)
    now = ["الحراسة", "التأمين", "الرخصة"]                      # مستحقّ اليوم + نبّه الآن (الاستحقاق بعد يومين و4)
    assert by_text(env["bell"].load(rb.BellFilter(days_left=0))["rows"]) == now
    assert by_text(env["bell"].load(rb.BellFilter(days_left=2))["rows"]) == now
    assert by_text(env["bell"].load(rb.BellFilter(days_left=4))["rows"]) == now + ["الإنترنت"]   # تنبيهه بعد 3


def test_user_case_alert_six_days_before(env):
    """الاستحقاق بعد 7 أيام والتنبيه قبله بـ6 ← تاريخ التنبيه غدًا: «التنبيه بعد يوم واحد»، ويدخل الجرس غدًا."""
    env["props"].save({"property_code": "RE-1", "property_name": "ع", "property_type": "شقة"},
                      [line("تجديد", TODAY + D(7), 6)])
    bell = env["bell"]
    row = bell.load()["rows"][0]
    assert row["alert_date"] == TODAY + D(1) and row["status"] == "soon"
    assert row["left_text"] == "التنبيه بعد يوم واحد" and row["days_left"] == 1
    assert bell.count() == 0
    assert by_text(bell.load(rb.BellFilter(days_left=1))["rows"]) == ["تجديد"]
    assert bell.count(today=TODAY + D(1)) == 1                     # يوم التنبيه ← الرقم الأحمر
    later = bell.load(today=TODAY + D(1))["rows"][0]
    assert later["status"] == "alert" and later["left_text"] == "الاستحقاق بعد 6 أيام"
    with pytest.raises(BusinessError):
        rb.BellFilter(days_left=-1).check()


def test_describe_filter():
    f = rb.BellFilter(alert_from=dt.date(2026, 12, 1), alert_to=dt.date(2026, 12, 31), days_left=2, status="alert")
    text = f.describe()
    assert "من 01/12/2026 إلى 31/12/2026" in text and "يومين فأقلّ" in text and "نبّه الآن" in text
    assert "الكلّ" in rb.BellFilter().describe()


# ---- «✓ تمّ» و«إرجاع» ----------------------------------------------------------------
def test_dismiss_and_restore(env):
    seed(env)
    bell = env["bell"]
    late = bell.load()["rows"][0]
    bell.dismiss(late["id"])
    data = bell.load()
    assert data["bell"] == 3 and data["dismissed"] == 1 and "كهرماء" not in by_text(data["rows"])
    done = bell.load(rb.BellFilter(dismissed=True))["rows"]
    assert by_text(done) == ["كهرماء"] and done[0]["dismissed_by_user"] == ADMIN
    audit = env["db"].fetch_one("SELECT action, entity FROM sec.audit_log WHERE entity = 'realty.reminder_dismissals'")
    assert audit["action"] == "create"
    bell.restore(done[0]["id"])
    assert bell.load()["bell"] == 4


def test_dismiss_survives_property_resave_and_returns_on_new_due(env):
    a, _b = seed(env)
    bell, props = env["bell"], env["props"]
    late = bell.load()["rows"][0]
    bell.dismiss(late["id"])
    current = props.get(a)
    lines = props.reminders(a)
    props.save(current, lines, a, expected_version=current["row_version"])   # إعادة الحفظ تُعيد كتابة السطور
    assert bell.count() == 3                                               # فيبقى «تمّ»
    current = props.get(a)
    lines = props.reminders(a)
    lines[0]["due_date"] = TODAY - D(1)                                     # تغيّر الاستحقاق ← يعود
    props.save(current, lines, a, expected_version=current["row_version"])
    assert bell.count() == 4


def test_dismiss_missing_item(env):
    seed(env)
    with pytest.raises(BusinessError, match="غير موجود"):
        env["bell"].dismiss(999999)


# ---- الإرسال -------------------------------------------------------------------------
def configure(env, number="55123456"):  # noqa: ANN001, ANN201
    s = rs.RealtySettingsService(env["db"])
    row = s.get()
    s.save({"whatsapp_country_code": "974", "whatsapp_number": number, "email_sender": "box@gmail.com",
            "app_password": PW, "same_receiver": True}, expected_version=row["row_version"])


def test_whatsapp_number_and_message(env):
    with pytest.raises(BusinessError, match="رقم الواتساب"):
        env["bell"].whatsapp_number()
    configure(env)
    assert env["bell"].whatsapp_number() == "97455123456"
    seed(env)
    text = rb.summary_text(env["bell"].load()["rows"])
    assert "متأخر: 1" in text and "مستحقّ اليوم: 1" in text and "نبّه الآن: 2" in text and "قريبًا: 2" in text


def test_send_email_with_pdf(env, tmp_path):
    seed(env)
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    log: list = []
    bell = rb.RealtyBellService(env["db"], smtp_factory=lambda h, p, t: log.append((h, p)) or FakeSMTP(log))
    rows = bell.load()["rows"]
    with pytest.raises(BusinessError, match="الإيميل"):
        bell.send_email(pdf, rows)
    configure(env)
    assert bell.send_email(pdf, rows) == "box@gmail.com"
    assert log[0] == ("smtp.gmail.com", 587) and ("login", "box@gmail.com", "abcdefghijklmnop") in log
    message = next(x for x in log if hasattr(x, "get_payload"))
    assert "4 تحتاج انتباهك" in message["Subject"]
    files = [p for p in message.iter_attachments()]
    assert len(files) == 1 and files[0].get_filename() == "a.pdf"
    assert files[0].get_payload(decode=True) == b"%PDF-1.4 test"
    with pytest.raises(BusinessError, match="لا إشعارات"):
        bell.send_email(pdf, [])


def test_permissions_without_bell(env):
    seed(env)
    user = dict(SESSION.user, is_admin=False, full_access=False)
    SESSION.start(user, {"realty.realty_bell.view"})            # عرض فقط: لا «تمّ» ولا إرسال
    assert env["bell"].count() == 4
    with pytest.raises(PermissionDenied):
        env["bell"].dismiss(1)
    with pytest.raises(PermissionDenied):
        env["bell"].whatsapp_number()
    SESSION.start(user, {"realty.realty_properties.view"})      # بلا صلاحية الجرس
    with pytest.raises(PermissionDenied):
        env["bell"].count()
    with pytest.raises(PermissionDenied):
        env["bell"].dismiss(1)


# ---- الواجهة -------------------------------------------------------------------------
class FakeAuth:
    def current_user_photo(self):  # noqa: ANN201
        return None

    def logout(self) -> None:
        pass


@pytest.fixture()
def window(env, qapp, monkeypatch):
    from app.ui import main_window as mw

    infos: list = []
    monkeypatch.setattr(mw, "_info", lambda _p, title, text, *_a: infos.append((title, text)))
    opened: list = []

    def factory():  # noqa: ANN202
        from app.ui.screens.realty_properties_screen import RealtyPropertiesScreen

        screen = RealtyPropertiesScreen(env["props"])
        opened.append(screen)
        return screen

    win = mw.MainWindow(auth_service=FakeAuth(), factories={"realty_properties": factory},
                        bell_service_factory=lambda: rb.RealtyBellService(env["db"]))
    win.resize(1366, 768)
    win.show()
    qapp.processEvents()
    win.infos, win.opened = infos, opened
    yield win
    for w in list(win.open_windows.values()):
        w.close()
    win._quitting = True
    win.close()


def pump(qapp, times=3):  # noqa: ANN001, ANN201
    for _ in range(times):
        qapp.processEvents()


def test_bell_in_top_bar_next_to_user(window, env, qapp):
    seed(env)
    window.bell.refresh()
    assert window.bell.count == 4 and window.bell.badge.isVisible() and window.bell.badge.text() == "4"
    assert window.bell.button.property("hot") is True
    bar = window.top_bar.layout()
    widgets = [bar.itemAt(i).widget() for i in range(bar.count())]
    assert widgets.index(window.bell) + 1 == widgets.index(window.user_header)   # بجانب بيانات المستخدم


def test_bell_grey_without_items(window, qapp):
    window.bell.refresh()
    assert window.bell.count == 0 and not window.bell.badge.isVisible()
    assert window.bell.button.property("hot") is False


def test_panel_lists_filters_and_dismiss(window, env, qapp):
    seed(env)
    window.bell.refresh()
    window.toggle_bell()
    pump(qapp)
    panel = window.bell_panel
    assert panel.isVisible() and [r["description"] for r in panel.rows] == [
        "كهرماء", "الحراسة", "التأمين", "الرخصة", "الإنترنت", "المصعد"]
    assert panel.count_label.text() == "4 تحتاج انتباهك"
    assert panel.status_buttons["alert"].text().endswith("نبّه الآن 2")
    panel.set_days(4)                                              # خلال 4 أيام (و«نبّه الآن» منها)
    assert [r["description"] for r in panel.rows] == ["الحراسة", "التأمين", "الرخصة", "الإنترنت"]
    panel.set_days(None)
    panel.from_edit.set_value(TODAY + D(150))
    panel.to_edit.set_value(TODAY + D(180))
    panel.search()
    assert [r["description"] for r in panel.rows] == ["الدفاع المدني"]
    panel.clear_search()
    panel.set_status("late")
    assert [r["description"] for r in panel.rows] == ["كهرماء"]
    panel.dismiss(panel.rows[0])
    pump(qapp, 5)
    assert window.bell.count == 3                                  # يتحدّث الجرس فورًا
    panel.toggle_dismissed()
    assert [r["description"] for r in panel.rows] == ["كهرماء"]
    panel.restore(panel.rows[0])
    pump(qapp, 5)
    assert window.bell.count == 4
    window.toggle_bell()
    assert not panel.isVisible()


def test_saving_reminders_updates_bell_instantly(window, env, qapp):
    window.bell.refresh()
    assert window.bell.count == 0
    from app.ui.screens.realty_properties_screen import RealtyPropertiesScreen

    screen = RealtyPropertiesScreen(env["props"])
    try:
        screen.save_record({"property_code": "RE-1", "property_name": "ع", "property_type": "شقة",
                            "lines": [line("فاتورة", TODAY)]}, None)
        pump(qapp, 5)
        assert window.bell.count == 1                              # دون انتظار الدقائق الخمس
    finally:
        screen.close()


def test_open_property_from_bell(window, env, qapp):
    a, _b = seed(env)
    window.open_bell()
    pump(qapp)
    row = next(r for r in window.bell_panel.rows if r["property_id"] == a)
    window.bell_panel._open(row)
    pump(qapp)
    screen = window.opened[-1]
    assert screen.current_id == a and not window.bell_panel.isVisible()


def test_menu_item_opens_the_bell(window, env, qapp):
    assert window.open_screen("realty_bell") is None
    pump(qapp)
    assert window.bell_panel.isVisible()


def test_pdf_document_like_reports(window, env, qapp, tmp_path):
    from app.ui.common.report_print import render_page_image, write_pdf
    from app.ui.screens.realty_bell import build_document

    seed(env)
    window.open_bell()
    panel = window.bell_panel
    doc = build_document(panel.rows, panel.filter, "مدير")
    assert doc.title == "إشعارات العقارات" and len(doc.cards) == 5 and len(doc.rows) == 6
    assert [c.title for c in doc.columns] == ["م", "كود العقار", "اسم العقار", "نوع العقار", "بيان الإشعار",
                                              "تاريخ التنبيه", "تاريخ الاستحقاق", "المتبقي", "الحالة"]
    assert doc.rows[0][1] == "RE-3" and doc.rows[0][7] == "‏متأخر 7 أيام" and doc.rows[0][8] == "متأخر"
    path = tmp_path / "x.pdf"
    write_pdf(doc, path)
    assert path.read_bytes()[:4] == b"%PDF"
    assert not render_page_image(doc).isNull()


def test_send_buttons(window, env, qapp, monkeypatch):
    seed(env)
    configure(env)
    window.open_bell()
    panel = window.bell_panel
    calls: list = []
    panel.send_whatsapp_handler = lambda number, text, path: calls.append((number, text, path))
    assert panel.send_whatsapp()
    number, text, path = calls[0]
    assert number == "97455123456" and "متأخر: 1" in text and path.name.startswith("Realty_Alerts_")
    assert path.parent == rb.pdf_folder()                          # محفوظ في مجلّد البرنامج
    assert path.read_bytes()[:4] == b"%PDF"
    sent: list = []
    monkeypatch.setattr(panel.service, "send_email", lambda p, rows: sent.append((p, len(rows))) or "box@gmail.com")
    window.open_bell()
    assert panel.send_email() and sent[0][1] == 6
    assert any("box@gmail.com" in s for s in env["shown"])


def test_toast_once_after_login(window, env, qapp):
    seed(env)
    window.bell.refresh()
    window._show_toast()
    assert window.bell_toast.isVisible() and "4" in window.bell_toast.text.text()
    window.bell_toast.hide()
    window._show_toast()
    assert not window.bell_toast.isVisible()                       # مرّة واحدة فقط


def test_whatsapp_url():
    from app.ui.common.whatsapp_web import send_url

    url = send_url("974 5512-3456", "إشعارات العقارات\nسطر")
    assert url.startswith("https://web.whatsapp.com/send?phone=97455123456&text=")
    assert "%0A" in url and " " not in url


# ---- خطوات واتساب ويب (بلا متصفّح) -----------------------------------------------------------
class FakePage:
    """صفحة واتساب وهمية: تحاكي ما يُرجعه فحص الصفحة، وتسجّل ما نُفِّذ فيها."""

    def __init__(self, name: str) -> None:
        import json as _json

        self.json, self.name = _json, name
        self.state = {"qr": True, "compose": False, "composeText": "", "send": 0, "preview": False,
                      "mainText": "", "pending": False, "dialog": ""}
        self.attached = 0
        self.clicked = 0

    def run(self, js, cb):  # noqa: ANN001, ANN201
        from app.ui.common import whatsapp_web as ww

        if js is ww._PROBE_JS:
            cb(self.json.dumps(self.state))
        elif js is ww._CLICK_SEND_JS:
            self.clicked += 1
            if self.state["composeText"]:                     # إرسال النصّ
                self.state.update(composeText="", mainText=self.state["mainText"] + " نصّ الملخّص")
            elif self.state["preview"]:                       # إرسال المعاينة ← يظهر الملف في المحادثة
                self.state.update(preview=False, send=0, mainText=self.state["mainText"] + " " + self.name)
            cb(True)
        elif "DataTransfer" in js:
            self.attached += 1
            self.state.update(preview=True, send=1)          # تظهر معاينة الملف وزرّ «إرسال» فيها
            cb("pasted")
        else:
            cb(True)


def run_flow(page, flow, ticks=40):  # noqa: ANN001, ANN201
    for _ in range(ticks):
        if not flow.running:
            break
        flow.tick()


def test_whatsapp_flow_attaches_once_and_sends_by_itself(tmp_path):
    from app.ui.common.whatsapp_web import SendFlow

    pdf = tmp_path / "Realty_Alerts_2026-12-08_101500.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    page = FakePage(pdf.name)
    said, ended = [], []
    flow = SendFlow("97455123456", "ملخّص", pdf, page.run, lambda t, k: said.append(t),
                    lambda r, why: ended.append((r, why)))
    run_flow(page, flow, 3)
    assert flow.state == "login" and "QR" in said[-1]
    page.state.update(qr=False, compose=True, composeText="ملخّص")   # بعد مسح الرمز: المحادثة والنصّ جاهز
    run_flow(page, flow)
    assert ended and ended[0][0] == "sent"
    assert page.attached == 1                                    # ملف واحد فقط
    assert page.clicked == 2                                     # «إرسال» النصّ ثمّ «إرسال» الملف — دون تدخّل


def test_whatsapp_flow_preview_without_button_uses_enter(tmp_path):
    from app.ui.common import whatsapp_web as ww

    pdf = tmp_path / "f.pdf"
    pdf.write_bytes(b"%PDF")
    page = FakePage(pdf.name)
    page.state.update(qr=False, compose=True)
    enters: list = []
    original = page.run

    def run(js, cb):  # noqa: ANN001, ANN202
        if "DataTransfer" in js:
            page.attached += 1
            page.state.update(preview=True, send=0)              # معاينة بلا زرّ ظاهر
            return cb("pasted")
        if js is ww._ENTER_JS:
            enters.append(1)
            page.state.update(preview=False, mainText=pdf.name)
            return cb(True)
        return original(js, cb)

    ended: list = []
    flow = ww.SendFlow("974", "", pdf, run, lambda t, k: None, lambda r, why: ended.append(r))
    flow.state = "text_sent"
    run_flow(page, flow)
    assert ended == ["sent"] and page.attached == 1 and enters


def test_whatsapp_invalid_number(tmp_path):
    from app.ui.common.whatsapp_web import SendFlow

    pdf = tmp_path / "f.pdf"
    pdf.write_bytes(b"%PDF")
    page = FakePage(pdf.name)
    page.state.update(qr=False, dialog="Phone number shared via url is invalid.")
    ended: list = []
    flow = SendFlow("974", "", pdf, page.run, lambda t, k: None, lambda r, why: ended.append((r, why)))
    run_flow(page, flow)
    assert ended[0][0] == "failed" and "ليس على واتساب" in ended[0][1]


def test_panel_opens_centered_with_shade(window, env, qapp):
    """من الجرس أو من قسم العقارات: نافذة منبثقة في وسط الواجهة (طلب المستخدم)، والنقر خارجها يُغلقها."""
    seed(env)
    window.open_screen("realty_bell")
    pump(qapp)
    panel, host = window.bell_panel, window.centralWidget()
    assert panel.isVisible() and panel.shade.isVisible()
    assert abs(panel.geometry().center().x() - host.rect().center().x()) <= 2
    assert abs(panel.geometry().center().y() - host.rect().center().y()) <= 2
    assert panel.width() > 900
    window.toggle_bell()
    assert not panel.isVisible() and not panel.shade.isVisible()


def test_alert_date_list_brings_today(window, env, qapp):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    window.open_bell()
    pump(qapp)
    edit = window.bell_panel.from_edit
    assert edit.value() is None
    QTest.mouseClick(edit, Qt.LeftButton, pos=QPoint(edit.width() - 8, edit.height() // 2))
    pump(qapp)
    assert edit.value() == TODAY                                   # فتح القائمة يجيب تاريخ اليوم
    popup = edit.calendarWidget()
    popup.window().hide()


def test_search_period_from_today_includes_alert_now(env):
    """طلب المستخدم 2026-12-09: البحث بفترة يجيب كلّ ما يقع فيها — ومنه «نبّه الآن» الذي بدأ تنبيهه قبلها."""
    seed(env)
    rows = env["bell"].load(rb.BellFilter(alert_from=TODAY, alert_to=TODAY + D(7)))["rows"]
    assert by_text(rows) == ["الحراسة", "التأمين", "الرخصة", "الإنترنت"]
    rows = env["bell"].load(rb.BellFilter(alert_from=TODAY + D(5), alert_to=TODAY + D(40)))["rows"]
    assert by_text(rows) == ["المصعد"]                         # تنبيهه بعد 26 يومًا واستحقاقه بعد 33


def test_panel_refresh_button_and_reopen_resets_search(window, env, qapp):
    """«⟳ تحديث» في اللوحة يحدّث القائمة والرقم الأحمر معًا، وكلّ فتح للّوحة يبدأ من «الكلّ»."""
    window.bell.refresh()
    window.open_bell()
    pump(qapp)
    panel = window.bell_panel
    assert panel.refresh_button.text() == "⟳ تحديث" and panel.rows == []
    panel.set_days(2)
    seed(env)                                                      # حُفظ من مكان آخر (بلا إشعار فوريّ)
    assert window.bell.count == 0
    panel.refresh_button.click()
    assert window.bell.count == 4 and by_text(panel.rows) == ["الحراسة", "التأمين", "الرخصة"]
    window.toggle_bell()
    window.open_bell()                                             # فتح جديد ← «الكلّ»
    pump(qapp)
    assert panel.filter.days_left is None and panel.days_buttons[None].isChecked()
    assert len(panel.rows) == 6
    window.toggle_bell()
