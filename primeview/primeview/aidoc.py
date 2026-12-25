"""Adobe-Illustrator-Dateien (.ai) öffnen.

Ab Illustrator 9 speichert Illustrator mit „PDF-kompatible Datei erstellen“ (Standard) eine echte PDF; die eigenen
Bearbeitungsdaten stecken zusätzlich in `/PieceInfo /Illustrator /Private` (`AIPrivateData1…n`, oft die Hälfte der
Datei und mehr). Jede Zeichenfläche ist eine Seite. PrimeView liest den PDF-Teil, entfernt die Illustrator-Daten und
arbeitet mit dieser schlanken Kopie (%TEMP%\\PrimeView\\AI) – die AI-Datei selbst wird nie verändert.

Nicht darstellbar (Meldung mit Abhilfe):
  * ohne PDF-Kompatibilität gespeichert – der PDF-Teil ist nur eine Hinweisseite (Text in mehreren Sprachen,
    z. B. „Dies ist eine Adobe® Illustrator®-Datei, die ohne PDF-Inhalt gespeichert wurde.“),
  * PostScript-basierte AI-Dateien (`%!PS-Adobe`: Illustrator 8 und älter, AI-Export aus anderen Programmen wie
    CorelDRAW 8) – dafür bräuchte es Ghostscript.
"""
import hashlib
import os
import tempfile

AI_EXT = (".ai",)


class AiError(Exception):
    """Datei lässt sich nicht als PDF darstellen (Text = Meldung mit Abhilfe)."""


class AiResult:
    def __init__(self, pdf, notes, pages):
        self.pdf = pdf              # schlanke temporäre PDF
        self.notes = notes          # Hinweise für die Statuszeile
        self.pages = pages          # Anzahl Zeichenflächen/Seiten


def is_ai(path):
    return str(path).lower().endswith(AI_EXT)


def _work_dir():
    d = os.path.join(tempfile.gettempdir(), "PrimeView", "AI")
    os.makedirs(d, exist_ok=True)
    return d


def _header(path):
    with open(path, "rb") as f:
        head = f.read(1024)
    return head.lstrip(b"\r\n\t \x00")


def _private_bytes(pdf):
    """Größe der Illustrator-Bearbeitungsdaten (Bytes) und ob es welche gibt."""
    import pikepdf
    total, found = 0, False
    for page in pdf.pages:
        pi = page.obj.get("/PieceInfo")
        if not isinstance(pi, pikepdf.Dictionary) or "/Illustrator" not in pi:
            continue
        priv = pi.Illustrator.get("/Private")
        if not isinstance(priv, pikepdf.Dictionary):
            continue
        for k, v in priv.items():
            if str(k).startswith("/AIPrivateData") and isinstance(v, pikepdf.Stream):
                found = True
                try:
                    total += len(v.read_raw_bytes())
                except Exception:
                    pass
    return total, found


def is_placeholder(path):
    """Hinweisseite einer ohne PDF-Kompatibilität gespeicherten AI-Datei? Sprachunabhängig: keine Seite mit
    Pfaden oder Bildern, und der Text nennt „Illustrator“ und „PDF“."""
    import pymupdf
    doc = pymupdf.open(path)
    try:
        text = "".join(page.get_text() for page in doc)
        if not ("Illustrator" in text and "PDF" in text):
            return False              # schnell: normale Grafiken nennen das nicht
        return not any(page.get_drawings() or page.get_images() for page in doc)
    finally:
        doc.close()


def _kb(n):
    return f"{n / 1024:,.0f} KB".replace(",", ".") if n < 1024 * 1024 else \
        f"{n / 1024 / 1024:.1f} MB".replace(".", ",")


def convert(path):
    """AI-Datei prüfen und als schlanke PDF bereitstellen. Wirft AiError mit Meldung."""
    import pikepdf
    head = _header(path)
    if head.startswith(b"%!PS") or head.startswith(b"\xc5\xd0\xd3\xc6"):
        raise AiError("Das ist eine ältere, PostScript-basierte AI-Datei (Illustrator 8 oder älter bzw. AI-Export "
                      "aus einem anderen Programm). PrimeView kann sie nicht darstellen.\n\n"
                      "Abhilfe: in Illustrator öffnen und als PDF speichern (oder als AI mit „PDF-kompatible Datei "
                      "erstellen“).")
    if b"%PDF" not in head:
        raise AiError("Unbekanntes Dateiformat – die Datei enthält keinen PDF-Teil.")
    st = os.stat(path)
    key = hashlib.sha1(f"{os.path.abspath(path)}|{st.st_mtime}|{st.st_size}".encode("utf-8")).hexdigest()[:10]
    folder = os.path.join(_work_dir(), key)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".pdf")
    with pikepdf.open(path) as pdf:
        priv, found = _private_bytes(pdf)
        n = len(pdf.pages)
        if found and is_placeholder(path):
            raise AiError("Die AI-Datei wurde ohne PDF-Kompatibilität gespeichert – sie enthält nur eine "
                          "Hinweisseite statt der Grafik.\n\n"
                          "Abhilfe: in Illustrator öffnen, „Speichern unter …“ → Illustrator (AI) und die Option "
                          "„PDF-kompatible Datei erstellen“ einschalten (oder als PDF speichern).")
        if os.path.exists(out) and os.path.getsize(out) > 0:
            size_out = os.path.getsize(out)
        else:
            for page in pdf.pages:
                if "/PieceInfo" in page.obj:
                    del page.obj["/PieceInfo"]
            if "/PieceInfo" in pdf.Root:
                del pdf.Root["/PieceInfo"]
            try:
                pdf.remove_unreferenced_resources()
            except Exception:
                pass
            tmp = out + ".tmp"
            pdf.save(tmp, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
            os.replace(tmp, out)
            size_out = os.path.getsize(out)
    notes = [f"{n} Zeichenflächen" if n > 1 else "1 Zeichenfläche"]
    if found:
        notes.append(f"Illustrator-Daten entfernt ({_kb(st.st_size)} → {_kb(size_out)})")
    return AiResult(out, notes, n)


def cleanup(max_age=3 * 86400):
    """Alte Kopien löschen (Ordner je Datei)."""
    import shutil
    import time
    d = _work_dir()
    now = time.time()
    for name in os.listdir(d):
        p = os.path.join(d, name)
        try:
            if now - os.path.getmtime(p) > max_age:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass
