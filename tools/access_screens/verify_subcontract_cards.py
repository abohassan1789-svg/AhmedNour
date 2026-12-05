"""مطابقة كروت شاشة «عقود مقاولي الباطن» في الأكسس مع البرنامج — قراءة فقط.

1. **حساب كلّ مقاول** في الأكسس (``HissapAgent``: المدين والدائن والرصيد، وعدد فواتيره وبنوده — بتعابير الكروت)
   = ``ContractorRepository.account`` في البرنامج.
2. **عقود اليوم** لكلّ تاريخ فاتورة، و**إجمالي العقود** وعددها (``Sallesdata``/``sallesHead``) = ``indicators``
   في البرنامج.
3. **على الشاشة نفسها:** يفتح ``SallesInvoice`` وينتقل إلى عدّة فواتير ويقرأ نصّ كلّ كرت كما يظهر، ويقارنه بالمتوقّع.

    python tools/access_screens/verify_subcontract_cards.py --db <AH01.accdb>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import win32com.client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.repositories.contractor_repository import CASH, CREDIT, ContractorRepository  # noqa: E402
from app.repositories.subcontract_repository import SubcontractRepository  # noqa: E402
from app.services.contractor_service import ContractorService  # noqa: E402
from app.services.subcontract_service import indicators  # noqa: E402

FORM = "SallesInvoice"
SAMPLE_RECORDS = 12          # عدد الفواتير التي تُفتح على الشاشة (موزّعة على كلّ الفواتير)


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

        # (1) حساب كلّ مقاول.
        contractors = ContractorRepository()
        rs = db.OpenRecordset("SELECT id FROM TbAgent ORDER BY id")
        ids = []
        while not rs.EOF:
            ids.append(int(rs.Fields(0).Value))
            rs.MoveNext()
        rs.Close()
        bad = 0
        accounts = {}
        for cid in ids:
            exp = ContractorService._account(contractors.account(cid))
            accounts[cid] = exp
            deb = one(f"SELECT Sum(depit) FROM HissapAgent WHERE AGE_id={cid}")
            cre = one(f"SELECT Sum(credit) FROM HissapAgent WHERE AGE_id={cid}")
            inv = one(f"SELECT Count(*) FROM sallesHead WHERE AGE_id={cid}")
            lines = one(f"SELECT Count(*) FROM Sallesdata WHERE inv_id IN (SELECT id FROM sallesHead WHERE "
                        f"AGE_id={cid} AND op_type1 IN ('{CREDIT}','{CASH}'))")
            got = (round(deb, 2), round(cre, 2), round(deb - cre, 2), int(inv), int(lines))
            want = (round(exp["debit"], 2), round(exp["credit"], 2), round(exp["balance"], 2),
                    exp["invoices_count"], exp["lines_count"])
            if got != want:
                bad += 1
                print(f"فرق في المقاول {cid}: أكسس {got} · برنامج {want}")
        diffs += bad
        print(f"المقاولون: {len(ids)}، {'كلّهم مطابقون' if not bad else f'{bad} بفروق'}")

        # (2) عقود اليوم وإجمالي العقود.
        rows = SubcontractRepository().list_invoices()
        rs = db.OpenRecordset("SELECT DISTINCT inv_date FROM sallesHead WHERE inv_date Is Not Null")
        dates = []
        while not rs.EOF:
            dates.append(rs.Fields(0).Value.date())
            rs.MoveNext()
        rs.Close()
        all_sum = one("SELECT Sum(total) FROM Sallesdata")
        all_n = one("SELECT Count(*) FROM sallesHead")
        bad_days = 0
        for day in dates:
            if day.year < 1900:
                # تاريخ خاطئ في البيانات (سنة 190 تقريبًا): pywin32 والنقل يُزيحانه بأيّام (تقويم يولياني)، فلا يُقارن.
                print(f"تُخطّي تاريخ خاطئ في البيانات: {day} (عدد فواتيره في الأكسس "
                      f"{int(one('SELECT Count(*) FROM sallesHead WHERE Year(inv_date) < 1900'))})")
                continue
            lit = "#" + day.strftime("%m/%d/%Y") + "#"
            exp = indicators(rows, day)
            got = (round(one(f"SELECT Sum(total) FROM Sallesdata WHERE inv_id IN "
                             f"(SELECT id FROM sallesHead WHERE inv_date={lit})"), 2),
                   int(one(f"SELECT Count(*) FROM sallesHead WHERE inv_date={lit}")),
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
        step = max(1, count // SAMPLE_RECORDS)
        bad_screen = 0
        for pos in range(0, count, step):
            rsc.AbsolutePosition = pos
            frm.Bookmark = rsc.Bookmark
            inv_id = int(frm.Controls("txtMATNAME").Value)
            head = by_id[inv_id]
            if head["invoice_date"] is None or head["invoice_date"].year < 1900:
                continue
            acc = accounts[int(head["contractor_id"])]
            day = head["invoice_date"]
            ind = indicators(rows, day)
            cash = head["payment_type"] == CASH
            want = {
                "kpiValue1": fmt2(float(head["amount_paid"] or 0) if cash else 0.0),
                "kpiValue2": fmt2(acc["balance"]),
                "kpiSub2": f"حساب {fmt0(acc['debit'])} - مدفوعات {fmt0(acc['credit'])}",
                "kpiValue3": fmt2(float(ind["day_total"])),
                "kpiSub3": f"{ind['day_count']} فاتورة بتاريخ {day.strftime('%d/%m/%Y')}",
                "kpiValue4": fmt2(float(ind["all_total"])),
                "kpiSub4": f"{ind['all_count']} فاتورة لكلّ المقاولين",
                "kpiValue5": f"{acc['invoices_count']} / {acc['lines_count']}",
                "kpiSub5": f"فاتورة / بندًا · {fmt2(acc['debit'])}",
            }
            got = {k: str(frm.Controls(k).Value) for k in want}
            wrong = {k: (got[k], want[k]) for k in want if got[k] != want[k]}
            if wrong:
                bad_screen += 1
                print(f"الفاتورة {inv_id}: {wrong}")
            else:
                print(f"الفاتورة {inv_id} ({day:%Y-%m-%d}): مطابقة — رصيد {got['kpiValue2']} · اليوم "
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
