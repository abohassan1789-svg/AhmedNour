"""تنفيذ النقل: تفريغ جداول ``biz`` ثم ملؤها من نسخة الأكسس، ثم المطابقة وتقرير الشواذّ — في معاملة واحدة.

* لا يمسّ إلا جداول المخطّط ``biz`` (المستخدمون والصلاحيات وسجلّاتها في ``sec`` تبقى كما هي).
* يُبقي الأرقام الأصلية للسجلّات (الترقيم التلقائي)، ثم يضبط عدّاد كلّ جدول بعد أكبر رقم.
* إن لم تطابق الأعدادُ أو الإجمالياتُ أو أيُّ سجلّ الأكسسَ: يُتراجَع عن النقل كلّه (لا يتغيّر شيء في القاعدة)،
  ويُسجَّل ذلك في ``core.access_import_runs`` ويُكتب التقرير.
* قبل النقل يُتحقّق من أنّ جداول الأكسس وحقوله هي نفسها التي في جدول المطابقة؛ فإن أُضيف حقل أو جدول في
  الأكسس يتوقّف النقل ولا يُهمَل شيء بصمت.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.data_import import report
from app.data_import.access_source import Source, SourceCopy
from app.data_import.anomalies import Anomaly, find_anomalies
from app.data_import.name_map import TableMap, ident, load
from app.data_import.reconcile import Reconciliation, reconcile
from app.database.db import Database

logger = logging.getLogger(__name__)

KINDS = ("trial", "final")


class DataImportError(RuntimeError):
    """خطأ يمنع النقل (الرسالة بالعربية)."""


class _ReconciliationFailed(Exception):
    """داخلي: لإلغاء المعاملة عند عدم المطابقة."""


@dataclass
class ImportResult:
    kind: str
    target: str
    copy: SourceCopy
    started_at: datetime
    reconciliation: Reconciliation = field(default_factory=Reconciliation)
    anomalies: list[Anomaly] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)
    committed: bool = False
    run_id: int | None = None
    report_path: Path | None = None

    @property
    def rows_count(self) -> int:
        return sum(c.pg_count for c in self.reconciliation.counts)


def check_structure(source: Source, maps: list[TableMap], skipped: dict[str, str]) -> None:
    """يتحقّق من أنّ جداول الأكسس وحقوله مطابقة لجدول المطابقة تمامًا."""
    problems: list[str] = []
    in_source = source.table_names()
    known = {t.access for t in maps} | set(skipped)
    for name in sorted(in_source - known):
        problems.append(f"جدول في الأكسس ليس في جدول المطابقة: [{name}]")
    for t in maps:
        if t.access not in in_source:
            problems.append(f"جدول في جدول المطابقة غير موجود في الأكسس: [{t.access}]")
            continue
        src_cols = source.column_names(t.access)
        map_cols = [c.access for c in t.columns]
        for c in sorted(set(src_cols) - set(map_cols)):
            problems.append(f"حقل في الأكسس ليس في جدول المطابقة: [{t.access}].[{c}]")
        for c in sorted(set(map_cols) - set(src_cols)):
            problems.append(f"حقل في جدول المطابقة غير موجود في الأكسس: [{t.access}].[{c}]")
    if problems:
        raise DataImportError("تغيّر هيكل الأكسس عمّا في جدول المطابقة، فتوقّف النقل:\n" + "\n".join(problems))


def _load(cur: Any, source: Source, maps: list[TableMap]) -> None:
    cur.execute("TRUNCATE " + ", ".join(t.qualified for t in maps) + " RESTART IDENTITY")
    for t in maps:
        cols = t.loadable
        pk = t.pk
        rows = source.rows(t.access, [c.access for c in cols], pk.access if pk else None)
        if rows:
            col_list = ", ".join(ident(c.pg) for c in cols)
            with cur.copy(f"COPY {t.qualified} ({col_list}) FROM STDIN") as cp:
                for r in rows:
                    cp.write_row(r)
        if pk:
            # العدّاد بعد أكبر رقم منقول (كما يتابع الأكسس الترقيم).
            cur.execute(f"SELECT setval(pg_get_serial_sequence(%s, %s), "
                        f"COALESCE((SELECT max({ident(pk.pg)}) FROM {t.qualified}), 0) + 1, false)",
                        (t.qualified, pk.pg))
        logger.info("نُقل [%s] ← %s: %d سجلّ", t.access, t.qualified, len(rows))
    # بعد التفريغ والملء: إحصاءات جديدة للمخطِّط حتى يستخدم الفهارس من أوّل فتح (يجوز داخل المعاملة).
    cur.execute("ANALYZE " + ", ".join(t.qualified for t in maps))


def _insert_run(db_or_cur: Any, result: ImportResult, reconciled: bool) -> int:
    sql = """INSERT INTO core.access_import_runs
               (run_kind, source_file, source_sha256, source_modified, started_at, finished_at,
                tables_count, rows_count, reconciled, anomalies_count, report_path)
             VALUES (%s, %s, %s, %s, %s, now(), %s, %s, %s, %s, %s) RETURNING id"""
    params = (result.kind, str(result.copy.original), result.copy.sha256, result.copy.modified,
              result.started_at.astimezone(), len(result.reconciliation.counts), result.rows_count, reconciled,
              len(result.anomalies), str(result.report_path) if result.report_path else None)
    if hasattr(db_or_cur, "fetch_value"):
        return int(db_or_cur.fetch_value(sql, params))
    row = db_or_cur.execute(sql, params).fetchone()
    return int(row["id"] if isinstance(row, dict) else row[0])


def run_import(db: Database, source: Source, copy: SourceCopy, *, kind: str, report_dir: Path,
               target_label: str, today: date | None = None) -> ImportResult:
    if kind not in KINDS:
        raise DataImportError(f"نوع النقل غير معروف: {kind}")
    maps, skipped = load(db)
    check_structure(source, maps, skipped)
    started = datetime.now()
    result = ImportResult(kind=kind, target=target_label, copy=copy, started_at=started, skipped=skipped)
    result.report_path = Path(report_dir) / f"access_import_{kind}_{started:%Y%m%d_%H%M%S}.html"
    try:
        with db.transaction() as cur:
            # النقل قد يطول؛ ولا ننتظر قفلًا أكثر من نصف دقيقة (إن كان البرنامج مفتوحًا على سجلّ مثلًا).
            cur.execute("SET LOCAL statement_timeout = 0")
            cur.execute("SET LOCAL lock_timeout = '30s'")
            _load(cur, source, maps)
            result.reconciliation = reconcile(cur, source, maps)
            result.anomalies = find_anomalies(cur, maps, today)
            if not result.reconciliation.ok:
                raise _ReconciliationFailed
            result.committed = True
            result.run_id = _insert_run(cur, result, True)
    except _ReconciliationFailed:
        result.committed = False
        result.run_id = _insert_run(db, result, False)
    report.write(result, result.report_path)
    return result
