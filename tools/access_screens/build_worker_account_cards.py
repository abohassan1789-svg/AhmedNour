"""كروت شاشة «حساب العمالة اليومية» (FaccountEmp) داخل ملف الأكسس — طلب المستخدم 2026-12-05.

«نعمل حساب العمالة اليومية بالطريقة نفسها»: الكروت الخمسة **بشكل كروت المشتريات ومكانها** (أسفل الشاشة فوق أزرار
الحركة) كما في «عقود مقاولي الباطن» — والنموذجان بالتخطيط نفسه، فيُستعمل بناء ``build_subcontract_cards.build``
بكروت العمّال. وزرّا الطباعة في هذا النموذج **مخفيّان** فلا يُحرَّكان.

الكروت — معادلات البرنامج (``worker_account_screen`` و``worker_repository``) ومصادر الأكسس نفسها:

1. المدفوع (نقدى)      — «قيمة الدفعة» إن كانت الحركة «نقدى»، وإلا 0.
2. رصيد العامل         — من ``UnionWorker`` (مصدر «كشف حساب عامل»): مجموع المدين − مجموع الدائن للعامل.
3. حركات اليوم         — مجموع ``total`` لبنود الحركات (``3ameldata``) التي تاريخها تاريخ الحركة المعروضة، وعددها.
4. إجمالي حساب العمال  — مجموع ``total`` لكلّ البنود، وعدد الحركات.
5. حركات العامل        — عدد حركات العامل / عدد بنوده (أجل ونقدى)، وتحتهما إجمالي حسابه.

**كلّها حقول محسوبة** فلا يتغيّر كود النموذج ولا جداوله؛ وأسماؤها تبدأ بـ``kpi`` ويُعاد تشغيله بأمان.

    python tools/access_screens/build_worker_account_cards.py --db "E:\\PostGre\\AhmedNour\\Rev2\\AH01.accdb"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pythoncom
import win32com.client

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_subcontract_cards import CASH, CREDIT, build, money, whole  # noqa: E402

FORM = "FaccountEmp"
PRINT_BUTTONS: tuple = ()        # «طباعه» و«معاينه + Pdf» مخفيّان في هذا النموذج

WORKER = '"[Worker_Id]=" & Nz([Worker_Id],0)'
DEBIT = f'Nz(DSum("[Depit]","UnionWorker",{WORKER}),0)'
CREDIT_SUM = f'Nz(DSum("[credit]","UnionWorker",{WORKER}),0)'
DAY_LIT = r'Format([inv_date],"\#mm\/dd\/yyyy\#")'
DAY_SUM = (f'IIf(IsNull([inv_date]),0,Nz(DSum("[total]","[3ameldata]","[inv_id] IN (SELECT id FROM [3amelHead] '
           f'WHERE inv_date=" & {DAY_LIT} & ")"),0))')
DAY_COUNT = f'IIf(IsNull([inv_date]),0,Nz(DCount("*","[3amelHead]","[inv_date]=" & {DAY_LIT}),0))'
ALL_SUM = 'Nz(DSum("[total]","[3ameldata]"),0)'
ALL_COUNT = 'Nz(DCount("*","[3amelHead]"),0)'
WORKER_ENTRIES = f'Nz(DCount("*","[3amelHead]",{WORKER}),0)'
WORKER_LINES = ('Nz(DCount("*","[3ameldata]","[inv_id] IN (SELECT id FROM [3amelHead] WHERE Worker_Id=" & '
                f'Nz([Worker_Id],0) & " AND op_type1 IN (\'{CREDIT}\',\'{CASH}\'))"),0)')

# (العنوان، القيمة، السطر الصغير) بترتيب كروت المشتريات (1 = أقصى اليمين) — نصوص شاشة البرنامج.
CARDS = [
    ("المدفوع (نقدى)",
     "=" + money(f'IIf([op_type1]="{CASH}",Nz([AmountPaid],0),0)'),
     f'=IIf([op_type1]="{CASH}","{CASH}","الحركة «" & Nz([op_type1],"—") & "»")'),
    ("رصيد العامل",
     "=" + money(f"{DEBIT}-{CREDIT_SUM}"),
     f'="حساب " & {whole(DEBIT)} & " - مدفوعات " & {whole(CREDIT_SUM)}'),
    ("حركات اليوم",
     "=" + money(DAY_SUM),
     f'=IIf(IsNull([inv_date]),"",{DAY_COUNT} & " حركة بتاريخ " & Format([inv_date],"dd\\/mm\\/yyyy"))'),
    ("إجمالي حساب العمال",
     "=" + money(ALL_SUM),
     f'={ALL_COUNT} & " حركة لكلّ العمّال"'),
    ("حركات العامل",
     f'={WORKER_ENTRIES} & " / " & {WORKER_LINES}',
     f'="حركة / بندًا · " & {money(DEBIT)}'),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True)
    args = ap.parse_args()
    db = Path(args.db).resolve()
    if not db.exists():
        print(f"الملف غير موجود: {db}")
        return 2
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Access.Application")
    try:
        app.AutomationSecurity = 3          # التصميم فقط: لا يُشغَّل كود النماذج
        app.OpenCurrentDatabase(str(db), False)
        build(app, FORM, CARDS, PRINT_BUTTONS)
        print("تمّ: أُضيفت كروت حساب العمالة اليومية إلى", FORM)
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
