"""أوامر SQL لشاشة «البنك» (الجدول ``biz.bank_transactions`` = ``TbFinansial`` في الأكسس) وكشف حساب البنك.

* الحقول كما في الجدول: ``transaction_date`` (``Data123``) · ``cheque_no`` (``NumChique``) · ``amount``
  (``Amount``) · ``project_id`` (``NProj``) · ``supplier_id`` (``Nsupplier``) · ``contractor_id`` (``NEng``) ·
  ``company_employee_id`` (``N3amel`` ← ``TBemp``) · ``description`` (``bian``) · ``is_expense`` (``Masrofat``)
  · ``customer_id`` (``cusName2``) · ``worker_id`` (``N3amelHis`` ← ``TbWORKER``).
* **كشف حساب البنك مطابق لاستعلام ``UUHissapBank`` في الأكسس حرفيًّا** (مصدر ``HissapPank`` ← التقرير
  ``AccBank``)؛ وهو اتحاد ستّ حركات:

  - رصيد أوّل المدّة (``TCACHAW1.CASHAwel``) مدين — **إن كان أكبر من صفر** فقط، والبيان «رصيد أول المدة».
  - حركات البنك غير المصروفة (``Masrofat = False``) مدين، والبيان «ايداع عن : » & ``bian``، والعامل فيها
    ``N3amel`` (عامل الشركة).
  - حركات البنك المصروفة (``Masrofat = True``) دائن، والبيان «مصروفات عن » & ``bian``، والعامل فيها
    ``N3amelHis`` (العامل).
  - «قيمة الدفعة» لفواتير المشتريات «نقدى» دائن («فاتورة مشتريات نقدى»، والمشروع ``TypeShop`` والمورد ``res_id``).
  - «قيمة الدفعة» لحركات حساب العمّال «نقدى» دائن («حساب عمال نقدى»، والعامل ``Worker_Id``).
  - «قيمة الدفعة» لعقود المقاولين «نقدى» دائن («حساب مقاولين نقدى»، والمقاول ``AGE_id``).

  والإيداعات = ``Sum(depit)``، والمسحوبات = ``Sum(credit)``، والمتبقّي = الفرق (كما في التقرير).
* كلّ استعلام يصفّي بأعمدة مفهرسة (0004)، والتبويبات بـ ``LIMIT`` — للعمل على عدّة أجهزة وعبر الشبكة.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

_WRITABLE = ("transaction_date", "cheque_no", "amount", "project_id", "supplier_id", "contractor_id",
             "company_employee_id", "description", "is_expense", "customer_id", "worker_id")
PARTY_COLUMNS = ("contractor_id", "supplier_id", "worker_id", "company_employee_id")

# اسم المشروع كما يظهر: 0 أو فارغ = فارغ، وغير الموجود = «مشروع رقم N (غير موجود)».
_PROJECT_LABEL = """
    CASE WHEN COALESCE({col}, 0) = 0 THEN NULL
         WHEN pr.id IS NULL THEN 'مشروع رقم ' || {col} || ' (غير موجود)'
         ELSE COALESCE(pr.project_full_name, pr.project_no || ' - ' || pr.project_name) END
"""

_SELECT = f"""
    SELECT b.id, b.transaction_date, b.cheque_no, b.amount, b.project_id, b.supplier_id, b.contractor_id,
           b.company_employee_id, b.description, b.is_expense, b.customer_id, b.worker_id, b.row_version,
           {_PROJECT_LABEL.format(col="b.project_id")} AS project_name,
           cu.customer_name, co.contractor_name, su.company_name AS supplier_name, wo.worker_name,
           em.employee_name
      FROM biz.bank_transactions b
      LEFT JOIN biz.projects pr ON pr.id = b.project_id
      LEFT JOIN biz.customers cu ON cu.id = b.customer_id
      LEFT JOIN biz.contractors co ON co.id = b.contractor_id
      LEFT JOIN biz.suppliers su ON su.id = b.supplier_id
      LEFT JOIN biz.workers wo ON wo.id = b.worker_id
      LEFT JOIN biz.company_employees em ON em.id = b.company_employee_id
"""

# UUHissapBank سطرًا سطرًا. src: OPEN / DEP / EXP / PUR / WRK / CON؛ و ord ترتيب الحركات في اليوم نفسه.
# prog/eng/sup/emp/cus كأعمدة الاستعلام في الأكسس (وبها تصفية HissapPank)، و party_kind/party_id جهة السطر
# للتجميع في «حسب الجهة».
UNION_SQL = """
    SELECT 'OPEN'::text AS src, o.id AS ref_id, o.balance_date AS entry_date,
           COALESCE(o.opening_balance, 0) AS depit, 0::double precision AS credit,
           0 AS prog, 0 AS eng, 0 AS sup, 0 AS emp, 0 AS cus, 'رصيد أول المدة'::varchar AS nch,
           'رصيد أول المدة'::text AS bian2, NULL::varchar AS description, 0 AS ord,
           NULL::text AS party_kind, 0 AS party_id
      FROM biz.bank_opening_balances o WHERE o.opening_balance > 0
    UNION ALL
    SELECT 'DEP', b.id, b.transaction_date, COALESCE(b.amount, 0), 0,
           COALESCE(b.project_id, 0), COALESCE(b.contractor_id, 0), COALESCE(b.supplier_id, 0),
           COALESCE(b.company_employee_id, 0), COALESCE(b.customer_id, 0), b.cheque_no,
           'ايداع عن : ' || COALESCE(b.description, ''), b.description, 1,
           CASE WHEN COALESCE(b.customer_id, 0) > 0 THEN 'cus' END, COALESCE(b.customer_id, 0)
      FROM biz.bank_transactions b WHERE b.is_expense = false
    UNION ALL
    SELECT 'EXP', b.id, b.transaction_date, 0, COALESCE(b.amount, 0),
           COALESCE(b.project_id, 0), COALESCE(b.contractor_id, 0), COALESCE(b.supplier_id, 0),
           COALESCE(b.worker_id, 0), COALESCE(b.customer_id, 0), b.cheque_no,
           'مصروفات عن ' || COALESCE(b.description, ''), b.description, 1,
           CASE WHEN COALESCE(b.contractor_id, 0) > 0 THEN 'con' WHEN COALESCE(b.supplier_id, 0) > 0 THEN 'sup'
                WHEN COALESCE(b.worker_id, 0) > 0 THEN 'wrk' WHEN COALESCE(b.company_employee_id, 0) > 0 THEN 'emp'
           END,
           CASE WHEN COALESCE(b.contractor_id, 0) > 0 THEN b.contractor_id WHEN COALESCE(b.supplier_id, 0) > 0
                THEN b.supplier_id WHEN COALESCE(b.worker_id, 0) > 0 THEN b.worker_id
                ELSE COALESCE(b.company_employee_id, 0) END
      FROM biz.bank_transactions b WHERE b.is_expense = true
    UNION ALL
    SELECT 'PUR', h.id, h.invoice_date, 0, COALESCE(h.amount_paid, 0),
           COALESCE(h.project_id, 0), 0, COALESCE(h.supplier_id, 0), 0, 0, h.cheque_no,
           'فاتورة مشتريات نقدى', NULL, 2, 'sup', COALESCE(h.supplier_id, 0)
      FROM biz.purchase_invoices h WHERE h.payment_type = 'نقدى'
    UNION ALL
    SELECT 'WRK', h.id, h.invoice_date, 0, COALESCE(h.amount_paid, 0),
           0, 0, 0, COALESCE(h.worker_id, 0), 0, h.cheque_no,
           'حساب عمال نقدى', NULL, 3, 'wrk', COALESCE(h.worker_id, 0)
      FROM biz.worker_account_entries h WHERE h.payment_type = 'نقدى'
    UNION ALL
    SELECT 'CON', h.id, h.invoice_date, 0, COALESCE(h.amount_paid, 0),
           0, COALESCE(h.contractor_id, 0), 0, 0, 0, h.cheque_no,
           'حساب مقاولين نقدى', NULL, 4, 'con', COALESCE(h.contractor_id, 0)
      FROM biz.contractor_invoices h WHERE h.payment_type = 'نقدى'
"""

# ترتيب الكشف: التاريخ، ثم رصيد أوّل المدّة، ثم حركات البنك برقمها، ثم الفواتير النقدية.
ORDER_ASC = "u.entry_date NULLS FIRST, u.ord, u.ref_id"
ORDER_DESC = "u.entry_date DESC NULLS LAST, u.ord DESC, u.ref_id DESC"

# أسماء الجهات في الكشف (prog/eng/sup/emp/cus) كما يعرضها تقرير AccBank بقوائمه.
_NAMES_JOIN = """
      LEFT JOIN biz.projects pr ON pr.id = u.prog
      LEFT JOIN biz.contractors co ON co.id = u.eng
      LEFT JOIN biz.suppliers su ON su.id = u.sup
      LEFT JOIN biz.workers wo ON wo.id = u.emp
      LEFT JOIN biz.customers cu ON cu.id = u.cus
"""
_NAMES_SELECT = f"""
       {_PROJECT_LABEL.format(col="u.prog")} AS project_name, co.contractor_name, su.company_name AS supplier_name,
       wo.worker_name, cu.customer_name
"""

# اسم جهة السطر في «حسب الجهة».
_PARTY_NAME = """
    CASE g.party_kind
         WHEN 'cus' THEN (SELECT customer_name FROM biz.customers WHERE id = g.party_id)
         WHEN 'con' THEN (SELECT contractor_name FROM biz.contractors WHERE id = g.party_id)
         WHEN 'sup' THEN (SELECT company_name FROM biz.suppliers WHERE id = g.party_id)
         WHEN 'wrk' THEN (SELECT worker_name FROM biz.workers WHERE id = g.party_id)
         WHEN 'emp' THEN (SELECT employee_name FROM biz.company_employees WHERE id = g.party_id)
    END
"""

# قوائم البحث عند الطلب: النوع ← (الجدول، عمود الاسم).
_LOOKUPS = {"con": ("biz.contractors", "contractor_name"), "sup": ("biz.suppliers", "company_name"),
            "wrk": ("biz.workers", "worker_name"), "emp": ("biz.company_employees", "employee_name"),
            "cus": ("biz.customers", "customer_name")}


def _limit(limit: int | None) -> str:
    return f" LIMIT {int(limit)}" if limit is not None else ""


def statement_filters(filters: dict[str, Any] | None) -> tuple[str, dict[str, Any]]:
    """شروط تصفية ``HissapPank``: التاريخ والمشروع والمقاول والمورد والعامل والعميل (كلٌّ اختياري)."""
    filters = filters or {}
    where: list[str] = []
    params: dict[str, Any] = {}
    if filters.get("date_from") is not None:
        where.append("u.entry_date >= %(d1)s")
        params["d1"] = filters["date_from"]
    if filters.get("date_to") is not None:
        where.append("u.entry_date < %(d2)s::date + 1")
        params["d2"] = filters["date_to"]
    for key, column in (("project_id", "prog"), ("contractor_id", "eng"), ("supplier_id", "sup"),
                        ("worker_id", "emp"), ("customer_id", "cus")):
        if filters.get(key):
            where.append(f"u.{column} = %({key})s")
            params[key] = int(filters[key])
    return (" WHERE " + " AND ".join(where)) if where else "", params


class BankRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list_transactions(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ الحركات بترتيب الرقم (ترتيب التنقّل، كما في الأكسس ``ORDER BY TbFinansial.id``)."""
        return self._x(ex).fetch_all(_SELECT + " ORDER BY b.id")

    def get_transaction(self, transaction_id: int, ex: Executor | None = None,
                        for_update: bool = False) -> dict[str, Any] | None:
        sql = _SELECT + " WHERE b.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE OF b" if for_update else ""), [transaction_id])

    def lookup(self, kind: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة واحدة عند الطلب (عند فتح نافذة البحث) — استعلام واحد، ولا يُحمَّل شيء عند فتح الشاشة.

        ``kind``: ``prj`` (المشاريع بعملائها) و``con`` و``sup`` و``wrk`` و``emp`` و``cus``."""
        if kind == "prj":
            return self._x(ex).fetch_all(
                """
                SELECT p.id, COALESCE(p.project_full_name, p.project_no || ' - ' || p.project_name) AS name,
                       p.project_no, p.customer_id, c.customer_name
                  FROM biz.projects p LEFT JOIN biz.customers c ON c.id = p.customer_id
                 ORDER BY p.project_no, p.id
                """)
        table, column = _LOOKUPS[kind]
        return self._x(ex).fetch_all(f"SELECT id, {column} AS name FROM {table} ORDER BY id")

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.bank_transactions ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, transaction_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.bank_transactions SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [transaction_id] + extra)

    def delete(self, transaction_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.bank_transactions WHERE id = %s{clause}",
                                   [transaction_id] + extra)

    def lock_reference(self, table: str, ref_id: int, ex: Executor) -> dict[str, Any] | None:
        """يقفل صفّ المرجع للمشاركة حتى نهاية الحفظ (فلا يُحذف من جهاز آخر في اللحظة نفسها)."""
        columns = "id, customer_id" if table == "biz.projects" else "id"
        return ex.fetch_one(f"SELECT {columns} FROM {table} WHERE id = %s FOR SHARE", [ref_id])

    # ---- حساب البنك -------------------------------------------------------------
    def account(self, ex: Executor | None = None) -> dict[str, Any]:
        """مجاميع كشف البنك لكلّ نوع حركة، وأعداد صفوف التبويبات — في استعلام واحد."""
        return self._x(ex).fetch_one(
            f"""
            SELECT COALESCE(SUM(u.depit) FILTER (WHERE u.src = 'OPEN'), 0) AS opening,
                   COUNT(*) FILTER (WHERE u.src = 'OPEN') AS opening_count,
                   COALESCE(SUM(u.depit) FILTER (WHERE u.src = 'DEP'), 0) AS deposits,
                   COUNT(*) FILTER (WHERE u.src = 'DEP') AS deposits_count,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src = 'EXP'), 0) AS expenses,
                   COUNT(*) FILTER (WHERE u.src = 'EXP') AS expenses_count,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src = 'PUR'), 0) AS cash_purchases,
                   COUNT(*) FILTER (WHERE u.src = 'PUR') AS cash_purchases_count,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src = 'WRK'), 0) AS cash_workers,
                   COUNT(*) FILTER (WHERE u.src = 'WRK') AS cash_workers_count,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src = 'CON'), 0) AS cash_contractors,
                   COUNT(*) FILTER (WHERE u.src = 'CON') AS cash_contractors_count,
                   COALESCE(SUM(u.depit), 0) AS depit, COALESCE(SUM(u.credit), 0) AS credit,
                   COUNT(*) AS lines_count,
                   COUNT(DISTINCT (COALESCE(u.party_kind, ''), u.party_id)) AS parties_count,
                   COUNT(DISTINCT u.prog) AS projects_count,
                   COUNT(DISTINCT date_trunc('month', u.entry_date)) AS months_count
              FROM ({UNION_SQL}) u
            """)

    def statement(self, filters: dict[str, Any] | None = None, limit: int | None = None,
                  ex: Executor | None = None, oldest_first: bool = False) -> list[dict[str, Any]]:
        """كشف حساب البنك (UUHissapBank مصفّى كـ HissapPank) بالتاريخ ورصيد تراكمي.

        مع ``limit``: آخر الحركات أوّلًا (تبويب «كشف البنك»)، أو أقدمها أوّلًا مع ``oldest_first`` (شاشة رصيد
        أوّل المدّة)؛ والرصيد التراكمي محسوب على كلّ الكشف."""
        where, params = statement_filters(filters)
        order = ORDER_DESC if limit is not None and not oldest_first else ORDER_ASC
        return self._x(ex).fetch_all(
            f"""
            SELECT u.*, {_NAMES_SELECT},
                   SUM(u.depit - u.credit) OVER (ORDER BY {ORDER_ASC}
                                                 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS balance
              FROM ({UNION_SQL}) u {_NAMES_JOIN}{where}
             ORDER BY {order}{_limit(limit)}
            """, params)

    def by_party(self, limit: int | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """«حسب الجهة»: لكلّ عميل ومقاول ومورد وعامل وعامل شركة (و«بدون جهة») — الأكبر حركةً أوّلًا."""
        return self._x(ex).fetch_all(
            f"""
            SELECT COALESCE(g.party_kind, '') || ':' || g.party_id AS id, g.party_kind, g.party_id,
                   {_PARTY_NAME} AS party_name, g.count, g.depit, g.credit, g.last_date
              FROM (SELECT u.party_kind, u.party_id, COUNT(*) AS count, SUM(u.depit) AS depit,
                           SUM(u.credit) AS credit, MAX(u.entry_date) AS last_date
                      FROM ({UNION_SQL}) u GROUP BY u.party_kind, u.party_id) g
             ORDER BY g.depit + g.credit DESC, g.party_kind, g.party_id{_limit(limit)}
            """)

    def by_project(self, limit: int | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """«حسب المشروع»: الإيداعات والمسحوبات لكلّ مشروع (و«بدون مشروع») — الأكبر حركةً أوّلًا."""
        return self._x(ex).fetch_all(
            f"""
            SELECT g.prog AS id, g.prog AS project_id,
                   CASE WHEN g.prog = 0 THEN 'بدون مشروع'
                        WHEN pr.id IS NULL THEN 'مشروع رقم ' || g.prog || ' (غير موجود)'
                        ELSE COALESCE(pr.project_full_name, pr.project_no || ' - ' || pr.project_name) END
                       AS project_name,
                   g.count, g.depit, g.credit, g.last_date
              FROM (SELECT u.prog, COUNT(*) AS count, SUM(u.depit) AS depit, SUM(u.credit) AS credit,
                           MAX(u.entry_date) AS last_date
                      FROM ({UNION_SQL}) u GROUP BY u.prog) g
              LEFT JOIN biz.projects pr ON pr.id = g.prog
             ORDER BY g.depit + g.credit DESC, g.prog{_limit(limit)}
            """)

    def by_month(self, limit: int | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """«حسب الشهر»: الإيداعات والمسحوبات ورصيد آخر الشهر — الأحدث أوّلًا."""
        return self._x(ex).fetch_all(
            f"""
            SELECT to_char(g.month, 'YYYY-MM') AS id, g.month, g.count, g.depit, g.credit,
                   SUM(g.depit - g.credit) OVER (ORDER BY g.month NULLS FIRST) AS balance
              FROM (SELECT date_trunc('month', u.entry_date) AS month, COUNT(*) AS count,
                           SUM(u.depit) AS depit, SUM(u.credit) AS credit
                      FROM ({UNION_SQL}) u GROUP BY 1) g
             ORDER BY g.month DESC NULLS LAST{_limit(limit)}
            """)

    def breakdown(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """«ملخّص الحساب»: لكلّ نوع حركة في الكشف عددها ومدينها ودائنها وآخر تاريخ."""
        return self._x(ex).fetch_all(
            f"""
            SELECT u.src, COUNT(*) AS count, SUM(u.depit) AS depit, SUM(u.credit) AS credit,
                   MAX(u.entry_date) AS last_date
              FROM ({UNION_SQL}) u GROUP BY u.src
            """)


__all__ = ["BankRepository", "PARTY_COLUMNS", "UNION_SQL", "statement_filters"]
