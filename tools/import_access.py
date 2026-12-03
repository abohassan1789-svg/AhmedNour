"""أداة نقل بيانات الأكسس إلى PostgreSQL (تجريبي / نهائي) مع تقرير المطابقة والسجلّات الشاذّة.

أمثلة:

    # نقل تجريبي إلى قاعدة على خادم مؤقّت (مصادقة trust محلّية، دون كلمة مرور):
    python tools/import_access.py --pg-port 55432 --pg-db ahn_trial --apply-migrations

    # نقل إلى AHNDB (ملف الاتصال المحفوظ) — **لا يُشغَّل إلا بموافقة المستخدم**:
    python tools/import_access.py --target ahndb --kind trial --apply-migrations

* يقرأ نسخة من ``Rev1\\data8.accdb`` (أو ``--source``) في ``%LOCALAPPDATA%\\AHN_Contracting\\import``؛ والأصل لا يُفتح.
* التقرير في ``import_reports\\``. ورمز الخروج 0 إن طابق كلّ شيء ونُقل، و2 إن تُرُوجِع عن النقل لوجود فروق.
* مع AHNDB يُرفض تنفيذ السكريبتات إن بقي سكريبت في ``migrations_pending`` (يُنقل أوّلًا إلى ``migrations``).
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import connection_config as cc  # noqa: E402
from app.config.paths import app_root, user_data_dir  # noqa: E402
from app.data_import import schema  # noqa: E402
from app.data_import.access_source import AccessSource, make_working_copy  # noqa: E402
from app.data_import.importer import KINDS, run_import  # noqa: E402
from app.database import migrator  # noqa: E402
from app.database.db import Database  # noqa: E402


def _args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="نقل بيانات الأكسس إلى PostgreSQL")
    p.add_argument("--source", type=Path, default=app_root() / "Rev1" / "data8.accdb", help="ملف الأكسس الأصلي")
    p.add_argument("--kind", choices=KINDS, default="trial", help="نوع النقل: trial (تجريبي) أو final (نهائي)")
    p.add_argument("--target", choices=("ahndb", "local"), default="local",
                   help="ahndb = القاعدة الحقيقية من ملف الاتصال · local = خادم مؤقّت بمصادقة trust")
    p.add_argument("--pg-host", default="127.0.0.1")
    p.add_argument("--pg-port", type=int, default=5432)
    p.add_argument("--pg-db", default="ahn_trial")
    p.add_argument("--pg-user", default="postgres")
    p.add_argument("--apply-migrations", action="store_true", help="تنفيذ السكريبتات التي لم تُنفَّذ قبل النقل")
    p.add_argument("--work-dir", type=Path, default=user_data_dir() / "import")
    p.add_argument("--report-dir", type=Path, default=app_root() / "import_reports")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    a = _args(argv)
    if a.target == "ahndb":
        profile = cc.load()
        if profile is None:
            print("لا يوجد ملف اتصال محفوظ.", file=sys.stderr)
            return 1
        label = f"{profile.db_name} على {profile.server_address}:{profile.server_port}"
    else:
        profile = cc.ConnectionProfile(server_address=a.pg_host, server_port=a.pg_port, db_name=a.pg_db,
                                       db_user=a.pg_user, db_password="", sslmode="disable")
        label = f"{a.pg_db} على {a.pg_host}:{a.pg_port} (خادم مؤقّت)"

    db = Database(profile)
    try:
        if a.apply_migrations:
            if a.target == "ahndb":
                if schema.pending_files():
                    names = ", ".join(p.name for p in schema.pending_files())
                    print(f"يوجد سكريبت معلّق ({names}) — يُنقل أوّلًا إلى app\\database\\migrations بعد موافقة المستخدم.",
                          file=sys.stderr)
                    return 1
                done = migrator.migrate(db)
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    done = migrator.migrate(db, schema.combined_folder(Path(tmp)))
            for m in done:
                print(f"نُفِّذ السكريبت {m.version:04d}_{m.name}")

        copy = make_working_copy(a.source, a.work_dir)
        print(f"نُسخ ملف الأكسس إلى: {copy.copy}")
        with AccessSource(copy.copy) as source:
            result = run_import(db, source, copy, kind=a.kind, report_dir=a.report_dir, target_label=label)
    finally:
        db.close()

    rec = result.reconciliation
    print(f"الجداول: {len(rec.counts)} · السجلّات: {result.rows_count:,} · قورن حقلًا حقلًا: {rec.rows_compared:,}")
    print(f"الأعداد: {'مطابقة' if all(c.ok for c in rec.counts) else 'غير مطابقة'} · "
          f"الإجماليات: {'مطابقة' if all(s.ok for s in rec.sums) else 'غير مطابقة'} · "
          f"فروق السجلّات: {rec.row_diff_total:,}")
    print(f"السجلّات الشاذّة (نُقلت كما هي): {len(result.anomalies):,}")
    print(("✓ تمّ النقل واعتُمد." if result.committed else "✗ تُرُوجِع عن النقل لوجود فروق؛ لم يتغيّر شيء.")
          + f" (رقم العملية {result.run_id})")
    print(f"التقرير: {result.report_path}")
    return 0 if result.committed else 2


if __name__ == "__main__":
    sys.exit(main())
