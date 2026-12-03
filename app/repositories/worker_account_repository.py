"""أوامر SQL لشاشة «حساب العمال»: الرأس ``biz.worker_account_entries`` والبنود ``biz.worker_account_lines``.

* **الحقول كما في الأكسس** (``3amelHead`` + ``3ameldata``) — لا حقول جديدة:
  - الرأس: ``id`` (هو «رقم الفاتوره» في الشاشة ``txtMATNAME``) · ``invoice_ref`` (``inv_id``، «0» دائمًا)
    · ``invoice_date`` · ``worker_id`` (``Worker_Id``) · ``invoice_type`` («حساب عمال») · ``payment_type``
    (أجل / نقدى) · ``cheque_no`` (``Nchiq``) · ``amount_paid`` (``AmountPaid``) · ``net_total`` (``total`` = إجمالي
    البنود عند الحفظ) · ``is_saved`` (``t1``) · ``voucher_type_id`` (افتراضيًّا 2 ولا تلمسه الشاشة).
    **ولا مشروع ولا عميل في الرأس** (بخلاف عقود مقاولي الباطن)، فمشروع الرأس في الشاشة للبنود المضافة فقط.
  - البنود: ``entry_id`` (``inv_id``) · ``item_name`` (``item_id`` نصّ حرّ) · ``quantity`` (عشرية) · ``price``
    · ``total`` (عمود محسوب = الكمية × السعر) · ``project_id`` · ``customer_id`` (عميل المشروع) · ``unit_id``.
* **القائمة والتنقّل** كـ ``EmpHead`` في الأكسس: **كلّ** الرؤوس بترتيب ``id`` **دون ربط بالعامل** (ربط يساري
  للاسم فقط)، فتظهر الحركات التي بلا عامل كما في الأكسس.

الأوامر كلّها من ``SubcontractRepository`` (القوالب نفسها بأسماء جداول حساب العمّال)، فيبدأ كلّ استعلام من عمود
مفهرس (``worker_account_entries.id``/``worker_id``، و``worker_account_lines.entry_id`` — فهارس 0003/0004).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Executor
from app.repositories.subcontract_repository import SubcontractRepository

WORKER_ACCOUNT = "حساب عمال"               # «نوع الحركة»: القيمة الافتراضية في الأكسس، وهي في كلّ الحركات

# كلّ بنود الحركات (لتصدير Excel: الحركات وبنودها) — تصدير نادر، فاستعلام واحد بترتيب الحركة ثم البند.
_ALL_LINES_SQL = """
    SELECT l.entry_id, h.invoice_date, w.worker_name, l.item_name, l.quantity, l.price, l.total,
           p.project_full_name AS project_name, c.customer_name, u.unit_name
      FROM biz.worker_account_lines l
      JOIN biz.worker_account_entries h ON h.id = l.entry_id
      LEFT JOIN biz.workers w ON w.id = h.worker_id
      LEFT JOIN biz.projects p ON p.id = l.project_id
      LEFT JOIN biz.customers c ON c.id = l.customer_id
      LEFT JOIN biz.project_units u ON u.id = l.unit_id
     ORDER BY l.entry_id, l.id
"""


class WorkerAccountRepository(SubcontractRepository):
    HEAD_TABLE = "biz.worker_account_entries"
    LINE_TABLE = "biz.worker_account_lines"
    LINE_FK = "entry_id"
    OWNER_TABLE = "biz.workers"
    OWNER_FK = "worker_id"
    NAME_COL = "worker_name"
    LIST_JOIN = "LEFT JOIN"            # EmpHead: كلّ الحركات دون ربط بالعامل
    HEAD_PROJECT = False               # لا project_id ولا customer_id في 3amelHead

    def list_entries(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self.list_invoices(ex)

    def all_lines(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_ALL_LINES_SQL)


__all__ = ["WORKER_ACCOUNT", "WorkerAccountRepository"]
