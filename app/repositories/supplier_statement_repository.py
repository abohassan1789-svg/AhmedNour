"""أوامر SQL لـ«كشف حساب مورد» — **قراءة فقط**، ولا حقول جديدة.

الأكسس: التقرير ``AccSUp2`` على الاستعلام ``RepRes`` ← ``HissapRes`` (اتحاد ثلاثة أنواع من الحركات):

* **المدين:** بنود فواتير الشراء «مشتريات» (المرتجع لا يدخل) من نوع دفع «أجل» و«نقدى»، والقيمة ``total`` (= الكمية × السعر).
* **الدائن:** «قيمة الدفعة» ``amount_paid`` لفواتير «مشتريات» «نقدى» (سطر واحد لكلّ فاتورة، بلا مشروع)، وحركات البنك
  المصروفة للمورد ``bank_transactions.is_expense`` (بمشروعها وعميلها).
* الإجماليات في التقرير: ``Sum(depit)`` و``Sum(credit)`` والمتبقّي = المدين − الدائن.

**الفلاتر** (قرار المستخدم 2026-12-03، كشف حساب مقاول): المورد (فارغ = كلّ الموردين) · المشروع · من/إلى تاريخ الحركة.
والمشروع يصفّي بمشروع **البند** أو مشروع حركة البنك، فسداد الفواتير النقدية (بلا مشروع) لا يظهر مع تصفية المشروع
— كما في الأكسس (``HissapRes.ProjectName = TProject``). والتاريخ يكفي أحدهما.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.dashboard_repository import period_sql

PURCHASE = "مشتريات"
CREDIT = "أجل"
CASH = "نقدى"

# حركات المورد سطرًا سطرًا (HissapRes). seq يرتّب حركات اليوم الواحد: بنود الفواتير، ثم سداد النقدي، ثم الشيكات.
_UNION = """
    SELECT h.id AS ref_id, h.invoice_date AS entry_date,
           CASE WHEN h.payment_type = %(credit)s THEN 'credit_invoice' ELSE 'cash_invoice' END AS kind,
           h.supplier_id AS supplier_id, i.item_name AS item_text, l.quantity AS quantity, l.price AS price,
           COALESCE(l.total, 0) AS debit, 0::double precision AS credit,
           COALESCE(l.project_id, 0) AS project_id, COALESCE(l.customer_id, 0) AS customer_id,
           COALESCE(l.unit_id, 0) AS unit_id, NULL::varchar AS cheque_no, NULL::varchar AS description,
           l.id AS line_id, 1 AS seq
      FROM biz.purchase_invoices h
      JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id
      JOIN biz.purchase_items i ON i.id = l.item_id
     WHERE h.invoice_type = %(purchase)s AND h.payment_type IN (%(credit)s, %(cash)s)
    UNION ALL
    SELECT h.id, h.invoice_date, 'cash_paid', h.supplier_id, 'تحصيل فاتورة مشتريات نقدي' || COALESCE(h.cheque_no, ''),
           0, 0, 0, COALESCE(h.amount_paid, 0), 0, 0, 0, h.cheque_no, NULL, 0, 2
      FROM biz.purchase_invoices h
     WHERE h.invoice_type = %(purchase)s AND h.payment_type = %(cash)s
    UNION ALL
    SELECT b.id, b.transaction_date, 'bank', b.supplier_id, 'مدفوعات شيك رقم : ' || COALESCE(b.cheque_no, ''), 0, 0,
           0, COALESCE(b.amount, 0), COALESCE(b.project_id, 0), COALESCE(b.customer_id, 0), 0, b.cheque_no,
           b.description, 0, 3
      FROM biz.bank_transactions b
     WHERE b.is_expense = true AND COALESCE(b.supplier_id, 0) > 0
"""


class SupplierStatementRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def lines(self, *, supplier_id: int | None = None, project_id: int | None = None,
              date_from: dt.date | None = None, date_to: dt.date | None = None,
              ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات الكشف (استعلام واحد) بترتيب التاريخ ثم نوع الحركة ثم الرقم."""
        where = period_sql("u.entry_date", (date_from, date_to))
        if supplier_id is not None:
            where += " AND u.supplier_id = %(s)s"
        if project_id is not None:
            where += " AND u.project_id = %(prj)s"
        return self._x(ex).fetch_all(
            f"""
            SELECT u.ref_id, u.entry_date, u.kind, u.supplier_id, s.company_name AS supplier_name, u.item_text,
                   u.quantity, u.price, u.debit, u.credit, u.cheque_no, u.description,
                   u.project_id, pr.project_name, u.customer_id, cu.customer_name,
                   u.unit_id, un.unit_name, u.line_id, u.seq
              FROM ({_UNION}) u
              LEFT JOIN biz.suppliers s ON s.id = u.supplier_id
              LEFT JOIN biz.projects pr ON pr.id = u.project_id
              LEFT JOIN biz.customers cu ON cu.id = u.customer_id
              LEFT JOIN biz.project_units un ON un.id = u.unit_id
             WHERE true{where}
             ORDER BY u.entry_date NULLS FIRST, u.seq, u.ref_id, u.line_id
            """,
            {"credit": CREDIT, "cash": CASH, "purchase": PURCHASE, "s": supplier_id, "prj": project_id,
             "d1": date_from, "d2": date_to})

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث المنبثقة (عند فتحها فقط): ``prj`` المشاريع · ``sup`` الموردون."""
        if kind in ("prj", "sup"):
            from app.repositories.bank_repository import BankRepository

            return BankRepository(self.db).lookup(kind, ex)
        raise ValueError(kind)


__all__ = ["CASH", "CREDIT", "PURCHASE", "SupplierStatementRepository"]
