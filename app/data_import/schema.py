"""السكريبتات المعلّقة (``app/database/migrations_pending``).

السكريبت 0003 يبقى في مجلّد «المعلّقة» إلى أن يوافق المستخدم على الكتابة في AHNDB، لأنّ البرنامج ينفّذ عند فتحه
كلّ ما في مجلّد ``migrations``. وفي الاختبارات وعلى الخادم المؤقّت تُجمع السكريبتات المنفَّذة والمعلّقة في مجلّد
مؤقّت واحد وتُنفَّذ منه.

بعد موافقة المستخدم: يُنقل الملف كما هو (دون أيّ تعديل) إلى ``migrations``، فيُنفَّذ عند فتح البرنامج أو بأداة النقل.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from app.database.migrator import migrations_dir


def pending_dir() -> Path:
    return migrations_dir().parent / "migrations_pending"


def pending_files() -> list[Path]:
    folder = pending_dir()
    return sorted(folder.glob("*.sql")) if folder.is_dir() else []


def combined_folder(target: Path) -> Path:
    """ينسخ السكريبتات المنفَّذة والمعلّقة إلى ``target`` ويُعيده (للخادم المؤقّت والاختبارات فقط)."""
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(migrations_dir().glob("*.sql")) + pending_files():
        shutil.copyfile(path, target / path.name)
    return target
