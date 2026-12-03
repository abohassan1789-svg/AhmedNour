"""اختبارات شاشة «الأعمال الإضافية للمشاريع» وخدمتها (المرحلة 8 — الشاشة 6) على قاعدة اختبار مؤقّتة.

* العميل = عميل المشروع دائمًا (كـ ``z2_AfterUpdate`` في الأكسس)، ولو أُرسل عميل آخر.
* حساب المشروع = القيمة + الأعمال الإضافية − حركات البنك للمشروع غير المصروفة (كشف حساب المشروع).
* العمل الإضافي يدخل حساب العميل (``UnionCus``) في شاشة العملاء.
* عدد الاستعلامات عند فتح سجلّ قليل (العمل على عدّة أجهزة وعبر Tailscale).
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
from app.services.customer_service import CustomerService
from app.services.errors import BusinessError, PermissionDenied
from app.services.extra_work_service import (
    AMOUNT_POSITIVE,
    AMOUNT_REQUIRED,
    PROJECT_MISSING,
    PROJECT_REQUIRED,
    ExtraWorkService,
)
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.user_service import UserService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.customers (id, customer_name) VALUES (16, 'مشاريع بوناصر'), (18, 'دكتور حسن المهندى');
INSERT INTO biz.projects (id, project_no, project_name, project_full_name, total_amount, customer_id, entry_date)
VALUES (44, 9, 'بوناصر الخاص', '9 - بوناصر الخاص', 0, 16, '2026-01-01'),
       (85, 50, 'كامب الدكتور رقم 2', '50 - كامب الدكتور رقم 2', 4100000, 18, '2026-01-05'),
       (90, 55, 'كراج سودرشن', '55 - كراج سودرشن', 2900000, 16, '2026-02-01');
INSERT INTO biz.project_extra_works (id, entry_date, customer_id, project_id, amount, description) VALUES
  (1, '2026-03-10', 16, 90, 1000, 'سور'),
  (2, '2026-04-01', 16, 44, 2500, 'مظلّة'),
  (3, '2026-05-01', 18, 85, 85000, 'سور خارجي وبوابة رئيسية');
INSERT INTO biz.bank_transactions (transaction_date, cheque_no, amount, project_id, customer_id, is_expense, description)
VALUES ('2026-02-01', 'تحويل', 3000000, 85, 18, false, NULL),
       ('2026-03-01', '836', 875000, 85, 18, false, 'دفعة'),
       ('2026-03-02', '1', 999, 85, 18, true, 'مصروف لا يدخل'),
       ('2026-02-05', 'تحويل', 2900000, 90, 16, false, NULL);
SELECT setval(pg_get_serial_sequence('biz.project_extra_works', 'id'), 3);
"""
# المشروع 85: القيمة 4,100,000 + الإضافي 85,000 − المدفوعات 3,875,000 (دفعتان) = 310,000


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
    yield {"db": temp_db, "shown": shown, "service": ExtraWorkService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.extra_works_screen import ExtraWorksScreen

    return ExtraWorksScreen(ExtraWorkService(env["db"]))


# ---- الخدمة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "extra_works" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    assert {"proj.extra_works.view", "proj.extra_works.print", "proj.extra_works.export"} <= codes
    assert FIELD_NAMES["amount"] == "القيمة" and FIELD_NAMES["entry_date"] == "التاريخ"


def test_project_account(env):
    a = env["service"].project_account(85)
    assert (a["value"], a["extra"], a["paid"], a["balance"]) == (4100000, 85000, 3875000, 310000)
    assert (a["extra_count"], a["payments_count"], a["customer_extra_count"]) == (1, 2, 1)
    assert a["customer_name"] == "دكتور حسن المهندى"
    empty = env["service"].project_account(None)
    assert empty["project_id"] is None and empty["balance"] == 0
    assert [w["id"] for w in env["service"].customer_works(16)] == [2, 1]          # الأحدث أوّلًا
    assert [p["amount"] for p in env["service"].project_payments(85)] == [875000, 3000000]
    rows = env["service"].project_statement(85)
    assert [r["kind"] for r in rows] == ["cost", "payment", "payment", "extra"] and rows[-1]["balance"] == 310000
    assert rows[-1]["text"] == "أعمال إضافية للمشروع عن :سور خارجي وبوابة رئيسية"


def test_customer_is_always_the_projects_customer(env):
    service = env["service"]
    new_id = service.create_work({"entry_date": dt.date(2026, 6, 1), "project_id": 85, "amount": "12,500",
                                  "description": " بوابة ", "customer_id": 16})          # عميل آخر يُتجاهل
    row = env["db"].fetch_one("SELECT * FROM biz.project_extra_works WHERE id = %s", [new_id])
    assert new_id == 4 and row["customer_id"] == 18 and row["amount"] == 12500 and row["description"] == "بوابة"
    service.update_work(new_id, {"entry_date": dt.date(2026, 6, 1), "project_id": 90, "amount": "12500"})
    assert env["db"].fetch_value("SELECT customer_id FROM biz.project_extra_works WHERE id = 4") == 16
    # ويدخل حساب العميل (UnionCus) في شاشة العملاء
    assert CustomerService(env["db"]).account_summary(16)["extra"] == 1000 + 2500 + 12500


def test_validations(env):
    service = env["service"]
    base = {"entry_date": dt.date(2026, 6, 1), "project_id": 85, "amount": "100"}
    with pytest.raises(BusinessError, match=PROJECT_REQUIRED):
        service.create_work({**base, "project_id": None})
    with pytest.raises(BusinessError, match=AMOUNT_REQUIRED):
        service.create_work({**base, "amount": " "})
    with pytest.raises(BusinessError, match=AMOUNT_POSITIVE):
        service.create_work({**base, "amount": "0"})
    with pytest.raises(BusinessError, match="رقمًا"):
        service.create_work({**base, "amount": "abc"})
    with pytest.raises(BusinessError, match="التاريخ مطلوب"):
        service.create_work({**base, "entry_date": None})
    with pytest.raises(BusinessError, match="150"):
        service.create_work({**base, "description": "x" * 151})
    with pytest.raises(BusinessError, match=re.escape(PROJECT_MISSING)):
        service.create_work({**base, "project_id": 999})
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.project_extra_works") == 3


# ---- الشاشة -------------------------------------------------------------------
def test_screen_opens_on_first_work(env):
    from PySide6.QtWidgets import QLabel

    screen = make_screen(env)
    assert screen.current_id == 1 and screen.number.text() == "1" and screen.position_label.text() == "1 من 3"
    assert screen.project.currentText() == "55 - كراج سودرشن" and screen.customer_name.text() == "مشاريع بوناصر"
    assert screen.amount.text() == "1,000.00" and screen.description.toPlainText() == "سور"
    labels = [w.text() for w in screen.findChildren(QLabel)]
    assert "اسم العميل" in labels and "اسم المالك" not in labels                 # قرار المستخدم 2026-12-02
    assert not screen.customer_name.isEnabled() or screen.customer_name.isReadOnly()
    assert screen.list_box.isHidden() and screen.mode_badge.text() == "عرض"
    assert screen.statement_button.text() == "📄 كشف حساب المشروع"


def test_account_panel_and_tabs(env):
    screen = make_screen(env)
    screen.go_last()
    assert screen.current_id == 3
    assert (screen.value_card.value.text(), screen.extra_card.value.text()) == ("4,100,000.00", "85,000.00")
    assert (screen.paid_card.value.text(), screen.paid_card.sub.text()) == ("3,875,000.00", "2 دفعة")
    assert screen.balance_card.value.text() == "310,000.00"
    assert [screen.tabs.tabText(i) for i in range(3)] == [
        "➕ الأعمال الإضافية للمشروع (1)", "👥 الأعمال الإضافية للعميل (1)", "💵 مدفوعات المشروع (2)"]
    assert screen.shown_labels["works"].text() == "يُعرض 1 من 1   ·   الإجمالي 85,000.00"
    assert screen.payments_table.rowCount() == 2


def test_show_more(env, monkeypatch):
    from app.ui.screens.extra_works_screen import ExtraWorksScreen

    monkeypatch.setattr(ExtraWorksScreen, "INITIAL_ROWS", {"works": 1, "customer": 1, "payments": 1})
    monkeypatch.setattr(ExtraWorksScreen, "MORE_STEP", 1)
    screen = make_screen(env)
    assert screen.customer_table.rowCount() == 1 and screen.shown_labels["customer"].text() == "يُعرض 1 من 2"
    screen.more_buttons["customer"].click()
    assert screen.customer_table.rowCount() == 2 and screen.more_buttons["customer"].isHidden()


def test_new_record_defaults_and_save(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.entry_date.value() == dt.date.today()
    assert screen.customer_name.text() == "" and screen.value_card.value.text() == "0.00"
    screen.save()
    assert screen.mode == "new" and any(PROJECT_REQUIRED in s for s in env["shown"])
    screen.project.setCurrentIndex(screen.project.findData(85))
    assert screen.customer_name.text() == "دكتور حسن المهندى"                   # تلقائي من المشروع
    assert screen.value_card.value.text() == "4,100,000.00"                       # حساب المشروع يتبعه فورًا
    screen.save()
    assert screen.mode == "new" and any(AMOUNT_REQUIRED in s for s in env["shown"])
    screen.amount.setText("٥٠٠٠")                                                  # أرقام عربية
    screen.description.setPlainText("مظلّة سيارات")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"] and screen.current_id == 4
    assert screen.position_label.text() == "4 من 4" and screen.extra_card.value.text() == "90,000.00"
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.project_extra_works' "
                                "AND entity_id = '4'")
    assert audit["action"] == "create" and "50 - كامب الدكتور رقم 2" in audit["record_label"]


def test_edit_changes_project_and_concurrency(env):
    screen = make_screen(env)
    screen.edit_record()
    assert screen.mode == "edit" and screen.amount.text() == "1000"               # في التعديل دون فواصل
    screen.project.setCurrentIndex(screen.project.findData(85))
    assert screen.customer_name.text() == "دكتور حسن المهندى"
    env["service"].update_work(1, {"entry_date": dt.date(2026, 3, 10), "project_id": 90, "amount": 1100})
    screen.save()                                                                  # جهاز آخر حفظ قبلك
    assert screen.mode == "edit" and any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])
    screen.cancel()
    assert screen.amount.text() == "1,100.00"
    screen.edit_record()
    screen.project.setCurrentIndex(screen.project.findData(85))
    screen.save()
    row = env["db"].fetch_one("SELECT project_id, customer_id FROM biz.project_extra_works WHERE id = 1")
    assert (row["project_id"], row["customer_id"]) == (85, 18)


def test_delete_moves_to_neighbour(env):
    screen = make_screen(env)
    screen.go_next()
    screen.delete()
    assert env["db"].fetch_value("SELECT COUNT(*) FROM biz.project_extra_works WHERE id = 2") == 0
    assert screen.current_id == 3 and screen.position_label.text() == "2 من 2"
    assert env["db"].fetch_value("SELECT action FROM sec.audit_log WHERE entity = 'biz.project_extra_works' "
                                 "ORDER BY id DESC LIMIT 1") == "delete"


def test_lookup_searches_every_column(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert dialog.width() >= 1100
        assert [t for _k, t in dialog.table.columns] == ["الرقم", "التاريخ", "المشروع", "العميل", "القيمة", "البيان"]
        dialog.search.setText("مظلّة")                          # بالبيان
        assert dialog.table.rowCount() == 1 and dialog.table.current_id() == 2
        dialog.search.setText("دكتور")                           # بالعميل
        assert dialog.table.current_id() == 3
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                     # F1
    assert captured and screen.current_id == 3 and screen.position_label.text() == "3 من 3"


def test_statement_dialog(env, monkeypatch):
    from app.ui.screens import suppliers_screen as mod

    monkeypatch.setattr(mod.TableDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.go_last()
    screen.show_statement()
    assert screen.statement_dialog.table.rowCount() == 4 and "310,000.00" in screen.statement_dialog.footer.text()
    assert "50 - كامب الدكتور رقم 2" in screen.statement_dialog.windowTitle()


def test_export_and_print(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "extra.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.max_row == 4 and ws.cell(1, 5).value == "العميل"
    last = {ws.cell(1, c).value: ws.cell(4, c).value for c in range(1, ws.max_column + 1)}
    assert last["القيمة"] == 85000 and last["المشروع"] == "50 - كامب الدكتور رقم 2"
    page = screen.print_html()
    assert "اسم العميل" in page and "مشاريع بوناصر" in page and "2,900,000.00" in page


def test_few_queries_per_record(env):
    """فتح سجلّ = استعلام للسجلّ + استعلام لحساب المشروع + ثلاثة للتبويبات (مهمّ عبر Tailscale)."""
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
    assert len(calls) <= 5


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض الأعمال الإضافية"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "proj.extra_works.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 1
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled() and screen.statement_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].create_work({"entry_date": dt.date.today(), "project_id": 85, "amount": 1})
    with pytest.raises(PermissionDenied):
        env["service"].delete_work(1)
