"""شاشة «المشتريات» (فاتورة شراء): إضافة الفاتورة وتعديلها وحذفها مع بنودها، والمؤشّرات، وحساب المورد.

* **الحقول كما في الجدولين** (لا حقول جديدة)؛ والقواعد من الأكسس (``PurInvoice`` + ``Invoice Pur subform``):
  - **رقم الفاتورة** افتراضيًّا = أكبر رقم + 1 (أو 1)؛ وتطوير معتمد: لا يتكرّر (تنبيه فوري، ومنع عند الحفظ).
  - عند الحفظ (``CONFR`` ثم ``btnnew_Click``): «يجب ادخال رقم الفاتوره» · «يجب ادخال تاريخ الفاتوره»
    · «يجب ادخال إسم المزود» · «يجب ادخال نوع الدفع» · «يجب أن تحتوي الفاتورة على صنف واحدة فقط على الأقل»؛
    ثم ``DiscountQ`` = الضريبة المخفية (0) و``total`` = إجمالي البنود و``t1`` = محفوظة.
  - **البند:** الكمية عدد صحيح (``Long``): «يجب ادخال الكميه» و«يجب ادخال كميه اكبر من الصفر»؛
    و**الإجمالي = الكمية × السعر** (عمود محسوب)؛ و**العميل = عميل المشروع** (``Cuspr``) عند اختيار المشروع.
  - **المشروع على مستوى الرأس** (``TypeShop``) يملأ عميل الرأس (``z11``) كما في الأكسس؛ وفي الشاشة المطوَّرة
    يُطبَّق مشروع الرأس ووحدته على الأصناف التي تُضاف، ويبقى لكلّ بند مشروعه وعميله ووحدته (قرار المستخدم).
  - «نقدى» يفتح رقم الشيك وقيمة الدفعة؛ و«أجل» لا دفعة له (تُفرَّغ).
* **حساب المورد** بحساب «كشف حساب مورد» في الأكسس (``HissapRes``) — من ``supplier_repository``.
* كلّ عملية بصلاحيتها ``pur.purchase_invoice.*``، وفي سجلّ التعديلات (والبنود قبل وبعد)، مع حماية التعديل المتزامن.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, get_db
from app.repositories.purchase_invoice_repository import PURCHASE, PurchaseInvoiceRepository
from app.repositories.receipt_repository import ReceiptRepository
from app.repositories.supplier_repository import CASH, CREDIT, SupplierRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.project_service import parse_number
from app.services.receipt_service import DEFAULT_CURRENCY
from app.services.supplier_service import account_totals, money, statement_rows
from app.services.tafqit import amount_in_words

ENTITY = "biz.purchase_invoices"
ENTITY_LABEL = "فاتورة شراء"
PERM = "pur.purchase_invoice"
INVOICE_TYPES = (PURCHASE,)                 # قائمة «نوع الفاتوره» في الأكسس: «مشتريات» فقط
PAYMENT_TYPES = (CREDIT, CASH)              # «أجل» (الافتراضي) و«نقدى»
MAX_LENGTHS = {"notes": 150, "cheque_no": 120}

NUMBER_REQUIRED = "يجب ادخال رقم الفاتوره"
DATE_REQUIRED = "يجب ادخال تاريخ الفاتوره"
SUPPLIER_REQUIRED = "يجب ادخال إسم المزود"
PAYMENT_REQUIRED = "يجب ادخال نوع الدفع"
LINES_REQUIRED = "يجب أن تحتوي الفاتورة على صنف واحدة فقط على الأقل"
QUANTITY_REQUIRED = "يجب ادخال الكميه"
QUANTITY_POSITIVE = "يجب ادخال كميه اكبر من الصفر"
ITEM_REQUIRED = "اختر الصنف."
NUMBER_EXISTS = "رقم الفاتورة {no} مستخدم في فاتورة أخرى."


def _as_date(value: Any) -> dt.date | None:
    if value is None:
        return None
    return value.date() if isinstance(value, dt.datetime) else value


def _id(value: Any) -> int:
    """رقم مرجع (مشروع / وحدة / عميل): الفارغ = 0 كالقيمة الافتراضية في جدول البنود."""
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def line_quantity(value: Any) -> int:
    """الكمية: عدد صحيح أكبر من الصفر (رسائل النموذج الفرعي في الأكسس)."""
    if value is None or str(value).strip() == "":
        raise BusinessError(QUANTITY_REQUIRED)
    try:
        number = parse_number(value, "الكمية", integer=True)
    except BusinessError as exc:
        if "بالسالب" in str(exc):
            raise BusinessError(QUANTITY_POSITIVE) from None
        raise
    if not number or number <= 0:
        raise BusinessError(QUANTITY_POSITIVE)
    return int(number)


def line_price(value: Any) -> float:
    number = parse_number(value, "سعر الشراء")
    return float(number or 0)


def invoice_summary(lines: list[dict[str, Any]]) -> dict[str, Any]:
    """إجمالي الفاتورة (= مجموع الكمية × السعر) وعدد البنود والأصناف والمشاريع والعملاء."""
    total = sum(float(l.get("quantity") or 0) * float(l.get("price") or 0) for l in lines)
    return {"total": money(total), "lines": len(lines),
            "items": len({l.get("item_id") for l in lines if l.get("item_id")}),
            "projects": len({_id(l.get("project_id")) for l in lines if _id(l.get("project_id"))}),
            "customers": len({_id(l.get("customer_id")) for l in lines if _id(l.get("customer_id"))})}


class PurchaseInvoiceService:
    def __init__(self, db: Database | None = None, repository: PurchaseInvoiceRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or PurchaseInvoiceRepository(self.db)
        self.suppliers_repo = SupplierRepository(self.db)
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
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.list_invoices()]

    def get_invoice(self, invoice_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get_invoice(int(invoice_id)))

    def lines(self, invoice_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.lines(int(invoice_id))

    def amount_words(self, amount: Any) -> str:
        """«المبلغ بالحروف» للطباعة: تفقيط سند الصرف نفسه (``NoToTxt``) بعملة الشركة (``company_info``)."""
        PermissionService.require(f"{PERM}.view")
        row = ReceiptRepository(self.db).currency() or {}
        return amount_in_words(float(amount or 0), row.get("currency_name_1") or DEFAULT_CURRENCY[0],
                               row.get("currency_name_2") or DEFAULT_CURRENCY[1]).strip()

    def suppliers(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.suppliers()

    def items(self) -> list[dict[str, Any]]:
        """أصناف المشتريات للبحث: آخر سعر شراء للصنف (يُقترح سعرًا للبند) وعدد مرّات شرائه."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.items()

    def projects(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.projects()

    def units(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.units()

    def next_number(self) -> int:
        return self.repository.next_number()

    def number_taken(self, invoice_no: Any, exclude_id: int | None = None) -> bool:
        """للتحقّق الفوري: هل رقم الفاتورة مستخدم في فاتورة أخرى؟"""
        try:
            number = parse_number(invoice_no, "رقم الفاتورة", integer=True)
        except BusinessError:
            return False
        if not number:
            return False
        return any(r["id"] != exclude_id for r in self.repository.find_by_number(number))

    # ---- المؤشّرات وحساب المورد -------------------------------------------------
    def indicators(self, day: Any) -> dict[str, Any]:
        """المشتريات اليومية (بتاريخ الفاتورة المعروضة) والإجمالية، ومثلهما للمرتجع (``DSum(total)``)."""
        PermissionService.require(f"{PERM}.view")
        row = self.repository.indicators(_as_date(day)) or {}
        out = {k: money(row.get(k)) for k in ("day_total", "all_total", "return_day", "return_all")}
        out.update({k: int(row.get(k) or 0) for k in ("day_count", "all_count", "return_count")})
        return out

    def supplier_account(self, supplier_id: int | None) -> dict[str, Any]:
        """رصيد المورد بحساب «كشف حساب مورد» (``HissapRes``): المشتريات − المدفوعات."""
        PermissionService.require(f"{PERM}.view")
        if not supplier_id:
            return account_totals(None)
        return account_totals(self.suppliers_repo.account(int(supplier_id)))

    def supplier_statement(self, supplier_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return statement_rows(self.suppliers_repo.statement(int(supplier_id)))

    def overview(self) -> list[dict[str, Any]]:
        """كلّ الفواتير المحفوظة بإجماليها وعدد بنودها (لتصدير Excel)."""
        return self.list_invoices()

    # ---- تجهيز البيانات ----------------------------------------------------
    def _clean(self, data: dict[str, Any], tx) -> dict[str, Any]:  # noqa: ANN001 - Tx
        clean: dict[str, Any] = {}
        for key, limit in MAX_LENGTHS.items():
            value = (data.get(key) or "").strip()
            if len(value) > limit:
                title = "الملاحظات" if key == "notes" else "رقم الشيك"
                raise BusinessError(f"{title} أطول من المسموح ({limit} حرفًا).")
            clean[key] = value or None
        if str(data.get("invoice_no") or "").strip() == "":
            raise BusinessError(NUMBER_REQUIRED)
        number = parse_number(data.get("invoice_no"), "رقم الفاتورة", integer=True)
        if not number:
            raise BusinessError("رقم الفاتورة عدد صحيح أكبر من صفر.")
        clean["invoice_no"] = number
        day = _as_date(data.get("invoice_date"))
        if day is None:
            raise BusinessError(DATE_REQUIRED)
        clean["invoice_date"] = dt.datetime.combine(day, dt.time())
        if not data.get("supplier_id"):
            raise BusinessError(SUPPLIER_REQUIRED)
        clean["supplier_id"] = int(data["supplier_id"])
        invoice_type = (data.get("invoice_type") or PURCHASE).strip()
        if invoice_type not in INVOICE_TYPES:
            raise BusinessError("نوع الفاتورة غير صحيح.")
        clean["invoice_type"] = invoice_type
        payment = (data.get("payment_type") or "").strip()
        if payment not in PAYMENT_TYPES:
            raise BusinessError(PAYMENT_REQUIRED)
        clean["payment_type"] = payment
        if payment == CASH:
            clean["amount_paid"] = float(parse_number(data.get("amount_paid"), "قيمة الدفعة") or 0)
        else:                                         # «أجل»: لا شيك ولا دفعة (يُقفلان في الأكسس)
            clean["cheque_no"], clean["amount_paid"] = None, 0.0
        project_id = _id(data.get("project_id"))      # المشروع على مستوى الرأس (TypeShop) ← عميله (z11)
        clean["project_id"] = project_id or None
        clean["customer_id"] = _id(self.repository.project_customer(project_id, ex=tx)) if project_id else 0
        return clean

    def _clean_lines(self, lines: list[dict[str, Any]], before: dict[int, dict[str, Any]],
                     tx) -> list[dict[str, Any]]:  # noqa: ANN001 - Tx
        if not lines:
            raise BusinessError(LINES_REQUIRED)
        out = []
        for line in lines:
            if not line.get("item_id"):
                raise BusinessError(ITEM_REQUIRED)
            line_id = int(line["id"]) if line.get("id") else None
            project_id = _id(line.get("project_id"))
            old = before.get(line_id) if line_id else None
            if old is not None and _id(old.get("project_id")) == project_id:
                customer_id = _id(old.get("customer_id"))      # لم يتغيّر المشروع: يبقى العميل المحفوظ
            elif project_id:
                customer_id = _id(self.repository.project_customer(project_id, ex=tx))   # Cuspr
            else:
                customer_id = 0
            out.append({"id": line_id, "item_id": int(line["item_id"]), "quantity": line_quantity(line.get("quantity")),
                        "price": line_price(line.get("price")), "project_id": project_id,
                        "customer_id": customer_id, "unit_id": _id(line.get("unit_id"))})
        return out

    def _check_number(self, tx, number: int, invoice_id: int | None) -> None:  # noqa: ANN001 - Tx
        if any(r["id"] != invoice_id for r in self.repository.find_by_number(number, ex=tx)):
            raise BusinessError(NUMBER_EXISTS.format(no=number))

    def _sync_lines(self, tx, invoice_id: int, lines: list[dict[str, Any]],  # noqa: ANN001 - Tx
                    before: dict[int, dict[str, Any]]) -> None:
        """البنود تُحفظ مع الفاتورة: الجديدة تُضاف، والمعدَّلة تُحدَّث، والمحذوفة تُحذف."""
        kept = {l["id"] for l in lines if l["id"] is not None}
        if kept - set(before):
            raise BusinessError("بند لا يتبع هذه الفاتورة.")
        for line_id in sorted(set(before) - kept):
            self.repository.delete_line(line_id, ex=tx)
        keys = ("item_id", "quantity", "price", "project_id", "customer_id", "unit_id")
        for line in lines:
            if line["id"] is None:
                self.repository.create_line(invoice_id, line, ex=tx)
            else:
                old = before[line["id"]]
                if any((old.get(k) if k in ("quantity", "price", "item_id") else _id(old.get(k))) != line[k]
                       for k in keys):
                    self.repository.update_line(line["id"], line, ex=tx)

    @staticmethod
    def _audit_lines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        keys = ("id", "item_id", "item_name", "quantity", "price", "total", "project_id", "customer_id", "unit_id")
        return [{k: r.get(k) for k in keys} for r in rows]

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def save_invoice(self, data: dict[str, Any], lines: list[dict[str, Any]], invoice_id: int | None = None,
                     expected_version: int | None = None) -> int:
        """يحفظ الفاتورة وبنودها في معاملة واحدة، ويُعيد رقمها."""
        creating = invoice_id is None
        PermissionService.require(f"{PERM}.{'create' if creating else 'edit'}")
        PermissionService.require(f"{PERM}.save")
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.purchase_invoices IN SHARE ROW EXCLUSIVE MODE")   # الرقم لا يتكرّر بين الأجهزة
            current = None
            if not creating:
                invoice_id = int(invoice_id)
                current = self.repository.get_invoice(invoice_id, ex=tx, for_update=True)
                self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=invoice_id)
                if current is None:
                    raise BusinessError("الفاتورة غير موجودة.")
            clean = self._clean(data, tx)
            self._check_number(tx, clean["invoice_no"], invoice_id)
            before_lines = [] if creating else self.repository.lines(invoice_id, ex=tx)
            before = {r["id"]: r for r in before_lines}
            clean_lines = self._clean_lines(lines, before, tx)
            # عند الحفظ كما في الأكسس: [DiscountQ] = [darQ] (0) · [total] = [txtdollar] (إجمالي البنود) · t1 = True
            clean["net_total"] = invoice_summary(clean_lines)["total"]
            clean["discount_value"] = 0.0
            clean["is_saved"] = True
            if creating:
                clean["invoice_ref"] = "0"            # inv_id غير مستخدم (0 في كلّ فواتير الأكسس)
                invoice_id = self.repository.create(clean, ex=tx)
            else:
                changed = self.repository.update(invoice_id, clean, ex=tx, expected_version=expected_version)
                self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=invoice_id)
            self._sync_lines(tx, invoice_id, clean_lines, before)
            after = self.repository.get_invoice(invoice_id, ex=tx)
            after_lines = self.repository.lines(invoice_id, ex=tx)
            self.audit.record(tx, action="create" if creating else "update", entity=ENTITY, entity_id=invoice_id,
                              entity_label=ENTITY_LABEL,
                              record_label=f"فاتورة رقم {clean['invoice_no']} — {after.get('supplier_name') or ''}",
                              before=current, after=after,
                              lines={"biz.purchase_invoice_lines": {"before": self._audit_lines(before_lines),
                                                                    "after": self._audit_lines(after_lines)}})
        return int(invoice_id)

    def delete_invoice(self, invoice_id: int, expected_version: int | None = None) -> None:
        """يحذف الفاتورة وبنودها معها (العلاقة المتتالية كما في الأكسس)."""
        PermissionService.require(f"{PERM}.delete")
        invoice_id = int(invoice_id)
        with self.db.atomic() as tx:
            current = self.repository.get_invoice(invoice_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=invoice_id)
            if current is None:
                raise BusinessError("الفاتورة غير موجودة.")
            lines = self.repository.lines(invoice_id, ex=tx)
            deleted = self.repository.delete(invoice_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=invoice_id)
            delete_record_attachments(tx, ENTITY, invoice_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=invoice_id, entity_label=ENTITY_LABEL,
                              record_label=f"فاتورة رقم {current['invoice_no']} — {current.get('supplier_name') or ''}",
                              before=current,
                              lines={"biz.purchase_invoice_lines": {"before": self._audit_lines(lines), "after": []}})


__all__ = ["PurchaseInvoiceService", "invoice_summary", "line_quantity", "line_price", "NUMBER_REQUIRED",
           "DATE_REQUIRED", "SUPPLIER_REQUIRED", "PAYMENT_REQUIRED", "LINES_REQUIRED", "QUANTITY_REQUIRED",
           "QUANTITY_POSITIVE", "NUMBER_EXISTS", "INVOICE_TYPES", "PAYMENT_TYPES"]
