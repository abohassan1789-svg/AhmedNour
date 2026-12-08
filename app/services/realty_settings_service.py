"""خدمة «إعدادات العقارات» — المرحلة 11، الخطوة 11-1 (الصورة المعتمدة ``design_review/realty_settings/mockup.png``).

* سجلّ واحد (``realty.settings``): **كود الدولة** (تلقائيًّا 974 قطر — قرار المستخدم 2026-12-08) و**رقم الواتساب
  المرسَل إليه** بدون كود الدولة، و**المرسِل** و**المرسَل إليه** (يجوز أن يكونا الإيميل نفسه).
* **كلمة مرور التطبيقات** (16 حرفًا من حساب جوجل) **لا تُحفظ في القاعدة ولا في ملف نصّي صريح ولا في سجلّ
  التعديلات أبدًا**: تُحفظ مشفّرة بـ Windows DPAPI في ملف على الجهاز (``realty_mail.json`` في
  ``%ProgramData%\\AHN_Contracting``) ومعها الإيميل المرسِل الذي تخصّه — فإن تغيّر المرسِل لزم كتابتها من جديد.
* «📧 إرسال إيميل تجريبي»: من المرسِل إلى المرسَل إليه عبر SMTP (Gmail ``smtp.gmail.com:587`` بـ STARTTLS)،
  وتُحفظ نتيجته (الوقت، نجح/فشل، الخطأ) في السجلّ لكارتَي «حالة الإعدادات».
* الصلاحيات ``realty.realty_settings.view/edit/save``، وكلّ تعديل في سجلّ التعديلات، وحماية التعديل المتزامن.
* للاختبارات: ``AHN_REALTY_MAIL_PATH`` (ملف كلمة المرور)، و``smtp_factory`` (بدل الاتصال الحقيقي).
"""

from __future__ import annotations

import json
import os
import re
import smtplib
import socket
import ssl
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable

from app.config import crypto
from app.config.paths import machine_data_dir
from app.database.db import Database, get_db
from app.repositories.realty_settings_repository import ENTITY, RealtySettingsRepository
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService

ENTITY_LABEL = "إعدادات العقارات"
PERM = "realty.realty_settings"
DEFAULT_COUNTRY_CODE = "974"
COUNTRY_NAMES = {"974": "قطر", "966": "السعودية", "971": "الإمارات", "965": "الكويت", "973": "البحرين",
                 "968": "عُمان", "20": "مصر", "962": "الأردن", "961": "لبنان", "963": "سوريا", "964": "العراق",
                 "249": "السودان", "212": "المغرب", "216": "تونس", "213": "الجزائر", "218": "ليبيا",
                 "967": "اليمن", "970": "فلسطين", "90": "تركيا", "91": "الهند", "92": "باكستان",
                 "880": "بنغلاديش", "977": "نيبال", "94": "سريلانكا", "63": "الفلبين", "44": "بريطانيا",
                 "1": "أمريكا/كندا"}

ENV_SECRET_PATH = "AHN_REALTY_MAIL_PATH"
SECRET_FILE_NAME = "realty_mail.json"

COUNTRY_REQUIRED = "كود الدولة مطلوب."
COUNTRY_INVALID = "كود الدولة أرقام فقط (من رقم إلى أربعة أرقام)، مثل 974."
NUMBER_REQUIRED = "رقم الواتساب المرسَل إليه مطلوب."
NUMBER_INVALID = "رقم الواتساب أرقام فقط بدون كود الدولة (من 4 إلى 15 رقمًا)."
SENDER_REQUIRED = "الإيميل المرسِل مطلوب."
RECEIVER_REQUIRED = "الإيميل المرسَل إليه مطلوب."
EMAIL_INVALID = "«{title}» ليس إيميلًا صحيحًا: {value}"
PASSWORD_REQUIRED = ("كلمة مرور التطبيقات مطلوبة على هذا الجهاز: اكتب الـ16 حرفًا التي أخذتها من حساب جوجل "
                     "(«كلمات مرور التطبيقات»).")
PASSWORD_INVALID = "كلمة مرور التطبيقات 16 حرفًا إنجليزيًّا (تُكتب بالمسافات أو بدونها)."
NOT_CONFIGURED_EMAIL = "أكمل إعدادات الإيميل أوّلًا (المرسِل والمرسَل إليه وكلمة مرور التطبيقات) ثم احفظ."
SMTP_UNKNOWN = ("الإيميل المرسِل «{domain}» غير مدعوم للإرسال الآن — المدعوم: Gmail (ومعه Outlook/Hotmail "
                "وYahoo).")

# مزوّدو الإرسال المعروفون: (الخادم، المنفذ) بـ STARTTLS.
SMTP_SERVERS: dict[str, tuple[str, int, str]] = {
    "gmail.com": ("smtp.gmail.com", 587, "Gmail"),
    "googlemail.com": ("smtp.gmail.com", 587, "Gmail"),
    "outlook.com": ("smtp-mail.outlook.com", 587, "Outlook"),
    "hotmail.com": ("smtp-mail.outlook.com", 587, "Outlook"),
    "live.com": ("smtp-mail.outlook.com", 587, "Outlook"),
    "msn.com": ("smtp-mail.outlook.com", 587, "Outlook"),
    "yahoo.com": ("smtp.mail.yahoo.com", 587, "Yahoo"),
}

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_PASSWORD_RE = re.compile(r"^[A-Za-z0-9]{16}$")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

SmtpFactory = Callable[[str, int, float], Any]


# ---- كلمة مرور التطبيقات: مشفّرة على الجهاز ----------------------------------------
def secret_path() -> Path:
    return Path(os.getenv(ENV_SECRET_PATH) or (machine_data_dir() / SECRET_FILE_NAME))


def _read_secret() -> dict[str, Any]:
    path = secret_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def saved_password(sender: str | None) -> str:
    """كلمة مرور التطبيقات المحفوظة على هذا الجهاز للمرسِل نفسه (وإلا ``""``)."""
    data = _read_secret()
    if not sender or str(data.get("sender", "")).lower() != sender.strip().lower():
        return ""
    try:
        return crypto.decrypt(data.get("app_password"))
    except Exception:  # noqa: BLE001 — ملف من جهاز آخر أو تالف: كأنها غير محفوظة
        return ""


def has_password(sender: str | None) -> bool:
    return bool(saved_password(sender))


def store_password(sender: str, password: str) -> None:
    """تُحفظ مشفّرة (DPAPI على مستوى الجهاز) — لا نصّ صريح أبدًا."""
    path = secret_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"sender": sender.strip().lower(), "app_password": crypto.encrypt(password)}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


# ---- تجهيز القيم ------------------------------------------------------------------
def digits_only(value: Any) -> str:
    """الأرقام فقط (والأرقام العربية تُحوَّل)، وتُحذف المسافات والشرطات والأقواس."""
    text = str(value or "").translate(_ARABIC_DIGITS)
    return re.sub(r"[\s\-().]", "", text)


def clean_country_code(value: Any) -> str:
    code = digits_only(value).lstrip("+")
    if code.startswith("00"):
        code = code[2:]
    if not code:
        raise BusinessError(COUNTRY_REQUIRED)
    if not re.fullmatch(r"[0-9]{1,4}", code):
        raise BusinessError(COUNTRY_INVALID)
    return code


def clean_number(value: Any) -> str:
    number = digits_only(value)
    if not number:
        raise BusinessError(NUMBER_REQUIRED)
    if not re.fullmatch(r"[0-9]{4,15}", number):
        raise BusinessError(NUMBER_INVALID)
    return number


def clean_email(value: Any, title: str, required_text: str) -> str:
    email = str(value or "").strip()
    if not email:
        raise BusinessError(required_text)
    if not _EMAIL_RE.fullmatch(email):
        raise BusinessError(EMAIL_INVALID.format(title=title, value=email))
    return email


def clean_password(value: Any) -> str:
    password = re.sub(r"\s", "", str(value or ""))
    if not _PASSWORD_RE.fullmatch(password):
        raise BusinessError(PASSWORD_INVALID)
    return password


def country_name(code: Any) -> str:
    return COUNTRY_NAMES.get(str(code or ""), "")


def smtp_server(sender: str) -> tuple[str, int, str]:
    domain = sender.rsplit("@", 1)[-1].lower()
    if domain not in SMTP_SERVERS:
        raise BusinessError(SMTP_UNKNOWN.format(domain=domain))
    return SMTP_SERVERS[domain]


def provider_name(sender: str | None) -> str:
    domain = (sender or "").rsplit("@", 1)[-1].lower()
    return SMTP_SERVERS.get(domain, ("", 0, ""))[2]


def full_whatsapp(record: dict[str, Any] | None) -> str:
    """الرقم كاملًا للإرسال: كود الدولة + الرقم (أرقام فقط)."""
    record = record or {}
    if not record.get("whatsapp_number"):
        return ""
    return f"{record.get('whatsapp_country_code') or DEFAULT_COUNTRY_CODE}{record['whatsapp_number']}"


def _snapshot(row: dict[str, Any] | None) -> dict[str, Any] | None:
    keep = ("id", "whatsapp_country_code", "whatsapp_number", "email_sender", "email_receiver", "row_version")
    return None if row is None else {k: row.get(k) for k in keep}


def _smtp_error_text(exc: BaseException) -> str:
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return ("رفض الإيميل الدخول: تأكّد أنّ الإيميل المرسِل صحيح وأنّ «كلمة مرور التطبيقات» هي الـ16 حرفًا "
                "من حساب جوجل (لا كلمة السرّ العادية)، وأنّ التحقّق بخطوتين مفعّل.")
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "رفض الخادم الإيميل المرسَل إليه — تأكّد من كتابته."
    if isinstance(exc, smtplib.SMTPException):          # (SMTPException من نوع OSError، فتُفحص قبله)
        return f"تعذّر الإرسال: {exc}"
    if isinstance(exc, (socket.gaierror, socket.timeout, TimeoutError, ConnectionError, OSError)):
        return "تعذّر الاتصال بخادم الإيميل — تأكّد من الاتصال بالإنترنت ثم أعد المحاولة."
    return f"تعذّر الإرسال: {exc}"


class RealtySettingsService:
    def __init__(self, db: Database | None = None, repository: RealtySettingsRepository | None = None,
                 audit: AuditService | None = None, smtp_factory: SmtpFactory | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or RealtySettingsRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)
        self.smtp_factory: SmtpFactory = smtp_factory or (lambda host, port, timeout: smtplib.SMTP(
            host, port, timeout=timeout))

    # ---- القراءة -------------------------------------------------------------
    def get(self) -> dict[str, Any] | None:
        """السجلّ الوحيد مع آخر تعديل عليه، ومعه: هل كلمة المرور محفوظة على هذا الجهاز؟"""
        PermissionService.require(f"{PERM}.view")
        row = self.repository.get()
        if row is None:
            return None
        out = dict(row)
        out["password_saved"] = has_password(row.get("email_sender"))
        out["country_name"] = country_name(row.get("whatsapp_country_code"))
        out["whatsapp_full"] = full_whatsapp(row)
        out["provider"] = provider_name(row.get("email_sender"))
        return out

    @staticmethod
    def whatsapp_ready(record: dict[str, Any] | None) -> bool:
        return bool(record and record.get("whatsapp_number"))

    @staticmethod
    def email_ready(record: dict[str, Any] | None) -> bool:
        return bool(record and record.get("email_sender") and record.get("email_receiver")
                    and record.get("password_saved"))

    # ---- الحفظ ----------------------------------------------------------------
    @staticmethod
    def clean(data: dict[str, Any]) -> dict[str, Any]:
        sender = clean_email(data.get("email_sender"), "المرسِل", SENDER_REQUIRED)
        receiver = sender if data.get("same_receiver") else clean_email(
            data.get("email_receiver"), "المرسَل إليه", RECEIVER_REQUIRED)
        return {"whatsapp_country_code": clean_country_code(data.get("whatsapp_country_code")),
                "whatsapp_number": clean_number(data.get("whatsapp_number")),
                "email_sender": sender, "email_receiver": receiver}

    def check(self, data: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
        """التحقّق كلّه قبل الحفظ: الحقول، وكلمة المرور (مطلوبة إن لم تكن محفوظة على الجهاز للمرسِل نفسه)."""
        clean = self.clean(data)
        typed = str(data.get("app_password") or "").strip()
        if typed:
            return clean, clean_password(typed)
        if not has_password(clean["email_sender"]):
            raise BusinessError(PASSWORD_REQUIRED)
        return clean, None

    def save(self, data: dict[str, Any], expected_version: int | None = None) -> int:
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean, password = self.check(data)
        with self.db.atomic() as tx:
            current = self.repository.get(ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=1)
            if current is None:
                raise BusinessError("سجلّ إعدادات العقارات غير موجود.")
            changed = self.repository.update(clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=1)
            after = self.repository.get(ex=tx)
            extra = {"app_password": "تغيّرت كلمة مرور التطبيقات على هذا الجهاز"} if password else None
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=1, entity_label=ENTITY_LABEL,
                              record_label=ENTITY_LABEL, before=_snapshot(current), after=_snapshot(after),
                              extra=extra)
        if password:                     # بعد نجاح الحفظ في القاعدة: على الجهاز مشفّرة
            store_password(clean["email_sender"], password)
        return 1

    # ---- إيميل تجريبي --------------------------------------------------------
    def send_test_email(self, timeout: float = 25.0) -> None:
        """يرسل إيميلًا تجريبيًّا من المرسِل إلى المرسَل إليه، ويحفظ النتيجة؛ ويُطلق ``BusinessError`` إن فشل."""
        PermissionService.require(f"{PERM}.view")
        record = self.get()
        if not self.email_ready(record):
            raise BusinessError(NOT_CONFIGURED_EMAIL)
        sender, receiver = record["email_sender"], record["email_receiver"]
        host, port, provider = smtp_server(sender)
        message = EmailMessage()
        message["Subject"] = "A-H CODE — إيميل تجريبي من إعدادات العقارات"
        message["From"] = sender
        message["To"] = receiver
        message.set_content(
            "هذا إيميل تجريبي من برنامج A-H CODE — قسم العقارات.\n\n"
            "وصولُه يعني أنّ إعدادات الإيميل صحيحة، وأنّ إشعارات العقارات (ملف PDF) ستصل إلى هذا الإيميل.\n",
            charset="utf-8")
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
            text = _smtp_error_text(exc)
            self.repository.record_email_test(False, text)
            raise BusinessError(text) from exc
        self.repository.record_email_test(True, None)


__all__ = [
    "COUNTRY_INVALID", "COUNTRY_REQUIRED", "DEFAULT_COUNTRY_CODE", "EMAIL_INVALID", "NOT_CONFIGURED_EMAIL",
    "NUMBER_INVALID", "NUMBER_REQUIRED", "PASSWORD_INVALID", "PASSWORD_REQUIRED", "RECEIVER_REQUIRED",
    "SENDER_REQUIRED", "RealtySettingsService", "country_name", "full_whatsapp", "has_password",
    "saved_password", "secret_path", "smtp_server", "store_password",
]
