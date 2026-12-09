"""شاشة «الإيصال» (سند صرف): إضافة السندات وتعديلها وحذفها، و«المبلغ كتابةً»، وبطاقات الإيصالات وتبويباتها.

* **الحقول كما في الجدول** (لا حقول جديدة): رقم السند (مطلوب؛ الجديد = ``DMax(number1) + 1`` كالأكسس، ويُعدَّل،
  ولا يتكرّر — تطوير) · التاريخ (مطلوب؛ اليوم كـ ``Date()``) · دفعنا إلى (مطلوب، نصّ حرّ حتى 120) · المبلغ (أكبر من
  صفر — تطوير) · نوع الدفع («نقدا» / «شيك» كقائمة الأكسس، والفارغ المنقول يبقى فارغًا) · مسحوب على (للشيك فقط، حتى
  120) · وذلك عن (حتى 150).
* **لا حساب للسند** (``tbSanad`` لا يدخل أيّ كشف في الأكسس)؛ والبطاقات والتبويبات عرض فقط (عدد ومجموع).
* **«المبلغ كتابةً»** = ``NoToTxt(المبلغ، sd.r، sd.h) & " لا غير"`` (``tafqit``) بعملة ``sd`` (``biz.company_info``).
* تنبيه بتأكيد (لا منع): شيك بلا «مسحوب على».
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``bank.receipt.*``، وحماية التعديل المتزامن، وقفل يرتّب
  أرقام السندات بين الأجهزة.
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, get_db
from app.repositories.receipt_repository import ReceiptRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.bank_service import _as_date
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.project_service import parse_number
from app.services.supplier_service import money
from app.services.tafqit import amount_in_words

ENTITY = "biz.payment_vouchers"
ENTITY_LABEL = "سند صرف"
PERM = "bank.receipt"
CASH = "نقدا"            # قيم قائمة الأكسس كما هي ("شيك";"نقدا")
CHEQUE = "شيك"
METHODS = (CASH, CHEQUE)
METHOD_TITLES = {CASH: "نقدًا", CHEQUE: "شيك", None: "غير محدّد"}
PAID_TO_MAX = 120
DRAWN_ON_MAX = 120
DESCRIPTION_MAX = 150
NUMBER_TITLE = "رقم السند"
NUMBER_REQUIRED = "رقم السند مطلوب."
NUMBER_POSITIVE = "رقم السند يجب أن يكون أكبر من صفر."
NUMBER_TAKEN = "رقم السند {no} مستخدم في سند آخر (الرقم التالي المتاح: {next})."
DATE_REQUIRED = "التاريخ مطلوب."
PAID_TO_REQUIRED = "«دفعنا إلى» مطلوب."
AMOUNT_TITLE = "المبلغ"
AMOUNT_REQUIRED = "المبلغ مطلوب."
AMOUNT_POSITIVE = "المبلغ يجب أن يكون أكبر من صفر."
METHOD_INVALID = "نوع الدفع: «نقدا» أو «شيك»."
NOT_FOUND = "السند غير موجود."
WARN_CHEQUE_NO_BANK = "الدفع بشيك دون «مسحوب على» (البنك ورقم الشيك)."
DEFAULT_CURRENCY = ("ريال قطرى", "درهم")


def _text(value: Any) -> str:
    return str(value or "").strip()


def month_key(day: Any) -> str:
    return day.strftime("%Y-%m") if hasattr(day, "strftime") else ""


class ReceiptService:
    def __init__(self, db: Database | None = None, repository: ReceiptRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or ReceiptRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)
        self._currency: tuple[str, str] | None = None

    # ---- القراءة -------------------------------------------------------------
    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        out["amount"] = money(row.get("amount"))
        out["method_text"] = METHOD_TITLES.get(row.get("payment_method"), row.get("payment_method") or "غير محدّد")
        return out

    def list_vouchers(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.list_vouchers()]

    def get_voucher(self, voucher_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get_voucher(int(voucher_id)))

    def next_number(self) -> int:
        PermissionService.require(f"{PERM}.view")
        return self.repository.next_number()

    def currency(self) -> tuple[str, str]:
        """عملة التفقيط من ``sd`` (تُقرأ مرّة واحدة)."""
        if self._currency is None:
            row = self.repository.currency() or {}
            self._currency = (row.get("currency_name_1") or DEFAULT_CURRENCY[0],
                              row.get("currency_name_2") or DEFAULT_CURRENCY[1])
        return self._currency

    def company_name(self) -> str:
        """اسم الشركة (عربي) لترويسة سند الصرف المطبوع."""
        PermissionService.require(f"{PERM}.view")
        return str((self.repository.company() or {}).get("name_ar") or "").strip()

    def words(self, amount: Any) -> str:
        """«المبلغ كتابةً» كما يطبعه سند الصرف (دون المسافة التي تبدأ بها الدالّة)."""
        try:
            value = parse_number(amount, AMOUNT_TITLE)
        except BusinessError:
            return ""
        if value is None:
            return ""
        return amount_in_words(value, *self.currency()).strip()

    # ---- البطاقات والتبويبات (من قائمة السندات نفسها — دون استعلامات) -----------------
    @staticmethod
    def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
        """«كلّ الإيصالات» و«حسب نوع الدفع» وأعداد المستلمين والأشهر."""
        out: dict[str, Any] = {"count": len(rows), "total": money(sum(r["amount"] for r in rows)),
                               "first_date": None, "last_date": None}
        dates = [r["voucher_date"] for r in rows if r.get("voucher_date")]
        if dates:
            out["first_date"], out["last_date"] = min(dates), max(dates)
        for key, method in (("cash", CASH), ("cheque", CHEQUE), ("unset", None)):
            chosen = [r for r in rows if (r.get("payment_method") or None) == method]
            out[f"{key}_count"] = len(chosen)
            out[f"{key}_total"] = money(sum(r["amount"] for r in chosen))
        out["payees_count"] = len({_text(r.get("paid_to")) for r in rows})
        out["months_count"] = len({month_key(r.get("voucher_date")) for r in rows})
        return out

    @staticmethod
    def newest_first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """جداول الشاشة بالأحدث تاريخًا دائمًا (طلب المستخدم 2026-12-09) — لا برقم السند: الأحدث تاريخًا أوّلًا، وفي
        اليوم نفسه الأحدث إدخالًا (الرقم الأكبر)، وما بلا تاريخ آخرًا. للعرض فقط (التنقّل والحساب كما هما)."""
        dated = [r for r in rows if _as_date(r.get("voucher_date")) is not None]
        undated = [r for r in rows if _as_date(r.get("voucher_date")) is None]
        dated.sort(key=lambda r: (_as_date(r.get("voucher_date")), r.get("id") or 0), reverse=True)
        undated.sort(key=lambda r: r.get("id") or 0, reverse=True)
        return dated + undated

    @classmethod
    def payee_rows(cls, rows: list[dict[str, Any]], name: Any) -> list[dict[str, Any]]:
        """«إيصالات المستلم»: سندات الاسم نفسه — الأحدث تاريخًا أوّلًا."""
        name = _text(name)
        return cls.newest_first([r for r in rows if _text(r.get("paid_to")) == name]) if name else []

    @staticmethod
    def month_rows(rows: list[dict[str, Any]], day: Any) -> list[dict[str, Any]]:
        key = month_key(day)
        return [r for r in rows if key and month_key(r.get("voucher_date")) == key]

    @staticmethod
    def by_payee(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """«حسب المستلم» (وهي نفسها نافذة البحث في «دفعنا إلى»): الأكثر مبلغًا أوّلًا."""
        groups: dict[str, dict[str, Any]] = {}
        for r in rows:
            name = _text(r.get("paid_to"))
            g = groups.setdefault(name, {"id": name, "name": name, "count": 0, "total": 0.0, "last_date": None,
                                         "last_id": None})
            g["count"] += 1
            g["total"] += r["amount"]
            day = r.get("voucher_date")
            if day is not None and (g["last_date"] is None or day >= g["last_date"]):
                g["last_date"], g["last_id"] = day, r["id"]
            elif g["last_id"] is None:
                g["last_id"] = r["id"]
        out = [{**g, "total": money(g["total"])} for g in groups.values()]
        return sorted(out, key=lambda g: (-g["total"], g["name"]))

    @staticmethod
    def by_month(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """«حسب الشهر»: عدد السندات ومجموعها — الأحدث أوّلًا."""
        groups: dict[str, dict[str, Any]] = {}
        for r in rows:
            key = month_key(r.get("voucher_date"))
            g = groups.setdefault(key, {"id": key, "count": 0, "total": 0.0, "cash_total": 0.0,
                                        "cheque_total": 0.0})
            g["count"] += 1
            g["total"] += r["amount"]
            if r.get("payment_method") == CASH:
                g["cash_total"] += r["amount"]
            elif r.get("payment_method") == CHEQUE:
                g["cheque_total"] += r["amount"]
        out = []
        for key, g in groups.items():
            text = f"{key[5:7]}/{key[:4]}" if key else "بدون تاريخ"
            out.append({**g, "month_text": text, "total": money(g["total"]), "cash_total": money(g["cash_total"]),
                        "cheque_total": money(g["cheque_total"])})
        return sorted(out, key=lambda g: g["id"], reverse=True)

    @staticmethod
    def descriptions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """نافذة البحث في «وذلك عن»: البيانات المكتوبة من قبل — الأكثر تكرارًا أوّلًا."""
        groups: dict[str, dict[str, Any]] = {}
        for r in rows:
            text = _text(r.get("description"))
            if not text:
                continue
            g = groups.setdefault(text, {"id": text, "description": text, "count": 0, "last_date": None})
            g["count"] += 1
            day = r.get("voucher_date")
            if day is not None and (g["last_date"] is None or day > g["last_date"]):
                g["last_date"] = day
        return sorted(groups.values(), key=lambda g: (-g["count"], g["description"]))

    def overview(self) -> list[dict[str, Any]]:
        """كلّ السندات (لتصدير Excel)."""
        return self.list_vouchers()

    # ---- تجهيز البيانات ----------------------------------------------------
    @staticmethod
    def _clean(data: dict[str, Any]) -> dict[str, Any]:
        number = parse_number(data.get("voucher_no"), NUMBER_TITLE, integer=True)
        if number is None:
            raise BusinessError(NUMBER_REQUIRED)
        if number <= 0:
            raise BusinessError(NUMBER_POSITIVE)
        voucher_date = _as_date(data.get("voucher_date"))
        if voucher_date is None:
            raise BusinessError(DATE_REQUIRED)
        paid_to = _text(data.get("paid_to"))
        if not paid_to:
            raise BusinessError(PAID_TO_REQUIRED)
        if len(paid_to) > PAID_TO_MAX:
            raise BusinessError(f"«دفعنا إلى» أطول من المسموح ({PAID_TO_MAX} حرفًا).")
        amount = parse_number(data.get("amount"), AMOUNT_TITLE)
        if amount is None:
            raise BusinessError(AMOUNT_REQUIRED)
        if amount <= 0:
            raise BusinessError(AMOUNT_POSITIVE)
        method = data.get("payment_method") or None
        if method is not None and method not in METHODS:
            raise BusinessError(METHOD_INVALID)
        drawn_on = _text(data.get("drawn_on")) if method == CHEQUE else ""
        if len(drawn_on) > DRAWN_ON_MAX:
            raise BusinessError(f"«مسحوب على» أطول من المسموح ({DRAWN_ON_MAX} حرفًا).")
        description = _text(data.get("description"))
        if len(description) > DESCRIPTION_MAX:
            raise BusinessError(f"«وذلك عن» أطول من المسموح ({DESCRIPTION_MAX} حرفًا).")
        return {"voucher_no": int(number), "voucher_date": voucher_date, "amount": float(amount), "paid_to": paid_to,
                "payment_method": method, "drawn_on": drawn_on or None, "description": description or None}

    @staticmethod
    def warnings(data: dict[str, Any]) -> list[str]:
        """تنبيهات قبل الحفظ (يُسأل المستخدم عنها، ولا تمنع الحفظ)."""
        if data.get("payment_method") == CHEQUE and not _text(data.get("drawn_on")):
            return [WARN_CHEQUE_NO_BANK]
        return []

    def _check_number(self, tx, number: int, exclude_id: int | None) -> None:  # noqa: ANN001
        self.repository.lock_numbers(tx)
        if self.repository.number_taken(number, exclude_id, ex=tx):
            raise BusinessError(NUMBER_TAKEN.format(no=number, next=self.repository.next_number(ex=tx)))

    @staticmethod
    def _label(row: dict[str, Any] | None) -> str:
        row = row or {}
        day = row.get("voucher_date")
        day_text = day.strftime("%d/%m/%Y") if hasattr(day, "strftime") else ""
        return f"سند {row.get('voucher_no')} — {money(row.get('amount')):,.2f} — {row.get('paid_to') or ''} — {day_text}"

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def create_voucher(self, data: dict[str, Any]) -> int:
        PermissionService.require(f"{PERM}.create")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            self._check_number(tx, clean["voucher_no"], None)
            voucher_id = self.repository.create(clean, ex=tx)
            after = self.repository.get_voucher(voucher_id, ex=tx)
            self.audit.record(tx, action="create", entity=ENTITY, entity_id=voucher_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(after), after=after)
        return voucher_id

    def update_voucher(self, voucher_id: int, data: dict[str, Any], expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        voucher_id = int(voucher_id)
        with self.db.atomic() as tx:
            current = self.repository.get_voucher(voucher_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=voucher_id)
            if current is None:
                raise BusinessError(NOT_FOUND)
            if clean["voucher_no"] != current.get("voucher_no"):
                self._check_number(tx, clean["voucher_no"], voucher_id)
            changed = self.repository.update(voucher_id, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=voucher_id)
            after = self.repository.get_voucher(voucher_id, ex=tx)
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=voucher_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(after), before=current, after=after)

    def delete_voucher(self, voucher_id: int, expected_version: int | None = None) -> None:
        """لا شيء في القاعدة يشير إلى السند، فيُحذف بعد التأكيد (كما في الأكسس)."""
        PermissionService.require(f"{PERM}.delete")
        voucher_id = int(voucher_id)
        with self.db.atomic() as tx:
            current = self.repository.get_voucher(voucher_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=voucher_id)
            if current is None:
                raise BusinessError(NOT_FOUND)
            deleted = self.repository.delete(voucher_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=voucher_id)
            delete_record_attachments(tx, ENTITY, voucher_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=voucher_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(current), before=current)


__all__ = ["ReceiptService", "AMOUNT_POSITIVE", "AMOUNT_REQUIRED", "CASH", "CHEQUE", "DATE_REQUIRED",
           "METHOD_TITLES", "NUMBER_REQUIRED", "NUMBER_TAKEN", "PAID_TO_REQUIRED", "WARN_CHEQUE_NO_BANK"]
