"""إجمالى مشاريع العملاء (المرحلة 9 — التقرير 9، بقالب التقارير بلا رسم بياني) على قاعدة اختبار مؤقّتة:

* الحسابات كالأكسس (TotalCus): لكلّ (عميل، مشروع) التكلفة والإضافي والمدفوعات (حركات البنك غير المصروفة) والرصيد.
* التجميع **بالعميل أو بالمشروع** (طلب المستخدم): عنوان المجموعة ثم سطورها ثم إجماليها، و«م» تسلسل مستمرّ.
* الفلاتر: العميل · المشروع (كلٌّ فارغ = الكلّ).
* الشاشة: الكروت الأربعة، وجدول مجمَّع بحدود والتفاف، وصفّ الإجماليات، والأعمدة، والصلاحيات، وExcel وPDF، والتسجيل.
"""

from __future__ import annotations

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.customers_projects_total_service import CustomersProjectsTotalService, ReportFilters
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
# (عميل، مشروع): (0، 0) مدفوع 70 · (16، 40) 1000/100/400 · (16، 41) 0 · (16، 999) مدفوع 5 · (17، 37) 500/50/200
# التكلفة 1500 · الإضافي 150 · المدفوعات 675 · الرصيد 975 · 5 سطور (المصروف لا يدخل).

CODE = "rep.customers_projects_total"
HEADERS = ["م", "اسم المشروع", "اسم العميل", "تكلفة المشروع", "الأعمال الإضافية", "المدفوعات", "الرصيد"]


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": CustomersProjectsTotalService(temp_db)}
    SESSION.clear()


def _kinds(data):
    return "".join({"group": "G", "item": "i", "total": "T"}[r["kind"]] for r in data["rows"])


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "customers_projects_total" in SCREEN_FACTORIES
    target = next(t for s in reg.SECTIONS if s.id == "rep" for t in s.targets()
                  if t.code == "customers_projects_total")
    assert target.kind == "report" and target.action_codes() == ("view", "preview", "print", "export")


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("cus")


# ---- الحسابات والتجميع --------------------------------------------------------------------------
def test_totals_match_access_total_cus(env):
    data = env["service"].run()
    cards = data["cards"]
    assert (cards["cost"], cards["extra"], cards["paid"], cards["balance"]) == (1500, 150, 675, 975)
    assert (cards["rows"], cards["projects"], cards["customers"]) == (5, 4, 2)
    got = {(r["customer_id"], r["project_id"]): (r["cost"], r["extra"], r["paid"], r["balance"])
           for r in data["items"]}
    assert got == {(0, 0): (0, 0, 70, -70), (16, 40): (1000, 100, 400, 700), (16, 41): (0, 0, 0, 0),
                   (16, 999): (0, 0, 5, -5), (17, 37): (500, 50, 200, 350)}
    assert not any(r["paid"] == 999 for r in data["items"])                  # المصروف (Masrofat = True) لا يدخل


def test_group_by_customer_default(env):
    data = env["service"].run()
    assert _kinds(data) == "GiTGiiiTGiT"
    titles = [r["title"] for r in data["rows"] if r["kind"] == "group"]
    assert titles == ["بدون عميل — 1 مشروع", "مشاريع بوناصر — 3 مشروع", "الشيخه نائله — 1 مشروع"]
    items = [r for r in data["rows"] if r["kind"] == "item"]
    assert [r["serial"] for r in items] == [1, 2, 3, 4, 5]                   # «م» مستمرّ عبر المجموعات
    assert [r["project_name"] for r in items] == ["بدون مشروع", "عمارة لولوه", "مشروع صفري",
                                                   "مشروع رقم 999 (غير موجود)", "فلتين ام العمد"]
    totals = [r for r in data["rows"] if r["kind"] == "total"]
    assert [(r["cost"], r["extra"], r["paid"], r["balance"]) for r in totals] == [
        (0, 0, 70, -70), (1000, 100, 405, 695), (500, 50, 200, 350)]
    assert all(r["title"] == "الإجمالى" for r in totals)


def test_group_by_project(env):
    data = env["service"].run(ReportFilters(group_by="project"))
    assert _kinds(data) == "GiT" * 5
    titles = [r["title"] for r in data["rows"] if r["kind"] == "group"]
    assert titles == ["بدون مشروع — 1 عميل", "فلتين ام العمد — 1 عميل", "عمارة لولوه — 1 عميل",
                      "مشروع صفري — 1 عميل", "مشروع رقم 999 (غير موجود) — 1 عميل"]
    assert data["cards"]["balance"] == 975                                   # السطور نفسها، الأرقام نفسها
    assert [r["serial"] for r in data["rows"] if r["kind"] == "item"] == [1, 2, 3, 4, 5]


def test_bad_group_is_a_business_error(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(group_by="date"))


@pytest.mark.parametrize("kwargs, items, cost, extra, paid", [
    ({"customer_id": 16}, 3, 1000, 100, 405),
    ({"customer_id": 17}, 1, 500, 50, 200),
    ({"customer_id": 18}, 0, 0, 0, 0),
    ({"project_id": 40}, 1, 1000, 100, 400),
    ({"project_id": 999}, 1, 0, 0, 5),
    ({"customer_id": 16, "project_id": 40}, 1, 1000, 100, 400),
    ({"customer_id": 17, "project_id": 40}, 0, 0, 0, 0),
    ({"customer_id": 16, "group_by": "project"}, 3, 1000, 100, 405),
])
def test_filters(env, kwargs, items, cost, extra, paid):
    data = env["service"].run(ReportFilters(**kwargs))
    assert len(data["items"]) == items
    assert (data["cards"]["cost"], data["cards"]["extra"], data["cards"]["paid"]) == (cost, extra, paid)
    assert data["cards"]["balance"] == pytest.approx(cost + extra - paid)
    assert len(data["rows"]) == (items + 2 * len({(r["customer_id"] if kwargs.get("group_by", "customer") ==
                                                  "customer" else r["project_id"]) for r in data["items"]})
                                 if items else 0)                            # بلا سطور = بلا مجموعات


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(customer_id=16, group_by="project"))
    assert len(calls) == 1


def test_lookups(env):
    assert {r["id"] for r in env["service"].lookup("cus")} == {16, 17, 18}
    assert {r["id"] for r in env["service"].lookup("prj")} == {40, 37, 41}
    with pytest.raises(ValueError):
        env["service"].repository.lookup("con")


# ---- الشاشة -------------------------------------------------------------------------------------
def _screen(env):
    from app.ui.screens.customers_projects_total_screen import CustomersProjectsTotalScreen

    return CustomersProjectsTotalScreen(env["service"])


def _headers(s):
    return [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]


def test_screen_cards_table_and_totals_row(env, qapp):
    s = _screen(env)
    assert s.card_cost.value.text() == "1,500.00" and s.card_extra.value.text() == "150.00"
    assert s.card_paid.value.text() == "675.00" and s.card_balance.value.text() == "975.00"
    assert s.total_label.text() == "975.00"
    assert _headers(s) == HEADERS
    assert s.table.rowCount() == 11 + 1                                      # 3 مجموعات: عنوان + سطور + إجمالي
    assert s.table.showGrid() and s.table.wordWrap()                         # جدول بحدود والتفاف نصّ
    assert not hasattr(s, "donut")                                           # بلا رسم بياني
    assert s.group_buttons["customer"].isChecked() and not s.group_buttons["project"].isChecked()
    assert "بدون عميل — 1 مشروع" in s.table.item(0, 0).text() and s.table.columnSpan(0, 0) == 7
    assert s.table.item(2, 0).text() == "الإجمالى" and s.table.columnSpan(2, 0) == 3
    assert [s.table.item(2, c).text() for c in range(3, 7)][2:] == ["70.00", fmt(-70)]
    col = {h: HEADERS.index(h) for h in HEADERS}
    row = [s.table.item(4, c).text() for c in range(7)]
    assert row[col["م"]] == "2" and row[col["اسم المشروع"]] == "عمارة لولوه" and row[col["اسم العميل"]] == "مشاريع بوناصر"
    assert row[col["تكلفة المشروع"]] == "1,000.00" and row[col["الرصيد"]] == "700.00"
    last = s.table.rowCount() - 1
    assert s.table.item(last, 0).text() == "الإجماليات"
    assert [s.table.item(last, c).text() for c in range(3, 7)] == ["1,500.00", "150.00", "675.00", "975.00"]


def fmt(value):
    from app.ui.screens.dashboard_widgets import fmt_money

    return fmt_money(value)


def test_group_choice_switches_the_table(env, qapp):
    s = _screen(env)
    s.group_buttons["project"].click()
    assert s.group_by == "project" and s.group_buttons["project"].isChecked()
    assert s.table.rowCount() == 15 + 1
    assert "بدون مشروع — 1 عميل" in s.table.item(0, 0).text()
    assert s.card_balance.value.text() == "975.00"                           # الأرقام نفسها
    assert "التجميع حسب: المشروع" in s.filter_text()
    s.group_buttons["customer"].click()
    assert s.table.rowCount() == 11 + 1 and "التجميع حسب: العميل" in s.filter_text()


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.customer.set_value(16, "مشاريع بوناصر")
    s.show_report()
    assert s.card_cost.value.text() == "1,000.00" and s.card_paid.value.text() == "405.00"
    assert s.card_balance.value.text() == "695.00" and s.table.rowCount() == 5 + 1       # عنوان + 3 سطور + إجمالي
    s.project.set_value(40, "5 - عمارة لولوه")
    s.show_report()
    assert s.card_paid.value.text() == "400.00" and s.table.rowCount() == 3 + 1
    assert "العميل: مشاريع بوناصر" in s.filter_text() and "المشروع: 5 - عمارة لولوه" in s.filter_text()
    s.group_buttons["project"].click()
    s.reset_filters()
    assert s.group_by == "customer" and s.card_cost.value.text() == "1,500.00"
    assert s.filter_text() == "التجميع حسب: العميل"
    s.customer.set_value(18, "بلا حركات")
    s.show_report()
    assert s.table.rowCount() == 1 and s.card_balance.value.text() == "0.00"


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "report.xlsx"
    assert s.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "إجمالى مشاريع العملاء"
    assert [c.value for c in ws[6]][:7] == HEADERS
    assert ws.max_row == 6 + 5 + 1                                           # السطور فقط (بلا عناوين المجموعات)
    assert [ws.cell(r, 1).value for r in range(7, 12)] == [1, 2, 3, 4, 5]
    assert sum(ws.cell(r, 4).value or 0 for r in range(7, 12)) == pytest.approx(1500)
    assert sum(ws.cell(r, 7).value or 0 for r in range(7, 12)) == pytest.approx(975)
    assert [ws.cell(12, c).value for c in (4, 5, 6, 7)] == [f"=SUBTOTAL(109,{x}7:{x}11)" for x in "DEFG"]
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7)}
    assert kpi == {"إجمالى تكلفة المشاريع": 1500, "إجمالى الأعمال الإضافية": 150, "إجمالى المدفوعات": 675,
                   "إجمالى الرصيد": 975}


def test_print_document_html_and_pdf(env, qapp):
    from app.ui.common import report_print as rp

    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns] == HEADERS
    assert len(doc.rows) == 11 and doc.total_index == 3 and doc.total_text == "1,500.00"
    assert doc.extra_totals == {4: "150.00", 5: "675.00", 6: "975.00"}
    assert doc.row_styles == {0: "group", 2: "subtotal", 3: "group", 7: "subtotal", 8: "group", 10: "subtotal"}
    assert doc.subtotal_span == 3
    assert doc.rows[7][0] == "الإجمالى" and doc.rows[7][3:] == ["1,000.00", "100.00", "405.00", "695.00"]
    assert [c.value for c in doc.cards] == ["1,500.00", "150.00", "675.00", "975.00"]
    layout = rp.layout_table(doc)
    assert layout.total_page == 0 and len(layout.pages) == 1 and len(layout.row_heights) == 11
    pdf = env["tmp"] / "report.pdf"
    assert s.write_pdf(pdf) == 1 and pdf.read_bytes()[:4] == b"%PDF"
    s.group_buttons["project"].click()
    assert len(s.print_document().rows) == 15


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
    s.prefs.set(list(s.prefs.order), {"customer_name", "cost", "balance"}, {"project_name", "paid"})
    s.fill_table()
    assert _headers(s) == ["اسم العميل", "تكلفة المشروع", "الرصيد"]
    assert s.table.rowCount() == 12 and s.table.columnSpan(2, 0) == 1        # الإجمالي يمتدّ على ما قبل أوّل مبلغ
    doc = s.print_document()
    assert [c.title for c in doc.columns] == ["اسم المشروع", "المدفوعات"]
    assert doc.total_index == 1 and doc.total_text == "675.00" and doc.extra_totals == {}
    assert doc.subtotal_span == 1 and doc.rows[2] == ["الإجمالى", "70.00"]
    s.prefs.set(list(s.prefs.order), {"project_name"}, {"project_name"})      # بلا أعمدة المبالغ
    s.fill_table()
    assert s.table.item(s.table.rowCount() - 1, 0).text() == "الإجماليات"
    doc = s.print_document()
    assert doc.total_index is None and len(doc.rows) == 8                    # بلا إجمالي مجموعة: عناوين وسطور فقط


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
    """ثلاثة آلاف صفّ (بينها عناوين وإجماليات مجموعات) تُخطَّط وتُكتب PDF في بضع ثوانٍ، والتخطيط مخبَّأ."""
    import time

    from app.ui.common import report_print as rp

    doc = _screen(env).print_document()
    base, styles = doc.rows, doc.row_styles
    doc.rows = [list(base[i % 11]) for i in range(3000)]
    doc.row_styles = {i: styles[i % 11] for i in range(3000) if i % 11 in styles}
    started = time.perf_counter()
    pages = rp.page_count(doc)
    assert pages > 50 and rp.layout_table(doc) is rp.layout_table(doc)      # مخبَّأ لا يُعاد
    layout = rp.layout_table(doc)
    assert not any(doc.row_styles.get(end - 1) == "group" for _start, end in layout.pages if end > _start)   # لا عنوان وحيد
    assert rp.write_pdf(doc, env["tmp"] / "big.pdf") == pages
    assert time.perf_counter() - started < 12
