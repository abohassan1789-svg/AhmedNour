"""أوامر SQL لشاشة «المشاريع» (الجدولان ``biz.projects`` و``biz.project_units``) وكروتها.

* **الحقول كما في الأكسس (``tb-Shopes``):** ``project_no`` (رقم المشروع = أكبر رقم + 1، فريد) · ``project_name``
  · ``project_full_name`` («رقم - اسم» = ``NameTProject``) · ``customer_id`` · ``start_date`` · ``end_date``
  · ``duration_months`` · ``address`` · ``total_amount`` · ``extra_cost_rate``. والضريبة وما بعدها عمودان محسوبان
  في الجدول لا يُكتبان. والوحدات (``ProgData``): ``unit_name`` و``notes``، وتُحذف مع المشروع (علاقة متتالية).
* **الكروت بحسابات الأكسس نفسها:**
  - **دفع العميل على المشروع** = حركات البنك للمشروع التي ليست مصروفًا (``is_expense = false``) — طرف الدائن
    في ``UnionCus`` للمشروع.
  - **المشتريات / المقاولون / العمّال** = ``total`` لبنود المشروع في فواتير الشراء وعقود المقاولين وحساب العمّال،
    **بربط داخلي مع الرأس** كما في ``unionprog`` (مصدر «التقرير التفصيلي للمشروع»).
* **كشف حساب المشروع** = ``UnionCus`` للمشروع: القيمة الإجمالية (مدين) + الأعمال الإضافية (مدين) − المدفوعات (دائن).

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

_COLUMNS = ("id", "project_no", "project_name", "project_full_name", "customer_id", "start_date", "end_date",
            "duration_months", "address", "total_amount", "tax_rate", "tax_amount", "total_with_tax",
            "extra_cost_rate", "entry_date", "image_path", "row_version")
_SELECT = ", ".join(f"p.{c}" for c in _COLUMNS) + ", c.customer_name"
_FROM = "FROM biz.projects p LEFT JOIN biz.customers c ON c.id = p.customer_id"
_WRITABLE = ("project_no", "project_name", "project_full_name", "customer_id", "start_date", "end_date",
             "duration_months", "address", "total_amount", "extra_cost_rate")
_UNIT_COLUMNS = "u.id, u.project_id, u.unit_name, u.notes, u.row_version"

# الجداول التي فيها رقم المشروع (ما يمنع حذفه) — لا علاقة في القاعدة تمنعه، كما في الأكسس.
REFERENCE_TABLES = {
    "purchase_lines": "biz.purchase_invoice_lines", "contractor_lines": "biz.contractor_invoice_lines",
    "worker_lines": "biz.worker_account_lines", "bank": "biz.bank_transactions",
    "extra_works": "biz.project_extra_works", "purchase_invoices": "biz.purchase_invoices",
    "contractor_invoices": "biz.contractor_invoices", "contractor_payments": "biz.contractor_payments",
    "consultant_accounts": "biz.consultant_accounts", "consultant_payments": "biz.consultant_payments",
    "old_payments": "biz.old_customer_payments", "old_expenses": "biz.old_expenses",
    "old_receipts": "biz.old_receipt_vouchers", "old_supplier_vouchers": "biz.old_supplier_vouchers",
}
# البنود التي فيها رقم الوحدة (ما يمنع حذف الوحدة).
UNIT_REFERENCE_TABLES = {"purchase_lines": "biz.purchase_invoice_lines",
                         "contractor_lines": "biz.contractor_invoice_lines",
                         "worker_lines": "biz.worker_account_lines"}

# الكروت لكلّ مشروع (WHERE p.id = … أو لكلّ المشاريع للتصدير).
_CARDS_SQL = """
    SELECT p.id AS project_id,
           (SELECT COUNT(*) FROM biz.projects o WHERE o.customer_id = p.customer_id) AS customer_projects,
           (SELECT COUNT(*) FROM biz.project_units u WHERE u.project_id = p.id) AS units_count,
           COALESCE((SELECT SUM(b.amount) FROM biz.bank_transactions b
                      WHERE b.project_id = p.id AND b.is_expense = false), 0) AS paid,
           (SELECT COUNT(*) FROM biz.bank_transactions b
             WHERE b.project_id = p.id AND b.is_expense = false) AS payments_count,
           COALESCE((SELECT SUM(l.total) FROM biz.purchase_invoice_lines l
                       JOIN biz.purchase_invoices h ON h.id = l.invoice_id WHERE l.project_id = p.id), 0) AS purchases,
           (SELECT COUNT(*) FROM biz.purchase_invoice_lines l
              JOIN biz.purchase_invoices h ON h.id = l.invoice_id WHERE l.project_id = p.id) AS purchase_lines,
           (SELECT COUNT(DISTINCT l.invoice_id) FROM biz.purchase_invoice_lines l
              JOIN biz.purchase_invoices h ON h.id = l.invoice_id WHERE l.project_id = p.id) AS purchase_invoices,
           COALESCE((SELECT SUM(l.total) FROM biz.contractor_invoice_lines l
                       JOIN biz.contractor_invoices h ON h.id = l.invoice_id WHERE l.project_id = p.id), 0)
               AS contractors,
           (SELECT COUNT(*) FROM biz.contractor_invoice_lines l
              JOIN biz.contractor_invoices h ON h.id = l.invoice_id WHERE l.project_id = p.id) AS contractor_lines,
           (SELECT COUNT(DISTINCT l.invoice_id) FROM biz.contractor_invoice_lines l
              JOIN biz.contractor_invoices h ON h.id = l.invoice_id WHERE l.project_id = p.id) AS contractor_invoices,
           COALESCE((SELECT SUM(l.total) FROM biz.worker_account_lines l
                       JOIN biz.worker_account_entries h ON h.id = l.entry_id WHERE l.project_id = p.id), 0)
               AS workers,
           (SELECT COUNT(*) FROM biz.worker_account_lines l
              JOIN biz.worker_account_entries h ON h.id = l.entry_id WHERE l.project_id = p.id) AS worker_lines,
           (SELECT COUNT(DISTINCT l.entry_id) FROM biz.worker_account_lines l
              JOIN biz.worker_account_entries h ON h.id = l.entry_id WHERE l.project_id = p.id) AS worker_entries
      FROM biz.projects p
"""

# كشف حساب المشروع (UnionCus للمشروع): kind = cost / extra / payment.
_STATEMENT_SQL = """
    SELECT p.entry_date AS entry_date, 'cost' AS kind, p.id AS ref_id, NULL::varchar AS description,
           NULL::varchar AS cheque_no, COALESCE(p.total_amount, 0) AS debit, 0::double precision AS credit, 1 AS seq
      FROM biz.projects p WHERE p.id = %(p)s
    UNION ALL
    SELECT e.entry_date, 'extra', e.id, e.description, NULL, COALESCE(e.amount, 0), 0, 2
      FROM biz.project_extra_works e WHERE e.project_id = %(p)s
    UNION ALL
    SELECT b.transaction_date, 'payment', b.id, b.description, b.cheque_no, 0, COALESCE(b.amount, 0), 3
      FROM biz.bank_transactions b WHERE b.project_id = %(p)s AND b.is_expense = false
"""


class ProjectRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- المشاريع: القراءة ----------------------------------------------------
    def list_projects(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ المشاريع بترتيب الرقم (ترتيب التنقّل، كما في الأكسس ``ORDER BY [tb-Shopes].id``)."""
        return self._x(ex).fetch_all(f"SELECT {_SELECT} {_FROM} ORDER BY p.id")

    def get_project(self, project_id: int, ex: Executor | None = None,
                    for_update: bool = False) -> dict[str, Any] | None:
        sql = f"SELECT {_SELECT} {_FROM} WHERE p.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE OF p" if for_update else ""), [project_id])

    def find_by_number(self, project_no: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all("SELECT id, project_no FROM biz.projects WHERE project_no = %s", [project_no])

    def next_number(self, ex: Executor | None = None) -> int:
        """رقم المشروع الجديد كما في الأكسس: ``IIf(IsNull(DMax(NumberPices)+1), 1, DMax(NumberPices)+1)``."""
        return int(self._x(ex).fetch_value("SELECT COALESCE(MAX(project_no), 0) + 1 FROM biz.projects"))

    def customers(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة العملاء (كقائمة ``z11`` في الأكسس: ``TCustomer.id, CustomerN``)."""
        return self._x(ex).fetch_all("SELECT id, customer_name FROM biz.customers ORDER BY id")

    # ---- المشاريع: الكتابة ----------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        sql = (f"INSERT INTO biz.projects ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, project_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in _WRITABLE if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE biz.projects SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [project_id] + extra)

    def delete(self, project_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        """يحذف المشروع، وتُحذف وحداته معه بالعلاقة المتتالية (كما في الأكسس)."""
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM biz.projects WHERE id = %s{clause}", [project_id] + extra)

    def references(self, project_id: int, ex: Executor | None = None) -> dict[str, int]:
        """ما يمنع حذف المشروع: كلّ جدول فيه رقمه (عدا وحداته)."""
        sql = "SELECT " + ", ".join(f"(SELECT COUNT(*) FROM {t} WHERE project_id = %(p)s) AS {k}"
                                    for k, t in REFERENCE_TABLES.items())
        row = self._x(ex).fetch_one(sql, {"p": project_id})
        return {k: int(row[k]) for k in REFERENCE_TABLES}

    # ---- الوحدات ---------------------------------------------------------------
    def units(self, project_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """وحدات المشروع بترتيب إدخالها (كالنموذج الفرعي في الأكسس)."""
        return self._x(ex).fetch_all(
            f"SELECT {_UNIT_COLUMNS} FROM biz.project_units u WHERE u.project_id = %s ORDER BY u.id", [project_id])

    def create_unit(self, project_id: int, data: dict[str, Any], ex: Executor | None = None) -> int:
        return int(self._x(ex).fetch_value(
            "INSERT INTO biz.project_units (project_id, unit_name, notes) VALUES (%s, %s, %s) RETURNING id",
            [project_id, data["unit_name"], data.get("notes")]))

    def update_unit(self, unit_id: int, data: dict[str, Any], ex: Executor | None = None) -> int:
        return self._x(ex).execute("UPDATE biz.project_units SET unit_name = %s, notes = %s WHERE id = %s",
                                   [data["unit_name"], data.get("notes"), unit_id])

    def delete_unit(self, unit_id: int, ex: Executor | None = None) -> int:
        return self._x(ex).execute("DELETE FROM biz.project_units WHERE id = %s", [unit_id])

    def unit_references(self, unit_id: int, ex: Executor | None = None) -> dict[str, int]:
        """ما يمنع حذف الوحدة: بنود الشراء والمقاولين والعمّال عليها (``unitN`` في الأكسس)."""
        sql = "SELECT " + ", ".join(f"(SELECT COUNT(*) FROM {t} WHERE unit_id = %(u)s) AS {k}"
                                    for k, t in UNIT_REFERENCE_TABLES.items())
        row = self._x(ex).fetch_one(sql, {"u": unit_id})
        return {k: int(row[k]) for k in UNIT_REFERENCE_TABLES}

    # ---- الكروت وكشف الحساب ----------------------------------------------------
    def cards(self, project_id: int, ex: Executor | None = None) -> dict[str, Any] | None:
        return self._x(ex).fetch_one(_CARDS_SQL + " WHERE p.id = %s", [project_id])

    def all_cards(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(_CARDS_SQL + " ORDER BY p.id")

    def customer_projects(self, customer_id: int, ex: Executor | None = None) -> int:
        return int(self._x(ex).fetch_value("SELECT COUNT(*) FROM biz.projects WHERE customer_id = %s",
                                           [customer_id]))

    def statement(self, project_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات «كشف حساب المشروع» (UnionCus للمشروع) بترتيب التاريخ."""
        return self._x(ex).fetch_all(
            f"SELECT u.* FROM ({_STATEMENT_SQL}) u ORDER BY u.entry_date NULLS FIRST, u.seq, u.ref_id",
            {"p": project_id})
