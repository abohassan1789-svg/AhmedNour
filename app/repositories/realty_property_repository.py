"""مستودع «تكويد العقارات» — ``realty.properties`` و``realty.property_reminders`` (المرحلة 11، الخطوة 11-2).

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

ENTITY = "realty.properties"
LINES_ENTITY = "realty.property_reminders"
CODE_PREFIX = "RE"                       # اختصار الاسم الإنجليزي «Real Estate» (قرار المستخدم 2026-12-08)
_WRITABLE = ("property_code", "property_name", "property_type", "address", "notes", "customer_id")

_LIST = """
    SELECT p.id, p.property_code, p.property_name, p.property_type, p.address, p.notes, p.row_version, p.customer_id, c.customer_name,
           COALESCE(r.reminders_count, 0) AS reminders_count, r.next_due
      FROM realty.properties p
      LEFT JOIN realty.customers c ON c.id = p.customer_id
      LEFT JOIN LATERAL (SELECT COUNT(*) AS reminders_count,
                                MIN(x.due_date) FILTER (WHERE x.due_date >= CURRENT_DATE) AS next_due
                           FROM realty.property_reminders x WHERE x.property_id = p.id) r ON true
"""
# الترتيب: أكواد RE بالرقم، ثمّ غيرها بالنصّ.
_ORDER = """
     ORDER BY (p.property_code ~* '^RE-[0-9]{1,15}$') DESC,
              CASE WHEN p.property_code ~* '^RE-[0-9]{1,15}$'
                   THEN substring(p.property_code from '[0-9]+$')::bigint END,
              upper(p.property_code), p.id
"""


class RealtyPropertyRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_LIST + _ORDER)

    def get(self, property_id: int, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        sql = ("SELECT p.id, p.property_code, p.property_name, p.property_type, p.address, p.notes, "
               "p.row_version, p.customer_id, c.customer_name FROM realty.properties p "
               "LEFT JOIN realty.customers c ON c.id = p.customer_id "
               "WHERE p.id = %s" + (" FOR UPDATE OF p" if for_update else ""))
        return self._x(ex).fetch_one(sql, [int(property_id)])

    def customer_exists(self, customer_id: int, ex: Executor) -> bool:
        return bool(ex.fetch_value("SELECT id FROM realty.customers WHERE id = %s FOR KEY SHARE", [customer_id]))

    def reminders(self, property_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(
            "SELECT id, property_id, line_no, description, due_date, alert_days FROM realty.property_reminders "
            "WHERE property_id = %s ORDER BY line_no, id", [int(property_id)])

    def next_code(self, ex: Executor | None = None) -> str:
        """أكبر رقم في أكواد «RE-رقم» + 1 (والأكواد اليدوية الأخرى لا تؤثّر)."""
        last = self._x(ex).fetch_value(
            "SELECT MAX(substring(property_code from '[0-9]+$')::bigint) FROM realty.properties "
            "WHERE property_code ~* '^RE-[0-9]{1,15}$'")
        return f"{CODE_PREFIX}-{int(last or 0) + 1}"

    def code_taken(self, code: str, exclude_id: int | None = None, ex: Executor | None = None) -> bool:
        return bool(self._x(ex).fetch_value(
            "SELECT EXISTS (SELECT 1 FROM realty.properties WHERE upper(property_code) = upper(%s) "
            "AND id IS DISTINCT FROM %s)", [code, exclude_id]))

    # ---- قائمة أنواع العقارات (0009) ------------------------------------------------
    def types(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """الأنواع بترتيبها، ومع كلّ نوع عدد العقارات التي تستعمله."""
        return self._x(ex).fetch_all(
            "SELECT t.id, t.type_name, t.sort_order, t.row_version, "
            "(SELECT COUNT(*) FROM realty.properties p WHERE upper(p.property_type) = upper(t.type_name)) AS used "
            "FROM realty.property_types t ORDER BY t.sort_order, t.id")

    def get_type(self, type_id: int, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(
            "SELECT id, type_name, sort_order, row_version FROM realty.property_types WHERE id = %s"
            + (" FOR UPDATE" if for_update else ""), [int(type_id)])

    def type_by_name(self, name: str, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(
            "SELECT id, type_name FROM realty.property_types WHERE upper(type_name) = upper(%s)", [name])

    def type_taken(self, name: str, exclude_id: int | None = None, ex: Executor | None = None) -> bool:
        return bool(self._x(ex).fetch_value(
            "SELECT EXISTS (SELECT 1 FROM realty.property_types WHERE upper(type_name) = upper(%s) "
            "AND id IS DISTINCT FROM %s)", [name, exclude_id]))

    def add_type(self, name: str, ex: Executor | None = None) -> int:
        return int(self._x(ex).fetch_value(
            "INSERT INTO realty.property_types (type_name, sort_order) "
            "VALUES (%s, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM realty.property_types)) RETURNING id", [name]))

    def rename_type(self, type_id: int, old: str, new: str, ex: Executor | None = None) -> int:
        """اسم النوع، وكلّ عقار يستعمله في المعاملة نفسها — يُعيد عدد العقارات التي تغيّرت."""
        x = self._x(ex)
        x.execute("UPDATE realty.property_types SET type_name = %s WHERE id = %s", [new, int(type_id)])
        return x.execute("UPDATE realty.properties SET property_type = %s WHERE upper(property_type) = upper(%s)",
                         [new, old])

    def delete_type(self, type_id: int, ex: Executor | None = None) -> int:
        return self._x(ex).execute("DELETE FROM realty.property_types WHERE id = %s", [int(type_id)])

    def totals(self, ex: Executor | None = None) -> dict[str, Any]:
        """عدد العقارات وآخر كود تلقائي — لكارت «العقارات»."""
        return self._x(ex).fetch_one(
            "SELECT COUNT(*) AS properties_count, "
            "(SELECT property_code FROM realty.properties WHERE property_code ~* '^RE-[0-9]{1,15}$' "
            " ORDER BY substring(property_code from '[0-9]+$')::bigint DESC LIMIT 1) AS last_code "
            "FROM realty.properties") or {"properties_count": 0, "last_code": None}

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO realty.properties ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, property_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE realty.properties SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [int(property_id)] + extra)

    def delete(self, property_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM realty.properties WHERE id = %s{clause}",
                                   [int(property_id)] + extra)

    def replace_reminders(self, property_id: int, rows: list[dict[str, Any]], ex: Executor | None = None) -> None:
        x = self._x(ex)
        x.execute("DELETE FROM realty.property_reminders WHERE property_id = %s", [int(property_id)])
        for n, r in enumerate(rows, 1):
            x.execute("INSERT INTO realty.property_reminders (property_id, line_no, description, due_date, alert_days) "
                      "VALUES (%s, %s, %s, %s, %s)",
                      [int(property_id), n, r["description"], r["due_date"], int(r["alert_days"])])


__all__ = ["CODE_PREFIX", "ENTITY", "LINES_ENTITY", "RealtyPropertyRepository"]
