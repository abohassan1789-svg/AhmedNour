"""نافذة البحث عن الأصناف بتحديد متعدّد **ولكلّ صنف مشروعه** (طلب المستخدم 2026-12-05).

ترث ``LookupDialog`` (البحث، و Ctrl / Shift، و«إضافة المحدَّد (N)») وتضيف ثلاثة أعمدة:

* **المشروع** — قائمة منسدلة فيها بحث (برقم المشروع أو اسمه أو اسم العميل)، وقيمتها الأولى مشروع الرأس.
* **العميل (تلقائي)** — عميل المشروع المختار (كـ ``Cuspr`` في الأكسس)، لا يُكتب باليد.
* **الوحدة** — من وحدات المشروع المختار فقط؛ وتُمسح إذا تغيّر المشروع.

القوائم تظهر في الصفوف **المحدَّدة** فقط، والصفّ غير المحدَّد يُكتب فيه «—». ويُحفظ اختيار كلّ صنف (``choices``)
وإن أُلغي تحديده ثم حُدِّد ثانيةً.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QApplication, QHeaderView, QWidget

from app.ui.common.data_table import Column, DataTable, Formatter, default_format
from app.ui.common.search_combo import MISSING, SearchCombo
from app.ui.dialogs.lookup_dialog import LookupDialog

PICK_COLUMNS: list[Column] = [("_pick_project", "المشروع"), ("_pick_customer", "العميل (تلقائي)"),
                              ("_pick_unit", "الوحدة")]
PICK_KEYS = {k for k, _t in PICK_COLUMNS}
NO_PROJECT = "— بلا مشروع —"
NO_UNIT = "— بلا وحدة —"
DIALOG_SIZE = (1320, 740)                               # أكبر من نوافذ البحث الأخرى
OLD_SIZE = (1180, 680)
COMBO_QSS = ("QComboBox { border:1px solid #9CC9AC; border-radius:6px; background:#FFFFFF; padding:1px 6px; "
             "font-weight:700; } QComboBox:focus { border:2px solid #137A38; }")


def fit_size(width: int, height: int) -> tuple[int, int]:
    """الحجم المطلوب، أو أقلّ منه بما تسمح به الشاشة (شاشة 1366 × 768) — ولا يقلّ عن حجم نوافذ البحث الأخرى."""
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return width, height
    area = screen.availableGeometry()
    return min(width, max(area.width() - 20, OLD_SIZE[0])), min(height, max(area.height() - 40, OLD_SIZE[1]))


class PickTable(DataTable):
    """الوقوف على قائمة داخل صفّ لا يلغي تحديد الصفوف الأخرى (Qt يجعل صفّ القائمة هو الحالي فيمسح التحديد)."""

    def selectionCommand(self, index, event=None):  # noqa: ANN001, ANN201, N802 - اسم Qt
        focus = QApplication.focusWidget()
        if event is None and focus is not None and self.viewport().isAncestorOf(focus):
            return QItemSelectionModel.NoUpdate
        return super().selectionCommand(index, event)


class ItemsPickDialog(LookupDialog):
    def __init__(self, title: str, columns: Sequence[Column], rows: Sequence[dict], formatter: Formatter | None,
                 parent: QWidget | None, *, projects: Sequence[dict], units: Sequence[dict],
                 project_text: Callable[[dict], str], default_project: Any = 0, default_unit: Any = 0,
                 choose_text: str = "➕ إضافة المحدَّد ({n})") -> None:
        self.projects = {p["id"]: p for p in projects}
        self.units = list(units)
        self.project_text = project_text
        self.default_project = default_project if default_project in self.projects else 0
        self.default_unit = default_unit if (default_unit and self._unit_of(self.default_project, default_unit)) else 0
        self.choices: dict[Any, dict[str, Any]] = {}
        self.base_count = len(columns)
        base = formatter or default_format

        def fmt(key: str, value: Any, row: dict) -> str:
            return "—" if key in PICK_KEYS else base(key, value, row)

        super().__init__(title, list(columns) + PICK_COLUMNS, rows, fmt, parent, multi=True, choose_text=choose_text,
                         table_class=PickTable)
        self.resize(*fit_size(*DIALOG_SIZE))
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.itemSelectionChanged.connect(self._sync)
        self._sync()

    # ---- أعمدة الاختيار ------------------------------------------------------------
    @property
    def project_col(self) -> int:
        return self.base_count

    @property
    def customer_col(self) -> int:
        return self.base_count + 1

    @property
    def unit_col(self) -> int:
        return self.base_count + 2

    def _unit_of(self, project_id: Any, unit_id: Any) -> dict | None:
        return next((u for u in self.units if u["id"] == unit_id and u["project_id"] == project_id), None)

    def choice(self, row_id: Any) -> dict[str, Any]:
        """مشروع الصنف ووحدته (الافتراضي: مشروع الرأس ووحدته)."""
        return self.choices.setdefault(row_id, {"project_id": self.default_project, "unit_id": self.default_unit})

    def _filter(self) -> None:
        for row in range(self.table.rowCount()):        # القوائم مربوطة بصنفها، والصفوف تتغيّر مع البحث
            self._drop_widgets(row)
        super()._filter()
        self._size_columns()
        self._sync()

    def _size_columns(self) -> None:
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        for col in range(self.table.columnCount()):
            header.setSectionResizeMode(col, QHeaderView.Interactive)
        widths = {self.project_col: 250, self.customer_col: 170, self.unit_col: 160}
        for col, width in widths.items():
            self.table.setColumnWidth(col, width)
        name_col = next((c for c, (k, _t) in enumerate(self.table.columns) if k == "item_name"), None)
        if name_col is not None:
            header.setSectionResizeMode(name_col, QHeaderView.Stretch)

    def _row_id(self, row: int) -> Any:
        item = self.table.item(row, 0)
        return item.data(Qt.UserRole) if item is not None else None

    def _sync(self) -> None:
        """قوائم المشروع والوحدة في الصفوف المحدَّدة، و«—» في غيرها."""
        if not hasattr(self, "choices"):
            return
        selected = {i.row() for i in self.table.selectionModel().selectedRows()}
        for row in range(self.table.rowCount()):
            has_widgets = self.table.cellWidget(row, self.project_col) is not None
            if row in selected and not has_widgets:
                self._add_widgets(row)
            elif row not in selected and has_widgets:
                self._drop_widgets(row)
                self._set_customer(row, None)

    def _drop_widgets(self, row: int) -> None:
        for col in (self.project_col, self.unit_col):
            widget = self.table.cellWidget(row, col)
            if widget is not None:
                widget.hide()                           # يُحذف لاحقًا (deleteLater) فلا يبقى ظاهرًا حتى ذلك
                self.table.removeCellWidget(row, col)
            item = self.table.item(row, col)
            if item is not None:
                item.setText("—")

    def _add_widgets(self, row: int) -> None:
        row_id = self._row_id(row)
        choice = self.choice(row_id)
        project = SearchCombo(placeholder="🔍 ابحث برقم المشروع أو اسمه أو العميل…")
        project.setStyleSheet(COMBO_QSS)
        project.set_items([(0, NO_PROJECT, "")] + [
            (p["id"], self.project_text(p), p.get("customer_name") or "") for p in self.projects.values()])
        project.set_value(choice["project_id"])
        unit = SearchCombo(placeholder="🔍 ابحث في الوحدات…")
        unit.setStyleSheet(COMBO_QSS)
        self._fill_units(unit, choice["project_id"], choice["unit_id"])
        project.currentIndexChanged.connect(lambda _i, r=row_id, p=project, u=unit: self._project_changed(r, p, u))
        unit.currentIndexChanged.connect(lambda _i, r=row_id, u=unit: self._unit_changed(r, u))
        for item in (self.table.item(row, self.project_col), self.table.item(row, self.unit_col)):
            if item is not None:
                item.setText("")
        self.table.setCellWidget(row, self.project_col, project)
        self.table.setCellWidget(row, self.unit_col, unit)
        self._set_customer(row, choice["project_id"])

    def _fill_units(self, combo: SearchCombo, project_id: Any, unit_id: Any) -> None:
        units = [u for u in self.units if project_id and u["project_id"] == project_id]
        combo.blockSignals(True)
        combo.set_items([(0, NO_UNIT, "")] + [(u["id"], u["unit_name"] or f"وحدة رقم {u['id']}", "")
                                                for u in units])
        combo.set_value(unit_id if any(u["id"] == unit_id for u in units) else 0)
        combo.blockSignals(False)

    def _row_of(self, row_id: Any) -> int:
        return next((r for r in range(self.table.rowCount()) if self._row_id(r) == row_id), -1)

    def _project_changed(self, row_id: Any, project: SearchCombo, unit: SearchCombo) -> None:
        value = project.value()
        if value is MISSING:
            return
        choice = self.choice(row_id)
        if value == choice["project_id"]:
            return
        choice.update(project_id=value or 0, unit_id=0)                  # الوحدة تتبع المشروع فتُمسح
        self._fill_units(unit, choice["project_id"], 0)
        self._set_customer(self._row_of(row_id), choice["project_id"])

    def _unit_changed(self, row_id: Any, unit: SearchCombo) -> None:
        value = unit.value()
        if value is not MISSING:
            self.choice(row_id)["unit_id"] = value or 0

    def _set_customer(self, row: int, project_id: Any) -> None:
        item = self.table.item(row, self.customer_col) if row >= 0 else None
        if item is None:
            return
        project = self.projects.get(project_id) if project_id else None
        item.setText((project.get("customer_name") or "") if project else ("" if project_id == 0 else "—"))
        item.setForeground(QColor("#0E7490"))


__all__ = ["DIALOG_SIZE", "ItemsPickDialog", "NO_PROJECT", "NO_UNIT", "PICK_COLUMNS"]
