"""شاشة «المشاريع»: إضافة المشروع وتعديله وحذفه مع وحداته، وكروت المشروع، وكشف حسابه.

* **الحقول كما في الجدول** (لا حقول جديدة)؛ والقواعد من الأكسس (``Fproject``):
  - **رقم المشروع** افتراضيًّا = أكبر رقم + 1 (أو 1)، ويُعدَّل، ولا يتكرّر (فهرس فريد في الأكسس والقاعدة):
    «هذا المشروع موجود من قبل».
  - **الاسم الكامل** ``project_full_name`` = «رقم المشروع - اسم المشروع» (``z10 = z1 & " - " & z2``).
  - **المدّة** = ``DateDiff("m", البداية, النهاية)``: فرق الأشهر بالتقويم دون الأيام. وإن لم يكتمل التاريخان
    تبقى المدّة المحفوظة كما هي.
  - الضريبة وما بعدها عمودان محسوبان في الجدول (لا تكتبهما الشاشة ولا تعرضهما — قرار المستخدم).
* **تطوير معتمد:** اسم المشروع والعميل مطلوبان؛ وتاريخ النهاية لا يسبق البداية؛ والوحدة اسمها مطلوب ولا تتكرّر
  في المشروع نفسه، **ولا تُحذف وحدة عليها بنود**، **ولا يُحذف مشروع له حركات** (وإلا تُحذف وحداته معه).
* **الكروت والكشف بحسابات الأكسس** (انظر ``project_repository``).
* كلّ عملية بصلاحيتها ``proj.projects.*``، وفي سجلّ التعديلات (والوحدات قبل وبعد)، مع حماية التعديل المتزامن.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from app.database.db import Database, get_db
from app.repositories.project_repository import ProjectRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money

ENTITY = "biz.projects"
ENTITY_LABEL = "مشروع"
PERM = "proj.projects"
MAX_LENGTHS = {"project_name": 100, "address": 180}
FIELD_TITLES = {"project_name": "اسم المشروع", "address": "عنوان المشروع"}
UNIT_MAX = {"unit_name": 180, "notes": 150}
NAME_REQUIRED = "اسم المشروع مطلوب."
CUSTOMER_REQUIRED = "اختر عميل المشروع."
NUMBER_EXISTS = "هذا المشروع موجود من قبل (رقم المشروع {no} مستخدم في مشروع آخر)."
UNIT_REQUIRED = "اسم الوحدة مطلوب."

KIND_NAMES = {"cost": "القيمة الإجمالية للمشروع", "extra": "أعمال إضافية", "payment": "مدفوعات العميل"}
KIND_TEXT = {"cost": "القيمة الإجمالية للمشروع", "extra": "أعمال إضافية للمشروع عن :",
             "payment": "مدفوعات مشاريع عن "}

REFERENCE_NAMES = {"purchase_lines": "بند شراء", "contractor_lines": "بند مقاول", "worker_lines": "بند حساب عمّال",
                   "bank": "حركة بنك", "extra_works": "عمل إضافي", "purchase_invoices": "فاتورة شراء",
                   "contractor_invoices": "فاتورة مقاول", "contractor_payments": "دفعة مقاول",
                   "consultant_accounts": "حساب استشاري", "consultant_payments": "دفعة استشاري",
                   "old_payments": "دفعة قديمة", "old_expenses": "مصروف قديم", "old_receipts": "سند قبض قديم",
                   "old_supplier_vouchers": "سند صرف قديم"}
UNIT_REFERENCE_NAMES = {"purchase_lines": "بند شراء", "contractor_lines": "بند مقاول",
                        "worker_lines": "بند حساب عمّال"}

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")


def months_between(start: Any, end: Any) -> int | None:
    """``DateDiff("m", start, end)`` في الأكسس: (سنة النهاية − سنة البداية) × 12 + (شهرها − شهرها)، دون الأيام."""
    if start is None or end is None:
        return None
    return (end.year - start.year) * 12 + (end.month - start.month)


def parse_number(text: Any, title: str, *, integer: bool = False, percent: bool = False) -> float | int | None:
    """نصّ رقم ← رقم (الفارغ = None). يقبل الأرقام العربية والفواصل، و«%» في النسبة."""
    if isinstance(text, (int, float)):
        value = float(text)
    else:
        raw = str(text or "").strip().translate(_DIGITS)
        raw = re.sub(r"[\s,،٬%]", "", raw)
        if not raw:
            return None
        try:
            value = float(raw)
        except ValueError:
            raise BusinessError(f"{title} يجب أن يكون رقمًا.") from None
    if value < 0:
        raise BusinessError(f"{title} لا يكون بالسالب.")
    if integer:
        if value != int(value):
            raise BusinessError(f"{title} يجب أن يكون عددًا صحيحًا.")
        return int(value)
    if percent:
        if value > 100:
            raise BusinessError(f"{title} لا تزيد على 100%.")
        return round(value / 100, 6)
    return value


def percent_text(rate: Any) -> str:
    """0.1 ← «10%» (كتنسيق Percent في الأكسس، دون أصفار زائدة). والفارغ يبقى فارغًا."""
    if rate is None:
        return ""
    value = round(float(rate) * 100, 4)
    return f"{value:g}%"


def _as_date(value: Any) -> dt.date | None:
    if value is None:
        return None
    return value.date() if isinstance(value, dt.datetime) else value


def _norm(text: Any) -> str:
    return (text or "").strip().lower()


class ProjectService:
    def __init__(self, db: Database | None = None, repository: ProjectRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or ProjectRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        out["start_date"], out["end_date"] = _as_date(row.get("start_date")), _as_date(row.get("end_date"))
        out["rate_text"] = percent_text(row.get("extra_cost_rate"))
        return out

    def list_projects(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.list_projects()]

    def get_project(self, project_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get_project(int(project_id)))

    def units(self, project_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.units(int(project_id))

    def customers(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.customers()

    def next_number(self) -> int:
        return self.repository.next_number()

    def number_taken(self, project_no: Any, exclude_id: int | None = None) -> bool:
        """للتحقّق الفوري: هل رقم المشروع مستخدم في مشروع آخر؟"""
        try:
            number = parse_number(project_no, "رقم المشروع", integer=True)
        except BusinessError:
            return False
        if number is None:
            return False
        return any(r["id"] != exclude_id for r in self.repository.find_by_number(number))

    def unit_usage(self, unit_id: int) -> str:
        """رسالة منع حذف الوحدة إن كانت عليها بنود، وإلا نصّ فارغ."""
        refs = self.repository.unit_references(int(unit_id))
        parts = [f"{refs[k]} {title}" for k, title in UNIT_REFERENCE_NAMES.items() if refs[k]]
        return f"عليها {' و'.join(parts)}" if parts else ""

    # ---- الكروت والكشف ---------------------------------------------------------
    @staticmethod
    def _cards(row: dict[str, Any] | None) -> dict[str, Any]:
        row = row or {}
        out = {key: money(row.get(key)) for key in ("paid", "purchases", "contractors", "workers")}
        for key in ("customer_projects", "units_count", "payments_count", "purchase_lines", "purchase_invoices",
                    "contractor_lines", "contractor_invoices", "worker_lines", "worker_entries"):
            out[key] = int(row.get(key) or 0)
        return out

    def cards(self, project_id: int) -> dict[str, Any]:
        """كروت المشروع: مشاريع العميل، والوحدات، ودفع العميل على المشروع، والمشتريات، والمقاولون، والعمّال."""
        PermissionService.require(f"{PERM}.view")
        return self._cards(self.repository.cards(int(project_id)))

    def customer_projects(self, customer_id: int | None) -> int:
        PermissionService.require(f"{PERM}.view")
        return self.repository.customer_projects(int(customer_id)) if customer_id else 0

    def statement(self, project_id: int) -> list[dict[str, Any]]:
        """كشف حساب المشروع (UnionCus للمشروع): الحركات بالتاريخ مع البيان والرصيد التراكمي."""
        PermissionService.require(f"{PERM}.view")
        balance = 0.0
        rows = []
        for row in self.repository.statement(int(project_id)):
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
        """كلّ المشاريع مع كروتها (لتصدير Excel)."""
        PermissionService.require(f"{PERM}.view")
        cards = {r["project_id"]: self._cards(r) for r in self.repository.all_cards()}
        return [{**self._public(p), **cards.get(p["id"], self._cards(None))} for p in self.repository.list_projects()]

    # ---- تجهيز البيانات ----------------------------------------------------
    def _clean(self, data: dict[str, Any], current: dict[str, Any] | None) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for key, limit in MAX_LENGTHS.items():
            value = (data.get(key) or "").strip()
            if len(value) > limit:
                raise BusinessError(f"{FIELD_TITLES[key]} أطول من المسموح ({limit} حرفًا).")
            clean[key] = value or None
        number = parse_number(data.get("project_no"), "رقم المشروع", integer=True)
        if not number:
            raise BusinessError("رقم المشروع مطلوب (عدد صحيح أكبر من صفر).")
        clean["project_no"] = number
        if not clean["project_name"]:
            raise BusinessError(NAME_REQUIRED)
        customer = data.get("customer_id")
        if not customer:
            raise BusinessError(CUSTOMER_REQUIRED)
        clean["customer_id"] = int(customer)
        start, end = _as_date(data.get("start_date")), _as_date(data.get("end_date"))
        if start and end and end < start:
            raise BusinessError("تاريخ نهاية المشروع قبل تاريخ بدايته.")
        clean["start_date"], clean["end_date"] = start, end
        months = months_between(start, end)
        if months is not None:
            clean["duration_months"] = float(months)
        elif current is not None:
            clean["duration_months"] = current.get("duration_months")      # تبقى المدّة المحفوظة كما هي
        clean["total_amount"] = parse_number(data.get("total_amount"), "القيمة الإجمالية")
        clean["extra_cost_rate"] = parse_number(data.get("extra_cost_rate"), "نسبة التكلفة الإضافية", percent=True)
        if current is not None and clean["total_amount"] is None:
            clean["total_amount"] = 0.0
        clean["project_full_name"] = f"{number} - {clean['project_name']}"
        if current is None:                       # الفارغ في الإضافة = القيمة الافتراضية في الجدول (0)
            clean = {k: v for k, v in clean.items()
                     if not (v is None and k in ("total_amount", "extra_cost_rate", "duration_months"))}
        return clean

    @staticmethod
    def _clean_units(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out, seen = [], set()
        for unit in units:
            name = (unit.get("unit_name") or "").strip()
            notes = (unit.get("notes") or "").strip() or None
            if not name:
                raise BusinessError(UNIT_REQUIRED)
            if len(name) > UNIT_MAX["unit_name"]:
                raise BusinessError(f"اسم الوحدة أطول من المسموح ({UNIT_MAX['unit_name']} حرفًا).")
            if notes and len(notes) > UNIT_MAX["notes"]:
                raise BusinessError(f"ملاحظات الوحدة أطول من المسموح ({UNIT_MAX['notes']} حرفًا).")
            if _norm(name) in seen:
                raise BusinessError(f"الوحدة «{name}» مكرّرة في المشروع.")
            seen.add(_norm(name))
            unit_id = unit.get("id")
            out.append({"id": int(unit_id) if unit_id else None, "unit_name": name, "notes": notes})
        return out

    def _check_number(self, tx, number: int, project_id: int | None) -> None:  # noqa: ANN001 - Tx
        if any(r["id"] != project_id for r in self.repository.find_by_number(number, ex=tx)):
            raise BusinessError(NUMBER_EXISTS.format(no=number))

    def _sync_units(self, tx, project_id: int, units: list[dict[str, Any]],  # noqa: ANN001 - Tx
                    before: list[dict[str, Any]]) -> None:
        """الوحدات تُحفظ مع المشروع: الجديدة تُضاف، والمعدَّلة تُحدَّث، والمحذوفة تُحذف إن لم تكن عليها بنود."""
        existing = {u["id"]: u for u in before}
        kept = {u["id"] for u in units if u["id"] is not None}
        unknown = kept - set(existing)
        if unknown:
            raise BusinessError("وحدة لا تتبع هذا المشروع.")
        for unit_id in sorted(set(existing) - kept):
            refs = self.repository.unit_references(unit_id, ex=tx)
            parts = [f"{refs[k]} {title}" for k, title in UNIT_REFERENCE_NAMES.items() if refs[k]]
            if parts:
                raise BusinessError(f"لا يمكن حذف الوحدة «{existing[unit_id]['unit_name']}» لأنّ عليها "
                                    f"{' و'.join(parts)}.")
            self.repository.delete_unit(unit_id, ex=tx)
        for unit in units:
            if unit["id"] is None:
                self.repository.create_unit(project_id, unit, ex=tx)
            else:
                old = existing[unit["id"]]
                if (old["unit_name"], old["notes"]) != (unit["unit_name"], unit["notes"]):
                    self.repository.update_unit(unit["id"], unit, ex=tx)

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def save_project(self, data: dict[str, Any], units: list[dict[str, Any]], project_id: int | None = None,
                     expected_version: int | None = None) -> int:
        """يحفظ المشروع ووحداته في معاملة واحدة، ويُعيد رقمه."""
        creating = project_id is None
        PermissionService.require(f"{PERM}.{'create' if creating else 'edit'}")
        PermissionService.require(f"{PERM}.save")
        clean_units = self._clean_units(units)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE biz.projects IN SHARE ROW EXCLUSIVE MODE")   # رقم المشروع لا يتكرّر بين الأجهزة
            current = None
            if not creating:
                project_id = int(project_id)
                current = self.repository.get_project(project_id, ex=tx, for_update=True)
                self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=project_id)
                if current is None:
                    raise BusinessError("المشروع غير موجود.")
            clean = self._clean(data, current)
            self._check_number(tx, clean["project_no"], project_id)
            before_units = [] if creating else self.repository.units(project_id, ex=tx)
            if creating:
                project_id = self.repository.create(clean, ex=tx)
            else:
                changed = self.repository.update(project_id, clean, ex=tx, expected_version=expected_version)
                self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=project_id)
            self._sync_units(tx, project_id, clean_units, before_units)
            after_units = self.repository.units(project_id, ex=tx)
            self.audit.record(tx, action="create" if creating else "update", entity=ENTITY, entity_id=project_id,
                              entity_label=ENTITY_LABEL, record_label=clean["project_full_name"], before=current,
                              after=self.repository.get_project(project_id, ex=tx),
                              lines={"biz.project_units": {"before": before_units, "after": after_units}})
        return int(project_id)

    def delete_project(self, project_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        project_id = int(project_id)
        with self.db.atomic() as tx:
            current = self.repository.get_project(project_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=project_id)
            if current is None:
                raise BusinessError("المشروع غير موجود.")
            refs = self.repository.references(project_id, ex=tx)
            parts = [f"{refs[k]} {title}" for k, title in REFERENCE_NAMES.items() if refs[k]]
            if parts:
                raise BusinessError(f"لا يمكن حذف المشروع «{current['project_name'] or ''}» لأنّ له "
                                    f"{' و'.join(parts)}.")
            units = self.repository.units(project_id, ex=tx)
            deleted = self.repository.delete(project_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=project_id)
            delete_record_attachments(tx, ENTITY, project_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=project_id, entity_label=ENTITY_LABEL,
                              record_label=current["project_full_name"] or current["project_name"], before=current,
                              lines={"biz.project_units": {"before": units, "after": []}})


__all__ = ["ProjectService", "months_between", "parse_number", "percent_text", "NAME_REQUIRED",
           "CUSTOMER_REQUIRED", "NUMBER_EXISTS", "UNIT_REQUIRED"]
