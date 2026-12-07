"""مساعد اختبارات «التاريخ الافتراضي = اليوم» (طلب المستخدم 2026-12-07).

صارت خانتا «من/إلى تاريخ» في التقارير وكشوف الحساب تُفتحان على اليوم؛ وبيانات الاختبار في تواريخ ثابتة، فالاختبارات
التي تفحص الحركات كلّها تُفرّغ التاريخين أوّلًا (كما يفعل المستخدم بـDelete) ثمّ تعيد العرض.
"""

from __future__ import annotations

import datetime as dt
from typing import Any


def clear_dates(screen: Any) -> Any:
    """يفرّغ «من/إلى تاريخ» ثمّ يعيد العرض (``show_report`` في التقارير، و``reload`` في نوافذ كشف الحساب)."""
    screen.date_from.set_value(None)
    screen.date_to.set_value(None)
    refresh = getattr(screen, "show_report", None) or getattr(screen, "reload")
    refresh()
    return screen


def dates_are_today(screen: Any) -> bool:
    today = dt.date.today()
    return screen.date_from.value() == today and screen.date_to.value() == today


__all__ = ["clear_dates", "dates_are_today"]
