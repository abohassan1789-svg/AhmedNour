"""عرض الكمية دون تقريبها مثل المبالغ المالية."""
from decimal import Decimal
from typing import Any


def qty_text(value: Any, *, grouped: bool = True) -> str:
    if value is None or value == "":
        return ""
    text = format(Decimal(str(value)), ",f" if grouped else "f")
    return text.rstrip("0").rstrip(".") if "." in text else text
