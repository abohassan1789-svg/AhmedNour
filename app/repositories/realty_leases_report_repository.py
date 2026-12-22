"""أوامر SQL لـ«تقرير الإيجارات» (قسم العقارات — المرحلة 11، الخطوة 11-7) — **قراءة فقط**.

المصدر: ``realty.lease_cheques`` (سطر لكلّ شيك) مع رأس العقد ``realty.leases`` والعقار ``realty.properties``
(السكريبتان 0008 و0011). لا جداول ولا حقول جديدة؛ والمبالغ للعرض فقط (قرار المستخدم).

**الفلاتر (بنود المستخدم 2026-12-08):** العقار · المستأجر (جزء من الاسم) · من/إلى بتاريخ الشيك · البنك (بنك الشيك
نفسه) · طريقة التحصيل · حالة الشيك (لم يُحصَّل · محصَّل · مرتجع · **متأخر** = لم يُحصَّل وفات تاريخه).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.contracts_report_repository import like_pattern
from app.repositories.dashboard_repository import period_sql

PENDING, COLLECTED, RETURNED, LATE = "pending", "collected", "returned", "late"
STATUS_FILTERS = (PENDING, COLLECTED, RETURNED, LATE)
METHOD_CODES = ("monthly", "quarterly", "semiannual", "annual")

# ترتيب العقود: «LE-رقم» بالرقم أوّلًا ثمّ غيرها (كشاشة العقود)
_LEASE_ORDER = ("(l.lease_code ~* '^LE-[0-9]{1,15}$') DESC, "
                "CASE WHEN l.lease_code ~* '^LE-[0-9]{1,15}$' THEN substring(l.lease_code from '[0-9]+$')::bigint END, "
                "upper(l.lease_code), l.id")
_PROPERTY_ORDER = ("(p.property_code ~* '^RE-[0-9]{1,15}$') DESC, "
                   "CASE WHEN p.property_code ~* '^RE-[0-9]{1,15}$' "
                   "THEN substring(p.property_code from '[0-9]+$')::bigint END, upper(p.property_code), p.id")


class RealtyLeasesReportRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def cheques(self, *, property_id: int | None = None, tenant_text: str | None = None,
                customer_text: str | None = None, customer_id: int | None = None, tenant_exact: bool = False,
                date_from: dt.date | None = None, date_to: dt.date | None = None, bank_name: str | None = None,
                method: str | None = None, status: str | None = None, today: dt.date | None = None,
                ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطور التقرير (استعلام واحد): كلّ شيك بعقده وعقاره، مرتَّبة بالعقد ثمّ ترتيب الشيك في جدوله."""
        if status is not None and status not in STATUS_FILTERS:
            raise ValueError(status)
        if method is not None and method not in METHOD_CODES:
            raise ValueError(method)
        where = period_sql("c.cheque_date", (date_from, date_to))
        if property_id is not None:
            where += " AND l.property_id = %(prop)s"
        if customer_id is not None:
            where += " AND p.customer_id = %(customer_id)s"
        elif customer_text:
            where += " AND customer.customer_name ILIKE %(customer)s"
        if tenant_text:
            where += " AND l.tenant_name = %(tenant)s" if tenant_exact else " AND l.tenant_name ILIKE %(tenant)s"
        if bank_name:
            where += " AND upper(btrim(c.bank_name)) = upper(btrim(%(bank)s))"
        if method is not None:
            where += " AND l.collection_method = %(method)s"
        if status == LATE:
            where += " AND c.status = 'pending' AND c.cheque_date < %(today)s"
        elif status is not None:
            where += " AND c.status = %(status)s"
        return self._x(ex).fetch_all(
            f"""
            SELECT c.id, c.lease_id, c.line_no, c.cheque_no, c.cheque_date, c.amount, c.bank_name, c.alert_days,
                   c.status, l.lease_code, l.tenant_name, l.start_date, l.end_date, l.duration_years,
                   l.collection_method, l.property_id, p.property_code, p.property_name, p.property_type,
                   customer.customer_name
              FROM realty.lease_cheques c
              JOIN realty.leases l ON l.id = c.lease_id
              JOIN realty.properties p ON p.id = l.property_id
              LEFT JOIN realty.customers customer ON customer.id = p.customer_id
             WHERE true{where}
             ORDER BY {_LEASE_ORDER}, c.line_no, c.id
            """,
            {"d1": date_from, "d2": date_to, "prop": property_id,
             "customer": like_pattern(customer_text) if customer_text else None,
             "customer_id": customer_id, "bank": bank_name,
             "tenant": like_pattern(tenant_text) if tenant_text and not tenant_exact else tenant_text,
             "method": method, "status": status, "today": today or dt.date.today()})

    def banks(self, ex: Executor | None = None) -> list[str]:
        """أسماء البنوك المستعملة في الشيكات (لقائمة فلتر «البنك»)."""
        rows = self._x(ex).fetch_all(
            "SELECT MIN(btrim(bank_name)) AS bank_name FROM realty.lease_cheques "
            "GROUP BY upper(btrim(bank_name)) ORDER BY 1")
        return [r["bank_name"] for r in rows]

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """تُحمّل الأسماء عند فتح العدسة فقط، دون تكرار المستأجر مع تعدد العقود."""
        if kind == "realty_customer":
            return self._x(ex).fetch_all(
                "SELECT id, customer_name FROM realty.customers ORDER BY customer_name, id")
        if kind == "tenant":
            return self._x(ex).fetch_all(
                "SELECT MIN(id) AS id, tenant_name FROM realty.leases GROUP BY tenant_name ORDER BY tenant_name")
        if kind != "rlt":
            raise ValueError(kind)
        return self._x(ex).fetch_all(
            "SELECT p.id, p.property_code, p.property_name AS name, p.property_type "
            f"FROM realty.properties p ORDER BY {_PROPERTY_ORDER}")


__all__ = ["COLLECTED", "LATE", "METHOD_CODES", "PENDING", "RETURNED", "RealtyLeasesReportRepository",
           "STATUS_FILTERS"]
