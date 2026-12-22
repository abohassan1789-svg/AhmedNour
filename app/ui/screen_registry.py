"""ربط مفتاح الشاشة (``target_code`` في ``permission_registry``) بالدالة التي تبنيها — كما في Itec.

كلّ شاشة تُفتح في نافذة مستقلّة مكبَّرة. والشاشة التي ليست لها دالة هنا بعدُ تظهر في القائمة
(إن كانت لك صلاحية عليها) وتعرض رسالة «هذه الشاشة قيد الإنشاء».
حاليًّا: شاشات النظام والصلاحيات الخمس (المرحلة 6)، ومن شاشات الأكسس: الموردون، وأصناف المشتريات، والعملاء، والمشاريع، وفاتورة الشراء، والأعمال الإضافية، والمقاولون؛ وتُضاف البقيّة هنا
واحدةً بعد أخرى.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import QWidget

ScreenFactory = Callable[[], QWidget]


def _users() -> QWidget:
    from app.ui.screens.users_screen import UsersScreen

    return UsersScreen()


def _roles() -> QWidget:
    from app.ui.screens.roles_screen import RolesScreen

    return RolesScreen()


def _user_permissions() -> QWidget:
    from app.ui.screens.user_permissions_screen import UserPermissionsScreen

    return UserPermissionsScreen()


def _login_logs() -> QWidget:
    from app.ui.screens.login_logs_screen import LoginLogsScreen

    return LoginLogsScreen()


def _audit_log() -> QWidget:
    from app.ui.screens.audit_log_screen import AuditLogScreen

    return AuditLogScreen()


def _backup() -> QWidget:
    from app.ui.screens.backup_screen import BackupManagementScreen

    return BackupManagementScreen()


def _suppliers() -> QWidget:
    from app.ui.screens.suppliers_screen import SuppliersScreen

    return SuppliersScreen()


def _purchase_items() -> QWidget:
    from app.ui.screens.purchase_items_screen import PurchaseItemsScreen

    return PurchaseItemsScreen()


def _customers() -> QWidget:
    from app.ui.screens.customers_screen import CustomersScreen

    return CustomersScreen()


def _projects() -> QWidget:
    from app.ui.screens.projects_screen import ProjectsScreen

    return ProjectsScreen()


def _purchase_invoice() -> QWidget:
    from app.ui.screens.purchase_invoice_screen import PurchaseInvoiceScreen

    return PurchaseInvoiceScreen()


def _extra_works() -> QWidget:
    from app.ui.screens.extra_works_screen import ExtraWorksScreen

    return ExtraWorksScreen()


def _contractors() -> QWidget:
    from app.ui.screens.contractors_screen import ContractorsScreen

    return ContractorsScreen()


def _subcontracts() -> QWidget:
    from app.ui.screens.subcontracts_screen import SubcontractsScreen

    return SubcontractsScreen()


def _workers() -> QWidget:
    from app.ui.screens.workers_screen import WorkersScreen

    return WorkersScreen()


def _worker_accounts() -> QWidget:
    from app.ui.screens.worker_account_screen import WorkerAccountScreen

    return WorkerAccountScreen()


def _bank() -> QWidget:
    from app.ui.screens.bank_screen import BankScreen

    return BankScreen()


def _bank_opening_balance() -> QWidget:
    from app.ui.screens.bank_opening_screen import BankOpeningScreen

    return BankOpeningScreen()


def _receipt() -> QWidget:
    from app.ui.screens.receipt_screen import ReceiptScreen

    return ReceiptScreen()


def _dashboard_1() -> QWidget:
    from app.ui.screens.dashboard_screen import Dashboard1Screen

    return Dashboard1Screen()


def _dashboard_2() -> QWidget:
    from app.ui.screens.dashboard_screen import Dashboard2Screen

    return Dashboard2Screen()


def _purchase_report() -> QWidget:
    from app.ui.screens.purchase_report_screen import PurchaseReportScreen

    return PurchaseReportScreen()


def _contracts_report() -> QWidget:
    from app.ui.screens.contracts_report_screen import ContractsReportScreen

    return ContractsReportScreen()


def _daily_labor_report() -> QWidget:
    from app.ui.screens.labor_report_screen import LaborReportScreen

    return LaborReportScreen()


def _contractor_statement() -> QWidget:
    from app.ui.screens.contractor_statement_screen import ContractorStatementScreen

    return ContractorStatementScreen()


def _supplier_statement() -> QWidget:
    from app.ui.screens.supplier_statement_screen import SupplierStatementScreen

    return SupplierStatementScreen()


def _worker_statement() -> QWidget:
    from app.ui.screens.worker_statement_screen import WorkerStatementScreen

    return WorkerStatementScreen()


def _bank_statement() -> QWidget:
    from app.ui.screens.bank_statement_screen import BankStatementScreen

    return BankStatementScreen()


def _customer_statement() -> QWidget:
    from app.ui.screens.customer_statement_screen import CustomerStatementScreen

    return CustomerStatementScreen()


def _project_profits() -> QWidget:
    from app.ui.screens.project_profits_screen import ProjectProfitsScreen

    return ProjectProfitsScreen()


def _project_detail() -> QWidget:
    from app.ui.screens.project_detail_screen import ProjectDetailScreen

    return ProjectDetailScreen()


def _customers_projects_total() -> QWidget:
    from app.ui.screens.customers_projects_total_screen import CustomersProjectsTotalScreen

    return CustomersProjectsTotalScreen()


def _realty_properties() -> QWidget:
    from app.ui.screens.realty_properties_screen import RealtyPropertiesScreen

    return RealtyPropertiesScreen()


def _realty_customers() -> QWidget:
    from app.ui.screens.realty_customers_screen import RealtyCustomersScreen

    return RealtyCustomersScreen()


def _realty_leases() -> QWidget:
    from app.ui.screens.realty_leases_screen import RealtyLeasesScreen

    return RealtyLeasesScreen()


def _realty_reminders() -> QWidget:
    from app.ui.screens.realty_reminders_screen import RealtyRemindersScreen

    return RealtyRemindersScreen()


def _realty_leases_report() -> QWidget:
    from app.ui.screens.realty_leases_report_screen import RealtyLeasesReportScreen

    return RealtyLeasesReportScreen()


def _realty_alerts_report() -> QWidget:
    from app.ui.screens.realty_alerts_report_screen import RealtyAlertsReportScreen

    return RealtyAlertsReportScreen()


def _realty_settings() -> QWidget:
    from app.ui.screens.realty_settings_screen import RealtySettingsScreen

    return RealtySettingsScreen()


SCREEN_FACTORIES: dict[str, ScreenFactory] = {
    # قسم العقارات (المرحلة 11، 2026-12-08): قسم مستقلّ — الخطوة 11-1 «إعدادات العقارات»
    "realty_settings": _realty_settings,
    "realty_customers": _realty_customers,
    "realty_properties": _realty_properties,          # 11-2 «تكويد العقارات»
    "realty_leases": _realty_leases,                  # 11-3 «عقود إيجار العقارات»
    "realty_reminders": _realty_reminders,            # 11-4 «التذكيرات والإشعارات»
    "realty_leases_report": _realty_leases_report,    # 11-7 «تقرير الإيجارات»
    "realty_alerts_report": _realty_alerts_report,    # 11-7 «تقرير الإشعارات»
    # لوحة المؤشرات (قبل التقارير، قرار المستخدم 2026-12-02): لوحتان يختار المستخدم أيّهما
    "dashboard_1": _dashboard_1,
    "dashboard_2": _dashboard_2,
    # التقارير (المرحلة 9): تقرير المشتريات — النموذج 5 (2026-12-02)
    "purchase_report": _purchase_report,
    # التقرير 2: عقود المقاولين بقالب المشتريات نفسه (2026-12-02)
    "contracts_report": _contracts_report,
    # التقرير 3: حساب العمالة اليومية بقالب المشتريات نفسه (2026-12-02)
    "daily_labor_report": _daily_labor_report,
    # التقرير 4: كشف حساب مقاول — بقالب التقارير بلا رسم بياني (2026-12-02)
    "contractor_statement": _contractor_statement,
    # التقرير 5: كشف حساب مورد — بنمط كشف حساب مقاول (2026-12-03)
    "supplier_statement": _supplier_statement,
    # التقرير 6: كشف حساب عامل — بنمط كشفَي المقاول والمورد (2026-12-03)
    "worker_statement": _worker_statement,
    # التقرير 7: كشف حساب بنك — بنمط كشوف الحسابات (2026-12-03)
    "bank_statement": _bank_statement,
    # التقرير 8: كشف حساب عميل — بنمط كشوف الحسابات (2026-12-03)
    "customer_statement": _customer_statement,
    # التقرير 9: إجمالى مشاريع العملاء — مجمَّع بالعميل أو بالمشروع (2026-12-03)
    "customers_projects_total": _customers_projects_total,
    "project_profits": _project_profits,
    # المرحلة 10-أ: التقرير التفصيلي للمشروع (AccProject) بقالب التقارير (2026-12-03)
    "project_detail": _project_detail,
    "users": _users,
    "roles": _roles,
    "user_permissions": _user_permissions,
    "login_logs": _login_logs,
    "audit_log": _audit_log,
    # النسخ الاحتياطي — منقول من HrGAD (2026-12-03)
    "backup": _backup,
    # شاشات الأكسس (المرحلة 8) بالترتيب المعتمد
    "suppliers": _suppliers,
    "purchase_items": _purchase_items,
    "customers": _customers,
    "projects": _projects,
    "purchase_invoice": _purchase_invoice,
    "extra_works": _extra_works,
    "contractors": _contractors,
    "subcontracts": _subcontracts,
    "workers": _workers,
    "worker_accounts": _worker_accounts,
    "bank": _bank,
    "bank_opening_balance": _bank_opening_balance,
    "receipt": _receipt,
}
