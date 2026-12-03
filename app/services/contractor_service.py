"""شاشة «المقاولين» (تكويد المقاولين): الإضافة والتعديل والحذف، وحساب المقاول، وعقوده، ومدفوعاته، وكشف حسابه.

* **الحقول كما في الجدول** (لا حقول جديدة): الاسم (مطلوب) · رقم الهوية · الرخصة · الهاتف (رقم كما في الأكسس؛
  الفارغ = 0 ويظهر فارغًا) · الإيميل · العنوان. و``image_path`` لا تمسّه الشاشة (المرفقات في المرحلة 8-ب).
* **الاسم لا يتكرّر** (تطوير معتمد، كالعملاء): يُمنع التكرار عند الإضافة أو **عند تغيير الاسم** إلى اسم موجود،
  ويبقى حفظ سجلّ منقول دون تغيير اسمه ممكنًا. والفحص داخل قفل الجدول (عدّة أجهزة).
* **الحساب مطابق لـ «كشف حساب مقاول» في الأكسس (``HissapAgent``)** — انظر ``contractor_repository``.
* **لا يُحذف مقاول له عقود أو حركات بنك أو دفعات** (تطوير: الأكسس كان يحذفه دون فحص).
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``con.contractors.*``، وحماية التعديل المتزامن.
"""

from __future__ import annotations

import re
from typing import Any

from app.database.db import Database, get_db
from app.repositories.contractor_repository import ContractorRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money, parse_phone, phone_text

ENTITY = "biz.contractors"
ENTITY_LABEL = "مقاول"
PERM = "con.contractors"
MAX_LENGTHS = {"contractor_name": 120, "id_number": 100, "license_no": 100, "email": 200, "address": 200}
FIELD_TITLES = {"contractor_name": "اسم المقاول", "id_number": "رقم الهوية", "license_no": "الرخصة",
                "email": "الإيميل", "address": "العنوان"}
NAME_REQUIRED = "اسم المقاول مطلوب."
NAME_EXISTS = "اسم المقاول موجود من قبل."
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# أنواع حركات HissapAgent: العنوان في ملخّص الحساب = عمود «ty» في الأكسس، ونوع الحركة في الكشف = عمود «TYPE».
KIND_NAMES = {"credit_invoice": "حساب مقاولين أجل", "cash_invoice": "حساب مقاولين نقدي",
              "cash_paid": "تحصيل فواتير مقاولين نقدي", "bank": "مدفوعات البنك (شيكات)"}
KIND_TYPES = {"credit_invoice": "حساب مقاولين", "cash_invoice": "حساب مقاولين",
              "cash_paid": "تحصيل فواتير مقاولين نقدي", "bank": "مدفوعات"}
PAYMENT_KINDS = {"cash_paid": "سداد عقد نقدي", "bank": "شيك بنك"}

# ما يمنع الحذف (المفتاح في ``references``) ← كيف يُذكر في الرسالة.
REFERENCE_NAMES = {"invoices": "عقد", "bank": "حركة بنك", "payments": "دفعة مقاول"}


def _norm(name: Any) -> str:
    return (name or "").strip().lower()


class ContractorService:
    # الكيان والصلاحية والنصوص — يغيّرها صنف العمّال (``WorkerService``) ويبقى السلوك واحدًا.
    REPOSITORY = ContractorRepository
    ENTITY = ENTITY
    ENTITY_LABEL = ENTITY_LABEL
    PERM = PERM
    NAME_KEY = "contractor_name"
    MAX_LENGTHS = MAX_LENGTHS
    FIELD_TITLES = FIELD_TITLES
    NAME_REQUIRED = NAME_REQUIRED
    NAME_EXISTS = NAME_EXISTS
    NOT_FOUND = "المقاول غير موجود."
    DELETE_BLOCKED = "لا يمكن حذف المقاول «{name}» لأنّ له {parts}."
    KIND_NAMES = KIND_NAMES
    KIND_TYPES = KIND_TYPES
    PAYMENT_KINDS = PAYMENT_KINDS
    REFERENCE_NAMES = REFERENCE_NAMES
    CASH_PAID_REF = "عقد رقم {id}"                 # «رقم الشيك / العقد» لسداد النقدي في تبويب المدفوعات
    CASH_PAID_DESC = "سداد فاتورة مقاولين نقدي"

    def __init__(self, db: Database | None = None, repository: ContractorRepository | None = None,
                 audit: AuditService | None = None, view_perm: str | None = None) -> None:
        self.db = db or get_db()
        # صلاحية القراءة: صلاحية الشاشة افتراضيًّا؛ وشاشة عقود مقاولي الباطن تقرأ الحساب والكشف بصلاحيتها.
        self.view_perm = view_perm or self.PERM
        self.repository = repository or self.REPOSITORY(self.db)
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

    def list_contractors(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{self.view_perm}.view")
        return [self._public(r) for r in self.repository.list_contractors()]

    def get_contractor(self, contractor_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{self.view_perm}.view")
        return self._public(self.repository.get_contractor(int(contractor_id)))

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        """للتحقّق الفوري: هل يتعارض هذا الاسم؟ (في التعديل: فقط إن تغيّر الاسم عن المحفوظ)."""
        if not (name or "").strip():
            return False
        if exclude_id is not None:
            current = self.repository.get_contractor(int(exclude_id))
            if current is not None and _norm(current[self.NAME_KEY]) == _norm(name):
                return False
        return any(r["id"] != exclude_id for r in self.repository.find_by_name(name.strip()))

    # ---- الحساب ---------------------------------------------------------------
    @staticmethod
    def _account(row: dict[str, Any] | None) -> dict[str, Any]:
        """البطاقات من مجاميع HissapAgent: المدين (أجل + نقدي)، والدائن (سداد النقدي + الشيكات)، والرصيد."""
        row = row or {}
        credit_debit, cash_debit = money(row.get("credit_debit")), money(row.get("cash_debit"))
        cash_paid, bank_paid = money(row.get("cash_paid")), money(row.get("bank_paid"))
        debit = money(float(row.get("credit_debit") or 0) + float(row.get("cash_debit") or 0))
        credit = money(float(row.get("cash_paid") or 0) + float(row.get("bank_paid") or 0))
        lines = int(row.get("credit_lines") or 0) + int(row.get("cash_lines") or 0)
        if "lines_count" in row:
            lines = int(row.get("lines_count") or 0)
        return {"credit_debit": credit_debit, "cash_debit": cash_debit, "debit": debit,
                "cash_paid": cash_paid, "bank_paid": bank_paid, "credit": credit,
                "balance": money(float(row.get("credit_debit") or 0) + float(row.get("cash_debit") or 0)
                                 - float(row.get("cash_paid") or 0) - float(row.get("bank_paid") or 0)),
                "lines_count": lines, "invoices_count": int(row.get("invoices_count") or 0),
                "cash_paid_count": int(row.get("cash_paid_count") or 0),
                "bank_count": int(row.get("bank_count") or 0)}

    def account_summary(self, contractor_id: int) -> dict[str, Any]:
        """البطاقات، وملخّص الحساب (حسب نوع الحركة)، وأعداد التبويبات — في استعلام واحد."""
        PermissionService.require(f"{self.view_perm}.view")
        row = self.repository.account(int(contractor_id))
        out = self._account(row)
        out["payments_count"] = out["cash_paid_count"] + out["bank_count"]
        out["groups_count"] = int(row.get("groups_count") or 0)
        out["breakdown"] = [
            {"id": "credit_invoice", "title": self.KIND_NAMES["credit_invoice"],
             "count": int(row["credit_lines"]), "invoices": int(row["credit_invoices"]),
             "debit": money(row["credit_debit"]), "credit": 0.0, "last_date": row["credit_last"]},
            {"id": "cash_invoice", "title": self.KIND_NAMES["cash_invoice"],
             "count": int(row["cash_lines"]), "invoices": int(row["cash_invoices"]),
             "debit": money(row["cash_debit"]), "credit": 0.0, "last_date": row["cash_last"]},
            {"id": "cash_paid", "title": self.KIND_NAMES["cash_paid"],
             "count": int(row["cash_paid_count"]), "invoices": int(row["cash_paid_count"]),
             "debit": 0.0, "credit": money(row["cash_paid"]), "last_date": row["cash_paid_last"]},
            {"id": "bank", "title": self.KIND_NAMES["bank"],
             "count": int(row["bank_count"]), "invoices": None,
             "debit": 0.0, "credit": money(row["bank_paid"]), "last_date": row["bank_last"]},
        ]
        return out

    def invoices(self, contractor_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «عقود المقاول»: رأس كلّ عقد ومجموع بنوده ومشاريعها — الأحدث أوّلًا."""
        PermissionService.require(f"{self.view_perm}.view")
        rows = self.repository.invoices(int(contractor_id), limit)
        for row in rows:
            row["lines_total"] = money(row["lines_total"])
            row["amount_paid"] = money(row["amount_paid"])
            row["projects"] = row.get("projects") or "—"
        return rows

    def invoice_lines(self, invoice_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{self.view_perm}.view")
        return self.repository.invoice_lines(int(invoice_id))

    def payments(self, contractor_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «المدفوعات»: الشيكات وسداد العقود النقدية — الأحدث أوّلًا."""
        PermissionService.require(f"{self.view_perm}.view")
        rows = self.repository.payments(int(contractor_id), limit)
        for row in rows:
            row["amount"] = money(row["amount"])
            row["kind_name"] = self.PAYMENT_KINDS[row["kind"]]
            if row["kind"] == "cash_paid":
                row["cheque_no"] = self.CASH_PAID_REF.format(id=row["ref_id"])
                row["project_name"] = "—"
                row["description"] = self.CASH_PAID_DESC.format(id=row["ref_id"])
        return rows

    def by_project(self, contractor_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «حسب المشروع» (HissapAgent مصفّى بالمشروع كتصفية RepAgent)."""
        PermissionService.require(f"{self.view_perm}.view")
        rows = self.repository.by_project(int(contractor_id), limit)
        for row in rows:
            for key in ("debit", "credit", "balance"):
                row[key] = money(row[key])
        return rows

    def statement(self, contractor_id: int, project_id: int | None = None, date_from: Any = None,
                  date_to: Any = None) -> list[dict[str, Any]]:
        """كشف الحساب: حركات HissapAgent بالتاريخ (بأعمدة تقرير RepAgent) مع الرصيد التراكمي."""
        PermissionService.require(f"{self.view_perm}.view")
        balance = 0.0
        rows = []
        for row in self.repository.statement(int(contractor_id), project_id, date_from, date_to):
            debit, credit = float(row["debit"] or 0), float(row["credit"] or 0)
            balance += debit - credit
            kind = row["kind"]
            text = (row.get("item_name") or "").strip()
            description = (row.get("description") or "").strip()
            if description:
                text = f"{text} — {description}" if text else description
            invoice_line = kind in ("credit_invoice", "cash_invoice")
            rows.append({**row, "id": f"{kind}:{row['ref_id']}:{row['line_id']}",
                         "type_name": self.KIND_TYPES[kind], "ty": self.KIND_NAMES[kind], "text": text,
                         "quantity": row["quantity"] if invoice_line else None,
                         "price": row["price"] if invoice_line else None,
                         "project_name": row["project_name"] if kind != "cash_paid" else "—",
                         "debit": money(debit), "credit": money(credit), "balance": money(balance)})
        return rows

    def statement_projects(self, contractor_id: int) -> list[dict[str, Any]]:
        """المشاريع التي فيها حركات للمقاول (لقائمة التصفية في كشف الحساب)."""
        return self.by_project(contractor_id)

    def overview(self) -> list[dict[str, Any]]:
        """كلّ المقاولين مع حساباتهم (لتصدير Excel)."""
        PermissionService.require(f"{self.view_perm}.view")
        accounts = {r["contractor_id"]: self._account(r) for r in self.repository.accounts()}
        return [{**self._public(c), **accounts.get(c["id"], self._account(None))}
                for c in self.repository.list_contractors()]

    # ---- تجهيز البيانات ----------------------------------------------------
    def _clean(self, data: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for key, limit in self.MAX_LENGTHS.items():
            value = (data.get(key) or "").strip()
            if len(value) > limit:
                raise BusinessError(f"{self.FIELD_TITLES[key]} أطول من المسموح ({limit} حرفًا).")
            clean[key] = value or None
        if not clean[self.NAME_KEY]:
            raise BusinessError(self.NAME_REQUIRED)
        if clean["email"] and not _EMAIL.match(clean["email"]):
            raise BusinessError("صيغة الإيميل غير صحيحة (مثال: name@example.com).")
        clean["phone"] = parse_phone(data.get("phone"))
        return clean

    def _check_name(self, tx, name: str, current: dict[str, Any] | None) -> None:  # noqa: ANN001 - Tx
        if current is not None and _norm(current[self.NAME_KEY]) == _norm(name):
            return                                   # الاسم لم يتغيّر
        exclude = current["id"] if current is not None else None
        if any(r["id"] != exclude for r in self.repository.find_by_name(name, ex=tx)):
            raise BusinessError(self.NAME_EXISTS)

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def _lock_names(self, tx) -> None:  # noqa: ANN001 - Tx
        """الاسم لا يتكرّر بين الأجهزة: قفل الجدول أثناء الفحص والكتابة."""
        tx.execute(f"LOCK TABLE {self.repository.OWNER_TABLE} IN SHARE ROW EXCLUSIVE MODE")

    def create_contractor(self, data: dict[str, Any]) -> int:
        PermissionService.require(f"{self.PERM}.create")
        PermissionService.require(f"{self.PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            self._lock_names(tx)
            self._check_name(tx, clean[self.NAME_KEY], None)
            contractor_id = self.repository.create(clean, ex=tx)
            self.audit.record(tx, action="create", entity=self.ENTITY, entity_id=contractor_id,
                              entity_label=self.ENTITY_LABEL, record_label=clean[self.NAME_KEY],
                              after=self.repository.get_contractor(contractor_id, ex=tx))
        return contractor_id

    def update_contractor(self, contractor_id: int, data: dict[str, Any],
                          expected_version: int | None = None) -> None:
        PermissionService.require(f"{self.PERM}.edit")
        PermissionService.require(f"{self.PERM}.save")
        clean = self._clean(data)
        contractor_id = int(contractor_id)
        with self.db.atomic() as tx:
            self._lock_names(tx)
            current = self.repository.get_contractor(contractor_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=self.ENTITY, entity_id=contractor_id)
            if current is None:
                raise BusinessError(self.NOT_FOUND)
            self._check_name(tx, clean[self.NAME_KEY], current)
            changed = self.repository.update(contractor_id, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=self.ENTITY, entity_id=contractor_id)
            self.audit.record(tx, action="update", entity=self.ENTITY, entity_id=contractor_id,
                              entity_label=self.ENTITY_LABEL, record_label=clean[self.NAME_KEY], before=current,
                              after=self.repository.get_contractor(contractor_id, ex=tx))

    def delete_contractor(self, contractor_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{self.PERM}.delete")
        contractor_id = int(contractor_id)
        with self.db.atomic() as tx:
            current = self.repository.get_contractor(contractor_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=self.ENTITY, entity_id=contractor_id)
            if current is None:
                raise BusinessError(self.NOT_FOUND)
            refs = self.repository.references(contractor_id, ex=tx)
            parts = [f"{refs[k]} {title}" for k, title in self.REFERENCE_NAMES.items() if refs[k]]
            if parts:
                raise BusinessError(self.DELETE_BLOCKED.format(name=current[self.NAME_KEY] or "",
                                                               parts=" و".join(parts)))
            deleted = self.repository.delete(contractor_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=self.ENTITY, entity_id=contractor_id)
            delete_record_attachments(tx, self.ENTITY, contractor_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=self.ENTITY, entity_id=contractor_id,
                              entity_label=self.ENTITY_LABEL, record_label=current[self.NAME_KEY], before=current)


__all__ = ["ContractorService", "KIND_NAMES", "NAME_EXISTS", "NAME_REQUIRED", "REFERENCE_NAMES"]
