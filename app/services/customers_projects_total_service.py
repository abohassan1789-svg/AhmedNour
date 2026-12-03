"""خدمة «إجمالى مشاريع العملاء» (المرحلة 9 — التقرير 9، بنمط التقارير بلا رسم بياني) — قراءة فقط.

* :meth:`CustomersProjectsTotalService.run` = **استعلام واحد** بالفلاتر (العميل · المشروع) والتجميع (بالعميل أو بالمشروع)،
  ومنه السطور والكروت الأربعة: التكلفة · الأعمال الإضافية · المدفوعات · الرصيد (= تكلفة + إضافي − مدفوعات).
* **الحسابات كما في الأكسس** (``TotalCus``): انظر ``customers_projects_total_repository``.
* الصفوف المعادة مسطَّحة: ``kind`` = ``group`` (عنوان مجموعة) ثم ``item`` (سطر عميل/مشروع) ثم ``total`` (إجمالي المجموعة)،
  و«م» تسلسل مستمرّ على السطور فقط (كالأكسس ``=1`` بـ``RunningSum``).
* الصلاحيات: ``rep.customers_projects_total.view/preview/print/export``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.database.db import Database, get_db
from app.repositories.customers_projects_total_repository import GROUP_BY, CustomersProjectsTotalRepository
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money

MODULE = "rep"
TARGET = "customers_projects_total"
NO_CUSTOMER = "بدون عميل"
NO_PROJECT = "بدون مشروع"
GROUP_TITLES = {"customer": "العميل", "project": "المشروع"}


@dataclass(frozen=True)
class ReportFilters:
    customer_id: int | None = None
    project_id: int | None = None
    group_by: str = "customer"               # customer | project

    def validate(self) -> None:
        if self.group_by not in GROUP_BY:
            raise BusinessError("اختر التجميع بالعميل أو بالمشروع.")


def _customer_title(row: dict[str, Any]) -> str:
    if not row["customer_id"]:
        return NO_CUSTOMER
    return row["customer_name"] or f"عميل رقم {row['customer_id']} (غير موجود)"


def _project_title(row: dict[str, Any]) -> str:
    if not row["project_id"]:
        return NO_PROJECT
    return row["project_name"] or f"مشروع رقم {row['project_id']} (غير موجود)"


def _sums(items: list[dict[str, Any]]) -> dict[str, float]:
    cost = money(sum(r["cost"] for r in items))
    extra = money(sum(r["extra"] for r in items))
    paid = money(sum(r["paid"] for r in items))
    return {"cost": cost, "extra": extra, "paid": paid, "balance": money(cost + extra - paid)}


class CustomersProjectsTotalService:
    def __init__(self, db: Database | None = None, repository: CustomersProjectsTotalRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or CustomersProjectsTotalRepository(self.db)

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
        raw = self.repository.totals(customer_id=filters.customer_id, project_id=filters.project_id,
                                     group_by=filters.group_by)
        items = []
        for row in raw:
            item = {"kind": "item", "customer_id": row["customer_id"], "project_id": row["project_id"],
                    "customer_name": _customer_title(row), "project_name": _project_title(row),
                    "cost": money(row["cost"]), "extra": money(row["extra"]), "paid": money(row["paid"])}
            item["balance"] = money(item["cost"] + item["extra"] - item["paid"])
            items.append(item)
        return {"filters": filters, "rows": self.arrange(items, filters.group_by), "items": items,
                "cards": self.cards(items)}

    @staticmethod
    def arrange(items: list[dict[str, Any]], group_by: str) -> list[dict[str, Any]]:
        """السطور بترتيب المجموعات: عنوان المجموعة ثم سطورها ثم إجماليها، و«م» متسلسل على كلّ السطور."""
        key = "customer_id" if group_by == "customer" else "project_id"
        title = _group_title_of(group_by)
        rows: list[dict[str, Any]] = []
        serial = 0
        index = 0
        while index < len(items):
            end = index
            while end < len(items) and items[end][key] == items[index][key]:
                end += 1
            group = items[index:end]
            count_label = "مشروع" if group_by == "customer" else "عميل"
            rows.append({"kind": "group", "title": f"{title(group[0])} — {len(group)} {count_label}"})
            for item in group:
                serial += 1
                rows.append({**item, "serial": serial})
            rows.append({"kind": "total", "title": "الإجمالى", **_sums(group)})
            index = end
        return rows

    @staticmethod
    def cards(items: list[dict[str, Any]]) -> dict[str, Any]:
        return {**_sums(items), "rows": len(items),
                "projects": len({r["project_id"] for r in items if r["project_id"]}),
                "customers": len({r["customer_id"] for r in items if r["customer_id"]})}


def _group_title_of(group_by: str):  # noqa: ANN202
    return (lambda r: r["customer_name"]) if group_by == "customer" else (lambda r: r["project_name"])


__all__ = ["CustomersProjectsTotalService", "GROUP_TITLES", "NO_CUSTOMER", "NO_PROJECT", "ReportFilters"]
