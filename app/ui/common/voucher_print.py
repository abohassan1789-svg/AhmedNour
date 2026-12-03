"""قالب طباعة «سند الصرف» بـHTML — التصميم 2 «كحلي ومرجاني» (اختيار المستخدم، 2026-12-03، المرحلة 9-ب).

بالمظهر نفسه الذي في ``invoice_print.py`` (الترويسة الكحلية والشارة المرجانية والخانات) لكنّه **سند لا جدول بنود فيه**:

```
 ┌ ترويسة كحلية: [شعار] سند صرف · اسم الشركة — Payment Voucher ·········· [ رقم N ] ┐
 └ شريط مرجاني ─────────────────────────────────────────────────────────────────┘
   [التاريخ]  [دفعنا إلى]  [نقدًا / شيك]
   ┌ المبلغ ·································································· 30,000.00 ┐
   المبلغ كتابةً: …
   [مسحوبًا على] (للشيك فقط)   [وذلك عبارة عن]
   ─────────────                 ─────────────
   الحسابات / الإدارة               المستلم
```

يستعمل CSS الفواتير وشعارها وتذييلها (``@page``) نفسها، ويُحوَّل إلى PDF بـ``html_print``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from app.ui.common.invoice_print import BRAND, CSS, _css_string, cell_text, esc, logo_uri, stamp

VOUCHER_CSS = """
.v { padding: 8mm 10mm 0; }
.v .g { display: grid; gap: 10px; margin-bottom: 12px; }
.v .g > div, .v .wd { border: 1px solid #D6DEE8; border-top: 3px solid #FF6B57; border-radius: 8px; padding: 8px 12px;
  break-inside: avoid; overflow-wrap: anywhere; }
.v .g span, .v .wd span { display: block; font-size: 10px; color: #64748B; }
.v .wd { border-top: 1px solid #D6DEE8; border-right: 4px solid #FF6B57; margin-bottom: 12px; font-size: 14px; }
.v .amt { background: #FF6B57; color: #fff; border-radius: 10px; padding: 12px 22px; font-size: 26px; font-weight: 900;
  display: flex; justify-content: space-between; margin-bottom: 12px; break-inside: avoid; }
.v .sig { display: flex; justify-content: space-between; margin-top: 16mm; color: #64748B; font-size: 12px; break-inside: avoid; }
.v .sig div { border-top: 1px solid #94A3B8; width: 220px; padding-top: 6px; text-align: center; }
"""


@dataclass
class VoucherPrint:
    """ما يحتاجه القالب: الرقم والتاريخ والمستلم والمبلغ وطريقة الدفع (نصوص جاهزة)."""

    number: str
    amount: str
    footer_title: str                                    # «سند صرف رقم 85» (في تذييل الصفحة)
    title: str = "سند صرف"
    company: str = ""                                    # اسم الشركة (تحت العنوان)
    date: str | None = None
    paid_to: str | None = None
    method: str | None = None                            # «نقدا» / «شيك»
    drawn_on: str | None = None                          # «مسحوبًا على» (للشيك فقط)
    words: str | None = None
    description: str | None = None
    signatures: bool = True
    show_number: bool = True
    printed_by: str = ""
    printed_at: dt.datetime | None = None
    brand: str = BRAND
    extra: list[tuple[str, str]] = field(default_factory=list)


def build_voucher_html(doc: VoucherPrint) -> str:
    when = doc.printed_at or dt.datetime.now()
    footer = f"طُبع بواسطة: {doc.printed_by} — {stamp(when)}  |  {doc.brand} — {doc.footer_title}  |  صفحة "
    logo = logo_uri()
    img = f"<img src='{logo}' alt=''>" if logo else ""
    subtitle = " — ".join(part for part in (esc(doc.company), "Payment Voucher") if part)
    badge = f"<div class=no>رقم {esc(doc.number)}</div>" if doc.show_number else ""
    head = (f"<div class=hd>{img}<div><h1>{esc(doc.title)}</h1><small>{subtitle}</small></div>"
            f"<div class=sp></div>{badge}</div>")

    top = [("التاريخ", doc.date), ("دفعنا إلى", doc.paid_to), ("نقدًا / شيك", doc.method)]
    top = [(label, value) for label, value in top if value is not None]
    parts = []
    if top:
        cells = "".join(f"<div><span>{esc(label)}</span>{esc(cell_text(value))}</div>" for label, value in top)
        parts.append(f"<div class=g style='grid-template-columns:repeat({len(top)},1fr)'>{cells}</div>")
    parts.append(f"<div class=amt><span>المبلغ</span><span>{esc(doc.amount)}</span></div>")
    if doc.words:
        parts.append(f"<div class=wd><span>المبلغ كتابةً</span>{esc(doc.words)}</div>")
    bottom = [("مسحوبًا على", doc.drawn_on), ("وذلك عبارة عن", doc.description)]
    bottom = [(label, value) for label, value in bottom if value]
    if bottom:
        cells = "".join(f"<div><span>{esc(label)}</span>{esc(value)}</div>" for label, value in bottom)
        widths = "1fr 2fr" if len(bottom) == 2 else "1fr"
        parts.append(f"<div class=g style='grid-template-columns:{widths}'>{cells}</div>")
    if doc.signatures:
        parts.append("<div class=sig><div>الحسابات / الإدارة</div><div>المستلم</div></div>")
    css = (CSS + VOUCHER_CSS).replace("{FOOTER}", _css_string(footer))
    return (f"<!doctype html><html lang=ar dir=rtl><head><meta charset=utf-8><title>{esc(doc.footer_title)}</title>"
            f"<style>{css}</style></head><body>{head}<div class=v>{''.join(parts)}</div></body></html>")


__all__ = ["VoucherPrint", "build_voucher_html"]
