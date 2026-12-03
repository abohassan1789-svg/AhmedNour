"""شاشة «العملاء»: الإضافة والتعديل والحذف، وحساب العميل، ومشاريعه، ومدفوعاته، وأعماله الإضافية.

* **الحقول كما في الجدول** (لا حقول جديدة): الاسم (مطلوب) · رقم الهوية · الرخصة · الهاتف (رقم كما في الأكسس؛
  الفارغ = 0 ويظهر فارغًا) · الإيميل · العنوان. و``image_path`` لا تمسّه الشاشة (المرفقات في المرحلة 8-ب).
* **الاسم لا يتكرّر** (تطوير معتمد). وفي البيانات المنقولة اسم مكرَّر من الأكسس («حسن إسماعيل» 22 و28)، فيُمنع
  التكرار فقط **عند تغيير الاسم** إلى اسم موجود، ويبقى حفظ السجلّ المنقول ممكنًا دون تغيير اسمه.
* **الحساب مطابق لـ «كشف حساب عميل» / «إجمالي مشاريع العملاء» في الأكسس** (انظر ``customer_repository``).
* **لا يُحذف عميل له مشاريع أو حركات** في أيّ جدول (تطوير: الأكسس كان يحذفه دون فحص).
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``proj.customers.*``، وحماية التعديل المتزامن.
"""

from __future__ import annotations

import re
from typing import Any

from app.database.db import Database, get_db
from app.repositories.customer_repository import CustomerRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money, parse_phone, phone_text

ENTITY = "biz.customers"
ENTITY_LABEL = "عميل"
PERM = "proj.customers"
MAX_LENGTHS = {"customer_name": 120, "id_number": 100, "license_no": 100, "email": 200, "address": 200}
FIELD_TITLES = {"customer_name": "اسم العميل", "id_number": "رقم الهوية", "license_no": "الرخصة",
                "email": "الإيميل", "address": "العنوان"}
NAME_REQUIRED = "اسم العميل مطلوب."
NAME_EXISTS = "اسم العميل موجود من قبل."
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# أنواع حركات الكشف، والبيان كما في UnionCus.
KIND_NAMES = {"cost": "تكلفة المشروع", "extra": "أعمال إضافية", "payment": "مدفوعات مشاريع"}
KIND_TEXT = {"cost": "تكلفة المشروع", "extra": "أعمال إضافية للمشروع عن :", "payment": "مدفوعات مشاريع عن "}

# ما يمنع الحذف (المفتاح في ``references``) ← كيف يُذكر في الرسالة.
REFERENCE_NAMES = {"projects": "مشروع", "extra_works": "عمل إضافي", "bank": "حركة بنك",
                   "purchase_invoices": "فاتورة شراء", "purchase_lines": "بند شراء",
                   "contractor_invoices": "فاتورة مقاول", "contractor_lines": "بند مقاول",
                   "worker_lines": "بند حساب عمّال", "old_payments": "دفعة قديمة", "old_vouchers": "سند قبض قديم"}


def _norm(name: Any) -> str:
    return (name or "").strip().lower()


class CustomerService:
    def __init__(self, db: Database | None = None, repository: CustomerRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or CustomerRepository(self.db)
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

    def list_customers(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.list_customers()]

    def get_customer(self, customer_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get_customer(int(customer_id)))

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        """للتحقّق الفوري: هل يتعارض هذا الاسم؟ (في التعديل: فقط إن تغيّر الاسم عن المحفوظ)."""
        if not (name or "").strip():
            return False
        if exclude_id is not None:
            current = self.repository.get_customer(int(exclude_id))
            if current is not None and _norm(current["customer_name"]) == _norm(name):
                return False
        return any(r["id"] != exclude_id for r in self.repository.find_by_name(name.strip()))

    # ---- الحساب ---------------------------------------------------------------
    @staticmethod
    def _account(row: dict[str, Any] | None) -> dict[str, Any]:
        row = row or {}
        cost, extra, paid = money(row.get("cost")), money(row.get("extra")), money(row.get("paid"))
        return {"cost": cost, "extra": extra, "paid": paid, "balance": money(cost + extra - paid),
                "projects_count": int(row.get("projects_count") or 0),
                "extra_count": int(row.get("extra_count") or 0),
                "payments_count": int(row.get("payments_count") or 0)}

    def account_summary(self, customer_id: int) -> dict[str, Any]:
        """تكلفة المشاريع، والأعمال الإضافية، والمدفوعات، والرصيد — بحساب UnionCus في الأكسس، مع عدد صفوف
        تبويب «مشاريع العميل»."""
        PermissionService.require(f"{PERM}.view")
        customer_id = int(customer_id)
        out = self._account(self.repository.account(customer_id))
        out["groups_count"] = self.repository.by_project_count(customer_id)
        return out

    def by_project(self, customer_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «مشاريع العميل» (= TotalCus للعميل)."""
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.by_project(int(customer_id), limit)
        for row in rows:
            for key in ("cost", "extra", "paid", "balance"):
                row[key] = money(row[key])
        return rows

    def payments(self, customer_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.payments(int(customer_id), limit)
        for row in rows:
            row["amount"] = money(row["amount"])
        return rows

    def extra_works(self, customer_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.extra_works(int(customer_id), limit)
        for row in rows:
            row["amount"] = money(row["amount"])
        return rows

    def statement(self, customer_id: int, project_id: int | None = None) -> list[dict[str, Any]]:
        """كشف الحساب: الحركات بالتاريخ مع البيان (كما في UnionCus) والرصيد التراكمي."""
        PermissionService.require(f"{PERM}.view")
        balance = 0.0
        rows = []
        for row in self.repository.statement(int(customer_id), project_id):
            debit, credit = float(row["debit"] or 0), float(row["credit"] or 0)
            balance += debit - credit
            kind = row["kind"]
            description = (row.get("description") or "").strip()
            # بيان UnionCus نفسه؛ وإن لم يكن للحركة بيان يُكتفى بنوعها (بدل «… عن» معلّقة).
            text = KIND_TEXT[kind] + description if kind != "cost" and description else KIND_NAMES[kind]
            cheque = (row.get("cheque_no") or "").strip()
            if cheque:
                text += f" — شيك/تحويل: {cheque}"
            rows.append({**row, "id": f"{kind}:{row['ref_id']}", "text": text,
                         "debit": money(debit), "credit": money(credit), "balance": money(balance)})
        return rows

    def account_breakdown(self, customer_id: int) -> list[dict[str, Any]]:
        """تبويب «ملخّص الحساب»: لكلّ نوع حركة عددها ومدينها ودائنها وآخر تاريخ."""
        rows = self.statement(customer_id)
        out: list[dict[str, Any]] = []
        for kind, title in KIND_NAMES.items():
            items = [r for r in rows if r["kind"] == kind]
            out.append({"id": kind, "title": title, "count": len(items),
                        "debit": money(sum(r["debit"] for r in items)),
                        "credit": money(sum(r["credit"] for r in items)),
                        "last_date": max((r["entry_date"] for r in items if r["entry_date"]), default=None)})
        return out

    def overview(self) -> list[dict[str, Any]]:
        """كلّ العملاء مع حساباتهم (لتصدير Excel)."""
        PermissionService.require(f"{PERM}.view")
        accounts = {r["customer_id"]: self._account(r) for r in self.repository.accounts()}
        return [{**self._public(c), **accounts.get(c["id"], self._account(None))}
                for c in self.repository.list_customers()]

    # ---- تجهيز البيانات ----------------------------------------------------
    def _clean(self, data: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for key, limit in MAX_LENGTHS.items():
            value = (data.get(key) or "").strip()
            if len(value) > limit:
                raise BusinessError(f"{FIELD_TITLES[key]} أطول من المسموح ({limit} حرفًا).")
            clean[key] = value or None
        if not clean["customer_name"]:
            raise BusinessError(NAME_REQUIRED)
        if clean["email"] and not _EMAIL.match(clean["email"]):
            raise BusinessError("صيغة الإيميل غير صحيحة (مثال: name@example.com).")
        clean["phone"] = parse_phone(data.get("phone"))
        return clean

    def _check_name(self, tx, name: str, current: dict[str, Any] | None) -> None:  # noqa: ANN001 - Tx
        if current is not None and _norm(current["customer_name"]) == _norm(name):
            return                                   # الاسم لم يتغيّر (ولو كان مكرَّرًا في البيانات المنقولة)
        exclude = current["id"] if current is not None else None
        if any(r["id"] != exclude for r in self.repository.find_by_name(name, ex=tx)):
            raise BusinessError(NAME_EXISTS)

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def create_customer(self, data: dict[str, Any]) -> int:
        PermissionService.require(f"{PERM}.create")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.customers IN SHARE ROW EXCLUSIVE MODE")   # الاسم لا يتكرّر بين الأجهزة
            self._check_name(tx, clean["customer_name"], None)
            customer_id = self.repository.create(clean, ex=tx)
            self.audit.record(tx, action="create", entity=ENTITY, entity_id=customer_id, entity_label=ENTITY_LABEL,
                              record_label=clean["customer_name"],
                              after=self.repository.get_customer(customer_id, ex=tx))
        return customer_id

    def update_customer(self, customer_id: int, data: dict[str, Any], expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        customer_id = int(customer_id)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.customers IN SHARE ROW EXCLUSIVE MODE")
            current = self.repository.get_customer(customer_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=customer_id)
            if current is None:
                raise BusinessError("العميل غير موجود.")
            self._check_name(tx, clean["customer_name"], current)
            changed = self.repository.update(customer_id, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=customer_id)
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=customer_id, entity_label=ENTITY_LABEL,
                              record_label=clean["customer_name"], before=current,
                              after=self.repository.get_customer(customer_id, ex=tx))

    def delete_customer(self, customer_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        customer_id = int(customer_id)
        with self.db.atomic() as tx:
            current = self.repository.get_customer(customer_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=customer_id)
            if current is None:
                raise BusinessError("العميل غير موجود.")
            refs = self.repository.references(customer_id, ex=tx)
            parts = [f"{refs[k]} {title}" for k, title in REFERENCE_NAMES.items() if refs[k]]
            if parts:
                raise BusinessError(f"لا يمكن حذف العميل «{current['customer_name'] or ''}» لأنّ له "
                                    f"{' و'.join(parts)}.")
            deleted = self.repository.delete(customer_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=customer_id)
            delete_record_attachments(tx, ENTITY, customer_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=customer_id, entity_label=ENTITY_LABEL,
                              record_label=current["customer_name"], before=current)


__all__ = ["CustomerService", "KIND_NAMES", "NAME_REQUIRED", "NAME_EXISTS", "REFERENCE_NAMES"]
