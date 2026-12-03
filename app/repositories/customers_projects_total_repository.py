"""أوامر SQL لـ«إجمالى مشاريع العملاء» — **قراءة فقط**، ولا حقول جديدة.

الأكسس: التقرير ``TotalCus`` على الاستعلام ``TotalCus`` = ``UnionCus`` (حركات العميل الثلاث، انظر
``customer_statement_repository``) **مجمَّعًا بالعميل والمشروع** (``GROUP BY CusName, id``)، والرصيد = تكلفة + إضافي −
مدفوعات. فلاترها: العميل والمشروع فقط (لا فلتر تاريخ). والتقرير في الأكسس مجمَّع بالعميل؛ **تطوير:** يختار
المستخدم التجميع **بالعميل أو بالمشروع** — والسطور نفسها، ويختلف الترتيب وعنوان المجموعة فقط.
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.bank_repository import BankRepository

# حركات العملاء (UnionCus) بالمبالغ الثلاثة؛ عميل/مشروع كلّ حركة كما في الأكسس (0 = بلا).
_UNION = """
    SELECT COALESCE(p.customer_id, 0) AS customer_id, COALESCE(p.id, 0) AS project_id,
           COALESCE(p.total_amount, 0)::double precision AS cost, 0::double precision AS extra,
           0::double precision AS paid
      FROM biz.projects p
    UNION ALL
    SELECT COALESCE(e.customer_id, 0), COALESCE(e.project_id, 0), 0, COALESCE(e.amount, 0), 0
      FROM biz.project_extra_works e
    UNION ALL
    SELECT COALESCE(b.customer_id, 0), COALESCE(b.project_id, 0), 0, 0, COALESCE(b.amount, 0)
      FROM biz.bank_transactions b WHERE b.is_expense = false
"""

GROUP_BY = ("customer", "project")


class CustomersProjectsTotalRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def totals(self, *, customer_id: int | None = None, project_id: int | None = None, group_by: str = "customer",
               ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطر لكلّ (عميل، مشروع) بمجاميعه (استعلام واحد)، مرتَّبًا بحسب التجميع: العميل ثم المشروع، أو العكس."""
        if group_by not in GROUP_BY:
            raise ValueError(group_by)
        where = ""
        params: dict[str, Any] = {}
        if customer_id is not None:
            where += " AND u.customer_id = %(cus)s"
            params["cus"] = customer_id
        if project_id is not None:
            where += " AND u.project_id = %(prj)s"
            params["prj"] = project_id
        order = "g.customer_id, g.project_id" if group_by == "customer" else "g.project_id, g.customer_id"
        return self._x(ex).fetch_all(
            f"""
            SELECT g.customer_id, cu.customer_name, g.project_id, pr.project_name, g.cost, g.extra, g.paid
              FROM (SELECT u.customer_id, u.project_id, SUM(u.cost) AS cost, SUM(u.extra) AS extra,
                           SUM(u.paid) AS paid
                      FROM ({_UNION}) u WHERE true{where}
                     GROUP BY u.customer_id, u.project_id) g
              LEFT JOIN biz.customers cu ON cu.id = g.customer_id
              LEFT JOIN biz.projects pr ON pr.id = g.project_id
             ORDER BY {order}
            """, params)

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث المنبثقة (عند فتحها فقط): ``prj`` المشاريع · ``cus`` العملاء."""
        if kind in ("prj", "cus"):
            return BankRepository(self.db).lookup(kind, ex)
        raise ValueError(kind)


__all__ = ["CustomersProjectsTotalRepository", "GROUP_BY"]
