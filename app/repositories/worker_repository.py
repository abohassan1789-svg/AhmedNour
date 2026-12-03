"""أوامر SQL لشاشة «العمال» (الجدول ``biz.workers``، الأكسس ``TbWORKER``) وحساب العامل.

**حساب العامل مطابق لاستعلام ``UnionWorker`` في الأكسس حرفيًّا** (مصدر «كشف حساب عامل» ``AccWORker`` ←
``AccWorker``)؛ وهو اتحاد أربع حركات للعامل، بالبنية نفسها لحساب المقاول (``HissapAgent``):

* **حساب عمال (مدين)** = ``total`` لبنود حركاته (``3ameldata`` بربط داخلي مع ``3amelHead``) التي نوع دفعها «أجل».
* **حساب عمال (مدين)** = ``total`` لبنود حركاته التي نوع دفعها «نقدى».
* **سداد قيمة فاتورة (دائن)** = ``amount_paid`` (``AmountPaid``) لحركاته «نقدى»، والبيان
  «سداد قيمة فاتورة رقم : » ورقم الحركة — والمشروع والعميل والوحدة 0.
* **دفعات عمال (دائن)** = ``amount`` لحركات البنك (``TbFinansial``) التي فيها العامل (``N3amelHis`` ←
  ``worker_id``) وهي **مصروف** (``Masrofat = True``)، والبيان «دفعات عمال : » وبيان الحركة — بمشروعها وعميلها.
* **الرصيد** = المدين − الدائن («المتبقى» في التقرير = ``Sum(depit) − Sum(credit)``).

و«عامل الشركة» في البنك (``N3amel`` ← ``company_employee_id``) يشير إلى جدول الموظفين ``TBemp`` لا إلى العمّال،
فلا يدخل الحساب (كما في الأكسس). والحركة التي نوع دفعها غير «أجل» و«نقدى» لا تدخل.

الأوامر كلّها من ``ContractorRepository`` (القوالب نفسها بأسماء جداول العمّال)، فتبدأ كلّ استعلامات السجلّ الواحد
من أعمدة مفهرسة (``worker_account_entries.worker_id``، و``worker_account_lines.entry_id``،
و``bank_transactions.worker_id`` — فهارس 0003/0004)، والتبويبات بـ ``LIMIT``، والحساب كلّه في استعلام واحد.
"""

from __future__ import annotations

from typing import Any

from app.database.db import Executor
from app.repositories.contractor_repository import CASH, CREDIT, ContractorRepository


class WorkerRepository(ContractorRepository):
    OWNER_TABLE = "biz.workers"
    NAME_COL = "worker_name"
    OWNER_FK = "worker_id"
    HEAD_TABLE = "biz.worker_account_entries"
    LINE_TABLE = "biz.worker_account_lines"
    LINE_FK = "entry_id"
    # نصوص ``item_id`` في ``UnionWorker``: «سداد قيمة فاتورة رقم : » & id، و«دفعات عمال : » & bian.
    CASH_PAID_TEXT = "'سداد قيمة فاتورة رقم : ' || h.id"
    BANK_TEXT = "'دفعات عمال : ' || COALESCE(b.description, '')"
    BANK_DESC = "NULL::varchar"                  # بيان البنك داخل نصّ الحركة نفسه، فلا يُكرَّر في الكشف
    REFERENCE_TABLES = {"entries": "biz.worker_account_entries", "bank": "biz.bank_transactions"}

    # أسماء العمّال للمستودع (والعمل نفسه في الصنف الأب).
    def list_workers(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ العمّال بترتيب الرقم (ترتيب التنقّل، كما في الأكسس ``ORDER BY TbWORKER.id``)."""
        return self.list_contractors(ex)

    def get_worker(self, worker_id: int, ex: Executor | None = None,
                   for_update: bool = False) -> dict[str, Any] | None:
        return self.get_contractor(worker_id, ex, for_update)


__all__ = ["CASH", "CREDIT", "WorkerRepository"]
