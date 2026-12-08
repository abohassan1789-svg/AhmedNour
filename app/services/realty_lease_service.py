"""خدمة «عقود إيجار العقارات» — المرحلة 11، الخطوة 11-3 (الصورة المعتمدة ``design_review/realty_leases/mockup.png``).

بنود المستخدم (2026-12-08):

* **رأس العقد:** رقم العقد (تلقائي ``LE-1``، ``LE-2``… ويُكتب يدويًّا) · **العقار** (كوده واسمه، يُختار من نافذة
  بحث منبثقة) · **اسم المستأجر** · **تاريخ البداية** · **مدّة العقد** رقمًا بالسنوات · **تاريخ النهاية** (تلقائيًّا =
  البداية + المدّة − يوم، ويُعدَّل).
* **توزيع الشيكات:** **طريقة التحصيل** (شهري · ربع سنوي · نصف سنوي · سنوي) ← **عدد الشيكات** = المدّة × (12 · 4 · 2 · 1)
  — فسنتان سنويًّا = شيكان، وشهريًّا = 24، ونصف سنوي = 4 · **مبلغ الشيك** · **تاريخ أوّل شيك** · **رقم أوّل شيك**
  (5001 ثمّ 5002، 5003…) · **اسم البنك** · **التنبيه قبل الشيك بكم يوم** (يُطبَّق على كلّ الشيكات).
* **التوزيع:** تاريخ كلّ شيك = تاريخ أوّل شيك + مدّة التحصيل؛ و**إذا كان يوم أوّل شيك 29/30/31 فالشيك في الشهر
  القصير آخر يوم فيه** (31/1 ← 28/2 ← 31/3)؛ ثمّ **يُعدَّل أيّ شيك**: رقمه وتاريخه ومبلغه وبنكه وأيّام تنبيهه وحالته.
* **حالة الشيك** للعرض: لم يُحصَّل · محصَّل · مرتجع — و**المحصَّل يخرج من الجرس**، والباقي يظهر فيه على تاريخ التنبيه.
* المبالغ **للعرض فقط**، ولا أثر على أيّ حساب؛ والصلاحيات ``realty.realty_leases.*``؛ وسجلّ التعديلات؛ وحماية التعديل
  المتزامن.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from app.database.db import Database, get_db
from app.repositories.realty_lease_repository import CODE_PREFIX, ENTITY, LINES_ENTITY, RealtyLeaseRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.realty_property_service import (
    STATUS_LATE,
    alert_date,
    as_date,
    days_from_alert,
    days_text,
    parse_days,
    reminder_status,
)

ENTITY_LABEL = "عقود إيجار العقارات"
PERM = "realty.realty_leases"
MAX_YEARS = 99

# طريقة التحصيل: الرمز ← (الاسم، الشهور بين الشيكين). «ربع سنوي» اقتراح وافق عليه المستخدم (2026-12-08).
METHODS: dict[str, tuple[str, int]] = {
    "monthly": ("شهري", 1), "quarterly": ("ربع سنوي", 3), "semiannual": ("نصف سنوي", 6), "annual": ("سنوي", 12)}
STATUS_PENDING, STATUS_COLLECTED, STATUS_RETURNED = "pending", "collected", "returned"
CHEQUE_STATUSES: dict[str, str] = {STATUS_PENDING: "لم يُحصَّل", STATUS_COLLECTED: "محصَّل",
                                   STATUS_RETURNED: "مرتجع"}

CODE_REQUIRED = "رقم العقد مطلوب."
CODE_TOO_LONG = "رقم العقد 20 حرفًا على الأكثر."
CODE_TAKEN = "رقم العقد مستخدم في عقد آخر."
PROPERTY_REQUIRED = "اختر العقار (زرّ 🔍)."
PROPERTY_MISSING = "العقار المختار غير موجود (ربما حُذف من جهاز آخر) — اختره من جديد."
TENANT_REQUIRED = "اسم المستأجر مطلوب."
START_REQUIRED = "تاريخ بداية العقد مطلوب."
YEARS_INVALID = f"مدّة العقد عدد سنوات صحيح من 1 إلى {MAX_YEARS}."
END_REQUIRED = "تاريخ نهاية العقد مطلوب."
END_BEFORE_START = "تاريخ نهاية العقد قبل تاريخ بدايته."
METHOD_REQUIRED = "اختر طريقة التحصيل."
AMOUNT_INVALID = "مبلغ الشيك رقم أكبر من صفر."
FIRST_DATE_REQUIRED = "تاريخ أوّل شيك مطلوب."
FIRST_NO_REQUIRED = "رقم أوّل شيك مطلوب."
FIRST_NO_INVALID = "رقم أوّل شيك ينتهي برقم (مثل 5001) حتى يزيد واحدًا لكلّ شيك."
NO_TOO_LONG = "رقم الشيك 20 حرفًا على الأكثر."
BANK_REQUIRED = "اسم البنك مطلوب."
NO_CHEQUES = "وزّع الشيكات أوّلًا (زرّ «⚡ توزيع الشيكات»)."
CHEQUE_NO_REQUIRED = "رقم الشيك مطلوب (السطر {n})."
CHEQUE_DATE_REQUIRED = "تاريخ الشيك مطلوب (السطر {n})."
CHEQUE_AMOUNT_INVALID = "مبلغ الشيك رقم أكبر من صفر (السطر {n})."
CHEQUE_BANK_REQUIRED = "اسم البنك مطلوب (السطر {n})."
CHEQUE_STATUS_INVALID = "حالة الشيك غير صحيحة (السطر {n})."
CHEQUE_DUPLICATE = "رقم الشيك {no} مكرّر في البنك نفسه (السطران {a} و{b})."
LEASE_MISSING = "العقد غير موجود (ربما حُذف من جهاز آخر)."

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


# ---- التواريخ والأرقام ------------------------------------------------------------------
def add_months(start: dt.date, months: int, day: int | None = None) -> dt.date:
    """``start`` + ``months`` شهرًا على اليوم ``day`` (يوم أوّل شيك)، و**في الشهر القصير آخر يوم فيه** (قرار المستخدم)."""
    total = start.year * 12 + (start.month - 1) + int(months)
    year, month = divmod(total, 12)
    month += 1
    last = calendar.monthrange(year, month)[1]
    return dt.date(year, month, min(day or start.day, last))


def end_date_for(start: Any, years: Any) -> dt.date | None:
    """نهاية العقد = البداية + المدّة بالسنوات − يوم (01/07/2026 لسنتين ← 30/06/2028)."""
    start = as_date(start)
    try:
        years = int(years)
    except (TypeError, ValueError):
        return None
    if start is None or not 1 <= years <= MAX_YEARS:
        return None
    return add_months(start, 12 * years) - dt.timedelta(days=1)


def months_step(method: str | None) -> int:
    return METHODS.get(method or "", ("", 0))[1]


def cheques_count(years: Any, method: str | None) -> int:
    """عدد الشيكات = المدّة × عدد مرّات التحصيل في السنة (شهري 12 · ربع سنوي 4 · نصف سنوي 2 · سنوي 1)."""
    step = months_step(method)
    try:
        years = int(years)
    except (TypeError, ValueError):
        return 0
    if not step or not 1 <= years <= MAX_YEARS:
        return 0
    return years * 12 // step


def next_cheque_no(number: str, step: int = 1) -> str:
    """رقم الشيك التالي: آخر رقم في النصّ + ``step`` مع بقاء عدد خاناته (5001 ← 5002 · 000099 ← 000100)."""
    text = str(number or "").translate(_ARABIC_DIGITS).strip()
    match = re.search(r"(\d+)$", text)
    if not match:
        raise BusinessError(FIRST_NO_INVALID)
    digits = match.group(1)
    return text[:match.start()] + str(int(digits) + int(step)).zfill(len(digits))


def parse_years(value: Any) -> int:
    text = str(value if value is not None else "").translate(_ARABIC_DIGITS).strip()
    try:
        number = float(text.replace(",", ""))
    except ValueError as exc:
        raise BusinessError(YEARS_INVALID) from exc
    if number != int(number) or not 1 <= number <= MAX_YEARS:
        raise BusinessError(YEARS_INVALID)
    return int(number)


def parse_amount(value: Any, message: str = AMOUNT_INVALID) -> Decimal:
    if isinstance(value, Decimal):
        number = value
    else:
        text = str(value if value is not None else "").translate(_ARABIC_DIGITS).replace("٫", ".")
        text = text.replace(",", "").replace("٬", "").strip()
        try:
            number = Decimal(text)
        except (InvalidOperation, ValueError) as exc:
            raise BusinessError(message) from exc
    if not number.is_finite() or number <= 0 or number >= Decimal("1e12"):
        raise BusinessError(message)
    return number.quantize(Decimal("0.01"))


def money(value: Any) -> str:
    try:
        return f"{Decimal(value or 0):,.2f}"
    except (InvalidOperation, ValueError):
        return ""


# ---- التوزيع ---------------------------------------------------------------------------------
def generate_cheques(header: dict[str, Any]) -> list[dict[str, Any]]:
    """جدول الشيكات من الرأس: العدد من المدّة وطريقة التحصيل، والتاريخ = أوّل شيك + مدّة التحصيل (آخر الشهر القصير)،
    والرقم = السابق + 1، والمبلغ والبنك والتنبيه من الرأس، والحالة «لم يُحصَّل»."""
    method = header.get("collection_method")
    if method not in METHODS:
        raise BusinessError(METHOD_REQUIRED)
    years = parse_years(header.get("duration_years"))
    amount = parse_amount(header.get("cheque_amount"))
    first = as_date(header.get("first_cheque_date"))
    if first is None:
        raise BusinessError(FIRST_DATE_REQUIRED)
    first_no = " ".join(str(header.get("first_cheque_no") or "").translate(_ARABIC_DIGITS).split())
    if not first_no:
        raise BusinessError(FIRST_NO_REQUIRED)
    next_cheque_no(first_no, 0)                                   # ينتهي برقم؟
    bank = " ".join(str(header.get("bank_name") or "").split())
    if not bank:
        raise BusinessError(BANK_REQUIRED)
    days = parse_days(header.get("alert_days"))
    step = months_step(method)
    count = cheques_count(years, method)
    numbers = [next_cheque_no(first_no, k) for k in range(count)]
    if any(len(n) > 20 for n in numbers):
        raise BusinessError(NO_TOO_LONG)
    return [{"cheque_no": numbers[k], "cheque_date": add_months(first, k * step, first.day), "amount": amount,
             "bank_name": bank[:100], "alert_days": days, "status": STATUS_PENDING} for k in range(count)]


def edited_fields(lines: list[dict[str, Any]], header: dict[str, Any]) -> list[set[str]]:
    """لكلّ شيك: الخانات التي تختلف عمّا يوزّعه الرأس (فتُلوَّن صفراء ✎). شيكٌ زائد على التوزيع = كلّه معدَّل."""
    try:
        expected = generate_cheques(header)
    except BusinessError:
        expected = []
    keys = ("cheque_no", "cheque_date", "amount", "bank_name", "alert_days")
    out: list[set[str]] = []
    for i, line in enumerate(lines):
        if i >= len(expected):
            out.append(set(keys))
            continue
        exp = expected[i]
        changed = set()
        for k in keys:
            a, b = line.get(k), exp.get(k)
            if k == "amount":
                try:
                    same = Decimal(a) == Decimal(b)
                except (InvalidOperation, TypeError, ValueError):
                    same = False
            elif k == "cheque_date":
                same = as_date(a) == as_date(b)
            elif k == "alert_days":
                same = int(a or 0) == int(b or 0)
            else:
                same = " ".join(str(a or "").split()) == " ".join(str(b or "").split())
            if not same:
                changed.add(k)
        out.append(changed)
    return out


# ---- الحالة والكروت -----------------------------------------------------------------------
def enrich_cheque(line: dict[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    """تاريخ التنبيه، ونصّ حالة الشيك، والتنبيه (متأخر · مستحقّ اليوم · نبّه الآن · بعد N · لم يحِن) — والمحصَّل «—»."""
    out = dict(line)
    out["alert_date"] = alert_date(line.get("cheque_date"), line.get("alert_days"))
    status = line.get("status") or STATUS_PENDING
    out["status_text"] = CHEQUE_STATUSES.get(status, status)
    if status == STATUS_COLLECTED:
        out["alert_status"], out["alert_text"] = "", "—"
    else:
        out["alert_status"], out["alert_text"] = reminder_status(line.get("cheque_date"), line.get("alert_days"),
                                                                 today)
    return out


def cheques_summary(lines: list[dict[str, Any]], end: Any = None, today: dt.date | None = None) -> dict[str, Any]:
    """كروت الشاشة: شيكات العقد وإجماليها · المحصَّلة · المتبقية (غير المحصَّلة) · المتأخرة · الشيك القادم · نهاية العقد."""
    today = today or dt.date.today()

    def total(rows: list[dict[str, Any]]) -> Decimal:
        s = Decimal("0")
        for r in rows:
            try:
                s += Decimal(r.get("amount") or 0)
            except (InvalidOperation, ValueError):
                pass
        return s

    rows = [enrich_cheque(r, today) for r in lines]
    collected = [r for r in rows if r.get("status") == STATUS_COLLECTED]
    remaining = [r for r in rows if r.get("status") != STATUS_COLLECTED]
    late = sorted((r for r in rows if r["alert_status"] == STATUS_LATE), key=lambda r: as_date(r["cheque_date"]))
    upcoming = sorted((r for r in remaining if as_date(r.get("cheque_date")) and as_date(r["cheque_date"]) >= today),
                      key=lambda r: as_date(r["cheque_date"]))
    nxt = upcoming[0] if upcoming else None
    end = as_date(end)
    return {"count": len(rows), "total": total(rows),
            "collected": len(collected), "collected_total": total(collected),
            "remaining": len(remaining), "remaining_total": total(remaining),
            "late": len(late), "first_late": late[0] if late else None,
            "next": nxt, "next_in": (as_date(nxt["cheque_date"]) - today).days if nxt else None,
            "end": end, "end_in": (end - today).days if end else None}


def normalize_code(value: Any) -> str:
    code = " ".join(str(value or "").split())
    upper = code.upper()
    if upper.startswith(f"{CODE_PREFIX}-") and upper[len(CODE_PREFIX) + 1:].isdigit():
        code = upper                                        # le-5 ← LE-5
    return code


class RealtyLeaseService:
    def __init__(self, db: Database | None = None, repository: RealtyLeaseRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or RealtyLeaseRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    def list_leases(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.list()

    def get(self, lease_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self.repository.get(int(lease_id))

    def cheques(self, lease_id: int) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [enrich_cheque(r) for r in self.repository.cheques(int(lease_id))]

    def properties(self) -> list[dict[str, Any]]:
        """نافذة «اختيار العقار» (بصلاحية عرض العقود)."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.properties()

    def property(self, property_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self.repository.property(int(property_id))

    def next_code(self) -> str:
        return self.repository.next_code()

    def code_taken(self, code: str, exclude_id: int | None = None) -> bool:
        code = normalize_code(code)
        return bool(code) and self.repository.code_taken(code, exclude_id)

    def active_count(self) -> int:
        return self.repository.active_count()

    # ---- التحقّق ----------------------------------------------------------------
    @staticmethod
    def clean(data: dict[str, Any]) -> dict[str, Any]:
        code = normalize_code(data.get("lease_code"))
        if not code:
            raise BusinessError(CODE_REQUIRED)
        if len(code) > 20:
            raise BusinessError(CODE_TOO_LONG)
        try:
            property_id = int(data.get("property_id") or 0)
        except (TypeError, ValueError):
            property_id = 0
        if property_id <= 0:
            raise BusinessError(PROPERTY_REQUIRED)
        tenant = " ".join(str(data.get("tenant_name") or "").split())
        if not tenant:
            raise BusinessError(TENANT_REQUIRED)
        start = as_date(data.get("start_date"))
        if start is None:
            raise BusinessError(START_REQUIRED)
        years = parse_years(data.get("duration_years"))
        end = as_date(data.get("end_date"))
        if end is None:
            raise BusinessError(END_REQUIRED)
        if end < start:
            raise BusinessError(END_BEFORE_START)
        method = data.get("collection_method")
        if method not in METHODS:
            raise BusinessError(METHOD_REQUIRED)
        amount = parse_amount(data.get("cheque_amount"))
        first = as_date(data.get("first_cheque_date"))
        if first is None:
            raise BusinessError(FIRST_DATE_REQUIRED)
        first_no = " ".join(str(data.get("first_cheque_no") or "").translate(_ARABIC_DIGITS).split())
        if not first_no:
            raise BusinessError(FIRST_NO_REQUIRED)
        if len(first_no) > 20:
            raise BusinessError(NO_TOO_LONG)
        next_cheque_no(first_no, 0)
        bank = " ".join(str(data.get("bank_name") or "").split())
        if not bank:
            raise BusinessError(BANK_REQUIRED)
        return {"lease_code": code, "property_id": property_id, "tenant_name": tenant[:150], "start_date": start,
                "duration_years": years, "end_date": end, "collection_method": method, "cheque_amount": amount,
                "first_cheque_date": first, "first_cheque_no": first_no, "bank_name": bank[:100],
                "alert_days": parse_days(data.get("alert_days"))}

    @staticmethod
    def clean_cheques(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not lines:
            raise BusinessError(NO_CHEQUES)
        out, seen = [], {}
        for n, line in enumerate(lines, 1):
            no = " ".join(str(line.get("cheque_no") or "").translate(_ARABIC_DIGITS).split())
            if not no:
                raise BusinessError(CHEQUE_NO_REQUIRED.format(n=n))
            if len(no) > 20:
                raise BusinessError(NO_TOO_LONG)
            date = as_date(line.get("cheque_date"))
            if date is None:
                raise BusinessError(CHEQUE_DATE_REQUIRED.format(n=n))
            amount = parse_amount(line.get("amount"), CHEQUE_AMOUNT_INVALID.format(n=n))
            bank = " ".join(str(line.get("bank_name") or "").split())
            if not bank:
                raise BusinessError(CHEQUE_BANK_REQUIRED.format(n=n))
            status = line.get("status") or STATUS_PENDING
            if status not in CHEQUE_STATUSES:
                raise BusinessError(CHEQUE_STATUS_INVALID.format(n=n))
            key = (no.upper(), bank.upper())
            if key in seen:
                raise BusinessError(CHEQUE_DUPLICATE.format(no=no, a=seen[key], b=n))
            seen[key] = n
            out.append({"cheque_no": no, "cheque_date": date, "amount": amount, "bank_name": bank[:100],
                        "alert_days": parse_days(line.get("alert_days")), "status": status})
        return out

    def check(self, data: dict[str, Any], lines: list[dict[str, Any]], lease_id: int | None = None) -> None:
        """التحقّق كلّه قبل سؤال الحفظ (ومنه تكرار رقم العقد ووجود العقار)."""
        clean = self.clean(data)
        self.clean_cheques(lines)
        if self.repository.property(clean["property_id"]) is None:
            raise BusinessError(PROPERTY_MISSING)
        if self.repository.code_taken(clean["lease_code"], lease_id):
            raise BusinessError(CODE_TAKEN)

    @staticmethod
    def _label(row: dict[str, Any] | None) -> str:
        row = row or {}
        return f"{row.get('lease_code') or ''} — {row.get('tenant_name') or ''} ({row.get('property_code') or ''})"

    @staticmethod
    def _audit_head(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = {k: row.get(k) for k in ("lease_code", "property_code", "property_name", "tenant_name", "start_date",
                                         "duration_years", "end_date", "cheque_amount", "first_cheque_date",
                                         "first_cheque_no", "bank_name", "alert_days", "row_version")}
        out["collection_method"] = METHODS.get(row.get("collection_method") or "", (row.get("collection_method"),))[0]
        return out

    @staticmethod
    def _audit_lines(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        keys = ("cheque_no", "cheque_date", "amount", "bank_name", "alert_days")
        return [{**{k: r.get(k) for k in keys}, "cheque_status": CHEQUE_STATUSES.get(r.get("status"), r.get("status"))}
                for r in rows]

    # ---- الحفظ والحذف ----------------------------------------------------------
    def save(self, data: dict[str, Any], lines: list[dict[str, Any]], lease_id: int | None = None,
             expected_version: int | None = None) -> int:
        creating = lease_id is None
        PermissionService.require(f"{PERM}.{'create' if creating else 'edit'}")
        PermissionService.require(f"{PERM}.save")
        clean = self.clean(data)
        clean_lines = self.clean_cheques(lines)
        with self.db.atomic() as tx:
            tx.execute("LOCK TABLE realty.leases IN SHARE ROW EXCLUSIVE MODE")       # الرقم لا يتكرّر بين الأجهزة
            current, before_lines = None, []
            if not creating:
                lease_id = int(lease_id)
                current = self.repository.get(lease_id, ex=tx, for_update=True)
                self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=lease_id)
                if current is None:
                    raise BusinessError(LEASE_MISSING)
                before_lines = self.repository.cheques(lease_id, ex=tx)
            if self.repository.property(clean["property_id"], ex=tx) is None:
                raise BusinessError(PROPERTY_MISSING)
            if self.repository.code_taken(clean["lease_code"], lease_id, ex=tx):
                raise BusinessError(CODE_TAKEN)
            if creating:
                lease_id = self.repository.create(clean, ex=tx)
            else:
                changed = self.repository.update(lease_id, clean, ex=tx, expected_version=expected_version)
                self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=lease_id)
            self.repository.replace_cheques(lease_id, clean_lines, ex=tx)
            after = self.repository.get(lease_id, ex=tx)
            after_lines = self.repository.cheques(lease_id, ex=tx)
            if current is not None and after["row_version"] == current["row_version"] \
                    and self._audit_lines(before_lines) != self._audit_lines(after_lines):
                # تغيّرت الشيكات وحدها: يزيد الإصدار صراحةً حتى يُكتشف التعديل المتزامن على الجدول أيضًا
                tx.execute("UPDATE realty.leases SET row_version = row_version + 1 WHERE id = %s", [lease_id])
                after = self.repository.get(lease_id, ex=tx)
            self.audit.record(tx, action="create" if creating else "update", entity=ENTITY, entity_id=lease_id,
                              entity_label=ENTITY_LABEL, record_label=self._label(after),
                              before=self._audit_head(current), after=self._audit_head(after),
                              lines={LINES_ENTITY: {"before": self._audit_lines(before_lines),
                                                    "after": self._audit_lines(after_lines)}})
        return int(lease_id)

    def delete(self, lease_id: int, expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        lease_id = int(lease_id)
        with self.db.atomic() as tx:
            current = self.repository.get(lease_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=lease_id)
            if current is None:
                raise BusinessError(LEASE_MISSING)
            lines = self.repository.cheques(lease_id, ex=tx)
            deleted = self.repository.delete(lease_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=lease_id)
            delete_record_attachments(tx, ENTITY, lease_id)        # 11-9: المرفقات تُحذف مع العقد
            # «✓ تمّ» لشيكات هذا العقد في الجرس لا معنى له بعد حذفه
            tx.execute("DELETE FROM realty.reminder_dismissals WHERE source = 'lease' AND description LIKE %s",
                       [f"%({current['lease_code']})"])
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=lease_id, entity_label=ENTITY_LABEL,
                              record_label=self._label(current), before=self._audit_head(current),
                              lines={LINES_ENTITY: {"before": self._audit_lines(lines), "after": []}})


__all__ = [
    "CHEQUE_STATUSES", "CODE_TAKEN", "METHODS", "NO_CHEQUES", "PERM", "RealtyLeaseService", "STATUS_COLLECTED",
    "STATUS_PENDING", "STATUS_RETURNED", "add_months", "cheques_count", "cheques_summary", "days_from_alert",
    "days_text", "edited_fields", "end_date_for", "enrich_cheque", "generate_cheques", "money", "next_cheque_no",
    "normalize_code", "parse_amount", "parse_years",
]
