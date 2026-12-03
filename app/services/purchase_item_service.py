"""شاشة «أصناف المشتريات»: الإضافة والتعديل والحذف، وحركة الصنف من فواتير الشراء.

* **الحقول كما في الجدول** (لا حقول جديدة): رقم الصنف ``serial_no`` (تلقائي = أكبر رقم + 1 كما في
  الأكسس) · اسم الصنف ``item_name`` (إجباري) · سعر الشراء ``wholesale_price`` (افتراضيًّا 0) ·
  ``item_code`` مخفيّ = رقم السجلّ (كما يفعل الأكسس بعد إدخال الاسم: ``[cd1] = [id]``) وهو فريد.
* **اسم الصنف لا يتكرّر** (تطوير: تنبيه فوري، ورسالة الأكسس نفسها عند الحفظ «هذا الصنف موجود بالفعل»).
* **حركة الصنف** = مجاميع بنود فواتير الشراء للصنف (انظر ``purchase_item_repository``)؛ والمتوسط =
  مجموع الإجمالي ÷ مجموع الكمية، وكلّ المبالغ تُقرَّب إلى منزلتين.
* **لا يُحذف صنف عليه بنود شراء** برسالة فيها العدد (في الأكسس: «هذا الصنف عليه حركات بيع او شراء فلا
  يمكن حذفه»)، والقاعدة تمنعه أيضًا بالعلاقة.
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``pur.purchase_items.*``، وحماية التعديل المتزامن.
"""

from __future__ import annotations

import re
from typing import Any

from app.database.db import Database, get_db
from app.repositories.purchase_item_repository import PurchaseItemRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService

ENTITY = "biz.purchase_items"
ENTITY_LABEL = "صنف مشتريات"
PERM = "pur.purchase_items"
MAX_NAME = 200
MAX_PRICE = 1e12
NAME_REQUIRED = "يجب إدخال اسم الصنف."
NAME_EXISTS = "هذا الصنف موجود بالفعل، يُرجى التعديل أو الرجوع."


def money(value: Any) -> float:
    return round(float(value or 0), 2)


def parse_price(text: Any) -> float:
    """نصّ سعر الشراء ← رقم (الفارغ = 0 كالقيمة الافتراضية في الأكسس). يقبل الأرقام العربية والفواصل."""
    if isinstance(text, (int, float)):
        value = float(text)
    else:
        raw = str(text or "").strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789."))
        raw = re.sub(r"[\s,،٬]", "", raw)
        if not raw:
            return 0.0
        try:
            value = float(raw)
        except ValueError:
            raise BusinessError("سعر الشراء يجب أن يكون رقمًا.") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise BusinessError("سعر الشراء يجب أن يكون رقمًا.")
    if value < 0:
        raise BusinessError("سعر الشراء لا يقلّ عن صفر.")
    if value > MAX_PRICE:
        raise BusinessError("سعر الشراء أكبر من المسموح.")
    return value


class PurchaseItemService:
    def __init__(self, db: Database | None = None, repository: PurchaseItemRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or PurchaseItemRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    def list_items(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.list_items()

    def get_item(self, item_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self.repository.get_item(int(item_id))

    def next_serial(self) -> int:
        """رقم الصنف الذي سيأخذه الصنف الجديد (يُحسب من جديد عند الحفظ)."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.next_serial()

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        """للتحقّق الفوري بجانب حقل الاسم."""
        if not (name or "").strip():
            return False
        found = self.repository.find_by_name(name.strip())
        return found is not None and found["id"] != exclude_id

    def lookup_rows(self) -> list[dict[str, Any]]:
        """صفوف نافذة البحث F1: بيانات الصنف + آخر سعر شراء."""
        PermissionService.require(f"{PERM}.view")
        last = {r["item_id"]: r for r in self.repository.movements()}
        return [{**item, "last_price": (last.get(item["id"]) or {}).get("last_price")}
                for item in self.repository.list_items()]

    # ---- حركة الصنف -------------------------------------------------------------
    @staticmethod
    def _movement(row: dict[str, Any] | None, all_total: float) -> dict[str, Any]:
        row = row or {}
        quantity = float(row.get("quantity") or 0)
        amount = float(row.get("amount") or 0)
        last_price = row.get("last_price")
        return {
            "quantity": int(quantity) if quantity == int(quantity) else quantity,
            "amount": money(amount),
            "average": money(amount / quantity) if quantity else 0.0,
            "min_price": None if row.get("min_price") is None else money(row["min_price"]),
            "max_price": None if row.get("max_price") is None else money(row["max_price"]),
            "last_price": None if last_price is None else money(last_price),
            "last_date": row.get("last_date"),
            "lines_count": int(row.get("lines_count") or 0),
            "invoices_count": int(row.get("invoices_count") or 0),
            "suppliers_count": int(row.get("suppliers_count") or 0),
            "projects_count": int(row.get("projects_count") or 0),
            "share": round(amount / all_total * 100, 1) if all_total else 0.0,
        }

    def movement_summary(self, item_id: int) -> dict[str, Any]:
        """إجمالي الكمية، وإجمالي القيمة ونسبتها من كلّ المشتريات، والمتوسط وحدّاه، وآخر سعر وتاريخه."""
        PermissionService.require(f"{PERM}.view")
        return self._movement(self.repository.movement(int(item_id)), self.repository.all_purchases_total())

    def item_invoices(self, item_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «آخر المشتريات» (آخر ``limit`` فاتورة، وNone = الكلّ): لكلّ فاتورة كمية الصنف، وسعره
        (المتوسط فيها)، وإجماليه، ومشاريعه."""
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.invoices(int(item_id), limit)
        for row in rows:
            quantity = float(row["quantity"] or 0)
            row["price"] = money(float(row["total"] or 0) / quantity) if quantity else money(row["min_price"])
            row["total"] = money(row["total"])
        return rows

    def by_supplier(self, item_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «حسب المورد»: آخر ``limit`` مورد اشتُري منهم الصنف (الأحدث شراءً أوّلًا)."""
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.by_supplier(int(item_id), limit)
        for row in rows:
            quantity = float(row["quantity"] or 0)
            row["price"] = money(float(row["total"] or 0) / quantity) if quantity else 0.0
            row["total"] = money(row["total"])
        return rows

    def by_project(self, item_id: int, limit: int | None = None) -> list[dict[str, Any]]:
        """تبويب «حسب المشروع»: آخر ``limit`` مشروع اشتُري له الصنف (الأحدث شراءً أوّلًا)."""
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.by_project(int(item_id), limit)
        for row in rows:
            row["total"] = money(row["total"])
        return rows

    def item_lines(self, item_id: int) -> list[dict[str, Any]]:
        """نافذة «حركة الصنف»: كلّ البنود بالتاريخ."""
        PermissionService.require(f"{PERM}.view")
        rows = self.repository.lines(int(item_id))
        for row in rows:
            row["total"] = money(row["total"])
        return rows

    def invoice_lines(self, invoice_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.invoice_lines(int(invoice_id))

    def overview(self) -> list[dict[str, Any]]:
        """كلّ الأصناف بحركتها (لتصدير Excel)."""
        PermissionService.require(f"{PERM}.view")
        all_total = self.repository.all_purchases_total()
        moves = {r["item_id"]: r for r in self.repository.movements()}
        return [{**item, **self._movement(moves.get(item["id"]), all_total)}
                for item in self.repository.list_items()]

    # ---- تجهيز البيانات ----------------------------------------------------
    @staticmethod
    def _clean(data: dict[str, Any]) -> dict[str, Any]:
        name = (data.get("item_name") or "").strip()
        if not name:
            raise BusinessError(NAME_REQUIRED)
        if len(name) > MAX_NAME:
            raise BusinessError(f"اسم الصنف أطول من المسموح ({MAX_NAME} حرفًا).")
        return {"item_name": name, "wholesale_price": parse_price(data.get("wholesale_price"))}

    def _check_name(self, tx, name: str, exclude_id: int | None) -> None:  # noqa: ANN001 - Tx
        found = self.repository.find_by_name(name, ex=tx)
        if found is not None and found["id"] != exclude_id:
            raise BusinessError(NAME_EXISTS)

    def _check_code(self, tx, code: str, item_id: int) -> None:  # noqa: ANN001 - Tx
        found = self.repository.find_by_code(code, ex=tx)
        if found is not None and found["id"] != item_id:
            raise BusinessError(NAME_EXISTS)          # كما في الأكسس: فشل الحفظ بالكود الفريد

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def create_item(self, data: dict[str, Any]) -> int:
        PermissionService.require(f"{PERM}.create")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.purchase_items IN SHARE ROW EXCLUSIVE MODE")   # الاسم والرقم بين الأجهزة
            self._check_name(tx, clean["item_name"], None)
            clean["serial_no"] = self.repository.next_serial(ex=tx)
            clean["id"] = self.repository.new_id(ex=tx)
            clean["item_code"] = str(clean["id"])     # كما في الأكسس: [cd1] = [id]
            self._check_code(tx, clean["item_code"], clean["id"])
            item_id = self.repository.create(clean, ex=tx)
            self.audit.record(tx, action="create", entity=ENTITY, entity_id=item_id, entity_label=ENTITY_LABEL,
                              record_label=clean["item_name"], after=self.repository.get_item(item_id, ex=tx))
        return item_id

    def update_item(self, item_id: int, data: dict[str, Any], expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        item_id = int(item_id)
        clean["item_code"] = str(item_id)              # كما في الأكسس بعد تعديل الاسم: [cd1] = [id]
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.purchase_items IN SHARE ROW EXCLUSIVE MODE")
            current = self.repository.get_item(item_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=item_id)
            if current is None:
                raise BusinessError("الصنف غير موجود.")
            self._check_name(tx, clean["item_name"], item_id)
            self._check_code(tx, clean["item_code"], item_id)
            changed = self.repository.update(item_id, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=item_id)
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=item_id, entity_label=ENTITY_LABEL,
                              record_label=clean["item_name"], before=current,
                              after=self.repository.get_item(item_id, ex=tx))

    def delete_item(self, item_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        item_id = int(item_id)
        with self.db.atomic() as tx:
            current = self.repository.get_item(item_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=item_id)
            if current is None:
                raise BusinessError("الصنف غير موجود.")
            refs = self.repository.references(item_id, ex=tx)
            if refs["lines"]:
                raise BusinessError(f"لا يمكن حذف الصنف «{current['item_name']}» لأنّه مستخدم في "
                                    f"{refs['lines']} بندًا في {refs['invoices']} فاتورة شراء.")
            deleted = self.repository.delete(item_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=item_id)
            delete_record_attachments(tx, ENTITY, item_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=item_id, entity_label=ENTITY_LABEL,
                              record_label=current["item_name"], before=current)


__all__ = ["PurchaseItemService", "parse_price", "money", "NAME_REQUIRED", "NAME_EXISTS"]
