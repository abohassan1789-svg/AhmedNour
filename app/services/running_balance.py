"""«الرصيد التراكمي» في كشوف الحساب (طلب المستخدم 2026-12-05) — حساب في الخدمة فقط، بلا حقول جديدة في القاعدة.

رصيد السطر = رصيد السطر السابق + مبالغ المدين − مبالغ الدائن، **بترتيب السطور المعروض نفسه**، ويبدأ من صفر أوّل
السطور المعروضة (لا رصيد افتتاحي عند تصفية التاريخ — كالعمود نفسه في تقارير الأكسس ``RunningSum = 2``)؛
فآخر قيمة = «المتبقى» في الكروت. في كشف المورد نجمع كسور البنود قبل التقريب، ونقرّب الرصيد المعروض فقط.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from typing import Any

from app.services.supplier_service import money

KEY = "running_balance"
TITLE = "الرصيد التراكمي"


def add_running_balance(rows: Iterable[dict[str, Any]], debit_keys: Sequence[str], credit_keys: Sequence[str],
                        key: str = KEY, start: float = 0.0, *, round_each: bool = True) -> float:
    """يضع في كلّ سطر ``key`` = الرصيد بعده بدءًا من ``start`` («رصيد سابق»)، ويُعيد الرصيد الأخير."""
    balance = money(start)
    for row in rows:
        movement = sum(float(row.get(k) or 0) for k in debit_keys) - sum(float(row.get(k) or 0) for k in credit_keys)
        balance += movement
        if round_each:
            balance = money(balance)
        row[key] = money(balance)
    return money(balance)


def net_amount(rows: Iterable[dict[str, Any]], debit_keys: Sequence[str], credit_keys: Sequence[str]) -> float:
    """صافي السطور = مجموع المدين − مجموع الدائن (مقرَّبًا إلى قرشين)."""
    total = 0.0
    for row in rows:
        total += sum(float(row.get(k) or 0) for k in debit_keys) - sum(float(row.get(k) or 0) for k in credit_keys)
    return money(total)


# ---- «رصيد سابق» (طلب المستخدم 2026-12-07) -------------------------------------------------------------
# صافي الحركات بالفلاتر نفسها قبل «من تاريخ» (وصفر بلا «من تاريخ»): كارت في الكشف، وسطر أوّل جدول التفاصيل بوصف
# «رصيد سابق»، ومنه يبدأ «الرصيد التراكمي». و«المتبقي» = رصيد سابق + المدين − الدائن (قرار المستخدم 2026-12-07).
PREVIOUS_KIND = "previous"
PREVIOUS_TEXT = "رصيد سابق"


def previous_row(date_from: dt.date | None, balance: float, text_key: str) -> dict[str, Any] | None:
    """سطر «رصيد سابق» للعرض (لا يدخل في الكروت ولا في عدد الحركات)، أو ``None`` بلا «من تاريخ»."""
    if date_from is None:
        return None
    return {"kind": PREVIOUS_KIND, "entry_date": date_from, text_key: PREVIOUS_TEXT, KEY: money(balance)}


def with_previous(cards: dict[str, Any], previous: float, date_from: dt.date | None) -> dict[str, Any]:
    """يضيف «رصيد سابق» إلى الكروت، و**«المتبقي» = رصيد سابق + المدين − الدائن** (قرار المستخدم 2026-12-07).

    ``previous`` رصيد سابق · ``previous_date`` «من تاريخ» · ``period`` صافي الفترة وحدها (المدين − الدائن) ·
    ``balance`` و``closing`` = المتبقي (= آخر «رصيد تراكمي»). وبلا «من تاريخ» السابق صفر فالمتبقي كما كان.
    """
    cards["previous"] = money(previous)
    cards["previous_date"] = date_from
    cards["period"] = cards["balance"]
    cards["balance"] = cards["closing"] = money(previous + cards["period"])
    return cards


def shown_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    """سطور العرض والطباعة وExcel: سطر «رصيد سابق» (إن وُجد) ثمّ الحركات."""
    previous = data.get("previous_row")
    return ([previous] if previous else []) + list(data.get("rows") or [])


__all__ = ["KEY", "PREVIOUS_KIND", "PREVIOUS_TEXT", "TITLE", "add_running_balance", "net_amount", "previous_row",
           "shown_rows", "with_previous"]
