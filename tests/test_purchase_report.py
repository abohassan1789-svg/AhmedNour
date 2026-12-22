"""تقرير المشتريات (المرحلة 9 — التقرير 1، النموذج 5) على قاعدة اختبار مؤقّتة:

* الحسابات كالأكسس: إجمالي السطر = الكمية × السعر، والإجمالي العام = مجموع السطور (المرتجع لا يُطرح).
* الفلاتر: المورد · من/إلى التاريخ (يكفي أحدهما) · المشروع · الصنف · نوع الفاتورة؛ والفارغ = الكلّ.
* الكروت الثلاثة، والتجميع، والرسم الدائري (مجموع شرائحه = الإجمالي).
* الشاشة: العرض، والتجميع والطيّ، والرسم، والصلاحيات، وExcel وPDF، والتسجيل في ``screen_registry``.
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import Qt

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.errors import BusinessError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.purchase_report_service import (
    NO_PROJECT,
    PurchaseReportService,
    ReportFilters,
    group_rows,
    pie_slices,
)
from app.ui.common import messages

SEED = """
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (17, 'الشيخه نائله');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id)
VALUES (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16), (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 17);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES (1, 40, 'الدور الأول');
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق'), (29, 'طابوق خط النجوم'), (30, 'بلا فواتير');
INSERT INTO biz.purchase_items (id, item_name) VALUES (1, 'طابوق 20 سم'), (2, 'رمل حكومة'), (3, 'كربستون');
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type, is_saved)
VALUES (1, 1, '2026-01-20', 28, 'مشتريات', 'أجل', true),
       (2, 2, '2026-02-10', 29, 'مشتريات', 'نقدى', true),
       (3, 3, '2026-03-05', 28, 'مرتجع مشتريات', 'أجل', true);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, project_id, customer_id, unit_id) VALUES
  (1, 1, 100, 1.5, 40, 16, 1), (1, 2, 2, 1000, 40, 16, 0), (1, 3, 10, 15, 37, 17, 0),
  (2, 1, 50, 2, 37, 17, 0), (2, 2, 1, 1000, 0, 0, 0),
  (3, 1, 20, 1.5, 40, 16, 0);
"""
# المشتريات: 150 + 2000 + 150 + 100 + 1000 = 3400 (2 فاتورة) · المرتجع 30 (1) · الكلّ 3430 (3 فواتير، 6 سطور).

CODE = "rep.purchase_report"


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
    yield {"db": temp_db, "shown": shown, "tmp": tmp_path, "service": PurchaseReportService(temp_db)}
    SESSION.clear()


# ---- السجلّ والصلاحيات --------------------------------------------------------------------------
def test_registry_and_permissions(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "purchase_report" in SCREEN_FACTORIES
    target = next(t for s in reg.SECTIONS if s.id == "rep" for t in s.targets() if t.code == "purchase_report")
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
        env["service"].lookup("itm")


# ---- الحسابات والفلاتر --------------------------------------------------------------------------
def test_totals_match_access_formula(env):
    data = env["service"].run()
    rows, cards = data["rows"], data["cards"]
    assert len(rows) == 6
    assert all(abs(r["total"] - r["quantity"] * r["price"]) < 0.005 for r in rows)       # الكمية × السعر
    assert cards["total"] == pytest.approx(sum(r["total"] for r in rows)) == pytest.approx(3430)
    assert (cards["purchases"], cards["purchase_invoices"]) == (3400, 2)
    assert (cards["returns"], cards["return_invoices"]) == (30, 1)
    assert (cards["invoices"], cards["lines"]) == (3, 6)
    assert [r["invoice_date"] for r in rows] == sorted(r["invoice_date"] for r in rows)   # مرتَّب بالتاريخ


def test_rows_carry_project_owner_and_unit_from_the_line(env):
    rows = env["service"].run()["rows"]
    first = rows[0]
    assert (first["project_name"], first["customer_name"], first["unit_name"]) == ("عمارة لولوه", "مشاريع بوناصر",
                                                                                   "الدور الأول")
    no_project = next(r for r in rows if r["project_id"] == 0)
    assert no_project["project_title"] == NO_PROJECT and no_project["customer_name"] is None


@pytest.mark.parametrize("kwargs, lines, total", [
    ({"supplier_id": 28}, 4, 150 + 2000 + 150 + 30),                       # فاتورتا المورد 28 (1 و3)
    ({"supplier_id": 29}, 2, 1100),
    ({"supplier_id": 30}, 0, 0),
    ({"project_id": 40}, 3, 150 + 2000 + 30),
    ({"project_id": 37}, 2, 150 + 100),
    ({"item_id": 1}, 3, 150 + 100 + 30),
    ({"invoice_type": "مشتريات"}, 5, 3400),
    ({"invoice_type": "مرتجع مشتريات"}, 1, 30),
    ({"date_from": dt.date(2026, 2, 1)}, 3, 1100 + 30),                    # يكفي «من» وحده
    ({"date_to": dt.date(2026, 2, 10)}, 5, 3400),                          # و«إلى» وحده، ويشمل يومه
    ({"date_from": dt.date(2026, 1, 25), "date_to": dt.date(2026, 2, 28)}, 2, 1100),
    ({"supplier_id": 28, "project_id": 40, "item_id": 2}, 1, 2000),
])
def test_filters(env, kwargs, lines, total):
    data = env["service"].run(ReportFilters(**kwargs))
    assert len(data["rows"]) == lines
    assert data["cards"]["total"] == pytest.approx(total)


def test_bad_period_is_a_business_error(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 1, 1)))


def test_unknown_invoice_type_is_rejected(env):
    with pytest.raises(BusinessError):
        env["service"].run(ReportFilters(invoice_type="شيء آخر"))


def test_run_is_one_query(env, monkeypatch):
    db, calls = env["db"], []
    original = db.fetch_all
    monkeypatch.setattr(db, "fetch_all", lambda *a, **k: (calls.append(1), original(*a, **k))[1])
    env["service"].run(ReportFilters(supplier_id=28))
    assert len(calls) == 1


def test_lookups(env):
    service = env["service"]
    assert {r["name"] for r in service.lookup("itm")} == {"طابوق 20 سم", "رمل حكومة", "كربستون"}
    assert {r["id"] for r in service.lookup("sup")} == {28, 29, 30}
    assert {r["id"] for r in service.lookup("prj")} == {40, 37}


# ---- التجميع والرسم -----------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["project", "item", "supplier", "invoice"])
def test_groups_partition_the_total(env, key):
    rows = env["service"].run()["rows"]
    groups = group_rows(rows, key)
    assert sum(g["total"] for g in groups) == pytest.approx(3430)
    assert sum(len(g["rows"]) for g in groups) == 6


def test_project_groups_sorted_and_named(env):
    groups = group_rows(env["service"].run()["rows"], "project")
    assert [g["name"] for g in groups] == ["عمارة لولوه", NO_PROJECT, "فلتين ام العمد"]
    assert [g["total"] for g in groups] == [2180, 1000, 250]


def test_pie_slices_sum_to_total_with_others(env):
    rows = env["service"].run()["rows"]
    slices = pie_slices(rows, "item", limit=2)
    assert sum(s["amount"] for s in slices) == pytest.approx(3430)
    assert slices[-1]["title"] == "أخرى" and len(slices) == 3


# ---- الشاشة -------------------------------------------------------------------------------------
def _screen(env):
    from app.ui.screens.purchase_report_screen import PurchaseReportScreen

    return PurchaseReportScreen(env["service"])


def test_screen_shows_cards_table_and_pie(env, qapp):
    s = _screen(env)
    assert s.card_purchases.value.text() == "3,400.00" and s.card_returns.value.text() == "30.00"
    assert s.card_invoices.value.text() == "3"
    assert s.total_label.text() == "3,430.00"
    # التجميع الافتراضي بالمشروع: ثلاث مجموعات (رأس + سطور + إجمالي)
    assert s.table.rowCount() == 3 * 2 + 6
    assert "اسم المشروع" not in [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]
    assert len(s.donut.slices) == 3 and s.legend.rowCount() == 3
    assert s.donut.total == pytest.approx(3430)


def test_screen_grouping_and_collapse(env, qapp):
    s = _screen(env)
    s.set_group(None)
    assert s.table.rowCount() == 6
    assert "اسم المشروع" in [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]
    s.set_group("item")
    assert s.table.rowCount() == 3 * 2 + 6
    s.set_group("invoice")
    headers = [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]
    assert "تاريخ الفاتورة" not in headers and "اسم الصنف" in headers
    s.set_group("project")
    head = next(r for r, g in s.group_rows_map.items())
    s._cell_clicked(head, 0)                                                   # طيّ المجموعة الأولى
    assert s.table.isRowHidden(head + 1) and not s.table.isRowHidden(head)
    s._cell_clicked(head, 0)
    assert not s.table.isRowHidden(head + 1)
    s.toggle_all()
    assert all(s.table.isRowHidden(r) for r in range(s.table.rowCount()) if r not in s.group_rows_map)
    s.toggle_all()
    assert not any(s.table.isRowHidden(r) for r in range(s.table.rowCount()))


def test_screen_filters_refresh(env, qapp):
    s = _screen(env)
    s.supplier.set_value(29, "طابوق خط النجوم")
    s.show_report()
    assert s.card_purchases.value.text() == "1,100.00" and s.card_invoices.value.text() == "1"
    s.reset_filters()
    assert s.card_purchases.value.text() == "3,400.00"
    s.type_buttons["مرتجع مشتريات"].click()
    assert s.card_purchases.value.text() == "0.00" and s.card_returns.value.text() == "30.00"
    assert s.invoice_type == "مرتجع مشتريات"
    s.reset_filters()
    s.item.set_value(2, "رمل حكومة")
    s.date_from.set_value(dt.date(2026, 2, 1))
    s.show_report()
    assert s.card_purchases.value.text() == "1,000.00"
    s.date_from.set_value(dt.date(2026, 5, 1))
    s.date_to.set_value(dt.date(2026, 1, 1))
    assert s.show_report() is False and env["shown"]


def test_screen_pie_switch(env, qapp):
    s = _screen(env)
    s.set_pie("supplier")
    assert {x["title"] for x in s.donut.slices} == {"قطر للطابوق", "طابوق خط النجوم"}
    s.set_pie("item")
    assert len(s.donut.slices) == 3


def test_decimal_quantity_excel(env):
    from openpyxl import load_workbook
    from app.ui.screens.purchase_report_screen import cell_text

    env["db"].execute_script("UPDATE biz.purchase_invoice_lines SET quantity=0.125 WHERE invoice_id=2 AND item_id=1")
    assert cell_text("quantity", 0.125) == "0.125"
    path = env["tmp"] / "fraction.xlsx"
    screen = _screen(env)
    assert any(row[3] == "0.125" and row[5] == "0.25" for row in screen.print_document().rows)
    assert screen.export_to(path)
    ws = load_workbook(path)["التقرير"]
    assert [ws.cell(r, 6).value for r in range(7, 13) if ws.cell(r, 4).value == 0.125] == [0.25]


def test_excel_new_layout(env, qapp):
    from openpyxl import load_workbook

    s = _screen(env)
    path = env["tmp"] / "report.xlsx"
    assert s.export_to(path)
    wb = load_workbook(path)
    assert wb.sheetnames == ["التقرير", "ملخّص بالمشروع", "ملخّص بالصنف", "ملخّص بالمورد"]
    ws = wb["التقرير"]
    assert ws.sheet_view.rightToLeft and ws["A1"].value == "تقرير المشتريات"
    assert ws["A6"].value == "التاريخ" and ws.freeze_panes == "A7" and ws.auto_filter.ref.startswith("A6:")
    headers = [c.value for c in ws[6]]
    assert headers == ["التاريخ", "رقم الفاتورة", "اسم الصنف", "الكمية", "السعر", "الإجمالي", "اسم المشروع",
                       "المالك (العميل)", "الوحدة"]
    assert ws.max_row == 6 + 6 + 1                                      # رأس + 6 سطور + إجمالي
    first = [c.value for c in ws[7]]
    assert isinstance(first[0], dt.date) and isinstance(first[3], int) and isinstance(first[5], (int, float))
    assert ws.cell(7, 6).number_format == "#,##0.00" and ws.cell(7, 1).number_format == "dd/mm/yyyy"
    assert sum(ws.cell(r, 6).value for r in range(7, 13)) == pytest.approx(3430)
    assert ws.cell(13, 6).value == "=SUBTOTAL(109,F7:F12)"                 # يتغيّر مع التصفية
    kpi = {ws.cell(3, c).value: ws.cell(3, c + 1).value for c in (1, 3, 5, 7)}
    assert kpi == {"إجمالي المشتريات": 3400, "إجمالي مرتجع المشتريات": 30, "عدد الفواتير": 3, "عدد السطور": 6}
    summary = wb["ملخّص بالمشروع"]
    assert [c.value for c in summary[3]] == ["المشروع", "عدد الفواتير", "عدد السطور", "الإجمالي", "النسبة"]
    assert sum(summary.cell(r, 4).value for r in range(4, 7)) == pytest.approx(3430)
    assert summary.cell(7, 4).value == "=SUM(D4:D6)"


def test_pdf_and_print_document(env, qapp):
    s = _screen(env)
    doc = s.print_document()
    assert [c.title for c in doc.columns][:3] == ["التاريخ", "رقم الفاتورة", "اسم الصنف"]
    assert len(doc.rows) == 6 and doc.total_text == "3,430.00" and doc.total_index == 5
    assert [c.value for c in doc.cards] == ["3,400.00", "30.00", "3"]
    pdf = env["tmp"] / "report.pdf"
    pages = s.write_pdf(pdf)
    assert pdf.read_bytes()[:4] == b"%PDF" and pages == 1


def test_preview_opens_the_pdf_directly(env, qapp, monkeypatch):
    from app.ui.common import report_print as rp

    opened = []
    monkeypatch.setattr(rp, "open_file", lambda path: opened.append(path) or True)
    monkeypatch.setattr(rp, "preview_dir", lambda: env["tmp"])
    _screen(env).preview()
    assert len(opened) == 1 and opened[0].suffix == ".pdf" and opened[0].parent == env["tmp"]
    assert opened[0].read_bytes()[:4] == b"%PDF"                            # ملفّ PDF فعلي لا نافذة معاينة


def test_pdf_button_asks_where_then_opens_the_file(env, qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from app.ui.common import report_print as rp

    opened = []
    monkeypatch.setattr(rp, "open_file", lambda path: opened.append(path) or True)
    target = env["tmp"] / "تقرير.pdf"
    asked = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (asked.append(a[1:3]) or str(target), "PDF")))
    s = _screen(env)
    s.save_pdf()
    assert asked and asked[0][0] == "حفظ PDF"                               # سأله أين يحفظ
    assert target.read_bytes()[:4] == b"%PDF" and opened == [target]       # حُفظ ثم فُتح
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    s.save_pdf()
    assert opened == [target]                                              # الإلغاء لا يفتح شيئًا


def test_print_paginates_and_repeats_footer(env, qapp):
    from app.ui.common import report_print as rp

    s = _screen(env)
    doc = s.print_document()
    doc.rows = doc.rows * 40                                               # 240 سطرًا ← عدّة صفحات
    pages = rp.page_count(doc)
    assert pages >= 6
    img = rp.render_page_image(doc, pages - 1)
    assert (img.width(), img.height()) == (rp.PAGE_W, rp.PAGE_H)
    assert "ص" in doc.printed_text or "م" in doc.printed_text


# ---- اختيار الأعمدة -------------------------------------------------------------------------------
def test_columns_defaults_and_persistence(env, qapp):
    from app.ui.common.report_columns import ColumnPrefs
    from app.ui.screens.purchase_report_screen import COLUMNS_SPEC

    prefs = ColumnPrefs("purchase_report", "manager", COLUMNS_SPEC)
    assert [c.key for c in prefs.screen_columns()] == ["invoice_date", "invoice_no", "item_name", "quantity", "price",
                                                      "total", "project_title", "customer_name", "unit_name"]
    order = list(prefs.order)
    order[0], order[1] = order[1], order[0]
    prefs.set(order, {"invoice_no", "total", "item_name"}, {"invoice_no", "supplier_name", "total"})
    prefs.save()
    again = ColumnPrefs("purchase_report", "manager", COLUMNS_SPEC)
    assert [c.key for c in again.screen_columns()] == ["invoice_no", "item_name", "total"]
    assert [c.key for c in again.print_columns()] == ["invoice_no", "supplier_name", "total"]
    other = ColumnPrefs("purchase_report", "someone-else", COLUMNS_SPEC)            # لكلّ مستخدم اختياره
    assert len(other.screen_columns()) == 9
    again.reset()
    assert len(ColumnPrefs("purchase_report", "manager", COLUMNS_SPEC).screen_columns()) == 9


def test_screen_columns_follow_the_choice(env, qapp):
    s = _screen(env)
    s.prefs.set(list(s.prefs.order), {"item_name", "total", "invoice_no"}, {"item_name", "total"})
    s.fill_table()
    headers = [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]
    assert headers == ["رقم الفاتورة", "اسم الصنف", "الإجمالي"]
    # الطباعة وExcel بأعمدتها هي لا بأعمدة الشاشة
    assert [c.title for c in s.print_document().columns] == ["اسم الصنف", "الإجمالي"]
    s.prefs.set(list(s.prefs.order), {"item_name", "quantity"}, {"item_name", "quantity"})   # بلا «الإجمالي»
    s.fill_table()
    assert s.table.rowCount() == 3 * 2 + 6                                  # المجموعات تعمل دون عمود الإجمالي
    assert s.print_document().total_index is None


def test_columns_dialog_edits_and_saves(env, qapp, monkeypatch):
    from app.ui.common.report_columns import ColumnsDialog

    s = _screen(env)
    dialog = ColumnsDialog(s.prefs, s.TITLE)
    dialog.table.item(0, 1).setCheckState(Qt.Unchecked)                    # يخفي «التاريخ» من الشاشة
    dialog.table.item(2, 2).setCheckState(Qt.Checked)                      # يضيف «المورد» للطباعة
    dialog.table.setCurrentCell(1, 0)
    dialog.move(-1)                                                        # «رقم الفاتورة» قبل «التاريخ»
    dialog.accept_choice()
    assert [c.key for c in s.prefs.screen_columns()][0] == "invoice_no"
    assert "invoice_date" not in {c.key for c in s.prefs.screen_columns()}
    assert "invoice_type" in {c.key for c in s.prefs.print_columns()}
    assert s.prefs.order[:2] == ["invoice_no", "invoice_date"]
    for column in range(1, 3):                                             # لا يُقبل إلغاء كلّ الأعمدة
        for row in range(dialog.table.rowCount()):
            dialog.table.item(row, column).setCheckState(Qt.Unchecked)
    shown = env["shown"]
    before = len(shown)
    dialog.accept_choice()
    assert len(shown) == before + 1


def test_choose_columns_button_saves_and_applies(env, qapp, monkeypatch):
    from app.ui.common import report_columns

    s = _screen(env)

    def fake_exec(self):
        self.table.item(0, 1).setCheckState(Qt.Unchecked)
        self.accept_choice()
        return 1

    monkeypatch.setattr(report_columns.ColumnsDialog, "exec", fake_exec)
    assert s.choose_columns()
    assert "التاريخ" not in [s.table.horizontalHeaderItem(c).text() for c in range(s.table.columnCount())]
    assert (env["tmp"] / "report_columns.json").exists()
    fresh = _screen(env)                                                   # شاشة جديدة تقرأ الاختيار المحفوظ
    assert "invoice_date" not in {c.key for c in fresh.prefs.screen_columns()}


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
