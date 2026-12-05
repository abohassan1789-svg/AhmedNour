"""كروت شاشة «عقود مقاولي الباطن» (SallesInvoice) داخل ملف الأكسس — طلب المستخدم 2026-12-05.

نقل المستخدم كروت شاشة المشتريات (``PurInvoice``) بنفسه إلى أسفل الشاشة فوق أزرار الحركة (قسم التذييل) ولوّنها،
وطلب **الشيء نفسه في عقود مقاولي الباطن، في المكان نفسه بالضبط، وبالفكرة نفسها**. فهذا السكريبت:

1. **ينسخ شكل كروت المشتريات كما هي في الملف** (المقاسات والخطوط والألوان والحدود لكلّ عنصر ``kpi*``) — يقرؤها من
   النموذج ``PurInvoice`` عند التشغيل، فإن عدّل المستخدم شكلها هناك يُعاد تشغيله فتتبعها.
2. يضعها في تذييل ``SallesInvoice`` بالارتفاع نفسه، ويُزيحها أفقيًّا حتى تنتهي عند الحافة اليمنى لـ«الاجمالى»
   (كما تنتهي عند الحافة اليمنى لـ«اجمالي الفاتورة» في المشتريات)، لأنّ النموذج أضيق بـ564 تويب.
3. **أزرار الحركة** (جديد · حفظ · تعديل · رجوع · حذف الفاتوره) تنزل إلى سطرها في المشتريات (Top = 2592) بالإزاحة
   نفسها، وزرّا الطباعة الظاهران (طباعه · معاينه + Pdf) في السطر نفسه يسار الخطّ الفاصل تحت أزرار التنقّل؛ ويصير ارتفاع
   التذييل كارتفاعه في المشتريات. ولا يُمسّ غير ذلك (العناصر المخفية تبقى مكانها).

الكروت الخمسة — معادلات البرنامج (``subcontracts_screen`` و``contractor_repository``) ومصادر الأكسس نفسها:

1. المدفوع (نقدى)  — «قيمة الدفعة» إن كانت الفاتورة «نقدى»، وإلا 0.
2. رصيد المقاول    — من ``HissapAgent`` (مصدر «كشف حساب مقاول»): مجموع المدين − مجموع الدائن للمقاول.
3. عقود اليوم      — مجموع ``total`` لبنود العقود (``Sallesdata``) التي تاريخ فاتورتها تاريخ الفاتورة المعروضة، وعددها.
4. إجمالي العقود   — مجموع ``total`` لكلّ البنود، وعدد الفواتير.
5. عقود المقاول    — عدد فواتير المقاول / عدد بنوده (أجل ونقدى)، وتحتهما إجمالي حسابه.

**كلّها حقول محسوبة** (``ControlSource`` بتعبير) فلا يتغيّر كود النموذج ولا جداوله. وأسماؤها تبدأ بـ``kpi``،
ويحذفها السكريبت أوّلًا إن وُجدت، فيُعاد تشغيله بأمان (ومواضع الأزرار ثابتة فلا تتراكم الإزاحة).

    python tools/access_screens/build_subcontract_cards.py --db "E:\\PostGre\\AhmedNour\\Rev2\\AH01.accdb"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pythoncom
import win32com.client

SOURCE, FORM = "PurInvoice", "SallesInvoice"
AC_FORM, AC_DESIGN, AC_FOOTER, AC_SAVE_YES, AC_SAVE_NO = 2, 1, 2, 1, 2
LABEL, RECT, TEXTBOX = 100, 101, 109

# الخصائص التي تُنسخ من كروت المشتريات كما هي.
COPY_PROPS = ("Width", "Height", "FontName", "FontSize", "FontWeight", "ForeColor", "BackColor", "BackStyle",
              "BorderStyle", "BorderColor", "BorderWidth", "TextAlign", "SpecialEffect", "ReadingOrder", "Locked",
              "Enabled", "TabStop", "CanGrow")

# الحافة اليمنى لـ«اجمالي الفاتورة» في المشتريات تقابل الحافة اليمنى لـ«الاجمالى» هنا — ومنهما الإزاحة الأفقية.
ANCHOR_SOURCE, ANCHOR_FORM = "lbltotal1", "lbltotal1"
# سطر أزرار الحركة في المشتريات بعد تعديل المستخدم (يُقرأ من النموذج نفسه).
ACTION_BUTTONS = ("Command256", "undo1", "edit", "btnnew", "new")
# زرّا الطباعة الظاهران في العقود (لا مقابل ظاهرًا لهما في المشتريات): في سطر الأزرار يسار الخطّ الفاصل.
PRINT_BUTTONS = ("Command717", "Command431")
DIVIDER = "Frame653"
BUTTON_GAP = 60

CASH = "نقدى"
CREDIT = "أجل"
AGENT = '"[AGE_id]=" & Nz([AGE_id],0)'
DEBIT = f'Nz(DSum("[depit]","HissapAgent",{AGENT}),0)'
CREDIT_SUM = f'Nz(DSum("[credit]","HissapAgent",{AGENT}),0)'
# تاريخ الفاتورة المعروضة حرفيًّا بصيغة الأكسس (#mm/dd/yyyy#) — مستقلّ عن إعدادات المنطقة.
DAY_LIT = r'Format([inv_date],"\#mm\/dd\/yyyy\#")'
DAY_SUM = f'IIf(IsNull([inv_date]),0,Nz(DSum("[total]","Sallesdata","[inv_id] IN (SELECT id FROM sallesHead WHERE inv_date=" & {DAY_LIT} & ")"),0))'
DAY_COUNT = f'IIf(IsNull([inv_date]),0,Nz(DCount("*","sallesHead","[inv_date]=" & {DAY_LIT}),0))'
ALL_SUM = 'Nz(DSum("[total]","Sallesdata"),0)'
ALL_COUNT = 'Nz(DCount("*","sallesHead"),0)'
AGENT_INVOICES = f'Nz(DCount("*","sallesHead",{AGENT}),0)'
AGENT_LINES = ('Nz(DCount("*","Sallesdata","[inv_id] IN (SELECT id FROM sallesHead WHERE AGE_id=" & Nz([AGE_id],0)'
               f' & " AND op_type1 IN (\'{CREDIT}\',\'{CASH}\'))"),0)')


def money(expr: str) -> str:
    return f'Format({expr},"#,##0.00")'


def whole(expr: str) -> str:
    return f'Format({expr},"#,##0")'


# (العنوان، القيمة، السطر الصغير) بترتيب كروت المشتريات (1 = أقصى اليمين).
CARDS = [
    ("المدفوع (نقدى)",
     "=" + money(f'IIf([op_type1]="{CASH}",Nz([AmountPaid],0),0)'),
     f'=IIf([op_type1]="{CASH}","{CASH}","الفاتورة «" & Nz([op_type1],"—") & "»")'),
    ("رصيد المقاول",
     "=" + money(f"{DEBIT}-{CREDIT_SUM}"),
     f'="حساب " & {whole(DEBIT)} & " - مدفوعات " & {whole(CREDIT_SUM)}'),
    ("عقود اليوم",
     "=" + money(DAY_SUM),
     f'=IIf(IsNull([inv_date]),"",{DAY_COUNT} & " فاتورة بتاريخ " & Format([inv_date],"dd\\/mm\\/yyyy"))'),
    ("إجمالي العقود",
     "=" + money(ALL_SUM),
     f'={ALL_COUNT} & " فاتورة لكلّ المقاولين"'),
    ("عقود المقاول",
     f'={AGENT_INVOICES} & " / " & {AGENT_LINES}',
     f'="فاتورة / بندًا · " & {money(DEBIT)}'),
]
TITLE_FONT_SIZE = 10      # «عقود المقاول» أقصر من «المرتجع (اليوم / الكلّ)» فلا يحتاج 9
VALUE_FONT_SIZE = 12      # وقيمته عددان قصيران فلا تحتاج 10


def section(frm, index: int):
    """``Form.Section(i)`` — pywin32 الديناميكي لا يستدعيه كدالّة على نموذج مفتوح، فيُستدعى بالـDISPID."""
    obj = frm._oleobj_
    dispid = obj.GetIDsOfNames("Section")
    return win32com.client.Dispatch(obj.Invoke(dispid, 0, pythoncom.DISPATCH_PROPERTYGET, True, index))


def read_source(app) -> tuple[dict, dict, int, int]:
    """شكل كروت المشتريات (كلّ عنصر kpi بخصائصه)، ومواضع أزرار الحركة، والحافة اليمنى للمرساة، وارتفاع التذييل."""
    app.DoCmd.OpenForm(SOURCE, AC_DESIGN)
    try:
        frm = app.Forms(SOURCE)
        shapes = {}
        for c in frm.Controls:
            if c.Name.startswith("kpi"):
                props = {"Left": c.Left, "Top": c.Top, "Type": c.ControlType}
                for p in COPY_PROPS:
                    try:
                        props[p] = getattr(c, p)
                    except Exception:  # noqa: BLE001 — الخاصية غير موجودة لهذا النوع
                        pass
                shapes[c.Name] = props
        buttons = {n: (frm.Controls(n).Left, frm.Controls(n).Top) for n in ACTION_BUTTONS}
        anchor = frm.Controls(ANCHOR_SOURCE)
        right = anchor.Left + anchor.Width
        footer = section(frm, AC_FOOTER).Height
    finally:
        app.DoCmd.Close(AC_FORM, SOURCE, AC_SAVE_NO)
    expected = {f"kpi{k}{i}" for i in range(1, 6) for k in ("Box", "Title", "Value", "Sub")}
    if set(shapes) != expected:
        raise SystemExit(f"كروت المشتريات ناقصة أو زائدة: {sorted(set(shapes) ^ expected)}")
    return shapes, buttons, right, footer


def build(app, form: str = FORM, cards: list = CARDS, print_buttons: tuple = PRINT_BUTTONS) -> None:
    """يبني الكروت في تذييل ``form`` بشكل كروت المشتريات — ويستعمله أيضًا «حساب العمالة اليومية»
    (``build_worker_account_cards.py``) بكروته، فالنموذجان بالتخطيط نفسه."""
    FORM = form  # noqa: N806 — الاسم نفسه في بقيّة الدالّة
    shapes, buttons, source_right, footer_height = read_source(app)
    app.DoCmd.OpenForm(FORM, AC_DESIGN)
    frm = app.Forms(FORM)
    for name in [c.Name for c in frm.Controls if c.Name.startswith("kpi")]:
        app.DeleteControl(FORM, name)
    anchor = frm.Controls(ANCHOR_FORM)
    dx = anchor.Left + anchor.Width - source_right

    footer = section(frm, AC_FOOTER)
    if footer.Height < footer_height:
        footer.Height = footer_height

    # أزرار الحركة: موضع المشتريات بالإزاحة نفسها (ثابت، فلا تتراكم الإزاحة عند إعادة التشغيل).
    for name in ACTION_BUTTONS:
        left, top = buttons[name]
        b = frm.Controls(name)
        b.Top, b.Left = top, left + dx
    # زرّا الطباعة في سطر الأزرار نفسه، يسار الخطّ الفاصل (تحت أزرار التنقّل) حتى لا يقطعهما الخطّ.
    row_top = buttons[ACTION_BUTTONS[0]][1]
    row_height = frm.Controls(ACTION_BUTTONS[0]).Height
    x = frm.Controls(DIVIDER).Left - BUTTON_GAP
    for name in print_buttons:
        b = frm.Controls(name)
        x -= BUTTON_GAP + b.Width
        b.Left, b.Top = x, row_top + (row_height - b.Height) // 2

    for i, (title, value, sub) in enumerate(cards, start=1):
        for kind, ctype, source in (("Box", RECT, None), ("Title", LABEL, title), ("Value", TEXTBOX, value),
                                    ("Sub", TEXTBOX, sub)):
            shape = shapes[f"kpi{kind}{i}"]
            assert shape["Type"] == ctype, (kind, i, shape["Type"])
            c = app.CreateControl(FORM, ctype, AC_FOOTER, "", "", shape["Left"] + dx, shape["Top"],
                                  shape["Width"], shape["Height"])
            c.Name = f"kpi{kind}{i}"
            for p in COPY_PROPS:
                if p in shape and p not in ("Width", "Height"):
                    setattr(c, p, shape[p])
            if kind == "Title":
                c.Caption = source
                c.FontSize = TITLE_FONT_SIZE
            elif source is not None:
                c.ControlSource = source
                if kind == "Value":
                    c.FontSize = VALUE_FONT_SIZE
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
        app.AutomationSecurity = 3          # التصميم فقط: لا يُشغَّل كود النماذج
        app.OpenCurrentDatabase(str(db), False)
        build(app)
        print("تمّ: أُضيفت كروت عقود مقاولي الباطن إلى", FORM)
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
