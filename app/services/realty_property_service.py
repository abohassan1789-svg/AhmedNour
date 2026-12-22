"""خدمة «تكويد العقارات» — المرحلة 11، الخطوة 11-2 (الصورة المعتمدة ``design_review/realty_properties/mockup.png``).

* **كود العقار:** تلقائي ``RE-1``، ``RE-2``… (``RE`` اختصار «Real Estate») = أكبر رقم + 1، **ويُكتب يدويًّا** أيضًا؛
  فريد بلا اعتبار لحالة الأحرف (``re-5`` = ``RE-5``)، وحتى 20 حرفًا (``RE-1000000`` وما بعده يُكتب بلا خطأ).
* **إشعارات العقار** (جدول الشاشة الخاصّ بها، منفصل عن شاشة «التذكيرات والإشعارات»): بيان الإشعار · تاريخ
  الاستحقاق · التنبيه قبلها بكم يوم. **وتاريخ التنبيه = تاريخ الاستحقاق − الأيّام، وافتراضيًّا هو تاريخ الاستحقاق
  نفسه (0 يوم)، ويُعدَّل أيٌّ منهما** (قرار المستخدم 2026-12-08): تعديل تاريخ التنبيه يحسب الأيّام.
* **الحالة** للعرض فقط من تاريخ اليوم: متأخر · مستحقّ اليوم · نبّه الآن · بعد N يومًا · لم يحِن.
* لا مبالغ ولا أثر على أيّ حساب؛ والصلاحيات ``realty.realty_properties.*``؛ وسجلّ التعديلات؛ وحماية التعديل المتزامن.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, get_db
from app.repositories.realty_property_repository import (
    CODE_PREFIX,
    ENTITY,
    LINES_ENTITY,
    RealtyPropertyRepository,
)
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError, PermissionDenied
from app.security.session import SESSION
from app.services.permission_service import PermissionService

ENTITY_LABEL = "تكويد العقارات"
PERM = "realty.realty_properties"
MAX_ALERT_DAYS = 3650
SOON_DAYS = 60                         # «بعد N يومًا» إن كان الاستحقاق خلال 60 يومًا، وإلا «لم يحِن»

CODE_REQUIRED = "كود العقار مطلوب."
CODE_TOO_LONG = "كود العقار 20 حرفًا على الأكثر."
CODE_TAKEN = "كود العقار مستخدم في عقار آخر."
NAME_REQUIRED = "اسم العقار مطلوب."
TYPE_REQUIRED = "نوع العقار مطلوب."
TYPE_UNKNOWN = "نوع العقار «{name}» ليس في قائمة الأنواع."
TYPE_NAME_REQUIRED = "اكتب اسم النوع."
TYPE_NAME_TOO_LONG = "اسم النوع 60 حرفًا على الأكثر."
TYPE_TAKEN = "النوع «{name}» موجود في القائمة."
TYPE_IN_USE = "لا يُحذف النوع «{name}»: مستعمل في {count} من العقارات — غيّر اسمه بدل حذفه."
TYPE_MISSING = "النوع غير موجود (ربما حُذف من جهاز آخر)."
TYPES_ENTITY = "realty.property_types"
TYPES_LABEL = "أنواع العقارات"
DESC_REQUIRED = "بيان الإشعار مطلوب (السطر {n})."
DUE_REQUIRED = "تاريخ الاستحقاق مطلوب (السطر {n})."
DAYS_INVALID = f"«التنبيه قبلها» عدد أيّام صحيح من 0 إلى {MAX_ALERT_DAYS}."
ALERT_AFTER_DUE = "تاريخ التنبيه لا يكون بعد تاريخ الاستحقاق."
PROPERTY_HAS_LEASES = "لا يُحذف العقار: له {count} من عقود الإيجار — احذف عقوده أوّلًا من «عقود إيجار العقارات»."
PROPERTY_HAS_REMINDERS = ("لا يُحذف العقار: له {count} من التذكيرات في «التذكيرات والإشعارات» — احذفها أو غيّر "
                          "عقارها أوّلًا.")

STATUS_LATE, STATUS_TODAY, STATUS_ALERT, STATUS_SOON, STATUS_LATER = "late", "today", "alert", "soon", "later"
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


# ---- الأيّام والتواريخ -------------------------------------------------------------
def days_text(n: int) -> str:
    n = abs(int(n))
    if n == 1:
        return "يوم واحد"
    if n == 2:
        return "يومين"
    if 3 <= n <= 10:
        return f"{n} أيام"
    return f"{n} يومًا"


def as_date(value: Any) -> dt.date | None:
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        return None


def parse_days(value: Any) -> int:
    """«التنبيه قبلها» — عدد صحيح 0…3650 (الفارغ = 0، والأرقام العربية تُقبل)."""
    text = str(value if value is not None else "").translate(_ARABIC_DIGITS).strip()
    if text == "":
        return 0
    try:
        number = float(text.replace(",", ""))
    except ValueError as exc:
        raise BusinessError(DAYS_INVALID) from exc
    if number != int(number) or not 0 <= number <= MAX_ALERT_DAYS:
        raise BusinessError(DAYS_INVALID)
    return int(number)


def alert_date(due: Any, days: Any) -> dt.date | None:
    """تاريخ التنبيه = تاريخ الاستحقاق − الأيّام (0 = تاريخ الاستحقاق نفسه)."""
    due = as_date(due)
    return None if due is None else due - dt.timedelta(days=int(days or 0))


def days_from_alert(due: Any, alert: Any) -> int:
    """تعديل «تاريخ التنبيه» ← عدد الأيّام قبل الاستحقاق (ولا يكون بعده)."""
    due, alert = as_date(due), as_date(alert)
    if due is None or alert is None:
        raise BusinessError("اكتب تاريخ الاستحقاق وتاريخ التنبيه.")
    days = (due - alert).days
    if days < 0:
        raise BusinessError(ALERT_AFTER_DUE)
    if days > MAX_ALERT_DAYS:
        raise BusinessError(DAYS_INVALID)
    return days


def reminder_status(due: Any, days: Any, today: dt.date | None = None) -> tuple[str, str]:
    """(النوع، النصّ) — للعرض فقط من تاريخ اليوم."""
    today = today or dt.date.today()
    due = as_date(due)
    if due is None:
        return STATUS_LATER, ""
    if due < today:
        return STATUS_LATE, f"متأخر {days_text((today - due).days)}"
    if due == today:
        return STATUS_TODAY, "مستحقّ اليوم"
    if alert_date(due, days) <= today:
        return STATUS_ALERT, "نبّه الآن"
    left = (due - today).days
    if left <= SOON_DAYS:
        return STATUS_SOON, f"بعد {days_text(left)}"
    return STATUS_LATER, "لم يحِن"


def enrich(reminder: dict[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    out = dict(reminder)
    out["alert_date"] = alert_date(reminder.get("due_date"), reminder.get("alert_days"))
    out["status"], out["status_text"] = reminder_status(reminder.get("due_date"), reminder.get("alert_days"), today)
    return out


def reminders_summary(reminders: list[dict[str, Any]], today: dt.date | None = None) -> dict[str, Any]:
    """كروت الشاشة: العدد، والمتأخرة، و«نبّه الآن» (ومعها المستحقّة اليوم)، والاستحقاق القادم."""
    today = today or dt.date.today()
    rows = [enrich(r, today) for r in reminders if as_date(r.get("due_date"))]
    upcoming = sorted((r for r in rows if as_date(r["due_date"]) >= today), key=lambda r: as_date(r["due_date"]))
    nxt = upcoming[0] if upcoming else None
    return {"count": len(reminders),
            "late": sum(1 for r in rows if r["status"] == STATUS_LATE),
            "alert": sum(1 for r in rows if r["status"] in (STATUS_ALERT, STATUS_TODAY)),
            "next": nxt,
            "next_in": (as_date(nxt["due_date"]) - today).days if nxt else None}


def normalize_code(value: Any) -> str:
    code = " ".join(str(value or "").split())
    upper = code.upper()
    if upper.startswith(f"{CODE_PREFIX}-") and upper[len(CODE_PREFIX) + 1:].isdigit():
        code = upper                                        # re-5 ← RE-5
    return code


class RealtyPropertyService:
    def __init__(self, db: Database | None = None, repository: RealtyPropertyRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or RealtyPropertyRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    def list_properties(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.list()

    def get(self, property_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self.repository.get(int(property_id))

    def reminders(self, property_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [enrich(r) for r in self.repository.reminders(int(property_id))]

    def next_code(self) -> str:
        return self.repository.next_code()

    def code_taken(self, code: str, exclude_id: int | None = None) -> bool:
        code = normalize_code(code)
        return bool(code) and self.repository.code_taken(code, exclude_id)

    def types(self) -> list[dict[str, Any]]:
        """قائمة أنواع العقارات (قائمة الاختيار)، ومع كلّ نوع عدد العقارات التي تستعمله."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.types()

    def type_names(self) -> list[str]:
        return [t["type_name"] for t in self.types()]

    # ---- تعديل قائمة الأنواع (إضافة · تغيير الاسم · حذف) — بصلاحية «إضافة» أو «تعديل» العقارات ----
    @staticmethod
    def can_edit_types() -> bool:
        return SESSION.can(f"{PERM}.create") or SESSION.can(f"{PERM}.edit")

    def _require_types(self) -> None:
        if not self.can_edit_types():
            raise PermissionDenied()

    @staticmethod
    def _type_name(value: Any) -> str:
        name = " ".join(str(value or "").split())
        if not name:
            raise BusinessError(TYPE_NAME_REQUIRED)
        if len(name) > 60:
            raise BusinessError(TYPE_NAME_TOO_LONG)
        return name

    def add_type(self, name: Any) -> int:
        self._require_types()
        name = self._type_name(name)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE realty.property_types IN SHARE ROW EXCLUSIVE MODE")
            if self.repository.type_taken(name, ex=tx):
                raise BusinessError(TYPE_TAKEN.format(name=name))
            type_id = self.repository.add_type(name, ex=tx)
            self.audit.record(tx, action="create", entity=TYPES_ENTITY, entity_id=type_id, entity_label=TYPES_LABEL,
                              record_label=name, after={"type_name": name})
        return type_id

    def rename_type(self, type_id: int, name: Any) -> int:
        """يُعيد عدد العقارات التي تغيّر نوعها إلى الاسم الجديد."""
        self._require_types()
        name = self._type_name(name)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE realty.property_types IN SHARE ROW EXCLUSIVE MODE")
            current = self.repository.get_type(int(type_id), ex=tx, for_update=True)
            if current is None:
                raise BusinessError(TYPE_MISSING)
            if self.repository.type_taken(name, int(type_id), ex=tx):
                raise BusinessError(TYPE_TAKEN.format(name=name))
            changed = self.repository.rename_type(int(type_id), current["type_name"], name, ex=tx)
            self.audit.record(tx, action="update", entity=TYPES_ENTITY, entity_id=int(type_id),
                              entity_label=TYPES_LABEL, record_label=name, before={"type_name": current["type_name"]},
                              after={"type_name": name}, extra={"properties_renamed": changed} if changed else None)
        return changed

    def delete_type(self, type_id: int) -> None:
        self._require_types()
        with self.db.atomic() as tx:
            current = self.repository.get_type(int(type_id), ex=tx, for_update=True)
            if current is None:
                raise BusinessError(TYPE_MISSING)
            used = next((t["used"] for t in self.repository.types(ex=tx) if t["id"] == int(type_id)), 0)
            if used:
                raise BusinessError(TYPE_IN_USE.format(name=current["type_name"], count=used))
            self.repository.delete_type(int(type_id), ex=tx)
            self.audit.record(tx, action="delete", entity=TYPES_ENTITY, entity_id=int(type_id),
                              entity_label=TYPES_LABEL, record_label=current["type_name"],
                              before={"type_name": current["type_name"]})

    def totals(self) -> dict[str, Any]:
        return self.repository.totals()

    # ---- التحقّق ----------------------------------------------------------------
    @staticmethod
    def clean(data: dict[str, Any]) -> dict[str, Any]:
        code = normalize_code(data.get("property_code"))
        if not code:
            raise BusinessError(CODE_REQUIRED)
        if len(code) > 20:
            raise BusinessError(CODE_TOO_LONG)
        name = " ".join(str(data.get("property_name") or "").split())
        if not name:
            raise BusinessError(NAME_REQUIRED)
        kind = " ".join(str(data.get("property_type") or "").split())
        if not kind:
            raise BusinessError(TYPE_REQUIRED)
        address = " ".join(str(data.get("address") or "").split()) or None
        notes = str(data.get("notes") or "").strip() or None
        clean = {"property_code": code, "property_name": name[:150], "property_type": kind[:60],
                 "address": address[:300] if address else None, "notes": notes[:1000] if notes else None}
        if "customer_id" in data:  # غياب الحقل عند التعديل يُبقي الاختيار السابق، والقيمة الفارغة تفك الربط.
            customer_id = data["customer_id"]
            if customer_id is not None and (type(customer_id) is not int or customer_id <= 0):
                raise BusinessError("اختر العميل من عملاء العقارات.")
            clean["customer_id"] = customer_id
        return clean

    @staticmethod
    def clean_reminders(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for n, line in enumerate(lines, 1):
            text = " ".join(str(line.get("description") or "").split())
            if not text:
                raise BusinessError(DESC_REQUIRED.format(n=n))
            due = as_date(line.get("due_date"))
            if due is None:
                raise BusinessError(DUE_REQUIRED.format(n=n))
            out.append({"description": text[:300], "due_date": due, "alert_days": parse_days(line.get("alert_days"))})
        return out

    def check(self, data: dict[str, Any], lines: list[dict[str, Any]], property_id: int | None = None) -> None:
        """التحقّق كلّه قبل سؤال الحفظ (ومنه تكرار الكود)."""
        clean = self.clean(data)
        self.clean_reminders(lines)
        self._known_type(clean)
        if self.repository.code_taken(clean["property_code"], property_id):
            raise BusinessError(CODE_TAKEN)

    def _known_type(self, clean: dict[str, Any], ex: Any = None) -> None:
        """النوع من قائمة الأنواع (وبكتابته في القائمة نفسها)."""
        row = self.repository.type_by_name(clean["property_type"], ex=ex)
        if row is None:
            raise BusinessError(TYPE_UNKNOWN.format(name=clean["property_type"]))
        clean["property_type"] = row["type_name"]

    @staticmethod
    def _label(row: dict[str, Any] | None) -> str:
        row = row or {}
        return f"{row.get('property_code') or ''} — {row.get('property_name') or ''}"

    @staticmethod
    def _audit_lines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        keys = ("description", "due_date", "alert_days")
        return [{k: r.get(k) for k in keys} for r in rows]

    # ---- الحفظ والحذف ----------------------------------------------------------
    def save(self, data: dict[str, Any], lines: list[dict[str, Any]], property_id: int | None = None,
             expected_version: int | None = None) -> int:
        creating = property_id is None
        PermissionService.require(f"{PERM}.{'create' if creating else 'edit'}")
        PermissionService.require(f"{PERM}.save")
        clean = self.clean(data)
        clean_lines = self.clean_reminders(lines)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE realty.properties IN SHARE ROW EXCLUSIVE MODE")   # الكود لا يتكرّر بين الأجهزة
            current, before_lines = None, []
            if not creating:
                property_id = int(property_id)
                current = self.repository.get(property_id, ex=tx, for_update=True)
                self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=property_id)
                if current is None:
                    raise BusinessError("العقار غير موجود (ربما حُذف من جهاز آخر).")
                before_lines = self.repository.reminders(property_id, ex=tx)
            if self.repository.code_taken(clean["property_code"], property_id, ex=tx):
                raise BusinessError(CODE_TAKEN)
            self._known_type(clean, ex=tx)
            if clean.get("customer_id") is not None and not self.repository.customer_exists(clean["customer_id"], tx):
                raise BusinessError("العميل لم يعد موجودًا. اختر من عملاء العقارات من جديد.")
            if creating:
                property_id = self.repository.create(clean, ex=tx)
            else:
                changed = self.repository.update(property_id, clean, ex=tx, expected_version=expected_version)
                self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=property_id)
            self.repository.replace_reminders(property_id, clean_lines, ex=tx)
            after = self.repository.get(property_id, ex=tx)
            after_lines = self.repository.reminders(property_id, ex=tx)
            self.audit.record(tx, action="create" if creating else "update", entity=ENTITY, entity_id=property_id,
                              entity_label=ENTITY_LABEL, record_label=self._label(after), before=current,
                              after=after, lines={LINES_ENTITY: {"before": self._audit_lines(before_lines),
                                                                 "after": self._audit_lines(after_lines)}})
        return int(property_id)

    def delete(self, property_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        property_id = int(property_id)
        with self.db.atomic() as tx:
            current = self.repository.get(property_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=property_id)
            if current is None:
                raise BusinessError("العقار غير موجود.")
            leases = int(tx.fetch_value("SELECT COUNT(*) FROM realty.leases WHERE property_id = %s",
                                        [property_id]) or 0)
            if leases:
                raise BusinessError(PROPERTY_HAS_LEASES.format(count=leases))
            reminders = int(tx.fetch_value("SELECT COUNT(*) FROM realty.reminders WHERE property_id = %s",
                                           [property_id]) or 0)
            if reminders:                                       # 11-4: التذكيرات المربوطة بالعقار
                raise BusinessError(PROPERTY_HAS_REMINDERS.format(count=reminders))
            lines = self.repository.reminders(property_id, ex=tx)
            deleted = self.repository.delete(property_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=property_id)
            delete_record_attachments(tx, ENTITY, property_id)     # 11-9: المرفقات تُحذف مع العقار
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=property_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(current), before=current,
                              lines={LINES_ENTITY: {"before": self._audit_lines(lines), "after": []}})


__all__ = [
    "ALERT_AFTER_DUE", "CODE_REQUIRED", "CODE_TAKEN", "CODE_TOO_LONG", "DAYS_INVALID", "TYPE_IN_USE", "TYPE_TAKEN",
    "TYPE_UNKNOWN",
    "DESC_REQUIRED", "DUE_REQUIRED", "NAME_REQUIRED", "RealtyPropertyService", "TYPE_REQUIRED", "alert_date",
    "days_from_alert", "days_text", "enrich", "normalize_code", "parse_days", "reminder_status", "reminders_summary",
]
