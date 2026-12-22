"""اختبارات مسار التقارير المشترك دون تشغيل قارئ ملفات أو طابعة حقيقية."""
import datetime as dt
from dataclasses import replace
from threading import get_ident

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication, QFileDialog

from app.ui.common import report_output as output
from app.ui.common import report_print as rp


@pytest.fixture()
def document(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "preview_dir", lambda: tmp_path)
    output._pdf_cache.clear()
    yield rp.ReportDocument(
        title="تقرير تجريبي", filter_text="الكل", user="user",
        columns=[rp.PrintColumn("الاسم", "right"), rp.PrintColumn("المبلغ")],
        rows=[["مشتريات", str(i)] for i in range(300)],
        printed_at=dt.datetime(2026, 12, 22, 9, 30),
    )
    output._pdf_cache.clear()


def test_preview_progress_and_reuse(document, monkeypatch, tmp_path):
    events = []
    threads = []
    original = output._render

    def render(*args):
        threads.append(get_ident())
        return original(*args)

    class Dialog(output._Progress):
        def display(self, image):
            super().display(image)
            events.append(("first", self.image.pixmap().width()))

        def advance(self, page, total):
            super().advance(page, total)
            events.append((page, total))

    monkeypatch.setattr(output, "_render", render)
    monkeypatch.setattr(output, "_Progress", Dialog)
    monkeypatch.setattr(rp, "open_file", lambda path: events.append(("open", path)))
    first = rp.preview_pdf(document)
    assert events[0][0] == "first" and events[0][1] > 0
    pages = rp.page_count(document)
    assert events[1:-1] == [(i, pages) for i in range(1, pages + 1)]
    assert events[-1] == ("open", first)
    again = rp.preview_pdf(replace(document, printed_at=document.printed_at.replace(second=20)))
    target = tmp_path / "export.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(target), "PDF"))
    assert rp.save_pdf_dialog(None, document) == target
    assert first.read_bytes() == again.read_bytes() == target.read_bytes()
    assert len(threads) == 1 and threads[0] != get_ident()


def test_cache_invalidation_and_limits(document, tmp_path, monkeypatch):
    original = output._key(document)
    for changes in (dict(user="other"), dict(filter_text="مشروع"), dict(columns=document.columns[::-1]),
                    dict(row_styles={1: "group"}), dict(extra_totals={1: "500"}),
                    dict(printed_at=document.printed_at.replace(minute=31))):
        assert output._key(replace(document, **changes)) != original
    target = tmp_path / "result.pdf"
    rp.write_pdf(document, target)
    previous = target.read_bytes()
    document.rows[-1][1] = "999999"
    rp.write_pdf(document, target)
    assert output._key(document) != original and previous != target.read_bytes()
    monkeypatch.setattr(output, "MAX_BYTES", len(target.read_bytes()) + 1000)
    rp.write_pdf(replace(document, user="next"), target)
    assert len(output._pdf_cache) == 1


def test_cancel_keeps_existing_file(document, tmp_path, monkeypatch):
    path = tmp_path / "old.pdf"
    path.write_bytes(b"original")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), "PDF"))
    monkeypatch.setattr(rp, "open_file", lambda _: pytest.fail("opened cancelled report"))
    QTimer.singleShot(0, lambda: QApplication.activeModalWidget().reject())
    assert rp.save_pdf_dialog(None, document) is None
    assert path.read_bytes() == b"original" and not output._pdf_cache


def test_background_error(document, tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError("render failed")

    monkeypatch.setattr(output, "_render", fail)
    with pytest.raises(RuntimeError, match="render failed"):
        rp.preview_pdf(document)
    assert not list(tmp_path.glob("*.pdf")) and not output._pdf_cache


def test_report_cache_evicts_oldest_and_skips_large_files(document, tmp_path, monkeypatch):
    target = tmp_path / "result.pdf"
    monkeypatch.setattr(output, "_render", lambda doc: (1, b"%PDF-" + doc.user.encode()))
    for i in range(9):
        rp.write_pdf(replace(document, user=str(i)), target)
    assert len(output._pdf_cache) == 8
    assert output._key(replace(document, user="0")) not in output._pdf_cache
    monkeypatch.setattr(output, "MAX_BYTES", 5)
    rp.write_pdf(document, target)
    assert output._key(document) not in output._pdf_cache
    assert target.read_bytes() == b"%PDF-user"


def test_cancel_print_stops_next_pages(document, monkeypatch):
    class Printer:
        aborted = False

        def abort(self):
            self.aborted = True

    def send(printer, doc, advance):
        advance(1, 5)
        dialog = QApplication.activeModalWidget()
        dialog.cancel()
        advance(2, 5)
        pytest.fail("printing continued after cancellation")

    printer = Printer()
    monkeypatch.setattr(rp, "paint_on_printer", send)
    assert not output.print_with_progress(None, printer, document)
    assert printer.aborted


def test_rental_details_align_right_and_wrap(qapp):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter

    image = QImage(240, 60, QImage.Format_RGB32)
    image.fill(0xffffff)
    painter = QPainter(image)
    try:
        rp._draw_cell(painter, QRectF(0, 0, 240, 60), "عميل", "right_wrap")
    finally:
        painter.end()
    ink = [x for x in range(3, 237) for y in range(3, 57) if image.pixelColor(x, y).lightness() < 120]
    assert ink and min(ink) > 170
    doc = rp.ReportDocument(title="تقرير الإيجارات", right_wrap_details=True,
                            columns=[rp.PrintColumn("العميل", "right") for _ in range(10)],
                            rows=[["عميل"] * 10, ["شركة العقارات وإدارة الأملاك والخدمات " * 4] * 10, ["X" * 60] * 10])
    short, long, unbroken = rp.layout_table(doc).row_heights
    assert long > short and unbroken > short


def test_print_progress(document, tmp_path, monkeypatch):
    pages = []
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    path = tmp_path / "printed.pdf"
    printer.setOutputFileName(str(path))
    original = output.QProgressDialog.setValue

    def update(dialog, value):
        pages.append(value)
        original(dialog, value)

    monkeypatch.setattr(output.QProgressDialog, "setValue", update)
    assert output.print_with_progress(None, printer, document)
    assert pages == list(range(1, rp.page_count(document) + 1))
    assert path.read_bytes().startswith(b"%PDF")
