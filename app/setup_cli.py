r"""إعداد الاتصال من سطر الأوامر — يستدعيه مثبّت البرنامج بعد النسخ (دون واجهة).

    AH-CODE.exe --setup-connection --host localhost --port 5432 --db AHNDB --user postgres
                --password-file <ملف مؤقّت>

* يكتب ملف الاتصال ``%ProgramData%AHN_Contracting\connection.json`` وكلمة المرور فيه مشفّرة بـDPAPI
  (لا تُكتب نصًّا صريحًا في أيّ مكان؛ وملفّ كلمة المرور المؤقّت يحذفه المثبّت فور الانتهاء).
* يختبر الاتصال؛ وإن كان الخادم **على الجهاز نفسه** والخادم يعمل لكنّ القاعدة غير موجودة **أنشأها** (UTF8) —
  فيبدأ البرنامج على الجهاز الرئيسي دون إنشاء يدويّ؛ وعلى جهاز الشبكة لا يُنشئ شيئًا على الخادم البعيد.
* لا يلمس بيانات القاعدة أبدًا: تنفيذ سكريبتات الهيكل يتمّ عند أوّل فتح للبرنامج (``prepare_database``).

رموز الخروج (يترجمها المثبّت إلى رسائل عربية):
0 تمّ الحفظ والاتصال ناجح · 1 أُنشئت القاعدة ثم نجح الاتصال · 10 الخادم غير متاح · 11 بيانات الدخول خاطئة ·
12 القاعدة غير موجودة (ولم تُنشأ) · 13 فشل آخر · 2 معاملات خاطئة · 3 تعذّر حفظ ملف الاتصال.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import psycopg
from psycopg import sql

from app.config import connection_config as cc
from app.config.db_errors import is_missing_database

OK = 0
OK_CREATED = 1
BAD_USAGE = 2
SAVE_FAILED = 3
UNREACHABLE = 10
AUTH_FAILED = 11
DB_MISSING = 12
OTHER_FAILURE = 13

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}
_TIMEOUT = 8


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="AH-CODE", add_help=False)
    p.add_argument("--setup-connection", action="store_true")
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", default=str(cc.DEFAULT_PORT))
    p.add_argument("--db", default=cc.DEFAULT_DB_NAME)
    p.add_argument("--user", default="postgres")
    p.add_argument("--password-file", default="")
    return p


def _is_local(host: str) -> bool:
    return host.strip().lower() in _LOCAL_HOSTS


def _probe(profile: cc.ConnectionProfile) -> int:
    """يجرّب الاتصال بالقاعدة المطلوبة ويصنّف النتيجة برمز."""
    try:
        psycopg.connect(connect_timeout=_TIMEOUT, **profile.conninfo()).close()
    except psycopg.Error as exc:
        sqlstate = getattr(exc, "sqlstate", None)
        low = str(exc).lower()
        if sqlstate in {"28P01", "28000"} or "authentication failed" in low or "no password supplied" in low:
            return AUTH_FAILED
        if is_missing_database(exc):
            return DB_MISSING
        if sqlstate is None:        # لا استجابة من الخادم (غير متاح / عنوان خاطئ / منفذ مغلق)
            return UNREACHABLE
        return OTHER_FAILURE
    return OK


def _create_database(profile: cc.ConnectionProfile) -> None:
    """ينشئ القاعدة (باسمها كما كُتب، بعلامات تنصيص) عبر القاعدة الصيانة ``postgres``."""
    info = {**profile.conninfo(), "dbname": "postgres", "connect_timeout": _TIMEOUT}
    with psycopg.connect(autocommit=True, **info) as conn:
        name = sql.Identifier(profile.db_name)
        try:
            conn.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(name))
        except psycopg.Error:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(name))     # احتياط: ترميز الخادم الافتراضي


def run_setup(argv: list[str]) -> int:
    args, _unknown = _parser().parse_known_args(argv)
    password = ""
    if args.password_file:
        try:   # utf-8-sig: المثبّت يكتب الملف بعلامة BOM
            password = Path(args.password_file).read_text(encoding="utf-8-sig").rstrip("\r\n")
        except OSError:
            return BAD_USAGE
    try:
        port = int(args.port)
    except ValueError:
        port = 0
    profile = cc.ConnectionProfile(
        server_address=args.host.strip(), server_port=port, db_name=args.db.strip(),
        db_user=args.user.strip(), db_password=password,
    )
    if profile.validate():
        return BAD_USAGE
    try:
        cc.save(profile)
    except OSError:
        return SAVE_FAILED

    code = _probe(profile)
    if code == DB_MISSING and _is_local(profile.server_address):
        try:
            _create_database(profile)
        except Exception:  # noqa: BLE001 — يبقى الرمز «القاعدة غير موجودة»
            return DB_MISSING
        code = _probe(profile)
        return OK_CREATED if code == OK else code
    return code
