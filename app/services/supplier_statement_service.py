"""خدمة «كشف حساب مورد» (المرحلة 9 — التقرير 5، بقالب التقارير المعتمد بلا رسم بياني) — قراءة فقط.

* :meth:`SupplierStatementService.run` = **استعلام واحد** بالفلاتر، ومنه السطور والكروت الثلاثة:
  إجمالي المشتريات (= ``Sum(depit)``) · إجمالي التحصيلات (= ``Sum(credit)``) · المتبقّي (المدين − الدائن).
* **الحسابات كما في الأكسس:** قيمة البند = الكمية × السعر (``total``)، والتحصيلات = الدفعة النقدية على الفاتورة + شيكات
  البنك المصروفة للمورد.
* **«الرصيد التراكمي»** (``running_balance``، طلب المستخدم 2026-12-05، كعمود تقرير الأكسس ``AccSUp2``): رصيد كلّ سطر =
  السابق + القيمة (المشتريات) − التحصيلات بترتيب السطور المعروض، وآخر قيمة = «المتبقي».
* الصلاحيات: ``rep.supplier_statement.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from typing import Any

from app.database.db import Database, get_db
from app.repositories.supplier_statement_repository import SupplierStatementRepository
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.running_balance import add_running_balance, net_amount, previous_row, with_previous
from app.services.supplier_service import money

MODULE = "rep"
TARGET = "supplier_statement"
NO_PROJECT = "بدون مشروع"

# نوع الحركة كما في الأكسس (عمود ``ty`` في HissapRes)
KIND_TEXT = {"credit_invoice": "فاتورة مشتريات أجل", "cash_invoice": "فاتورة مشتريات نقدى",
             "cash_paid": "تحصيل نقدي", "bank": "مدفوعات موردين"}


@dataclass(frozen=True)
class ReportFilters:
    supplier_id: int | None = None
    project_id: int | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None

    def validate(self) -> None:
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


class SupplierStatementService:
    def __init__(self, db: Database | None = None, repository: SupplierStatementRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or SupplierStatementRepository(self.db)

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
            text = KIND_TEXT[row["kind"]]
            if row["kind"] == "bank" and (row.get("description") or "").strip():
                text += f" - {row['description'].strip()}"          # كما في الأكسس: «مدفوعات موردين - البيان»
            row["type_text"] = text
            row["debit"] = float(row["debit"] or 0)
            row["credit"] = money(row["credit"])
            row["price"] = money(row["price"] or 0)
            row["project_title"] = row["project_name"] or (NO_PROJECT if not row["project_id"] else
                                                           f"مشروع رقم {row['project_id']} (غير موجود)")
        previous = self.previous_balance(filters)
        add_running_balance(rows, ("debit",), ("credit",), start=previous, round_each=False)
        return {"filters": filters, "rows": rows,
                "cards": with_previous(self.cards(rows), previous, filters.date_from),
                "previous_row": previous_row(filters.date_from, previous, "item_text")}

    def _lines(self, filters: ReportFilters) -> list[dict[str, Any]]:
        return self.repository.lines(supplier_id=filters.supplier_id, project_id=filters.project_id,
                                     date_from=filters.date_from, date_to=filters.date_to)

    def previous_balance(self, filters: ReportFilters) -> float:
        """«رصيد سابق» (طلب المستخدم 2026-12-07): صافي الحركات بالفلاتر نفسها قبل «من تاريخ» (المدين − الدائن
        بحسابات الكشف نفسها)، وصفر بلا «من تاريخ»."""
        if filters.date_from is None:
            return 0.0
        before = replace(filters, date_from=None, date_to=filters.date_from - dt.timedelta(days=1))
        return net_amount(self._lines(before), ('debit',), ('credit',))

    @staticmethod
    def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
        debit = money(sum(r["debit"] for r in rows))
        credit = money(sum(r["credit"] for r in rows))
        return {"debit": debit, "credit": credit, "balance": money(debit - credit),
                "items": sum(1 for r in rows if r["kind"] in ("credit_invoice", "cash_invoice")),
                "payments": sum(1 for r in rows if r["credit"]), "rows": len(rows)}


__all__ = ["KIND_TEXT", "NO_PROJECT", "ReportFilters", "SupplierStatementService"]
