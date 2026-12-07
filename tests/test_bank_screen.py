"""اختبارات شاشة «البنك» وخدمتها (المرحلة 8 — الشاشة 11) على قاعدة اختبار مؤقّتة.

* كشف حساب البنك = ``UUHissapBank`` حرفيًّا: رصيد أوّل المدّة (إن كان > 0) + الإيداعات − المصروفات − «قيمة
  الدفعة» لفواتير المشتريات وحساب العمّال وعقود المقاولين «نقدى»، وتصفية ``HissapPank``.
* العميل = عميل المشروع عند تغيّر المشروع (``z4_AfterUpdate``)، والإيداع لا جهة له غير العميل، وتنبيهات بتأكيد.
* حركة البنك تُغذّي حسابات العميل والمقاول والعامل كما هي.
* التنقّل بين الحركات = استعلام واحد (العمل على عدّة أجهزة وعبر Tailscale).
* المشروع والمقاول والعامل والمورد نصّ + 🔍 نافذة بحث منبثقة تُحمَّل عند فتحها فقط (لا قوائم عند فتح الشاشة).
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
from app.services.bank_service import (
    AMOUNT_POSITIVE,
    AMOUNT_REQUIRED,
    DATE_REQUIRED,
    WARN_MANY_PARTIES,
    WARN_NO_PARTY,
    WARN_NO_PROJECT,
    BankService,
    impact,
)
from app.services.contractor_service import ContractorService
from app.services.customer_service import CustomerService
from app.services.errors import BusinessError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.user_service import UserService
from app.services.worker_service import WorkerService
from app.ui.common import messages
from tests.date_helpers import clear_dates, dates_are_today
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.voucher_types (id, type_name) VALUES (1, 'صرف'), (2, 'قبض');
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (17, 'الشيخه نائله');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, total_amount, customer_id) VALUES
  (40, 5, 'عمارة لولوه', '5 - عمارة لولوه', 0, 16), (37, 2, 'فلتين ام العمد', '2 - فلتين ام العمد', 0, 17);
INSERT INTO biz.contractors (id, contractor_name) VALUES (18, 'المصاريف اليومية'), (22, 'نابينا لمواد البناء');
INSERT INTO biz.suppliers (id, company_name) VALUES (28, 'قطر للطابوق');
INSERT INTO biz.workers (id, worker_name) VALUES (41, 'حكيم عامر');
INSERT INTO biz.company_employees (id, employee_name) VALUES (3, 'عامل شركة');
INSERT INTO biz.bank_opening_balances (id, opening_balance, balance_date) VALUES (6, 0, '2025-01-01');
INSERT INTO biz.bank_transactions (id, transaction_date, cheque_no, amount, project_id, supplier_id, contractor_id,
                                   company_employee_id, description, is_expense, customer_id, worker_id) VALUES
  (10, '2026-01-05', '1000930', 500000, 40, 0, 0, 0, 'دفعة أولى', false, 16, 0),
  (11, '2026-01-10', 'تحويل', 20000, 0, 0, 18, 0, NULL, true, 0, 0),
  (12, '2026-02-01', '2277', 18000, 0, 28, 0, 0, NULL, true, 0, NULL),
  (13, '2026-02-03', 'كاش', 3000, 0, 0, 0, 0, 'يومية', true, 0, 41),
  (14, '2025-08-31', 'رصيد قديم', 80000, 0, 0, 0, 0, NULL, false, 0, 0);
SELECT setval(pg_get_serial_sequence('biz.bank_transactions', 'id'), 14);
INSERT INTO biz.purchase_invoices (id, invoice_no, invoice_date, supplier_id, payment_type, amount_paid, cheque_no,
                                   project_id, is_saved)
VALUES (1, 1, '2026-01-20', 28, 'نقدى', 1500, 'c1', 0, true), (2, 2, '2026-01-21', 28, 'أجل', 0, NULL, 0, true);
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, payment_type, amount_paid, is_saved)
VALUES (1, '0', '2026-01-25', 41, 'نقدى', 2000, true);
INSERT INTO biz.contractor_invoices (id, invoice_ref, invoice_date, contractor_id, payment_type, amount_paid, is_saved)
VALUES (1, '0', '2026-02-10', 22, 'نقدى', 5000, true), (2, '0', '2026-02-11', 22, 'أجل', 0, true);
"""
# الإيداعات 580,000 (2) − المصروفات 41,000 (3) − النقدي مع الفواتير 8,500 (3) = 530,500 في 8 سطور.


@pytest.fixture()
def env(qapp, temp_db, monkeypatch, tmp_path):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    temp_db.execute_script(SEED)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    shown: list[str] = []
    asked: list[str] = []
    monkeypatch.setattr(messages, "ask_save", lambda _p: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, text: asked.append(text) or True)
    monkeypatch.setattr(messages, "show_saved", lambda _p: shown.append("saved"))
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    monkeypatch.setattr(messages, "ask_conflict", lambda _p, exc: shown.append(str(exc)) or False)
    yield {"db": temp_db, "shown": shown, "asked": asked, "service": BankService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.bank_screen import BankScreen

    return BankScreen(BankService(env["db"]))


def pick(field, ref_id, check=None):  # noqa: ANN001
    """اختيار من نافذة البحث المنبثقة كما يفعل المستخدم (نقر مزدوج على الصفّ)؛ ``check(dialog)`` قبل الاختيار."""
    from app.ui.dialogs import lookup_dialog

    original = lookup_dialog.LookupDialog.exec

    def fake_exec(dialog):  # noqa: ANN001
        if check is not None:
            check(dialog)
        assert dialog.table.select_id(ref_id)
        dialog._choose()
        return 1

    lookup_dialog.LookupDialog.exec = fake_exec
    try:
        return field.pick()
    finally:
        lookup_dialog.LookupDialog.exec = original


def spy_lookups(monkeypatch) -> list[str]:  # noqa: ANN001
    from app.repositories.bank_repository import BankRepository

    calls: list[str] = []
    original = BankRepository.lookup
    monkeypatch.setattr(BankRepository, "lookup", lambda self, kind, ex=None: calls.append(kind)
                        or original(self, kind, ex))
    return calls


# ---- الخدمة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "bank" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"bank.bank.view", "bank.bank.create", "bank.bank.print", "bank.bank.export"} <= codes
    assert FIELD_NAMES["is_expense"] == "مصروف" and FIELD_NAMES["company_employee_id"] == "عامل الشركة"


def test_account_is_uuhissapbank(env):
    service = env["service"]
    a = service.account_summary()
    assert (a["deposits"], a["deposits_count"], a["expenses"], a["expenses_count"]) == (580000, 2, 41000, 3)
    assert (a["cash_purchases"], a["cash_workers"], a["cash_contractors"], a["cash"]) == (1500, 2000, 5000, 8500)
    assert (a["opening"], a["depit"], a["credit"], a["balance"], a["lines_count"]) == (0, 580000, 49500, 530500, 8)
    summary = {r["id"]: r for r in service.breakdown()}
    assert list(summary) == ["OPEN", "DEP", "EXP", "PUR", "WRK", "CON"] and summary["OPEN"]["count"] == 0
    assert summary["CON"]["credit"] == 5000 and summary["DEP"]["depit"] == 580000
    # التبويبات تجمع الكشف نفسه: مجموعها = الإيداعات والمسحوبات
    for rows in (service.by_party(), service.by_project(), service.by_month()):
        assert sum(r["depit"] for r in rows) == 580000 and sum(r["credit"] for r in rows) == 49500
    parties = {r["id"]: r for r in service.by_party()}
    assert parties["con:22"]["credit"] == 5000 and parties["wrk:41"]["credit"] == 5000      # بنك 3000 + نقدي 2000
    assert parties[":0"]["party_type"] == "بدون جهة" and parties[":0"]["depit"] == 80000
    months = service.by_month()
    assert months[0]["month_text"] == "02/2026" and months[0]["balance"] == 530500


def test_opening_balance_counts_only_when_positive(env):
    env["db"].execute("UPDATE biz.bank_opening_balances SET opening_balance = 1000")
    a = env["service"].account_summary()
    assert (a["opening"], a["depit"], a["balance"]) == (1000, 581000, 531500)
    first = env["service"].statement()[0]
    assert (first["src"], first["bian2"], first["depit"]) == ("OPEN", "رصيد أول المدة", 1000)


def test_statement_order_texts_and_filters(env):
    service = env["service"]
    rows = service.statement()
    assert [r["number"] for r in rows] == [14, 10, 11, 1, 1, 12, 13, 1]
    assert [r["src"] for r in rows] == ["DEP", "DEP", "EXP", "PUR", "WRK", "EXP", "EXP", "CON"]
    assert [r["balance"] for r in rows] == [80000, 580000, 560000, 558500, 556500, 538500, 535500, 530500]
    assert rows[1]["bian2"] == "ايداع عن : دفعة أولى" and rows[2]["bian2"] == "مصروفات عن "
    assert rows[3]["bian2"] == "فاتورة مشتريات نقدى" and rows[-1]["bian2"] == "حساب مقاولين نقدى"
    assert rows[2]["contractor_name"] == "المصاريف اليومية" and rows[6]["worker_name"] == "حكيم عامر"
    assert [r["number"] for r in service.statement({"project_id": 40})] == [10]
    assert [r["src"] for r in service.statement({"contractor_id": 22})] == ["CON"]
    assert [r["src"] for r in service.statement({"worker_id": 41})] == ["WRK", "EXP"]
    assert [r["src"] for r in service.statement({"supplier_id": 28})] == ["PUR", "EXP"]
    assert [r["number"] for r in service.statement({"customer_id": 16})] == [10]
    window = service.statement({"date_from": dt.date(2026, 1, 10), "date_to": dt.date(2026, 1, 25)})
    assert [r["src"] for r in window] == ["EXP", "PUR", "WRK"]
    page = service.statement_page(3)                            # التبويب: الأحدث أوّلًا والرصيد على الكشف كلّه
    assert [r["src"] for r in page] == ["CON", "EXP", "EXP"] and page[0]["balance"] == 530500
    assert page[1]["id"] == 13 and page[0]["id"] == "CON:1"


def test_deposit_customer_from_project_and_no_parties(env):
    service = env["service"]
    new_id = service.create_transaction({"transaction_date": dt.date(2026, 3, 1), "is_expense": False,
                                         "amount": "٣٠٠,٠٠٠", "cheque_no": " 1000931 ", "project_id": 40,
                                         "contractor_id": 18, "worker_id": 41, "description": "من شيكات فواز"})
    row = env["db"].fetch_one("SELECT * FROM biz.bank_transactions WHERE id = %s", [new_id])
    assert new_id == 15 and row["customer_id"] == 16 and row["amount"] == 300000 and row["cheque_no"] == "1000931"
    assert (row["contractor_id"], row["worker_id"], row["supplier_id"], row["company_employee_id"]) == (0, 0, 0, 0)
    assert CustomerService(env["db"]).account_summary(16)["paid"] == 800000            # UnionCus
    service.update_transaction(new_id, {"transaction_date": dt.date(2026, 3, 1), "is_expense": False,
                                        "amount": 300000, "project_id": 37})
    assert env["db"].fetch_value("SELECT customer_id FROM biz.bank_transactions WHERE id = 15") == 17


def test_expense_feeds_contractor_and_worker_accounts(env):
    service = env["service"]
    before_con = ContractorService(env["db"]).account_summary(18)["bank_paid"]
    service.create_transaction({"transaction_date": dt.date(2026, 3, 2), "is_expense": True, "amount": 7000,
                                "contractor_id": 18})
    assert ContractorService(env["db"]).account_summary(18)["bank_paid"] == before_con + 7000   # HissapAgent
    service.create_transaction({"transaction_date": dt.date(2026, 3, 3), "is_expense": True, "amount": 400,
                                "worker_id": 41})
    assert WorkerService(env["db"]).account_summary(41)["bank_paid"] == 3400                     # UnionWorker
    assert env["service"].account_summary()["balance"] == 530500 - 7400


def test_unchanged_project_keeps_stored_customer_and_null_parties(env):
    db = env["db"]
    db.execute("UPDATE biz.bank_transactions SET customer_id = 17 WHERE id = 10")
    env["service"].update_transaction(10, {"transaction_date": dt.date(2026, 1, 5), "is_expense": False,
                                           "amount": 500000, "project_id": 40, "description": "دفعة"})
    assert db.fetch_value("SELECT customer_id FROM biz.bank_transactions WHERE id = 10") == 17
    env["service"].update_transaction(12, {"transaction_date": dt.date(2026, 2, 1), "is_expense": True,
                                           "amount": 18000, "supplier_id": 28, "description": "طابوق"})
    row = db.fetch_one("SELECT worker_id, supplier_id, description FROM biz.bank_transactions WHERE id = 12")
    assert row["worker_id"] is None and row["supplier_id"] == 28 and row["description"] == "طابوق"


def test_validations_and_warnings(env):
    service = env["service"]
    base = {"transaction_date": dt.date(2026, 3, 1), "is_expense": True, "amount": "100", "contractor_id": 18}
    with pytest.raises(BusinessError, match=DATE_REQUIRED):
        service.create_transaction({**base, "transaction_date": None})
    with pytest.raises(BusinessError, match="نوع الحركة"):
        service.create_transaction({**base, "is_expense": None})
    with pytest.raises(BusinessError, match=AMOUNT_REQUIRED):
        service.create_transaction({**base, "amount": ""})
    with pytest.raises(BusinessError, match=AMOUNT_POSITIVE):
        service.create_transaction({**base, "amount": "0"})
    with pytest.raises(BusinessError, match="100"):
        service.create_transaction({**base, "cheque_no": "x" * 101})
    with pytest.raises(BusinessError, match="150"):
        service.create_transaction({**base, "description": "x" * 151})
    with pytest.raises(BusinessError, match=re.escape("المقاول المختار غير موجود")):
        service.create_transaction({**base, "contractor_id": 999})
    with pytest.raises(BusinessError, match=re.escape("المشروع المختار غير موجود")):
        service.create_transaction({**base, "project_id": 999})
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.bank_transactions") == 5
    assert service.warnings(base) == []
    assert service.warnings({**base, "contractor_id": None}) == [WARN_NO_PARTY]
    assert service.warnings({**base, "worker_id": 41}) == [WARN_MANY_PARTIES.format(names="المقاول والعامل")]
    assert service.warnings({**base, "is_expense": False, "project_id": None}) == [WARN_NO_PROJECT]


def test_impact_texts():
    deposit = {"is_expense": False, "description": "دفعة", "project_id": 40, "project_name": "5 - عمارة لولوه",
               "customer_id": 16, "customer_name": "مشاريع بوناصر"}
    assert impact(deposit) == ["كشف حساب البنك «ايداع عن : دفعة» (إيداعات)",
                               "حساب العميل «مشاريع بوناصر» «مدفوعات مشاريع عن دفعة»",
                               "التقرير التفصيلي للمشروع «5 - عمارة لولوه» «مدفوعات عملاء عن دفعة»"]
    expense = {"is_expense": True, "cheque_no": "2589", "contractor_id": 19, "contractor_name": "المسند"}
    assert impact(expense) == ["كشف حساب البنك «مصروفات عن » (مسحوبات)",
                               "حساب المقاول «المسند» «مدفوعات شيك رقم : 2589»"]


# ---- الشاشة -------------------------------------------------------------------
def test_screen_opens_on_first_transaction(env):
    screen = make_screen(env)
    assert screen.current_id == 10 and screen.number.text() == "10" and screen.position_label.text() == "1 من 5"
    assert screen.deposit_button.isChecked() and not screen.expense_button.isChecked()
    assert screen.project.currentText() == "5 - عمارة لولوه" and screen.customer_name.text() == "مشاريع بوناصر"
    assert screen.amount.text() == "500,000.00" and screen.description.text() == "دفعة أولى"
    assert screen.contractor.edit.placeholderText() == "— للمصروف فقط —"
    assert screen.employee.lineEdit().placeholderText() == "— للمصروف فقط —"
    assert "حساب العميل «مشاريع بوناصر»" in screen.impact_label.text()
    assert screen.list_box.isHidden() and screen.mode_badge.text() == "عرض"
    assert (screen.deposits_card.value.text(), screen.balance_card.value.text()) == ("580,000.00", "530,500.00")
    assert screen.cash_card.sub.text() == "3 فاتورة: مقاولون 1 · عمّال 1 · مشتريات 1"
    assert [screen.tabs.tabText(i) for i in range(4)] == [
        "📄 كشف البنك (8)", "👥 حسب الجهة (6)", "🏗 حسب المشروع (2)", "📅 حسب الشهر (3)"]
    assert screen.statement_table.rowCount() == 8 and screen.statement_button.text() == "📄 كشف حساب البنك"


def test_navigation_is_one_query(env):
    screen = make_screen(env)
    db = env["db"]
    calls = []
    original = type(db)._run

    def counting(self, fn, query=None):  # noqa: ANN001
        calls.append(query)
        return original(self, fn, query)

    type(db)._run = counting
    try:
        screen.go_last()
    finally:
        type(db)._run = original
    assert screen.current_id == 14 and len(calls) == 1


def test_show_more(env, monkeypatch):
    from app.ui.screens.bank_screen import BankScreen

    monkeypatch.setattr(BankScreen, "INITIAL_ROWS", {"statement": 3, "parties": 1, "projects": 1, "months": 1})
    monkeypatch.setattr(BankScreen, "MORE_STEP", 5)
    screen = make_screen(env)
    assert screen.statement_table.rowCount() == 3 and screen.shown_labels["statement"].text() == "يُعرض 3 من 8"
    screen.more_buttons["statement"].click()
    assert screen.statement_table.rowCount() == 8 and screen.more_buttons["statement"].isHidden()


def test_new_deposit_defaults_type_switch_and_save(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.transaction_date.value() == dt.date.today()
    assert screen.expense_button.isChecked() and screen.contractor.isEnabled()       # «مصروف» افتراضيًّا
    assert pick(screen.contractor, 18) and screen.contractor.text() == "المصاريف اليومية"
    screen.deposit_button.click()
    assert not screen.contractor.isEnabled() and screen.contractor.selected_id() is None
    screen.save()
    assert screen.mode == "new" and any(AMOUNT_REQUIRED in s for s in env["shown"])
    screen.amount.setText("61500")
    assert pick(screen.project, 37)
    assert screen.customer_name.text() == "الشيخه نائله"                              # تلقائي من المشروع
    assert "«2 - فلتين ام العمد»" in screen.impact_label.text()
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"] and screen.current_id == 15
    assert env["asked"] == []                                                      # لا تنبيه: إيداع بمشروع
    assert screen.position_label.text() == "6 من 6" and screen.deposits_card.value.text() == "641,500.00"
    row = env["db"].fetch_one("SELECT is_expense, customer_id, contractor_id FROM biz.bank_transactions WHERE id = 15")
    assert (row["is_expense"], row["customer_id"], row["contractor_id"]) == (False, 17, 0)
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.bank_transactions'")
    assert audit["action"] == "create" and "إيداع 61,500.00" in audit["record_label"]


def test_expense_without_party_asks_first(env, monkeypatch):
    screen = make_screen(env)
    screen.new_record()
    screen.amount.setText("500")
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, text: env["asked"].append(text) and False)
    screen.save()
    assert screen.mode == "new" and env["asked"] and WARN_NO_PARTY in env["asked"][0]
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.bank_transactions") == 5


def test_unknown_typed_employee_is_an_error(env):
    screen = make_screen(env)
    screen.new_record()
    screen.amount.setText("500")
    assert screen.employee.findData(3) > 0                       # قائمة عامل الشركة حُمِّلت عند «جديد»
    screen.employee.setEditText("عامل غير موجود")
    screen.save()
    assert screen.mode == "new" and any("عامل الشركة: اختر اسمًا من القائمة" in s for s in env["shown"])
    assert screen.contractor.edit.isReadOnly() and screen.project.edit.isReadOnly()   # لا كتابة حرّة


def test_edit_and_concurrency(env):
    screen = make_screen(env)
    screen.go_next()
    assert screen.current_id == 11 and screen.contractor.currentText() == "المصاريف اليومية"
    screen.edit_record()
    assert screen.mode == "edit" and screen.amount.text() == "20000" and screen.contractor.isEnabled()
    env["service"].update_transaction(11, {"transaction_date": dt.date(2026, 1, 10), "is_expense": True,
                                           "amount": 21000, "contractor_id": 18})
    screen.description.setText("سحب")
    screen.save()                                                                  # جهاز آخر حفظ قبلك
    assert screen.mode == "edit" and any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.amount.text() == "21,000.00"
    screen.edit_record()
    assert pick(screen.contractor, 22)
    screen.save()
    assert env["db"].fetch_value("SELECT contractor_id FROM biz.bank_transactions WHERE id = 11") == 22
    assert screen.expenses_card.value.text() == "42,000.00"


def test_delete_moves_to_neighbour(env):
    screen = make_screen(env)
    screen.go_next()
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.bank_transactions WHERE id = 11") == 0
    assert screen.current_id == 12 and screen.position_label.text() == "2 من 4"
    assert screen.expenses_card.value.text() == "21,000.00"
    assert env["db"].fetch_value("SELECT action FROM sec.audit_log WHERE entity = 'biz.bank_transactions' "
                                 "ORDER BY id DESC LIMIT 1") == "delete"


def test_lookup_searches_every_column(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert dialog.width() >= 1200
        assert [t for _k, t in dialog.table.columns] == ["الرقم", "التاريخ", "النوع", "رقم الشيك", "المبلغ",
                                                         "المشروع", "الجهة", "البيان"]
        dialog.search.setText("يومية")                          # بالبيان (13) وبالجهة «المصاريف اليومية» (11)
        assert [r["id"] for r in dialog.table.rows] == [11, 13]
        dialog.search.setText("كاش")                             # برقم الشيك
        assert dialog.table.rowCount() == 1 and dialog.table.current_id() == 13
        dialog.search.setText("قطر")                             # بالجهة
        assert dialog.table.current_id() == 12
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                     # F1
    assert captured and screen.current_id == 12 and screen.position_label.text() == "3 من 5"


def test_statement_dialog_filters_and_print(env, monkeypatch):
    from app.ui.screens import bank_screen as mod

    monkeypatch.setattr(mod.BankStatementDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.show_statement()
    dialog = screen.statement_dialog
    assert dates_are_today(dialog)                          # افتراضيًّا اليوم (طلب 2026-12-07)
    clear_dates(dialog)                                     # كلّ الحركات
    assert dialog.table.rowCount() == 8 and "المتبقى: 530,500.00" in dialog.footer.text()
    assert [t for _k, t in dialog.table.columns][:7] == ["التاريخ", "رقم الشيك", "اسم المشروع", "اسم المقاول",
                                                         "اسم المورد", "اسم العامل", "البيان"]
    assert pick(dialog.worker, 41) and dialog.worker.text() == "حكيم عامر"
    dialog.reload()
    assert dialog.table.rowCount() == 2 and "المسحوبات: 5,000.00" in dialog.footer.text()
    page = dialog.print_html()
    assert "كشف حساب البنك" in page and "العامل: حكيم عامر" in page and "حساب عمال نقدى" in page
    dialog.clear_filters()
    assert dates_are_today(dialog)
    clear_dates(dialog)
    assert dialog.table.rowCount() == 8


def test_lists_load_only_when_popup_opens(env, monkeypatch):
    from app.ui.screens import bank_screen as mod

    monkeypatch.setattr(mod.BankStatementDialog, "exec", lambda self: 0)
    calls = spy_lookups(monkeypatch)
    screen = make_screen(env)
    assert calls == []                                          # لا قوائم عند فتح الشاشة
    screen.go_last()
    screen.show_statement()                                     # ولا عند فتح كشف الحساب
    assert calls == []
    for field in (screen.project, screen.contractor, screen.supplier, screen.worker):
        assert isinstance(field, mod.PickField) and field.edit.isReadOnly()
    screen.new_record()
    assert calls == ["emp"]                                     # عامل الشركة: قائمة منسدلة عند «جديد»

    def check(dialog):  # noqa: ANN001
        assert dialog.width() >= 1180 and dialog.windowTitle() == "بحث — المقاولون"
        assert [t for _k, t in dialog.table.columns] == ["رقم المقاول", "اسم المقاول"]
        assert dialog.table.rowCount() == 2
        dialog.search.setText("نابينا")
        assert dialog.table.rowCount() == 1

    assert pick(screen.contractor, 22, check)
    assert calls == ["emp", "con"]                              # استعلام واحد عند فتح النافذة
    assert screen.contractor.value() == 22 and screen.contractor.text() == "نابينا لمواد البناء"
    assert "حساب المقاول «نابينا لمواد البناء»" in screen.impact_label.text()
    assert pick(screen.supplier, 28) and pick(screen.worker, 41)
    assert calls == ["emp", "con", "sup", "wrk"]
    data = screen.collect()
    assert (data["contractor_id"], data["supplier_id"], data["worker_id"], data["company_employee_id"],
            data["project_id"]) == (22, 28, 41, None, None)


def test_project_popup_customer_and_clear(env, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    screen = make_screen(env)
    screen.new_record()

    def check(dialog):  # noqa: ANN001
        assert [t for _k, t in dialog.table.columns] == ["رقم المشروع", "اسم المشروع", "العميل"]
        dialog.search.setText("نائله")                          # البحث بالعميل
        assert [r["id"] for r in dialog.table.rows] == [37]
        dialog.search.setText("")

    assert pick(screen.project, 40, check)
    assert screen.project.text() == "5 - عمارة لولوه" and screen.customer_name.text() == "مشاريع بوناصر"
    assert screen.project.clear_button.isEnabled()
    screen.project.clear_button.click()                         # ✕ يمسح المشروع والعميل معه
    assert screen.project.value() is None and screen.project.text() == "" and screen.customer_name.text() == ""
    assert not screen.project.clear_button.isEnabled()
    assert pick(screen.project, 37) and screen.customer_name.text() == "الشيخه نائله"
    QTest.keyClick(screen.project.edit, Qt.Key_Delete)          # Delete يمسح أيضًا
    assert screen.project.value() is None and screen.customer_name.text() == ""
    opened = []
    monkeypatch.setattr(type(screen.project), "pick", lambda self: opened.append(self.kind) or False)
    QTest.mouseClick(screen.contractor.edit, Qt.LeftButton)     # النقر على النصّ يفتح البحث
    QTest.keyClick(screen.worker.edit, Qt.Key_Return)           # وEnter كذلك
    assert opened == ["con", "wrk"]


def test_deposit_disables_party_lookups(env):
    screen = make_screen(env)
    assert not screen.project.button.isEnabled() and not screen.contractor.button.isEnabled()   # عرض فقط
    screen.new_record()
    assert screen.contractor.button.isEnabled() and screen.worker.button.isEnabled()
    assert pick(screen.contractor, 18) and pick(screen.worker, 41)
    screen.deposit_button.click()
    for field in (screen.contractor, screen.supplier, screen.worker):
        assert not field.button.isEnabled() and not field.clear_button.isEnabled()
        assert field.value() is None and field.edit.placeholderText() == "— للمصروف فقط —"
        assert not field.pick()                                 # لا نافذة وهي معطَّلة
    assert not screen.employee.isEnabled() and screen.project.button.isEnabled()
    screen.expense_button.click()
    assert screen.contractor.button.isEnabled() and screen.contractor.edit.placeholderText() == ""


def test_export_print_and_pdf(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "bank.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.max_row == 6 and ws.cell(1, 3).value == "النوع"
    first = {ws.cell(1, c).value: ws.cell(2, c).value for c in range(1, ws.max_column + 1)}
    assert first["المبلغ"] == 500000 and first["العميل"] == "مشاريع بوناصر" and first["النوع"] == "إيداع"
    page = screen.print_html()
    assert "إشعار حركة بنك — إيداع" in page and "500,000.00" in page and "مدفوعات مشاريع عن دفعة أولى" in page
    pdf = env["tmp"] / "notice.pdf"
    screen.write_pdf(pdf)
    assert pdf.exists() and pdf.stat().st_size > 1000
    assert screen.pdf_name() == "إشعار حركة بنك 10 - إيداع.pdf"


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض البنك"})
    view = next(p["id"] for p in perms.repository.list_permissions() if p["permission_code"] == "bank.bank.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 10
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].create_transaction({"transaction_date": dt.date.today(), "is_expense": True, "amount": 1})
    with pytest.raises(PermissionDenied):
        env["service"].delete_transaction(10)
