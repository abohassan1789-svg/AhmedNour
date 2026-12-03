"""اختبارات شاشة «أصناف المشتريات» وخدمتها (المرحلة 8 — الشاشة 2) على قاعدة اختبار مؤقّتة.

البيانات التجريبية مبنيّة لتختبر **حركة الصنف من بنود فواتير الشراء** (``purchaseData`` حسب ``code_id``):
* الصنف 22: أربعة بنود في ثلاث فواتير من موردَين، ولأربعة «مشاريع» (منها بدون مشروع، ومشروع غير موجود).
* الصنف 23: بند واحد. والصنف 24: بلا بنود (يُحذف).
"""

from __future__ import annotations

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.purchase_item_service import NAME_EXISTS, NAME_REQUIRED, PurchaseItemService, parse_price
from app.services.user_service import UserService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.suppliers (id, company_name) VALUES (25, 'طابوق خط النجوم'), (28, 'قطر للطابوق الأحمر');
INSERT INTO biz.projects (id, project_no, project_name) VALUES (1, 1, 'فلل سعد الباشا'), (2, 2, 'كراج');
INSERT INTO biz.purchase_items (id, item_code, item_name, wholesale_price, serial_no) VALUES
  (22, '22', 'طابوق 20 سم', 0, 1), (23, '23', 'إسمنت', 0, 2), (24, '24', 'حديد', 0, 3);
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type, is_saved)
VALUES (1, 10, '2026-01-05', 28, 'مشتريات', 'أجل', true),
       (2, 11, '2026-02-01', 25, 'مشتريات', 'أجل', true),
       (3, 12, '2026-03-01', 28, 'مشتريات', 'نقدى', true);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, project_id) VALUES
  (1, 22, 100, 1.7, 1), (1, 22, 50, 1.8, 2), (1, 23, 10, 20, 1),
  (2, 22, 200, 1.9, 0),
  (3, 22, 30, 1.75, 36);
-- كما تفعل أداة النقل: الترقيم التلقائي يبدأ بعد أكبر رقم منقول.
SELECT setval(pg_get_serial_sequence('biz.purchase_items', 'id'), (SELECT MAX(id) FROM biz.purchase_items));
SELECT setval(pg_get_serial_sequence('biz.purchase_invoices', 'id'), (SELECT MAX(id) FROM biz.purchase_invoices));
"""
# الصنف 22: الكمية 380 · القيمة 170 + 90 + 380 + 52.5 = 692.5 · المتوسط 692.5 ÷ 380 = 1.82
# كلّ المشتريات 692.5 + 200 = 892.5 ← النسبة 77.6% · آخر سعر 1.75 (الفاتورة 12 بتاريخ 01/03/2026)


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
    yield {"db": temp_db, "shown": shown, "service": PurchaseItemService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.purchase_items_screen import PurchaseItemsScreen

    return PurchaseItemsScreen(PurchaseItemService(env["db"]))


# ---- حركة الصنف ----------------------------------------------------------------
def test_movement_summary(env):
    s = env["service"].movement_summary(22)
    assert (s["quantity"], s["amount"], s["average"]) == (380, 692.5, 1.82)
    assert (s["min_price"], s["max_price"], s["last_price"]) == (1.7, 1.9, 1.75)
    assert s["last_date"].strftime("%d/%m/%Y") == "01/03/2026"
    assert (s["lines_count"], s["invoices_count"], s["suppliers_count"], s["projects_count"]) == (3 + 1, 3, 2, 4)
    assert s["share"] == 77.6
    empty = env["service"].movement_summary(24)
    assert (empty["quantity"], empty["amount"], empty["average"], empty["last_price"]) == (0, 0.0, 0.0, None)
    assert (empty["invoices_count"], empty["suppliers_count"], empty["projects_count"]) == (0, 0, 0)


def test_invoices_suppliers_projects(env):
    service = env["service"]
    invoices = service.item_invoices(22)
    assert [r["invoice_no"] for r in invoices] == [12, 11, 10]                  # الأحدث أوّلًا
    assert (invoices[2]["quantity"], invoices[2]["total"], invoices[2]["price"]) == (150, 260.0, 1.73)
    assert set(invoices[2]["projects"].split("، ")) == {"فلل سعد الباشا", "كراج"}
    assert invoices[0]["projects"] == "مشروع رقم 36 (غير موجود)" and invoices[1]["projects"] == "بدون مشروع"
    assert invoices[0]["supplier_name"] == "قطر للطابوق الأحمر"
    suppliers = service.by_supplier(22)                         # آخرهم شراءً أوّلًا
    assert [(r["supplier_name"], r["lines_count"], r["quantity"], r["price"], r["total"]) for r in suppliers] == [
        ("قطر للطابوق الأحمر", 3, 180, 1.74, 312.5), ("طابوق خط النجوم", 1, 200, 1.9, 380.0)]
    assert suppliers[0]["last_date"].strftime("%d/%m/%Y") == "01/03/2026"
    projects = service.by_project(22)                           # آخرها شراءً أوّلًا (والتساوي: الأكبر قيمة)
    assert [(r["project_name"], r["quantity"], r["total"]) for r in projects] == [
        ("مشروع رقم 36 (غير موجود)", 30, 52.5), ("بدون مشروع", 200, 380.0), ("فلل سعد الباشا", 100, 170.0),
        ("كراج", 50, 90.0)]
    assert len(service.item_lines(22)) == 4 and service.item_lines(22)[0]["invoice_no"] == 10


def test_limits_bring_only_the_latest(env):
    service = env["service"]
    assert [r["invoice_no"] for r in service.item_invoices(22, 2)] == [12, 11]
    assert [r["supplier_name"] for r in service.by_supplier(22, 1)] == ["قطر للطابوق الأحمر"]
    assert [r["project_name"] for r in service.by_project(22, 2)] == ["مشروع رقم 36 (غير موجود)", "بدون مشروع"]


def test_overview_matches_lines_total(env):
    rows = {r["id"]: r for r in env["service"].overview()}
    assert set(rows) == {22, 23, 24}
    assert sum(r["amount"] for r in rows.values()) == 892.5          # = إجمالي كلّ البنود
    assert rows[23]["average"] == 20.0 and rows[24]["lines_count"] == 0


def test_parse_price():
    assert parse_price("") == 0 and parse_price("1,234.50") == 1234.5 and parse_price("٣٫٥") == 3.5
    assert parse_price(" 0.00 ") == 0
    with pytest.raises(BusinessError, match="رقمًا"):
        parse_price("abc")
    with pytest.raises(BusinessError, match="لا يقلّ عن صفر"):
        parse_price("-2")


# ---- الشاشة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "purchase_items" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"pur.purchase_items.print", "pur.purchase_items.export"} <= codes
    assert FIELD_NAMES["item_name"] == "اسم الصنف" and FIELD_NAMES["wholesale_price"] == "سعر الشراء"


def test_screen_opens_on_first_item(env):
    screen = make_screen(env)
    assert screen.current_id == 22 and screen.number.text() == "1" and screen.item_name.text() == "طابوق 20 سم"
    assert screen.price.text() == "0.00" and "1.75" in screen.last_purchase.text()
    assert screen.mode_badge.text() == "عرض" and not screen.item_name.isEnabled()
    assert screen.position_label.text() == "1 من 3"
    assert not screen.first_button.isEnabled() and screen.next_button.isEnabled()
    assert screen.list_box.isHidden()                                 # لا جدول أصناف في الشاشة
    assert not any(b.isHidden() for b in (screen.lookup_button, screen.print_button, screen.export_button))


def test_movement_panel(env):
    screen = make_screen(env)
    assert (screen.quantity_card.value.text(), screen.quantity_card.sub.text()) == ("380", "في 4 بندًا")
    assert (screen.amount_card.value.text(), screen.amount_card.sub.text()) == ("692.50", "77.6% من كلّ المشتريات")
    assert (screen.average_card.value.text(), screen.average_card.sub.text()) == ("1.82", "بين 1.70 و1.90")
    assert (screen.last_card.value.text(), screen.last_card.sub.text()) == ("1.75", "بتاريخ 01/03/2026")
    assert [screen.tabs.tabText(i) for i in range(3)] == [
        "🧾 آخر المشتريات (3)", "🚚 حسب المورد (2)", "🏢 حسب المشروع (4)"]
    assert screen.invoices_table.item(0, 0).text() == "12" and screen.invoices_table.item(2, 3).text() == "150"
    assert screen.suppliers_table.rowCount() == 2 and screen.projects_table.rowCount() == 4
    assert all(b.isHidden() for b in screen.more_buttons.values())         # الكلّ ظاهر (أقلّ من 15 / 5 / 5)
    assert screen.shown_labels["projects"].text() == "يُعرض 4 من 4"


def test_show_more_adds_rows(env, monkeypatch):
    from app.ui.screens.purchase_items_screen import PurchaseItemsScreen

    monkeypatch.setattr(PurchaseItemsScreen, "INITIAL_ROWS", {"invoices": 1, "suppliers": 1, "projects": 1})
    monkeypatch.setattr(PurchaseItemsScreen, "MORE_STEP", 2)
    screen = make_screen(env)
    assert screen.invoices_table.rowCount() == 1 and screen.tabs.tabText(0) == "🧾 آخر المشتريات (3)"
    assert screen.shown_labels["invoices"].text() == "يُعرض 1 من 3"
    assert not screen.more_buttons["invoices"].isHidden()
    assert screen.more_buttons["invoices"].text() == "⬇ عرض المزيد (+2)"
    screen.more_buttons["invoices"].click()
    assert screen.invoices_table.rowCount() == 3 and screen.more_buttons["invoices"].isHidden()
    assert screen.shown_labels["invoices"].text() == "يُعرض 3 من 3"
    screen.more_buttons["projects"].click()
    assert screen.projects_table.rowCount() == 3 and not screen.more_buttons["projects"].isHidden()
    screen.more_buttons["projects"].click()
    assert screen.projects_table.rowCount() == 4 and screen.more_buttons["projects"].isHidden()
    assert screen.suppliers_table.rowCount() == 1 and screen.shown_labels["suppliers"].text() == "يُعرض 1 من 2"
    screen.go_next()                                         # صنف آخر: يرجع إلى العدد الأوّل
    screen.go_prev()
    assert screen.invoices_table.rowCount() == 1 and screen.projects_table.rowCount() == 1
    page = screen.print_html()                               # الطباعة بكلّ الحركة
    assert "فواتير الشراء (3)" in page and "حسب المشروع (4)" in page


def test_toolbar_order(env):
    screen = make_screen(env)
    layout = screen.new_button.parentWidget().layout()
    texts = [layout.itemAt(i).widget().text() for i in range(layout.count()) if layout.itemAt(i).widget()]
    assert texts[:11] == ["جديد", "تعديل", "حفظ", "إلغاء", "حذف", "تحديث", "بحث (F1)", "تصدير إكسل", "طباعة",
                          "📎 المرفقات", "خروج"]          # المرفقات في الصفّ نفسه قبل «خروج» (المرحلة 8-ب)
    assert texts[-1] == "عرض"


def test_navigation_and_item_without_movement(env):
    screen = make_screen(env)
    screen.go_last()
    assert screen.current_id == 24 and screen.position_label.text() == "3 من 3"
    assert not screen.next_button.isEnabled() and not screen.last_button.isEnabled()
    assert screen.quantity_card.sub.text() == "لا مشتريات بعد" and screen.last_card.value.text() == "—"
    assert screen.last_purchase.text() == "" and screen.tabs.tabText(0) == "🧾 آخر المشتريات (0)"
    screen.go_prev()
    assert screen.current_id == 23 and screen.amount_card.value.text() == "200.00"
    screen.go_first()
    assert screen.current_id == 22


def test_invoice_lines_and_movement_dialogs(env, monkeypatch):
    from app.ui.screens import suppliers_screen as mod

    monkeypatch.setattr(mod.TableDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.invoices_table.select_index(2)                     # الفاتورة 10: ثلاثة بنود
    screen.show_invoice_lines()
    lines = screen.lines_dialog.table.rows
    assert [l["item_name"] for l in lines] == ["طابوق 20 سم", "طابوق 20 سم", "إسمنت"]
    assert "460.00" in screen.lines_dialog.footer.text() and "قطر للطابوق الأحمر" in screen.lines_dialog.windowTitle()
    screen.show_movement()
    assert screen.move_dialog.table.rowCount() == 4
    assert screen.move_dialog.table.item(0, 0).text() == "05/01/2026"
    assert "692.50" in screen.move_dialog.footer.text() and "380" in screen.move_dialog.footer.text()


def test_create_validations_serial_code_and_audit(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.number.text() == "4" and screen.price.text() == "0.00"
    assert screen.quantity_card.value.text() == "0"
    screen.save()
    assert screen.mode == "new" and NAME_REQUIRED in env["shown"]
    screen.item_name.setText("  طابوق 20 سم ")
    assert screen.name_warning.text() == "⚠ اسم الصنف موجود من قبل"     # تحقّق فوري
    screen.save()
    assert screen.mode == "new" and NAME_EXISTS in env["shown"]
    screen.item_name.setText("رمل")
    assert screen.name_warning.text() == ""
    screen.price.setText("-1")
    assert "لا يقلّ عن صفر" in screen.price_warning.text()
    screen.save()
    assert screen.mode == "new"
    screen.price.setText("12.5")
    assert screen.price_warning.isHidden()
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    new_id = screen.current_id
    row = env["db"].fetch_one("SELECT * FROM biz.purchase_items WHERE id = %s", [new_id])
    assert new_id == 25 and row["item_name"] == "رمل" and row["wholesale_price"] == 12.5
    assert row["serial_no"] == 4 and row["item_code"] == "25" and row["row_version"] == 1
    assert screen.number.text() == "4" and screen.price.text() == "12.50"
    assert screen.position_label.text() == "4 من 4"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.purchase_items' "
                                "AND entity_id = %s", [str(new_id)])
    assert audit["action"] == "create" and audit["record_label"] == "رمل"


def test_name_required_in_service(env):
    with pytest.raises(BusinessError, match="يجب إدخال اسم الصنف"):
        env["service"].create_item({"item_name": "   "})


def test_cancel_new_returns_to_first(env):
    screen = make_screen(env)
    screen.go_last()
    screen.new_record()
    screen.cancel()
    assert screen.current_id == 22 and screen.mode == "view"


def test_edit_keeps_serial_sets_code_and_concurrency(env):
    env["db"].execute("UPDATE biz.purchase_items SET item_code = 'قديم' WHERE id = 23")
    screen = make_screen(env)
    screen.go_next()
    screen.edit_record()
    screen.price.setText("21")
    env["service"].update_item(23, {"item_name": "إسمنت أسود", "wholesale_price": 0})     # جهاز آخر
    screen.save()
    assert screen.mode == "edit" and screen.price.text() == "21"                         # ما كتبته باقٍ
    assert any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.item_name.text() == "إسمنت أسود"
    screen.edit_record()
    screen.price.setText("21")
    screen.save()
    row = env["db"].fetch_one("SELECT * FROM biz.purchase_items WHERE id = 23")
    assert row["wholesale_price"] == 21 and row["serial_no"] == 2 and row["item_code"] == "23"
    entry = env["db"].fetch_one("SELECT details FROM sec.audit_log WHERE entity = 'biz.purchase_items' "
                                "AND action = 'update' ORDER BY id DESC LIMIT 1")
    assert entry["details"]["changed"] == ["wholesale_price"]


def test_delete_blocked_when_used(env):
    screen = make_screen(env)
    screen.delete()
    assert screen.current_id == 22
    assert any("لا يمكن حذف الصنف «طابوق 20 سم» لأنّه مستخدم في 4 بندًا في 3 فاتورة شراء" in s
               for s in env["shown"])
    with pytest.raises(BusinessError, match="1 بندًا في 1 فاتورة"):
        env["service"].delete_item(23)


def test_delete_free_item_moves_to_neighbour(env):
    screen = make_screen(env)
    screen.go_last()
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.purchase_items WHERE id = 24") == 0
    assert screen.current_id == 23 and screen.position_label.text() == "2 من 2"
    assert env["db"].fetch_value("SELECT action FROM sec.audit_log WHERE entity = 'biz.purchase_items' "
                                 "ORDER BY id DESC LIMIT 1") == "delete"


def test_lookup_dialog_wide_and_searches_every_column(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["رقم الصنف", "اسم الصنف", "سعر الشراء", "آخر سعر شراء"]
        dialog.search.setText("1.75")                        # بآخر سعر شراء
        assert dialog.table.rowCount() == 1 and dialog.table.current_id() == 22
        dialog.search.setText("20.00")                       # بآخر سعر الإسمنت
        assert dialog.table.current_id() == 23
        dialog.search.setText("حديد")                         # بالاسم
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                  # F1
    assert captured and screen.current_id == 24 and screen.position_label.text() == "3 من 3"


def test_export_and_print(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "items.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.cell(1, 2).value == "اسم الصنف" and ws.max_row == 4
    first = {ws.cell(1, c).value: ws.cell(2, c).value for c in range(1, ws.max_column + 1)}
    assert first["اسم الصنف"] == "طابوق 20 سم" and first["إجمالي الكمية المشتراة"] == 380
    assert first["إجمالي قيمة المشتريات"] == 692.5 and first["تاريخ آخر شراء"] == "01/03/2026"
    page = screen.print_html()
    assert "طابوق 20 سم" in page and "692.50" in page and "فلل سعد الباشا" in page and "طابوق خط النجوم" in page


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض الأصناف"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "pur.purchase_items.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 22
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.move_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].create_item({"item_name": "x"})
    with pytest.raises(PermissionDenied):
        env["service"].delete_item(24)
