"""«التقرير التفصيلي للمشروع» (المرحلة 10-أ، الأكسس ``AccProject`` ← ``unionprog``) على قاعدة اختبار مؤقّتة:

* السطور: عقود المقاولين · المشتريات · المصروفات (عامل الشركة وحركة مصروفة) · مدفوعات العملاء (غير مصروفة) · حساب العمّال،
  بمشروع السطر وعميله ووحدته؛ والترتيب بالتاريخ.
* الملخّص كتقرير الأكسس: الربح = الإيرادات − (المصروفات + المصروفات × نسبة التكلفة الإضافية للمشروع المختار).
* الشاشة: الكروت الخمسة، وشريط «حسب النوع»، وجدول بحدود وصفّ الإجماليات، والأعمدة، والصلاحيات، وExcel وPDF.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.project_detail_service import ProjectDetailService, ReportFilters
from app.ui.common import messages
from tests.date_helpers import clear_dates, dates_are_today

SEED = """
INSERT INTO biz.voucher_types (id, type_name) VALUES (1, 'صرف'), (2, 'قبض');
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (17, 'الشيخه نائله');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, total_amount, customer_id, extra_cost_rate)
VALUES (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 900000, 16, 0.1), (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 0, 17, 0),
       (52, 11, 'مشروع خاسر', '11 - مشروع خاسر', 0, 17, NULL);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES (1, 40, 'الدور الأول'), (2, 40, 'الدور الثاني'),
       (3, 37, 'الفيلا أ');
INSERT INTO biz.contractors (id, contractor_name) VALUES (22, 'نابينا لمواد البناء');
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق');
INSERT INTO biz.workers (id, worker_name) VALUES (41, 'حكيم عامر');
INSERT INTO biz.company_employees (id, employee_name) VALUES (3, 'عامل شركة');
INSERT INTO biz.purchase_items (id, item_name) VALUES (1, 'طابوق 20 سم');
INSERT INTO biz.bank_transactions (id, transaction_date, cheque_no, amount, project_id, supplier_id, contractor_id,
                                   company_employee_id, description, is_expense, customer_id, worker_id) VALUES
  (10, '2026-01-05', '1000930', 500000, 40, 0, 0, 0, 'دفعة أولى', false, 16, 0),
  (11, '2026-01-10', 'تحويل', 20000, 40, 0, 22, 0, NULL, true, 0, 0),
  (12, '2026-02-01', '2277', 18000, 0, 28, 0, 0, NULL, true, 0, NULL),
  (13, '2026-02-03', 'كاش', 3000, 37, 0, 0, 0, 'يومية', true, 0, 41),
  (14, '2025-08-31', 'رصيد قديم', 80000, 37, 0, 0, 0, NULL, false, 17, 0),
  (15, '2026-02-05', 'كاش', 7000, 40, 0, 0, 3, ' موقع', true, 0, 0);
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type, amount_paid,
                                   project_id, is_saved)
VALUES (1, 1, '2026-01-20', 28, 'مشتريات', 'نقدى', 1500, 40, true), (2, 2, '2026-01-21', 28, 'مشتريات', 'أجل', 0, 40, true);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, project_id, customer_id) VALUES
  (1, 1, 10, 100, 40, 16), (1, 1, 2, 250, 37, 17), (2, 1, 1, 2000, 40, 16);
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, payment_type, amount_paid, is_saved)
VALUES (1, '0', '2026-01-25', 41, 'نقدى', 2000, true);
INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id, unit_id) VALUES
  (1, 'يومية', 3, 400, 40, 16, 1), (1, 'يومية', 1, 300, 37, 17, 0);
INSERT INTO biz.contractor_invoices (id, invoice_ref, invoice_date, contractor_id, payment_type, amount_paid, is_saved)
VALUES (1, '0', '2026-02-10', 22, 'نقدى', 5000, true), (2, '0', '2026-02-11', 22, 'أجل', 0, true);
INSERT INTO biz.contractor_invoice_lines (invoice_id, item_name, quantity, price, project_id, customer_id, unit_id) VALUES
  (1, 'أعمال', 1, 30000, 40, 16, 2), (2, 'تمديدات', 2, 1000, 37, 17, 0), (2, 'هدم', 1, 9000, 52, 17, 0);
"""
# مشروع 40: إيرادات 500,000 · مصروفات 7,000 + 3,000 + 1,200 + 30,000 = 41,200 · إضافية 10% = 4,120 · ربح 454,680.
# الكلّ (بلا مشروع ← نسبة 0): إيرادات 580,000 · مصروفات 53,000 · ربح 527,000 · 11 سطرًا.

CODE = "proj.project_detail"
HEADERS = ["م", "التاريخ", "اسم المشروع", "اسم العميل", "الوحدة", "البيان", "الجهة", "اسم الصنف", "الكمية", "السعر",
           "إيرادات", "مصروفات"]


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": ProjectDetailService(temp_db)}
    SESSION.clear()


def _cards(data):
    c = data["cards"]
    return (c["revenue"], c["expense"], c["extra"], c["net"], c["profit"], c["rows"])


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "project_detail" in SCREEN_FACTORIES
    targets = [t.code for s in reg.SECTIONS if s.id == "proj" for t in s.targets()]
    assert targets.index("project_detail") == targets.index("project_profits") + 1      # بجوار «أرباح المشاريع»
    target = next(t for s in reg.SECTIONS if s.id == "proj" for t in s.targets() if t.code == "project_detail")
    assert target.kind == "report" and target.action_codes() == ("view", "preview", "print", "export")
    codes = {r["permission_code"] for r in env["db"].fetch_all(
        "SELECT permission_code FROM sec.permissions WHERE module_code = 'proj' AND target_code = 'project_detail'")}
    assert codes == {f"{CODE}.{a}" for a in ("view", "preview", "print", "export")}


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("prj")


# ---- السطور والحساب -----------------------------------------------------------------------------
def test_all_rows_and_summary_without_project(env):
    data = env["service"].run()
    assert _cards(data) == (580000, 53000, 0, 53000, 527000, 11)
    assert data["rate"] == 0                                              # بلا مشروع: لا نسبة إضافية (كالأكسس)
    assert [r["serial"] for r in data["rows"]] == list(range(1, 12))
    dates = [r["entry_date"] for r in data["rows"]]
    assert dates == sorted(dates) and all(isinstance(d, dt.date) for d in dates)
    assert {p["part"]: (p["count"], p["amount"]) for p in data["parts"]} == {
        "con": (3, 41000), "pur": (3, 3500), "exp": (1, 7000), "pay": (2, 580000), "wrk": (2, 1500)}


def test_extra_cost_rate_enters_the_profit(env):
    """مشروع 40 نسبته 10%: الربح = 500,000 − (41,200 + 4,120) — بخلاف «أرباح المشاريع»."""
    data = env["service"].run(ReportFilters(project_id=40))
    assert _cards(data) == (500000, 41200, 4120, 45320, 454680, 6)
    assert data["rate"] == pytest.approx(0.1)
    assert _cards(env["service"].run(ReportFilters(project_id=52)))[2:5] == (0, 9000, -9000)   # نسبة NULL = صفر


def test_parts_follow_unionprog(env):
    rows = env["service"].run(ReportFilters(project_id=40))["rows"]
    by_part = {r["part"]: r for r in rows}
    assert set(by_part) == {"con", "pur", "exp", "pay", "wrk"}
    pay, exp = by_part["pay"], by_part["exp"]
    assert (pay["revenue"], pay["expense"], pay["description"], pay["party_name"], pay["item_name"]) == (
        500000, 0, "مدفوعات عملاء عن دفعة أولى", "مشاريع بوناصر", None)
    assert (exp["expense"], exp["description"], exp["party_name"], exp["item_name"], exp["unit_id"]) == (
        7000, "مصروفات موقع", "عامل شركة", "مصروفات", 0)
    con = by_part["con"]
    assert (con["description"], con["party_name"], con["item_name"], con["unit_name"], con["quantity"], con["price"]) == (
        "عقود مقاولين", "نابينا لمواد البناء", "أعمال", "الدور الثاني", 1, 30000)
    pur = [r for r in rows if r["part"] == "pur"]
    assert {(r["item_name"], r["party_name"], r["description"]) for r in pur} == {
        ("طابوق 20 سم", "قطر للطابوق", "فواتير مشتريات")}
    assert by_part["wrk"]["party_name"] == "حكيم عامر" and by_part["wrk"]["unit_name"] == "الدور الأول"
    assert all(r["project_name"] == "5 - عمارة لولوه" for r in rows)
    # حركة مصروفة بلا «عامل الشركة» (11) لا تدخل، كـ unionprog
    assert not any(r["part"] == "exp" and r["ref_id"] == 11 for r in rows)


@pytest.mark.parametrize("kwargs, cards", [
    ({"customer_id": 17}, (80000, 11800, 0, 11800, 68200, 5)),
    ({"unit_id": 1}, (0, 1200, 0, 1200, -1200, 1)),
    ({"project_id": 40, "unit_id": 2}, (0, 30000, 3000, 33000, -33000, 1)),     # الوحدة تُسقط حركات البنك
    ({"project_id": 40, "customer_id": 17}, (0, 0, 0, 0, 0, 0)),
    ({"date_from": dt.date(2026, 2, 1)}, (0, 48000, 0, 48000, -48000, 4)),
    ({"date_from": dt.date(2026, 1, 5), "date_to": dt.date(2026, 1, 5)}, (500000, 0, 0, 0, 500000, 1)),
    ({"project_id": 999}, (0, 0, 0, 0, 0, 0)),
])
def test_filters(env, kwargs, cards):
    assert _cards(env["service"].run(ReportFilters(**kwargs))) == cards


ORPHANS = """
INSERT INTO biz.bank_transactions (id, transaction_date, amount, project_id, company_employee_id, is_expense, customer_id)
VALUES (20, '2025-08-31', 690000, 0, 0, false, 0);
INSERT INTO biz.contractor_invoice_lines (invoice_id, item_name, quantity, price, project_id, customer_id, unit_id) VALUES
  (2, 'سطر على مشروع محذوف', 2, 500, 36, 17, 0);
"""


def test_rows_without_a_valid_project_are_labelled_and_summed(env):
    """طلب المستخدم (2026-12-03): السطر بلا مشروع «بدون مشروع»، وعلى مشروع محذوف «مشروع رقم 36 (غير موجود)»؛ يدخلان
    التقرير على «الكلّ» كالأكسس، ومجموعهما يفسّر الفرق مع «أرباح المشاريع»."""
    assert env["service"].run()["orphans"]["count"] == 0
    env["db"].execute_script(ORPHANS)
    data = env["service"].run()
    assert _cards(data)[:2] == (580000 + 690000, 53000 + 1000)
    names = {r["project_state"]: r["project_name"] for r in data["rows"] if r["project_state"] != "ok"}
    assert names == {"none": "بدون مشروع", "missing": "مشروع رقم 36 (غير موجود)"}
    o = data["orphans"]
    assert (o["count"], o["revenue"], o["expense"]) == (2, 690000, 1000)
    assert o["none"]["count"] == 1 and o["missing"]["projects"] == [36]
    assert env["service"].run(ReportFilters(project_id=40))["orphans"]["count"] == 0     # مشروع محدَّد: لا سطور شاذّة
    s = _screen(env)
    assert s.orphans_label.isVisibleTo(s) and "منها 2 سطرًا بلا مشروع صحيح" in s.orphans_label.text()
    assert "على مشروع غير موجود (36)" in s.orphans_label.text() and "690,000.00" in s.orphans_label.text()
    assert "لا تدخل «أرباح المشاريع»" in s.filter_text()                  # يظهر في الطباعة وExcel أيضًا
    row = next(r for r in range(s.table.rowCount() - 1) if s.table.item(r, 2).text() == "بدون مشروع")
    assert s.table.item(row, 2).foreground().color().name().upper() == "#B91C1C"
    s.project.set_value(40, "5 - عمارة لولوه")
    s.show_report()
    assert not s.orphans_label.isVisibleTo(s)


def test_bad_period_is_a_business_error(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 1, 1)))


def test_run_is_one_query_plus_rate(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(project_id=40))
    assert len(calls) == 1


def test_lookups(env):
    service = env["service"]
    assert {r["id"] for r in service.lookup("prj")} == {40, 37, 52}
    assert {r["id"]: r["name"] for r in service.lookup("cus")} == {16: "مشاريع بوناصر", 17: "الشيخه نائله"}
    assert {r["id"] for r in service.lookup("unt")} == {1, 2, 3}
    assert {r["id"] for r in service.lookup("unt", 40)} == {1, 2}
    with pytest.raises(ValueError):
        service.lookup("sup")


# ---- الشاشة -------------------------------------------------------------------------------------
def _open(env):
    from app.ui.screens.project_detail_screen import ProjectDetailScreen

    return ProjectDetailScreen(env["service"])


def _headers(s):
    return [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]


def test_screen_cards_strip_table_and_totals(env, qapp):
    s = _screen(env)
    assert s.card_revenue.value.text() == "580,000.00" and s.card_expense.value.text() == "53,000.00"
    assert s.card_extra.value.text() == "0.00" and s.card_net.value.text() == "53,000.00"
    assert s.card_profit.value.text() == "527,000.00" and s.total_label.text() == "527,000.00"
    assert "تُطبَّق عند اختيار مشروع" in s.rate_label.text()
    assert "3 سطرًا" in s.part_chips["con"].text() and "41,000.00" in s.part_chips["con"].text()
    assert _headers(s) == HEADERS
    assert s.table.rowCount() == 11 + 1 and s.table.showGrid() and s.table.wordWrap()
    first = [s.table.item(0, c).text() for c in range(12)]                  # أقدم سطر: دفعة 2025-08-31
    assert first == ["1", "31/08/2025", "2 - فلتين ام العمد", "الشيخه نائله", "", "مدفوعات عملاء عن ", "الشيخه نائله",
                     "—", "", "", "80,000.00", ""]
    last = s.table.rowCount() - 1
    assert s.table.item(last, 0).text() == "الإجماليات — 11 سطرًا" and s.table.columnSpan(last, 0) == 10
    assert [s.table.item(last, c).text() for c in (10, 11)] == ["580,000.00", "53,000.00"]
    assert s.count_label.text() == "11 سطرًا — مرتَّبة بالتاريخ"


def test_screen_project_filter_and_rate(env, qapp):
    s = _screen(env)
    s.project.set_value(40, "5 - عمارة لولوه")
    s.show_report()
    assert s.card_extra.value.text() == "4,120.00" and s.card_net.value.text() == "45,320.00"
    assert s.card_profit.value.text() == "454,680.00" and s.card_extra.sub.text() == "المصروفات × 10%"
    assert "10%" in s.rate_label.text() and s.table.rowCount() == 6 + 1
    text = s.filter_text()
    assert "المشروع: 5 - عمارة لولوه" in text and "نسبة التكلفة الإضافية: 10%" in text
    s.project.set_value(52, "11 - مشروع خاسر")
    s.show_report()
    from app.ui.screens.dashboard_widgets import plain

    assert plain(s.card_profit.value.text()) == "-9,000.00" and "#DC2626" in s.card_profit.value.styleSheet()
    s.reset_filters()
    assert dates_are_today(s)                       # «تفريغ» يُعيد اليوم
    clear_dates(s)
    assert s.table.rowCount() == 11 + 1 and s.filter_text().startswith("كلّ المشاريع")


def test_unit_is_cleared_when_project_changes(env, qapp):
    s = _screen(env)
    s.unit.choose({"id": 3, "name": "الفيلا أ", "project_id": 37})
    s.project.choose({"id": 40, "name": "5 - عمارة لولوه"})
    assert s.unit.value() is None
    s.unit.choose({"id": 1, "name": "الدور الأول", "project_id": 40})
    s.project.choose({"id": 40, "name": "5 - عمارة لولوه"})
    assert s.unit.value() == 1


def test_columns_dialog_hides_and_shows_columns(env, qapp):
    s = _screen(env)
    s.prefs.set([c.key for c in s.prefs.columns], {"serial", "party_name", "expense"}, {"party_name", "expense"})
    s.fill_table()
    assert _headers(s) == ["م", "الجهة", "مصروفات"]
    assert s.table.item(s.table.rowCount() - 1, 2).text() == "53,000.00"


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "detail.xlsx"
    assert s.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "التقرير التفصيلي للمشروع"
    assert [c.value for c in ws[6]][:12] == HEADERS
    assert [ws.cell(r, 1).value for r in range(7, 18)] == list(range(1, 12))
    assert sum(ws.cell(r, 11).value or 0 for r in range(7, 18)) == pytest.approx(580000)
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7, 9)}
    assert kpi["الربح"] == 527000 and kpi["إجمالى الإيرادات"] == 580000


def test_print_document_and_pdf(env, qapp):
    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns] == HEADERS and len(doc.rows) == 11
    assert doc.total_index == 10 and doc.total_text == "580,000.00" and doc.extra_totals == {11: "53,000.00"}
    assert [c.title for c in doc.cards] == ["إجمالى الإيرادات", "إجمالى المصروفات", "قيمة التكلفة الإضافية",
                                             "صافي المصروفات", "الربح"]
    path = env["tmp"] / "detail.pdf"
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
    """«من/إلى تاريخ» افتراضيًّا اليوم (طلب المستخدم 2026-12-07)، وبيانات الاختبار قبل اليوم فلا حركات."""
    s = _open(env)
    assert dates_are_today(s)
    assert s.data["rows"] == []
