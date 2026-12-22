"""الواجهة الرئيسية: تُبنى النافذة، وكلّ بند في القائمة موجود، والقائمة حسب الصلاحيات، وتُفتح الشاشات
المسجَّلة فعلًا، والباقي «قيد الإنشاء»، والإغلاق من «تسجيل الخروج» فقط (مع تسجيل وقت الخروج)."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt

from PySide6.QtWidgets import QWidget

from app import APP_NAME
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services.navigation_service import menu_tree
from app.ui import main_window as mw

# التوزيع المعتمد من المستخدم (القسم 2-ب في الخطّة) — أسماء أزرار Main في الأكسس حرفيًّا.
EXPECTED_MENU = {
    # قرار المستخدم (2026-12-02): قسم «لوحة المؤشرات» بعد «الرئيسية» فيه لوحتان كأزرار التقارير.
    "لوحة المؤشرات": ["داشبورد 1", "داشبورد 2"],
    "المشاريع": ["العملاء", "المشاريع", "أعمال إضافية", "أرباح المشاريع", "التقرير التفصيلي للمشروع"],
    "المشتريات": ["فاتورة شراء", "الموردين", "أصناف المشتريات"],
    "المقاولين": ["المقاولين", "عقود مقاولي الباطن"],
    "العمال": ["العمال", "حساب العمال"],
    "البنك": ["البنك", "رصيد أول للمدة للبنك", "الإيصال"],
    # قرار المستخدم (2026-12-02): كلّ تقرير زرّ مستقلّ في القسم — بأسماء نموذج Reports في الأكسس.
    "التقارير": ["تقرير المشتريات", "تقرير عقود المقاولين", "تقرير حساب العمالة اليومية",
                 "كشف حساب مورد", "كشف حساب مقاول", "كشف حساب عامل",
                 "كشف حساب بنك", "كشف حساب عميل", "إجمالى مشاريع العملاء"],
    "العقارات": ["عملاء العقارات", "تكويد العقارات", "عقود إيجار العقارات", "التذكيرات والإشعارات",
                 "تقرير الإيجارات", "تقرير الإشعارات", "جرس الإشعارات",
                 "إعدادات العقارات"],          # المرحلة 11 — قسم مستقلّ تحت خطّ فاصل
    "النظام والصلاحيات": ["المستخدمون", "مجموعات الصلاحيات", "صلاحيات المستخدم", "سجلّ الدخول",
                          "سجلّ التعديلات", "النسخ الاحتياطي"],
}


USER = {"id": 7, "username": "manager", "full_name": "مدير النظام", "job_title": "المدير",
        "is_admin": True, "full_access": True}


class FakeAuth:
    """بديل AuthService: لا قاعدة بيانات."""

    def __init__(self):
        self.logged_out = 0

    def current_user_photo(self):
        return None

    def logout(self):
        self.logged_out += 1
        SESSION.clear()


@pytest.fixture
def window(qapp, monkeypatch):
    messages: list[tuple[str, str]] = []
    monkeypatch.setattr(mw, "_info", lambda _parent, title, text, *_a: messages.append((title, text)))
    SESSION.start(USER, set())
    win = mw.MainWindow(auth_service=FakeAuth(), factories={})
    win.resize(1366, 768)
    win.show()
    qapp.processEvents()
    win.messages = messages
    yield win
    win._quitting = True
    win.close()
    SESSION.clear()


def test_registry_matches_the_approved_distribution():
    actual = {s.title: [t.name_ar for t in s.targets()] for s in reg.SECTIONS}
    assert actual == EXPECTED_MENU
    assert list(actual) == list(EXPECTED_MENU)                       # بترتيب الشريط نفسه
    assert [s.title for s in reg.SECTIONS if s.bottom] == ["النظام والصلاحيات"]
    codes = [t.code for s in reg.SECTIONS for t in s.targets()]
    assert len(codes) == len(set(codes))                             # مفاتيح الشاشات دون تكرار


def test_menu_tree_hides_what_the_user_cannot_view():
    tree = menu_tree(lambda code: not code.startswith("pur.") and code != "bank.receipt.view")
    by_title = {sec["title"]: sec for sec in tree}
    assert "المشتريات" not in by_title                                # قسم ممنوع كلّه ← لا يظهر
    bank_items = [i["title"] for g in by_title["البنك"]["groups"] for i in g["items"]]
    assert bank_items == ["البنك", "رصيد أول للمدة للبنك"]


def test_window_builds_with_itec_layout(window):
    assert window.layoutDirection() == Qt.RightToLeft
    assert window._rail.width() == mw.RAIL_WIDTH == 220
    assert window.top_bar.height() == mw.TOP_BAR_HEIGHT == 66
    assert window._rail.geometry().right() == window.centralWidget().width() - 1   # الشريط على اليمين
    assert not window.windowFlags() & Qt.WindowCloseButtonHint       # لا يوجد ✕
    assert window.active_rail() == mw.HOME
    assert window.page_title.text() == mw.HOME_TITLE
    assert window.user_header.name.text() == USER["full_name"]          # المستخدم الفعلي
    assert window.user_header.job.text() == USER["job_title"]
    assert window.user_header.time.text() and window.user_header.date.text()
    assert window.home_page.logo_view.isVisible()
    # الشعار المختار (النموذج 9، 2026-12-02): ملف حقيقيّ بكثافة ×3 — للواجهة الرئيسية فقط، لا أيقونة نافذة.
    from app.ui.common import home_page as hp

    assert hp.COMPANY_LOGO.exists() and not window.home_page.logo_view.is_placeholder
    assert window.home_page.logo_view._natural_size().width() == 500
    assert window.findChild(type(window.page_title), "railBrand").text() == APP_NAME


def test_rail_has_home_every_section_and_logout(window):
    rail = [window._rail_buttons[rid].accessibleName() for rid in window._rail_buttons]
    assert rail == ["الرئيسية", *EXPECTED_MENU]
    assert window.logout_button.accessibleName() == mw.LOGOUT_TEXT
    # «النظام والصلاحيات» تحت باقي الأقسام، و«تسجيل الخروج» آخر ما في الشريط.
    def top(widget):
        return widget.mapTo(window, widget.rect().topLeft()).y()

    tops = [top(window._rail_buttons[s.id]) for s in reg.SECTIONS]
    assert tops == sorted(tops)
    assert top(window.logout_button) > tops[-1]


def test_every_menu_item_is_in_its_popup(window, qapp):
    for section in reg.SECTIONS:
        window.show_popup(section.id)
        qapp.processEvents()
        assert window.popup_open()
        assert window._popup.width() == mw.POPUP_WIDTH == 340
        assert window._popup.geometry().right() < window._rail.geometry().left()   # بجانب الشريط من اليسار
        assert section.title in window._popup_title.text()
        shown = [b.text().split(maxsplit=1)[1] for b in window._popup_buttons.values()]
        assert shown == EXPECTED_MENU[section.title]
        assert list(window._popup_buttons) == [t.code for t in section.targets()]
    window.close_popup()
    assert not window.popup_open()


def test_screen_without_factory_says_under_construction(window, qapp):
    for section in reg.SECTIONS:
        for target in section.targets():
            window.show_popup(section.id)
            window._popup_buttons[target.code].click()
            qapp.processEvents()
            assert window.messages[-1] == (target.name_ar, mw.UNDER_CONSTRUCTION)
            assert not window.popup_open()
    assert len(window.messages) == sum(len(v) for v in EXPECTED_MENU.values())
    assert window.active_rail() == mw.HOME                           # لم تُفتح أيّ شاشة


def test_report_buttons_are_ready_and_built_ones_are_registered(window, qapp):
    """قسم التقارير: كلّ تقرير زرّ مستقلّ بصلاحيات التقارير (عرض · معاينة · طباعة · تصدير)؛ والمبنيّ منها (تقريرا
    المشتريات والعقود) مسجَّل في ``screen_registry``، وغير المبنيّ ← «قيد الإنشاء»."""
    from app.ui.screen_registry import SCREEN_FACTORIES

    reports = reg.section("rep").targets()
    assert len(reports) == 9 and all(t.kind == "report" for t in reports)
    assert all(t.action_codes() == ("view", "preview", "print", "export") for t in reports)
    built = {"purchase_report", "contracts_report", "daily_labor_report", "contractor_statement", "supplier_statement",
             "worker_statement", "bank_statement", "customer_statement", "customers_projects_total"}
    # (التقارير المبنيّة حتى الآن — المرحلة 9)
    assert {t.code for t in reports if t.code in SCREEN_FACTORIES} == built
    assert "reports" not in SCREEN_FACTORIES
    window._rail_buttons["rep"].click()
    qapp.processEvents()
    assert list(window._popup_buttons) == [t.code for t in reports]
    assert {t.code for t in reports} == built                       # كلّ تقارير القسم التسعة مبنيّة (لا «قيد الإنشاء»)


def test_clicking_a_section_toggles_its_popup(window, qapp):
    button = window._rail_buttons["pur"]
    button.click()
    assert window.popup_open() and window._popup_section == "pur"
    assert button.property("open") is True
    button.click()
    assert not window.popup_open()


def test_window_closes_only_through_logout(window, qapp, monkeypatch):
    window.close()
    qapp.processEvents()
    assert window.isVisible()                                         # الإغلاق العادي ممنوع
    assert window.messages[-1][0] == mw.LOGOUT_TEXT

    monkeypatch.setattr(window, "confirm_logout", lambda: False)
    assert window.request_logout() is False and window.isVisible()
    assert window.auth_service.logged_out == 0
    monkeypatch.setattr(window, "confirm_logout", lambda: True)
    assert window.request_logout() is True
    assert not window.isVisible()
    assert window.auth_service.logged_out == 1                        # سُجِّل وقت الخروج
    assert window.messages[-1] == (mw.LOGOUT_TEXT, mw.LOGOUT_DONE)
    assert not SESSION.is_authenticated


class FakeScreen(QWidget):
    def __init__(self, title="شاشة", mode="view"):
        super().__init__()
        self.setWindowTitle(title)
        self.mode = mode


def test_registered_screen_opens_once_and_is_reused(qapp, monkeypatch):
    monkeypatch.setattr(mw, "_info", lambda *_a: None)
    SESSION.start(USER, set())
    built: list[FakeScreen] = []

    def factory():
        built.append(FakeScreen("المستخدمون"))
        return built[-1]

    win = mw.MainWindow(auth_service=FakeAuth(), factories={"users": factory})
    try:
        first = win.open_screen("users")
        assert first is built[0] and first.isVisible()
        assert win.active_rail() == "sys"
        assert win.open_screen("users") is first and len(built) == 1   # مفتوحة ← يعود إليها
        first.mode = "edit"
        monkeypatch.setattr(win, "confirm_logout", lambda: True)
        messages: list[str] = []
        monkeypatch.setattr(mw, "_info", lambda _p, _t, text, *_a: messages.append(text))
        assert win.request_logout() is False                          # شاشة قيد التعديل ← لا خروج
        assert "المستخدمون" in messages[-1] and win.auth_service.logged_out == 0
        first.mode = "view"
    finally:
        win._quitting = True
        for w in list(win.open_windows.values()):
            w.close()
        win.close()
        SESSION.clear()


def test_menu_follows_session_permissions(qapp, monkeypatch):
    monkeypatch.setattr(mw, "_info", lambda *_a: None)
    SESSION.start({"id": 9, "username": "clerk", "is_admin": False, "full_access": False},
                  {"sys.users.view", "proj.customers.view"})
    win = mw.MainWindow(auth_service=FakeAuth(), factories={})
    try:
        titles = [sec["title"] for sec in win.tree]
        assert titles == ["المشاريع", "النظام والصلاحيات"]            # الأقسام الممنوعة كلّها لا تظهر
        items = [i["title"] for sec in win.tree for g in sec["groups"] for i in g["items"]]
        assert items == ["العملاء", "المستخدمون"]
        assert win.open_screen("roles") is None                       # لا «عرض» ← لا فتح
    finally:
        win._quitting = True
        win.close()
        SESSION.clear()
