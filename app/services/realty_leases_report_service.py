"""خدمة «تقرير الإيجارات» (قسم العقارات — المرحلة 11، الخطوة 11-7) — قراءة فقط، بقالب التقارير المعتمد
(«مثل السابق» — قرار المستخدم 2026-12-08).

* :meth:`RealtyLeasesReportService.run` = **استعلام واحد** بالفلاتر، ومنه كلّ ما تعرضه الشاشة: سطر لكلّ شيك، والكروت
  الخمسة (إجمالي الشيكات · المحصَّل · غير المحصَّل · المرتجع · المتأخر)، والتجميع، والرسم الدائري، و«عرض: العقود».
* **المتأخر** = شيك لم يُحصَّل وفات تاريخه (جزء من «غير المحصَّل»)؛ و«تاريخ التنبيه» = تاريخ الشيك − أيّام التنبيه
  (كالجرس). والمبالغ **للعرض فقط** ولا تدخل في أيّ حساب في البرنامج.
* الصلاحيات: ``realty.realty_leases_report.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from app.database.db import Database, get_db
from app.repositories.realty_leases_report_repository import (
    COLLECTED,
    LATE,
    METHOD_CODES,
    PENDING,
    RETURNED,
    STATUS_FILTERS,
    RealtyLeasesReportRepository,
)
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.realty_lease_service import CHEQUE_STATUSES, METHODS
from app.services.realty_property_service import days_text
from app.services.supplier_service import money

MODULE = "realty"
TARGET = "realty_leases_report"
OTHERS = "أخرى"
PIE_SLICES = 6
STATUS_NAMES = {**CHEQUE_STATUSES, LATE: "متأخر"}
# ترتيب الحالات وألوانها (الكروت والرسم الدائري)
STATUS_ORDER = (PENDING, COLLECTED, LATE, RETURNED)
PIE_STATUS_TITLES = {PENDING: "لم يُحصَّل (لم يتأخّر)", COLLECTED: "محصَّل", LATE: "متأخر", RETURNED: "مرتجع"}

# مفاتيح التجميع: العنوان (ولكلّ مفتاح دالة اسم ومعرّف في :func:`group_key`)
GROUPS = {"lease": "العقد", "property": "العقار", "tenant": "المستأجر", "month": "الشهر"}
PIES = {"status": "الحالة", "property": "العقار", "bank": "البنك"}


@dataclass(frozen=True)
class ReportFilters:
    property_id: int | None = None
    tenant_text: str | None = None           # جزء من اسم المستأجر (يحتوي)
    date_from: dt.date | None = None          # بتاريخ الشيك
    date_to: dt.date | None = None
    bank_name: str | None = None
    method: str | None = None                 # None = الكلّ
    status: str | None = None                 # None = الكلّ · pending · collected · returned · late
    customer_text: str | None = None  # جزء من اسم العميل المرتبط بالعقار
    customer_id: int | None = None   # عند الاختيار من العدسة
    tenant_exact: bool = False

    def validate(self) -> None:
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)
        if self.method is not None and self.method not in METHOD_CODES:
            raise BusinessError(f"طريقة تحصيل غير معروفة: {self.method}")
        if self.status is not None and self.status not in STATUS_FILTERS:
            raise BusinessError(f"حالة شيك غير معروفة: {self.status}")


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


def _d(value: Any) -> str:
    value = _day(value)
    return f"{value:%d/%m/%Y}" if value else ""


def count_text(n: int, one: str = "شيك", two: str = "شيكان", few: str = "شيكات", many: str = "شيكًا") -> str:
    """العدد بتمييزه العربي: «شيك واحد» · «شيكان» · «3 شيكات» · «24 شيكًا»."""
    n = int(n or 0)
    if n == 1:
        return f"{one} واحد"
    if n == 2:
        return two
    return f"{n:,} {few if 3 <= n <= 10 else many}"


def method_name(code: str | None) -> str:
    return METHODS.get(code or "", (code or "", 0))[0]


def cheque_state(row: dict[str, Any], today: dt.date) -> str:
    """حالة الشيك للتقرير: حالته المحفوظة، و«متأخر» = لم يُحصَّل وفات تاريخه."""
    if row["status"] == PENDING and row["cheque_date"] is not None and row["cheque_date"] < today:
        return LATE
    return row["status"]


def prepare(row: dict[str, Any], today: dt.date) -> dict[str, Any]:
    """يكمّل سطر الشيك بما تعرضه الشاشة: تاريخ التنبيه، والحالة ونصّها، والعقار كاملًا، والطريقة، والشهر."""
    row["cheque_date"] = _day(row["cheque_date"])
    row["start_date"], row["end_date"] = _day(row["start_date"]), _day(row["end_date"])
    row["amount"] = money(row["amount"])
    days = int(row.get("alert_days") or 0)
    row["alert_date"] = row["cheque_date"] - dt.timedelta(days=days) if row["cheque_date"] else None
    state = cheque_state(row, today)
    row["state"] = state
    row["state_name"] = STATUS_NAMES[state]
    late_days = (today - row["cheque_date"]).days if state == LATE else 0
    row["state_text"] = f"متأخر {days_text(late_days)}" if state == LATE else STATUS_NAMES[state]
    row["property_title"] = f"{row['property_code']} {row['property_name']}"
    row["method_name"] = method_name(row.get("collection_method"))
    row["month"] = row["cheque_date"].strftime("%Y-%m") if row["cheque_date"] else ""
    return row


def group_key(key: str, row: dict[str, Any]) -> tuple[Any, str]:
    """(معرّف المجموعة، اسمها) للسطر."""
    if key == "lease":
        return row["lease_id"], (f"{row['lease_code']} — {row['property_name']} ({row['property_code']}) · "
                                 f"{row['tenant_name']} · {row['method_name']} · "
                                 f"{_d(row['start_date'])} إلى {_d(row['end_date'])}")
    if key == "property":
        return row["property_id"], f"{row['property_code']} — {row['property_name']}"
    if key == "tenant":
        name = (row["tenant_name"] or "").strip()
        return name.upper(), name or "—"
    if key == "month":
        day = row["cheque_date"]
        return row["month"], (f"{day:%m/%Y}" if day else "—")
    raise ValueError(key)


def _empty_totals() -> dict[str, Any]:
    return {"count": 0, "total": 0.0, COLLECTED: 0.0, PENDING: 0.0, RETURNED: 0.0, LATE: 0.0}


def _add(totals: dict[str, Any], row: dict[str, Any]) -> None:
    amount = row["amount"]
    totals["count"] += 1
    totals["total"] += amount
    if row["state"] == LATE:
        totals[LATE] += amount
        totals[PENDING] += amount                     # المتأخر جزء من «غير المحصَّل»
    else:
        totals[row["state"]] += amount


def _round(totals: dict[str, Any]) -> dict[str, Any]:
    return {k: (money(v) if isinstance(v, float) else v) for k, v in totals.items()}


def group_rows(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """المجموعات بترتيب التقرير (العقد والعقار بترتيب الكود، والشهر بالتاريخ، والمستأجر بالاسم)، ولكلّ مجموعة
    سطورها وعدد شيكاتها وإجماليها ومحصَّلها وغير محصَّلها ومرتجعها ومتأخرها."""
    groups: dict[Any, dict[str, Any]] = {}
    for row in rows:
        gid, name = group_key(key, row)
        g = groups.get(gid)
        if g is None:
            g = groups[gid] = {"id": gid, "name": name, "rows": [], "leases": set(), **_empty_totals()}
        g["rows"].append(row)
        g["leases"].add(row["lease_id"])
        _add(g, row)
    out = [{**_round(g), "leases": len(g["leases"])} for g in groups.values()]
    if key == "month":
        out.sort(key=lambda g: g["id"])
    elif key == "tenant":
        out.sort(key=lambda g: g["name"])
    return out


def lease_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """«عرض: العقود»: سطر لكلّ عقد بإجماليات شيكاته الظاهرة في التقرير (بالفلاتر نفسها)."""
    out = []
    for g in group_rows(rows, "lease"):
        first = g["rows"][0]
        out.append({"id": g["id"], "lease_id": g["id"], "lease_code": first["lease_code"],
                    "property_id": first["property_id"], "property_code": first["property_code"],
                    "property_name": first["property_name"], "property_title": first["property_title"],
                    "customer_name": first["customer_name"],
                    "tenant_name": first["tenant_name"], "start_date": first["start_date"],
                    "end_date": first["end_date"], "method_name": first["method_name"], "cheques": g["count"],
                    "amount": g["total"], "collected": g[COLLECTED], "pending": g[PENDING],
                    "returned": g[RETURNED], "late": g[LATE]})
    return out


def pie_slices(rows: list[dict[str, Any]], key: str, limit: int = PIE_SLICES) -> list[dict[str, Any]]:
    """شرائح الرسم الدائري بالمبلغ: الحالة (الأربع بترتيب ثابت) أو العقار أو البنك (أكبر ``limit`` والباقي «أخرى»)."""
    if key == "status":
        sums = {s: 0.0 for s in STATUS_ORDER}
        for r in rows:
            sums[r["state"]] += r["amount"]
        return [{"kind": s, "title": PIE_STATUS_TITLES[s], "amount": money(v)} for s, v in sums.items() if v > 0]
    sums2: dict[Any, list] = {}
    for r in rows:
        if key == "property":
            gid, name = r["property_id"], r["property_title"]
        elif key == "bank":
            name = (r["bank_name"] or "").strip() or "—"
            gid = name.upper()
        else:
            raise ValueError(key)
        entry = sums2.setdefault(gid, [name, 0.0])
        entry[1] += r["amount"]
    ordered = sorted(sums2.values(), key=lambda e: (-e[1], e[0]))
    top = [{"kind": str(i), "title": n, "amount": money(a)} for i, (n, a) in enumerate(ordered[:limit]) if a > 0]
    rest = money(sum(a for _n, a in ordered[limit:]))
    if rest > 0:
        top.append({"kind": "other", "title": OTHERS, "amount": rest})
    return top


def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = _empty_totals()
    counts = {s: 0 for s in STATUS_ORDER}
    leases = set()
    for r in rows:
        _add(totals, r)
        counts[r["state"]] += 1
        leases.add(r["lease_id"])
    out = _round(totals)
    out.update({"leases": len(leases), "collected_count": counts[COLLECTED], "returned_count": counts[RETURNED],
                "late_count": counts[LATE], "pending_count": counts[PENDING] + counts[LATE]})
    return out


class RealtyLeasesReportService:
    def __init__(self, db: Database | None = None, repository: RealtyLeasesReportRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or RealtyLeasesReportRepository(self.db)

    @staticmethod
    def code(action: str) -> str:
        return f"{MODULE}.{TARGET}.{action}"

    def lookup(self, kind: str) -> list[dict[str, Any]]:
        """نوافذ اختيار العقار والعميل والمستأجر."""
        PermissionService.require(self.code("view"))
        return self.repository.lookup(kind)

    def banks(self) -> list[str]:
        PermissionService.require(self.code("view"))
        return self.repository.banks()

    def run(self, filters: ReportFilters | None = None, today: dt.date | None = None) -> dict[str, Any]:
        """التقرير كلّه باستعلام واحد: السطور والكروت."""
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        today = today or dt.date.today()
        customer = (filters.customer_text or "").strip() or None
        tenant = (filters.tenant_text or "").strip() or None
        bank = (filters.bank_name or "").strip() or None
        rows = self.repository.cheques(property_id=filters.property_id, tenant_text=tenant,
                                       customer_id=filters.customer_id, tenant_exact=filters.tenant_exact,
                                       customer_text=customer, date_from=filters.date_from, date_to=filters.date_to,
                                       bank_name=bank, method=filters.method, status=filters.status, today=today)
        rows = [prepare(r, today) for r in rows]
        return {"filters": filters, "today": today, "rows": rows, "cards": cards(rows)}


__all__ = ["GROUPS", "PIES", "PIE_SLICES", "RealtyLeasesReportService", "ReportFilters", "STATUS_NAMES", "cards", "count_text",
           "group_rows", "lease_rows", "method_name", "pie_slices", "prepare"]
