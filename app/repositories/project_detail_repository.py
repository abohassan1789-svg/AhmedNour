"""أوامر SQL لـ«التقرير التفصيلي للمشروع» (المرحلة 10-أ) — **قراءة فقط**، ولا حقول جديدة.

الأكسس: التقرير ``AccProject`` ومصدره ``RepProject`` ← الاستعلام الاتحادي ``unionprog`` (خمسة أجزاء، بالترتيب نفسه):

1. ``con`` عقود المقاولين: كلّ بنود ``Sallesdata`` (``contractor_invoice_lines``) بتاريخ رأسها — في «مصروفات».
2. ``pur`` فواتير المشتريات: كلّ بنود ``purchaseData`` (``purchase_invoice_lines``)، واسم الصنف من ``PruductMosh``
   بـ``code_id`` (``item_id`` هنا) — في «مصروفات».
3. ``exp`` المصروفات: حركات البنك ``N3amel > 0 AND Masrofat = True`` (``company_employee_id > 0 AND is_expense``)،
   والبيان «مصروفات» & البيان — في «مصروفات».
4. ``pay`` مدفوعات العملاء: حركات البنك ``Masrofat = False`` (``is_expense = false``)، والبيان «مدفوعات عملاء عن »
   & البيان — في «إيرادات» (``credit`` في الأكسس).
5. ``wrk`` حساب العمّال: كلّ بنود ``3ameldata`` (``worker_account_lines``) بتاريخ رأسها — في «مصروفات».

**المشروع والعميل والوحدة من السطر نفسه** (البند أو حركة البنك؛ والوحدة 0 لحركات البنك)، كما يصفّي ``RepProject``.
**تطوير (دون حقول جديدة):** «الجهة» من الرأس (المقاول/المورد/العامل/عامل الشركة/العميل)، واسم الوحدة من
``ProgData`` (مصدرها في تقرير الأكسس ``DataProg`` غير موجود)، والترتيب بالتاريخ.
**وطلب المستخدم (2026-12-03):** السطر بلا مشروع يُكتب «بدون مشروع»، والسطر على مشروع محذوف «مشروع رقم N (غير موجود)»،
و``project_state`` (``none``/``missing``/``ok``) ليُجمَع في الشاشة — فهذه السطور تدخل التقرير على «الكلّ» كالأكسس ولا
تدخل «أرباح المشاريع» (التي تحسب لكلّ مشروع موجود)، وهي سبب الفرق بين إجماليّي الشاشتين.
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.dashboard_repository import ALL_TIME, Period, period_params, period_sql

# ترتيب الأجزاء كما في ``unionprog`` (يُستعمل للترتيب داخل اليوم الواحد).
PARTS = ("con", "pur", "exp", "pay", "wrk")
CONTRACTS_LABEL = "عقود مقاولين"
PURCHASES_LABEL = "فواتير مشتريات"
EXPENSES_LABEL = "مصروفات"
PAYMENTS_LABEL = "مدفوعات عملاء عن "
WORKERS_LABEL = "حساب عمال"
NO_PROJECT = "بدون مشروع"

_UNION = f"""
    SELECT 1 AS ord, 'con' AS part, h.id AS ref_id, l.id AS line_id, h.invoice_date AS entry_date,
           l.project_id, l.customer_id, l.unit_id, '{CONTRACTS_LABEL}' AS description,
           c.contractor_name AS party_name, l.item_name, l.quantity, l.price,
           0::double precision AS revenue, l.total AS expense
      FROM biz.contractor_invoices h JOIN biz.contractor_invoice_lines l ON l.invoice_id = h.id
      LEFT JOIN biz.contractors c ON c.id = h.contractor_id
     WHERE true{{con}}
    UNION ALL
    SELECT 2, 'pur', h.id, l.id, h.invoice_date, l.project_id, l.customer_id, l.unit_id, '{PURCHASES_LABEL}',
           s.company_name, i.item_name, l.quantity, l.price, 0, l.total
      FROM biz.purchase_invoices h JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id
      LEFT JOIN biz.suppliers s ON s.id = h.supplier_id
      LEFT JOIN biz.purchase_items i ON i.id = l.item_id
     WHERE true{{pur}}
    UNION ALL
    SELECT 3, 'exp', b.id, b.id, b.transaction_date, b.project_id, b.customer_id, 0,
           '{EXPENSES_LABEL}' || COALESCE(b.description, ''), e.employee_name, '{EXPENSES_LABEL}', 0, 0, 0, b.amount
      FROM biz.bank_transactions b LEFT JOIN biz.company_employees e ON e.id = b.company_employee_id
     WHERE b.company_employee_id > 0 AND b.is_expense = true{{bank}}
    UNION ALL
    SELECT 4, 'pay', b.id, b.id, b.transaction_date, b.project_id, b.customer_id, 0,
           '{PAYMENTS_LABEL}' || COALESCE(b.description, ''), cu.customer_name, NULL, 0, 0, b.amount, 0
      FROM biz.bank_transactions b LEFT JOIN biz.customers cu ON cu.id = b.customer_id
     WHERE b.is_expense = false{{bank}}
    UNION ALL
    SELECT 5, 'wrk', h.id, l.id, h.invoice_date, l.project_id, l.customer_id, l.unit_id, '{WORKERS_LABEL}',
           w.worker_name, l.item_name, l.quantity, l.price, 0, l.total
      FROM biz.worker_account_entries h JOIN biz.worker_account_lines l ON l.entry_id = h.id
      LEFT JOIN biz.workers w ON w.id = h.worker_id
     WHERE true{{wrk}}
"""


def _eq(column: str, key: str, value: int | None) -> str:
    """شرط اختياري على عمود السطر (فارغ = الكلّ)؛ و``NULL`` في السطر لا يطابق أيّ قيمة كالأكسس."""
    return "" if value is None else f" AND {column} = %({key})s"


class ProjectDetailRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def lines(self, period: Period = ALL_TIME, project_id: int | None = None, customer_id: int | None = None,
              unit_id: int | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطور ``unionprog`` بالفلاتر (استعلام واحد)، بأسماء المشروع والعميل والوحدة، مرتَّبة بالتاريخ."""
        def where(alias: str, date_col: str, bank: bool = False) -> str:
            unit = "0" if bank else f"{alias}.unit_id"
            return (period_sql(date_col, period) + _eq(f"{alias}.project_id", "prj", project_id)
                    + _eq(f"{alias}.customer_id", "cus", customer_id) + _eq(unit, "unt", unit_id))

        union = _UNION.format(con=where("l", "h.invoice_date"), pur=where("l", "h.invoice_date"),
                              bank=where("b", "b.transaction_date", bank=True), wrk=where("l", "h.invoice_date"))
        params = period_params(period, project_id, cus=customer_id, unt=unit_id)
        return self._x(ex).fetch_all(
            f"""
            SELECT u.*,
                   CASE WHEN COALESCE(u.project_id, 0) = 0 THEN '{NO_PROJECT}'
                        WHEN pr.id IS NULL THEN 'مشروع رقم ' || u.project_id || ' (غير موجود)'
                        ELSE COALESCE(pr.project_full_name, pr.project_no || ' - ' || pr.project_name) END AS project_name,
                   CASE WHEN COALESCE(u.project_id, 0) = 0 THEN 'none'
                        WHEN pr.id IS NULL THEN 'missing' ELSE 'ok' END AS project_state,
                   cu.customer_name, un.unit_name
              FROM ({union}) u
              LEFT JOIN biz.projects pr ON pr.id = u.project_id
              LEFT JOIN biz.customers cu ON cu.id = u.customer_id
              LEFT JOIN biz.project_units un ON un.id = u.unit_id
             ORDER BY u.entry_date NULLS FIRST, u.ord, u.ref_id, u.line_id
            """, params)

    def extra_cost_rate(self, project_id: int | None, ex: Executor | None = None) -> float:
        """«نسبة التكلفة الإضافية» للمشروع المختار (``DiSADD``؛ كسر عشري) — صفر بلا مشروع كالأكسس."""
        if project_id is None:
            return 0.0
        value = self._x(ex).fetch_value("SELECT extra_cost_rate FROM biz.projects WHERE id = %s", (project_id,))
        return float(value or 0)

    def lookup(self, kind: str, project_id: int | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قوائم نوافذ البحث (عند فتحها فقط): ``prj`` المشاريع · ``cus`` العملاء · ``unt`` الوحدات (لمشروعها إن اختير)."""
        if kind == "prj":
            from app.repositories.bank_repository import BankRepository

            return BankRepository(self.db).lookup("prj", ex)
        if kind == "cus":
            return self._x(ex).fetch_all("SELECT id, customer_name AS name FROM biz.customers ORDER BY id")
        if kind == "unt":
            only = "" if project_id is None else " WHERE u.project_id = %(prj)s"
            return self._x(ex).fetch_all(
                f"""
                SELECT u.id, u.unit_name AS name, u.project_id,
                       COALESCE(p.project_full_name, p.project_no || ' - ' || p.project_name) AS project_name
                  FROM biz.project_units u LEFT JOIN biz.projects p ON p.id = u.project_id{only}
                 ORDER BY u.project_id, u.id
                """, {"prj": project_id})
        raise ValueError(kind)


__all__ = ["PARTS", "ProjectDetailRepository"]
