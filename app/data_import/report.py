"""تقرير النقل (HTML بالعربية من اليمين إلى اليسار): الملخّص، والأعداد، والإجماليات، وفروق السجلّات، والسجلّات الشاذّة."""

from __future__ import annotations

import html
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.data_import.anomalies import CODES

if TYPE_CHECKING:
    from app.data_import.importer import ImportResult

KIND_AR = {"trial": "تجريبي", "final": "نهائي"}


def _e(v: Any) -> str:
    return html.escape("" if v is None else str(v))


def _n(v: Any) -> str:
    if v is None:
        return "فارغ"
    if isinstance(v, bool):
        return "نعم" if v else "لا"
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        return f"{v:,.4f}".rstrip("0").rstrip(".")
    return _e(v)


def _ok(flag: bool) -> str:
    return '<td class="ok">✓ مطابق</td>' if flag else '<td class="bad">✗ غير مطابق</td>'


_CSS = """
body{font-family:'Segoe UI',Tahoma,Arial,sans-serif;font-weight:700;direction:rtl;margin:24px;color:#1f2937}
h1{font-size:22px;margin:0 0 4px} h2{font-size:17px;margin:28px 0 8px;border-bottom:2px solid #1d4ed8;padding-bottom:4px}
table{border-collapse:collapse;width:100%;font-size:13px} th,td{border:1px solid #cbd5e1;padding:5px 8px;text-align:right}
th{background:#e2e8f0} td.num{direction:ltr;text-align:left;font-family:Consolas,monospace}
td.ok{color:#15803d} td.bad{color:#b91c1c} .banner{padding:12px 16px;border-radius:6px;margin:12px 0;font-size:16px}
.good{background:#dcfce7;color:#14532d} .fail{background:#fee2e2;color:#7f1d1d} .muted{color:#64748b;font-size:12px}
"""


def render(result: "ImportResult") -> str:
    rec = result.reconciliation
    copy = result.copy
    out: list[str] = []
    w = out.append
    w(f'<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>تقرير نقل بيانات الأكسس</title>'
      f"<style>{_CSS}</style></head><body>")
    w(f"<h1>تقرير نقل بيانات الأكسس — نقل {KIND_AR.get(result.kind, result.kind)}</h1>")
    w(f'<div class="muted">{_e(result.started_at.strftime("%Y-%m-%d %H:%M:%S"))} · القاعدة: {_e(result.target)}</div>')
    if result.committed:
        w('<div class="banner good">✓ تمّ النقل، وطابقت الأعدادُ والإجمالياتُ وكلُّ السجلّات الأكسسَ تمامًا.</div>')
    else:
        w('<div class="banner fail">✗ لم يُعتمد النقل: ظهرت فروق مع الأكسس، فتُرُوجِع عنه كلّه ولم يتغيّر شيء في القاعدة. '
          "التفاصيل أدناه.</div>")

    w("<h2>الملخّص</h2><table>")
    rows = [
        ("ملف الأكسس الأصلي (لم يُفتح)", copy.original),
        ("النسخة التي قُرئت", copy.copy),
        ("بصمة الملف (SHA-256)", copy.sha256),
        ("آخر تعديل للملف الأصلي", copy.modified.astimezone().strftime("%Y-%m-%d %H:%M:%S")),
        ("عدد الجداول المنقولة", f"{len(rec.counts):,}"),
        ("عدد السجلّات المنقولة", f"{sum(c.pg_count for c in rec.counts):,}"),
        ("السجلّات التي قورنت حقلًا حقلًا", f"{rec.rows_compared:,}"),
        ("فروق السجلّات", f"{rec.row_diff_total:,}"),
        ("السجلّات الشاذّة (نُقلت كما هي)", f"{len(result.anomalies):,}"),
    ]
    for k, v in rows:
        w(f"<tr><th>{_e(k)}</th><td>{_e(v)}</td></tr>")
    for table, why in result.skipped.items():
        w(f"<tr><th>جدول لا يُنقل: [{_e(table)}]</th><td>{_e(why)}</td></tr>")
    w("</table>")

    w("<h2>1) عدد السجلّات في كلّ جدول</h2><table><tr><th>جدول الأكسس</th><th>الجدول الجديد</th>"
      "<th>العدد في الأكسس</th><th>العدد بعد النقل</th><th>النتيجة</th></tr>")
    for c in rec.counts:
        w(f"<tr><td>[{_e(c.access_table)}]</td><td>{_e(c.pg_table)}</td><td class='num'>{_n(c.access_count)}</td>"
          f"<td class='num'>{_n(c.pg_count)}</td>{_ok(c.ok)}</tr>")
    w("</table>")

    w("<h2>2) الإجماليات (يحسبها الأكسس ويحسبها PostgreSQL)</h2>"
      '<div class="muted">لكلّ حقل رقمي مجموعه، ولكلّ حقل نعم/لا عدد «نعم». الجداول الفارغة لا إجماليات لها.</div>'
      "<table><tr><th>جدول الأكسس</th><th>الحقل</th><th>الحقل الجديد</th><th>في الأكسس</th>"
      "<th>بعد النقل</th><th>النتيجة</th></tr>")
    for s in rec.sums:
        if s.access_sum is None and s.pg_sum is None:
            continue
        label = f"[{_e(s.access_column)}]" + (" (عدد «نعم»)" if s.kind == "bool" else "")
        w(f"<tr><td>[{_e(s.access_table)}]</td><td>{label}</td><td>{_e(s.pg_column)}</td>"
          f"<td class='num'>{_n(s.access_sum)}</td><td class='num'>{_n(s.pg_sum)}</td>{_ok(s.ok)}</tr>")
    w("</table>")

    w("<h2>3) مقارنة السجلّات حقلًا حقلًا</h2>")
    if rec.row_diff_total == 0:
        w(f"<p>✓ كلّ السجلّات ({rec.rows_compared:,}) مطابقة للأكسس في كلّ حقولها.</p>")
    else:
        w(f"<p class='bad'>✗ عدد الفروق: {rec.row_diff_total:,} (يُعرض أوّلها).</p><table><tr><th>جدول الأكسس</th>"
          "<th>رقم السجلّ</th><th>الحقل</th><th>في الأكسس</th><th>بعد النقل</th></tr>")
        for d in rec.row_diffs:
            w(f"<tr><td>[{_e(d.access_table)}]</td><td class='num'>{_e(d.key)}</td><td>[{_e(d.access_column)}]</td>"
              f"<td class='num'>{_n(d.access_value)}</td><td class='num'>{_n(d.pg_value)}</td></tr>")
        w("</table>")

    w("<h2>4) السجلّات الشاذّة — نُقلت كما هي دون تغيير</h2>")
    if not result.anomalies:
        w("<p>لا توجد سجلّات شاذّة.</p>")
    else:
        counts = Counter(a.code for a in result.anomalies)
        w("<table><tr><th>النوع</th><th>العدد</th></tr>")
        for code, label in CODES.items():
            if counts.get(code):
                w(f"<tr><td>{_e(label)}</td><td class='num'>{counts[code]:,}</td></tr>")
        w("</table><br><table><tr><th>النوع</th><th>جدول الأكسس</th><th>الجدول الجديد</th><th>رقم السجلّ</th>"
          "<th>التفاصيل</th></tr>")
        for a in result.anomalies:
            w(f"<tr><td>{_e(a.reason)}</td><td>[{_e(a.access_table)}]</td><td>{_e(a.pg_table)}</td>"
              f"<td class='num'>{_e(a.record_id)}</td><td>{_e(a.details)}</td></tr>")
        w("</table>")
    w("</body></html>")
    return "\n".join(out)


def write(result: "ImportResult", path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(result), encoding="utf-8")
    return path
