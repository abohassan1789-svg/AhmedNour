"""اختبارات شاشة «رصيد أوّل المدّة للبنك» وخدمتها (المرحلة 8 — الشاشة 12) على قاعدة اختبار مؤقّتة.

* سجلّ واحد (``TCACHAW1``): التاريخ والمبلغ، و«تعديل» و«حفظ» فقط كالأكسس.
* الحساب كالأكسس (``UUHissapBank``): يدخل الرصيد كشف البنك «رصيد أول المدة» إذا كان أكبر من صفر فقط.
* معاينة فورية للبطاقات في «تعديل»، وتنبيه المبلغ الصفر، وتنبيه السطور التي قبل تاريخ الرصيد.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.bank_opening_service import (
    AMOUNT_REQUIRED,
    COUNTED_TEXT,
    DATE_REQUIRED,
    NOT_COUNTED_TEXT,
    WARN_NOT_COUNTED,
    BankOpeningService,
)
from app.services.bank_service import BankService
from app.services.errors import BusinessError, ConcurrentEditError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.user_service import UserService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin
from tests.test_bank_screen import SEED

DAY = dt.date(2025, 1, 1)


@pytest.fixture()
def env(qapp, temp_db, monkeypatch):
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
    yield {"db": temp_db, "shown": shown, "asked": asked, "service": BankOpeningService(temp_db)}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.bank_opening_screen import BankOpeningScreen

    return BankOpeningScreen(BankOpeningService(env["db"]))


# ---- الخدمة -------------------------------------------------------------------
def test_registered_with_view_edit_save():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "bank_opening_balance" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    base = "bank.bank_opening_balance"
    assert {f"{base}.view", f"{base}.edit", f"{base}.save"} <= codes
    assert f"{base}.create" not in codes and f"{base}.delete" not in codes      # «تعديل» و«حفظ» فقط كالأكسس
    assert FIELD_NAMES["opening_balance"] == "المبلغ" and FIELD_NAMES["balance_date"] == "التاريخ"


def test_get_statement_head_and_first_before(env):
    service = env["service"]
    record = service.get()
    assert (record["id"], record["opening_balance"], record["counted"], record["changed_by"]) == (6, 0, False, None)
    head = service.statement_head(3)        # الأحدث تاريخًا أوّلًا (طلب المستخدم 2026-12-09)، والرصيد على الكشف كلّه
    assert [r["number"] for r in head] == [1, 13, 12] and [r["balance"] for r in head] == [530500, 535500, 538500]
    assert [str(r["entry_date"])[:10] for r in head] == ["2026-02-10", "2026-02-03", "2026-02-01"]
    assert service.first_before(DAY) is None
    before = service.first_before(dt.date(2026, 1, 6))
    assert (before["count"], before["src"], before["ref_id"], before["kind"], before["amount"]) == (
        2, "DEP", 14, "إيداع", 80000)


def test_save_counts_only_when_positive(env):
    service, bank = env["service"], BankService(env["db"])
    service.save(6, {"balance_date": DAY, "opening_balance": "١٬٠٠٠"}, expected_version=1)
    a = bank.account_summary()
    assert (a["opening"], a["depit"], a["balance"], a["lines_count"]) == (1000, 581000, 531500, 9)
    first = bank.statement()[0]
    assert (first["src"], first["bian2"], first["depit"], first["entry_date"].date()) == (
        "OPEN", "رصيد أول المدة", 1000, DAY)
    record = service.get()
    assert record["counted"] and record["row_version"] == 2 and record["changed_by"] == ADMIN
    audit = env["db"].fetch_one("SELECT * FROM sec.audit_log WHERE entity = 'biz.bank_opening_balances'")
    assert audit["action"] == "update" and audit["record_label"] == "1,000.00 — 01/01/2025"
    service.save(6, {"balance_date": DAY, "opening_balance": 0}, expected_version=2)
    assert bank.account_summary()["balance"] == 530500 and bank.statement()[0]["src"] != "OPEN"
    assert env["db"].fetch_value("SELECT serial_no FROM biz.bank_opening_balances WHERE id = 6") == 0


def test_validations_warnings_and_concurrency(env):
    service = env["service"]
    with pytest.raises(BusinessError, match=DATE_REQUIRED):
        service.save(6, {"balance_date": None, "opening_balance": "5"})
    with pytest.raises(BusinessError, match=AMOUNT_REQUIRED):
        service.save(6, {"balance_date": DAY, "opening_balance": ""})
    with pytest.raises(BusinessError, match="لا يكون بالسالب"):
        service.save(6, {"balance_date": DAY, "opening_balance": "-5"})
    with pytest.raises(BusinessError, match="يجب أن يكون رقمًا"):
        service.save(6, {"balance_date": DAY, "opening_balance": "abc"})
    assert service.warnings({"opening_balance": "0"}) == [WARN_NOT_COUNTED]
    assert service.warnings({"opening_balance": "5"}) == [] and service.warnings({"opening_balance": "x"}) == []
    service.save(6, {"balance_date": DAY, "opening_balance": "5"}, expected_version=1)
    with pytest.raises(ConcurrentEditError):                      # جهاز آخر حفظ قبلك
        service.save(6, {"balance_date": DAY, "opening_balance": "7"}, expected_version=1)
    assert env["db"].fetch_value("SELECT opening_balance FROM biz.bank_opening_balances") == 5


def test_empty_table_creates_on_first_save(env):
    env["db"].execute("DELETE FROM biz.bank_opening_balances")
    service = env["service"]
    assert service.get() is None
    new_id = service.save(None, {"balance_date": DAY, "opening_balance": "250"})
    assert service.get()["id"] == new_id and service.get()["opening_balance"] == 250
    assert env["db"].fetch_value("SELECT action FROM sec.audit_log WHERE entity = 'biz.bank_opening_balances'") \
        == "create"


# ---- الشاشة -------------------------------------------------------------------
def test_screen_opens_on_the_record(env):
    screen = make_screen(env)
    assert screen.current_id == 6 and screen.mode == "view" and screen.mode_badge.text() == "عرض"
    assert screen.balance_date.value() == DAY and screen.amount.text() == "0.00"
    assert screen.status.text() == NOT_COUNTED_TEXT and screen.last_edit.text() == "— لم يُعدَّل من البرنامج بعد"
    assert not screen.amount.isEnabled() and not screen.balance_date.isEnabled()
    assert screen.new_button.isHidden() and screen.delete_button.isHidden() and screen.export_button.isHidden()
    assert screen.edit_button.isEnabled() and not screen.save_button.isEnabled()
    assert not screen.statement_button.isHidden() and screen.statement_button.isEnabled()
    assert screen.warning_label.isHidden() and "بتاريخ 01/01/2025" in screen.impact_label.text()
    assert (screen.opening_card.value.text(), screen.deposits_card.value.text(), screen.credit_card.value.text(),
            screen.balance_card.value.text()) == ("0.00", "580,000.00", "49,500.00", "530,500.00")
    assert screen.opening_card.sub.text() == "غير محتسب (ليس أكبر من صفر)"
    rows = screen.head_table.rows                                  # الأحدث تاريخًا أوّلًا (طلب المستخدم 2026-12-09)
    assert [r.get("number") for r in rows] == [1, 13, 12, 1, 1, 11] and not any(r.get("ghost") for r in rows)
    assert screen.shown_label.text().startswith("يُعرض 6 من 8") and not screen.more_button.isHidden()
    screen.more_button.click()
    rows = screen.head_table.rows                                  # سطر «رصيد أول المدة» مكانه بتاريخه (الأقدم ← آخرًا)
    assert len(rows) == 9 and screen.more_button.isHidden()
    assert rows[-1]["ghost"] and screen.head_table.item(8, 2).text() == "—" and rows[-2]["number"] == 14


def test_opening_the_record_is_one_query(env):
    screen = make_screen(env)
    db = env["db"]
    calls = []
    original = type(db)._run

    def counting(self, fn, query=None):  # noqa: ANN001
        calls.append(query)
        return original(self, fn, query)

    screen.balance_date.blockSignals(True)                          # دون تنبيه التاريخ (استعلامه منفصل)
    type(db)._run = counting
    try:
        assert screen.service.get()["id"] == 6
    finally:
        type(db)._run = original
    assert len(calls) == 1


def test_edit_live_preview_and_save(env):
    screen = make_screen(env)
    screen.edit_record()
    assert screen.mode == "edit" and screen.amount.isEnabled() and screen.amount.text() == "0"
    assert not screen.statement_button.isEnabled()
    screen.amount.setText("1,000")
    assert screen.status.text() == COUNTED_TEXT                     # معاينة فورية قبل الحفظ
    assert screen.opening_card.value.text() == "1,000.00" and screen.balance_card.value.text() == "531,500.00"
    assert screen.balance_card.sub.text().endswith("بعد الحفظ")
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"] and env["asked"] == []
    assert screen.amount.text() == "1,000.00" and screen.balance_card.value.text() == "531,500.00"
    assert screen.last_edit.text().startswith(f"{ADMIN} — ")
    screen.more_button.click()
    assert screen.head_table.rows[-1]["src"] == "OPEN" and not any(r.get("ghost") for r in screen.head_table.rows)
    assert env["db"].fetch_value("SELECT opening_balance FROM biz.bank_opening_balances") == 1000


def test_zero_amount_asks_and_date_warning(env, monkeypatch):
    screen = make_screen(env)
    screen.edit_record()
    screen.balance_date.set_value(dt.date(2026, 1, 6))
    assert not screen.warning_label.isHidden()
    assert "سطران تاريخها قبل" in screen.warning_label.text()
    assert "أقدمها: إيداع 14 بتاريخ 31/08/2025 (80,000.00)" in screen.warning_label.text()
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, text: env["asked"].append(text) and False)
    screen.save()                                                   # المبلغ صفر: تنبيه، ورفضه يُبقي التعديل
    assert screen.mode == "edit" and WARN_NOT_COUNTED in env["asked"][0]
    screen.amount.setText("")
    screen.save()
    assert screen.mode == "edit" and any(AMOUNT_REQUIRED in s for s in env["shown"])
    screen.cancel()
    assert screen.mode == "view" and screen.balance_date.value() == DAY and screen.warning_label.isHidden()


def test_conflict_keeps_edit(env):
    screen = make_screen(env)
    screen.edit_record()
    env["service"].save(6, {"balance_date": DAY, "opening_balance": "9"}, expected_version=1)
    screen.amount.setText("10")
    screen.save()
    assert screen.mode == "edit" and any("عُدِّل هذا السجلّ من جهاز آخر" in s for s in env["shown"])


def test_empty_table_edit_defaults_to_today(env):
    """الجدول فارغ ← «تعديل» يبدأ سجلًّا بتاريخ اليوم (طلب المستخدم 2026-12-07)."""
    env["db"].execute("DELETE FROM biz.bank_opening_balances")
    screen = make_screen(env)
    assert screen.current_id is None
    screen.edit_record()
    assert screen.mode == "edit" and screen.balance_date.value() == dt.date.today()


def test_statement_dialog_from_this_screen(env, monkeypatch):
    from app.ui.screens import bank_screen as mod

    monkeypatch.setattr(mod.BankStatementDialog, "exec", lambda self: 0)
    screen = make_screen(env)
    screen.show_statement()
    dialog = screen.statement_dialog
    assert dialog.table.rowCount() == 8 and "المتبقى: 530,500.00" in dialog.footer.text()
    assert dialog.print_button.isEnabled()


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض رصيد البنك"})
    view = next(p["id"] for p in perms.repository.list_permissions()
                if p["permission_code"] == "bank.bank_opening_balance.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 6 and screen.balance_card.value.text() == "530,500.00"
    assert not screen.edit_button.isEnabled() and screen.statement_button.isHidden()   # لا صلاحية على البنك
    with pytest.raises(PermissionDenied):
        env["service"].save(6, {"balance_date": DAY, "opening_balance": "1"})
