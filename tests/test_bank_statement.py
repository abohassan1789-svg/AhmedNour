"""كشف حساب بنك (المرحلة 9 — التقرير 7، بقالب التقارير بلا رسم بياني) على قاعدة اختبار مؤقّتة:

* الحسابات كالأكسس (UUHissapBank / HissapPank): الإيداعات = رصيد أوّل المدّة + الإيداعات، والمسحوبات = مصروفات البنك +
  الدفعات النقدية (مشتريات · حساب عمّال · مقاولون)؛ والمتبقّي = الإيداعات − المسحوبات؛ و«الرصيد التراكمي» = السابق
  + الإيداع − المسحوب بترتيب السطور (آخره = المتبقّي).
* الفلاتر الستّة: المشروع · المقاول · المورد · العامل · العميل (كلٌّ فارغ = الكلّ) · من/إلى التاريخ (يكفي أحدهما).
* الشاشة: الكروت الثلاثة، وجدول بحدود والتفاف، وصفّ الإجماليات، والأعمدة، والصلاحيات، وExcel وPDF، والتسجيل.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.bank_statement_service import BankStatementService, ReportFilters
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages

SEED = """
INSERT INTO biz.voucher_types (id, type_name) VALUES (1, 'صرف'), (2, 'قبض');
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (17, 'الشيخه نائله');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id)
VALUES (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16), (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 17);
INSERT INTO biz.contractors (id, contractor_name) VALUES (20, 'فاير سيفتى'), (56, 'بلا حركات');
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق');
INSERT INTO biz.workers (id, worker_name) VALUES (20, 'نارين البنقالى');
INSERT INTO biz.bank_opening_balances (id, balance_date, opening_balance) VALUES (1, '2026-01-01', 1000);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, project_id, contractor_id, supplier_id,
                                   worker_id, customer_id, is_expense, description)
VALUES ('2026-01-10', '1', 5000, 40, 0, 0, 0, 16, false, 'تحصيل'),
       ('2026-02-15', '2500', 1000, 40, 20, 0, 0, 0, true, 'دفعة'),
       ('2026-02-16', '2501', 400, 37, 0, 28, 0, 0, true, 'دفعة'),
       ('2026-03-12', '2503', 50, NULL, 0, 0, 20, 0, true, 'دفعة بلا مشروع'),
       ('2026-03-13', '2504', 700, 37, 0, 0, 0, 17, false, 'تحصيل');
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type, cheque_no,
                                   amount_paid, project_id, is_saved)
VALUES (1, 1, '2026-02-20', 28, 'مشتريات', 'نقدى', '9', 300, 40, true),
       (2, 2, '2026-02-25', 28, 'مشتريات', 'أجل', NULL, 999, 40, true);
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, invoice_type, payment_type,
                                        cheque_no, amount_paid, is_saved)
VALUES (1, '0', '2026-02-21', 20, 'حساب عمال', 'نقدى', '8', 200, true);
INSERT INTO biz.contractor_invoices (id, invoice_ref, invoice_date, contractor_id, invoice_type, payment_type,
                                     cheque_no, amount_paid, is_saved)
VALUES (1, '0', '2026-02-22', 20, 'حساب مقاول', 'نقدى', '77', 600, true);
"""
# الإيداعات 6700 (رصيد 1000 + 5000 + 700) · المسحوبات 2550 (1000 + 400 + 50 + 300 + 200 + 600) · المتبقّي 4150 · 9 حركات.
# (فاتورة المشتريات «أجل» لا تدخل الكشف، ولا دفعتها.)

CODE = "rep.bank_statement"
HEADERS = ["التاريخ", "رقم الشيك", "اسم المشروع", "اسم المقاول", "اسم المورد", "اسم العامل", "البيان", "إيداعات",
           "مسحوبات", "الرصيد التراكمي"]
# الرصيد بعد كلّ حركة من التسع بترتيبها: 1000 + 5000 − 1000 − 400 − 300 − 200 − 600 − 50 + 700
BALANCES = [1000, 6000, 5000, 4600, 4300, 4100, 3500, 3450, 4150]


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": BankStatementService(temp_db)}
    SESSION.clear()


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "bank_statement" in SCREEN_FACTORIES
    target = next(t for s in reg.SECTIONS if s.id == "rep" for t in s.targets() if t.code == "bank_statement")
    assert target.kind == "report" and target.action_codes() == ("view", "preview", "print", "export")


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("con")


# ---- الحسابات والفلاتر --------------------------------------------------------------------------
def test_totals_match_access_union(env):
    data = env["service"].run()
    rows, cards = data["rows"], data["cards"]
    assert len(rows) == 9
    assert (cards["debit"], cards["credit"], cards["balance"]) == (6700, 2550, 4150)
    assert (cards["deposits"], cards["withdrawals"]) == (3, 6)
    assert [r["src"] for r in rows] == ["OPEN", "DEP", "EXP", "EXP", "PUR", "WRK", "CON", "EXP", "DEP"]
    dates = [r["entry_date"] for r in rows]
    assert dates == sorted(dates)                                            # مرتَّب بالتاريخ


def test_descriptions_and_cash_invoices(env):
    rows = {r["src"]: r for r in env["service"].run()["rows"]}
    assert rows["OPEN"]["description"] == "رصيد أول المدة" and rows["OPEN"]["debit"] == 1000
    assert rows["DEP"]["description"] == "ايداع عن : تحصيل"
    assert rows["PUR"]["description"] == "فاتورة مشتريات نقدى" and rows["PUR"]["credit"] == 300
    assert rows["WRK"]["description"] == "حساب عمال نقدى" and rows["WRK"]["credit"] == 200
    assert rows["CON"]["description"] == "حساب مقاولين نقدى" and rows["CON"]["credit"] == 600
    assert rows["CON"]["cheque_no"] == "77"
    assert not any(r["credit"] == 999 for r in env["service"].run()["rows"])       # الفاتورة الأجل لا تدخل


def test_rows_carry_party_names(env):
    rows = env["service"].run()["rows"]
    exp = next(r for r in rows if r["cheque_no"] == "2500")
    assert (exp["project_name"], exp["contractor_name"]) == ("5 - عمارة لولوه", "فاير سيفتى")
    sup = next(r for r in rows if r["cheque_no"] == "2501")
    assert sup["supplier_name"] == "قطر للطابوق"
    wrk = next(r for r in rows if r["cheque_no"] == "2503")
    assert wrk["worker_name"] == "نارين البنقالى" and wrk["project_name"] is None
    dep = next(r for r in rows if r["cheque_no"] == "1")
    assert dep["customer_name"] == "مشاريع بوناصر"


@pytest.mark.parametrize("kwargs, rows, debit, credit", [
    ({"project_id": 40}, 3, 5000, 1300),                                     # إيداع + شيك + دفعة فاتورة المشتريات النقدية
    ({"project_id": 37}, 2, 700, 400),
    ({"contractor_id": 20}, 2, 0, 1600),                                     # شيك + دفعة عقد نقدي
    ({"contractor_id": 56}, 0, 0, 0),
    ({"supplier_id": 28}, 2, 0, 700),
    ({"worker_id": 20}, 2, 0, 250),
    ({"customer_id": 16}, 1, 5000, 0),
    ({"customer_id": 17}, 1, 700, 0),
    ({"contractor_id": 20, "project_id": 40}, 1, 0, 1000),
    ({"date_from": dt.date(2026, 3, 1)}, 2, 700, 50),                        # يكفي «من» وحده
    ({"date_to": dt.date(2026, 1, 10)}, 2, 6000, 0),                         # و«إلى» وحده، ويشمل يومه
    ({"date_from": dt.date(2026, 2, 1), "date_to": dt.date(2026, 2, 28)}, 5, 0, 2500),
])
def test_filters(env, kwargs, rows, debit, credit):
    data = env["service"].run(ReportFilters(**kwargs))
    assert len(data["rows"]) == rows
    assert (data["cards"]["debit"], data["cards"]["credit"]) == (debit, credit)
    cards = data["cards"]
    assert cards["period"] == pytest.approx(debit - credit)                         # صافي الفترة
    assert cards["balance"] == pytest.approx(cards["previous"] + debit - credit)     # المتبقي = السابق + الفترة


def test_running_balance_follows_shown_order(env):
    data = env["service"].run()
    assert [r["running_balance"] for r in data["rows"]] == BALANCES
    assert data["rows"][-1]["running_balance"] == data["cards"]["balance"]


@pytest.mark.parametrize("kwargs, balances", [
    ({"project_id": 40}, [5000, 4000, 3700]),
    ({"contractor_id": 20}, [-1000, -1600]),                                  # مسحوبات فقط ← سالب
    ({"date_from": dt.date(2026, 3, 1)}, [3450, 4150]),                       # يبدأ من «رصيد سابق» 3500
    ({"contractor_id": 56}, []),
])
def test_running_balance_with_filters(env, kwargs, balances):
    data = env["service"].run(ReportFilters(**kwargs))
    assert [r["running_balance"] for r in data["rows"]] == balances
    assert (balances or [0])[-1] == pytest.approx(data["cards"]["closing"])          # الختامي


def test_negative_running_balance_is_red(env, qapp):
    from app.ui.screens.purchase_report_screen import RED

    s = _screen(env)
    s.contractor.set_value(20, "فاير سيفتى")
    s.show_report()
    col = HEADERS.index("الرصيد التراكمي")
    assert "1,000.00" in s.table.item(0, col).text() and s.table.item(0, col).text() != "1,000.00"   # بإشارة سالبة
    assert s.table.item(0, col).foreground().color().name().upper() == RED.upper()
    last = s.table.rowCount() - 1
    assert "1,600.00" in s.table.item(last, col).text()


def test_bad_period_is_a_business_error(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 1, 1)))


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(contractor_id=20))
    assert len(calls) == 1


def test_lookups(env):
    assert {r["id"] for r in env["service"].lookup("con")} == {20, 56}
    assert {r["id"] for r in env["service"].lookup("prj")} == {40, 37}
    assert {r["id"] for r in env["service"].lookup("sup")} == {28}
    assert {r["id"] for r in env["service"].lookup("wrk")} == {20}
    assert {r["id"] for r in env["service"].lookup("cus")} == {16, 17}


# ---- الشاشة -------------------------------------------------------------------------------------
def _open(env):
    from app.ui.screens.bank_statement_screen import BankStatementScreen

    return BankStatementScreen(env["service"])


def _headers(s):
    return [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]


def test_screen_cards_table_and_totals_row(env, qapp):
    s = _screen(env)
    assert s.card_debit.value.text() == "6,700.00" and s.card_credit.value.text() == "2,550.00"
    assert s.card_balance.value.text() == "4,150.00" and s.total_label.text() == "4,150.00"
    assert _headers(s) == HEADERS
    assert s.table.rowCount() == 9 + 1
    assert s.table.showGrid() and s.table.wordWrap()                         # جدول بحدود والتفاف نصّ
    last = s.table.rowCount() - 1
    assert s.table.item(last, 0).text() == "الإجماليات"
    assert s.table.item(last, HEADERS.index("إيداعات")).text() == "6,700.00"
    assert s.table.item(last, HEADERS.index("مسحوبات")).text() == "2,550.00"
    assert s.table.item(last, HEADERS.index("الرصيد التراكمي")).text() == "4,150.00"    # آخر رصيد = المتبقّي
    assert [s.table.item(r, HEADERS.index("الرصيد التراكمي")).text() for r in range(9)] == [
        f"{b:,.2f}" for b in BALANCES]
    assert not hasattr(s, "donut")                                           # بلا رسم بياني
    opening = next(r for r in range(9) if s.table.item(r, HEADERS.index("البيان")).text() == "رصيد أول المدة")
    assert s.table.item(opening, HEADERS.index("إيداعات")).text() == "1,000.00"
    assert s.table.item(opening, HEADERS.index("مسحوبات")).text() == ""
    assert s.table.item(opening, HEADERS.index("اسم المشروع")).text() == "—"


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.contractor.set_value(20, "فاير سيفتى")
    s.show_report()
    assert s.card_debit.value.text() == "0.00" and s.card_credit.value.text() == "1,600.00"
    assert "1,600.00" in s.card_balance.value.text() and s.table.rowCount() == 2 + 1      # المتبقّي سالب
    s.project.set_value(40, "5 - عمارة لولوه")
    s.show_report()
    assert s.card_credit.value.text() == "1,000.00" and s.table.rowCount() == 1 + 1
    assert "المقاول: فاير سيفتى" in s.filter_text() and "المشروع: 5 - عمارة لولوه" in s.filter_text()
    s.reset_filters()
    assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
    assert s.card_debit.value.text() == "6,700.00" and s.filter_text() == "كلّ الحركات"
    for field, value, text, credit in ((s.supplier, 28, "قطر للطابوق", "700.00"), (s.worker, 20, "نارين", "250.00")):
        s.reset_filters()
        assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
        field.set_value(value, text)
        s.show_report()
        assert s.card_credit.value.text() == credit
    s.reset_filters()
    assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
    s.customer.set_value(16, "مشاريع بوناصر")
    s.show_report()
    assert s.card_debit.value.text() == "5,000.00" and "العميل: مشاريع بوناصر" in s.filter_text()
    s.reset_filters()
    assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
    s.date_from.set_value(dt.date(2026, 5, 1))
    s.date_to.set_value(dt.date(2026, 1, 1))
    assert s.show_report() is False and env["shown"]


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "report.xlsx"
    assert s.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "كشف حساب بنك"
    assert [c.value for c in ws[6]] == HEADERS
    assert ws.max_row == 6 + 9 + 1
    assert sum(ws.cell(r, 8).value or 0 for r in range(7, 16)) == pytest.approx(6700)
    assert sum(ws.cell(r, 9).value or 0 for r in range(7, 16)) == pytest.approx(2550)
    assert ws.cell(16, 8).value == "=SUBTOTAL(109,H7:H15)" and ws.cell(16, 9).value == "=SUBTOTAL(109,I7:I15)"
    assert [ws.cell(r, 10).value for r in range(7, 16)] == BALANCES               # الرصيد التراكمي رقمًا
    assert ws.cell(16, 10).value == 4150                                        # آخر رصيد لا مجموع
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7)}
    assert kpi == {"الإيداعات": 6700, "المسحوبات": 2550, "المتبقي": 4150, "عدد الحركات": 9}


def test_print_document_html_and_pdf(env, qapp):
    from app.ui.common import report_print as rp

    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns] == HEADERS
    assert len(doc.rows) == 9 and doc.total_index == 7 and doc.total_text == "6,700.00"
    assert doc.extra_totals == {8: "2,550.00", 9: "4,150.00"}
    assert [r[9] for r in doc.rows] == [f"{b:,.2f}" for b in BALANCES]
    assert [c.value for c in doc.cards] == ["0.00", "6,700.00", "2,550.00", "4,150.00"]          # «رصيد سابق» أوّلًا
    layout = rp.layout_table(doc)
    assert layout.total_page == 0 and len(layout.pages) == 1 and len(layout.row_heights) == 9   # صفّ الإجماليات في الصفحة
    pdf = env["tmp"] / "report.pdf"
    assert s.write_pdf(pdf) == 1 and pdf.read_bytes()[:4] == b"%PDF"


def test_preview_and_pdf_button(env, qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from app.ui.common import report_print as rp

    opened = []
    monkeypatch.setattr(rp, "open_file", lambda path: opened.append(path) or True)
    monkeypatch.setattr(rp, "preview_dir", lambda: env["tmp"])
    s = _screen(env)
    s.preview()
    assert len(opened) == 1 and opened[0].read_bytes()[:4] == b"%PDF"
    target = env["tmp"] / "كشف.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(target), "PDF")))
    s.save_pdf()
    assert target.read_bytes()[:4] == b"%PDF" and opened[-1] == target


# ---- اختيار الأعمدة -------------------------------------------------------------------------------
def test_columns_choice_applies_everywhere(env, qapp):
    s = _screen(env)
    s.prefs.set(list(s.prefs.order), {"description", "debit", "customer_name"}, {"description", "credit"})
    s.fill_table()
    assert _headers(s) == ["اسم العميل", "البيان", "إيداعات"]
    assert s.table.rowCount() == 10
    doc = s.print_document()
    assert [c.title for c in doc.columns] == ["البيان", "مسحوبات"]
    assert doc.total_index == 1 and doc.total_text == "2,550.00" and doc.extra_totals == {}
    s.prefs.set(list(s.prefs.order), {"description"}, {"description"})        # بلا عمودي المبالغ
    s.fill_table()
    assert s.table.item(s.table.rowCount() - 1, 0).text() == "الإجماليات"
    assert s.print_document().total_index is None


def test_buttons_follow_permissions(env, qapp):
    SESSION.clear()
    SESSION.start({"id": 3, "username": "viewer", "is_admin": False}, {f"{CODE}.view"})
    s = _screen(env)
    assert not (s.preview_button.isEnabled() or s.print_button.isEnabled() or s.pdf_button.isEnabled()
                or s.excel_button.isEnabled())
    SESSION.clear()
    SESSION.start({"id": 3, "username": "viewer", "is_admin": False},
                  {f"{CODE}.view", f"{CODE}.print", f"{CODE}.export", f"{CODE}.preview"})
    s = _screen(env)
    assert s.preview_button.isEnabled() and s.print_button.isEnabled() and s.excel_button.isEnabled()


def test_print_and_pdf_are_fast_for_thousands_of_rows(env, qapp):
    """ثلاثة آلاف صفّ تُخطَّط وتُكتب PDF في بضع ثوانٍ، والتخطيط يُحسب مرّة واحدة للصفحات والرسم معًا."""
    import time

    from app.ui.common import report_print as rp

    doc = _screen(env).print_document()
    doc.rows = [list(doc.rows[i % 9]) for i in range(3000)]
    started = time.perf_counter()
    pages = rp.page_count(doc)
    assert pages > 50 and rp.layout_table(doc) is rp.layout_table(doc)      # مخبَّأ لا يُعاد
    assert rp.write_pdf(doc, env["tmp"] / "big.pdf") == pages
    assert time.perf_counter() - started < 12



def _screen(env):
    return _open(env)


def test_report_dates_default_to_empty(env, qapp):
    """تاريخ التقرير افتراضيًّا فارغ (قرار المستخدم 2026-12-07)، فيُعرض الكشف كلّه؛ ويُكتب يدويًّا أو يُختار."""
    s = _open(env)
    assert s.date_from.value() is None and s.date_to.value() is None
    assert s.data["rows"] and s.data["previous_row"] is None

PREV, TOTAL = 3500, 4150                       # «رصيد سابق» قبل 01/03/2026 والرصيد الكلّي

def test_previous_balance_card_and_row(env, qapp):
    """«رصيد سابق» (طلب المستخدم 2026-12-07): صافي ما قبل «من تاريخ» بالفلاتر نفسها — كارت، وسطر أوّل الجدول والطباعة
    وExcel ومنه يبدأ الرصيد التراكمي؛ و«المتبقي» = رصيد سابق + المدين − الدائن = آخر رصيد تراكمي."""
    from openpyxl import load_workbook

    day = dt.date(2026, 3, 1)
    data = env["service"].run(ReportFilters(date_from=day))
    cards = data["cards"]
    assert cards["previous"] == PREV and cards["closing"] == pytest.approx(TOTAL)
    assert cards["period"] == pytest.approx(TOTAL - PREV)                           # صافي الفترة وحدها
    assert cards["balance"] == pytest.approx(TOTAL)               # المتبقي = رصيد سابق + المدين − الدائن
    assert data["previous_row"]["running_balance"] == PREV and data["previous_row"]["entry_date"] == day
    assert all(r.get("kind") != "previous" for r in data["rows"])                    # لا يدخل في الحركات ولا عددها
    s = _screen(env)
    s.date_from.set_value(day)
    s.show_report()
    money = lambda v: f"{v:,.2f}"                                                   # noqa: E731
    assert s.card_previous.value.text() == money(PREV) and s.card_previous.sub.text() == "قبل 01/03/2026"
    assert s.card_balance.value.text() == money(TOTAL) and s.card_balance.sub.text().startswith("رصيد سابق + ")
    assert s.total_label.text() == money(TOTAL)                                     # التذييل = المتبقي
    col = HEADERS.index("الرصيد التراكمي")
    first = [s.table.item(0, c).text() for c in range(len(HEADERS))]
    assert "رصيد سابق" in first and first[HEADERS.index("التاريخ")] == "01/03/2026" and first[col] == money(PREV)
    assert s.table.rowCount() == len(data["rows"]) + 2                              # + «رصيد سابق» + الإجماليات
    assert s.table.item(s.table.rowCount() - 1, col).text() == money(TOTAL)        # آخر رصيد = الختامي
    doc = s.print_document()
    assert doc.cards[0].title == "رصيد سابق" and doc.cards[0].value == money(PREV)
    assert "رصيد سابق" in doc.rows[0] and doc.rows[0][col] == money(PREV) and len(doc.rows) == len(data["rows"]) + 1
    path = env["tmp"] / "previous.xlsx"
    assert s.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert "رصيد سابق" in [ws.cell(7, c).value for c in range(1, len(HEADERS) + 1)]
    assert ws.cell(7, col + 1).value == PREV
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in range(1, 12, 2)}
    assert kpi.get("رصيد سابق") == PREV
    s.date_from.set_value(None)                                                     # بلا «من تاريخ»: صفر ولا سطر
    s.show_report()
    assert s.card_previous.value.text() == "0.00" and s.card_previous.sub.text() == "من أوّل الحساب"
    assert s.data["previous_row"] is None and "رصيد سابق" not in [s.table.item(0, c).text() for c in range(len(HEADERS))]
