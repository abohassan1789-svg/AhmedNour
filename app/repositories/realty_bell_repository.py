"""مستودع «جرس الإشعارات» — قراءة إشعارات «تكويد العقارات» و**شيكات عقود الإيجار** مع ما عُلِّم «تمّ»
(المرحلة 11، الخطوتان 11-5 و11-3).

* المصدر ``property``: ``realty.property_reminders`` ومعها كود العقار واسمه ونوعه.
* المصدر ``lease`` (11-3): ``realty.lease_cheques`` غير المحصَّلة (المحصَّل يخرج من الجرس — قرار المستخدم)، وتاريخ
  الاستحقاق = تاريخ الشيك، وبيان الإشعار «شيك إيجار رقم … — المستأجر (رقم العقد)».
* المصدر ``manual`` (11-4): ``realty.reminders`` — «التذكيرات والإشعارات» اليدوية (العقار اختياري: الفارغ = «تذكير
  عامّ»)، و«✓ تمّ» لها في السجلّ نفسه (``done_at``) لا في ``realty.reminder_dismissals`` (عقاره إلزامي).
* ``realty.reminder_dismissals`` (السكريبت 0010): ما عُلِّم «تمّ» للمصدرين الأوّلين، بمفتاح المصدر + العقار + البيان +
  تاريخ الاستحقاق.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db

ENTITY = "realty.reminder_dismissals"
SOURCE_PROPERTY = "property"

SOURCE_LEASE = "lease"
SOURCE_MANUAL = "manual"                 # 11-4 «التذكيرات والإشعارات»
GENERAL_NAME = "تذكير عامّ"                # التذكير بلا عقار
# بيان إشعار الشيك (وهو جزء من مفتاح «تمّ»: إن تغيّر رقم الشيك أو المستأجر عاد الشيك إلى الجرس)
LEASE_DESCRIPTION = ("'شيك إيجار رقم ' || c.cheque_no || ' — ' || l.tenant_name || ' (' || l.lease_code || ')'")

_DISMISS_COLUMNS = ("d.id IS NOT NULL AS dismissed, d.dismissed_at, u.full_name AS dismissed_by_name, "
                    "u.username AS dismissed_by_user")
_ITEMS = f"""
    SELECT 'property' AS source, r.id, r.property_id, NULL::integer AS lease_id, NULL::varchar AS lease_code,
           r.description, r.due_date, r.alert_days, NULL::numeric AS amount, NULL::varchar AS bank_name,
           p.property_code, p.property_name, p.property_type, {_DISMISS_COLUMNS}, r.line_no AS sort_no,
           NULL::varchar AS reminder_code
      FROM realty.property_reminders r
      JOIN realty.properties p ON p.id = r.property_id
      LEFT JOIN realty.reminder_dismissals d
             ON d.source = 'property' AND d.property_id = r.property_id
            AND d.description = r.description AND d.due_date = r.due_date
      LEFT JOIN sec.app_users u ON u.id = d.dismissed_by
    UNION ALL
    SELECT 'lease' AS source, c.id, l.property_id, l.id AS lease_id, l.lease_code,
           x.description, c.cheque_date AS due_date, c.alert_days, c.amount, c.bank_name,
           p.property_code, p.property_name, p.property_type, {_DISMISS_COLUMNS}, c.line_no AS sort_no,
           NULL::varchar AS reminder_code
      FROM realty.lease_cheques c
      JOIN realty.leases l ON l.id = c.lease_id
      JOIN realty.properties p ON p.id = l.property_id
      CROSS JOIN LATERAL (SELECT {LEASE_DESCRIPTION} AS description) x
      LEFT JOIN realty.reminder_dismissals d
             ON d.source = 'lease' AND d.property_id = l.property_id
            AND d.description = x.description AND d.due_date = c.cheque_date
      LEFT JOIN sec.app_users u ON u.id = d.dismissed_by
     WHERE c.status <> 'collected'
    UNION ALL
    SELECT 'manual' AS source, r.id, r.property_id, NULL::integer AS lease_id, NULL::varchar AS lease_code,
           r.description, r.due_date, r.alert_days, NULL::numeric AS amount, NULL::varchar AS bank_name,
           p.property_code, COALESCE(p.property_name, '{GENERAL_NAME}') AS property_name, p.property_type,
           r.done_at IS NOT NULL AS dismissed, r.done_at AS dismissed_at, u.full_name AS dismissed_by_name,
           u.username AS dismissed_by_user, 0 AS sort_no, r.reminder_code
      FROM realty.reminders r
      LEFT JOIN realty.properties p ON p.id = r.property_id
      LEFT JOIN sec.app_users u ON u.id = r.done_by
     ORDER BY due_date, property_code, source DESC, sort_no, id
"""
_MANUAL_ITEM = """
    SELECT r.id, r.property_id, r.description, r.due_date, r.reminder_code, p.property_code, p.property_name
      FROM realty.reminders r
      LEFT JOIN realty.properties p ON p.id = r.property_id
     WHERE r.id = %s
"""
_LEASE_ITEM = f"""
    SELECT c.id, l.property_id, l.id AS lease_id, {LEASE_DESCRIPTION} AS description, c.cheque_date AS due_date,
           p.property_code, p.property_name
      FROM realty.lease_cheques c
      JOIN realty.leases l ON l.id = c.lease_id
      JOIN realty.properties p ON p.id = l.property_id
     WHERE c.id = %s
"""


class RealtyBellRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    def items(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ إشعارات «تكويد العقارات» وشيكات العقود غير المحصَّلة و«التذكيرات» (بالاستحقاق)، ومع كلّ إشعار: هل
        عُلِّم «تمّ»؟"""
        return self._x(ex).fetch_all(_ITEMS)

    def item(self, item_id: int, ex: Executor | None = None, source: str = SOURCE_PROPERTY) -> dict[str, Any] | None:
        if source == SOURCE_LEASE:
            return self._x(ex).fetch_one(_LEASE_ITEM, [int(item_id)])
        if source == SOURCE_MANUAL:
            return self._x(ex).fetch_one(_MANUAL_ITEM, [int(item_id)])
        return self._x(ex).fetch_one(
            "SELECT r.id, r.property_id, r.description, r.due_date, p.property_code, p.property_name "
            "FROM realty.property_reminders r JOIN realty.properties p ON p.id = r.property_id WHERE r.id = %s",
            [int(item_id)])

    def dismiss(self, property_id: int, description: str, due_date: dt.date, user_id: int | None,
                ex: Executor | None = None, source: str = SOURCE_PROPERTY) -> int:
        return self._x(ex).execute(
            "INSERT INTO realty.reminder_dismissals (source, property_id, description, due_date, dismissed_by) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            [source, int(property_id), description, due_date, user_id])

    def restore(self, property_id: int, description: str, due_date: dt.date, ex: Executor | None = None,
                source: str = SOURCE_PROPERTY) -> int:
        return self._x(ex).execute(
            "DELETE FROM realty.reminder_dismissals WHERE source = %s AND property_id = %s "
            "AND description = %s AND due_date = %s",
            [source, int(property_id), description, due_date])


__all__ = ["ENTITY", "GENERAL_NAME", "LEASE_DESCRIPTION", "SOURCE_LEASE", "SOURCE_MANUAL", "SOURCE_PROPERTY",
           "RealtyBellRepository"]
