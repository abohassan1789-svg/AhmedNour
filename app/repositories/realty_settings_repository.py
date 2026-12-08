"""مستودع «إعدادات العقارات» — ``realty.settings`` (سجلّ واحد، id = 1) — المرحلة 11، الخطوة 11-1.

* السجلّ ومعه آخر تعديل عليه من سجلّ التعديلات (المستخدم والوقت) **في استعلام واحد**.
* كلمة مرور التطبيقات **ليست هنا**: تُحفظ مشفّرة على كلّ جهاز (``realty_mail_secret``).

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

ENTITY = "realty.settings"
_WRITABLE = ("whatsapp_country_code", "whatsapp_number", "email_sender", "email_receiver")

_SELECT = f"""
    SELECT s.id, s.whatsapp_country_code, s.whatsapp_number, s.email_sender, s.email_receiver,
           s.email_last_test_at, s.email_last_test_ok, s.email_last_test_error, s.row_version,
           a.username AS changed_by, a.occurred_at AS changed_at
      FROM realty.settings s
      LEFT JOIN LATERAL (SELECT l.username, l.occurred_at FROM sec.audit_log l
                          WHERE l.entity = '{ENTITY}' AND l.entity_id = s.id::text
                          ORDER BY l.occurred_at DESC, l.id DESC LIMIT 1) a ON true
     WHERE s.id = 1
"""


class RealtySettingsRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    def get(self, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(_SELECT + (" FOR UPDATE OF s" if for_update else ""))

    def update(self, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = f"UPDATE realty.settings SET {', '.join(f'{c} = %s' for c in columns)} WHERE id = 1{clause}"
        return self._x(ex).execute(sql, [data[c] for c in columns] + extra)

    def record_email_test(self, ok: bool, error: str | None, ex: Executor | None = None) -> int:
        """نتيجة «إرسال إيميل تجريبي» (لا تحقّق من الإصدار: ليست تعديلًا من المستخدم على الحقول)."""
        return self._x(ex).execute(
            "UPDATE realty.settings SET email_last_test_at = now(), email_last_test_ok = %s, "
            "email_last_test_error = %s WHERE id = 1", [ok, error])


__all__ = ["ENTITY", "RealtySettingsRepository"]
