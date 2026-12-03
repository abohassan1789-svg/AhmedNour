"""أوامر SQL لـ«تقرير المشتريات» — **قراءة فقط**، ولا حقول جديدة.

الأكسس: التقرير ``RepPur`` على الاستعلام ``purchase_report`` = رأس فاتورة الشراء × بنودها × الصنف، مرتَّبًا
بتاريخ الفاتورة؛ وإجمالي السطر ``purchaseData.total`` (= الكمية × السعر، عمود محسوب في ``purchase_invoice_lines``)،
وإجمالي التقرير ``Sum([total])``.

**الفلاتر** (قرار المستخدم 2026-12-02 — النموذج 5 مع فلتر الصنف): المورد (رأس الفاتورة ``res_id``) · من/إلى
تاريخ الفاتورة · المشروع (**البند** ``purchaseData.ProjectName``) · الصنف (البند ``code_id``) · نوع الفاتورة
(مشتريات / مرتجع مشتريات ← ``op_type``). والفلتر الفارغ = الكلّ كما في الأكسس.

* **تطوير (القسم 7 في الخطّة):** الأكسس يصفّي ويعرض المشروع والعميل من **رأس** الفاتورة (``TypeShop``/
  ``cusName2``)، والرأس معبّأ في فاتورتين فقط؛ أمّا المشروع والمالك (العميل) والوحدة فحقيقتها في **البند**،
  فتؤخذ منه هنا.
* **تطوير:** في الأكسس لا يعمل شرط التاريخ إلا بالتاريخين معًا (``Between d1 And d2 … Is Null``)؛ وهنا يكفي أحدهما.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.dashboard_repository import period_sql

PURCHASE = "مشتريات"
RETURN = "مرتجع مشتريات"
INVOICE_TYPES = (PURCHASE, RETURN)


class PurchaseReportRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def lines(self, *, supplier_id: int | None = None, date_from: dt.date | None = None,
              date_to: dt.date | None = None, project_id: int | None = None, item_id: int | None = None,
              invoice_type: str | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطور التقرير (استعلام واحد) — كلّ بند فاتورة بصنفه ومورده ومشروعه ومالكه ووحدته."""
        if invoice_type is not None and invoice_type not in INVOICE_TYPES:
            raise ValueError(invoice_type)
        where = period_sql("h.invoice_date", (date_from, date_to))
        if supplier_id is not None:
            where += " AND h.supplier_id = %(sup)s"
        if project_id is not None:
            where += " AND COALESCE(l.project_id, 0) = %(prj)s"
        if item_id is not None:
            where += " AND l.item_id = %(itm)s"
        if invoice_type is not None:
            where += " AND h.invoice_type = %(typ)s"
        return self._x(ex).fetch_all(
            f"""
            SELECT l.id, h.id AS invoice_id, h.invoice_no, h.invoice_date, h.invoice_type, h.payment_type,
                   h.supplier_id, s.company_name AS supplier_name,
                   l.item_id, i.item_name, l.quantity, l.price, l.total,
                   COALESCE(l.project_id, 0) AS project_id, pr.project_name,
                   COALESCE(l.customer_id, 0) AS customer_id, c.customer_name,
                   COALESCE(l.unit_id, 0) AS unit_id, u.unit_name
              FROM biz.purchase_invoice_lines l
              JOIN biz.purchase_invoices h ON h.id = l.invoice_id
              JOIN biz.purchase_items i ON i.id = l.item_id
              LEFT JOIN biz.suppliers s ON s.id = h.supplier_id
              LEFT JOIN biz.projects pr ON pr.id = l.project_id
              LEFT JOIN biz.customers c ON c.id = l.customer_id
              LEFT JOIN biz.project_units u ON u.id = l.unit_id
             WHERE true{where}
             ORDER BY h.invoice_date, h.id, l.id
            """,
            {"d1": date_from, "d2": date_to, "sup": supplier_id, "prj": project_id, "itm": item_id,
             "typ": invoice_type})

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة نافذة البحث المنبثقة (عند فتحها فقط): ``prj`` المشاريع · ``sup`` الموردون · ``itm`` الأصناف."""
        if kind in ("prj", "sup"):
            from app.repositories.bank_repository import BankRepository

            return BankRepository(self.db).lookup(kind, ex)
        if kind == "itm":
            return self._x(ex).fetch_all(
                "SELECT id, item_name AS name, item_code FROM biz.purchase_items ORDER BY item_name, id")
        raise ValueError(kind)


__all__ = ["INVOICE_TYPES", "PURCHASE", "PurchaseReportRepository", "RETURN"]
