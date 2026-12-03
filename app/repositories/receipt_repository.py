"""أوامر SQL لشاشة «الإيصال» (سند صرف) — الأكسس: ``tbSanad`` ← ``biz.payment_vouchers`` (النموذج ``SanadSup``).

* الحقول كما في الجدول (لا حقول جديدة): ``voucher_no`` (``number1``) · ``voucher_date`` (``Date123``) · ``amount``
  (``Amount``) · ``paid_to`` (``Customer1``، نصّ حرّ) · ``payment_method`` (``Type``: «نقدا» / «شيك») ·
  ``drawn_on`` (``MashobAli``) · ``description`` (``Bian``).
* **السند لا يدخل أيّ حساب في الأكسس** (``tbSanad`` لا يُستعمل إلا في ``PrintSand``)، فلا اتحاد ولا كشف هنا.
* التنقّل = قائمة السندات كلّها بترتيب ``id`` (كـ ``ORDER BY tbSanad.id``) في استعلام واحد عند الفتح، ومنها تُحسب
  البطاقات والتبويبات ونوافذ البحث دون استعلامات أخرى؛ وفتح السند = استعلام واحد.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

_WRITABLE = ("voucher_no", "voucher_date", "amount", "paid_to", "payment_method", "drawn_on", "description")
_COLUMNS = "v.id, v.voucher_no, v.voucher_date, v.amount, v.paid_to, v.payment_method, v.drawn_on, v.description"
# قفل استشاري يرتّب حفظ السندات الجديدة من عدّة أجهزة (رقم السند التالي = أكبر رقم + 1 دون تكرار).
_NUMBER_LOCK = "SELECT pg_advisory_xact_lock(hashtext('biz.payment_vouchers.voucher_no'))"


class ReceiptRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list_vouchers(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ السندات بترتيب الرقم الداخلي (ترتيب التنقّل في ``SanadSup``)."""
        return self._x(ex).fetch_all(f"SELECT {_COLUMNS} FROM biz.payment_vouchers v ORDER BY v.id")

    def get_voucher(self, voucher_id: int, ex: Executor | None = None,
                    for_update: bool = False) -> dict[str, Any] | None:
        sql = f"SELECT {_COLUMNS}, v.row_version FROM biz.payment_vouchers v WHERE v.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE" if for_update else ""), [voucher_id])

    def currency(self, ex: Executor | None = None) -> dict[str, Any] | None:
        """العملة للتفقيط: ``DLookUp("[r]","sd")`` و``DLookUp("[h]","sd")`` (أوّل سجلّ في ``sd``)."""
        return self._x(ex).fetch_one(
            "SELECT currency_name_1, currency_name_2 FROM biz.company_info ORDER BY id LIMIT 1")

    def company(self, ex: Executor | None = None) -> dict[str, Any] | None:
        """اسم الشركة وبياناتها لترويسة الطباعة (أوّل سجلّ في ``company_info``)."""
        return self._x(ex).fetch_one(
            "SELECT name_ar, name_en, number1, number2, address FROM biz.company_info ORDER BY id LIMIT 1")

    def next_number(self, ex: Executor | None = None) -> int:
        """``IIf(IsNull(DMax("[number1]","tbSanad")+1), 1, DMax("[number1]","tbSanad")+1)``."""
        return int(self._x(ex).fetch_value("SELECT COALESCE(MAX(voucher_no), 0) + 1 FROM biz.payment_vouchers"))

    def number_taken(self, voucher_no: int, exclude_id: int | None = None, ex: Executor | None = None) -> bool:
        return bool(self._x(ex).fetch_value(
            "SELECT EXISTS (SELECT 1 FROM biz.payment_vouchers WHERE voucher_no = %s AND id <> %s)",
            [voucher_no, exclude_id or 0]))

    # ---- الكتابة -------------------------------------------------------------
    def lock_numbers(self, ex: Executor) -> None:
        ex.execute(_NUMBER_LOCK)

    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.payment_vouchers ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, voucher_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.payment_vouchers SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [voucher_id] + extra)

    def delete(self, voucher_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.payment_vouchers WHERE id = %s{clause}",
                                   [voucher_id] + extra)


__all__ = ["ReceiptRepository"]
