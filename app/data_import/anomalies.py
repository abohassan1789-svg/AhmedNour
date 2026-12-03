"""السجلّات الشاذّة في البيانات المنقولة — **تُنقل كما هي** (قرار المستخدم 2026-12-01)، ويُكتب بها تقرير.

الفحوص (من ملاحظات الدراسة، القسم 14-ب):

1. تاريخ خارج المدى المعقول (قبل ``PLAUSIBLE_FROM`` أو بعد ``FUTURE_YEARS`` سنوات من اليوم؛ فتاريخ نهاية
   مشروع بعد سنتين مثلًا ليس شاذًّا).
2. مرجع يتيم: رقم مشروع أو عميل أو وحدة أو عامل… غير موجود في جدوله (والصفر يعني «لا شيء» في الأكسس).
3. رأس فاتورة/حركة بلا بنود.
4. رأس بلا طرف: فاتورة شراء بلا مورد، أو فاتورة مقاول بلا مقاول، أو حركة عمّال بلا عامل.
5. فاتورة/حركة غير محفوظة (خانة «حفظ» = لا).
6. إجمالي الرأس لا يساوي مجموع البنود (والكشوف تعتمد على البنود).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.data_import.name_map import TableMap, ident

PLAUSIBLE_FROM = date(2015, 1, 1)
FUTURE_YEARS = 10
TOTAL_TOLERANCE = 0.005

# (الجدول، العمود، الجدول المرجعي) — المراجع التي لا يفرضها الأكسس.
ORPHAN_REFS: tuple[tuple[str, str, str], ...] = (
    ("projects", "customer_id", "customers"),
    ("purchase_invoices", "project_id", "projects"),
    ("purchase_invoices", "customer_id", "customers"),
    ("purchase_invoice_lines", "project_id", "projects"),
    ("purchase_invoice_lines", "customer_id", "customers"),
    ("purchase_invoice_lines", "unit_id", "project_units"),
    ("purchase_invoice_lines", "old_product_id", "old_products"),
    ("contractor_invoices", "project_id", "projects"),
    ("contractor_invoices", "customer_id", "customers"),
    ("contractor_invoice_lines", "project_id", "projects"),
    ("contractor_invoice_lines", "customer_id", "customers"),
    ("contractor_invoice_lines", "unit_id", "project_units"),
    ("worker_account_entries", "worker_id", "workers"),
    ("worker_account_lines", "project_id", "projects"),
    ("worker_account_lines", "customer_id", "customers"),
    ("worker_account_lines", "unit_id", "project_units"),
    ("bank_transactions", "project_id", "projects"),
    ("bank_transactions", "supplier_id", "suppliers"),
    ("bank_transactions", "contractor_id", "contractors"),
    ("bank_transactions", "company_employee_id", "company_employees"),
    ("bank_transactions", "customer_id", "customers"),
    ("bank_transactions", "worker_id", "workers"),
    ("project_extra_works", "customer_id", "customers"),
    ("project_extra_works", "project_id", "projects"),
)

# (الرأس، البنود، عمود الربط في البنود، عمود الطرف في الرأس)
HEAD_LINES: tuple[tuple[str, str, str, str], ...] = (
    ("purchase_invoices", "purchase_invoice_lines", "invoice_id", "supplier_id"),
    ("contractor_invoices", "contractor_invoice_lines", "invoice_id", "contractor_id"),
    ("worker_account_entries", "worker_account_lines", "entry_id", "worker_id"),
)

CODES = {
    "date": "تاريخ خارج المدى المعقول",
    "orphan": "مرجع إلى سجلّ غير موجود",
    "no_lines": "رأس بلا بنود",
    "no_party": "رأس بلا طرف (مورد / مقاول / عامل)",
    "unsaved": "غير محفوظ (خانة «حفظ» = لا)",
    "total": "إجمالي الرأس لا يساوي مجموع البنود",
}


@dataclass(frozen=True)
class Anomaly:
    code: str
    access_table: str
    pg_table: str
    record_id: Any
    details: str

    @property
    def reason(self) -> str:
        return CODES[self.code]


def _rows(cur: Any, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    return cur.execute(sql, params).fetchall()


def find_anomalies(cur: Any, maps: list[TableMap], today: date | None = None) -> list[Anomaly]:
    today = today or date.today()
    by_pg = {t.pg_table: t for t in maps}
    schema = maps[0].pg_schema if maps else "biz"
    access_col = {(t.pg_table, c.pg): c.access for t in maps for c in t.columns}
    out: list[Anomaly] = []

    def q(table: str) -> str:
        return f"{ident(schema)}.{ident(table)}"

    def acc(table: str) -> str:
        return by_pg[table].access if table in by_pg else table

    # 1) التواريخ
    upper = today + timedelta(days=365 * FUTURE_YEARS)
    for t in maps:
        for c in t.columns:
            if c.kind != "date" or c.computed:
                continue
            key = ident(t.pk.pg) if t.pk else "id"
            for r in _rows(cur, f"SELECT {key} AS id, {ident(c.pg)} AS v FROM {t.qualified} "
                                f"WHERE {ident(c.pg)} < %s OR {ident(c.pg)} > %s ORDER BY 1",
                           (PLAUSIBLE_FROM, upper)):
                out.append(Anomaly("date", t.access, t.pg_table, r["id"],
                                   f"[{c.access}] = {r['v'].isoformat()[:10]}"))

    # 2) المراجع اليتيمة
    for child, col, parent in ORPHAN_REFS:
        if child not in by_pg or parent not in by_pg:
            continue
        for r in _rows(cur, f"SELECT c.id, c.{ident(col)} AS v FROM {q(child)} c "
                            f"WHERE c.{ident(col)} IS NOT NULL AND c.{ident(col)} <> 0 "
                            f"AND NOT EXISTS (SELECT 1 FROM {q(parent)} p WHERE p.id = c.{ident(col)}) ORDER BY 1"):
            out.append(Anomaly("orphan", acc(child), child, r["id"],
                               f"[{access_col.get((child, col), col)}] = {r['v']} غير موجود في [{acc(parent)}]"))

    for head, lines, fk, party in HEAD_LINES:
        if head not in by_pg or lines not in by_pg:
            continue
        # 3) رأس بلا بنود
        for r in _rows(cur, f"SELECT h.id, h.net_total FROM {q(head)} h WHERE NOT EXISTS "
                            f"(SELECT 1 FROM {q(lines)} l WHERE l.{ident(fk)} = h.id) ORDER BY 1"):
            out.append(Anomaly("no_lines", acc(head), head, r["id"], f"الصافي في الرأس = {_fmt(r['net_total'])}"))
        # 4) رأس بلا طرف
        for r in _rows(cur, f"SELECT id FROM {q(head)} WHERE {ident(party)} IS NULL OR {ident(party)} = 0 ORDER BY 1"):
            out.append(Anomaly("no_party", acc(head), head, r["id"],
                               f"[{access_col.get((head, party), party)}] فارغ"))
        # 5) غير محفوظ
        for r in _rows(cur, f"SELECT id FROM {q(head)} WHERE NOT is_saved ORDER BY 1"):
            out.append(Anomaly("unsaved", acc(head), head, r["id"], "[t1] = لا"))
        # 6) إجمالي الرأس ≠ مجموع البنود
        for r in _rows(cur, f"SELECT h.id, h.net_total, s.lines_total FROM {q(head)} h JOIN "
                            f"(SELECT {ident(fk)} AS hid, sum(total) AS lines_total FROM {q(lines)} GROUP BY 1) s "
                            f"ON s.hid = h.id WHERE abs(coalesce(h.net_total, 0) - coalesce(s.lines_total, 0)) > %s "
                            f"ORDER BY 1", (TOTAL_TOLERANCE,)):
            diff = (r["net_total"] or 0) - (r["lines_total"] or 0)
            out.append(Anomaly("total", acc(head), head, r["id"],
                               f"الرأس {_fmt(r['net_total'])} · البنود {_fmt(r['lines_total'])} · الفرق {_fmt(diff)}"))
    return out


def _fmt(v: Any) -> str:
    if v is None:
        return "فارغ"
    return f"{float(v):,.2f}"
