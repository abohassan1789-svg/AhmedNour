"""شاشة «العمال»: الإضافة والتعديل والحذف، وحساب العامل، وحركاته، ودفعاته، وكشف حسابه.

بتصميم شاشتي العملاء والمقاولين وسلوكهما نفسه (قرار المستخدم 2026-12-02)، فترث ``ContractorService`` كلّها
ويختلف المحتوى فقط:

* **الحقول كما في الجدول** (لا حقول جديدة): اسم العامل (مطلوب) · رقم الهوية · الرخصة · الهاتف (رقم كما في الأكسس؛
  الفارغ = 0 ويظهر فارغًا) · الإيميل · العنوان. و``image_path`` لا تمسّه الشاشة (المرفقات في المرحلة 8-ب).
* **الاسم لا يتكرّر** (تطوير معتمد): عند الإضافة أو تغيير الاسم إلى اسم موجود، داخل قفل الجدول (عدّة أجهزة).
* **الحساب مطابق لـ «كشف حساب عامل» في الأكسس (``UnionWorker``)** — انظر ``worker_repository``.
* **لا يُحذف عامل له حركات حساب أو دفعات بنك** (تطوير: الأكسس كان يحذفه دون فحص).
* كلّ تعديل في سجلّ التعديلات (الكيان ``biz.workers``)، وكلّ عملية بصلاحيتها ``wrk.workers.*``،
  وحماية التعديل المتزامن.
"""

from __future__ import annotations

from typing import Any

from app.repositories.worker_repository import WorkerRepository
from app.services.contractor_service import ContractorService

ENTITY = "biz.workers"
ENTITY_LABEL = "عامل"
PERM = "wrk.workers"
NAME_REQUIRED = "اسم العامل مطلوب."
NAME_EXISTS = "اسم العامل موجود من قبل."

# أنواع حركات UnionWorker: العنوان في ملخّص الحساب، ونوع الحركة في الكشف = عمود «bian» في الأكسس
# («حساب عمال» للبنود، و«دفعات عمال» للبنك، و«سداد قيمة فاتورة رقم : …» لسداد الحركات النقدية).
KIND_NAMES = {"credit_invoice": "حساب عمال أجل", "cash_invoice": "حساب عمال نقدي",
              "cash_paid": "سداد الحركات النقدية", "bank": "دفعات البنك"}
KIND_TYPES = {"credit_invoice": "حساب عمال", "cash_invoice": "حساب عمال",
              "cash_paid": "سداد قيمة فاتورة", "bank": "دفعات عمال"}
PAYMENT_KINDS = {"cash_paid": "سداد حركة نقدية", "bank": "دفعة بنك"}
REFERENCE_NAMES = {"entries": "حركة حساب", "bank": "حركة بنك"}


class WorkerService(ContractorService):
    REPOSITORY = WorkerRepository
    ENTITY = ENTITY
    ENTITY_LABEL = ENTITY_LABEL
    PERM = PERM
    NAME_KEY = "worker_name"
    MAX_LENGTHS = {"worker_name": 120, "id_number": 100, "license_no": 100, "email": 200, "address": 200}
    FIELD_TITLES = {"worker_name": "اسم العامل", "id_number": "رقم الهوية", "license_no": "الرخصة",
                    "email": "الإيميل", "address": "العنوان"}
    NAME_REQUIRED = NAME_REQUIRED
    NAME_EXISTS = NAME_EXISTS
    NOT_FOUND = "العامل غير موجود."
    DELETE_BLOCKED = "لا يمكن حذف العامل «{name}» لأنّ له {parts}."
    KIND_NAMES = KIND_NAMES
    KIND_TYPES = KIND_TYPES
    PAYMENT_KINDS = PAYMENT_KINDS
    REFERENCE_NAMES = REFERENCE_NAMES
    CASH_PAID_REF = "حركة رقم {id}"
    CASH_PAID_DESC = "سداد قيمة فاتورة رقم : {id}"

    # أسماء العمّال للخدمة (والعمل نفسه في الصنف الأب).
    def list_workers(self) -> list[dict[str, Any]]:
        return self.list_contractors()

    def get_worker(self, worker_id: int) -> dict[str, Any] | None:
        return self.get_contractor(worker_id)

    def create_worker(self, data: dict[str, Any]) -> int:
        return self.create_contractor(data)

    def update_worker(self, worker_id: int, data: dict[str, Any], expected_version: int | None = None) -> None:
        self.update_contractor(worker_id, data, expected_version)

    def delete_worker(self, worker_id: int, expected_version: int | None = None) -> None:
        self.delete_contractor(worker_id, expected_version)

    def entries(self, worker_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «حركات حساب العامل»: رأس كلّ حركة ومجموع بنودها ومشاريعها — الأحدث أوّلًا."""
        return self.invoices(worker_id, limit)

    def entry_lines(self, entry_id: int) -> list[dict[str, Any]]:
        return self.invoice_lines(entry_id)


__all__ = ["KIND_NAMES", "NAME_EXISTS", "NAME_REQUIRED", "REFERENCE_NAMES", "WorkerService"]
