"""مطابقة كروت شاشة «المشتريات» في الأكسس مع البرنامج — قراءة فقط.

* رصيد كلّ مورد: ``HissapRes`` في الأكسس (مجموع المدين − الدائن، كتعبير الكرت) = ``account_totals`` في البرنامج.
* المشتريات اليومية والإجمالية والمرتجع لكلّ تاريخ فاتورة: ``purchaseHead.total`` = ``indicators`` في البرنامج.

    python tools/access_screens/verify_purchase_cards.py --db <AH01.accdb>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import win32com.client

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.repositories.purchase_invoice_repository import PurchaseInvoiceRepository  # noqa: E402
from app.repositories.supplier_repository import SupplierRepository  # noqa: E402
from app.services.supplier_service import account_totals  # noqa: E402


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

        def one(sql):
            rs = db.OpenRecordset(sql)
            v = rs.Fields(0).Value
            rs.Close()
            return float(v or 0)

        sup = SupplierRepository()
        rows = sup.accounts()
        for r in rows:
            exp = account_totals(r)
            deb = one(f"SELECT Sum(Depit) FROM HissapRes WHERE res_id={r['supplier_id']}")
            cre = one(f"SELECT Sum(credit) FROM HissapRes WHERE res_id={r['supplier_id']}")
            ok = (round(deb, 2), round(cre, 2), round(deb - cre, 2)) == \
                 (round(exp["purchases"], 2), round(exp["payments"], 2), round(exp["balance"], 2))
            diffs += not ok
            print(f"المورد {r['supplier_id']}: أكسس {deb:,.2f} - {cre:,.2f} = {deb - cre:,.2f} · "
                  f"برنامج {exp['purchases']:,.2f} - {exp['payments']:,.2f} = {exp['balance']:,.2f} "
                  f"{'مطابق' if ok else 'فرق!'}")
        repo = PurchaseInvoiceRepository()
        rs = db.OpenRecordset("SELECT DISTINCT inv_date FROM purchaseHead WHERE inv_date Is Not Null")
        dates = []
        while not rs.EOF:
            dates.append(rs.Fields(0).Value)
            rs.MoveNext()
        rs.Close()
        bad_days = 0
        for d in dates:
            day = d.date()
            acc = "#" + day.strftime("%m/%d/%Y") + "#"
            exp = repo.indicators(day)
            got = (one(f"SELECT Sum(total) FROM purchaseHead WHERE op_type='مشتريات' AND inv_date={acc}"),
                   one("SELECT Sum(total) FROM purchaseHead WHERE op_type='مشتريات'"),
                   one("SELECT Count(*) FROM purchaseHead WHERE op_type='مشتريات'"),
                   one(f"SELECT Sum(total) FROM purchaseHead WHERE op_type='مرتجع مشتريات' AND inv_date={acc}"),
                   one("SELECT Sum(total) FROM purchaseHead WHERE op_type='مرتجع مشتريات'"),
                   one("SELECT Count(*) FROM purchaseHead WHERE op_type='مرتجع مشتريات'"))
            want = tuple(float(exp[k] or 0) for k in ("day_total", "all_total", "all_count", "return_day",
                                                      "return_all", "return_count"))
            if tuple(round(x, 2) for x in got) != tuple(round(x, 2) for x in want):
                bad_days += 1
                print("فرق في", day, got, want)
        diffs += bad_days
        print(f"الأيّام: {len(dates)} تاريخًا، {'كلّها مطابقة' if not bad_days else f'{bad_days} بفروق'}")
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    print("النتيجة:", "مطابق" if not diffs else f"{diffs} فرقًا")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
