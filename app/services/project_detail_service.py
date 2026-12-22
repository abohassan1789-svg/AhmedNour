"""خدمة «التقرير التفصيلي للمشروع» (المرحلة 10-أ، بقالب التقارير) — قراءة فقط.

* :meth:`ProjectDetailService.run` = **استعلام واحد** بالفلاتر (المشروع · العميل · الوحدة · الفترة) يعيد سطور
  ``unionprog``، ومنها الكروت الخمسة وشريط «حسب النوع».
* **ملخّص الحساب كتقرير الأكسس ``AccProject`` حرفيًّا:**
  ``إجمالى الإيرادات = Sum(credit)`` · ``إجمالى المصروفات s1 = Sum(total)`` ·
  ``قيمة التكلفة الإضافية = s1 × نسبة المشروع المختار (DiSADD؛ صفر بلا مشروع)`` ·
  ``صافي المصروفات = s1 + التكلفة الإضافية`` · ``الربح = الإيرادات − صافي المصروفات``.
  (بخلاف شاشة «أرباح المشاريع» ``FMO3amil`` التي لا تطبّق النسبة — ملاحظة الدراسة.)
* «م» تسلسل على السطور. الصلاحيات: ``proj.project_detail.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from app.database.db import Database, get_db
from app.repositories.project_detail_repository import PARTS, ProjectDetailRepository
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money

MODULE = "proj"
TARGET = "project_detail"
# عناوين الأنواع في شريط «حسب النوع» (بترتيب ``unionprog``).
PART_TITLES = {"con": "عقود مقاولين", "pur": "فواتير مشتريات", "exp": "مصروفات", "pay": "مدفوعات عملاء",
               "wrk": "حساب عمال"}


@dataclass(frozen=True)
class ReportFilters:
    project_id: int | None = None
    customer_id: int | None = None
    unit_id: int | None = None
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


class ProjectDetailService:
    def __init__(self, db: Database | None = None, repository: ProjectDetailRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or ProjectDetailRepository(self.db)

    @staticmethod
    def code(action: str) -> str:
        return f"{MODULE}.{TARGET}.{action}"

    def lookup(self, kind: str, project_id: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(self.code("view"))
        return self.repository.lookup(kind, project_id)

    def run(self, filters: ReportFilters | None = None) -> dict[str, Any]:
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        rows = []
        raw_rows = self.repository.lines(filters.period, filters.project_id, filters.customer_id, filters.unit_id)
        for number, raw in enumerate(raw_rows, 1):
            rows.append({**raw, "serial": number, "entry_date": _day(raw["entry_date"]),
                         "quantity": float(raw["quantity"] or 0), "price": money(raw["price"]),
                         "revenue": money(raw["revenue"]), "expense": (float(raw["expense"] or 0) if raw["part"] == "pur"
                                     else money(raw["expense"]))})
        rate = self.repository.extra_cost_rate(filters.project_id)
        return {"filters": filters, "rows": rows, "rate": rate, "cards": self.cards(rows, rate),
                "parts": self.parts(rows), "orphans": self.orphans(rows)}

    @staticmethod
    def orphans(rows: list[dict[str, Any]]) -> dict[str, Any]:
        """السطور بلا مشروع أو على مشروع غير موجود (طلب المستخدم 2026-12-03): تدخل التقرير على «الكلّ» كالأكسس،
        ولا تدخل «أرباح المشاريع» — فمجموعها يفسّر الفرق بين الشاشتين."""
        result: dict[str, Any] = {}
        for state in ("none", "missing"):
            mine = [r for r in rows if r["project_state"] == state]
            result[state] = {"count": len(mine), "revenue": money(sum(r["revenue"] for r in mine)),
                             "expense": money(sum(r["expense"] for r in mine)),
                             "projects": sorted({r["project_id"] for r in mine if r["project_id"]})}
        result["count"] = result["none"]["count"] + result["missing"]["count"]
        result["revenue"] = money(result["none"]["revenue"] + result["missing"]["revenue"])
        result["expense"] = money(result["none"]["expense"] + result["missing"]["expense"])
        return result

    @staticmethod
    def cards(rows: list[dict[str, Any]], rate: float) -> dict[str, Any]:
        revenue = money(sum(r["revenue"] for r in rows))
        expense = money(sum(r["expense"] for r in rows))
        extra = money(expense * rate)
        net = money(expense + extra)
        return {"revenue": revenue, "expense": expense, "extra": extra, "net": net,
                "profit": money(revenue - net), "rate": rate, "rows": len(rows)}

    @staticmethod
    def parts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """شريط «حسب النوع»: عدد السطور ومبلغ كلّ جزء (الإيراد لمدفوعات العملاء، والمصروف لغيرها)."""
        result = []
        for part in PARTS:
            mine = [r for r in rows if r["part"] == part]
            key = "revenue" if part == "pay" else "expense"
            result.append({"part": part, "title": PART_TITLES[part], "count": len(mine),
                           "amount": money(sum(r[key] for r in mine))})
        return result


__all__ = ["PART_TITLES", "ProjectDetailService", "ReportFilters"]
