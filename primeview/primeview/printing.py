"""Drucken über den Windows-Druckdialog (Seiten werden gerastert, sRGB an den Treiber)."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPainter, QPageLayout
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication, QProgressDialog

from .render import PdfOpener, render_pil, pil_to_qimage

MAX_PRINT_DPI = 300.0
MAX_PRINT_PIXELS = 80e6


def pages_from_dialog(printer, doc, selected_uids, current):
    """Zu druckende Seiten (PageRefs) laut Auswahl im Druckdialog."""
    n = len(doc.pages)
    rng = printer.printRange()
    if rng == QPrinter.PrintRange.Selection and selected_uids:
        sel = set(selected_uids)
        return [r for r in doc.pages if r.uid in sel]
    if rng == QPrinter.PrintRange.CurrentPage:
        return [doc.pages[current]]
    if rng == QPrinter.PrintRange.PageRange:
        idx = []
        try:
            for r in printer.pageRanges().toRangeList():
                idx += list(range(int(r.from_) - 1, int(r.to)))
        except Exception:
            idx = list(range(printer.fromPage() - 1, printer.toPage()))
        return [doc.pages[i] for i in idx if 0 <= i < n]
    return list(doc.pages)


def print_pages(parent, printer, doc, refs, icc, prefer_oi, scale_mode="shrink", autorotate=True,
                box="trim", spot=False):
    """Gibt (gedruckt, abgebrochen) zurück."""
    opener = PdfOpener(icc, prefer_oi)
    painter = QPainter()
    if not painter.begin(printer):
        opener.close()
        raise RuntimeError("Der Drucker konnte nicht geöffnet werden.")
    from .printdialog import place
    # Kopien selbst erzeugen, wenn der Treiber das nicht übernimmt
    copies = printer.copyCount()
    if copies > 1 and not printer.supportsMultipleCopies():
        if printer.collateCopies():
            refs = list(refs) * copies
        else:
            refs = [r for r in refs for _ in range(copies)]
    prog = QProgressDialog("Drucken …", "Abbrechen", 0, len(refs), parent)
    prog.setWindowModality(Qt.WindowModal)
    prog.setMinimumDuration(300)
    done = 0
    try:
        dpi = float(printer.resolution())
        for k, ref in enumerate(refs):
            if prog.wasCanceled():
                return done, True
            if k:
                printer.newPage()
            prog.setValue(k)
            QApplication.processEvents()
            pr = printer.pageLayout().paintRectPixels(printer.resolution())
            tw, th = float(pr.width()), float(pr.height())
            pw, ph = doc.size(ref, box)
            rot, s, target = place(tw, th, pw, ph, ref.rot, dpi / 72.0, scale_mode, autorotate)
            w, h = (ph, pw) if (rot - ref.rot) % 180 else (pw, ph)
            rs = s * min(1.0, MAX_PRINT_DPI / dpi)
            if w * h * rs * rs > MAX_PRINT_PIXELS:
                rs = (MAX_PRINT_PIXELS / (w * h)) ** 0.5
            img = render_pil(opener, doc.sources[ref.src].view_path, ref.index, rot, rs, box=box,
                             spot=spot)
            qi = pil_to_qimage(img)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(target, qi)
            done += 1
        prog.setValue(len(refs))
        return done, False
    finally:
        painter.end()
        prog.close()
        opener.close()
