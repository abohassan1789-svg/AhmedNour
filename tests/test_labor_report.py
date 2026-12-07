"""تقرير حساب العمالة اليومية (المرحلة 9 — التقرير 3، بقالب المشتريات) على قاعدة اختبار مؤقّتة — كاختبارات تقرير العقود:

الحسابات كالأكسس (الكمية × السعر، والمدفوع مرّة لكلّ حركة)، والفلاتر، والكروت، والتجميع، والرسم، والشاشة، وExcel وPDF
(بجدول وحدود)، واختيار الأعمدة، والصلاحيات، والتسجيل؛ والحركات التي بلا عامل تظهر (ربط يساري كـ ``EmpHead``).
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import Qt

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.labor_report_service import (
    NO_PROJECT,
    LaborReportService,
    ReportFilters,
    group_rows,
    pie_slices,
)
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.date_helpers import clear_dates, dates_are_today

SEED = """
INSERT INTO biz.voucher_types (id, type_name) VALUES (1, 'صرف'), (2, 'قبض');
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (17, 'الشيخه نائله');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id)
VALUES (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16), (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 17);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES (1, 40, 'الدور الأول');
INSERT INTO biz.workers (id, worker_name) VALUES (20, 'فاير سيفتى'), (56, 'قمر هندى'), (57, 'بلا عقود');
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, invoice_type, payment_type,
                                        cheque_no, amount_paid, net_total, is_saved)
VALUES (1, '0', '2026-01-20', 20, 'حساب عمال', 'أجل', NULL, 0, 2300, true),
       (2, '0', '2026-02-10', 56, 'حساب عمال', 'نقدى', '2434', 600, 1100, true),
       (3, '0', '2026-03-05', 20, 'حساب عمال', 'أجل', NULL, 0, 30, true);
INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id, unit_id)
VALUES (1, 'صبغ السور', 100, 1.5, 40, 16, 1), (1, 'جبس بورد', 2, 1000, 40, 16, 0),
       (1, 'تمديد كهرباء', 10, 15, 37, 17, 0),
       (2, 'صبغ السور', 50, 2, 37, 17, 0), (2, 'جبس بورد', 0.5, 2000, 0, 0, 0),
       (3, 'صبغ السور', 20, 1.5, 40, 16, 0);
"""
# الكلّ 3430 (3 حركات، 6 سطور) · المدفوع نقدًا 600 (حركة نقدية واحدة).

CODE = "rep.daily_labor_report"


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": LaborReportService(temp_db)}
    SESSION.clear()


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "daily_labor_report" in SCREEN_FACTORIES
    target = next(t for s in reg.SECTIONS if s.id == "rep" for t in s.targets() if t.code == "daily_labor_report")
    assert target.kind == "report" and target.name_ar == "تقرير حساب العمالة اليومية"
    assert target.action_codes() == ("view", "preview", "print", "export")
    codes = {r["permission_code"] for r in env["db"].fetch_all(
        "SELECT permission_code FROM sec.permissions WHERE module_code = 'rep'")}
    assert {f"{CODE}.{a}" for a in ("view", "preview", "print", "export")} <= codes


def test_view_permission_is_required(env):
    SESSION.clear()
    SESSION.start({"id": 2, "username": "limited", "is_admin": False}, set())
    with pytest.raises(PermissionDenied):
        env["service"].run()
    with pytest.raises(PermissionDenied):
        env["service"].lookup("wrk")


# ---- الحسابات والفلاتر --------------------------------------------------------------------------
def test_totals_match_access_formula(env):
    data = env["service"].run()
    rows, cards = data["rows"], data["cards"]
    assert len(rows) == 6
    assert all(abs(r["total"] - r["quantity"] * r["price"]) < 0.005 for r in rows)       # الكمية × السعر
    assert cards["total"] == pytest.approx(sum(r["total"] for r in rows)) == pytest.approx(3430)
    assert cards["paid"] == 600 and cards["cash_invoices"] == 1                          # مرّة لكلّ حركة لا لكلّ بند
    assert (cards["invoices"], cards["lines"]) == (3, 6)
    assert [r["invoice_date"] for r in rows] == sorted(r["invoice_date"] for r in rows)   # مرتَّب بالتاريخ


def test_rows_carry_project_owner_and_unit_from_the_line(env):
    rows = env["service"].run()["rows"]
    first = rows[0]
    assert (first["project_name"], first["customer_name"], first["unit_name"]) == ("عمارة لولوه", "مشاريع بوناصر",
                                                                                   "الدور الأول")
    assert first["worker_name"] == "فاير سيفتى" and first["invoice_no"] == 1
    no_project = next(r for r in rows if r["project_id"] == 0)
    assert no_project["project_title"] == NO_PROJECT and no_project["customer_name"] is None


@pytest.mark.parametrize("kwargs, lines, total", [
    ({"worker_id": 20}, 4, 150 + 2000 + 150 + 30),
    ({"worker_id": 56}, 2, 1100),
    ({"worker_id": 57}, 0, 0),
    ({"project_id": 40}, 3, 150 + 2000 + 30),
    ({"project_id": 37}, 2, 150 + 100),
    ({"item_text": "صبغ"}, 3, 150 + 100 + 30),
    ({"item_text": "  جبس "}, 2, 3000),                                      # بحث «يحتوي»، ويُقصّ الفراغ
    ({"item_text": "%"}, 0, 0),                                              # رمز البدل نصّ عادي
    ({"payment_type": "نقدى"}, 2, 1100),
    ({"payment_type": "أجل"}, 4, 2330),
    ({"date_from": dt.date(2026, 2, 1)}, 3, 1100 + 30),                      # يكفي «من» وحده
    ({"date_to": dt.date(2026, 2, 10)}, 5, 3400),                            # و«إلى» وحده، ويشمل يومه
    ({"date_from": dt.date(2026, 1, 25), "date_to": dt.date(2026, 2, 28)}, 2, 1100),
    ({"worker_id": 20, "project_id": 40, "item_text": "جبس"}, 1, 2000),
])
def test_filters(env, kwargs, lines, total):
    data = env["service"].run(ReportFilters(**kwargs))
    assert len(data["rows"]) == lines
    assert data["cards"]["total"] == pytest.approx(total)


def test_entry_without_worker_still_shows(env):
    """ربط العامل يساري (كـ EmpHead): حركة بلا عامل تظهر باسم فارغ ولا تختفي."""
    db = env["db"]
    db.execute("INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, invoice_type, "
               "payment_type, amount_paid, net_total, is_saved) VALUES (9, '0', '2026-04-01', NULL, 'حساب عمال', "
               "'أجل', 0, 200, true)")
    db.execute("INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id, "
               "unit_id) VALUES (9, 'يوميات', 2, 100, 40, 16, 0)")
    data = env["service"].run()
    assert data["cards"]["total"] == pytest.approx(3630) and data["cards"]["invoices"] == 4
    row = next(r for r in data["rows"] if r["invoice_id"] == 9)
    assert row["worker_name"] is None and row["worker_id"] is None
    assert "—" in {g["name"] for g in group_rows(data["rows"], "worker")}


def test_paid_filter_cards(env):
    cards = env["service"].run(ReportFilters(payment_type="أجل"))["cards"]
    assert cards["paid"] == 0 and cards["cash_invoices"] == 0 and cards["invoices"] == 2


def test_bad_inputs_are_business_errors(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 1, 1)))
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(payment_type="شيء آخر"))


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(worker_id=20))
    assert len(calls) == 1


def test_lookups(env):
    service = env["service"]
    assert {r["id"] for r in service.lookup("wrk")} == {20, 56, 57}
    assert {r["id"] for r in service.lookup("prj")} == {40, 37}


# ---- التجميع والرسم -----------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["project", "worker", "item", "invoice"])
def test_groups_partition_the_total(env, key):
    rows = env["service"].run()["rows"]
    groups = group_rows(rows, key)
    assert sum(g["total"] for g in groups) == pytest.approx(3430)
    assert sum(len(g["rows"]) for g in groups) == 6


def test_project_and_item_groups(env):
    rows = env["service"].run()["rows"]
    groups = group_rows(rows, "project")
    assert [g["name"] for g in groups] == ["عمارة لولوه", NO_PROJECT, "فلتين ام العمد"]
    assert [g["total"] for g in groups] == [2180, 1000, 250]
    assert [(g["name"], g["total"]) for g in group_rows(rows, "item")] == [
        ("جبس بورد", 2000 + 1000), ("صبغ السور", 280), ("تمديد كهرباء", 150)]
    assert [(g["name"], g["invoices"]) for g in group_rows(rows, "worker")] == [("فاير سيفتى", 2), ("قمر هندى", 1)]


def test_pie_slices_sum_to_total_with_others(env):
    rows = env["service"].run()["rows"]
    slices = pie_slices(rows, "item", limit=2)
    assert sum(s["amount"] for s in slices) == pytest.approx(3430)
    assert slices[-1]["title"] == "أخرى" and len(slices) == 3


# ---- الشاشة -------------------------------------------------------------------------------------
def _open(env):
    from app.ui.screens.labor_report_screen import LaborReportScreen

    return LaborReportScreen(env["service"])


def _headers(s):
    return [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]


def test_screen_shows_cards_table_and_pie(env, qapp):
    s = _screen(env)
    assert s.card_total.value.text() == "3,430.00" and s.card_paid.value.text() == "600.00"
    assert s.card_invoices.value.text() == "3"
    assert s.total_label.text() == "3,430.00"
    assert s.table.rowCount() == 3 * 2 + 6                           # التجميع الافتراضي بالمشروع: رأس + سطور + إجمالي
    assert "اسم المشروع" not in _headers(s)
    assert len(s.donut.slices) == 3 and s.legend.rowCount() == 3
    assert s.donut.total == pytest.approx(3430)


def test_decimal_quantity_is_shown_without_trailing_zeros(env, qapp):
    s = _screen(env)
    s.set_group(None)
    col = _headers(s).index("الكمية")
    shown = {s.table.item(r, col).text() for r in range(s.table.rowCount())}
    assert "0.5" in shown and "100" in shown


def test_screen_grouping_and_collapse(env, qapp):
    s = _screen(env)
    s.set_group(None)
    assert s.table.rowCount() == 6 and "اسم المشروع" in _headers(s)
    s.set_group("worker")
    assert s.table.rowCount() == 2 * 2 + 6 and "العامل" not in _headers(s)
    s.set_group("item")
    assert s.table.rowCount() == 3 * 2 + 6 and "وصف البند" not in _headers(s)
    s.set_group("invoice")
    headers = _headers(s)
    assert "التاريخ" not in headers and "وصف البند" in headers
    s.set_group("project")
    head = next(r for r, g in s.group_rows_map.items())
    s._cell_clicked(head, 0)
    assert s.table.isRowHidden(head + 1) and not s.table.isRowHidden(head)
    s._cell_clicked(head, 0)
    assert not s.table.isRowHidden(head + 1)
    s.toggle_all()
    assert all(s.table.isRowHidden(r) for r in range(s.table.rowCount()) if r not in s.group_rows_map)
    s.toggle_all()
    assert not any(s.table.isRowHidden(r) for r in range(s.table.rowCount()))


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.worker.set_value(56, "قمر هندى")
    s.show_report()
    assert s.card_total.value.text() == "1,100.00" and s.card_paid.value.text() == "600.00"
    assert s.card_invoices.value.text() == "1"
    s.reset_filters()
    assert dates_are_today(s)                       # «تفريغ» يُعيد اليوم
    clear_dates(s)
    assert s.card_total.value.text() == "3,430.00"
    s.type_buttons["أجل"].click()
    assert s.card_total.value.text() == "2,330.00" and s.card_paid.value.text() == "0.00"
    assert s.payment_type == "أجل"
    s.reset_filters()
    assert dates_are_today(s)                       # «تفريغ» يُعيد اليوم
    clear_dates(s)
    assert s.payment_type is None and s.type_buttons[None].isChecked()
    s.item.setText("جبس")
    s.date_from.set_value(dt.date(2026, 2, 1))
    s.show_report()
    assert s.card_total.value.text() == "1,000.00"
    assert "وصف البند: جبس" in s.filter_text()
    s.reset_filters()
    assert dates_are_today(s)                       # «تفريغ» يُعيد اليوم
    clear_dates(s)
    assert s.item.text() == "" and s.card_total.value.text() == "3,430.00"
    s.date_from.set_value(dt.date(2026, 5, 1))
    s.date_to.set_value(dt.date(2026, 1, 1))
    assert s.show_report() is False and env["shown"]


def test_screen_pie_switch(env, qapp):
    s = _screen(env)
    s.set_pie("worker")
    assert {x["title"] for x in s.donut.slices} == {"فاير سيفتى", "قمر هندى"}
    s.set_pie("item")
    assert len(s.donut.slices) == 3


def test_excel_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "report.xlsx"
    assert s.export_to(path)
    wb = load_workbook(path)
    assert wb.sheetnames == ["التقرير", "ملخّص بالمشروع", "ملخّص بالعامل", "ملخّص بالبند"]
    ws = wb["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "تقرير حساب العمالة اليومية"
    headers = [c.value for c in ws[6]]
    assert headers == ["التاريخ", "رقم الفاتورة", "العامل", "وصف البند", "الكمية", "السعر", "الإجمالي",
                       "اسم المشروع", "المالك (العميل)", "الوحدة"]
    assert ws.max_row == 6 + 6 + 1
    assert sum(ws.cell(r, 7).value for r in range(7, 13)) == pytest.approx(3430)
    assert ws.cell(13, 7).value == "=SUBTOTAL(109,G7:G12)"
    assert {ws.cell(r, 5).value for r in range(7, 13)} >= {0.5, 100}              # الكمية العشرية تبقى عشرية
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7)}
    assert kpi == {"إجمالي العمالة": 3430, "إجمالي المدفوع نقدًا": 600, "عدد الحركات": 3, "عدد السطور": 6}
    summary = wb["ملخّص بالبند"]
    assert [c.value for c in summary[3]][:1] == ["البند"]
    assert sum(summary.cell(r, 4).value for r in range(4, 7)) == pytest.approx(3430)


def test_pdf_and_print_document(env, qapp):
    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns][:4] == ["التاريخ", "رقم الفاتورة", "العامل", "وصف البند"]
    assert len(doc.rows) == 6 and doc.total_text == "3,430.00" and doc.total_index == 6
    assert [c.value for c in doc.cards] == ["3,430.00", "600.00", "3"]
    pdf = env["tmp"] / "report.pdf"
    assert s.write_pdf(pdf) == 1 and pdf.read_bytes()[:4] == b"%PDF"


def test_print_table_has_grid_and_wraps_long_text(env, qapp):
    """طلب المستخدم: الطباعة بجدول بحدود بين الأعمدة، والنصّ الطويل يلتفّ داخل خليّته (لا يُقصّ ولا يوسّع الصفحة)."""
    from PySide6.QtGui import QColor

    from app.ui.common import report_print as rp

    s = _screen(env)
    base = rp.layout_table(s.print_document())
    doc = s.print_document()
    desc = [c.title for c in doc.columns].index("وصف البند")
    doc.rows[0][desc] = "تركيب كرانيش وصبغ الواجهات الخارجية والداخلية للعمارة بالكامل شامل المواد والعمالة والمعدات " * 14   # طويل بما يكفي حتى تحت منصّة الاختبار (offscreen) ذات القياسات الصغيرة
    widths = rp.column_widths(doc)
    assert len(widths) == len(doc.columns) and sum(widths) == pytest.approx(rp.PAGE_W - 2 * rp.MARGIN_X)
    assert widths[desc] == max(widths)                                      # العمود النصّي الطويل أعرض الأعمدة
    layout = rp.layout_table(doc)
    assert layout.row_heights[0] > base.row_heights[0] * 1.5                # الصفّ الطويل التفّ على عدّة سطور
    assert layout.row_heights[1] == pytest.approx(base.row_heights[1])      # وغيره بارتفاعه
    image = rp.render_page_image(doc, 0)
    grid = QColor(rp.GRID).rgb()
    assert sum(1 for x in range(0, image.width(), 3) for y in range(image.height()) if image.pixel(x, y) == grid) > 300


def test_preview_opens_the_pdf_directly(env, qapp, monkeypatch):
    from app.ui.common import report_print as rp

    opened = []
    monkeypatch.setattr(rp, "open_file", lambda path: opened.append(path) or True)
    monkeypatch.setattr(rp, "preview_dir", lambda: env["tmp"])
    _screen(env).preview()
    assert len(opened) == 1 and opened[0].suffix == ".pdf" and opened[0].read_bytes()[:4] == b"%PDF"


def test_pdf_button_asks_where_then_opens_the_file(env, qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from app.ui.common import report_print as rp

    opened = []
    monkeypatch.setattr(rp, "open_file", lambda path: opened.append(path) or True)
    target = env["tmp"] / "عقود.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(target), "PDF")))
    s = _screen(env)
    s.save_pdf()
    assert target.read_bytes()[:4] == b"%PDF" and opened == [target]
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    s.save_pdf()
    assert opened == [target]


# ---- اختيار الأعمدة -------------------------------------------------------------------------------
def test_columns_defaults_and_choice(env, qapp):
    from app.ui.common.report_columns import ColumnPrefs
    from app.ui.screens.labor_report_screen import COLUMNS_SPEC

    prefs = ColumnPrefs("daily_labor_report", "manager", COLUMNS_SPEC)
    assert [c.key for c in prefs.screen_columns()] == [
        "invoice_date", "invoice_no", "worker_name", "item_name", "quantity", "price", "total",
        "project_title", "customer_name", "unit_name"]
    assert {"payment_type", "cheque_no", "amount_paid"}.isdisjoint(c.key for c in prefs.print_columns())
    prefs.set(list(prefs.order), {"invoice_no", "total"}, {"invoice_no", "amount_paid", "total"})
    prefs.save()
    again = ColumnPrefs("daily_labor_report", "manager", COLUMNS_SPEC)
    assert [c.key for c in again.print_columns()] == ["invoice_no", "total", "amount_paid"] or \
        {c.key for c in again.print_columns()} == {"invoice_no", "amount_paid", "total"}
    assert len(ColumnPrefs("daily_labor_report", "someone-else", COLUMNS_SPEC).screen_columns()) == 10


def test_screen_columns_follow_the_choice(env, qapp):
    s = _screen(env)
    s.prefs.set(list(s.prefs.order), {"item_name", "total", "invoice_no"}, {"item_name", "total"})
    s.fill_table()
    assert _headers(s) == ["رقم الفاتورة", "وصف البند", "الإجمالي"]
    assert [c.title for c in s.print_document().columns] == ["وصف البند", "الإجمالي"]
    s.prefs.set(list(s.prefs.order), {"item_name", "quantity"}, {"item_name", "quantity"})
    s.fill_table()
    assert s.table.rowCount() == 3 * 2 + 6 and s.print_document().total_index is None


def test_choose_columns_button_saves_and_applies(env, qapp, monkeypatch):
    from app.ui.common import report_columns

    s = _screen(env)

    def fake_exec(self):
        self.table.item(0, 1).setCheckState(Qt.Unchecked)
        self.accept_choice()
        return 1

    monkeypatch.setattr(report_columns.ColumnsDialog, "exec", fake_exec)
    assert s.choose_columns()
    assert "التاريخ" not in _headers(s) and (env["tmp"] / "report_columns.json").exists()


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



def _screen(env):
    """الشاشة بكلّ الحركات: «من/إلى تاريخ» فارغان (الافتراضي اليوم)."""
    return clear_dates(_open(env))


def test_dates_default_to_today(env, qapp):
    """«من/إلى تاريخ» افتراضيًّا اليوم (طلب المستخدم 2026-12-07)، وبيانات الاختبار قبل اليوم فلا حركات."""
    s = _open(env)
    assert dates_are_today(s)
    assert s.data["rows"] == []
