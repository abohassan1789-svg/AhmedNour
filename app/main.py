"""نقطة تشغيل البرنامج: ``python -m app.main`` (أو اختصار سطح المكتب بـ pythonw).

تسلسل الفتح (كما في Itec، مع شاشة إنشاء المدير بدل المدير الافتراضي):

    هل ملف الاتصال موجود ويعمل؟ لا ← شاشة إعداد الاتصال (حتى يُحفظ اتصال يعمل)
            ↓
    شاشة التحميل ← الاتصال ← تنفيذ سكريبتات القاعدة ← مزامنة الصلاحيات
            ↓
    لا يوجد أيّ مستخدم؟ ← شاشة «إنشاء المدير» (يُدخل المستخدم اسمه وكلمة مروره بنفسه)
            ↓
    شاشة الدخول ← الواجهة الرئيسية (مكبَّرة) بالمستخدم الفعلي، والقائمة حسب صلاحياته
"""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from app import APP_TITLE
from app.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def _set_windows_app_id() -> None:
    """دونها يعرض ويندوز شعار بايثون في شريط المهامّ (فالبرنامج يعمل بـ pythonw)."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AHCODE.AHN.Contracting")
        except Exception:  # noqa: BLE001 — للشكل فقط
            logger.debug("تعذّر ضبط AppUserModelID", exc_info=True)


def _critical(title: str, text: str) -> None:
    box = QMessageBox()
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(title)
    box.setText(text)
    box.addButton("موافق", QMessageBox.AcceptRole)
    box.exec()


def run_app() -> int:
    setup_logging()
    logger.info("تشغيل %s", APP_TITLE)

    _set_windows_app_id()
    app = QApplication.instance() or QApplication(sys.argv)
    from app.ui.common import no_wheel
    from app.ui.common.theme import apply_app_theme

    apply_app_theme(app)
    no_wheel.install(app)
    from PySide6.QtGui import QIcon

    from app.config.paths import resource_root

    icon = resource_root() / "app" / "assets" / "app_icon.ico"
    if icon.exists():                      # أيقونة البرنامج لكلّ النوافذ ولشريط المهامّ
        app.setWindowIcon(QIcon(str(icon)))

    from app.ui.screens.connection_screen import ensure_connection

    if not ensure_connection():
        logger.info("أغلق المستخدم شاشة الاتصال دون حفظ")
        return 0

    from app.database.db import get_db, reset_db
    from app.services.startup_service import prepare_database
    from app.ui.common.loading_splash import LoadingSplash

    reset_db()  # حتى يأخذ ملف الاتصال الذي حُفظ للتوّ
    splash = LoadingSplash()
    splash.show()
    app.processEvents()
    result = prepare_database(get_db(), step=splash.set_step)
    splash.close()
    if not result.ok:
        _critical("تنبيه قاعدة البيانات", result.message)
        get_db().close()
        return 1
    if result.applied_now:
        logger.info("نُفِّذت سكريبتات القاعدة: %s", ", ".join(result.applied_now))

    from app.services.auth_service import AuthService
    from app.ui.screens.login_screen import LoginWindow

    auth = AuthService(get_db())
    created_username = None
    if result.needs_admin:
        from app.ui.screens.first_admin_screen import FirstAdminWindow

        first = FirstAdminWindow(auth)
        if first.exec() != FirstAdminWindow.Accepted:
            logger.info("أغلق المستخدم شاشة إنشاء المدير دون إنشائه")
            get_db().close()
            return 0
        created_username = first.created_username

    login = LoginWindow(auth)
    if created_username:                   # بعد إنشاء المدير: اسمه جاهز وتبقى كلمة المرور
        login.username.setText(created_username)
        login.password.setFocus()
    if login.exec() != LoginWindow.Accepted:
        logger.info("أغلق المستخدم شاشة الدخول")
        get_db().close()
        return 0

    from app.ui.main_window import MainWindow

    window = MainWindow(auth)
    window.showMaximized()
    code = app.exec()
    auth.logout()          # إن أُغلق بطريقة أخرى (إطفاء الجهاز) يُسجَّل وقت الخروج أيضًا
    reset_db()
    return code


def main() -> None:
    if "--setup-connection" in sys.argv[1:]:      # يستدعيه المثبّت دون واجهة (انظر app/setup_cli.py)
        from app.setup_cli import run_setup

        sys.exit(run_setup(sys.argv[1:]))
    if "--selftest" in sys.argv[1:]:              # فحص الحزمة المثبّتة (انظر app/selftest.py)
        from app.selftest import run as run_selftest

        sys.exit(run_selftest(sys.argv[1:]))
    sys.exit(run_app())


if __name__ == "__main__":
    main()
