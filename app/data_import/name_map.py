"""قراءة جدول مطابقة الأسماء ``core.access_name_map`` (المرجع الوحيد لأسماء جداول الأكسس وحقوله)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


class NameMapError(RuntimeError):
    """جدول المطابقة غير موجود أو غير سليم (الرسالة بالعربية)."""


def ident(name: str) -> str:
    """اسم جدول أو عمود في PostgreSQL بعد التحقّق منه (أحرف إنجليزية صغيرة وأرقام وشرطة سفلية فقط)."""
    if not _IDENT.match(name or ""):
        raise NameMapError(f"اسم غير صالح في جدول المطابقة: {name!r}")
    return name


def column_kind(access_type: str) -> str:
    """نوع الحقل للمطابقة: number / bool / date / text."""
    base = (access_type or "").split("(")[0].split()[0] if access_type else ""
    if base in ("Long", "Integer", "Byte", "Double", "Single", "Currency", "Decimal"):
        return "number"
    if base == "Boolean":
        return "bool"
    if base == "DateTime":
        return "date"
    return "text"


@dataclass(frozen=True)
class ColumnMap:
    access: str
    pg: str
    access_type: str
    computed: bool

    @property
    def kind(self) -> str:
        return column_kind(self.access_type)

    @property
    def is_autonumber(self) -> bool:
        return "AutoNumber" in self.access_type


@dataclass(frozen=True)
class TableMap:
    access: str
    pg_schema: str
    pg_table: str
    description: str
    columns: tuple[ColumnMap, ...]

    @property
    def qualified(self) -> str:
        return f"{ident(self.pg_schema)}.{ident(self.pg_table)}"

    @property
    def pk(self) -> ColumnMap | None:
        """عمود الترقيم التلقائي (المفتاح الأساسي في الأكسس)، أو None (مثل جدول sd)."""
        return next((c for c in self.columns if c.is_autonumber), None)

    @property
    def loadable(self) -> tuple[ColumnMap, ...]:
        """الحقول التي تُكتب عند النقل (الحقول المحسوبة تحسبها القاعدة)."""
        return tuple(c for c in self.columns if not c.computed)


def _fetch(db_or_cur: Any, query: str) -> list[dict[str, Any]]:
    if hasattr(db_or_cur, "fetch_all"):
        return db_or_cur.fetch_all(query)
    return db_or_cur.execute(query).fetchall()


def load(db_or_cur: Any) -> tuple[list[TableMap], dict[str, str]]:
    """يُعيد (الجداول المنقولة بترتيب النقل، {جدول أكسس لا يُنقل: السبب})."""
    exists = _fetch(db_or_cur, "SELECT to_regclass('core.access_name_map') IS NOT NULL AS ok")
    if not exists or not exists[0]["ok"]:
        raise NameMapError("جدول المطابقة core.access_name_map غير موجود — يجب تنفيذ السكريبت 0003 أوّلًا.")
    rows = _fetch(db_or_cur, """
        SELECT access_table, access_column, access_type, pg_schema, pg_table, pg_column, is_computed, description
          FROM core.access_name_map ORDER BY sort_order""")
    tables: dict[str, dict[str, Any]] = {}
    skipped: dict[str, str] = {}
    for r in rows:
        if r["access_column"] is None:
            if r["pg_table"] is None:
                skipped[r["access_table"]] = r["description"]
            else:
                tables[r["access_table"]] = {"row": r, "cols": []}
        else:
            entry = tables.get(r["access_table"])
            if entry is None:
                raise NameMapError(f"حقل في جدول المطابقة بلا سطر لجدوله: {r['access_table']}.{r['access_column']}")
            entry["cols"].append(ColumnMap(r["access_column"], ident(r["pg_column"]), r["access_type"] or "",
                                           bool(r["is_computed"])))
    result = []
    for access, entry in tables.items():
        row = entry["row"]
        result.append(TableMap(access, ident(row["pg_schema"]), ident(row["pg_table"]), row["description"],
                               tuple(entry["cols"])))
    return result, skipped
