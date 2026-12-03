"""أوامر SQL لشاشة «الموردين» (الجدول ``biz.suppliers``) وحساب المورد.

**حساب المورد مطابق لاستعلام «كشف حساب مورد» في الأكسس (``HissapRes``) حرفيًّا:**

* **المشتريات (مدين)** = مجموع ``total`` لبنود فواتير الشراء (ربط داخلي بالبنود) التي نوعها «مشتريات»
  ونوع دفعها «أجل» أو «نقدى».
* **المدفوعات (دائن)** = ``amount_paid`` لفواتير «مشتريات» نوع دفعها «نقدى» (تحصيل نقدي)
  + ``amount`` لحركات البنك التي فيها المورد (``supplier_id > 0``) وهي مصروف (``is_expense``).
* **الرصيد** = المشتريات − المدفوعات.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

PURCHASE = "مشتريات"
CREDIT = "أجل"
CASH = "نقدى"

_COLUMNS = ("id", "company_name", "id_number", "license_no", "phone", "email", "address", "image_path",
            "row_version")
_SELECT = ", ".join(f"s.{c}" for c in _COLUMNS)
_WRITABLE = ("company_name", "id_number", "license_no", "phone", "email", "address", "image_path")

# مجاميع الحساب لكلّ مورد (الاستعلام HissapRes مجمَّعًا).
_ACCOUNT_SQL = f"""
    SELECT s.id AS supplier_id,
           COALESCE((SELECT SUM(l.total) FROM biz.purchase_invoices h
                       JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id
                      WHERE h.supplier_id = s.id AND h.invoice_type = '{PURCHASE}'
                        AND h.payment_type IN ('{CREDIT}', '{CASH}')), 0) AS purchases,
           COALESCE((SELECT SUM(h.amount_paid) FROM biz.purchase_invoices h
                      WHERE h.supplier_id = s.id AND h.invoice_type = '{PURCHASE}'
                        AND h.payment_type = '{CASH}'), 0) AS cash_paid,
           COALESCE((SELECT SUM(b.amount) FROM biz.bank_transactions b
                      WHERE b.supplier_id = s.id AND b.supplier_id > 0 AND b.is_expense), 0) AS bank_paid,
           (SELECT COUNT(*) FROM biz.purchase_invoices h WHERE h.supplier_id = s.id) AS invoices_count,
           (SELECT COUNT(*) FROM biz.bank_transactions b
             WHERE b.supplier_id = s.id AND b.supplier_id > 0 AND b.is_expense) AS payments_count
      FROM biz.suppliers s
"""


class SupplierRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list_suppliers(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ الموردين بترتيب الرقم (ترتيب التنقّل)."""
        return self._x(ex).fetch_all(f"SELECT {_SELECT} FROM biz.suppliers s ORDER BY s.id")

    def get_supplier(self, supplier_id: int, ex: Executor | None = None,
                     for_update: bool = False) -> dict[str, Any] | None:
        sql = f"SELECT {_SELECT} FROM biz.suppliers s WHERE s.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE" if for_update else ""), [supplier_id])

    def find_by_name(self, name: str, ex: Executor | None = None) -> dict[str, Any] | None:
        """بصرف النظر عن حالة الأحرف والمسافات في الطرفين (كالفهرس الفريد ``lower(company_name)``)."""
        return self._x(ex).fetch_one(
            f"SELECT {_SELECT} FROM biz.suppliers s WHERE lower(btrim(s.company_name)) = lower(btrim(%s))", [name])

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.suppliers ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, supplier_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.suppliers SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [supplier_id] + extra)

    def delete(self, supplier_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.suppliers WHERE id = %s{clause}", [supplier_id] + extra)

    def references(self, supplier_id: int, ex: Executor | None = None) -> dict[str, int]:
        """ما يمنع الحذف: فواتير الشراء، وحركات البنك (أيًّا كان نوعها)."""
        row = self._x(ex).fetch_one(
            "SELECT (SELECT COUNT(*) FROM biz.purchase_invoices WHERE supplier_id = %s) AS invoices, "
            "(SELECT COUNT(*) FROM biz.bank_transactions WHERE supplier_id = %s) AS bank", [supplier_id, supplier_id])
        return {"invoices": int(row["invoices"]), "bank": int(row["bank"])}

    # ---- الحساب ---------------------------------------------------------------
    def account(self, supplier_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(_ACCOUNT_SQL + " WHERE s.id = %s", [supplier_id])

    def accounts(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_ACCOUNT_SQL + " ORDER BY s.id")

    def invoices(self, supplier_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """فواتير الشراء للمورد (الأحدث أوّلًا)، وإجمالي كلّ فاتورة = مجموع بنودها."""
        return self._x(ex).fetch_all(
            "SELECT h.id, h.invoice_no, h.invoice_date, h.invoice_type, h.payment_type, h.amount_paid, h.is_saved, "
            "       COALESCE(SUM(l.total), 0) AS lines_total, COUNT(l.id) AS lines_count "
            "  FROM biz.purchase_invoices h LEFT JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id "
            " WHERE h.supplier_id = %s "
            " GROUP BY h.id ORDER BY h.invoice_date DESC NULLS LAST, h.id DESC", [supplier_id])

    def invoice_lines(self, invoice_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(
            "SELECT l.id, l.item_id, i.item_name, l.quantity, l.price, l.total, p.project_name, "
            "       c.customer_name, u.unit_name "
            "  FROM biz.purchase_invoice_lines l "
            "  LEFT JOIN biz.purchase_items i ON i.id = l.item_id "
            "  LEFT JOIN biz.projects p ON p.id = l.project_id "
            "  LEFT JOIN biz.customers c ON c.id = l.customer_id "
            "  LEFT JOIN biz.project_units u ON u.id = l.unit_id "
            " WHERE l.invoice_id = %s ORDER BY l.id", [invoice_id])

    def statement(self, supplier_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات كشف الحساب (HissapRes) مجمَّعة لكلّ فاتورة، بترتيب التاريخ.

        ``kind``: credit_invoice / cash_invoice / cash_paid / bank — والمبالغ مطابقة للأكسس."""
        return self._x(ex).fetch_all(
            f"""
            SELECT * FROM (
                SELECT h.invoice_date AS entry_date, h.id AS ref_id, h.invoice_no AS ref_no,
                       CASE h.payment_type WHEN '{CREDIT}' THEN 'credit_invoice' ELSE 'cash_invoice' END AS kind,
                       NULL::varchar AS cheque_no, NULL::varchar AS description,
                       SUM(l.total) AS debit, 0::double precision AS credit, 1 AS seq
                  FROM biz.purchase_invoices h JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id
                 WHERE h.supplier_id = %s AND h.invoice_type = '{PURCHASE}'
                   AND h.payment_type IN ('{CREDIT}', '{CASH}')
                 GROUP BY h.id
                UNION ALL
                SELECT h.invoice_date, h.id, h.invoice_no, 'cash_paid', h.cheque_no, NULL,
                       0, COALESCE(h.amount_paid, 0), 2
                  FROM biz.purchase_invoices h
                 WHERE h.supplier_id = %s AND h.invoice_type = '{PURCHASE}' AND h.payment_type = '{CASH}'
                UNION ALL
                SELECT b.transaction_date, b.id, NULL, 'bank', b.cheque_no, b.description,
                       0, COALESCE(b.amount, 0), 3
                  FROM biz.bank_transactions b
                 WHERE b.supplier_id = %s AND b.supplier_id > 0 AND b.is_expense
            ) t ORDER BY entry_date NULLS FIRST, seq, ref_id
            """, [supplier_id, supplier_id, supplier_id])
