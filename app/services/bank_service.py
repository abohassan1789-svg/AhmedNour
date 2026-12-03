"""شاشة «البنك»: إضافة حركات البنك وتعديلها وحذفها، وكشف حساب البنك، وأثر الحركة في الحسابات.

* **الحقول كما في الجدول** (لا حقول جديدة): التاريخ (مطلوب؛ اليوم افتراضيًّا كـ ``Date()``) · نوع الحركة
  (``is_expense``: مصروف أو إيداع؛ **افتراضيًّا مصروف كخانة الأكسس في الشاشة**) · رقم الشيك (نصّ حرّ حتى 100)
  · المبلغ (أكبر من صفر — تطوير) · المشروع · العميل · المقاول · المورد · العامل · عامل الشركة · البيان (150).
* **العميل = عميل المشروع** (كـ ``z4_AfterUpdate`` في الأكسس: ``DLookup(Cuspr)``)، ويُكتب **عند تغيّر المشروع
  فقط** (أو في الحركة الجديدة) كما في الأكسس، ويُقرأ من القاعدة داخل معاملة الحفظ.
* **الإيداع لا جهة له غير العميل:** المقاول والمورد والعامل وعامل الشركة تُكتب 0 في الإيداع (لا يدخل الإيداع
  حساب أيٍّ منهم في الأكسس). والحقل الذي كان ``NULL`` في البيانات المنقولة ولم يتغيّر يبقى ``NULL``.
* **تنبيهات بتأكيد (لا منع):** مصروف بلا جهة (لا يدخل حساب أحد)، أو بأكثر من جهة (يدخل حسابين)، أو إيداع بلا
  مشروع (لا يدخل حساب أيّ عميل) — ``warnings``.
* **كشف حساب البنك** = ``UUHissapBank`` حرفيًّا (``bank_repository``)، و**أثر الحركة** = ما تكتبه استعلامات
  الأكسس للحركة في كلّ حساب (``impact``).
* كلّ تعديل في سجلّ التعديلات، وكلّ عملية بصلاحيتها ``bank.bank.*``، وحماية التعديل المتزامن، وقفل المراجع
  للمشاركة أثناء الحفظ.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.database.db import Database, get_db
from app.repositories.bank_repository import PARTY_COLUMNS, BankRepository
from app.services.attachment_service import delete_record_attachments
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.project_service import parse_number
from app.services.supplier_service import money

ENTITY = "biz.bank_transactions"
ENTITY_LABEL = "حركة بنك"
PERM = "bank.bank"
CHEQUE_MAX = 100
DESCRIPTION_MAX = 150
DATE_REQUIRED = "التاريخ مطلوب."
TYPE_REQUIRED = "اختر نوع الحركة (إيداع أو مصروف)."
AMOUNT_TITLE = "المبلغ"
AMOUNT_REQUIRED = "المبلغ مطلوب."
AMOUNT_POSITIVE = "المبلغ يجب أن يكون أكبر من صفر."
NOT_FOUND = "حركة البنك غير موجودة."

# المراجع: المفتاح في البيانات ← (الجدول، الاسم في الرسائل).
REFERENCES = {"project_id": ("biz.projects", "المشروع"), "contractor_id": ("biz.contractors", "المقاول"),
              "supplier_id": ("biz.suppliers", "المورد"), "worker_id": ("biz.workers", "العامل"),
              "company_employee_id": ("biz.company_employees", "عامل الشركة")}
PARTY_TITLES = {"contractor_id": "المقاول", "supplier_id": "المورد", "worker_id": "العامل",
                "company_employee_id": "عامل الشركة"}

WARN_NO_PARTY = "المصروف بلا جهة (مقاول أو مورد أو عامل أو عامل شركة)، فلن يدخل حساب أيّ جهة."
WARN_MANY_PARTIES = "المصروف على أكثر من جهة ({names})، فسيدخل حساب كلٍّ منها بالمبلغ كاملًا."
WARN_NO_PROJECT = "الإيداع بلا مشروع، فلن يدخل حساب أيّ عميل ولا أيّ مشروع."

# أنواع سطور كشف البنك (UUHissapBank) بترتيبها في «ملخّص الحساب».
SOURCE_TITLES = {"OPEN": "رصيد أول المدة", "DEP": "إيداعات البنك", "EXP": "مصروفات البنك",
                 "PUR": "فاتورة مشتريات نقدى", "WRK": "حساب عمال نقدى", "CON": "حساب مقاولين نقدى"}
PARTY_KIND_TITLES = {"cus": "عميل", "con": "مقاول", "sup": "مورد", "wrk": "عامل", "emp": "عامل شركة"}


def _as_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    return value if isinstance(value, dt.date) else None


def _ref(value: Any) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        return 0
    return max(number, 0)


def impact(record: dict[str, Any]) -> list[str]:
    """أثر الحركة في الحسابات — بالبيان الذي تكتبه استعلامات الأكسس لها في كلّ حساب.

    ``record`` فيه نوع الحركة والجهات وأسماؤها (``project_name``، ``customer_name``، ``contractor_name``…)."""
    description = (record.get("description") or "").strip()
    cheque = (record.get("cheque_no") or "").strip()
    out: list[str] = []
    if record.get("is_expense"):
        out.append(f"كشف حساب البنك «مصروفات عن {description}» (مسحوبات)")
        if _ref(record.get("contractor_id")):
            out.append(f"حساب المقاول «{record.get('contractor_name') or ''}» «مدفوعات شيك رقم : {cheque}»")
        if _ref(record.get("supplier_id")):
            out.append(f"حساب المورد «{record.get('supplier_name') or ''}» "
                       f"«مدفوعات موردين - {description}»")
        if _ref(record.get("worker_id")):
            out.append(f"حساب العامل «{record.get('worker_name') or ''}» «دفعات عمال : {description}»")
        if _ref(record.get("company_employee_id")):
            out.append(f"مصروفات المشروع «{record.get('project_name') or 'بدون مشروع'}» "
                       f"في التقرير التفصيلي «مصروفات{description}»")
    else:
        out.append(f"كشف حساب البنك «ايداع عن : {description}» (إيداعات)")
        if _ref(record.get("customer_id")):
            out.append(f"حساب العميل «{record.get('customer_name') or ''}» «مدفوعات مشاريع عن {description}»")
        if _ref(record.get("project_id")):
            out.append(f"التقرير التفصيلي للمشروع «{record.get('project_name') or ''}» "
                       f"«مدفوعات عملاء عن {description}»")
    return out


class BankService:
    def __init__(self, db: Database | None = None, repository: BankRepository | None = None,
                 audit: AuditService | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or BankRepository(self.db)
        self.audit = audit or AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    # ---- القراءة -------------------------------------------------------------
    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        out = dict(row)
        out["amount"] = money(row.get("amount"))
        out["kind"] = "مصروف" if row.get("is_expense") else "إيداع"
        parties = [row.get(k) for k in ("customer_name", "contractor_name", "supplier_name", "worker_name",
                                        "employee_name") if row.get(k)]
        out["party_name"] = "، ".join(parties)
        return out

    def list_transactions(self) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [self._public(r) for r in self.repository.list_transactions()]

    def get_transaction(self, transaction_id: int) -> dict[str, Any] | None:
        PermissionService.require(f"{PERM}.view")
        return self._public(self.repository.get_transaction(int(transaction_id)))

    def lookup(self, kind: str) -> list[dict[str, Any]]:
        """قائمة واحدة عند الطلب (نافذة البحث أو قائمة عامل الشركة): ``prj`` (مع العميل) و``con`` و``sup``
        و``wrk`` و``emp`` و``cus`` — فلا تُحمَّل القوائم عند فتح الشاشة."""
        PermissionService.require(f"{PERM}.view")
        return self.repository.lookup(kind)

    # ---- حساب البنك -------------------------------------------------------------
    def account_summary(self) -> dict[str, Any]:
        """بطاقات «حساب البنك» (UUHissapBank): الإيداعات ومصروفات البنك والمدفوع نقدًا مع الفواتير والرصيد."""
        PermissionService.require(f"{PERM}.view")
        return self.summarize(self.repository.account())

    @staticmethod
    def summarize(row: dict[str, Any]) -> dict[str, Any]:
        """صفّ ``BankRepository.account`` ← البطاقات (تستعملها شاشة رصيد أوّل المدّة أيضًا)."""
        out = {k: (money(v) if isinstance(v, float) else int(v or 0)) for k, v in row.items()}
        for key in ("opening", "deposits", "expenses", "cash_purchases", "cash_workers", "cash_contractors",
                    "depit", "credit"):
            out[key] = money(row[key])
        out["cash"] = money(out["cash_purchases"] + out["cash_workers"] + out["cash_contractors"])
        out["cash_count"] = (out["cash_purchases_count"] + out["cash_workers_count"]
                             + out["cash_contractors_count"])
        out["balance"] = money(out["depit"] - out["credit"])
        return out

    @staticmethod
    def _statement_row(row: dict[str, Any]) -> dict[str, Any]:
        src = row["src"]
        out = dict(row)
        out["id"] = row["ref_id"] if src in ("DEP", "EXP") else f"{src}:{row['ref_id']}"
        out["number"] = row["ref_id"]
        out["kind"] = {"DEP": "إيداع", "EXP": "مصروف", "OPEN": "رصيد أول المدة"}.get(src, "نقدي مع فاتورة")
        out["depit"], out["credit"] = money(row["depit"]), money(row["credit"])
        out["balance"] = money(row["balance"])
        parties = [f"{t}: {row[k]}" for k, t in (("customer_name", "عميل"), ("contractor_name", "مقاول"),
                                                  ("supplier_name", "مورد"), ("worker_name", "عامل"))
                   if row.get(k) and (k != "customer_name" or src == "DEP")]
        out["party_name"] = "، ".join(parties)
        return out

    def statement(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """كشف حساب البنك كاملًا بالتاريخ ورصيد تراكمي، بتصفية HissapPank (التاريخ والجهات)."""
        PermissionService.require(f"{PERM}.view")
        return [self._statement_row(r) for r in self.repository.statement(filters)]

    def statement_page(self, limit: int) -> list[dict[str, Any]]:
        """تبويب «كشف البنك»: آخر الحركات أوّلًا (والرصيد التراكمي على الكشف كلّه)."""
        PermissionService.require(f"{PERM}.view")
        return [self._statement_row(r) for r in self.repository.statement(None, limit)]

    def by_party(self, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        out = []
        for row in self.repository.by_party(limit):
            kind = row["party_kind"]
            out.append({**row, "party_type": PARTY_KIND_TITLES.get(kind, "بدون جهة"),
                        "party_name": row["party_name"] or ("—" if kind is None else f"رقم {row['party_id']}"),
                        "depit": money(row["depit"]), "credit": money(row["credit"]),
                        "net": money(row["depit"] - row["credit"])})
        return out

    def by_project(self, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [{**r, "depit": money(r["depit"]), "credit": money(r["credit"]),
                 "net": money(r["depit"] - r["credit"])} for r in self.repository.by_project(limit)]

    def by_month(self, limit: int | None = None) -> list[dict[str, Any]]:
        PermissionService.require(f"{PERM}.view")
        return [{**r, "month_text": r["month"].strftime("%m/%Y") if r["month"] else "بدون تاريخ",
                 "depit": money(r["depit"]), "credit": money(r["credit"]),
                 "net": money(r["depit"] - r["credit"]), "balance": money(r["balance"])}
                for r in self.repository.by_month(limit)]

    def breakdown(self) -> list[dict[str, Any]]:
        """«ملخّص الحساب»: كلّ نوع حركة في الكشف (ولو لم تكن له حركات)."""
        PermissionService.require(f"{PERM}.view")
        rows = {r["src"]: r for r in self.repository.breakdown()}
        out = []
        for src, title in SOURCE_TITLES.items():
            r = rows.get(src) or {}
            out.append({"id": src, "title": title, "count": int(r.get("count") or 0),
                        "depit": money(r.get("depit")), "credit": money(r.get("credit")),
                        "last_date": r.get("last_date")})
        return out

    def overview(self) -> list[dict[str, Any]]:
        """كلّ الحركات (لتصدير Excel)."""
        return self.list_transactions()

    # ---- تجهيز البيانات ----------------------------------------------------
    @staticmethod
    def _clean(data: dict[str, Any]) -> dict[str, Any]:
        transaction_date = _as_date(data.get("transaction_date"))
        if transaction_date is None:
            raise BusinessError(DATE_REQUIRED)
        if data.get("is_expense") is None:
            raise BusinessError(TYPE_REQUIRED)
        is_expense = bool(data.get("is_expense"))
        amount = parse_number(data.get("amount"), AMOUNT_TITLE)
        if amount is None:
            raise BusinessError(AMOUNT_REQUIRED)
        if amount <= 0:
            raise BusinessError(AMOUNT_POSITIVE)
        cheque = (data.get("cheque_no") or "").strip()
        if len(cheque) > CHEQUE_MAX:
            raise BusinessError(f"رقم الشيك أطول من المسموح ({CHEQUE_MAX} حرفًا).")
        description = (data.get("description") or "").strip()
        if len(description) > DESCRIPTION_MAX:
            raise BusinessError(f"بيان الحركة أطول من المسموح ({DESCRIPTION_MAX} حرفًا).")
        clean = {"transaction_date": transaction_date, "is_expense": is_expense, "amount": float(amount),
                 "cheque_no": cheque or None, "description": description or None,
                 "project_id": _ref(data.get("project_id"))}
        for key in PARTY_COLUMNS:                      # الإيداع لا جهة له غير العميل
            clean[key] = _ref(data.get(key)) if is_expense else 0
        return clean

    @staticmethod
    def warnings(data: dict[str, Any]) -> list[str]:
        """تنبيهات قبل الحفظ (يُسأل المستخدم عنها، ولا تمنع الحفظ)."""
        if data.get("is_expense") is None:
            return []
        if data.get("is_expense"):
            chosen = [PARTY_TITLES[k] for k in PARTY_COLUMNS if _ref(data.get(k))]
            if not chosen:
                return [WARN_NO_PARTY]
            if len(chosen) > 1:
                return [WARN_MANY_PARTIES.format(names=" و".join(chosen))]
            return []
        return [] if _ref(data.get("project_id")) else [WARN_NO_PROJECT]

    def _prepare(self, tx, clean: dict[str, Any], current: dict[str, Any] | None) -> dict[str, Any]:  # noqa: ANN001
        """يقفل المراجع المختارة للمشاركة ويتحقّق من وجودها، ويكتب العميل من المشروع عند تغيّره."""
        out = dict(clean)
        project_customer = 0
        for key, (table, title) in REFERENCES.items():
            if out[key] and (current is None or _ref(current.get(key)) != out[key]
                             or key == "project_id"):
                row = self.repository.lock_reference(table, out[key], tx)
                if row is None:
                    raise BusinessError(f"{title} المختار غير موجود (ربما حُذف من جهاز آخر).")
                if key == "project_id":
                    project_customer = _ref(row.get("customer_id"))
        project_changed = current is None or _ref(current.get("project_id")) != out["project_id"]
        if project_changed:
            out["customer_id"] = project_customer
        # الحقل الذي كان NULL في البيانات المنقولة ولم يتغيّر (ما زال «لا شيء») يبقى NULL.
        if current is not None:
            for key in (*PARTY_COLUMNS, "project_id", "customer_id"):
                if key in out and out[key] == 0 and current.get(key) is None:
                    out[key] = None
        return out

    @staticmethod
    def _label(row: dict[str, Any] | None) -> str:
        row = row or {}
        kind = "مصروف" if row.get("is_expense") else "إيداع"
        date = row.get("transaction_date")
        date_text = date.strftime("%d/%m/%Y") if hasattr(date, "strftime") else ""
        return f"{kind} {money(row.get('amount')):,.2f} — {date_text}"

    # ---- إضافة / تعديل / حذف ---------------------------------------------------
    def create_transaction(self, data: dict[str, Any]) -> int:
        PermissionService.require(f"{PERM}.create")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        with self.db.atomic() as tx:
            clean = self._prepare(tx, clean, None)
            transaction_id = self.repository.create(clean, ex=tx)
            after = self.repository.get_transaction(transaction_id, ex=tx)
            self.audit.record(tx, action="create", entity=ENTITY, entity_id=transaction_id,
                              entity_label=ENTITY_LABEL, record_label=self._label(after), after=after)
        return transaction_id

    def update_transaction(self, transaction_id: int, data: dict[str, Any],
                           expected_version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        clean = self._clean(data)
        transaction_id = int(transaction_id)
        with self.db.atomic() as tx:
            current = self.repository.get_transaction(transaction_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=transaction_id)
            if current is None:
                raise BusinessError(NOT_FOUND)
            clean = self._prepare(tx, clean, current)
            changed = self.repository.update(transaction_id, clean, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, changed, expected_version, entity=ENTITY, entity_id=transaction_id)
            after = self.repository.get_transaction(transaction_id, ex=tx)
            self.audit.record(tx, action="update", entity=ENTITY, entity_id=transaction_id,
                              entity_label=ENTITY_LABEL, record_label=self._label(after), before=current,
                              after=after)

    def delete_transaction(self, transaction_id: int, expected_version: int | None = None) -> None:
        """لا شيء في القاعدة يشير إلى حركة البنك، فتُحذف بعد التأكيد (كما في الأكسس)."""
        PermissionService.require(f"{PERM}.delete")
        transaction_id = int(transaction_id)
        with self.db.atomic() as tx:
            current = self.repository.get_transaction(transaction_id, ex=tx, for_update=True)
            self.guard.check(tx, current, expected_version, entity=ENTITY, entity_id=transaction_id)
            if current is None:
                raise BusinessError(NOT_FOUND)
            deleted = self.repository.delete(transaction_id, ex=tx, expected_version=expected_version)
            self.guard.ensure(tx, deleted, expected_version, entity=ENTITY, entity_id=transaction_id)
            delete_record_attachments(tx, ENTITY, transaction_id)   # المرفقات تُحذف مع السجلّ (المرحلة 8-ب)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=transaction_id,
                              entity_label=ENTITY_LABEL, record_label=self._label(current), before=current)


__all__ = ["BankService", "impact", "AMOUNT_POSITIVE", "AMOUNT_REQUIRED", "DATE_REQUIRED", "SOURCE_TITLES",
           "WARN_MANY_PARTIES", "WARN_NO_PARTY", "WARN_NO_PROJECT"]
