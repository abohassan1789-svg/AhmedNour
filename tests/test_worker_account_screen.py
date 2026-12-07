"""اختبارات شاشة «حساب العمال» وخدمتها (المرحلة 8 — الشاشة 10) على قاعدة اختبار مؤقّتة.

البيانات التجريبية:
* الحركات بترتيب الرقم (كـ ``EmpHead``: كلّها، دون ربط بالعامل): 156 (بلا عامل ولا بنود) · 239 (العامل 60، أجل،
  محفوظ فيها 50 ≠ بنودها 55) · 245 و246 (العامل 43 «نارين البنقالى ومجموعته»، أجل) · 250 (العامل 60، نقدى بشيك
  2434 ودفعة 500 من 600).
* الحركة 246: بندان = 3,300.00 («صبة السور» 20 × 150 على المشروع 41، و«يوميات عمالة» 5 × 60 على المشروع 77
  بوحدة من المشروع 76 ← علامة).
* رصيد العامل 43 (UnionWorker) = 1,000 + 3,300 − بنك 2,000 = 2,300 (والإيداع و«عامل الشركة» لا يدخلان)؛
  والعامل 60 = 55 + 600 − 500 = 155.
* حركات 08/02/2026 = 3,300 + 600 = 3,900 (حركتان)؛ وكلّ الحركات 4,955 (خمس حركات).
* آخر سعر لبنود العامل 43: «يوميات عمالة» 60 (الأحدث) · «صبة السور» 150 · «صبة سقف» 150.
"""

from __future__ import annotations

import datetime as dt
import re

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.subcontract_service import (
    DATE_REQUIRED,
    ITEM_REQUIRED,
    LINES_REQUIRED,
    PAYMENT_REQUIRED,
    QUANTITY_POSITIVE,
)
from app.services.user_service import UserService
from app.services.worker_account_service import WORKER_MISSING, WORKER_REQUIRED, WorkerAccountService
from app.ui.common import messages, print_choices
from tests.date_helpers import clear_dates, dates_are_today
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin
from tests.test_subcontracts_screen import select_rows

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
INSERT INTO biz.workers (id, worker_name) VALUES (43, 'نارين البنقالى ومجموعته'), (60, 'راشد الحداد');
INSERT INTO biz.company_employees (id, employee_name) VALUES (43, 'موظف بالرقم نفسه');
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, invoice_type, payment_type,
                                        cheque_no, amount_paid, net_total, is_saved) VALUES
  (156, '0', '2025-12-01', NULL, 'حساب عمال', 'أجل', NULL, 0, 0, true),
  (239, '0', '2026-01-15', 60, 'حساب عمال', 'أجل', NULL, 0, 50, true),
  (245, '0', '2026-02-01', 43, 'حساب عمال', 'أجل', NULL, 0, 1000, true),
  (246, '0', '2026-02-08', 43, 'حساب عمال', 'أجل', NULL, 0, 3300, true),
  (250, '0', '2026-02-08', 60, 'حساب عمال', 'نقدى', '2434', 500, 600, true);
SELECT setval(pg_get_serial_sequence('biz.worker_account_entries', 'id'), 1000);
INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id, unit_id) VALUES
  (239, 'يوميات عمالة', 1, 55, 40, 16, 0),
  (245, 'يوميات عمالة', 10, 70, 41, 16, 0), (245, 'صبة سقف', 2, 150, 77, 15, NULL),
  (246, 'صبة السور', 20, 150, 41, 16, 0), (246, 'يوميات عمالة', 5, 60, 77, 15, 13),
  (250, 'اجرة حفار', 1, 600, 40, 16, 0);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, project_id, worker_id, company_employee_id,
                                   customer_id, is_expense, description) VALUES
  ('2026-02-20', '2500', 2000, 41, 43, 0, 16, true, 'دفعة'),
  ('2026-02-21', '2501', 999, 41, 43, 0, 16, false, 'إيداع لا يدخل'),
  ('2026-02-22', '2502', 777, 41, 0, 43, 16, true, 'عامل الشركة لا يدخل');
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
    yield {"db": temp_db, "shown": shown, "service": WorkerAccountService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.worker_account_screen import WorkerAccountScreen

    return WorkerAccountScreen(WorkerAccountService(env["db"]))


def db_lines(env, entry_id):
    return env["db"].fetch_all("SELECT id, item_name, quantity, price, total, project_id, customer_id, unit_id, "
                               "row_version FROM biz.worker_account_lines WHERE entry_id = %s ORDER BY id", [entry_id])


def column(screen, c):
    """نصوص عمود في البنود (دون السطر الأخير ✚ للإدخال المباشر)."""
    return [screen.lines_table.item(r, c).text() for r in range(screen.lines_table.rowCount())
            if not screen.lines_table.rows[r].get("_new")]


def go_to(screen, entry_id):
    screen._go([r["id"] for r in screen.table.rows].index(entry_id))
    assert screen.current_id == entry_id


# ---- الخدمة ---------------------------------------------------------------------
def test_service_reads_match_access(env):
    service = env["service"]
    rows = service.list_entries()
    assert [r["id"] for r in rows] == [156, 239, 245, 246, 250]             # EmpHead: كلّها، ومنها بلا عامل
    assert rows[0]["worker_name"] is None and rows[0]["lines_count"] == 0
    assert [r["lines_total"] for r in rows] == [0, 55, 1000, 3300, 600] and rows[1]["net_total"] == 50
    assert all(r["invoice_no"] == r["id"] for r in rows)                    # رقم الحركة = id
    entry = service.get_entry(246)
    assert entry["worker_name"] == "نارين البنقالى ومجموعته" and "project_id" not in entry   # لا مشروع في الرأس
    account = service.worker_account(43)                                    # UnionWorker
    assert (account["debit"], account["bank_paid"], account["balance"]) == (4300, 2000, 2300)
    assert (account["invoices_count"], account["lines_count"]) == (2, 4)
    account = service.worker_account(60)
    assert (account["credit_debit"], account["cash_debit"], account["cash_paid"], account["balance"]) == (
        55, 600, 500, 155)
    items = {r["item_name"]: r for r in service.item_suggestions(43)}
    assert items["يوميات عمالة"]["last_price"] == 60 and items["يوميات عمالة"]["times_used"] == 2
    assert set(items) == {"يوميات عمالة", "صبة السور", "صبة سقف"} and service.item_suggestions(None) == []
    statement = service.worker_statement(43)
    assert statement[-1]["balance"] == 2300 and len(statement) == 5          # 4 بنود + دفعة البنك
    assert len(service.all_lines()) == 6


# ---- الشاشة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "worker_accounts" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"wrk.worker_accounts.print", "wrk.worker_accounts.export", "wrk.worker_accounts.delete"} <= codes
    assert FIELD_NAMES["worker_id"] == "العامل"


def test_screen_opens_on_first_entry(env):
    from PySide6.QtWidgets import QLabel

    screen = make_screen(env)
    assert screen.current_id == 156 and screen.invoice_no.text() == "156" and screen.invoice_no.isReadOnly()
    assert screen.worker.currentText() == "— بدون عامل —" and screen.lines == []          # حركة بلا عامل
    assert screen.invoice_type.currentText() == "حساب عمال" and screen.status.text() == "✔ محفوظة"
    assert screen.position_label.text() == "1 من 5" and screen.list_box.isHidden()
    assert [t for _k, t in screen.lines_table.columns] == ["م", "البيان", "الكمية", "السعر", "الإجمالي",
                                                           "اسم المشروع", "اسم العميل (تلقائي)", "الوحدة"]
    labels = {w.text() for w in screen.findChildren(QLabel)}
    assert {"حساب العمال", "📄 بيانات الحركة", "☰ بنود الحركة", "رقم الحركة", "البيان"} <= labels
    assert screen.add_line_button.text() == "➕ إضافة إلى الحركة"
    assert screen.statement_button.text() == "📄  كشف حساب\nالعامل" and not screen.statement_button.isEnabled()
    assert screen.total_card.title.text() == "إجمالي الحركة" and screen.all_card.title.text() == "إجمالي حساب العمال"


def test_entry_lines_and_cards(env):
    screen = make_screen(env)
    go_to(screen, 246)
    assert screen.position_label.text() == "4 من 5" and screen.worker.currentText() == "نارين البنقالى ومجموعته"
    assert column(screen, 1) == ["صبة السور", "يوميات عمالة"] and column(screen, 4) == ["3,000.00", "300.00"]
    assert column(screen, 6) == ["مشاريع بوناصر", "مشاريع عبدالله مسند"]
    assert column(screen, 7) == ["—", "⚠ المشاريع القديمة"]                 # وحدة من مشروع آخر
    assert not screen.footer_warning.isHidden() and screen.footer_total.text() == "3,300.00"
    assert screen.total_card.value.text() == "3,300.00" and screen.projects_card.value.text() == "2"
    assert screen.paid_card.sub.text() == "الحركة «أجل»" and screen.project.currentData() is None
    assert screen.balance_card.value.text() == "2,300.00"
    assert screen.balance_card.title.text() == "رصيد العامل «نارين البنقالى ومجموعته»"
    assert screen.worker_card.value.text() == "2 / 4" and screen.worker_card.sub.text() == "حركة / بندًا · 4,300.00"
    assert screen.day_card.value.text() == "3,900.00" and screen.day_card.sub.text() == "2 حركة بتاريخ 08/02/2026"
    assert screen.all_card.value.text() == "4,955.00" and screen.all_card.sub.text() == "5 حركة لكلّ العمّال"
    screen.go_next()                                                        # 250 نقدى: الدفعة أقلّ من الإجمالي
    assert screen.paid_card.value.text() == "500.00" and screen.cheque_no.text() == "2434"
    assert screen.balance_card.value.text() == "155.00" and screen.footer_warning.isHidden()
    go_to(screen, 239)                                                      # الإجمالي من البنود (55 لا 50)
    assert screen.footer_total.text() == "55.00"


def test_create_entry_header_project_only_for_lines(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.status.text() == "جديدة" and screen.worker.currentText() == "— اختر —"
    assert screen.invoice_date.value() == dt.date.today() and screen.payment_type.currentText() == "أجل"
    screen.save()
    assert screen.mode == "new" and WORKER_REQUIRED in env["shown"]         # بدل «يجب ادخال اسم المقاول»
    screen._select(screen.worker, 43)
    assert screen.balance_card.value.text() == "2,300.00" and screen.item_model.stringList()
    screen.save()
    assert LINES_REQUIRED in env["shown"]
    screen._select(screen.project, 77)                                      # مشروع الرأس ووحدته للبنود
    screen._select(screen.unit, 12)
    screen.item_input.setText("يوميات عمالة")
    assert screen.price_input.text() == "60.00"                             # آخر سعر عند العامل
    screen.quantity_input.setText("45.5")
    screen.add_line()
    assert column(screen, 1) == ["يوميات عمالة"] and column(screen, 7) == ["حمام السباحه"]

    def fake_exec(dialog):                                                  # F2: عدّة بنود مرّة واحدة
        assert [t for _k, t in dialog.table.columns][0] == "البيان"
        select_rows(dialog, {"صبة السور", "صبة سقف"})
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen._select(screen.project, 40)
    screen.items_shortcut.activated.emit()
    assert sorted(column(screen, 1)[1:]) == ["صبة السور", "صبة سقف"]
    total = 45.5 * 60 + 150 + 150
    assert screen.footer_total.text() == f"{total:,.2f}"
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"] and screen.current_id == 1001
    head = env["db"].fetch_one("SELECT * FROM biz.worker_account_entries WHERE id = 1001")
    assert "project_id" not in head and "customer_id" not in head           # لا حقول جديدة: مشروع الرأس لا يُحفظ
    assert (head["worker_id"], head["is_saved"], head["invoice_ref"], head["net_total"]) == (43, True, "0", total)
    assert (head["invoice_type"], head["voucher_type_id"], head["payment_type"]) == ("حساب عمال", 2, "أجل")
    assert [(l["item_name"], l["quantity"], l["project_id"], l["customer_id"], l["unit_id"])
            for l in db_lines(env, 1001)][0] == ("يوميات عمالة", 45.5, 77, 15, 12)
    assert screen.project.currentData() is None and screen.position_label.text() == "6 من 6"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.worker_account_entries' "
                                "AND entity_id = '1001'")
    assert audit["action"] == "create" and audit["record_label"] == "حركة رقم 1001 — نارين البنقالى ومجموعته"
    assert len(audit["details"]["lines"]["biz.worker_account_lines"]["after"]) == 3


def test_unsaved_header_project_is_not_written(env):
    """مشروع الرأس يُرسَل من الشاشة لكنّ الخدمة لا تكتبه (لا عمود له)، والبنود بمشاريعها كما هي."""
    service = env["service"]
    lines = [dict(l) for l in service.lines(246)]
    before = db_lines(env, 246)
    service.save_entry({"invoice_date": dt.date(2026, 2, 8), "worker_id": 43, "payment_type": "أجل",
                        "project_id": 40}, lines, 246)
    assert db_lines(env, 246) == before                                     # البنود لم تُلمس
    head = env["db"].fetch_one("SELECT * FROM biz.worker_account_entries WHERE id = 246")
    assert head["net_total"] == 3300 and head["row_version"] == 1          # لا تغيير في القيم: لا إصدار جديد


def test_edit_corrects_saved_total_and_keeps_untouched_lines(env):
    screen = make_screen(env)
    go_to(screen, 239)                                                      # المحفوظ 50 ≠ البنود 55
    before = db_lines(env, 239)
    screen.edit_record()
    assert screen.mode == "edit" and screen.item_rows and screen.worker.currentText() == "راشد الحداد"
    screen.save()
    assert env["db"].fetch_value("SELECT net_total FROM biz.worker_account_entries WHERE id = 239") == 55
    assert db_lines(env, 239) == before                                     # [total] = [txtdollar] فقط
    go_to(screen, 245)
    screen.edit_record()
    screen.lines_table.select_index(0)
    screen.remove_line()
    screen.lines_table.item(0, 2).setText("3")                            # البند المعدَّل يُكتب (الوحدة الفارغة = 0)
    screen.save()
    assert [(l["item_name"], l["quantity"], l["unit_id"]) for l in db_lines(env, 245)] == [("صبة سقف", 3, 0)]
    assert env["db"].fetch_value("SELECT net_total FROM biz.worker_account_entries WHERE id = 245") == 450


def test_service_rules(env):
    service = env["service"]
    base = {"invoice_date": dt.date(2026, 7, 1), "worker_id": 60, "payment_type": "أجل"}
    line = {"item_name": "بند", "quantity": "2.5", "price": 10, "project_id": 77}
    with pytest.raises(BusinessError, match=PAYMENT_REQUIRED):
        service.save_entry({**base, "payment_type": None}, [line])
    with pytest.raises(BusinessError, match=DATE_REQUIRED):
        service.save_entry({**base, "invoice_date": None}, [line])
    with pytest.raises(BusinessError, match=WORKER_REQUIRED):
        service.save_entry({**base, "worker_id": None}, [line])
    with pytest.raises(BusinessError, match=ITEM_REQUIRED):
        service.save_entry(base, [{**line, "item_name": " "}])
    with pytest.raises(BusinessError, match=QUANTITY_POSITIVE):
        service.save_entry(base, [{**line, "quantity": "0"}])
    with pytest.raises(BusinessError, match=re.escape(WORKER_MISSING)):
        service.save_entry({**base, "worker_id": 999}, [line])
    first_line = db_lines(env, 246)[0]["id"]
    with pytest.raises(BusinessError, match="بند لا يتبع هذه الحركة"):
        service.save_entry(base, [{**line, "id": first_line}], 245)
    with pytest.raises(BusinessError, match="الحركة غير موجودة"):
        service.save_entry(base, [line], 9999)
    new_id = service.save_entry({**base, "cheque_no": "x", "amount_paid": "99"}, [line])
    head = env["db"].fetch_one("SELECT * FROM biz.worker_account_entries WHERE id = %s", [new_id])
    assert (head["cheque_no"], head["amount_paid"], head["invoice_type"], head["net_total"]) == (
        None, 0, "حساب عمال", 25)                                          # «أجل»: لا شيك ولا دفعة
    assert db_lines(env, new_id)[0]["customer_id"] == 15                    # عميل المشروع (Cuspr)


def test_delete_entry_with_lines(env):
    screen = make_screen(env)
    go_to(screen, 246)
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.worker_account_entries WHERE id = 246") == 0
    assert db_lines(env, 246) == []                                         # البنود مع الحركة
    assert screen.current_id == 250 and screen.position_label.text() == "4 من 4"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.worker_account_entries' "
                                "ORDER BY id DESC LIMIT 1")
    assert audit["action"] == "delete" and audit["record_label"] == "حركة رقم 246 — نارين البنقالى ومجموعته"
    assert len(audit["details"]["lines"]["biz.worker_account_lines"]["before"]) == 2


def test_edit_concurrency(env):
    screen = make_screen(env)
    go_to(screen, 250)
    screen.edit_record()
    screen.cheque_no.setText("من هنا")
    env["service"].save_entry({"invoice_date": dt.date(2026, 2, 8), "worker_id": 60, "payment_type": "نقدى",
                               "cheque_no": "جهاز آخر", "amount_paid": "600"},
                              [{"item_name": "اجرة حفار", "quantity": 1, "price": 650, "project_id": 40}], 250)
    screen.save()
    assert screen.mode == "edit" and any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.cheque_no.text() == "جهاز آخر" and screen.footer_total.text() == "650.00"


def test_lookup_and_statement(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog
    from app.ui.screens import contractors_screen as mod

    def fake_exec(dialog):
        assert [t for _k, t in dialog.table.columns] == ["رقم الحركة", "التاريخ", "العامل", "نوع الدفع",
                                                         "الإجمالي", "البنود"]
        assert dialog.table.rowCount() == 5 and dialog.table.item(0, 2).text() == "— بدون عامل —"
        dialog.search.setText("نارين")
        assert dialog.table.rowCount() == 2
        dialog.table.select_index(1)
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    monkeypatch.setattr(mod.StatementDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                                 # F1
    assert screen.current_id == 246 and screen.position_label.text() == "4 من 5"
    screen.statement_button.click()
    assert dates_are_today(screen.statement_dialog)        # افتراضيًّا اليوم (طلب 2026-12-07)
    clear_dates(screen.statement_dialog)
    dialog = screen.statement_dialog
    assert dialog.windowTitle() == "كشف حساب عامل — نارين البنقالى ومجموعته" and dialog.table.rowCount() == 5
    assert "إجمالي حساب العامل: 4,300.00" in dialog.footer.text() and "المتبقّي: 2,300.00" in dialog.footer.text()
    dialog.project.setCurrentIndex(dialog.project.findData(41))
    dialog.reload()                                                         # تصفية بالمشروع
    assert dialog.table.rowCount() == 3                                     # بندان + دفعة البنك على المشروع 41


def test_export_print_and_pdf(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "worker_accounts.xlsx"
    assert screen.export_to(path)
    wb = load_workbook(path)
    heads, lines = wb["حساب العمال"], wb["بنود الحركات"]
    assert heads.cell(1, 1).value == "رقم الحركة" and heads.max_row == 6 and heads.cell(2, 3).value == "— بدون عامل —"
    last = {heads.cell(1, c).value: heads.cell(6, c).value for c in range(1, heads.max_column + 1)}
    assert last["رقم الحركة"] == 250 and last["إجمالي الحركة"] == 600 and last["حفظ الحركة"] == "نعم"
    assert lines.max_row == 7 and lines.cell(1, 4).value == "البيان"
    assert sum(lines.cell(r, 7).value for r in range(2, 8)) == 4955
    go_to(screen, 246)
    page = screen.print_html()
    assert "حركة حساب عامل" in page and "رقم 246" in page and "نارين البنقالى ومجموعته" in page
    assert "اسم العامل" in page and "اسم المشروع" not in page and "3,300.00" in page and "إجمالى الحركة" in page
    assert "ثلاثة" in page and "رقم الشيك" not in page
    assert screen.pdf_name() == "حركة حساب عامل 246 - نارين البنقالى ومجموعته.pdf"
    doc = screen.print_document()
    assert [label for label, _v in doc.cards][:2] == ["اسم العامل", "نوع الحركة"]
    assert [c.key for c in doc.columns][:3] == ["seq", "item_name", "quantity"]


def test_print_dialog_pdf_and_no_worker(env, monkeypatch):
    from app.ui.common import html_print
    from app.ui.common.print_choices import PrintChoiceDialog

    screen = make_screen(env)
    go_to(screen, 246)
    dialog = PrintChoiceDialog(screen.print_choices())
    assert len(dialog.boxes) == 8 + 8 and dialog.boxes["owner"].text() == "اسم العامل"
    assert dialog.boxes["invoice_no"].text() == "رقم الحركة" and dialog.boxes["col_item_name"].text() == "البيان"
    pdf = env["tmp"] / "entry.pdf"
    assert html_print.html_to_pdf(screen.print_html(), pdf) == 1
    calls = []
    monkeypatch.setattr(html_print, "preview_pdf", lambda title, page: calls.append(title))
    monkeypatch.setattr(PrintChoiceDialog, "exec", lambda self: self.preview_button.click() or 1)
    screen.print_button.click()
    assert calls == ["حركة حساب عامل 246"]
    go_to(screen, 156)                                                      # حركة بلا عامل
    assert "— بدون عامل —" in screen.print_html()


def test_few_queries_per_record(env):
    """فتح حركة = الرأس + البنود + رصيد العامل (مهمّ عبر Tailscale)."""
    screen = make_screen(env)
    go_to(screen, 245)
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
    assert screen.current_id == 246 and len(calls) <= 3


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض حساب العمال"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "wrk.worker_accounts.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    go_to(screen, 246)
    assert screen.balance_card.value.text() == "2,300.00"                   # رصيد العامل بصلاحية الشاشة
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].save_entry({"invoice_date": dt.date(2026, 1, 1), "worker_id": 60, "payment_type": "أجل"},
                                  [{"item_name": "ب", "quantity": 1, "price": 1}])
    with pytest.raises(PermissionDenied):
        env["service"].delete_entry(246)


def test_inline_entry_inherited(env):
    """الإدخال المباشر في جدول البنود موروث من عقود المقاولين (طلب المستخدم 2026-12-05)."""
    from PySide6.QtCore import Qt

    from app.ui.screens.purchase_invoice_screen import ITEM_COL, PROJECT_COL
    from tests.test_invoice_lines_inline import commit, pick

    screen = make_screen(env)
    screen.new_record()
    table = screen.lines_table
    assert table.rows[-1]["_new"] and table.item(table.rowCount() - 1, 0).text() == "✚"
    commit(screen, 0, ITEM_COL, pick("عمالة يومية"))
    assert len(screen.lines) == 1 and table.item(0, PROJECT_COL).flags() & Qt.ItemIsEditable
