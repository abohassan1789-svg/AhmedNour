"""جدول بنود الفواتير بالإدخال المباشر (طلب المستخدم 2026-12-05) — المشتريات وعقود المقاولين وحساب العمّال.

* ``LinesTable``: جدول البيانات نفسه، وفيه **Enter / Tab** ينتقلان إلى الخانة التالية **القابلة للتعديل** (تتخطّى
  «م» والإجمالي والعميل)، وبعد آخر خانة إلى السطر التالي؛ و **Delete** خارج الكتابة يطلب حذف البند.
* ``LineDelegate``: يطلب من الشاشة محرّر كلّ خانة (قائمة فيها بحث للصنف والمشروع والوحدة، وخانة نصّ للكمية
  والسعر)، ويُسلِّم القيمة للشاشة عند الانتهاء فتحسب البند وتحدّث سطره والإجماليات — فلا يُكتب في الجدول مباشرةً.

الشاشة تقدّم: ``line_editor(parent, row, col)`` و``line_editor_load(editor, row, col)``
و``line_editor_commit(editor, row, col)``.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEvent, QModelIndex, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QComboBox,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from app.ui.common.data_table import Column, DataTable, Formatter

EDIT_TRIGGERS = (QAbstractItemView.CurrentChanged | QAbstractItemView.SelectedClicked
                 | QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                 | QAbstractItemView.AnyKeyPressed)


class LinesTable(DataTable):
    delete_requested = Signal()

    def __init__(self, columns: list[Column], id_key: str = "seq", formatter: Formatter | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(columns, id_key=id_key, formatter=formatter, parent=parent)
        self.setTabKeyNavigation(True)

    def _editable(self, row: int, col: int) -> bool:
        item = self.item(row, col)
        return item is not None and bool(item.flags() & Qt.ItemIsEditable)

    def moveCursor(self, action, modifiers):  # noqa: ANN001, ANN201, N802 - اسم Qt
        """التالي / السابق = أقرب خانة قابلة للتعديل (بالترتيب المنطقي للأعمدة)."""
        if action not in (QAbstractItemView.MoveNext, QAbstractItemView.MovePrevious) \
                or self.editTriggers() == QAbstractItemView.NoEditTriggers:
            return super().moveCursor(action, modifiers)
        current = self.currentIndex()
        cols, rows = self.columnCount(), self.rowCount()
        if not current.isValid() or not cols or not rows:
            return super().moveCursor(action, modifiers)
        step = 1 if action == QAbstractItemView.MoveNext else -1
        position = current.row() * cols + current.column()
        for _ in range(rows * cols):
            position += step
            if not 0 <= position < rows * cols:
                break
            row, col = divmod(position, cols)
            if self._editable(row, col):
                return self.model().index(row, col)
        return current

    def keyPressEvent(self, event) -> None:  # noqa: ANN001, N802
        if event.key() == Qt.Key_Delete and self.state() != QAbstractItemView.EditingState \
                and self.editTriggers() != QAbstractItemView.NoEditTriggers:
            self.delete_requested.emit()
            return
        super().keyPressEvent(event)


class LineDelegate(QStyledItemDelegate):
    def __init__(self, screen: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.screen = screen

    def createEditor(self, parent: QWidget, option: QStyleOptionViewItem, index: QModelIndex) -> QWidget:  # noqa: N802
        editor = self.screen.line_editor(parent, index.row(), index.column())
        return editor if editor is not None else super().createEditor(parent, option, index)

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:  # noqa: N802
        if not self.screen.line_editor_load(editor, index.row(), index.column()):
            super().setEditorData(editor, index)

    def setModelData(self, editor: QWidget, model, index: QModelIndex) -> None:  # noqa: ANN001, N802
        self.screen.line_editor_commit(editor, index.row(), index.column())

    def updateEditorGeometry(self, editor: QWidget, option: QStyleOptionViewItem, _index: QModelIndex) -> None:  # noqa: N802
        editor.setGeometry(option.rect.adjusted(1, 1, -1, -1))

    def eventFilter(self, editor, event) -> bool:  # noqa: ANN001, N802
        """Enter في الخانة = حفظها والانتقال إلى الخانة التالية (كـ Tab) — إلا إذا كانت قائمة الاختيار مفتوحة."""
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            completer = editor.completer() if hasattr(editor, "completer") else None
            popup_open = (completer is not None and completer.popup().isVisible()) or (
                isinstance(editor, QComboBox) and editor.view().isVisible())
            if not popup_open:
                self.commitData.emit(editor)
                self.closeEditor.emit(editor, QAbstractItemDelegate.EditNextItem)
                return True
        return super().eventFilter(editor, event)


__all__ = ["EDIT_TRIGGERS", "LineDelegate", "LinesTable"]
