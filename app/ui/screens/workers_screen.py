"""شاشة «العمال» — بتصميم شاشتي العملاء والمقاولين المعتمدتين نفسه، ويختلف المحتوى فقط
(قرار المستخدم 2026-12-02؛ الصورة المعتمدة ``design_review/workers/mockup.png``).

```
┌ ترويسة خضراء: 🧑 العمال ································ المستخدم · التاريخ ┐
│ [جديد][تعديل][حفظ][إلغاء][حذف][تحديث][بحث F1][تصدير Excel][طباعة][خروج]  [الأول][السابق] 22 من 37 [التالي][الأخير] (عرض) │
├ بيانات العامل ────────────────────────────────────────────────────────────┤
│ رقم · اسم العامل* · رقم الهوية · الرخصة · الهاتف · الإيميل · العنوان        │
├ حساب العامل ──────────────────────────────────────────────────────────────┤
│ [إجمالي حساب العامل] [المدفوع نقدًا مع الحركات] [دفعات البنك] [الرصيد] [كشف الحساب] │
│ تبويبات: حركات حساب العامل · الدفعات · حسب المشروع · ملخّص الحساب          │
└──────────────────────────────────────────────────────────────────────────┘
```

* الأكسس: النموذج ``Fworker`` على ``TbWORKER`` (زرّ «العمال» في Main) — حقول العملاء والمقاولين نفسها، فترث
  الشاشة شاشة المقاولين كلّها (الترويسة، والأزرار، والحقول، والتحقّق الفوري، والتنقّل، وإطار الحساب وتبويباته
  و«عرض المزيد»، وكشف الحساب، والبحث F1، والتصدير والطباعة)، وتختلف في النصوص فقط.
* الحساب = «كشف حساب عامل» (``UnionWorker``) في الأكسس حرفيًّا (``WorkerService``).
* **فتح عامل = 5 استعلامات** (العامل، وحسابه كلّه، وثلاثة تبويبات بـ ``LIMIT``) — للعمل عبر الشبكة.
* **دون مرفقات** (المرحلة 8-ب).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QWidget

from app.services.worker_service import NAME_EXISTS, WorkerService
from app.ui.screens.contractors_screen import INVOICE_COLUMNS, ContractorsScreen

LOOKUP_COLUMNS = [("id", "رقم العامل"), ("worker_name", "اسم العامل"), ("id_number", "رقم الهوية"),
                  ("phone_text", "الهاتف")]
PAYMENT_COLUMNS = [("entry_date", "التاريخ"), ("kind_name", "النوع"), ("cheque_no", "رقم الشيك / الحركة"),
                   ("amount", "المبلغ"), ("project_name", "المشروع"), ("description", "البيان")]
EXPORT_COLUMNS = [("id", "رقم العامل"), ("worker_name", "اسم العامل"), ("id_number", "رقم الهوية"),
                  ("license_no", "الرخصة"), ("phone_text", "الهاتف"), ("email", "الإيميل"), ("address", "العنوان"),
                  ("invoices_count", "عدد الحركات"), ("debit", "إجمالي حساب العامل"),
                  ("cash_paid", "المدفوع نقدًا"), ("bank_paid", "دفعات البنك"), ("balance", "الرصيد")]


def count_text(n: int, one: str, few: str, many: str) -> str:
    """العدد مع المعدود بالعربية: 3–10 بالجمع («9 حركات»)، و11 فأكثر بالمفرد المنصوب («26 بندًا»)، وغيرهما بالمفرد."""
    n = int(n)
    word = few if 3 <= n % 100 <= 10 else (many if n % 100 >= 11 else one)
    return f"{n} {word}"


def entries_text(n: int) -> str:
    return count_text(n, "حركة", "حركات", "حركة")


def lines_text(n: int) -> str:
    return count_text(n, "بند", "بنود", "بندًا")


class WorkersScreen(ContractorsScreen):
    MODULE = "wrk"
    TARGET = "workers"
    ATTACH_ENTITY = "biz.workers"           # المرفقات (المرحلة 8-ب)
    TITLE = "العمال"
    ICON = "🧑"
    FORM_TITLE = "بيانات العامل"
    COLUMNS = LOOKUP_COLUMNS
    NAME_LABEL = "اسم العامل"
    NAME_KEY = "worker_name"
    NAME_TAKEN_TEXT = NAME_EXISTS.rstrip(".")
    LOOKUP_HINT = "🔍 ابحث برقم العامل أو اسم العامل أو رقم الهوية أو الهاتف…"
    ACCOUNT_ERROR = "تعذّر تحميل حساب العامل"
    INVOICE_COLUMNS = INVOICE_COLUMNS
    PAYMENT_COLUMNS = PAYMENT_COLUMNS
    EXPORT_COLUMNS = EXPORT_COLUMNS
    TEXTS = {
        "account": "حساب العامل", "debit_card": "إجمالي حساب العامل", "cash_card": "المدفوع نقدًا مع الحركات",
        "bank_card": "دفعات البنك", "invoices_tab": "🧾 حركات حساب العامل", "payments_tab": "💵 الدفعات",
        "projects_tab": "🏗 حسب المشروع", "invoice_tip": "نقر مزدوج = بنود الحركة",
        "project_tip": "نقر مزدوج = كشف حساب العامل في هذا المشروع",
        "note": "إجمالي حساب العامل {debit} − المدفوع نقدًا {cash} − دفعات البنك {bank} = المتبقّي {balance}",
        "statement": "كشف حساب عامل — {name}", "lines_error": "بنود الحركة",
        "invoice_total": "إجمالي الحركة", "invoice_title": "حركة رقم {id}",
        "export_file": "العمال.xlsx", "exported": "صُدِّر {n} عاملًا.",
        "print_info": "بيانات العامل", "print_number": "رقم العامل", "print_cash": "المدفوع نقدًا",
        "print_ref": "رقم الشيك / الحركة", "print_invoices": "حركات حساب العامل", "print_payments": "الدفعات",
    }

    def __init__(self, service: WorkerService | None = None, parent: QWidget | None = None) -> None:
        super().__init__(service or WorkerService(), parent)
        self.worker_name = self.customer_name             # الحقل نفسه من شاشة العملاء باسمه هنا

    # ---- نقاط الشاشة الأساسية ----------------------------------------------
    def fetch_rows(self, _keyword: str) -> list[dict]:
        return self.service.list_workers()

    def lookup_rows(self) -> list[dict]:
        return self.service.list_workers()

    def fetch_record(self, record_id: Any) -> dict | None:
        return self.service.get_worker(int(record_id))

    def save_record(self, payload: dict, record_id: Any) -> Any:
        if record_id is None:
            return self.service.create_worker(payload)
        self.service.update_worker(int(record_id), payload, expected_version=self.current_version)
        return int(record_id)

    def delete_record(self, record_id: Any) -> None:
        self.service.delete_worker(int(record_id), expected_version=self.current_version)

    # ---- نصوص الأعداد ------------------------------------------------------
    def card_subs(self, account: dict[str, Any]) -> dict[str, str]:
        return {"debit": f"{entries_text(account['invoices_count'])} · {lines_text(account['lines_count'])}",
                "cash": f"{entries_text(account['cash_paid_count'])} نقدية",
                "bank": count_text(account["bank_count"], "دفعة", "دفعات", "دفعة")}

    def breakdown_text(self, row: dict[str, Any]) -> str:
        if row["id"] in ("credit_invoice", "cash_invoice"):
            return f"{lines_text(row['count'])} في {entries_text(row['invoices'])}"
        if row["id"] == "cash_paid":
            return f"{entries_text(row['count'])} نقدية"
        return count_text(row["count"], "دفعة", "دفعات", "دفعة")


__all__ = ["WorkersScreen", "count_text"]
