"""«الرصيد التراكمي» في كشوف الحساب (طلب المستخدم 2026-12-05) — حساب في الخدمة فقط، بلا حقول جديدة في القاعدة.

رصيد السطر = رصيد السطر السابق + مبالغ المدين − مبالغ الدائن، **بترتيب السطور المعروض نفسه**، ويبدأ من صفر أوّل
السطور المعروضة (لا رصيد افتتاحي عند تصفية التاريخ — كالعمود نفسه في تقارير الأكسس ``RunningSum = 2``)؛
فآخر قيمة = «المتبقى» في الكروت. يُقرَّب كلّ رصيد إلى قرشين حتى لا تتراكم كسور الأعداد العشرية.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from app.services.supplier_service import money

KEY = "running_balance"
TITLE = "الرصيد التراكمي"


def add_running_balance(rows: Iterable[dict[str, Any]], debit_keys: Sequence[str], credit_keys: Sequence[str],
                        key: str = KEY) -> float:
    """يضع في كلّ سطر ``key`` = الرصيد بعده، ويُعيد الرصيد الأخير (صفر إن لم تكن سطور)."""
    balance = 0.0
    for row in rows:
        movement = sum(float(row.get(k) or 0) for k in debit_keys) - sum(float(row.get(k) or 0) for k in credit_keys)
        balance = money(balance + movement)
        row[key] = balance
    return balance


__all__ = ["KEY", "TITLE", "add_running_balance"]
