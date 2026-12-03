"""أوامر SQL لشاشة «أصناف المشتريات» (الجدول ``biz.purchase_items``) وحركة الصنف.

* **الحقول كما في الأكسس (``PruductMosh``):** ``serial_no`` (رقم الصنف = أكبر رقم + 1) · ``item_name``
  (اسم الصنف) · ``wholesale_price`` (سعر الشراء) · ``item_code`` (مخفيّ، = رقم السجلّ، فريد).
* **حركة الصنف** من بنود فواتير الشراء (``biz.purchase_invoice_lines`` = ``purchaseData`` في الأكسس)
  حسب ``item_id`` (= ``code_id``) دون أيّ تصفية، كما في تجميع ``purchaseData`` حسب ``code_id``؛
  ورأس الفاتورة (التاريخ والمورد) بربط يساري حتى لا يسقط بند.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

_COLUMNS = ("id", "item_code", "item_name", "wholesale_price", "serial_no", "row_version")
_SELECT = ", ".join(f"i.{c}" for c in _COLUMNS)
_WRITABLE = ("item_code", "item_name", "wholesale_price", "serial_no")

# اسم المشروع في البند (والمرجع إلى مشروع غير موجود يظهر برقمه كما هو).
_PROJECT_NAME = ("COALESCE(p.project_name, CASE WHEN COALESCE(l.project_id, 0) = 0 THEN 'بدون مشروع' "
                 "ELSE 'مشروع رقم ' || l.project_id || ' (غير موجود)' END)")

# مجاميع حركة كلّ صنف. و«آخر شراء» = بند الفاتورة الأحدث تاريخًا، ثم الأكبر رقمًا، ثم آخر بند.
_MOVEMENT_SQL = f"""
    SELECT i.id AS item_id,
           COUNT(l.id) AS lines_count,
           COUNT(DISTINCT l.invoice_id) AS invoices_count,
           COALESCE(SUM(l.quantity), 0) AS quantity,
           COALESCE(SUM(l.total), 0) AS amount,
           MIN(l.price) AS min_price,
           MAX(l.price) AS max_price,
           COUNT(DISTINCT CASE WHEN l.id IS NOT NULL THEN COALESCE(h.supplier_id, 0) END) AS suppliers_count,
           COUNT(DISTINCT CASE WHEN l.id IS NOT NULL THEN COALESCE(l.project_id, 0) END) AS projects_count,
           (SELECT l2.price FROM biz.purchase_invoice_lines l2
              LEFT JOIN biz.purchase_invoices h2 ON h2.id = l2.invoice_id
             WHERE l2.item_id = i.id
             ORDER BY h2.invoice_date DESC NULLS LAST, h2.invoice_no DESC NULLS LAST, h2.id DESC NULLS LAST,
                      l2.id DESC LIMIT 1) AS last_price,
           (SELECT h2.invoice_date FROM biz.purchase_invoice_lines l2
              LEFT JOIN biz.purchase_invoices h2 ON h2.id = l2.invoice_id
             WHERE l2.item_id = i.id
             ORDER BY h2.invoice_date DESC NULLS LAST, h2.invoice_no DESC NULLS LAST, h2.id DESC NULLS LAST,
                      l2.id DESC LIMIT 1) AS last_date
      FROM biz.purchase_items i
      LEFT JOIN biz.purchase_invoice_lines l ON l.item_id = i.id
      LEFT JOIN biz.purchase_invoices h ON h.id = l.invoice_id
"""


class PurchaseItemRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list_items(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ الأصناف بترتيب الرقم (ترتيب التنقّل كما في الأكسس: ``ORDER BY PruductMosh.id``)."""
        return self._x(ex).fetch_all(f"SELECT {_SELECT} FROM biz.purchase_items i ORDER BY i.id")

    def get_item(self, item_id: int, ex: Executor | None = None, for_update: bool = False) -> dict[str, Any] | None:
        sql = f"SELECT {_SELECT} FROM biz.purchase_items i WHERE i.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE" if for_update else ""), [item_id])

    def find_by_name(self, name: str, ex: Executor | None = None) -> dict[str, Any] | None:
        """بصرف النظر عن حالة الأحرف والمسافات في الطرفين."""
        return self._x(ex).fetch_one(
            f"SELECT {_SELECT} FROM biz.purchase_items i WHERE lower(btrim(i.item_name)) = lower(btrim(%s)) "
            "ORDER BY i.id LIMIT 1", [name])

    def find_by_code(self, code: str, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(
            f"SELECT {_SELECT} FROM biz.purchase_items i WHERE lower(i.item_code) = lower(%s)", [code])

    def next_serial(self, ex: Executor | None = None) -> int:
        """رقم الصنف الجديد كما في الأكسس: ``IIf(IsNull(DMax(number1)+1), 1, DMax(number1)+1)``."""
        return int(self._x(ex).fetch_value("SELECT COALESCE(MAX(serial_no), 0) + 1 FROM biz.purchase_items"))

    # ---- الكتابة -------------------------------------------------------------
    def new_id(self, ex: Executor | None = None) -> int:
        """رقم السجلّ التالي من الترقيم التلقائي (ليُكتب ``item_code`` = الرقم في الإدراج نفسه)."""
        return int(self._x(ex).fetch_value(
            "SELECT nextval(pg_get_serial_sequence('biz.purchase_items', 'id'))"))

    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in ("id", *_WRITABLE) if c in data]
        sql = (f"INSERT INTO biz.purchase_items ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, item_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.purchase_items SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [item_id] + extra)

    def delete(self, item_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.purchase_items WHERE id = %s{clause}", [item_id] + extra)

    def references(self, item_id: int, ex: Executor | None = None) -> dict[str, int]:
        """ما يمنع الحذف: بنود فواتير الشراء (وعدد فواتيرها)."""
        row = self._x(ex).fetch_one(
            "SELECT COUNT(*) AS lines, COUNT(DISTINCT invoice_id) AS invoices "
            "  FROM biz.purchase_invoice_lines WHERE item_id = %s", [item_id])
        return {"lines": int(row["lines"]), "invoices": int(row["invoices"])}

    # ---- حركة الصنف -------------------------------------------------------------
    def movement(self, item_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(_MOVEMENT_SQL + " WHERE i.id = %s GROUP BY i.id", [item_id])

    def movements(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_MOVEMENT_SQL + " GROUP BY i.id ORDER BY i.id")

    def all_purchases_total(self, ex: Executor | None = None) -> float:
        """إجمالي كلّ بنود فواتير الشراء (لنسبة الصنف من كلّ المشتريات)."""
        return float(self._x(ex).fetch_value("SELECT COALESCE(SUM(total), 0) FROM biz.purchase_invoice_lines"))

    # «limit» = عدد الصفوف المعروضة في تبويبات الشاشة («عرض المزيد» يزيده)؛ و None = الكلّ (LIMIT NULL).
    def invoices(self, item_id: int, limit: int | None = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """فواتير الشراء التي فيها الصنف (الأحدث أوّلًا): كمية الصنف وإجماليه فيها، ومشاريع بنوده."""
        return self._x(ex).fetch_all(
            f"""
            SELECT h.id, h.invoice_no, h.invoice_date, h.payment_type, s.company_name AS supplier_name,
                   COUNT(l.id) AS lines_count, COALESCE(SUM(l.quantity), 0) AS quantity,
                   COALESCE(SUM(l.total), 0) AS total, MIN(l.price) AS min_price, MAX(l.price) AS max_price,
                   string_agg(DISTINCT {_PROJECT_NAME}, '، ') AS projects
              FROM biz.purchase_invoice_lines l
              JOIN biz.purchase_invoices h ON h.id = l.invoice_id
              LEFT JOIN biz.suppliers s ON s.id = h.supplier_id
              LEFT JOIN biz.projects p ON p.id = l.project_id
             WHERE l.item_id = %s
             GROUP BY h.id, s.company_name
             ORDER BY h.invoice_date DESC NULLS LAST, h.invoice_no DESC NULLS LAST, h.id DESC
             LIMIT %s
            """, [item_id, limit])

    def by_supplier(self, item_id: int, limit: int | None = None,
                    ex: Executor | None = None) -> list[dict[str, Any]]:
        """الموردون الذين اشتُري منهم الصنف — آخرهم شراءً أوّلًا."""
        return self._x(ex).fetch_all(
            """
            SELECT COALESCE(h.supplier_id, 0) AS id, COALESCE(s.company_name, 'غير محدَّد') AS supplier_name,
                   COUNT(l.id) AS lines_count, COUNT(DISTINCT l.invoice_id) AS invoices_count,
                   COALESCE(SUM(l.quantity), 0) AS quantity, COALESCE(SUM(l.total), 0) AS total,
                   MAX(h.invoice_date) AS last_date
              FROM biz.purchase_invoice_lines l
              LEFT JOIN biz.purchase_invoices h ON h.id = l.invoice_id
              LEFT JOIN biz.suppliers s ON s.id = h.supplier_id
             WHERE l.item_id = %s
             GROUP BY COALESCE(h.supplier_id, 0), s.company_name
             ORDER BY MAX(h.invoice_date) DESC NULLS LAST, MAX(h.invoice_no) DESC NULLS LAST,
                      SUM(l.total) DESC NULLS LAST, 2
             LIMIT %s
            """, [item_id, limit])

    def by_project(self, item_id: int, limit: int | None = None,
                   ex: Executor | None = None) -> list[dict[str, Any]]:
        """المشاريع التي اشتُري لها الصنف — آخرها شراءً أوّلًا."""
        return self._x(ex).fetch_all(
            f"""
            SELECT COALESCE(l.project_id, 0) AS id, {_PROJECT_NAME} AS project_name,
                   COUNT(l.id) AS lines_count, COALESCE(SUM(l.quantity), 0) AS quantity,
                   COALESCE(SUM(l.total), 0) AS total, MAX(h.invoice_date) AS last_date
              FROM biz.purchase_invoice_lines l
              LEFT JOIN biz.purchase_invoices h ON h.id = l.invoice_id
              LEFT JOIN biz.projects p ON p.id = l.project_id
             WHERE l.item_id = %s
             GROUP BY COALESCE(l.project_id, 0), 2
             ORDER BY MAX(h.invoice_date) DESC NULLS LAST, MAX(h.invoice_no) DESC NULLS LAST,
                      SUM(l.total) DESC NULLS LAST, 2
             LIMIT %s
            """, [item_id, limit])

    def lines(self, item_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ بنود الصنف بالتاريخ (نافذة «حركة الصنف»)."""
        return self._x(ex).fetch_all(
            f"""
            SELECT l.id, h.id AS invoice_id, h.invoice_no, h.invoice_date, s.company_name AS supplier_name,
                   l.quantity, l.price, l.total, {_PROJECT_NAME} AS project_name, c.customer_name, u.unit_name
              FROM biz.purchase_invoice_lines l
              LEFT JOIN biz.purchase_invoices h ON h.id = l.invoice_id
              LEFT JOIN biz.suppliers s ON s.id = h.supplier_id
              LEFT JOIN biz.projects p ON p.id = l.project_id
              LEFT JOIN biz.customers c ON c.id = l.customer_id
              LEFT JOIN biz.project_units u ON u.id = l.unit_id
             WHERE l.item_id = %s
             ORDER BY h.invoice_date NULLS FIRST, h.invoice_no NULLS FIRST, h.id NULLS FIRST, l.id
            """, [item_id])

    def invoice_lines(self, invoice_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """بنود فاتورة شراء كاملة (النقر المزدوج في «آخر المشتريات»)."""
        return self._x(ex).fetch_all(
            "SELECT l.id, l.item_id, i.item_name, l.quantity, l.price, l.total, p.project_name, "
            "       c.customer_name, u.unit_name "
            "  FROM biz.purchase_invoice_lines l "
            "  LEFT JOIN biz.purchase_items i ON i.id = l.item_id "
            "  LEFT JOIN biz.projects p ON p.id = l.project_id "
            "  LEFT JOIN biz.customers c ON c.id = l.customer_id "
            "  LEFT JOIN biz.project_units u ON u.id = l.unit_id "
            " WHERE l.invoice_id = %s ORDER BY l.id", [invoice_id])


__all__ = ["PurchaseItemRepository"]
