"""اختبارات شاشة «الموردين» وخدمتها (المرحلة 8 — الشاشة 1) على قاعدة اختبار مؤقّتة.

البيانات التجريبية مبنيّة لتختبر **حساب «كشف حساب مورد» في الأكسس (HissapRes) حرفيًّا**:
* المشتريات = بنود فواتير «مشتريات» نوع دفعها «أجل» أو «نقدى» فقط (لا المرتجع، ولا فاتورة بلا بنود).
* المدفوعات = «تحصيل نقدي» (amount_paid لفواتير نقدى ولو بلا بنود) + حركات البنك المصروفة للمورد.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, ConcurrentEditError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.supplier_service import SupplierService, parse_phone, phone_text
from app.services.user_service import UserService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.suppliers (id, company_name, id_number, phone) VALUES
  (25, 'طابوق خط النجوم', 'A-100', 0), (26, 'شيرخان بكستانى', NULL, 501234567), (28, 'قطر للطابوق الأحمر', NULL, 0);
INSERT INTO biz.purchase_items (id, item_name) VALUES (1, 'طابوق 20'), (2, 'إسمنت');
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, invoice_type, payment_type,
                                   amount_paid, is_saved, cheque_no) VALUES
  (1, 10, '2026-01-05', 28, 'مشتريات', 'أجل', 0, true, NULL),
  (2, 11, '2026-02-01', 28, 'مشتريات', 'نقدى', 300, true, '555'),
  (3, 12, '2026-03-01', 28, 'مرتجع مشتريات', 'أجل', 0, true, NULL),
  (4, 13, '2026-03-10', 28, 'مشتريات', 'نقدى', 50, true, NULL),
  (5, 14, '2026-01-20', 25, 'مشتريات', 'أجل', 0, true, NULL);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price) VALUES
  (1, 1, 10, 100.5), (1, 2, 2, 50),
  (2, 1, 4, 100),
  (3, 1, 1, 999),
  (5, 2, 3, 10);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, supplier_id, is_expense, description) VALUES
  ('2026-01-15', 'تحويل', 700, 28, true, 'دفعة أولى'),
  ('2026-02-15', '9001', 1000, 28, true, NULL),
  ('2026-02-20', 'x', 5000, 28, false, 'ليست مصروفًا'),
  ('2026-02-21', 'y', 4000, 26, true, NULL);
-- كما تفعل أداة النقل: الترقيم التلقائي يبدأ بعد أكبر رقم منقول.
SELECT setval(pg_get_serial_sequence('biz.suppliers', 'id'), (SELECT MAX(id) FROM biz.suppliers));
SELECT setval(pg_get_serial_sequence('biz.purchase_invoices', 'id'), (SELECT MAX(id) FROM biz.purchase_invoices));
SELECT setval(pg_get_serial_sequence('biz.purchase_items', 'id'), (SELECT MAX(id) FROM biz.purchase_items));
"""
# المورد 28: مشتريات = 10×100.5 + 2×50 + 4×100 = 1,505 · مدفوعات = 300 + 50 + 700 + 1000 = 2,050 · الرصيد = -545
P28, C28, B28 = 1505.0, 2050.0, -545.0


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
    yield {"db": temp_db, "shown": shown, "service": SupplierService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.suppliers_screen import SuppliersScreen

    return SuppliersScreen(SupplierService(env["db"]))


# ---- الحساب (مطابق للأكسس) -------------------------------------------------------
def test_account_summary_matches_access_rules(env):
    account = env["service"].account_summary(28)
    assert (account["purchases"], account["payments"], account["balance"]) == (P28, C28, B28)
    assert account["cash_paid"] == 350.0 and account["bank_paid"] == 1700.0
    assert account["invoices_count"] == 4 and account["payments_count"] == 2
    other = env["service"].account_summary(25)
    assert (other["purchases"], other["payments"], other["balance"]) == (30.0, 0.0, 30.0)
    assert env["service"].account_summary(26)["payments"] == 4000.0      # بنك فقط


def test_statement_running_balance_and_breakdown(env):
    rows = env["service"].statement(28)
    assert [r["kind"] for r in rows] == ["credit_invoice", "bank", "cash_invoice", "cash_paid", "bank", "cash_paid"]
    assert rows[-1]["balance"] == B28
    assert sum(r["debit"] for r in rows) == P28 and sum(r["credit"] for r in rows) == C28
    assert "فاتورة رقم 11" in rows[2]["text"] and "شيك/تحويل: 555" in rows[3]["text"]
    assert "دفعة أولى" in rows[1]["text"]
    breakdown = {r["id"]: r for r in env["service"].account_breakdown(28)}
    assert breakdown["credit_invoice"]["debit"] == 1105.0 and breakdown["cash_invoice"]["debit"] == 400.0
    assert breakdown["cash_paid"]["count"] == 2 and breakdown["bank"]["credit"] == 1700.0


def test_overview_has_every_supplier(env):
    rows = {r["id"]: r for r in env["service"].overview()}
    assert set(rows) == {25, 26, 28}
    assert rows[28]["balance"] == B28 and rows[26]["phone_text"] == "501234567" and rows[25]["phone_text"] == ""


def test_phone_helpers():
    assert phone_text(0) == "" and phone_text(None) == "" and phone_text(501234567.0) == "501234567"
    assert parse_phone("") == 0 and parse_phone(" 050-123 4567 ") == 501234567 and parse_phone("٠٥٥١") == 551
    with pytest.raises(BusinessError):
        parse_phone("05x")


# ---- الشاشة -------------------------------------------------------------------
def test_screen_registered_opens_on_first_supplier(env):
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "suppliers" in SCREEN_FACTORIES
    screen = make_screen(env)
    assert screen.current_id == 25 and screen.company_name.text() == "طابوق خط النجوم"
    assert screen.mode_badge.text() == "عرض" and not screen.company_name.isEnabled()
    assert screen.position_label.text() == "1 من 3"
    assert not screen.first_button.isEnabled() and screen.next_button.isEnabled()
    assert screen.list_box.isHidden()                                 # لا جدول بحث في الشاشة (قرار المستخدم)
    assert not any(b.isHidden() for b in (screen.lookup_button, screen.print_button, screen.export_button))


def test_toolbar_order(env):
    screen = make_screen(env)
    layout = screen.new_button.parentWidget().layout()
    texts = [layout.itemAt(i).widget().text() for i in range(layout.count()) if layout.itemAt(i).widget()]
    assert texts[:11] == ["جديد", "تعديل", "حفظ", "إلغاء", "حذف", "تحديث", "بحث (F1)", "تصدير إكسل", "طباعة",
                          "📎 المرفقات", "خروج"]          # المرفقات في الصفّ نفسه قبل «خروج» (المرحلة 8-ب)
    assert texts[-1] == "عرض"


def test_navigation(env):
    screen = make_screen(env)
    screen.go_last()
    assert screen.current_id == 28 and screen.position_label.text() == "3 من 3"
    assert not screen.next_button.isEnabled() and not screen.last_button.isEnabled()
    screen.go_prev()
    assert screen.current_id == 26 and screen.phone.text() == "501234567"
    screen.go_first()
    assert screen.current_id == 25


def test_account_panel_and_tabs(env):
    screen = make_screen(env)
    screen.go_last()
    assert screen.purchases_card.value.text() == "1,505.00"
    assert screen.payments_card.value.text() == "2,050.00"
    assert screen.balance_card.value.text() == "⁦-545.00⁩"
    assert screen.invoices_table.rowCount() == 4 and screen.tabs.tabText(0) == "🧾 فواتير المورد (4)"
    assert screen.invoices_table.item(0, 0).text() == "13"                 # الأحدث أوّلًا
    assert screen.summary_table.rowCount() == 4 and "-545.00" in screen.summary_note.text()


def test_invoice_lines_and_statement_dialogs(env, monkeypatch):
    from app.ui.screens import suppliers_screen as mod

    monkeypatch.setattr(mod.TableDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.go_last()
    screen.invoices_table.select_index(3)
    screen.show_invoice_lines()
    lines = screen.lines_dialog.table.rows
    assert [l["item_name"] for l in lines] == ["طابوق 20", "إسمنت"] and "1,105.00" in screen.lines_dialog.footer.text()
    screen.show_statement()
    assert screen.statement_dialog.table.rowCount() == 6
    assert "الرصيد: ⁦-545.00⁩" in screen.statement_dialog.footer.text()


def test_create_validations_and_audit(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.number.text() == "" and screen.purchases_card.value.text() == "0.00"
    screen.company_name.setText("  قطر للطابوق الأحمر ")
    assert screen.name_warning.text() == "⚠ اسم المورد موجود من قبل"     # تحقّق فوري
    screen.save()
    assert screen.mode == "new" and "اسم المورد موجود من قبل." in env["shown"]
    screen.company_name.setText("مورد جديد")
    assert screen.name_warning.text() == ""
    screen.email.setText("bad-mail")
    screen.save()
    assert screen.mode == "new" and any("صيغة الإيميل" in s for s in env["shown"])
    screen.email.setText("a@b.com")
    screen.phone.setText("0551234567")
    screen.address.setPlainText("الدوحة")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    new_id = screen.current_id
    row = env["db"].fetch_one("SELECT * FROM biz.suppliers WHERE id = %s", [new_id])
    assert row["company_name"] == "مورد جديد" and row["phone"] == 551234567 and row["address"] == "الدوحة"
    assert row["id_number"] is None
    assert screen.position_label.text() == "4 من 4"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.suppliers' AND entity_id = %s",
                                [str(new_id)])
    assert audit["action"] == "create" and audit["record_label"] == "مورد جديد"


def test_name_required(env):
    with pytest.raises(BusinessError, match="اسم المورد مطلوب"):
        env["service"].create_supplier({"company_name": "   "})


def test_cancel_new_returns_to_first(env):
    screen = make_screen(env)
    screen.go_last()
    screen.new_record()
    screen.cancel()
    assert screen.current_id == 25 and screen.mode == "view"


def test_edit_and_concurrent_conflict(env):
    screen = make_screen(env)
    screen.edit_record()
    screen.license_no.setText("L-77")
    env["service"].update_supplier(25, {"company_name": "طابوق خط النجوم", "id_number": "A-101"})  # جهاز آخر
    screen.save()
    assert screen.mode == "edit" and screen.license_no.text() == "L-77"                    # ما كتبته باقٍ
    assert any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    screen.edit_record()
    assert screen.id_number.text() == "A-101"
    screen.license_no.setText("L-77")
    screen.save()
    assert env["db"].fetch_value("SELECT license_no FROM biz.suppliers WHERE id = 25") == "L-77"
    entry = env["db"].fetch_one("SELECT details FROM sec.audit_log WHERE entity = 'biz.suppliers' "
                                "AND action = 'update' ORDER BY id DESC LIMIT 1")
    assert entry["details"]["changed"] == ["license_no"]


def test_delete_blocked_when_referenced(env):
    screen = make_screen(env)
    screen.go_last()
    screen.delete()
    assert screen.current_id == 28
    assert any("لا يمكن حذف المورد «قطر للطابوق الأحمر» لأنّ له 4 فاتورة شراء و3 حركة بنك" in s
               for s in env["shown"])
    with pytest.raises(BusinessError, match="1 فاتورة شراء"):
        env["service"].delete_supplier(25)


def test_delete_free_supplier_moves_to_next(env):
    new_id = env["service"].create_supplier({"company_name": "للحذف"})
    screen = make_screen(env)
    screen.go_last()
    assert screen.current_id == new_id
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.suppliers WHERE id = %s", [new_id]) == 0
    assert screen.current_id == 28 and screen.position_label.text() == "3 من 3"
    assert env["db"].fetch_value("SELECT action FROM sec.audit_log WHERE entity = 'biz.suppliers' "
                                 "ORDER BY id DESC LIMIT 1") == "delete"


def test_lookup_dialog_wide_and_searches_every_column(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["رقم المورد", "اسم المورد", "رقم الهوية", "الهاتف"]
        dialog.search.setText("A-100")                       # برقم الهوية
        assert dialog.table.rowCount() == 1
        dialog.search.setText("5012")                        # بالهاتف
        assert dialog.table.rowCount() == 1 and dialog.table.current_id() == 26
        dialog.search.setText("28")                          # بالرقم
        assert dialog.table.current_id() == 28
        dialog.search.setText("قطر")                          # بالاسم
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                  # F1
    assert captured and screen.current_id == 28 and screen.position_label.text() == "3 من 3"


def test_attachments_in_db_replace_old_tab(env):
    """المرحلة 8-ب: لا تبويب مرفقات ولا مجلّد — زرّ «📎 المرفقات» الموحّد، والملف داخل القاعدة."""
    pdf = env["tmp"] / "عقد.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    screen = make_screen(env)
    screen.go_last()
    assert screen.tabs.count() == 2 and not hasattr(screen, "attachments_table")
    dialog = screen.make_attachments_dialog()
    assert dialog.add_paths([str(pdf), str(pdf)]) == ["عقد.pdf", "نسخة_1_عقد.pdf"]
    assert screen.attach_button.text() == "📎 المرفقات 2"
    assert env["db"].fetch_value("SELECT image_path FROM biz.suppliers WHERE id = 28") is None   # لا مسار


def test_export_and_print(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "s.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.cell(1, 2).value == "اسم المورد" and ws.max_row == 4
    last = [c.value for c in ws[4]]
    assert last[0] == "28" and last[-1] == B28
    screen.go_last()
    page = screen.print_html()
    assert "قطر للطابوق الأحمر" in page and "1,505.00" in page and "⁦-545.00⁩" in page


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض الموردين"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "pur.suppliers.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 25
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.attach_button.isEnabled()                 # العرض يكفي لفتح المرفقات (الإضافة بـ«إرفاق»)
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].create_supplier({"company_name": "x"})
    with pytest.raises(PermissionDenied):
        env["service"].delete_supplier(25)
