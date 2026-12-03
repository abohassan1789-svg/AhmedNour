"""أوامر SQL للوحة المؤشرات («داشبورد 1» و«داشبورد 2») — **قراءة فقط**، ولا حقول جديدة.

المعادلات مطابقة للأكسس (القسم 6-أ في الخطّة)، ومأخوذة من الكشوف المبنيّة نفسها:

* **مدفوعات العملاء** = الدائن في ``UnionCus``: حركات البنك التي فيها العميل وليست مصروفًا.
* **مدفوعات المقاولين / العمّال** = الدائن في ``HissapAgent`` / ``UnionWorker``: حركات البنك المصروفة التي فيها
  المقاول / العامل + «قيمة الدفعة» لعقودهم / حركاتهم «نقدى».
* **مدفوعات الموردين** = الدائن في ``HissapRes``: حركات البنك المصروفة التي فيها المورد + «قيمة الدفعة» لفواتير
  «مشتريات» «نقدى».
* **الإيداعات · المسحوبات (إجمالي المصروفات) · رصيد البنك** = ``UUHissapBank`` (``bank_repository.UNION_SQL``)
  كشاشة البنك: الإيداعات = رصيد أوّل المدّة + الحركات غير المصروفة، والمسحوبات = الحركات المصروفة + الدفعات
  النقدية للمشتريات والعمّال والمقاولين، والرصيد = الإيداعات − المسحوبات (حتى نهاية الفترة).
* **ربح المشروع** = شاشة «أرباح المشاريع» ``FMO3amil`` حرفيًّا: ``safi = r1 − s1 − s2 − s3 − s4``:
  r1 = ``Income`` (حركات البنك غير المصروفة للمشروع)، s1 = ``moshtriat`` (بنود فواتير الشراء للمشروع)،
  s2 = ``Exp2`` (حركات البنك التي فيها «عامل الشركة» ``N3amel > 0`` للمشروع، أيًّا كان نوعها)،
  s3 = ``eng`` (بنود عقود المقاولين للمشروع)، s4 = ``HissapIn3am`` (بنود حساب العمّال للمشروع) — كلّها بتاريخ
  الحركة (أو تاريخ رأس الفاتورة) داخل الفترة، ودون «نسبة التكلفة الإضافية» (كالشاشة).

**الفترة** ``(من، إلى)``، وكلٌّ منهما اختياري (``None`` = بلا حدّ)؛ و«إلى» يشمل اليوم كلّه. والأعداد لا تتأثّر
بالفترة ولا بالمشروع.

**الإجماليات الأربعة** (طلب المستخدم 2026-12-02): إجمالي المشتريات = مجموع بنود فواتير الشراء (``moshtriat``)،
وإجمالي عقود المقاولين = مجموع بنود عقودهم (``eng``)، وإجمالي حساب العمّال = مجموع بنود حركاتهم (``HissapIn3am``)
— وهي الاستعلامات نفسها التي تقرأ منها معادلة الربح، بتاريخ رأس الفاتورة ومشروع البند — وإجمالي الأعمال الإضافية =
مجموع ``project_extra_works.amount`` بتاريخها ومشروعها (``CustomerAdd``).

**المشروع** (``project_id`` اختياري، طلب المستخدم 2026-12-02): كلّ مبلغ يُصفّى بمشروع سطره كما في الكشوف نفسها —
حركة البنك بمشروعها (``NProj``)، و«قيمة الدفعة» لفاتورة المشتريات النقدية بمشروع رأسها (``prog`` في
``UUHissapBank``)، أمّا دفعات عقود المقاولين وحركات العمّال النقدية فمشروعها 0 في ``HissapAgent`` و``UnionWorker``
و``UUHissapBank`` فلا تدخل مشروعًا (كتصفية كشوف الأكسس بالمشروع). وسندات الصرف لا مشروع لها فلا تُصفّى به. **العمل عبر الشبكة:** فتح اللوحة = أربعة استعلامات تجميعية (الملخّص، والأرباح، والأشهر، وتوزيع
المسحوبات)، وسطور التفاصيل لا تُحمَّل إلا عند فتح نافذة بطاقة.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.bank_repository import UNION_SQL
from app.repositories.contractor_repository import CASH
from app.repositories.supplier_repository import PURCHASE

Period = tuple[dt.date | None, dt.date | None]
ALL_TIME: Period = (None, None)

# مصادر سطور «UUHissapBank»: الإيداعات (مدين) والمسحوبات (دائن).
DEPOSIT_SOURCES = ("OPEN", "DEP")
WITHDRAWAL_SOURCES = ("EXP", "PUR", "WRK", "CON")

# اسم المشروع في التفاصيل: 0 أو فارغ = «بدون مشروع»، وغير الموجود = «مشروع رقم N (غير موجود)».
_PROJECT_LABEL = """
    CASE WHEN COALESCE({col}, 0) = 0 THEN 'بدون مشروع'
         WHEN {alias}.id IS NULL THEN 'مشروع رقم ' || {col} || ' (غير موجود)'
         ELSE {alias}.project_name END
"""


def project_label(col: str, alias: str = "pr") -> str:
    return _PROJECT_LABEL.format(col=col, alias=alias)


def period_sql(column: str, period: Period) -> str:
    """شرط الفترة على عمود تاريخ (يُلحق بـ ``WHERE`` بـ AND) — ``%(d1)s`` و``%(d2)s`` من :func:`period_params`."""
    d1, d2 = period
    sql = ""
    if d1 is not None:
        sql += f" AND {column} >= %(d1)s"
    if d2 is not None:
        sql += f" AND {column} < %(d2)s::date + 1"
    return sql


def project_sql(expr: str, project_id: int | None) -> str:
    """شرط المشروع على عمود أو تعبير (``0`` = سطر بلا مشروع، فلا يدخل أيّ مشروع) — ``%(prj)s``."""
    return "" if project_id is None else f" AND COALESCE({expr}, 0) = %(prj)s"


def period_params(period: Period, project_id: int | None = None, **extra: Any) -> dict[str, Any]:
    return {"d1": period[0], "d2": period[1], "prj": project_id, "cash": CASH, "purchase": PURCHASE, **extra}


# سطور «UUHissapBank» بأسماء المشروع والجهة (للتفاصيل).
_BANK_LINES = f"""
    SELECT u.src, u.ref_id, u.entry_date, u.prog, u.depit AS debit, u.credit, u.depit - u.credit AS amount,
           u.nch AS cheque_no, u.bian2 AS kind_text, u.description, u.party_kind,
           CASE WHEN u.src = 'OPEN' THEN '' ELSE {project_label("u.prog")} END AS project_name,
           COALESCE(cu.customer_name, co.contractor_name, su.company_name, wo.worker_name, em.employee_name, '')
               AS party_name,
           CASE u.src WHEN 'OPEN' THEN 'رصيد أول المدة' WHEN 'DEP' THEN 'إيداع' WHEN 'EXP' THEN 'مصروف بنك'
                      WHEN 'PUR' THEN 'فاتورة مشتريات نقدى' WHEN 'WRK' THEN 'حساب عمال نقدى'
                      ELSE 'حساب مقاولين نقدى' END AS kind
      FROM ({UNION_SQL}) u
      LEFT JOIN biz.projects pr ON pr.id = u.prog
      LEFT JOIN biz.customers cu ON u.party_kind = 'cus' AND cu.id = u.party_id
      LEFT JOIN biz.contractors co ON u.party_kind = 'con' AND co.id = u.party_id
      LEFT JOIN biz.suppliers su ON u.party_kind = 'sup' AND su.id = u.party_id
      LEFT JOIN biz.workers wo ON u.party_kind = 'wrk' AND wo.id = u.party_id
      LEFT JOIN biz.company_employees em ON u.party_kind = 'emp' AND em.id = u.party_id
"""


class DashboardRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def _x(self, ex: Executor | None) -> Executor:
        return ex if ex is not None else self.db

    # ---- الاستعلامات التجميعية (عند فتح اللوحة وعند تغيير الفترة) ----------------------------------
    def summary(self, period: Period = ALL_TIME, project_id: int | None = None,
                ex: Executor | None = None) -> dict[str, Any]:
        """كلّ البطاقات والأعداد في استعلام واحد."""
        bt = period_sql("transaction_date", period) + project_sql("project_id", project_id)
        inv = period_sql("invoice_date", period)
        cash0 = inv + project_sql("0", project_id)             # دفعات المقاولين والعمّال النقدية: بلا مشروع
        pur = inv + project_sql("project_id", project_id)        # فاتورة المشتريات النقدية: مشروع رأسها
        hd = period_sql("h.invoice_date", period)
        lp = project_sql("l.project_id", project_id)
        prog = project_sql("u.prog", project_id)
        ue = period_sql("u.entry_date", period) + prog
        upto = ("" if period[1] is None else " AND (u.entry_date IS NULL OR u.entry_date < %(d2)s::date + 1)") + prog
        return self._x(ex).fetch_one(
            f"""
            WITH u AS ({UNION_SQL})
            SELECT
              (SELECT COUNT(*) FROM biz.customers) AS customers,
              (SELECT COUNT(*) FROM biz.projects p WHERE EXISTS
                      (SELECT 1 FROM biz.customers c WHERE c.id = p.customer_id)) AS customers_projects,
              (SELECT COUNT(*) FROM biz.projects) AS projects,
              (SELECT COUNT(*) FROM biz.project_units) AS units,
              (SELECT COUNT(*) FROM biz.contractors) AS contractors,
              (SELECT COUNT(*) FROM biz.contractor_invoices) AS contractor_invoices,
              (SELECT COUNT(*) FROM biz.suppliers) AS suppliers,
              (SELECT COUNT(*) FROM biz.purchase_invoices) AS purchase_invoices,
              (SELECT COUNT(*) FROM biz.workers) AS workers,
              (SELECT COUNT(*) FROM biz.worker_account_entries) AS worker_entries,
              -- مدفوعات العملاء (UnionCus)
              (SELECT COALESCE(SUM(amount), 0) FROM biz.bank_transactions
                WHERE customer_id > 0 AND is_expense = false{bt}) AS cus_paid,
              (SELECT COUNT(*) FROM biz.bank_transactions
                WHERE customer_id > 0 AND is_expense = false{bt}) AS cus_paid_count,
              -- مدفوعات المقاولين (HissapAgent)
              (SELECT COALESCE(SUM(amount), 0) FROM biz.bank_transactions
                WHERE contractor_id > 0 AND is_expense = true{bt})
              + (SELECT COALESCE(SUM(amount_paid), 0) FROM biz.contractor_invoices
                  WHERE contractor_id > 0 AND payment_type = %(cash)s{cash0}) AS con_paid,
              (SELECT COUNT(*) FROM biz.bank_transactions WHERE contractor_id > 0 AND is_expense = true{bt})
              + (SELECT COUNT(*) FROM biz.contractor_invoices
                  WHERE contractor_id > 0 AND payment_type = %(cash)s{cash0}) AS con_paid_count,
              -- مدفوعات العمّال (UnionWorker)
              (SELECT COALESCE(SUM(amount), 0) FROM biz.bank_transactions
                WHERE worker_id > 0 AND is_expense = true{bt})
              + (SELECT COALESCE(SUM(amount_paid), 0) FROM biz.worker_account_entries
                  WHERE worker_id > 0 AND payment_type = %(cash)s{cash0}) AS wrk_paid,
              (SELECT COUNT(*) FROM biz.bank_transactions WHERE worker_id > 0 AND is_expense = true{bt})
              + (SELECT COUNT(*) FROM biz.worker_account_entries
                  WHERE worker_id > 0 AND payment_type = %(cash)s{cash0}) AS wrk_paid_count,
              -- مدفوعات الموردين (HissapRes)
              (SELECT COALESCE(SUM(amount), 0) FROM biz.bank_transactions
                WHERE supplier_id > 0 AND is_expense = true{bt})
              + (SELECT COALESCE(SUM(amount_paid), 0) FROM biz.purchase_invoices
                  WHERE supplier_id > 0 AND invoice_type = %(purchase)s AND payment_type = %(cash)s{pur}) AS sup_paid,
              (SELECT COUNT(*) FROM biz.bank_transactions WHERE supplier_id > 0 AND is_expense = true{bt})
              + (SELECT COUNT(*) FROM biz.purchase_invoices
                  WHERE supplier_id > 0 AND invoice_type = %(purchase)s AND payment_type = %(cash)s{pur})
                  AS sup_paid_count,
              -- البنك (UUHissapBank)
              (SELECT COALESCE(SUM(u.depit), 0) FROM u WHERE u.src IN ('OPEN', 'DEP'){ue}) AS deposits,
              (SELECT COUNT(*) FROM u WHERE u.src IN ('OPEN', 'DEP'){ue}) AS deposits_count,
              (SELECT COALESCE(SUM(u.credit), 0) FROM u WHERE u.src IN ('EXP', 'PUR', 'WRK', 'CON'){ue})
                  AS withdrawals,
              (SELECT COUNT(*) FROM u WHERE u.src IN ('EXP', 'PUR', 'WRK', 'CON'){ue}) AS withdrawals_count,
              -- مصادر المسحوبات (توضيح «إجمالي المصروفات»)
              (SELECT COALESCE(SUM(u.credit), 0) FROM u WHERE u.src = 'EXP'{ue}) AS out_bank,
              (SELECT COALESCE(SUM(u.credit), 0) FROM u WHERE u.src = 'PUR'{ue}) AS out_pur_cash,
              (SELECT COALESCE(SUM(u.credit), 0) FROM u WHERE u.src = 'WRK'{ue}) AS out_wrk_cash,
              (SELECT COALESCE(SUM(u.credit), 0) FROM u WHERE u.src = 'CON'{ue}) AS out_con_cash,
              (SELECT COALESCE(SUM(u.depit - u.credit), 0) FROM u WHERE true{upto}) AS bank_balance,
              -- سندات الصرف (الإيصال)
              (SELECT COALESCE(SUM(amount), 0) FROM biz.payment_vouchers WHERE true{period_sql("voucher_date", period)})
                  AS vouchers,
              (SELECT COUNT(*) FROM biz.payment_vouchers WHERE true{period_sql("voucher_date", period)})
                  AS vouchers_count,
              -- الإجماليات الأربعة: المشتريات · عقود المقاولين · حساب العمّال · الأعمال الإضافية
              (SELECT COALESCE(SUM(l.total), 0) FROM biz.purchase_invoices h
                 JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id WHERE true{hd}{lp}) AS buy_total,
              (SELECT COUNT(DISTINCT h.id) FROM biz.purchase_invoices h
                 JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id WHERE true{hd}{lp}) AS buy_count,
              (SELECT COALESCE(SUM(l.total), 0) FROM biz.contractor_invoices h
                 JOIN biz.contractor_invoice_lines l ON l.invoice_id = h.id WHERE true{hd}{lp}) AS contracts_total,
              (SELECT COUNT(DISTINCT h.id) FROM biz.contractor_invoices h
                 JOIN biz.contractor_invoice_lines l ON l.invoice_id = h.id WHERE true{hd}{lp}) AS contracts_count,
              (SELECT COALESCE(SUM(l.total), 0) FROM biz.worker_account_entries h
                 JOIN biz.worker_account_lines l ON l.entry_id = h.id WHERE true{hd}{lp}) AS labor_total,
              (SELECT COUNT(DISTINCT h.id) FROM biz.worker_account_entries h
                 JOIN biz.worker_account_lines l ON l.entry_id = h.id WHERE true{hd}{lp}) AS labor_count,
              (SELECT COALESCE(SUM(amount), 0) FROM biz.project_extra_works
                WHERE true{period_sql("entry_date", period)}{project_sql("project_id", project_id)}) AS extra_total,
              (SELECT COUNT(*) FROM biz.project_extra_works
                WHERE true{period_sql("entry_date", period)}{project_sql("project_id", project_id)}) AS extra_count
            """, period_params(period, project_id))

    def profit(self, period: Period = ALL_TIME, project_id: int | None = None,
               ex: Executor | None = None) -> list[dict[str, Any]]:
        """ربح كلّ مشروع بمعادلة ``FMO3amil`` — كلّ جدول يُجمَّع مرّة واحدة حسب المشروع."""
        bt = period_sql("transaction_date", period)
        hd = period_sql("h.invoice_date", period)
        return self._x(ex).fetch_all(
            f"""
            WITH r1 AS (SELECT project_id AS p, SUM(amount) AS s, COUNT(*) AS n FROM biz.bank_transactions
                         WHERE is_expense = false{bt} GROUP BY 1),
                 s1 AS (SELECT l.project_id AS p, SUM(l.total) AS s, COUNT(*) AS n
                          FROM biz.purchase_invoices h JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id
                         WHERE true{hd} GROUP BY 1),
                 s2 AS (SELECT project_id AS p, SUM(amount) AS s, COUNT(*) AS n FROM biz.bank_transactions
                         WHERE company_employee_id > 0{bt} GROUP BY 1),
                 s3 AS (SELECT l.project_id AS p, SUM(l.total) AS s, COUNT(*) AS n
                          FROM biz.contractor_invoices h JOIN biz.contractor_invoice_lines l ON l.invoice_id = h.id
                         WHERE true{hd} GROUP BY 1),
                 s4 AS (SELECT l.project_id AS p, SUM(l.total) AS s, COUNT(*) AS n
                          FROM biz.worker_account_entries h JOIN biz.worker_account_lines l ON l.entry_id = h.id
                         WHERE true{hd} GROUP BY 1)
            SELECT x.*, x.r1 - x.s1 - x.s2 - x.s3 - x.s4 AS safi
              FROM (SELECT pr.id, pr.project_no, pr.project_name, pr.customer_id, cu.customer_name,
                           COALESCE(r1.s, 0) AS r1, COALESCE(s1.s, 0) AS s1, COALESCE(s2.s, 0) AS s2,
                           COALESCE(s3.s, 0) AS s3, COALESCE(s4.s, 0) AS s4,
                           COALESCE(r1.n, 0) + COALESCE(s1.n, 0) + COALESCE(s2.n, 0) + COALESCE(s3.n, 0)
                               + COALESCE(s4.n, 0) AS lines_count
                      FROM biz.projects pr
                      LEFT JOIN biz.customers cu ON cu.id = pr.customer_id
                      LEFT JOIN r1 ON r1.p = pr.id LEFT JOIN s1 ON s1.p = pr.id LEFT JOIN s2 ON s2.p = pr.id
                      LEFT JOIN s3 ON s3.p = pr.id LEFT JOIN s4 ON s4.p = pr.id
                     WHERE true{project_sql("pr.id", project_id)}) x
             ORDER BY x.r1 - x.s1 - x.s2 - x.s3 - x.s4 DESC, x.project_no, x.id
            """, period_params(period, project_id))

    def monthly(self, period: Period = ALL_TIME, project_id: int | None = None,
                ex: Executor | None = None) -> list[dict[str, Any]]:
        """الإيداعات والمسحوبات لكلّ شهر في الفترة (دون رصيد أوّل المدّة)، ومعها خطوط البطاقات الصغيرة."""
        return self._x(ex).fetch_all(
            f"""
            SELECT to_char(date_trunc('month', u.entry_date), 'YYYY-MM') AS month,
                   COALESCE(SUM(u.depit) FILTER (WHERE u.src = 'DEP'), 0) AS deposits,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src <> 'DEP'), 0) AS withdrawals,
                   COALESCE(SUM(u.depit) FILTER (WHERE u.src = 'DEP' AND u.cus > 0), 0) AS cus,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src IN ('EXP', 'CON') AND u.eng > 0), 0) AS con,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src IN ('EXP', 'WRK') AND u.emp > 0), 0) AS wrk,
                   COALESCE(SUM(u.credit) FILTER (WHERE u.src IN ('EXP', 'PUR') AND u.sup > 0), 0) AS sup
              FROM ({UNION_SQL}) u
             WHERE u.src <> 'OPEN' AND u.entry_date IS NOT NULL{period_sql("u.entry_date", period)}
                   {project_sql("u.prog", project_id)}
             GROUP BY 1 ORDER BY 1
            """, period_params(period, project_id))

    def outflow_by_kind(self, period: Period = ALL_TIME, project_id: int | None = None,
                        ex: Executor | None = None) -> list[dict[str, Any]]:
        """توزيع المسحوبات حسب نوع الجهة (مقاولون · عمّال · موردون · عامل الشركة · أخرى) — مجموعها = المسحوبات."""
        return self._x(ex).fetch_all(
            f"""
            SELECT COALESCE(u.party_kind, 'other') AS kind, COALESCE(SUM(u.credit), 0) AS amount, COUNT(*) AS count
              FROM ({UNION_SQL}) u
             WHERE u.src IN ('EXP', 'PUR', 'WRK', 'CON'){period_sql("u.entry_date", period)}
                   {project_sql("u.prog", project_id)}
             GROUP BY 1 ORDER BY 2 DESC
            """, period_params(period, project_id))

    # ---- التفاصيل (عند فتح نافذة بطاقة فقط) -----------------------------------------------------
    def customer_payments(self, period: Period = ALL_TIME, project_id: int | None = None,
                          ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(
            f"""
            SELECT b.id AS ref_id, 'bank' AS src, b.transaction_date AS entry_date, 'دفعة عميل' AS kind,
                   {project_label("b.project_id")} AS project_name, COALESCE(cu.customer_name, '') AS party_name,
                   b.cheque_no, b.description, COALESCE(b.amount, 0) AS amount
              FROM biz.bank_transactions b
              LEFT JOIN biz.projects pr ON pr.id = b.project_id
              LEFT JOIN biz.customers cu ON cu.id = b.customer_id
             WHERE b.customer_id > 0 AND b.is_expense = false{period_sql("b.transaction_date", period)}
                   {project_sql("b.project_id", project_id)}
             ORDER BY b.transaction_date DESC NULLS LAST, b.id DESC
            """, period_params(period, project_id))

    def party_payments(self, party: str, period: Period = ALL_TIME, project_id: int | None = None,
                       ex: Executor | None = None) -> list[dict[str, Any]]:
        """مدفوعات المقاولين (``con``) أو العمّال (``wrk``) أو الموردين (``sup``) سطرًا سطرًا (دائن كشوفهم)."""
        owner, name, head, cash_text, extra = {
            "con": ("biz.contractors", "contractor_name", "biz.contractor_invoices",
                    "'سداد فاتورة مقاولين نقدي رقم ' || h.id", ""),
            "wrk": ("biz.workers", "worker_name", "biz.worker_account_entries",
                    "'سداد قيمة فاتورة رقم : ' || h.id", ""),
            "sup": ("biz.suppliers", "company_name", "biz.purchase_invoices",
                    "'سداد فاتورة مشتريات نقدى رقم ' || COALESCE(h.invoice_no, h.id)",
                    " AND h.invoice_type = %(purchase)s"),
        }[party]
        fk = {"con": "contractor_id", "wrk": "worker_id", "sup": "supplier_id"}[party]
        # مشروع الدفعة النقدية كما في الكشوف: فاتورة المشتريات بمشروع رأسها، والمقاولون والعمّال 0.
        head_project = "h.project_id" if party == "sup" else "0"
        return self._x(ex).fetch_all(
            f"""
            SELECT * FROM (
                SELECT b.id AS ref_id, 'bank' AS src, b.transaction_date AS entry_date, 'مدفوعات بنك' AS kind,
                       {project_label("b.project_id")} AS project_name, COALESCE(o.{name}, '') AS party_name,
                       b.cheque_no, b.description, COALESCE(b.amount, 0) AS amount
                  FROM biz.bank_transactions b
                  LEFT JOIN biz.projects pr ON pr.id = b.project_id
                  LEFT JOIN {owner} o ON o.id = b.{fk}
                 WHERE b.{fk} > 0 AND b.is_expense = true{period_sql("b.transaction_date", period)}
                       {project_sql("b.project_id", project_id)}
                UNION ALL
                SELECT h.id, 'cash', h.invoice_date, 'دفعة نقدية', {project_label(head_project)},
                       COALESCE(o.{name}, ''), h.cheque_no, {cash_text}, COALESCE(h.amount_paid, 0)
                  FROM {head} h
                  LEFT JOIN biz.projects pr ON pr.id = {head_project}
                  LEFT JOIN {owner} o ON o.id = h.{fk}
                 WHERE h.{fk} > 0 AND h.payment_type = %(cash)s{extra}{period_sql("h.invoice_date", period)}
                       {project_sql(head_project, project_id)}
            ) t ORDER BY t.entry_date DESC NULLS LAST, t.ref_id DESC
            """, period_params(period, project_id))

    def bank_lines(self, sources: tuple[str, ...], period: Period = ALL_TIME, party_kind: str | None = None,
                   up_to_only: bool = False, month: str | None = None, project_id: int | None = None,
                   ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطور ``UUHissapBank`` (كشف البنك) بأسماء المشروع والجهة: الإيداعات أو المسحوبات أو كلاهما.

        ``up_to_only``: كلّ الحركات حتى نهاية الفترة (رصيد البنك)؛ و``month`` = ``YYYY-MM`` لشهر واحد؛
        و``party_kind`` لنوع جهة واحد (``other`` = بلا جهة)."""
        where = " WHERE z.src = ANY(%(srcs)s)"
        if up_to_only:
            if period[1] is not None:
                where += " AND (z.entry_date IS NULL OR z.entry_date < %(d2)s::date + 1)"
        else:
            where += period_sql("z.entry_date", period)
        if month is not None:
            where += " AND to_char(z.entry_date, 'YYYY-MM') = %(month)s"
        if party_kind is not None:
            where += " AND z.party_kind IS NULL" if party_kind == "other" else " AND z.party_kind = %(pk)s"
        where += project_sql("z.prog", project_id)
        return self._x(ex).fetch_all(
            f"SELECT * FROM ({_BANK_LINES}) z{where}"
            " ORDER BY z.entry_date DESC NULLS LAST, z.ref_id DESC",
            period_params(period, project_id, srcs=list(sources), month=month, pk=party_kind))

    def documents(self, kind: str, period: Period = ALL_TIME, project_id: int | None = None,
                  ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطر لكلّ فاتورة/عقد/حركة (بمجموع بنودها في الفترة والمشروع) — تفاصيل الإجماليات الأربعة:
        ``buy`` المشتريات، و``contracts`` عقود المقاولين، و``labor`` حساب العمّال، و``extra`` الأعمال الإضافية."""
        hd = period_sql("h.invoice_date", period)
        lp = project_sql("l.project_id", project_id)
        if kind == "extra":
            return self._x(ex).fetch_all(
                f"""
                SELECT e.id AS ref_id, e.entry_date, {project_label("e.project_id")} AS project_name,
                       COALESCE(cu.customer_name, '') AS party_name, 'عمل إضافي' AS kind, e.description,
                       COALESCE(e.amount, 0) AS amount
                  FROM biz.project_extra_works e
                  LEFT JOIN biz.projects pr ON pr.id = e.project_id
                  LEFT JOIN biz.customers cu ON cu.id = e.customer_id
                 WHERE true{period_sql("e.entry_date", period)}{project_sql("e.project_id", project_id)}
                 ORDER BY e.entry_date DESC NULLS LAST, e.id DESC
                """, period_params(period, project_id))
        head, line, fk, owner, name, ref, note, label = {
            "buy": ("biz.purchase_invoices", "biz.purchase_invoice_lines", "invoice_id", "biz.suppliers",
                    "company_name", "'فاتورة ' || COALESCE(h.invoice_no, h.id)", "MAX(h.notes)", "فاتورة شراء"),
            "contracts": ("biz.contractor_invoices", "biz.contractor_invoice_lines", "invoice_id",
                          "biz.contractors", "contractor_name", "'عقد ' || h.id", "MAX(l.item_name)", "عقد مقاول"),
            "labor": ("biz.worker_account_entries", "biz.worker_account_lines", "entry_id", "biz.workers",
                      "worker_name", "'حركة ' || h.id", "MAX(l.item_name)", "حساب عمال"),
        }[kind]
        owner_fk = {"buy": "supplier_id", "contracts": "contractor_id", "labor": "worker_id"}[kind]
        return self._x(ex).fetch_all(
            """
            SELECT h.id AS ref_id, h.invoice_date AS entry_date, MAX(""" + project_label("l.project_id")
            + f""") AS project_name,
                   COALESCE(MAX(o.{name}), '') AS party_name, '{label}' AS kind, {ref} AS cheque_no,
                   {note} AS description, SUM(l.total) AS amount, COUNT(*) AS lines_count
              FROM {head} h JOIN {line} l ON l.{fk} = h.id
              LEFT JOIN biz.projects pr ON pr.id = l.project_id
              LEFT JOIN {owner} o ON o.id = h.{owner_fk}
             WHERE true{hd}{lp}
             GROUP BY h.id, h.invoice_date{", h.invoice_no" if kind == "buy" else ""}
             ORDER BY h.invoice_date DESC NULLS LAST, h.id DESC
            """, period_params(period, project_id))

    def vouchers(self, period: Period = ALL_TIME, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(
            f"""
            SELECT v.id AS ref_id, 'voucher' AS src, v.voucher_date AS entry_date, v.voucher_no,
                   COALESCE(v.payment_method, '') AS kind, COALESCE(v.paid_to, '') AS party_name,
                   v.drawn_on, v.description, COALESCE(v.amount, 0) AS amount
              FROM biz.payment_vouchers v
             WHERE true{period_sql("v.voucher_date", period)}
             ORDER BY v.voucher_date DESC NULLS LAST, v.voucher_no DESC, v.id DESC
            """, period_params(period))

    def project_lines(self, project_id: int, period: Period = ALL_TIME,
                      ex: Executor | None = None) -> list[dict[str, Any]]:
        """تفاصيل ربح مشروع واحد بمعادلة ``FMO3amil``: الإيراد في «له» والتكاليف في «عليه» (لكلّ فاتورة سطر)."""
        bt = period_sql("b.transaction_date", period)
        hd = period_sql("h.invoice_date", period)
        return self._x(ex).fetch_all(
            f"""
            SELECT * FROM (
                SELECT 'r1' AS part, b.id AS ref_id, b.transaction_date AS entry_date, 'مدفوعات العميل' AS kind,
                       COALESCE(cu.customer_name, '') AS party_name, b.cheque_no, b.description,
                       COALESCE(b.amount, 0) AS debit, 0::double precision AS credit
                  FROM biz.bank_transactions b LEFT JOIN biz.customers cu ON cu.id = b.customer_id
                 WHERE b.project_id = %(p)s AND b.is_expense = false{bt}
                UNION ALL
                SELECT 's1', h.id, h.invoice_date, 'المشتريات', COALESCE(s.company_name, ''),
                       'فاتورة ' || COALESCE(h.invoice_no, h.id), h.notes, 0, SUM(l.total)
                  FROM biz.purchase_invoices h JOIN biz.purchase_invoice_lines l ON l.invoice_id = h.id
                  LEFT JOIN biz.suppliers s ON s.id = h.supplier_id
                 WHERE l.project_id = %(p)s{hd} GROUP BY h.id, s.company_name
                UNION ALL
                SELECT 's2', b.id, b.transaction_date, 'المصروفات', COALESCE(em.employee_name, ''), b.cheque_no,
                       b.description, 0, COALESCE(b.amount, 0)
                  FROM biz.bank_transactions b LEFT JOIN biz.company_employees em ON em.id = b.company_employee_id
                 WHERE b.project_id = %(p)s AND b.company_employee_id > 0{bt}
                UNION ALL
                SELECT 's3', h.id, h.invoice_date, 'حساب المقاولين', COALESCE(c.contractor_name, ''),
                       'عقد ' || h.id, NULL, 0, SUM(l.total)
                  FROM biz.contractor_invoices h JOIN biz.contractor_invoice_lines l ON l.invoice_id = h.id
                  LEFT JOIN biz.contractors c ON c.id = h.contractor_id
                 WHERE l.project_id = %(p)s{hd} GROUP BY h.id, c.contractor_name
                UNION ALL
                SELECT 's4', h.id, h.invoice_date, 'حساب العمال', COALESCE(w.worker_name, ''),
                       'حركة ' || h.id, NULL, 0, SUM(l.total)
                  FROM biz.worker_account_entries h JOIN biz.worker_account_lines l ON l.entry_id = h.id
                  LEFT JOIN biz.workers w ON w.id = h.worker_id
                 WHERE l.project_id = %(p)s{hd} GROUP BY h.id, w.worker_name
            ) t ORDER BY t.entry_date DESC NULLS LAST, t.part, t.ref_id DESC
            """, period_params(period, p=int(project_id)))

    def lookup_projects(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة المشاريع لنافذة البحث المنبثقة (عند فتحها فقط) — استعلام شاشة البنك نفسه."""
        from app.repositories.bank_repository import BankRepository

        return BankRepository(self.db).lookup("prj", ex)

    # ---- قوائم الأعداد ----------------------------------------------------------------------------
    def list_customers(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(
            """
            SELECT c.id AS ref_id, c.id, c.customer_name AS party_name, c.phone, c.address,
                   (SELECT COUNT(*) FROM biz.projects p WHERE p.customer_id = c.id) AS projects_count
              FROM biz.customers c ORDER BY c.id
            """)

    def list_projects(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        return self._x(ex).fetch_all(
            """
            SELECT p.id AS ref_id, p.project_no, p.project_name, COALESCE(c.customer_name, '') AS party_name,
                   (SELECT COUNT(*) FROM biz.project_units u WHERE u.project_id = p.id) AS units_count,
                   p.start_date AS entry_date, COALESCE(p.total_amount, 0) AS amount
              FROM biz.projects p LEFT JOIN biz.customers c ON c.id = p.customer_id
             ORDER BY p.project_no, p.id
            """)

    def list_parties(self, party: str, ex: Executor | None = None) -> list[dict[str, Any]]:
        """المقاولون (``con``) أو الموردون (``sup``) أو العمّال (``wrk``) بعدد حركاتهم."""
        owner, name, head, fk = {
            "con": ("biz.contractors", "contractor_name", "biz.contractor_invoices", "contractor_id"),
            "sup": ("biz.suppliers", "company_name", "biz.purchase_invoices", "supplier_id"),
            "wrk": ("biz.workers", "worker_name", "biz.worker_account_entries", "worker_id"),
        }[party]
        return self._x(ex).fetch_all(
            f"""
            SELECT o.id AS ref_id, o.id, o.{name} AS party_name, o.phone, o.address,
                   (SELECT COUNT(*) FROM {head} h WHERE h.{fk} = o.id) AS docs_count
              FROM {owner} o ORDER BY o.id
            """)


__all__ = ["ALL_TIME", "DEPOSIT_SOURCES", "DashboardRepository", "Period", "WITHDRAWAL_SOURCES",
           "period_params", "period_sql", "project_sql"]
