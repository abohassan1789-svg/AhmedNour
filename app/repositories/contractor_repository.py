"""أوامر SQL لشاشة «المقاولين» (الجدول ``biz.contractors``، الأكسس ``TbAgent``) وحساب المقاول.

**حساب المقاول مطابق لاستعلام ``HissapAgent`` في الأكسس حرفيًّا** (مصدر «كشف حساب مقاول» ``AccAgent`` ←
``RepAgent``)؛ وهو اتحاد أربع حركات للمقاول:

* **حساب مقاولين أجل (مدين)** = ``total`` لبنود عقوده (``Sallesdata`` بربط داخلي مع ``sallesHead``) التي نوع دفعها «أجل».
* **حساب مقاولين نقدي (مدين)** = ``total`` لبنود عقوده التي نوع دفعها «نقدى».
* **تحصيل فواتير مقاولين نقدي (دائن)** = ``amount_paid`` (``AmountPaid``) لعقوده «نقدى» — والمشروع والعميل والوحدة 0.
* **مدفوعات شيك (دائن)** = ``amount`` لحركات البنك (``TbFinansial``) التي فيها المقاول (``NEng``) وهي **مصروف**
  (``is_expense = true`` = ``Masrofat = True``) — بمشروعها وعميلها.
* **الرصيد** = المدين − الدائن («المتبقى» في التقرير = ``Sum(depit) − Sum(credit)``).

والعقد الذي نوع دفعه غير «أجل» و«نقدى» لا يدخل الحساب (كما في الأكسس). وتصفية «حسب المشروع» = الاتحاد نفسه
مجمَّعًا حسب مشروع كلّ حركة (كتصفية ``RepAgent`` بالمشروع).

**العمل على عدّة أجهزة وعبر الشبكة:** كلّ استعلام لسجلّ واحد يبدأ من عمود مفهرس
(``contractor_invoices.contractor_id``، و``contractor_invoice_lines.invoice_id``، و``bank_transactions.contractor_id``
— فهارس 0003/0004)، والتبويبات بـ ``LIMIT``، وحساب المقاول كلّه (البطاقات والملخّص وأعداد التبويبات) في استعلام واحد.

كلّ دالة تأخذ ``ex`` اختياريًّا لتُنفَّذ داخل معاملة الخدمة (``db.atomic()``).
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.versioning import version_clause

CREDIT = "أجل"
CASH = "نقدى"

_FIELDS = ("id_number", "license_no", "phone", "email", "address", "image_path")

# القوالب التالية تُملأ بأسماء جداول الصنف (``ContractorRepository.__init__``) حتى يرثها العمّال (``UnionWorker``
# بالبنية نفسها): {owner} جدول المقاولين، و{head}/{line} رؤوس الحركات وبنودها، و{fk} عمود المقاول، و{lfk} عمود
# الرأس في البنود، و{cash_text}/{bank_text}/{bank_desc} نصوص البيان في الاتحاد.

# حركات المقاول (HissapAgent) سطرًا سطرًا: kind = credit_invoice / cash_invoice / cash_paid / bank.
# seq يرتّب حركات اليوم الواحد: بنود العقود، ثم سداد النقدي، ثم الشيكات.
_UNION_SQL = """
    SELECT h.id AS ref_id, h.invoice_date AS entry_date,
           CASE WHEN h.payment_type = %(credit)s THEN 'credit_invoice' ELSE 'cash_invoice' END AS kind,
           l.item_name AS item_name, l.quantity AS quantity, l.price AS price,
           COALESCE(l.total, 0) AS debit, 0::double precision AS credit,
           l.project_id AS project_id, l.customer_id AS customer_id, l.unit_id AS unit_id,
           NULL::varchar AS cheque_no, NULL::varchar AS description, l.id AS line_id, 1 AS seq
      FROM {head} h JOIN {line} l ON l.{lfk} = h.id
     WHERE h.{fk} = %(c)s AND h.payment_type IN (%(credit)s, %(cash)s)
    UNION ALL
    SELECT h.id, h.invoice_date, 'cash_paid', {cash_text}, 0, 0,
           0, COALESCE(h.amount_paid, 0), 0, 0, 0, NULL, NULL, 0, 2
      FROM {head} h
     WHERE h.{fk} = %(c)s AND h.payment_type = %(cash)s
    UNION ALL
    SELECT b.id, b.transaction_date, 'bank', {bank_text}, 0, 0,
           0, COALESCE(b.amount, 0), b.project_id, b.customer_id, 0, b.cheque_no, {bank_desc}, 0, 3
      FROM biz.bank_transactions b
     WHERE b.{fk} = %(c)s AND b.is_expense = true
"""

# حساب مقاول واحد في استعلام واحد: مجاميع الأنواع الأربعة وأعدادها وآخر تواريخها، وأعداد التبويبات.
_ACCOUNT_SQL = """
    WITH h AS (SELECT id, invoice_date, payment_type, amount_paid
                 FROM {head} WHERE {fk} = %(c)s),
         l AS (SELECT h.id AS invoice_id, h.payment_type, h.invoice_date, l.total, l.project_id
                 FROM h JOIN {line} l ON l.{lfk} = h.id
                WHERE h.payment_type IN (%(credit)s, %(cash)s)),
         b AS (SELECT transaction_date, amount, project_id
                 FROM biz.bank_transactions WHERE {fk} = %(c)s AND is_expense = true)
    SELECT (SELECT COALESCE(SUM(total), 0) FROM l WHERE payment_type = %(credit)s) AS credit_debit,
           (SELECT COUNT(*) FROM l WHERE payment_type = %(credit)s) AS credit_lines,
           (SELECT COUNT(DISTINCT invoice_id) FROM l WHERE payment_type = %(credit)s) AS credit_invoices,
           (SELECT MAX(invoice_date) FROM l WHERE payment_type = %(credit)s) AS credit_last,
           (SELECT COALESCE(SUM(total), 0) FROM l WHERE payment_type = %(cash)s) AS cash_debit,
           (SELECT COUNT(*) FROM l WHERE payment_type = %(cash)s) AS cash_lines,
           (SELECT COUNT(DISTINCT invoice_id) FROM l WHERE payment_type = %(cash)s) AS cash_invoices,
           (SELECT MAX(invoice_date) FROM l WHERE payment_type = %(cash)s) AS cash_last,
           (SELECT COALESCE(SUM(amount_paid), 0) FROM h WHERE payment_type = %(cash)s) AS cash_paid,
           (SELECT COUNT(*) FROM h WHERE payment_type = %(cash)s) AS cash_paid_count,
           (SELECT MAX(invoice_date) FROM h WHERE payment_type = %(cash)s) AS cash_paid_last,
           (SELECT COALESCE(SUM(amount), 0) FROM b) AS bank_paid,
           (SELECT COUNT(*) FROM b) AS bank_count,
           (SELECT MAX(transaction_date) FROM b) AS bank_last,
           (SELECT COUNT(*) FROM h) AS invoices_count,
           (SELECT COUNT(*) FROM (SELECT COALESCE(project_id, 0) FROM l
                                  UNION SELECT 0 FROM h WHERE payment_type = %(cash)s
                                  UNION SELECT COALESCE(project_id, 0) FROM b) g) AS groups_count
"""

# حسابات كلّ المقاولين (للتصدير): تجميع كلّ جدول مرّة واحدة.
_ACCOUNTS_SQL = """
    SELECT c.id AS contractor_id,
           COALESCE(d.credit_debit, 0) AS credit_debit, COALESCE(d.cash_debit, 0) AS cash_debit,
           COALESCE(d.lines_count, 0) AS lines_count, COALESCE(i.invoices_count, 0) AS invoices_count,
           COALESCE(i.cash_paid, 0) AS cash_paid, COALESCE(i.cash_paid_count, 0) AS cash_paid_count,
           COALESCE(b.bank_paid, 0) AS bank_paid, COALESCE(b.bank_count, 0) AS bank_count
      FROM {owner} c
      LEFT JOIN (SELECT h.{fk} AS contractor_id,
                        SUM(l.total) FILTER (WHERE h.payment_type = %(credit)s) AS credit_debit,
                        SUM(l.total) FILTER (WHERE h.payment_type = %(cash)s) AS cash_debit,
                        COUNT(*) AS lines_count
                   FROM {head} h JOIN {line} l ON l.{lfk} = h.id
                  WHERE h.payment_type IN (%(credit)s, %(cash)s)
                  GROUP BY h.{fk}) d ON d.contractor_id = c.id
      LEFT JOIN (SELECT {fk} AS contractor_id, COUNT(*) AS invoices_count,
                        SUM(amount_paid) FILTER (WHERE payment_type = %(cash)s) AS cash_paid,
                        COUNT(*) FILTER (WHERE payment_type = %(cash)s) AS cash_paid_count
                   FROM {head} GROUP BY {fk}) i ON i.contractor_id = c.id
      LEFT JOIN (SELECT {fk} AS contractor_id, SUM(amount) AS bank_paid, COUNT(*) AS bank_count
                   FROM biz.bank_transactions WHERE is_expense = true GROUP BY {fk}) b
             ON b.contractor_id = c.id
"""

# اسم المشروع كما يظهر: 0 أو فارغ = «بدون مشروع»، وغير الموجود = «مشروع رقم N (غير موجود)».
_PROJECT_LABEL = """
    CASE WHEN COALESCE({col}, 0) = 0 THEN 'بدون مشروع'
         WHEN pr.id IS NULL THEN 'مشروع رقم ' || {col} || ' (غير موجود)'
         ELSE pr.project_name END
"""


def _limit(limit: int | None) -> str:
    return f" LIMIT {int(limit)}" if limit is not None else ""


def _params(contractor_id: int, **extra: Any) -> dict[str, Any]:
    return {"c": int(contractor_id), "credit": CREDIT, "cash": CASH, **extra}


class ContractorRepository:
    # الجداول والأعمدة ونصوص البيان — يغيّرها صنف العمّال (``WorkerRepository``) ويبقى السلوك واحدًا.
    OWNER_TABLE = "biz.contractors"
    NAME_COL = "contractor_name"
    OWNER_FK = "contractor_id"
    HEAD_TABLE = "biz.contractor_invoices"
    LINE_TABLE = "biz.contractor_invoice_lines"
    LINE_FK = "invoice_id"
    CASH_PAID_TEXT = "'سداد فاتورة مقاولين نقدي'"
    BANK_TEXT = "'مدفوعات شيك رقم : ' || COALESCE(b.cheque_no, '')"
    BANK_DESC = "b.description"
    # ما يمنع الحذف: كلّ جدول فيه رقم المقاول (لا علاقة في القاعدة تمنعه غير عقود المقاول).
    REFERENCE_TABLES = {"invoices": "biz.contractor_invoices", "bank": "biz.bank_transactions",
                        "payments": "biz.contractor_payments"}

    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()
        names = {"owner": self.OWNER_TABLE, "fk": self.OWNER_FK, "head": self.HEAD_TABLE, "line": self.LINE_TABLE,
                 "lfk": self.LINE_FK, "cash_text": self.CASH_PAID_TEXT, "bank_text": self.BANK_TEXT,
                 "bank_desc": self.BANK_DESC}
        self._union = _UNION_SQL.format(**names)
        self._account_sql = _ACCOUNT_SQL.format(**names)
        self._accounts_sql = _ACCOUNTS_SQL.format(**names)
        self._select = ", ".join(f"c.{c}" for c in ("id", self.NAME_COL, *_FIELDS, "row_version"))
        self._writable = (self.NAME_COL, *_FIELDS)

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- القراءة -------------------------------------------------------------
    def list_contractors(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ المقاولين بترتيب الرقم (ترتيب التنقّل، كما في الأكسس ``ORDER BY TbAgent.id``)."""
        return self._x(ex).fetch_all(f"SELECT {self._select} FROM {self.OWNER_TABLE} c ORDER BY c.id")

    def get_contractor(self, contractor_id: int, ex: Executor | None = None,
                       for_update: bool = False) -> dict[str, Any] | None:
        sql = f"SELECT {self._select} FROM {self.OWNER_TABLE} c WHERE c.id = %s"
        return self._x(ex).fetch_one(sql + (" FOR UPDATE" if for_update else ""), [contractor_id])

    def find_by_name(self, name: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """كلّ المقاولين بهذا الاسم، بصرف النظر عن حالة الأحرف والمسافات."""
        return self._x(ex).fetch_all(
            f"SELECT {self._select} FROM {self.OWNER_TABLE} c "
            f"WHERE lower(btrim(c.{self.NAME_COL})) = lower(btrim(%s)) "
            "ORDER BY c.id", [name])

    # ---- الكتابة -------------------------------------------------------------
    def create(self, data: dict[str, Any], ex: Executor | None = None) -> int:
        columns = [c for c in self._writable if c in data]
        sql = (f"INSERT INTO {self.OWNER_TABLE} ({', '.join(columns)}) "
               f"VALUES ({', '.join(['%s'] * len(columns))}) RETURNING id")
        return int(self._x(ex).fetch_value(sql, [data[c] for c in columns]))

    def update(self, contractor_id: int, data: dict[str, Any], ex: Executor | None = None,
               expected_version: int | None = None) -> int:
        columns = [c for c in self._writable if c in data]
        clause, extra = version_clause(expected_version)
        sql = (f"UPDATE {self.OWNER_TABLE} SET {', '.join(f'{c} = %s' for c in columns)} "
               f"WHERE id = %s{clause}")
        return self._x(ex).execute(sql, [data[c] for c in columns] + [contractor_id] + extra)

    def delete(self, contractor_id: int, ex: Executor | None = None, expected_version: int | None = None) -> int:
        clause, extra = version_clause(expected_version)
        return self._x(ex).execute(f"DELETE FROM {self.OWNER_TABLE} WHERE id = %s{clause}", [contractor_id] + extra)

    def references(self, contractor_id: int, ex: Executor | None = None) -> dict[str, int]:
        """ما يمنع الحذف: عدد السجلّات في كلّ جدول من ``REFERENCE_TABLES``."""
        tables = self.REFERENCE_TABLES
        sql = "SELECT " + ", ".join(f"(SELECT COUNT(*) FROM {t} WHERE {self.OWNER_FK} = %(c)s) AS {k}"
                                    for k, t in tables.items())
        row = self._x(ex).fetch_one(sql, {"c": contractor_id})
        return {k: int(row[k]) for k in tables}

    # ---- الحساب ---------------------------------------------------------------
    def account(self, contractor_id: int, ex: Executor | None = None) -> dict[str, Any]:
        return self._x(ex).fetch_one(self._account_sql, _params(contractor_id))

    def accounts(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(self._accounts_sql + " ORDER BY c.id", {"credit": CREDIT, "cash": CASH})

    def invoices(self, contractor_id: int, limit: int | None = None,
                 ex: Executor | None = None) -> list[dict[str, Any]]:
        """عقود المقاول (رأس + مجموع بنودها ومشاريعها) — الأحدث أوّلًا؛ و``LIMIT`` على الرؤوس قبل البنود."""
        label = _PROJECT_LABEL.format(col="l.project_id")
        return self._x(ex).fetch_all(
            f"""
            SELECT h.id, h.invoice_ref, h.invoice_date, h.payment_type, h.cheque_no,
                   COALESCE(h.amount_paid, 0) AS amount_paid, h.net_total,
                   COALESCE(x.lines_total, 0) AS lines_total, COALESCE(x.lines_count, 0) AS lines_count,
                   x.projects
              FROM (SELECT * FROM {self.HEAD_TABLE}
                     WHERE {self.OWNER_FK} = %(c)s
                     ORDER BY invoice_date DESC NULLS LAST, id DESC{_limit(limit)}) h
              LEFT JOIN LATERAL (
                    SELECT SUM(l.total) AS lines_total, COUNT(*) AS lines_count,
                           string_agg(DISTINCT {label}, '، ') AS projects
                      FROM {self.LINE_TABLE} l LEFT JOIN biz.projects pr ON pr.id = l.project_id
                     WHERE l.{self.LINE_FK} = h.id) x ON true
             ORDER BY h.invoice_date DESC NULLS LAST, h.id DESC
            """, {"c": contractor_id})

    def invoice_lines(self, invoice_id: int, ex: Executor | None = None) -> list[dict[str, Any]]:
        label = _PROJECT_LABEL.format(col="l.project_id")
        return self._x(ex).fetch_all(
            f"""
            SELECT l.id, l.item_name, l.quantity, l.price, l.total, {label} AS project_name,
                   cu.customer_name, u.unit_name
              FROM {self.LINE_TABLE} l
              LEFT JOIN biz.projects pr ON pr.id = l.project_id
              LEFT JOIN biz.customers cu ON cu.id = l.customer_id
              LEFT JOIN biz.project_units u ON u.id = l.unit_id
             WHERE l.{self.LINE_FK} = %s ORDER BY l.id
            """, [invoice_id])

    def payments(self, contractor_id: int, limit: int | None = None,
                 ex: Executor | None = None) -> list[dict[str, Any]]:
        """المدفوعات: شيكات البنك وسداد العقود النقدية (الدائن في HissapAgent) — الأحدث أوّلًا."""
        label = _PROJECT_LABEL.format(col="u.project_id")
        return self._x(ex).fetch_all(
            f"""
            SELECT u.kind || ':' || u.ref_id AS id, u.kind, u.ref_id, u.entry_date, u.cheque_no, u.credit AS amount,
                   u.project_id, CASE WHEN u.kind = 'cash_paid' THEN NULL ELSE {label} END AS project_name,
                   u.description
              FROM (SELECT h.id AS ref_id, h.invoice_date AS entry_date, 'cash_paid' AS kind,
                           NULL::varchar AS cheque_no, COALESCE(h.amount_paid, 0) AS credit, 0 AS project_id,
                           NULL::varchar AS description, 2 AS seq
                      FROM {self.HEAD_TABLE} h
                     WHERE h.{self.OWNER_FK} = %(c)s AND h.payment_type = %(cash)s
                    UNION ALL
                    SELECT b.id, b.transaction_date, 'bank', b.cheque_no, COALESCE(b.amount, 0), b.project_id,
                           b.description, 3
                      FROM biz.bank_transactions b
                     WHERE b.{self.OWNER_FK} = %(c)s AND b.is_expense = true) u
              LEFT JOIN biz.projects pr ON pr.id = u.project_id
             ORDER BY u.entry_date DESC NULLS LAST, u.seq DESC, u.ref_id DESC{_limit(limit)}
            """, _params(contractor_id))

    def by_project(self, contractor_id: int, limit: int | None = None,
                   ex: Executor | None = None) -> list[dict[str, Any]]:
        """HissapAgent مجمَّعًا حسب المشروع: الأعمال والمدفوع والرصيد وآخر حركة — الأحدث حركةً أوّلًا."""
        label = _PROJECT_LABEL.format(col="g.project_id")
        return self._x(ex).fetch_all(
            f"""
            SELECT g.project_id AS id, g.project_id, pr.project_no, {label} AS project_name,
                   g.debit, g.credit, g.debit - g.credit AS balance, g.last_date
              FROM (SELECT COALESCE(u.project_id, 0) AS project_id, SUM(u.debit) AS debit, SUM(u.credit) AS credit,
                           MAX(u.entry_date) AS last_date
                      FROM ({self._union}) u GROUP BY COALESCE(u.project_id, 0)) g
              LEFT JOIN biz.projects pr ON pr.id = g.project_id
             ORDER BY g.last_date DESC NULLS LAST, g.project_id DESC{_limit(limit)}
            """, _params(contractor_id))

    def statement(self, contractor_id: int, project_id: int | None = None, date_from: Any = None,
                  date_to: Any = None, ex: Executor | None = None) -> list[dict[str, Any]]:
        """حركات «كشف حساب مقاول» (HissapAgent / RepAgent) بترتيب التاريخ، وتصفية اختيارية بالمشروع والتاريخ."""
        label = _PROJECT_LABEL.format(col="u.project_id")
        where = []
        if project_id is not None:
            where.append("COALESCE(u.project_id, 0) = %(p)s")
        if date_from is not None:
            where.append("u.entry_date >= %(d1)s")
        if date_to is not None:
            where.append("u.entry_date < (%(d2)s::date + 1)")
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        return self._x(ex).fetch_all(
            f"""
            SELECT u.*, {label} AS project_name, cu.customer_name, un.unit_name
              FROM ({self._union}) u
              LEFT JOIN biz.projects pr ON pr.id = u.project_id
              LEFT JOIN biz.customers cu ON cu.id = u.customer_id
              LEFT JOIN biz.project_units un ON un.id = u.unit_id{clause}
             ORDER BY u.entry_date NULLS FIRST, u.seq, u.ref_id, u.line_id
            """, _params(contractor_id, p=project_id, d1=date_from, d2=date_to))


__all__ = ["CASH", "CREDIT", "ContractorRepository"]
