"""اختبارات «📎 المرفقات» في قسم العقارات (المرحلة 11، الخطوة 11-9).

بنظام المرفقات المعتمد (8-ب) نفسه: الملف داخل ``core.attachments`` (لا مسار)، والزرّ في صفّ الأزرار قبل
«خروج»، والصلاحية «إرفاق»، وحذف العقار/العقد يحذف مرفقاته في المعاملة نفسها. لكلّ عقار مرفقاته، ولكلّ عقد
مرفقاته (على العقد كلّه — قرار المستخدم 2026-12-08). لا جدول جديد ولا سكريبت ولا مساس بجداول العقارات.
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtWidgets import QPushButton

from app.database import migrator
from app.security.session import SESSION
from app.services import permission_registry as reg
from app.services import realty_lease_service as rl
from app.services import realty_property_service as rp
from app.services.attachment_service import AttachmentService, TARGETS
from app.services.auth_service import AuthService
from app.services.errors import PermissionDenied
from app.services.permission_service import PermissionService
from app.services.permissions_sync_service import PermissionsSyncService
from app.ui.common import messages
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin
from tests.test_attachments import login_with, pdf_bytes, png_bytes

PROPERTY = "realty.properties"
LEASE = "realty.leases"


@pytest.fixture()
def env(qapp, temp_db, monkeypatch, tmp_path):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    asked: list[str] = []
    shown: list[str] = []
    monkeypatch.setattr(messages, "ask_save", lambda _p: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda _p, _t, text: asked.append(text) or True)
    monkeypatch.setattr(messages, "show_saved", lambda _p: shown.append("saved"))
    monkeypatch.setattr(messages, "info", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "warn", lambda _p, _t, text: shown.append(text))
    monkeypatch.setattr(messages, "show_error", lambda _p, _t, exc: shown.append(f"ERR {exc}"))
    props = rp.RealtyPropertyService(temp_db)
    pid = props.save({"property_code": "RE-3", "property_name": "عمارة الوعب", "property_type": "عمارة سكنية",
                      "address": "الدوحة — الوعب"}, [])
    pid2 = props.save({"property_code": "RE-4", "property_name": "فيلا الريّان", "property_type": "فيلا",
                       "address": "الريّان"}, [])
    leases = rl.RealtyLeaseService(temp_db)
    data = {"lease_code": "LE-1", "property_id": pid, "tenant_name": "محمد عبدالله الكواري",
            "start_date": dt.date(2026, 7, 1), "duration_years": 1, "end_date": dt.date(2027, 6, 30),
            "collection_method": "quarterly", "cheque_amount": "6500", "first_cheque_date": dt.date(2026, 7, 5),
            "first_cheque_no": "5001", "bank_name": "بنك قطر الوطني (QNB)", "alert_days": 3}
    lid = leases.save(data, rl.generate_cheques(data))
    files = tmp_path / "files"
    files.mkdir()
    (files / "صك الملكية.pdf").write_bytes(pdf_bytes())
    (files / "صورة الشيك.png").write_bytes(png_bytes())
    yield {"db": temp_db, "props": props, "leases": leases, "pid": pid, "pid2": pid2, "lid": lid,
           "files": files, "asked": asked, "shown": shown, "data": data}
    SESSION.clear()


def attach(env, entity, record_id, *names):  # noqa: ANN001, ANN002, ANN201
    return AttachmentService(entity, db=env["db"]).add_files(record_id, [env["files"] / n for n in names])


# ---- التسجيل والصلاحيات -------------------------------------------------------------
def test_registered_like_the_thirteen_screens(env):
    from app.ui.screens.realty_leases_screen import RealtyLeasesScreen
    from app.ui.screens.realty_properties_screen import RealtyPropertiesScreen

    assert TARGETS[PROPERTY].perm == "realty.realty_properties" and TARGETS[PROPERTY].label == "عقار"
    assert TARGETS[LEASE].perm == "realty.realty_leases" and TARGETS[LEASE].label == "عقد إيجار"
    for screen_cls, entity in ((RealtyPropertiesScreen, PROPERTY), (RealtyLeasesScreen, LEASE)):
        assert screen_cls.ATTACH_ENTITY == entity
        assert "attach" in reg.find_target(screen_cls.MODULE, screen_cls.TARGET).action_codes()
        assert TARGETS[entity].perm == f"{screen_cls.MODULE}.{screen_cls.TARGET}"
    perms = {p["permission_code"] for p in PermissionService(env["db"]).repository.list_permissions()}
    assert {"realty.realty_properties.attach", "realty.realty_leases.attach"} <= perms
    # بقيّة شاشات القسم بلا مرفقات (التذكيرات والتقارير والجرس والإعدادات)
    others = [t for t in reg.section("realty").targets() if t.code not in ("realty_properties", "realty_leases")]
    assert all("attach" not in t.action_codes() for t in others)


def test_no_new_table_or_migration(env):
    db = env["db"]
    assert migrator.current_version(db) == 12                       # لا سكريبت جديد
    tables = {r["table_name"] for r in db.fetch_all(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'realty'")}
    assert not any("attach" in t for t in tables)
    for table in ("properties", "leases", "lease_cheques"):
        cols = {r["column_name"] for r in db.fetch_all(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'realty' AND table_name = %s",
            [table])}
        assert not any("attach" in c or "path" in c or "image" in c for c in cols), table


# ---- الخدمة --------------------------------------------------------------------------
def test_each_property_and_lease_has_its_own_attachments(env):
    db = env["db"]
    names = attach(env, PROPERTY, env["pid"], "صك الملكية.pdf", "صورة الشيك.png")
    assert names == ["صك الملكية.pdf", "صورة الشيك.png"]
    attach(env, LEASE, env["lid"], "صورة الشيك.png", "صورة الشيك.png")    # الاسم المكرَّر «نسخة_1_…»
    prop = AttachmentService(PROPERTY, db=db)
    lease = AttachmentService(LEASE, db=db)
    assert prop.counts() == {env["pid"]: 2} and lease.counts() == {env["lid"]: 2}
    assert {r["file_name"] for r in lease.list(env["lid"])} == {"صورة الشيك.png", "نسخة_1_صورة الشيك.png"}
    assert db.fetch_value("SELECT count(*) FROM core.attachments WHERE entity LIKE 'realty.%%'") == 4
    log = db.fetch_all("SELECT action, entity_id, details FROM sec.audit_log WHERE entity = %s "
                       "AND action = 'update' ORDER BY id", [LEASE])               # سطر «تعديل» في سجلّ العقد
    assert len(log) == 1 and log[0]["entity_id"] == str(env["lid"])
    assert log[0]["details"]["extra"]["attached_files"][1].startswith("نسخة_1_صورة الشيك.png")


def test_saving_lease_keeps_its_attachments(env):
    """حفظ العقد يُعيد كتابة جدول الشيكات — والمرفقات على العقد نفسه فتبقى."""
    attach(env, LEASE, env["lid"], "صورة الشيك.png")
    service = env["leases"]
    current = service.get(env["lid"])
    data = {**env["data"], "tenant_name": "سالم المري"}
    service.save(data, rl.generate_cheques(data), lease_id=env["lid"], expected_version=current["row_version"])
    assert service.get(env["lid"])["tenant_name"] == "سالم المري"
    assert AttachmentService(LEASE, db=env["db"]).count(env["lid"]) == 1


def test_deleting_lease_or_property_deletes_its_attachments(env):
    db = env["db"]
    attach(env, PROPERTY, env["pid"], "صك الملكية.pdf")
    attach(env, PROPERTY, env["pid2"], "صك الملكية.pdf")
    attach(env, LEASE, env["lid"], "صورة الشيك.png")
    env["leases"].delete(env["lid"])
    assert AttachmentService(LEASE, db=db).counts() == {}
    assert AttachmentService(PROPERTY, db=db).counts() == {env["pid"]: 1, env["pid2"]: 1}   # العقار باقٍ
    env["props"].delete(env["pid"])
    assert AttachmentService(PROPERTY, db=db).counts() == {env["pid2"]: 1}


def test_property_with_lease_not_deleted_keeps_attachments(env):
    attach(env, PROPERTY, env["pid"], "صك الملكية.pdf")
    with pytest.raises(Exception):
        env["props"].delete(env["pid"])                                   # له عقد ← لا يُحذف
    assert AttachmentService(PROPERTY, db=env["db"]).count(env["pid"]) == 1


def test_permissions_view_attach_delete(env):
    db, files = env["db"], env["files"]
    attach(env, LEASE, env["lid"], "صورة الشيك.png")
    login_with(db, ["realty.realty_leases.view"], "viewer")
    service = AttachmentService(LEASE, db=db)
    assert service.count(env["lid"]) == 1 and not service.can_attach() and not service.can_delete()
    with pytest.raises(PermissionDenied):
        service.add_files(env["lid"], [files / "صك الملكية.pdf"])
    login_with(db, ["realty.realty_leases.view", "realty.realty_leases.attach"], "adder")
    service = AttachmentService(LEASE, db=db)
    service.add_files(env["lid"], [files / "صك الملكية.pdf"])
    ids = [r["id"] for r in service.list(env["lid"])]
    with pytest.raises(PermissionDenied):
        service.delete(ids)                                               # الحذف بصلاحية «حذف» الشاشة
    login_with(db, ["realty.realty_properties.view"], "other")
    with pytest.raises(PermissionDenied):
        AttachmentService(LEASE, db=db).count(env["lid"])                 # صلاحية شاشة العقود لا العقارات


# ---- الشاشتان ------------------------------------------------------------------------
def _screens(env):  # noqa: ANN001, ANN202
    from app.ui.screens.realty_leases_screen import RealtyLeasesScreen
    from app.ui.screens.realty_properties_screen import RealtyPropertiesScreen

    return ((RealtyPropertiesScreen, env["props"], env["pid2"], "عقار RE-4 · فيلا الريّان · فيلا"),
            (RealtyLeasesScreen, env["leases"], env["lid"],
             "عقد إيجار LE-1 · محمد عبدالله الكواري · RE-3 · عمارة الوعب"))


def test_button_before_exit_fits_1366(env, qapp):
    for screen_cls, service, _record_id, _caption in _screens(env):
        screen = screen_cls(service)
        try:
            button = screen.attach_button
            assert button is not None and button.text() == "📎 المرفقات"
            layout = button.parentWidget().layout()
            assert layout.indexOf(button) == layout.indexOf(screen.exit_button) - 1     # قبل «خروج» مباشرةً
            screen.resize(1366, 740)
            screen.show()
            qapp.processEvents()
            assert screen.width() <= 1366 and button.isVisible()
            assert layout.minimumSize().width() <= screen.width() - 28                  # الصفّ يسع
            bar = button.parentWidget()
            for i in range(layout.count()):
                widget = layout.itemAt(i).widget()
                if isinstance(widget, QPushButton) and widget.isVisible():     # لا زرّ مقصوص ولا خارج الصفّ
                    assert widget.width() >= widget.fontMetrics().horizontalAdvance(widget.text()), widget.text()
                    assert 0 <= widget.x() and widget.x() + widget.width() <= bar.width()
        finally:
            screen.close()


def test_screen_count_caption_dialog_and_modes(env, qapp):
    for screen_cls, service, record_id, caption in _screens(env):
        attach(env, screen_cls.ATTACH_ENTITY, record_id, "صك الملكية.pdf", "صورة الشيك.png")
        screen = screen_cls(service)
        try:
            assert screen.load(record_id) is not False
            assert screen.attach_button.isEnabled() and screen.attach_button.text() == "📎 المرفقات 2"
            assert screen.attachment_caption() == caption
            dialog = screen.make_attachments_dialog()
            assert dialog.list.count() == 2
            dialog.close()
            screen.edit_record()
            assert not screen.attach_button.isEnabled()                   # في التعديل لا يُفتح
            screen.cancel()
            assert screen.attach_button.isEnabled()
            screen.new_record()
            assert not screen.attach_button.isEnabled() and "احفظ السجلّ أوّلًا" in screen.attach_button.toolTip()
            screen.cancel()
        finally:
            screen.close()


def test_screen_delete_mentions_and_removes_attachments(env, qapp):
    for screen_cls, service, record_id, _caption in reversed(_screens(env)):     # العقد أوّلًا ثمّ العقار
        attach(env, screen_cls.ATTACH_ENTITY, record_id, "صك الملكية.pdf", "صورة الشيك.png")
        screen = screen_cls(service)
        try:
            screen.load(record_id)
            screen.delete()
            assert "📎 ومعه 2 من المرفقات ستُحذف أيضًا." in env["asked"][-1]
            assert AttachmentService(screen_cls.ATTACH_ENTITY, db=env["db"]).counts() == {}
        finally:
            screen.close()
