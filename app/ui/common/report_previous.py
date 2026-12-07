"""سطر وكارت «رصيد سابق» في شاشات كشوف الحساب (طلب المستخدم 2026-12-07) — مشترك بين الكشوف الخمسة."""

from __future__ import annotations

from typing import Any

from app.services.running_balance import KEY, PREVIOUS_TEXT

PREVIOUS_BG = "#F3E8FF"        # خلفية سطر «رصيد سابق»
PREVIOUS_FG = "#6D28D9"
PREVIOUS_COLOR = "#7C3AED"     # شريط الكارت


def previous_cells(columns: list[str], row: dict[str, Any], text_key: str) -> list[str]:
    """نصوص سطر «رصيد سابق» بترتيب الأعمدة: التاريخ، والوصف في عمود البيان (أو أوّل عمود نصّي ظاهر)، والرصيد."""
    from app.ui.screens.dashboard_widgets import fmt_date, fmt_money

    target = text_key if text_key in columns else next((c for c in columns if c not in (KEY, "entry_date")), None)
    cells = []
    for key in columns:
        if key == "entry_date":
            cells.append(fmt_date(row.get("entry_date")))
        elif key == KEY:
            cells.append(fmt_money(row.get(KEY) or 0))
        elif key == target:
            cells.append(PREVIOUS_TEXT)
        else:
            cells.append("")
    return cells


def previous_sub(cards: dict[str, Any]) -> str:
    """سطر الكارت الصغير: «قبل dd/mm/yyyy» أو «من أوّل الحساب» بلا «من تاريخ»."""
    from app.ui.screens.dashboard_widgets import fmt_date

    date_from = cards.get("previous_date")
    return f"قبل {fmt_date(date_from)}" if date_from else "من أوّل الحساب"


def balance_sub(cards: dict[str, Any], sub: str) -> str:
    """سطر كارت «المتبقي»: «رصيد سابق + …» حين يوجد «من تاريخ» (المتبقي = السابق + المدين − الدائن)."""
    return f"رصيد سابق + {sub}" if cards.get("previous_date") else sub


__all__ = ["PREVIOUS_BG", "PREVIOUS_COLOR", "PREVIOUS_FG", "balance_sub", "previous_cells", "previous_sub"]
