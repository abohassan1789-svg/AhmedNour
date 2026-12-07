"""أرباح المشاريع (المرحلة 10-أ، بقالب التقارير) على قاعدة اختبار مؤقّتة:

* المعادلة كشاشة الأكسس ``FMO3amil``: صافي الربح = مدفوعات العملاء − المشتريات − المصروفات − المقاولين − العمّال بالفترة،
  دون «نسبة التكلفة الإضافية»؛ وتطابق لوحة المؤشرات نفسها.
* الفلاتر: المشروع · الفترة (كلٌّ فارغ = الكلّ)؛ وتفاصيل المشروع عند اختياره (الإيراد «له» والتكاليف «عليه»).
* الشاشة: الكروت الستّة، وجدول بحدود، وصفّ الإجماليات، وتفاصيل المشروع المحدَّد، والأعمدة، والصلاحيات، وExcel وPDF.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.dashboard_service import DashboardService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.project_profits_service import ProjectProfitsService, ReportFilters
from app.ui.common import messages
from tests.date_helpers import clear_dates, dates_are_today

SEED = """
INSERT INTO biz.voucher_types (id, type_name) VALUES (1, 'صرف'), (2, 'قبض');
INSERT INTO biz.customers (id, customer_name, phone) VALUES (16, 'مشاريع بوناصر', 5551234), (17, 'الشيخه نائله', NULL),
  (18, 'عميل بلا مشاريع', NULL);
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, total_amount, customer_id, extra_cost_rate)
VALUES (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 900000, 16, 0.1), (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 0, 17, 0),
       (50, 9, 'مشروع بلا حركة', '9 - مشروع بلا حركة', 0, 16, 0), (52, 11, 'مشروع خاسر', '11 - مشروع خاسر', 0, 17, 0);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES (1, 40, 'الدور الأول'), (2, 40, 'الدور الثاني');
INSERT INTO biz.contractors (id, contractor_name) VALUES (18, 'المصاريف اليومية'), (22, 'نابينا لمواد البناء');
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق');
INSERT INTO biz.workers (id, worker_name) VALUES (41, 'حكيم عامر');
INSERT INTO biz.company_employees (id, employee_name) VALUES (3, 'عامل شركة');
INSERT INTO biz.purchase_items (id, item_name) VALUES (1, 'طابوق');
INSERT INTO biz.bank_opening_balances (id, opening_balance, balance_date) VALUES (6, 1000, '2025-01-01');
INSERT INTO biz.bank_transactions (id, transaction_date, cheque_no, amount, project_id, supplier_id, contractor_id,
                                   company_employee_id, description, is_expense, customer_id, worker_id) VALUES
  (10, '2026-01-05', '1000930', 500000, 40, 0, 0, 0, 'دفعة أولى', false, 16, 0),
  (11, '2026-01-10', 'تحويل', 20000, 40, 0, 18, 0, NULL, true, 0, 0),
  (12, '2026-02-01', '2277', 18000, 0, 28, 0, 0, NULL, true, 0, NULL),
  (13, '2026-02-03', 'كاش', 3000, 37, 0, 0, 0, 'يومية', true, 0, 41),
  (14, '2025-08-31', 'رصيد قديم', 80000, 37, 0, 0, 0, NULL, false, 17, 0),
  (15, '2026-02-05', 'كاش', 7000, 40, 0, 0, 3, 'مصروفات موقع', true, 0, 0);
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type, amount_paid,
                                   cheque_no, project_id, is_saved)
VALUES (1, 1, '2026-01-20', 28, 'مشتريات', 'نقدى', 1500, 'c1', 40, true),
       (2, 2, '2026-01-21', 28, 'مشتريات', 'أجل', 0, NULL, 40, true);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, project_id, customer_id) VALUES
  (1, 1, 10, 100, 40, 16), (1, 1, 2, 250, 37, 17), (2, 1, 1, 2000, 40, 16);
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, payment_type, amount_paid, is_saved)
VALUES (1, '0', '2026-01-25', 41, 'نقدى', 2000, true);
INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id) VALUES
  (1, 'يومية', 3, 400, 40, 16), (1, 'يومية', 1, 300, 37, 17);
INSERT INTO biz.contractor_invoices (id, invoice_ref, invoice_date, contractor_id, payment_type, amount_paid, is_saved)
VALUES (1, '0', '2026-02-10', 22, 'نقدى', 5000, true), (2, '0', '2026-02-11', 22, 'أجل', 0, true);
INSERT INTO biz.contractor_invoice_lines (invoice_id, item_name, quantity, price, project_id, customer_id) VALUES
  (1, 'أعمال', 1, 30000, 40, 16), (2, 'تمديدات', 2, 1000, 37, 17), (2, 'هدم', 1, 9000, 52, 17);
INSERT INTO biz.payment_vouchers (id, voucher_no, voucher_date, amount, paid_to, payment_method, description) VALUES
  (1, 1, '2025-10-07', 30000, 'احمد عظيم', 'شيك', 'كهرباء'), (2, 2, '2026-01-03', 1900, 'حكيم عامر', 'نقدا', 'تسكير');
"""
# الربح (FMO3amil): 40 = 500,000 − 3,000 − 7,000 − 30,000 − 1,200 = 458,800 · 37 = 80,000 − 500 − 2,000 − 300
# = 77,200 · 52 = −9,000 · 50 بلا حركة ← الإجمالي 527,000.

CODE = "proj.project_profits"
HEADERS = ["م", "اسم المشروع", "اسم العميل", "مدفوعات العملاء", "المشتريات", "المصروفات", "حساب المقاولين",
           "حساب العمال", "صافي الربح"]


@pytest.fixture()
def env(qapp, temp_db, monkeypatch, tmp_path):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    temp_db.execute_script(SEED)
    SESSION.clear()
    SESSION.start({"id": 1, "username": "manager", "is_admin": True}, set())
    shown: list[str] = []
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    from app.ui.common import report_columns
    monkeypatch.setattr(report_columns, "prefs_path", lambda: tmp_path / "report_columns.json")
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": ProjectProfitsService(temp_db)}
    SESSION.clear()


def _by_id(data):
    return {r["id"]: r for r in data["rows"]}


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "project_profits" in SCREEN_FACTORIES
    target = next(t for s in reg.SECTIONS if s.id == "proj" for t in s.targets() if t.code == "project_profits")
    assert target.kind == "report" and target.action_codes() == ("view", "preview", "print", "export")
    codes = {r["permission_code"] for r in env["db"].fetch_all(
        "SELECT permission_code FROM sec.permissions WHERE module_code = 'proj' AND target_code = 'project_profits'")}
    assert codes == {f"{CODE}.{a}" for a in ("view", "preview", "print", "export")}


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].details(40)
    with pytest.raises(PermissionDenied):
        env["service"].lookup()


# ---- المعادلة -----------------------------------------------------------------------------------
def test_profit_uses_fmo3amil_formula(env):
    data = env["service"].run()
    rows = _by_id(data)
    assert [(r["r1"], r["s1"], r["s2"], r["s3"], r["s4"], r["safi"]) for r in (rows[40], rows[37], rows[52], rows[50])] == [
        (500000, 3000, 7000, 30000, 1200, 458800), (80000, 500, 0, 2000, 300, 77200),
        (0, 0, 0, 9000, 0, -9000), (0, 0, 0, 0, 0, 0)]
    assert [r["id"] for r in data["rows"]] == [40, 37, 50, 52]                # الأعلى ربحًا أوّلًا
    assert [r["serial"] for r in data["rows"]] == [1, 2, 3, 4]
    assert rows[40]["project_name"] == "عمارة لولوه" and rows[40]["customer_name"] == "مشاريع بوناصر"
    cards = data["cards"]
    assert (cards["r1"], cards["s1"], cards["s2"], cards["s3"], cards["s4"], cards["safi"]) == (
        580000, 3500, 7000, 41000, 1500, 527000)
    assert (cards["rows"], cards["active"], cards["winners"], cards["losers"]) == (4, 3, 2, 1)
    assert not any(r["safi"] != pytest.approx(r["r1"] - r["s1"] - r["s2"] - r["s3"] - r["s4"]) for r in data["rows"])


def test_extra_cost_rate_does_not_enter_the_formula(env):
    """مشروع 40 نسبته 10% (0.1) ومع ذلك صافي ربحه 458,800 بلا زيادة — كالشاشة في الأكسس."""
    data = env["service"].details(40)
    assert data["extra_cost_rate"] == pytest.approx(0.1)
    assert env["service"].run()["rows"][0]["safi"] == 458800


def test_matches_the_dashboard(env):
    dash = DashboardService("dashboard_1", env["db"]).overview()
    mine = env["service"].run()
    assert {r["id"]: r["safi"] for r in dash["profit"]} == {r["id"]: r["safi"] for r in mine["rows"]}
    assert dash["profit_totals"]["safi"] == mine["cards"]["safi"]


@pytest.mark.parametrize("kwargs, ids, safi", [
    ({"project_id": 40}, [40], 458800),
    ({"project_id": 52}, [52], -9000),
    ({"project_id": 50}, [50], 0),
    ({"project_id": 999}, [], 0),
    ({"date_from": dt.date(2026, 2, 1)}, [37, 50, 52, 40], None),
])
def test_filters(env, kwargs, ids, safi):
    data = env["service"].run(ReportFilters(**kwargs))
    assert sorted(r["id"] for r in data["rows"]) == sorted(ids)
    if safi is not None:
        assert data["cards"]["safi"] == safi


def test_period_limits_every_part(env):
    """من 2026-02-01: يبقى المصروف (02-05) والمقاولون (02-10/11) فقط."""
    rows = _by_id(env["service"].run(ReportFilters(date_from=dt.date(2026, 2, 1))))
    assert (rows[40]["r1"], rows[40]["s1"], rows[40]["s2"], rows[40]["s3"], rows[40]["s4"]) == (0, 0, 7000, 30000, 0)
    assert (rows[37]["r1"], rows[37]["s3"]) == (0, 2000)
    inclusive = _by_id(env["service"].run(ReportFilters(date_from=dt.date(2026, 1, 5), date_to=dt.date(2026, 1, 5))))
    assert inclusive[40]["r1"] == 500000 and inclusive[40]["s3"] == 0         # «إلى» يشمل اليوم كلّه


def test_bad_period_is_a_business_error(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 1, 1)))


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(project_id=40))
    assert len(calls) == 1


def test_details_of_one_project(env):
    data = env["service"].details(40)
    lines = data["lines"]
    revenue = sum(l["debit"] for l in lines)
    cost = sum(l["credit"] for l in lines)
    assert revenue == 500000 and cost == 3000 + 7000 + 30000 + 1200          # = r1 وs1+s2+s3+s4
    assert revenue - cost == 458800
    assert {l["kind"] for l in lines} == {"مدفوعات العميل", "المشتريات", "المصروفات", "حساب المقاولين", "حساب العمال"}
    assert all(isinstance(l["entry_date"], dt.date) for l in lines)
    inner = env["service"].details(40, ReportFilters(date_from=dt.date(2026, 2, 1)))
    assert sum(l["credit"] for l in inner["lines"]) == 7000 + 30000


def test_lookup_lists_projects_and_rejects_other_kinds(env):
    assert {r["id"] for r in env["service"].lookup("prj")} == {40, 37, 50, 52}
    with pytest.raises(ValueError):
        env["service"].lookup("cus")


# ---- الشاشة -------------------------------------------------------------------------------------
def _open(env):
    from app.ui.screens.project_profits_screen import ProjectProfitsScreen

    return ProjectProfitsScreen(env["service"])


def _headers(s):
    return [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]


def test_screen_cards_table_and_totals_row(env, qapp):
    s = _screen(env)
    assert s.card_r1.value.text() == "580,000.00" and s.card_s1.value.text() == "3,500.00"
    assert s.card_s2.value.text() == "7,000.00" and s.card_s3.value.text() == "41,000.00"
    assert s.card_s4.value.text() == "1,500.00" and s.card_safi.value.text() == "527,000.00"
    assert s.card_safi.sub.text() == "2 رابح · 1 خاسر" and s.total_label.text() == "527,000.00"
    assert _headers(s) == HEADERS
    assert s.table.rowCount() == 4 + 1 and s.table.showGrid() and s.table.wordWrap()
    assert [s.table.item(0, c).text() for c in range(9)] == [
        "1", "عمارة لولوه", "مشاريع بوناصر", "500,000.00", "3,000.00", "7,000.00", "30,000.00", "1,200.00", "458,800.00"]
    last = s.table.rowCount() - 1
    assert s.table.item(last, 0).text().startswith("الإجماليات") and s.table.columnSpan(last, 0) == 3
    assert [s.table.item(last, c).text() for c in range(3, 9)] == [
        "580,000.00", "3,500.00", "7,000.00", "41,000.00", "1,500.00", "527,000.00"]
    assert s.count_label.text() == "4 مشروعًا — 3 منها بحركة"
    assert not hasattr(s, "donut")


def test_screen_selects_first_project_and_loads_details(env, qapp):
    s = _screen(env)
    assert s.table.currentRow() == 0 and s.detail["project_id"] == 40
    assert "عمارة لولوه" in s.detail_title.text() and s.detail_table.rowCount() == len(s.detail["lines"])
    assert s.detail_count.text() == f"{len(s.detail['lines'])} سطرًا"
    assert "10%" in s.rate_label.text() and "للعرض فقط" in s.rate_label.text()
    total = sum(float(s.detail_table.item(r, 4).text().replace(",", "") or 0) for r in range(s.detail_table.rowCount()))
    assert total == pytest.approx(500000)                                    # عمود «له» = مدفوعات العملاء
    s.table.setCurrentCell(1, 0)                                              # مشروع آخر
    assert s.detail["project_id"] == 37 and "فلتين ام العمد" in s.detail_title.text()
    assert "0%" in s.rate_label.text()
    s.table.setCurrentCell(4, 0)                                              # صفّ الإجماليات لا تفاصيل له
    assert s.detail["project_id"] == 37


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.project.set_value(52, "11 - مشروع خاسر")
    s.show_report()
    from app.ui.screens.dashboard_widgets import plain

    assert plain(s.card_safi.value.text()) == "-9,000.00"
    assert s.table.rowCount() == 1 + 1 and s.detail["project_id"] == 52
    assert "المشروع: 11 - مشروع خاسر" in s.filter_text()
    s.reset_filters()
    assert dates_are_today(s)                       # «تفريغ» يُعيد اليوم
    clear_dates(s)
    assert s.table.rowCount() == 4 + 1 and s.filter_text() == "كلّ المشاريع"
    s.project.set_value(999, "غير موجود")
    s.show_report()
    assert s.table.rowCount() == 0 + 1 and s.detail_table.rowCount() == 0 and s.detail["project_id"] is None


def test_screen_period_filter(env, qapp):
    from PySide6.QtCore import QDate

    s = _screen(env)
    s.date_from.setDate(QDate(2026, 2, 1))
    s.show_report()
    assert s.card_r1.value.text() == "0.00" and s.card_s3.value.text() == "41,000.00"
    assert "الفترة: 01/02/2026 إلى …" in s.filter_text()


def test_columns_dialog_hides_and_shows_columns(env, qapp):
    s = _screen(env)
    s.prefs.set([c.key for c in s.prefs.columns], {"serial", "project_name", "safi"}, {"project_name", "safi"})
    s.fill_table()
    assert _headers(s) == ["م", "اسم المشروع", "صافي الربح"]
    assert [s.table.item(s.table.rowCount() - 1, c).text() for c in range(3)][2:] == ["527,000.00"]


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "report.xlsx"
    assert s.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "أرباح المشاريع"
    assert [c.value for c in ws[6]][:9] == HEADERS
    assert [ws.cell(r, 1).value for r in range(7, 11)] == [1, 2, 3, 4]
    assert sum(ws.cell(r, 9).value or 0 for r in range(7, 11)) == pytest.approx(527000)
    assert [ws.cell(11, c).value for c in range(4, 10)] == [f"=SUBTOTAL(109,{x}7:{x}10)" for x in "DEFGHI"]
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7, 9, 11)}
    assert kpi["صافي الربح"] == 527000 and kpi["مدفوعات العملاء"] == 580000


def test_print_document_and_pdf(env, qapp):
    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns] == HEADERS and len(doc.rows) == 4
    assert doc.total_index == 3 and doc.total_text == "580,000.00"
    assert doc.extra_totals == {4: "3,500.00", 5: "7,000.00", 6: "41,000.00", 7: "1,500.00", 8: "527,000.00"}
    assert [c.title for c in doc.cards] == ["مدفوعات العملاء", "المشتريات", "المصروفات", "حساب المقاولين",
                                             "حساب العمال", "صافي الربح"]
    path = env["tmp"] / "profits.pdf"
    assert s.write_pdf(path) >= 1 and path.stat().st_size > 1000


def test_buttons_follow_permissions(env, qapp):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "viewer", "is_admin": False}, {f"{CODE}.view"})
    s = _screen(env)
    assert not s.preview_button.isEnabled() and not s.print_button.isEnabled()
    assert not s.pdf_button.isEnabled() and not s.excel_button.isEnabled()
    assert s.show_button.isEnabled()



def _screen(env):
    """الشاشة بكلّ الحركات: «من/إلى تاريخ» فارغان (الافتراضي اليوم)."""
    return clear_dates(_open(env))


def test_dates_default_to_today(env, qapp):
    """«من/إلى تاريخ» افتراضيًّا اليوم (طلب المستخدم 2026-12-07)، وبيانات الاختبار قبل اليوم فلا حركات
    (المشاريع تظهر كلّها كالعادة، بلا سطور في الفترة)."""
    s = _open(env)
    assert dates_are_today(s)
    assert s.data["cards"]["active"] == 0
