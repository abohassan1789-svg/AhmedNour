"""كشف حساب عميل (المرحلة 9 — التقرير 8، بقالب التقارير بلا رسم بياني) على قاعدة اختبار مؤقّتة:

* الحسابات كالأكسس (UnionCus / ACCCUSTomer): تكلفة المشروع + الأعمال الإضافية − المدفوعات (حركات البنك غير المصروفة)؛
  و«رقم الحركة» تسلسل، و«الرصيد التراكمي» = السابق + التكلفة + الإضافي − المدفوعات بترتيب السطور (آخره = المتبقى).
* الفلاتر: العميل · المشروع (كلٌّ فارغ = الكلّ) · من/إلى التاريخ (يكفي أحدهما).
* الشاشة: الكروت الأربعة، وجدول بحدود والتفاف، وصفّ الإجماليات، والأعمدة، والصلاحيات، وExcel وPDF، والتسجيل.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.customer_statement_service import CustomerStatementService, ReportFilters
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages

SEED = """
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (17, 'الشيخه نائله'), (18, 'بلا حركات');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id, entry_date, total_amount)
VALUES (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16, '2026-01-05', 1000),
       (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 17, '2026-02-01', 500),
       (41, 6, 'مشروع صفري', '6 - مشروع صفري', 16, '2026-02-02', 0);
INSERT INTO biz.project_extra_works (id, entry_date, customer_id, project_id, amount, description)
VALUES (1, '2026-02-10', 16, 40, 100, 'سور'), (2, '2026-03-05', 17, 37, 50, NULL);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, project_id, customer_id, is_expense, description)
VALUES ('2026-01-10', '1', 400, 40, 16, false, 'دفعة أولى'),
       ('2026-02-15', '2500', 999, 40, 16, true, 'مصروف لا يدخل'),
       ('2026-03-13', '2', 200, 37, 17, false, 'تحصيل'),
       ('2026-03-20', '3', 70, NULL, 0, false, NULL),
       ('2026-04-01', '4', 5, 999, 16, false, 'مشروع غير موجود');
"""
# التكلفة 1500 · الإضافي 150 · المدفوعات 675 (400 + 200 + 70 + 5) · المتبقّي 975 · 9 حركات (المصروف لا يدخل).

CODE = "rep.customer_statement"
HEADERS = ["رقم الحركة", "التاريخ", "اسم المشروع", "اسم العميل", "البيان", "تكلفة المشروع", "الأعمال الإضافية",
           "المدفوعات", "الرصيد التراكمي"]
# الرصيد بعد كلّ حركة من الحركات التسع بترتيبها: 1000 − 400 + 500 + 0 + 100 + 50 − 200 − 70 − 5
BALANCES = [1000, 600, 1100, 1100, 1200, 1250, 1050, 980, 975]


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": CustomerStatementService(temp_db)}
    SESSION.clear()


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "customer_statement" in SCREEN_FACTORIES
    target = next(t for s in reg.SECTIONS if s.id == "rep" for t in s.targets() if t.code == "customer_statement")
    assert target.kind == "report" and target.action_codes() == ("view", "preview", "print", "export")


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("cus")


# ---- الحسابات والفلاتر --------------------------------------------------------------------------
def test_totals_match_access_union(env):
    data = env["service"].run()
    rows, cards = data["rows"], data["cards"]
    assert len(rows) == 9
    assert (cards["cost"], cards["extra"], cards["paid"], cards["balance"]) == (1500, 150, 675, 975)
    assert (cards["projects"], cards["extras"], cards["payments"], cards["rows"]) == (3, 2, 4, 9)
    assert [r["kind"] for r in rows] == ["cost", "payment", "cost", "cost", "extra", "extra", "payment", "payment",
                                         "payment"]
    dates = [r["entry_date"] for r in rows]
    assert dates == sorted(dates)                                            # مرتَّب بالتاريخ
    assert [r["serial"] for r in rows] == list(range(1, 10))                 # رقم الحركة تسلسل لا رقم أصلي
    assert not any(r["paid"] == 999 for r in rows)                           # المصروف (Masrofat = True) لا يدخل


def test_descriptions_like_access(env):
    rows = env["service"].run()["rows"]
    assert [r["bian"] for r in rows if r["kind"] == "cost"] == ["تكلفة المشروع"] * 3
    assert [r["bian"] for r in rows if r["kind"] == "extra"] == ["أعمال إضافية للمشروع عن :سور",
                                                                  "أعمال إضافية للمشروع عن :"]
    assert rows[1]["bian"] == "مدفوعات مشاريع عن دفعة أولى" and rows[1]["cheque_no"] == "1"
    assert next(r for r in rows if r["cheque_no"] == "3")["bian"] == "مدفوعات مشاريع عن "


def test_rows_carry_project_and_customer(env):
    rows = env["service"].run()["rows"]
    cost = rows[0]
    assert (cost["project_name"], cost["customer_name"], cost["cost"]) == ("عمارة لولوه", "مشاريع بوناصر", 1000)
    free = next(r for r in rows if r["cheque_no"] == "3")
    assert free["project_name"] is None and free["customer_name"] is None       # دفعة بلا مشروع ولا عميل
    ghost = next(r for r in rows if r["cheque_no"] == "4")
    assert ghost["project_name"] == "مشروع رقم 999 (غير موجود)"


@pytest.mark.parametrize("kwargs, rows, cost, extra, paid", [
    ({"customer_id": 16}, 5, 1000, 100, 405),                                # عميل الحركة نفسها (لا مالك المشروع فقط)
    ({"customer_id": 17}, 3, 500, 50, 200),
    ({"customer_id": 18}, 0, 0, 0, 0),
    ({"project_id": 40}, 3, 1000, 100, 400),
    ({"project_id": 37}, 3, 500, 50, 200),
    ({"project_id": 999}, 1, 0, 0, 5),
    ({"customer_id": 16, "project_id": 40}, 3, 1000, 100, 400),
    ({"customer_id": 17, "project_id": 40}, 0, 0, 0, 0),
    ({"date_from": dt.date(2026, 3, 1)}, 4, 0, 50, 275),                     # يكفي «من» وحده
    ({"date_to": dt.date(2026, 1, 10)}, 2, 1000, 0, 400),                    # و«إلى» وحده، ويشمل يومه
    ({"date_from": dt.date(2026, 2, 1), "date_to": dt.date(2026, 2, 28)}, 3, 500, 100, 0),
])
def test_filters(env, kwargs, rows, cost, extra, paid):
    data = env["service"].run(ReportFilters(**kwargs))
    assert len(data["rows"]) == rows
    assert (data["cards"]["cost"], data["cards"]["extra"], data["cards"]["paid"]) == (cost, extra, paid)
    cards = data["cards"]
    assert cards["period"] == pytest.approx(cost + extra - paid)                         # صافي الفترة
    assert cards["balance"] == pytest.approx(cards["previous"] + cost + extra - paid)     # المتبقي = السابق + الفترة


def test_running_balance_follows_shown_order(env):
    data = env["service"].run()
    assert [r["running_balance"] for r in data["rows"]] == BALANCES
    assert data["rows"][-1]["running_balance"] == data["cards"]["balance"]


@pytest.mark.parametrize("kwargs, balances", [
    ({"customer_id": 16}, [1000, 600, 600, 700, 695]),                         # التكلفة الصفرية لا تغيّر الرصيد
    ({"customer_id": 17}, [500, 550, 350]),
    ({"date_from": dt.date(2026, 3, 1)}, [1250, 1050, 980, 975]),           # يبدأ من «رصيد سابق» 1200
    ({"customer_id": 18}, []),
])
def test_running_balance_with_filters(env, kwargs, balances):
    data = env["service"].run(ReportFilters(**kwargs))
    assert [r["running_balance"] for r in data["rows"]] == balances
    assert (balances or [0])[-1] == pytest.approx(data["cards"]["closing"])          # الختامي


def test_running_balance_helper_rounds_each_step():
    from app.services.running_balance import add_running_balance

    rows = [{"d": 0.1, "c": None}, {"d": 0.2, "c": 0}, {"d": None, "c": 0.3}]
    assert add_running_balance(rows, ("d",), ("c",)) == 0
    assert [r["running_balance"] for r in rows] == [0.1, 0.3, 0.0]
    assert add_running_balance([], ("d",), ("c",)) == 0


def test_negative_running_balance_is_red(env, qapp):
    from app.ui.screens.purchase_report_screen import RED

    s = _screen(env)
    s.data["rows"][0]["running_balance"], s.data["rows"][1]["running_balance"] = 50, -150   # رصيد سالب للعرض
    s.fill_table()
    col = HEADERS.index("الرصيد التراكمي")
    assert s.table.item(0, col).text() == "50.00"
    assert "150.00" in s.table.item(1, col).text() and s.table.item(1, col).text() != "150.00"   # بإشارة سالبة
    assert s.table.item(1, col).foreground().color().name().upper() == RED.upper()


def test_bad_period_is_a_business_error(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 1, 1)))


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(customer_id=16))
    assert len(calls) == 1


def test_lookups(env):
    assert {r["id"] for r in env["service"].lookup("cus")} == {16, 17, 18}
    assert {r["id"] for r in env["service"].lookup("prj")} == {40, 37, 41}
    with pytest.raises(ValueError):
        env["service"].repository.lookup("con")


# ---- الشاشة -------------------------------------------------------------------------------------
def _open(env):
    from app.ui.screens.customer_statement_screen import CustomerStatementScreen

    return CustomerStatementScreen(env["service"])


def _headers(s):
    return [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]


def test_screen_cards_table_and_totals_row(env, qapp):
    s = _screen(env)
    assert s.card_cost.value.text() == "1,500.00" and s.card_extra.value.text() == "150.00"
    assert s.card_paid.value.text() == "675.00" and s.card_balance.value.text() == "975.00"
    assert s.total_label.text() == "975.00"
    assert _headers(s) == HEADERS
    assert s.table.rowCount() == 9 + 1
    assert s.table.showGrid() and s.table.wordWrap()                         # جدول بحدود والتفاف نصّ
    last = s.table.rowCount() - 1
    assert s.table.item(last, 0).text() == "الإجماليات"
    assert [s.table.item(last, HEADERS.index(h)).text() for h in HEADERS[-4:]] == ["1,500.00", "150.00", "675.00",
                                                                               "975.00"]
    assert [s.table.item(r, HEADERS.index("الرصيد التراكمي")).text() for r in range(9)] == [
        f"{b:,.2f}" for b in BALANCES]
    assert not hasattr(s, "donut")                                           # بلا رسم بياني
    col = {h: HEADERS.index(h) for h in HEADERS}
    first = [s.table.item(0, c).text() for c in range(len(HEADERS))]
    assert first[col["رقم الحركة"]] == "1" and first[col["التاريخ"]] == "05/01/2026"
    assert first[col["تكلفة المشروع"]] == "1,000.00" and first[col["الأعمال الإضافية"]] == ""
    assert first[col["المدفوعات"]] == ""
    zero = next(r for r in range(9) if s.table.item(r, col["اسم المشروع"]).text() == "مشروع صفري")
    assert s.table.item(zero, col["تكلفة المشروع"]).text() == "0.00"           # تكلفة المشروع تظهر ولو صفرًا
    assert s.table.item(zero, col["المدفوعات"]).text() == ""
    free = next(r for r in range(9) if s.table.item(r, col["المدفوعات"]).text() == "70.00")
    assert s.table.item(free, col["اسم المشروع"]).text() == "—" and s.table.item(free, col["اسم العميل"]).text() == "—"
    assert s.table.item(free, col["تكلفة المشروع"]).text() == ""


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.customer.set_value(16, "مشاريع بوناصر")
    s.show_report()
    assert s.card_cost.value.text() == "1,000.00" and s.card_paid.value.text() == "405.00"
    assert s.card_balance.value.text() == "695.00" and s.table.rowCount() == 5 + 1
    s.project.set_value(40, "5 - عمارة لولوه")
    s.show_report()
    assert s.card_paid.value.text() == "400.00" and s.table.rowCount() == 3 + 1
    assert "العميل: مشاريع بوناصر" in s.filter_text() and "المشروع: 5 - عمارة لولوه" in s.filter_text()
    s.reset_filters()
    assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
    assert s.card_cost.value.text() == "1,500.00" and s.filter_text() == "كلّ الحركات"
    s.customer.set_value(17, "الشيخه نائله")
    s.show_report()
    assert s.card_balance.value.text() == "350.00"                            # 500 + 50 − 200
    s.reset_filters()
    assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
    s.customer.set_value(18, "بلا حركات")
    s.show_report()
    assert s.table.rowCount() == 1 and s.card_balance.value.text() == "0.00"
    s.reset_filters()
    assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
    s.date_from.set_value(dt.date(2026, 5, 1))
    s.date_to.set_value(dt.date(2026, 1, 1))
    assert s.show_report() is False and env["shown"]


def test_negative_balance_is_shown(env, qapp):
    s = _screen(env)
    s.customer.set_value(18, "بلا حركات")
    env["db"].execute("INSERT INTO biz.bank_transactions (transaction_date, amount, customer_id, is_expense) "
                      "VALUES ('2026-05-01', 300, 18, false)")
    s.show_report()
    assert "300.00" in s.card_balance.value.text() and s.card_balance.value.text() != "300.00"      # بإشارة سالبة


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "report.xlsx"
    assert s.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "كشف حساب عميل"
    assert [c.value for c in ws[6]][:len(HEADERS)] == HEADERS
    assert ws.max_row == 6 + 9 + 1
    assert sum(ws.cell(r, 6).value or 0 for r in range(7, 16)) == pytest.approx(1500)
    assert sum(ws.cell(r, 7).value or 0 for r in range(7, 16)) == pytest.approx(150)
    assert sum(ws.cell(r, 8).value or 0 for r in range(7, 16)) == pytest.approx(675)
    assert [ws.cell(16, c).value for c in (6, 7, 8)] == ["=SUBTOTAL(109,F7:F15)", "=SUBTOTAL(109,G7:G15)",
                                                         "=SUBTOTAL(109,H7:H15)"]
    assert [ws.cell(r, 9).value for r in range(7, 16)] == BALANCES               # الرصيد التراكمي رقمًا
    assert ws.cell(16, 9).value == 975                                          # آخر رصيد لا مجموع
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7)}
    assert kpi == {"إجمالى تكلفة المشاريع": 1500, "إجمالى الأعمال الإضافية": 150, "إجمالى التحصيلات": 675,
                   "المتبقى": 975}


def test_print_document_html_and_pdf(env, qapp):
    from app.ui.common import report_print as rp

    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns] == HEADERS
    assert len(doc.rows) == 9 and doc.total_index == 5 and doc.total_text == "1,500.00"
    assert doc.extra_totals == {6: "150.00", 7: "675.00", 8: "975.00"}
    assert [r[8] for r in doc.rows] == [f"{b:,.2f}" for b in BALANCES]
    assert [c.value for c in doc.cards] == ["0.00", "1,500.00", "150.00", "675.00", "975.00"]          # «رصيد سابق» أوّلًا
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
    s.prefs.set(list(s.prefs.order), {"bian", "cost", "cheque_no"}, {"bian", "paid"})
    s.fill_table()
    assert _headers(s) == ["البيان", "رقم الشيك", "تكلفة المشروع"]            # رقم الشيك عمود مخفيّ افتراضيًّا
    assert s.table.rowCount() == 10
    doc = s.print_document()
    assert [c.title for c in doc.columns] == ["البيان", "المدفوعات"]
    assert doc.total_index == 1 and doc.total_text == "675.00" and doc.extra_totals == {}
    s.prefs.set(list(s.prefs.order), {"bian"}, {"bian"})                      # بلا أعمدة المبالغ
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

PREV, TOTAL = 1200, 975                       # «رصيد سابق» قبل 01/03/2026 والرصيد الكلّي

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
