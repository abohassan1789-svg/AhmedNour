"""لوحة المؤشرات («داشبورد 1» و«داشبورد 2») على قاعدة اختبار مؤقّتة:

* البطاقات بمعادلات الكشوف المبنيّة (UnionCus · HissapAgent · UnionWorker · HissapRes · UUHissapBank) — وتطابق
  مستودعات الشاشات نفسها.
* صافي ربح المشروع بمعادلة «أرباح المشاريع» ``FMO3amil``: r1 − s1 − s2 − s3 − s4 بالفترة، ودون نسبة التكلفة.
* الفترة: الكلّ · هذه السنة · هذا الشهر · من/إلى؛ والأعداد لا تتأثّر؛ و«رصيد البنك» حتى نهاية الفترة.
* كلّ نافذة تفاصيل: مجموعها = رقم البطاقة، والبحث والتصفية والتجميع، وExcel وPDF، والصلاحيات.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.repositories.bank_repository import BankRepository
from app.repositories.contractor_repository import ContractorRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.supplier_repository import SupplierRepository
from app.repositories.worker_repository import WorkerRepository
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.dashboard_service import (
    PERIOD_ALL,
    PERIOD_CUSTOM,
    PERIOD_MONTH,
    PERIOD_ORDER_ERROR,
    PERIOD_YEAR,
    DashboardService,
    resolve_period,
)
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages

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
# الكلّ: العملاء 580,000 (2) · المقاولون 20,000 + 5,000 = 25,000 (2) · العمّال 3,000 + 2,000 = 5,000 (2)
# · الموردون 18,000 + 1,500 = 19,500 (2) · الإيداعات 1,000 + 580,000 = 581,000 (3)
# · المسحوبات 48,000 + 1,500 + 2,000 + 5,000 = 56,500 (7) · الرصيد 524,500 · السندات 31,900 (2).
# الربح (FMO3amil): 40 = 500,000 − 3,000 − 7,000 − 30,000 − 1,200 = 458,800 · 37 = 80,000 − 500 − 2,000 − 300
# = 77,200 · 52 = −9,000 · 50 بلا حركة ← الإجمالي 527,000.

D1, D2 = "dash.dashboard_1", "dash.dashboard_2"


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path,
           "s1": DashboardService("dashboard_1", temp_db), "s2": DashboardService("dashboard_2", temp_db)}
    SESSION.clear()


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_sidebar_section_and_permissions(env):
    section = reg.SECTIONS[0]
    assert (section.id, section.title) == ("dash", "لوحة المؤشرات")          # أوّل قسم بعد «الرئيسية»
    targets = section.targets()
    assert [(t.code, t.name_ar, t.kind) for t in targets] == [("dashboard_1", "داشبورد 1", "report"),
                                                               ("dashboard_2", "داشبورد 2", "report")]
    assert all(t.action_codes() == ("view", "print", "export") for t in targets)
    codes = {r["permission_code"] for r in env["db"].fetch_all(
        "SELECT permission_code FROM sec.permissions WHERE module_code = 'dash'")}
    assert codes == {f"{D}.{a}" for D in (D1, D2) for a in ("view", "print", "export")}
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert {"dashboard_1", "dashboard_2"} <= set(SCREEN_FACTORIES)


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 9, "username": "viewer"}, {f"{D1}.view"})
    assert env["s1"].overview()["summary"]["customers"] == 3
    with pytest.raises(PermissionDenied):
        env["s2"].overview()                                              # لا صلاحية على داشبورد 2
    with pytest.raises(PermissionDenied):
        env["s2"].details("cus_paid")


# ---- الفترة ------------------------------------------------------------------------------------
def test_resolve_period():
    today = dt.date(2026, 2, 14)
    assert resolve_period(PERIOD_ALL, today=today) == (None, None)
    assert resolve_period(PERIOD_YEAR, today=today) == (dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert resolve_period(PERIOD_MONTH, today=today) == (dt.date(2026, 2, 1), dt.date(2026, 2, 28))
    assert resolve_period(PERIOD_CUSTOM, dt.date(2026, 1, 1), None) == (dt.date(2026, 1, 1), None)
    with pytest.raises(BusinessError, match=PERIOD_ORDER_ERROR):
        resolve_period(PERIOD_CUSTOM, dt.date(2026, 3, 1), dt.date(2026, 1, 1))


# ---- الأرقام -------------------------------------------------------------------------------------
def test_summary_all_time(env):
    s = env["s1"].overview()["summary"]
    assert (s["customers"], s["customers_projects"], s["projects"], s["units"]) == (3, 4, 4, 2)
    assert (s["contractors"], s["contractor_invoices"], s["suppliers"], s["purchase_invoices"]) == (2, 2, 1, 2)
    assert (s["workers"], s["worker_entries"]) == (1, 1)
    assert (s["cus_paid"], s["cus_paid_count"]) == (580000, 2)
    assert (s["con_paid"], s["con_paid_count"]) == (25000, 2)
    assert (s["wrk_paid"], s["wrk_paid_count"]) == (5000, 2)
    assert (s["sup_paid"], s["sup_paid_count"]) == (19500, 2)
    assert (s["deposits"], s["deposits_count"]) == (581000, 3)
    assert (s["withdrawals"], s["withdrawals_count"]) == (56500, 7)
    assert s["bank_balance"] == 524500
    assert (s["vouchers"], s["vouchers_count"]) == (31900, 2)


def test_cards_match_the_existing_screens(env):
    """كلّ بطاقة = مجموع حسابات الشاشة المبنيّة نفسها (العملاء، المقاولون، العمّال، الموردون، البنك)."""
    db = env["db"]
    s = env["s1"].overview()["summary"]
    customers = CustomerRepository(db)
    assert s["cus_paid"] == sum(customers.account(c["id"])["paid"] for c in customers.list_customers())
    con = ContractorRepository(db).accounts()
    assert s["con_paid"] == sum(a["cash_paid"] + a["bank_paid"] for a in con)
    wrk = WorkerRepository(db).accounts()
    assert s["wrk_paid"] == sum(a["cash_paid"] + a["bank_paid"] for a in wrk)
    sup = SupplierRepository(db).accounts()
    assert s["sup_paid"] == sum(a["cash_paid"] + a["bank_paid"] for a in sup)
    bank = BankRepository(db).account()
    assert (s["deposits"], s["withdrawals"]) == (bank["depit"], bank["credit"])
    assert s["bank_balance"] == bank["depit"] - bank["credit"]


def test_profit_uses_fmo3amil_formula(env):
    data = env["s1"].overview()
    by_id = {r["id"]: r for r in data["profit"]}
    p40 = by_id[40]
    assert (p40["r1"], p40["s1"], p40["s2"], p40["s3"], p40["s4"]) == (500000, 3000, 7000, 30000, 1200)
    assert p40["safi"] == 458800                                      # دون «نسبة التكلفة الإضافية» (0.1)
    assert by_id[37]["safi"] == 77200 and by_id[52]["safi"] == -9000
    assert by_id[50]["safi"] == 0 and by_id[50]["lines_count"] == 0
    assert [r["id"] for r in data["profit"]][:3] == [40, 37, 50]          # الأعلى ربحًا أوّلًا
    t = data["profit_totals"]
    assert t["safi"] == 527000
    assert (t["winners"], t["losers"], t["idle"], t["active"]) == (2, 1, 1, 3)
    assert t["safi"] == t["r1"] - t["s1"] - t["s2"] - t["s3"] - t["s4"]


def test_period_filters_amounts_not_counts(env):
    s1 = env["s1"]
    year = s1.overview((dt.date(2026, 1, 1), dt.date(2026, 12, 31)))
    s = year["summary"]
    assert (s["customers"], s["projects"], s["contractors"]) == (3, 4, 2)          # الأعداد ثابتة
    assert (s["cus_paid"], s["cus_paid_count"]) == (500000, 1)
    assert (s["deposits"], s["withdrawals"]) == (500000, 56500)
    assert s["bank_balance"] == 524500                                 # الرصيد حتى نهاية الفترة
    assert s["vouchers"] == 1900
    by_id = {r["id"]: r for r in year["profit"]}
    assert by_id[37]["r1"] == 0 and by_id[37]["safi"] == -2800          # دفعة 2025 خارج الفترة
    old = s1.overview((None, dt.date(2025, 12, 31)))["summary"]
    assert old["bank_balance"] == 81000 and old["withdrawals"] == 0
    feb = s1.overview((dt.date(2026, 2, 1), dt.date(2026, 2, 28)))["summary"]
    assert (feb["con_paid"], feb["wrk_paid"], feb["sup_paid"]) == (5000, 3000, 18000)


def test_months_and_outflow(env):
    data = env["s1"].overview()
    months = {m["month"]: (m["deposits"], m["withdrawals"]) for m in data["months"]}
    assert months == {"2025-08": (80000, 0), "2026-01": (500000, 23500), "2026-02": (0, 33000)}
    assert data["months"][0]["title"] == "أغسطس 2025"
    outflow = {o["kind"]: o["amount"] for o in data["outflow"]}
    assert outflow == {"con": 25000, "sup": 19500, "wrk": 5000, "emp": 7000}
    assert sum(outflow.values()) == data["summary"]["withdrawals"]


@pytest.mark.parametrize("card,key,field", [
    ("cus_paid", None, "amount"), ("con_paid", None, "amount"), ("wrk_paid", None, "amount"),
    ("sup_paid", None, "amount"), ("withdrawals", None, "credit"), ("deposits", None, "debit"),
    ("vouchers", None, "amount")])
def test_detail_rows_total_equals_card(env, card, key, field):
    s1 = env["s1"]
    for period in ((None, None), (dt.date(2026, 1, 1), dt.date(2026, 12, 31))):
        summary = s1.overview(period)["summary"]
        rows = s1.details(card, period, key)
        assert round(sum(r[field] for r in rows), 2) == summary[card]
        assert len(rows) == summary[f"{card}_count"]


def test_other_details(env):
    s1 = env["s1"]
    balance = s1.details("bank_balance")
    assert round(sum(r["debit"] - r["credit"] for r in balance), 2) == 524500 and len(balance) == 10
    upto_2025 = s1.details("bank_balance", (dt.date(2026, 1, 1), dt.date(2025, 12, 31)))
    assert round(sum(r["amount"] for r in upto_2025), 2) == 81000         # «حتى» فقط، دون «من»
    jan = s1.details("month", key="2026-01")
    assert (sum(r["debit"] for r in jan), sum(r["credit"] for r in jan)) == (500000, 23500)
    emp = s1.details("outflow", key="emp")
    assert [(r["party_name"], r["credit"]) for r in emp] == [("عامل شركة", 7000)]
    lines = s1.details("project", key=40)
    assert sum(r["debit"] for r in lines) - sum(r["credit"] for r in lines) == 458800
    assert {r["kind"] for r in lines} == {"مدفوعات العميل", "المشتريات", "المصروفات", "حساب المقاولين",
                                          "حساب العمال"}
    con = s1.details("con_paid")
    assert {(r["kind"], r["party_name"], r["amount"]) for r in con} == {
        ("مدفوعات بنك", "المصاريف اليومية", 20000), ("دفعة نقدية", "نابينا لمواد البناء", 5000)}
    assert len(s1.details("customers")) == 3 and len(s1.details("projects")) == 4
    assert [r["docs_count"] for r in s1.details("contractors")] == [0, 2]
    assert [r["party_name"] for r in s1.details("suppliers")] == ["قطر للطابوق"]
    assert [r["docs_count"] for r in s1.details("workers")] == [1]


def test_overview_is_four_queries(env, monkeypatch):
    """فتح اللوحة = أربعة استعلامات تجميعية (للعمل عبر الشبكة)، والتفاصيل لا تُحمَّل حتى تُفتح نافذتها."""
    db = env["db"]
    calls: list[str] = []
    for name in ("fetch_all", "fetch_one"):
        original = getattr(db, name)
        monkeypatch.setattr(db, name, lambda *a, _o=original, _n=name, **k: calls.append(_n) or _o(*a, **k))
    env["s1"].overview()
    assert len(calls) == 4


# ---- الشاشتان -------------------------------------------------------------------------------------
def make(env, number: int = 1, today: dt.date | None = None):
    from app.ui.screens.dashboard_screen import Dashboard1Screen, Dashboard2Screen

    cls = Dashboard1Screen if number == 1 else Dashboard2Screen
    screen = cls(env[f"s{number}"], today=today or dt.date(2026, 2, 14))
    screen.resize(1366, 700)
    return screen


def test_dashboard_1_shows_cards_counts_and_profit_table(env, qapp):
    from app.ui.screens.dashboard_widgets import plain

    screen = make(env, 1)
    tiles = screen.tiles
    assert plain(tiles["cus_paid"].value.text()) == "580,000" and tiles["cus_paid"].sub.text() == "2 دفعة"
    assert plain(tiles["withdrawals"].value.text()) == "56,500"
    assert plain(tiles["bank_balance"].value.text()) == "524,500"
    assert plain(tiles["profit"].value.text()) == "527,000"
    assert tiles["profit"].sub.text() == "2 رابح · 1 خاسر · 1 بلا حركة"
    assert plain(tiles["vouchers"].value.text()) == "31,900"
    assert screen.counts["projects"].value.text() == "4"
    assert screen.counts["projects"].sub.text() == "2 وحدة · 3 عليها حركة"
    table = screen.profit_table
    assert table.rowCount() == 3                                         # المشاريع التي عليها حركة فقط
    assert table.item(0, 1).text() == "عمارة لولوه" and plain(table.item(0, 8).text()) == "458,800"
    assert plain(table.item(2, 8).text()) == "-9,000"
    assert [m["month"] for m in screen.bars.months] == ["2025-08", "2026-01", "2026-02"]
    screen.close()


def test_period_chips_refresh_the_dashboard(env, qapp):
    from app.ui.screens.dashboard_widgets import plain

    screen = make(env, 2)
    screen.chip_buttons[PERIOD_YEAR].click()
    assert screen.date_from.value() == dt.date(2026, 1, 1) and screen.date_to.value() == dt.date(2026, 12, 31)
    assert plain(screen.tiles["cus_paid"].value.text()) == "500,000"
    screen.chip_buttons[PERIOD_MONTH].click()                          # فبراير 2026
    assert plain(screen.tiles["cus_paid"].value.text()) == "0"
    assert plain(screen.tiles["con_paid"].value.text()) == "5,000"
    screen.date_from.set_value(dt.date(2025, 1, 1))                    # تعديل التاريخ ← «فترة محدّدة»
    assert screen.choice == PERIOD_CUSTOM and screen.chip_buttons[PERIOD_CUSTOM].isChecked()
    screen.date_to.set_value(dt.date(2025, 12, 31))
    screen.refresh_button.click()
    assert plain(screen.tiles["cus_paid"].value.text()) == "80,000"
    assert plain(screen.bank_card.value.text()) == "81,000"
    screen.date_to.set_value(dt.date(2024, 1, 1))                      # «من» بعد «إلى» ← رسالة، ولا تغيير
    assert not screen.refresh()
    assert env["shown"][-1] == PERIOD_ORDER_ERROR
    screen.chip_buttons[PERIOD_ALL].click()
    assert screen.date_from.value() is None and plain(screen.tiles["cus_paid"].value.text()) == "580,000"
    screen.close()


def test_dashboard_2_charts(env, qapp):
    screen = make(env, 2)
    assert [r["id"] for r in screen.profit_bars.rows] == [40, 37, 52]
    assert {s["kind"] for s in screen.donut.slices} == {"con", "sup", "wrk", "emp"}
    assert screen.donut.total == 56500
    assert screen.legend_box.count() == 4
    screen.close()


def test_every_card_opens_its_details_with_matching_total(env, qapp, tmp_path):
    from app.ui.screens.dashboard_widgets import plain

    screen = make(env, 1)
    expected = {"cus_paid": "580,000.00", "con_paid": "25,000.00", "wrk_paid": "5,000.00", "sup_paid": "19,500.00",
                "withdrawals": "56,500.00", "vouchers": "31,900.00", "profit": "527,000.00"}
    for card, total in expected.items():
        screen.tiles[card].clicked.emit()
        dialog = screen.dialog
        assert total in plain(dialog.total_label.text()), card
        dialog.close()
    screen.tiles["bank_balance"].clicked.emit()
    assert "الصافي: 524,500.00" in plain(screen.dialog.total_label.text())
    screen.dialog.close()
    for card, count in (("customers", 3), ("projects", 4), ("contractors", 2), ("suppliers", 1), ("workers", 1)):
        screen.counts[card].clicked.emit()
        assert screen.dialog.total_label.text().startswith(f"العدد: {count}"), card
        screen.dialog.close()
    screen.bars.monthClicked.emit("2026-02")
    assert "المسحوبات: 33,000.00" in plain(screen.dialog.total_label.text())
    screen.dialog.close()
    screen._profit_clicked(0, 1)                                       # نقرة على مشروع في الجدول
    assert "صافي الربح: 458,800.00" in plain(screen.dialog.total_label.text())
    screen.dialog.close()
    screen.close()


def test_profit_popup_drills_into_a_project(env, qapp):
    from app.ui.screens.dashboard_widgets import plain

    screen = make(env, 2)
    profit = screen.open_card("profit")
    assert profit.table.rowCount() == 4
    profit._double_clicked(0, 0)
    project = screen.dialog
    assert project is not profit and "عمارة لولوه" in project.spec.title
    assert "صافي الربح: 458,800.00" in plain(project.total_label.text())
    screen.profit_bars.projectClicked.emit(52)
    assert "صافي الربح: -9,000.00" in plain(screen.dialog.total_label.text())
    screen.donut.sliceClicked.emit("emp")
    assert "الإجمالي: 7,000.00" in plain(screen.dialog.total_label.text())
    screen.close()


def test_detail_dialog_search_filters_and_grouping(env, qapp):
    from app.ui.screens.dashboard_widgets import plain

    screen = make(env, 1)
    dialog = screen.open_card("withdrawals")
    assert dialog.table.rowCount() == 7
    dialog.search.setText("يومية")
    assert dialog.table.rowCount() == 2                                 # «يومية» في البيان + «المصاريف اليومية»
    dialog.search.setText("")
    dialog.party_combo.setCurrentIndex(dialog.party_combo.findData("نابينا لمواد البناء"))
    assert dialog.table.rowCount() == 1 and "5,000.00" in plain(dialog.total_label.text())
    dialog.party_combo.setCurrentIndex(0)
    dialog.date_from.set_value(dt.date(2026, 2, 1))
    assert dialog.table.rowCount() == 4 and "الإجمالي: 33,000.00" in plain(dialog.total_label.text())
    dialog.date_from.set_value(None)
    dialog.set_group("party_name")
    groups = {dialog.table.item(r, 0).text(): dialog.table.item(r, 1).text() for r in range(dialog.table.rowCount())}
    assert groups["المصاريف اليومية"] == "1" and groups["قطر للطابوق"] == "2"
    assert "الإجمالي: 56,500.00" in plain(dialog.total_label.text())     # التجميع لا يغيّر الإجمالي
    dialog.close()
    screen.close()


def test_export_and_pdf(env, qapp, tmp_path):
    from openpyxl import load_workbook

    screen = make(env, 1)
    dialog = screen.open_card("cus_paid")
    path = tmp_path / "cus.xlsx"
    assert dialog.export_to(path)
    ws = load_workbook(path).active
    assert [c.value for c in ws[1]] == ["التاريخ", "اسم المشروع", "اسم العميل", "رقم الشيك", "البيان", "المبلغ"]
    assert ws.max_row == 3 and ws.sheet_view.rightToLeft
    pdf = tmp_path / "cus.pdf"
    dialog.write_pdf(pdf)
    assert pdf.stat().st_size > 1000
    assert "580,000.00" in dialog.print_html()
    dialog.close()
    board = tmp_path / "board.pdf"
    screen.write_pdf(board)
    assert board.stat().st_size > 1000
    screen.close()


def test_print_and_export_follow_permissions(env, qapp):
    SESSION.clear()
    SESSION.start({"id": 9, "username": "viewer"}, {f"{D1}.view"})
    screen = make(env, 1)
    assert not screen.print_button.isEnabled() and not screen.pdf_button.isEnabled()
    dialog = screen.open_card("cus_paid")
    assert not dialog.excel_button.isEnabled() and not dialog.pdf_button.isEnabled()
    assert not dialog.print_button.isEnabled() and dialog.close_button.isEnabled()
    dialog.close()
    screen.close()
    SESSION.clear()
    SESSION.start({"id": 9, "username": "viewer"}, {f"{D1}.view", f"{D1}.print", f"{D1}.export"})
    screen = make(env, 1)
    assert screen.print_button.isEnabled()
    dialog = screen.open_card("cus_paid")
    assert dialog.excel_button.isEnabled() and dialog.print_button.isEnabled()
    dialog.close()
    screen.close()


# ---- فلتر المشروع (طلب المستخدم 2026-12-02) ---------------------------------------------------------
# المشروع 40: العملاء 500,000 (1) · المقاولون 20,000 بنك (1) · الموردون 1,500 نقدي بمشروع رأس الفاتورة (1)
# · العمّال 0 · الإيداعات 500,000 · المسحوبات 20,000 + 7,000 + 1,500 = 28,500 (3) · الرصيد 471,500.
# المشروع 37: العملاء 80,000 · العمّال 3,000 · المسحوبات 3,000 · الرصيد 77,000.
# وبلا مشروع (0): المسحوبات 18,000 (مورد) + 2,000 (عمّال نقدي) + 5,000 (مقاولون نقدي) = 25,000.
def test_project_filter_amounts(env):
    s1 = env["s1"]
    p40 = s1.overview(project_id=40)
    s = p40["summary"]
    assert (s["cus_paid"], s["cus_paid_count"]) == (500000, 1)
    assert (s["con_paid"], s["con_paid_count"]) == (20000, 1)           # النقدي مع العقد بلا مشروع ← لا يدخل
    assert (s["wrk_paid"], s["wrk_paid_count"]) == (0, 0)
    assert (s["sup_paid"], s["sup_paid_count"]) == (1500, 1)            # فاتورة المشتريات النقدية بمشروع رأسها
    assert (s["deposits"], s["deposits_count"]) == (500000, 1)          # رصيد أوّل المدّة بلا مشروع
    assert (s["withdrawals"], s["withdrawals_count"]) == (28500, 3)
    assert s["bank_balance"] == 471500
    assert (s["vouchers"], s["vouchers_count"]) == (31900, 2)           # السندات بلا مشروع ← لا تتصفّى
    assert (s["customers"], s["projects"], s["contractors"], s["workers"]) == (3, 4, 2, 1)   # الأعداد ثابتة
    assert [r["id"] for r in p40["profit"]] == [40] and p40["profit_totals"]["safi"] == 458800
    assert {o["kind"]: o["amount"] for o in p40["outflow"]} == {"con": 20000, "emp": 7000, "sup": 1500}
    assert [(m["month"], m["deposits"], m["withdrawals"]) for m in p40["months"]] == [
        ("2026-01", 500000, 21500), ("2026-02", 0, 7000)]      # الدفعة النقدية 1,500 بتاريخ 20 يناير
    assert (s["out_bank"], s["out_pur_cash"], s["out_wrk_cash"], s["out_con_cash"]) == (27000, 1500, 0, 0)
    p37 = s1.overview(project_id=37)["summary"]
    assert (p37["cus_paid"], p37["wrk_paid"], p37["withdrawals"], p37["bank_balance"]) == (80000, 3000, 3000, 77000)
    year37 = s1.overview((dt.date(2026, 1, 1), dt.date(2026, 12, 31)), 37)["summary"]
    assert (year37["cus_paid"], year37["wrk_paid"], year37["deposits"]) == (0, 3000, 0)
    assert year37["bank_balance"] == 77000                              # المشروع + الفترة معًا
    idle = s1.overview(project_id=50)
    assert idle["summary"]["withdrawals"] == 0 and idle["profit_totals"]["active"] == 0 and not idle["months"]


def test_project_filters_partition_the_totals(env):
    """مجموع المشاريع + «بلا مشروع» (0) = الإجمالي لكلّ بطاقة، فلا يضيع مبلغ ولا يتكرّر."""
    s1 = env["s1"]
    total = s1.overview()["summary"]
    parts = [s1.overview(project_id=p)["summary"] for p in (40, 37, 50, 52, 0)]
    for key in ("cus_paid", "con_paid", "wrk_paid", "sup_paid", "deposits", "withdrawals", "bank_balance",
                "cus_paid_count", "withdrawals_count"):
        assert round(sum(p[key] for p in parts), 2) == total[key], key
    assert parts[-1]["withdrawals"] == 25000 and parts[-1]["deposits"] == 1000       # رصيد أوّل المدّة هنا


@pytest.mark.parametrize("card,field", [
    ("cus_paid", "amount"), ("con_paid", "amount"), ("wrk_paid", "amount"), ("sup_paid", "amount"),
    ("withdrawals", "credit"), ("deposits", "debit")])
def test_project_detail_totals_equal_cards(env, card, field):
    s1 = env["s1"]
    for project in (40, 37, 52):
        for period in ((None, None), (dt.date(2026, 1, 1), dt.date(2026, 12, 31))):
            summary = s1.overview(period, project)["summary"]
            rows = s1.details(card, period, None, project)
            assert round(sum(r[field] for r in rows), 2) == summary[card], (card, project, period)
            assert len(rows) == summary[f"{card}_count"]
    balance = s1.details("bank_balance", project_id=40)
    assert round(sum(r["debit"] - r["credit"] for r in balance), 2) == 471500
    assert {r["project_name"] for r in balance} == {"عمارة لولوه"}
    assert {r["kind"] for r in s1.details("withdrawals", project_id=40)} == {"مصروف بنك", "فاتورة مشتريات نقدى"}
    assert [r["credit"] for r in s1.details("outflow", key="emp", project_id=40)] == [7000]
    assert s1.details("outflow", key="emp", project_id=37) == []
    feb = s1.details("month", key="2026-02", project_id=40)
    assert (sum(r["debit"] for r in feb), sum(r["credit"] for r in feb)) == (0, 7000)


def test_project_lookup_is_loaded_on_demand_and_needs_view(env):
    rows = env["s2"].lookup("prj")
    assert [(r["id"], r["project_no"]) for r in rows] == [(37, 2), (40, 5), (50, 9), (52, 11)]
    assert rows[1]["customer_name"] == "مشاريع بوناصر"
    SESSION.clear()
    SESSION.start({"id": 9, "username": "viewer"}, {f"{D1}.view"})
    assert env["s1"].lookup("prj")
    with pytest.raises(PermissionDenied):
        env["s2"].lookup("prj")


@pytest.mark.parametrize("number", [1, 2])
def test_project_filter_in_the_screens(env, qapp, number):
    from app.ui.screens.dashboard_widgets import plain

    screen = make(env, number)
    loaded: list[str] = []
    original = screen.service.lookup
    screen.project.loader = lambda kind: loaded.append(kind) or original(kind)
    assert screen.project.value() is None and screen.project.edit.text() == ""
    assert not loaded                                                   # لا قائمة تُحمَّل عند فتح اللوحة
    assert screen.project.edit.placeholderText() == "كلّ المشاريع"
    screen.project.choose({"id": 40, "name": "5 - عمارة لولوه"})       # كما بعد اختيار من نافذة البحث
    assert screen.project_id() == 40 and screen.data["project_id"] == 40
    assert plain(screen.tiles["cus_paid"].value.text()) == "500,000"
    assert plain(screen.tiles["withdrawals"].value.text()) == "28,500"
    assert plain(screen.tiles["profit"].value.text()) == "458,800" and screen.tiles["profit"].sub.text() == "رابح"
    assert "كلّ المشاريع" in screen.tiles["vouchers"].sub.text() if number == 1 else True
    assert screen.tiles["con_paid"].sub.text() == "1 دفعة"
    assert screen.counts["projects"].value.text() == "4"                # الأعداد لا تتأثّر
    # نافذة التفاصيل تحمل المشروع، ومجموعها = بطاقتها
    dialog = screen.open_card("cus_paid")
    assert "500,000.00" in plain(dialog.total_label.text()) and "المشروع: 5 - عمارة لولوه" in dialog.head_info.text()
    dialog.close()
    dialog = screen.open_card("withdrawals")
    assert "الإجمالي: 28,500.00" in plain(dialog.total_label.text()) and dialog.table.rowCount() == 3
    dialog.close()
    dialog = screen.open_card("vouchers")
    assert "31,900.00" in plain(dialog.total_label.text())
    dialog.close()
    dialog = screen.open_card("customers")
    assert "المشروع" not in dialog.head_info.text()                     # قوائم الأعداد لا تُصفّى
    dialog.close()
    screen.chip_buttons[PERIOD_YEAR].click()                            # الفترة والمشروع معًا
    assert plain(screen.tiles["cus_paid"].value.text()) == "500,000"
    screen.project.clear_button.click()                                 # ✕ ← كلّ المشاريع
    assert screen.project_id() is None and screen.data["project_id"] is None
    assert plain(screen.tiles["cus_paid"].value.text()) == "500,000"    # السنة كلّها لكلّ المشاريع
    screen.chip_buttons[PERIOD_ALL].click()
    assert plain(screen.tiles["cus_paid"].value.text()) == "580,000"
    screen.close()


def test_project_popup_pick_loads_the_list_once(env, qapp, monkeypatch):
    """زرّ 🔍: يفتح نافذة المشاريع (استعلام واحد عند الفتح)، واختيار صفّ يصفّي اللوحة."""
    from app.ui.dialogs import lookup_dialog
    from app.ui.screens.dashboard_widgets import plain

    screen = make(env, 1)

    def fake_exec(dialog):  # noqa: ANN001
        assert dialog.table.rowCount() == 4
        assert dialog.table.select_id(37)
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    calls: list[str] = []
    original = env["db"].fetch_all
    monkeypatch.setattr(env["db"], "fetch_all", lambda *a, **k: calls.append("q") or original(*a, **k))
    screen.project.button.click()
    assert screen.project_id() == 37 and screen.project.text().startswith("2 - فلتين")
    assert plain(screen.tiles["cus_paid"].value.text()) == "80,000"
    assert len(calls) == 1 + 3                                          # القائمة + (الأرباح والأشهر والتوزيع)
    screen.close()


def test_expense_card_explains_its_sources(env, qapp):
    screen = make(env, 2)
    lines = dict(screen.expense_lines())
    assert lines == {"مصروفات من البنك (شيكات وتحويلات)": 48000, "دفعات نقدية مع عقود المقاولين": 5000,
                     "دفعات نقدية مع حساب العمّال": 2000, "دفعات نقدية مع فواتير المشتريات": 1500}
    assert sum(lines.values()) == screen.data["summary"]["withdrawals"] == 56500
    tip = screen.tiles["withdrawals"].toolTip()
    assert "كلّ المسحوبات في كشف حساب البنك" in tip and "56,500" in tip and "48,000" in tip
    assert screen.sources_box.count() == 5 and screen.donut.center_text == "إجمالي المصروفات"
    assert screen.legend_box.count() == 4
    screen.project.choose({"id": 40, "name": "5 - عمارة لولوه"})
    assert screen.legend_box.count() == 3                               # لا بقايا من العرض السابق
    assert screen.sources_box.count() == 3                              # العنوان + مصروفات البنك + المشتريات النقدية
    assert screen.donut.total == 28500
    screen.close()
    one = make(env, 1)
    assert "56,500" in one.tiles["withdrawals"].toolTip()
    one.close()


# ---- الإجماليات الأربعة: المشتريات · عقود المقاولين · حساب العمّال · الأعمال الإضافية (طلب المستخدم 2026-12-02) ----
# المشتريات: فاتورة 1 = 1,000 (م40) + 500 (م37)، وفاتورة 2 = 2,000 (م40) ← 3,500 في فاتورتين.
# العقود: 30,000 (م40) + 2,000 (م37) + 9,000 (م52) = 41,000 في عقدين. العمّال: 1,200 (م40) + 300 (م37) = 1,500 في حركة.
# الأعمال الإضافية (تُضاف في الاختبار): 5,000 (م40، 2026) + 2,500 (م37، 2025).
EXTRA_SEED = """
INSERT INTO biz.project_extra_works (id, entry_date, customer_id, project_id, amount, description) VALUES
  (1, '2026-01-15', 16, 40, 5000, 'ملحق جلسة'), (2, '2025-06-01', 17, 37, 2500, 'عمل قديم');
"""


def test_four_totals(env):
    env["db"].execute_script(EXTRA_SEED)
    s1 = env["s1"]
    s = s1.overview()["summary"]
    assert (s["buy_total"], s["buy_count"]) == (3500, 2)
    assert (s["contracts_total"], s["contracts_count"]) == (41000, 2)
    assert (s["labor_total"], s["labor_count"]) == (1500, 1)
    assert (s["extra_total"], s["extra_count"]) == (7500, 2)
    # المشروع: بنود المشروع وحدها (والفاتورة تُعدّ مرّة)
    p40 = s1.overview(project_id=40)["summary"]
    assert (p40["buy_total"], p40["buy_count"], p40["contracts_total"], p40["labor_total"]) == (3000, 2, 30000, 1200)
    assert (p40["extra_total"], p40["extra_count"]) == (5000, 1)
    p37 = s1.overview(project_id=37)["summary"]
    assert (p37["buy_total"], p37["contracts_total"], p37["labor_total"], p37["extra_total"]) == (500, 2000, 300, 2500)
    # الفترة: بتاريخ الفاتورة/العمل
    year = s1.overview((dt.date(2026, 1, 1), dt.date(2026, 12, 31)))["summary"]
    assert (year["extra_total"], year["extra_count"]) == (5000, 1) and year["buy_total"] == 3500
    feb = s1.overview((dt.date(2026, 2, 1), dt.date(2026, 2, 28)))["summary"]
    assert (feb["buy_total"], feb["contracts_total"], feb["labor_total"]) == (0, 41000, 0)
    # الإجماليات = مجاميع حساب الأرباح (المشتريات والعقود والعمّال بالمشروع) + البنود بلا مشروع
    profit = s1.overview()["profit_totals"]
    assert (profit["s1"], profit["s3"], profit["s4"]) == (3500, 41000, 1500)
    # الأعداد/الأرقام لا تتأثّر بتغيير الأعمال الإضافية في بطاقات المبالغ الأخرى
    assert s["cus_paid"] == 580000


@pytest.mark.parametrize("card,total,count", [("buy", "buy_total", "buy_count"),
                                              ("contracts", "contracts_total", "contracts_count"),
                                              ("labor", "labor_total", "labor_count"),
                                              ("extra", "extra_total", "extra_count")])
def test_four_totals_details_equal_cards(env, card, total, count):
    env["db"].execute_script(EXTRA_SEED)
    s1 = env["s1"]
    for project in (None, 40, 37, 52):
        for period in ((None, None), (dt.date(2026, 1, 1), dt.date(2026, 12, 31))):
            summary = s1.overview(period, project)["summary"]
            rows = s1.details(card, period, None, project)
            assert round(sum(r["amount"] for r in rows), 2) == summary[total], (card, project, period)
            assert len(rows) == summary[count]
    rows = s1.details("buy")
    assert {r["party_name"] for r in rows} == {"قطر للطابوق"} and rows[0]["cheque_no"] == "فاتورة 2"
    assert {r["party_name"] for r in s1.details("contracts")} == {"نابينا لمواد البناء"}
    assert [r["party_name"] for r in s1.details("labor")] == ["حكيم عامر"]
    assert [(r["party_name"], r["amount"]) for r in s1.details("extra")] == [
        ("مشاريع بوناصر", 5000), ("الشيخه نائله", 2500)]


@pytest.mark.parametrize("number", [1, 2])
def test_four_total_cards_in_the_screens(env, qapp, number):
    from app.ui.screens.dashboard_widgets import plain

    env["db"].execute_script(EXTRA_SEED)
    screen = make(env, number)
    texts = {k: (plain(c.value.text()), c.sub.text()) for k, c in screen.totals.items()}
    assert texts == {"buy": ("3,500", "2 فاتورة"), "contracts": ("41,000", "2 عقدًا"),
                     "labor": ("1,500", "1 حركة"), "extra": ("7,500", "2 عملًا")}
    for card, total in (("buy", "3,500.00"), ("contracts", "41,000.00"), ("labor", "1,500.00"),
                        ("extra", "7,500.00")):
        screen.totals[card].clicked.emit()                              # النقر يفتح تفاصيلها
        assert f"الإجمالي: {total}" in plain(screen.dialog.total_label.text()), card
        screen.dialog.close()
    screen.project.choose({"id": 40, "name": "5 - عمارة لولوه"})       # فلتر المشروع يصفّيها
    assert {k: plain(c.value.text()) for k, c in screen.totals.items()} == {
        "buy": "3,000", "contracts": "30,000", "labor": "1,200", "extra": "5,000"}
    screen.totals["buy"].clicked.emit()
    assert "الإجمالي: 3,000.00" in plain(screen.dialog.total_label.text())
    assert "المشروع: 5 - عمارة لولوه" in screen.dialog.head_info.text()
    screen.dialog.close()
    screen.close()
