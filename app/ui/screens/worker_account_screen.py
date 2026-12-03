"""شاشة «حساب العمال» — بتصميم عقود مقاولي الباطن المعتمدة وفكرتها نفسها، والاختلاف في البنود والمحتوى فقط
(قرار المستخدم 2026-12-02).

```
  🧮 حساب العمال                                                   المستخدم · التاريخ · الوقت
  حساب عمال — بيانات الحركة وبنودها على المشاريع (مشروع الرأس ووحدته للبنود المضافة فقط)
 [🔍][جديد][حفظ][تعديل][تحديث][حذف][إلغاء][طباعة][تصدير إكسل][خروج] ······ [الأول][السابق] 87 من 288 [التالي][الأخير]
 ─────────────────────────────────────────────────────────────────────────────────────────
  📄 بيانات الحركة (سطران بخمسة أعمدة)
  رقم الحركة (تلقائي) · التاريخ* · اسم العامل* [🔍] · اسم المشروع [🔍] · الوحدة
  نوع الحركة · نوع الدفع* · رقم الشيك · قيمة الدفعة · الحالة
 ┌ الكروت (340) ────────────────────┐ ┌ بنود الحركة ─────────────────────────────────────────┐
 │ إجمالي الحركة                     │ │ م │ البيان │ الكمية │ السعر │ الإجمالي │ المشروع │ العميل │ الوحدة │
 │ مشاريع الحركة │ المدفوع (نقدى)     │ │                                                       │
 │ رصيد العامل                       │ │                                                       │
 │ حركات اليوم │ إجمالي حساب العمال   │ │ إجمالي البنود ······················ ⚠ وحدة من مشروع آخر │
 │ حركات العامل │ كشف حساب العامل     │ └───────────────────────────────────────────────────────┘
 └──────────────────────────────────┘
 ┌ إضافة بند: البيان (نصّ حرّ + اقتراح) [🔍 F2] · الكمية · السعر · [إضافة إلى الحركة] [حذف البند] · تلميح ┐
```

* الصورة المعتمدة: ``design_review/worker_account/mockup.png`` (``gallery.html?m=1``).
* ترث ``SubcontractsScreen`` كلّها (وهي ترث شاشة المشتريات)، ويختلف المحتوى:
  - **التنقّل** على كلّ الحركات بترتيب الرقم كـ ``EmpHead`` (288، ومنها حركات بلا عامل تظهر «— بدون عامل —»).
  - **مشروع الرأس ووحدته للبنود المضافة فقط ولا يُحفظان** — لا حقل مشروع في ``3amelHead`` (لا حقول جديدة).
  - البند «البيان» نصّ حرّ باقتراح من بنود العامل السابقة وآخر سعر؛ و«إضافة إلى الحركة»؛ وF2 بتحديد متعدّد.
  - الكروت: إجمالي الحركة · مشاريع الحركة · المدفوع (نقدى) · **رصيد العامل** (``UnionWorker`` من ``WorkerService``)
    · حركات اليوم · إجمالي حساب العمال · حركات العامل · **كشف حساب العامل** (نافذة شاشة العمّال نفسها).
  - **طباعة مطوَّرة «حركة حساب عامل»** + «📄 حفظ PDF» (الطباعة مخفيّة في الأكسس)، وتصدير Excel (الحركات وبنودها).
* فتح حركة = الرأس + البنود + رصيد العامل (3 استعلامات على الفهارس). **دون مرفقات** (المرحلة 8-ب).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QWidget

from app.repositories.contractor_repository import CASH
from app.services.worker_account_service import WorkerAccountService
from app.ui.common.print_choices import ChoiceItem
from app.ui.screens.purchase_invoice_screen import print_sections
from app.ui.screens.subcontracts_screen import PRINT_COLUMNS, SubcontractsScreen, cell, qty_text
from app.ui.screens.suppliers_screen import fmt_money

NO_WORKER = "— بدون عامل —"                 # الحركات 156 و208 و357 في الأكسس بلا عامل
PICK = "— اختر —"

LOOKUP_COLUMNS = [("invoice_no", "رقم الحركة"), ("invoice_date", "التاريخ"), ("worker_name", "العامل"),
                  ("payment_type", "نوع الدفع"), ("lines_total", "الإجمالي"), ("lines_count", "البنود")]
LINE_COLUMNS = [("seq", "م"), ("item_name", "البيان"), ("quantity", "الكمية"), ("price", "السعر"),
                ("total", "الإجمالي"), ("project_name", "اسم المشروع"), ("customer_name", "اسم العميل (تلقائي)"),
                ("unit_text", "الوحدة")]
ITEM_COLUMNS = [("item_name", "البيان"), ("last_price", "آخر سعر"), ("last_date", "آخر تاريخ"),
                ("times_used", "مرّات الاستخدام")]
EXPORT_COLUMNS = [("invoice_no", "رقم الحركة"), ("invoice_date", "التاريخ"), ("worker_name", "العامل"),
                  ("invoice_type", "نوع الحركة"), ("payment_type", "نوع الدفع"), ("cheque_no", "رقم الشيك"),
                  ("amount_paid", "قيمة الدفعة"), ("lines_count", "عدد البنود"), ("lines_total", "إجمالي الحركة"),
                  ("saved_text", "حفظ الحركة")]
EXPORT_LINE_COLUMNS = [("entry_id", "رقم الحركة"), ("invoice_date", "التاريخ"), ("worker_name", "العامل"),
                       ("item_name", "البيان"), ("quantity", "الكمية"), ("price", "السعر"), ("total", "الإجمالي"),
                       ("project_name", "اسم المشروع"), ("customer_name", "اسم العميل"), ("unit_name", "الوحدة")]


def _line_excel_cell(key: str, value: Any, row: dict) -> Any:
    if key in ("quantity", "price", "total"):
        return None if value is None else round(float(value), 4 if key == "quantity" else 2)
    if key == "entry_id":
        return value
    return cell(key, value, row)


PRINT_FIELDS = (ChoiceItem("invoice_no", "رقم الحركة"), ChoiceItem("invoice_date", "التاريخ"),
                ChoiceItem("owner", "اسم العامل"), ChoiceItem("invoice_type", "نوع الحركة"),
                ChoiceItem("payment_type", "نوع الدفع"), ChoiceItem("cheque_no", "رقم الشيك"),
                ChoiceItem("amount_paid", "قيمة الدفعة"), ChoiceItem("words", "المبلغ بالحروف"))


class WorkerAccountScreen(SubcontractsScreen):
    MODULE = "wrk"
    TARGET = "worker_accounts"
    ATTACH_ENTITY = "biz.worker_account_entries"           # المرفقات (المرحلة 8-ب)
    TITLE = "حساب العمال"
    ICON = "🧮"
    FORM_TITLE = "بيانات الحركة"
    LINES_TITLE = "بنود الحركة"
    COLUMNS = LOOKUP_COLUMNS
    SUBTITLE = "حساب عمال — بيانات الحركة وبنودها على المشاريع (مشروع الرأس ووحدته للبنود المضافة فقط)"
    LINE_COLUMNS = LINE_COLUMNS
    LOOKUP_HINT = "🔍 ابحث برقم الحركة أو التاريخ أو العامل أو الإجمالي…"
    PRINT_TITLE = "حركة حساب عامل"
    ITEM_COLUMNS = ITEM_COLUMNS
    EXPORT_COLUMNS = EXPORT_COLUMNS
    OWNER_KEY = "worker_id"
    OWNER_NAME = "worker_name"
    TEXTS = {
        **SubcontractsScreen.TEXTS,
        "number": "رقم الحركة", "owner": "اسم العامل", "owner_lookup_tip": "بحث عن عامل",
        "owner_missing": "عامل رقم {} (غير موجود)", "owner_unnamed": "عامل رقم {}",
        "owners_title": "العمال", "owner_id_col": "رقم العامل", "owners_hint": "🔍 ابحث برقم العامل أو اسمه…",
        "total_card": "إجمالي الحركة", "projects_card": "مشاريع الحركة", "balance_card": "رصيد العامل",
        "balance_icon": "🧑", "day_card": "حركات اليوم", "all_card": "إجمالي حساب العمال", "all_icon": "🧮",
        "owner_card": "حركات العامل", "statement_button": "📄  كشف حساب\nالعامل",
        "item_label": "البيان", "item_placeholder": "اكتب البيان… (اقتراح من بنود العامل)",
        "items_tip": "بنود العامل السابقة — تحديد عدّة بنود بـ Ctrl / Shift (F2)",
        "add_line": "➕ إضافة إلى الحركة",
        "quick_hint": "<b style='color:#00843D'>🔍 البحث (F2)</b>: بنود العامل السابقة، تحديد بـ Ctrl أو Shift<br>"
                      "البيان نصّ حرّ باقتراح أثناء الكتابة؛ يُضاف بمشروع الرأس",
        "items_title": "بنود العامل", "items_owner_first": "اختر العامل أوّلًا لعرض بنوده السابقة.",
        "items_dialog": "بنود العامل «{name}» السابقة — تحديد متعدّد",
        "item_or_f2": "(أو ابحث في بنود العامل بـ F2).", "edit_item": "البيان",
        "paid_of": "الحركة «{type}»", "owner_balance": "رصيد العامل «{name}»",
        "owner_count": "حركة / بندًا · {debit}", "day_count": "{n} حركة بتاريخ {day}",
        "all_count": "{n} حركة لكلّ العمّال", "lines_error": "تعذّر تحميل بنود الحركة",
        "statement": "كشف حساب عامل — {name}", "statement_error": "كشف حساب العامل",
        "statement_debit": "إجمالي حساب العامل",
        "export_file": "حساب العمال.xlsx", "export_sheet": "حساب العمال", "exported": "صُدِّرت {n} حركة.",
        "print_heading": "حركة حساب عامل — Worker Account Entry", "pdf_name": "حركة حساب عامل {id} - {name}.pdf",
        "pdf_saved": "تم حفظ الحركة في:\n{path}",
    }

    def __init__(self, service: WorkerAccountService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(service or WorkerAccountService(), parent)
        self.worker = self.supplier                         # اسم العامل (الحقل نفسه من الشاشة الأمّ)
        self.worker_card = self.contractor_card

    # ---- الحركات بلا عامل («— بدون عامل —» كما تظهر في التنقّل) -----------------
    def _owner_placeholder(self) -> None:
        """النصّ الظاهر حين لا عامل للحركة: «— بدون عامل —» في العرض، و«— اختر —» في الإدخال."""
        self.supplier.setItemText(0, PICK if getattr(self, "mode", "view") in ("new", "edit") else NO_WORKER)

    @staticmethod
    def _named(rows: list[dict]) -> list[dict]:
        return [{**r, "worker_name": r.get("worker_name") or NO_WORKER} for r in rows]

    def lookup_rows(self) -> list[dict]:
        return self._named(self.service.list_invoices())

    def export_rows(self) -> list[dict]:
        return self._named(self.service.overview())

    def fill_form(self, record: dict) -> None:
        super().fill_form(record)
        self._owner_placeholder()

    def clear_form(self) -> None:
        super().clear_form()
        self._owner_placeholder()

    def set_mode(self, mode: str) -> None:
        super().set_mode(mode)
        self._owner_placeholder()

    # ---- التصدير: الحركات وبنودها --------------------------------------------------
    def export_to(self, path: Path) -> bool:
        if not super().export_to(path):
            return False
        try:
            from openpyxl import load_workbook
            from openpyxl.styles import Alignment, Font, PatternFill

            lines = self.service.all_lines()
            wb = load_workbook(path)
            ws = wb.create_sheet("بنود الحركات")
            ws.sheet_view.rightToLeft = True
            ws.append([t for _k, t in EXPORT_LINE_COLUMNS])
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="137A38")
                c.alignment = Alignment(horizontal="center")
            for row in self._named(lines):
                ws.append([_line_excel_cell(k, row.get(k), row) for k, _t in EXPORT_LINE_COLUMNS])
            for index, (key, title) in enumerate(EXPORT_LINE_COLUMNS, start=1):
                width = max([len(title)] + [len(str(_line_excel_cell(key, r.get(key), r))) for r in lines[:500]])
                ws.column_dimensions[ws.cell(1, index).column_letter].width = min(max(10, width + 2), 50)
            wb.save(path)
        except Exception as exc:  # noqa: BLE001
            from app.ui.common import messages

            messages.show_error(self, "تعذّر تصدير البنود", exc)
            return False
        return True

    # ---- الطباعة «حركة حساب عامل» (القالب المشترك نفسه؛ لا مشروع في الرأس: لكلّ بند مشروعه) ----------
    PRINT_ID = "worker_account_entry"
    PRINT_SECTIONS = print_sections(PRINT_FIELDS, PRINT_COLUMNS)
    PRINT_COLUMNS = PRINT_COLUMNS
    PRINT_TOTAL_LABEL = "إجمالى الحركة"

    def print_cards(self, record: dict) -> list[tuple[str, str, Any]]:
        cards = [("owner", "اسم العامل", record.get("worker_name") or NO_WORKER),
                 ("invoice_type", "نوع الحركة", record.get("invoice_type")),
                 ("payment_type", "نوع الدفع", record.get("payment_type"))]
        if record.get("payment_type") == CASH:
            cards += [("cheque_no", "رقم الشيك", record.get("cheque_no")),
                      ("amount_paid", "قيمة الدفعة", fmt_money(record.get("amount_paid") or 0))]
        return cards


__all__ = ["NO_WORKER", "WorkerAccountScreen", "qty_text"]
