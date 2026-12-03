"""شاشة «الأعمال الإضافية للمشاريع»: الإضافة والتعديل والحذف، وحساب المشروع، وتبويباته.

* **الحقول كما في الجدول** (لا حقول جديدة): التاريخ (مطلوب؛ اليوم افتراضيًّا كـ ``Date()`` في الأكسس) ·
  المشروع (مطلوب) · العميل · القيمة (رقم أكبر من صفر) · البيان (150 حرفًا كما في الجدول).
* **العميل = عميل المشروع دائمًا** (كـ ``z2_AfterUpdate`` في الأكسس)، ويُقرأ من القاعدة داخل معاملة الحفظ
  — لا ممّا تعرضه الشاشة — فلا يُحفظ عمل إضافي على عميل غير صاحب المشروع.
* **حساب المشروع وكشفه** كما في كشف حساب المشروع المعتمد (``UnionCus`` للمشروع): القيمة + الإضافي − المدفوعات.
* **العمل على عدّة أجهزة:** صفّ المشروع يُقفل للمشاركة (``FOR SHARE``) أثناء الحفظ، فلا يُحذف المشروع من جهاز
  آخر في اللحظة نفسها؛ والتعديل والحذف بحماية التعديل المتزامن (``row_version``).
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``proj.extra_works.*``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, get_db
from app.repositories.extra_work_repository import ExtraWorkRepository
from app.repositories.project_repository import ProjectRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.customer_service import KIND_NAMES, KIND_TEXT
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.project_service import parse_number
from app.services.supplier_service import money

ENTITY = "biz.project_extra_works"
ENTITY_LABEL = "عمل إضافي"
PERM = "proj.extra_works"
DESCRIPTION_MAX = 150
DATE_REQUIRED = "التاريخ مطلوب."
PROJECT_REQUIRED = "اختر المشروع."
PROJECT_MISSING = "المشروع المختار غير موجود (ربما حُذف من جهاز آخر)."
AMOUNT_REQUIRED = "قيمة العمل الإضافي مطلوبة."
AMOUNT_POSITIVE = "قيمة العمل الإضافي يجب أن تكون أكبر من صفر."
AMOUNT_TITLE = "قيمة العمل الإضافي"


def _as_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    return value if isinstance(value, dt.date) else None


class ExtraWorkService:
    def __init__(self, db: Database | None = None, repository: ExtraWorkRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or ExtraWorkRepository(self.db)
        self.projects_repository = ProjectRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        out["amount"] = money(row.get("amount"))
        return out

    def list_works(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.list_works()]

    def get_work(self, work_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get_work(int(work_id)))

    def projects(self) -> list[dict[str, Any]]:
        """قائمة المشاريع مع عميل كلّ مشروع (لقائمة المشروع ونافذة البحث عنه)."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.projects()

    # ---- حساب المشروع ----------------------------------------------------------
    def project_account(self, project_id: int | None) -> dict[str, Any]:
        """قيمة المشروع، والأعمال الإضافية، والمدفوعات، والرصيد (القيمة + الإضافي − المدفوعات)."""
        PermissionService.require(f"{PERM}.view")
        row = self.repository.project_account(int(project_id)) if project_id else None
        if row is None:
            return {"project_id": None, "value": 0.0, "extra": 0.0, "paid": 0.0, "balance": 0.0,
                    "extra_count": 0, "payments_count": 0, "customer_extra_count": 0,
                    "customer_id": None, "customer_name": None, "project_full_name": None}
        value, extra, paid = money(row["value"]), money(row["extra"]), money(row["paid"])
        return {**row, "value": value, "extra": extra, "paid": paid, "balance": money(value + extra - paid),
                "extra_count": int(row["extra_count"] or 0), "payments_count": int(row["payments_count"] or 0),
                "customer_extra_count": int(row["customer_extra_count"] or 0)}

    def project_works(self, project_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.project_works(int(project_id), limit)]

    def customer_works(self, customer_id: int | None, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        if not customer_id:
            return []
        return [self._public(r) for r in self.repository.customer_works(int(customer_id), limit)]

    def project_payments(self, project_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.project_payments(int(project_id), limit)
        for row in rows:
            row["amount"] = money(row["amount"])
        return rows

    def project_statement(self, project_id: int) -> list[dict[str, Any]]:
        """كشف حساب المشروع (UnionCus للمشروع) — الكشف نفسه المبنيّ في شاشة المشاريع."""
        PermissionService.require(f"{PERM}.view")
        balance = 0.0
        rows = []
        for row in self.projects_repository.statement(int(project_id)):
            debit, credit = float(row["debit"] or 0), float(row["credit"] or 0)
            balance += debit - credit
            kind = row["kind"]
            description = (row.get("description") or "").strip()
            text = KIND_TEXT[kind] + description if kind != "cost" and description else KIND_NAMES[kind]
            cheque = (row.get("cheque_no") or "").strip()
            if cheque:
                text += f" — شيك/تحويل: {cheque}"
            rows.append({**row, "id": f"{kind}:{row['ref_id']}", "text": text,
                         "debit": money(debit), "credit": money(credit), "balance": money(balance)})
        return rows

    def overview(self) -> list[dict[str, Any]]:
        """كلّ الأعمال الإضافية (لتصدير Excel)."""
        return self.list_works()

    # ---- تجهيز البيانات ----------------------------------------------------
    @staticmethod
    def _clean(data: dict[str, Any]) -> dict[str, Any]:
        entry_date = _as_date(data.get("entry_date"))
        if entry_date is None:
            raise BusinessError(DATE_REQUIRED)
        try:
            project_id = int(data.get("project_id") or 0)
        except (TypeError, ValueError):
            project_id = 0
        if project_id <= 0:
            raise BusinessError(PROJECT_REQUIRED)
        amount = parse_number(data.get("amount"), AMOUNT_TITLE)
        if amount is None:
            raise BusinessError(AMOUNT_REQUIRED)
        if amount <= 0:
            raise BusinessError(AMOUNT_POSITIVE)
        description = (data.get("description") or "").strip()
        if len(description) > DESCRIPTION_MAX:
            raise BusinessError(f"البيان أطول من المسموح ({DESCRIPTION_MAX} حرفًا).")
        return {"entry_date": entry_date, "project_id": project_id, "amount": float(amount),
                "description": description or None}

    def _with_customer(self, tx, clean: dict[str, Any]) -> dict[str, Any]:  # noqa: ANN001 - Tx
        """العميل = عميل المشروع (من القاعدة)، وصفّ المشروع يُقفل للمشاركة حتى نهاية الحفظ."""
        project = tx.fetch_one("SELECT id, customer_id FROM biz.projects WHERE id = %s FOR SHARE",
                               [clean["project_id"]])
        if project is None:
            raise BusinessError(PROJECT_MISSING)
        return {**clean, "customer_id": int(project["customer_id"] or 0)}

    @staticmethod
    def _label(row: dict[str, Any] | None) -> str:
        row = row or {}
        return f"{row.get('project_name') or ''} — {money(row.get('amount')):,.2f}"

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def create_work(self, data: dict[str, Any]) -> int:
        PermissionService.require(f"{PERM}.create")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            clean = self._with_customer(tx, clean)
            work_id = self.repository.create(clean, ex=tx)
            after = self.repository.get_work(work_id, ex=tx)
            self.audit.record(tx, action="create", entity=ENTITY, entity_id=work_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(after), after=after)
        return work_id

    def update_work(self, work_id: int, data: dict[str, Any], expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        work_id = int(work_id)
        with self.db.atomic() as tx:
            current = self.repository.get_work(work_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=work_id)
            if current is None:
                raise BusinessError("العمل الإضافي غير موجود.")
            clean = self._with_customer(tx, clean)
            changed = self.repository.update(work_id, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=work_id)
            after = self.repository.get_work(work_id, ex=tx)
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=work_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(after), before=current, after=after)

    def delete_work(self, work_id: int, expected_version: int | None = None) -> None:
        """لا شيء يعتمد على العمل الإضافي في القاعدة، فيُحذف بعد التأكيد (كما في الأكسس)."""
        PermissionService.require(f"{PERM}.delete")
        work_id = int(work_id)
        with self.db.atomic() as tx:
            current = self.repository.get_work(work_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=work_id)
            if current is None:
                raise BusinessError("العمل الإضافي غير موجود.")
            deleted = self.repository.delete(work_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=work_id)
            delete_record_attachments(tx, ENTITY, work_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=work_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(current), before=current)


__all__ = ["ExtraWorkService", "AMOUNT_POSITIVE", "AMOUNT_REQUIRED", "DATE_REQUIRED", "PROJECT_MISSING",
           "PROJECT_REQUIRED"]
