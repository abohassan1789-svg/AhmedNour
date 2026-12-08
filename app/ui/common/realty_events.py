"""أحداث قسم العقارات داخل البرنامج — لتحديث «جرس الإشعارات» **فورًا** (طلب المستخدم 2026-12-08: أيّ إضافة أو
تعديل في الإشعارات يُحدِّث الجرس دون إغلاق البرنامج وفتحه).

كلّ شاشة تُغيّر الإشعارات (الآن «تكويد العقارات»، ولاحقًا العقود والتذكيرات) تستدعي :func:`notify_reminders_changed`
بعد نجاح الحفظ أو الحذف، والجرس مشترك في ``REALTY_EVENTS.reminders_changed``. أمّا ما يُحفظ من جهاز آخر فيظهر
بالتحديث التلقائي كلّ 5 دقائق.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal


class _RealtyEvents(QObject):
    reminders_changed = Signal()


REALTY_EVENTS = _RealtyEvents()


def notify_reminders_changed() -> None:
    """بعد انتهاء الحفظ الجاري (لا في وسطه) يُبلَّغ الجرس واللوحة."""
    QTimer.singleShot(0, REALTY_EVENTS.reminders_changed.emit)


__all__ = ["REALTY_EVENTS", "notify_reminders_changed"]
