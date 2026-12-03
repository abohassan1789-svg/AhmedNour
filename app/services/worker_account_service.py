"""شاشة «حساب العمال»: إضافة الحركة وتعديلها وحذفها مع بنودها، ورصيد العامل وكشفه.

بتصميم عقود مقاولي الباطن المعتمدة وفكرتها نفسها (قرار المستخدم 2026-12-02)، فترث ``SubcontractService`` كلّها
ويختلف المحتوى فقط:

* **الحقول كما في الجدولين** (لا حقول جديدة)؛ والقواعد من الأكسس (``FaccountEmp`` + ``InvoiceEmp subform``):
  - **رقم الحركة** في الشاشة هو ``id`` نفسه (ترقيم تلقائي)، و``inv_id`` النصّي = «0» كما في كلّ حركات الأكسس.
  - عند الحفظ (``CONFR`` ثم ``btnnew_Click``) الرسائل والحساب نفسهما في عقود مقاولي الباطن: «قم بإدخال التاريخ»
    · **«يجب ادخال اسم العامل»** (تطوير: في الأكسس نصّ منسوخ «يجب ادخال اسم المقاول») · «يجب ادخال نوع الدفع»
    · «يجب أن تحتوي الفاتورة على صنف واحدة فقط على الأقل»؛ ثم ``total`` = الإجمالى (مجموع البنود) و``t1`` = محفوظة.
  - البند: البيان نصّ حرّ حتى 180، والكمية عشرية > 0، و**الإجمالي = الكمية × السعر**، و**العميل = عميل المشروع**.
  - **لا مشروع ولا عميل في الرأس** (``3amelHead``)، فمشروع الرأس في الشاشة يُطبَّق على البنود المضافة ولا يُحفظ.
* **رصيد العامل** بحساب «كشف حساب عامل» في الأكسس (``UnionWorker``) — من ``worker_repository``/``WorkerService``
  نفسها (شاشة العمّال المعتمدة) بصلاحية القراءة في هذه الشاشة.
* كلّ عملية بصلاحيتها ``wrk.worker_accounts.*``، وفي سجلّ التعديلات (والبنود قبل وبعد)، مع حماية التعديل المتزامن
  و``FOR UPDATE`` على الرأس وقفل العامل للمشاركة.
"""

from __future__ import annotations

from typing import Any

from app.repositories.worker_account_repository import WORKER_ACCOUNT, WorkerAccountRepository
from app.repositories.worker_repository import WorkerRepository
from app.services.permission_service import PermissionService
from app.services.subcontract_service import SubcontractService
from app.services.worker_service import WorkerService

ENTITY = "biz.worker_account_entries"
ENTITY_LABEL = "حركة حساب عامل"
PERM = "wrk.worker_accounts"
INVOICE_TYPES = (WORKER_ACCOUNT,)           # «نوع الحركة»: «حساب عمال» (الافتراضي في الأكسس)
WORKER_REQUIRED = "يجب ادخال اسم العامل"
WORKER_MISSING = "العامل المختار غير موجود (ربما حُذف من جهاز آخر)."


class WorkerAccountService(SubcontractService):
    REPOSITORY = WorkerAccountRepository
    OWNER_REPOSITORY = WorkerRepository         # UnionWorker
    OWNER_SERVICE = WorkerService
    ENTITY = ENTITY
    ENTITY_LABEL = ENTITY_LABEL
    PERM = PERM
    INVOICE_TYPES = INVOICE_TYPES
    OWNER_KEY = "worker_id"
    OWNER_NAME = "worker_name"
    OWNER_REQUIRED = WORKER_REQUIRED
    OWNER_MISSING = WORKER_MISSING
    NOT_FOUND = "الحركة غير موجودة."
    FOREIGN_LINE = "بند لا يتبع هذه الحركة."
    RECORD_LABEL = "حركة رقم {id} — {name}"

    # أسماء حساب العمّال للخدمة (والعمل نفسه في الصنف الأب).
    def list_entries(self) -> list[dict[str, Any]]:
        return self.list_invoices()

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return self.get_invoice(entry_id)

    def workers(self) -> list[dict[str, Any]]:
        return self.owners()

    def worker_account(self, worker_id: int | None) -> dict[str, Any]:
        """رصيد العامل (``UnionWorker``) في استعلام واحد."""
        return self.owner_account(worker_id)

    def worker_statement(self, worker_id: int, project_id: int | None = None, date_from: Any = None,
                         date_to: Any = None) -> list[dict[str, Any]]:
        return self.owner_statement(worker_id, project_id, date_from, date_to)

    def save_entry(self, data: dict[str, Any], lines: list[dict[str, Any]], entry_id: int | None = None,
                   expected_version: int | None = None) -> int:
        return self.save_invoice(data, lines, entry_id, expected_version)

    def delete_entry(self, entry_id: int, expected_version: int | None = None) -> None:
        self.delete_invoice(entry_id, expected_version)

    def all_lines(self) -> list[dict[str, Any]]:
        """كلّ بنود الحركات (لتصدير Excel)."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.all_lines()


__all__ = ["ENTITY", "INVOICE_TYPES", "PERM", "WORKER_MISSING", "WORKER_REQUIRED", "WorkerAccountService"]
