"""شاشة «رصيد أوّل المدّة للبنك» (الأكسس ``FCASHAW`` على ``TCACHAW1``): سجلّ واحد — التاريخ والمبلغ.

* **الحقول كما في الجدول** (لا حقول جديدة): التاريخ (``balance_date``) والمبلغ (``opening_balance``)؛ و«المسلسل»
  (``serial_no``) لا يظهر ولا يتغيّر كما في الأكسس.
* **الحساب كالأكسس حرفيًّا** (``UUHissapBank``): يدخل الرصيد كشف حساب البنك سطرًا «رصيد أول المدة» (إيداعات)
  بتاريخه **إذا كان أكبر من صفر فقط** — وهو مبنيّ في ``bank_repository.UNION_SQL`` ولا يتغيّر هنا.
* التحقّق (تطوير؛ لم يكن في الأكسس): التاريخ مطلوب، والمبلغ رقم مطلوب لا يكون بالسالب؛ و**تنبيه بتأكيد** إن كان
  المبلغ صفرًا (فلن يدخل الكشف) — ``warnings``.
* في الأكسس «تعديل» و«حفظ» فقط: فلا إضافة ولا حذف. وإن خلا الجدول أُنشئ السجلّ عند أوّل حفظ.
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``bank.bank_opening_balance.*``، وحماية التعديل المتزامن.
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, get_db
from app.repositories.bank_opening_repository import ENTITY, BankOpeningRepository
from app.repositories.bank_repository import BankRepository
from app.services.audit_service import AuditService
from app.services.bank_service import BankService, _as_date
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.project_service import parse_number
from app.services.supplier_service import money

ENTITY_LABEL = "رصيد أوّل المدّة للبنك"
PERM = "bank.bank_opening_balance"
DATE_REQUIRED = "التاريخ مطلوب."
AMOUNT_TITLE = "المبلغ"
AMOUNT_REQUIRED = "المبلغ مطلوب."
WARN_NOT_COUNTED = "المبلغ صفر، فلن يدخل رصيد أوّل المدّة كشف حساب البنك (يدخل إذا كان أكبر من صفر فقط)."
COUNTED_TEXT = "✓ يدخل — «رصيد أول المدة» (إيداعات)"
NOT_COUNTED_TEXT = "✗ لا يدخل — المبلغ ليس أكبر من صفر"
SOURCE_KINDS = {"DEP": "إيداع", "EXP": "مصروف", "OPEN": "رصيد أول المدة"}


def _snapshot(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """السجلّ لسجلّ التعديلات دون «آخر تعديل» (ليس من حقول الجدول)."""
    return None if row is None else {k: v for k, v in row.items() if k not in ("changed_by", "changed_at")}


def counted(amount: Any) -> bool:
    """هل يدخل الرصيد كشف البنك؟ (``WHERE CASHAwel > 0`` في ``UUHissapBank``)."""
    return money(amount) > 0


class BankOpeningService:
    def __init__(self, db: Database | None = None, repository: BankOpeningRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or BankOpeningRepository(self.db)
        self.bank_repository = BankRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        out["opening_balance"] = money(row.get("opening_balance"))
        out["counted"] = counted(row.get("opening_balance"))
        return out

    def get(self) -> dict[str, Any] | None:
        """السجلّ الوحيد مع آخر تعديل عليه — استعلام واحد."""
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get())

    def account_summary(self) -> dict[str, Any]:
        """بطاقات «أثره في حساب البنك» = حساب البنك كلّه (``UUHissapBank``) كما في شاشة البنك."""
        PermissionService.require(f"{PERM}.view")
        return BankService.summarize(self.bank_repository.account())

    def statement_head(self, limit: int) -> list[dict[str, Any]]:
        """سطور كشف البنك **بالأحدث تاريخًا أوّلًا** (طلب المستخدم 2026-12-09، بدل الأقدم أوّلًا) ورصيدها التراكمي
        على الكشف كلّه (محسوب بالترتيب الزمني كالأكسس)."""
        PermissionService.require(f"{PERM}.view")
        rows = self.bank_repository.statement(None, limit)
        return [BankService._statement_row(r) for r in rows]

    def first_before(self, day: Any) -> dict[str, Any] | None:
        """أقدم سطر في الكشف قبل تاريخ الرصيد (ومعه العدد) — يظهر في الكشف قبل «رصيد أول المدة»."""
        PermissionService.require(f"{PERM}.view")
        day = _as_date(day)
        if day is None:
            return None
        row = self.repository.first_before(day)
        if row is None:
            return None
        out = dict(row)
        out["kind"] = SOURCE_KINDS.get(row["src"], "نقدي مع فاتورة")
        out["amount"] = money(row["depit"] or row["credit"])
        out["count"] = int(row["count"])
        return out

    # ---- تجهيز البيانات ----------------------------------------------------
    @staticmethod
    def _clean(data: dict[str, Any]) -> dict[str, Any]:
        balance_date = _as_date(data.get("balance_date"))
        if balance_date is None:
            raise BusinessError(DATE_REQUIRED)
        amount = parse_number(data.get("opening_balance"), AMOUNT_TITLE)
        if amount is None:
            raise BusinessError(AMOUNT_REQUIRED)
        return {"balance_date": balance_date, "opening_balance": float(amount)}

    @staticmethod
    def warnings(data: dict[str, Any]) -> list[str]:
        """تنبيهات قبل الحفظ (يُسأل المستخدم عنها، ولا تمنع الحفظ)."""
        try:
            amount = parse_number(data.get("opening_balance"), AMOUNT_TITLE)
        except BusinessError:
            return []
        return [WARN_NOT_COUNTED] if amount is not None and amount <= 0 else []

    @staticmethod
    def _label(row: dict[str, Any] | None) -> str:
        row = row or {}
        day = row.get("balance_date")
        day_text = day.strftime("%d/%m/%Y") if hasattr(day, "strftime") else ""
        return f"{money(row.get('opening_balance')):,.2f} — {day_text}"

    # ---- الحفظ ----------------------------------------------------------------
    def save(self, record_id: int | None, data: dict[str, Any], expected_version: int | None = None) -> int:
        """تعديل السجلّ الوحيد (أو إنشاؤه عند أوّل حفظ إن خلا الجدول)."""
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            current = self.repository.get(ex=tx, for_update=True)
            if record_id is None and current is None:
                new_id = self.repository.create(clean, ex=tx)
                after = self.repository.get(ex=tx)
                self.audit.record(tx, action="create", entity=ENTITY, entity_id=new_id,
                                  entity_label=ENTITY_LABEL, record_label=self._label(after), after=_snapshot(after))
                return new_id
            target = int(record_id) if record_id is not None else int(current["id"])
            if current is not None and int(current["id"]) != target:
                current = None
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=target)
            if current is None:
                raise BusinessError("رصيد أوّل المدّة غير موجود (ربما حُذف من جهاز آخر).")
            changed = self.repository.update(target, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=target)
            after = self.repository.get(ex=tx)
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=target, entity_label=ENTITY_LABEL,
                              record_label=self._label(after), before=_snapshot(current), after=_snapshot(after))
        return target


__all__ = ["BankOpeningService", "counted", "AMOUNT_REQUIRED", "COUNTED_TEXT", "DATE_REQUIRED",
           "NOT_COUNTED_TEXT", "WARN_NOT_COUNTED"]
