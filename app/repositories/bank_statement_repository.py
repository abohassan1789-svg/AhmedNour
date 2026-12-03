"""أوامر SQL لـ«كشف حساب بنك» — **قراءة فقط**، ولا حقول جديدة.

الأكسس: التقرير ``AccBank`` (الترويسة «كشف حساب البنك») على الاستعلام ``HissapPank`` ← ``UUHissapBank`` (اتحاد ستّ
حركات: رصيد أوّل المدّة، وإيداعات البنك، ومصروفاته، والدفعات النقدية لفواتير المشتريات وحساب العمّال وعقود المقاولين)؛
والاتحاد نفسه في ``bank_repository.UNION_SQL`` (ومنه شاشة «البنك»). والإيداعات = ``Sum(depit)`` والمسحوبات =
``Sum(credit)`` والمتبقّي = الفرق — **بلا رصيد متراكم** (الأكسس لا يعرضه في التقرير).

**الفلاتر** (كما في ``HissapPank``، كلٌّ فارغ = الكلّ): المشروع ``prog`` · المقاول ``eng`` · المورد ``sup`` · العامل
``emp`` · العميل ``cus`` · من/إلى تاريخ الحركة (**تطوير:** يكفي تاريخ واحد؛ والأكسس لا يصفّي بالتاريخ إلا بالتاريخين معًا).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.bank_repository import _NAMES_JOIN, _NAMES_SELECT, UNION_SQL, BankRepository
from app.repositories.dashboard_repository import period_sql

# مفتاح الفلتر ← عمود الاتحاد (كما في HissapPank)
FILTER_COLUMNS = {"project_id": "prog", "contractor_id": "eng", "supplier_id": "sup", "worker_id": "emp",
                  "customer_id": "cus"}


class BankStatementRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def lines(self, *, project_id: int | None = None, contractor_id: int | None = None,
              supplier_id: int | None = None, worker_id: int | None = None, customer_id: int | None = None,
              date_from: dt.date | None = None, date_to: dt.date | None = None,
              ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات الكشف (استعلام واحد) بترتيب التاريخ ثم رصيد أوّل المدّة ثم حركات البنك ثم الفواتير النقدية."""
        where = period_sql("u.entry_date", (date_from, date_to))
        params: dict[str, Any] = {"d1": date_from, "d2": date_to}
        for key, value in (("project_id", project_id), ("contractor_id", contractor_id),
                           ("supplier_id", supplier_id), ("worker_id", worker_id), ("customer_id", customer_id)):
            if value is not None:
                where += f" AND u.{FILTER_COLUMNS[key]} = %({key})s"
                params[key] = value
        return self._x(ex).fetch_all(
            f"""
            SELECT u.src, u.ref_id, u.entry_date, u.nch AS cheque_no, u.bian2 AS description, u.depit, u.credit,
                   u.prog, u.eng, u.sup, u.emp, u.cus, {_NAMES_SELECT}
              FROM ({UNION_SQL}) u {_NAMES_JOIN}
             WHERE true{where}
             ORDER BY u.entry_date NULLS FIRST, u.ord, u.ref_id
            """, params)

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث المنبثقة (عند فتحها فقط): ``prj`` · ``con`` · ``sup`` · ``wrk`` · ``cus``."""
        if kind in ("prj", "con", "sup", "wrk", "cus"):
            return BankRepository(self.db).lookup(kind, ex)
        raise ValueError(kind)


__all__ = ["BankStatementRepository", "FILTER_COLUMNS"]
