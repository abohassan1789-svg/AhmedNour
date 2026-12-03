"""أوامر SQL لـ«تقرير عقود المقاولين» — **قراءة فقط**، ولا حقول جديدة.

المصدر: عقود مقاولي الباطن — رأس ``biz.contractor_invoices`` (الأكسس ``sallesHead`` + ``TbAgent``) وبنوده
``biz.contractor_invoice_lines`` (الأكسس ``Sallesdata``)؛ وإجمالي السطر ``total`` (= الكمية × السعر، عمود محسوب).
تقرير جديد غير موجود في الأكسس كتقرير مستقلّ.

**الفلاتر:** المقاول (رأس العقد) · من/إلى تاريخ العقد · المشروع (**البند**) · وصف البند (نصّ حرّ في العقود
فهو بحث نصّي لا قائمة أصناف) · نوع الدفع (أجل / نقدى). ولا فلتر لنوع الفاتورة: كلّ العقود «حساب مقاول».
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.dashboard_repository import period_sql

CREDIT = "أجل"
CASH = "نقدى"
PAYMENT_TYPES = (CREDIT, CASH)


def like_pattern(text: str) -> str:
    """نمط ``ILIKE`` لبحث «يحتوي» مع تعطيل رموز البدل في نصّ المستخدم."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class ContractsReportRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def lines(self, *, contractor_id: int | None = None, date_from: dt.date | None = None,
              date_to: dt.date | None = None, project_id: int | None = None, item_text: str | None = None,
              payment_type: str | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطور التقرير (استعلام واحد) — كلّ بند عقد بمقاوله ومشروعه ومالكه ووحدته."""
        if payment_type is not None and payment_type not in PAYMENT_TYPES:
            raise ValueError(payment_type)
        where = period_sql("h.invoice_date", (date_from, date_to))
        if contractor_id is not None:
            where += " AND h.contractor_id = %(con)s"
        if project_id is not None:
            where += " AND COALESCE(l.project_id, 0) = %(prj)s"
        if item_text:
            where += " AND l.item_name ILIKE %(itm)s"
        if payment_type is not None:
            where += " AND h.payment_type = %(pay)s"
        return self._x(ex).fetch_all(
            f"""
            SELECT l.id, h.id AS invoice_id, h.id AS invoice_no, h.invoice_date, h.payment_type,
                   h.cheque_no, h.amount_paid,
                   h.contractor_id, k.contractor_name,
                   l.item_name, l.quantity, l.price, l.total,
                   COALESCE(l.project_id, 0) AS project_id, pr.project_name,
                   COALESCE(l.customer_id, 0) AS customer_id, c.customer_name,
                   COALESCE(l.unit_id, 0) AS unit_id, u.unit_name
              FROM biz.contractor_invoice_lines l
              JOIN biz.contractor_invoices h ON h.id = l.invoice_id
              LEFT JOIN biz.contractors k ON k.id = h.contractor_id
              LEFT JOIN biz.projects pr ON pr.id = l.project_id
              LEFT JOIN biz.customers c ON c.id = l.customer_id
              LEFT JOIN biz.project_units u ON u.id = l.unit_id
             WHERE true{where}
             ORDER BY h.invoice_date, h.id, l.id
            """,
            {"d1": date_from, "d2": date_to, "con": contractor_id, "prj": project_id,
             "itm": like_pattern(item_text) if item_text else None, "pay": payment_type})

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة نافذة البحث المنبثقة (عند فتحها فقط): ``prj`` المشاريع · ``con`` المقاولون."""
        if kind in ("prj", "con"):
            from app.repositories.bank_repository import BankRepository

            return BankRepository(self.db).lookup(kind, ex)
        raise ValueError(kind)


__all__ = ["CASH", "CREDIT", "ContractsReportRepository", "PAYMENT_TYPES", "like_pattern"]
