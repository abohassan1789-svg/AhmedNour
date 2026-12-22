"""اختبارات «التذكيرات والإشعارات» — قسم العقارات (المرحلة 11، الخطوة 11-4) على قاعدة اختبار مؤقّتة.

* بنود المستخدم (2026-12-08): رقم تلقائي ``RM-n`` · البيان · العقار اختياري (الفارغ = عامّ) · النوع من قائمة تُعدَّل ·
  الاستحقاق · التنبيه قبلها (0 افتراضيًّا) وتاريخ التنبيه · الحالة · ملاحظات · **مرّة واحدة بلا تكرار**.
* شاشة إدخال عادية: البيانات أعلى، وجدول كلّ التذكيرات للعرض يتحدّث بعد الحفظ، والنقر على سطر يفتحه.
* «✓ تمّ» من الشاشة ومن الجرس و«إرجاع»؛ وما تمّ يبقى في الشاشة ويخرج من الجرس.
* **الجرس:** التذكيرات مصدر ثالث ('manual') على تاريخ التنبيه، و«↗ افتح التذكير».
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_bell_service as rb
from app.services import realty_property_service as rp
from app.services import realty_reminder_service as rr
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, ConcurrentEditError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

TODAY = dt.date.today()
D = dt.timedelta


@pytest.fixture()
def env(qapp, temp_db, monkeypatch):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    shown: list[str] = []
    answers = {"yes": True}
    monkeypatch.setattr(messages, "ask_save", lambda _p: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, text: shown.append(text) or answers["yes"])
    monkeypatch.setattr(messages, "show_saved", lambda _p: shown.append("saved"))
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    monkeypatch.setattr(messages, "ask_conflict", lambda _p, exc: shown.append(str(exc)) or False)
    props = rp.RealtyPropertyService(temp_db)
    pid = props.save({"property_code": "RE-3", "property_name": "عمارة الوعب", "property_type": "عمارة سكنية",
                      "address": "الدوحة — الوعب"}, [])
    yield {"db": temp_db, "shown": shown, "answers": answers, "props": props, "pid": pid,
           "service": rr.RealtyReminderService(temp_db), "bell": rb.RealtyBellService(temp_db)}
    SESSION.clear()


def data(**extra):  # noqa: ANN003, ANN201
    base = {"reminder_code": "", "description": "تجديد السجلّ التجاري للمكتب", "property_id": None,
            "reminder_type": "تجديد رخصة", "due_date": TODAY + D(4), "alert_days": "10",
            "notes": "وزارة التجارة"}
    base.update(extra)
    return base


def save(env, **extra):  # noqa: ANN001, ANN003, ANN201
    service = env["service"]
    d = data(**extra)
    d["reminder_code"] = d["reminder_code"] or service.next_code()
    return service.save(d)


# ---- السجلّ والسكريبت ----------------------------------------------------------------
def test_registered_in_realty_section():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert [t.code for t in reg.section("realty").targets()] == [
        "realty_customers", "realty_properties", "realty_leases", "realty_reminders", "realty_leases_report", "realty_alerts_report",
        "realty_bell", "realty_settings"]
    codes = {r["permission_code"] for r in reg.build_permission_rows() if r["target_code"] == "realty_reminders"}
    assert codes == {f"realty.realty_reminders.{a}" for a in ("view", "create", "edit", "save", "delete", "export")}
    assert "realty_reminders" in SCREEN_FACTORIES
    assert FIELD_NAMES["reminder_code"] == "رقم التذكير" and FIELD_NAMES["reminder_type"] == "نوع التذكير"


def test_tables_only_in_realty_schema(env):
    db = env["db"]
    tables = {r["table_name"] for r in db.fetch_all(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'realty'")}
    assert {"reminders", "reminder_types"} <= tables
    assert not db.fetch_all("SELECT 1 FROM information_schema.tables WHERE table_name IN "
                            "('reminders', 'reminder_types') AND table_schema <> 'realty'")
    cols = {r["column_name"] for r in db.fetch_all(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'realty' "
        "AND table_name = 'reminder_dismissals'")}
    assert cols == {"id", "source", "property_id", "description", "due_date", "dismissed_by", "dismissed_at"}  # لم يُمسّ
    # لا تكرار (مرّة واحدة — قرار المستخدم)
    rcols = {r["column_name"] for r in db.fetch_all(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'realty' AND table_name = 'reminders'")}
    assert not {c for c in rcols if "repeat" in c or "recur" in c}
    assert "صيانة" in env["service"].type_names()


# ---- الرقم والتحقّق والحفظ ------------------------------------------------------------
def test_code_sequence_manual_and_case_insensitive(env):
    service = env["service"]
    assert service.next_code() == "RM-1"
    save(env)
    save(env, reminder_code="rm-7")
    assert service.get(service.list_reminders()[-1]["id"])["reminder_code"] in ("RM-1", "RM-7")
    assert service.next_code() == "RM-8"
    save(env, reminder_code="X-OFFICE")                                   # يدويّ لا يؤثّر على التسلسل
    assert service.next_code() == "RM-8"
    assert service.code_taken("Rm-7") and not service.code_taken("RM-9")
    with pytest.raises(BusinessError, match="مستخدم"):
        save(env, reminder_code="RM-7")
    save(env, reminder_code="RM-1000000")
    assert service.next_code() == "RM-1000001"


def test_validation(env):
    service = env["service"]
    with pytest.raises(BusinessError, match="بيان التذكير"):
        service.check(data(reminder_code="RM-1", description="  "))
    with pytest.raises(BusinessError, match="نوع التذكير مطلوب"):
        service.check(data(reminder_code="RM-1", reminder_type=""))
    with pytest.raises(BusinessError, match="ليس في قائمة"):
        service.check(data(reminder_code="RM-1", reminder_type="غير موجود"))
    with pytest.raises(BusinessError, match="تاريخ الاستحقاق"):
        service.check(data(reminder_code="RM-1", due_date=None))
    with pytest.raises(BusinessError, match="عدد أيّام"):
        service.check(data(reminder_code="RM-1", alert_days="-3"))
    with pytest.raises(BusinessError, match="العقار المختار غير موجود"):
        service.check(data(reminder_code="RM-1", property_id=999999))
    assert rr.RealtyReminderService.clean(data(reminder_code="rm-2", alert_days="٥"))["alert_days"] == 5


def test_save_general_and_with_property_audit_conflict_delete(env):
    service, db = env["service"], env["db"]
    general = save(env)
    linked = save(env, description="صيانة التكييف المركزي", property_id=env["pid"], reminder_type="صيانة",
                  due_date=TODAY - D(3), alert_days=0)
    rows = {r["id"]: r for r in service.list_reminders()}
    assert rows[general]["property_text"] == "— عامّ —" and rows[general]["alert_date"] == TODAY - D(6)
    assert rows[general]["status"] == "alert" and rows[linked]["status"] == "late"
    assert rows[linked]["property_text"] == "RE-3 عمارة الوعب"
    assert [r["id"] for r in service.list_reminders()][0] == linked       # بالاستحقاق
    audit = db.fetch_all("SELECT action FROM sec.audit_log WHERE entity = 'realty.reminders' ORDER BY id")
    assert [a["action"] for a in audit] == ["create", "create"]
    record = service.get(general)
    service.save(data(reminder_code=record["reminder_code"], alert_days=0), general,
                 expected_version=record["row_version"])
    assert service.get(general)["alert_date"] == TODAY + D(4)
    with pytest.raises(ConcurrentEditError):
        service.save(data(reminder_code=record["reminder_code"]), general, expected_version=record["row_version"])
    # العقار الذي له تذكيرات لا يُحذف
    with pytest.raises(BusinessError, match="التذكيرات"):
        env["props"].delete(env["pid"])
    service.delete(linked)
    env["props"].delete(env["pid"])
    assert service.get(linked) is None


def test_types_list_add_rename_delete(env):
    service = env["service"]
    rid = save(env, reminder_type="صيانة")
    service.add_type("نظافة")
    with pytest.raises(BusinessError, match="موجود"):
        service.add_type("نظافة")
    maint = next(t for t in service.types() if t["type_name"] == "صيانة")
    assert maint["used"] == 1
    with pytest.raises(BusinessError, match="مستعمل"):
        service.delete_type(maint["id"])
    assert service.rename_type(maint["id"], "صيانة دورية") == 1
    assert service.get(rid)["reminder_type"] == "صيانة دورية"
    service.delete_type(next(t for t in service.types() if t["type_name"] == "نظافة")["id"])
    assert "نظافة" not in service.type_names()


def test_done_and_restore_from_service(env):
    service = env["service"]
    rid = save(env)
    assert service.set_done(rid) is True and service.set_done(rid) is False
    row = service.get(rid)
    assert row["status"] == rr.STATUS_DONE and row["status_text"].startswith("✓ تمّ")
    s = rr.summary(service.list_reminders())
    assert s["done"] == 1 and s["alert"] == 0
    assert service.set_done(rid, False) is True
    assert service.get(rid)["done_at"] is None


def test_summary_cards(env):
    save(env, due_date=TODAY - D(1), alert_days=0)                          # متأخرة
    save(env, due_date=TODAY, alert_days=0)                                 # مستحقّة اليوم ← نبّه الآن
    save(env, due_date=TODAY + D(3), alert_days=5)                          # نبّه الآن
    save(env, due_date=TODAY + D(30), alert_days=2)                         # قادمة
    done = save(env, due_date=TODAY + D(2), alert_days=0)
    env["service"].set_done(done)
    s = rr.summary(env["service"].list_reminders())
    assert (s["count"], s["late"], s["alert"], s["coming"], s["done"]) == (5, 1, 2, 1, 1)
    assert s["next"]["due_date"] == TODAY


def test_permissions(env, temp_db):
    service = env["service"]
    SESSION.clear()
    with pytest.raises(PermissionDenied):
        service.list_reminders()
    with pytest.raises(PermissionDenied):
        service.save(data(reminder_code="RM-1"))


# ---- الجرس ----------------------------------------------------------------------------
def test_reminders_feed_the_bell_on_alert_date(env):
    bell = env["bell"]
    general = save(env, description="تجديد السجلّ التجاري", due_date=TODAY + D(4), alert_days=10)  # نبّه الآن
    later = save(env, description="فحص الدفاع المدني", property_id=env["pid"], due_date=TODAY + D(90),
                 alert_days=30)                                                                     # قريبًا
    rows = {r["id"]: r for r in bell.items() if r["source"] == "manual"}
    assert set(rows) == {general, later}
    g = rows[general]
    assert g["status"] == "alert" and g["property_code"] is None and g["property_name"] == "تذكير عامّ"
    assert g["reminder_code"] == "RM-1" and g["alert_date"] == TODAY - D(6)
    assert rows[later]["status"] == "soon" and rows[later]["property_code"] == "RE-3"
    loaded = bell.load()
    assert loaded["by_source"]["manual"] == 1
    assert "«التذكيرات»" in rb.BellFilter().describe()
    assert dict((c, a) for c, _n, a in rb.SOURCES)["manual"] is True
    # «✓ تمّ» من الجرس ← يظهر في الشاشة «تمّ» ويخرج من الجرس؛ و«إرجاع»
    count = bell.count()
    bell.dismiss(general, "manual")
    assert bell.count() == count - 1 and env["service"].get(general)["status"] == rr.STATUS_DONE
    assert env["db"].fetch_value("SELECT COUNT(*) FROM realty.reminder_dismissals") == 0
    bell.restore(general, "manual")
    assert bell.count() == count and env["service"].get(general)["done_at"] is None
    with pytest.raises(BusinessError, match="التذكير غير موجود"):
        bell.dismiss(999999, "manual")
    # «✓ تمّ» من الشاشة يُخرجه من الجرس أيضًا
    env["service"].set_done(general)
    assert bell.count() == count - 1


# ---- الشاشة ----------------------------------------------------------------------------
def make_screen(env):
    from app.ui.screens.realty_reminders_screen import RealtyRemindersScreen

    return RealtyRemindersScreen(env["service"])


def test_screen_new_alert_sync_property_and_save(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    screen = make_screen(env)
    try:
        assert screen.position_label.text() == "— من 0" and screen.table.rowCount() == 0
        screen.new_record()
        assert screen.mode == "new" and screen.reminder_code.text() == "RM-1"
        assert screen.due_date.value() == TODAY and screen.alert_date.value() == TODAY
        assert screen.alert_days.text() == "0"
        screen.description.setText("تجديد التأمين على العمارة")
        screen.reminder_type.setCurrentIndex(screen.reminder_type.findData("تأمين"))
        screen.due_date.set_value(TODAY + D(20))
        assert screen.alert_date.value() == TODAY + D(20)                     # التنبيه يتحرّك بالأيّام نفسها (0)
        screen.alert_days.setText("15")
        screen._days_changed()
        assert screen.alert_date.value() == TODAY + D(5)
        screen.alert_date.set_value(TODAY + D(10))                            # تعديل تاريخ التنبيه يحسب الأيّام
        assert screen.alert_days.text() == "10"
        screen.alert_date.set_value(TODAY + D(30))                            # بعد الاستحقاق ← رفض
        assert "لا يكون بعد" in env["shown"][-1] and screen.alert_date.value() == TODAY + D(10)
        # العقار من نافذة البحث المنبثقة، و✕ يجعله عامًّا
        monkeypatch.setattr(lookup_dialog.LookupDialog, "exec",
                            lambda self: setattr(self, "selected_id", env["pid"]) or 1)
        screen.pick_property()
        assert screen.property_id == env["pid"] and screen.property_code.text() == "RE-3"
        assert screen.property_dialog.table.rows[0]["property_code"] == "RE-3"
        screen.clear_property_button.click()
        assert screen.property_id is None
        screen.pick_property()
        screen.save()
        assert screen.mode == "view" and "saved" in env["shown"]
        assert screen.table.rowCount() == 1                                   # الجدول يتحدّث بعد الحفظ
        assert screen.table.item(0, 2).text() == "RE-3 عمارة الوعب"
        assert screen.table.item(0, 5).text() == f"{TODAY + D(10):%d/%m/%Y}"
        assert screen.count_card.value.text() == "1" and screen.position_label.text() == "1 من 1"
    finally:
        screen.close()


def test_screen_list_click_filters_done_and_delete(env):
    first = save(env, description="سداد فاتورة كهرماء", reminder_type="كهرباء وماء", due_date=TODAY - D(2),
                 alert_days=0)
    second = save(env, description="صيانة المصعد", reminder_type="صيانة", due_date=TODAY + D(40), alert_days=7)
    screen = make_screen(env)
    try:
        assert screen.current_id == first and screen.late_card.value.text() == "1"
        assert screen.table.item(0, 6).text().startswith("متأخر")
        screen.table.select_index(1)                                          # النقر على سطر يفتحه أعلاه
        assert screen.current_id == second and screen.description.text() == "صيانة المصعد"
        screen.search.setText("كهرماء")
        assert screen.table.rowCount() == 1
        screen.search.clear()
        screen.type_filter.setCurrentIndex(screen.type_filter.findData("صيانة"))
        assert [r["id"] for r in screen.table.rows] == [second]
        screen.type_filter.setCurrentIndex(0)
        # «✓ تمّ» من الشاشة ثمّ «↶ إرجاع»
        screen.show_reminder(first)
        assert screen.done_button.text() == "✓ تمّ"
        screen.toggle_done()
        assert screen.current_id == first and screen.done_button.text() == "↶ إرجاع"
        assert screen.done_card.value.text() == "1" and screen.status_pill.text().startswith("✓ تمّ")
        assert env["bell"].count() == 0
        screen.status_filter.setCurrentIndex([t for t, _c in rr_filters()].index("تمّت"))
        assert [r["id"] for r in screen.table.rows] == [first]
        screen.status_filter.setCurrentIndex(0)
        screen.toggle_done()
        assert screen.done_button.text() == "✓ تمّ" and env["bell"].count() == 1
        # تكرار الرقم في التعديل، ثمّ الحذف
        screen.edit_record()
        screen.reminder_code.setText("RM-2")
        assert not screen.code_warning.isHidden()
        screen.save()
        assert screen.mode == "edit" and "مستخدم" in env["shown"][-1]
        screen.cancel()
        screen.delete()
        assert screen.table.rowCount() == 1 and screen.current_id == second
    finally:
        screen.close()


def rr_filters():  # noqa: ANN201
    from app.ui.screens.realty_reminders_screen import STATUS_FILTERS

    return STATUS_FILTERS


def test_open_reminder_from_bell(env, qapp, monkeypatch):
    from app.ui import main_window as mw

    class FakeAuth:
        def current_user_photo(self):  # noqa: ANN201
            return None

        def logout(self) -> None:
            pass

    save(env, description="أوّل", due_date=TODAY + D(80), alert_days=0)
    rid = save(env, description="تجديد رخصة اللوحة", due_date=TODAY - D(1), alert_days=0)
    opened: list = []

    def factory():  # noqa: ANN202
        screen = make_screen(env)
        opened.append(screen)
        return screen

    monkeypatch.setattr(mw, "_info", lambda *_a: None)
    win = mw.MainWindow(auth_service=FakeAuth(), factories={"realty_reminders": factory},
                        bell_service_factory=lambda: rb.RealtyBellService(env["db"]))
    try:
        win.resize(1366, 768)
        win.show()
        qapp.processEvents()
        win.bell.refresh()
        assert win.bell.count == 1
        win.open_bell()
        qapp.processEvents()
        panel = win.bell_panel
        assert "التذكيرات" in panel.source_chips["manual"].text() and "1" in panel.source_chips["manual"].text()
        row = next(r for r in panel.rows if r["source"] == "manual")
        assert row["id"] == rid
        panel._open(row)
        qapp.processEvents()
        assert opened and opened[-1].current_id == rid and not panel.isVisible()
        assert opened[-1].description.text() == "تجديد رخصة اللوحة"
    finally:
        for w in list(win.open_windows.values()):
            w.close()
        win._quitting = True
        win.close()
