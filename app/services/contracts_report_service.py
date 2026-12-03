"""خدمة «تقرير عقود المقاولين» (المرحلة 9 — التقرير 2، بقالب تقرير المشتريات المعتمد) — قراءة فقط.

* :meth:`ContractsReportService.run` = **استعلام واحد** بالفلاتر، ومنه كلّ ما تعرضه الشاشة: السطور، والكروت الثلاثة
  (إجمالي العقود · إجمالي المدفوع نقدًا · عدد العقود)، والرسم الدائري، والتجميع.
* **الحسابات كما في الأكسس:** إجمالي السطر = الكمية × السعر، والإجمالي العام = مجموع السطور. والمدفوع = حقل
  ``amount_paid`` في رأس العقد (يُحسب **مرّة واحدة لكلّ عقد** لا لكلّ بند) وهو للعقود النقدية فقط؛ وإن صُفّي
  التقرير بمشروع أو بوصف بند فالمدفوع هو مدفوع العقود التي ظهر منها بند (لا يُوزَّع على البنود).
* الصلاحيات: ``rep.contracts_report.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from app.database.db import Database, get_db
from app.repositories.contracts_report_repository import CASH, PAYMENT_TYPES, ContractsReportRepository
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money

MODULE = "rep"
TARGET = "contracts_report"
NO_PROJECT = "بدون مشروع"
OTHERS = "أخرى"
PIE_SLICES = 6              # أكبر ستّ شرائح، والباقي «أخرى»

# مفتاح التجميع / الرسم ← (عمود المعرّف، عمود الاسم، العنوان)
GROUPS = {
    "project": ("project_id", "project_name", "المشروع"),
    "contractor": ("contractor_id", "contractor_name", "المقاول"),
    "item": ("item_name", "item_name", "البند"),
    "invoice": ("invoice_id", "invoice_title", "العقد"),
}


@dataclass(frozen=True)
class ReportFilters:
    contractor_id: int | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    project_id: int | None = None
    item_text: str | None = None             # بحث نصّي في وصف البند (يحتوي)
    payment_type: str | None = None          # None = الكلّ

    def validate(self) -> None:
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)
        if self.payment_type is not None and self.payment_type not in PAYMENT_TYPES:
            raise BusinessError(f"نوع دفع غير معروف: {self.payment_type}")


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


def group_name(key: str, row: dict[str, Any]) -> str:
    """اسم مجموعة السطر: المشروع (0 = «بدون مشروع»)، والمقاول، والبند، والعقد «عقد N — التاريخ»."""
    id_col, name_col, _title = GROUPS[key]
    if key == "invoice":
        day = _day(row.get("invoice_date"))
        return f"عقد {row.get('invoice_no') or row.get('invoice_id')}" + (f" — {day:%d/%m/%Y}" if day else "")
    if not row.get(id_col):
        return NO_PROJECT if key == "project" else "—"
    if key == "item":
        return str(row[name_col]).strip() or "—"
    return row.get(name_col) or f"رقم {row.get(id_col)} (غير موجود)"


def group_rows(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """تجميع السطور: كلّ مجموعة باسمها وسطورها وعدد عقودها وإجماليها، من الأكبر إجمالًا إلى الأصغر."""
    groups: dict[Any, dict[str, Any]] = {}
    id_col = GROUPS[key][0]
    for row in rows:
        gid = row.get(id_col) or 0
        g = groups.setdefault(gid, {"id": gid, "name": group_name(key, row), "rows": [], "invoices": set(),
                                    "total": 0.0})
        g["rows"].append(row)
        g["invoices"].add(row["invoice_id"])
        g["total"] += float(row["total"] or 0)
    out = [{**g, "invoices": len(g["invoices"]), "total": money(g["total"])} for g in groups.values()]
    if key == "invoice":
        return out                                              # العقود بترتيب التقرير (التاريخ)
    return sorted(out, key=lambda g: (-g["total"], g["name"]))


def pie_slices(rows: list[dict[str, Any]], key: str, limit: int = PIE_SLICES) -> list[dict[str, Any]]:
    """شرائح الرسم الدائري: أكبر ``limit`` مجموعات، والباقي «أخرى»؛ ومجموعها = إجمالي التقرير."""
    groups = [g for g in group_rows(rows, key) if g["total"] > 0]
    top = [{"kind": str(i), "title": g["name"], "amount": g["total"]} for i, g in enumerate(groups[:limit])]
    rest = money(sum(g["total"] for g in groups[limit:]))
    if rest > 0:
        top.append({"kind": "other", "title": OTHERS, "amount": rest})
    return top


class ContractsReportService:
    def __init__(self, db: Database | None = None, repository: ContractsReportRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or ContractsReportRepository(self.db)

    @staticmethod
    def code(action: str) -> str:
        return f"{MODULE}.{TARGET}.{action}"

    def lookup(self, kind: str) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث المنبثقة (المقاول · المشروع) — تُحمَّل عند فتحها فقط."""
        PermissionService.require(self.code("view"))
        return self.repository.lookup(kind)

    def run(self, filters: ReportFilters | None = None) -> dict[str, Any]:
        """التقرير كلّه باستعلام واحد: السطور والكروت والإجمالي."""
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        text = (filters.item_text or "").strip() or None
        rows = self.repository.lines(contractor_id=filters.contractor_id, date_from=filters.date_from,
                                     date_to=filters.date_to, project_id=filters.project_id, item_text=text,
                                     payment_type=filters.payment_type)
        for row in rows:
            row["total"] = money(row["total"])
            row["price"] = money(row["price"])
            row["amount_paid"] = money(row["amount_paid"] or 0)
            row["invoice_date"] = _day(row["invoice_date"])
            row["project_title"] = group_name("project", row)
        return {"filters": filters, "rows": rows, "cards": self.cards(rows)}

    @staticmethod
    def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
        paid_by_invoice: dict[int, float] = {}
        cash_invoices: set[int] = set()
        for r in rows:
            paid_by_invoice[r["invoice_id"]] = r["amount_paid"]            # رأس العقد: مرّة واحدة لكلّ عقد
            if r["payment_type"] == CASH:
                cash_invoices.add(r["invoice_id"])
        return {"total": money(sum(r["total"] for r in rows)),
                "paid": money(sum(paid_by_invoice.values())), "cash_invoices": len(cash_invoices),
                "invoices": len(paid_by_invoice), "lines": len(rows)}


__all__ = ["ContractsReportService", "GROUPS", "NO_PROJECT", "OTHERS", "PIE_SLICES", "ReportFilters", "group_name",
           "group_rows", "pie_slices"]
