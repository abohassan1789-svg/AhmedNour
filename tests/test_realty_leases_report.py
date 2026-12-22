"""اختبارات «تقرير الإيجارات» — قسم العقارات (المرحلة 11، الخطوة 11-7) على قاعدة اختبار مؤقّتة.

* بنود المستخدم (2026-12-08): سطر لكلّ شيك؛ الفلاتر (العقار · المستأجر · من/إلى بتاريخ الشيك · البنك · طريقة التحصيل ·
  حالة الشيك ومعها «متأخر»)؛ و«عرض: الشيكات | العقود»؛ والتجميع (العقد · العقار · المستأجر · الشهر · بدون)؛ والكروت
  الخمسة؛ والرسم الدائري (الحالة · العقار · البنك).
* بقالب التقارير المعتمد «مثل السابق»: المعاينة والطباعة وPDF وExcel واختيار الأعمدة والصلاحيات. قراءة فقط.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_lease_service as rl
from app.services import realty_leases_report_service as rr
from app.services import realty_property_service as rp
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

TODAY = dt.date(2026, 12, 8)
CODE = "realty.realty_leases_report"
QNB, RAYAN = "بنك قطر الوطني (QNB)", "مصرف الريان"


def _lease(service, pid, tenant, start, method, amount, first_no, bank, alert):  # noqa: ANN001, ANN201
    data = {"lease_code": service.next_code(), "property_id": pid, "tenant_name": tenant, "start_date": start,
            "duration_years": 1, "end_date": rl.end_date_for(start, 1), "collection_method": method,
            "cheque_amount": str(amount), "first_cheque_date": start, "first_cheque_no": first_no, "bank_name": bank,
            "alert_days": alert}
    return service.save(data, rl.generate_cheques(data))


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
    p3 = props.save({"property_code": "RE-3", "property_name": "عمارة الوعب", "property_type": "عمارة سكنية",
                     "address": "الوعب"}, [])
    p5 = props.save({"property_code": "RE-5", "property_name": "فيلا الدفنة", "property_type": "فيلا",
                     "address": "الدفنة"}, [])
    leases = rl.RealtyLeaseService(temp_db)
    # LE-1: شهري 12 شيكًا × 8,000 (يناير…ديسمبر 2026): 10 محصَّلة، ونوفمبر مرتجع، وديسمبر لم يُحصَّل (متأخر 7 أيام)
    l1 = _lease(leases, p3, "محمد الكبيسي", dt.date(2026, 1, 1), "monthly", 8000, "5001", QNB, 7)
    # LE-2: ربع سنوي 4 × 10,000 (مارس · يونيو · سبتمبر · ديسمبر): الأوّلان محصَّلان، والآخران متأخران
    l2 = _lease(leases, p5, "شركة النخبة للتجارة", dt.date(2026, 3, 1), "quarterly", 10000, "7701", RAYAN, 14)
    # LE-3: سنوي شيك واحد 50,000 في 01/01/2027 — لم يُحصَّل ولم يتأخّر
    l3 = _lease(leases, p3, "سالم المري", dt.date(2027, 1, 1), "annual", 50000, "9001", QNB, 0)
    temp_db.execute("UPDATE realty.lease_cheques SET status = 'collected' WHERE lease_id = %s AND line_no <= 10", [l1])
    temp_db.execute("UPDATE realty.lease_cheques SET status = 'returned' WHERE lease_id = %s AND line_no = 11", [l1])
    temp_db.execute("UPDATE realty.lease_cheques SET status = 'collected' WHERE lease_id = %s AND line_no <= 2", [l2])
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "p3": p3, "p5": p5, "leases": (l1, l2, l3),
           "service": rr.RealtyLeasesReportService(temp_db)}
    SESSION.clear()


def run(env, **kwargs):  # noqa: ANN001, ANN003, ANN201
    return env["service"].run(rr.ReportFilters(**kwargs), today=TODAY)


def _screen(env):  # noqa: ANN001, ANN202
    from app.ui.screens.realty_leases_report_screen import RealtyLeasesReportScreen

    return RealtyLeasesReportScreen(env["service"], today=TODAY)


def _headers(screen) -> list[str]:  # noqa: ANN001
    t = screen.table
    return [t.horizontalHeaderItem(i).text() for i in range(t.columnCount())]


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registered_inside_realty_section(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    targets = [t.code for t in reg.section("realty").targets()]
    assert targets == ["realty_customers", "realty_properties", "realty_leases", "realty_reminders", "realty_leases_report",
                       "realty_alerts_report", "realty_bell", "realty_settings"]
    target = next(t for t in reg.section("realty").targets() if t.code == "realty_leases_report")
    assert target.kind == "report" and target.name_ar == "تقرير الإيجارات"
    assert target.action_codes() == ("view", "preview", "print", "export")
    assert "realty_leases_report" in SCREEN_FACTORIES
    assert not [t for s in reg.SECTIONS if s.id == "rep" for t in s.targets() if t.code.startswith("realty")]


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("rlt")
    with pytest.raises(PermissionDenied):
        env["service"].banks()


# ---- الحسابات -------------------------------------------------------------------------------------
def test_cards_and_late_cheques(env):
    data = run(env)
    rows, c = data["rows"], data["cards"]
    assert len(rows) == 17 and c["count"] == 17 and c["leases"] == 3
    assert c["total"] == 96000 + 40000 + 50000
    assert c["collected"] == 80000 + 20000 and c["collected_count"] == 12
    assert c["returned"] == 8000 and c["returned_count"] == 1
    assert c["late"] == 8000 + 20000 and c["late_count"] == 3                # فات تاريخها ولم تُحصَّل
    assert c["pending"] == 28000 + 50000 and c["pending_count"] == 4         # والمتأخر جزء من غير المحصَّل
    assert c["collected"] + c["pending"] + c["returned"] == c["total"]
    dec = next(r for r in rows if r["cheque_no"] == "5012")
    assert (dec["cheque_date"], dec["state"], dec["state_text"]) == (dt.date(2026, 12, 1), "late", "متأخر 7 أيام")
    assert dec["alert_date"] == dt.date(2026, 11, 24)                         # تاريخ الشيك − 7 أيام
    assert dec["property_title"] == "RE-3 عمارة الوعب" and dec["method_name"] == "شهري"
    future = next(r for r in rows if r["cheque_no"] == "9001")
    assert (future["state"], future["state_text"], future["alert_date"]) == ("pending", "لم يُحصَّل", dt.date(2027, 1, 1))
    # الترتيب: العقد بالرقم ثمّ ترتيب الشيك
    assert [r["lease_code"] for r in rows][:13] == ["LE-1"] * 12 + ["LE-2"]
    assert [r["cheque_no"] for r in rows[:3]] == ["5001", "5002", "5003"]


@pytest.mark.parametrize(("kwargs", "count", "total"), [
    ({"property_id": "p5"}, 4, 40000),
    ({"tenant_text": "الكبيسي"}, 12, 96000),
    ({"tenant_text": "نخبة"}, 4, 40000),
    ({"date_from": dt.date(2026, 12, 1)}, 3, 8000 + 10000 + 50000),
    ({"date_from": dt.date(2026, 6, 1), "date_to": dt.date(2026, 6, 30)}, 2, 18000),
    ({"date_to": dt.date(2026, 1, 31)}, 1, 8000),
    ({"bank_name": RAYAN}, 4, 40000),
    ({"bank_name": " بنك قطر الوطني (qnb) "}, 13, 146000),
    ({"method": "annual"}, 1, 50000),
    ({"method": "quarterly"}, 4, 40000),
    ({"status": "collected"}, 12, 100000),
    ({"status": "returned"}, 1, 8000),
    ({"status": "pending"}, 4, 78000),
    ({"status": "late"}, 3, 28000),
    ({"status": "late", "property_id": "p3"}, 1, 8000),
])
def test_filters(env, kwargs, count, total):
    kwargs = {k: (env[v] if k == "property_id" else v) for k, v in kwargs.items()}
    c = run(env, **kwargs)["cards"]
    assert (c["count"], c["total"]) == (count, total)


def test_bad_inputs_are_business_errors(env):
    with pytest.raises(BusinessError):
        run(env, date_from=dt.date(2026, 12, 1), date_to=dt.date(2026, 1, 1))
    with pytest.raises(BusinessError):
        run(env, method="weekly")
    with pytest.raises(BusinessError):
        run(env, status="lost")


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    run(env, status="late", tenant_text="م")
    assert len(calls) == 1


def test_lookup_and_banks(env):
    rows = env["service"].lookup("rlt")
    assert [(r["property_code"], r["name"], r["property_type"]) for r in rows] == [
        ("RE-3", "عمارة الوعب", "عمارة سكنية"), ("RE-5", "فيلا الدفنة", "فيلا")]
    assert env["service"].banks() == sorted([QNB, RAYAN])
    with pytest.raises(ValueError):
        env["service"].repository.lookup("prj")


def test_count_text():
    assert [rr.count_text(n) for n in (1, 2, 3, 10, 11, 24)] == [
        "شيك واحد", "شيكان", "3 شيكات", "10 شيكات", "11 شيكًا", "24 شيكًا"]
    assert rr.count_text(2, "عقد", "عقدان", "عقود", "عقدًا") == "عقدان"


@pytest.mark.parametrize("key", ["lease", "property", "tenant", "month"])
def test_groups_partition_the_total(env, key):
    data = run(env)
    groups = rr.group_rows(data["rows"], key)
    assert sum(g["total"] for g in groups) == data["cards"]["total"]
    assert sum(g["count"] for g in groups) == 17
    for g in groups:
        assert g["collected"] + g["pending"] + g["returned"] == g["total"]


def test_group_names_and_order(env):
    rows = run(env)["rows"]
    leases = rr.group_rows(rows, "lease")
    assert [g["name"].split(" — ")[0] for g in leases] == ["LE-1", "LE-2", "LE-3"]
    assert leases[0]["name"] == ("LE-1 — عمارة الوعب (RE-3) · محمد الكبيسي · شهري · 01/01/2026 إلى 31/12/2026")
    assert (leases[0]["collected"], leases[0]["returned"], leases[0]["late"]) == (80000, 8000, 8000)
    props = rr.group_rows(rows, "property")
    assert [(g["name"], g["leases"], g["count"]) for g in props] == [("RE-3 — عمارة الوعب", 2, 13),
                                                                    ("RE-5 — فيلا الدفنة", 1, 4)]
    months = rr.group_rows(rows, "month")
    assert months[0]["name"] == "01/2026" and months[-1]["name"] == "01/2027"
    dec = next(g for g in months if g["name"] == "12/2026")
    assert (dec["count"], dec["total"], dec["late"]) == (2, 18000, 18000)


def test_lease_rows(env):
    rows = rr.lease_rows(run(env)["rows"])
    assert [(r["lease_code"], r["cheques"], r["amount"], r["collected"], r["pending"], r["returned"], r["late"])
            for r in rows] == [("LE-1", 12, 96000, 80000, 8000, 8000, 8000),
                               ("LE-2", 4, 40000, 20000, 20000, 0, 20000),
                               ("LE-3", 1, 50000, 0, 50000, 0, 0)]
    assert rows[1]["method_name"] == "ربع سنوي" and rows[1]["property_title"] == "RE-5 فيلا الدفنة"
    # بالفلاتر نفسها: فترة ديسمبر وحدها
    dec = rr.lease_rows(run(env, date_from=dt.date(2026, 12, 1), date_to=dt.date(2026, 12, 31))["rows"])
    assert [(r["lease_code"], r["cheques"], r["amount"]) for r in dec] == [("LE-1", 1, 8000), ("LE-2", 1, 10000)]


@pytest.mark.parametrize("key", ["status", "property", "bank"])
def test_pie_slices_sum_to_total(env, key):
    data = run(env)
    slices = rr.pie_slices(data["rows"], key)
    assert sum(s["amount"] for s in slices) == data["cards"]["total"]


def test_pie_status_order_and_others(env):
    rows = run(env)["rows"]
    assert [(s["kind"], s["amount"]) for s in rr.pie_slices(rows, "status")] == [
        ("pending", 50000), ("collected", 100000), ("late", 28000), ("returned", 8000)]
    banks = rr.pie_slices(rows, "bank", limit=1)
    assert [(s["title"], s["amount"]) for s in banks] == [(QNB, 146000), ("أخرى", 40000)]


def test_report_is_read_only(env):
    db = env["db"]
    before = db.fetch_all("SELECT c.id, c.status FROM realty.lease_cheques c ORDER BY c.id")
    run(env)
    rr.lease_rows(run(env, status="late")["rows"])
    assert db.fetch_all("SELECT c.id, c.status FROM realty.lease_cheques c ORDER BY c.id") == before


# ---- الشاشة --------------------------------------------------------------------------------------
def test_screen_shows_cards_table_and_pie(env, qapp):
    s = _screen(env)
    assert s.card_total.value.text() == "186,000.00" and "17 شيكًا" in s.card_total.sub.text()
    assert "3 عقود" in s.card_total.sub.text()
    assert s.card_collected.value.text() == "100,000.00" and s.card_late.value.text() == "28,000.00"
    assert s.card_pending.value.text() == "78,000.00" and s.card_returned.value.text() == "8,000.00"
    assert s.total_label.text() == "186,000.00"
    # مجمَّع بالعقد افتراضيًّا: رقم العقد في سطر المجموعة لا عمودًا
    assert "رقم العقد" not in _headers(s) and "رقم الشيك" in _headers(s) and "حالة الشيك" in _headers(s)
    assert s.table.rowCount() == 3 * 2 + 17
    assert s.table.item(0, 0).text().startswith("▾ LE-1 — عمارة الوعب")
    assert "12 شيكًا" in s.table.item(0, 0).text() and "96,000.00" in s.table.item(0, 0).text()
    sub = s.table.item(13, 0)
    assert sub.text() == "إجمالي LE-1"
    amount_col = _headers(s).index("المبلغ")
    assert s.table.item(13, amount_col).text() == "96,000.00"
    assert "مرتجع 8,000.00" in s.table.item(13, amount_col + 1).text()
    state_col = _headers(s).index("حالة الشيك")
    assert s.table.item(12, state_col).text() == "متأخر 7 أيام"
    assert s.legend.rowCount() == 4 and s.donut.total == 186000


def test_screen_grouping_collapse_and_view(env, qapp):
    s = _screen(env)
    s._cell_clicked(0, 0)                                    # طيّ LE-1
    assert all(s.table.isRowHidden(i) for i in range(1, 14)) and s.table.item(0, 0).text().startswith("▸")
    s.toggle_all()
    assert s.collapse_button.text() == "⊞ فتح الكلّ"
    s.set_group(None)
    assert s.table.rowCount() == 17 and "رقم العقد" in _headers(s)
    s.set_group("property")
    assert "كود العقار" not in _headers(s) and s.table.item(0, 0).text().startswith("▾ RE-3 — عمارة الوعب")
    s.set_group("month")
    assert s.table.item(0, 0).text().startswith("▾ 01/2026")
    s.view_buttons["leases"].click()
    assert s.view == "leases" and s.table.rowCount() == 3
    assert _headers(s)[:4] == ["رقم العقد", "العقار", "اسم العميل", "المستأجر"] and "المتأخر" in _headers(s)
    assert not s.group_buttons["lease"].isEnabled()
    s.view_buttons["cheques"].click()
    assert s.table.rowCount() == 13 * 2 + 17                 # مجمَّع بالشهر: 13 شهرًا (يناير 2026 … يناير 2027)


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.status_buttons["late"].click()
    assert s.card_total.value.text() == "28,000.00" and s.table.rowCount() == 2 * 2 + 3
    s.bank.setCurrentIndex(s.bank.findData(RAYAN))
    assert s.card_total.value.text() == "20,000.00"
    s.method.setCurrentIndex(s.method.findData("monthly"))
    assert s.card_total.value.text() == "0.00" and s.table.rowCount() == 0
    s.reset_filters()
    assert s.card_total.value.text() == "186,000.00" and s.status is None and s.bank.currentIndex() == 0
    s.tenant.setText("المري")
    s.tenant.returnPressed.emit()
    assert s.card_total.value.text() == "50,000.00"
    s.property.set_value(env["p5"], "RE-5 فيلا الدفنة")
    assert s.show_report() and s.card_total.value.text() == "0.00"
    assert "العقار: RE-5 فيلا الدفنة" in s.filter_text() and "المستأجر يحتوي: المري" in s.filter_text()
    s.date_from.set_value(dt.date(2026, 12, 31))
    s.date_to.set_value(dt.date(2026, 1, 1))
    assert not s.show_report() and env["shown"]


def test_screen_pie_switch(env, qapp):
    s = _screen(env)
    s.pie_buttons["bank"].click()
    assert s.legend.rowCount() == 2 and s.legend.item(0, 0).text() == QNB
    s.pie_buttons["property"].click()
    assert s.legend.item(0, 0).text() == "RE-3 عمارة الوعب"


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "leases.xlsx"
    assert s.export_to(path)
    wb = load_workbook(path)
    assert wb.sheetnames == ["التقرير", "ملخّص بالعقد", "ملخّص بالعقار", "ملخّص بالشهر"]
    ws = wb["التقرير"]
    heads = [ws.cell(6, i).value for i in range(1, ws.max_column + 1)]
    assert heads[:6] == ["رقم العقد", "كود العقار", "اسم العقار", "اسم العميل", "المستأجر", "رقم الشيك"]
    assert ws.cell(7, heads.index("المبلغ") + 1).value == 8000
    assert ws.cell(7 + 17, heads.index("المبلغ") + 1).value.startswith("=SUBTOTAL(109")
    summary = wb["ملخّص بالعقد"]
    assert [summary.cell(3, i).value for i in range(1, 4)] == ["العقد", "عدد العقود", "عدد الشيكات"]
    assert "17 شيكًا" in env["shown"][-1]
    s.view_buttons["leases"].click()
    path2 = env["tmp"] / "leases2.xlsx"
    assert s.export_to(path2)
    ws2 = load_workbook(path2)["التقرير"]
    heads2 = [ws2.cell(6, i).value for i in range(1, ws2.max_column + 1)]
    assert heads2[0] == "رقم العقد" and "المحصَّل" in heads2 and ws2.cell(7, heads2.index("عدد الشيكات") + 1).value == 12
    assert "3 عقود" in env["shown"][-1]


def test_name_lookup_buttons(env, monkeypatch):
    from app.services.realty_customer_service import RealtyCustomerService
    from app.ui.dialogs.lookup_dialog import LookupDialog

    customers = RealtyCustomerService(env["db"])
    props = rp.RealtyPropertyService(env["db"])
    for pid, name in [(env["p3"], "شركة النور"), (env["p5"], "شركة النور الدولية")]:
        props.save({**props.get(pid), "customer_id": customers.save(name)}, [], pid)
    env["db"].execute("UPDATE realty.leases SET tenant_name = 'سالم' WHERE id = %s", [env["leases"][0]])
    screen = _screen(env)
    screen.resize(1366, 768)
    screen.grab()  # اكتمال توزيع عناصر الفلاتر قبل فحص مواضعها
    assert screen.customer_pick.y() == screen.tenant_pick.y() < screen.bank.y()

    def choose(dialog):
        if len(dialog.table.columns) == 2:
            dialog.search.setText("النور")
            assert len(dialog.table.rows) == 2
            row = next(r for r in dialog.table.rows if r["customer_name"] == "شركة النور")
        else:
            dialog.search.setText("سالم")
            assert len(dialog.table.rows) == 2
            row = next(r for r in dialog.table.rows if r["tenant_name"] == "سالم")
        dialog.table.select_id(row["id"])
        dialog._choose()
        return True

    monkeypatch.setattr(LookupDialog, "exec", choose)
    screen.customer_pick.button.click()
    assert screen.customer.text() == "شركة النور" and screen.data["cards"]["count"] == 13
    screen.tenant_pick.button.click()
    assert screen.tenant.text() == "سالم" and screen.data["cards"]["count"] == 12
    assert "المستأجر: سالم" in screen.print_document().filter_text
    monkeypatch.setattr(LookupDialog, "exec", lambda dialog: False)
    screen.tenant_pick.button.click()
    assert screen.data["cards"]["count"] == 12
    screen.tenant_pick.clear_button.click()
    assert not screen.tenant.text() and screen.data["cards"]["count"] == 13
    screen.customer.setText("النور")
    screen.customer.returnPressed.emit()
    assert screen.data["cards"]["count"] == 17 and screen.customer_pick.selected_id is None
    screen.customer_pick.clear_button.click()
    assert not screen.customer.text() and not screen.customer_pick.clear_button.isEnabled()


def test_customer_filter_and_outputs(env, monkeypatch):
    from openpyxl import load_workbook
    from app.services.realty_customer_service import RealtyCustomerService
    from app.ui.common import report_print

    name = "أحمد سالم المنصوري"
    customers = RealtyCustomerService(env["db"])
    code = customers.save(name)
    props = rp.RealtyPropertyService(env["db"])
    props.save({**props.get(env["p3"]), "customer_id": code}, [], env["p3"])
    screen = _screen(env)
    assert screen.data["cards"]["total"] == 186000
    assert sum(r["customer_name"] is None for r in screen.data["rows"]) == 4
    assert not run(env, customer_text="%")["rows"]
    assert not run(env, customer_text="الكبيسي")["rows"]
    screen.customer.setText("  المنصوري ")
    screen.customer.returnPressed.emit()
    assert screen.data["cards"]["total"] == 146000
    assert "اسم العميل يحتوي: المنصوري" in screen.filter_text()
    printed = []
    monkeypatch.setattr(report_print, "print_dialog", lambda parent, doc: printed.append(doc))
    for view, count in (("cheques", 13), ("leases", 2)):
        screen.view_buttons[view].click()
        assert "اسم العميل" in _headers(screen)
        screen.print_button.click()
        doc = printed[-1]
        assert doc.right_wrap_details
        column = [c.title for c in doc.columns].index("اسم العميل")
        assert len(doc.rows) == count and all(r[column] == name for r in doc.rows)
        assert doc.total_text == "146,000.00"
        pdf = env["tmp"] / f"{view}.pdf"
        assert screen.write_pdf(pdf) >= 1 and pdf.read_bytes().startswith(b"%PDF")
        path = env["tmp"] / f"{view}.xlsx"
        assert screen.export_to(path)
        sheet = load_workbook(path)["التقرير"]
        col = [c.value for c in sheet[6]].index("اسم العميل") + 1
        assert [sheet.cell(i, col).value for i in range(7, 7 + count)] == [name] * count
    screen.tenant.setText("المري")
    assert screen.print_document().total_text == "50,000.00"
    screen.reset_filters()
    assert not screen.customer.text() and screen.data["cards"]["total"] == 186000
    customers.save("اسم جديد", code, 1)
    screen.customer.setText("المنصوري")
    assert screen.show_report() and not screen.data["rows"]
    screen.customer.setText("جديد")
    assert screen.export_to(env["tmp"] / "updated.xlsx")
    assert screen.data["cards"]["count"] == 13


def test_pdf_and_print_document(env, qapp):
    s = _screen(env)
    doc = s.print_document()
    assert doc.title == "تقرير الإيجارات" and len(doc.cards) == 5 and len(doc.rows) == 17
    assert doc.total_text == "186,000.00" and doc.columns[doc.total_index].title == "المبلغ"
    assert doc.filter_text == "كلّ الشيكات"
    pdf = env["tmp"] / "r.pdf"
    assert s.write_pdf(pdf) >= 1 and pdf.read_bytes()[:4] == b"%PDF"
    s.view_buttons["leases"].click()
    doc2 = s.print_document()
    assert len(doc2.rows) == 3 and doc2.extra_totals and "عرض: العقود" in doc2.filter_text


def test_preview_and_pdf_buttons(env, qapp, monkeypatch):
    from app.ui.common import report_print

    calls = []
    monkeypatch.setattr(report_print, "preview_pdf", lambda doc: calls.append(("preview", doc.title)))
    monkeypatch.setattr(report_print, "save_pdf_dialog", lambda _p, doc: calls.append(("pdf", doc.title)))
    s = _screen(env)
    s.preview_button.click()
    s.pdf_button.click()
    assert calls == [("preview", "تقرير الإيجارات"), ("pdf", "تقرير الإيجارات")]


def test_choose_columns_per_view(env, qapp, monkeypatch):
    from app.ui.common import report_columns

    def fake_exec(dialog):  # noqa: ANN001, ANN202
        order, screen, printed = dialog.prefs.defaults()
        dialog.prefs.set(order, screen - {"bank_name", "start_date"}, printed)
        return True

    monkeypatch.setattr(report_columns.ColumnsDialog, "exec", fake_exec)
    s = _screen(env)
    assert s.choose_columns() and "اسم البنك" not in _headers(s)
    s.view_buttons["leases"].click()
    assert "البداية" in _headers(s)                         # لكلّ عرض أعمدته
    assert s.choose_columns() and "البداية" not in _headers(s)
    assert (env["tmp"] / "report_columns.json").exists()


def test_buttons_follow_permissions(env, qapp):
    SESSION.clear()
    SESSION.start({"id": 3, "username": "viewer", "is_admin": False}, {f"{CODE}.view"})
    s = _screen(env)
    assert not (s.preview_button.isEnabled() or s.print_button.isEnabled() or s.pdf_button.isEnabled()
                or s.excel_button.isEnabled())
    SESSION.clear()
    SESSION.start({"id": 3, "username": "viewer", "is_admin": False},
                  {f"{CODE}.{a}" for a in ("view", "preview", "print", "export")})
    s = _screen(env)
    assert s.preview_button.isEnabled() and s.print_button.isEnabled() and s.excel_button.isEnabled()
