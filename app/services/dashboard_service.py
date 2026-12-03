"""خدمة لوحة المؤشرات («داشبورد 1» و«داشبورد 2») — قراءة فقط.

* **الفترة:** الكلّ · هذه السنة · هذا الشهر · فترة محدّدة (من/إلى)؛ والأعداد لا تتأثّر بها، و«رصيد البنك» هو
  الرصيد حتى نهاية الفترة (كرصيد آخر سطر في كشف البنك).
* **المشروع** (اختياري، طلب المستخدم 2026-12-02): كلّ المبالغ والرسوم ونوافذ التفاصيل لمشروع واحد، بمشروع كلّ سطر
  كما في الكشوف (انظر ``dashboard_repository``)؛ والأعداد وسندات الصرف لا تتأثّر به (السندات لا مشروع لها).
* **فتح اللوحة** = :meth:`DashboardService.overview` (أربعة استعلامات تجميعية)؛ و**نافذة التفاصيل** =
  :meth:`DashboardService.details` لبطاقة واحدة عند فتحها فقط.
* المعادلات كلّها في ``dashboard_repository`` (مطابقة للأكسس)، وصافي الربح بمعادلة شاشة «أرباح المشاريع»
  ``FMO3amil`` (القرار 2026-12-02).
"""

from __future__ import annotations

import calendar
import datetime as dt
from typing import Any

from app.database.db import Database, get_db
from app.repositories.dashboard_repository import (
    ALL_TIME,
    DEPOSIT_SOURCES,
    WITHDRAWAL_SOURCES,
    DashboardRepository,
    Period,
)
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService
from app.services.supplier_service import money

MODULE = "dash"
TARGETS = ("dashboard_1", "dashboard_2")

PERIOD_ALL, PERIOD_YEAR, PERIOD_MONTH, PERIOD_CUSTOM = "all", "year", "month", "custom"
PERIOD_TITLES = {PERIOD_ALL: "الكلّ", PERIOD_YEAR: "هذه السنة", PERIOD_MONTH: "هذا الشهر",
                 PERIOD_CUSTOM: "فترة محدّدة"}
PERIOD_ORDER_ERROR = "تاريخ «من» بعد تاريخ «إلى»."
MONTHS_SHOWN = 12          # أعمدة «الإيداعات والمسحوبات»: آخر 12 شهرًا في الفترة

MONTH_NAMES = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر",
               "نوفمبر", "ديسمبر")

# أنواع الجهات في توزيع المسحوبات (``party_kind`` في ``UUHissapBank``).
OUTFLOW_TITLES = {"con": "مقاولون", "wrk": "عمّال", "sup": "موردون", "emp": "عامل الشركة", "cus": "عملاء",
                  "other": "بلا جهة"}

# بطاقات المبالغ ومفاتيحها في الملخّص: (المبلغ، العدد).
CARD_FIELDS = {"cus_paid": ("cus_paid", "cus_paid_count"), "con_paid": ("con_paid", "con_paid_count"),
               "wrk_paid": ("wrk_paid", "wrk_paid_count"), "sup_paid": ("sup_paid", "sup_paid_count"),
               "withdrawals": ("withdrawals", "withdrawals_count"), "deposits": ("deposits", "deposits_count"),
               "vouchers": ("vouchers", "vouchers_count")}
COUNT_CARDS = ("customers", "projects", "contractors", "suppliers", "workers")


def month_title(key: str) -> str:
    """``2026-03`` ← «مارس 2026»."""
    year, month = key.split("-")
    return f"{MONTH_NAMES[int(month) - 1]} {year}"


def resolve_period(choice: str, date_from: dt.date | None = None, date_to: dt.date | None = None,
                   today: dt.date | None = None) -> Period:
    """الفترة المختارة ← (من، إلى)؛ و«فترة محدّدة» تقبل أحد الطرفين فارغًا."""
    today = today or dt.date.today()
    if choice == PERIOD_ALL:
        return ALL_TIME
    if choice == PERIOD_YEAR:
        return dt.date(today.year, 1, 1), dt.date(today.year, 12, 31)
    if choice == PERIOD_MONTH:
        last = calendar.monthrange(today.year, today.month)[1]
        return dt.date(today.year, today.month, 1), dt.date(today.year, today.month, last)
    if choice == PERIOD_CUSTOM:
        if date_from is not None and date_to is not None and date_from > date_to:
            raise BusinessError(PERIOD_ORDER_ERROR)
        return date_from, date_to
    raise ValueError(choice)


def period_text(period: Period) -> str:
    d1, d2 = period
    if d1 is None and d2 is None:
        return "الكلّ"
    fmt = lambda d: d.strftime("%d/%m/%Y") if d else "…"  # noqa: E731
    return f"من {fmt(d1)} إلى {fmt(d2)}"


class DashboardService:
    def __init__(self, target: str = "dashboard_1", db: Database | None = None,
                 repository: DashboardRepository | None = None) -> None:
        if target not in TARGETS:
            raise ValueError(target)
        self.target = target
        self.db = db or get_db()
        self.repository = repository or DashboardRepository(self.db)

    def code(self, action: str) -> str:
        return f"{MODULE}.{self.target}.{action}"

    # ---- اللوحة كلّها ---------------------------------------------------------------------------
    def overview(self, period: Period = ALL_TIME, project_id: int | None = None) -> dict[str, Any]:
        """كلّ ما تعرضه اللوحة: البطاقات والأعداد، وأرباح المشاريع، والأشهر، وتوزيع المسحوبات."""
        PermissionService.require(self.code("view"))
        repo = self.repository
        summary = {k: (money(v) if isinstance(v, float) else v)
                   for k, v in repo.summary(period, project_id).items()}
        profit = [self._profit_row(r) for r in repo.profit(period, project_id)]
        months = [{**r, **{k: money(r[k]) for k in ("deposits", "withdrawals", "cus", "con", "wrk", "sup")},
                   "title": month_title(r["month"])} for r in repo.monthly(period, project_id)]
        outflow = [{"kind": r["kind"], "title": OUTFLOW_TITLES.get(r["kind"], r["kind"]),
                    "amount": money(r["amount"]), "count": r["count"]}
                   for r in repo.outflow_by_kind(period, project_id)]
        active = [r for r in profit if r["lines_count"] > 0]
        totals = {k: money(sum(r[k] for r in profit)) for k in ("r1", "s1", "s2", "s3", "s4", "safi")}
        return {
            "period": period,
            "project_id": project_id,
            "summary": summary,
            "profit": profit,
            "profit_totals": {
                **totals,
                "winners": sum(1 for r in active if r["safi"] > 0),
                "losers": sum(1 for r in active if r["safi"] < 0),
                "even": sum(1 for r in active if r["safi"] == 0),
                "idle": len(profit) - len(active),
                "active": len(active),
            },
            "months": months[-MONTHS_SHOWN:],
            "all_months": months,
            "outflow": outflow,
        }

    @staticmethod
    def _profit_row(row: dict[str, Any]) -> dict[str, Any]:
        out = dict(row)
        for key in ("r1", "s1", "s2", "s3", "s4", "safi"):
            out[key] = money(row[key])
        out["project_title"] = f"{row['project_no']} - {row['project_name']}" if row.get("project_no") else \
            (row.get("project_name") or "")
        return out

    # ---- نافذة التفاصيل --------------------------------------------------------------------------
    def lookup(self, kind: str = "prj") -> list[dict[str, Any]]:
        """قائمة نافذة البحث المنبثقة لخانة المشروع (تُحمَّل عند فتحها فقط)."""
        PermissionService.require(self.code("view"))
        if kind != "prj":
            raise ValueError(kind)
        return self.repository.lookup_projects()

    def details(self, card: str, period: Period = ALL_TIME, key: Any = None,
                project_id: int | None = None) -> list[dict[str, Any]]:
        """سطور بطاقة واحدة (عند فتح نافذتها)، ومجموع عمود المبلغ فيها = رقم البطاقة.

        ``card``: cus_paid · con_paid · wrk_paid · sup_paid · withdrawals · deposits · bank_balance · vouchers ·
        project (``key`` = رقم المشروع) · month (``key`` = ``YYYY-MM``) · outflow (``key`` = نوع الجهة) ·
        customers · projects · contractors · suppliers · workers · buy · contracts · labor · extra. و``project_id`` يصفّي المبالغ بالمشروع
        (لا الأعداد ولا السندات)."""
        PermissionService.require(self.code("view"))
        repo, prj = self.repository, project_id
        if card == "cus_paid":
            rows = repo.customer_payments(period, prj)
        elif card in ("con_paid", "wrk_paid", "sup_paid"):
            rows = repo.party_payments(card[:3], period, prj)
        elif card == "withdrawals":
            rows = repo.bank_lines(WITHDRAWAL_SOURCES, period, project_id=prj)
        elif card == "deposits":
            rows = repo.bank_lines(DEPOSIT_SOURCES, period, project_id=prj)
        elif card == "bank_balance":
            rows = repo.bank_lines(DEPOSIT_SOURCES + WITHDRAWAL_SOURCES, period, up_to_only=True, project_id=prj)
        elif card == "month":
            rows = repo.bank_lines(("DEP",) + WITHDRAWAL_SOURCES, period, month=str(key), project_id=prj)
        elif card == "outflow":
            rows = repo.bank_lines(WITHDRAWAL_SOURCES, period, party_kind=str(key), project_id=prj)
        elif card == "vouchers":
            rows = repo.vouchers(period)
        elif card in ("buy", "contracts", "labor", "extra"):
            rows = repo.documents(card, period, prj)
        elif card == "project":
            rows = repo.project_lines(int(key), period)
        elif card == "customers":
            rows = repo.list_customers()
        elif card == "projects":
            rows = repo.list_projects()
        elif card in ("contractors", "suppliers", "workers"):
            rows = repo.list_parties({"contractors": "con", "suppliers": "sup", "workers": "wrk"}[card])
        else:
            raise ValueError(card)
        for row in rows:
            for k in ("amount", "debit", "credit"):
                if k in row:
                    row[k] = money(row[k])
        return rows


__all__ = ["COUNT_CARDS", "CARD_FIELDS", "DashboardService", "MONTH_NAMES", "OUTFLOW_TITLES", "PERIOD_ALL",
           "PERIOD_CUSTOM", "PERIOD_MONTH", "PERIOD_TITLES", "PERIOD_YEAR", "month_title", "period_text",
           "resolve_period"]
