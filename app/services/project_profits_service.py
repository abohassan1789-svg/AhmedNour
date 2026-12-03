"""خدمة «أرباح المشاريع» (المرحلة 10-أ، بقالب التقارير) — قراءة فقط.

* :meth:`ProjectProfitsService.run` = **استعلام واحد** بالفلاتر (المشروع · الفترة): سطر لكلّ مشروع، ومنه الكروت الستّة:
  مدفوعات العملاء · المشتريات · المصروفات · حساب المقاولين · حساب العمّال · صافي الربح.
* **المعادلة كشاشة الأكسس ``FMO3amil``:** ``صافي الربح = مدفوعات العملاء − المشتريات − المصروفات − المقاولين − العمّال``
  دون «نسبة التكلفة الإضافية»؛ انظر ``project_profits_repository``. و«م» تسلسل على السطور.
* :meth:`details` = سطور مشروع واحد ونسبته الإضافية (عند اختياره فقط).
* الصلاحيات: ``proj.project_profits.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from app.database.db import Database, get_db
from app.repositories.project_profits_repository import ProjectProfitsRepository
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money

MODULE = "proj"
TARGET = "project_profits"
AMOUNT_KEYS = ("r1", "s1", "s2", "s3", "s4", "safi")


@dataclass(frozen=True)
class ReportFilters:
    project_id: int | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None

    def validate(self) -> None:
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)

    @property
    def period(self) -> tuple[dt.date | None, dt.date | None]:
        return (self.date_from, self.date_to)


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


class ProjectProfitsService:
    def __init__(self, db: Database | None = None, repository: ProjectProfitsRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or ProjectProfitsRepository(self.db)

    @staticmethod
    def code(action: str) -> str:
        return f"{MODULE}.{TARGET}.{action}"

    def lookup(self, kind: str = "prj") -> list[dict[str, Any]]:
        PermissionService.require(self.code("view"))
        if kind != "prj":
            raise ValueError(kind)
        return self.repository.lookup()

    def run(self, filters: ReportFilters | None = None) -> dict[str, Any]:
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        rows = []
        for number, raw in enumerate(self.repository.profits(filters.period, filters.project_id), 1):
            row = {**raw, "serial": number, "project_name": raw["project_name"] or "",
                   "customer_name": raw["customer_name"] or ""}
            for key in AMOUNT_KEYS:
                row[key] = money(raw[key])
            rows.append(row)
        return {"filters": filters, "rows": rows, "cards": self.cards(rows)}

    @staticmethod
    def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
        totals = {key: money(sum(r[key] for r in rows)) for key in AMOUNT_KEYS}
        active = [r for r in rows if r["lines_count"] > 0]
        return {**totals, "rows": len(rows), "active": len(active),
                "winners": sum(1 for r in active if r["safi"] > 0),
                "losers": sum(1 for r in active if r["safi"] < 0)}

    def details(self, project_id: int, filters: ReportFilters | None = None) -> dict[str, Any]:
        """سطور المشروع (الإيراد «له» = ``debit`` والتكاليف «عليه» = ``credit``) ونسبته الإضافية."""
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        lines = self.repository.lines(project_id, filters.period)
        for line in lines:
            line["entry_date"] = _day(line["entry_date"])
            line["debit"] = money(line["debit"])
            line["credit"] = money(line["credit"])
        return {"project_id": project_id, "lines": lines,
                "extra_cost_rate": self.repository.extra_cost_rate(project_id)}


__all__ = ["AMOUNT_KEYS", "ProjectProfitsService", "ReportFilters"]
