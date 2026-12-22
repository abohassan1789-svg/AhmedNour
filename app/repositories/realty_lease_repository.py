"""مستودع «عقود إيجار العقارات» — ``realty.leases`` و``realty.lease_cheques`` (المرحلة 11، الخطوة 11-3).

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

ENTITY = "realty.leases"
LINES_ENTITY = "realty.lease_cheques"
CODE_PREFIX = "LE"                       # اختصار «Lease» (الصورة المعتمدة 2026-12-08)
_WRITABLE = ("lease_code", "property_id", "tenant_name", "start_date", "duration_years", "end_date",
             "collection_method", "cheque_amount", "first_cheque_date", "first_cheque_no", "bank_name", "alert_days")
_HEAD = ("l.id, l.lease_code, l.property_id, l.tenant_name, l.start_date, l.duration_years, l.end_date, "
         "l.collection_method, l.cheque_amount, l.first_cheque_date, l.first_cheque_no, l.bank_name, l.alert_days, "
         "l.row_version, p.property_code, p.property_name, p.property_type, p.address AS property_address, customer.customer_name")
_CUSTOMER_JOIN = "LEFT JOIN realty.customers customer ON customer.id = p.customer_id"

_LIST = f"""
    SELECT {_HEAD},
           COALESCE(c.cheques_count, 0) AS cheques_count, COALESCE(c.cheques_total, 0) AS cheques_total,
           COALESCE(c.collected_count, 0) AS collected_count, c.next_cheque
      FROM realty.leases l
      JOIN realty.properties p ON p.id = l.property_id
      {_CUSTOMER_JOIN}
      LEFT JOIN LATERAL (SELECT COUNT(*) AS cheques_count, SUM(x.amount) AS cheques_total,
                                COUNT(*) FILTER (WHERE x.status = 'collected') AS collected_count,
                                MIN(x.cheque_date) FILTER (WHERE x.status = 'pending'
                                                             AND x.cheque_date >= CURRENT_DATE) AS next_cheque
                           FROM realty.lease_cheques x WHERE x.lease_id = l.id) c ON true
"""
# الترتيب: أرقام LE بالرقم، ثمّ غيرها بالنصّ.
_ORDER = """
     ORDER BY (l.lease_code ~* '^LE-[0-9]{1,15}$') DESC,
              CASE WHEN l.lease_code ~* '^LE-[0-9]{1,15}$'
                   THEN substring(l.lease_code from '[0-9]+$')::bigint END,
              upper(l.lease_code), l.id
"""
_CHEQUE_COLUMNS = "id, lease_id, line_no, cheque_no, cheque_date, amount, bank_name, alert_days, status"


class RealtyLeaseRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_LIST + _ORDER)

    def get(self, lease_id: int, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        sql = (f"SELECT {_HEAD} FROM realty.leases l JOIN realty.properties p ON p.id = l.property_id "
               f"{_CUSTOMER_JOIN} WHERE l.id = %s" + (" FOR UPDATE OF l" if for_update else ""))
        return self._x(ex).fetch_one(sql, [int(lease_id)])

    def cheques(self, lease_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(
            f"SELECT {_CHEQUE_COLUMNS} FROM realty.lease_cheques WHERE lease_id = %s ORDER BY line_no, id",
            [int(lease_id)])

    def next_code(self, ex: Executor | None = None) -> str:
        """أكبر رقم في أرقام «LE-رقم» + 1 (والأرقام اليدوية الأخرى لا تؤثّر)."""
        last = self._x(ex).fetch_value(
            "SELECT MAX(substring(lease_code from '[0-9]+$')::bigint) FROM realty.leases "
            "WHERE lease_code ~* '^LE-[0-9]{1,15}$'")
        return f"{CODE_PREFIX}-{int(last or 0) + 1}"

    def code_taken(self, code: str, exclude_id: int | None = None, ex: Executor | None = None) -> bool:
        return bool(self._x(ex).fetch_value(
            "SELECT EXISTS (SELECT 1 FROM realty.leases WHERE upper(lease_code) = upper(%s) "
            "AND id IS DISTINCT FROM %s)", [code, exclude_id]))

    def properties(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """العقارات لنافذة «اختيار العقار»، ومع كلّ عقار عدد عقوده."""
        return self._x(ex).fetch_all(
            "SELECT p.id, p.property_code, p.property_name, p.property_type, p.address, customer.customer_name, "
            "(SELECT COUNT(*) FROM realty.leases l WHERE l.property_id = p.id) AS leases_count "
            f"FROM realty.properties p {_CUSTOMER_JOIN} "
            "ORDER BY (p.property_code ~* '^RE-[0-9]{1,15}$') DESC, "
            "CASE WHEN p.property_code ~* '^RE-[0-9]{1,15}$' "
            "THEN substring(p.property_code from '[0-9]+$')::bigint END, upper(p.property_code), p.id")

    def property(self, property_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(
            "SELECT p.id, p.property_code, p.property_name, p.property_type, p.address, customer.customer_name "
            f"FROM realty.properties p {_CUSTOMER_JOIN} WHERE p.id = %s",
            [int(property_id)])

    def active_count(self, ex: Executor | None = None) -> int:
        """العقود السارية اليوم (اليوم بين البداية والنهاية)."""
        return int(self._x(ex).fetch_value(
            "SELECT COUNT(*) FROM realty.leases WHERE CURRENT_DATE BETWEEN start_date AND end_date") or 0)

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO realty.leases ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, lease_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = f"UPDATE realty.leases SET {', '.join(f'{c} = %s' for c in columns)} WHERE id = %s{clause}"
        return self._x(ex).execute(sql, [data[c] for c in columns] + [int(lease_id)] + extra)

    def delete(self, lease_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM realty.leases WHERE id = %s{clause}", [int(lease_id)] + extra)

    def replace_cheques(self, lease_id: int, rows: list[dict[str, Any]], ex: Executor | None = None) -> None:
        x = self._x(ex)
        x.execute("DELETE FROM realty.lease_cheques WHERE lease_id = %s", [int(lease_id)])
        for n, r in enumerate(rows, 1):
            x.execute("INSERT INTO realty.lease_cheques (lease_id, line_no, cheque_no, cheque_date, amount, bank_name, "
                      "alert_days, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                      [int(lease_id), n, r["cheque_no"], r["cheque_date"], r["amount"], r["bank_name"],
                       int(r["alert_days"]), r["status"]])


__all__ = ["CODE_PREFIX", "ENTITY", "LINES_ENTITY", "RealtyLeaseRepository"]
