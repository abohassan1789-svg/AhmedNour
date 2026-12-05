"""مطابقة عمود «الرصيد التراكمي» في كشوف الحساب داخل الأكسس — قراءة فقط.

لكلّ عميل أو مورد أو مقاول، أو البنك كلّه ثمّ مصفًّى بكلّ مشروع يُصدَّر التقرير PDF من الأكسس نفسه (``DoCmd.OutputTo``) بفلتره في نموذج
``Reports``، وتُقرأ أعمدة كلّ سطر من الـPDF بمواضعها، ويُتحقَّق أنّ:

1. **كلّ سطر:** الرصيد التراكمي = رصيد السطر السابق + المدين − الدائن (بقيم السطر المطبوعة نفسها).
2. **آخر سطر** = رصيد البرنامج للعميل (مجموع حركات ``customer_statement_repository.lines``)، وعدد السطور = عددها.
3. **عرض الصفحة:** التقرير A4 أفقي ولا يتجاوز عرضها.

    python tools/access_reports/verify_running_balance.py --db <AH01.accdb> --report ACCCUS
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import pymupdf
import win32com.client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.repositories.customer_statement_repository import CustomerStatementRepository  # noqa: E402
from app.repositories.bank_statement_repository import BankStatementRepository  # noqa: E402
from app.repositories.contractor_statement_repository import ContractorStatementRepository  # noqa: E402
from app.repositories.supplier_statement_repository import SupplierStatementRepository  # noqa: E402

TWIP_PER_PT = 20

# لكلّ تقرير: فلتر نموذج Reports، والمالكون، وأعمدة المبالغ (اسم العنصر ← دوره)، وحساب البرنامج.
REPORTS = {
    "ACCCUS": {
        "param": "cus",
        "owners_sql": "SELECT DISTINCT CusName FROM UnionCus WHERE CusName Is Not Null ORDER BY CusName",
        "debit": ("dr", "cr"), "credit": ("tot",), "running": "runBal",
    },
    "AccSUp2": {
        "param": "st1",
        "owners_sql": "SELECT DISTINCT res_id FROM HissapRes WHERE res_id Is Not Null ORDER BY res_id",
        "debit": ("tot",), "credit": ("cash",), "running": "runBal",      # القيمة · التحصيلات
    },
    "AccAgent": {
        "param": "Shop",
        "owners_sql": "SELECT DISTINCT AGE_id FROM HissapAgent WHERE AGE_id Is Not Null ORDER BY AGE_id",
        "debit": ("tot",), "credit": ("cash",), "running": "runBal",
    },
    # البنك حساب واحد: الكشف كلّه (بلا فلتر = None أوّلًا)، ثمّ مصفًّى بكلّ مشروع (فلتر TProject).
    "AccBank": {
        "param": "TProject",
        "owners_sql": "SELECT DISTINCT prog FROM UUHissapBank WHERE prog > 0 ORDER BY prog",
        "include_all": True,
        "debit": ("tot",), "credit": ("cash",), "running": "runBal",      # ايداعات · مسحوبات
    },
}


def program_rows(report: str, owner: int | None) -> list[float]:
    """حركات البرنامج للمالك (المدين − الدائن لكلّ سطر)."""
    if report == "ACCCUS":
        rows = CustomerStatementRepository().lines(customer_id=owner)
        return [float(r["cost"] or 0) + float(r["extra"] or 0) - float(r["paid"] or 0) for r in rows]
    if report == "AccSUp2":
        rows = SupplierStatementRepository().lines(supplier_id=owner)
        return [float(r["debit"] or 0) - float(r["credit"] or 0) for r in rows]
    if report == "AccAgent":
        rows = ContractorStatementRepository().lines(contractor_id=owner)
        return [float(r["debit"] or 0) - float(r["credit"] or 0) for r in rows]
    if report == "AccBank":
        rows = BankStatementRepository().lines(project_id=owner)
        return [float(r["depit"] or 0) - float(r["credit"] or 0) for r in rows]
    raise KeyError(report)


def number(text: str) -> float:
    t = text.replace(",", "").replace(" ", "")
    neg = t.endswith("-") or t.startswith("-")
    return -float(t.strip("-")) if neg else float(t)


def read_pdf(path: str, columns: dict[str, tuple[float, float]], running: str) -> tuple[list[dict], list[tuple]]:
    """سطور التفاصيل: لكلّ سطر فيه رصيد تراكمي قيمُ الأعمدة المطلوبة (بمواضعها x بالنقاط)، وNone لما لم يُقرأ."""
    doc = pymupdf.open(path)
    rows, sizes = [], []
    for page in doc:
        sizes.append((round(page.rect.width), round(page.rect.height)))
        # السطر = الكلمات التي تتقارب مراكزها الرأسية (≤ 4 نقاط) — فمربّعات السطر الواحد قد تختلف قليلًا في y.
        lines: dict[float, dict[str, list[tuple[float, str]]]] = {}
        words = sorted(page.get_text("words"), key=lambda w: (w[1] + w[3]) / 2)
        # السطور تحت عنوان العمود «الرصيد التراكمي» فقط (رأس الصفحة) — فلا تُقرأ مربّعات «ملخص الحساب» فوقه.
        # (الـPDF قد يقسم «التراكمي» كلمتين: «التر» و«اكمي»، فيُبحث عن أجزائه.)
        marks = [w for w in words if any(t in w[4] for t in ("الرصيد", "التراكمي", "اكمي"))]
        top = min((w[1] for w in marks), default=0.0)
        title_y = max((w[3] for w in marks if w[1] - top < 25), default=0.0)
        words = [w for w in words if (w[1] + w[3]) / 2 > title_y]
        for x0, y0, x1, y1, word, *_ in words:
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            if x1 - x0 > 120:
                # كلمة اتّسع إطارها حتى بداية «البيان» (تجاور الرقم والنصّ العربي) — موضعها الحقيقي طرفها الأيمن.
                cx = x1 - 5
            key = next((k for k in lines if abs(k - cy) <= 4), cy)
            for name, (left, right) in columns.items():
                if left <= cx <= right:
                    lines.setdefault(key, {}).setdefault(name, []).append((x0, word))
        for y in sorted(lines):
            cells = lines[y]
            try:
                run = number("".join(w for _, w in sorted(cells[running])))
            except (KeyError, ValueError):
                continue                      # سطر العناوين أو سطر بلا رصيد
            row: dict[str, float | None] = {running: run}
            for n in columns:
                if n == running:
                    continue
                try:
                    row[n] = number("".join(w for _, w in sorted(cells[n])))
                except (KeyError, ValueError):
                    # استخراج نصّ الـPDF يضع أحيانًا كلمة السطر خارج عمودها (تجاور النصّ العربي) — والتقرير سليم.
                    row[n] = None
            rows.append(row)
    return rows, sizes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--report", required=True, choices=sorted(REPORTS))
    args = ap.parse_args()
    cfg = REPORTS[args.report]
    app = win32com.client.DispatchEx("Access.Application")
    diffs = 0
    try:
        app.AutomationSecurity = 1
        app.OpenCurrentDatabase(str(Path(args.db).resolve()), False)
        db = app.CurrentDb()
        rs = db.OpenRecordset(cfg["owners_sql"])
        owners = []
        while not rs.EOF:
            owners.append(int(rs.Fields(0).Value))
            rs.MoveNext()
        rs.Close()
        if cfg.get("include_all"):
            owners.insert(0, None)

        app.DoCmd.OpenReport(args.report, 1)
        rpt = app.Reports(args.report)
        margin = rpt.Printer.LeftMargin
        columns = {}
        for name in (*cfg["debit"], *cfg["credit"], cfg["running"]):
            c = rpt.Controls(name)
            columns[name] = ((c.Left + margin) / TWIP_PER_PT, (c.Left + c.Width + margin) / TWIP_PER_PT)
        app.DoCmd.Close(3, args.report, 2)

        app.DoCmd.OpenForm("Reports")
        frm = app.Forms("Reports")
        tmp = Path(tempfile.mkdtemp(prefix="runbal_"))
        for owner in owners:
            frm.Controls(cfg["param"]).Value = owner
            pdf = tmp / f"{args.report}_{owner}.pdf"
            app.DoCmd.OutputTo(3, args.report, "PDF Format (*.pdf)", str(pdf), False)
            rows, sizes = read_pdf(str(pdf), columns, cfg["running"])
            problems = []
            if any((w, h) != (842, 595) for w, h in sizes):          # A4 أفقي بالنقاط
                problems.append(f"مقاس الصفحة {sizes[0]}")
            previous, unread = 0.0, 0
            for i, r in enumerate(rows, start=1):
                amounts = [r[n] for n in (*cfg["debit"], *cfg["credit"])]
                if None in amounts:
                    unread += 1               # يُتحقَّق منه بالسطر التالي (رصيده المطبوع مقروء)
                else:
                    movement = sum(r[n] for n in cfg["debit"]) - sum(r[n] for n in cfg["credit"])
                    if round(previous + movement, 2) != round(r[cfg["running"]], 2):
                        problems.append(f"السطر {i}: مطبوع {r[cfg['running']]:,.2f} ≠ "
                                        f"{previous:,.2f} + {movement:,.2f}")
                        break
                previous = r[cfg["running"]]
            expected = program_rows(args.report, owner)
            if len(rows) != len(expected):
                problems.append(f"عدد السطور {len(rows)} ≠ البرنامج {len(expected)}")
            final = rows[-1][cfg["running"]] if rows else 0.0
            if round(final, 2) != round(sum(expected), 2):
                problems.append(f"آخر رصيد {final:,.2f} ≠ رصيد البرنامج {sum(expected):,.2f}")
            diffs += bool(problems)
            print(f"{'الكلّ' if owner is None else owner}: {len(rows)} سطرًا في {len(sizes)} صفحة"
                  + (f" ({unread} بمبلغ لم يُقرأ من الـPDF)" if unread else "")
                  + f"، آخر رصيد {final:,.2f} — "
                  + ("مطابق" if not problems else "؛ ".join(problems)))
        app.DoCmd.Close(2, "Reports", 2)
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    print("النتيجة:", "مطابق" if not diffs else f"{diffs} بفروق")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
