"""شاشة «عقود مقاولي الباطن»: إضافة الفاتورة وتعديلها وحذفها مع بنودها، وحساب المقاول وكشفه.

* **الحقول كما في الجدولين** (لا حقول جديدة)؛ والقواعد من الأكسس (``SallesInvoice`` + ``InvoiceSALDAT subform``):
  - **رقم الفاتوره** في الشاشة هو ``id`` نفسه (ترقيم تلقائي)، و``inv_id`` النصّي = «0» كما في كلّ عقود الأكسس.
  - عند الحفظ (``CONFR`` ثم ``btnnew_Click``): «قم بإدخال التاريخ» · «يجب ادخال اسم المقاول» · «يجب ادخال نوع
    الدفع» · «يجب أن تحتوي الفاتورة على صنف واحدة فقط على الأقل»؛ ثم ``total`` = الإجمالى (مجموع البنود)
    و``t1`` = محفوظة.
  - **البند:** اسمه نصّ حرّ (``item_id`` نصّ حتى 180 حرفًا، إجباري في الجدول)، والكمية عشرية (``Double``) أكبر من
    الصفر، و**الإجمالي = الكمية × السعر** (عمود محسوب)، و**العميل = عميل المشروع** (``Cuspr``) عند اختيار المشروع.
  - «نقدى» يفتح رقم الشيك وقيمة الدفعة؛ و«أجل» لا دفعة له (تُفرَّغ).
  - المشروع على مستوى الرأس (مخفيّ في الأكسس) يُحفظ مع عميله في حقلي الرأس، ويُطبَّق في الشاشة على البنود التي
    تُضاف — كفاتورة الشراء المعتمدة.
* **حساب المقاول** بحساب «كشف حساب مقاول» في الأكسس (``HissapAgent``) — من ``contractor_repository`` حرفيًّا.
* كلّ عملية بصلاحيتها ``con.subcontracts.*``، وفي سجلّ التعديلات (والبنود قبل وبعد)، مع حماية التعديل المتزامن.
* **الكيان والصلاحية وصاحب الفاتورة والرسائل خصائص للصنف** — فترثها خدمة «حساب العمال»
  (``worker_account_service``) ويبقى الحساب والسلوك واحدًا.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, get_db
from app.repositories.contractor_repository import CASH, CREDIT, ContractorRepository
from app.repositories.subcontract_repository import CONTRACTOR_ACCOUNT, SubcontractRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.contractor_service import ContractorService
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.print_words import total_in_words
from app.services.project_service import parse_number
from app.services.supplier_service import money

ENTITY = "biz.contractor_invoices"
ENTITY_LABEL = "فاتورة مقاول"
PERM = "con.subcontracts"
INVOICE_TYPES = (CONTRACTOR_ACCOUNT,)       # «نوع الحركة»: «حساب مقاول» (الافتراضي في الأكسس)
PAYMENT_TYPES = (CREDIT, CASH)              # «أجل» (الافتراضي) و«نقدى»
ITEM_MAX = 180
CHEQUE_MAX = 120

DATE_REQUIRED = "قم بإدخال التاريخ"
CONTRACTOR_REQUIRED = "يجب ادخال اسم المقاول"
PAYMENT_REQUIRED = "يجب ادخال نوع الدفع"
LINES_REQUIRED = "يجب أن تحتوي الفاتورة على صنف واحدة فقط على الأقل"
ITEM_REQUIRED = "يجب ادخال اسم البند"
QUANTITY_REQUIRED = "يجب ادخال الكميه"
QUANTITY_POSITIVE = "يجب ادخال كميه اكبر من الصفر"
CONTRACTOR_MISSING = "المقاول المختار غير موجود (ربما حُذف من جهاز آخر)."


def _as_date(value: Any) -> dt.date | None:
    if value is None:
        return None
    return value.date() if isinstance(value, dt.datetime) else value


def _id(value: Any) -> int:
    """رقم مرجع (مشروع / وحدة / عميل): الفارغ = 0 كالقيمة الافتراضية في الجدولين."""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def line_item(value: Any) -> str:
    """اسم البند: نصّ حرّ إجباري حتى 180 حرفًا (``Sallesdata.item_id`` Text(180))."""
    text = " ".join(str(value or "").split())
    if not text:
        raise BusinessError(ITEM_REQUIRED)
    if len(text) > ITEM_MAX:
        raise BusinessError(f"اسم البند أطول من المسموح ({ITEM_MAX} حرفًا).")
    return text


def line_quantity(value: Any) -> float:
    """الكمية: رقم (يقبل الكسور كحقل ``Double`` في الأكسس) أكبر من الصفر."""
    if value is None or str(value).strip() == "":
        raise BusinessError(QUANTITY_REQUIRED)
    try:
        number = parse_number(value, "الكمية")
    except BusinessError as exc:
        if "بالسالب" in str(exc):
            raise BusinessError(QUANTITY_POSITIVE) from None
        raise
    if not number or number <= 0:
        raise BusinessError(QUANTITY_POSITIVE)
    return float(number)


def line_price(value: Any) -> float:
    return float(parse_number(value, "السعر") or 0)


def invoice_summary(lines: list[dict[str, Any]]) -> dict[str, Any]:
    """الإجمالى (= مجموع الكمية × السعر) وعدد البنود والمشاريع والعملاء."""
    total = sum(float(l.get("quantity") or 0) * float(l.get("price") or 0) for l in lines)
    return {"total": money(total), "lines": len(lines),
            "items": len({(l.get("item_name") or "").strip() for l in lines if (l.get("item_name") or "").strip()}),
            "projects": len({_id(l.get("project_id")) for l in lines if _id(l.get("project_id"))}),
            "customers": len({_id(l.get("customer_id")) for l in lines if _id(l.get("customer_id"))})}


def indicators(rows: list[dict[str, Any]], day: Any) -> dict[str, Any]:
    """عقود اليوم (بتاريخ الفاتورة المعروضة) وإجمالي العقود — من مجاميع البنود في قائمة التنقّل نفسها
    (فلا استعلام إضافيًّا عند فتح كلّ فاتورة)."""
    day = _as_date(day)
    today = [r for r in rows if day is not None and _as_date(r.get("invoice_date")) == day]
    return {"day_total": money(sum(float(r.get("lines_total") or 0) for r in today)), "day_count": len(today),
            "all_total": money(sum(float(r.get("lines_total") or 0) for r in rows)), "all_count": len(rows)}


class SubcontractService:
    # ما يتغيّر في «حساب العمال» (``WorkerAccountService``) ويبقى السلوك واحدًا:
    REPOSITORY = SubcontractRepository
    OWNER_REPOSITORY = ContractorRepository     # حساب صاحب الفاتورة (HissapAgent / UnionWorker)
    OWNER_SERVICE = ContractorService           # وكشفه
    ENTITY = ENTITY
    ENTITY_LABEL = ENTITY_LABEL
    PERM = PERM
    INVOICE_TYPES = INVOICE_TYPES
    OWNER_KEY = "contractor_id"
    OWNER_NAME = "contractor_name"
    OWNER_REQUIRED = CONTRACTOR_REQUIRED
    OWNER_MISSING = CONTRACTOR_MISSING
    NOT_FOUND = "الفاتورة غير موجودة."
    FOREIGN_LINE = "بند لا يتبع هذه الفاتورة."
    RECORD_LABEL = "فاتورة رقم {id} — {name}"

    def __init__(self, db: Database | None = None, repository: SubcontractRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or self.REPOSITORY(self.db)
        self.owners_repo = self.OWNER_REPOSITORY(self.db)
        # حساب المقاول وكشفه من خدمة المقاولين نفسها (HissapAgent) بصلاحية القراءة في هذه الشاشة.
        self.owner_service = self.OWNER_SERVICE(self.db, self.owners_repo, view_perm=self.PERM)
        self.contractors_repo, self.contractor_service = self.owners_repo, self.owner_service
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        out["invoice_date"] = _as_date(row.get("invoice_date"))
        out["lines_total"] = money(row.get("lines_total"))
        return out

    def list_invoices(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{self.PERM}.view")
        return [self._public(r) for r in self.repository.list_invoices()]

    def get_invoice(self, invoice_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{self.PERM}.view")
        return self._public(self.repository.get_invoice(int(invoice_id)))

    def amount_words(self, amount: Any) -> str:
        """«المبلغ بالحروف» للطباعة (تفقيط سند الصرف بعملة الشركة)."""
        PermissionService.require(f"{self.PERM}.view")
        return total_in_words(self.db, amount)

    def lines(self, invoice_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{self.PERM}.view")
        return self.repository.lines(int(invoice_id))

    def owners(self) -> list[dict[str, Any]]:
        """قائمة المقاولين (أو العمّال في الصنف الوارث)."""
        PermissionService.require(f"{self.PERM}.view")
        return self.repository.owners()

    contractors = owners

    def projects(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{self.PERM}.view")
        return self.repository.projects()

    def units(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{self.PERM}.view")
        return self.repository.units()

    def item_suggestions(self, owner_id: int | None) -> list[dict[str, Any]]:
        """بنود المقاول السابقة (الأحدث أوّلًا) مع آخر سعر لكلّ بند — للاقتراح ولنافذة F2."""
        PermissionService.require(f"{self.PERM}.view")
        if not owner_id:
            return []
        rows = self.repository.item_suggestions(int(owner_id))
        for i, row in enumerate(rows, 1):
            row["id"] = i
            row["last_date"] = _as_date(row.get("last_date"))
            row["last_price"] = money(row.get("last_price"))
        return rows

    # ---- حساب المقاول ------------------------------------------------------------
    def owner_account(self, owner_id: int | None) -> dict[str, Any]:
        """رصيد المقاول بحساب «كشف حساب مقاول» (``HissapAgent``) في استعلام واحد."""
        PermissionService.require(f"{self.PERM}.view")
        if not owner_id:
            return self.OWNER_SERVICE._account(None)
        return self.OWNER_SERVICE._account(self.owners_repo.account(int(owner_id)))

    def owner_statement(self, owner_id: int, project_id: int | None = None, date_from: Any = None,
                        date_to: Any = None) -> list[dict[str, Any]]:
        return self.owner_service.statement(int(owner_id), project_id, date_from, date_to)

    def statement_projects(self, owner_id: int) -> list[dict[str, Any]]:
        return self.owner_service.statement_projects(int(owner_id))

    contractor_account = owner_account
    contractor_statement = owner_statement

    def overview(self) -> list[dict[str, Any]]:
        """كلّ الفواتير بإجماليها وعدد بنودها (لتصدير Excel)."""
        return self.list_invoices()

    # ---- تجهيز البيانات ----------------------------------------------------
    def _clean(self, data: dict[str, Any], tx) -> dict[str, Any]:  # noqa: ANN001 - Tx
        clean: dict[str, Any] = {}
        day = _as_date(data.get("invoice_date"))
        if day is None:
            raise BusinessError(DATE_REQUIRED)
        clean["invoice_date"] = dt.datetime.combine(day, dt.time())
        if not data.get(self.OWNER_KEY):
            raise BusinessError(self.OWNER_REQUIRED)
        clean[self.OWNER_KEY] = int(data[self.OWNER_KEY])
        invoice_type = (data.get("invoice_type") or self.INVOICE_TYPES[0]).strip()
        if invoice_type not in self.INVOICE_TYPES:
            raise BusinessError("نوع الحركة غير صحيح.")
        clean["invoice_type"] = invoice_type
        payment = (data.get("payment_type") or "").strip()
        if payment not in PAYMENT_TYPES:
            raise BusinessError(PAYMENT_REQUIRED)
        clean["payment_type"] = payment
        if payment == CASH:
            cheque = (data.get("cheque_no") or "").strip()
            if len(cheque) > CHEQUE_MAX:
                raise BusinessError(f"رقم الشيك أطول من المسموح ({CHEQUE_MAX} حرفًا).")
            clean["cheque_no"] = cheque or None
            clean["amount_paid"] = float(parse_number(data.get("amount_paid"), "قيمة الدفعة") or 0)
        else:                                         # «أجل»: لا شيك ولا دفعة (يُقفلان في الأكسس)
            clean["cheque_no"], clean["amount_paid"] = None, 0.0
        if self.repository.HEAD_PROJECT:              # المشروع على مستوى الرأس ← عميله
            project_id = _id(data.get("project_id"))
            clean["project_id"] = project_id
            clean["customer_id"] = _id(self.repository.project_customer(project_id, ex=tx)) if project_id else 0
        return clean

    def _clean_lines(self, lines: list[dict[str, Any]], before: dict[int, dict[str, Any]],
                     tx) -> list[dict[str, Any]]:  # noqa: ANN001 - Tx
        if not lines:
            raise BusinessError(LINES_REQUIRED)
        out = []
        for line in lines:
            line_id = int(line["id"]) if line.get("id") else None
            project_id = _id(line.get("project_id"))
            old = before.get(line_id) if line_id else None
            if old is not None and _id(old.get("project_id")) == project_id:
                customer_id = _id(old.get("customer_id"))      # لم يتغيّر المشروع: يبقى العميل المحفوظ
            elif project_id:
                customer_id = _id(self.repository.project_customer(project_id, ex=tx))   # Cuspr
            else:
                customer_id = 0
            out.append({"id": line_id, "item_name": line_item(line.get("item_name")),
                        "quantity": line_quantity(line.get("quantity")), "price": line_price(line.get("price")),
                        "project_id": project_id, "customer_id": customer_id, "unit_id": _id(line.get("unit_id"))})
        return out

    def _sync_lines(self, tx, invoice_id: int, lines: list[dict[str, Any]],  # noqa: ANN001 - Tx
                    before: dict[int, dict[str, Any]]) -> None:
        """البنود تُحفظ مع الفاتورة: الجديدة تُضاف، والمعدَّلة تُحدَّث، والمحذوفة تُحذف (وما لم يتغيّر لا يُلمس)."""
        kept = {l["id"] for l in lines if l["id"] is not None}
        if kept - set(before):
            raise BusinessError(self.FOREIGN_LINE)
        for line_id in sorted(set(before) - kept):
            self.repository.delete_line(line_id, ex=tx)
        for line in lines:
            if line["id"] is None:
                self.repository.create_line(invoice_id, line, ex=tx)
                continue
            old = before[line["id"]]
            changed = ((old.get("item_name") or "") != line["item_name"]
                       or float(old.get("quantity") or 0) != line["quantity"]
                       or float(old.get("price") or 0) != line["price"]
                       or any(_id(old.get(k)) != line[k] for k in ("project_id", "customer_id", "unit_id")))
            if changed:
                self.repository.update_line(line["id"], line, ex=tx)

    @staticmethod
    def _audit_lines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        keys = ("id", "item_name", "quantity", "price", "total", "project_id", "customer_id", "unit_id")
        return [{k: r.get(k) for k in keys} for r in rows]

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def save_invoice(self, data: dict[str, Any], lines: list[dict[str, Any]], invoice_id: int | None = None,
                     expected_version: int | None = None) -> int:
        """يحفظ الفاتورة وبنودها في معاملة واحدة، ويُعيد رقمها."""
        creating = invoice_id is None
        PermissionService.require(f"{self.PERM}.{'create' if creating else 'edit'}")
        PermissionService.require(f"{self.PERM}.save")
        with self.db.atomic() as tx:
            current = None
            if not creating:
                invoice_id = int(invoice_id)
                current = self.repository.get_invoice(invoice_id, ex=tx, for_update=True)
                self.guard.check(tx, current, expected_version, entity=self.ENTITY, entity_id=invoice_id)
                if current is None:
                    raise BusinessError(self.NOT_FOUND)
            clean = self._clean(data, tx)
            if not self.repository.lock_owner(clean[self.OWNER_KEY], ex=tx):
                raise BusinessError(self.OWNER_MISSING)
            before_lines = [] if creating else self.repository.lines(invoice_id, ex=tx)
            before = {r["id"]: r for r in before_lines}
            clean_lines = self._clean_lines(lines, before, tx)
            # عند الحفظ كما في الأكسس: [total] = [txtdollar] (مجموع البنود) · chsave (t1) = True
            clean["net_total"] = invoice_summary(clean_lines)["total"]
            clean["is_saved"] = True
            if creating:
                clean["invoice_ref"] = "0"            # inv_id غير مستخدم (0 في كلّ عقود الأكسس)
                invoice_id = self.repository.create(clean, ex=tx)
            else:
                changed = self.repository.update(invoice_id, clean, ex=tx, expected_version=expected_version)
                self.guard.ensure(tx, changed, expected_version, entity=self.ENTITY, entity_id=invoice_id)
            self._sync_lines(tx, invoice_id, clean_lines, before)
            after = self.repository.get_invoice(invoice_id, ex=tx)
            after_lines = self.repository.lines(invoice_id, ex=tx)
            self.audit.record(tx, action="create" if creating else "update", entity=self.ENTITY,
                              entity_id=invoice_id, entity_label=self.ENTITY_LABEL,
                              record_label=self.RECORD_LABEL.format(id=invoice_id,
                                                                    name=after.get(self.OWNER_NAME) or ""),
                              before=current, after=after,
                              lines={self.repository.LINE_TABLE: {"before": self._audit_lines(before_lines),
                                                                  "after": self._audit_lines(after_lines)}})
        return int(invoice_id)

    def delete_invoice(self, invoice_id: int, expected_version: int | None = None) -> None:
        """يحذف الفاتورة وبنودها معها (العلاقة المتتالية كما في الأكسس)."""
        PermissionService.require(f"{self.PERM}.delete")
        invoice_id = int(invoice_id)
        with self.db.atomic() as tx:
            current = self.repository.get_invoice(invoice_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=self.ENTITY, entity_id=invoice_id)
            if current is None:
                raise BusinessError(self.NOT_FOUND)
            lines = self.repository.lines(invoice_id, ex=tx)
            deleted = self.repository.delete(invoice_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=self.ENTITY, entity_id=invoice_id)
            delete_record_attachments(tx, self.ENTITY, invoice_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=self.ENTITY, entity_id=invoice_id,
                              entity_label=self.ENTITY_LABEL,
                              record_label=self.RECORD_LABEL.format(id=invoice_id,
                                                                    name=current.get(self.OWNER_NAME) or ""),
                              before=current,
                              lines={self.repository.LINE_TABLE: {"before": self._audit_lines(lines),
                                                                  "after": []}})


__all__ = ["SubcontractService", "invoice_summary", "indicators", "line_item", "line_quantity", "line_price",
           "DATE_REQUIRED", "CONTRACTOR_REQUIRED", "PAYMENT_REQUIRED", "LINES_REQUIRED", "ITEM_REQUIRED",
           "QUANTITY_REQUIRED", "QUANTITY_POSITIVE", "CONTRACTOR_MISSING", "INVOICE_TYPES", "PAYMENT_TYPES"]
