"""مستودع «التذكيرات والإشعارات» — ``realty.reminders`` و``realty.reminder_types`` (المرحلة 11، الخطوة 11-4).

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

ENTITY = "realty.reminders"
TYPES_ENTITY = "realty.reminder_types"
CODE_PREFIX = "RM"                       # اختصار «Reminder» (كـ RE للعقار وLE للعقد)
_WRITABLE = ("reminder_code", "description", "property_id", "reminder_type", "due_date", "alert_days", "notes")
_CODE_RE = "'^RM-[0-9]{1,15}$'"

_SELECT = """
    SELECT r.id, r.reminder_code, r.description, r.property_id, r.reminder_type, r.due_date, r.alert_days,
           r.notes, r.done_at, r.done_by, r.row_version,
           p.property_code, p.property_name, p.property_type,
           u.full_name AS done_by_name, u.username AS done_by_user
      FROM realty.reminders r
      LEFT JOIN realty.properties p ON p.id = r.property_id
      LEFT JOIN sec.app_users u ON u.id = r.done_by
"""
# ترتيب الجدول: ما لم يتمّ أوّلًا بتاريخ الاستحقاق، ثمّ ما تمّ (الأحدث استحقاقًا أوّلًا).
_ORDER = """
     ORDER BY (r.done_at IS NOT NULL),
              CASE WHEN r.done_at IS NULL THEN r.due_date END,
              CASE WHEN r.done_at IS NOT NULL THEN r.due_date END DESC,
              r.id
"""


class RealtyReminderRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_SELECT + _ORDER)

    def get(self, reminder_id: int, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        sql = _SELECT + " WHERE r.id = %s" + (" FOR UPDATE OF r" if for_update else "")
        return self._x(ex).fetch_one(sql, [int(reminder_id)])

    def next_code(self, ex: Executor | None = None) -> str:
        """أكبر رقم في أرقام «RM-رقم» + 1 (والأرقام اليدوية الأخرى لا تؤثّر)."""
        last = self._x(ex).fetch_value(
            "SELECT MAX(substring(reminder_code from '[0-9]+$')::bigint) FROM realty.reminders "
            f"WHERE reminder_code ~* {_CODE_RE}")
        return f"{CODE_PREFIX}-{int(last or 0) + 1}"

    def code_taken(self, code: str, exclude_id: int | None = None, ex: Executor | None = None) -> bool:
        return bool(self._x(ex).fetch_value(
            "SELECT EXISTS (SELECT 1 FROM realty.reminders WHERE upper(reminder_code) = upper(%s) "
            "AND id IS DISTINCT FROM %s)", [code, exclude_id]))

    def property_exists(self, property_id: int, ex: Executor | None = None) -> bool:
        return bool(self._x(ex).fetch_value(
            "SELECT EXISTS (SELECT 1 FROM realty.properties WHERE id = %s)", [int(property_id)]))

    def properties(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """العقارات لنافذة الاختيار المنبثقة، ومع كلّ عقار عدد تذكيراته."""
        return self._x(ex).fetch_all(
            "SELECT p.id, p.property_code, p.property_name, p.property_type, p.address, "
            "(SELECT COUNT(*) FROM realty.reminders r WHERE r.property_id = p.id) AS reminders_count "
            "FROM realty.properties p "
            "ORDER BY (p.property_code ~* '^RE-[0-9]{1,15}$') DESC, "
            "CASE WHEN p.property_code ~* '^RE-[0-9]{1,15}$' "
            "THEN substring(p.property_code from '[0-9]+$')::bigint END, upper(p.property_code), p.id")

    def count_for_property(self, property_id: int, ex: Executor | None = None) -> int:
        return int(self._x(ex).fetch_value(
            "SELECT COUNT(*) FROM realty.reminders WHERE property_id = %s", [int(property_id)]) or 0)

    # ---- قائمة أنواع التذكيرات ---------------------------------------------------------
    def types(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """الأنواع بترتيبها، ومع كلّ نوع عدد التذكيرات التي تستعمله."""
        return self._x(ex).fetch_all(
            "SELECT t.id, t.type_name, t.sort_order, t.row_version, "
            "(SELECT COUNT(*) FROM realty.reminders r WHERE upper(r.reminder_type) = upper(t.type_name)) AS used "
            "FROM realty.reminder_types t ORDER BY t.sort_order, t.id")

    def get_type(self, type_id: int, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(
            "SELECT id, type_name, sort_order, row_version FROM realty.reminder_types WHERE id = %s"
            + (" FOR UPDATE" if for_update else ""), [int(type_id)])

    def type_by_name(self, name: str, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(
            "SELECT id, type_name FROM realty.reminder_types WHERE upper(type_name) = upper(%s)", [name])

    def type_taken(self, name: str, exclude_id: int | None = None, ex: Executor | None = None) -> bool:
        return bool(self._x(ex).fetch_value(
            "SELECT EXISTS (SELECT 1 FROM realty.reminder_types WHERE upper(type_name) = upper(%s) "
            "AND id IS DISTINCT FROM %s)", [name, exclude_id]))

    def add_type(self, name: str, ex: Executor | None = None) -> int:
        return int(self._x(ex).fetch_value(
            "INSERT INTO realty.reminder_types (type_name, sort_order) "
            "VALUES (%s, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM realty.reminder_types)) RETURNING id", [name]))

    def rename_type(self, type_id: int, old: str, new: str, ex: Executor | None = None) -> int:
        """اسم النوع، وكلّ تذكير يستعمله في المعاملة نفسها — يُعيد عدد التذكيرات التي تغيّرت."""
        x = self._x(ex)
        x.execute("UPDATE realty.reminder_types SET type_name = %s WHERE id = %s", [new, int(type_id)])
        return x.execute("UPDATE realty.reminders SET reminder_type = %s WHERE upper(reminder_type) = upper(%s)",
                         [new, old])

    def delete_type(self, type_id: int, ex: Executor | None = None) -> int:
        return self._x(ex).execute("DELETE FROM realty.reminder_types WHERE id = %s", [int(type_id)])

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO realty.reminders ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, reminder_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE realty.reminders SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [int(reminder_id)] + extra)

    def delete(self, reminder_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM realty.reminders WHERE id = %s{clause}",
                                   [int(reminder_id)] + extra)

    def set_done(self, reminder_id: int, user_id: int | None, ex: Executor | None = None) -> int:
        """«✓ تمّ» (إن لم يكن تمّ من قبل) — يُعيد 1 إن تغيّر."""
        return self._x(ex).execute(
            "UPDATE realty.reminders SET done_at = now(), done_by = %s WHERE id = %s AND done_at IS NULL",
            [user_id, int(reminder_id)])

    def clear_done(self, reminder_id: int, ex: Executor | None = None) -> int:
        """«↶ إرجاع» — يُعيد 1 إن تغيّر."""
        return self._x(ex).execute(
            "UPDATE realty.reminders SET done_at = NULL, done_by = NULL WHERE id = %s AND done_at IS NOT NULL",
            [int(reminder_id)])


__all__ = ["CODE_PREFIX", "ENTITY", "RealtyReminderRepository", "TYPES_ENTITY"]
