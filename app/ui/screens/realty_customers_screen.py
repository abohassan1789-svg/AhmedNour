"""عملاء العقارات — بيانات مستقلة، بلا حسابات أو عقود."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout

from app.security.session import SESSION
from app.services.errors import BusinessError
from app.services.realty_customer_service import DUPLICATE, RealtyCustomerService
from app.ui.common import messages, report_print as rp
from app.ui.common.base_screen import RIGHT, align_form_right
from app.ui.common.data_table import DataTable
from app.ui.common.navigable_screen import NavigableScreen
from app.ui.common.theme import GREEN, RED


class RealtyCustomersScreen(NavigableScreen):
    MODULE = "realty"
    TARGET = "realty_customers"
    TITLE = "عملاء العقارات"
    ICON = "👥"
    FORM_TITLE = "بيانات العميل"
    LIST_TITLE = "قائمة عملاء العقارات"
    SEARCH_PLACEHOLDER = "ابحث بكود العميل أو اسمه…"
    LOOKUP_HINT = "البحث عن عميل عقارات (F1)"
    COLUMNS = [("id", "كود العميل"), ("customer_name", "اسم العميل")]
    EXIT_LAST = True

    def __init__(self, service=None, parent=None):
        self.service = service or RealtyCustomerService()
        self._names = {}
        super().__init__(parent)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        root.addWidget(self._build_header())
        root.addWidget(self._build_toolbar())
        form = QGroupBox(self.FORM_TITLE)
        self.build_form(form)
        align_form_right(form)
        root.addWidget(form)
        self.list_box = QGroupBox(self.LIST_TITLE)
        box = QVBoxLayout(self.list_box)
        box.setContentsMargins(16, 10, 16, 10)
        box.setSpacing(10)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("بحث"))
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.SEARCH_PLACEHOLDER)
        self.search.textChanged.connect(self.refresh_list)
        bar.addWidget(self.search, 1)
        bar.addStretch(1)
        self.count_label = QLabel()
        self.count_label.setStyleSheet(f"color:{GREEN};")
        bar.addWidget(self.count_label)
        box.addLayout(bar)
        self.table = DataTable(self.COLUMNS)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.setStyleSheet("QTableWidget::item {padding:0 14px;} "
                                 "QTableWidget::item:selected {background:#dcf5e7;color:#126535;}")
        self.table.itemSelectionChanged.connect(self._on_selection)
        box.addWidget(self.table, 1)
        root.addWidget(self.list_box, 1)

    def build_form(self, box):
        grid = QGridLayout(box)
        grid.setContentsMargins(16, 12, 16, 10)
        grid.setHorizontalSpacing(14)
        self.number = QLineEdit()
        self.number.setReadOnly(True)
        self.number.setFocusPolicy(Qt.NoFocus)
        self.customer_name = QLineEdit()
        self.customer_name.setMaxLength(150)
        self.customer_name.textChanged.connect(self._check_name)
        for i, (title, field) in enumerate([("كود العميل", self.number),
                                            (f"اسم العميل <span style='color:{RED}'>*</span>", self.customer_name)]):
            label = QLabel(title)
            label.setMinimumWidth(96)
            label.setAlignment(RIGHT)
            grid.addWidget(label, 0, i * 2)
            grid.addWidget(field, 0, i * 2 + 1)
            grid.setColumnStretch(i * 2 + 1, i + 1)
        self.warning = QLabel(DUPLICATE)
        self.warning.setStyleSheet(f"color:{RED};")
        self.warning.hide()
        grid.addWidget(self.warning, 1, 3)

    def add_toolbar_buttons(self, layout):
        self.print_button = self._button("طباعة", "print", self.print_list)
        layout.addWidget(self.print_button)

    def update_extra_buttons(self):
        idle = self.mode == "view"
        self.lookup_button.setEnabled(idle)
        self.print_button.setEnabled(idle and bool(self.table.rows) and self.can("print"))
        self.number.setPlaceholderText("تلقائي" if self.mode == "new" else "")
        self.warning.hide()
        if not idle:
            self.customer_name.setFocus()
        self._update_navigation()

    def editable_widgets(self):
        return [self.customer_name]

    def _check_name(self, text):
        name = text.strip().casefold()
        self.warning.setVisible(self.mode != "view" and name in self._names
                                and self._names[name] != self.current_id)

    def fetch_rows(self, keyword):
        rows = self.service.rows(keyword)
        if not keyword:
            self._names = {r["customer_name"].strip().casefold(): r["id"] for r in rows}
        return rows

    def refresh_list(self):
        super().refresh_list()
        rows = self.table.rows
        self.count_label.setText(f"عدد العملاء: {len(rows)}")
        self.table.setColumnWidth(0, 260)
        for index in range(len(rows)):
            self.table.item(index, 0).setData(Qt.BackgroundRole, None)
            self.table.item(index, 1).setTextAlignment(RIGHT)
        if self.mode == "view":
            if not rows:
                self.show_empty()
            elif self._position() < 0:
                self._go(0)
            self.update_extra_buttons()

    def fetch_record(self, record_id):
        return self.service.get(record_id)

    def fill_form(self, record):
        self.number.setText(str(record["id"]))
        self.customer_name.setText(record["customer_name"])

    def clear_form(self):
        self.number.clear()
        self.customer_name.clear()

    def collect(self):
        name = self.customer_name.text().strip()
        if not name:
            raise BusinessError("أدخل اسم العميل.")
        if self.service.name_taken(name, self.current_id):
            raise BusinessError(DUPLICATE)
        return {"customer_name": name}

    def save_record(self, payload, record_id):
        code = self.service.save(payload["customer_name"], record_id, self.current_version)
        with QSignalBlocker(self.search):
            self.search.clear()
        return code

    def delete_record(self, record_id):
        self.service.delete(record_id, self.current_version)
        self._names.pop(self.customer_name.text().strip().casefold(), None)

    def cancel(self):
        super().cancel()
        if self.current_id is None and self.table.rows:
            self._go(0)

    def open_lookup(self):
        if self.mode == "view":
            self.search.clear()
            super().open_lookup()

    def print_document(self):
        return rp.ReportDocument(title=self.TITLE, user=SESSION.username or "",
                                 filter_text=self.search.text().strip(),
                                 columns=[rp.PrintColumn("كود العميل"), rp.PrintColumn("اسم العميل", "right")],
                                 rows=[[str(r["id"]), r["customer_name"]] for r in self.table.rows])

    def print_list(self):
        if self.mode == "view" and self.can("print") and self.table.rows:
            try:
                rp.print_dialog(self, self.print_document())
            except Exception as exc:
                messages.show_error(self, "الطباعة", exc)
