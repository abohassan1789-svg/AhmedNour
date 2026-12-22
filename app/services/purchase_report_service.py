"""خدمة «تقرير المشتريات» (المرحلة 9 — التقرير 1، النموذج 5 الذي اختاره المستخدم 2026-12-02) — قراءة فقط.

* :meth:`PurchaseReportService.run` = **استعلام واحد** بالفلاتر، ومنه كلّ ما تعرضه الشاشة: السطور، والكروت الثلاثة
  (إجمالي المشتريات · إجمالي مرتجع المشتريات · عدد الفواتير)، والرسم الدائري، والتجميع.
* **الحسابات كما في الأكسس:** إجمالي السطر = الكمية × السعر، والإجمالي العام = ``Sum([total])`` لكلّ السطور
  (المرتجع لا يُطرح، كتقرير ``RepPur``)؛ والكارتان تقسيم لهذا الإجمالي حسب نوع الفاتورة لا معادلة جديدة.
* الصلاحيات: ``rep.purchase_report.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from app.database.db import Database, get_db
from app.repositories.purchase_report_repository import (
    INVOICE_TYPES,
    PURCHASE,
    RETURN,
    PurchaseReportRepository,
)
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money

MODULE = "rep"
TARGET = "purchase_report"
NO_PROJECT = "بدون مشروع"
OTHERS = "أخرى"
PIE_SLICES = 6              # أكبر ستّ شرائح، والباقي «أخرى»

# مفتاح التجميع / الرسم ← (عمود المعرّف، عمود الاسم، العنوان)
GROUPS = {
    "project": ("project_id", "project_name", "المشروع"),
    "item": ("item_id", "item_name", "الصنف"),
    "supplier": ("supplier_id", "supplier_name", "المورد"),
    "invoice": ("invoice_id", "invoice_title", "الفاتورة"),
}


@dataclass(frozen=True)
class ReportFilters:
    supplier_id: int | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    project_id: int | None = None
    item_id: int | None = None
    invoice_type: str | None = None          # None = الكلّ

    def validate(self) -> None:
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)
        if self.invoice_type is not None and self.invoice_type not in INVOICE_TYPES:
            raise BusinessError(f"نوع فاتورة غير معروف: {self.invoice_type}")


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


def group_name(key: str, row: dict[str, Any]) -> str:
    """اسم مجموعة السطر: المشروع (0 = «بدون مشروع»)، والصنف، والمورد، والفاتورة «رقم N — التاريخ»."""
    id_col, name_col, _title = GROUPS[key]
    if key == "invoice":
        day = _day(row.get("invoice_date"))
        return f"فاتورة {row.get('invoice_no') or row.get('invoice_id')}" + (f" — {day:%d/%m/%Y}" if day else "")
    if not row.get(id_col):
        return NO_PROJECT if key == "project" else "—"
    return row.get(name_col) or f"رقم {row.get(id_col)} (غير موجود)"


def group_rows(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """تجميع السطور: كلّ مجموعة باسمها وسطورها وعدد فواتيرها وإجماليها، من الأكبر إجمالًا إلى الأصغر."""
    groups: dict[Any, dict[str, Any]] = {}
    id_col = GROUPS[key][0]
    for row in rows:
        g = groups.setdefault(row.get(id_col) or 0, {"id": row.get(id_col) or 0, "name": group_name(key, row),
                                                     "rows": [], "invoices": set(), "total": 0.0})
        g["rows"].append(row)
        g["invoices"].add(row["invoice_id"])
        g["total"] += float(row["total"] or 0)
    out = [{**g, "invoices": len(g["invoices"]), "total": money(g["total"])} for g in groups.values()]
    if key == "invoice":
        return out                                              # الفواتير بترتيب التقرير (التاريخ)
    return sorted(out, key=lambda g: (-g["total"], g["name"]))


def pie_slices(rows: list[dict[str, Any]], key: str, limit: int = PIE_SLICES) -> list[dict[str, Any]]:
    """شرائح الرسم الدائري: أكبر ``limit`` مجموعات، والباقي «أخرى»؛ ومجموعها = إجمالي التقرير."""
    groups = [g for g in group_rows(rows, key) if g["total"] > 0]
    top = [{"kind": str(i), "title": g["name"], "amount": g["total"]} for i, g in enumerate(groups[:limit])]
    rest = money(sum(g["total"] for g in groups[limit:]))
    if rest > 0:
        top.append({"kind": "other", "title": OTHERS, "amount": rest})
    return top


class PurchaseReportService:
    def __init__(self, db: Database | None = None, repository: PurchaseReportRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or PurchaseReportRepository(self.db)

    @staticmethod
    def code(action: str) -> str:
        return f"{MODULE}.{TARGET}.{action}"

    def lookup(self, kind: str) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث المنبثقة (المورد · المشروع · الصنف) — تُحمَّل عند فتحها فقط."""
        PermissionService.require(self.code("view"))
        return self.repository.lookup(kind)

    def run(self, filters: ReportFilters | None = None) -> dict[str, Any]:
        """التقرير كلّه باستعلام واحد: السطور والكروت والإجمالي."""
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        rows = self.repository.lines(supplier_id=filters.supplier_id, date_from=filters.date_from,
                                     date_to=filters.date_to, project_id=filters.project_id,
                                     item_id=filters.item_id, invoice_type=filters.invoice_type)
        for row in rows:
            # نجمع نواتج الضرب قبل تقريب الإجمالي، كما في الفاتورة.
            row["total"] = float(row["total"] or 0)
            row["price"] = money(row["price"])
            row["invoice_date"] = _day(row["invoice_date"])
            row["project_title"] = group_name("project", row)
            row["is_return"] = row["invoice_type"] == RETURN
        return {"filters": filters, "rows": rows, "cards": self.cards(rows)}

    @staticmethod
    def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
        def part(kind: str) -> tuple[float, int]:
            chosen = [r for r in rows if r["invoice_type"] == kind]
            return money(sum(r["total"] for r in chosen)), len({r["invoice_id"] for r in chosen})

        purchases, purchase_invoices = part(PURCHASE)
        returns, return_invoices = part(RETURN)
        return {"purchases": purchases, "purchase_invoices": purchase_invoices,
                "returns": returns, "return_invoices": return_invoices,
                "invoices": len({r["invoice_id"] for r in rows}), "lines": len(rows),
                "total": money(sum(r["total"] for r in rows))}


__all__ = ["GROUPS", "NO_PROJECT", "OTHERS", "PurchaseReportService", "ReportFilters", "group_name", "group_rows",
           "pie_slices"]
