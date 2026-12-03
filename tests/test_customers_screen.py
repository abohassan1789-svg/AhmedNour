"""اختبارات شاشة «العملاء» وخدمتها (المرحلة 8 — الشاشة 3) على قاعدة اختبار مؤقّتة.

البيانات التجريبية مبنيّة لتختبر **حساب العميل كما في ``UnionCus`` / ``TotalCus`` في الأكسس**:
* تكلفة المشاريع = ``total_amount`` لمشاريع العميل (ولو كانت 0).
* الأعمال الإضافية = ``project_extra_works`` للعميل.
* المدفوعات = حركات البنك للعميل التي ليست مصروفًا (والمصروف لا يدخل)، أيًّا كان مشروعها
  (بدون مشروع، ومشروع غير موجود).
* اسم مكرَّر منقول من الأكسس («حسن إسماعيل» 22 و28)، والعميل 22 مذكور في بند شراء فلا يُحذف.
"""

from __future__ import annotations

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.customer_service import NAME_EXISTS, NAME_REQUIRED, CustomerService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.user_service import UserService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.customers (id, customer_name, id_number, phone) VALUES
  (15, 'مشاريع عبدالله مسند', 'H-15', 0), (16, 'مشاريع بوناصر', NULL, 55123456),
  (22, 'حسن إسماعيل', NULL, 0), (28, 'حسن إسماعيل', NULL, 0), (31, 'جاسم محمد', NULL, 0);
INSERT INTO biz.projects (id, project_no, project_name, total_amount, customer_id, entry_date) VALUES
  (40, 5, 'عمارة لولوه', 0, 16, '2026-01-01'),
  (90, 55, 'كراج سودرشن', 2900000, 16, '2026-02-01'),
  (108, 73, 'كامب الكابتن', 5200000, 16, '2026-03-01'),
  (50, 10, 'مجلس عبدالله', 100000, 15, '2026-01-10');
INSERT INTO biz.project_extra_works (entry_date, customer_id, project_id, amount, description) VALUES
  ('2026-04-01', 16, 108, 1000, 'سور');
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, project_id, customer_id, is_expense, description)
VALUES ('2026-01-21', 'تحويل', 2900000, 90, 16, false, NULL),
       ('2026-03-05', '1000930', 300000, 40, 16, false, 'من شيكات فواز'),
       ('2026-04-10', 'كاش', 5000, 0, 16, false, NULL),
       ('2026-04-20', '77', 7000, 36, 16, false, NULL),
       ('2026-04-21', '88', 999, 108, 16, true, 'مصروف لا يدخل'),
       ('2026-02-02', '12', 50000, 50, 15, false, NULL);
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق الأحمر');
INSERT INTO biz.purchase_items (id, item_name) VALUES (1, 'طابوق');
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type, is_saved)
VALUES (1, 10, '2026-01-05', 28, 'مشتريات', 'أجل', true);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, customer_id) VALUES (1, 1, 1, 5, 22);
-- كما تفعل أداة النقل: الترقيم التلقائي يبدأ بعد أكبر رقم منقول.
SELECT setval(pg_get_serial_sequence('biz.customers', 'id'), (SELECT MAX(id) FROM biz.customers));
"""
# العميل 16: التكلفة 8,100,000 · الإضافي 1,000 · المدفوعات 2,900,000 + 300,000 + 5,000 + 7,000 = 3,212,000
# الرصيد 8,101,000 − 3,212,000 = 4,889,000 · مجموعات المشاريع: 108، 90، 40، 36 (غير موجود)، 0 (بدون مشروع)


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
    yield {"db": temp_db, "shown": shown, "service": CustomerService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.customers_screen import CustomersScreen

    return CustomersScreen(CustomerService(env["db"]))


# ---- الحساب --------------------------------------------------------------------
def test_account_matches_unioncus(env):
    a = env["service"].account_summary(16)
    assert (a["cost"], a["extra"], a["paid"], a["balance"]) == (8100000, 1000, 3212000, 4889000)
    assert (a["projects_count"], a["extra_count"], a["payments_count"], a["groups_count"]) == (3, 1, 4, 5)
    free = env["service"].account_summary(31)
    assert (free["cost"], free["paid"], free["balance"], free["groups_count"]) == (0, 0, 0, 0)


def test_by_project_is_totalcus(env):
    rows = env["service"].by_project(16)
    assert [(r["project_name"], r["cost"], r["extra"], r["paid"], r["balance"]) for r in rows] == [
        ("كامب الكابتن", 5200000, 1000, 0, 5201000), ("كراج سودرشن", 2900000, 0, 2900000, 0),
        ("عمارة لولوه", 0, 0, 300000, -300000), ("مشروع رقم 36 (غير موجود)", 0, 0, 7000, -7000),
        ("بدون مشروع", 0, 0, 5000, -5000)]
    assert sum(r["balance"] for r in rows) == 4889000                   # = رصيد العميل
    assert rows[2]["last_payment"].strftime("%d/%m/%Y") == "05/03/2026" and rows[0]["last_payment"] is None
    assert [r["project_name"] for r in env["service"].by_project(16, 2)] == ["كامب الكابتن", "كراج سودرشن"]


def test_payments_extra_and_statement(env):
    service = env["service"]
    payments = service.payments(16)
    assert [p["amount"] for p in payments] == [7000, 5000, 300000, 2900000]          # الأحدث أوّلًا، دون المصروف
    assert [p["amount"] for p in service.payments(16, 1)] == [7000]
    assert [e["description"] for e in service.extra_works(16)] == ["سور"]
    rows = service.statement(16)
    assert [r["kind"] for r in rows] == ["cost", "payment", "cost", "cost", "payment", "extra", "payment", "payment"]
    assert rows[-1]["balance"] == 4889000
    assert rows[4]["text"] == "مدفوعات مشاريع عن من شيكات فواز — شيك/تحويل: 1000930"
    assert rows[5]["text"] == "أعمال إضافية للمشروع عن :سور" and rows[0]["text"] == "تكلفة المشروع"
    one = service.statement(16, 108)                                     # كشف مشروع واحد
    assert [r["kind"] for r in one] == ["cost", "extra"] and one[-1]["balance"] == 5201000
    breakdown = {r["id"]: r for r in service.account_breakdown(16)}
    assert (breakdown["cost"]["count"], breakdown["cost"]["debit"]) == (3, 8100000)
    assert (breakdown["payment"]["count"], breakdown["payment"]["credit"]) == (4, 3212000)


def test_overview(env):
    rows = {r["id"]: r for r in env["service"].overview()}
    assert set(rows) == {15, 16, 22, 28, 31}
    assert rows[15]["balance"] == 50000 and rows[16]["phone_text"] == "55123456"


# ---- الشاشة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "customers" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"proj.customers.print", "proj.customers.export"} <= codes
    assert FIELD_NAMES["customer_name"] == "اسم العميل"


def test_screen_opens_on_first_customer(env):
    screen = make_screen(env)
    assert screen.current_id == 15 and screen.number.text() == "15"
    assert screen.customer_name.text() == "مشاريع عبدالله مسند" and screen.id_number.text() == "H-15"
    assert screen.phone.text() == "" and screen.position_label.text() == "1 من 5"
    assert screen.mode_badge.text() == "عرض" and not screen.customer_name.isEnabled()
    assert screen.list_box.isHidden()                                 # لا جدول عملاء في الشاشة
    assert not any(b.isHidden() for b in (screen.lookup_button, screen.print_button, screen.export_button))


def test_account_panel(env):
    screen = make_screen(env)
    screen.go_next()
    assert screen.current_id == 16 and screen.phone.text() == "55123456"
    assert (screen.cost_card.value.text(), screen.cost_card.sub.text()) == ("8,100,000.00", "3 مشروع")
    assert (screen.extra_card.value.text(), screen.paid_card.value.text()) == ("1,000.00", "3,212,000.00")
    assert screen.balance_card.value.text() == "4,889,000.00" and screen.paid_card.sub.text() == "4 دفعة"
    assert [screen.tabs.tabText(i) for i in range(4)] == [
        "🏗 مشاريع العميل (5)", "💵 المدفوعات (4)", "➕ الأعمال الإضافية (1)", "⚖ ملخّص الحساب"]
    assert screen.projects_table.item(0, 1).text() == "كامب الكابتن"
    assert screen.projects_table.item(0, 6).text() == "—"                 # لا دفعة بعد
    assert screen.payments_table.rowCount() == 4 and all(b.isHidden() for b in screen.more_buttons.values())
    assert screen.shown_labels["projects"].text() == "يُعرض 5 من 5"
    assert "4,889,000.00" in screen.summary_note.text()


def test_show_more_adds_rows(env, monkeypatch):
    from app.ui.screens.customers_screen import CustomersScreen

    monkeypatch.setattr(CustomersScreen, "INITIAL_ROWS", {"projects": 2, "payments": 1, "extra": 1})
    monkeypatch.setattr(CustomersScreen, "MORE_STEP", 2)
    screen = make_screen(env)
    screen.go_next()
    assert screen.projects_table.rowCount() == 2 and screen.shown_labels["projects"].text() == "يُعرض 2 من 5"
    assert screen.more_buttons["projects"].text() == "⬇ عرض المزيد (+2)"
    screen.more_buttons["projects"].click()
    assert screen.projects_table.rowCount() == 4 and not screen.more_buttons["projects"].isHidden()
    screen.more_buttons["projects"].click()
    assert screen.projects_table.rowCount() == 5 and screen.more_buttons["projects"].isHidden()
    assert screen.payments_table.rowCount() == 1 and screen.tabs.tabText(1) == "💵 المدفوعات (4)"
    screen.go_next()
    screen.go_prev()                                         # عميل آخر ثم العودة: العدد الأوّل
    assert screen.projects_table.rowCount() == 2
    page = screen.print_html()                               # الطباعة بكلّ الحساب
    assert "مشاريع العميل (5)" in page and "المدفوعات (4)" in page and "سور" in page


def test_toolbar_order(env):
    screen = make_screen(env)
    layout = screen.new_button.parentWidget().layout()
    texts = [layout.itemAt(i).widget().text() for i in range(layout.count()) if layout.itemAt(i).widget()]
    assert texts[:11] == ["جديد", "تعديل", "حفظ", "إلغاء", "حذف", "تحديث", "بحث (F1)", "تصدير إكسل", "طباعة",
                          "📎 المرفقات", "خروج"]          # المرفقات في الصفّ نفسه قبل «خروج» (المرحلة 8-ب)
    assert texts[-1] == "عرض"


def test_statement_dialogs(env, monkeypatch):
    from app.ui.screens import suppliers_screen as mod

    monkeypatch.setattr(mod.TableDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.go_next()
    screen.show_statement()
    assert screen.statement_dialog.table.rowCount() == 8
    assert "4,889,000.00" in screen.statement_dialog.footer.text()
    assert screen.statement_dialog.table.item(0, 0).text() == "01/01/2026"
    screen.projects_table.select_index(0)
    screen.show_project_statement()
    assert screen.statement_dialog.table.rowCount() == 2 and "كامب الكابتن" in screen.statement_dialog.windowTitle()
    assert "5,201,000.00" in screen.statement_dialog.footer.text()


def test_create_validations_and_audit(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.cost_card.value.text() == "0.00"
    screen.save()
    assert screen.mode == "new" and NAME_REQUIRED in env["shown"]
    screen.customer_name.setText(" مشاريع بوناصر ")
    assert screen.name_warning.text() == "⚠ اسم العميل موجود من قبل"     # تحقّق فوري
    screen.save()
    assert screen.mode == "new" and NAME_EXISTS in env["shown"]
    screen.customer_name.setText("روافد")
    assert screen.name_warning.text() == ""
    screen.phone.setText("05-551")
    screen.email.setText("bad")
    screen.save()
    assert screen.mode == "new" and any("الإيميل" in s for s in env["shown"])
    screen.email.setText("a@b.qa")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    row = env["db"].fetch_one("SELECT * FROM biz.customers WHERE id = %s", [screen.current_id])
    assert screen.current_id == 32 and row["customer_name"] == "روافد" and row["phone"] == 5551
    assert screen.phone.text() == "5551" and screen.position_label.text() == "6 من 6"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.customers' AND entity_id = '32'")
    assert audit["action"] == "create" and audit["record_label"] == "روافد"


def test_legacy_duplicate_name(env):
    service = env["service"]
    assert not service.name_taken("حسن إسماعيل", 22)                 # اسمه نفسه: لا تنبيه
    service.update_customer(22, {"customer_name": "حسن إسماعيل", "id_number": "X1"})   # يُحفظ دون تغيير الاسم
    assert env["db"].fetch_value("SELECT id_number FROM biz.customers WHERE id = 22") == "X1"
    assert service.name_taken("حسن إسماعيل", 31)
    with pytest.raises(BusinessError, match=NAME_EXISTS):
        service.update_customer(31, {"customer_name": "حسن إسماعيل"})
    with pytest.raises(BusinessError, match=NAME_EXISTS):
        service.create_customer({"customer_name": " حسن إسماعيل "})


def test_edit_concurrency(env):
    screen = make_screen(env)
    screen.go_last()
    assert screen.current_id == 31
    screen.edit_record()
    screen.license_no.setText("L-9")
    env["service"].update_customer(31, {"customer_name": "جاسم محمد علي"})            # جهاز آخر
    screen.save()
    assert screen.mode == "edit" and screen.license_no.text() == "L-9"
    assert any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.customer_name.text() == "جاسم محمد علي"
    screen.edit_record()
    screen.license_no.setText("L-9")
    screen.save()
    entry = env["db"].fetch_one("SELECT details FROM sec.audit_log WHERE entity = 'biz.customers' "
                                "AND action = 'update' ORDER BY id DESC LIMIT 1")
    assert entry["details"]["changed"] == ["license_no"]


def test_delete_blocked_when_used(env):
    screen = make_screen(env)
    screen.go_next()
    screen.delete()
    assert screen.current_id == 16
    assert any("لا يمكن حذف العميل «مشاريع بوناصر» لأنّ له 3 مشروع و1 عمل إضافي و5 حركة بنك" in s
               for s in env["shown"])
    with pytest.raises(BusinessError, match="1 بند شراء"):
        env["service"].delete_customer(22)


def test_delete_free_customer_moves_to_neighbour(env):
    screen = make_screen(env)
    screen.go_last()
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.customers WHERE id = 31") == 0
    assert screen.current_id == 28 and screen.position_label.text() == "4 من 4"
    assert env["db"].fetch_value("SELECT action FROM sec.audit_log WHERE entity = 'biz.customers' "
                                 "ORDER BY id DESC LIMIT 1") == "delete"


def test_lookup_dialog_wide_and_searches_every_column(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["رقم العميل", "اسم العميل", "رقم الهوية", "الهاتف"]
        dialog.search.setText("H-15")                         # برقم الهوية
        assert dialog.table.rowCount() == 1 and dialog.table.current_id() == 15
        dialog.search.setText("55123456")                     # بالهاتف
        assert dialog.table.current_id() == 16
        dialog.search.setText("جاسم")                          # بالاسم
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                  # F1
    assert captured and screen.current_id == 31 and screen.position_label.text() == "5 من 5"


def test_export_and_print(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "customers.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.cell(1, 2).value == "اسم العميل" and ws.max_row == 6
    second = {ws.cell(1, c).value: ws.cell(3, c).value for c in range(1, ws.max_column + 1)}
    assert second["اسم العميل"] == "مشاريع بوناصر" and second["الرصيد"] == 4889000
    assert second["تكلفة المشاريع"] == 8100000 and second["عدد المشاريع"] == 3
    page = screen.print_html()
    assert "مشاريع عبدالله مسند" in page and "مجلس عبدالله" in page and "50,000.00" in page


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض العملاء"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "proj.customers.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 15
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].create_customer({"customer_name": "x"})
    with pytest.raises(PermissionDenied):
        env["service"].delete_customer(31)
