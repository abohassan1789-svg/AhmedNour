"""اختبارات «تكويد العقارات» — قسم العقارات (المرحلة 11، الخطوة 11-2) على قاعدة اختبار مؤقّتة.

* الكود التلقائي RE-1، RE-2… ويُكتب يدويًّا؛ فريد بلا اعتبار لحالة الأحرف؛ ويُكتب بلا خطأ عند المليون وما بعده.
* إشعارات العقار: تاريخ التنبيه افتراضيًّا = تاريخ الاستحقاق، ويُعدَّل أيٌّ منهما (وتُحسب الأيّام).
* الإدخال المباشر في الجدول، والحفظ وسجلّ التعديلات والتعارض والحذف والصلاحيات.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_property_service as rp
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, ConcurrentEditError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

TODAY = dt.date.today()
D = dt.timedelta
BASE = {"property_code": "", "property_name": "عمارة الوعب", "property_type": "عمارة سكنية",
        "address": "الدوحة — الوعب", "notes": "ملاحظة"}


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
    yield {"db": temp_db, "shown": shown, "service": rp.RealtyPropertyService(temp_db)}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.realty_properties_screen import RealtyPropertiesScreen

    return RealtyPropertiesScreen(env["service"])


def save(service, code=None, lines=None, **extra):  # noqa: ANN001, ANN003, ANN201
    data = {**BASE, "property_code": code or service.next_code(), **extra}
    return service.save(data, lines or [])


# ---- السجلّ والسكريبت ----------------------------------------------------------------
def test_registered_in_realty_section():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert [t.code for t in reg.section("realty").targets()] == ["realty_customers", "realty_properties", "realty_leases",
                                                                 "realty_reminders", "realty_leases_report",
                                                                 "realty_alerts_report", "realty_bell",
                                                                 "realty_settings"]
    codes = {r["permission_code"] for r in reg.build_permission_rows() if r["target_code"] == "realty_properties"}
    assert codes == {f"realty.realty_properties.{a}" for a in ("view", "create", "edit", "save", "delete", "export",
                                                                       "attach")}   # 11-9
    assert "realty_properties" in SCREEN_FACTORIES
    assert FIELD_NAMES["property_code"] == "كود العقار" and FIELD_NAMES["due_date"] == "تاريخ الاستحقاق"


def test_tables_only_in_realty_schema(env):
    db = env["db"]
    tables = {r["table_name"] for r in db.fetch_all(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'realty'")}
    assert {"settings", "properties", "property_reminders", "property_types"} <= tables
    assert not db.fetch_all("SELECT 1 FROM information_schema.tables WHERE table_name IN "
                            "('properties', 'property_reminders') AND table_schema <> 'realty'")


# ---- الكود ---------------------------------------------------------------------------
def test_auto_code_sequence_manual_and_case_insensitive(env):
    service = env["service"]
    assert service.next_code() == "RE-1"
    save(service)
    assert service.next_code() == "RE-2"
    save(service, code="B-77")                              # كود يدوي لا يؤثّر في التسلسل
    assert service.next_code() == "RE-2"
    save(service, code="re-10")                             # يُحفظ RE-10
    assert service.next_code() == "RE-11"
    assert service.code_taken("Re-10") and service.code_taken("b-77") and not service.code_taken("RE-3")
    with pytest.raises(BusinessError, match="مستخدم"):
        save(service, code="RE-10")
    with pytest.raises(BusinessError, match="مطلوب"):
        service.save({**BASE, "property_code": "  "}, [])
    with pytest.raises(BusinessError, match="20 حرفًا"):
        service.save({**BASE, "property_code": "X" * 21}, [])
    codes = [r["property_code"] for r in service.list_properties()]
    assert codes == ["RE-1", "RE-10", "B-77"]               # RE بالرقم ثمّ غيرها


def test_code_reaches_one_million_without_error(env):
    service, db = env["service"], env["db"]
    save(service, code="RE-999999")
    assert service.next_code() == "RE-1000000"
    pid = save(service)                                     # RE-1000000 يُحفظ بلا خطأ
    assert service.get(pid)["property_code"] == "RE-1000000"
    assert service.next_code() == "RE-1000001"
    save(service, code="RE-999999999999999")                # 15 رقمًا (أقصى طول للتسلسل)
    assert service.next_code() == "RE-1000000000000000"
    assert db.fetch_value("SELECT COUNT(*) FROM realty.properties") == 3
    from PySide6.QtWidgets import QApplication

    screen = make_screen(env)
    try:
        screen.resize(1366, 768)
        screen.show()
        screen.new_record()
        QApplication.processEvents()
        assert screen.property_code.text() == "RE-1000000000000000"
        fits = screen.property_code.fontMetrics().horizontalAdvance(screen.property_code.text())
        assert fits < screen.property_code.width()                           # يظهر كاملًا في الخانة
        screen.cancel()
    finally:
        screen.close()


# ---- الإشعارات: الأيّام والتواريخ والحالة -------------------------------------------------
def test_alert_date_defaults_to_due_and_either_can_change():
    due = dt.date(2027, 1, 10)
    assert rp.alert_date(due, 0) == due                     # الافتراضي: تاريخ التنبيه = تاريخ الاستحقاق
    assert rp.alert_date(due, 7) == dt.date(2027, 1, 3)
    assert rp.days_from_alert(due, dt.date(2027, 1, 3)) == 7
    assert rp.days_from_alert(due, due) == 0
    with pytest.raises(BusinessError, match="بعد تاريخ الاستحقاق"):
        rp.days_from_alert(due, dt.date(2027, 1, 11))
    assert rp.parse_days("") == 0 and rp.parse_days("١٥") == 15
    for bad in ("-1", "2.5", "x", "3651"):
        with pytest.raises(BusinessError):
            rp.parse_days(bad)


def test_status_texts_and_summary():
    today = dt.date(2026, 12, 8)
    assert rp.reminder_status(dt.date(2026, 12, 1), 10, today) == (rp.STATUS_LATE, "متأخر 7 أيام")
    assert rp.reminder_status(today, 0, today) == (rp.STATUS_TODAY, "مستحقّ اليوم")
    assert rp.reminder_status(dt.date(2026, 12, 15), 15, today) == (rp.STATUS_ALERT, "نبّه الآن")
    assert rp.reminder_status(dt.date(2027, 1, 10), 7, today) == (rp.STATUS_SOON, "بعد 33 يومًا")
    assert rp.reminder_status(dt.date(2027, 6, 20), 30, today) == (rp.STATUS_LATER, "لم يحِن")
    assert rp.days_text(1) == "يوم واحد" and rp.days_text(2) == "يومين" and rp.days_text(5) == "5 أيام"
    rows = [{"description": "أ", "due_date": dt.date(2026, 12, 1), "alert_days": 0},
            {"description": "ب", "due_date": dt.date(2026, 12, 15), "alert_days": 15},
            {"description": "ج", "due_date": dt.date(2027, 1, 10), "alert_days": 0}]
    s = rp.reminders_summary(rows, today)
    assert (s["count"], s["late"], s["alert"]) == (3, 1, 1)
    assert s["next"]["description"] == "ب" and s["next_in"] == 7


# ---- الحفظ والحذف --------------------------------------------------------------------
def test_save_with_reminders_audit_conflict_delete(env):
    service, db = env["service"], env["db"]
    lines = [{"description": "تجديد التأمين", "due_date": TODAY + D(30), "alert_days": "15"},
             {"description": "صيانة المصعد", "due_date": TODAY + D(5), "alert_days": 0}]
    pid = save(service, lines=lines)
    rows = service.reminders(pid)
    assert [r["description"] for r in rows] == ["تجديد التأمين", "صيانة المصعد"]
    assert rows[0]["alert_date"] == TODAY + D(15) and rows[1]["alert_date"] == TODAY + D(5)
    listed = service.list_properties()[0]
    assert listed["reminders_count"] == 2 and listed["next_due"] == TODAY + D(5)
    version = service.get(pid)["row_version"]
    service.save({**BASE, "property_code": "RE-1", "property_name": "عمارة الوعب 2"}, lines[:1], pid,
                 expected_version=version)
    assert len(service.reminders(pid)) == 1 and service.get(pid)["property_name"] == "عمارة الوعب 2"
    with pytest.raises(ConcurrentEditError):
        service.save({**BASE, "property_code": "RE-1"}, [], pid, expected_version=version)
    audit = db.fetch_all("SELECT action, details FROM sec.audit_log WHERE entity = 'realty.properties' ORDER BY id")
    assert [a["action"] for a in audit] == ["create", "update"]
    assert len(audit[1]["details"]["lines"]["realty.property_reminders"]["after"]) == 1
    with pytest.raises(BusinessError, match="بيان الإشعار مطلوب"):
        service.save({**BASE, "property_code": "RE-1"}, [{"description": " ", "due_date": TODAY}], pid)
    with pytest.raises(BusinessError, match="تاريخ الاستحقاق مطلوب"):
        service.save({**BASE, "property_code": "RE-1"}, [{"description": "x", "due_date": None}], pid)
    service.delete(pid, expected_version=service.get(pid)["row_version"])
    assert service.get(pid) is None
    assert db.fetch_value("SELECT COUNT(*) FROM realty.property_reminders") == 0      # تُحذف معه


def test_permissions(env):
    service = env["service"]
    SESSION.clear()
    with pytest.raises(PermissionDenied):
        service.list_properties()
    with pytest.raises(PermissionDenied):
        service.save(BASE, [])


# ---- الشاشة ----------------------------------------------------------------------------
def test_screen_new_inline_lines_and_save(env):
    from app.ui.screens.realty_properties_screen import ALERT_COL, DAYS_COL, DESC_COL, DUE_COL, STATUS_COL

    screen = make_screen(env)
    try:
        assert screen.position_label.text() == "— من 0"
        assert screen.properties_card.value.text() == "0"
        screen.new_record()
        assert screen.mode == "new" and screen.property_code.text() == "RE-1"
        assert screen.property_type.findData("فيلا") >= 0                 # قائمة الأنواع (0009)
        assert screen.property_type.currentData() is None and not screen.property_type.isEditable()
        screen.property_name.setText("فيلا اللؤلؤة")
        screen.property_type.setCurrentIndex(screen.property_type.findData("فيلا"))
        # الإضافة من الشريط
        screen.desc_input.setText("تجديد رخصة البلدية")
        screen.due_input.set_value(TODAY + D(40))
        screen.days_input.setText("10")
        screen.add_line()
        assert screen.lines[-1] == {"description": "تجديد رخصة البلدية", "due_date": TODAY + D(40), "alert_days": 10}
        # الكتابة مباشرةً في الجدول: السطر ✚ يصير إشعارًا جديدًا — الاستحقاق اليوم والتنبيه = الاستحقاق
        new_row = len(screen.lines)
        assert screen.lines_table.item(new_row, 0).text() == "✚"
        screen._apply_cell(new_row, DESC_COL, "صيانة المكيّفات")
        line = screen.lines[-1]
        assert line["due_date"] == TODAY and line["alert_days"] == 0
        assert screen.lines_table.item(new_row, ALERT_COL).text() == screen.lines_table.item(new_row, DUE_COL).text()
        assert screen.lines_table.item(new_row, STATUS_COL).text() == "مستحقّ اليوم"
        # تعديل الاستحقاق ← التنبيه معه؛ تعديل تاريخ التنبيه ← الأيّام؛ تعديل الأيّام ← تاريخ التنبيه
        screen._apply_cell(new_row, DUE_COL, TODAY + D(20))
        assert screen.lines[-1]["alert_days"] == 0
        screen._apply_cell(new_row, ALERT_COL, TODAY + D(14))
        assert screen.lines[-1]["alert_days"] == 6
        screen._apply_cell(new_row, DAYS_COL, "3")
        assert screen.lines_table.item(new_row, ALERT_COL).text() == f"{TODAY + D(17):%d/%m/%Y}"
        screen._apply_cell(new_row, ALERT_COL, TODAY + D(30))                # بعد الاستحقاق ← تنبيه ولا تغيير
        assert "بعد تاريخ الاستحقاق" in env["shown"][-1] and screen.lines[-1]["alert_days"] == 3
        screen._apply_cell(new_row, DESC_COL, "صيانة المكيّفات المركزية")
        assert screen.lines[-1]["description"] == "صيانة المكيّفات المركزية"
        assert screen.count_card.value.text() == "2"
        screen.save()
        assert screen.mode == "view" and "saved" in env["shown"]
        pid = screen.current_id
        assert [r["description"] for r in env["service"].reminders(pid)] == [
            "تجديد رخصة البلدية", "صيانة المكيّفات المركزية"]
        assert screen.position_label.text() == "1 من 1" and screen.properties_card.value.text() == "1"
        assert screen.lines_table.rowCount() == 2                            # بلا سطر ✚ في العرض
        assert not screen.property_code.isEnabled()
    finally:
        screen.close()


def test_customer_upgrade_preserves_existing_properties(temp_db, tmp_path):
    for migration in migrator.discover():
        if migration.version <= 14:
            (tmp_path / migration.path.name).write_bytes(migration.path.read_bytes())
    migrator.migrate(temp_db, folder=tmp_path)
    temp_db.execute("INSERT INTO realty.properties (property_code, property_name, property_type) "
                    "VALUES ('RE-1', 'عقار سابق', 'فيلا')")
    assert migrator.migrate(temp_db)[0].version == 15
    assert temp_db.fetch_one("SELECT property_name, customer_id, row_version FROM realty.properties") == {
        "property_name": "عقار سابق", "customer_id": None, "row_version": 1}


def test_customer_lookup_and_link(env, monkeypatch):
    from PySide6.QtWidgets import QLineEdit
    from app.services.realty_customer_service import RealtyCustomerService
    from app.ui.dialogs.lookup_dialog import LookupDialog

    customers = RealtyCustomerService(env["db"])
    env["db"].execute("INSERT INTO biz.customers (id, customer_name) VALUES (1, 'عميل المشاريع')")
    screen = make_screen(env)
    screen.new_record()
    screen.property_name.setText("عمارة الوعب")
    screen._select_type("عمارة سكنية")
    assert isinstance(screen.customer_name, QLineEdit) and screen.customer_name.isReadOnly()
    screen.customer_lookup.click()
    assert "لا يوجد عملاء" in env["shown"][-1]
    customers.save("مريم خالد")
    code = customers.save("أحمد سالم المنصوري")

    def choose(dialog):
        assert len(dialog.all_rows) == 2
        dialog.search.setText("المنصوري")
        assert dialog.table.current_id() == code
        dialog._choose()
        return True

    monkeypatch.setattr(LookupDialog, "exec", choose)
    screen.customer_lookup.click()
    assert screen.customer_id == code and screen.customer_name.text() == "أحمد سالم المنصوري"
    monkeypatch.setattr(LookupDialog, "exec", lambda dialog: False)
    screen.customer_lookup.click()
    assert screen.customer_id == code
    screen.save()
    assert screen.mode == "view" and not screen.customer_lookup.isEnabled()
    pid = screen.current_id
    assert env["service"].get(pid)["customer_id"] == code
    with pytest.raises(BusinessError, match="RE-1"):
        customers.delete(code, 1)
    customers.save("أحمد سالم", code, 1)
    reopened = make_screen(env)
    assert reopened.customer_name.text() == "أحمد سالم"
    assert reopened.lookup_rows()[0]["customer_name"] == "أحمد سالم"
    reopened.edit_record()
    reopened.customer_clear.click()
    reopened.cancel()
    assert reopened.customer_id == code
    reopened.edit_record()
    reopened.customer_clear.click()
    reopened.save()
    assert env["service"].get(pid)["customer_id"] is None
    customers.delete(code, 2)
    assert env["service"].get(pid)["property_name"] == "عمارة الوعب"


def test_optional_customer_and_stale_choice(env):
    from app.services.realty_customer_service import RealtyCustomerService

    service = env["service"]
    customers = RealtyCustomerService(env["db"])
    pid = save(service)
    assert service.get(pid)["customer_id"] is None
    code = customers.save("عميل العقار")
    data = {**BASE, "property_code": "RE-1"}
    service.save({**data, "customer_id": code}, [], pid, 1)
    service.save({**data, "address": "عنوان آخر"}, [], pid, 2)
    assert service.get(pid)["customer_id"] == code
    other = customers.save("عميل آخر")
    service.save({**data, "customer_id": other}, [], pid, 3)
    customers.delete(code)
    with pytest.raises(BusinessError, match="لم يعد موجود"):
        service.save({**data, "customer_id": code}, [], pid, 4)
    assert service.get(pid)["customer_id"] == other


def test_screen_edit_remove_navigate_delete(env):
    service = env["service"]
    save(service, lines=[{"description": "أ", "due_date": TODAY + D(3), "alert_days": 0},
                         {"description": "ب", "due_date": TODAY - D(2), "alert_days": 0}])
    save(service, code="RE-2", property_name="محل السدّ", property_type="محل تجاري")
    screen = make_screen(env)
    try:
        assert screen.property_code.text() == "RE-1" and screen.late_card.value.text() == "1"
        screen.go_next()
        assert screen.property_code.text() == "RE-2" and screen.position_label.text() == "2 من 2"
        screen.go_first()
        screen.edit_record()
        screen.lines_table.select_index(0)
        screen.remove_line()
        assert [l["description"] for l in screen.lines] == ["ب"]
        screen.property_code.setText("RE-2")
        assert not screen.code_warning.isHidden()                            # الكود مستخدم
        screen.save()
        assert screen.mode == "edit" and "مستخدم" in env["shown"][-1]
        screen.property_code.setText("RE-1")
        screen.save()
        assert screen.mode == "view" and len(service.reminders(screen.current_id)) == 1
        screen.delete()
        assert screen.property_code.text() == "RE-2" and screen.position_label.text() == "1 من 1"
    finally:
        screen.close()


def test_screen_typing_in_table_through_the_delegate(env):
    """الكتابة الفعلية في خانات الجدول (محرّر الخانة ← الإشعار) — البيان والتواريخ والأيّام."""
    from PySide6.QtWidgets import QStyleOptionViewItem

    from app.ui.screens.realty_properties_screen import ALERT_COL, DAYS_COL, DESC_COL, DUE_COL

    screen = make_screen(env)
    try:
        screen.new_record()
        table, delegate = screen.lines_table, screen.lines_delegate

        def type_in(row, col, value):  # noqa: ANN001, ANN202
            index = table.model().index(row, col)
            editor = delegate.createEditor(table.viewport(), QStyleOptionViewItem(), index)
            delegate.setEditorData(editor, index)
            if hasattr(editor, "set_value"):
                editor.set_value(value)
            else:
                editor.setText(value)
            delegate.setModelData(editor, table.model(), index)
            editor.deleteLater()

        type_in(0, DESC_COL, "فحص الدفاع المدني")
        assert screen.lines[0]["description"] == "فحص الدفاع المدني" and screen.lines[0]["due_date"] == TODAY
        type_in(0, DUE_COL, TODAY + D(60))
        type_in(0, ALERT_COL, TODAY + D(30))
        assert screen.lines[0]["alert_days"] == 30
        type_in(0, DAYS_COL, "45")
        assert table.item(0, ALERT_COL).text() == f"{TODAY + D(15):%d/%m/%Y}"
        assert table.item(1, 0).text() == "✚"                              # سطر جديد تحته
    finally:
        screen.close()


# ---- قائمة أنواع العقارات (قائمة اختيار تُعدَّل) ------------------------------------------
def test_types_list_add_rename_delete(env):
    service, db = env["service"], env["db"]
    names = service.type_names()
    assert names[:3] == ["شقة", "فيلا", "عمارة سكنية"] and len(names) == 8
    with pytest.raises(BusinessError, match="ليس في قائمة الأنواع"):
        save(service, property_type="قصر")                                # النوع من القائمة فقط
    pid = save(service, property_type="فيلا")
    type_id = service.add_type("  قصر  ")
    assert service.type_names()[-1] == "قصر"
    with pytest.raises(BusinessError, match="موجود في القائمة"):
        service.add_type("قصر")
    with pytest.raises(BusinessError, match="اكتب اسم النوع"):
        service.add_type(" ")
    villa = next(t for t in service.types() if t["type_name"] == "فيلا")
    assert villa["used"] == 1
    with pytest.raises(BusinessError, match="مستعمل في 1"):
        service.delete_type(villa["id"])
    assert service.rename_type(villa["id"], "فيلا مستقلّة") == 1               # والعقار يتغيّر معه
    assert service.get(pid)["property_type"] == "فيلا مستقلّة"
    with pytest.raises(BusinessError, match="موجود في القائمة"):
        service.rename_type(villa["id"], "شقة")
    service.delete_type(type_id)
    assert "قصر" not in service.type_names()
    actions = [r["action"] for r in db.fetch_all(
        "SELECT action FROM sec.audit_log WHERE entity = 'realty.property_types' ORDER BY id")]
    assert actions == ["create", "update", "delete"]


def test_types_need_create_or_edit_permission(env):
    service = env["service"]
    SESSION.clear()
    with pytest.raises(PermissionDenied):
        service.add_type("قصر")


def test_screen_types_dialog_and_dropdown(env):
    from app.ui.screens.realty_properties_screen import PropertyTypesDialog

    service = env["service"]
    save(service, property_type="فيلا")
    screen = make_screen(env)
    try:
        assert screen.property_type.currentData() == "فيلا" and screen.types_button.isEnabled()
        dialog = PropertyTypesDialog(service, screen)
        dialog.name.setText("قصر")
        dialog.add()
        assert dialog.rows[-1]["type_name"] == "قصر" and dialog.list.currentRow() == len(dialog.rows) - 1
        dialog.list.setCurrentRow(1)                                       # فيلا (1 عقار)
        assert "(1 عقار)" in dialog.list.item(1).text() and dialog.name.text() == "فيلا"
        dialog.delete()
        assert "مستعمل" in env["shown"][-1]
        dialog.name.setText("فيلا فاخرة")
        dialog.rename()
        assert dialog.renamed == {"فيلا": "فيلا فاخرة"}
        dialog.close()
        screen.edit_record()
        assert screen.property_type.findData("قصر") >= 0
        screen.property_type.setCurrentIndex(screen.property_type.findData("قصر"))
        screen.save()
        assert service.get(screen.current_id)["property_type"] == "قصر"
    finally:
        screen.close()
