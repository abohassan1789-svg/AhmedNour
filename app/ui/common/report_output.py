"""تجهيز تقارير PDF في الذاكرة، وعرض أول صفحة أثناء تجهيز بقية التقرير."""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from dataclasses import fields, replace
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QSaveFile, QThread, Qt, Signal, Slot
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QProgressDialog, QPushButton, QVBoxLayout

from app.ui.common import report_print as rp

LARGE_REPORT = 150
MAX_BYTES = 24 * 1024 * 1024
_pdf_cache: OrderedDict[bytes, tuple[int, bytes]] = OrderedDict()


def _key(doc: rp.ReportDocument) -> bytes:
    # يشمل المستخدم والفلاتر والصفوف والأعمدة وترتيبها وكل ما يُطبع، بدقة الوقت الظاهر.
    values = {f.name: getattr(doc, f.name) for f in fields(doc)}
    values["printed_at"] = doc.printed_text
    data = json.dumps(values, default=vars, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).digest()


class _Cancelled(Exception):
    pass


def _render(doc, progress=None, first_page=None):
    # نسخة مستقلة حتى لا ينتقل QTextDocument المحفوظ في التخطيط بين خيطين.
    doc = replace(doc)
    if first_page:
        first_page(rp.render_page_image(doc, width=1500))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageOrientation(QPageLayout.Landscape)
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    painter = QPainter(writer)
    if not painter.isActive():
        raise RuntimeError("تعذّر بدء إنشاء ملف PDF.")
    try:
        pages = rp.paint_pages(painter, doc, writer.width(), writer.newPage, progress=progress)
    finally:
        painter.end()
    return pages, bytes(buffer.data())


class _PdfJob(QThread):
    first = Signal(QImage)
    progress = Signal(int, int)

    def __init__(self, doc, preview):
        super().__init__()
        self.doc = doc
        self.preview = preview
        self.result = self.error = None

    def advance(self, page, total):
        if self.isInterruptionRequested():
            raise _Cancelled
        self.progress.emit(page, total)

    def run(self):
        try:
            self.result = _render(self.doc, self.advance, self.first.emit if self.preview else None)
        except _Cancelled:
            pass
        except Exception as exc:
            self.error = str(exc)


class _Progress(QDialog):
    def __init__(self, parent, job):
        super().__init__(parent)
        self.setWindowTitle(job.doc.title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(410)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        box = QVBoxLayout(self)
        self.status = QLabel("جارٍ تجهيز التقرير…")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.hide()
        cancel = QPushButton("إلغاء")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        for widget in (self.status, self.bar, self.image, cancel):
            box.addWidget(widget)
        job.first.connect(self.display)
        job.progress.connect(self.advance)
        job.finished.connect(self.accept)

    @Slot(QImage)
    def display(self, image):
        size = self.screen().availableGeometry().size() * 0.85
        size.setHeight(max(200, size.height() - 140))
        self.image.setPixmap(QPixmap.fromImage(image).scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.image.show()
        self.adjustSize()
        self.move(self.screen().availableGeometry().center() - self.rect().center())

    @Slot(int, int)
    def advance(self, page, total):
        self.status.setText(f"جارٍ تجهيز التقرير… صفحة {page} من {total}")
        self.bar.setMaximum(total)
        self.bar.setValue(page)


def _background(doc, parent, preview):
    job = _PdfJob(doc, preview)
    dialog = _Progress(parent, job)
    job.start()
    try:
        if not dialog.exec():
            return None
    finally:
        job.requestInterruption()
        job.wait()
        dialog.deleteLater()
    if job.error is not None:
        raise RuntimeError(job.error)
    return job.result


def save_document(doc: rp.ReportDocument, path: Path, *, interactive=False, preview=False, parent=None) -> int:
    key = _key(doc)
    result = _pdf_cache.get(key)
    if result:
        _pdf_cache.move_to_end(key)
    else:
        if interactive and len(doc.rows) >= LARGE_REPORT:
            result = _background(doc, parent, preview)
            if result is None:
                return 0
        else:
            result = _render(doc)
        if len(result[1]) <= MAX_BYTES:
            _pdf_cache[key] = result
            while len(_pdf_cache) > 8 or sum(len(data) for _, data in _pdf_cache.values()) > MAX_BYTES:
                _pdf_cache.popitem(last=False)
    pages, data = result
    output = QSaveFile(str(path))
    if not output.open(QIODevice.WriteOnly) or output.write(data) != len(data) or not output.commit():
        raise OSError(output.errorString())
    return pages


def print_with_progress(parent, printer, doc):
    # تبقى الطابعة المختارة في خيط الواجهة. يُحدّث الحوار المشروط الأحداث بين الصفحات.
    if len(doc.rows) < LARGE_REPORT:
        rp.paint_on_printer(printer, doc)
        return True
    dialog = QProgressDialog("جارٍ تجهيز الطباعة…", "إلغاء", 0, 0, parent)
    dialog.setWindowTitle(doc.title)
    dialog.setWindowModality(Qt.ApplicationModal)
    dialog.setAutoReset(False)
    dialog.show()

    def advance(page, total):
        dialog.setMaximum(total)
        dialog.setLabelText(f"جارٍ إرسال الصفحة {page} من {total} للطابعة")
        dialog.setValue(page)
        if dialog.wasCanceled():
            printer.abort()
            raise _Cancelled

    try:
        rp.paint_on_printer(printer, doc, advance)
        return True
    except _Cancelled:
        return False
    finally:
        dialog.close()
        dialog.deleteLater()
