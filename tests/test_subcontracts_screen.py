"""اختبارات شاشة «عقود مقاولي الباطن» وخدمتها (المرحلة 8 — الشاشة 8) على قاعدة اختبار مؤقّتة.

البيانات التجريبية:
* الفواتير 650 و653 (المقاول 56 «قمر هندى»، أجل) و660 (المقاول 20، نقدى بشيك 2434 ودفعة 500 من 600)
  و941 (غير محفوظة، وإجماليها المحفوظ 0 ≠ بنودها 200) — كلّها في التنقّل (``Q_saalesHead`` بلا شرط ``t1``).
* الفاتورة 653: بندان = 3,300.00 («صبغ السور» 650 × 5 على المشروع 41، و«تركيب كرانيش» 0.5 × 100 على المشروع 77
  بوحدة من المشروع 76 ← علامة).
* حساب المقاول 56 (HissapAgent) = 1,000 + 3,300 − بنك 2,000 = 2,300؛ والمقاول 20 = 200 + 600 − 500 = 300.
* عقود 09/05/2026 = 3,300 + 600 = 3,900 (فاتورتان)؛ وكلّ العقود 5,100 (أربع فواتير).
* آخر سعر لبنود المقاول 56: «صبغ السور» 5 (الأحدث) · «تركيب كرانيش» 100 · «جبس بورد» 50.
"""

from __future__ import annotations

import datetime as dt
import re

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
from app.services.subcontract_service import (
    CONTRACTOR_MISSING,
    CONTRACTOR_REQUIRED,
    DATE_REQUIRED,
    ITEM_REQUIRED,
    LINES_REQUIRED,
    PAYMENT_REQUIRED,
    QUANTITY_POSITIVE,
    QUANTITY_REQUIRED,
    SubcontractService,
    indicators,
    invoice_summary,
    line_item,
    line_quantity,
)
from app.services.user_service import UserService
from app.ui.common import messages, print_choices
from tests.date_helpers import clear_dates, dates_are_today
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.voucher_types (id, type_name) VALUES (1, 'صرف'), (2, 'قبض');
INSERT INTO biz.customers (id, customer_name) VALUES (15, 'مشاريع عبدالله مسند'), (16, 'مشاريع بوناصر'),
  (17, 'مصاريف الشركة');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, customer_id) VALUES
  (77, 42, 'اعمال خاصة بومسند', '42 - اعمال خاصة بومسند', 15),
  (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 16),
  (41, 6, 'مجلس سعد مسند', '6 - مجلس سعد مسند', 16),
  (76, 41, 'مصاريف الشركة', '41 - مصاريف الشركة', 17);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES
  (13, 76, 'المشاريع القديمة'), (10, 77, 'بيت الغدنانة'), (12, 77, 'حمام السباحه');
INSERT INTO biz.contractors (id, contractor_name) VALUES (20, 'فاير سيفتى'), (56, 'قمر هندى');
INSERT INTO biz.contractor_invoices (id, invoice_ref, invoice_date, contractor_id, invoice_type, payment_type,
                                     cheque_no, amount_paid, net_total, is_saved) VALUES
  (650, '0', '2026-05-01', 56, 'حساب مقاول', 'أجل', NULL, 0, 1000, true),
  (653, '0', '2026-05-09', 56, 'حساب مقاول', 'أجل', NULL, 0, 3300, true),
  (660, '0', '2026-05-09', 20, 'حساب مقاول', 'نقدى', '2434', 500, 600, true),
  (941, '0', '2026-06-01', 20, 'حساب مقاول', 'أجل', NULL, 0, 0, false);
SELECT setval(pg_get_serial_sequence('biz.contractor_invoices', 'id'), 1000);
INSERT INTO biz.contractor_invoice_lines (invoice_id, item_name, quantity, price, project_id, customer_id, unit_id)
VALUES
  (650, 'صبغ السور', 200, 4, 40, 16, 0), (650, 'جبس بورد', 4, 50, 40, 16, NULL),
  (653, 'صبغ السور', 650, 5, 41, 16, 0), (653, 'تركيب كرانيش', 0.5, 100, 77, 15, 13),
  (660, 'اجرة حفار', 1, 600, 40, 16, 0),
  (941, 'بند تجريبي', 2, 100, 40, 16, 0);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, contractor_id, project_id, is_expense,
                                   description) VALUES
  ('2026-05-20', '2500', 2000, 56, 41, true, 'دفعة'),
  ('2026-05-21', '2501', 999, 56, 41, false, 'ليست مصروفًا');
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
    yield {"db": temp_db, "shown": shown, "service": SubcontractService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.subcontracts_screen import SubcontractsScreen

    return SubcontractsScreen(SubcontractService(env["db"]))


def db_lines(env, invoice_id):
    return env["db"].fetch_all("SELECT item_name, quantity, price, total, project_id, customer_id, unit_id "
                               "FROM biz.contractor_invoice_lines WHERE invoice_id = %s ORDER BY id", [invoice_id])


def column(screen, c):
    """نصوص عمود في البنود (دون السطر الأخير ✚ للإدخال المباشر)."""
    return [screen.lines_table.item(r, c).text() for r in range(screen.lines_table.rowCount())
            if not screen.lines_table.rows[r].get("_new")]


# ---- الحسابات ------------------------------------------------------------------
def test_helpers():
    from app.ui.screens.subcontracts_screen import qty_text

    assert line_quantity("1,077") == 1077 and line_quantity("٠.٥") == 0.5 and line_quantity(3) == 3
    for bad, message in (("", QUANTITY_REQUIRED), ("0", QUANTITY_POSITIVE), ("-2", QUANTITY_POSITIVE)):
        with pytest.raises(BusinessError, match=message):
            line_quantity(bad)
    assert line_item("  صبغ   السور ") == "صبغ السور"
    with pytest.raises(BusinessError, match=ITEM_REQUIRED):
        line_item("   ")
    with pytest.raises(BusinessError, match="أطول من المسموح"):
        line_item("ب" * 181)
    assert [qty_text(v) for v in (1077.0, 0.5, 2.25, 31)] == ["1,077", "0.5", "2.25", "31"]
    s = invoice_summary([{"item_name": "أ", "quantity": 1077, "price": 10, "project_id": 78, "customer_id": 25},
                         {"item_name": "ب", "quantity": 0.5, "price": 100, "project_id": 0, "customer_id": 0}])
    assert s == {"total": 10820.0, "lines": 2, "items": 2, "projects": 1, "customers": 1}
    rows = [{"invoice_date": dt.date(2026, 5, 9), "lines_total": 3300}, {"invoice_date": dt.date(2026, 5, 9),
            "lines_total": 600}, {"invoice_date": dt.date(2026, 5, 1), "lines_total": 1000}]
    assert indicators(rows, dt.datetime(2026, 5, 9)) == {"day_total": 3900, "day_count": 2, "all_total": 4900,
                                                         "all_count": 3}


def test_service_reads_match_access(env):
    service = env["service"]
    rows = service.list_invoices()
    assert [r["id"] for r in rows] == [650, 653, 660, 941]             # كلّ الرؤوس (بلا شرط t1)
    assert [r["lines_total"] for r in rows] == [1000, 3300, 600, 200] and rows[-1]["net_total"] == 0
    assert all(r["invoice_no"] == r["id"] for r in rows)                # رقم الفاتوره = id
    account = service.contractor_account(56)
    assert (account["debit"], account["bank_paid"], account["balance"]) == (4300, 2000, 2300)
    assert (account["invoices_count"], account["lines_count"]) == (2, 4)
    account = service.contractor_account(20)
    assert (account["credit_debit"], account["cash_debit"], account["cash_paid"], account["balance"]) == (
        200, 600, 500, 300)
    items = {r["item_name"]: r for r in service.item_suggestions(56)}
    assert items["صبغ السور"]["last_price"] == 5 and items["صبغ السور"]["times_used"] == 2
    assert items["جبس بورد"]["last_price"] == 50 and set(items) == {"صبغ السور", "تركيب كرانيش", "جبس بورد"}
    assert service.item_suggestions(None) == []
    statement = service.contractor_statement(56)
    assert statement[-1]["balance"] == 2300 and len(statement) == 5


# ---- الشاشة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "subcontracts" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"con.subcontracts.print", "con.subcontracts.export", "con.subcontracts.delete"} <= codes
    assert FIELD_NAMES["contractor_id"] == "المقاول" and FIELD_NAMES["is_saved"] == "حفظ الفاتورة"


def test_screen_opens_on_first_invoice(env):
    screen = make_screen(env)
    assert screen.current_id == 650 and screen.invoice_no.text() == "650" and screen.invoice_no.isReadOnly()
    assert screen.supplier.currentText() == "قمر هندى" and screen.payment_type.currentText() == "أجل"
    assert screen.invoice_type.currentText() == "حساب مقاول" and screen.status.text() == "✔ محفوظة"
    assert screen.position_label.text() == "1 من 4" and screen.list_box.isHidden() and screen.mode_badge.isHidden()
    assert not screen.supplier.isEnabled() and not screen.add_line_button.isEnabled()
    assert not screen.item_input.isEnabled() and not screen.cheque_no.isEnabled()
    assert [t for _k, t in screen.lines_table.columns] == ["م", "البند", "الكمية", "السعر", "الإجمالي",
                                                           "اسم المشروع", "اسم العميل (تلقائي)", "الوحدة"]
    assert not hasattr(screen, "new_line_button") and screen.item_rows == []   # لا اقتراحات في العرض


def test_invoice_lines_and_cards(env):
    screen = make_screen(env)
    screen.go_next()
    assert screen.current_id == 653 and screen.position_label.text() == "2 من 4"
    assert column(screen, 1) == ["صبغ السور", "تركيب كرانيش"]
    assert column(screen, 2) == ["650", "0.5"] and column(screen, 4) == ["3,250.00", "50.00"]
    assert column(screen, 6) == ["مشاريع بوناصر", "مشاريع عبدالله مسند"]
    assert column(screen, 7) == ["—", "⚠ المشاريع القديمة"]                 # وحدة من مشروع آخر
    assert not screen.footer_warning.isHidden() and screen.footer_total.text() == "3,300.00"
    assert screen.footer_counts.text() == "2 بندًا · 2 مشاريع · 2 عملاء"
    assert screen.total_card.value.text() == "3,300.00" and screen.projects_card.value.text() == "2"
    assert screen.balance_card.value.text() == "2,300.00" and "قمر هندى" in screen.balance_card.title.text()
    assert screen.contractor_card.value.text() == "2 / 4"
    assert screen.day_card.value.text() == "3,900.00" and screen.day_card.sub.text() == "2 فاتورة بتاريخ 09/05/2026"
    assert screen.all_card.value.text() == "5,100.00" and screen.all_card.sub.text() == "4 فاتورة لكلّ المقاولين"
    screen.go_next()                                                        # نقدى: الدفعة أقلّ من الإجمالي
    assert screen.paid_card.value.text() == "500.00" and screen.cheque_no.text() == "2434"
    assert screen.balance_card.value.text() == "300.00" and screen.footer_warning.isHidden()
    screen.go_last()                                                        # غير محفوظة: الإجمالي من البنود
    assert screen.status.text() == "غير محفوظة" and screen.footer_total.text() == "200.00"


def test_toolbar_order(env):
    screen = make_screen(env)
    layout = screen.new_button.parentWidget().layout()
    texts = [layout.itemAt(i).widget().text() for i in range(layout.count()) if layout.itemAt(i).widget()]
    assert texts[:11] == ["🔍", "➕ جديد", "💾 حفظ", "✎ تعديل", "⟳ تحديث", "🗑 حذف", "✕ إلغاء", "🖨 طباعة",
                          "📊 تصدير إكسل", "📎 المرفقات", "⇥ خروج"]   # المرفقات قبل «خروج» (المرحلة 8-ب)
    assert texts[-5:] == ["«  الأول", "‹  السابق", "1 من 4", "التالي  ›", "الأخير  »"]


def select_rows(dialog, names):
    model = dialog.table.selectionModel()
    model.clearSelection()
    for r in range(dialog.table.rowCount()):
        if dialog.table.item(r, 0).text() in names:
            model.select(dialog.table.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)


def test_create_invoice_free_text_lines_and_multi_add(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.invoice_no.text() == "" and screen.status.text() == "جديدة"
    assert screen.invoice_date.value() == dt.date.today() and screen.payment_type.currentText() == "أجل"
    assert screen.invoice_type.currentText() == "حساب مقاول" and screen.item_input.isEnabled()
    screen.save()
    assert screen.mode == "new" and CONTRACTOR_REQUIRED in env["shown"]
    screen._select(screen.supplier, 56)
    assert screen.balance_card.value.text() == "2,300.00"                  # رصيد المقاول المختار
    assert screen.item_model.stringList()[0] in ("صبغ السور", "تركيب كرانيش")   # بنوده السابقة للاقتراح
    screen.save()
    assert screen.mode == "new" and LINES_REQUIRED in env["shown"]
    screen._select(screen.project, 77)                                      # مشروع الرأس ووحدته
    screen._select(screen.unit, 12)
    screen.add_line()
    assert any(ITEM_REQUIRED in s for s in env["shown"]) and not screen.lines
    screen.item_input.setText("صبغ السور")
    assert screen.price_input.text() == "5.00"                             # آخر سعر للبند عند المقاول
    screen.item_input.setText("صبغ السور الخارجي")                          # بند جديد: يُفرَّغ السعر المقترح
    assert screen.price_input.text() == ""
    screen.price_input.setText("6")
    screen.quantity_input.setText("0")
    screen.add_line()
    assert QUANTITY_POSITIVE in env["shown"] and not screen.lines
    screen.quantity_input.setText("1,390.5")
    screen.add_line()
    assert column(screen, 1) == ["صبغ السور الخارجي"] and column(screen, 2) == ["1,390.5"]
    assert column(screen, 6) == ["مشاريع عبدالله مسند"] and column(screen, 7) == ["حمام السباحه"]

    def fake_exec(dialog):                                                  # Ctrl / Shift: عدّة بنود مرّة واحدة
        assert dialog.width() >= 1100 and dialog.multi
        select_rows(dialog, {"جبس بورد", "تركيب كرانيش"})
        assert dialog.choose_button.text() == "➕ إضافة المحدَّد (2)"
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen._select(screen.project, 40)                                      # مشروع آخر للبنود التالية
    screen.items_shortcut.activated.emit()                                  # F2
    assert sorted(column(screen, 1)[1:]) == sorted(["جبس بورد", "تركيب كرانيش"])
    assert sorted(column(screen, 3)[1:]) == ["100.00", "50.00"] and column(screen, 7)[1:] == ["—", "—"]
    row = column(screen, 1).index("جبس بورد")
    screen.lines_table.item(row, 1).setText("جبس بورد الحمامات")            # تعديل البند في الجدول
    screen.lines_table.item(row, 2).setText("3")                            # والكمية
    total = 1390.5 * 6 + 150 + 100
    assert screen.footer_total.text() == f"{total:,.2f}"
    screen.payment_type.setCurrentIndex(screen.payment_type.findData("نقدى"))
    assert screen.amount_paid.isEnabled() and screen.amount_paid.text() == f"{total:,.2f}"   # يقترح الإجمالي
    screen.amount_paid.setText("5000")                                      # دفعة أقلّ من الإجمالي
    screen.cheque_no.setText("تحويل")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    head = env["db"].fetch_one("SELECT * FROM biz.contractor_invoices WHERE id = %s", [screen.current_id])
    assert screen.current_id == 1001 and head["is_saved"] and head["invoice_ref"] == "0"
    assert (head["net_total"], head["amount_paid"], head["cheque_no"]) == (total, 5000, "تحويل")
    assert (head["project_id"], head["customer_id"], head["contractor_id"]) == (40, 16, 56)
    assert (head["invoice_type"], head["voucher_type_id"]) == ("حساب مقاول", 2)
    lines = db_lines(env, 1001)
    assert [(l["item_name"], l["quantity"], l["price"], l["project_id"], l["customer_id"], l["unit_id"])
            for l in lines][0] == ("صبغ السور الخارجي", 1390.5, 6, 77, 15, 12)
    assert sum(l["total"] for l in lines) == total and screen.invoice_no.text() == "1001"
    assert screen.position_label.text() == "5 من 5" and screen.status.text() == "✔ محفوظة"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.contractor_invoices' "
                                "AND entity_id = '1001'")
    assert audit["action"] == "create" and audit["record_label"] == "فاتورة رقم 1001 — قمر هندى"
    assert len(audit["details"]["lines"]["biz.contractor_invoice_lines"]["after"]) == 3


def test_edit_saves_unsaved_invoice_and_keeps_line_customers(env):
    screen = make_screen(env)
    screen.go_last()                                                        # 941: غير محفوظة
    screen.edit_record()
    assert screen.mode == "edit" and screen.add_line_button.isEnabled() and screen.item_rows
    screen.save()
    head = env["db"].fetch_one("SELECT * FROM biz.contractor_invoices WHERE id = 941")
    assert head["is_saved"] and head["net_total"] == 200                    # t1 = True و[total] = [txtdollar]
    screen.go_first()
    screen.go_next()                                                        # 653
    screen.edit_record()
    screen.lines_table.select_index(1)
    screen.remove_line()
    screen.lines_table.item(0, 2).setText("700")
    screen.save()
    assert screen.mode == "view"
    assert [(l["item_name"], l["quantity"], l["customer_id"], l["unit_id"]) for l in db_lines(env, 653)] == [
        ("صبغ السور", 700, 16, 0)]
    assert env["db"].fetch_value("SELECT net_total FROM biz.contractor_invoices WHERE id = 653") == 3500
    entry = env["db"].fetch_one("SELECT details FROM sec.audit_log WHERE entity = 'biz.contractor_invoices' "
                                "AND action = 'update' ORDER BY id DESC LIMIT 1")
    assert len(entry["details"]["lines"]["biz.contractor_invoice_lines"]["before"]) == 2


def test_untouched_lines_are_not_rewritten(env):
    """بند لم يتغيّر لا يُكتب من جديد (فتبقى الوحدة الفارغة NULL كما نُقلت من الأكسس)."""
    service = env["service"]
    lines = [dict(l) for l in service.lines(650)]
    before = env["db"].fetch_all("SELECT id, row_version, unit_id FROM biz.contractor_invoice_lines "
                                 "WHERE invoice_id = 650 ORDER BY id")
    service.save_invoice({"invoice_date": dt.date(2026, 5, 1), "contractor_id": 56, "payment_type": "أجل"}, lines,
                         650)
    after = env["db"].fetch_all("SELECT id, row_version, unit_id FROM biz.contractor_invoice_lines "
                                "WHERE invoice_id = 650 ORDER BY id")
    assert before == after and after[1]["unit_id"] is None


def test_service_rules(env):
    service = env["service"]
    base = {"invoice_date": dt.date(2026, 7, 1), "contractor_id": 20, "payment_type": "أجل"}
    line = {"item_name": "بند", "quantity": "2.5", "price": 10, "project_id": 77}
    with pytest.raises(BusinessError, match=PAYMENT_REQUIRED):
        service.save_invoice({**base, "payment_type": None}, [line])
    with pytest.raises(BusinessError, match=DATE_REQUIRED):
        service.save_invoice({**base, "invoice_date": None}, [line])
    with pytest.raises(BusinessError, match=ITEM_REQUIRED):
        service.save_invoice(base, [{**line, "item_name": " "}])
    with pytest.raises(BusinessError, match=QUANTITY_REQUIRED):
        service.save_invoice(base, [{**line, "quantity": None}])
    with pytest.raises(BusinessError, match=re.escape(CONTRACTOR_MISSING)):
        service.save_invoice({**base, "contractor_id": 999}, [line])
    first_line = env["db"].fetch_value("SELECT MIN(id) FROM biz.contractor_invoice_lines WHERE invoice_id = 653")
    with pytest.raises(BusinessError, match="بند لا يتبع هذه الفاتورة"):
        service.save_invoice(base, [{**line, "id": first_line}], 650)
    new_id = service.save_invoice({**base, "cheque_no": "x", "amount_paid": "99"}, [line])
    head = env["db"].fetch_one("SELECT * FROM biz.contractor_invoices WHERE id = %s", [new_id])
    assert (head["cheque_no"], head["amount_paid"], head["invoice_type"], head["project_id"]) == (
        None, 0, "حساب مقاول", 0)                                         # «أجل» وبلا مشروع رأس
    assert db_lines(env, new_id)[0]["customer_id"] == 15 and head["net_total"] == 25   # عميل المشروع (Cuspr)


def test_delete_invoice_with_lines(env):
    screen = make_screen(env)
    screen.go_next()
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.contractor_invoices WHERE id = 653") == 0
    assert db_lines(env, 653) == []                                         # البنود مع الفاتورة
    assert screen.current_id == 660 and screen.position_label.text() == "2 من 3"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.contractor_invoices' "
                                "ORDER BY id DESC LIMIT 1")
    assert audit["action"] == "delete" and len(audit["details"]["lines"]["biz.contractor_invoice_lines"]["before"]) == 2


def test_edit_concurrency(env):
    screen = make_screen(env)
    screen.go_next()
    screen.go_next()                                                        # 660
    screen.edit_record()
    screen.cheque_no.setText("من هنا")
    env["service"].save_invoice({"invoice_date": dt.date(2026, 5, 9), "contractor_id": 20, "payment_type": "نقدى",
                                 "cheque_no": "جهاز آخر", "amount_paid": "600"},
                                [{"item_name": "اجرة حفار", "quantity": 1, "price": 650, "project_id": 40}], 660)
    screen.save()
    assert screen.mode == "edit" and screen.cheque_no.text() == "من هنا"
    assert any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.cheque_no.text() == "جهاز آخر" and screen.footer_total.text() == "650.00"


def test_lookup_and_statement(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog
    from app.ui.screens import contractors_screen as mod

    def fake_exec(dialog):
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["رقم الفاتورة", "التاريخ", "المقاول", "نوع الدفع",
                                                         "الإجمالي", "البنود"]
        dialog.search.setText("فاير")
        assert dialog.table.rowCount() == 2
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    monkeypatch.setattr(mod.StatementDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                                 # F1
    assert screen.current_id == 660 and screen.position_label.text() == "3 من 4"
    screen.go_first()
    screen.statement_button.click()
    assert dates_are_today(screen.statement_dialog)        # افتراضيًّا اليوم (طلب 2026-12-07)
    clear_dates(screen.statement_dialog)
    assert screen.statement_dialog.table.rowCount() == 5                    # 4 بنود + شيك
    assert "المتبقّي: 2,300.00" in screen.statement_dialog.footer.text()
    screen.statement_dialog.project.setCurrentIndex(screen.statement_dialog.project.findData(41))
    screen.statement_dialog.reload()                                        # تصفية بالمشروع
    assert screen.statement_dialog.table.rowCount() == 2


def test_export_print_and_pdf(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "subcontracts.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.cell(1, 1).value == "رقم الفاتورة" and ws.max_row == 5
    last = {ws.cell(1, c).value: ws.cell(5, c).value for c in range(1, ws.max_column + 1)}
    assert last["رقم الفاتورة"] == 941 and last["إجمالي الفاتورة"] == 200 and last["حفظ الفاتورة"] == "لا"
    screen.go_next()
    page = screen.print_html()
    assert "فاتورة مقاول" in page and "رقم 653" in page and "قمر هندى" in page and "تركيب كرانيش" in page
    assert "3,300.00" in page and "إجمالى الفاتورة" in page and "رقم الشيك" not in page        # أجل: لا شيك ولا دفعة
    assert "0.5" in page and "ثلاثة" in page                                                  # الكمية العشرية والتفقيط
    assert screen.pdf_name() == "فاتورة مقاول 653 - قمر هندى.pdf"


def test_print_cash_invoice_choices_and_pdf(env, monkeypatch):
    """«نقدى» يطبع الشيك والدفعة؛ والنافذة والمعاينة وحفظ PDF بالقالب المشترك (ب)."""
    from app.ui.common import html_print
    from app.ui.common.print_choices import PREVIEW, PrintChoiceDialog

    screen = make_screen(env)
    screen.go_last()
    screen.go_prev()                                                        # الفاتورة 660 (نقدى)
    assert screen.current_record["id"] == 660
    doc = screen.print_document()
    labels = [label for label, _v in doc.cards]
    assert labels == ["اسم المقاول", "المشروع", "نوع الدفع", "رقم الشيك", "قيمة الدفعة"]
    assert doc.number == "660" and "2434" in [v for _l, v in doc.cards] and "500.00" in [v for _l, v in doc.cards]
    assert [c.key for c in doc.columns] == ["seq", "item_name", "quantity", "price", "total", "project_name",
                                            "customer_name", "unit_name"]
    dialog = PrintChoiceDialog(screen.print_choices())
    assert len(dialog.boxes) == 8 + 8 and dialog.boxes["col_item_name"].text() == "البيان"
    assert all(box.isChecked() for box in dialog.boxes.values())
    pick = screen.print_choices()
    pick.set_shown({k for k in pick.items} - {"cheque_no", "col_customer_name", "words"})
    page = screen.print_html(pick)
    assert "رقم الشيك" not in page and "<th>العميل</th>" not in page and "المبلغ بالحروف" not in page
    assert "قيمة الدفعة" in page and "<th>البيان</th>" in page
    pdf = env["tmp"] / "contract.pdf"
    assert html_print.html_to_pdf(screen.print_html(), pdf) == 1
    calls = []
    monkeypatch.setattr(html_print, "preview_pdf", lambda title, page: calls.append(title))
    monkeypatch.setattr(PrintChoiceDialog, "exec", lambda self: self.preview_button.click() or 1)
    screen.print_button.click()
    assert calls == ["فاتورة مقاول 660"]
    assert PREVIEW == "preview"


def test_few_queries_per_record(env):
    """فتح فاتورة = الرأس + البنود + حساب المقاول (مهمّ عبر Tailscale)."""
    screen = make_screen(env)
    db = env["db"]
    calls = []
    original = type(db)._run

    def counting(self, fn, query=None):  # noqa: ANN001
        calls.append(query)
        return original(self, fn, query)

    type(db)._run = counting
    try:
        screen.go_next()
    finally:
        type(db)._run = original
    assert screen.current_id == 653 and len(calls) <= 3


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض العقود"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "con.subcontracts.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 650 and screen.balance_card.value.text() == "2,300.00"   # الحساب بصلاحية الشاشة
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].save_invoice({"invoice_date": dt.date(2026, 1, 1), "contractor_id": 20,
                                     "payment_type": "أجل"}, [{"item_name": "ب", "quantity": 1, "price": 1}])
    with pytest.raises(PermissionDenied):
        env["service"].delete_invoice(650)


def test_inline_entry_in_lines_table(env):
    """الإدخال المباشر في جدول البنود (طلب المستخدم 2026-12-05): البند نصّ باقتراح وآخر سعر، والمشروع والوحدة قوائم."""
    from app.ui.screens.purchase_invoice_screen import ITEM_COL, PRICE_COL, PROJECT_COL, QTY_COL, UNIT_COL
    from tests.test_invoice_lines_inline import commit, pick

    screen = make_screen(env)
    screen.new_record()
    screen._select(screen.supplier, 56)                                         # «قمر هندى»: بنوده السابقة
    screen._select(screen.project, 77)
    assert screen.lines_table.rows[-1]["_new"]
    commit(screen, 0, ITEM_COL, pick("صبغ السور"))                              # بند سابق ← آخر سعر 5
    assert (screen.lines[0]["item_name"], screen.lines[0]["quantity"], screen.lines[0]["price"]) ==         ("صبغ السور", 1.0, 5.0)
    commit(screen, 1, ITEM_COL, pick("بند جديد تماما"))                         # بند جديد ← السعر يُكتب
    assert screen.lines[1]["price"] == 0 and len(screen.lines) == 2
    commit(screen, 1, QTY_COL, pick("2.5"))
    commit(screen, 1, PRICE_COL, pick("40"))
    commit(screen, 1, PROJECT_COL, pick("41 - مصاريف الشركة"))
    commit(screen, 1, UNIT_COL, pick("المشاريع القديمة"))
    line = screen.lines[1]
    assert (line["quantity"], line["price"], line["project_id"], line["customer_id"], line["unit_id"]) ==         (2.5, 40, 76, 17, 13)
    assert screen.footer_total.text() == "105.00"
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    assert [(l["item_name"], l["project_id"], l["customer_id"], l["unit_id"])
            for l in db_lines(env, screen.current_id)] == [("صبغ السور", 77, 15, 0), ("بند جديد تماما", 76, 17, 13)]
