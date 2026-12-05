"""مطابقة «داشبورد 1» في الأكسس (FDashboard1) مع «داشبورد 1» في البرنامج (dashboard_repository) — قراءة فقط.

يفتح النموذج في الأكسس لعدّة حالات (الفترة والمشروع)، ويقرأ أرقام البطاقات والإجماليات والأعداد وجدول الأرباح والأشهر،
ويقارنها بالاستعلامات نفسها على قاعدة PostgreSQL (الاتصال من ملف الاتصال المشفّر). ويحفظ صورة النموذج لكلّ حالة.

    python tools/access_dashboard/verify_access_dashboard.py --db <نسخة AH01.accdb> --shots <مجلّد الصور>
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path

import pythoncom
import win32com.client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.repositories.dashboard_repository import DashboardRepository  # noqa: E402

FORM = "FDashboard1"
MINUS = "−"


def num(text: str) -> int:
    t = (text or "").replace(",", "").replace(MINUS, "-").strip()
    return int(t) if t else 0


def first_int(text: str) -> int:
    digits = ""
    for ch in text or "":
        if ch.isdigit() or ch == ",":
            digits += ch
        elif digits:
            break
    return int(digits.replace(",", "")) if digits else 0


def rnd(v) -> int:
    return int(round(float(v or 0)))


def pg_expected(repo: DashboardRepository, period, project_id):
    s = repo.summary(period, project_id)
    profit = repo.profit(period, project_id)
    active = [r for r in profit if (r["lines_count"] or 0) > 0]
    safi_total = sum(round(float(r["safi"] or 0), 2) for r in profit)
    months = repo.monthly(period, project_id)[-12:]
    return {
        "tiles": [rnd(s["cus_paid"]), rnd(s["con_paid"]), rnd(s["wrk_paid"]), rnd(s["sup_paid"]),
                  rnd(s["withdrawals"]), rnd(s["bank_balance"]), rnd(safi_total), rnd(s["vouchers"])],
        "tile_counts": [s["cus_paid_count"], s["con_paid_count"], s["wrk_paid_count"], s["sup_paid_count"],
                        s["withdrawals_count"], None, None, s["vouchers_count"]],
        "totals": [rnd(s["buy_total"]), rnd(s["contracts_total"]), rnd(s["labor_total"]), rnd(s["extra_total"])],
        "total_counts": [s["buy_count"], s["contracts_count"], s["labor_count"], s["extra_count"]],
        "counts": [s["customers"], s["projects"], s["contractors"], s["suppliers"], s["workers"]],
        "count_subs": [s["customers_projects"], s["units"], s["contractor_invoices"], s["purchase_invoices"],
                       s["worker_entries"]],
        "active": len(active),
        "profit_rows": sorted((r["project_no"], rnd(r["r1"]), rnd(r["s1"]), rnd(r["s2"]), rnd(r["s3"]), rnd(r["s4"]),
                               rnd(r["safi"])) for r in active),
        "months": [(m["month"], rnd(m["deposits"]), rnd(m["withdrawals"])) for m in months],
    }


def access_actual(frm):
    c = frm.Controls
    tiles = [num(c(f"lblVal{i}").Caption) for i in range(1, 9)]
    tile_counts = [first_int(c(f"lblSub{i}").Caption) for i in range(1, 9)]
    totals = [num(c(f"lblTotVal{i}").Caption) for i in range(1, 5)]
    total_counts = [first_int(c(f"lblTotSub{i}").Caption) for i in range(1, 5)]
    counts = [num(c(f"lblCntVal{i}").Caption) for i in range(1, 6)]
    count_subs = [first_int(c(f"lblCntSub{i}").Caption) for i in range(1, 6)]
    rows = []
    rs = frm.subProfit.Form.RecordsetClone
    if not (rs.BOF and rs.EOF):
        rs.MoveFirst()
        while not rs.EOF:
            f = rs.Fields
            rows.append((f("NumberPices").Value, rnd(f("r1v").Value), rnd(f("s1v").Value), rnd(f("s2v").Value),
                         rnd(f("s3v").Value), rnd(f("s4v").Value), rnd(f("safi").Value)))
            rs.MoveNext()
    months = []
    for i in range(12):
        lab = c(f"lblMon{i}")
        if lab.Visible:
            tip = lab.ControlTipText.split("\r\n")
            months.append((tip[0], num(tip[1].split(":")[1]), num(tip[2].split(":")[1])))
    return {"tiles": tiles, "tile_counts": tile_counts, "totals": totals, "total_counts": total_counts,
            "counts": counts, "count_subs": count_subs, "active": first_int(c("lblProfitHint").Caption),
            "profit_rows": sorted(rows), "months": months,
            "texts": {f"sub{i}": c(f"lblSub{i}").Caption for i in range(1, 9)}}


MONTHS_AR = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر",
             "نوفمبر", "ديسمبر")


def compare(name, exp, act) -> list[str]:
    diffs = []
    for key in ("tiles", "totals", "total_counts", "counts", "count_subs"):
        if exp[key] != act[key]:
            diffs.append(f"{key}: برنامج={exp[key]} أكسس={act[key]}")
    for i, (e, a) in enumerate(zip(exp["tile_counts"], act["tile_counts"])):
        if e is not None and e != a:
            diffs.append(f"عدد البطاقة {i + 1}: برنامج={e} أكسس={a}")
    if exp["active"] != act["active"]:
        diffs.append(f"المشاريع التي عليها حركة: برنامج={exp['active']} أكسس={act['active']}")
    if exp["profit_rows"] != act["profit_rows"]:
        e, a = set(exp["profit_rows"]), set(act["profit_rows"])
        diffs.append(f"جدول الأرباح: في البرنامج فقط {sorted(e - a)[:5]} · في الأكسس فقط {sorted(a - e)[:5]}")
    exp_m = [(f"{MONTHS_AR[int(m[5:7]) - 1]} {m[:4]}", d, w) for m, d, w in exp["months"]]
    if exp_m != act["months"]:
        diffs.append(f"الأشهر: برنامج={exp_m} أكسس={act['months']}")
    return diffs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--shots", required=True)
    args = ap.parse_args()
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)
    repo = DashboardRepository()
    today = dt.date.today()
    cases = [
        ("all", 1, None, None, 0),
        ("year", 2, None, None, 0),
        ("month", 3, None, None, 0),
        ("custom_2025H1", 4, dt.date(2025, 1, 1), dt.date(2025, 6, 30), 0),
        ("custom_from_only", 4, dt.date(2025, 9, 1), None, 0),
        ("project_82", 1, None, None, 82),
        ("project_82_2025", 4, dt.date(2025, 1, 1), dt.date(2025, 12, 31), 82),
    ]
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Access.Application")
    failures = 0
    try:
        app.Visible = True
        app.AutomationSecurity = 1      # تمكين الكود لهذه الجلسة فقط (لا يغيّر إعدادات الأكسس)
        app.OpenCurrentDatabase(str(Path(args.db).resolve()), False)
        app.DoCmd.OpenForm(FORM)
        frm = app.Forms(FORM)
        for name, choice, d1, d2, prj in cases:
            frm.Controls("txtFrom").Value = dt.datetime(d1.year, d1.month, d1.day, 12) if d1 else None
            frm.Controls("txtTo").Value = dt.datetime(d2.year, d2.month, d2.day, 12) if d2 else None
            frm.Controls("fraPeriod").Value = choice
            frm.Controls("cboProject").Value = prj
            t0 = time.perf_counter()
            frm.RefreshDashboard()
            took = time.perf_counter() - t0
            if choice == 2:
                period = (dt.date(today.year, 1, 1), dt.date(today.year, 12, 31))
            elif choice == 3:
                nxt = dt.date(today.year + (today.month == 12), today.month % 12 + 1, 1)
                period = (dt.date(today.year, today.month, 1), nxt - dt.timedelta(days=1))
            elif choice == 4:
                period = (d1, d2)
            else:
                period = (None, None)
            exp = pg_expected(repo, period, prj or None)
            act = access_actual(frm)
            diffs = compare(name, exp, act)
            failures += bool(diffs)
            print(f"[{name}] {took:.2f}s — {'مطابق' if not diffs else 'فروق:'}")
            for d in diffs:
                print("   ", d)
            print("    البطاقات:", act["tiles"], "| الإجماليات:", act["totals"], "| الأعداد:", act["counts"])
            print("    السطور الصغيرة:", act["texts"])
            time.sleep(0.4)
            frm.SaveShot(str(shots / f"access_dashboard_{name}.bmp"))
        app.DoCmd.Close(2, FORM)
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    print("النتيجة:", "كلّ الحالات مطابقة" if not failures else f"{failures} حالة فيها فروق")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
