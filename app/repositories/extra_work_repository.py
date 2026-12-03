"""أوامر SQL لشاشة «الأعمال الإضافية للمشاريع» (الجدول ``biz.project_extra_works`` = ``CustomerAdd`` في الأكسس).

* الحقول كما في الجدول: ``entry_date`` (``Date123``) · ``project_id`` (``Proj1``) · ``customer_id`` (``cusName2``)
  · ``amount`` (``Amunt``) · ``description`` (``Bian``). و``image_path``/``image_path2`` لا تمسّهما الشاشة (8-ب).
* **عميل العمل الإضافي = عميل المشروع** (``z2_AfterUpdate`` في الأكسس: ``DLookup(Cuspr.CusName, id = المشروع)``).
* **حساب المشروع** كما في كشف حساب المشروع المعتمد (``UnionCus`` للمشروع): القيمة (``total_amount``)
  + الأعمال الإضافية للمشروع − حركات البنك للمشروع غير المصروفة (``is_expense = false``).
* كلّ استعلام يصفّي بعمود مفهرس (``project_id`` و``customer_id`` في 0004)، ولا يُحمَّل من التبويبات إلا ما
  يُعرض (``LIMIT``) — للعمل على عدّة أجهزة وعبر الشبكة.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

_WRITABLE = ("entry_date", "project_id", "customer_id", "amount", "description")

# اسم المشروع كما يظهر: 0 أو فارغ = «بدون مشروع»، وغير الموجود = «مشروع رقم N (غير موجود)».
_PROJECT_LABEL = """
    CASE WHEN COALESCE(e.project_id, 0) = 0 THEN 'بدون مشروع'
         WHEN pr.id IS NULL THEN 'مشروع رقم ' || e.project_id || ' (غير موجود)'
         ELSE COALESCE(pr.project_full_name, pr.project_no || ' - ' || pr.project_name) END
"""
_SELECT = f"""
    SELECT e.id, e.entry_date, e.project_id, e.customer_id, e.amount, e.description, e.row_version,
           pr.project_no, {_PROJECT_LABEL} AS project_name, cu.customer_name
      FROM biz.project_extra_works e
      LEFT JOIN biz.projects pr ON pr.id = e.project_id
      LEFT JOIN biz.customers cu ON cu.id = e.customer_id
"""

# حساب المشروع في استعلام واحد (رحلة واحدة إلى الخادم).
_PROJECT_ACCOUNT_SQL = """
    SELECT p.id AS project_id, p.project_no, p.project_name, p.project_full_name, p.customer_id,
           c.customer_name, COALESCE(p.total_amount, 0) AS value,
           COALESCE((SELECT SUM(e.amount) FROM biz.project_extra_works e WHERE e.project_id = p.id), 0) AS extra,
           (SELECT COUNT(*) FROM biz.project_extra_works e WHERE e.project_id = p.id) AS extra_count,
           COALESCE((SELECT SUM(b.amount) FROM biz.bank_transactions b
                      WHERE b.project_id = p.id AND b.is_expense = false), 0) AS paid,
           (SELECT COUNT(*) FROM biz.bank_transactions b
             WHERE b.project_id = p.id AND b.is_expense = false) AS payments_count,
           (SELECT COUNT(*) FROM biz.project_extra_works e WHERE e.customer_id = p.customer_id) AS customer_extra_count
      FROM biz.projects p LEFT JOIN biz.customers c ON c.id = p.customer_id
     WHERE p.id = %s
"""


def _limit(limit: int | None) -> str:
    return f" LIMIT {int(limit)}" if limit is not None else ""


class ExtraWorkRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list_works(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ الأعمال الإضافية بترتيب الرقم (ترتيب التنقّل، كما في الأكسس)."""
        return self._x(ex).fetch_all(_SELECT + " ORDER BY e.id")

    def get_work(self, work_id: int, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        sql = _SELECT + " WHERE e.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE OF e" if for_update else ""), [work_id])

    def projects(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة المشاريع (``NameTProject``) مع عميل كلّ مشروع (``Cuspr``)."""
        return self._x(ex).fetch_all(
            "SELECT p.id, p.project_no, p.project_name, p.project_full_name, p.customer_id, c.customer_name "
            "  FROM biz.projects p LEFT JOIN biz.customers c ON c.id = p.customer_id ORDER BY p.project_no, p.id")

    def project_customer(self, project_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        """المشروع وعميله — للتحقّق عند الحفظ (``DLookup`` في الأكسس)."""
        return self._x(ex).fetch_one("SELECT id, customer_id FROM biz.projects WHERE id = %s", [project_id])

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.project_extra_works ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, work_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.project_extra_works SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [work_id] + extra)

    def delete(self, work_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.project_extra_works WHERE id = %s{clause}", [work_id] + extra)

    # ---- حساب المشروع والتبويبات ----------------------------------------------
    def project_account(self, project_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(_PROJECT_ACCOUNT_SQL, [project_id])

    def project_works(self, project_id: int, limit: int | None = None,
                      ex: Executor | None = None) -> list[dict[str, Any]]:
        """الأعمال الإضافية للمشروع — الأحدث أوّلًا."""
        return self._x(ex).fetch_all(
            _SELECT + f" WHERE e.project_id = %s ORDER BY e.entry_date DESC NULLS LAST, e.id DESC{_limit(limit)}",
            [project_id])

    def customer_works(self, customer_id: int, limit: int | None = None,
                       ex: Executor | None = None) -> list[dict[str, Any]]:
        """الأعمال الإضافية للعميل في كلّ مشاريعه — الأحدث أوّلًا."""
        return self._x(ex).fetch_all(
            _SELECT + f" WHERE e.customer_id = %s ORDER BY e.entry_date DESC NULLS LAST, e.id DESC{_limit(limit)}",
            [customer_id])

    def project_payments(self, project_id: int, limit: int | None = None,
                         ex: Executor | None = None) -> list[dict[str, Any]]:
        """مدفوعات المشروع (حركات البنك غير المصروفة) — الأحدث أوّلًا."""
        return self._x(ex).fetch_all(
            f"""
            SELECT b.id, b.transaction_date, b.cheque_no, b.amount, b.description
              FROM biz.bank_transactions b
             WHERE b.project_id = %s AND b.is_expense = false
             ORDER BY b.transaction_date DESC NULLS LAST, b.id DESC{_limit(limit)}
            """, [project_id])

    def totals(self, ex: Executor | None = None) -> dict[str, Any]:
        """إجمالي الأعمال الإضافية وعددها (للتصدير)."""
        return self._x(ex).fetch_one(
            "SELECT COUNT(*) AS count, COALESCE(SUM(amount), 0) AS amount FROM biz.project_extra_works")
