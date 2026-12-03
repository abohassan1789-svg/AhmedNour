"""مسارات البرنامج (تعمل في وضع التطوير وفي ملف exe المجمَّع)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from app import APP_DIRNAME


def app_root() -> Path:
    """جذر البرنامج: مجلّد ملف exe إن كان مجمَّعًا، وإلا فمجلّد المشروع."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resource_root() -> Path:
    """موضع الملفات المرفقة (الصور…) — داخل _MEIPASS إن كان البرنامج مجمَّعًا."""
    bundle = getattr(sys, "_MEIPASS", None)
    return Path(bundle) if bundle else app_root()


def user_data_dir() -> Path:
    """%LOCALAPPDATA%\\AHN_Contracting (للسجلّات) — وإلا فمجلّد بجوار البرنامج."""
    local = os.getenv("LOCALAPPDATA")
    return Path(local) / APP_DIRNAME if local else app_root() / "data"


def logs_dir() -> Path:
    return user_data_dir() / "logs"


# المرفقات داخل قاعدة البيانات (المرحلة 8-ب — القرار 11): لا مجلّد مرفقات على الجهاز.
