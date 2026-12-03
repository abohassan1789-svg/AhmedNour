"""مستودع «رصيد أوّل المدّة للبنك» — الأكسس: ``TCACHAW1`` ← ``biz.bank_opening_balances`` (سجلّ واحد).

* السجلّ = التاريخ (``balance_date`` ← ``date123``) والمبلغ (``opening_balance`` ← ``CASHAwel``)، ومعه آخر تعديل
  عليه من سجلّ التعديلات (المستخدم والوقت) **في استعلام واحد**.
* أثره في الحساب مبنيّ في ``bank_repository.UNION_SQL`` (``UUHissapBank``): يدخل الكشف «رصيد أول المدة» إذا كان
  أكبر من صفر فقط — ولا يتغيّر هنا شيء منه.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.bank_repository import ORDER_ASC, UNION_SQL
from app.repositories.versioning import version_clause

ENTITY = "biz.bank_opening_balances"
_WRITABLE = ("opening_balance", "balance_date")

_SELECT = f"""
    SELECT o.id, o.opening_balance, o.balance_date, o.serial_no, o.row_version,
           a.username AS changed_by, a.occurred_at AS changed_at
      FROM biz.bank_opening_balances o
      LEFT JOIN LATERAL (SELECT l.username, l.occurred_at FROM sec.audit_log l
                          WHERE l.entity = '{ENTITY}' AND l.entity_id = o.id::text
                          ORDER BY l.occurred_at DESC, l.id DESC LIMIT 1) a ON true
"""


class BankOpeningRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def get(self, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        """السجلّ الوحيد (أوّل سجلّ إن وُجد أكثر من واحد، كما يفتح نموذج الأكسس) مع آخر تعديل عليه."""
        sql = _SELECT + " ORDER BY o.id LIMIT 1" + (" FOR UPDATE OF o" if for_update else "")
        return self._x(ex).fetch_one(sql)

    def first_before(self, day: Any, ex: Executor | None = None) -> dict[str, Any] | None:
        """أقدم سطر في كشف البنك تاريخه قبل تاريخ الرصيد، ومعه عدد هذه السطور (``count``) — للتنبيه."""
        return self._x(ex).fetch_one(
            f"""
            SELECT COUNT(*) OVER () AS count, u.src, u.ref_id, u.entry_date, u.depit, u.credit
              FROM ({UNION_SQL}) u
             WHERE u.src <> 'OPEN' AND u.entry_date < %s
             ORDER BY {ORDER_ASC} LIMIT 1
            """, [day])

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.bank_opening_balances ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, record_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.bank_opening_balances SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [record_id] + extra)


__all__ = ["BankOpeningRepository", "ENTITY"]
