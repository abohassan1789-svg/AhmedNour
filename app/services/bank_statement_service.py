"""خدمة «كشف حساب بنك» (المرحلة 9 — التقرير 7، بقالب التقارير بلا رسم بياني) — قراءة فقط.

* :meth:`BankStatementService.run` = **استعلام واحد** بالفلاتر، ومنه السطور والكروت الثلاثة:
  الإيداعات (= ``Sum(depit)``) · المسحوبات (= ``Sum(credit)``) · المتبقّي (إيداعات − مسحوبات).
* **الحسابات كما في الأكسس** (``UUHissapBank``) — انظر ``bank_statement_repository``.
* **«الرصيد التراكمي»** (``running_balance``، طلب المستخدم 2026-12-05، كعمود تقرير الأكسس ``AccBank``): رصيد كلّ سطر =
  السابق + الإيداعات − المسحوبات بترتيب السطور المعروض، وآخر قيمة = «المتبقي».
* الصلاحيات: ``rep.bank_statement.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from typing import Any

from app.database.db import Database, get_db
from app.repositories.bank_statement_repository import BankStatementRepository
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.running_balance import add_running_balance, net_amount, previous_row, with_previous
from app.services.supplier_service import money

MODULE = "rep"
TARGET = "bank_statement"


@dataclass(frozen=True)
class ReportFilters:
    project_id: int | None = None
    contractor_id: int | None = None
    supplier_id: int | None = None
    worker_id: int | None = None
    customer_id: int | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None

    def validate(self) -> None:
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


class BankStatementService:
    def __init__(self, db: Database | None = None, repository: BankStatementRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or BankStatementRepository(self.db)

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
        for row in rows:
            row["entry_date"] = _day(row["entry_date"])
            row["debit"] = money(row.pop("depit"))
            row["credit"] = money(row["credit"])
        previous = self.previous_balance(filters)
        add_running_balance(rows, ("debit",), ("credit",), start=previous)
        return {"filters": filters, "rows": rows,
                "cards": with_previous(self.cards(rows), previous, filters.date_from),
                "previous_row": previous_row(filters.date_from, previous, "description")}

    def _lines(self, filters: ReportFilters) -> list[dict[str, Any]]:
        return self.repository.lines(
            project_id=filters.project_id, contractor_id=filters.contractor_id, supplier_id=filters.supplier_id,
            worker_id=filters.worker_id, customer_id=filters.customer_id, date_from=filters.date_from,
            date_to=filters.date_to)

    def previous_balance(self, filters: ReportFilters) -> float:
        """«رصيد سابق» (طلب المستخدم 2026-12-07): صافي الحركات بالفلاتر نفسها قبل «من تاريخ» (المدين − الدائن
        بحسابات الكشف نفسها)، وصفر بلا «من تاريخ»."""
        if filters.date_from is None:
            return 0.0
        before = replace(filters, date_from=None, date_to=filters.date_from - dt.timedelta(days=1))
        return net_amount(self._lines(before), ('depit',), ('credit',))

    @staticmethod
    def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
        deposits = money(sum(r["debit"] for r in rows))
        withdrawals = money(sum(r["credit"] for r in rows))
        return {"debit": deposits, "credit": withdrawals, "balance": money(deposits - withdrawals),
                "deposits": sum(1 for r in rows if r["debit"]), "withdrawals": sum(1 for r in rows if r["credit"]),
                "rows": len(rows)}


__all__ = ["BankStatementService", "ReportFilters"]
