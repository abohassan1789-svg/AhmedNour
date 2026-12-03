"""أوامر SQL لـ«كشف حساب عامل» — **قراءة فقط**، ولا حقول جديدة.

الأكسس: التقرير ``AccWORker`` على الاستعلام ``AccWorker`` ← ``UnionWorker`` (اتحاد ثلاثة أنواع من الحركات):

* **المدين:** بنود حركات حساب العمّال «أجل» و«نقدى» (ربط داخلي بالرأس)، والقيمة ``total`` (= الكمية × السعر).
* **الدائن:** «سداد قيمة فاتورة» ``amount_paid`` لحركات «نقدى» (سطر واحد لكلّ حركة، بلا مشروع)، وحركات البنك
  المصروفة للعامل ``bank_transactions.is_expense`` (بمشروعها وعميلها): «دفعات عمال : البيان».
* الإجماليات في التقرير: ``Sum(depit)`` و``Sum(credit)`` والمتبقّي = المدين − الدائن.

**الفلاتر** (قرار المستخدم 2026-12-03، كشفا المقاول والمورد): العامل (فارغ = كلّ العمّال) · المشروع · من/إلى تاريخ الحركة.
والمشروع يصفّي بمشروع **البند** أو مشروع حركة البنك، فسداد الحركات النقدية (بلا مشروع) لا يظهر مع تصفية المشروع
— كما في الأكسس (``UnionWorker.ProjectName = TProject``). والتاريخ يكفي أحدهما.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.dashboard_repository import period_sql

CREDIT = "أجل"
CASH = "نقدى"
WORKER_ACCOUNT = "حساب عمال"
WORKER_PAID = "دفعات عمال"
CASH_PAID_TEXT = "سداد قيمة فاتورة رقم : "

# حركات العامل سطرًا سطرًا (UnionWorker). seq يرتّب حركات اليوم الواحد: بنود الحركات، ثم سداد النقدي، ثم الشيكات.
_UNION = """
    SELECT h.id AS ref_id, h.invoice_date AS entry_date, 'line' AS kind, h.worker_id AS worker_id,
           l.item_name AS item_text, l.quantity AS quantity, l.price AS price,
           COALESCE(l.total, 0) AS debit, 0::double precision AS credit,
           COALESCE(l.project_id, 0) AS project_id, COALESCE(l.customer_id, 0) AS customer_id,
           COALESCE(l.unit_id, 0) AS unit_id, %(account)s AS bian, l.id AS line_id, 1 AS seq
      FROM biz.worker_account_entries h
      JOIN biz.worker_account_lines l ON l.entry_id = h.id
     WHERE h.payment_type IN (%(credit)s, %(cash)s)
    UNION ALL
    SELECT h.id, h.invoice_date, 'cash_paid', h.worker_id, %(cash_text)s || h.id, 0, 0, 0,
           COALESCE(h.amount_paid, 0), 0, 0, 0, %(cash_text)s || COALESCE(h.cheque_no, ''), 0, 2
      FROM biz.worker_account_entries h
     WHERE h.payment_type = %(cash)s
    UNION ALL
    SELECT b.id, b.transaction_date, 'bank', b.worker_id, 'دفعات عمال : ' || COALESCE(b.description, ''), 0, 0, 0,
           COALESCE(b.amount, 0), COALESCE(b.project_id, 0), COALESCE(b.customer_id, 0), 0, %(paid)s, 0, 3
      FROM biz.bank_transactions b
     WHERE b.is_expense = true AND COALESCE(b.worker_id, 0) > 0
"""


class WorkerStatementRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def lines(self, *, worker_id: int | None = None, project_id: int | None = None,
              date_from: dt.date | None = None, date_to: dt.date | None = None,
              ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات الكشف (استعلام واحد) بترتيب التاريخ ثم نوع الحركة ثم الرقم."""
        where = period_sql("u.entry_date", (date_from, date_to))
        if worker_id is not None:
            where += " AND u.worker_id = %(w)s"
        if project_id is not None:
            where += " AND u.project_id = %(prj)s"
        return self._x(ex).fetch_all(
            f"""
            SELECT u.ref_id, u.entry_date, u.kind, u.worker_id, w.worker_name, u.item_text,
                   u.quantity, u.price, u.debit, u.credit, u.bian,
                   u.project_id, pr.project_name, u.customer_id, cu.customer_name,
                   u.unit_id, un.unit_name, u.line_id, u.seq
              FROM ({_UNION}) u
              LEFT JOIN biz.workers w ON w.id = u.worker_id
              LEFT JOIN biz.projects pr ON pr.id = u.project_id
              LEFT JOIN biz.customers cu ON cu.id = u.customer_id
              LEFT JOIN biz.project_units un ON un.id = u.unit_id
             WHERE true{where}
             ORDER BY u.entry_date NULLS FIRST, u.seq, u.ref_id, u.line_id
            """,
            {"credit": CREDIT, "cash": CASH, "account": WORKER_ACCOUNT, "paid": WORKER_PAID,
             "cash_text": CASH_PAID_TEXT, "w": worker_id, "prj": project_id, "d1": date_from, "d2": date_to})

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث المنبثقة (عند فتحها فقط): ``prj`` المشاريع · ``wrk`` العمّال."""
        if kind in ("prj", "wrk"):
            from app.repositories.bank_repository import BankRepository

            return BankRepository(self.db).lookup(kind, ex)
        raise ValueError(kind)


__all__ = ["CASH", "CREDIT", "WORKER_ACCOUNT", "WORKER_PAID", "WorkerStatementRepository"]
