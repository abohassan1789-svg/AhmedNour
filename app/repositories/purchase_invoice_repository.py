"""أوامر SQL لشاشة «المشتريات» (فاتورة شراء): الرأس ``biz.purchase_invoices`` والبنود ``biz.purchase_invoice_lines``.

* **الحقول كما في الأكسس** (``purchaseHead`` + ``purchaseData``) — لا حقول جديدة:
  - الرأس: ``invoice_no`` (``number1`` = أكبر رقم + 1) · ``invoice_date`` · ``supplier_id`` · ``invoice_type``
    («مشتريات») · ``payment_type`` (أجل / نقدى) · ``cheque_no`` · ``amount_paid`` · ``notes`` · ``project_id``
    و``customer_id`` (``TypeShop`` و``z11`` على مستوى الرأس) · ``net_total`` (``total`` = إجمالي البنود عند الحفظ)
    · ``discount_value`` (``DiscountQ`` = الضريبة المخفية 0) · ``is_saved`` (``t1``).
  - البنود: ``item_id`` · ``quantity`` (عدد صحيح) · ``price`` · ``total`` (عمود محسوب = الكمية × السعر)
    · ``project_id`` · ``customer_id`` (عميل المشروع) · ``unit_id``. وتُحذف مع الرأس (علاقة متتالية).
* **القائمة والتنقّل** كـ ``Q_PurshesHead``: الفواتير المحفوظة (``is_saved``) بربط داخلي مع المورد، بترتيب الرقم.
* **المؤشّرات** (أعلى شاشة الأكسس): ``DSum(total)`` لفواتير «مشتريات» / «مرتجع مشتريات» بتاريخ الفاتورة وللكلّ.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

PURCHASE = "مشتريات"
PURCHASE_RETURN = "مرتجع مشتريات"

_COLUMNS = ("id", "invoice_no", "invoice_date", "supplier_id", "invoice_type", "payment_type", "cheque_no",
            "amount_paid", "notes", "project_id", "customer_id", "net_total", "discount_value", "is_saved",
            "row_version")
_SELECT = (", ".join(f"h.{c}" for c in _COLUMNS)
           + ", s.company_name AS supplier_name, p.project_full_name AS project_name"
           + ", (SELECT COUNT(*) FROM biz.purchase_invoice_lines l WHERE l.invoice_id = h.id) AS lines_count"
           + ", (SELECT COALESCE(SUM(l.total), 0) FROM biz.purchase_invoice_lines l WHERE l.invoice_id = h.id)"
           + " AS lines_total")
_FROM = ("FROM biz.purchase_invoices h JOIN biz.suppliers s ON s.id = h.supplier_id "
         "LEFT JOIN biz.projects p ON p.id = h.project_id")
_WRITABLE = ("invoice_ref", "invoice_no", "invoice_date", "supplier_id", "invoice_type", "payment_type", "cheque_no",
             "amount_paid", "notes", "project_id", "customer_id", "net_total", "discount_value", "is_saved")

_LINES_SQL = """
    SELECT l.id, l.invoice_id, l.item_id, i.item_name, i.item_code, l.quantity, l.price, l.total, l.notes,
           l.project_id, p.project_full_name AS project_name, l.customer_id, c.customer_name,
           l.unit_id, u.unit_name, u.project_id AS unit_project_id, l.row_version
      FROM biz.purchase_invoice_lines l
      LEFT JOIN biz.purchase_items i ON i.id = l.item_id
      LEFT JOIN biz.projects p ON p.id = l.project_id
      LEFT JOIN biz.customers c ON c.id = l.customer_id
      LEFT JOIN biz.project_units u ON u.id = l.unit_id
     WHERE l.invoice_id = %s
     ORDER BY l.id
"""

# أصناف المشتريات للبحث: آخر سعر شراء للصنف (من آخر فاتورة بتاريخها) وعدد مرّات شرائه.
_ITEMS_SQL = """
    SELECT i.id, i.serial_no, i.item_code, i.item_name,
           (SELECT l.price FROM biz.purchase_invoice_lines l JOIN biz.purchase_invoices h ON h.id = l.invoice_id
             WHERE l.item_id = i.id ORDER BY h.invoice_date DESC NULLS LAST, l.id DESC LIMIT 1) AS last_price,
           (SELECT COUNT(*) FROM biz.purchase_invoice_lines l WHERE l.item_id = i.id) AS times_bought
      FROM biz.purchase_items i
     ORDER BY i.serial_no NULLS LAST, i.id
"""


class PurchaseInvoiceRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- الفواتير: القراءة ----------------------------------------------------
    def list_invoices(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """الفواتير المحفوظة بترتيب الرقم (``Q_PurshesHead``: ``t1 = True`` وربط داخلي مع المورد)."""
        return self._x(ex).fetch_all(f"SELECT {_SELECT} {_FROM} WHERE h.is_saved ORDER BY h.id")

    def get_invoice(self, invoice_id: int, ex: Executor | None = None,
                    for_update: bool = False) -> dict[str, Any] | None:
        """فاتورة واحدة (بربط يساري مع المورد حتى لا تختفي فاتورة موردها محذوف عند التعديل)."""
        sql = f"SELECT {_SELECT} {_FROM.replace('JOIN biz.suppliers', 'LEFT JOIN biz.suppliers', 1)} WHERE h.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE OF h" if for_update else ""), [invoice_id])

    def find_by_number(self, invoice_no: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all("SELECT id, invoice_no FROM biz.purchase_invoices WHERE invoice_no = %s",
                                     [invoice_no])

    def next_number(self, ex: Executor | None = None) -> int:
        """رقم الفاتورة الجديد كما في الأكسس: ``IIf(IsNull(DMax(number1)+1), 1, DMax(number1)+1)``."""
        return int(self._x(ex).fetch_value("SELECT COALESCE(MAX(invoice_no), 0) + 1 FROM biz.purchase_invoices"))

    def lines(self, invoice_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """بنود الفاتورة بترتيب إدخالها (``Q_PURCHASEData``) مع أسماء الصنف والمشروع والعميل والوحدة."""
        return self._x(ex).fetch_all(_LINES_SQL, [invoice_id])

    # ---- القوائم ----------------------------------------------------------------
    def suppliers(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all("SELECT id, company_name FROM biz.suppliers ORDER BY id")

    def items(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_ITEMS_SQL)

    def projects(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """المشاريع (كقائمة ``NameTProject``) مع عميل كلّ مشروع (``Cuspr``)."""
        return self._x(ex).fetch_all(
            "SELECT p.id, p.project_no, p.project_name, p.project_full_name, p.customer_id, c.customer_name "
            "  FROM biz.projects p LEFT JOIN biz.customers c ON c.id = p.customer_id ORDER BY p.project_no, p.id")

    def project_customer(self, project_id: int, ex: Executor | None = None) -> int | None:
        """عميل المشروع (``DLookup(Cuspr.CusName, Cuspr, id = المشروع)``)."""
        return self._x(ex).fetch_value("SELECT customer_id FROM biz.projects WHERE id = %s", [project_id])

    def units(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ الوحدات مع مشروع كلّ وحدة (الشاشة تعرض وحدات المشروع المختار)."""
        return self._x(ex).fetch_all(
            "SELECT id, project_id, unit_name FROM biz.project_units ORDER BY project_id, id")

    # ---- المؤشّرات -------------------------------------------------------------
    def indicators(self, day: dt.date | None, ex: Executor | None = None) -> dict[str, Any]:
        """المشتريات اليومية والإجمالية، ومثلها للمرتجع: ``DSum(total)`` من رأس الفاتورة."""
        sql = f"""
            SELECT COALESCE(SUM(net_total) FILTER (WHERE invoice_type = '{PURCHASE}'
                                                     AND invoice_date::date = %(d)s), 0) AS day_total,
                   COUNT(*) FILTER (WHERE invoice_type = '{PURCHASE}' AND invoice_date::date = %(d)s) AS day_count,
                   COALESCE(SUM(net_total) FILTER (WHERE invoice_type = '{PURCHASE}'), 0) AS all_total,
                   COUNT(*) FILTER (WHERE invoice_type = '{PURCHASE}') AS all_count,
                   COALESCE(SUM(net_total) FILTER (WHERE invoice_type = '{PURCHASE_RETURN}'
                                                     AND invoice_date::date = %(d)s), 0) AS return_day,
                   COALESCE(SUM(net_total) FILTER (WHERE invoice_type = '{PURCHASE_RETURN}'), 0) AS return_all,
                   COUNT(*) FILTER (WHERE invoice_type = '{PURCHASE_RETURN}') AS return_count
              FROM biz.purchase_invoices"""
        return self._x(ex).fetch_one(sql, {"d": day})

    # ---- الكتابة -----------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.purchase_invoices ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, invoice_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.purchase_invoices SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [invoice_id] + extra)

    def delete(self, invoice_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        """يحذف الفاتورة، وتُحذف بنودها معها بالعلاقة المتتالية (كما في الأكسس)."""
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.purchase_invoices WHERE id = %s{clause}",
                                   [invoice_id] + extra)

    def create_line(self, invoice_id: int, line: dict[str, Any], ex: Executor | None = None) -> int:
        return int(self._x(ex).fetch_value(
            "INSERT INTO biz.purchase_invoice_lines (invoice_id, item_id, quantity, price, project_id, customer_id, "
            "unit_id) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            [invoice_id, line["item_id"], line["quantity"], line["price"], line["project_id"], line["customer_id"],
             line["unit_id"]]))

    def update_line(self, line_id: int, line: dict[str, Any], ex: Executor | None = None) -> int:
        return self._x(ex).execute(
            "UPDATE biz.purchase_invoice_lines SET item_id = %s, quantity = %s, price = %s, project_id = %s, "
            "customer_id = %s, unit_id = %s WHERE id = %s",
            [line["item_id"], line["quantity"], line["price"], line["project_id"], line["customer_id"],
             line["unit_id"], line_id])

    def delete_line(self, line_id: int, ex: Executor | None = None) -> int:
        return self._x(ex).execute("DELETE FROM biz.purchase_invoice_lines WHERE id = %s", [line_id])
