"""أوامر SQL لـ«كشف حساب عميل» — **قراءة فقط**، ولا حقول جديدة.

الأكسس: التقرير ``ACCCUS`` («كشف حساب عميل») على الاستعلام ``ACCCUSTomer`` ← ``UnionCus`` (اتحاد ثلاث حركات)،
وهو الاتحاد نفسه في ``customer_repository`` (شاشة العملاء)، لكنّ الكشف هنا يسمح بعميل فارغ = كلّ العملاء:

* **تكلفة المشروع (مدين)** = ``projects.total_amount`` (``AmountTotal``) لكلّ مشروع، ولعميله مالك المشروع؛ البيان «تكلفة المشروع».
* **الأعمال الإضافية (مدين)** = ``project_extra_works.amount`` (``CustomerAdd``)؛ البيان «أعمال إضافية للمشروع عن :» + البيان.
* **المدفوعات (دائن)** = ``bank_transactions.amount`` غير المصروفة (``Masrofat = False``)؛ البيان «مدفوعات مشاريع عن » + البيان.
* الكروت: ``Sum(Depit1)`` و``Sum(DepitAdd)`` و``Sum(Credit)`` والمتبقّي = تكلفة + إضافي − مدفوعات؛ و«الرصيد التراكمي» يُحسب في الخدمة.

**الفلاتر** (كما في ``ACCCUSTomer``، كلٌّ فارغ = الكلّ): العميل ``cus`` ← عميل الحركة نفسها · المشروع ``TProject`` ← رقم
المشروع في الحركة (0 = «بدون مشروع») · من/إلى تاريخ الحركة (**تطوير:** يكفي تاريخ واحد).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.bank_repository import BankRepository
from app.repositories.dashboard_repository import period_sql

COST_TEXT = "تكلفة المشروع"
EXTRA_TEXT = "أعمال إضافية للمشروع عن :"
PAID_TEXT = "مدفوعات مشاريع عن "

# حركات العملاء سطرًا سطرًا (UnionCus). seq يرتّب حركات اليوم الواحد: التكلفة ثم الإضافي ثم المدفوعات.
_UNION = """
    SELECT p.entry_date AS entry_date, COALESCE(p.customer_id, 0) AS customer_id, COALESCE(p.id, 0) AS project_id,
           'cost' AS kind, p.id AS ref_id, %(cost_text)s AS bian, NULL::varchar AS cheque_no,
           COALESCE(p.total_amount, 0)::double precision AS cost, 0::double precision AS extra,
           0::double precision AS paid, 1 AS seq
      FROM biz.projects p
    UNION ALL
    SELECT e.entry_date, COALESCE(e.customer_id, 0), COALESCE(e.project_id, 0), 'extra', e.id,
           %(extra_text)s || COALESCE(e.description, ''), NULL,
           0, COALESCE(e.amount, 0), 0, 2
      FROM biz.project_extra_works e
    UNION ALL
    SELECT b.transaction_date, COALESCE(b.customer_id, 0), COALESCE(b.project_id, 0), 'payment', b.id,
           %(paid_text)s || COALESCE(b.description, ''), b.cheque_no,
           0, 0, COALESCE(b.amount, 0), 3
      FROM biz.bank_transactions b WHERE b.is_expense = false
"""


class CustomerStatementRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def lines(self, *, customer_id: int | None = None, project_id: int | None = None,
              date_from: dt.date | None = None, date_to: dt.date | None = None,
              ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات الكشف (استعلام واحد) بترتيب التاريخ ثم نوع الحركة ثم الرقم."""
        where = period_sql("u.entry_date", (date_from, date_to))
        params: dict[str, Any] = {"cost_text": COST_TEXT, "extra_text": EXTRA_TEXT, "paid_text": PAID_TEXT,
                                  "d1": date_from, "d2": date_to}
        if customer_id is not None:
            where += " AND u.customer_id = %(cus)s"
            params["cus"] = customer_id
        if project_id is not None:
            where += " AND u.project_id = %(prj)s"
            params["prj"] = project_id
        return self._x(ex).fetch_all(
            f"""
            SELECT u.ref_id, u.entry_date, u.kind, u.customer_id, cu.customer_name, u.project_id, pr.project_name,
                   u.bian, u.cheque_no, u.cost, u.extra, u.paid, u.seq
              FROM ({_UNION}) u
              LEFT JOIN biz.projects pr ON pr.id = u.project_id
              LEFT JOIN biz.customers cu ON cu.id = u.customer_id
             WHERE true{where}
             ORDER BY u.entry_date NULLS FIRST, u.seq, u.ref_id
            """, params)

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث المنبثقة (عند فتحها فقط): ``prj`` المشاريع · ``cus`` العملاء."""
        if kind in ("prj", "cus"):
            return BankRepository(self.db).lookup(kind, ex)
        raise ValueError(kind)


__all__ = ["COST_TEXT", "CustomerStatementRepository", "EXTRA_TEXT", "PAID_TEXT"]
