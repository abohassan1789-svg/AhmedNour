"""أوامر SQL لشاشة «أرباح المشاريع» (المرحلة 10-أ) — **قراءة فقط**، ولا حقول جديدة.

المعادلة هي معادلة شاشة الأكسس ``FMO3amil`` نفسها (مأخوذة من ``dashboard_repository`` فلا تتكرّر ولا تختلف أرقام
الشاشة عن لوحة المؤشرات): ``صافي الربح = r1 − s1 − s2 − s3 − s4``:

* ``r1`` مدفوعات العملاء = ``Income`` (حركات البنك غير المصروفة للمشروع)،
* ``s1`` المشتريات = ``moshtriat`` (بنود فواتير الشراء للمشروع)،
* ``s2`` المصروفات = ``Exp2`` (حركات البنك التي فيها «عامل الشركة» للمشروع)،
* ``s3`` حساب المقاولين = ``eng`` (بنود عقود المقاولين للمشروع)،
* ``s4`` حساب العمّال = ``HissapIn3am`` (بنود حساب العمّال للمشروع)،

كلّها بتاريخ الحركة (أو رأس الفاتورة) داخل الفترة، **ودون «نسبة التكلفة الإضافية»** كالشاشة في الأكسس (تُعرض للعلم فقط).
**تطوير:** الأكسس يعرض مشروعًا واحدًا؛ هنا كلّ المشاريع في جدول واحد (أو مشروع محدَّد)، وتفاصيل المشروع عند اختياره.
"""

from __future__ import annotations

from typing import Any

from app.database.db import Database, Executor, get_db
from app.repositories.dashboard_repository import ALL_TIME, DashboardRepository, Period


class ProjectProfitsRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()
        self._dash = DashboardRepository(self.db)

    def _x(self, ex: Executor | None) -> Executor:
        return ex or self.db

    def profits(self, period: Period = ALL_TIME, project_id: int | None = None,
                ex: Executor | None = None) -> list[dict[str, Any]]:
        """ربح كلّ مشروع (أو المشروع المحدَّد) — استعلام واحد، مرتَّبًا من الأعلى ربحًا."""
        return self._dash.profit(period, project_id, ex)

    def lines(self, project_id: int, period: Period = ALL_TIME, ex: Executor | None = None) -> list[dict[str, Any]]:
        """سطور مشروع واحد: الإيراد (له) والتكاليف (عليه) لكلّ حركة/فاتورة — عند اختيار المشروع فقط."""
        return self._dash.project_lines(project_id, period, ex)

    def extra_cost_rate(self, project_id: int, ex: Executor | None = None) -> float:
        """«نسبة التكلفة الإضافية» للمشروع (كسر عشري: 0.1 = 10%) — للعرض فقط."""
        value = self._x(ex).fetch_value("SELECT extra_cost_rate FROM biz.projects WHERE id = %s", (project_id,))
        return float(value or 0)

    def lookup(self, ex: Executor | None = None) -> list[dict[str, Any]]:
        """قائمة المشاريع لنافذة البحث المنبثقة (عند فتحها فقط)."""
        return self._dash.lookup_projects(ex)


__all__ = ["ProjectProfitsRepository"]
