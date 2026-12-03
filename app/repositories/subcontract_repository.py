"""أوامر SQL لشاشة «عقود مقاولي الباطن»: الرأس ``biz.contractor_invoices`` والبنود ``biz.contractor_invoice_lines``.

* **الحقول كما في الأكسس** (``sallesHead`` + ``Sallesdata``) — لا حقول جديدة:
  - الرأس: ``id`` (هو «رقم الفاتوره» في الشاشة ``txtMATNAME``) · ``invoice_ref`` (``inv_id``، «0» دائمًا)
    · ``invoice_date`` · ``contractor_id`` (``AGE_id``) · ``invoice_type`` («حساب مقاول») · ``payment_type``
    (أجل / نقدى) · ``cheque_no`` (``Nchiq``) · ``amount_paid`` (``AmountPaid``) · ``project_id`` و``customer_id``
    (المشروع والعميل على مستوى الرأس) · ``net_total`` (``total`` = إجمالي البنود عند الحفظ) · ``is_saved`` (``t1``)
    · ``voucher_type_id`` (``type_of_paument``، افتراضيًّا 2 ولا تلمسه الشاشة).
  - البنود: ``item_name`` (``item_id`` نصّ حرّ) · ``quantity`` (عشرية) · ``price`` · ``total`` (عمود محسوب = الكمية
    × السعر) · ``project_id`` · ``customer_id`` (عميل المشروع) · ``unit_id``. وتُحذف مع الرأس (علاقة متتالية).
* **القائمة والتنقّل** كـ ``Q_saalesHead`` بلا معايير بحث: كلّ الرؤوس بربط داخلي مع المقاول، بترتيب ``id``
  (دون شرط ``t1``). وتُحسب أعداد البنود ومجاميعها لكلّ الفواتير بتجميع واحد (لا استعلام لكلّ فاتورة).
* **العمل عبر الشبكة:** كلّ بحث على عمود مفهرس (``id`` والمفاتيح، و``invoice_id`` و``contractor_id`` من 0003/0004)،
  وفتح فاتورة = الرأس + البنود (+ حساب المقاول من ``contractor_repository`` في استعلام واحد).

**الجداول والأعمدة خصائص للصنف** (``HEAD_TABLE``، ``LINE_TABLE``، ``LINE_FK``، ``OWNER_TABLE``، ``OWNER_FK``،
``NAME_COL``، ``LIST_JOIN``، ``HEAD_PROJECT``) تُملأ بها قوالب SQL عند الإنشاء — فيرثها مستودع «حساب العمال»
(``worker_account_repository``) ويبقى السلوك واحدًا، وأوامر العقود كما هي حرفًا.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

CONTRACTOR_ACCOUNT = "حساب مقاول"          # «نوع الحركة»: القيمة الافتراضية في الأكسس، وهي في كلّ العقود

# القائمة (Q_saalesHead): كلّ الرؤوس بربط داخلي مع المقاول، ومجموع البنود وعددها بتجميع واحد.
_LIST_SQL = """
    SELECT h.id, h.id AS invoice_no, h.invoice_date, h.{fk}, c.{name}, h.invoice_type,
           h.payment_type, h.cheque_no, h.amount_paid, h.net_total, h.is_saved,
           COALESCE(a.lines_count, 0) AS lines_count, COALESCE(a.lines_total, 0) AS lines_total
      FROM {head} h
      {list_join} {owner} c ON c.id = h.{fk}
      LEFT JOIN (SELECT {lfk}, COUNT(*) AS lines_count, SUM(total) AS lines_total
                   FROM {line} GROUP BY {lfk}) a ON a.{lfk} = h.id
     ORDER BY h.id
"""

_LINES_SQL = """
    SELECT l.id, l.{lfk}, l.item_name, l.quantity, l.price, l.total,
           l.project_id, p.project_full_name AS project_name, l.customer_id, c.customer_name,
           l.unit_id, u.unit_name, u.project_id AS unit_project_id, l.row_version
      FROM {line} l
      LEFT JOIN biz.projects p ON p.id = l.project_id
      LEFT JOIN biz.customers c ON c.id = l.customer_id
      LEFT JOIN biz.project_units u ON u.id = l.unit_id
     WHERE l.{lfk} = %s
     ORDER BY l.id
"""

# بنود المقاول السابقة (اقتراح أثناء الكتابة ونافذة F2): آخر سعر للبند بتاريخ الفاتورة، وآخر تاريخ، وعدد مرّاته.
_ITEMS_SQL = """
    SELECT l.item_name,
           (ARRAY_AGG(l.price ORDER BY h.invoice_date DESC, l.id DESC))[1] AS last_price,
           MAX(h.invoice_date) AS last_date, COUNT(*) AS times_used
      FROM {head} h
      JOIN {line} l ON l.{lfk} = h.id
     WHERE h.{fk} = %s
     GROUP BY l.item_name
     ORDER BY MAX(h.invoice_date) DESC, l.item_name
     LIMIT %s
"""


class SubcontractRepository:
    # الجداول والأعمدة — يغيّرها صنف «حساب العمال» (``WorkerAccountRepository``) ويبقى السلوك واحدًا.
    HEAD_TABLE = "biz.contractor_invoices"
    LINE_TABLE = "biz.contractor_invoice_lines"
    LINE_FK = "invoice_id"
    OWNER_TABLE = "biz.contractors"
    OWNER_FK = "contractor_id"
    NAME_COL = "contractor_name"
    LIST_JOIN = "JOIN"                 # Q_saalesHead: ربط داخلي مع المقاول
    HEAD_PROJECT = True                # للرأس مشروع وعميل (project_id، customer_id)

    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()
        project_cols = ("project_id", "customer_id") if self.HEAD_PROJECT else ()
        columns = ("id", "invoice_ref", "invoice_date", self.OWNER_FK, "invoice_type", "payment_type", "cheque_no",
                   "amount_paid", *project_cols, "net_total", "voucher_type_id", "is_saved", "row_version")
        self._writable = ("invoice_ref", "invoice_date", self.OWNER_FK, "invoice_type", "payment_type", "cheque_no",
                          "amount_paid", *project_cols, "net_total", "is_saved")
        head, line, lfk = self.HEAD_TABLE, self.LINE_TABLE, self.LINE_FK
        self._select = (", ".join(f"h.{c}" for c in columns)
                        + f", h.id AS invoice_no, c.{self.NAME_COL}"
                        + (", p.project_full_name AS project_name" if self.HEAD_PROJECT else "")
                        + f", (SELECT COUNT(*) FROM {line} l WHERE l.{lfk} = h.id) AS lines_count"
                        + f", (SELECT COALESCE(SUM(l.total), 0) FROM {line} l WHERE l.{lfk} = h.id)"
                        + " AS lines_total")
        self._get_sql = (f"SELECT {self._select} FROM {head} h "
                         f"LEFT JOIN {self.OWNER_TABLE} c ON c.id = h.{self.OWNER_FK} "
                         + ("LEFT JOIN biz.projects p ON p.id = h.project_id " if self.HEAD_PROJECT else "")
                         + "WHERE h.id = %s")
        names = {"head": head, "line": line, "lfk": lfk, "owner": self.OWNER_TABLE, "fk": self.OWNER_FK,
                 "name": self.NAME_COL, "list_join": self.LIST_JOIN}
        self._list_sql = _LIST_SQL.format(**names)
        self._lines_sql = _LINES_SQL.format(**names)
        self._items_sql = _ITEMS_SQL.format(**names)

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- الفواتير: القراءة ----------------------------------------------------
    def list_invoices(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ الفواتير بترتيب الرقم (``Q_saalesHead``: ربط داخلي مع ``TbAgent``)."""
        return self._x(ex).fetch_all(self._list_sql)

    def get_invoice(self, invoice_id: int, ex: Executor | None = None,
                    for_update: bool = False) -> dict[str, Any] | None:
        """فاتورة واحدة (بربط يساري مع المقاول والمشروع حتى لا تختفي فاتورة مرجعها محذوف)."""
        return self._x(ex).fetch_one(self._get_sql + (" FOR UPDATE OF h" if for_update else ""), [invoice_id])

    def lines(self, invoice_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        """بنود الفاتورة بترتيب إدخالها (``Q_saalesData``) مع أسماء المشروع والعميل والوحدة."""
        return self._x(ex).fetch_all(self._lines_sql, [invoice_id])

    # ---- القوائم ----------------------------------------------------------------
    def owners(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة أصحاب الفواتير (المقاولون، أو العمّال في الصنف الوارث) بترتيب الرقم."""
        return self._x(ex).fetch_all(f"SELECT id, {self.NAME_COL} FROM {self.OWNER_TABLE} ORDER BY id")

    def lock_owner(self, owner_id: int, ex: Executor | None = None) -> bool:
        """يقفل صفّ المقاول (أو العامل) للمشاركة أثناء الحفظ (فلا يُحذف من جهاز آخر)، ويُعيد وجوده."""
        return self._x(ex).fetch_one(f"SELECT id FROM {self.OWNER_TABLE} WHERE id = %s FOR SHARE",
                                     [owner_id]) is not None

    contractors = owners
    lock_contractor = lock_owner

    def projects(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """المشاريع (كقائمة ``NameTProject``) مع عميل كلّ مشروع (``Cuspr``)."""
        return self._x(ex).fetch_all(
            "SELECT p.id, p.project_no, p.project_name, p.project_full_name, p.customer_id, c.customer_name "
            "  FROM biz.projects p LEFT JOIN biz.customers c ON c.id = p.customer_id ORDER BY p.project_no, p.id")

    def project_customer(self, project_id: int, ex: Executor | None = None) -> int | None:
        """عميل المشروع (``DLookup(Cuspr.CusName, Cuspr, id = المشروع)``)."""
        return self._x(ex).fetch_value("SELECT customer_id FROM biz.projects WHERE id = %s", [project_id])

    def units(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all("SELECT id, project_id, unit_name FROM biz.project_units ORDER BY project_id, id")

    def item_suggestions(self, owner_id: int, limit: int = 1000,
                         ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(self._items_sql, [owner_id, limit])

    # ---- الكتابة -----------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in self._writable if c in data]
        sql = (f"INSERT INTO {self.HEAD_TABLE} ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, invoice_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in self._writable if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE {self.HEAD_TABLE} SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [invoice_id] + extra)

    def delete(self, invoice_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        """يحذف الفاتورة، وتُحذف بنودها معها بالعلاقة المتتالية (كما في الأكسس)."""
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM {self.HEAD_TABLE} WHERE id = %s{clause}",
                                   [invoice_id] + extra)

    def create_line(self, invoice_id: int, line: dict[str, Any], ex: Executor | None = None) -> int:
        return int(self._x(ex).fetch_value(
            f"INSERT INTO {self.LINE_TABLE} ({self.LINE_FK}, item_name, quantity, price, project_id, "
            "customer_id, unit_id) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            [invoice_id, line["item_name"], line["quantity"], line["price"], line["project_id"],
             line["customer_id"], line["unit_id"]]))

    def update_line(self, line_id: int, line: dict[str, Any], ex: Executor | None = None) -> int:
        return self._x(ex).execute(
            f"UPDATE {self.LINE_TABLE} SET item_name = %s, quantity = %s, price = %s, project_id = %s, "
            "customer_id = %s, unit_id = %s WHERE id = %s",
            [line["item_name"], line["quantity"], line["price"], line["project_id"], line["customer_id"],
             line["unit_id"], line_id])

    def delete_line(self, line_id: int, ex: Executor | None = None) -> int:
        return self._x(ex).execute(f"DELETE FROM {self.LINE_TABLE} WHERE id = %s", [line_id])
