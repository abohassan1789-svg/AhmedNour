"""اختبارات طباعة فاتورة الشراء بـHTML (المرحلة 9-ب — التصميم «كحلي ومرجاني»):

* نافذة «ما الذي يظهر في الطباعة؟»: الكلّ محدَّد افتراضيًّا، و«تحديد الكل/إلغاء الكل»، وحفظ الاختيار لكلّ مستخدم وعودته،
  و«م» والإجمالى مقفلان.
* الـHTML الناتج: المحتوى والترتيب والأرقام، وإخفاء خانة أو عمود.
* التحويل إلى PDF (Chromium): صفحة واحدة، وصفحات متعدّدة برأس جدول متكرّر وتذييل «صفحة x من y»، والإجمالي لا يبقى وحده.
* الشاشة: «طباعة» تفتح النافذة ثم تنفّذ المعاينة / حفظ PDF / الطباعة.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.ui.common import html_print, print_choices
from app.ui.common.invoice_print import InvoicePrint, PrintCol, build_invoice_html
from app.ui.common.print_choices import PDF, PREVIEW, PRINT, PrintChoiceDialog, PrintChoices
from app.ui.screens import purchase_invoice_screen as pis
from tests.test_purchase_invoice_screen import SEED, env, make_screen  # noqa: F401  (fixture env)


@pytest.fixture(autouse=True)
def prefs(monkeypatch, tmp_path):
    """ملفّ اختيارات الطباعة في مجلّد مؤقّت (لا نمسّ ملفّ المستخدم الحقيقي)."""
    monkeypatch.setattr(print_choices, "choices_path", lambda: tmp_path / "print_choices.json")
    return tmp_path / "print_choices.json"


def choices(user="admin") -> PrintChoices:
    return PrintChoices("purchase_invoice", user, pis.PRINT_SECTIONS)


# ---- النافذة --------------------------------------------------------------------
def test_dialog_all_checked_by_default(qapp):
    dialog = PrintChoiceDialog(choices(), subtitle="فاتورة شراء رقم 36")
    assert len(dialog.boxes) == 8 + 9
    assert all(box.isChecked() for box in dialog.boxes.values())
    assert [s.title for s in pis.PRINT_SECTIONS] == ["بيانات الفاتورة", "أعمدة البنود"]
    assert {b.text() for b in dialog.boxes.values()} >= {"رقم الفاتورة", "المبلغ بالحروف", "ملاحظات البند", "سعر الشراء"}
    # «م» والإجمالى مقفلان (ظاهران دائمًا)
    assert not dialog.boxes["col_seq"].isEnabled() and not dialog.boxes["col_total"].isEnabled()
    assert dialog.boxes["invoice_no"].isEnabled()
    for text in ("👁 معاينة", "🖨 طباعة", "📄 حفظ PDF", "إلغاء"):
        assert text in {dialog.preview_button.text(), dialog.print_button.text(), dialog.pdf_button.text(),
                        dialog.cancel_button.text()}


def test_select_all_and_clear_all_per_section(qapp):
    dialog = PrintChoiceDialog(choices())
    dialog.set_section("columns", False)
    assert not dialog.boxes["col_item_name"].isChecked() and not dialog.boxes["col_notes"].isChecked()
    assert dialog.boxes["col_seq"].isChecked() and dialog.boxes["col_total"].isChecked()    # المقفلان يبقيان
    assert dialog.boxes["supplier"].isChecked()                                              # القسم الآخر لم يتأثّر
    dialog.set_section("fields", False)
    assert not any(dialog.boxes[k].isChecked() for k in ("invoice_no", "invoice_date", "supplier", "words"))
    dialog.set_section("columns", True)
    dialog.set_section("fields", True)
    assert all(box.isChecked() for box in dialog.boxes.values())


def test_choice_saved_per_user_and_restored(qapp, prefs):
    dialog = PrintChoiceDialog(choices())
    dialog.boxes["col_project_name"].setChecked(False)
    dialog.boxes["words"].setChecked(False)
    dialog.preview_button.click()
    assert dialog.action == PREVIEW and prefs.exists()
    again = PrintChoiceDialog(choices())                                  # المستخدم نفسه: يعود اختياره
    assert not again.boxes["col_project_name"].isChecked() and not again.boxes["words"].isChecked()
    assert again.boxes["col_item_name"].isChecked()
    other = PrintChoiceDialog(choices("ahmed"))                           # مستخدم آخر: الكلّ محدَّد
    assert all(box.isChecked() for box in other.boxes.values())
    again.set_section("columns", True)
    again.set_section("fields", True)
    again.print_button.click()
    assert again.action == PRINT and choices().hidden == set()            # الرجوع للكلّ يمسح المحفوظ
    third = PrintChoiceDialog(choices())
    third.pdf_button.click()
    assert third.action == PDF


def test_cancel_keeps_nothing(qapp, prefs):
    dialog = PrintChoiceDialog(choices())
    dialog.boxes["notes"].setChecked(False)
    dialog.cancel_button.click()
    assert dialog.action is None and not prefs.exists()


def test_new_items_default_shown_and_locked_never_hidden(prefs):
    prefs.write_text('{"admin|purchase_invoice": {"hidden": ["col_notes", "col_seq", "غير_موجود"]}}', encoding="utf-8")
    loaded = choices()
    assert loaded.hidden == {"col_notes"}                                 # المقفل والمجهول يُتجاهلان
    assert not loaded.shown("col_notes") and loaded.shown("col_seq") and loaded.shown("words")


# ---- الـHTML --------------------------------------------------------------------
def test_html_content_and_order(env):
    screen = make_screen(env)
    screen.go_next()                                                     # فاتورة رقم 28 (3 بنود = 3,300)
    assert screen.current_record["invoice_no"] == 28
    page = screen.print_html()
    assert "<html lang=ar dir=rtl>" in page and "فاتورة شراء" in page and "رقم 28" in page
    assert "04/02/2026" in page and "A-H CODE" in page
    for text in ("شيرخان بكستانى", "مشتريات", "أجل", "0.00"):
        assert text in page
    order = [page.index(t) for t in ("<div class=hd>", "اسم المورد", "<thead>", "رمل حكومة", "اجرة تريلا", "رمل بلاستر",
                                     "إجمالى الفاتورة", "المبلغ بالحروف")]
    assert order == sorted(order)
    assert page.count("<tr><td class=c>") == 3                          # ثلاثة بنود
    assert "1,000.00" in page and "1,400.00" in page and "3,300.00" in page      # السعر والإجمالى والإجمالي العامّ
    heads = ["م", "الصنف", "الكمية", "سعر الشراء", "الإجمالى", "المشروع", "العميل", "الوحدة", "ملاحظات البند"]
    positions = [page.index(f"<th>{h}</th>") for h in heads]
    assert positions == sorted(positions)
    assert "ريال" in page and "لا غير" in page and "ثلاثة" in page          # المبلغ بالحروف من التفقيط
    assert "طُبع بواسطة: " in page and "فاتورة شراء رقم 28" in page


def test_hide_fields_and_columns(env, prefs):
    screen = make_screen(env)
    screen.go_next()
    pick = choices()
    pick.set_shown({item.key for s in pis.PRINT_SECTIONS for item in s.items}
                   - {"supplier", "words", "invoice_date", "col_project_name", "col_customer_name"})
    page = screen.print_html(pick)
    assert "شيرخان بكستانى" not in page and "المبلغ بالحروف" not in page and "04/02/2026" not in page
    assert "<th>المشروع</th>" not in page and "<th>العميل</th>" not in page
    assert "<th>م</th>" in page and "<th>الإجمالى</th>" in page and "<th>الصنف</th>" in page
    assert "رقم 28" in page and "نوع الدفع" in page
    doc = screen.print_document(pick)
    assert [c.key for c in doc.columns] == ["seq", "item_name", "quantity", "price", "total", "unit_name", "notes"]
    assert all(set(row) == {c.key for c in doc.columns} for row in doc.rows)
    assert doc.number == "28" and doc.date is None and doc.words is None


def test_invoice_notes_and_line_notes(env):
    env["db"].execute("UPDATE biz.purchase_invoices SET notes = 'تسليم الموقع صباحًا' WHERE id = 74")
    env["db"].execute("UPDATE biz.purchase_invoice_lines SET notes = 'بند مهمّ' WHERE invoice_id = 74 AND item_id = 19")
    screen = make_screen(env)
    screen.go_next()
    page = screen.print_html()
    assert "ملاحظات الفاتورة" in page and "تسليم الموقع صباحًا" in page and "بند مهمّ" in page
    pick = choices()
    pick.set_shown({item.key for s in pis.PRINT_SECTIONS for item in s.items} - {"notes"})
    assert "تسليم الموقع صباحًا" not in screen.print_html(pick)


def test_html_escapes_text():
    doc = InvoicePrint(title="فاتورة", footer_title="ف", cards=[("المورد", "<b>x</b> & y")],
                       columns=[PrintCol("a", "عمود")], rows=[{"a": "<script>1</script>"}], total="1.00")
    page = build_invoice_html(doc)
    assert "<script>" not in page and "&lt;script&gt;" in page and "&lt;b&gt;x&lt;/b&gt; &amp; y" in page


def test_amount_words_service(env):
    service = env["service"]
    assert "لا غير" in service.amount_words(3300) and "ريال" in service.amount_words(3300)


# ---- PDF (Chromium) --------------------------------------------------------------
def pdf_text(path: Path, page: int) -> str:
    from PySide6.QtPdf import QPdfDocument

    document = QPdfDocument()
    document.load(str(path))
    text = document.getAllText(page).text()
    document.close()
    return text


def mark(i: int) -> str:
    """علامة رقمية للصفّ (استخراج النصّ من PDF يعكس الكلمات المختلطة؛ والأرقام الصرفة تبقى سليمة)."""
    return f"7{i:06d}"


def ascii_doc(rows: int) -> InvoicePrint:
    columns = [PrintCol("seq", "م", "center"), PrintCol("a", "COLHEAD"), PrintCol("b", "الصنف")]
    data = [{"seq": str(i), "a": mark(i), "b": "رمل حكومة"} for i in range(1, rows + 1)]
    return InvoicePrint(title="فاتورة شراء", footer_title="فاتورة شراء رقم 36", number="36", date="10/05/2026",
                        cards=[("اسم المورد", "شيرخان"), ("نوع الدفع", "أجل")], columns=columns, rows=data,
                        total="9,999.00", words="ألف", notes="ملاحظة", printed_by="admin")


def test_pdf_single_page(qapp, tmp_path):
    path = tmp_path / "one.pdf"
    assert html_print.html_to_pdf(build_invoice_html(ascii_doc(5)), path) == 1
    text = pdf_text(path, 0)
    assert "COLHEAD" in text and mark(5) in text and "9,999.00" in text and "CODE" in text
    assert "صفحة 1 من 1" in text


def test_pdf_many_lines_repeat_header_and_page_numbers(qapp, tmp_path):
    path = tmp_path / "many.pdf"
    pages = html_print.html_to_pdf(build_invoice_html(ascii_doc(70)), path)
    assert pages == 3
    for index in range(pages):
        text = pdf_text(path, index)
        assert "COLHEAD" in text                                            # رأس الجدول يتكرّر في كلّ صفحة
        assert "CODE" in text and f"صفحة {index + 1} من {pages}" in text
    assert "9,999.00" in pdf_text(path, pages - 1) and "9,999.00" not in pdf_text(path, 0)
    assert mark(1) in pdf_text(path, 0) and mark(70) in pdf_text(path, pages - 1)


def test_total_never_alone_on_a_page(qapp, tmp_path):
    """مهما كان عدد البنود: إن امتدّت الفاتورة لصفحة ثانية فآخرها فيه بند واحد على الأقلّ مع الإجمالي."""
    for rows in range(20, 30):
        path = tmp_path / f"r{rows}.pdf"
        pages = html_print.html_to_pdf(build_invoice_html(ascii_doc(rows)), path)
        last = pdf_text(path, pages - 1)
        assert "9,999.00" in last, rows
        if pages > 1:
            assert mark(rows) in last, rows


def test_paint_pdf_on_printer(qapp, tmp_path):
    from PySide6.QtPrintSupport import QPrinter

    source = tmp_path / "src.pdf"
    html_print.html_to_pdf(build_invoice_html(ascii_doc(70)), source)
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    target = tmp_path / "printed.pdf"
    printer.setOutputFileName(str(target))
    assert html_print.paint_pdf_on_printer(printer, source) == 3
    assert html_print.pdf_pages(target) == 3


# ---- الشاشة -----------------------------------------------------------------------
def test_screen_print_flow(env, monkeypatch, tmp_path):
    screen = make_screen(env)
    screen.go_next()
    assert screen.print_button.isEnabled()
    calls: list[tuple] = []
    monkeypatch.setattr(html_print, "preview_pdf", lambda title, page: calls.append(("preview", title, page)))
    monkeypatch.setattr(html_print, "save_pdf_dialog",
                        lambda parent, title, page, name=None: calls.append(("pdf", title, name)))
    monkeypatch.setattr(html_print, "print_dialog", lambda parent, title, page: calls.append(("print", title)))
    for action in (PREVIEW, PDF, PRINT):                                    # كلّ زرّ في النافذة ينفّذ عمله
        def fake_exec(self, action=action):
            getattr(self, {PREVIEW: "preview_button", PDF: "pdf_button", PRINT: "print_button"}[action]).click()
            return 1
        monkeypatch.setattr(PrintChoiceDialog, "exec", fake_exec)
        screen.print_button.click()
    assert [c[0] for c in calls] == ["preview", "pdf", "print"]
    assert calls[0][1] == "فاتورة شراء 28" and "اجرة تريلا" in calls[0][2]
    assert calls[1][2] == "فاتورة شراء 28.pdf"
    monkeypatch.setattr(PrintChoiceDialog, "exec", lambda self: 0)          # إلغاء: لا شيء
    screen.print_button.click()
    assert len(calls) == 3


def test_screen_print_error_is_reported(env, monkeypatch):
    screen = make_screen(env)
    screen.go_next()
    monkeypatch.setattr(html_print, "preview_pdf", lambda t, p: (_ for _ in ()).throw(RuntimeError("تعذّر")))
    screen.run_print(PREVIEW)
    assert "تعذّر" in env["shown"]
