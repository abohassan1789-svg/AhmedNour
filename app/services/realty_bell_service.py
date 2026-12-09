"""خدمة «جرس الإشعارات» — المرحلة 11، الخطوة 11-5 (الصورتان المعتمدتان ``design_review/realty_bell/``).

* **المصادر:** إشعارات «تكويد العقارات» (``realty.property_reminders``)، و**شيكات عقود الإيجار** غير المحصَّلة
  (11-3: تاريخ الاستحقاق = تاريخ الشيك، والمحصَّل يخرج من الجرس)، و**«التذكيرات والإشعارات»** اليدوية (11-4: المصدر
  ``manual``، والعقار فيها اختياري، و«✓ تمّ» لها في سجلّ التذكير نفسه فيظهر في شاشتها أيضًا).
* **الرقم الأحمر على الجرس** = ما دخل فترة التنبيه أو تأخّر ولم يُعلَّم «تمّ»: متأخر + مستحقّ اليوم + نبّه الآن.
  و**«قريبًا»** (الاستحقاق خلال 60 يومًا) يظهر في اللوحة للعلم فقط ولا يدخل في الرقم.
* **كلّ شيء على تاريخ التنبيه نفسه** (قرار المستخدم 2026-12-08: «عايز التنبيهات على التنبيه نفسه»): «قريبًا» = تاريخ
  التنبيه خلال 60 يومًا، و«المتبقي» = الأيّام الباقية **على تاريخ التنبيه**، ويُعرض مع كلّ إشعار تاريخ التنبيه وتاريخ
  الاستحقاق معًا.
* **البحث (طلب المستخدم):** بين تاريخين **بتاريخ التنبيه** (ما يقع تاريخ تنبيهه في الفترة ولو لم يحِن)، و**«المتبقي
  على التنبيه»**: «يومان» = **يومان فأقلّ** (من اليوم إلى يومين — قرار المستخدم 2026-12-08)؛ والافتراضي الكلّ.
  **ويطابق البحثُ كلَّ إشعار تقع فترته (من تاريخ تنبيهه إلى تاريخ استحقاقه) في الفترة المختارة** (طلب المستخدم
  2026-12-09: «لو اخترت فترة… يجيب لي اللي خلالها»): فما بلغ تاريخ تنبيهه ولم يحِن استحقاقه بعد («نبّه الآن») يظهر
  في «خلال 3 أيام» وفي فترة تبدأ اليوم، لا الذي يبدأ تنبيهه فيها وحده.
  وتصفية بالحالة، و«ما عُلِّم تمّ».
* **«✓ تمّ»** يُخفي الإشعار من الجرس (``realty.reminder_dismissals``؛ وللتذكيرات ``realty.reminders.done_at``)،
  و«إرجاع» يُعيده.
* **الإرسال:** «إرسال إيميل» بملف PDF مرفق من المرسِل إلى المرسَل إليه في «إعدادات العقارات» (SMTP كالإيميل
  التجريبي)، ونصّ رسالة الواتساب ورقمه (والإرسال نفسه عبر واتساب ويب في الواجهة).
* **الصلاحيات** ``realty.realty_bell.*``: عرض = الجرس واللوحة · تعديل = «✓ تمّ» و«إرجاع» · طباعة = معاينة PDF ·
  تصدير = الإرسال بالواتساب والإيميل.
"""

from __future__ import annotations

import datetime as dt
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable

from app.config.paths import machine_data_dir
from app.database.db import Database, get_db
from app.repositories.realty_bell_repository import (
    ENTITY,
    SOURCE_LEASE,
    SOURCE_MANUAL,
    SOURCE_PROPERTY,
    RealtyBellRepository,
)
from app.repositories.realty_reminder_repository import RealtyReminderRepository
from app.repositories.realty_settings_repository import RealtySettingsRepository
from app.security.session import SESSION
from app.services.audit_service import AuditService
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.realty_property_service import (
    SOON_DAYS,
    STATUS_ALERT,
    STATUS_LATE,
    STATUS_LATER,
    STATUS_SOON,
    STATUS_TODAY,
    alert_date,
    as_date,
    days_text,
)
from app.services.realty_settings_service import (
    _smtp_error_text,
    full_whatsapp,
    has_password,
    saved_password,
    smtp_server,
)

PERM = "realty.realty_bell"
ENTITY_LABEL = "جرس الإشعارات"
REFRESH_MINUTES = 5                                   # التحديث التلقائي (قرار المستخدم 2026-12-08)
ATTENTION = (STATUS_LATE, STATUS_TODAY, STATUS_ALERT)  # ما يدخل في الرقم الأحمر

STATUS_NAMES = {STATUS_LATE: "متأخر", STATUS_TODAY: "مستحقّ اليوم", STATUS_ALERT: "نبّه الآن",
                STATUS_SOON: "قريبًا", STATUS_LATER: "لم يحِن"}
STATUS_ORDER = {STATUS_LATE: 0, STATUS_TODAY: 1, STATUS_ALERT: 2, STATUS_SOON: 3, STATUS_LATER: 4}
# اختيارات «المتبقي على الاستحقاق»: (النصّ، الأيّام) — None = الكلّ، وN = من اليوم إلى N يومًا.
DAYS_CHOICES: tuple[tuple[str, int | None], ...] = (
    ("الكلّ", None), ("اليوم", 0), ("يوم", 1), ("يومان", 2), ("3 أيام", 3), ("4 أيام", 4), ("أسبوع", 7))
# مصادر الإشعارات: (الرمز، الاسم، مفعَّل الآن)
SOURCES: tuple[tuple[str, str, bool], ...] = (
    ("property", "تكويد العقارات", True), ("lease", "الإيجارات", True), ("manual", "التذكيرات", True))
SOURCE_NAMES = {code: name for code, name, _active in SOURCES}

RANGE_INVALID = "«من تاريخ» بعد «إلى تاريخ» — صحّح الفترة."
DAYS_INVALID = "«المتبقي» عدد أيّام صحيح من 0 إلى 3650."
NOTHING_TO_SEND = "لا إشعارات في القائمة لإرسالها — غيّر البحث أو اختر «الكلّ»."
WHATSAPP_NOT_READY = "اكتب رقم الواتساب المرسَل إليه في «إعدادات العقارات» أوّلًا."
EMAIL_NOT_READY = ("أكمل إعدادات الإيميل في «إعدادات العقارات» أوّلًا (المرسِل والمرسَل إليه، وكلمة مرور التطبيقات "
                   "على هذا الجهاز).")
ITEM_MISSING = "الإشعار غير موجود (ربما عُدِّل أو حُذف من شاشة «تكويد العقارات») — حدّث القائمة."
LEASE_ITEM_MISSING = "الشيك غير موجود (ربما عُدِّل أو حُذف من شاشة «عقود إيجار العقارات») — حدّث القائمة."
MANUAL_ITEM_MISSING = "التذكير غير موجود (ربما حُذف من شاشة «التذكيرات والإشعارات») — حدّث القائمة."

SmtpFactory = Callable[[str, int, float], Any]


@dataclass
class BellFilter:
    """شروط البحث في لوحة الجرس — كلّها فارغة افتراضيًّا (= الكلّ)."""

    alert_from: dt.date | None = None
    alert_to: dt.date | None = None
    days_left: int | None = None          # None = الكلّ · N = ما يبلغ تنبيهه خلال N يومًا ولم يفت استحقاقه
    status: str | None = None             # None = الكلّ · late/today/alert/soon/later
    dismissed: bool = False               # True = «ما عُلِّم تمّ» وحده

    @property
    def searching(self) -> bool:
        """بحث بالفترة أو بالمتبقي ← تظهر كلّ الإشعارات المطابقة (ولو «لم يحِن»)."""
        return self.alert_from is not None or self.alert_to is not None or self.days_left is not None

    def check(self) -> None:
        if self.alert_from and self.alert_to and self.alert_from > self.alert_to:
            raise BusinessError(RANGE_INVALID)
        if self.days_left is not None and not 0 <= int(self.days_left) <= 3650:
            raise BusinessError(DAYS_INVALID)

    def describe(self) -> str:
        """سطر شروط البحث (رأس ملف PDF)."""
        def d(value: dt.date | None) -> str:
            return f"{value:%d/%m/%Y}" if value else "—"

        if self.alert_from or self.alert_to:
            period = f"من {d(self.alert_from)} إلى {d(self.alert_to)}"
        else:
            period = "الكلّ"
        left = "الكلّ" if self.days_left is None else (
            "اليوم" if self.days_left == 0 else f"{days_text(self.days_left)} فأقلّ")
        status = "الكلّ" if not self.status else STATUS_NAMES.get(self.status, self.status)
        sources = " و".join(f"«{name}»" for _code, name, active in SOURCES if active)
        parts = [f"تاريخ التنبيه: {period}", f"المتبقي على التنبيه: {left}", f"الحالة: {status}",
                 f"المصدر: {sources}"]
        if self.dismissed:
            parts.append("ما عُلِّم «تمّ»")
        return "   ·   ".join(parts)


# ---- التصنيف ---------------------------------------------------------------------------
def bell_status(due: dt.date | None, alert: dt.date | None, today: dt.date) -> str:
    """الحالة على تاريخ التنبيه: متأخر (فات الاستحقاق) · مستحقّ اليوم · نبّه الآن (بلغ تاريخ التنبيه) ·
    قريبًا (تاريخ التنبيه خلال 60 يومًا) · لم يحِن."""
    if due is None:
        return STATUS_LATER
    alert = alert or due
    if due < today:
        return STATUS_LATE
    if due == today:
        return STATUS_TODAY
    if alert <= today:
        return STATUS_ALERT
    if (alert - today).days <= SOON_DAYS:
        return STATUS_SOON
    return STATUS_LATER


def left_text(status: str, days_to_alert: int, days_to_due: int) -> str:
    """«المتبقي» على تاريخ التنبيه: «التنبيه بعد يومين»؛ وبعد بلوغه: «الاستحقاق بعد N» · «الاستحقاق اليوم» · «متأخر N»."""
    if status == STATUS_LATE:
        return f"متأخر {days_text(-days_to_due)}"
    if status == STATUS_TODAY:
        return "الاستحقاق اليوم"
    if status == STATUS_ALERT:
        return f"الاستحقاق بعد {days_text(days_to_due)}"
    return f"التنبيه بعد {days_text(days_to_alert)}"


def classify(row: dict[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    today = today or dt.date.today()
    out = dict(row)
    due = as_date(row.get("due_date"))
    out["due_date"] = due
    out["alert_date"] = alert_date(due, row.get("alert_days"))
    out["status"] = bell_status(due, out["alert_date"], today)
    out["status_name"] = STATUS_NAMES[out["status"]]
    out["days_left"] = (out["alert_date"] - today).days if out["alert_date"] else 0     # على تاريخ التنبيه
    out["days_to_due"] = (due - today).days if due else 0
    out["left_text"] = left_text(out["status"], out["days_left"], out["days_to_due"])
    out["attention"] = out["status"] in ATTENTION
    out["dismissed"] = bool(row.get("dismissed"))
    out["source"] = row.get("source") or SOURCE_PROPERTY
    return out


def bell_count(items: list[dict[str, Any]], source: str | None = None) -> int:
    """الرقم الأحمر: ما دخل فترة التنبيه أو تأخّر ولم يُعلَّم «تمّ» (ومن مصدر واحد إن حُدِّد)."""
    return sum(1 for r in items if r["attention"] and not r["dismissed"]
               and (source is None or r.get("source", SOURCE_PROPERTY) == source))


def _sort_key(row: dict[str, Any]) -> tuple:
    """المهمّ أوّلًا (متأخر ← اليوم ← نبّه الآن) بالاستحقاق، ثمّ الباقي بتاريخ التنبيه."""
    attention = row["status"] in ATTENTION
    when = (row["due_date"] if attention else row["alert_date"]) or dt.date.max
    return (STATUS_ORDER[row["status"]] if attention else 9, when, str(row.get("property_code") or ""),
            row.get("id") or 0)


def base_rows(items: list[dict[str, Any]], f: BellFilter) -> list[dict[str, Any]]:
    """ما في القائمة قبل التصفية بالحالة: الجرس (المهمّ + «قريبًا»)، أو كلّ ما يطابق البحث بالفترة/بالمتبقي."""
    rows = [r for r in items if r["dismissed"] == bool(f.dismissed)]
    if f.searching:
        # فترة الإشعار = من تاريخ تنبيهه إلى تاريخ استحقاقه، ويظهر إن تقاطعت مع الفترة المختارة (طلب المستخدم
        # 2026-12-09) — فـ«نبّه الآن» الذي بلغ تنبيهه ولم يحِن استحقاقه يظهر في فترة تبدأ اليوم وفي «خلال N يومًا».
        if f.alert_from is not None:
            rows = [r for r in rows if r["due_date"] and r["due_date"] >= f.alert_from]
        if f.alert_to is not None:
            rows = [r for r in rows if r["alert_date"] and r["alert_date"] <= f.alert_to]
        if f.days_left is not None:                       # من اليوم إلى N يومًا (ولا يدخل ما فات استحقاقه)
            rows = [r for r in rows if r["days_left"] <= int(f.days_left) and r["days_to_due"] >= 0]
    elif not f.dismissed:
        rows = [r for r in rows if r["status"] != STATUS_LATER]
    return sorted(rows, key=_sort_key)


def status_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = {s: 0 for s in STATUS_NAMES}
    for r in rows:
        counts[r["status"]] += 1
    counts["all"] = len(rows)
    return counts


def select_rows(items: list[dict[str, Any]], f: BellFilter) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """(صفوف القائمة بعد كلّ الشروط، وعدد كلّ حالة قبل التصفية بالحالة — لأزرار التصفية)."""
    rows = base_rows(items, f)
    counts = status_counts(rows)
    if f.status:
        rows = [r for r in rows if r["status"] == f.status]
    return rows, counts


def summary_text(rows: list[dict[str, Any]], today: dt.date | None = None) -> str:
    """ملخّص الرسالة المرافقة للملف (واتساب والإيميل)."""
    today = today or dt.date.today()
    c = status_counts(rows)
    lines = [f"🔔 إشعارات العقارات — حتى {today:%d/%m/%Y}",
             f"⛔ متأخر: {c[STATUS_LATE]} · 📌 مستحقّ اليوم: {c[STATUS_TODAY]} · ⏰ نبّه الآن: {c[STATUS_ALERT]}",
             f"🗓 قريبًا: {c[STATUS_SOON]} · لم يحِن: {c[STATUS_LATER]} · الإجمالي: {c['all']}",
             "التفاصيل في ملف PDF المرفق."]
    return "\n".join(lines)


def pdf_file_name(when: dt.datetime | dt.date | None = None) -> str:
    """اسم ملف الإشعارات بتاريخ ووقت الإنشاء (فلا يُستبدل ملف أُرسل قبله)."""
    when = when or dt.datetime.now()
    if not isinstance(when, dt.datetime):
        when = dt.datetime.combine(when, dt.time())
    return f"Realty_Alerts_{when:%Y-%m-%d_%H%M%S}.pdf"


def pdf_folder() -> Path:
    """مجلّد ملفات الإشعارات في مجلّد البرنامج على الجهاز (طلب المستخدم 2026-12-08):
    ``%ProgramData%\\AHN_Contracting\\RealtyAlerts`` — يُحفظ فيه كلّ ملف قبل إرساله بالواتساب أو الإيميل."""
    import os

    custom = os.environ.get("AHN_REALTY_PDF_DIR")
    folder = Path(custom) if custom else machine_data_dir() / "RealtyAlerts"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


class RealtyBellService:
    def __init__(self, db: Database | None = None, repository: RealtyBellRepository | None = None,
                 settings: RealtySettingsRepository | None = None, audit: AuditService | None = None,
                 smtp_factory: SmtpFactory | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or RealtyBellRepository(self.db)
        self.settings = settings or RealtySettingsRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.smtp_factory: SmtpFactory = smtp_factory or (lambda host, port, timeout: smtplib.SMTP(
            host, port, timeout=timeout))

    # ---- الصلاحيات ---------------------------------------------------------------
    @staticmethod
    def can(action: str) -> bool:
        return SESSION.can(f"{PERM}.{action}")

    # ---- القراءة -------------------------------------------------------------------
    def items(self, today: dt.date | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [classify(r, today) for r in self.repository.items()]

    def count(self, today: dt.date | None = None) -> int:
        """الرقم الأحمر على الجرس."""
        return bell_count(self.items(today))

    def load(self, f: BellFilter | None = None, today: dt.date | None = None) -> dict[str, Any]:
        """كلّ ما تحتاجه اللوحة: الصفوف بعد البحث، وعدد كلّ حالة، والرقم الأحمر، وعدد «ما عُلِّم تمّ»."""
        f = f or BellFilter()
        f.check()
        items = self.items(today)
        rows, counts = select_rows(items, f)
        return {"rows": rows, "counts": counts, "bell": bell_count(items),
                "by_source": {code: bell_count(items, code) for code, _name, _active in SOURCES},
                "dismissed": sum(1 for r in items if r["dismissed"]), "filter": f,
                "loaded_at": dt.datetime.now()}

    # ---- «✓ تمّ» و«إرجاع» -------------------------------------------------------------
    def _item(self, tx: Any, item_id: int, source: str = SOURCE_PROPERTY) -> dict[str, Any]:
        row = self.repository.item(int(item_id), ex=tx, source=source)
        if row is None:
            raise BusinessError(LEASE_ITEM_MISSING if source == SOURCE_LEASE else ITEM_MISSING)
        return row

    def _mark_manual(self, item_id: int, done: bool) -> None:
        """«✓ تمّ» / «إرجاع» للتذكير اليدوي (11-4): في سجلّ التذكير نفسه، فيظهر في شاشة التذكيرات أيضًا."""
        from app.services.realty_reminder_service import mark_done

        if self.repository.item(int(item_id), source=SOURCE_MANUAL) is None:
            raise BusinessError(MANUAL_ITEM_MISSING)
        mark_done(self.db, RealtyReminderRepository(self.db), self.audit, int(item_id), done)

    def dismiss(self, item_id: int, source: str = SOURCE_PROPERTY) -> None:
        """«✓ تمّ»: يخرج الإشعار (أو الشيك، ``source='lease'``، أو التذكير ``'manual'``) من الجرس."""
        PermissionService.require(f"{PERM}.edit")
        if source == SOURCE_MANUAL:
            self._mark_manual(item_id, True)
            return
        with self.db.atomic() as tx:
            row = self._item(tx, item_id, source)
            done = self.repository.dismiss(row["property_id"], row["description"], row["due_date"],
                                           SESSION.user_id, ex=tx, source=source)
            if done:
                self.audit.record(tx, action="create", entity=ENTITY, entity_id=row["property_id"],
                                  entity_label=ENTITY_LABEL, record_label=self._label(row),
                                  after={"description": row["description"], "due_date": row["due_date"]},
                                  extra={"تمّ": "خرج الإشعار من الجرس"})

    def restore(self, item_id: int, source: str = SOURCE_PROPERTY) -> None:
        PermissionService.require(f"{PERM}.edit")
        if source == SOURCE_MANUAL:
            self._mark_manual(item_id, False)
            return
        with self.db.atomic() as tx:
            row = self._item(tx, item_id, source)
            done = self.repository.restore(row["property_id"], row["description"], row["due_date"], ex=tx,
                                           source=source)
            if done:
                self.audit.record(tx, action="delete", entity=ENTITY, entity_id=row["property_id"],
                                  entity_label=ENTITY_LABEL, record_label=self._label(row),
                                  before={"description": row["description"], "due_date": row["due_date"]},
                                  extra={"إرجاع": "عاد الإشعار إلى الجرس"})

    @staticmethod
    def _label(row: dict[str, Any]) -> str:
        return f"{row.get('property_code') or ''} — {row.get('description') or ''}"

    # ---- الإرسال -------------------------------------------------------------------
    def _settings(self) -> dict[str, Any]:
        return dict(self.settings.get() or {})

    def whatsapp_number(self) -> str:
        """الرقم كاملًا (كود الدولة + الرقم) من «إعدادات العقارات»."""
        PermissionService.require(f"{PERM}.export")
        number = full_whatsapp(self._settings())
        if not number:
            raise BusinessError(WHATSAPP_NOT_READY)
        return number

    def email_target(self) -> tuple[str, str]:
        PermissionService.require(f"{PERM}.export")
        record = self._settings()
        sender, receiver = record.get("email_sender"), record.get("email_receiver")
        if not (sender and receiver and has_password(sender)):
            raise BusinessError(EMAIL_NOT_READY)
        return sender, receiver

    def send_email(self, pdf_path: Path, rows: list[dict[str, Any]], timeout: float = 40.0,
                   today: dt.date | None = None) -> str:
        """يرسل ملف الـPDF مرفقًا إلى المرسَل إليه — يُعيد الإيميل المرسَل إليه، ويُطلق ``BusinessError`` إن فشل."""
        PermissionService.require(f"{PERM}.export")
        if not rows:
            raise BusinessError(NOTHING_TO_SEND)
        today = today or dt.date.today()
        sender, receiver = self.email_target()
        host, port, _provider = smtp_server(sender)
        c = status_counts(rows)
        attention = c[STATUS_LATE] + c[STATUS_TODAY] + c[STATUS_ALERT]
        message = EmailMessage()
        message["Subject"] = f"إشعارات العقارات — {today:%d/%m/%Y} ({attention} تحتاج انتباهك)"
        message["From"] = sender
        message["To"] = receiver
        message.set_content("مرفق ملف إشعارات العقارات (PDF) من برنامج A-H CODE.\n\n" + summary_text(rows, today)
                            + "\n", charset="utf-8")
        message.add_attachment(Path(pdf_path).read_bytes(), maintype="application", subtype="pdf",
                               filename=Path(pdf_path).name)
        try:
            smtp = self.smtp_factory(host, port, timeout)
            try:
                smtp.ehlo()
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
                smtp.login(sender, saved_password(sender))
                smtp.send_message(message)
            finally:
                try:
                    smtp.quit()
                except Exception:  # noqa: BLE001
                    pass
        except Exception as exc:  # noqa: BLE001
            raise BusinessError(_smtp_error_text(exc)) from exc
        return receiver


__all__ = [
    "ATTENTION", "BellFilter", "DAYS_CHOICES", "EMAIL_NOT_READY", "NOTHING_TO_SEND", "PERM", "RANGE_INVALID",
    "REFRESH_MINUTES", "RealtyBellService", "SOON_DAYS", "SOURCES", "SOURCE_LEASE", "SOURCE_MANUAL", "SOURCE_NAMES",
    "SOURCE_PROPERTY", "STATUS_NAMES", "WHATSAPP_NOT_READY",
    "base_rows", "bell_count", "bell_status", "classify", "left_text", "pdf_file_name", "pdf_folder", "select_rows",
    "status_counts",
    "summary_text",
]
