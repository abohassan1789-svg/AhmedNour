"""«المبلغ بالحروف» لطباعة الفواتير: تفقيط سند الصرف نفسه (``NoToTxt``) بعملة الشركة (``biz.company_info``)."""

from __future__ import annotations

from typing import Any

from app.database.db import Database
from app.repositories.receipt_repository import ReceiptRepository
from app.services.receipt_service import DEFAULT_CURRENCY
from app.services.tafqit import amount_in_words


def total_in_words(db: Database, amount: Any) -> str:
    row = ReceiptRepository(db).currency() or {}
    return amount_in_words(float(amount or 0), row.get("currency_name_1") or DEFAULT_CURRENCY[0],
                           row.get("currency_name_2") or DEFAULT_CURRENCY[1]).strip()


__all__ = ["total_in_words"]
