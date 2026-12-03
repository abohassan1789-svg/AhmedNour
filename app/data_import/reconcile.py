"""مطابقة ما نُقل مع الأكسس: عدد السجلّات، والإجماليات، ثم كلّ سجلّ حقلًا حقلًا.

* **العدد:** ``COUNT(*)`` في الأكسس = ``count(*)`` في الجدول الجديد.
* **الإجماليات:** يحسبها الأكسس نفسه (``SUM``) ويحسبها PostgreSQL (``sum``) لكلّ حقل رقمي — ومنها الحقول
  المحسوبة (إجمالي البند، والضريبة، والمبلغ بعد الضريبة) — وعدد «نعم» لكلّ حقل نعم/لا. والفرق المقبول في
  الإجماليات العشرية هو فرق ترتيب الجمع فقط (جزء من مليون من القيمة).
* **السجلّات:** كلّ سجلّ بمفتاحه، وكلّ حقل بقيمته **مطابقة تامّة** (الأعداد العشرية بتًّا ببت).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.data_import.access_source import Source
from app.data_import.name_map import TableMap, ident

MAX_DIFFS_PER_TABLE = 50  # أقصى عدد من الفروق يُعرض لكلّ جدول في التقرير (والعدد الكامل يُحسب دائمًا)


@dataclass(frozen=True)
class CountCheck:
    access_table: str
    pg_table: str
    access_count: int
    pg_count: int

    @property
    def ok(self) -> bool:
        return self.access_count == self.pg_count


@dataclass(frozen=True)
class SumCheck:
    access_table: str
    pg_table: str
    access_column: str
    pg_column: str
    kind: str  # number / bool
    access_sum: Any
    pg_sum: Any

    @property
    def ok(self) -> bool:
        return sums_match(self.access_sum, self.pg_sum)


@dataclass(frozen=True)
class RowDiff:
    access_table: str
    key: Any
    access_column: str
    access_value: Any
    pg_value: Any


@dataclass
class Reconciliation:
    counts: list[CountCheck] = field(default_factory=list)
    sums: list[SumCheck] = field(default_factory=list)
    row_diffs: list[RowDiff] = field(default_factory=list)      # المعروض (محدود)
    row_diff_total: int = 0                                      # العدد الكامل
    rows_compared: int = 0

    @property
    def ok(self) -> bool:
        return (all(c.ok for c in self.counts) and all(s.ok for s in self.sums)
                and self.row_diff_total == 0)


def _num(v: Any) -> float | None:
    if v is None:
        return None
    return float(v)


def sums_match(a: Any, b: Any) -> bool:
    a, b = _num(a), _num(b)
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def values_equal(a: Any, b: Any) -> bool:
    """مطابقة تامّة لقيمة حقل (الأكسس ↔ PostgreSQL)."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b) and isinstance(a, bool) and isinstance(b, bool)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
            return True
        return float(a) == float(b)
    if isinstance(a, datetime) and isinstance(b, datetime):
        return a == b
    if isinstance(a, date) and isinstance(b, date):
        return a == b
    return a == b


def _pg_sums(cur: Any, t: TableMap, cols: list[tuple[str, str]]) -> dict[str, Any]:
    if not cols:
        return {}
    parts = []
    for i, (name, kind) in enumerate(cols):
        col = ident(name)
        expr = f"sum(CASE WHEN {col} THEN 1 ELSE 0 END)" if kind == "bool" else f"sum({col})"
        parts.append(f"{expr} AS s{i}")  # اسم مستقلّ لكلّ إجمالي (الصفوف تُعاد على هيئة dict)
    row = cur.execute(f"SELECT {', '.join(parts)} FROM {t.qualified}").fetchone()
    values = [row[f"s{i}"] for i in range(len(cols))] if isinstance(row, dict) else list(row)
    return {name: v for (name, _), v in zip(cols, values)}


def reconcile(cur: Any, source: Source, maps: list[TableMap]) -> Reconciliation:
    result = Reconciliation()
    for t in maps:
        # العدد
        a_count = source.count(t.access)
        row = cur.execute(f"SELECT count(*) AS n FROM {t.qualified}").fetchone()
        p_count = int(row["n"] if isinstance(row, dict) else row[0])
        result.counts.append(CountCheck(t.access, t.pg_table, a_count, p_count))

        # الإجماليات
        sum_cols = [c for c in t.columns if c.kind in ("number", "bool")]
        a_sums = source.sums(t.access, [(c.access, c.kind) for c in sum_cols])
        p_sums = _pg_sums(cur, t, [(c.pg, c.kind) for c in sum_cols])
        for c in sum_cols:
            result.sums.append(SumCheck(t.access, t.pg_table, c.access, c.pg, c.kind,
                                        a_sums.get(c.access), p_sums.get(c.pg)))

        # السجلّات حقلًا حقلًا
        pk = t.pk
        a_rows = source.rows(t.access, [c.access for c in t.columns], pk.access if pk else None)
        pg_cols = ", ".join(ident(c.pg) for c in t.columns)
        order = ident(pk.pg) if pk else "id"
        p_raw = cur.execute(f"SELECT {pg_cols} FROM {t.qualified} ORDER BY {order}").fetchall()
        p_rows = [tuple(r.values()) if isinstance(r, dict) else tuple(r) for r in p_raw]
        if pk:
            k = [c.access for c in t.columns].index(pk.access)
            a_by = {r[k]: r for r in a_rows}
            p_by = {r[k]: r for r in p_rows}
        else:
            # جدول بلا مفتاح في الأكسس (sd): يُقارن بترتيب ثابت للقيم.
            a_by = dict(enumerate(sorted(a_rows, key=repr)))
            p_by = dict(enumerate(sorted(p_rows, key=repr)))
        shown = 0

        def add(diff: RowDiff) -> None:
            nonlocal shown
            result.row_diff_total += 1
            if shown < MAX_DIFFS_PER_TABLE:
                result.row_diffs.append(diff)
                shown += 1

        for key in sorted(set(a_by) | set(p_by), key=repr):
            a, p = a_by.get(key), p_by.get(key)
            if a is None or p is None:
                add(RowDiff(t.access, key, "—", "موجود" if a else "غير موجود", "موجود" if p else "غير موجود"))
                continue
            result.rows_compared += 1
            for i, c in enumerate(t.columns):
                if not values_equal(a[i], p[i]):
                    add(RowDiff(t.access, key, c.access, a[i], p[i]))
    return result
