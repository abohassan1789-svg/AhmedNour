"""اختبارات «تقرير الإشعارات» — قسم العقارات (المرحلة 11، الخطوة 11-7) على قاعدة اختبار مؤقّتة.

* بنود المستخدم (2026-12-08): المصادر الثلاثة معًا كالجرس (تكويد العقارات · شيكات الإيجار غير المحصَّلة · التذكيرات)؛
  الفلاتر (المصدر · العقار · من/إلى بتاريخ التنبيه · الحالة · ما تمّ يظهر/لا يظهر)؛ والتجميع (العقار · المصدر · الحالة ·
  الشهر · بدون)؛ والكروت الخمسة؛ والرسم الدائري بالعدد.
* الحالة و«المتبقي» على تاريخ التنبيه بدالّة الجرس نفسها، وما عُلِّم «تمّ» حالته «تمّت». قراءة فقط.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_alerts_report_service as ra
from app.services import realty_bell_service as rb
from app.services import realty_lease_service as rl
from app.services import realty_property_service as rp
from app.services import realty_reminder_service as rm
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

TODAY = dt.date(2026, 12, 8)
CODE = "realty.realty_alerts_report"


def _r(text, due, days):  # noqa: ANN001, ANN202
    return {"description": text, "due_date": due, "alert_days": days}


@pytest.fixture()
def env(qapp, temp_db, monkeypatch, tmp_path):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    shown: list[str] = []
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    from app.ui.common import report_columns
    monkeypatch.setattr(report_columns, "prefs_path", lambda: tmp_path / "report_columns.json")
    props = rp.RealtyPropertyService(temp_db)
    # تكويد العقارات (3): نبّه الآن · متأخر ثمّ يُعلَّم «تمّ» · لم يحِن
    p3 = props.save({"property_code": "RE-3", "property_name": "عمارة الوعب", "property_type": "عمارة سكنية"}, [
        _r("تجديد عقد صيانة المصاعد", dt.date(2026, 12, 15), 10), _r("دفع رسوم الصيانة", dt.date(2026, 11, 30), 0)])
    p5 = props.save({"property_code": "RE-5", "property_name": "فيلا الدفنة", "property_type": "فيلا"}, [
        _r("تجديد شهادة الدفاع المدني", dt.date(2027, 4, 30), 31)])
    # الإيجارات: 12 شيكًا شهريًّا من 01/11/2026 (نوفمبر محصَّل فيخرج) ← 11 إشعارًا: متأخر 1 · قريبًا 2 · لم يحِن 8
    leases = rl.RealtyLeaseService(temp_db)
    data = {"lease_code": "LE-1", "property_id": p3, "tenant_name": "محمد الكبيسي", "start_date": dt.date(2026, 11, 1),
            "duration_years": 1, "end_date": dt.date(2027, 10, 31), "collection_method": "monthly",
            "cheque_amount": "8000", "first_cheque_date": dt.date(2026, 11, 1), "first_cheque_no": "5001",
            "bank_name": "بنك قطر الوطني (QNB)", "alert_days": 7}
    lease = leases.save(data, rl.generate_cheques(data))
    temp_db.execute("UPDATE realty.lease_cheques SET status = 'collected' WHERE lease_id = %s AND line_no = 1",
                    [lease])
    # التذكيرات (3): عامّ مستحقّ اليوم · على RE-5 نبّه الآن · عامّ «تمّ»
    reminders = rm.RealtyReminderService(temp_db)
    base = {"reminder_type": "تجديد رخصة", "notes": ""}
    reminders.save({**base, "reminder_code": "RM-1", "description": "تجديد السجلّ التجاري للمكتب",
                    "property_id": None, "due_date": dt.date(2026, 12, 8), "alert_days": "5"})
    reminders.save({**base, "reminder_code": "RM-2", "description": "تجديد التأمين على الفيلا", "property_id": p5,
                    "due_date": dt.date(2026, 12, 20), "alert_days": "15"})
    r3 = reminders.save({**base, "reminder_code": "RM-3", "description": "دفع رسوم البلدية", "property_id": None,
                         "due_date": dt.date(2026, 11, 15), "alert_days": "0"})
    reminders.set_done(r3, True)
    fee = temp_db.fetch_value("SELECT id FROM realty.property_reminders WHERE description = 'دفع رسوم الصيانة'")
    rb.RealtyBellService(temp_db).dismiss(fee)
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "p3": p3, "p5": p5,
           "service": ra.RealtyAlertsReportService(temp_db)}
    SESSION.clear()


def run(env, **kwargs):  # noqa: ANN001, ANN003, ANN201
    return env["service"].run(ra.ReportFilters(**kwargs), today=TODAY)


def _screen(env):  # noqa: ANN001, ANN202
    from app.ui.screens.realty_alerts_report_screen import RealtyAlertsReportScreen

    return RealtyAlertsReportScreen(env["service"], today=TODAY)


def _headers(screen) -> list[str]:  # noqa: ANN001
    t = screen.table
    return [t.horizontalHeaderItem(i).text() for i in range(t.columnCount())]


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registered_inside_realty_section(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    target = next(t for t in reg.section("realty").targets() if t.code == "realty_alerts_report")
    assert target.kind == "report" and target.name_ar == "تقرير الإشعارات"
    assert target.action_codes() == ("view", "preview", "print", "export")
    assert "realty_alerts_report" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in env["db"].fetch_all(
        "SELECT permission_code FROM sec.permissions WHERE module_code = 'realty'")}
    assert {f"{CODE}.{a}" for a in ("view", "preview", "print", "export")} <= codes


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("rlt")


# ---- الحسابات -------------------------------------------------------------------------------------
def test_cards_and_states(env):
    data = run(env)
    rows, c = data["rows"], data["cards"]
    assert c["count"] == len(rows) == 17
    assert c["by_source"] == {"property": 3, "lease": 11, "manual": 3}
    assert (c["late"], c["now"], c["soon"], c["later"], c["done"]) == (1, 3, 2, 9, 2)
    assert c["in_bell"] == 4 and c["amount"] == 11 * 8000          # المحصَّل ليس إشعارًا
    # كالجرس تمامًا: الحالات نفسها لما لم يُعلَّم «تمّ»
    bell = [rb.classify(r, TODAY) for r in env["service"].repository.items()]
    assert sorted(r["status"] for r in bell if not r["dismissed"]) == sorted(
        r["state"] for r in rows if r["state"] != ra.STATE_DONE)


def test_row_texts(env):
    rows = {r["description_text"]: r for r in run(env)["rows"]}
    lift = rows["تجديد عقد صيانة المصاعد"]
    assert (lift["source_name"], lift["state_text"], lift["left"]) == ("العقارات", "نبّه الآن", "الاستحقاق بعد 7 أيام")
    assert lift["alert_date"] == dt.date(2026, 12, 5) and lift["amount"] is None
    dec = rows["شيك إيجار رقم 5002 — محمد الكبيسي (LE-1)"]
    assert (dec["state_text"], dec["left"], dec["amount"]) == ("متأخر", "متأخر 7 أيام", 8000)
    general = rows["تجديد السجلّ التجاري للمكتب (RM-1)"]
    assert (general["property_code"], general["property_name"], general["state_text"]) == (
        "", "تذكير عامّ", "مستحقّ اليوم")
    done = rows["دفع رسوم البلدية (RM-3)"]
    assert (done["state"], done["state_text"], done["left"]) == ("done", "✓ تمّ", "—") and done["done_text"]
    fee = rows["دفع رسوم الصيانة"]
    assert fee["state_text"] == "✓ تمّ" and fee["done_text"]
    assert all(rows[k]["done_text"] == "" for k in rows if rows[k]["state"] != "done")


def test_sorted_by_alert_date(env):
    rows = run(env)["rows"]
    alerts = [r["alert_date"] for r in rows]
    assert alerts == sorted(alerts)
    assert rows[0]["description_text"] == "دفع رسوم البلدية (RM-3)"


@pytest.mark.parametrize(("kwargs", "count"), [
    ({"source": "property"}, 3),
    ({"source": "lease"}, 11),
    ({"source": "manual"}, 3),
    ({"property_id": "p3"}, 2 + 11),
    ({"property_id": "p5"}, 2),
    ({"alert_from": dt.date(2026, 12, 1), "alert_to": dt.date(2026, 12, 31)}, 4),
    ({"alert_to": dt.date(2026, 11, 30)}, 3),
    ({"status": "late"}, 1),
    ({"status": "today"}, 1),
    ({"status": "alert"}, 2),
    ({"status": "soon"}, 2),
    ({"status": "later"}, 9),
    ({"show_done": False}, 15),
    ({"show_done": False, "source": "manual"}, 2),
    ({"source": "lease", "status": "soon"}, 2),
])
def test_filters(env, kwargs, count):
    kwargs = {k: (env[v] if k == "property_id" else v) for k, v in kwargs.items()}
    assert run(env, **kwargs)["cards"]["count"] == count


def test_bad_inputs_are_business_errors(env):
    with pytest.raises(BusinessError):
        run(env, alert_from=dt.date(2026, 12, 31), alert_to=dt.date(2026, 12, 1))
    with pytest.raises(BusinessError):
        run(env, source="whatsapp")
    with pytest.raises(BusinessError):
        run(env, status="done")


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    run(env, status="late")
    assert len(calls) == 1


def test_groups(env):
    rows = run(env)["rows"]
    props = ra.group_rows(rows, "property")
    assert [(g["name"], g["count"], g["in_bell"]) for g in props] == [
        ("RE-3 — عمارة الوعب (عمارة سكنية)", 13, 2), ("RE-5 — فيلا الدفنة (فيلا)", 2, 1),
        ("تذكير عامّ (بلا عقار)", 2, 1)]
    assert props[0]["amount"] == 88000 and props[2]["id"] == 0
    assert [g["id"] for g in ra.group_rows(rows, "source")] == ["property", "lease", "manual"]
    assert [(g["id"], g["count"]) for g in ra.group_rows(rows, "status")] == [
        ("late", 1), ("today", 1), ("alert", 2), ("soon", 2), ("later", 9), ("done", 2)]
    months = ra.group_rows(rows, "month")
    assert months[0]["name"] == "11/2026" and sum(g["count"] for g in months) == 17


@pytest.mark.parametrize("key", ["status", "source", "property"])
def test_pie_counts(env, key):
    rows = run(env)["rows"]
    assert sum(s["amount"] for s in ra.pie_slices(rows, key)) == 17
    assert [s["amount"] for s in ra.pie_slices(rows, "property", limit=1)] == [13, 4]


def test_report_is_read_only(env):
    db = env["db"]
    snap = lambda: (db.fetch_all("SELECT * FROM realty.reminder_dismissals ORDER BY id"),  # noqa: E731
                    db.fetch_all("SELECT id, done_at FROM realty.reminders ORDER BY id"))
    before = snap()
    run(env)
    run(env, show_done=False)
    assert snap() == before


# ---- الشاشة --------------------------------------------------------------------------------------
def test_screen_shows_cards_table_and_pie(env, qapp):
    s = _screen(env)
    assert s.card_total.value.text() == "17" and s.card_total.sub.text() == "🏘 3 · 📝 11 · 📌 3"
    assert (s.card_late.value.text(), s.card_now.value.text(), s.card_soon.value.text(),
            s.card_done.value.text()) == ("1", "3", "2", "2")
    assert s.total_label.text() == "17" and "في الجرس الآن: 4" in s.count_label.text()
    assert "88,000.00" in s.count_label.text()
    # مجمَّع بالعقار افتراضيًّا: الكود والاسم في سطر المجموعة
    assert "كود العقار" not in _headers(s) and "بيان الإشعار" in _headers(s) and "المتبقي" in _headers(s)
    assert s.table.rowCount() == 3 + 17
    assert s.table.item(0, 0).text().startswith("▾ RE-3 — عمارة الوعب (عمارة سكنية) · 13 إشعارًا · في الجرس 2")
    assert s.legend.rowCount() == 6 and s.donut.total == 17


def test_screen_grouping_collapse(env, qapp):
    s = _screen(env)
    general_head = 3 + 13 + 2 - 1                              # رأس «تذكير عامّ» (معرّفه 0)
    assert s.table.item(general_head, 0).text().startswith("▾ تذكير عامّ (بلا عقار)")
    s._cell_clicked(general_head, 0)
    assert s.table.isRowHidden(general_head + 1) and s.table.isRowHidden(general_head + 2)
    s.toggle_all()
    assert s.collapse_button.text() == "⊞ فتح الكلّ"
    s.set_group(None)
    assert s.table.rowCount() == 17 and "كود العقار" in _headers(s)
    s.set_group("status")
    assert "الحالة" not in _headers(s) and s.table.item(0, 0).text().startswith("▾ متأخر")
    s.set_group("source")
    assert s.table.item(0, 0).text().startswith("▾ 🏘 تكويد العقارات")


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.source_buttons["lease"].click()
    assert s.card_total.value.text() == "11"
    s.status_buttons["soon"].click()
    assert s.card_total.value.text() == "2" and "الحالة: قريبًا" in s.filter_text()
    s.reset_filters()
    assert s.card_total.value.text() == "17"
    s.done_buttons[False].click()
    assert s.card_total.value.text() == "15" and "دون ما تمّ" in s.filter_text()
    s.property.set_value(env["p5"], "RE-5 فيلا الدفنة")
    assert s.show_report() and s.card_total.value.text() == "2"
    s.alert_from.set_value(dt.date(2026, 12, 31))
    s.alert_to.set_value(dt.date(2026, 12, 1))
    assert not s.show_report() and env["shown"]


def test_screen_pie_switch(env, qapp):
    s = _screen(env)
    s.pie_buttons["source"].click()
    assert [s.legend.item(i, 0).text() for i in range(3)] == ["تكويد العقارات", "الإيجارات", "التذكيرات"]
    s.pie_buttons["property"].click()
    assert s.legend.item(0, 0).text().startswith("RE-3")


def test_excel_and_pdf(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "alerts.xlsx"
    assert s.export_to(path)
    wb = load_workbook(path)
    assert wb.sheetnames == ["التقرير", "ملخّص بالعقار", "ملخّص بالمصدر", "ملخّص بالحالة"]
    ws = wb["التقرير"]
    heads = [ws.cell(6, i).value for i in range(1, ws.max_column + 1)]
    assert heads[:4] == ["المصدر", "كود العقار", "اسم العقار", "بيان الإشعار"]
    assert [wb["ملخّص بالمصدر"].cell(3, i).value for i in range(2, 4)] == ["عدد الإشعارات", "في الجرس"]
    assert "17 إشعارًا" in env["shown"][-1]
    doc = s.print_document()
    assert doc.title == "تقرير الإشعارات" and len(doc.cards) == 5 and len(doc.rows) == 17
    assert doc.total_text == "88,000.00" and doc.total_label == "مبالغ الشيكات" and doc.filter_text == "كلّ الإشعارات"
    pdf = env["tmp"] / "a.pdf"
    assert s.write_pdf(pdf) >= 1 and pdf.read_bytes()[:4] == b"%PDF"


def test_buttons_follow_permissions(env, qapp):
    SESSION.clear()
    SESSION.start({"id": 3, "username": "viewer", "is_admin": False}, {f"{CODE}.view"})
    s = _screen(env)
    assert not (s.preview_button.isEnabled() or s.print_button.isEnabled() or s.excel_button.isEnabled())
    SESSION.clear()
    SESSION.start({"id": 3, "username": "viewer", "is_admin": False},
                  {f"{CODE}.{a}" for a in ("view", "preview", "print", "export")})
    s = _screen(env)
    assert s.preview_button.isEnabled() and s.print_button.isEnabled() and s.excel_button.isEnabled()
