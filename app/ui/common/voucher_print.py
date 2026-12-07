"""قالب طباعة «سند الصرف» بـHTML — **بتصميم تقرير الأكسس ``sanadSup`` بالضبط** (قرار المستخدم 2026-12-02، وأعاده 2026-12-07).

نُقلت مواضع العناصر ومقاساتها وخطّها من التقرير نفسه (``Rev2\\AH01.accdb``، قراءة على نسخة)، وطوبقت بتصدير الأكسس
PDF للسند نفسه: A4 طولي، وكلّ عنصر في موضعه بالنقطة = ‎40.5 + Left/20‎ أفقيًّا و‎17.5 + Top/20‎ رأسيًّا (Left/Top بالـtwip
كما في التقرير)، وخطّ Calibri عريض 10، وإطار منقّط، وكلّ بند في مستطيل بحدّ أسود 1pt: العنوان العربي يمينه والإنجليزي يساره.

```
 ┌·························································································┐
 : برايتن للتجارة والمقاولات + تليفون…            BARYTON TRADING CONTRACTING + Tel…     :
 :                                  ┌ NO:   43 ┐                                          :
 : ┌ Amount :  2,000.00  المبلغ: ┐ ┌ Payment Voucher / سندصرف ┐ ┌ Date:  01-09-2025  التاريخ: ┐ :
 : ┌ Paid To:                                        راتب فورمان …          دفعنا الى : ┐ :
 : ┌ The Sum QRs:                                    ألفان ريال قطرى لا غير    المبلغ : ┐ :
 : ┌ Bank :            مسحوباَ على : ┐    ┌ Cash/cheque:      نقدا       نقدا / شيك : ┐ :
 : ┌ FOR:                                             عن شهر 8-2025   وذلك عبارة عن : ┐ :
 :   Receiver_____:المستلم                   Accounts/Management____/الحسابات/الادارة  :
 └·························································································┘
```

**الترويسة نصّ التقرير الثابت نفسه** (قرار المستخدم 2026-12-07: «نفس الهيدر، نفس البيانات») كما يطبعه الأكسس — لا من
``biz.company_info`` (فيه بيانات أخرى منقولة من جدول الأكسس ``tb-Shopes``). وما يُلغى في نافذة «ما الذي يظهر في الطباعة؟»
تبقى خانته فارغة في مكانها (كالورقة المطبوعة)، والتوقيعات تُخفى كلّها.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from app.ui.common.invoice_print import esc

X0, Y0 = 40.5, 17.5                 # أصل التقرير على الصفحة بالنقطة (من تصدير الأكسس PDF)
FONT = "Calibri, 'Segoe UI', Arial, sans-serif"

# الترويسة كما يطبعها تقرير الأكسس (Label118 يمينًا وLabel119 يسارًا)؛ و«&» في التصميم لا يظهر في طباعة الأكسس.
HEADER_LINES_AR = ("برايتن للتجارة والمقاولات", "تليفون:77744000-فاكس:44110023-ص.ب:60961الدوحة-قطر")
HEADER_LINES_EN = ("BARYTON TRADING CONTRACTING", "Tel:77744000-fax:44110023-P.X60961Doha-qaar")

# مستطيلات البنود: (Left, Top, Width, Height) بالـtwip، والعنوان العربي (يمين) والإنجليزي (يسار) — من التقرير، والنصّ
# كما يظهر في طباعة الأكسس فعلًا (تختفي فيها نقطتا «دفعنا الى» و«المبلغ» و«وذلك عبارة عن» لاتجاه النصّ).
LABEL_BOXES = (
    ((7056, 2304, 3600, 576), "التاريخ:", "Date:"),
    ((144, 2304, 3600, 576), "المبلغ:", "Amount :"),
    ((144, 3000, 10512, 576), "دفعنا الى", "Paid To:"),
    ((144, 3696, 10512, 576), "المبلغ", "The Sum QRs:"),
    ((6048, 4464, 4608, 576), "نقدا / شيك:", "Cash/cheque:"),
    ((144, 4464, 5472, 576), "مسحوباَ على:", "Bank :"),
    ((144, 5184, 10512, 576), "وذلك عبارة عن", "FOR:"),
)
# خانات القيم: المفتاح، والمستطيل، والمحاذاة (TextAlign في التقرير: 2 وسط، 3 يمين).
VALUE_BOXES = (
    ("number", (5084, 1670, 1152, 288), "center"),
    ("date", (7776, 2376, 2160, 288), "center"),
    ("amount", (1152, 2376, 1872, 288), "center"),
    ("paid_to", (1152, 3072, 8640, 288), "right"),
    ("words", (1728, 3768, 8064, 408), "right"),
    ("method", (7632, 4536, 2016, 288), "center"),
    ("drawn_on", (1152, 4536, 3312, 288), "center"),
    ("description", (1158, 5256, 8058, 408), "right"),
)
FRAME = (0, 576, 10728, 6048)                       # Box120: إطار منقّط
TITLE_BOX = (3888, 2304, 3024, 576)                 # Label121
NO_BOX = (4608, 1584, 1728, 432)                    # Label122
HEADER_AR = (5760, 720, 4752, 576)                  # Label118 (يمين)
HEADER_EN = (144, 720, 4752, 576)                   # Label119 (يسار)
SIGNATURE = (144, 5880, 10512, 576)                 # Label138

VOUCHER_CSS = f"""
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: #fff; }}
body {{ font-family: {FONT}; font-weight: bold; font-size: 10pt; color: #000; }}
.pg {{ position: relative; width: 595pt; height: 400pt; }}
.a {{ position: absolute; overflow: hidden; white-space: nowrap; line-height: 10pt; }}
.frame {{ border: 1pt dotted #000; }}
.box {{ border: 1pt solid #000; display: flex; justify-content: space-between; direction: rtl; padding: 6.4pt 1pt 0 8pt; }}
.box .en {{ direction: ltr; }}
.ttl {{ border: 1pt solid #000; text-align: center; padding-top: 6.4pt; }}
.no {{ border: 1pt solid #000; direction: ltr; text-align: left; padding: 6pt 0 0 1.4pt; }}
.v {{ padding-top: 3.4pt; }}
.v.center {{ text-align: center; }}
.v.right {{ text-align: right; direction: rtl; white-space: normal; }}
.hd {{ line-height: 12.1pt; padding-top: 3.2pt; }}
.hd.ar {{ direction: rtl; text-align: right; }}
.hd.en {{ direction: ltr; text-align: left; padding-left: 0.8pt; }}
.sig {{ direction: rtl; padding-top: 1pt; }}
.sig .ln {{ display: inline-block; border-bottom: 1.2pt solid #000; height: 7pt; margin: 0 1pt; }}
"""


def _rect(box: tuple[int, int, int, int]) -> str:
    """موضع العنصر ومقاسه بالنقطة من قيم التقرير بالـtwip (Left, Top, Width, Height)."""
    left, top, width, height = box
    return (f"left:{X0 + left / 20:.2f}pt;top:{Y0 + top / 20:.2f}pt;"
            f"width:{width / 20 + 1:.2f}pt;height:{height / 20 + 1:.2f}pt")


@dataclass
class VoucherPrint:
    """ما يحتاجه القالب (نصوص جاهزة)؛ ``None`` = خانة فارغة (أُلغيت في نافذة الاختيار)."""

    number: str
    amount: str
    footer_title: str                                    # «سند صرف رقم 85» (عنوان الملفّ)
    title: str = "سند صرف"
    company_lines_ar: list[str] = field(default_factory=lambda: list(HEADER_LINES_AR))   # الترويسة اليمنى
    company_lines_en: list[str] = field(default_factory=lambda: list(HEADER_LINES_EN))   # الترويسة اليسرى
    date: str | None = None
    paid_to: str | None = None
    method: str | None = None                            # «نقدا» / «شيك»
    drawn_on: str | None = None                          # «مسحوبًا على» (للشيك)
    words: str | None = None
    description: str | None = None
    signatures: bool = True
    show_number: bool = True
    printed_by: str = ""
    printed_at: dt.datetime | None = None


def build_voucher_html(doc: VoucherPrint) -> str:
    values = {"number": doc.number if doc.show_number else "", "date": doc.date, "amount": doc.amount,
              "paid_to": doc.paid_to, "words": doc.words, "method": doc.method, "drawn_on": doc.drawn_on,
              "description": doc.description}
    parts = [
        f"<div class='a frame' style='{_rect(FRAME)}'></div>",
        f"<div class='a hd ar' style='{_rect(HEADER_AR)}'>{'<br>'.join(esc(t) for t in doc.company_lines_ar)}</div>",
        f"<div class='a hd en' style='{_rect(HEADER_EN)}'>{'<br>'.join(esc(t) for t in doc.company_lines_en)}</div>",
        f"<div class='a no' style='{_rect(NO_BOX)}'> NO:</div>",
        f"<div class='a ttl' style='{_rect(TITLE_BOX)}'>سندصرف / Payment Voucher</div>",
    ]
    for box, arabic, english in LABEL_BOXES:
        parts.append(f"<div class='a box' style='{_rect(box)}'><span>{esc(arabic)}</span>"
                     f"<span class=en>{esc(english)}</span></div>")
    for key, box, align in VALUE_BOXES:
        text = values.get(key)
        if text:
            parts.append(f"<div class='a v {align}' style='{_rect(box)}'>{esc(text)}</div>")
    if doc.signatures:
        # خطّا التوقيع بطولهما في الأكسس (24.7pt و23.3pt)، و«المستلم» ينتهي عند 167.3pt (407pt من يمين السطر)
        line = "<span class=ln style='width:{}pt'></span>"
        parts.append(
            f"<div class='a sig' style='{_rect(SIGNATURE)}'>"
            f"<span style='position:absolute;right:0'>الحسابات/الادارة/{line.format(24.7)}"
            f"<span dir=ltr>Accounts/Management</span></span>"
            f"<span style='position:absolute;right:407pt'>المستلم:{line.format(23.3)}<span dir=ltr>Receiver</span>"
            f"</span></div>")
    return (f"<!doctype html><html lang=ar dir=rtl><head><meta charset=utf-8><title>{esc(doc.footer_title)}</title>"
            f"<style>{VOUCHER_CSS}</style></head><body><div class=pg>{''.join(parts)}</div></body></html>")


__all__ = ["VoucherPrint", "build_voucher_html"]
