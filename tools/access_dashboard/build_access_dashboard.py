"""يبني «داشبورد 1» داخل ملف الأكسس (طلب المستخدم 2026-12-05) — بأتمتة Microsoft Access.

ينشئ ثلاثة كائنات (ويحذفها أوّلًا إن وُجدت، فيُعاد تشغيله بأمان):

* ``FDashboard1``        — النموذج الرئيسي (لوحة المؤشرات · داشبورد 1).
* ``FDashboard1Profit``  — النموذج الفرعي لجدول «أرباح المشاريع» (نماذج مستمرّة).
* ``RDashboard1Print``   — تقرير الطباعة/PDF: صورة اللوحة كما هي على A4 أفقي.

المعادلات في ``FDashboard1.vba`` (مطابقة لـ ``app/repositories/dashboard_repository.py``). لا تُمسّ الجداول ولا الاستعلامات
ولا النماذج الموجودة، ولا يُضاف النموذج إلى شاشة Main (يضيفه المستخدم بنفسه).

الاستعمال (أغلق الأكسس أوّلًا)::

    python tools/access_dashboard/build_access_dashboard.py --db "E:\\PostGre\\AhmedNour\\Rev2\\AH01.accdb"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pythoncom
import win32com.client

HERE = Path(__file__).resolve().parent
FORM, SUB, REPORT = "FDashboard1", "FDashboard1Profit", "RDashboard1Print"

# ثوابت الأكسس
AC_FORM, AC_REPORT = 2, 3
AC_DETAIL, AC_HEADER, AC_FOOTER, AC_PAGE_HEADER, AC_PAGE_FOOTER = 0, 1, 2, 3, 4
LABEL, RECT, LINE, IMAGE, BUTTON, OPTGROUP, TEXTBOX, COMBO, SUBFORM, TOGGLE = 100, 101, 102, 103, 104, 107, 109, 111, 112, 122
AC_CMD_FORM_HDR_FTR = 36
AC_SAVE_YES = 1

FONT = "Segoe UI"
TW = 15  # تويب لكلّ بكسل (96 نقطة في البوصة)


def px(v: float) -> int:
    return int(round(v * TW))


def rgb(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r + g * 256 + b * 65536


# الألوان (سمة «داشبورد 1» الفاتحة في البرنامج: dashboard_widgets.LIGHT)
BG, CARD, BORDER, TEXT, MUTED = "#EEF2F6", "#FFFFFF", "#E5E7EB", "#111827", "#6B7280"
GREEN, GREEN_DARK, RED, WHITE = "#137A38", "#0F6B30", "#DC2626", "#FFFFFF"
TILES = [  # (العنوان، اللون) بترتيب البرنامج: من اليمين
    ("مدفوعات العملاء", "#137A38"), ("مدفوعات المقاولين", "#B45309"),
    ("مدفوعات العمّال", "#1D4ED8"), ("مدفوعات الموردين", "#6D28D9"),
    ("إجمالي المصروفات", "#B91C1C"), ("رصيد البنك", "#0F766E"),
    ("صافي ربح المشاريع", "#137A38"), ("سندات الصرف", "#374151"),
]
TOTALS = [("إجمالي المشتريات", "#0891B2"), ("إجمالي عقود المقاولين", "#D97706"),
          ("إجمالي حساب العمّال", "#2563EB"), ("إجمالي الأعمال الإضافية", "#7C3AED")]
COUNTS = ["العملاء", "المشاريع", "المقاولون", "الموردون", "العمّال"]
PROFIT_COLUMNS = [  # (الحقل، العنوان، العرض بالبكسل، رقم؟)
    ("NumberPices", "رقم", 40, False), ("NameProj", "المشروع", 176, False), ("CustomerN", "العميل", 120, False),
    ("r1v", "مدفوعات العميل", 88, True), ("s1v", "المشتريات", 72, True), ("s2v", "المصروفات", 66, True),
    ("s3v", "المقاولون", 78, True), ("s4v", "العمّال", 70, True), ("safi", "صافي الربح", 80, True),
]

# المقاسات (بكسل) — مصمَّمة لشاشة 1366 × 768
W, M = 1330, 8
CW = W - 2 * M
RIGHT = M + CW
H = 690
Y_HDR, H_HDR = 6, 48
Y_BAR, H_BAR = 60, 42
Y_T1, Y_T2, H_TILE = 108, 202, 88
Y_TOT, H_TOT = 296, 50
Y_CNT, H_CNT = 352, 56
Y_LOW, H_LOW = 414, 270
PROFIT_W = 826
BARS_W = CW - 8 - PROFIT_W
CH_LEFT, CH_RIGHT = M + 16, M + BARS_W - 16
CH_TOP, CH_BASE = Y_LOW + 66, Y_LOW + H_LOW - 30


def columns(n: int, gap: float = 8) -> list[tuple[float, float]]:
    """(اليسار، العرض) لعدد n من الأعمدة المتساوية — العمود 0 في أقصى اليمين."""
    w = (CW - (n - 1) * gap) / n
    return [(RIGHT - (i + 1) * w - i * gap, w) for i in range(n)]


class Builder:
    def __init__(self, app, form_name: str) -> None:
        self.app = app
        self.name = form_name

    def ctl(self, kind: int, x: float, y: float, w: float, h: float, section: int = AC_DETAIL,
            parent: str = "", name: str | None = None, **props):
        c = self.app.CreateControl(self.name, kind, section, parent, "", px(x), px(y), px(w), px(h))
        if name:
            c.Name = name
        for key, value in props.items():
            setattr(c, key, value)
        return c

    def rect(self, x, y, w, h, color, border=None, name=None, section=AC_DETAIL):
        c = self.ctl(RECT, x, y, w, h, section=section, name=name, BackStyle=1, BackColor=rgb(color),
                     SpecialEffect=0, BorderStyle=1 if border else 0)
        if border:
            c.BorderColor = rgb(border)
        return c

    def label(self, x, y, w, h, caption, size=11, color=TEXT, align=3, name=None, ltr=False, back=None,
              section=AC_DETAIL, border=None):
        c = self.ctl(LABEL, x, y, w, h, section=section, name=name, Caption=caption, FontName=FONT, FontSize=size,
                     FontWeight=700, ForeColor=rgb(color), TextAlign=align, BackStyle=1 if back else 0,
                     BorderStyle=1 if border else 0)
        if back:
            c.BackColor = rgb(back)
        if border:
            c.BorderColor = rgb(border)
        c.ReadingOrder = 1 if ltr else 2
        return c

    def button(self, x, y, w, h, caption, color, name):
        return self.ctl(BUTTON, x, y, w, h, name=name, Caption=caption, FontName=FONT, FontSize=11, FontWeight=700,
                        ForeColor=rgb(WHITE), UseTheme=True, BackColor=rgb(color), HoverColor=rgb(color),
                        PressedColor=rgb(GREEN_DARK), BorderColor=rgb(color), OnClick="[Event Procedure]")


def save_as(app, obj_type: int, current: str, target: str) -> None:
    app.DoCmd.Save(obj_type, current)
    app.DoCmd.Close(obj_type, current, AC_SAVE_YES)
    if current != target:
        app.DoCmd.Rename(target, obj_type, current)


def add_code(module, code: str) -> None:
    existing = module.Lines(1, module.CountOfLines) if module.CountOfLines else ""
    lines = []
    for line in code.splitlines():
        if line.strip().lower() in ("option compare database", "option explicit") and line.strip().lower() in \
                existing.lower():
            continue
        lines.append(line)
    if "option explicit" not in existing.lower():
        lines.insert(0, "Option Explicit")
    module.AddFromString("\r\n".join(lines))


# =====================================================================================================
def build_subform(app) -> None:
    frm = app.CreateForm()
    name = frm.Name
    app.DoCmd.RunCommand(AC_CMD_FORM_HDR_FTR)
    total_w = sum(c[2] for c in PROFIT_COLUMNS)
    frm.Caption = "أرباح المشاريع"
    frm.DefaultView = 1
    frm.RecordSelectors = False
    frm.NavigationButtons = False
    frm.DividingLines = False
    frm.ScrollBars = 2
    frm.AllowAdditions = False
    frm.AllowDeletions = False
    frm.AllowEdits = False
    frm.AllowFilters = False
    frm.Width = px(total_w)
    frm.Section(AC_HEADER).Height = px(28)
    frm.Section(AC_HEADER).BackColor = rgb(GREEN)
    frm.Section(AC_FOOTER).Height = 0
    frm.Section(AC_DETAIL).Height = px(23)
    frm.Section(AC_DETAIL).BackColor = rgb(CARD)
    frm.Section(AC_DETAIL).AlternateBackColor = rgb("#F1F5F9")
    b = Builder(app, name)
    x = total_w
    for field, title, width, numeric in PROFIT_COLUMNS:
        x -= width
        b.label(x, 2, width, 24, title, size=10, color=WHITE, align=2, section=AC_HEADER, name=f"lblH_{field}")
        t = b.ctl(TEXTBOX, x, 1, width, 21, name=f"txt_{field}", ControlSource=field, FontName=FONT, FontSize=10,
                  FontWeight=700, ForeColor=rgb(TEXT), BackStyle=0, BorderStyle=0, SpecialEffect=0, Locked=True,
                  TabStop=False, TextAlign=1 if numeric else (2 if field == "NumberPices" else 3))
        t.ReadingOrder = 1 if numeric else 2
        if numeric:
            t.Format = "#,##0;-#,##0;0"
        if field == "safi":
            t.ForeColor = rgb(GREEN)
            cond = t.FormatConditions.Add(0, 5, "0")       # acFieldValue, acLessThan
            cond.ForeColor = rgb(RED)
    save_as(app, AC_FORM, name, SUB)


def build_report(app) -> None:
    rpt = app.CreateReport()
    name = rpt.Name
    rpt.Caption = "لوحة المؤشرات - داشبورد 1"
    try:
        rpt.Section(AC_PAGE_HEADER).Height = 0
        rpt.Section(AC_PAGE_FOOTER).Height = 0
    except Exception:  # noqa: BLE001 - قد لا يكون للتقرير رأس/تذييل صفحة
        pass
    # إعداد الصفحة (A4 أفقي، هوامش 0.6 سم) يُطبَّق أيضًا في حدث فتح التقرير (RDashboard1Print.vba).
    rpt.UseDefaultPrinter = True
    printer = app.Reports(name).Printer
    printer.PaperSize = 9            # A4
    printer.Orientation = 2          # أفقي
    for side in ("TopMargin", "BottomMargin", "LeftMargin", "RightMargin"):
        setattr(printer, side, 340)
    width_tw, height_tw = 16000, 11000
    rpt.Width = width_tw
    rpt.Section(AC_DETAIL).Height = height_tw
    img = app.CreateReportControl(name, IMAGE, AC_DETAIL, "", "", 0, 0, width_tw, height_tw)
    img.Name = "imgShot"
    img.SizeMode = 3                 # تكبير مع الحفاظ على النسبة
    img.PictureType = 1              # مرتبطة
    img.BorderStyle = 0
    img.PictureAlignment = 2         # الوسط
    rpt.HasModule = True
    add_code(rpt.Module, (HERE / "RDashboard1Print.vba").read_text(encoding="utf-8"))
    save_as(app, AC_REPORT, name, REPORT)


def build_main(app) -> None:
    frm = app.CreateForm()
    name = frm.Name
    frm.Caption = "لوحة المؤشرات - داشبورد 1"
    frm.PopUp = True
    frm.Modal = False
    frm.AutoCenter = True
    frm.AutoResize = True
    frm.RecordSelectors = False
    frm.NavigationButtons = False
    frm.DividingLines = False
    frm.ScrollBars = 3
    frm.BorderStyle = 2
    frm.MinMaxButtons = 3
    frm.AllowDatasheetView = False
    frm.Width = px(W)
    frm.Section(AC_DETAIL).Height = px(H)
    frm.Section(AC_DETAIL).BackColor = rgb(BG)
    frm.OnLoad = "[Event Procedure]"
    b = Builder(app, name)

    # ---- الشريط العلوي الأخضر ----
    b.rect(M, Y_HDR, CW, H_HDR, GREEN, name="boxHeader")
    b.label(RIGHT - 262, Y_HDR + 7, 250, 34, "لوحة المؤشرات", size=18, color=WHITE, name="lblTitle")
    b.label(RIGHT - 372, Y_HDR + 10, 100, 28, "داشبورد 1", size=11, color=WHITE, align=2, name="lblChip",
            border=WHITE)
    b.label(RIGHT - 462, Y_HDR + 12, 80, 26, "المشروع", size=12, color=WHITE, name="lblProject")
    combo = b.ctl(COMBO, RIGHT - 770, Y_HDR + 11, 300, 27, name="cboProject", FontName=FONT, FontSize=11,
                  FontWeight=700, ForeColor=rgb(TEXT), BackColor=rgb(WHITE), BorderStyle=0, SpecialEffect=0,
                  TextAlign=3, RowSourceType="Table/Query",
                  RowSource=("SELECT TOP 1 0 AS id, 'كلّ المشاريع' AS ProjectTitle, -1 AS ord FROM [tb-Shopes] "
                             "UNION ALL SELECT id, NameTProject, NumberPices FROM [tb-Shopes] ORDER BY 3, 1"),
                  ColumnCount=2, BoundColumn=1, ColumnWidths=f"0;{px(300)}", ListWidth=px(320), ListRows=20,
                  LimitToList=True, AutoExpand=True, DefaultValue="0", AfterUpdate="[Event Procedure]",
                  ControlTipText="اكتب جزءًا من اسم المشروع أو اختره من القائمة")
    combo.ReadingOrder = 2
    b.ctl(BUTTON, RIGHT - 806, Y_HDR + 11, 30, 27, name="cmdClearProject", Caption="×", FontName=FONT,
          FontSize=12, FontWeight=700, ForeColor=rgb(TEXT), UseTheme=True, BackColor=rgb("#F3F4F6"),
          HoverColor=rgb("#E5E7EB"), PressedColor=rgb("#D1D5DB"), BorderColor=rgb("#F3F4F6"),
          OnClick="[Event Procedure]", ControlTipText="كلّ المشاريع")
    b.label(M + 236, Y_HDR + 12, 230, 26, "", size=11, color=WHITE, name="lblUser", border=WHITE, align=2)
    b.label(M + 12, Y_HDR + 12, 214, 26, "", size=11, color=WHITE, name="lblClock", border=WHITE, align=2)

    # ---- شريط الفترة والأزرار ----
    b.rect(M, Y_BAR, CW, H_BAR, CARD, border=BORDER, name="boxBar")
    b.label(RIGHT - 70, Y_BAR + 9, 60, 24, "الفترة", size=12, name="lblPeriod")
    frame_w = 4 * 90 + 3 * 6 + 8
    frame_x = RIGHT - 78 - frame_w
    b.ctl(OPTGROUP, frame_x, Y_BAR + 3, frame_w, 36, name="fraPeriod", BorderStyle=0, BackStyle=0,
          DefaultValue="1", AfterUpdate="[Event Procedure]")
    for i, title in enumerate(("الكلّ", "هذه السنة", "هذا الشهر", "فترة محدّدة")):
        tx = frame_x + frame_w - 4 - (i + 1) * 90 - i * 6
        b.ctl(TOGGLE, tx, Y_BAR + 6, 90, 30, parent="fraPeriod", name=f"tglPeriod{i + 1}", OptionValue=i + 1,
              Caption=title, FontName=FONT, FontSize=11, FontWeight=700, UseTheme=True, BackColor=rgb("#F3F4F6"),
              ForeColor=rgb(TEXT), HoverColor=rgb("#E5E7EB"), PressedColor=rgb(GREEN),
              PressedForeColor=rgb(WHITE), BorderColor=rgb("#D1D5DB"))
    x = frame_x - 8 - 30
    b.label(x, Y_BAR + 9, 30, 24, "من", size=12, name="lblFrom")
    x -= 4 + 120
    date_props = dict(FontName=FONT, FontSize=11, FontWeight=700, ForeColor=rgb(TEXT), Format="Short Date",
                      ShowDatePicker=1, BorderStyle=1, BorderColor=rgb("#D1D5DB"), SpecialEffect=0, TextAlign=2,
                      AfterUpdate="[Event Procedure]")
    b.ctl(TEXTBOX, x, Y_BAR + 7, 120, 28, name="txtFrom", **date_props)
    x -= 8 + 30
    b.label(x, Y_BAR + 9, 30, 24, "إلى", size=12, name="lblTo")
    x -= 4 + 120
    b.ctl(TEXTBOX, x, Y_BAR + 7, 120, 28, name="txtTo", **date_props)
    b.button(M + 286, Y_BAR + 5, 96, 32, "تحديث", GREEN, "cmdRefresh")
    b.button(M + 184, Y_BAR + 5, 96, 32, "طباعة", "#0F766E", "cmdPrint")
    b.button(M + 96, Y_BAR + 5, 82, 32, "PDF", "#2563EB", "cmdPdf")
    b.button(M + 8, Y_BAR + 5, 82, 32, "خروج", "#374151", "cmdClose")

    # ---- البطاقات الثماني ----
    cols4 = columns(4)
    for i, (title, color) in enumerate(TILES, start=1):
        cx, cw = cols4[(i - 1) % 4]
        cy = Y_T1 if i <= 4 else Y_T2
        b.rect(cx, cy, cw, H_TILE, color, name=f"boxTile{i}")
        b.label(cx + 12, cy + 7, cw - 24, 24, title, size=13, color=WHITE, name=f"lblTitle{i}")
        b.label(cx + 12, cy + 30, cw - 24, 36, "0", size=22, color=WHITE, name=f"lblVal{i}", ltr=True)
        b.label(cx + 12, cy + 64, cw - 24, 20, "", size=10, color=WHITE, name=f"lblSub{i}")

    # ---- الإجماليات الأربعة ----
    for i, ((title, color), (cx, cw)) in enumerate(zip(TOTALS, cols4), start=1):
        b.rect(cx, Y_TOT, cw, H_TOT, CARD, border=BORDER, name=f"boxTot{i}")
        b.rect(cx + cw - 5, Y_TOT, 5, H_TOT, color, name=f"boxTotStrip{i}")
        b.label(cx + cw * 0.42, Y_TOT + 5, cw * 0.58 - 14, 22, title, size=11, color="#374151", name=f"lblTot{i}")
        b.label(cx + cw * 0.42, Y_TOT + 27, cw * 0.58 - 14, 19, "", size=10, color=MUTED, name=f"lblTotSub{i}")
        b.label(cx + 10, Y_TOT + 8, cw * 0.42, 34, "0", size=18, color=color, align=1, name=f"lblTotVal{i}",
                ltr=True)

    # ---- الأعداد الخمسة ----
    for i, (title, (cx, cw)) in enumerate(zip(COUNTS, columns(5)), start=1):
        b.rect(cx, Y_CNT, cw, H_CNT, CARD, border=BORDER, name=f"boxCnt{i}")
        b.label(cx + 70, Y_CNT + 6, cw - 82, 22, title, size=11, color="#374151", name=f"lblCnt{i}")
        b.label(cx + 70, Y_CNT + 31, cw - 82, 20, "", size=10, color=TEXT, name=f"lblCntSub{i}")
        b.label(cx + 10, Y_CNT + 8, 80, 38, "0", size=20, color=GREEN_DARK, align=1, name=f"lblCntVal{i}",
                ltr=True)

    # ---- أرباح المشاريع ----
    px0 = RIGHT - PROFIT_W
    b.rect(px0, Y_LOW, PROFIT_W, H_LOW, CARD, border=BORDER, name="boxProfit")
    b.label(RIGHT - 230, Y_LOW + 7, 218, 26, "أرباح المشاريع", size=13, color=GREEN_DARK, name="lblProfitTitle")
    b.label(px0 + 12, Y_LOW + 9, 300, 22, "", size=10, color=MUTED, align=1, name="lblProfitHint")
    sub = b.ctl(SUBFORM, px0 + 8, Y_LOW + 36, PROFIT_W - 16, H_LOW - 44, name="subProfit", BorderStyle=0)
    sub.SourceObject = f"Form.{SUB}"

    # ---- الإيداعات والمسحوبات ----
    b.rect(M, Y_LOW, BARS_W, H_LOW, CARD, border=BORDER, name="boxBars")
    b.label(M + BARS_W - 262, Y_LOW + 7, 250, 26, "الإيداعات والمسحوبات", size=13, color=GREEN_DARK,
            name="lblBarsTitle")
    b.label(M + 12, Y_LOW + 9, 160, 22, "", size=10, color=MUTED, align=1, name="lblBarsHint")
    lx = M + BARS_W - 26
    b.label(lx, Y_LOW + 40, 12, 12, "", back=GREEN, name="lblLegD")
    b.label(lx - 84, Y_LOW + 35, 80, 22, "الإيداعات", size=10, color=TEXT, name="lblLegDText")
    b.label(lx - 104, Y_LOW + 40, 12, 12, "", back=RED, name="lblLegW")
    b.label(lx - 192, Y_LOW + 35, 84, 22, "المسحوبات", size=10, color=TEXT, name="lblLegWText")
    b.ctl(LINE, CH_LEFT, CH_BASE, CH_RIGHT - CH_LEFT, 0, name="linBase", BorderColor=rgb("#CBD5E1"))
    for i in range(12):
        b.label(CH_LEFT, CH_TOP, 10, 10, "", back=GREEN, name=f"lblBarD{i}")
        b.label(CH_LEFT, CH_TOP, 10, 10, "", back=RED, name=f"lblBarW{i}")
        b.label(CH_LEFT, CH_BASE + 4, 30, 20, "", size=8, color=MUTED, align=2, name=f"lblMon{i}")

    frm.HasModule = True
    code = (HERE / "FDashboard1.vba").read_text(encoding="utf-8")
    consts = (f"Private Const CH_LEFT As Long = {px(CH_LEFT)}\r\n"
              f"Private Const CH_RIGHT As Long = {px(CH_RIGHT)}\r\n"
              f"Private Const CH_TOP As Long = {px(CH_TOP)}\r\n"
              f"Private Const CH_BASE As Long = {px(CH_BASE)}")
    add_code(frm.Module, code.replace("'@@CHART_CONSTANTS@@", consts))
    save_as(app, AC_FORM, name, FORM)


def delete_existing(app) -> None:
    for obj_type, obj in ((AC_FORM, FORM), (AC_FORM, SUB), (AC_REPORT, REPORT)):
        try:
            app.DoCmd.DeleteObject(obj_type, obj)
        except Exception:  # noqa: BLE001 - غير موجود
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True, help="مسار ملف الأكسس الأمامي (AH01.accdb)")
    ap.add_argument("--visible", action="store_true", help="إظهار نافذة الأكسس أثناء البناء")
    args = ap.parse_args()
    db = Path(args.db).resolve()
    if not db.exists():
        print(f"الملف غير موجود: {db}")
        return 2
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Access.Application")
    try:
        app.Visible = bool(args.visible)
        app.OpenCurrentDatabase(str(db), False)
        refs = [r.Name for r in app.References]
        print("المراجع:", ", ".join(refs))
        if "stdole" not in refs:
            print("تنبيه: مرجع OLE Automation (stdole) غير موجود — يُضاف.")
            app.References.AddFromGuid("{00020430-0000-0000-C000-000000000046}", 2, 0)
        delete_existing(app)
        build_subform(app)
        build_report(app)
        build_main(app)
        print("تمّ: ", FORM, SUB, REPORT)
    finally:
        try:
            app.CloseCurrentDatabase()
        finally:
            app.Quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
