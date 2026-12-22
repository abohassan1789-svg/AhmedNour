"""اختبارات «عقود إيجار العقارات» — قسم العقارات (المرحلة 11، الخطوة 11-3) على قاعدة اختبار مؤقّتة.

* التوزيع التلقائي (بنود المستخدم 2026-12-08): عدد الشيكات = المدّة × (12 · 4 · 2 · 1)، والتاريخ = أوّل شيك + مدّة
  التحصيل (والشهر القصير آخر يوم فيه)، والرقم = السابق + 1؛ ونهاية العقد = البداية + المدّة − يوم.
* تعديل أيّ شيك بعد التوزيع (والمعدَّل يُعرف)، وإعادة التوزيع تسأل قبل مسح التعديلات.
* الحفظ وسجلّ التعديلات والتعارض والحذف والصلاحيات، والعقار لا يُحذف وله عقود.
* **الجرس:** شيكات العقود غير المحصَّلة مصدر له على تاريخ التنبيه، والمحصَّل يخرج منه، و«✓ تمّ» و«↗ افتح العقد».
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_bell_service as rb
from app.services import realty_lease_service as rl
from app.services import realty_property_service as rp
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
           "service": rl.RealtyLeaseService(temp_db), "bell": rb.RealtyBellService(temp_db)}
    SESSION.clear()


def head(pid, **extra):  # noqa: ANN001, ANN003, ANN201
    """مثال الصورة المعتمدة: سنتان شهريًّا من 01/07/2026، وأوّل شيك 05/07/2026 رقم 5001 بمبلغ 6,500."""
    data = {"lease_code": "", "property_id": pid, "tenant_name": "محمد عبدالله الكواري",
            "start_date": dt.date(2026, 7, 1), "duration_years": 2, "end_date": dt.date(2028, 6, 30),
            "collection_method": "monthly", "cheque_amount": "6500", "first_cheque_date": dt.date(2026, 7, 5),
            "first_cheque_no": "5001", "bank_name": "بنك قطر الوطني (QNB)", "alert_days": 3}
    data.update(extra)
    return data


def save_lease(env, **extra):  # noqa: ANN001, ANN003, ANN201
    service = env["service"]
    data = head(env["pid"], **extra)
    data["lease_code"] = data["lease_code"] or service.next_code()
    return service.save(data, rl.generate_cheques(data))


# ---- السجلّ والسكريبت ----------------------------------------------------------------
def test_registered_in_realty_section():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert [t.code for t in reg.section("realty").targets()] == [
        "realty_customers", "realty_properties", "realty_leases", "realty_reminders", "realty_leases_report", "realty_alerts_report",
        "realty_bell", "realty_settings"]
    codes = {r["permission_code"] for r in reg.build_permission_rows() if r["target_code"] == "realty_leases"}
    assert codes == {f"realty.realty_leases.{a}" for a in ("view", "create", "edit", "save", "delete", "export", "attach")}  # 11-9
    assert "realty_leases" in SCREEN_FACTORIES
    assert FIELD_NAMES["lease_code"] == "رقم العقد" and FIELD_NAMES["first_cheque_no"] == "رقم أوّل شيك"


def test_tables_only_in_realty_schema(env):
    db = env["db"]
    tables = {r["table_name"] for r in db.fetch_all(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'realty'")}
    assert {"leases", "lease_cheques"} <= tables
    assert not db.fetch_all("SELECT 1 FROM information_schema.tables WHERE table_name IN "
                            "('leases', 'lease_cheques') AND table_schema <> 'realty'")
    cols = {r["column_name"] for r in db.fetch_all(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'realty' "
        "AND table_name = 'properties'")}
    assert cols == {"id", "property_code", "property_name", "property_type", "address", "notes", "created_at",
                    "row_version", "customer_id"}  # 0015: العميل مرتبط بالعقار فقط


# ---- التوزيع (حساب خالص) -------------------------------------------------------------
def test_end_date_and_cheques_count():
    assert rl.end_date_for(dt.date(2026, 7, 1), 2) == dt.date(2028, 6, 30)
    assert rl.end_date_for(dt.date(2026, 1, 15), 1) == dt.date(2027, 1, 14)
    assert rl.end_date_for(None, 2) is None and rl.end_date_for(dt.date(2026, 1, 1), 0) is None
    # مثال المستخدم: سنتان ← سنوي 2 · نصف سنوي 4 · (ربع سنوي 8) · شهري 24
    assert [rl.cheques_count(2, m) for m in ("annual", "semiannual", "quarterly", "monthly")] == [2, 4, 8, 24]
    assert rl.cheques_count(3, "monthly") == 36 and rl.cheques_count("", "monthly") == 0
    assert list(rl.METHODS) == ["monthly", "quarterly", "semiannual", "annual"]


def test_cheque_numbers_increase_by_one():
    assert rl.next_cheque_no("5001") == "5002" and rl.next_cheque_no("5001", 23) == "5024"
    assert rl.next_cheque_no("000099") == "000100"                     # تبقى الخانات
    assert rl.next_cheque_no("CHQ-99") == "CHQ-100"
    assert rl.next_cheque_no("٥٠٠١") == "5002"                         # الأرقام العربية
    with pytest.raises(BusinessError, match="ينتهي برقم"):
        rl.next_cheque_no("ABC")


def test_generate_user_example_monthly_24():
    cheques = rl.generate_cheques(head(1))
    assert len(cheques) == 24
    assert [c["cheque_no"] for c in cheques[:3]] == ["5001", "5002", "5003"] and cheques[-1]["cheque_no"] == "5024"
    assert [c["cheque_date"] for c in cheques[:3]] == [dt.date(2026, 7, 5), dt.date(2026, 8, 5), dt.date(2026, 9, 5)]
    assert cheques[-1]["cheque_date"] == dt.date(2028, 6, 5)
    assert all(c["amount"] == Decimal("6500.00") and c["bank_name"] == "بنك قطر الوطني (QNB)"
               and c["alert_days"] == 3 and c["status"] == "pending" for c in cheques)
    annual = rl.generate_cheques(head(1, collection_method="annual"))
    assert [c["cheque_date"] for c in annual] == [dt.date(2026, 7, 5), dt.date(2027, 7, 5)]
    semi = rl.generate_cheques(head(1, collection_method="semiannual"))
    assert [c["cheque_date"] for c in semi] == [dt.date(2026, 7, 5), dt.date(2027, 1, 5), dt.date(2027, 7, 5),
                                                dt.date(2028, 1, 5)]
    assert len(rl.generate_cheques(head(1, collection_method="quarterly"))) == 8


def test_day_31_goes_to_last_day_of_short_month():
    cheques = rl.generate_cheques(head(1, first_cheque_date=dt.date(2027, 1, 31), duration_years=1))
    assert [c["cheque_date"] for c in cheques[:4]] == [dt.date(2027, 1, 31), dt.date(2027, 2, 28),
                                                       dt.date(2027, 3, 31), dt.date(2027, 4, 30)]
    leap = rl.generate_cheques(head(1, first_cheque_date=dt.date(2028, 1, 30), duration_years=1))
    assert leap[1]["cheque_date"] == dt.date(2028, 2, 29) and leap[2]["cheque_date"] == dt.date(2028, 3, 30)


def test_generate_validation():
    for extra, text in (({"collection_method": None}, "طريقة التحصيل"), ({"duration_years": 0}, "مدّة العقد"),
                        ({"cheque_amount": "0"}, "مبلغ الشيك"), ({"first_cheque_date": None}, "تاريخ أوّل شيك"),
                        ({"first_cheque_no": ""}, "رقم أوّل شيك"), ({"bank_name": " "}, "اسم البنك"),
                        ({"alert_days": "-1"}, "التنبيه")):
        with pytest.raises(BusinessError, match=text):
            rl.generate_cheques(head(1, **extra))


def test_edited_fields_and_alert_status():
    header = head(1)
    cheques = rl.generate_cheques(header)
    assert not any(rl.edited_fields(cheques, header))
    cheques[7] = {**cheques[7], "cheque_no": "5108", "bank_name": "بنك الدوحة", "alert_days": 7}
    flags = rl.edited_fields(cheques, header)
    assert flags[7] == {"cheque_no", "bank_name", "alert_days"} and not flags[6]
    extra = rl.edited_fields(cheques + [dict(cheques[0])], header)
    assert len(extra[-1]) == 5                                          # شيك إضافي = كلّه خارج التوزيع
    today = dt.date(2026, 12, 8)
    late = rl.enrich_cheque({**cheques[5]}, today)                      # 05/12/2026 ولم يُحصَّل
    assert late["alert_date"] == dt.date(2026, 12, 2) and late["alert_text"] == "متأخر 3 أيام"
    done = rl.enrich_cheque({**cheques[5], "status": "collected"}, today)
    assert done["alert_text"] == "—" and done["status_text"] == "محصَّل"
    s = rl.cheques_summary([{**c, "status": "collected"} if i < 5 else c for i, c in enumerate(cheques)],
                           dt.date(2028, 6, 30), today)
    assert (s["count"], s["collected"], s["remaining"], s["late"]) == (24, 5, 19, 1)
    assert s["total"] == Decimal("156000.00") and s["collected_total"] == Decimal("32500.00")
    assert s["next"]["cheque_no"] == "5007" and s["next_in"] == 28 and s["end_in"] == 570


# ---- الخدمة ---------------------------------------------------------------------------
def test_save_codes_audit_conflict_delete(env):
    service, db = env["service"], env["db"]
    assert service.next_code() == "LE-1"
    lid = save_lease(env)
    assert service.get(lid)["lease_code"] == "LE-1" and service.next_code() == "LE-2"
    cheques = service.cheques(lid)
    assert len(cheques) == 24 and cheques[0]["cheque_no"] == "5001" and cheques[0]["alert_date"] == dt.date(2026, 7, 2)
    with pytest.raises(BusinessError, match="مستخدم"):
        save_lease(env, lease_code="le-1")                              # بلا اعتبار لحالة الأحرف
    lid2 = save_lease(env, lease_code="le-9")
    assert service.get(lid2)["lease_code"] == "LE-9" and service.next_code() == "LE-10"
    # التعديل: شيك محصَّل وآخر معدَّل
    record = service.get(lid)
    lines = [dict(c) for c in service.cheques(lid)]
    lines[0]["status"] = "collected"
    lines[1]["bank_name"] = "بنك الدوحة"
    service.save(head(env["pid"], lease_code="LE-1"), lines, lid, expected_version=record["row_version"])
    after = service.cheques(lid)
    assert after[0]["status"] == "collected" and after[1]["bank_name"] == "بنك الدوحة"
    with pytest.raises(ConcurrentEditError):
        service.save(head(env["pid"], lease_code="LE-1"), lines, lid, expected_version=record["row_version"])
    audit = db.fetch_all("SELECT action, details FROM sec.audit_log WHERE entity = 'realty.leases' ORDER BY id")
    assert [a["action"] for a in audit] == ["create", "create", "update"]
    assert len(audit[2]["details"]["lines"]["realty.lease_cheques"]["after"]) == 24
    # العقار لا يُحذف وله عقود
    with pytest.raises(BusinessError, match="عقود الإيجار"):
        env["props"].delete(env["pid"])
    service.delete(lid, expected_version=service.get(lid)["row_version"])
    service.delete(lid2)
    assert service.get(lid) is None and db.fetch_value("SELECT COUNT(*) FROM realty.lease_cheques") == 0
    env["props"].delete(env["pid"])                                     # بعد حذف عقوده


def test_save_validation(env):
    service, pid = env["service"], env["pid"]
    cheques = rl.generate_cheques(head(pid))
    for data, lines, text in (
            (head(pid, lease_code="LE-1", property_id=None), cheques, "اختر العقار"),
            (head(pid, lease_code="LE-1", tenant_name=" "), cheques, "اسم المستأجر"),
            (head(pid, lease_code="LE-1", end_date=dt.date(2026, 6, 1)), cheques, "قبل تاريخ بدايته"),
            (head(pid, lease_code="LE-1"), [], "وزّع الشيكات"),
            (head(pid, lease_code="LE-1"), [cheques[0], dict(cheques[0])], "مكرّر"),
            (head(pid, lease_code="LE-1"), [{**cheques[0], "amount": "0"}], "السطر 1"),
            (head(pid, lease_code="LE-1", property_id=999999), cheques, "غير موجود")):
        with pytest.raises(BusinessError, match=text):
            service.check(data, lines)
    # الشيك نفسه في بنكين مختلفين مقبول
    service.check(head(pid, lease_code="LE-1"), [cheques[0], {**cheques[0], "bank_name": "بنك الدوحة"}])


def test_permissions(env):
    service = env["service"]
    SESSION.clear()
    with pytest.raises(PermissionDenied):
        service.list_leases()
    with pytest.raises(PermissionDenied):
        service.save(head(env["pid"], lease_code="LE-1"), rl.generate_cheques(head(env["pid"])))


# ---- الجرس ----------------------------------------------------------------------------
def test_lease_cheques_feed_the_bell_on_alert_date(env):
    service, bell = env["service"], env["bell"]
    data = head(env["pid"], lease_code="LE-1", start_date=TODAY - D(60), end_date=TODAY + D(300), duration_years=1,
                first_cheque_date=TODAY - D(5), alert_days=3)
    lines = rl.generate_cheques(data)[:3]
    lines[0]["status"] = "collected"                                    # فات ومحصَّل ← خارج الجرس
    lines.append({**lines[1], "cheque_no": "7000", "cheque_date": TODAY - D(2), "status": "returned"})  # مرتجع متأخر
    lid = service.save(data, lines)
    rows = [r for r in bell.items() if r["source"] == "lease"]
    assert {r["description"].split(" — ")[0] for r in rows} == {"شيك إيجار رقم 5002", "شيك إيجار رقم 5003",
                                                                  "شيك إيجار رقم 7000"}
    late = next(r for r in rows if "7000" in r["description"])
    assert late["status"] == "late" and late["lease_id"] == lid and late["property_code"] == "RE-3"
    assert late["description"] == "شيك إيجار رقم 7000 — محمد عبدالله الكواري (LE-1)"
    data_load = bell.load()
    assert data_load["by_source"]["lease"] == sum(1 for r in rows if r["attention"])
    assert data_load["by_source"]["property"] == 0
    # «✓ تمّ» و«إرجاع» لشيك
    count = bell.count()
    bell.dismiss(late["id"], "lease")
    assert bell.count() == count - 1
    bell.restore(late["id"], "lease")
    assert bell.count() == count
    with pytest.raises(BusinessError, match="الشيك غير موجود"):
        bell.dismiss(999999, "lease")
    # تحصيل الشيك يُخرجه من الجرس
    record = service.get(lid)
    saved = [dict(c) for c in service.cheques(lid)]
    for c in saved:
        c["status"] = "collected"
    service.save(head(env["pid"], **{k: record[k] for k in ("lease_code", "start_date", "end_date",
                                                              "duration_years", "first_cheque_date")}),
                 saved, lid, expected_version=record["row_version"])
    assert not [r for r in bell.items() if r["source"] == "lease"]
    assert "«الإيجارات»" in rb.BellFilter().describe()
    assert dict((c, a) for c, _n, a in rb.SOURCES)["lease"] is True


# ---- الشاشة ----------------------------------------------------------------------------
def make_screen(env):
    from app.ui.screens.realty_leases_screen import RealtyLeasesScreen

    return RealtyLeasesScreen(env["service"])


def test_screen_new_distribute_edit_and_save(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog
    from app.ui.screens.realty_leases_screen import BANK_COL, DAYS_COL, NO_COL, PILL_COL, STATUS_COL

    screen = make_screen(env)
    try:
        assert screen.position_label.text() == "— من 0"
        screen.new_record()
        assert screen.mode == "new" and screen.lease_code.text() == "LE-1"
        assert screen.method.currentData() == "monthly" and screen.start_date.value() == TODAY
        assert screen.end_date.value() == rl.end_date_for(TODAY, 1)
        # العقار من نافذة البحث المنبثقة (لا قائمة منسدلة)
        monkeypatch.setattr(lookup_dialog.LookupDialog, "exec",
                            lambda self: setattr(self, "selected_id", env["pid"]) or 1)
        screen.pick_property()
        assert screen.property_id == env["pid"] and screen.property_code.text() == "RE-3"
        assert screen.property_dialog.table.rows[0]["property_code"] == "RE-3"
        screen.tenant_name.setText("محمد عبدالله الكواري")
        screen.start_date.set_value(dt.date(2026, 7, 1))
        screen.duration_years.setText("2")
        assert screen.end_date.value() == dt.date(2028, 6, 30)             # تلقائيًّا
        screen.cheque_amount.setText("6500")
        screen.first_cheque_date.set_value(dt.date(2026, 7, 5))
        screen.first_cheque_no.setText("5001")
        screen.bank_name.setText("بنك قطر الوطني (QNB)")
        screen.alert_days.setText("3")
        assert screen.count_view.text() == "24 شيكًا" and screen.total_view.text() == "156,000.00"
        assert screen.count_view.toolTip().startswith("عدد الشيكات = 2 سنة × 12")
        screen.distribute()
        assert len(screen.lines) == 24 and screen.lines[-1]["cheque_no"] == "5024"
        assert screen.cheques_card.value.text() == "24 شيكًا · 156,000.00"
        # تعديل أيّ شيك بعد التوزيع ← الخانة صفراء ✎
        screen._apply_cell(7, NO_COL, "5108")
        screen._apply_cell(7, BANK_COL, "بنك الدوحة")
        screen._apply_cell(7, DAYS_COL, "7")
        assert screen.lines[7]["cheque_no"] == "5108" and screen.lines_table.item(7, NO_COL).text() == "5108 ✎"
        assert screen.lines_table.item(6, NO_COL).text() == "5007"
        screen._apply_cell(0, STATUS_COL, "collected")
        assert screen.lines_table.item(0, PILL_COL).text() == "—" and screen.collected_card.value.text() == "1"
        # ✚ شيك إضافي بعد آخر شيك
        screen._apply_cell(24, NO_COL, "9001")
        assert screen.lines[-1]["cheque_date"] == dt.date(2028, 7, 5) and len(screen.lines) == 25
        # إعادة التوزيع تسأل قبل مسح التعديلات — «لا» ← لا تغيير
        env["answers"]["yes"] = False
        screen.distribute()
        assert len(screen.lines) == 25 and "معدَّل" in env["shown"][-1] and "محصَّل" in env["shown"][-1]
        env["answers"]["yes"] = True
        del screen.lines[-1]
        screen._after_lines_change()
        screen.save()
        assert screen.mode == "view" and "saved" in env["shown"]
        saved = env["service"].cheques(screen.current_id)
        assert saved[7]["bank_name"] == "بنك الدوحة" and saved[0]["status"] == "collected"
        assert screen.lines_table.item(7, BANK_COL).text() == "بنك الدوحة ✎"   # بعد الحفظ يبقى معروفًا
        assert screen.position_label.text() == "1 من 1"
    finally:
        screen.close()


def test_customer_follows_property_read_only(env, monkeypatch):
    from app.services.realty_customer_service import RealtyCustomerService
    from app.ui.dialogs.lookup_dialog import LookupDialog

    customers = RealtyCustomerService(env["db"])
    code = customers.save("أحمد سالم المنصوري")
    props = env["props"]
    linked = props.save({"property_code": "RE-4", "property_name": "عمارة النخيل",
                         "property_type": "عمارة سكنية", "customer_id": code}, [])
    s = make_screen(env)
    s.new_record()
    s.tenant_name.setText("محمد عبدالله الكواري")
    assert s.customer_name.isReadOnly() and not s.customer_name.text()
    choices = iter([linked, env["pid"], linked])
    monkeypatch.setattr(LookupDialog, "exec", lambda dlg: setattr(dlg, "selected_id", next(choices)) or 1)
    s.property_button.click()
    assert s.customer_name.text() == "أحمد سالم المنصوري"
    assert "customer_name" not in s.collect() and "customer_id" not in s.collect()
    s.property_button.click()
    assert not s.customer_name.text() and not s.customer_name.toolTip()
    s.property_button.click()
    assert s.tenant_name.text() == "محمد عبدالله الكواري"
    lid = save_lease(env, property_id=linked)
    s.cancel()
    saved = make_screen(env)
    assert saved.current_id == lid and saved.customer_name.text() == "أحمد سالم المنصوري"
    assert saved.customer_name.isReadOnly()
    saved.edit_record()
    assert saved.customer_name.isReadOnly()
    saved.cancel()
    customers.save("اسم محدّث", code, 1)
    saved.refresh_screen()
    assert saved.customer_name.text() == "اسم محدّث"
    props.save({**props.get(linked), "customer_id": None}, [], linked)
    saved.refresh_screen()
    assert not saved.customer_name.text()
    saved.new_record()
    assert not saved.customer_name.text() and not saved.customer_name.placeholderText()


def test_screen_edit_navigate_delete(env):
    save_lease(env)
    save_lease(env, tenant_name="سالم المري")
    screen = make_screen(env)
    try:
        assert screen.lease_code.text() == "LE-1" and len(screen.lines) == 24
        screen.go_next()
        assert screen.tenant_name.text() == "سالم المري" and screen.position_label.text() == "2 من 2"
        screen.go_first()
        screen.edit_record()
        screen.lines_table.select_index(0)
        screen.remove_line()
        assert len(screen.lines) == 23
        screen.lease_code.setText("LE-2")
        assert not screen.code_warning.isHidden()
        screen.save()
        assert screen.mode == "edit" and "مستخدم" in env["shown"][-1]
        screen.lease_code.setText("LE-1")
        screen.distribute()                                             # لا تعديلات ← بلا سؤال
        assert len(screen.lines) == 24
        screen.save()
        assert screen.mode == "view" and len(env["service"].cheques(screen.current_id)) == 24
        assert screen.show_lease(screen.table.rows[1]["id"]) and screen.lease_code.text() == "LE-2"
        screen.delete()
        assert screen.lease_code.text() == "LE-1" and screen.position_label.text() == "1 من 1"
    finally:
        screen.close()


def test_open_lease_from_bell(env, qapp, monkeypatch):
    from app.ui import main_window as mw

    class FakeAuth:
        def current_user_photo(self):  # noqa: ANN201
            return None

        def logout(self) -> None:
            pass

    lid = save_lease(env, start_date=TODAY - D(30), end_date=TODAY + D(330), duration_years=1,
                     first_cheque_date=TODAY - D(2))
    opened: list = []

    def factory():  # noqa: ANN202
        screen = make_screen(env)
        opened.append(screen)
        return screen

    monkeypatch.setattr(mw, "_info", lambda *_a: None)
    win = mw.MainWindow(auth_service=FakeAuth(), factories={"realty_leases": factory},
                        bell_service_factory=lambda: rb.RealtyBellService(env["db"]))
    try:
        win.resize(1366, 768)
        win.show()
        qapp.processEvents()
        win.bell.refresh()
        assert win.bell.count >= 1
        win.open_bell()
        qapp.processEvents()
        panel = win.bell_panel
        assert "الإيجارات" in panel.source_chips["lease"].text()
        row = next(r for r in panel.rows if r["source"] == "lease")
        panel._open(row)
        qapp.processEvents()
        assert opened and opened[-1].current_id == lid and not panel.isVisible()
    finally:
        for w in list(win.open_windows.values()):
            w.close()
        win._quitting = True
        win.close()
