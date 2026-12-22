"""اختبارات طلب المستخدم (2026-12-05) في المشتريات وعقود المقاولين وحساب العمّال:

1. **نافذة الأصناف (F2):** لكلّ صنف محدَّد مشروعه (قائمة فيها بحث) وعميله (تلقائي) ووحدته (من وحدات المشروع)،
   وقيمتها الأولى مشروع الرأس ووحدته؛ والنافذة أكبر.
2. **الإدخال المباشر في جدول البنود:** الصنف والكمية والسعر والمشروع والوحدة تُكتب في الجدول نفسه، والسطر الأخير ✚
   لبند جديد، و Enter للخانة التالية القابلة للتعديل، و Delete لحذف البند.

البيانات من اختبارات الشاشتين (``SEED``): المشروع 77 «42 - اعمال خاصة بومسند» (العميل 15، الوحدتان 10 و12)،
والمشروع 40 «5 - عمارة لولوه» (العميل 16، الوحدة 30)، والمشروع 76 (العميل 17)."""

from __future__ import annotations

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QLineEdit

from app.services.purchase_invoice_service import QUANTITY_POSITIVE
from app.ui.common.search_combo import MISSING, SEARCH_ROLE, SearchCombo
from app.ui.screens.purchase_invoice_screen import (
    CUSTOMER_COL,
    ITEM_COL,
    ITEM_PICK_REQUIRED,
    PRICE_COL,
    PROJECT_COL,
    QTY_COL,
    UNIT_COL,
)
from tests.test_purchase_invoice_screen import column, db_lines, env, make_screen  # noqa: F401 - fixture

def commit(screen, row, col, set_value):
    """يفتح محرّر الخانة كما يفعل الجدول، ويضع القيمة، ويُسلّمها (``LineDelegate``)."""
    table = screen.lines_table
    index = table.model().index(row, col)
    delegate = screen.lines_delegate
    editor = delegate.createEditor(table.viewport(), None, index)
    delegate.setEditorData(editor, index)
    set_value(editor)
    delegate.setModelData(editor, table.model(), index)
    editor.deleteLater()


def pick(text):
    def set_value(editor):
        if isinstance(editor, SearchCombo):
            editor.setEditText(text)
        else:
            editor.setText(text)
    return set_value


# ---- القائمة المنسدلة فيها بحث ---------------------------------------------------
def test_search_combo(qapp):
    combo = SearchCombo()
    combo.set_items([(77, "42 - اعمال خاصة بومسند", "مشاريع عبدالله مسند"), (40, "5 - عمارة لولوه", "مشاريع بوناصر")])
    assert combo.isEditable() and combo.completer().filterMode() == Qt.MatchContains
    assert combo.itemData(1, SEARCH_ROLE) == "5 - عمارة لولوه مشاريع بوناصر"          # يُبحث باسم العميل أيضًا
    combo.set_value(40)
    assert combo.value() == 40 and combo.currentText() == "5 - عمارة لولوه"
    combo.setEditText("عمارة")                                                     # نصّ ناقص لا يطابق خيارًا
    assert combo.value() is MISSING
    combo.setEditText("42 - اعمال خاصة بومسند")
    assert combo.value() == 77
    combo.set_items([(77, "42 - اعمال خاصة بومسند", ""), (76, "41 - مصاريف الشركة", "")])
    assert combo.value() == 77                                                     # يبقى الاختيار بعد تحديث القائمة
    completer = combo.completer()
    combo.set_items([(40, "5 - عمارة لولوه", "مشاريع بوناصر")])
    completer.setCompletionPrefix("بوناصر")
    assert completer.completionCount() == 1 and completer.currentCompletion() == "5 - عمارة لولوه"


# ---- نافذة الأصناف: لكلّ صنف مشروعه ------------------------------------------------
def select_rows(dialog, names):
    model = dialog.table.selectionModel()
    model.clearSelection()
    for r in range(dialog.table.rowCount()):
        if dialog.table.item(r, 2).text() in names:
            model.select(dialog.table.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)


def row_of(dialog, name):
    return next(r for r in range(dialog.table.rowCount()) if dialog.table.item(r, 2).text() == name)


def test_items_dialog_project_per_item(env, monkeypatch, qapp):
    from app.ui.dialogs import items_pick_dialog

    screen = make_screen(env)
    screen.new_record()
    screen._select(screen.supplier, 31)
    screen._select(screen.project, 77)                                     # مشروع الرأس ووحدته = القيمة الأولى
    screen._select(screen.unit, 12)
    seen = {}

    def fake_exec(dialog):
        assert dialog.width() >= 1180 and dialog.height() >= 680             # أكبر من قبل (حسب الشاشة)
        titles = [t for _k, t in dialog.table.columns]
        assert titles[-3:] == ["المشروع", "العميل (تلقائي)", "الوحدة"]
        pc, cc, uc = dialog.project_col, dialog.customer_col, dialog.unit_col
        assert all(dialog.table.cellWidget(r, pc) is None for r in range(dialog.table.rowCount()))
        select_rows(dialog, {"رمل حكومة", "رمل بلاستر", "اجرة تريلا"})
        r_gov, r_pla, r_trl = (row_of(dialog, n) for n in ("رمل حكومة", "رمل بلاستر", "اجرة تريلا"))
        r_hrd = row_of(dialog, "طابوق هردى")
        assert dialog.table.cellWidget(r_hrd, pc) is None and dialog.table.item(r_hrd, cc).text() == "—"
        project = dialog.table.cellWidget(r_gov, pc)
        unit = dialog.table.cellWidget(r_gov, uc)
        assert project.value() == 77 and unit.value() == 12                  # مشروع الرأس ووحدته
        assert dialog.table.item(r_gov, cc).text() == "مشاريع عبدالله مسند"
        # «رمل بلاستر» على مشروع آخر ← العميل تلقائي والوحدة من وحدات المشروع الجديد وتُمسح
        project = dialog.table.cellWidget(r_pla, pc)
        project.set_value(40)
        unit = dialog.table.cellWidget(r_pla, uc)
        assert dialog.table.item(r_pla, cc).text() == "مشاريع بوناصر"
        assert [unit.itemText(i) for i in range(unit.count())] == ["— بلا وحدة —", "الدور الأرضي"]
        assert unit.value() == 0
        unit.set_value(30)
        # «اجرة تريلا» بلا مشروع
        dialog.table.cellWidget(r_trl, pc).set_value(0)
        assert dialog.table.item(r_trl, cc).text() == ""
        # إلغاء التحديد يُخفي القوائم ويحفظ الاختيار
        select_rows(dialog, {"رمل حكومة", "اجرة تريلا"})
        assert dialog.table.cellWidget(r_pla, pc) is None and dialog.choice(8) == {"project_id": 40, "unit_id": 30}
        select_rows(dialog, {"رمل حكومة", "رمل بلاستر", "اجرة تريلا"})
        assert dialog.table.cellWidget(r_pla, pc).value() == 40 and dialog.table.cellWidget(r_pla, uc).value() == 30
        dialog.search.setText("رمل")                                         # البحث يعيد رسم الصفوف
        assert all(dialog.table.cellWidget(r, pc) is None or dialog.table.selectionModel().isRowSelected(r)
                   for r in range(dialog.table.rowCount()))
        dialog.search.setText("")
        select_rows(dialog, {"رمل حكومة", "رمل بلاستر", "اجرة تريلا"})
        # الوقوف على قائمة المشروع في صفّ لا يلغي تحديد الصفوف الأخرى
        dialog.show()
        dialog.table.cellWidget(r_gov, pc).lineEdit().setFocus()
        qapp.processEvents()
        assert dialog.selected_count() == 3 and dialog.choose_button.text() == "➕ إضافة المحدَّد (3)"
        seen["ok"] = True
        dialog._choose()
        return 1

    monkeypatch.setattr(items_pick_dialog.ItemsPickDialog, "exec", fake_exec)
    screen.items_shortcut.activated.emit()                                  # F2
    assert seen["ok"]
    lines = {l["item_name"]: l for l in screen.lines}
    assert (lines["رمل حكومة"]["project_id"], lines["رمل حكومة"]["customer_id"], lines["رمل حكومة"]["unit_id"]) == \
        (77, 15, 12)
    assert (lines["رمل بلاستر"]["project_id"], lines["رمل بلاستر"]["customer_id"], lines["رمل بلاستر"]["unit_id"]) == \
        (40, 16, 30)
    assert (lines["اجرة تريلا"]["project_id"], lines["اجرة تريلا"]["customer_id"], lines["اجرة تريلا"]["unit_id"]) == \
        (0, 0, 0)
    assert sorted(column(screen, CUSTOMER_COL)) == sorted(["مشاريع عبدالله مسند", "مشاريع بوناصر", ""])
    assert screen.footer_warning.isHidden()                                 # الوحدات من مشاريعها
    screen.save()
    assert screen.mode == "view" and "saved" in env["shown"]
    rows = {(l["item_id"], l["project_id"], l["customer_id"], l["unit_id"]) for l in db_lines(env, screen.current_id)}
    assert rows == {(9, 77, 15, 12), (8, 40, 16, 30), (19, 0, 0, 0)}


# ---- الإدخال المباشر في جدول البنود -------------------------------------------------
def test_inline_entry_in_lines_table(env):
    screen = make_screen(env)
    table = screen.lines_table
    assert table.rowCount() == 1 and not table.item(0, QTY_COL).flags() & Qt.ItemIsEditable   # العرض: قراءة فقط
    screen.new_record()
    screen._select(screen.supplier, 31)
    screen._select(screen.project, 77)
    screen._select(screen.unit, 10)
    assert table.editTriggers() & QAbstractItemView.CurrentChanged                  # تُكتب الخانة بمجرّد الوقوف عليها
    assert table.rowCount() == 1 and table.item(0, 0).text() == "✚" and table.rows[0]["_new"]
    editable = [c for c in range(table.columnCount()) if table.item(0, c).flags() & Qt.ItemIsEditable]
    assert editable == [ITEM_COL]                                                   # السطر ✚: الصنف فقط
    # الصنف في السطر ✚ ← بند جديد بمشروع الرأس ووحدته وآخر سعر، وسطر ✚ جديد تحته
    commit(screen, 0, ITEM_COL, pick("رمل حكومة"))
    assert len(screen.lines) == 1 and table.rowCount() == 2 and table.rows[1]["_new"]
    line = screen.lines[0]
    assert (line["item_id"], line["quantity"], line["price"]) == (9, 1, 1000)
    assert (line["project_id"], line["customer_id"], line["unit_id"]) == (77, 15, 10)
    assert column(screen, UNIT_COL) == ["بيت الغدنانة"] and screen.footer_total.text() == "1,000.00"
    editable = [c for c in range(table.columnCount()) if table.item(0, c).flags() & Qt.ItemIsEditable]
    assert editable == [ITEM_COL, QTY_COL, PRICE_COL, PROJECT_COL, UNIT_COL]
    # الكمية والسعر
    commit(screen, 0, QTY_COL, pick("50.5"))
    assert column(screen, 2) == ["50.5"] and screen.total_card.value.text() == "50,500.00"
    commit(screen, 0, QTY_COL, pick("3"))
    commit(screen, 0, PRICE_COL, pick("950"))
    assert column(screen, 4) == ["2,850.00"] and screen.total_card.value.text() == "2,850.00"
    commit(screen, 0, QTY_COL, pick("0"))
    assert QUANTITY_POSITIVE in env["shown"] and screen.lines[0]["quantity"] == 3 and column(screen, 2) == ["3"]
    # المشروع ← العميل تلقائي والوحدة تُمسح؛ والوحدة من وحدات مشروع البند فقط
    commit(screen, 0, PROJECT_COL, pick("5 - عمارة لولوه"))
    assert column(screen, PROJECT_COL) == ["5 - عمارة لولوه"] and column(screen, CUSTOMER_COL) == ["مشاريع بوناصر"]
    assert column(screen, UNIT_COL) == ["—"] and screen.lines[0]["unit_id"] == 0
    index = table.model().index(0, UNIT_COL)
    unit_editor = screen.lines_delegate.createEditor(table.viewport(), None, index)
    assert [unit_editor.itemText(i) for i in range(unit_editor.count())] == ["— بلا وحدة —", "الدور الأرضي"]
    commit(screen, 0, UNIT_COL, pick("الدور الأرضي"))
    assert (screen.lines[0]["unit_id"], screen.lines[0]["unit_project_id"]) == (30, 40)
    commit(screen, 0, PROJECT_COL, pick("عمارة"))                                   # نصّ لا يطابق ← لا تغيير
    assert screen.lines[0]["project_id"] == 40 and screen.lines[0]["unit_id"] == 30
    commit(screen, 0, PROJECT_COL, pick("5 - عمارة لولوه"))                         # المشروع نفسه ← الوحدة باقية
    assert screen.lines[0]["unit_id"] == 30
    # تغيير الصنف ← آخر سعر للصنف الجديد؛ وصنف ليس في القائمة ← تنبيه
    commit(screen, 0, ITEM_COL, pick("رمل بلاستر"))
    assert (screen.lines[0]["item_id"], screen.lines[0]["price"]) == (8, 500)
    commit(screen, 0, ITEM_COL, pick("رمل"))
    assert ITEM_PICK_REQUIRED in env["shown"] and screen.lines[0]["item_id"] == 8
    commit(screen, 1, ITEM_COL, pick(""))                                           # ✚ فارغ ← لا شيء
    assert len(screen.lines) == 1
    commit(screen, 1, ITEM_COL, pick("طابوق هردى"))                                 # لم يُشترَ ← السعر 0
    assert len(screen.lines) == 2 and screen.lines[1]["price"] == 0 and screen.lines[1]["project_id"] == 77
    # Delete على البند ← حذفه (بسؤال)
    table.select_index(1)
    QTest.keyClick(table, Qt.Key_Delete)
    assert len(screen.lines) == 1 and table.rowCount() == 2
    screen.save()
    assert screen.mode == "view" and table.rowCount() == 1                          # السطر ✚ في الإدخال فقط
    assert [(l["item_id"], l["quantity"], l["price"], l["project_id"], l["customer_id"], l["unit_id"])
            for l in db_lines(env, screen.current_id)] == [(8, 3, 500, 40, 16, 30)]


def test_enter_moves_to_next_editable_cell(env):
    screen = make_screen(env)
    screen.go_next()                                                                # الفاتورة 74 (3 بنود)
    screen.edit_record()
    table = screen.lines_table
    assert table.rowCount() == 4
    table.setCurrentCell(0, QTY_COL)
    nxt = table.moveCursor(QAbstractItemView.MoveNext, Qt.NoModifier)
    assert (nxt.row(), nxt.column()) == (0, PRICE_COL)
    table.setCurrentCell(0, PRICE_COL)
    nxt = table.moveCursor(QAbstractItemView.MoveNext, Qt.NoModifier)
    assert (nxt.row(), nxt.column()) == (0, PROJECT_COL)                            # يتخطّى الإجمالي
    table.setCurrentCell(0, PROJECT_COL)
    nxt = table.moveCursor(QAbstractItemView.MoveNext, Qt.NoModifier)
    assert (nxt.row(), nxt.column()) == (0, UNIT_COL)                               # يتخطّى العميل
    table.setCurrentCell(0, UNIT_COL)
    nxt = table.moveCursor(QAbstractItemView.MoveNext, Qt.NoModifier)
    assert (nxt.row(), nxt.column()) == (1, ITEM_COL)                               # السطر التالي
    table.setCurrentCell(0, PRICE_COL)
    prev = table.moveCursor(QAbstractItemView.MovePrevious, Qt.NoModifier)
    assert (prev.row(), prev.column()) == (0, QTY_COL)
    # Enter داخل الخانة يحفظها وينتقل إلى التالية
    screen.show()
    table.setFocus()
    table.setCurrentCell(0, QTY_COL)                                                # يفتح المحرّر (CurrentChanged)
    editor = table.findChild(QLineEdit)
    assert editor is not None and table.state() == QAbstractItemView.EditingState
    editor.setText("7")
    QTest.keyClick(editor, Qt.Key_Return)
    assert screen.lines[0]["quantity"] == 7 and column(screen, 2)[0] == "7"
    assert table.currentColumn() == PRICE_COL
    screen.cancel()
    screen.close()


def test_redraw_with_open_editor_is_not_an_edit(env):
    """إعادة رسم الجدول (إلغاء، حذف بند…) والمحرّر مفتوح لا تُعدّ تعديلًا — كانت تكرّر «يجب ادخال الكميه» بلا نهاية."""
    screen = make_screen(env)
    screen.go_next()
    screen.edit_record()
    screen.show()
    table = screen.lines_table
    table.setFocus()
    table.setCurrentCell(0, QTY_COL)
    editor = table.findChild(QLineEdit)
    assert editor is not None
    editor.setText("")                                                              # كمية فارغة في المحرّر
    before = [dict(l) for l in screen.lines]
    screen._render_lines()
    assert screen.lines == before and not env["shown"] and not table.signalsBlocked()
    table.setCurrentCell(1, QTY_COL)
    table.findChild(QLineEdit).setText("")
    screen.cancel()
    assert screen.mode == "view" and not env["shown"] and not table.signalsBlocked()
    screen.close()
