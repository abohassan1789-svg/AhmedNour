"""اختبارات شاشة «الإيصال» (سند صرف) وخدمتها والتفقيط (المرحلة 8 — الشاشة 13) على قاعدة اختبار مؤقّتة.

* الحقول كما في ``tbSanad``، ولا حساب للسند (لا يدخل أيّ كشف كالأكسس).
* رقم السند الجديد = ``DMax(number1) + 1``، ولا يتكرّر؛ و«مسحوب على» للشيك فقط؛ وتنبيه لشيك بلا «مسحوب على».
* «المبلغ كتابةً» = ``NoToTxt`` منقولة حرفيًّا + « لا غير» بعملة ``sd``.
* التنقّل بين السندات = استعلام واحد، والبطاقات والتبويبات ونوافذ البحث من قائمة السندات دون استعلامات.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.audit_service import FIELD_NAMES
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, ConcurrentEditError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.receipt_service import (
    AMOUNT_POSITIVE,
    DATE_REQUIRED,
    NUMBER_REQUIRED,
    PAID_TO_REQUIRED,
    WARN_CHEQUE_NO_BANK,
    ReceiptService,
)
from app.services.tafqit import amount_in_words, no_to_txt
from app.services.user_service import UserService
from app.ui.common import messages, print_choices
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin

SEED = """
INSERT INTO biz.company_info (id, name_ar, currency_name_1, currency_name_2) VALUES (1, 'مؤسسه', 'ريال قطرى', 'درهم');
INSERT INTO biz.payment_vouchers (id, voucher_no, voucher_date, amount, paid_to, payment_method, drawn_on, description)
VALUES
  (43, 1, '2025-09-20', 1900, 'حكيم عامر', 'نقدا', NULL, 'تسكير الحساب حتى تاريخه'),
  (76, 2, '2025-10-07', 30000, 'احمد عظيم الحاج', 'شيك', 'الدولى الاسلامى', 'جزء تحت حساب اعمال الكهرباء'),
  (84, 3, '2025-10-09', 5000, 'راتب محاسب', NULL, NULL, NULL),
  (90, 4, '2026-11-01', 2110, 'حسن لال', 'نقدا', NULL, 'راتب شهر 10-2026'),
  (95, 5, '2026-12-01', 2060, 'حسن لال', 'نقدا', NULL, 'راتب شهر 11-2026');
SELECT setval(pg_get_serial_sequence('biz.payment_vouchers', 'id'), 95);
"""
# 5 سندات = 41,070: نقدا 3 = 6,070 · شيك 1 = 30,000 · فارغ 1 = 5,000؛ و«حسن لال» 2 = 4,170.

QR, DIRHAM = "ريال قطرى", "درهم"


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
    monkeypatch.setattr(print_choices, "choices_path", lambda: tmp_path / "print_choices.json")
    monkeypatch.setattr(messages, "ask_save", lambda _p: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, text: asked.append(text) or True)
    monkeypatch.setattr(messages, "show_saved", lambda _p: shown.append("saved"))
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(str(exc)))
    monkeypatch.setattr(messages, "ask_conflict", lambda _p, exc: shown.append(str(exc)) or False)
    yield {"db": temp_db, "shown": shown, "asked": asked, "service": ReceiptService(temp_db), "tmp": tmp_path}
    SESSION.clear()


def make_screen(env):
    from app.ui.screens.receipt_screen import ReceiptScreen

    return ReceiptScreen(ReceiptService(env["db"]))


def choose(field, row_id):  # noqa: ANN001
    """اختيار من نافذة البحث المنبثقة كما يفعل المستخدم (نقر مزدوج على الصفّ)."""
    from app.ui.dialogs import lookup_dialog

    original = lookup_dialog.LookupDialog.exec

    def fake_exec(dialog):  # noqa: ANN001
        assert dialog.table.select_id(row_id)
        dialog._choose()
        return 1

    lookup_dialog.LookupDialog.exec = fake_exec
    try:
        return field.pick()
    finally:
        lookup_dialog.LookupDialog.exec = original


def count_queries(db, action):  # noqa: ANN001
    calls = []
    original = type(db)._run

    def counting(self, fn, query=None):  # noqa: ANN001
        calls.append(query)
        return original(self, fn, query)

    type(db)._run = counting
    try:
        action()
    finally:
        type(db)._run = original
    return calls


# ---- التفقيط (NoToTxt حرفيًّا) ----------------------------------------------------------
@pytest.mark.parametrize(("number", "text"), [
    (2060, "  ألفان وستون ريال قطرى"),
    (1980, "  ألف وتسعمائة وثمانون ريال قطرى"),
    (15, " خمسة عشر ريال قطرى"),
    (11, " إحدى عشر ريال قطرى"),
    (112, " مائة وإثنى عشر ريال قطرى"),
    (310000, " ثلاثمائة وعشرة ألف ريال قطرى"),          # كما تكتبها دالّة الأكسس
    (10000, " عشرة آلاف ريال قطرى"),
    (13400, " ثلاثة عشر ألف وأربعمائة ريال قطرى"),
    (1250000, "  مليون ومائتان وخمسون ألف ريال قطرى"),
    (2000000, "  مليونان ريال قطرى"),
    (21, " واحد وعشرون ريال قطرى"),
    (0.5, " خمسون درهم"),
    (100.25, " مائة ريال قطرى وخمسة وعشرون درهم"),
    (0, "صفر"),
    (-5, "يتبقى لكم خمسة ريال قطرى"),
])
def test_no_to_txt_is_access(number, text):
    assert no_to_txt(number, QR, DIRHAM) == text


def test_amount_in_words_suffix():
    assert amount_in_words(2060, QR, DIRHAM) == "  ألفان وستون ريال قطرى لا غير"
    assert no_to_txt(1e13, QR, DIRHAM) == ""


# ---- الخدمة -------------------------------------------------------------------
def test_registered_with_print_and_export():
    from app.ui.screen_registry import SCREEN_FACTORIES

    assert "receipt" in SCREEN_FACTORIES
    codes = {r["permission_code"] for r in reg.build_permission_rows()}
    base = "bank.receipt"
    assert {f"{base}.{a}" for a in ("view", "create", "edit", "save", "delete", "print", "export")} <= codes
    assert FIELD_NAMES["voucher_no"] == "رقم السند" and FIELD_NAMES["paid_to"] == "دفعنا إلى"
    assert FIELD_NAMES["payment_method"] == "نوع الدفع" and FIELD_NAMES["drawn_on"] == "مسحوب على"


def test_list_summary_and_groups(env):
    service = env["service"]
    rows = service.list_vouchers()
    assert [r["id"] for r in rows] == [43, 76, 84, 90, 95]                 # ترتيب ``id`` كالأكسس
    assert [r["method_text"] for r in rows] == ["نقدًا", "شيك", "غير محدّد", "نقدًا", "نقدًا"]
    s = service.summarize(rows)
    assert (s["count"], s["total"], s["cash_count"], s["cash_total"], s["cheque_total"], s["unset_count"],
            s["unset_total"], s["payees_count"], s["months_count"]) == (5, 41070, 3, 6070, 30000, 1, 5000, 4, 4)
    assert [r["id"] for r in service.payee_rows(rows, " حسن لال ")] == [95, 90]   # الأحدث أوّلًا
    payees = service.by_payee(rows)
    assert payees[0]["name"] == "احمد عظيم الحاج"
    hasan = next(p for p in payees if p["name"] == "حسن لال")
    assert (hasan["count"], hasan["total"], hasan["last_id"]) == (2, 4170, 95)
    months = service.by_month(rows)
    assert [m["month_text"] for m in months] == ["12/2026", "11/2026", "10/2025", "09/2025"]
    assert (months[2]["count"], months[2]["total"], months[2]["cheque_total"]) == (2, 35000, 30000)
    assert [d["description"] for d in service.descriptions(rows)][0] == "تسكير الحساب حتى تاريخه"
    assert service.next_number() == 6
    assert service.words("2,060") == "ألفان وستون ريال قطرى لا غير" and service.words("x") == ""


def test_create_update_delete_and_audit(env):
    service, db = env["service"], env["db"]
    new_id = service.create_voucher({"voucher_no": "6", "voucher_date": dt.date(2026, 12, 2), "paid_to": " حسن لال ",
                                     "amount": "١٬٥٠٠", "payment_method": "نقدا", "drawn_on": "لا يُحفظ",
                                     "description": "سلفة"})
    v = service.get_voucher(new_id)
    assert (v["voucher_no"], v["paid_to"], v["amount"], v["payment_method"], v["drawn_on"]) == (
        6, "حسن لال", 1500, "نقدا", None)                                # «مسحوب على» للشيك فقط
    service.update_voucher(new_id, {**v, "payment_method": "شيك", "drawn_on": "الدولى رقم 1"},
                           expected_version=v["row_version"])
    v2 = service.get_voucher(new_id)
    assert (v2["payment_method"], v2["drawn_on"], v2["row_version"]) == ("شيك", "الدولى رقم 1", 2)
    with pytest.raises(ConcurrentEditError):                       # جهاز آخر حفظ قبلك
        service.update_voucher(new_id, v2, expected_version=1)
    audit = db.fetch_all("SELECT action, record_label FROM sec.audit_log WHERE entity = 'biz.payment_vouchers' "
                         "ORDER BY id")
    assert [a["action"] for a in audit] == ["create", "update"]
    assert audit[0]["record_label"] == "سند 6 — 1,500.00 — حسن لال — 02/12/2026"
    service.delete_voucher(new_id, expected_version=2)
    assert service.get_voucher(new_id) is None
    # السجلّ الفارغ النوع يبقى فارغًا ما لم يُختر نوع
    v3 = service.get_voucher(84)
    service.update_voucher(84, {**v3, "amount": 5500}, expected_version=1)
    assert service.get_voucher(84)["payment_method"] is None


def test_validations_number_and_warnings(env):
    service = env["service"]
    base = {"voucher_no": 7, "voucher_date": dt.date(2026, 12, 2), "paid_to": "س", "amount": 10,
            "payment_method": "نقدا"}
    for change, message in (({"voucher_no": ""}, NUMBER_REQUIRED), ({"voucher_no": "0"}, "أكبر من صفر"),
                            ({"voucher_no": "2.5"}, "عددًا صحيحًا"), ({"voucher_date": None}, DATE_REQUIRED),
                            ({"paid_to": "  "}, PAID_TO_REQUIRED), ({"amount": "0"}, AMOUNT_POSITIVE),
                            ({"amount": "abc"}, "يجب أن يكون رقمًا"), ({"payment_method": "آجل"}, "نوع الدفع"),
                            ({"paid_to": "x" * 121}, "أطول من المسموح"), ({"description": "x" * 151}, "أطول")):
        with pytest.raises(BusinessError, match=message):
            service.create_voucher({**base, **change})
    with pytest.raises(BusinessError, match=r"رقم السند 5 مستخدم في سند آخر \(الرقم التالي المتاح: 6\)"):
        service.create_voucher({**base, "voucher_no": 5})
    v = service.get_voucher(90)
    with pytest.raises(BusinessError, match="رقم السند 1 مستخدم"):
        service.update_voucher(90, {**v, "voucher_no": 1}, expected_version=1)
    service.update_voucher(90, {**v, "description": "تعديل"}, expected_version=1)   # رقمه نفسه: لا تعارض
    assert service.warnings({"payment_method": "شيك", "drawn_on": " "}) == [WARN_CHEQUE_NO_BANK]
    assert service.warnings({"payment_method": "شيك", "drawn_on": "بنك"}) == []
    assert service.warnings({"payment_method": "نقدا"}) == []


# ---- الشاشة -------------------------------------------------------------------
def test_screen_opens_on_first_voucher(env):
    screen = make_screen(env)
    assert screen.current_id == 43 and screen.position_label.text() == "1 من 5"
    assert screen.voucher_no.text() == "1" and screen.paid_to.text() == "حكيم عامر"
    assert screen.amount.text() == "1,900.00" and screen.cash_button.isChecked()
    assert screen.words.text() == "ألف وتسعمائة ريال قطرى لا غير"
    assert screen.drawn_on.placeholderText() == "— للشيك فقط (البنك ورقم الشيك) —"
    assert screen.list_box.isHidden() and screen.mode_badge.text() == "عرض"
    assert screen.print_button.isEnabled() and "معاينة" in screen.print_button.toolTip()
    assert (screen.all_card.value.text(), screen.all_card.sub.text()) == (
        "41,070.00", "5 إيصالًا · 20/09/2025 – 01/12/2026")
    assert screen.method_card.value.text() == "💵 6,070.00 (3)"
    assert screen.method_card.sub.text() == "🏦 شيك 30,000.00 (1) · غير محدّد 5,000.00 (1)"
    assert [screen.tabs.tabText(i) for i in range(4)] == [
        "👤 إيصالات المستلم (1)", "🧾 آخر الإيصالات (5)", "👥 حسب المستلم (4)", "📅 حسب الشهر (4)"]


def test_navigation_is_one_query_and_record_cards(env):
    screen = make_screen(env)
    calls = count_queries(env["db"], screen.go_last)
    assert screen.current_id == 95 and len(calls) == 1
    assert screen.position_label.text() == "5 من 5" and screen.words.text() == "ألفان وستون ريال قطرى لا غير"
    assert screen.payee_card.title.text() == "إيصالات «حسن لال»"
    assert (screen.payee_card.value.text(), screen.payee_card.sub.text()) == ("4,170.00", "2 إيصالات · آخرها 01/12/2026")
    assert screen.month_card.title.text() == "إيصالات شهر 12-2026" and screen.month_card.value.text() == "2,060.00"
    assert [r["id"] for r in screen.payee_table.rows] == [95, 90] and screen.payee_table.current_id() == 95
    assert screen.latest_table.rows[0]["id"] == 95 and screen.latest_table.current_id() == 95
    screen.go_prev()
    screen.go_prev()                                                       # السند الفارغ النوع
    assert screen.current_id == 84 and not screen.cash_button.isChecked() and not screen.cheque_button.isChecked()


def test_cheque_shows_drawn_on(env):
    screen = make_screen(env)
    screen.go_next()
    assert screen.cheque_button.isChecked() and screen.drawn_on.text() == "الدولى الاسلامى"
    assert not screen.drawn_on.isEnabled()
    screen.edit_record()
    assert screen.drawn_on.isEnabled()
    screen.cash_button.click()                                             # نقدًا: «مسحوب على» يُمسح ويُعطَّل
    assert screen.drawn_on.text() == "" and not screen.drawn_on.isEnabled()
    screen.cancel()
    assert screen.drawn_on.text() == "الدولى الاسلامى" and screen.cheque_button.isChecked()


def test_new_voucher_defaults_popups_and_save(env):
    screen = make_screen(env)
    screen.new_record()
    assert screen.mode == "new" and screen.voucher_no.text() == "6"          # DMax + 1
    assert screen.voucher_date.value() == dt.date.today() and screen.cash_button.isChecked()
    assert screen.paid_to.edit.isEnabled() and not screen.drawn_on.isEnabled()
    calls = count_queries(env["db"], lambda: choose(screen.paid_to, "حسن لال"))   # من القائمة: دون استعلام
    assert calls == [] and screen.paid_to.text() == "حسن لال"
    assert screen.payee_card.value.text() == "4,170.00"                    # معاينة المستلم قبل الحفظ
    assert choose(screen.description, "راتب شهر 11-2026")
    screen.amount.setText("2000")
    assert screen.words.text() == "ألفان ريال قطرى لا غير"
    screen.save()
    assert env["shown"] == ["saved"] and screen.mode == "view"
    assert screen.position_label.text() == "6 من 6" and screen.voucher_no.text() == "6"
    row = env["db"].fetch_one("SELECT * FROM biz.payment_vouchers WHERE voucher_no = 6")
    assert (row["paid_to"], row["amount"], row["payment_method"], row["description"]) == (
        "حسن لال", 2000, "نقدا", "راتب شهر 11-2026")
    assert screen.all_card.value.text() == "43,070.00" and screen.payee_card.value.text() == "6,170.00"


def test_new_typed_name_and_errors(env):
    screen = make_screen(env)
    screen.new_record()
    screen.paid_to.setText("اسم جديد")
    screen.amount.setText("")
    screen.save()
    assert env["shown"] == ["المبلغ مطلوب."] and screen.mode == "new"
    screen.amount.setText("100")
    screen.voucher_no.setText("3")
    screen.save()
    assert "رقم السند 3 مستخدم" in env["shown"][-1] and screen.mode == "new"
    screen.voucher_no.setText("10")
    screen.save()
    assert env["shown"][-1] == "saved"
    assert env["db"].fetch_value("SELECT paid_to FROM biz.payment_vouchers WHERE voucher_no = 10") == "اسم جديد"


def test_cheque_without_bank_asks_first(env, monkeypatch):
    screen = make_screen(env)
    screen.new_record()
    screen.paid_to.setText("س")
    screen.amount.setText("50")
    screen.cheque_button.click()
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, text: env["asked"].append(text) or False)
    screen.save()
    assert WARN_CHEQUE_NO_BANK in env["asked"][-1] and screen.mode == "new"
    screen.drawn_on.setText("الدولى رقم 9")
    screen.save()
    assert screen.mode == "view" and env["db"].fetch_value(
        "SELECT drawn_on FROM biz.payment_vouchers WHERE id = %s", [screen.current_id]) == "الدولى رقم 9"


def test_edit_concurrency_and_delete(env):
    screen = make_screen(env)
    screen.go_last()
    screen.edit_record()
    assert screen.amount.text() == "2060"
    env["service"].update_voucher(95, {**env["service"].get_voucher(95), "amount": 1}, expected_version=1)
    screen.amount.setText("2100")
    screen.save()
    assert "عدّله" in env["shown"][-1] or "جهاز" in env["shown"][-1]
    screen.cancel()
    screen.delete()
    assert env["asked"][-1] == "هل تريد حذف السند؟"
    assert screen.current_id == 90 and screen.position_label.text() == "4 من 4"


def test_lookup_searches_every_column(env, monkeypatch):
    from app.ui.dialogs import lookup_dialog

    captured = {}

    def fake_exec(dialog):
        captured["dialog"] = dialog
        assert [t for _k, t in dialog.table.columns] == ["رقم السند", "التاريخ", "دفعنا إلى", "المبلغ", "نوع الدفع",
                                                         "مسحوب على", "وذلك عن"]
        dialog.search.setText("راتب شهر")
        assert [r["id"] for r in dialog.table.rows] == [90, 95]
        dialog.search.setText("الدولى")                                 # بـ«مسحوب على»
        assert dialog.table.current_id() == 76
        dialog.search.setText("غير محدّد")                              # بنوع الدفع
        assert dialog.table.current_id() == 84
        dialog._choose()
        return 1

    monkeypatch.setattr(lookup_dialog.LookupDialog, "exec", fake_exec)
    screen = make_screen(env)
    screen.lookup_shortcut.activated.emit()                                # F1
    assert captured and screen.current_id == 84 and screen.position_label.text() == "3 من 5"


def test_tabs_show_more_and_open(env, monkeypatch):
    from app.ui.screens.receipt_screen import ReceiptScreen

    monkeypatch.setattr(ReceiptScreen, "INITIAL_ROWS", {"payee": 1, "latest": 2, "payees": 1, "months": 1})
    screen = make_screen(env)
    assert screen.latest_table.rowCount() == 2 and screen.shown_labels["latest"].text() == "يُعرض 2 من 5"
    screen.more_buttons["latest"].click()
    assert screen.latest_table.rowCount() == 5 and screen.more_buttons["latest"].isHidden()
    assert screen.payees_table.rowCount() == 1 and not screen.payees_table.select_id("حسن لال")
    screen.more_buttons["payees"].click()
    assert screen.payees_table.rowCount() == 4 and screen.payees_table.select_id("حسن لال")
    screen._open_row(screen.payees_table)                                  # آخر سند لهذا الاسم
    assert screen.current_id == 95


def test_export(env):
    from openpyxl import load_workbook

    screen = make_screen(env)
    path = env["tmp"] / "receipts.xlsx"
    assert screen.export_to(path)
    ws = load_workbook(path).active
    assert ws.max_row == 6
    head = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    assert head == ["رقم السند", "التاريخ", "دفعنا إلى", "المبلغ", "المبلغ كتابةً", "نوع الدفع", "مسحوب على",
                    "وذلك عن"]
    first = {ws.cell(1, c).value: ws.cell(2, c).value for c in range(1, ws.max_column + 1)}
    assert first["المبلغ"] == 1900 and first["المبلغ كتابةً"] == "ألف وتسعمائة ريال قطرى لا غير"


def test_view_only_user(env):
    db = env["db"]
    perms = PermissionService(db)
    role = perms.create_role({"role_code": "V", "role_name_ar": "عرض الإيصال"})
    view = next(p["id"] for p in perms.repository.list_permissions() if p["permission_code"] == "bank.receipt.view")
    perms.save_role_permissions(role, {view: True})
    UserService(db, hasher=FAST).create_user({"username": "viewer", "role_id": role}, "pw")
    SESSION.clear()
    assert AuthService(db, hasher=FAST).login("viewer", "pw").ok
    screen = make_screen(env)
    assert screen.current_id == 43
    for button in (screen.new_button, screen.edit_button, screen.delete_button, screen.print_button,
                   screen.export_button):
        assert not button.isEnabled()
    assert screen.lookup_button.isEnabled()
    with pytest.raises(PermissionDenied):
        env["service"].create_voucher({"voucher_no": 9, "voucher_date": dt.date.today(), "paid_to": "س",
                                       "amount": 1})
    with pytest.raises(PermissionDenied):
        env["service"].delete_voucher(43)


# ---- الطباعة: سند الصرف بتصميم تقرير الأكسس sanadSup بالضبط (قرار المستخدم 2026-12-07) -----------------------
def test_print_voucher_html_and_choices(env, monkeypatch):
    from app.ui.common import html_print
    from app.ui.common import voucher_print as vp
    from app.ui.common.print_choices import PrintChoiceDialog
    from app.ui.screens import receipt_screen as rs

    screen = make_screen(env)
    screen.load(76)                                                         # شيك 30,000 مسحوب على «الدولى الاسلامى»
    page = screen.print_html()
    assert "سندصرف / Payment Voucher" in page and " NO:" in page
    assert "برايتن للتجارة والمقاولات" in page and "BARYTON TRADING CONTRACTING" in page   # ترويسة الأكسس نفسها
    assert "Tel:77744000-fax:44110023-P.X60961Doha-qaar" in page and "مؤسسه" not in page
    for text in ("احمد عظيم الحاج", "شيك", "الدولى الاسلامى", "30,000.00", "جزء تحت حساب اعمال الكهرباء",
                 "07-10-2025", "ثلاثون ألف ريال قطرى لا غير", "الحسابات/الادارة/", "Accounts/Management", "المستلم:"):
        assert text in page
    for _box, arabic, english in vp.LABEL_BOXES:                            # عناوين الأكسس السبعة دائمًا
        assert arabic in page and english in page
    # المواضع من التقرير: ‎40.5 + Left/20‎ و‎17.5 + Top/20‎ نقطة (مستطيل «المبلغ» في تصدير الأكسس 47.7, 132.7)
    assert "left:47.70pt;top:132.70pt;width:181.00pt;height:29.80pt" in page
    assert "left:40.50pt;top:46.30pt" in page and "frame" in page            # الإطار المنقّط
    assert "<table" not in page                                             # سند لا جدول بنود فيه
    dialog = PrintChoiceDialog(screen.print_choices(), locked_note="«المبلغ»")
    assert len(dialog.boxes) == 9 and all(b.isChecked() for b in dialog.boxes.values())
    assert not dialog.boxes["amount"].isEnabled() and dialog.boxes["paid_to"].isEnabled()
    pick = screen.print_choices()
    pick.set_shown({i.key for s in rs.PRINT_SECTIONS for i in s.items} - {"words", "drawn_on", "signatures", "voucher_date"})
    lean = screen.print_html(pick)                                          # الخانة تبقى فارغة في مكانها
    assert "ثلاثون ألف" not in lean and "الدولى الاسلامى" not in lean and "الحسابات/الادارة/" not in lean
    assert "07-10-2025" not in lean and "30,000.00" in lean and "احمد عظيم الحاج" in lean
    assert "مسحوباَ على:" in lean and "التاريخ:" in lean
    screen.load(43)                                                         # نقدًا: «نقدا» كما في الأكسس
    cash = screen.print_html()
    assert ">نقدا<" in cash and "نقدًا" not in cash and "ألف وتسعمائة ريال قطرى لا غير" in cash
    screen.load(84)                                                         # سند بلا طريقة دفع ولا بيان
    bare = screen.print_html()
    assert "راتب محاسب" in bare and "5,000.00" in bare and "وذلك عبارة عن" in bare
    assert screen.pdf_name() == "سند صرف 3.pdf"
    pdf = env["tmp"] / "voucher.pdf"
    assert html_print.html_to_pdf(screen.print_html(), pdf) == 1
    calls = []
    monkeypatch.setattr(html_print, "preview_pdf", lambda title, page: calls.append(title))
    monkeypatch.setattr(PrintChoiceDialog, "exec", lambda self: self.preview_button.click() or 1)
    screen.print_button.click()
    assert calls == ["سند صرف 3"]


def test_print_voucher_pdf_and_print_actions(env, monkeypatch):
    from app.ui.common import html_print
    from app.ui.common.print_choices import PRINT, PrintChoiceDialog

    screen = make_screen(env)
    got = []
    monkeypatch.setattr(html_print, "save_pdf_dialog", lambda parent, title, page, name=None: got.append(("pdf", name)))
    monkeypatch.setattr(html_print, "print_dialog", lambda parent, title, page: got.append(("print", title)))
    for button in ("pdf_button", "print_button"):
        monkeypatch.setattr(PrintChoiceDialog, "exec", lambda self, b=button: getattr(self, b).click() or 1)
        screen.print_button.click()
    assert got == [("pdf", "سند صرف 1.pdf"), ("print", "سند صرف 1")]
    assert PRINT == "print"
    monkeypatch.setattr(PrintChoiceDialog, "exec", lambda self: 0)
    screen.print_button.click()
    assert len(got) == 2
    screen.new_button.click()                                               # أثناء «جديد» لا طباعة
    assert not screen.print_button.isEnabled()

def test_tables_newest_date_first_not_by_number():
    """طلب المستخدم 2026-12-09: جداول الشاشة بالأحدث تاريخًا دائمًا — لا برقم السند (ثمّ الأحدث إدخالًا في اليوم نفسه)."""
    import datetime as _dt

    from app.services.receipt_service import ReceiptService

    rows = [{"id": 1, "voucher_date": _dt.date(2026, 12, 5), "paid_to": "أ"},
            {"id": 2, "voucher_date": _dt.date(2026, 12, 4), "paid_to": "أ"},
            {"id": 3, "voucher_date": _dt.date(2026, 12, 1), "paid_to": "ب"},
            {"id": 4, "voucher_date": _dt.date(2026, 12, 5), "paid_to": "أ"},
            {"id": 5, "voucher_date": None, "paid_to": "أ"}]
    assert [r["id"] for r in ReceiptService.newest_first(rows)] == [4, 1, 2, 3, 5]
    assert [r["id"] for r in ReceiptService.payee_rows(rows, "أ")] == [4, 1, 2, 5]
