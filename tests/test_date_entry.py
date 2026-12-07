"""خانة التاريخ في البرنامج كلّه (طلب المستخدم 2026-12-07):

* **الكتابة اليدوية** مع الاختيار من التقويم: ``7/12/2026`` · ``07-12-26`` · ``07122026`` · ``7/12`` · الأرقام العربية؛
  والاعتماد بـEnter أو Tab أو مغادرة الخانة أو قراءة القيمة؛ وEsc تلغي؛ والنصّ الخطأ يُعيد التاريخ السابق.
* **التاريخ الافتراضي = اليوم في السجلّ الجديد فقط**؛ وفي التقارير وكشوف الحساب يبقى فارغًا (قرار المستخدم 2026-12-07).
"""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest

from app.ui.screens.projects_screen import NullableDateEdit, parse_typed_date

TODAY = dt.date(2026, 12, 7)


@pytest.mark.parametrize("text, expected", [
    ("7/12/2026", dt.date(2026, 12, 7)),
    ("07/12/2026", dt.date(2026, 12, 7)),
    ("1-3-2025", dt.date(2025, 3, 1)),
    ("1.3.25", dt.date(2025, 3, 1)),                          # سنة من رقمين ← 2025
    ("15032024", dt.date(2024, 3, 15)),
    ("150324", dt.date(2024, 3, 15)),
    ("1503", dt.date(2026, 3, 15)),                           # بلا سنة ← السنة الحالية
    ("5/6", dt.date(2026, 6, 5)),
    ("9", dt.date(2026, 12, 9)),                              # اليوم وحده ← الشهر والسنة الحاليّان
    ("٧/١٢/٢٠٢٦", dt.date(2026, 12, 7)),                       # أرقام عربية
    (" 7/12/2026 ", dt.date(2026, 12, 7)),
])
def test_parse_typed_date(text, expected):
    assert parse_typed_date(text, TODAY) == expected


@pytest.mark.parametrize("text", ["", "31/2/2026", "99/99/2026", "7/13/2026", "abc", "1/2/3/4", "123", "1/1/1800"])
def test_parse_rejects_invalid(text):
    assert parse_typed_date(text, TODAY) is None


def _typed(edit, keys: str) -> None:
    edit.setFocus()
    edit.lineEdit().selectAll()
    for ch in keys:                                       # أحداث مباشرة (تقبل الأرقام العربية أيضًا)
        edit.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_unknown, Qt.NoModifier, ch))


def test_default_is_empty_unless_today_requested(qapp):
    assert NullableDateEdit().value() is None
    assert NullableDateEdit(today=True).value() == dt.date.today()


def test_typing_into_empty_and_filled_fields(qapp):
    edit = NullableDateEdit()
    _typed(edit, "7/12/2026")
    assert edit.lineEdit().text() == "7/12/2026"                      # يظهر كما كُتب حتى الاعتماد
    assert edit.is_typing()
    assert edit.value() == dt.date(2026, 12, 7) and not edit.is_typing()   # قراءة القيمة تعتمده
    assert edit.text() == "07/12/2026"
    _typed(edit, "15032024")
    QTest.keyClick(edit, Qt.Key_Return)
    assert edit.date().toPython() == dt.date(2024, 3, 15)
    _typed(edit, "٢/١/٢٠٢٥")
    assert edit.value() == dt.date(2025, 1, 2)


def test_typing_emits_date_changed_once_committed(qapp):
    edit = NullableDateEdit(today=True)
    seen = []
    edit.dateChanged.connect(lambda d: seen.append(d.toPython()))
    _typed(edit, "1/1/2026")
    assert seen == []                                                  # لا تفسير أثناء الكتابة
    edit.commit_typed()
    assert seen == [dt.date(2026, 1, 1)]


def test_invalid_text_restores_previous_date(qapp):
    edit = NullableDateEdit()
    edit.set_value(dt.date(2026, 5, 1))
    _typed(edit, "31/2/2026")
    assert edit.commit_typed() is False
    assert edit.value() == dt.date(2026, 5, 1) and edit.text() == "01/05/2026"
    empty = NullableDateEdit()
    _typed(empty, "99")
    assert empty.value() is None


def test_backspace_and_escape_while_typing(qapp):
    edit = NullableDateEdit()
    edit.set_value(dt.date(2026, 5, 1))
    _typed(edit, "7/12/20269")
    edit.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Backspace, Qt.NoModifier, ""))
    assert edit.lineEdit().text() == "7/12/2026"
    assert edit.value() == dt.date(2026, 12, 7)
    _typed(edit, "1/1/2020")
    edit.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier, ""))
    assert edit.value() == dt.date(2026, 12, 7) and edit.text() == "07/12/2026"


def test_delete_still_empties_the_field(qapp):
    edit = NullableDateEdit(today=True)
    edit.lineEdit().selectAll()
    edit.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Delete, Qt.NoModifier, ""))
    assert edit.value() is None


def test_read_only_field_ignores_typing(qapp):
    edit = NullableDateEdit()
    edit.setReadOnly(True)
    _typed(edit, "1/1/2020")
    assert edit.value() is None and not edit.is_typing()


def test_set_value_cancels_pending_typing(qapp):
    edit = NullableDateEdit()
    _typed(edit, "1/1/2020")
    edit.set_value(dt.date(2026, 2, 2))
    assert edit.value() == dt.date(2026, 2, 2)
    edit.set_today()
    assert edit.value() == dt.date.today()
