"""كشف حساب عامل (المرحلة 9 — التقرير 6، بقالب التقارير بلا رسم بياني) على قاعدة اختبار مؤقّتة:

* الحسابات كالأكسس (UnionWorker): المدين = بنود حركات حساب العمّال «أجل/نقدى» (الكمية × السعر)، والدائن = سداد الحركة النقدية +
  شيكات البنك المصروفة؛ والمتبقّي = المدين − الدائن؛ وقبض البنك لا يدخل؛ و«الرصيد التراكمي» = السابق + المدين − الدائن
  بترتيب السطور (آخره = المتبقّي).
* الفلاتر: العامل (فارغ = الكلّ) · المشروع (يستبعد ما بلا مشروع كالأكسس) · من/إلى التاريخ (يكفي أحدهما).
* الشاشة: الكروت الثلاثة، وجدول بحدود والتفاف، وصفّ الإجماليات، والأعمدة، والصلاحيات، وExcel وPDF، والتسجيل.
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.worker_statement_service import WorkerStatementService, ReportFilters
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages

SEED = """
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (17, 'الشيخه نائله');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id)
VALUES (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16), (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 17);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES (1, 40, 'الدور الأول');
INSERT INTO biz.workers (id, worker_name) VALUES (20, 'نارين البنقالى'), (56, 'قمر هندى'), (57, 'بلا حركات');
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, invoice_type, payment_type,
                                        cheque_no, amount_paid, net_total, is_saved)
VALUES (1, '0', '2026-01-20', 20, 'حساب عمال', 'أجل', NULL, 0, 2150, true),
       (2, '0', '2026-02-10', 56, 'حساب عمال', 'نقدى', '2434', 600, 100, true),
       (3, '0', '2026-03-06', 20, 'حساب عمال', 'أجل', NULL, 0, 30, true);
INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id, unit_id)
VALUES (1, 'يوميات عمالة', 100, 1.5, 40, 16, 1), (1, 'جبس بورد', 2, 1000, 40, 16, 0),
       (2, 'يوميات عمالة', 50, 2, 37, 17, 0),
       (3, 'يوميات عمالة', 20, 1.5, 40, 16, 0);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, worker_id, project_id, is_expense,
                                   description)
VALUES ('2026-02-15', '2500', 1000, 20, 40, true, 'دفعة'),
       ('2026-03-10', '2501', 400, 20, 37, true, 'دفعة'),
       ('2026-03-11', '2502', 999, 20, 40, false, 'قبض لا يُحسب'),
       ('2026-03-12', '2503', 50, 56, NULL, true, 'دفعة بلا مشروع');
"""
# الكلّ: المدين 2280 · الدائن 2050 (600 نقدي + 1000 + 400 + 50) · المتبقّي 230 · 8 حركات (4 بنود + سداد نقدي + 3 شيكات).
# العامل 20: المدين 2180 · الدائن 1400 · المتبقّي 780 · 5 حركات.

CODE = "rep.worker_statement"
HEADERS = ["رقم الحركة", "التاريخ", "اسم المشروع", "اسم العميل", "الوحدة", "البيان", "الكمية", "السعر",
           "القيمة", "التحصيلات", "الرصيد التراكمي"]
# الرصيد بعد كلّ حركة من الثماني بترتيبها: 150 + 2000 + 100 − 600 − 1000 + 30 − 400 − 50
BALANCES = [150, 2150, 2250, 1650, 650, 680, 280, 230]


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": WorkerStatementService(temp_db)}
    SESSION.clear()


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "worker_statement" in SCREEN_FACTORIES
    target = next(t for s in reg.SECTIONS if s.id == "rep" for t in s.targets() if t.code == "worker_statement")
    assert target.kind == "report" and target.action_codes() == ("view", "preview", "print", "export")


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("wrk")


# ---- الحسابات والفلاتر --------------------------------------------------------------------------
def test_totals_match_access_union(env):
    data = env["service"].run()
    rows, cards = data["rows"], data["cards"]
    assert len(rows) == 8
    assert (cards["debit"], cards["credit"], cards["balance"]) == (2280, 2050, 230)
    assert (cards["items"], cards["payments"]) == (4, 4)
    assert [r["kind"] for r in rows] == ["line", "line", "line", "cash_paid", "bank", "line", "bank", "bank"]
    assert [r["serial"] for r in rows] == list(range(1, 9))                  # «رقم الحركة» تسلسل كالأكسس
    dates = [r["entry_date"] for r in rows]
    assert dates == sorted(dates)                                            # مرتَّب بالتاريخ
    line = rows[0]
    assert abs(line["debit"] - line["quantity"] * line["price"]) < 0.005 and line["credit"] == 0


def test_movement_types_and_texts(env):
    rows = env["service"].run()["rows"]
    by_kind = {r["kind"]: r for r in rows}
    assert by_kind["line"]["type_text"] == "حساب عمال"
    assert by_kind["cash_paid"]["type_text"] == "سداد قيمة فاتورة رقم : 2434"
    assert by_kind["cash_paid"]["item_text"] == "سداد قيمة فاتورة رقم : 2" and by_kind["cash_paid"]["credit"] == 600
    assert by_kind["bank"]["type_text"] == "دفعات عمال" and by_kind["bank"]["item_text"].startswith("دفعات عمال : دفعة")
    assert not any("قبض" in r["item_text"] for r in rows)                    # قبض البنك لا يدخل


def test_line_carries_project_owner_and_unit(env):
    first = env["service"].run()["rows"][0]
    assert (first["project_title"], first["customer_name"], first["unit_name"]) == (
        "عمارة لولوه", "مشاريع بوناصر", "الدور الأول")
    cash_paid = next(r for r in env["service"].run()["rows"] if r["kind"] == "cash_paid")
    assert cash_paid["project_title"] == "بدون مشروع"


@pytest.mark.parametrize("kwargs, rows, debit, credit", [
    ({"worker_id": 20}, 5, 2180, 1400),
    ({"worker_id": 56}, 3, 100, 650),
    ({"worker_id": 57}, 0, 0, 0),
    ({"project_id": 40}, 4, 2180, 1000),                                     # بلا السداد النقدي (بلا مشروع)
    ({"project_id": 37}, 2, 100, 400),
    ({"worker_id": 20, "project_id": 37}, 1, 0, 400),
    ({"date_from": dt.date(2026, 3, 1)}, 3, 30, 450),                        # يكفي «من» وحده
    ({"date_to": dt.date(2026, 2, 10)}, 4, 2250, 600),                       # و«إلى» وحده، ويشمل يومه
    ({"date_from": dt.date(2026, 2, 1), "date_to": dt.date(2026, 2, 28)}, 3, 100, 1600),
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
    ({"worker_id": 20}, [150, 2150, 1150, 1180, 780]),
    ({"worker_id": 56}, [100, -500, -550]),                                   # دُفع للعامل أكثر من مستحقاته
    ({"date_from": dt.date(2026, 3, 1)}, [680, 280, 230]),                    # يبدأ من «رصيد سابق» 650
    ({"worker_id": 57}, []),
])
def test_running_balance_with_filters(env, kwargs, balances):
    data = env["service"].run(ReportFilters(**kwargs))
    assert [r["running_balance"] for r in data["rows"]] == balances
    assert (balances or [0])[-1] == pytest.approx(data["cards"]["closing"])          # الختامي


def test_negative_running_balance_is_red(env, qapp):
    from app.ui.screens.purchase_report_screen import RED

    s = _screen(env)
    s.worker.set_value(56, "قمر هندى")
    s.show_report()
    col = HEADERS.index("الرصيد التراكمي")
    assert s.table.item(0, col).text() == "100.00"
    assert "500.00" in s.table.item(1, col).text() and s.table.item(1, col).text() != "500.00"   # بإشارة سالبة
    assert s.table.item(1, col).foreground().color().name().upper() == RED.upper()


def test_bad_period_is_a_business_error(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 1, 1)))


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(worker_id=20))
    assert len(calls) == 1


def test_lookups(env):
    assert {r["id"] for r in env["service"].lookup("wrk")} == {20, 56, 57}
    assert {r["id"] for r in env["service"].lookup("prj")} == {40, 37}


# ---- الجدول: حدود والتفاف -----------------------------------------------------------------------
def test_table_helper_wraps_long_text(qapp):
    """حدود الأعمدة والتفاف النصّ: الخيارات مفعّلة، والعمود النصّي يتمدّد، وارتفاع الصفّ لا يقلّ عن الأدنى.
    (قياس ارتفاع الالتفاف الفعلي يختلف بين منصّات Qt، فيُفحص بالصور لا هنا.)"""
    from PySide6.QtWidgets import QHeaderView

    from app.ui.common.report_table import MIN_ROW_HEIGHT, fit_rows, style_table

    table = QTableWidget(2, 2)
    style_table(table)
    assert table.showGrid() and table.wordWrap() and "gridline-color" in table.styleSheet()
    assert table.textElideMode() == Qt.ElideNone and table.horizontalHeader().maximumSectionSize() > 0
    table.setItem(0, 0, QTableWidgetItem("تركيب كرانيش وصبغ الواجهات الخارجية والداخلية للعمارة بالكامل شامل المواد"))
    table.setItem(1, 0, QTableWidgetItem("قصير"))
    fit_rows(table, stretch_column=0)
    assert table.horizontalHeader().sectionResizeMode(0) == QHeaderView.Stretch
    assert table.horizontalHeader().sectionResizeMode(1) == QHeaderView.ResizeToContents
    assert all(table.rowHeight(r) >= MIN_ROW_HEIGHT for r in range(2))


# ---- الشاشة -------------------------------------------------------------------------------------
def _open(env):
    from app.ui.screens.worker_statement_screen import WorkerStatementScreen

    return WorkerStatementScreen(env["service"])


def _headers(s):
    return [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]


def test_screen_cards_table_and_totals_row(env, qapp):
    s = _screen(env)
    assert s.card_debit.value.text() == "2,280.00" and s.card_credit.value.text() == "2,050.00"
    assert s.card_balance.value.text() == "230.00" and s.total_label.text() == "230.00"
    assert _headers(s) == HEADERS
    assert s.table.rowCount() == 8 + 1
    assert s.table.showGrid() and s.table.wordWrap()                         # جدول بحدود والتفاف نصّ
    last = s.table.rowCount() - 1
    assert s.table.item(last, 0).text() == "الإجماليات"
    assert s.table.item(last, HEADERS.index("القيمة")).text() == "2,280.00"
    assert s.table.item(last, HEADERS.index("التحصيلات")).text() == "2,050.00"
    assert s.table.item(last, HEADERS.index("الرصيد التراكمي")).text() == "230.00"      # آخر رصيد = المتبقّي
    assert [s.table.item(r, HEADERS.index("الرصيد التراكمي")).text() for r in range(8)] == [
        f"{b:,.2f}" for b in BALANCES]
    assert not hasattr(s, "donut")                                           # بلا رسم بياني
    pay = next(r for r in range(8) if s.table.item(r, 5).text() == "سداد قيمة فاتورة رقم : 2")
    assert s.table.item(pay, HEADERS.index("القيمة")).text() == "" and s.table.item(pay, 7).text() == ""
    assert s.table.item(pay, HEADERS.index("التحصيلات")).text() == "600.00"


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.worker.set_value(20, "نارين البنقالى")
    s.show_report()
    assert s.card_debit.value.text() == "2,180.00" and s.card_credit.value.text() == "1,400.00"
    assert s.card_balance.value.text() == "780.00" and s.table.rowCount() == 5 + 1
    s.project.set_value(37, "فلتين ام العمد")
    s.show_report()
    assert s.card_credit.value.text() == "400.00" and "400.00" in s.card_balance.value.text()   # المتبقّي سالب (دُفع أكثر)
    assert s.card_debit.value.text() == "0.00"
    assert "العامل: نارين البنقالى" in s.filter_text() and "المشروع: فلتين ام العمد" in s.filter_text()
    s.reset_filters()
    assert s.date_from.value() is None and s.date_to.value() is None   # «تفريغ» يفرّغ التاريخ
    assert s.card_debit.value.text() == "2,280.00"
    s.date_from.set_value(dt.date(2026, 5, 1))
    s.date_to.set_value(dt.date(2026, 1, 1))
    assert s.show_report() is False and env["shown"]


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "report.xlsx"
    assert s.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "كشف حساب عامل"
    assert [c.value for c in ws[6]] == HEADERS
    assert ws.max_row == 6 + 8 + 1
    assert sum(ws.cell(r, 9).value or 0 for r in range(7, 15)) == pytest.approx(2280)
    assert sum(ws.cell(r, 10).value or 0 for r in range(7, 15)) == pytest.approx(2050)
    assert ws.cell(15, 9).value == "=SUBTOTAL(109,I7:I14)" and ws.cell(15, 10).value == "=SUBTOTAL(109,J7:J14)"
    assert [ws.cell(r, 11).value for r in range(7, 15)] == BALANCES               # الرصيد التراكمي رقمًا
    assert ws.cell(15, 11).value == 230                                         # آخر رصيد لا مجموع
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7)}
    assert kpi == {"إجمالي حساب العمّال": 2280, "إجمالي التحصيلات": 2050, "المتبقي": 230, "عدد الحركات": 8}


def test_print_document_html_and_pdf(env, qapp):
    from app.ui.common import report_print as rp

    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns] == HEADERS
    assert len(doc.rows) == 8 and doc.total_index == 8 and doc.total_text == "2,280.00"
    assert doc.extra_totals == {9: "2,050.00", 10: "230.00"}
    assert [r[10] for r in doc.rows] == [f"{b:,.2f}" for b in BALANCES]
    assert [c.value for c in doc.cards] == ["0.00", "2,280.00", "2,050.00", "230.00"]          # «رصيد سابق» أوّلًا
    layout = rp.layout_table(doc)
    assert layout.total_page == 0 and len(layout.pages) == 1 and len(layout.row_heights) == 8   # صفّ الإجماليات في الصفحة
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
    s.prefs.set(list(s.prefs.order), {"item_text", "debit", "ref_id"}, {"item_text", "credit"})
    s.fill_table()
    assert _headers(s) == ["البيان", "القيمة", "الرقم المرجعي"]
    assert s.table.rowCount() == 9
    doc = s.print_document()
    assert [c.title for c in doc.columns] == ["البيان", "التحصيلات"]
    assert doc.total_index == 1 and doc.total_text == "2,050.00" and doc.extra_totals == {}
    s.prefs.set(list(s.prefs.order), {"item_text"}, {"item_text"})            # بلا عمودي المبالغ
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
    """شكوى المستخدم من بطء المعاينة والطباعة: ثلاثة آلاف صفّ تُخطَّط وتُكتب PDF في بضع ثوانٍ (كان أكثر من 10 ثوانٍ
    مع جدول HTML)، والتخطيط يُحسب مرّة واحدة للصفحات والرسم معًا."""
    import time

    from app.ui.common import report_print as rp

    doc = _screen(env).print_document()
    doc.rows = [list(doc.rows[i % 8]) for i in range(3000)]
    started = time.perf_counter()
    pages = rp.page_count(doc)
    assert pages > 50 and rp.layout_table(doc) is rp.layout_table(doc)      # مخبَّأ لا يُعاد
    assert s_pdf(env, doc) == pages
    assert time.perf_counter() - started < 12


def s_pdf(env, doc) -> int:
    from app.ui.common import report_print as rp

    return rp.write_pdf(doc, env["tmp"] / "big.pdf")



def _screen(env):
    return _open(env)


def test_report_dates_default_to_empty(env, qapp):
    """تاريخ التقرير افتراضيًّا فارغ (قرار المستخدم 2026-12-07)، فيُعرض الكشف كلّه؛ ويُكتب يدويًّا أو يُختار."""
    s = _open(env)
    assert s.date_from.value() is None and s.date_to.value() is None
    assert s.data["rows"] and s.data["previous_row"] is None

PREV, TOTAL = 650, 230                       # «رصيد سابق» قبل 01/03/2026 والرصيد الكلّي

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


def test_previous_balance_follows_the_other_filters(env):
    """«رصيد سابق» بفلاتر الكشف نفسها: العامل 20 قبل 01/03/2026 = 150 + 2000 − 1000."""
    data = env["service"].run(ReportFilters(worker_id=20, date_from=dt.date(2026, 3, 1)))
    assert data["cards"]["previous"] == 1150
    assert [r["running_balance"] for r in data["rows"]] == [1180, 780]
    assert env["service"].run(ReportFilters(worker_id=57, date_from=dt.date(2026, 3, 1)))["cards"]["previous"] == 0
