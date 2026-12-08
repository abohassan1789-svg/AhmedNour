"""مستودع «جرس الإشعارات» — قراءة إشعارات «تكويد العقارات» مع ما عُلِّم «تمّ» (المرحلة 11، الخطوة 11-5).

* الإشعارات من ``realty.property_reminders`` ومعها كود العقار واسمه ونوعه.
* ``realty.reminder_dismissals`` (السكريبت 0010): ما عُلِّم «تمّ»، بمفتاح العقار + البيان + تاريخ الاستحقاق.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db

ENTITY = "realty.reminder_dismissals"
SOURCE_PROPERTY = "property"

_ITEMS = """
    SELECT r.id, r.property_id, r.description, r.due_date, r.alert_days,
           p.property_code, p.property_name, p.property_type,
           d.id IS NOT NULL AS dismissed, d.dismissed_at, u.full_name AS dismissed_by_name, u.username AS dismissed_by_user
      FROM realty.property_reminders r
      JOIN realty.properties p ON p.id = r.property_id
      LEFT JOIN realty.reminder_dismissals d
             ON d.source = 'property' AND d.property_id = r.property_id
            AND d.description = r.description AND d.due_date = r.due_date
      LEFT JOIN sec.app_users u ON u.id = d.dismissed_by
     ORDER BY r.due_date, p.property_code, r.line_no, r.id
"""


class RealtyBellRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    def items(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ إشعارات «تكويد العقارات» (بالاستحقاق)، ومع كلّ إشعار: هل عُلِّم «تمّ»؟"""
        return self._x(ex).fetch_all(_ITEMS)

    def item(self, reminder_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(
            "SELECT r.id, r.property_id, r.description, r.due_date, p.property_code, p.property_name "
            "FROM realty.property_reminders r JOIN realty.properties p ON p.id = r.property_id WHERE r.id = %s",
            [int(reminder_id)])

    def dismiss(self, property_id: int, description: str, due_date: dt.date, user_id: int | None,
                ex: Executor | None = None) -> int:
        return self._x(ex).execute(
            "INSERT INTO realty.reminder_dismissals (source, property_id, description, due_date, dismissed_by) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            [SOURCE_PROPERTY, int(property_id), description, due_date, user_id])

    def restore(self, property_id: int, description: str, due_date: dt.date, ex: Executor | None = None) -> int:
        return self._x(ex).execute(
            "DELETE FROM realty.reminder_dismissals WHERE source = %s AND property_id = %s "
            "AND description = %s AND due_date = %s",
            [SOURCE_PROPERTY, int(property_id), description, due_date])


__all__ = ["ENTITY", "SOURCE_PROPERTY", "RealtyBellRepository"]
