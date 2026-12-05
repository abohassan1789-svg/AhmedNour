"""عمود «الرصيد التراكمي» في كشوف الحساب داخل ملف الأكسس — طلب المستخدم 2026-12-05.

طلب المستخدم: عمود جديد **«الرصيد التراكمي»** (الرصيد بعد كلّ حركة) في كشف حساب عميل، ثمّ مورد، ثمّ مقاول، ثمّ
البنك — **تقريرًا تقريرًا**، يراه ويقول «كمّل»؛ ثمّ الفكرة نفسها في البرنامج الجديد.

الطريقة (لكلّ تقرير في ``REPORTS``):

* مربّع نصّ في قسم التفاصيل بتعبير حركة السطر (المدين − الدائن) و``RunningSum = 2`` (على كلّ التقرير)، فيعرض
  الأكسس مجموعها المتراكم بترتيب السطور المعروض نفسه (التقرير مرتّب بالتاريخ)؛ وآخر قيمة = «المتبقى» في رأس التقرير.
* وعنوانه في رأس الصفحة، **بتنسيق عمود المبالغ المجاور نفسه** (الخطّ والحدود والألوان)، ويوضع يسار آخر عمود مبالغ
  (بين المبالغ و«البيان»)؛ وتُزاح الأعمدة الأخرى، ويُضيَّق عمودا الأسماء بقدرٍ معلوم حتى يبقى التقرير داخل عرض الورقة
  (A4 أفقي بهوامش التقرير نفسها) — ولا يُمسّ غير ذلك (لا الاستعلامات ولا الكود ولا رأس التقرير).

لا يُعاد تشغيله على تقرير فيه العمود (يتوقّف)؛ ولإعادته: من النسخة الاحتياطية.

    python tools/access_reports/add_running_balance.py --db "E:\\PostGre\\AhmedNour\\Rev2\\AH01.accdb" --report ACCCUS
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pythoncom
import win32com.client

AC_REPORT, AC_DESIGN, AC_SAVE_YES, AC_SAVE_NO = 3, 1, 1, 2
AC_DETAIL, AC_PAGE_HEADER = 0, 3
LABEL, TEXTBOX = 100, 109
RUNNING_SUM_OVER_ALL = 2
NEW_VALUE, NEW_LABEL = "runBal", "lblRunBal"
TITLE = "الرصيد التراكمي"
GAP = 3                                      # الفاصل بين الأعمدة في هذه التقارير

# لكلّ تقرير: أعمدة التفاصيل وعناوينها (من اليسار)، والعمود الذي يُضاف يمينه، وعرض الجديد، والتضييق، وتعبير الحركة.
REPORTS = {
    "ACCCUS": {
        "title": "كشف حساب عميل",
        "columns": [("cash", "Label86"), ("tot", "Label3"), ("cr", "Label2"), ("dr", "Label1"),
                    ("Combo151", "Label150"), ("Combo146", "Label145"), ("Text116", "Label113"),
                    ("sanad_date", "Label0")],
        "after": "cash",                     # يمين «البيان» = يسار «المدفوعات»
        "style_from": ("tot", "Label3"),
        "width": 1500,
        "shrink": {"Combo151": 450, "Combo146": 450},   # اسم العميل · اسم المشروع
        # العميل مدين بتكلفة المشروع والأعمال الإضافية، ودائن بالمدفوعات (= «المتبقى» في رأس التقرير)
        "movement": "=Nz([Depit1],0)+Nz([DepitAdd],0)-Nz([Credit],0)",
    },
    "AccSUp2": {
        "title": "كشف حساب مورد",
        "columns": [("cash", "Label86"), ("tot", "Label3"), ("cr", "Label2"), ("dr", "Label1"),
                    ("Combo148", "Label147"), ("Combo144", "Label143"), ("Combo146", "Label145"),
                    ("Text120", "Label119"), ("Text118", "Label115"), ("Text116", "Label113"),
                    ("sanad_date", "Label0")],
        "after": None,                       # آخر عمود في القراءة: يسار «التحصيلات» (لا «بيان» في آخره)
        "style_from": ("tot", "Label3"),
        "width": 1500,
        "shrink": {"Combo144": 500, "cr": 200, "Combo148": 170},   # المشروع · السعر · الوحدة
        # المورد دائن لنا بالمشتريات (Depit) ومدين بالمدفوعات (credit) — كاستعلام HissapRes وكرت «رصيد المورد»
        "movement": "=Nz([Depit],0)-Nz([credit],0)",
    },
    "AccAgent": {
        "title": "كشف حساب مقاول",
        "columns": [("cash", "Label86"), ("tot", "Label3"), ("cr", "Label2"), ("dr", "Label1"),
                    ("Combo154", "Label153"), ("Text120", "Label119"), ("Combo151", "Label150"),
                    ("Combo146", "Label145"), ("Text118", "Label115"), ("Text116", "Label113"),
                    ("sanad_date", "Label0")],
        "after": None,                       # آخر عمود في القراءة: يسار «التحصيلات» (كالمورد)
        "style_from": ("tot", "Label3"),
        "width": 1500,
        "shrink": {"Combo146": 450, "cr": 200, "Combo154": 200},   # اسم المشروع · السعر · الوحدة
        # المقاول دائن لنا بعقوده (depit) ومدين بالمدفوعات النقدية والشيكات (credit) — كاستعلام HissapAgent
        "movement": "=Nz([depit],0)-Nz([credit],0)",
    },
    "AccBank": {
        "title": "كشف حساب البنك",
        "columns": [("Text155", "Label154"), ("cash", "Label86"), ("tot", "Label3"), ("Combo152", "Label150"),
                    ("Combo153", "Label151"), ("Text120", "Label119"), ("Combo146", "Label145"),
                    ("Text118", "Label115"), ("Text116", "Label113")],
        "after": "Text155",                  # يمين «البيان» = يسار «مسحوبات» (كالعميل)
        "style_from": ("tot", "Label3"),
        "width": 1500,
        "shrink": {"Text120": 300, "Combo146": 300, "Text118": 250},   # المقاول · المشروع · رقم الشيك
        # رصيد البنك = الإيداعات (depit) − المسحوبات (credit) — كـ«المتبقى» في رأس التقرير و UUHissapBank
        "movement": "=Nz([depit],0)-Nz([credit],0)",
    },
}


def section(obj, index: int):
    o = obj._oleobj_
    dispid = o.GetIDsOfNames("Section")
    return win32com.client.Dispatch(o.Invoke(dispid, 0, pythoncom.DISPATCH_PROPERTYGET, True, index))


def copy_style(src, dst) -> None:
    for p in ("FontName", "FontSize", "FontWeight", "ForeColor", "BackColor", "BackStyle", "BorderStyle",
              "BorderColor", "BorderWidth", "TextAlign", "SpecialEffect", "ReadingOrder", "Format",
              "DecimalPlaces", "CanGrow", "CanShrink"):
        try:
            setattr(dst, p, getattr(src, p))
        except Exception:  # noqa: BLE001 — الخاصية غير موجودة لهذا النوع
            pass


def add_column(app, name: str) -> None:
    cfg = REPORTS[name]
    app.DoCmd.OpenReport(name, AC_DESIGN)
    rpt = app.Reports(name)
    try:
        names = {c.Name for c in rpt.Controls}
        if NEW_VALUE in names or NEW_LABEL in names:
            raise SystemExit(f"العمود موجود فعلًا في {name} — للإعادة استرجع النسخة الاحتياطية أوّلًا.")
        printable = rpt.Printer
        page_width = 16838 if printable.Orientation == 2 else 11906     # A4 أفقي / رأسي بالتويب
        limit = page_width - printable.LeftMargin - printable.RightMargin

        # المواضع الجديدة: إزاحة تتراكم من اليسار — بعد العمود «after» بعرض الجديد، وبعد كلّ عمود مُضيَّق بقدر تضييقه.
        delta, plan, new_left = 0, [], None
        if cfg["after"] is None:             # العمود الجديد أوّل الأعمدة من اليسار (آخرها في القراءة)
            new_left = rpt.Controls(cfg["columns"][0][0]).Left
            delta = cfg["width"] + GAP
        for detail, header in cfg["columns"]:
            d = rpt.Controls(detail)
            width = d.Width - cfg["shrink"].get(detail, 0)
            plan.append((detail, header, d.Left + delta, width))
            delta -= cfg["shrink"].get(detail, 0)
            if detail == cfg["after"]:
                new_left = d.Left + delta + d.Width + GAP
                delta += cfg["width"] + GAP
        right = max(left + width for _, _, left, width in plan)
        if right > limit:
            raise SystemExit(f"التقرير سيتجاوز عرض الورقة: {right} > {limit}")

        if rpt.Width < right:
            rpt.Width = right
        # العنوان يُوضع في موضع عموده نفسه وبعرضه (كان يختلف عنه بتويب واحد أحيانًا).
        # التحريك من اليمين إلى اليسار حتى لا يتجاوز عنصرٌ حافة التقرير أثناء النقل.
        for detail, header, left, width in sorted(plan, key=lambda p: -p[2]):
            for ctl_name in (detail, header):
                c = rpt.Controls(ctl_name)
                if width < c.Width:
                    c.Width = width
                c.Left = left
                c.Width = width

        src_value, src_label = (rpt.Controls(n) for n in cfg["style_from"])
        value = app.CreateReportControl(name, TEXTBOX, AC_DETAIL, "", "", new_left, src_value.Top,
                                        cfg["width"], src_value.Height)
        value.Name = NEW_VALUE
        copy_style(src_value, value)
        value.ControlSource = cfg["movement"]
        value.RunningSum = RUNNING_SUM_OVER_ALL
        value.Format = "Standard"
        label = app.CreateReportControl(name, LABEL, AC_PAGE_HEADER, "", "", new_left, src_label.Top,
                                        cfg["width"], src_label.Height)
        label.Name = NEW_LABEL
        copy_style(src_label, label)
        label.Caption = TITLE
        if rpt.Width > right:
            rpt.Width = right
    except BaseException:
        app.DoCmd.Close(AC_REPORT, name, AC_SAVE_NO)
        raise
    app.DoCmd.Close(AC_REPORT, name, AC_SAVE_YES)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--report", required=True, choices=sorted(REPORTS))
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
        add_column(app, args.report)
        print(f"تمّ: أُضيف عمود «{TITLE}» إلى {args.report} ({REPORTS[args.report]['title']})")
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
