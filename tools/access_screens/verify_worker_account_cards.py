"""مطابقة كروت شاشة «حساب العمالة اليومية» (FaccountEmp) في الأكسس مع البرنامج — قراءة فقط.

1. **حساب كلّ عامل** في الأكسس (``UnionWorker``: المدين والدائن والرصيد، وعدد حركاته وبنوده — بتعابير الكروت)
   = ``WorkerRepository.account`` في البرنامج.
2. **حركات اليوم** لكلّ تاريخ، و**إجمالي حساب العمال** وعدد الحركات (``3ameldata``/``3amelHead``) = ``indicators``.
3. **على الشاشة نفسها:** يفتح ``FaccountEmp`` وينتقل إلى عدّة حركات ويقرأ نصّ كلّ كرت كما يظهر، ويقارنه بالمتوقّع.

    python tools/access_screens/verify_worker_account_cards.py --db <AH01.accdb>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import win32com.client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.repositories.contractor_repository import CASH, CREDIT  # noqa: E402
from app.repositories.worker_account_repository import WorkerAccountRepository  # noqa: E402
from app.repositories.worker_repository import WorkerRepository  # noqa: E402
from app.services.subcontract_service import indicators  # noqa: E402
from app.services.worker_service import WorkerService  # noqa: E402

FORM = "FaccountEmp"
SAMPLE_RECORDS = 12


def fmt2(v: float) -> str:
    return f"{v:,.2f}"


def fmt0(v: float) -> str:
    return f"{round(v):,}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    args = ap.parse_args()
    app = win32com.client.DispatchEx("Access.Application")
    diffs = 0
    try:
        app.AutomationSecurity = 1
        app.OpenCurrentDatabase(str(Path(args.db).resolve()), False)
        db = app.CurrentDb()

        def one(sql: str) -> float:
            rs = db.OpenRecordset(sql)
            v = rs.Fields(0).Value
            rs.Close()
            return float(v or 0)

        def column(sql: str) -> list:
            rs = db.OpenRecordset(sql)
            out = []
            while not rs.EOF:
                out.append(rs.Fields(0).Value)
                rs.MoveNext()
            rs.Close()
            return out

        # (1) حساب كلّ عامل.
        workers = WorkerRepository()
        ids = [int(v) for v in column("SELECT id FROM TbWORKER ORDER BY id")]
        accounts = {None: WorkerService._account(None)}
        bad = 0
        for wid in ids:
            exp = WorkerService._account(workers.account(wid))
            accounts[wid] = exp
            deb = one(f"SELECT Sum(Depit) FROM UnionWorker WHERE Worker_Id={wid}")
            cre = one(f"SELECT Sum(credit) FROM UnionWorker WHERE Worker_Id={wid}")
            n = one(f"SELECT Count(*) FROM [3amelHead] WHERE Worker_Id={wid}")
            lines = one(f"SELECT Count(*) FROM [3ameldata] WHERE inv_id IN (SELECT id FROM [3amelHead] WHERE "
                        f"Worker_Id={wid} AND op_type1 IN ('{CREDIT}','{CASH}'))")
            got = (round(deb, 2), round(cre, 2), round(deb - cre, 2), int(n), int(lines))
            want = (round(exp["debit"], 2), round(exp["credit"], 2), round(exp["balance"], 2),
                    exp["invoices_count"], exp["lines_count"])
            if got != want:
                bad += 1
                print(f"فرق في العامل {wid}: أكسس {got} · برنامج {want}")
        diffs += bad
        print(f"العمّال: {len(ids)}، {'كلّهم مطابقون' if not bad else f'{bad} بفروق'}")

        # (2) حركات اليوم وإجمالي حساب العمال.
        rows = WorkerAccountRepository().list_invoices()
        dates = [d.date() for d in column("SELECT DISTINCT inv_date FROM [3amelHead] WHERE inv_date Is Not Null")]
        all_sum, all_n = one("SELECT Sum(total) FROM [3ameldata]"), one("SELECT Count(*) FROM [3amelHead]")
        bad_days = 0
        for day in dates:
            if day.year < 1900:
                print(f"تُخطّي تاريخ خاطئ في البيانات: {day}")
                continue
            lit = "#" + day.strftime("%m/%d/%Y") + "#"
            exp = indicators(rows, day)
            got = (round(one(f"SELECT Sum(total) FROM [3ameldata] WHERE inv_id IN "
                             f"(SELECT id FROM [3amelHead] WHERE inv_date={lit})"), 2),
                   int(one(f"SELECT Count(*) FROM [3amelHead] WHERE inv_date={lit}")),
                   round(all_sum, 2), int(all_n))
            want = (round(float(exp["day_total"]), 2), exp["day_count"], round(float(exp["all_total"]), 2),
                    exp["all_count"])
            if got != want:
                bad_days += 1
                print("فرق في", day, got, want)
        diffs += bad_days
        print(f"الأيّام: {len(dates)} تاريخًا، {'كلّها مطابقة' if not bad_days else f'{bad_days} بفروق'}")

        # (3) الشاشة نفسها.
        app.DoCmd.OpenForm(FORM)
        frm = app.Forms(FORM)
        rsc = frm.RecordsetClone
        rsc.MoveLast()
        count = rsc.RecordCount
        by_id = {r["id"]: r for r in rows}
        bad_screen = 0
        for pos in range(0, count, max(1, count // SAMPLE_RECORDS)):
            rsc.AbsolutePosition = pos
            frm.Bookmark = rsc.Bookmark
            head = by_id[int(frm.Controls("txtMATNAME").Value)]
            day = head["invoice_date"]
            if day is None or day.year < 1900:
                continue
            acc = accounts[head["worker_id"]]
            ind = indicators(rows, day)
            cash = head["payment_type"] == CASH
            want = {
                "kpiValue1": fmt2(float(head["amount_paid"] or 0) if cash else 0.0),
                "kpiValue2": fmt2(acc["balance"]),
                "kpiSub2": f"حساب {fmt0(acc['debit'])} - مدفوعات {fmt0(acc['credit'])}",
                "kpiValue3": fmt2(float(ind["day_total"])),
                "kpiSub3": f"{ind['day_count']} حركة بتاريخ {day.strftime('%d/%m/%Y')}",
                "kpiValue4": fmt2(float(ind["all_total"])),
                "kpiSub4": f"{ind['all_count']} حركة لكلّ العمّال",
                "kpiValue5": f"{acc['invoices_count']} / {acc['lines_count']}",
                "kpiSub5": f"حركة / بندًا · {fmt2(acc['debit'])}",
            }
            got = {k: str(frm.Controls(k).Value) for k in want}
            wrong = {k: (got[k], want[k]) for k in want if got[k] != want[k]}
            if wrong:
                bad_screen += 1
                print(f"الحركة {head['id']}: {wrong}")
            else:
                print(f"الحركة {head['id']} ({day:%Y-%m-%d}): مطابقة — رصيد {got['kpiValue2']} · اليوم "
                      f"{got['kpiValue3']} · {got['kpiValue5']}")
        app.DoCmd.Close(2, FORM, 2)
        diffs += bad_screen
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    print("النتيجة:", "مطابق" if not diffs else f"{diffs} فرقًا")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
