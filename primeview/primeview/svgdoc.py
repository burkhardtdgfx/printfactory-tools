"""SVG-Dateien öffnen: Umwandlung in eine temporäre Vektor-PDF (svglib + reportlab).

MuPDF (PyMuPDF) wird dafür bewusst nicht benutzt: es rechnet 1 px = 1 pt, versteht Namensräume über
DTD-Entities nicht (Illustrator-Export) und setzt Breite/Höhe „100%“ als US-Letter-Seite. svglib rechnet
wie Browser, Inkscape und Illustrator mit 96 px je Zoll.
"""
import gzip
import hashlib
import os
import re
import tempfile

SVG_EXT = (".svg", ".svgz")
SVG_NS = "{http://www.w3.org/2000/svg}"
# Alle Dateiarten, die PrimeView öffnet (Illustrator: siehe aidoc.py, Bilder: imagedoc.py)
OPEN_EXT = (".pdf",) + SVG_EXT + (".ai", ".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff")
FILE_FILTER = ("PDF, SVG, AI und Bilder (*.pdf *.svg *.svgz *.ai *.jpg *.jpeg *.jpe *.png *.tif *.tiff);;"
               "PDF-Dateien (*.pdf);;SVG-Dateien (*.svg *.svgz);;Illustrator-Dateien (*.ai);;"
               "Bilder (*.jpg *.jpeg *.jpe *.png *.tif *.tiff);;Alle Dateien (*.* *)")
# Elemente, die svglib nicht oder nur teilweise umsetzt
UNSUPPORTED = {"filter": "Filter (z. B. Weichzeichner, Schatten)", "mask": "Masken",
               "foreignObject": "eingebettetes HTML", "pattern": "Muster",
               "animate": "Animationen", "animateTransform": "Animationen",
               "symbol": None, "style": None}


def is_svg(path):
    return str(path).lower().endswith(SVG_EXT)


def sniff(path):
    """Dateiart nach den ersten Bytes (seit 1.9.6, Punkt 111): "pdf" | "ps" | "image" | "svg" | None."""
    try:
        with open(path, "rb") as f:
            head = f.read(4096)
    except OSError:
        return None
    if b"%PDF-" in head[:1024]:
        return "pdf"
    h = head.lstrip(b"\xef\xbb\xbf\r\n\t \x00")
    if h.startswith(b"%!PS") or head[:4] == b"\xc5\xd0\xd3\xc6":
        return "ps"
    if head[:8] == b"\x89PNG\r\n\x1a\n" or head[:3] == b"\xff\xd8\xff" or head[:4] in (b"II*\x00", b"MM\x00*"):
        return "image"
    if head[:2] == b"\x1f\x8b":
        try:
            import zlib
            h = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(head)
        except Exception:
            return None
        h = h.lstrip(b"\xef\xbb\xbf\r\n\t ")
    low = h[:4096].lower()
    if low.startswith((b"<?xml", b"<svg", b"<!doctype", b"<!--")) and b"<svg" in low:
        return "svg"
    return None


def kind_of(path):
    """Dateiart zum Öffnen: "pdf" | "ai" | "svg" | "image" | "ps" | None – nach dem Inhalt, bei unbekanntem Inhalt
    nach der Endung (der Umwandler meldet dann den Fehler)."""
    ext = os.path.splitext(str(path))[1].lower()
    k = sniff(path)
    if k == "pdf":
        return "ai" if ext == ".ai" else "pdf"
    if k == "ps":
        return "ai" if ext == ".ai" else "ps"
    if k in ("svg", "image"):
        return k
    if ext in SVG_EXT:
        return "svg"
    if ext == ".ai":
        return "ai"
    if ext in (".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff"):
        return "image"
    if ext == ".pdf":
        return "pdf"
    return None


def is_openable(path):
    """Endung bekannt oder Inhalt erkannt (Dateien ohne bzw. mit falscher Endung)."""
    p = str(path)
    if p.lower().endswith(OPEN_EXT):
        return True
    return os.path.isfile(p) and sniff(p) in ("pdf", "image", "svg")


def _work_dir():
    d = os.path.join(tempfile.gettempdir(), "PrimeView", "SVG")
    os.makedirs(d, exist_ok=True)
    return d


class SvgResult:
    def __init__(self, pdf, notes, size_mm):
        self.pdf = pdf              # temporäre PDF
        self.notes = notes          # Hinweise für die Statuszeile
        self.size_mm = size_mm      # (Breite, Höhe) in mm


def _read(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] == b"\x1f\x8b":           # .svgz
        data = gzip.decompress(data)
    return data


def _repair(data):
    """Bekannte Fehler in SVG-Dateien beheben, an denen die Umwandlung sonst scheitert."""
    # eingebettete Bilder mit falschem MIME-Typ („data:img/png“ statt „data:image/png“)
    return re.sub(rb"data:img/", b"data:image/", data)


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _inspect(data):
    """Text-, Bild- und nicht unterstützte Elemente zählen; benutzte Schriften sammeln."""
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=True, huge_tree=True, recover=True, no_network=True)
    root = etree.fromstring(data, parser)
    counts, fonts = {}, set()
    if root is None:
        return counts, fonts
    for el in root.iter():
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag.startswith("{") and not tag.startswith(SVG_NS):
            continue                     # Metadaten (z. B. xapGImg:image aus Illustrator)
        name = _local(tag)
        if name == "foreignObject" and el.get("requiredExtensions"):
            continue                     # private Illustrator-Daten (wird ohnehin ignoriert)
        counts[name] = counts.get(name, 0) + 1
        style = el.get("style") or ""
        fam = el.get("font-family")
        m = re.search(r"font-family\s*:\s*([^;]+)", style)
        if m:
            fam = m.group(1)
        if not fam:
            continue
        w = el.get("font-weight") or ""
        m = re.search(r"font-weight\s*:\s*([^;]+)", style)
        if m:
            w = m.group(1)
        st = el.get("font-style") or ""
        m = re.search(r"font-style\s*:\s*([^;]+)", style)
        if m:
            st = m.group(1)
        for f in fam.split(","):
            f = f.strip().strip("'\"")
            if f:
                fonts.add((f, w.strip() or "normal", st.strip() or "normal"))
    return counts, fonts


# ----------------------------------------------------------------------------------------------
# Schriften unter Windows finden (svglib sucht sonst nur nach geratenen Dateinamen)
# ----------------------------------------------------------------------------------------------
_WIN_FONTS = None


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _windows_fonts():
    """{Registry-Name ohne „(TrueType)“: Pfad} der installierten TrueType-Schriften (.ttf/.ttc)."""
    global _WIN_FONTS
    if _WIN_FONTS is not None:
        return _WIN_FONTS
    _WIN_FONTS = {}
    try:
        import winreg
    except ImportError:
        return _WIN_FONTS
    windir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as k:
                i = 0
                while True:
                    try:
                        name, val, _t = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    p = str(val)
                    if not os.path.isabs(p):
                        p = os.path.join(windir, p)
                    if p.lower().endswith((".ttf", ".ttc")) and os.path.isfile(p):
                        label = re.sub(r"\s*\((TrueType|OpenType)\)\s*$", "", str(name), flags=re.I)
                        for part in label.split("&"):
                            _WIN_FONTS[part.strip()] = p
        except OSError:
            continue
    return _WIN_FONTS


_WEIGHT_WORDS = {100: ("thin", "hairline"), 200: ("extralight", "ultralight"), 300: ("light",),
                 400: ("regular", "normal", "book", ""), 500: ("medium",),
                 600: ("semibold", "demibold"), 700: ("bold",), 800: ("extrabold", "ultrabold"),
                 900: ("black", "heavy")}


def _weight_num(w):
    w = str(w).strip().lower()
    if w == "bold":
        return 700
    if w.isdigit():
        return int(w)
    return 400


def _pick_font(family, weight, style):
    """Passende Schriftdatei zur Familie/Stärke/Lage suchen oder None."""
    fonts = _windows_fonts()
    if not fonts:
        return None
    fam = _norm(family)
    want_w = _weight_num(weight)
    italic = str(style).lower() in ("italic", "oblique")
    best, best_score = None, None
    for label, path in fonts.items():
        n = _norm(label)
        if not n.startswith(fam):
            continue
        rest = n[len(fam):]
        is_it = "italic" in rest or "oblique" in rest
        rest_w = rest.replace("italic", "").replace("oblique", "")
        w = None
        for num, words in _WEIGHT_WORDS.items():
            if rest_w in words:
                w = num
                break
        if w is None:
            continue                     # anderer Schnitt (z. B. „Condensed“) bzw. andere Familie
        score = abs(w - want_w) + (0 if is_it == italic else 1000)
        if best_score is None or score < best_score:
            best, best_score = path, score
    return best


def _register_fonts(fonts):
    """Gefundene Schriften bei svglib anmelden (werden dann in die PDF eingebettet).
    Gibt (eingebettet, ersetzt) als Mengen von Familiennamen zurück."""
    from svglib.svglib import register_font, find_font
    ok, missing = set(), set()
    for family, weight, style in fonts:
        if family.lower() in ("serif", "sans-serif", "monospace", "cursive", "fantasy"):
            continue
        path = _pick_font(family, weight, style)
        if path:
            try:
                w = "bold" if _weight_num(weight) >= 600 else "normal"
                if weight not in ("normal", "bold") and not str(weight).isdigit():
                    weight = w
                name, exact = register_font(family, path, weight, style)
                if name:
                    ok.add(family)
                    continue
            except Exception:
                pass
        try:
            _name, exact = find_font(family, weight, style)   # svglib/fontconfig selbst
        except Exception:
            exact = False
        (ok if exact else missing).add(family)
    return ok, missing - ok


def _patch_images():
    """reportlab setzt Bilder ohne Transparenz ein – mit mask='auto' bleibt der Alphakanal."""
    from reportlab.graphics import renderPDF
    if getattr(renderPDF._PDFRenderer, "_pv_patched", False):
        return

    def drawImage(self, image):
        path = image.path
        if path and (hasattr(path, "mode") or os.path.exists(path)):
            try:
                from reportlab.lib.utils import ImageReader
                img = path
                if hasattr(img, "mode") and img.mode == "P":
                    img = img.convert("RGBA")
                self._canvas.drawImage(ImageReader(img), image.x, image.y, image.width,
                                       image.height, mask="auto")
            except Exception:
                self._canvas.drawInlineImage(path, image.x, image.y, image.width, image.height)
    renderPDF._PDFRenderer.drawImage = drawImage
    renderPDF._PDFRenderer._pv_patched = True


def _clean_pdf(path):
    """Leere Textblöcke und nicht benutzte Schriften (reportlab setzt immer Times-Roman) entfernen,
    damit Schriftbericht und Preflight keine nicht eingebettete Schrift melden."""
    import pikepdf
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        changed = False
        for page in pdf.pages:
            ops = pikepdf.parse_content_stream(page)
            out, block, used = [], None, set()
            for operands, op in ops:
                name = str(op)
                if name == "BT":
                    block = [(operands, op)]
                    continue
                if block is not None:
                    block.append((operands, op))
                    if name == "ET":
                        if any(str(o) in ("Tj", "TJ", "'", '"') for _a, o in block):
                            out += block
                            for a, o in block:
                                if str(o) == "Tf" and a:
                                    used.add(str(a[0]))
                        else:
                            changed = True
                        block = None
                    continue
                out.append((operands, op))
            if changed:
                page.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))
            fonts = page.obj.get("/Resources", {}).get("/Font")
            if fonts is not None:
                for k in list(fonts.keys()):
                    if k not in used:
                        del fonts[k]
                        changed = True
        if changed:
            pdf.save(path)


def convert(path):
    """SVG → temporäre PDF. Hebt bei nicht lesbaren Dateien eine Ausnahme."""
    from svglib.svglib import svg2rlg
    from reportlab.graphics import renderPDF
    path = os.path.abspath(path)
    raw = _read(path)
    data = _repair(raw)
    st = os.stat(path)
    key = hashlib.sha1(f"{path}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:10]
    stem = re.sub(r'[<>:"/\\|?*,]', "_", os.path.splitext(os.path.basename(path))[0])[:80]
    folder = os.path.join(_work_dir(), key)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, stem + ".pdf")
    counts, fonts = _inspect(data)
    embedded, missing = _register_fonts(fonts)
    src = os.path.join(folder, "quelle.svg")
    with open(src, "wb") as f:
        f.write(data)
    drawing = svg2rlg(src)
    if drawing is None or not drawing.width or not drawing.height:
        raise ValueError("Die SVG-Datei enthält keine darstellbare Grafik.")
    _patch_images()
    renderPDF.drawToFile(drawing, out, autoSize=1)
    try:
        _clean_pdf(out)
    except Exception:
        pass
    try:
        os.remove(src)
    except OSError:
        pass
    notes = []
    if data != raw:
        notes.append("Datei repariert (Bild mit falschem Dateityp)")
    n_text = counts.get("text", 0)
    if n_text:
        if missing:
            notes.append(f"Text mit Ersatzschrift ({', '.join(sorted(missing))} nicht gefunden) – "
                         "für die Produktion Text in der Quelle in Pfade wandeln")
        else:
            notes.append("enthält Text (Schrift eingebettet)")
    if counts.get("image", 0):
        notes.append(f"{counts['image']} eingebettete(s) Pixelbild(er) – nicht schneidbar")
    unsup = sorted({txt for tag, txt in UNSUPPORTED.items() if txt and counts.get(tag)})
    if unsup:
        notes.append("nicht oder nur teilweise umgesetzt: " + ", ".join(unsup))
    mm = 25.4 / 72
    return SvgResult(out, notes, (drawing.width * mm, drawing.height * mm))


def cleanup(max_age=3 * 86400):
    """Alte Umwandlungen löschen (Ordner je Datei)."""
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
