"""أوامر SQL لشاشة «العملاء» (الجدول ``biz.customers``) وحساب العميل.

**حساب العميل مطابق لاستعلام ``UnionCus`` في الأكسس حرفيًّا** (مصدر «كشف حساب عميل» ``ACCCUSTomer``
و«إجمالي مشاريع العملاء» ``TotalCus``)؛ وهو اتحاد ثلاث حركات للعميل:

* **تكلفة المشروع (مدين)** = ``total_amount`` (``AmountTotal``) لكلّ مشروع مالكه العميل (``customer_id``).
* **الأعمال الإضافية (مدين)** = ``amount`` من ``project_extra_works`` (``CustomerAdd``) حسب ``customer_id``.
* **المدفوعات (دائن)** = ``amount`` لحركات البنك (``TbFinansial``) التي فيها العميل وهي **ليست مصروفًا**
  (``is_expense = false`` = ``Masrofat = False``).
* **الرصيد** = التكلفة + الإضافي − المدفوعات (كعمود ``bal`` في ``TotalCus``).

والتجميع حسب المشروع (تبويب «مشاريع العميل») = ``TotalCus``: يُجمَع الاتحاد نفسه حسب رقم المشروع في كلّ حركة.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

_COLUMNS = ("id", "customer_name", "id_number", "license_no", "phone", "email", "address", "image_path",
            "row_version")
_SELECT = ", ".join(f"c.{c}" for c in _COLUMNS)
_WRITABLE = ("customer_name", "id_number", "license_no", "phone", "email", "address", "image_path")

# مجاميع الحساب لكلّ عميل (UnionCus مجمَّعًا حسب العميل).
_ACCOUNT_SQL = """
    SELECT c.id AS customer_id,
           COALESCE((SELECT SUM(p.total_amount) FROM biz.projects p WHERE p.customer_id = c.id), 0) AS cost,
           COALESCE((SELECT SUM(e.amount) FROM biz.project_extra_works e WHERE e.customer_id = c.id), 0) AS extra,
           COALESCE((SELECT SUM(b.amount) FROM biz.bank_transactions b
                      WHERE b.customer_id = c.id AND b.is_expense = false), 0) AS paid,
           (SELECT COUNT(*) FROM biz.projects p WHERE p.customer_id = c.id) AS projects_count,
           (SELECT COUNT(*) FROM biz.project_extra_works e WHERE e.customer_id = c.id) AS extra_count,
           (SELECT COUNT(*) FROM biz.bank_transactions b
             WHERE b.customer_id = c.id AND b.is_expense = false) AS payments_count
      FROM biz.customers c
"""

# حركات العميل (UnionCus) سطرًا سطرًا: kind = cost / extra / payment.
_UNION_SQL = """
    SELECT p.entry_date AS entry_date, p.id AS project_id, 'cost' AS kind, p.id AS ref_id,
           NULL::varchar AS description, NULL::varchar AS cheque_no,
           COALESCE(p.total_amount, 0) AS debit, 0::double precision AS credit, 1 AS seq
      FROM biz.projects p WHERE p.customer_id = %(c)s
    UNION ALL
    SELECT e.entry_date, e.project_id, 'extra', e.id, e.description, NULL,
           COALESCE(e.amount, 0), 0, 2
      FROM biz.project_extra_works e WHERE e.customer_id = %(c)s
    UNION ALL
    SELECT b.transaction_date, b.project_id, 'payment', b.id, b.description, b.cheque_no,
           0, COALESCE(b.amount, 0), 3
      FROM biz.bank_transactions b WHERE b.customer_id = %(c)s AND b.is_expense = false
"""

# اسم المشروع كما يظهر: 0 أو فارغ = «بدون مشروع»، وغير الموجود = «مشروع رقم N (غير موجود)».
_PROJECT_LABEL = """
    CASE WHEN COALESCE({col}, 0) = 0 THEN 'بدون مشروع'
         WHEN pr.id IS NULL THEN 'مشروع رقم ' || {col} || ' (غير موجود)'
         ELSE pr.project_name END
"""


def _limit(limit: int | None) -> str:
    return f" LIMIT {int(limit)}" if limit is not None else ""


class CustomerRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list_customers(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ العملاء بترتيب الرقم (ترتيب التنقّل، كما في الأكسس ``ORDER BY TCustomer.id``)."""
        return self._x(ex).fetch_all(f"SELECT {_SELECT} FROM biz.customers c ORDER BY c.id")

    def get_customer(self, customer_id: int, ex: Executor | None = None,
                     for_update: bool = False) -> dict[str, Any] | None:
        sql = f"SELECT {_SELECT} FROM biz.customers c WHERE c.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE" if for_update else ""), [customer_id])

    def find_by_name(self, name: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ العملاء بهذا الاسم، بصرف النظر عن حالة الأحرف والمسافات (في البيانات المنقولة اسم مكرَّر)."""
        return self._x(ex).fetch_all(
            f"SELECT {_SELECT} FROM biz.customers c WHERE lower(btrim(c.customer_name)) = lower(btrim(%s)) "
            "ORDER BY c.id", [name])

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.customers ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, customer_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.customers SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [customer_id] + extra)

    def delete(self, customer_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.customers WHERE id = %s{clause}", [customer_id] + extra)

    def references(self, customer_id: int, ex: Executor | None = None) -> dict[str, int]:
        """ما يمنع الحذف: كلّ جدول فيه رقم العميل (لا علاقة في القاعدة تمنعه، كما في الأكسس)."""
        tables = {"projects": "biz.projects", "extra_works": "biz.project_extra_works",
                  "bank": "biz.bank_transactions", "purchase_invoices": "biz.purchase_invoices",
                  "purchase_lines": "biz.purchase_invoice_lines", "contractor_invoices": "biz.contractor_invoices",
                  "contractor_lines": "biz.contractor_invoice_lines", "worker_lines": "biz.worker_account_lines",
                  "old_payments": "biz.old_customer_payments", "old_vouchers": "biz.old_receipt_vouchers"}
        sql = "SELECT " + ", ".join(f"(SELECT COUNT(*) FROM {t} WHERE customer_id = %(c)s) AS {k}"
                                    for k, t in tables.items())
        row = self._x(ex).fetch_one(sql, {"c": customer_id})
        return {k: int(row[k]) for k in tables}

    # ---- الحساب ---------------------------------------------------------------
    def account(self, customer_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(_ACCOUNT_SQL + " WHERE c.id = %s", [customer_id])

    def accounts(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_ACCOUNT_SQL + " ORDER BY c.id")

    def by_project_count(self, customer_id: int, ex: Executor | None = None) -> int:
        """عدد صفوف «مشاريع العميل» (مجموعات TotalCus للعميل)."""
        return int(self._x(ex).fetch_value(
            f"SELECT COUNT(DISTINCT COALESCE(u.project_id, 0)) FROM ({_UNION_SQL}) u", {"c": customer_id}))

    def by_project(self, customer_id: int, limit: int | None = None,
                   ex: Executor | None = None) -> list[dict[str, Any]]:
        """``TotalCus`` للعميل: لكلّ مشروع التكلفة والإضافي والمدفوع والرصيد وآخر دفعة — الأحدث رقمًا أوّلًا."""
        label = _PROJECT_LABEL.format(col="g.project_id")
        return self._x(ex).fetch_all(
            f"""
            SELECT g.project_id, pr.project_no, {label} AS project_name,
                   g.cost, g.extra, g.paid, g.cost + g.extra - g.paid AS balance,
                   g.payments_count, g.last_payment
              FROM (SELECT COALESCE(u.project_id, 0) AS project_id,
                           COALESCE(SUM(u.debit) FILTER (WHERE u.kind = 'cost'), 0) AS cost,
                           COALESCE(SUM(u.debit) FILTER (WHERE u.kind = 'extra'), 0) AS extra,
                           COALESCE(SUM(u.credit) FILTER (WHERE u.kind = 'payment'), 0) AS paid,
                           COUNT(*) FILTER (WHERE u.kind = 'payment') AS payments_count,
                           MAX(u.entry_date) FILTER (WHERE u.kind = 'payment') AS last_payment
                      FROM ({_UNION_SQL}) u GROUP BY COALESCE(u.project_id, 0)) g
              LEFT JOIN biz.projects pr ON pr.id = g.project_id
             ORDER BY g.project_id DESC{_limit(limit)}
            """, {"c": customer_id})

    def payments(self, customer_id: int, limit: int | None = None,
                 project_id: int | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """مدفوعات العميل (حركات البنك غير المصروفة) — الأحدث أوّلًا."""
        label = _PROJECT_LABEL.format(col="b.project_id")
        where = " AND COALESCE(b.project_id, 0) = %(p)s" if project_id is not None else ""
        return self._x(ex).fetch_all(
            f"""
            SELECT b.id, b.transaction_date, b.cheque_no, b.amount, b.project_id, {label} AS project_name,
                   b.description
              FROM biz.bank_transactions b LEFT JOIN biz.projects pr ON pr.id = b.project_id
             WHERE b.customer_id = %(c)s AND b.is_expense = false{where}
             ORDER BY b.transaction_date DESC NULLS LAST, b.id DESC{_limit(limit)}
            """, {"c": customer_id, "p": project_id})

    def extra_works(self, customer_id: int, limit: int | None = None,
                    ex: Executor | None = None) -> list[dict[str, Any]]:
        """الأعمال الإضافية للعميل (``CustomerAdd``) — الأحدث أوّلًا."""
        label = _PROJECT_LABEL.format(col="e.project_id")
        return self._x(ex).fetch_all(
            f"""
            SELECT e.id, e.entry_date, e.amount, e.project_id, {label} AS project_name, e.description
              FROM biz.project_extra_works e LEFT JOIN biz.projects pr ON pr.id = e.project_id
             WHERE e.customer_id = %(c)s
             ORDER BY e.entry_date DESC NULLS LAST, e.id DESC{_limit(limit)}
            """, {"c": customer_id})

    def statement(self, customer_id: int, project_id: int | None = None,
                  ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات «كشف حساب عميل» (UnionCus) بترتيب التاريخ؛ ومع ``project_id`` حركات مشروع واحد فقط."""
        label = _PROJECT_LABEL.format(col="u.project_id")
        where = " WHERE COALESCE(u.project_id, 0) = %(p)s" if project_id is not None else ""
        return self._x(ex).fetch_all(
            f"""
            SELECT u.*, {label} AS project_name
              FROM ({_UNION_SQL}) u LEFT JOIN biz.projects pr ON pr.id = u.project_id{where}
             ORDER BY u.entry_date NULLS FIRST, u.seq, u.ref_id
            """, {"c": customer_id, "p": project_id})
