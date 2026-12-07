"""اختبارات شاشة «المشاريع» وخدمتها (المرحلة 8 — الشاشة 4) على قاعدة اختبار مؤقّتة.

البيانات التجريبية تختبر **الكروت بحسابات الأكسس**:
* مشاريع العميل = عدد مشاريع عميل المشروع · الوحدات = عددها.
* دفع العميل على المشروع = حركات البنك للمشروع غير المصروفة (والمصروف لا يدخل).
* المشتريات / المقاولون / العمّال = ``total`` لبنود المشروع (بربط داخلي مع الرأس كما في ``unionprog``).
* كشف الحساب = القيمة + الأعمال الإضافية − المدفوعات (``UnionCus`` للمشروع).
والوحدة 7 عليها بند شراء، والوحدة 8 عليها بند مقاول، فلا تُحذفان؛ والمشروع 50 بلا حركات فيُحذف بوحدته.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.project_service import (
    CUSTOMER_REQUIRED,
    NAME_REQUIRED,
    ProjectService,
    months_between,
    parse_number,
    percent_text,
)
from app.services.user_service import UserService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.customers (id, customer_name) VALUES (15, 'مشاريع عبدالله مسند'), (16, 'مشاريع بوناصر');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id, start_date, end_date,
                         duration_months, total_amount, extra_cost_rate, entry_date) VALUES
  (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16, NULL, NULL, 0, 0, 0.1, '2025-09-06'),
  (44, 9, 'بوناصر الخاص', '9 - بوناصر الخاص', 16, '2026-01-15', '2027-07-20', 18, 0, NULL, '2025-09-06'),
  (50, 10, 'مجلس عبدالله', '10 - مجلس عبدالله', 15, NULL, NULL, NULL, 100000, 0, '2026-01-10'),
  (90, 55, 'كراج سودرشن', '55 - كراج سودرشن', 16, NULL, NULL, 0, 2900000, 0.15, '2026-01-21');
INSERT INTO biz.project_units (id, project_id, unit_name, notes) VALUES
  (7, 44, 'بوناصر الخاص', NULL), (8, 44, 'عذبة إبراهيم', 'الدور الأرضي'), (9, 44, 'ناصر', NULL),
  (20, 50, 'وحدة حرّة', NULL);
SELECT setval(pg_get_serial_sequence('biz.project_units', 'id'), 28);
SELECT setval(pg_get_serial_sequence('biz.projects', 'id'), 109);
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق');
INSERT INTO biz.purchase_items (id, item_name) VALUES (1, 'طابوق');
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type, is_saved)
VALUES (1, 10, '2026-01-05', 28, 'مشتريات', 'أجل', true);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, project_id, customer_id, unit_id) VALUES
  (1, 1, 10, 2, 44, 16, 7), (1, 1, 5, 3, 44, 16, 0), (1, 1, 50, 2, 90, 16, 0);
INSERT INTO biz.contractors (id, contractor_name) VALUES (1, 'مقاول');
INSERT INTO biz.contractor_invoices (id, invoice_ref, invoice_date, contractor_id, is_saved, voucher_type_id)
VALUES (1, 'A1', '2026-02-01', 1, true, NULL);
INSERT INTO biz.contractor_invoice_lines (invoice_id, item_name, quantity, price, project_id, customer_id, unit_id)
VALUES (1, 'لياسة', 2, 500, 44, 16, 8), (1, 'بلاط', 1, 300, 44, 16, 0);
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, is_saved) VALUES (1, 'W1', '2026-02-02', true);
INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id, unit_id)
VALUES (1, 'يومية', 3, 100, 44, 16, 0);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, project_id, customer_id, is_expense, description)
VALUES ('2026-03-01', 'تحويل', 100000, 44, 16, false, NULL),
       ('2026-04-01', '836', 5000, 44, 16, false, 'باص'),
       ('2026-04-02', '1', 999, 44, 16, true, 'مصروف لا يدخل'),
       ('2026-02-01', 'تحويل', 2900000, 90, 16, false, NULL);
INSERT INTO biz.project_extra_works (entry_date, customer_id, project_id, amount, description)
VALUES ('2026-03-10', 16, 90, 1000, 'سور');
"""
# المشروع 44: مشاريع العميل 3 · وحدات 3 · الدفع 105,000 (2) · المشتريات 35 (2 بند/1 فاتورة) ·
# المقاولون 1,300 (2/1) · العمّال 300 (1/1). والمشروع 90: الكشف 2,900,000 + 1,000 − 2,900,000 = 1,000.


@pytest.fixture()
def env(qapp, temp_db, monkeypatch, tmp_path):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    temp_db.execute_script(SEED)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    shown: list[str] = []
    monkeypatch.setattr(messages, "ask_save", lambda _p: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, _x: True)
    monkeypatch.setattr(messages, "show_saved", lambda _p: shown.append("saved"))
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "ask_conflict", lambda _p, exc: shown.append(str(exc)) or False)
    yield {"db": temp_db, "shown": shown, "service": ProjectService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.projects_screen import ProjectsScreen

    return ProjectsScreen(ProjectService(env["db"]))


def unit_names(env, project_id):
    return [r["unit_name"] for r in env["db"].fetch_all(
        "SELECT unit_name FROM biz.project_units WHERE project_id = %s ORDER BY id", [project_id])]


# ---- الحسابات ------------------------------------------------------------------
def test_access_helpers():
    assert months_between(dt.date(2026, 1, 15), dt.date(2027, 7, 15)) == 18          # DateDiff("m")
    assert months_between(dt.date(2026, 1, 31), dt.date(2026, 2, 1)) == 1             # الأشهر لا الأيام
    assert months_between(dt.date(2025, 10, 1), dt.date(2026, 10, 30)) == 12
    assert months_between(None, dt.date(2026, 1, 1)) is None
    assert parse_number("10%", "النسبة", percent=True) == 0.1
    assert parse_number("٤,١٠٠,٠٠٠", "القيمة") == 4100000
    assert parse_number("", "القيمة") is None
    with pytest.raises(BusinessError):
        parse_number("150", "النسبة", percent=True)
    with pytest.raises(BusinessError):
        parse_number("-5", "القيمة")
    assert (percent_text(0.1), percent_text(0.125), percent_text(None)) == ("10%", "12.5%", "")


def test_cards_match_access(env):
    c = env["service"].cards(44)
    assert (c["customer_projects"], c["units_count"], c["paid"], c["payments_count"]) == (3, 3, 105000, 2)
    assert (c["purchases"], c["purchase_lines"], c["purchase_invoices"]) == (35, 2, 1)
    assert (c["contractors"], c["contractor_lines"], c["contractor_invoices"]) == (1300, 2, 1)
    assert (c["workers"], c["worker_lines"], c["worker_entries"]) == (300, 1, 1)
    free = env["service"].cards(50)
    assert (free["customer_projects"], free["units_count"], free["paid"], free["purchases"]) == (1, 1, 0, 0)


def test_statement_is_unioncus_for_project(env):
    rows = env["service"].statement(90)
    assert [r["kind"] for r in rows] == ["cost", "payment", "extra"]
    assert [r["balance"] for r in rows] == [2900000, 0, 1000]
    assert rows[0]["text"] == "القيمة الإجمالية للمشروع" and rows[2]["text"] == "أعمال إضافية للمشروع عن :سور"
    assert rows[1]["text"] == "مدفوعات العميل — شيك/تحويل: تحويل"
    assert [r["credit"] for r in env["service"].statement(44)] == [0, 100000, 5000]   # المصروف لا يدخل


# ---- الشاشة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "projects" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"proj.projects.print", "proj.projects.export"} <= codes
    assert FIELD_NAMES["project_no"] == "رقم المشروع" and FIELD_NAMES["unit_name"] == "اسم الوحدة"


def test_screen_opens_on_first_project(env):
    screen = make_screen(env)
    assert screen.current_id == 40 and screen.number.text() == "40" and screen.project_no.text() == "5"
    assert screen.project_name.text() == "عمارة لولوه" and screen.customer.currentText() == "مشاريع بوناصر"
    assert screen.rate.text() == "10%" and screen.duration.text() == "0" and screen.total_amount.text() == "0.00"
    assert screen.position_label.text() == "1 من 4" and screen.start_date.value() is None
    assert not screen.project_name.isEnabled() and not screen.add_unit_button.isEnabled()
    assert screen.list_box.isHidden() and screen.mode_badge.isHidden()
    assert [t for _k, t in screen.units_table.columns] == ["م", "اسم الوحدة", "ملاحظات"]   # ثلاثة أعمدة فقط
    assert screen.units_table.rowCount() == 0


def test_project_with_units_and_cards(env):
    screen = make_screen(env)
    screen.go_next()
    assert screen.current_id == 44 and screen.position_label.text() == "2 من 4"
    assert screen.start_date.value() == dt.date(2026, 1, 15) and screen.duration.text() == "18"
    assert screen.rate.text() == ""                                        # فارغة في الأكسس
    assert [screen.units_table.item(r, 1).text() for r in range(3)] == ["بوناصر الخاص", "عذبة إبراهيم", "ناصر"]
    assert screen.units_table.item(1, 0).text() == "2" and screen.units_table.item(1, 2).text() == "الدور الأرضي"
    assert screen.units_count_label.text() == "3 وحدات"
    assert (screen.customer_projects_card.value.text(), screen.units_card.value.text()) == ("3", "3")
    assert (screen.paid_card.value.text(), screen.paid_card.sub.text()) == ("105,000.00", "2 دفعة")
    assert screen.purchases_card.value.text() == "35.00" and screen.purchases_card.sub.text() == "2 بندًا في 1 فاتورة"
    assert screen.contractors_card.value.text() == "1,300.00" and screen.workers_card.value.text() == "300.00"


def test_toolbar_order(env):
    screen = make_screen(env)
    layout = screen.new_button.parentWidget().layout()
    texts = [layout.itemAt(i).widget().text() for i in range(layout.count()) if layout.itemAt(i).widget()]
    assert texts[:11] == ["🔍", "➕ جديد", "💾 حفظ", "✎ تعديل", "⟳ تحديث", "🗑 حذف", "✕ إلغاء", "🖨 طباعة",
                          "📊 تصدير إكسل", "📎 المرفقات", "⇥ خروج"]   # المرفقات قبل «خروج» (المرحلة 8-ب)
    assert texts[-5:] == ["«  الأول", "‹  السابق", "1 من 4", "التالي  ›", "الأخير  »"]


def test_create_project_with_units(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.project_no.text() == "56"         # أكبر رقم + 1
    assert screen.units_table.rowCount() == 0 and screen.paid_card.value.text() == "0.00"
    screen.save()
    assert screen.mode == "new" and NAME_REQUIRED in env["shown"]
    screen.project_name.setText("فيلا جديدة")
    screen.save()
    assert screen.mode == "new" and CUSTOMER_REQUIRED in env["shown"]
    screen._select_customer(15)
    assert screen.customer_projects_card.value.text() == "1"                # مشاريع العميل المختار
    screen.project_no.setText("9")
    assert screen.number_warning.text() == "⚠ هذا المشروع موجود من قبل"      # تحقّق فوري
    screen.save()
    assert screen.mode == "new" and any("هذا المشروع موجود من قبل" in s for s in env["shown"])
    screen.project_no.setText("56")
    assert screen.number_warning.isHidden()
    screen.start_date.set_value(dt.date(2026, 2, 1))
    screen.end_date.set_value(dt.date(2027, 8, 1))
    assert screen.duration.text() == "18"
    screen.total_amount.setText("2,900,000")
    screen.rate.setText("10%")
    screen.unit_name_input.setText("الدور الأوّل")
    screen.unit_notes_input.setText("شقّتان")
    screen.add_unit()
    screen.unit_name_input.setText("الدور الأوّل")
    screen.add_unit()                                                       # مكرّرة
    assert any("موجودة في المشروع" in s for s in env["shown"]) and len(screen.units) == 1
    screen.new_unit_line()                                                  # سطر فارغ يُكتب فيه
    screen.units_table.item(1, 1).setText("السطح")
    assert screen.units_card.value.text() == "2"
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    row = env["db"].fetch_one("SELECT * FROM biz.projects WHERE id = %s", [screen.current_id])
    assert screen.current_id == 110 and row["project_full_name"] == "56 - فيلا جديدة"
    assert (row["project_no"], row["customer_id"], row["duration_months"]) == (56, 15, 18)
    assert (row["total_amount"], row["extra_cost_rate"], row["tax_amount"]) == (2900000, 0.1, 145000)
    assert row["start_date"].date() == dt.date(2026, 2, 1)
    assert unit_names(env, 110) == ["الدور الأوّل", "السطح"]
    assert screen.position_label.text() == "5 من 5" and screen.units_table.rowCount() == 2
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.projects' AND entity_id = '110'")
    assert audit["action"] == "create" and audit["record_label"] == "56 - فيلا جديدة"
    assert len(audit["details"]["lines"]["biz.project_units"]["after"]) == 2


def test_new_project_defaults(env):
    service = env["service"]
    new_id = service.save_project({"project_no": "57", "project_name": "بسيط", "customer_id": 16}, [])
    row = env["db"].fetch_one("SELECT * FROM biz.projects WHERE id = %s", [new_id])
    assert (row["total_amount"], row["extra_cost_rate"], row["duration_months"], row["tax_rate"]) == (0, 0, 0, 0.05)
    with pytest.raises(BusinessError, match="قبل تاريخ بدايته"):
        service.save_project({"project_no": "58", "project_name": "x", "customer_id": 16,
                              "start_date": dt.date(2026, 5, 1), "end_date": dt.date(2026, 4, 1)}, [])
    with pytest.raises(BusinessError, match="اسم الوحدة مطلوب"):
        service.save_project({"project_no": "58", "project_name": "x", "customer_id": 16}, [{"unit_name": " "}])


def test_new_project_start_date_defaults_to_today(env):
    """«تاريخ البداية» في المشروع الجديد = اليوم، و«تاريخ النهاية» يبقى فارغًا (طلب المستخدم 2026-12-07)."""
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new"
    assert screen.start_date.value() == dt.date.today() and screen.end_date.value() is None


def test_edit_units_rules(env):
    screen = make_screen(env)
    screen.go_next()
    screen.edit_record()
    assert screen.mode == "edit" and screen.add_unit_button.isEnabled()
    screen.units_table.select_index(0)                                      # الوحدة 7 عليها بند شراء
    screen.remove_unit()
    assert any("لا يمكن حذف الوحدة «بوناصر الخاص» لأنّ عليها 1 بند شراء" in s for s in env["shown"])
    assert len(screen.units) == 3
    screen.units_table.select_index(2)                                      # «ناصر» بلا بنود
    screen.remove_unit()
    assert [u["unit_name"] for u in screen.units] == ["بوناصر الخاص", "عذبة إبراهيم"]
    screen.units_table.item(1, 1).setText("عذبة")                            # تعديل في الخلية
    screen.address.setText("الخور")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    assert unit_names(env, 44) == ["بوناصر الخاص", "عذبة"]
    row = env["db"].fetch_one("SELECT * FROM biz.projects WHERE id = 44")
    assert row["address"] == "الخور" and row["duration_months"] == 18 and row["extra_cost_rate"] is None
    entry = env["db"].fetch_one("SELECT details FROM sec.audit_log WHERE entity = 'biz.projects' "
                                "AND action = 'update' ORDER BY id DESC LIMIT 1")
    assert entry["details"]["changed"] == ["address"]
    assert len(entry["details"]["lines"]["biz.project_units"]["before"]) == 3
    with pytest.raises(BusinessError, match="عليها 1 بند مقاول"):           # الخدمة تمنع أيضًا عند الحفظ
        env["service"].save_project({"project_no": "9", "project_name": "بوناصر الخاص", "customer_id": 16},
                                    [{"id": 7, "unit_name": "بوناصر الخاص"}], 44)
    with pytest.raises(BusinessError, match="لا تتبع هذا المشروع"):
        env["service"].save_project({"project_no": "9", "project_name": "بوناصر الخاص", "customer_id": 16},
                                    [{"id": 20, "unit_name": "وحدة حرّة"}], 44)


def test_edit_concurrency(env):
    screen = make_screen(env)
    screen.go_last()
    assert screen.current_id == 90
    screen.edit_record()
    screen.address.setText("الدوحة")
    env["service"].save_project({"project_no": "55", "project_name": "كراج سودرشن 2", "customer_id": 16,
                                 "total_amount": "2900000", "extra_cost_rate": "15"}, [], 90)   # جهاز آخر
    screen.save()
    assert screen.mode == "edit" and screen.address.text() == "الدوحة"
    assert any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.project_name.text() == "كراج سودرشن 2" and screen.rate.text() == "15%"


def test_delete_rules(env):
    screen = make_screen(env)
    screen.go_next()
    screen.delete()
    assert screen.current_id == 44
    assert any("لا يمكن حذف المشروع «بوناصر الخاص» لأنّ له 2 بند شراء و2 بند مقاول و1 بند حساب عمّال و3 حركة بنك"
               in s for s in env["shown"])
    screen.go_next()
    assert screen.current_id == 50
    screen.delete()                                                         # بلا حركات: يُحذف بوحدته
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.projects WHERE id = 50") == 0
    assert unit_names(env, 50) == []
    assert screen.current_id == 90 and screen.position_label.text() == "3 من 3"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.projects' ORDER BY id DESC LIMIT 1")
    assert audit["action"] == "delete" and audit["details"]["lines"]["biz.project_units"]["before"]


def test_statement_dialog(env, monkeypatch):
    from app.ui.screens import suppliers_screen as mod

    monkeypatch.setattr(mod.TableDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.go_last()
    screen.statement_button.click()
    assert screen.statement_dialog.table.rowCount() == 3
    assert screen.statement_dialog.table.item(0, 0).text() == "21/01/2026"
    assert "الرصيد: 1,000.00" in screen.statement_dialog.footer.text()
    assert "55 - كراج سودرشن" in screen.statement_dialog.windowTitle()


def test_lookup_dialog_wide_and_searches(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["رقم المشروع", "اسم المشروع", "العميل", "القيمة الإجمالية"]
        dialog.search.setText("عبدالله مسند")                    # بالعميل
        assert dialog.table.rowCount() == 1 and dialog.table.current_id() == 50
        dialog.search.setText("سودرشن")
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                     # F1
    assert captured and screen.current_id == 90 and screen.position_label.text() == "4 من 4"


def test_export_and_print(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "projects.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.cell(1, 3).value == "اسم المشروع" and ws.max_row == 5
    second = {ws.cell(1, c).value: ws.cell(3, c).value for c in range(1, ws.max_column + 1)}
    assert second["اسم المشروع"] == "بوناصر الخاص" and second["عدد الوحدات"] == 3
    assert second["دفع العميل على المشروع"] == 105000 and second["تكاليف المقاولين"] == 1300
    screen.go_next()
    page = screen.print_html()
    assert "بوناصر الخاص" in page and "عذبة إبراهيم" in page and "105,000.00" in page


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض المشاريع"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "proj.projects.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 40
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].save_project({"project_no": "60", "project_name": "x", "customer_id": 16}, [])
    with pytest.raises(PermissionDenied):
        env["service"].delete_project(50)
