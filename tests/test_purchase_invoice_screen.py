"""اختبارات شاشة «المشتريات» (فاتورة شراء) وخدمتها (المرحلة 8 — الشاشة 5) على قاعدة اختبار مؤقّتة.

البيانات التجريبية:
* الفواتير المحفوظة 73 (رقم 27) و74 (رقم 28) و80 (رقم 30، نقدى)؛ والفاتورة 81 غير محفوظة فلا تظهر في التنقّل.
* الفاتورة 74: ثلاثة بنود = 3,300.00، وأحدها «اجرة تريلا» على المشروع 41 بوحدة من المشروع 42 (علامة).
* رصيد المورد 31 (HissapRes) = مشتريات 2,000 + 3,300 − بنك 4,000 = 1,300.
* المؤشّرات بتاريخ 04/02/2026 = 3,300 + 500 = 3,800 (فاتورتان)؛ والإجمالي 5,800 (أربع فواتير «مشتريات»).
* آخر سعر شراء: «رمل حكومة» 1,000 · «رمل بلاستر» 500 (آخر بند بالتاريخ) · «طابوق هردى» لم يُشترَ.
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import QItemSelectionModel

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.purchase_invoice_service import (
    LINES_REQUIRED,
    PAYMENT_REQUIRED,
    QUANTITY_POSITIVE,
    QUANTITY_REQUIRED,
    SUPPLIER_REQUIRED,
    PurchaseInvoiceService,
    invoice_summary,
    line_quantity,
)
from app.services.user_service import UserService
from app.ui.common import messages, print_choices
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.customers (id, customer_name) VALUES (15, 'مشاريع عبدالله مسند'), (16, 'مشاريع بوناصر'),
  (17, 'مصاريف الشركة');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id) VALUES
  (77, 42, 'اعمال خاصة بومسند', '42 - اعمال خاصة بومسند', 15),
  (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16),
  (76, 41, 'مصاريف الشركة', '41 - مصاريف الشركة', 17);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES
  (10, 77, 'بيت الغدنانة'), (12, 77, 'حمام السباحه'), (30, 40, 'الدور الأرضي');
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق'), (31, 'شيرخان بكستانى');
INSERT INTO biz.purchase_items (id, serial_no, item_code, item_name) VALUES
  (8, 8, '29', 'رمل بلاستر'), (9, 9, '30', 'رمل حكومة'), (19, 19, '40', 'اجرة تريلا'), (4, 4, '25', 'طابوق هردى');
INSERT INTO biz.purchase_invoices (id, invoice_ref, invoice_no, invoice_date, supplier_id, invoice_type, payment_type,
                                   cheque_no, amount_paid, net_total, is_saved, customer_id) VALUES
  (73, '0', 27, '2026-02-01', 31, 'مشتريات', 'أجل', NULL, 0, 2000, true, 0),
  (74, '0', 28, '2026-02-04', 31, 'مشتريات', 'أجل', NULL, 0, 3300, true, 0),
  (80, '0', 30, '2026-02-04', 28, 'مشتريات', 'نقدى', 'تحويل', 500, 500, true, 0),
  (81, '0', 31, '2026-03-01', 28, 'مشتريات', 'أجل', NULL, 0, 0, false, 0);
SELECT setval(pg_get_serial_sequence('biz.purchase_invoices', 'id'), 100);
INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, project_id, customer_id, unit_id) VALUES
  (73, 9, 2, 1000, 77, 15, 12),
  (74, 9, 1, 1000, 77, 15, 12), (74, 19, 2, 700, 76, 17, 12), (74, 8, 1, 900, 40, 16, 0),
  (80, 8, 1, 500, 40, 16, 0);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, supplier_id, is_expense, description)
VALUES ('2026-02-10', 'تحويل', 4000, 31, true, 'دفعة');
"""


@pytest.fixture()
def env(qapp, temp_db, monkeypatch, tmp_path):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    temp_db.execute_script(SEED)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    shown: list[str] = []
    monkeypatch.setattr(print_choices, "choices_path", lambda: tmp_path / "print_choices.json")
    monkeypatch.setattr(messages, "ask_save", lambda _p: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, _x: True)
    monkeypatch.setattr(messages, "show_saved", lambda _p: shown.append("saved"))
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    monkeypatch.setattr(messages, "ask_conflict", lambda _p, exc: shown.append(str(exc)) or False)
    yield {"db": temp_db, "shown": shown, "service": PurchaseInvoiceService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.purchase_invoice_screen import PurchaseInvoiceScreen

    return PurchaseInvoiceScreen(PurchaseInvoiceService(env["db"]))


def db_lines(env, invoice_id):
    return env["db"].fetch_all("SELECT item_id, quantity, price, total, project_id, customer_id, unit_id "
                               "FROM biz.purchase_invoice_lines WHERE invoice_id = %s ORDER BY id", [invoice_id])


def column(screen, c):
    """نصوص عمود في البنود (دون السطر الأخير ✚ للإدخال المباشر)."""
    return [screen.lines_table.item(r, c).text() for r in range(screen.lines_table.rowCount())
            if not screen.lines_table.rows[r].get("_new")]


# ---- الحسابات ------------------------------------------------------------------
def test_helpers():
    assert line_quantity("٣") == 3 and line_quantity(5) == 5
    for bad, message in (("", QUANTITY_REQUIRED), ("0", QUANTITY_POSITIVE), ("-2", QUANTITY_POSITIVE)):
        with pytest.raises(BusinessError, match=message):
            line_quantity(bad)
    assert line_quantity("50.5") == 50.5 and line_quantity("٠٫١٢٥") == 0.125
    for bad in ("nan", "inf", "-0.25", "1.2.3"):
        with pytest.raises(BusinessError):
            line_quantity(bad)
    s = invoice_summary([{"item_id": 9, "quantity": 21, "price": 1000, "project_id": 77, "customer_id": 15},
                         {"item_id": 9, "quantity": 2, "price": 900, "project_id": 40, "customer_id": 16},
                         {"item_id": 8, "quantity": 1, "price": 50.5, "project_id": 0, "customer_id": 0}])
    assert s == {"total": 22850.5, "lines": 3, "items": 2, "projects": 2, "customers": 2}


def test_service_reads_match_access(env):
    service = env["service"]
    assert [r["invoice_no"] for r in service.list_invoices()] == [27, 28, 30]     # المحفوظة فقط (t1)
    ind = service.indicators(dt.date(2026, 2, 4))
    assert (ind["day_total"], ind["day_count"], ind["all_total"], ind["all_count"]) == (3800, 2, 5800, 4)
    assert (ind["return_day"], ind["return_all"]) == (0, 0)
    account = service.supplier_account(31)
    assert (account["purchases"], account["payments"], account["balance"]) == (5300, 4000, 1300)
    items = {i["item_name"]: i for i in service.items()}
    assert items["رمل حكومة"]["last_price"] == 1000 and items["رمل بلاستر"]["last_price"] == 500
    assert items["طابوق هردى"]["last_price"] is None and items["رمل حكومة"]["times_bought"] == 2
    assert service.next_number() == 32
    rows = service.supplier_statement(31)
    assert [r["balance"] for r in rows] == [2000, 5300, 1300]


# ---- الشاشة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "purchase_invoice" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"pur.purchase_invoice.print", "pur.purchase_invoice.export"} <= codes
    assert FIELD_NAMES["invoice_no"] == "رقم الفاتورة" and FIELD_NAMES["quantity"] == "الكمية"


def test_screen_opens_on_first_invoice(env):
    screen = make_screen(env)
    assert screen.current_id == 73 and screen.invoice_no.text() == "27"
    assert screen.supplier.currentText() == "شيرخان بكستانى" and screen.payment_type.currentText() == "أجل"
    assert screen.position_label.text() == "1 من 3" and screen.list_box.isHidden() and screen.mode_badge.isHidden()
    assert not screen.supplier.isEnabled() and not screen.add_line_button.isEnabled()
    assert not screen.cheque_no.isEnabled() and not screen.amount_paid.isEnabled()
    assert [t for _k, t in screen.lines_table.columns] == ["م", "الصنف", "الكمية", "سعر الشراء", "الإجمالي",
                                                           "اسم المشروع", "اسم العميل (تلقائي)", "الوحدة"]
    assert not hasattr(screen, "new_line_button")                           # لا «سطر جديد» (قرار المستخدم)


def test_invoice_lines_and_cards(env):
    screen = make_screen(env)
    screen.go_next()
    assert screen.current_id == 74 and screen.position_label.text() == "2 من 3"
    assert column(screen, 1) == ["رمل حكومة", "اجرة تريلا", "رمل بلاستر"]
    assert column(screen, 4) == ["1,000.00", "1,400.00", "900.00"]
    assert column(screen, 6) == ["مشاريع عبدالله مسند", "مصاريف الشركة", "مشاريع بوناصر"]
    assert column(screen, 7) == ["حمام السباحه", "⚠ حمام السباحه", "—"]   # وحدة من مشروع آخر
    assert not screen.footer_warning.isHidden() and screen.footer_total.text() == "3,300.00"
    assert screen.footer_counts.text() == "3 بندًا · 3 أصناف · 3 مشاريع"
    assert screen.total_card.value.text() == "3,300.00" and screen.projects_card.value.text() == "3"
    assert screen.balance_card.value.text() == "1,300.00" and "شيرخان" in screen.balance_card.title.text()
    assert screen.day_card.value.text() == "3,800.00" and screen.day_card.sub.text() == "بتاريخ 04/02/2026"
    assert screen.all_card.value.text() == "5,800.00" and screen.all_card.sub.text() == "4 فاتورة"
    assert screen.paid_card.value.text() == "0.00"
    screen.go_next()                                                        # نقدى
    assert screen.paid_card.value.text() == "500.00" and screen.cheque_no.text() == "تحويل"
    assert screen.footer_warning.isHidden()


def test_toolbar_order(env):
    screen = make_screen(env)
    layout = screen.new_button.parentWidget().layout()
    texts = [layout.itemAt(i).widget().text() for i in range(layout.count()) if layout.itemAt(i).widget()]
    assert texts[:11] == ["🔍", "➕ جديد", "💾 حفظ", "✎ تعديل", "⟳ تحديث", "🗑 حذف", "✕ إلغاء", "🖨 طباعة",
                          "📊 تصدير إكسل", "📎 المرفقات", "⇥ خروج"]   # المرفقات قبل «خروج» (المرحلة 8-ب)
    assert texts[-5:] == ["«  الأول", "‹  السابق", "1 من 3", "التالي  ›", "الأخير  »"]


def select_rows(dialog, names):
    model = dialog.table.selectionModel()
    model.clearSelection()
    for r in range(dialog.table.rowCount()):
        if dialog.table.item(r, 2).text() in names:
            model.select(dialog.table.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)


def test_create_invoice_with_header_project_and_multi_add(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.invoice_no.text() == "32"       # أكبر رقم + 1 (ومعه غير المحفوظة)
    assert screen.invoice_date.value() == dt.date.today() and screen.payment_type.currentText() == "أجل"
    assert not screen.lines and screen.lines_table.rowCount() == 1        # السطر ✚ فقط
    assert not screen.amount_paid.isEnabled()
    screen.save()
    assert screen.mode == "new" and SUPPLIER_REQUIRED in env["shown"]
    screen._select(screen.supplier, 31)
    assert screen.balance_card.value.text() == "1,300.00"                  # رصيد المورد المختار
    screen.save()
    assert screen.mode == "new" and LINES_REQUIRED in env["shown"]
    # المشروع والوحدة في الرأس ← الوحدة من وحدات المشروع المختار فقط
    screen._select(screen.project, 77)
    assert [screen.unit.itemText(i) for i in range(screen.unit.count())] == ["— بلا وحدة —", "بيت الغدنانة",
                                                                              "حمام السباحه"]
    screen._select(screen.unit, 12)
    screen._select(screen.item, 9)
    assert screen.price_input.text() == "1,000.00"                         # آخر سعر شراء
    screen.quantity_input.setText("0")
    screen.add_line()
    assert QUANTITY_POSITIVE in env["shown"] and not screen.lines
    screen.quantity_input.setText("21")
    screen.add_line()
    assert column(screen, 6) == ["مشاريع عبدالله مسند"] and column(screen, 7) == ["حمام السباحه"]

    def fake_exec(dialog):                                                  # Ctrl / Shift: عدّة أصناف مرّة واحدة
        assert dialog.width() >= 1100 and dialog.multi
        assert dialog.choose_button.text() == "➕ إضافة المحدَّد (0)"
        select_rows(dialog, {"رمل بلاستر", "اجرة تريلا", "طابوق هردى"})
        assert dialog.choose_button.text() == "➕ إضافة المحدَّد (3)"
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen._select(screen.project, 40)                                      # مشروع آخر للأصناف التالية
    screen.items_shortcut.activated.emit()                                  # F2
    assert column(screen, 1) == ["رمل حكومة", "طابوق هردى", "رمل بلاستر", "اجرة تريلا"]
    assert column(screen, 2) == ["21", "1", "1", "1"]
    assert column(screen, 3) == ["1,000.00", "0.00", "500.00", "700.00"]   # آخر سعر (والذي لم يُشترَ 0)
    assert column(screen, 5)[1:] == ["5 - عمارة لولوه"] * 3 and column(screen, 7)[1:] == ["—"] * 3
    screen.lines_table.item(1, 3).setText("120")                            # تعديل السعر في الجدول
    screen.lines_table.item(2, 2).setText("3")                              # وتعديل الكمية
    assert screen.footer_total.text() == "23,320.00"                       # 21,000 + 120 + 1,500 + 700
    screen.lines_table.select_index(3)
    screen.remove_line()
    assert len(screen.lines) == 3 and screen.total_card.value.text() == "22,620.00"
    screen.payment_type.setCurrentIndex(screen.payment_type.findData("نقدى"))
    assert screen.amount_paid.isEnabled() and screen.amount_paid.text() == "22,620.00"   # يقترح الإجمالي
    screen.cheque_no.setText("836")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    head = env["db"].fetch_one("SELECT * FROM biz.purchase_invoices WHERE id = %s", [screen.current_id])
    assert screen.current_id == 101 and head["invoice_no"] == 32 and head["is_saved"]
    assert (head["net_total"], head["discount_value"], head["amount_paid"], head["cheque_no"]) == (22620, 0, 22620, "836")
    assert (head["project_id"], head["customer_id"], head["invoice_ref"]) == (40, 16, "0")   # TypeShop ← z11
    assert [(l["item_id"], l["quantity"], l["price"], l["total"], l["project_id"], l["customer_id"], l["unit_id"])
            for l in db_lines(env, 101)] == [(9, 21, 1000, 21000, 77, 15, 12), (4, 1, 120, 120, 40, 16, 0),
                                             (8, 3, 500, 1500, 40, 16, 0)]
    assert screen.position_label.text() == "4 من 4"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.purchase_invoices' "
                                "AND entity_id = '101'")
    assert audit["action"] == "create" and audit["record_label"] == "فاتورة رقم 32 — شيرخان بكستانى"
    assert len(audit["details"]["lines"]["biz.purchase_invoice_lines"]["after"]) == 3


def test_edit_invoice_keeps_line_customers(env):
    screen = make_screen(env)
    screen.go_next()
    screen.edit_record()
    assert screen.mode == "edit" and screen.add_line_button.isEnabled()
    screen.invoice_no.setText("27")
    assert screen.number_warning.text() == "⚠ رقم الفاتورة مستخدم في فاتورة أخرى"   # تحقّق فوري
    screen.save()
    assert screen.mode == "edit" and any("رقم الفاتورة 27 مستخدم" in s for s in env["shown"])
    screen.invoice_no.setText("28")
    assert screen.number_warning.isHidden()
    screen.lines_table.select_index(2)
    screen.remove_line()
    screen.lines_table.item(0, 2).setText("4")
    screen.notes.setText("تعديل")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    rows = db_lines(env, 74)
    assert [(l["item_id"], l["quantity"], l["customer_id"], l["unit_id"]) for l in rows] == [(9, 4, 15, 12),
                                                                                         (19, 2, 17, 12)]
    head = env["db"].fetch_one("SELECT * FROM biz.purchase_invoices WHERE id = 74")
    assert head["net_total"] == 5400 and head["notes"] == "تعديل" and head["project_id"] is None
    entry = env["db"].fetch_one("SELECT details FROM sec.audit_log WHERE entity = 'biz.purchase_invoices' "
                                "AND action = 'update' ORDER BY id DESC LIMIT 1")
    assert len(entry["details"]["lines"]["biz.purchase_invoice_lines"]["before"]) == 3


def test_upgrade_purchase_quantity(temp_db, tmp_path):
    for migration in migrator.discover():
        if migration.version <= 12:
            (tmp_path / migration.path.name).write_bytes(migration.path.read_bytes())
    migrator.migrate(temp_db, folder=tmp_path)
    temp_db.execute_script(SEED)
    query = "SELECT id, invoice_id, quantity, price, total, row_version FROM biz.purchase_invoice_lines ORDER BY id"
    before = temp_db.fetch_all(query)
    assert before and [m.version for m in migrator.migrate(temp_db)] == [13, 14, 15]
    assert temp_db.fetch_all(query) == before
    assert migrator.migrate(temp_db) == []


def test_fractional_purchase_round_trip(env):
    from app.services.project_detail_service import ProjectDetailService
    from app.services.purchase_item_service import PurchaseItemService
    from app.services.purchase_report_service import PurchaseReportService
    from app.services.supplier_statement_service import SupplierStatementService

    screen = make_screen(env)
    screen.new_record()
    screen._select(screen.supplier, 31)
    screen._select(screen.project, 77)
    screen._select(screen.item, 4)
    screen.quantity_input.setText("٠٫١٢٥")
    screen.price_input.setText("20")
    screen.add_line()
    assert column(screen, 2) == ["0.125"] and column(screen, 4) == ["2.50"]
    screen.save()
    assert screen.mode == "view" and screen.print_quantity(screen.lines[0]["quantity"]) == "0.125"
    invoice_id = screen.current_id
    db = env["db"]
    assert env["service"].get_invoice(invoice_id)["net_total"] == 2.5
    summary = PurchaseItemService(db).movement_summary(4)
    assert (summary["quantity"], summary["amount"], summary["average"]) == (0.125, 2.5, 20)
    for service, amount in ((PurchaseReportService, "total"), (SupplierStatementService, "debit"),
                            (ProjectDetailService, "expense")):
        rows = service(db).run()["rows"]
        assert [r[amount] for r in rows if r["quantity"] == 0.125] == [2.5]
    screen.edit_record()
    screen.lines[0]["quantity"] = 50.5
    screen.save()
    assert column(screen, 2) == ["50.5"]
    assert db_lines(env, invoice_id)[0]["total"] == 1010
    assert env["service"].get_invoice(invoice_id)["net_total"] == 1010


def test_fractional_totals_round_after_sum(env):
    from app.services.project_detail_service import ProjectDetailService
    from app.services.purchase_report_service import PurchaseReportService
    from app.services.supplier_statement_service import SupplierStatementService

    db = env["db"]
    services = [(PurchaseReportService(db), "total"), (SupplierStatementService(db), "debit"),
                (ProjectDetailService(db), "expense")]
    before = [service.run()["cards"][key] for service, key in services]
    head = {"invoice_no": "40", "invoice_date": dt.date(2026, 5, 1), "supplier_id": 28, "payment_type": "أجل"}
    lines = [{"item_id": item, "quantity": 0.125, "price": 1, "project_id": 77} for item in (9, 4)]
    invoice_id = env["service"].save_invoice(head, lines)
    assert env["service"].get_invoice(invoice_id)["net_total"] == 0.25
    statement = SupplierStatementService(db).run()
    assert statement["rows"][-1]["running_balance"] == statement["cards"]["balance"]
    for (service, key), original in zip(services, before):
        assert service.run()["cards"][key] == original + 0.25


def test_service_rules(env):
    service = env["service"]
    base = {"invoice_no": "40", "invoice_date": dt.date(2026, 5, 1), "supplier_id": 28, "payment_type": "أجل"}
    line = {"item_id": 9, "quantity": 1, "price": 10, "project_id": 77}
    with pytest.raises(BusinessError, match=PAYMENT_REQUIRED):
        service.save_invoice({**base, "payment_type": None}, [line])
    with pytest.raises(BusinessError, match="يجب ادخال تاريخ الفاتوره"):
        service.save_invoice({**base, "invoice_date": None}, [line])
    with pytest.raises(BusinessError, match=QUANTITY_REQUIRED):
        service.save_invoice(base, [{**line, "quantity": None}])
    with pytest.raises(BusinessError, match="بند لا يتبع هذه الفاتورة"):
        service.save_invoice(base, [{**line, "id": 2}], 73)        # البند 2 من الفاتورة 74
    new_id = service.save_invoice({**base, "cheque_no": "x", "amount_paid": "99"}, [line])
    head = env["db"].fetch_one("SELECT * FROM biz.purchase_invoices WHERE id = %s", [new_id])
    assert (head["cheque_no"], head["amount_paid"], head["invoice_type"]) == (None, 0, "مشتريات")  # «أجل»
    assert db_lines(env, new_id)[0]["customer_id"] == 15                    # عميل المشروع (Cuspr)


def test_delete_invoice_with_lines(env):
    screen = make_screen(env)
    screen.go_next()
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.purchase_invoices WHERE id = 74") == 0
    assert db_lines(env, 74) == []                                          # البنود مع الفاتورة
    assert screen.current_id == 80 and screen.position_label.text() == "2 من 2"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.purchase_invoices' "
                                "ORDER BY id DESC LIMIT 1")
    assert audit["action"] == "delete" and len(audit["details"]["lines"]["biz.purchase_invoice_lines"]["before"]) == 3


def test_edit_concurrency(env):
    screen = make_screen(env)
    screen.go_last()
    screen.edit_record()
    screen.notes.setText("من هنا")
    env["service"].save_invoice({"invoice_no": "30", "invoice_date": dt.date(2026, 2, 4), "supplier_id": 28,
                                 "payment_type": "نقدى", "cheque_no": "تحويل", "amount_paid": "600",
                                 "notes": "جهاز آخر"}, [{"item_id": 8, "quantity": 1, "price": 600}], 80)
    screen.save()
    assert screen.mode == "edit" and screen.notes.text() == "من هنا"
    assert any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.notes.text() == "جهاز آخر" and screen.footer_total.text() == "600.00"


def test_lookup_and_statement(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog
    from app.ui.screens import suppliers_screen as mod

    def fake_exec(dialog):
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["رقم الفاتورة", "التاريخ", "المورد", "الإجمالي", "البنود"]
        dialog.search.setText("قطر")
        assert dialog.table.rowCount() == 1
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    monkeypatch.setattr(mod.TableDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                                 # F1
    assert screen.current_id == 80 and screen.position_label.text() == "3 من 3"
    screen.go_first()
    screen.statement_button.click()
    assert screen.statement_dialog.table.rowCount() == 3
    assert "الرصيد: 1,300.00" in screen.statement_dialog.footer.text()


def test_export_and_print(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "purchases.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.cell(1, 2).value == "رقم الفاتورة" and ws.max_row == 4
    second = {ws.cell(1, c).value: ws.cell(3, c).value for c in range(1, ws.max_column + 1)}
    assert second["رقم الفاتورة"] == 28 and second["إجمالي الفاتورة"] == 3300 and second["عدد البنود"] == 3
    screen.go_next()
    page = screen.print_html()
    assert "شيرخان بكستانى" in page and "اجرة تريلا" in page and "3,300.00" in page


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض المشتريات"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "pur.purchase_invoice.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 73
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].save_invoice({"invoice_no": "50", "invoice_date": dt.date(2026, 1, 1), "supplier_id": 28,
                                     "payment_type": "أجل"}, [{"item_id": 9, "quantity": 1, "price": 1}])
    with pytest.raises(PermissionDenied):
        env["service"].delete_invoice(80)
