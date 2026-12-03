"""المرحلة 7: السكريبت 0003 (جداول الأكسس وجدول المطابقة) وأداة النقل والمطابقة وتقرير الشواذّ.

كلّها على الخادم المؤقّت (لا AHNDB). واختبار النقل من نسخة الأكسس الحقيقية يُتخطّى إن لم يوجد الملف أو المشغّل.
"""

from __future__ import annotations

import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from app.data_import import schema
from app.data_import.access_source import AccessSource, MemorySource, SourceCopy, driver_available, make_working_copy
from app.data_import.importer import DataImportError, run_import
from app.data_import.name_map import load
from app.database import migrator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_TXT = ROOT / "study_extract" / "data8_schema.txt"
REAL_ACCESS = ROOT / "Rev1" / "data8.accdb"
TODAY = date(2026, 12, 1)


# ---- أدوات مساعدة -------------------------------------------------------------
@pytest.fixture()
def db(temp_db, tmp_path):
    """قاعدة مؤقّتة نُفِّذ عليها 0001 و0002 والسكريبت المعلّق 0003."""
    migrator.migrate(temp_db, schema.combined_folder(tmp_path / "mig"))
    return temp_db


def _access_schema() -> dict[str, list[tuple[str, str, bool]]]:
    """من مستخرج الدراسة: {جدول: [(حقل، نوع، ترقيم تلقائي؟)]}."""
    tables: dict[str, list[tuple[str, str, bool]]] = {}
    cur = None
    for line in SCHEMA_TXT.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"^### TABLE \[(.+?)\]", line)
        if m:
            cur = tables.setdefault(m.group(1), [])
            continue
        if line.startswith("### RELATIONS"):
            cur = None
        m = re.match(r"^  - (.+?) \| (\w+)\((\d+)\)( AUTOINC)?\s+\|", line)
        if m and cur is not None:
            cur.append((m.group(1), m.group(2), bool(m.group(4))))
    return tables


def _copy_info(tmp_path: Path) -> SourceCopy:
    return SourceCopy(original=tmp_path / "data8.accdb", copy=tmp_path / "copy" / "data8.accdb", sha256="0" * 64,
                      modified=datetime(2026, 12, 1, tzinfo=timezone.utc))


def _why(res) -> str:
    """وصف الفروق عند الفشل (لرسالة الاختبار)."""
    rec = res.reconciliation
    bad = [c for c in rec.counts if not c.ok] + [x for x in rec.sums if not x.ok] + rec.row_diffs[:10]
    return "\n".join(map(repr, bad))


def _access_computed(table: str, given: dict) -> dict:
    """الحقول المحسوبة كما يحسبها الأكسس (المصدر التجريبي لا يحسبها بنفسه)."""
    g = dict(given)

    def mul(a, b):
        return None if a is None or b is None else a * b

    if table in ("purchaseData", "Sallesdata", "3ameldata"):
        g["total"] = mul(g.get("quantity"), g.get("price"))
    if table == "tb-Shopes":
        g["TaxAmount"] = mul(g.get("AmountTotal"), g.get("Tax"))
        g["AmountTotalTax"] = None if g["TaxAmount"] is None else g["AmountTotal"] + g["TaxAmount"]
    return g


def _memory_source(db, data: dict[str, list[dict]], extra_cols: dict[str, list[str]] | None = None) -> MemorySource:
    """مصدر بكلّ جداول المطابقة (فارغة)، مع الصفوف المعطاة؛ والحقول غير المذكورة فارغة (ونعم/لا = لا)."""
    maps, skipped = load(db)
    tables = {}
    for t in maps:
        cols = [c.access for c in t.columns] + (extra_cols or {}).get(t.access, [])
        rows = []
        for given in data.get(t.access, []):
            given = _access_computed(t.access, given)
            row = []
            for c in cols:
                cm = next((x for x in t.columns if x.access == c), None)
                default = False if cm is not None and cm.kind == "bool" else None
                row.append(given.get(c, default))
            rows.append(row)
        tables[t.access] = (cols, rows)
    for name in skipped:
        tables[name] = (["User_Name"], [])
    return MemorySource(tables)


SAMPLE = {
    "TB_tybe1": [{"id1": 1, "type_name": "صرف"}, {"id1": 2, "type_name": "قبض"}],
    "TCustomer": [{"id": 1, "CustomerN": "عميل", "Phone1": 966500000000.0}],
    "tb-Shopes": [{"id": 1, "NumberPices": 1, "NameProj": "مشروع", "NameTProject": "1 - مشروع",
                   "AmountTotal": 1000.0, "Tax": 0.05, "CusName": 1, "Date123": datetime(2026, 1, 1),
                   "DateFinish": datetime(2028, 8, 30)}],  # تاريخ نهاية مستقبلي ليس شاذًّا
    "ProgData": [{"id": 1, "inv_id": 1, "item_id": "وحدة 1"}],
    "TbAgent": [{"id": 1, "AgentName": "مقاول"}],
    "supplier": [{"id": 1, "companyname": "مورد"}],
    "TbWORKER": [{"id": 1, "CustomerN": "عامل"}],
    "PruductMosh": [{"id": 1, "code": "A1", "matrialname": "إسمنت", "price1": 0.0, "number1": 1}],
    "purchaseHead": [
        {"id": 1, "inv_id": "0", "inv_date": datetime(2026, 1, 2), "res_id": 1, "op_type": "مشتريات",
         "total": 30.0, "t1": True, "number1": 1},
        {"id": 2, "inv_id": "0", "inv_date": datetime(2026, 1, 3), "res_id": 1, "total": 0.0, "t1": False},
    ],
    "purchaseData": [
        {"id": 1, "inv_id": 1, "code_id": 1, "quantity": 3, "price": 10.0, "ProjectName": 1},
        {"id": 2, "inv_id": 1, "code_id": 1, "quantity": 0, "price": 0.0, "ProjectName": 99},
    ],
    "sallesHead": [{"id": 5, "inv_id": "x", "inv_date": datetime(190, 3, 1), "AGE_id": 1, "total": 100.0,
                    "type_of_paument": 2, "t1": True}],
    "Sallesdata": [{"id": 1, "inv_id": 5, "item_id": "بند", "quantity": 2.5, "price": 30.1}],
    "3amelHead": [{"id": 1, "inv_id": "0", "inv_date": datetime(2026, 1, 1), "Worker_Id": 77, "total": 0.0,
                   "t1": True},
                  {"id": 2, "inv_id": "0", "inv_date": datetime(2026, 1, 4), "Worker_Id": None, "total": 5.0,
                   "t1": True}],
    "3ameldata": [{"id": 1, "inv_id": 2, "item_id": "يومية", "quantity": 1.0, "price": 5.0}],
    "TbFinansial": [{"id": 10, "Data123": datetime(2026, 1, 1), "Amount": 500.5, "Masrofat": True, "NProj": 1}],
    "sd": [{"nameAR": "المنشأة", "r": "ريال", "h": "هللة"}],
}


# ---- السكريبت 0003 وجدول المطابقة -------------------------------------------------
def test_0003_is_in_migrations_after_approval():
    """وافق المستخدم (2026-12-01) فنُقل 0003 كما هو إلى migrations ونُفِّذ على AHNDB؛ ولا سكريبت معلَّق."""
    assert (migrator.migrations_dir() / "0003_access_tables.sql").exists()
    assert schema.pending_files() == []
    assert [m.version for m in migrator.discover()][:3] == [1, 2, 3]


def test_0003_creates_all_access_tables(db):
    maps, skipped = load(db)
    assert len(maps) == 32 and set(skipped) == {"user"}
    tables = {r["table_name"] for r in db.fetch_all(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'biz'")}
    assert tables == {t.pg_table for t in maps}
    fks = db.fetch_value("SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace "
                         "WHERE n.nspname = 'biz' AND c.contype = 'f'")
    assert fks == 8  # العلاقات التي يفرضها الأكسس فقط
    generated = {(r["table_name"], r["column_name"]) for r in db.fetch_all(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'biz' AND is_generated = 'ALWAYS'")}
    assert generated == {("purchase_invoice_lines", "total"), ("contractor_invoice_lines", "total"),
                         ("worker_account_lines", "total"), ("projects", "tax_amount"),
                         ("projects", "total_with_tax")}


def test_name_map_covers_every_access_table_and_field(db):
    """كلّ جدول وحقل في مستخرج الدراسة له سطر واحد في جدول المطابقة، وكلّ عمود جديد (غير تقني) مُطابَق."""
    access = _access_schema()
    maps, skipped = load(db)
    assert {t.access for t in maps} | set(skipped) == set(access)
    for t in maps:
        assert [c.access for c in t.columns] == [name for name, _, _ in access[t.access]], t.access
        pg_cols = [r["column_name"] for r in db.fetch_all(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'biz' AND table_name = %s "
            "ORDER BY ordinal_position", (t.pg_table,))]
        technical = {"row_version"} | ({"id"} if t.pk is None else set())
        assert sorted(set(pg_cols) - technical) == sorted(c.pg for c in t.columns), t.access
        for c, (_, a_type, auto) in zip(t.columns, access[t.access]):
            assert c.access_type.startswith(a_type) and c.is_autonumber == auto


def test_access_types_and_defaults_kept(db):
    cols = {(r["table_name"], r["column_name"]): r for r in db.fetch_all(
        "SELECT table_name, column_name, data_type, character_maximum_length, is_nullable, column_default "
        "FROM information_schema.columns WHERE table_schema = 'biz'")}
    assert cols[("bank_transactions", "amount")]["data_type"] == "double precision"
    assert cols[("contractor_invoice_lines", "item_name")]["character_maximum_length"] == 180
    assert cols[("contractor_invoice_lines", "item_name")]["is_nullable"] == "NO"        # إجباري في الأكسس
    assert cols[("projects", "tax_rate")]["column_default"] == "0.05"
    assert cols[("worker_account_entries", "invoice_type")]["column_default"].startswith("'حساب عمال'")
    assert cols[("contractor_invoices", "is_saved")]["data_type"] == "boolean"
    assert cols[("old_expenses", "expense_no")]["data_type"] == "real"                     # Single
    assert cols[("old_expenses", "description")]["data_type"] == "text"                    # Memo


# ---- النقل والمطابقة والشواذّ ------------------------------------------------------
def test_import_loads_reconciles_and_reports_anomalies(db, tmp_path):
    src = _memory_source(db, SAMPLE)
    res = run_import(db, src, _copy_info(tmp_path), kind="trial", report_dir=tmp_path / "rep",
                     target_label="اختبار", today=TODAY)
    assert res.committed and res.reconciliation.ok, _why(res)
    assert res.reconciliation.row_diff_total == 0
    assert db.fetch_value("SELECT count(*) FROM biz.purchase_invoice_lines") == 2
    # الحقول المحسوبة تحسبها القاعدة كما يحسبها الأكسس
    assert db.fetch_value("SELECT total FROM biz.contractor_invoice_lines WHERE id = 1") == 2.5 * 30.1
    assert db.fetch_value("SELECT total_with_tax FROM biz.projects WHERE id = 1") == 1000.0 + 1000.0 * 0.05
    # الأرقام الأصلية محفوظة، والعدّاد بعد أكبر رقم
    new_id = db.fetch_value("INSERT INTO biz.purchase_invoices (invoice_date) VALUES (now()) RETURNING id")
    assert new_id == 3
    assert db.fetch_value("INSERT INTO biz.bank_transactions (amount) VALUES (1) RETURNING id") == 11

    found = {(a.code, a.access_table, a.record_id) for a in res.anomalies}
    assert found == {
        ("date", "sallesHead", 5),
        ("orphan", "purchaseData", 2),
        ("orphan", "3amelHead", 1),
        ("no_lines", "purchaseHead", 2),
        ("no_lines", "3amelHead", 1),
        ("no_party", "3amelHead", 2),
        ("unsaved", "purchaseHead", 2),
        ("total", "sallesHead", 5),
    }
    # الشاذّ نُقل كما هو
    assert db.fetch_value("SELECT invoice_date::date FROM biz.contractor_invoices WHERE id = 5") == date(190, 3, 1)
    run = db.fetch_one("SELECT * FROM core.access_import_runs WHERE id = %s", (res.run_id,))
    assert run["reconciled"] is True and run["rows_count"] == res.rows_count and run["anomalies_count"] == 8
    html = res.report_path.read_text(encoding="utf-8")
    assert "مطابق" in html and "رأس بلا بنود" in html and 'dir="rtl"' in html


def test_import_is_repeatable_and_keeps_users(db, tmp_path):
    db.execute("INSERT INTO sec.roles (role_code, role_name_ar) VALUES ('t', 'مجموعة اختبار')")
    roles = db.fetch_value("SELECT count(*) FROM sec.roles")
    for _ in range(2):
        res = run_import(db, _memory_source(db, SAMPLE), _copy_info(tmp_path), kind="trial",
                         report_dir=tmp_path / "rep", target_label="اختبار", today=TODAY)
        assert res.committed
    assert db.fetch_value("SELECT count(*) FROM biz.contractor_invoice_lines") == 1
    assert db.fetch_value("SELECT count(*) FROM sec.roles") == roles
    assert db.fetch_value("SELECT count(*) FROM core.access_import_runs") == 2


class _LyingSource(MemorySource):
    """مصدر تختلف إجمالياته عن بياناته (يحاكي فرقًا مع الأكسس)."""

    def sums(self, table, columns):
        result = super().sums(table, columns)
        if table == "TbFinansial":
            result["Amount"] = (result.get("Amount") or 0) + 1
        return result


def test_mismatch_rolls_back_everything(db, tmp_path):
    first = run_import(db, _memory_source(db, SAMPLE), _copy_info(tmp_path), kind="trial",
                       report_dir=tmp_path / "rep", target_label="اختبار", today=TODAY)
    assert first.committed
    changed = {**SAMPLE, "TbFinansial": [{"id": 10, "Amount": 999.0}, {"id": 11, "Amount": 1.0}]}
    base = _memory_source(db, changed)
    lying = _LyingSource({t: (base.column_names(t), base.rows(t, base.column_names(t), None))
                          for t in base.table_names()})
    res = run_import(db, lying, _copy_info(tmp_path), kind="trial", report_dir=tmp_path / "rep",
                     target_label="اختبار", today=TODAY)
    assert not res.committed
    # لم يتغيّر شيء: ما زالت بيانات النقل الأوّل
    assert db.fetch_value("SELECT count(*) FROM biz.bank_transactions") == 1
    assert db.fetch_value("SELECT amount FROM biz.bank_transactions") == 500.5
    runs = db.fetch_all("SELECT reconciled FROM core.access_import_runs ORDER BY id")
    assert [r["reconciled"] for r in runs] == [True, False]
    assert "غير مطابق" in res.report_path.read_text(encoding="utf-8")


def test_changed_access_structure_stops_import(db, tmp_path):
    src = _memory_source(db, SAMPLE, extra_cols={"TbFinansial": ["NewField"]})
    with pytest.raises(DataImportError, match="NewField"):
        run_import(db, src, _copy_info(tmp_path), kind="trial", report_dir=tmp_path / "rep",
                   target_label="اختبار", today=TODAY)
    assert db.fetch_value("SELECT count(*) FROM core.access_import_runs") == 0


def test_working_copy_never_touches_original(tmp_path):
    original = tmp_path / "src" / "data8.accdb"
    original.parent.mkdir()
    original.write_bytes(b"access-bytes" * 100)
    before = original.stat().st_mtime_ns
    copy = make_working_copy(original, tmp_path / "work")
    assert copy.copy.read_bytes() == original.read_bytes() and copy.copy != original
    assert original.stat().st_mtime_ns == before


# ---- النقل من نسخة الأكسس الحقيقية -----------------------------------------------
@pytest.mark.skipif(not REAL_ACCESS.exists() or not driver_available(),
                    reason="ملف الأكسس أو مشغّل Access ODBC غير موجود")
def test_real_access_copy_reconciles_exactly(db, tmp_path):
    copy = make_working_copy(REAL_ACCESS, tmp_path / "work")
    with AccessSource(copy.copy) as src:
        res = run_import(db, src, copy, kind="trial", report_dir=tmp_path / "rep", target_label="اختبار")
        counts = {t: src.count(t) for t in src.table_names() if t != "user"}
    assert res.committed, res.report_path.read_text(encoding="utf-8")[:2000]
    assert res.reconciliation.row_diff_total == 0
    assert {c.access_table: c.pg_count for c in res.reconciliation.counts} == counts
    codes = {a.code for a in res.anomalies}
    assert {"date", "orphan", "no_lines", "no_party", "unsaved", "total"} <= codes
    shutil.rmtree(copy.copy.parent, ignore_errors=True)
