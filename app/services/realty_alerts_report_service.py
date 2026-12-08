"""خدمة «تقرير الإشعارات» (قسم العقارات — المرحلة 11، الخطوة 11-7) — قراءة فقط، بقالب التقارير المعتمد
(«مثل السابق» — قرار المستخدم 2026-12-08).

* المصادر الثلاثة معًا **كالجرس** (الاستعلام نفسه ``RealtyBellRepository.items``): إشعارات «تكويد العقارات» ·
  شيكات العقود غير المحصَّلة (المحصَّل ليس إشعارًا) · «التذكيرات والإشعارات». والحالة و«المتبقي» على تاريخ التنبيه
  بـ :func:`app.services.realty_bell_service.classify` نفسها؛ وما عُلِّم «✓ تمّ» حالته «تمّ».
* الفلاتر (بنود المستخدم): المصدر · العقار · من/إلى بتاريخ التنبيه · الحالة · ما تمّ (يظهر / لا يظهر).
* الكروت: الإشعارات (ومنها لكلّ مصدر) · متأخرة · مستحقّ اليوم ونبّه الآن (في الجرس) · قريبًا · تمّت.
* الصلاحيات: ``realty.realty_alerts_report.view/preview/print/export``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from app.database.db import Database, get_db
from app.repositories.realty_bell_repository import (
    GENERAL_NAME,
    SOURCE_LEASE,
    SOURCE_MANUAL,
    SOURCE_PROPERTY,
    RealtyBellRepository,
)
from app.services.dashboard_service import PERIOD_ORDER_ERROR
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.realty_bell_service import SOURCE_NAMES, STATUS_NAMES, classify
from app.services.realty_leases_report_service import count_text
from app.services.realty_property_service import (
    STATUS_ALERT,
    STATUS_LATE,
    STATUS_LATER,
    STATUS_SOON,
    STATUS_TODAY,
)
from app.services.supplier_service import money

MODULE = "realty"
TARGET = "realty_alerts_report"
STATE_DONE = "done"
SOURCE_ORDER = (SOURCE_PROPERTY, SOURCE_LEASE, SOURCE_MANUAL)
SOURCE_ICONS = {SOURCE_PROPERTY: "🏘", SOURCE_LEASE: "📝", SOURCE_MANUAL: "📌"}
SOURCE_SHORT = {SOURCE_PROPERTY: "العقارات", SOURCE_LEASE: "الإيجارات", SOURCE_MANUAL: "التذكيرات"}
STATE_ORDER = (STATUS_LATE, STATUS_TODAY, STATUS_ALERT, STATUS_SOON, STATUS_LATER, STATE_DONE)
STATE_NAMES = {**STATUS_NAMES, STATE_DONE: "تمّت"}
STATUS_FILTERS = (STATUS_LATE, STATUS_TODAY, STATUS_ALERT, STATUS_SOON, STATUS_LATER)
IN_BELL = (STATUS_LATE, STATUS_TODAY, STATUS_ALERT)                  # ما يدخل في رقم الجرس (دون «تمّ»)
GENERAL_ID = 0                                                        # مجموعة «تذكير عامّ (بلا عقار)»
GROUPS = {"property": "العقار", "source": "المصدر", "status": "الحالة", "month": "الشهر"}
PIES = {"status": "الحالة", "source": "المصدر", "property": "العقار"}
PIE_SLICES = 6
OTHERS = "أخرى"
PIE_STATE_TITLES = {STATUS_LATE: "متأخر", STATUS_TODAY: "مستحقّ اليوم", STATUS_ALERT: "نبّه الآن",
                    STATUS_SOON: "قريبًا", STATUS_LATER: "لم يحِن", STATE_DONE: "تمّت"}


def alerts_text(n: int) -> str:
    return count_text(n, "إشعار", "إشعاران", "إشعارات", "إشعارًا")


@dataclass(frozen=True)
class ReportFilters:
    source: str | None = None                # None = الكلّ · property · lease · manual
    property_id: int | None = None
    alert_from: dt.date | None = None        # بتاريخ التنبيه (كالجرس)
    alert_to: dt.date | None = None
    status: str | None = None                # None = الكلّ · late · today · alert · soon · later
    show_done: bool = True                   # ما عُلِّم «تمّ»: يظهر (افتراضيًّا) / لا يظهر

    def validate(self) -> None:
        if self.alert_from is not None and self.alert_to is not None and self.alert_from > self.alert_to:
            raise BusinessError(PERIOD_ORDER_ERROR)
        if self.source is not None and self.source not in SOURCE_ORDER:
            raise BusinessError(f"مصدر غير معروف: {self.source}")
        if self.status is not None and self.status not in STATUS_FILTERS:
            raise BusinessError(f"حالة غير معروفة: {self.status}")


def _day(value: Any) -> dt.date | None:
    return value.date() if isinstance(value, dt.datetime) else value


def _code_order(code: str | None) -> tuple:
    """ترتيب كود العقار: «RE-رقم» بالرقم أوّلًا ثمّ غيرها."""
    code = (code or "").strip()
    head, _sep, tail = code.rpartition("-")
    if head.upper() == "RE" and tail.isdigit():
        return (0, int(tail), "")
    return (1, 0, code.upper())


def prepare(row: dict[str, Any], today: dt.date) -> dict[str, Any]:
    """سطر الإشعار بما يعرضه التقرير: الحالة و«المتبقي» كالجرس، و«تمّ» حالة مستقلّة، والعقار، والمصدر."""
    out = classify(row, today)
    source = out["source"]
    out["source_name"] = SOURCE_SHORT[source]
    done = out["dismissed"]
    out["state"] = STATE_DONE if done else out["status"]
    out["state_text"] = "✓ تمّ" if done else out["status_name"]
    out["left"] = "—" if done else out["left_text"]
    when = _day(out.get("dismissed_at"))
    who = out.get("dismissed_by_name") or out.get("dismissed_by_user") or ""
    out["done_text"] = " · ".join(x for x in (f"{when:%d/%m/%Y}" if when else "", who) if x) if done else ""
    general = source == SOURCE_MANUAL and not out.get("property_id")
    out["property_code"] = out.get("property_code") or ""
    out["property_name"] = GENERAL_NAME if general else (out.get("property_name") or "")
    out["description_text"] = (f"{out['description']} ({out['reminder_code']})" if source == SOURCE_MANUAL
                               and out.get("reminder_code") else out["description"])
    out["amount"] = money(out["amount"]) if out.get("amount") is not None else None
    out["month"] = out["alert_date"].strftime("%Y-%m") if out.get("alert_date") else ""
    return out


def matches(row: dict[str, Any], f: ReportFilters) -> bool:
    if f.source is not None and row["source"] != f.source:
        return False
    if f.property_id is not None and row.get("property_id") != f.property_id:
        return False
    alert = row.get("alert_date")
    if f.alert_from is not None and (alert is None or alert < f.alert_from):
        return False
    if f.alert_to is not None and (alert is None or alert > f.alert_to):
        return False
    if not f.show_done and row["state"] == STATE_DONE:
        return False
    return f.status is None or row["state"] == f.status


def sort_key(row: dict[str, Any]) -> tuple:
    """بتاريخ التنبيه ثمّ الاستحقاق ثمّ الكود."""
    return (row.get("alert_date") or dt.date.max, row.get("due_date") or dt.date.max,
            _code_order(row.get("property_code")), SOURCE_ORDER.index(row["source"]), row.get("id") or 0)


def group_key(key: str, row: dict[str, Any]) -> tuple[Any, str, tuple]:
    """(معرّف المجموعة، اسمها، ترتيبها)."""
    if key == "property":
        if not row.get("property_id"):
            return GENERAL_ID, f"{GENERAL_NAME} (بلا عقار)", (2, 0, "")
        kind = f" ({row['property_type']})" if row.get("property_type") else ""
        return (row["property_id"], f"{row['property_code']} — {row['property_name']}{kind}",
                _code_order(row["property_code"]))
    if key == "source":
        s = row["source"]
        return s, f"{SOURCE_ICONS[s]} {SOURCE_NAMES[s]}", (SOURCE_ORDER.index(s),)
    if key == "status":
        s = row["state"]
        return s, STATE_NAMES[s], (STATE_ORDER.index(s),)
    if key == "month":
        day = row.get("alert_date")
        return row["month"], (f"{day:%m/%Y}" if day else "—"), (row["month"] or "9999",)
    raise ValueError(key)


def group_rows(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    """المجموعات بترتيبها، ولكلّ مجموعة سطورها وعددها وما في الجرس منها ومجموع مبالغ شيكاتها."""
    groups: dict[Any, dict[str, Any]] = {}
    for row in rows:
        gid, name, order = group_key(key, row)
        g = groups.get(gid)
        if g is None:
            g = groups[gid] = {"id": gid, "name": name, "order": order, "rows": [], "count": 0, "in_bell": 0,
                               "amount": 0.0}
        g["rows"].append(row)
        g["count"] += 1
        g["in_bell"] += row["state"] in IN_BELL
        g["amount"] += row["amount"] or 0
    out = sorted(groups.values(), key=lambda g: g["order"])
    for g in out:
        g["amount"] = money(g["amount"])
    return out


def pie_slices(rows: list[dict[str, Any]], key: str, limit: int = PIE_SLICES) -> list[dict[str, Any]]:
    """شرائح الرسم الدائري **بالعدد**: الحالة أو المصدر (بترتيب ثابت) أو العقار (أكبر ``limit`` والباقي «أخرى»)."""
    groups = group_rows(rows, key)
    if key == "status":
        return [{"kind": g["id"], "title": PIE_STATE_TITLES[g["id"]], "amount": g["count"]} for g in groups]
    if key == "source":
        return [{"kind": g["id"], "title": SOURCE_NAMES[g["id"]], "amount": g["count"]} for g in groups]
    ordered = sorted(groups, key=lambda g: (-g["count"], g["order"]))
    top = [{"kind": str(i), "title": g["name"], "amount": g["count"]} for i, g in enumerate(ordered[:limit])]
    rest = sum(g["count"] for g in ordered[limit:])
    if rest:
        top.append({"kind": "other", "title": OTHERS, "amount": rest})
    return top


def cards(rows: list[dict[str, Any]]) -> dict[str, Any]:
    states = {s: 0 for s in STATE_ORDER}
    sources = {s: 0 for s in SOURCE_ORDER}
    for r in rows:
        states[r["state"]] += 1
        sources[r["source"]] += 1
    return {"count": len(rows), "by_source": sources, "states": states,
            "late": states[STATUS_LATE], "now": states[STATUS_TODAY] + states[STATUS_ALERT],
            "soon": states[STATUS_SOON], "later": states[STATUS_LATER], "done": states[STATE_DONE],
            "in_bell": sum(states[s] for s in IN_BELL),
            "amount": money(sum(r["amount"] or 0 for r in rows))}


class RealtyAlertsReportService:
    def __init__(self, db: Database | None = None, repository: RealtyBellRepository | None = None) -> None:
        self.db = db or get_db()
        self.repository = repository or RealtyBellRepository(self.db)

    @staticmethod
    def code(action: str) -> str:
        return f"{MODULE}.{TARGET}.{action}"

    def lookup(self, kind: str) -> list[dict[str, Any]]:
        """نافذة «اختيار العقار» المنبثقة — تُحمَّل عند فتحها فقط."""
        PermissionService.require(self.code("view"))
        from app.repositories.realty_leases_report_repository import RealtyLeasesReportRepository

        return RealtyLeasesReportRepository(self.db).lookup(kind)

    def run(self, filters: ReportFilters | None = None, today: dt.date | None = None) -> dict[str, Any]:
        """التقرير كلّه باستعلام واحد (استعلام الجرس نفسه)، ثمّ التصفية والترتيب والكروت."""
        PermissionService.require(self.code("view"))
        filters = filters or ReportFilters()
        filters.validate()
        today = today or dt.date.today()
        rows = [prepare(r, today) for r in self.repository.items()]
        rows = sorted((r for r in rows if matches(r, filters)), key=sort_key)
        return {"filters": filters, "today": today, "rows": rows, "cards": cards(rows)}


__all__ = ["GROUPS", "IN_BELL", "PIES", "RealtyAlertsReportService", "ReportFilters", "SOURCE_ORDER", "STATE_DONE",
           "STATE_NAMES", "STATUS_FILTERS", "alerts_text", "cards", "group_rows", "pie_slices", "prepare"]
