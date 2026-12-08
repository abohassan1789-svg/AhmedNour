"""خدمة «التذكيرات والإشعارات» — المرحلة 11، الخطوة 11-4 (الصورة المعتمدة ``design_review/realty_reminders/mockup.png``).

* **تذكيرات أخرى غير الإيجار تُضاف يدويًّا** في شاشة إدخال عادية (قرار المستخدم 2026-12-08)، **مرّة واحدة لكلّ
  تذكير بلا تكرار** (قراره).
* **رقم التذكير:** تلقائي ``RM-1``، ``RM-2``… = أكبر رقم + 1، ويُكتب يدويًّا أيضًا؛ فريد بلا اعتبار لحالة الأحرف.
* **العقار اختياري** (من نافذة بحث منبثقة): الفارغ = تذكير عامّ. والعقار الذي له تذكيرات لا يُحذف.
* **نوع التذكير** من قائمة «أنواع التذكيرات» (تُعدَّل بالزرّ ✎: إضافة · تغيير الاسم · حذف إن لم يُستعمل).
* **تاريخ التنبيه** = تاريخ الاستحقاق − «التنبيه قبلها» (0 افتراضيًّا = الاستحقاق نفسه)، ويُعدَّل أيٌّ منهما.
* **«✓ تمّ»** من الشاشة ومن الجرس، و«↶ إرجاع»؛ وما تمّ يبقى في الشاشة ويخرج من الجرس.
* **الحالة** للعرض فقط من تاريخ اليوم (كإشعارات العقار)، و«✓ تمّ» إن عُلِّم.
* لا مبالغ ولا أثر على أيّ حساب؛ والصلاحيات ``realty.realty_reminders.*``؛ وسجلّ التعديلات؛ وحماية التعديل المتزامن.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, get_db
from app.repositories.realty_reminder_repository import (
    CODE_PREFIX,
    ENTITY,
    TYPES_ENTITY,
    RealtyReminderRepository,
)
from app.security.session import SESSION
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError, PermissionDenied
from app.services.permission_service import PermissionService
from app.services.realty_property_service import (
    STATUS_ALERT,
    STATUS_LATE,
    STATUS_TODAY,
    alert_date,
    as_date,
    parse_days,
    reminder_status,
)

ENTITY_LABEL = "التذكيرات والإشعارات"
TYPES_LABEL = "أنواع التذكيرات"
PERM = "realty.realty_reminders"
STATUS_DONE = "done"

CODE_REQUIRED = "رقم التذكير مطلوب."
CODE_TOO_LONG = "رقم التذكير 20 حرفًا على الأكثر."
CODE_TAKEN = "رقم التذكير مستخدم في تذكير آخر."
DESC_REQUIRED = "بيان التذكير مطلوب."
TYPE_REQUIRED = "نوع التذكير مطلوب."
TYPE_UNKNOWN = "نوع التذكير «{name}» ليس في قائمة الأنواع."
DUE_REQUIRED = "تاريخ الاستحقاق مطلوب."
PROPERTY_MISSING = "العقار المختار غير موجود (ربما حُذف من جهاز آخر) — اختر عقارًا آخر أو اتركه فارغًا."
REMINDER_MISSING = "التذكير غير موجود (ربما حُذف من جهاز آخر)."
TYPE_NAME_REQUIRED = "اكتب اسم النوع."
TYPE_NAME_TOO_LONG = "اسم النوع 60 حرفًا على الأكثر."
TYPE_TAKEN = "النوع «{name}» موجود في القائمة."
TYPE_IN_USE = "لا يُحذف النوع «{name}»: مستعمل في {count} من التذكيرات — غيّر اسمه بدل حذفه."
TYPE_MISSING = "النوع غير موجود (ربما حُذف من جهاز آخر)."

_AUDIT_KEYS = ("reminder_code", "description", "property_id", "reminder_type", "due_date", "alert_days", "notes",
               "done_at", "done_by")


def normalize_code(value: Any) -> str:
    code = " ".join(str(value or "").split())
    upper = code.upper()
    if upper.startswith(f"{CODE_PREFIX}-") and upper[len(CODE_PREFIX) + 1:].isdigit():
        code = upper                                        # rm-5 ← RM-5
    return code


def enrich(row: dict[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    """تاريخ التنبيه والحالة للعرض (وما تمّ: «✓ تمّ dd/mm»)."""
    out = dict(row)
    out["alert_date"] = alert_date(row.get("due_date"), row.get("alert_days"))
    if row.get("done_at"):
        done = row["done_at"]
        done = done.date() if isinstance(done, dt.datetime) else as_date(done)
        out["status"], out["status_text"] = STATUS_DONE, f"✓ تمّ {done:%d/%m}" if done else "✓ تمّ"
    else:
        out["status"], out["status_text"] = reminder_status(row.get("due_date"), row.get("alert_days"), today)
    out["property_text"] = (f"{row.get('property_code') or ''} {row.get('property_name') or ''}".strip()
                            if row.get("property_id") else "— عامّ —")
    return out


def summary(rows: list[dict[str, Any]], today: dt.date | None = None) -> dict[str, Any]:
    """الكروت الخمسة: التذكيرات · متأخرة · نبّه الآن (ومعها المستحقّة اليوم) · القادمة · تمّت؛ وأقرب استحقاق لم يتمّ."""
    today = today or dt.date.today()
    rows = [r if "status" in r else enrich(r, today) for r in rows]
    open_rows = [r for r in rows if r["status"] != STATUS_DONE]
    upcoming = sorted((r for r in open_rows if as_date(r["due_date"]) and as_date(r["due_date"]) >= today),
                      key=lambda r: as_date(r["due_date"]))
    late = sum(1 for r in open_rows if r["status"] == STATUS_LATE)
    alert = sum(1 for r in open_rows if r["status"] in (STATUS_ALERT, STATUS_TODAY))
    return {"count": len(rows), "late": late, "alert": alert, "coming": len(open_rows) - late - alert,
            "done": len(rows) - len(open_rows), "next": upcoming[0] if upcoming else None}


class RealtyReminderService:
    def __init__(self, db: Database | None = None, repository: RealtyReminderRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or RealtyReminderRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    def list_reminders(self, today: dt.date | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [enrich(r, today) for r in self.repository.list()]

    def get(self, reminder_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        row = self.repository.get(int(reminder_id))
        return enrich(row) if row else None

    def next_code(self) -> str:
        return self.repository.next_code()

    def code_taken(self, code: str, exclude_id: int | None = None) -> bool:
        code = normalize_code(code)
        return bool(code) and self.repository.code_taken(code, exclude_id)

    def properties(self) -> list[dict[str, Any]]:
        """العقارات لنافذة «اختيار العقار» المنبثقة."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.properties()

    def last_code(self) -> str | None:
        rows = [r for r in self.repository.list() if str(r["reminder_code"]).upper().startswith(f"{CODE_PREFIX}-")
                and str(r["reminder_code"])[len(CODE_PREFIX) + 1:].isdigit()]
        if not rows:
            return None
        return max(rows, key=lambda r: int(str(r["reminder_code"])[len(CODE_PREFIX) + 1:]))["reminder_code"]

    # ---- قائمة الأنواع -------------------------------------------------------------
    def types(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.types()

    def type_names(self) -> list[str]:
        return [t["type_name"] for t in self.types()]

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
            tx.execute("LOCK TABLE realty.reminder_types IN SHARE ROW EXCLUSIVE MODE")
            if self.repository.type_taken(name, ex=tx):
                raise BusinessError(TYPE_TAKEN.format(name=name))
            type_id = self.repository.add_type(name, ex=tx)
            self.audit.record(tx, action="create", entity=TYPES_ENTITY, entity_id=type_id, entity_label=TYPES_LABEL,
                              record_label=name, after={"type_name": name})
        return type_id

    def rename_type(self, type_id: int, name: Any) -> int:
        """يُعيد عدد التذكيرات التي تغيّر نوعها إلى الاسم الجديد."""
        self._require_types()
        name = self._type_name(name)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE realty.reminder_types IN SHARE ROW EXCLUSIVE MODE")
            current = self.repository.get_type(int(type_id), ex=tx, for_update=True)
            if current is None:
                raise BusinessError(TYPE_MISSING)
            if self.repository.type_taken(name, int(type_id), ex=tx):
                raise BusinessError(TYPE_TAKEN.format(name=name))
            changed = self.repository.rename_type(int(type_id), current["type_name"], name, ex=tx)
            self.audit.record(tx, action="update", entity=TYPES_ENTITY, entity_id=int(type_id),
                              entity_label=TYPES_LABEL, record_label=name, before={"type_name": current["type_name"]},
                              after={"type_name": name}, extra={"reminders_renamed": changed} if changed else None)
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

    # ---- التحقّق ----------------------------------------------------------------
    @staticmethod
    def clean(data: dict[str, Any]) -> dict[str, Any]:
        code = normalize_code(data.get("reminder_code"))
        if not code:
            raise BusinessError(CODE_REQUIRED)
        if len(code) > 20:
            raise BusinessError(CODE_TOO_LONG)
        text = " ".join(str(data.get("description") or "").split())
        if not text:
            raise BusinessError(DESC_REQUIRED)
        kind = " ".join(str(data.get("reminder_type") or "").split())
        if not kind:
            raise BusinessError(TYPE_REQUIRED)
        due = as_date(data.get("due_date"))
        if due is None:
            raise BusinessError(DUE_REQUIRED)
        prop = data.get("property_id")
        notes = str(data.get("notes") or "").strip() or None
        return {"reminder_code": code, "description": text[:300], "property_id": int(prop) if prop else None,
                "reminder_type": kind[:60], "due_date": due, "alert_days": parse_days(data.get("alert_days")),
                "notes": notes[:1000] if notes else None}

    def _known(self, clean: dict[str, Any], ex: Any = None) -> None:
        row = self.repository.type_by_name(clean["reminder_type"], ex=ex)
        if row is None:
            raise BusinessError(TYPE_UNKNOWN.format(name=clean["reminder_type"]))
        clean["reminder_type"] = row["type_name"]
        if clean["property_id"] is not None and not self.repository.property_exists(clean["property_id"], ex=ex):
            raise BusinessError(PROPERTY_MISSING)

    def check(self, data: dict[str, Any], reminder_id: int | None = None) -> None:
        """التحقّق كلّه قبل سؤال الحفظ (ومنه تكرار الرقم)."""
        clean = self.clean(data)
        self._known(clean)
        if self.repository.code_taken(clean["reminder_code"], reminder_id):
            raise BusinessError(CODE_TAKEN)

    @staticmethod
    def _label(row: dict[str, Any] | None) -> str:
        row = row or {}
        return f"{row.get('reminder_code') or ''} — {row.get('description') or ''}"

    @staticmethod
    def _audit(row: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if row is None else {k: row.get(k) for k in _AUDIT_KEYS}

    # ---- الحفظ والحذف ----------------------------------------------------------
    def save(self, data: dict[str, Any], reminder_id: int | None = None,
             expected_version: int | None = None) -> int:
        creating = reminder_id is None
        PermissionService.require(f"{PERM}.{'create' if creating else 'edit'}")
        PermissionService.require(f"{PERM}.save")
        clean = self.clean(data)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE realty.reminders IN SHARE ROW EXCLUSIVE MODE")   # الرقم لا يتكرّر بين الأجهزة
            current = None
            if not creating:
                reminder_id = int(reminder_id)
                current = self.repository.get(reminder_id, ex=tx, for_update=True)
                self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=reminder_id)
                if current is None:
                    raise BusinessError(REMINDER_MISSING)
            if self.repository.code_taken(clean["reminder_code"], reminder_id, ex=tx):
                raise BusinessError(CODE_TAKEN)
            self._known(clean, ex=tx)
            if creating:
                reminder_id = self.repository.create(clean, ex=tx)
            else:
                changed = self.repository.update(reminder_id, clean, ex=tx, expected_version=expected_version)
                self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=reminder_id)
            after = self.repository.get(reminder_id, ex=tx)
            self.audit.record(tx, action="create" if creating else "update", entity=ENTITY, entity_id=reminder_id,
                              entity_label=ENTITY_LABEL, record_label=self._label(after),
                              before=self._audit(current), after=self._audit(after))
        return int(reminder_id)

    def delete(self, reminder_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        reminder_id = int(reminder_id)
        with self.db.atomic() as tx:
            current = self.repository.get(reminder_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=reminder_id)
            if current is None:
                raise BusinessError(REMINDER_MISSING)
            deleted = self.repository.delete(reminder_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=reminder_id)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=reminder_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(current), before=self._audit(current))

    # ---- «✓ تمّ» و«↶ إرجاع» من الشاشة -------------------------------------------------
    def set_done(self, reminder_id: int, done: bool = True) -> bool:
        """«✓ تمّ» (``done=True``) أو «↶ إرجاع» من الشاشة — بصلاحية «تعديل» التذكيرات. يُعيد True إن تغيّر."""
        PermissionService.require(f"{PERM}.edit")
        return mark_done(self.db, self.repository, self.audit, int(reminder_id), done)


def mark_done(db: Database, repository: RealtyReminderRepository, audit: AuditService, reminder_id: int,
              done: bool, ex: Any = None) -> bool:
    """«✓ تمّ» / «↶ إرجاع» للتذكير (يُستعمل من الشاشة ومن الجرس) مع سجلّ التعديلات — يُعيد True إن تغيّر."""
    def run(tx: Any) -> bool:
        current = repository.get(int(reminder_id), ex=tx, for_update=True)
        if current is None:
            raise BusinessError(REMINDER_MISSING)
        changed = (repository.set_done(int(reminder_id), SESSION.user_id, ex=tx) if done
                   else repository.clear_done(int(reminder_id), ex=tx))
        if changed:
            after = repository.get(int(reminder_id), ex=tx)
            audit.record(tx, action="update", entity=ENTITY, entity_id=int(reminder_id), entity_label=ENTITY_LABEL,
                         record_label=RealtyReminderService._label(current),
                         before={"done_at": current.get("done_at"), "done_by": current.get("done_by")},
                         after={"done_at": after.get("done_at"), "done_by": after.get("done_by")},
                         extra={"تمّ" if done else "إرجاع": "خرج التذكير من الجرس" if done else "عاد التذكير إلى الجرس"})
        return bool(changed)

    if ex is not None:
        return run(ex)
    with db.atomic() as tx:
        return run(tx)


__all__ = [
    "CODE_REQUIRED", "CODE_TAKEN", "CODE_TOO_LONG", "DESC_REQUIRED", "DUE_REQUIRED", "PERM",
    "PROPERTY_MISSING", "REMINDER_MISSING", "RealtyReminderService", "STATUS_DONE", "TYPE_IN_USE", "TYPE_REQUIRED",
    "TYPE_TAKEN", "TYPE_UNKNOWN", "enrich", "mark_done", "normalize_code", "summary",
]
