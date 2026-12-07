"""اختبارات شاشة «العمال» وخدمتها (المرحلة 8 — الشاشة 9) على قاعدة اختبار مؤقّتة.

البيانات التجريبية مبنيّة لتختبر **حساب العامل كما في ``UnionWorker`` في الأكسس**:
* المدين = بنود حركاته «أجل» و«نقدى» (والحركة بنوع دفع آخر لا تدخل).
* الدائن = «قيمة الدفعة» لحركاته «نقدى» + حركات البنك للعامل (``worker_id`` = ``N3amelHis``) التي هي **مصروف**
  (والإيداع لا يدخل، و«عامل الشركة» ``company_employee_id`` = ``N3amel`` لا يدخل لأنّه من جدول الموظفين).
* «حسب المشروع» = الاتحاد نفسه مجمَّعًا حسب مشروع كلّ حركة (وسداد النقدي بلا مشروع).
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
from app.services.user_service import UserService
from app.services.worker_service import NAME_EXISTS, NAME_REQUIRED, WorkerService
from app.ui.common import messages
from tests.date_helpers import clear_dates, dates_are_today
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.voucher_types (id, type_name) VALUES (1, 'صرف'), (2, 'قبض');
INSERT INTO biz.workers (id, worker_name, id_number, phone) VALUES
  (39, 'محمد سليم ومجموعته', NULL, 0), (53, 'بنجابى سيراميك', NULL, 0),
  (60, 'راشد الحداد', 'W-60', 55123456), (65, 'قمر هندى', NULL, 0);
INSERT INTO biz.company_employees (id, employee_name) VALUES (60, 'موظف بالرقم نفسه');
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر');
INSERT INTO biz.projects (id, project_no, project_name, total_amount, customer_id) VALUES
  (40, 5, 'عمارة لولوه', 0, 16), (91, 56, 'كراج بوعبدالعزيز', 0, 16);
INSERT INTO biz.project_units (id, project_id, unit_name) VALUES (1, 40, 'الدور الأول');
INSERT INTO biz.worker_account_entries (id, invoice_ref, invoice_date, worker_id, invoice_type, payment_type,
                                        cheque_no, amount_paid) VALUES
  (201, '0', '2026-02-07', 60, 'حساب عمال', 'أجل', NULL, 0),
  (202, '0', '2026-03-10', 60, 'حساب عمال', 'نقدى', 'تحويل', 6520),
  (203, '0', '2026-05-11', 60, 'حساب عمال', 'أجل', NULL, 0),
  (204, '0', '2026-06-01', 60, 'حساب عمال', NULL, NULL, 0),
  (205, '0', '2026-01-01', 39, 'حساب عمال', 'أجل', NULL, 0),
  (206, '0', '2026-01-05', NULL, 'حساب عمال', 'أجل', NULL, 0);
INSERT INTO biz.worker_account_lines (entry_id, item_name, quantity, price, project_id, customer_id, unit_id)
VALUES (201, 'أعمال بلاط', 2, 10000, 40, 16, 1), (201, 'تمديدات', 1, 150, 40, 16, 0),
       (202, 'صيانة', 1, 6520, 40, 16, 0),
       (203, 'دفعة 30%', 1, 13500, 91, 16, 0), (203, 'دفعة 70%', 1, 31500, 91, 16, 0),
       (204, 'خارج الحساب', 1, 999, 91, 16, 0),
       (205, 'يوميات', 1, 500, 0, 0, 0);
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, project_id, worker_id, company_employee_id,
                                   customer_id, is_expense, description)
VALUES ('2026-02-08', '2396', 20150, 0, 60, 0, 0, true, NULL),
       ('2026-05-12', '2473', 13500, 91, 60, 0, 16, true, 'دفعه عن كراج بوعبدالعزيز'),
       ('2026-05-13', '2474', 777, 91, 60, 0, 16, false, 'إيداع لا يدخل'),
       ('2026-05-14', '2475', 5000, 91, 0, 60, 16, true, 'عامل الشركة لا يدخل'),
       ('2026-07-01', '9', 25000, 0, 65, 0, 0, true, NULL);
SELECT setval(pg_get_serial_sequence('biz.workers', 'id'), (SELECT MAX(id) FROM biz.workers));
"""
# العامل 60: المدين 20,150 (أجل 201) + 6,520 (نقدى 202) + 45,000 (أجل 203) = 71,670 — والحركة 204 بلا نوع دفع لا تدخل
# الدائن: سداد النقدي 6,520 + دفعات البنك 20,150 + 13,500 = 40,170 (والإيداع 777 و«عامل الشركة» 5,000 لا يدخلان)
# ← الرصيد 31,500 · حسب المشروع: 91 = 45,000 − 13,500 = 31,500 · 40 = 26,670 · بدون مشروع = −26,670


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
    yield {"db": temp_db, "shown": shown, "service": WorkerService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.workers_screen import WorkersScreen

    return WorkersScreen(WorkerService(env["db"]))


def open_worker_60(screen):
    screen.go_next()
    screen.go_next()
    assert screen.current_id == 60


# ---- الخدمة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "workers" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"wrk.workers.view", "wrk.workers.print", "wrk.workers.export"} <= codes
    assert FIELD_NAMES["worker_name"] == "اسم العامل"


def test_count_text():
    from app.ui.screens.workers_screen import count_text

    words = ("بند", "بنود", "بندًا")
    assert [count_text(n, *words) for n in (0, 1, 2, 3, 10, 11, 26, 100, 103)] == [
        "0 بند", "1 بند", "2 بند", "3 بنود", "10 بنود", "11 بندًا", "26 بندًا", "100 بند", "103 بنود"]


def test_account_matches_unionworker(env):
    a = env["service"].account_summary(60)
    assert (a["credit_debit"], a["cash_debit"], a["debit"]) == (65150.0, 6520.0, 71670.0)
    assert (a["cash_paid"], a["bank_paid"], a["balance"]) == (6520.0, 33650.0, 31500.0)
    assert (a["invoices_count"], a["lines_count"], a["cash_paid_count"], a["bank_count"]) == (4, 5, 1, 2)
    assert (a["payments_count"], a["groups_count"]) == (3, 3)
    by_kind = {r["id"]: r for r in a["breakdown"]}
    assert (by_kind["credit_invoice"]["count"], by_kind["credit_invoice"]["invoices"]) == (4, 2)
    assert by_kind["cash_paid"]["credit"] == 6520.0 and by_kind["bank"]["last_date"].date() == dt.date(2026, 5, 12)
    assert env["service"].account_summary(65)["balance"] == -25000.0          # دفعة بنك بلا حركات
    empty = env["service"].account_summary(53)
    assert (empty["debit"], empty["balance"], empty["groups_count"]) == (0.0, 0.0, 0)


def test_tabs_data(env):
    service = env["service"]
    entries = service.entries(60)
    assert [r["id"] for r in entries] == [204, 203, 202, 201]                  # الأحدث أوّلًا
    assert (entries[1]["lines_total"], entries[1]["lines_count"], entries[1]["projects"]) == (
        45000.0, 2, "كراج بوعبدالعزيز")
    assert entries[2]["amount_paid"] == 6520.0 and len(service.entries(60, 2)) == 2
    lines = service.entry_lines(201)
    assert lines[0]["unit_name"] == "الدور الأول" and lines[0]["customer_name"] == "مشاريع بوناصر"
    payments = service.payments(60)
    assert [(p["kind_name"], p["amount"]) for p in payments] == [
        ("دفعة بنك", 13500.0), ("سداد حركة نقدية", 6520.0), ("دفعة بنك", 20150.0)]
    assert payments[1]["cheque_no"] == "حركة رقم 202" and payments[1]["description"] == "سداد قيمة فاتورة رقم : 202"
    assert payments[2]["project_name"] == "بدون مشروع" and payments[0]["description"] == "دفعه عن كراج بوعبدالعزيز"
    projects = service.by_project(60)
    assert [(p["project_name"], p["balance"]) for p in projects] == [
        ("كراج بوعبدالعزيز", 31500.0), ("عمارة لولوه", 26670.0), ("بدون مشروع", -26670.0)]
    assert sum(p["balance"] for p in projects) == 31500.0


def test_statement_texts_as_unionworker(env):
    service = env["service"]
    rows = service.statement(60)
    assert len(rows) == 8 and rows[-1]["balance"] == 31500.0
    assert [r["type_name"] for r in rows[:3]] == ["حساب عمال", "حساب عمال", "دفعات عمال"]
    assert rows[2]["text"] == "دفعات عمال :" and rows[0]["unit_name"] == "الدور الأول"
    assert rows[-1]["text"] == "دفعات عمال : دفعه عن كراج بوعبدالعزيز"        # بيان البنك مرّة واحدة
    assert rows[4]["text"] == "سداد قيمة فاتورة رقم : 202" and rows[4]["quantity"] is None
    assert rows[4]["project_name"] == "—"
    by_project = service.statement(60, project_id=91)
    assert len(by_project) == 3 and by_project[-1]["balance"] == 31500.0
    march = service.statement(60, date_from=dt.date(2026, 3, 1), date_to=dt.date(2026, 3, 31))
    assert len(march) == 2 and march[-1]["balance"] == 0.0


# ---- الشاشة -------------------------------------------------------------------
def test_screen_opens_on_first_worker(env):
    from PySide6.QtWidgets import QGroupBox, QLabel

    screen = make_screen(env)
    assert screen.current_id == 39 and screen.worker_name.text() == "محمد سليم ومجموعته"
    assert screen.position_label.text() == "1 من 4" and screen.mode_badge.text() == "عرض"
    labels = [w.text() for w in screen.findChildren(QLabel)]
    assert "العمال" in labels and any("اسم العامل" in t for t in labels)
    assert not any("المقاول" in t or "العميل" in t for t in labels)
    assert {b.title() for b in screen.findChildren(QGroupBox)} >= {"بيانات العامل", "حساب العامل"}
    assert screen.list_box.isHidden() and not screen.worker_name.isEnabled()
    assert not any(b.isHidden() for b in (screen.lookup_button, screen.print_button, screen.export_button))


def test_account_panel_and_tabs(env):
    screen = make_screen(env)
    open_worker_60(screen)
    assert screen.phone.text() == "55123456" and screen.id_number.text() == "W-60"
    assert (screen.debit_card.title.text(), screen.cash_card.title.text(), screen.bank_card.title.text()) == (
        "إجمالي حساب العامل", "المدفوع نقدًا مع الحركات", "دفعات البنك")
    assert (screen.debit_card.value.text(), screen.debit_card.sub.text()) == ("71,670.00", "4 حركات · 5 بنود")
    assert (screen.cash_card.value.text(), screen.cash_card.sub.text()) == ("6,520.00", "1 حركة نقدية")
    assert (screen.bank_card.value.text(), screen.bank_card.sub.text()) == ("33,650.00", "2 دفعة")
    assert screen.balance_card.value.text() == "31,500.00"
    assert [screen.tabs.tabText(i) for i in range(4)] == [
        "🧾 حركات حساب العامل (4)", "💵 الدفعات (3)", "🏗 حسب المشروع (3)", "⚖ ملخّص الحساب"]
    assert screen.invoices_table.item(0, 6).text() == "—" and screen.invoices_table.item(2, 6).text() == "6,520.00"
    assert screen.payments_table.horizontalHeaderItem(2).text() == "رقم الشيك / الحركة"
    assert screen.shown_labels["invoices"].text() == "يُعرض 4 من 4"
    assert all(b.isHidden() for b in screen.more_buttons.values())
    assert screen.summary_table.rowCount() == 4 and screen.summary_table.item(0, 1).text() == "4 بنود في 2 حركة"
    assert screen.summary_table.item(0, 0).text() == "حساب عمال أجل"
    assert "إجمالي حساب العامل 71,670.00" in screen.summary_note.text() and "31,500.00" in screen.summary_note.text()


def test_show_more(env, monkeypatch):
    from app.ui.screens.workers_screen import WorkersScreen

    monkeypatch.setattr(WorkersScreen, "INITIAL_ROWS", {"invoices": 1, "payments": 1, "projects": 1})
    monkeypatch.setattr(WorkersScreen, "MORE_STEP", 2)
    screen = make_screen(env)
    open_worker_60(screen)
    assert screen.invoices_table.rowCount() == 1 and screen.shown_labels["invoices"].text() == "يُعرض 1 من 4"
    screen.more_buttons["invoices"].click()
    assert screen.invoices_table.rowCount() == 3 and not screen.more_buttons["invoices"].isHidden()
    screen.more_buttons["invoices"].click()
    assert screen.invoices_table.rowCount() == 4 and screen.more_buttons["invoices"].isHidden()
    screen.more_buttons["projects"].click()
    assert screen.projects_table.rowCount() == 3
    screen.go_next()
    screen.go_prev()                                         # عامل آخر ثم العودة: العدد الأوّل
    assert screen.invoices_table.rowCount() == 1
    page = screen.print_html()                               # الطباعة بكلّ الحساب
    assert "حركات حساب العامل (4)" in page and "الدفعات (3)" in page and "31,500.00" in page
    assert "بيانات العامل" in page and "راشد الحداد" in page and "المقاول" not in page


def test_statement_dialog_and_lines(env, monkeypatch):
    from app.ui.screens import suppliers_screen as mod

    monkeypatch.setattr(mod.TableDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    open_worker_60(screen)
    screen.show_statement()
    dialog = screen.statement_dialog
    assert dates_are_today(dialog)                          # افتراضيًّا اليوم (طلب 2026-12-07)
    clear_dates(dialog)                                     # كلّ الحركات
    assert dialog.windowTitle() == "كشف حساب عامل — راشد الحداد"
    assert dialog.table.rowCount() == 8 and "المتبقّي: 31,500.00" in dialog.footer.text()
    assert "إجمالي حساب العامل: 71,670.00" in dialog.footer.text()
    assert dialog.table.item(0, 1).text() == "07/02/2026" and dialog.table.item(0, 9).text() == "20,000.00"
    dialog.project.setCurrentIndex(dialog.project.findData(91))
    dialog.reload()
    assert dialog.table.rowCount() == 3
    dialog.clear_filters()
    dialog.date_from.set_value(dt.date(2026, 3, 1))
    dialog.date_to.set_value(dt.date(2026, 3, 31))
    dialog.reload()
    assert dialog.table.rowCount() == 2 and "المتبقّي: 0.00" in dialog.footer.text()
    screen.projects_table.select_index(1)                    # نقر مزدوج على مشروع = كشفه
    screen.show_project_statement()
    clear_dates(screen.statement_dialog)
    assert screen.statement_dialog.project.currentData() == 40 and screen.statement_dialog.table.rowCount() == 3
    screen.invoices_table.select_index(3)                    # نقر مزدوج على حركة = بنودها
    screen.show_invoice_lines()
    assert screen.lines_dialog.table.rowCount() == 2 and "حركة رقم 201" in screen.lines_dialog.windowTitle()
    assert "إجمالي الحركة: 20,150.00" in screen.lines_dialog.footer.text()


def test_create_validations_and_audit(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.debit_card.value.text() == "0.00"
    screen.save()
    assert screen.mode == "new" and NAME_REQUIRED in env["shown"]
    screen.worker_name.setText(" راشد الحداد ")
    assert screen.name_warning.text() == "⚠ اسم العامل موجود من قبل"      # تحقّق فوري
    screen.save()
    assert screen.mode == "new" and NAME_EXISTS in env["shown"]
    screen.worker_name.setText("سامي ومجموعته")
    assert screen.name_warning.text() == ""
    screen.phone.setText("05-551")
    screen.email.setText("bad")
    screen.save()
    assert screen.mode == "new" and any("الإيميل" in s for s in env["shown"])
    screen.email.setText("a@b.qa")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    row = env["db"].fetch_one("SELECT * FROM biz.workers WHERE id = %s", [screen.current_id])
    assert screen.current_id == 66 and row["worker_name"] == "سامي ومجموعته" and row["phone"] == 5551
    assert screen.position_label.text() == "5 من 5"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.workers' AND entity_id = '66'")
    assert audit["action"] == "create" and audit["record_label"] == "سامي ومجموعته"
    assert audit["entity_label"] == "عامل"


def test_edit_concurrency(env):
    screen = make_screen(env)
    screen.go_last()
    assert screen.current_id == 65
    screen.edit_record()
    screen.license_no.setText("L-9")
    env["service"].update_worker(65, {"worker_name": "قمر هندي"})              # جهاز آخر
    screen.save()
    assert screen.mode == "edit" and screen.license_no.text() == "L-9"
    assert any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.worker_name.text() == "قمر هندي"
    screen.edit_record()
    screen.license_no.setText("L-9")
    screen.save()
    entry = env["db"].fetch_one("SELECT details FROM sec.audit_log WHERE entity = 'biz.workers' "
                                "AND action = 'update' ORDER BY id DESC LIMIT 1")
    assert entry["details"]["changed"] == ["license_no"]
    with pytest.raises(BusinessError, match=NAME_EXISTS):
        env["service"].update_worker(65, {"worker_name": "راشد الحداد"})


def test_delete_blocked_when_used(env):
    screen = make_screen(env)
    open_worker_60(screen)
    screen.delete()
    assert screen.current_id == 60
    assert any("لا يمكن حذف العامل «راشد الحداد» لأنّ له 4 حركة حساب و3 حركة بنك" in s for s in env["shown"])
    with pytest.raises(BusinessError, match="1 حركة حساب"):
        env["service"].delete_worker(39)
    with pytest.raises(BusinessError, match="1 حركة بنك"):
        env["service"].delete_worker(65)


def test_delete_free_worker_moves_to_neighbour(env):
    screen = make_screen(env)
    screen.go_next()
    assert screen.current_id == 53
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.workers WHERE id = 53") == 0
    assert screen.current_id == 60 and screen.position_label.text() == "2 من 3"
    assert env["db"].fetch_value("SELECT action FROM sec.audit_log WHERE entity = 'biz.workers' "
                                 "ORDER BY id DESC LIMIT 1") == "delete"


def test_lookup_dialog_wide_and_searches_every_column(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["رقم العامل", "اسم العامل", "رقم الهوية", "الهاتف"]
        assert "العامل" in dialog.search.placeholderText()
        dialog.search.setText("W-60")                         # برقم الهوية
        assert dialog.table.rowCount() == 1 and dialog.table.current_id() == 60
        dialog.search.setText("55123456")                     # بالهاتف
        assert dialog.table.current_id() == 60
        dialog.search.setText("قمر")                           # بالاسم
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                  # F1
    assert captured and screen.current_id == 65 and screen.position_label.text() == "4 من 4"


def test_export_and_print(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "workers.xlsx"
    assert screen.export_to(path)
    assert "صُدِّر 4 عاملًا." in env["shown"]
    ws = load_workbook(path).active
    assert ws.cell(1, 2).value == "اسم العامل" and ws.max_row == 5
    third = {ws.cell(1, c).value: ws.cell(4, c).value for c in range(1, ws.max_column + 1)}
    assert third["اسم العامل"] == "راشد الحداد" and third["الرصيد"] == 31500
    assert third["إجمالي حساب العامل"] == 71670 and third["عدد الحركات"] == 4
    assert third["دفعات البنك"] == 33650 and third["المدفوع نقدًا"] == 6520
    fourth = {ws.cell(1, c).value: ws.cell(5, c).value for c in range(1, ws.max_column + 1)}
    assert fourth["الرصيد"] == -25000
    page = screen.print_html()
    assert "محمد سليم ومجموعته" in page and "500.00" in page


def test_few_queries_per_record(env):
    """فتح عامل = استعلام للعامل + استعلام لحسابه كلّه + ثلاثة للتبويبات (مهمّ عبر Tailscale)."""
    screen = make_screen(env)
    screen.go_next()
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
    assert screen.current_id == 60 and len(calls) <= 5


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض العمال"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "wrk.workers.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 39
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].create_worker({"worker_name": "x"})
    with pytest.raises(PermissionDenied):
        env["service"].delete_worker(53)
    with pytest.raises(PermissionDenied):                     # صلاحية العمّال لا تفتح المقاولين
        from app.services.contractor_service import ContractorService
        ContractorService(db).list_contractors()
