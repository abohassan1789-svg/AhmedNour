"""سجل عملاء العقارات على خادم اختبار معزول."""
import pytest
from openpyxl import load_workbook
from PySide6.QtWidgets import QFileDialog

from app.database import migrator
from app.security.session import SESSION
from app.services.auth_service import AuthService
from app.services.errors import BusinessError, ConcurrentEditError, PermissionDenied
from app.services.permissions_sync_service import PermissionsSyncService
from app.services.realty_customer_service import DUPLICATE, PERM, RealtyCustomerService
from app.ui.common import messages, report_print
from app.ui.dialogs.lookup_dialog import LookupDialog
from app.ui.screen_registry import SCREEN_FACTORIES
from app.ui.screens.realty_customers_screen import RealtyCustomersScreen
from tests.sec_helpers import ADMIN, ADMIN_PW, FAST, seed_admin


@pytest.fixture
def service(qapp, temp_db, monkeypatch):
    migrator.migrate(temp_db)
    PermissionsSyncService(temp_db).sync()
    seed_admin(temp_db)
    SESSION.clear()
    assert AuthService(temp_db, hasher=FAST).login(ADMIN, ADMIN_PW).ok
    monkeypatch.setattr(messages, "ask_save", lambda parent: True)
    monkeypatch.setattr(messages, "ask_yes_no", lambda *args: True)
    monkeypatch.setattr(messages, "show_saved", lambda parent: None)
    monkeypatch.setattr(messages, "info", lambda *args: None)
    monkeypatch.setattr(messages, "show_error", lambda p, title, exc: pytest.fail(str(exc)))
    yield RealtyCustomerService(temp_db)
    SESSION.clear()


def test_standalone_and_audit(service):
    db = service.db
    db.execute("INSERT INTO biz.customers (id, customer_name) VALUES (1, 'عميل مستقل')")
    code = service.save("  عميل مستقل  ")
    assert code == 1 and service.get(code)["customer_name"] == "عميل مستقل"
    assert db.fetch_value("SELECT count(*) FROM pg_constraint WHERE contype='f' AND "
                          "(conrelid='realty.customers'::regclass OR (confrelid='realty.customers'::regclass AND "
                          "conrelid <> 'realty.properties'::regclass))") == 0
    service.save("اسم جديد", code, 1)
    assert service.get(code)["row_version"] == 2
    for operation in (lambda: service.save("نسخة قديمة", code, 1), lambda: service.delete(code, 1)):
        with pytest.raises(ConcurrentEditError):
            operation()
    service.delete(code, 2)
    assert service.rows() == []
    assert db.fetch_value("SELECT customer_name FROM biz.customers WHERE id=1") == "عميل مستقل"
    assert [r["action"] for r in db.fetch_all(
        "SELECT action FROM sec.audit_log WHERE entity='realty.customers' ORDER BY id")] == ["create", "update", "delete"]


def test_name_rules(service):
    for bad in ["  ", "س" * 151]:
        with pytest.raises(BusinessError):
            service.save(bad)
    first = service.save("Alpha")
    second = service.save("شركة العقار")
    assert service.name_taken(" ALPHA ") and not service.name_taken("alpha", first)
    for code in (None, second):
        with pytest.raises(BusinessError, match=DUPLICATE):
            service.save(" alpha  ", code)
    assert service.get(second)["customer_name"] == "شركة العقار"
    assert service.rows("العقار") == [{"id": second, "customer_name": "شركة العقار"}]


def test_screen_workflow(service, monkeypatch):
    assert "realty_customers" in SCREEN_FACTORIES
    s = RealtyCustomersScreen(service)
    assert not s.current_id and s.table.columnCount() == 2 and s.number.isReadOnly()
    errors = []
    monkeypatch.setattr(messages, "show_error", lambda p, title, exc: errors.append(str(exc)))
    s.new_record()
    assert s.customer_name.isEnabled() and not s.search.isEnabled()
    s.save()
    assert s.mode == "new" and "اسم العميل" in errors[-1]
    s.customer_name.setText("فاطمة حسن")
    s.save()
    assert s.number.text() == "1" and s.current_id == 1
    s.new_record()
    s.customer_name.setText("فاطمة حسن")
    assert not s.warning.isHidden()
    s.save()
    assert errors[-1] == DUPLICATE
    s.customer_name.setText("أحمد سالم")
    s.save()
    assert s.number.text() == "2" and s.position_label.text() == "2 من 2"
    s.go_first()
    assert s.customer_name.text() == "فاطمة حسن"
    s.go_next()
    assert s.current_id == 2
    s.go_prev()
    assert s.current_id == 1
    s.go_last()
    assert s.current_id == 2
    s.search.setText("غير موجود")
    assert not s.table.rows and not s.current_id and not s.print_button.isEnabled()
    s.search.setText("1")
    assert s.current_id == 1
    s.search.setText("سالم")
    assert s.current_id == 2
    s.edit_record()
    s.customer_name.setText("جديد")
    s.cancel()
    assert s.customer_name.text() == "أحمد سالم"
    s.edit_record()
    s.customer_name.setText("يوسف")
    s.save()
    assert not s.search.text() and s.current_id == 2 and service.get(2)["customer_name"] == "يوسف"
    s.delete()
    assert s.current_id == 1 and len(s.table.rows) == 1
    s.delete()
    assert not s.current_id and not s.table.rows


def test_lookup_export_and_print(service, tmp_path, monkeypatch):
    names = ["أحمد سالم المنصوري", "مريم خالد الهاجري", "شركة النخيل للتجارة", "عبدالله محمد الكواري",
             "نورة علي السليطي", "يوسف حمد المري", "شركة الواحة للخدمات", "سارة حسن الأنصاري"]
    for name in names:
        service.save(name)
    s = RealtyCustomersScreen(service)
    assert s.position_label.text() == "1 من 8" and s.current_id == 1

    def choose(dialog):
        dialog.search.setText("النخيل")
        assert len(dialog.table.rows) == 1
        dialog.table.select_index(0)
        dialog._choose()
        return True

    monkeypatch.setattr(LookupDialog, "exec", choose)
    s.lookup_shortcut.activated.emit()
    assert s.current_id == 3 and s.customer_name.text() == names[2]
    s.search.setText("شركة")
    path = tmp_path / "customers.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), "Excel"))
    s.export_excel()
    assert list(load_workbook(path).active.values) == [("كود العميل", "اسم العميل"), ("3", names[2]), ("7", names[6])]
    printed = []
    monkeypatch.setattr(report_print, "print_dialog", lambda p, doc: printed.append(doc))
    s.print_button.click()
    assert printed[0].rows == [["3", names[2]], ["7", names[6]]]
    assert report_print.write_pdf(printed[0], tmp_path / "clients.pdf") == 1


def test_view_only(service):
    service.save("عميل")
    SESSION.clear()
    SESSION.start({"id": 2, "username": "viewer"}, {f"{PERM}.view"})
    s = RealtyCustomersScreen(service)
    assert s.current_id == 1
    assert not any(b.isEnabled() for b in (s.new_button, s.edit_button, s.delete_button, s.print_button, s.export_button))
    with pytest.raises(PermissionDenied):
        service.save("آخر")
    with pytest.raises(PermissionDenied):
        service.delete(1)
