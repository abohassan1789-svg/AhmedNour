"""خدمة «كشف حساب عميل» (المرحلة 9 — التقرير 8، بنمط كشوف الحسابات بلا رسم بياني) — قراءة فقط.

* :meth:`CustomerStatementService.run` = **استعلام واحد** بالفلاتر، ومنه السطور والكروت الأربعة:
  إجمالى تكلفة المشاريع (= ``Sum(Depit1)``) · إجمالى الأعمال الإضافية (= ``Sum(DepitAdd)``) ·
  إجمالى التحصيلات (= ``Sum(Credit)``) · المتبقى (= تكلفة + إضافي − مدفوعات).
* **الحسابات كما في الأكسس** (``UnionCus``): انظر ``customer_statement_repository``.
* **«الرصيد التراكمي»** (``running_balance``، طلب المستخدم 2026-12-05، كعمود تقرير الأكسس ``ACCCUS``): رصيد كلّ سطر =
  السابق + التكلفة + الإضافي − المدفوعات بترتيب السطور المعروض، وآخر قيمة = «المتبقى».
* **«رقم الحركة»** كالأكسس **تسلسل** (1، 2، 3 …) على الصفوف المعروضة (``=1`` بـ``RunningSum``).
* الصلاحيات: ``rep.customer_statement.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from typing import Any

from app.database.db import Database, get_db
from app.repositories.customer_statement_repository import CustomerStatementRepository
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.running_balance import add_running_balance, net_amount, previous_row, with_previous
from app.services.supplier_service import money

MODULE = "rep"
TARGET = "customer_statement"


@dataclass(frozen=True)
class ReportFilters:
    customer_id: int | None = None
    project_id: int | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None

    def validate(self) -> None:
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


class CustomerStatementService:
    def __init__(self, db: Database | None = None, repository: CustomerStatementRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or CustomerStatementRepository(self.db)

    @staticmethod
    def code(action: str) -> str:
        return f"{MODULE}.{TARGET}.{action}"

    def lookup(self, kind: str) -> list[dict[str, Any]]:
        PermissionService.require(self.code("view"))
        return self.repository.lookup(kind)

    def run(self, filters: ReportFilters | None = None) -> dict[str, Any]:
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        rows = self._lines(filters)
        for number, row in enumerate(rows, 1):
            row["serial"] = number
            row["entry_date"] = _day(row["entry_date"])
            for key in ("cost", "extra", "paid"):
                row[key] = money(row[key])
            if row["project_name"] is None and row["project_id"]:
                row["project_name"] = f"مشروع رقم {row['project_id']} (غير موجود)"
        previous = self.previous_balance(filters)
        add_running_balance(rows, ("cost", "extra"), ("paid",), start=previous)
        return {"filters": filters, "rows": rows,
                "cards": with_previous(self.cards(rows), previous, filters.date_from),
                "previous_row": previous_row(filters.date_from, previous, "bian")}

    def _lines(self, filters: ReportFilters) -> list[dict[str, Any]]:
        return self.repository.lines(customer_id=filters.customer_id, project_id=filters.project_id,
                                     date_from=filters.date_from, date_to=filters.date_to)

    def previous_balance(self, filters: ReportFilters) -> float:
        """«رصيد سابق» (طلب المستخدم 2026-12-07): صافي الحركات بالفلاتر نفسها قبل «من تاريخ» (المدين − الدائن
        بحسابات الكشف نفسها)، وصفر بلا «من تاريخ»."""
        if filters.date_from is None:
            return 0.0
        before = replace(filters, date_from=None, date_to=filters.date_from - dt.timedelta(days=1))
        return net_amount(self._lines(before), ('cost', 'extra'), ('paid',))

    @staticmethod
    def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
        cost = money(sum(r["cost"] for r in rows))
        extra = money(sum(r["extra"] for r in rows))
        paid = money(sum(r["paid"] for r in rows))
        return {"cost": cost, "extra": extra, "paid": paid, "balance": money(cost + extra - paid),
                "projects": sum(1 for r in rows if r["kind"] == "cost"),
                "extras": sum(1 for r in rows if r["kind"] == "extra"),
                "payments": sum(1 for r in rows if r["kind"] == "payment"), "rows": len(rows)}


__all__ = ["CustomerStatementService", "ReportFilters"]
