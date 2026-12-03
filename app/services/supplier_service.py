"""شاشة «الموردين»: الإضافة والتعديل والحذف، وحساب المورد، وفواتيره.

* **الحقول كما في الجدول** (لا حقول جديدة): الاسم (إجباري وفريد) · رقم الهوية · الرخصة · الهاتف (رقم كما
  في الأكسس؛ الفارغ = 0 ويظهر فارغًا) · الإيميل · العنوان · و``image_path`` لا تمسّه الشاشة (المرفقات داخل القاعدة — المرحلة 8-ب).
* **الحساب مطابق لـ «كشف حساب مورد» في الأكسس** (انظر ``supplier_repository``)، ويُقرَّب إلى منزلتين.
* **لا يُحذف مورد له فواتير شراء أو حركات بنك** (تطوير: في الأكسس كان الحذف يفشل برسالة «تأكد من البيانات»).
* **المرفقات (المرحلة 8-ب):** في ``AttachmentService`` الموحّدة — الملف نفسه داخل القاعدة (``core.attachments``)
  ولا مسار؛ وتُحذف مع المورد.
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``pur.suppliers.*``، وحماية التعديل المتزامن.
"""

from __future__ import annotations

import re
from typing import Any

from app.database.db import Database, get_db
from app.repositories.supplier_repository import CASH, CREDIT, SupplierRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService

ENTITY = "biz.suppliers"
ENTITY_LABEL = "مورد"
PERM = "pur.suppliers"
MAX_LENGTHS = {"company_name": 150, "id_number": 100, "license_no": 100, "email": 200, "address": 200}
FIELD_TITLES = {"company_name": "اسم المورد", "id_number": "رقم الهوية", "license_no": "الرخصة",
                "email": "الإيميل", "address": "العنوان"}
MAX_PHONE_DIGITS = 15          # أكبر عدد أرقام يحفظه الحقل (double) دون أن يتغيّر
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

KIND_NAMES = {
    "credit_invoice": "فاتورة مشتريات أجل",
    "cash_invoice": "فاتورة مشتريات نقدى",
    "cash_paid": "تحصيل نقدي",
    "bank": "مدفوعات موردين",
}


def money(value: Any) -> float:
    return round(float(value or 0), 2)


def phone_text(value: Any) -> str:
    """الهاتف مخزَّن رقمًا (كما في الأكسس): 0 أو فارغ ← نصّ فارغ، وإلا الرقم دون كسور."""
    if value in (None, ""):
        return ""
    number = float(value)
    return "" if number == 0 else f"{number:.0f}"


def parse_phone(text: Any) -> float:
    """نصّ الهاتف ← رقم (الفارغ = 0 كالقيمة الافتراضية في الأكسس). أرقام فقط (المسافات و- تُهمل)."""
    raw = re.sub(r"[\s\-]", "", str(text or ""))
    raw = raw.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    if not raw:
        return 0.0
    if not raw.isdigit():
        raise BusinessError("الهاتف يجب أن يكون أرقامًا فقط.")
    if len(raw) > MAX_PHONE_DIGITS:
        raise BusinessError(f"الهاتف أطول من المسموح ({MAX_PHONE_DIGITS} رقمًا).")
    return float(int(raw))


def account_totals(row: dict[str, Any] | None) -> dict[str, Any]:
    """مجاميع حساب المورد (``HissapRes``): المشتريات − (التحصيل النقدي + مدفوعات البنك) = الرصيد."""
    row = row or {}
    purchases = money(row.get("purchases"))
    payments = money(float(row.get("cash_paid") or 0) + float(row.get("bank_paid") or 0))
    return {"purchases": purchases, "cash_paid": money(row.get("cash_paid")),
            "bank_paid": money(row.get("bank_paid")), "payments": payments,
            "balance": money(purchases - payments),
            "invoices_count": int(row.get("invoices_count") or 0),
            "payments_count": int(row.get("payments_count") or 0)}


def statement_rows(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """حركات كشف حساب المورد ← البيان والرصيد التراكمي (تُستخدم في شاشتي الموردين وفاتورة الشراء)."""
    balance = 0.0
    rows = []
    for row in raw_rows:
        debit, credit = float(row["debit"] or 0), float(row["credit"] or 0)
        balance += debit - credit
        kind = row["kind"]
        text = KIND_NAMES[kind]
        if kind in ("credit_invoice", "cash_invoice", "cash_paid") and row.get("ref_no") is not None:
            text += f" — فاتورة رقم {row['ref_no']}"
        cheque = (row.get("cheque_no") or "").strip()
        if cheque:
            text += f" — شيك/تحويل: {cheque}"
        if (row.get("description") or "").strip():
            text += f" — {row['description'].strip()}"
        rows.append({**row, "id": f"{kind}:{row['ref_id']}", "text": text,
                     "debit": money(debit), "credit": money(credit), "balance": money(balance)})
    return rows


class SupplierService:
    def __init__(self, db: Database | None = None, repository: SupplierRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or SupplierRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        out["phone_text"] = phone_text(row.get("phone"))
        return out

    def list_suppliers(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.list_suppliers()]

    def get_supplier(self, supplier_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get_supplier(int(supplier_id)))

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        """للتحقّق الفوري بجانب حقل الاسم."""
        if not (name or "").strip():
            return False
        found = self.repository.find_by_name(name.strip())
        return found is not None and found["id"] != exclude_id

    # ---- الحساب ---------------------------------------------------------------
    @staticmethod
    def _account(row: dict[str, Any] | None) -> dict[str, Any]:
        return account_totals(row)

    def account_summary(self, supplier_id: int) -> dict[str, Any]:
        """إجمالي المشتريات، وإجمالي المدفوعات، والرصيد — بحساب «كشف حساب مورد» في الأكسس."""
        PermissionService.require(f"{PERM}.view")
        return self._account(self.repository.account(int(supplier_id)))

    def account_breakdown(self, supplier_id: int) -> list[dict[str, Any]]:
        """تبويب «ملخّص الحساب»: لكلّ نوع حركة في الكشف عددها ومدينها ودائنها."""
        rows = self.statement(supplier_id)
        out: list[dict[str, Any]] = []
        for kind, title in KIND_NAMES.items():
            items = [r for r in rows if r["kind"] == kind]
            out.append({"id": kind, "title": title, "count": len(items),
                        "debit": money(sum(r["debit"] for r in items)),
                        "credit": money(sum(r["credit"] for r in items)),
                        "last_date": max((r["entry_date"] for r in items if r["entry_date"]), default=None)})
        return out

    def statement(self, supplier_id: int) -> list[dict[str, Any]]:
        """كشف الحساب: الحركات بالتاريخ مع البيان والرصيد التراكمي."""
        PermissionService.require(f"{PERM}.view")
        return statement_rows(self.repository.statement(int(supplier_id)))

    def supplier_invoices(self, supplier_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.invoices(int(supplier_id))
        for row in rows:
            row["lines_total"] = money(row["lines_total"])
        return rows

    def invoice_lines(self, invoice_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.invoice_lines(int(invoice_id))

    def overview(self) -> list[dict[str, Any]]:
        """كلّ الموردين مع حساباتهم (لتصدير Excel وطباعة القائمة)."""
        PermissionService.require(f"{PERM}.view")
        accounts = {r["supplier_id"]: self._account(r) for r in self.repository.accounts()}
        rows = []
        for supplier in self.repository.list_suppliers():
            rows.append({**self._public(supplier), **accounts.get(supplier["id"], self._account(None))})
        return rows

    # ---- تجهيز البيانات ----------------------------------------------------
    def _clean(self, data: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for key, limit in MAX_LENGTHS.items():
            value = (data.get(key) or "").strip()
            if len(value) > limit:
                raise BusinessError(f"{FIELD_TITLES[key]} أطول من المسموح ({limit} حرفًا).")
            clean[key] = value or None
        if not clean["company_name"]:
            raise BusinessError("اسم المورد مطلوب.")
        if clean["email"] and not _EMAIL.match(clean["email"]):
            raise BusinessError("صيغة الإيميل غير صحيحة (مثال: name@example.com).")
        clean["phone"] = parse_phone(data.get("phone"))
        return clean

    def _check_name(self, tx, name: str, exclude_id: int | None) -> None:  # noqa: ANN001 - Tx
        found = self.repository.find_by_name(name, ex=tx)
        if found is not None and found["id"] != exclude_id:
            raise BusinessError("اسم المورد موجود من قبل.")

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def create_supplier(self, data: dict[str, Any]) -> int:
        PermissionService.require(f"{PERM}.create")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.suppliers IN SHARE ROW EXCLUSIVE MODE")   # الاسم الفريد بين الأجهزة
            self._check_name(tx, clean["company_name"], None)
            supplier_id = self.repository.create(clean, ex=tx)
            self.audit.record(tx, action="create", entity=ENTITY, entity_id=supplier_id, entity_label=ENTITY_LABEL,
                              record_label=clean["company_name"],
                              after=self.repository.get_supplier(supplier_id, ex=tx))
        return supplier_id

    def update_supplier(self, supplier_id: int, data: dict[str, Any], expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        supplier_id = int(supplier_id)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.suppliers IN SHARE ROW EXCLUSIVE MODE")
            current = self.repository.get_supplier(supplier_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=supplier_id)
            if current is None:
                raise BusinessError("المورد غير موجود.")
            self._check_name(tx, clean["company_name"], supplier_id)
            changed = self.repository.update(supplier_id, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=supplier_id)
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=supplier_id, entity_label=ENTITY_LABEL,
                              record_label=clean["company_name"], before=current,
                              after=self.repository.get_supplier(supplier_id, ex=tx))

    def delete_supplier(self, supplier_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        supplier_id = int(supplier_id)
        with self.db.atomic() as tx:
            current = self.repository.get_supplier(supplier_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=supplier_id)
            if current is None:
                raise BusinessError("المورد غير موجود.")
            refs = self.repository.references(supplier_id, ex=tx)
            if refs["invoices"] or refs["bank"]:
                parts = []
                if refs["invoices"]:
                    parts.append(f"{refs['invoices']} فاتورة شراء")
                if refs["bank"]:
                    parts.append(f"{refs['bank']} حركة بنك")
                raise BusinessError(f"لا يمكن حذف المورد «{current['company_name']}» لأنّ له "
                                    f"{' و'.join(parts)}.")
            deleted = self.repository.delete(supplier_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=supplier_id)
            delete_record_attachments(tx, ENTITY, supplier_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=supplier_id, entity_label=ENTITY_LABEL,
                              record_label=current["company_name"], before=current)


__all__ = ["SupplierService", "KIND_NAMES", "CASH", "CREDIT", "phone_text", "parse_phone", "money"]
