"""كروت شاشة «المشتريات» (PurInvoice) داخل ملف الأكسس — طلب المستخدم 2026-12-05.

يضيف إلى النموذج ``PurInvoice`` خمسة كروت (مربّعات عادية بلا أيقونات) كالتي في شاشة فاتورة الشراء في برنامج
A-H CODE، **عدا كشف الحساب**:

1. المدفوع (نقدى)        — «قيمة الدفعة» إن كانت الفاتورة «نقدى»، وإلا 0.
2. رصيد المورد «الاسم»   — من استعلام كشف حساب المورد ``HissapRes``: مجموع المدين − مجموع الدائن للمورد.
3. المشتريات اليومية      — مجموع ``total`` لفواتير «مشتريات» بتاريخ الفاتورة المعروضة.
4. إجمالي المشتريات       — مجموع ``total`` لكلّ فواتير «مشتريات» وعددها.
5. المرتجع (اليوم / الكلّ) — مثلهما لفواتير «مرتجع مشتريات».

وهي معادلات البرنامج نفسها (``purchase_invoice_repository.indicators`` و``supplier_repository._ACCOUNT_SQL``)
ومعادلات الأكسس نفسها (حقول المؤشّرات المخفية ``t256`` و``Text659``… في رأس النموذج). **كلّها حقول محسوبة**
(``ControlSource`` بتعبير) فلا يتغيّر كود النموذج ولا جداوله، ولا تُمسّ عناصره الموجودة. ومكانها: المساحة الفارغة
يسار «نوع الدفع» و«قيمة الدفعة» وفوق جدول البنود.

أسماء العناصر المضافة تبدأ بـ ``kpi`` — ويحذفها السكريبت أوّلًا إن وُجدت، فيُعاد تشغيله بأمان.

    python tools/access_screens/build_purchase_cards.py --db "E:\\PostGre\\AhmedNour\\Rev2\\AH01.accdb"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pythoncom
import win32com.client

FORM = "PurInvoice"
AC_FORM, AC_DESIGN, AC_DETAIL, AC_SAVE_YES = 2, 1, 0, 1
LABEL, RECT, TEXTBOX = 100, 101, 109

FONT = "Calibri"


def rgb(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16) + int(h[2:4], 16) * 256 + int(h[4:6], 16) * 65536


# ألوان النموذج نفسه: التسميات خضراء فاتحة بنصّ أحمر، والحقول زرقاء داكنة على خلفية كريمية.
LABEL_BG, LABEL_FG = "#C5E0B4", "#C0504D"
FIELD_BG, FIELD_FG = "#F7F9F1", "#1F497D"
SUB_FG = "#595959"
BORDER = "#A5A5A5"

PURCHASE, RETURN, CASH = "مشتريات", "مرتجع مشتريات", "نقدى"
DAY = "[inv_date]=[Forms]![PurInvoice]![txtdate]"


def dsum(field: str, domain: str, where: str) -> str:
    return f'Nz(DSum("{field}","{domain}","{where}"),0)'


def dcount(domain: str, where: str) -> str:
    return f'Nz(DCount("*","{domain}","{where}"),0)'


def money(expr: str) -> str:
    return f'Format({expr},"#,##0.00")'


def whole(expr: str) -> str:
    return f'Format({expr},"#,##0")'


SUPPLIER = '"[res_id]=" & Nz([res_id],0)'
SUP_DEBIT = f'Nz(DSum("[Depit]","HissapRes",{SUPPLIER}),0)'
SUP_CREDIT = f'Nz(DSum("[credit]","HissapRes",{SUPPLIER}),0)'
DAY_BUY = dsum("[total]", "purchaseHead", f"[op_type]='{PURCHASE}' AND {DAY}")
ALL_BUY = dsum("[total]", "purchaseHead", f"[op_type]='{PURCHASE}'")
ALL_BUY_N = dcount("purchaseHead", f"[op_type]='{PURCHASE}'")
DAY_RET = dsum("[total]", "purchaseHead", f"[op_type]='{RETURN}' AND {DAY}")
ALL_RET = dsum("[total]", "purchaseHead", f"[op_type]='{RETURN}'")
PAID = f'IIf([op_type1]="{CASH}",Nz([AmountPaid],0),0)'
ALL_RET_N = dcount("purchaseHead", f"[op_type]='{RETURN}'")

# (العنوان: نصّ ثابت أو تعبير، القيمة، السطر الصغير) — من اليمين إلى اليسار كترتيب البرنامج.
CARDS = [
    ('"المدفوع (نقدى)"',
     "=" + money(PAID),
     f'=IIf([op_type1]="{CASH}","{CASH}","الفاتورة «" & Nz([op_type1],"—") & "»")'),
    ('"رصيد المورد"',
     f"={money(f'{SUP_DEBIT}-{SUP_CREDIT}')}",
     f'="مشتريات " & {whole(SUP_DEBIT)} & " - مدفوعات " & {whole(SUP_CREDIT)}'),
    ('"المشتريات اليومية"',
     f"={money(DAY_BUY)}",
     r'=IIf(IsNull([inv_date]),"","بتاريخ " & Format([inv_date],"dd\/mm\/yyyy"))'),
    ('"إجمالي المشتريات"',
     f"={money(ALL_BUY)}",
     f'={ALL_BUY_N} & " فاتورة"'),
    ('"المرتجع (اليوم / الكلّ)"',
     f'={money(DAY_RET)} & " / " & {money(ALL_RET)}',
     f'=IIf({ALL_RET_N}=0,"لا مرتجع مسجَّل",{ALL_RET_N} & " فاتورة")'),
]

# المساحة الفارغة في قسم التفاصيل (بالتويب): يسار «نوع الدفع»/«قيمة الدفعة» (Left=8725) وفوق جدول البنود (Top=1728).
AREA_LEFT, AREA_RIGHT, AREA_TOP, AREA_BOTTOM, GAP = 144, 8580, 560, 1650, 80
# عرض كلّ كرت (بالتويب، من اليمين) — «رصيد المورد» أعرض لسطره الصغير؛ والمجموع = المساحة.
WIDTHS = [1250, 2450, 1450, 1500, 1466]
VALUE_SIZES = [12, 12, 12, 12, 10]


def build(app) -> None:
    app.DoCmd.OpenForm(FORM, AC_DESIGN)
    frm = app.Forms(FORM)
    old = [c.Name for c in frm.Controls if c.Name.startswith("kpi")]
    for name in old:
        app.DeleteControl(FORM, name)
    assert sum(WIDTHS) + GAP * (len(CARDS) - 1) == AREA_RIGHT - AREA_LEFT
    height = AREA_BOTTOM - AREA_TOP

    def ctl(kind, name, x, y, w, h, **props):
        c = app.CreateControl(FORM, kind, AC_DETAIL, "", "", x, y, w, h)
        c.Name = name
        for k, v in props.items():
            setattr(c, k, v)
        return c

    text = dict(FontName=FONT, FontWeight=700, TextAlign=2, BorderStyle=0, BackStyle=0, SpecialEffect=0,
                Locked=True, Enabled=False, TabStop=False)
    x = AREA_RIGHT + GAP
    for i, (title, value, sub) in enumerate(CARDS, start=1):
        width = WIDTHS[i - 1]
        x -= GAP + width
        ctl(RECT, f"kpiBox{i}", x, AREA_TOP, width, height, BackStyle=1, BackColor=rgb(FIELD_BG),
            BorderStyle=1, BorderColor=rgb(BORDER), SpecialEffect=0)
        if title.startswith("="):
            t = ctl(TEXTBOX, f"kpiTitle{i}", x + 30, AREA_TOP + 30, width - 60, 330, ControlSource=title,
                    FontSize=10, ForeColor=rgb(LABEL_FG), **{**text, "BackStyle": 1})
            t.BackColor = rgb(LABEL_BG)
        else:
            t = ctl(LABEL, f"kpiTitle{i}", x + 30, AREA_TOP + 30, width - 60, 330, Caption=title.strip('"'),
                    FontName=FONT, FontWeight=700, FontSize=9 if i == 5 else 10, ForeColor=rgb(LABEL_FG), TextAlign=2,
                    BackStyle=1, BackColor=rgb(LABEL_BG), BorderStyle=0)
        t.ReadingOrder = 2
        v = ctl(TEXTBOX, f"kpiValue{i}", x + 30, AREA_TOP + 400, width - 60, 380, ControlSource=value,
                FontSize=VALUE_SIZES[i - 1], ForeColor=rgb(FIELD_FG), **text)
        v.ReadingOrder = 1
        s = ctl(TEXTBOX, f"kpiSub{i}", x + 30, AREA_TOP + 800, width - 60, 260, ControlSource=sub,
                FontSize=8 if i == 2 else 9, ForeColor=rgb(SUB_FG), **text)
        s.ReadingOrder = 2
    app.DoCmd.Close(AC_FORM, FORM, AC_SAVE_YES)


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
        app.OpenCurrentDatabase(str(db), False)
        build(app)
        print("تمّ: أُضيفت كروت شاشة المشتريات إلى", FORM)
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
