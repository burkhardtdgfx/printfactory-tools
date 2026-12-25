"""Reparatur nicht normgerecht eingebetteter Schriften für die Anzeige.

PrintFactory (Certify-Reports u. a.) bettet Type1-Schriften (/FontFile) als CIDFontType0
mit Identity-H ein. Laut PDF-Norm muss ein CIDFontType0 als CFF (/FontFile3) vorliegen.
Acrobat und MuPDF werten die CID dann als Glyphnummer in der Reihenfolge der CharStrings,
Ghostscript nicht – es entsteht Zeichensalat.

Lösung: Die Type1-Schrift wird in eine CFF-Schrift mit gleicher Glyphreihenfolge
umgewandelt (CID = Glyphnummer) und als /FontFile3 /CIDFontType0C eingebettet.
Das betrifft nur die Arbeitskopie für Ghostscript, nie die Originaldatei.
"""
import io
import os
import tempfile


def broken_cid_type1(font):
    """True, wenn ein Type0-Font einen CIDFontType0 mit Type1-Programm (/FontFile) enthält."""
    try:
        if str(font.get("/Subtype")) != "/Type0":
            return False
        d = font.DescendantFonts[0]
        if str(d.get("/Subtype")) != "/CIDFontType0":
            return False
        fd = d.get("/FontDescriptor")
        return fd is not None and "/FontFile" in fd and "/FontFile3" not in fd
    except Exception:
        return False


def type1_to_cff(data):
    """Type1-Programm (PFA/PFB-Daten) -> CFF-Bytes mit gleicher Glyphreihenfolge."""
    from fontTools.t1Lib import T1Font
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.t2CharStringPen import T2CharStringPen

    fd, tmp = tempfile.mkstemp(suffix=".pfa")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        t1 = T1Font(tmp)
        t1.parse()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    font = t1.font
    cs = font["CharStrings"]
    names = list(cs.keys())
    if ".notdef" not in names:
        raise ValueError("keine .notdef-Glyphe")
    # .notdef muss in CFF an Position 0 stehen. FreeType (Acrobat/MuPDF-Verhalten) tauscht
    # dazu .notdef mit der ersten Glyphe – genauso hier, damit die Glyphnummern stimmen.
    k = names.index(".notdef")
    names[0], names[k] = names[k], names[0]
    glyphset = cs
    t2 = {}
    widths = {}
    for name in names:
        pen = T2CharStringPen(None, glyphset)
        g = cs[name]
        g.draw(pen)
        w = int(round(getattr(g, "width", 0) or 0))
        widths[name] = w
        t2[name] = pen.getCharString()
    ps = str(font.get("FontName", "Font")).lstrip("/")
    fb = FontBuilder(1000, isTTF=False)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({})
    fb.setupCFF(ps, {"FullName": ps, "FamilyName": ps}, t2, {})
    fb.setupHorizontalMetrics({n: (widths[n], 0) for n in names})
    fb.setupHorizontalHeader()
    fb.setupNameTable({"familyName": ps, "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    cff = fb.font["CFF "]
    m = font.get("FontMatrix")
    if m:
        cff.cff.topDictIndex[0].FontMatrix = list(m)
    buf = io.BytesIO()
    cff.cff.compile(buf, fb.font)
    return buf.getvalue()


def fix_fonts(pdf):
    """Repariert alle betroffenen Schriften in einem offenen pikepdf-Dokument.
    Gibt die Anzahl der geänderten Schriften zurück."""
    import pikepdf
    n = 0
    done = set()
    for obj in pdf.objects:
        if not (isinstance(obj, pikepdf.Dictionary) and broken_cid_type1(obj)):
            continue
        d = obj.DescendantFonts[0]
        fd = d.FontDescriptor
        try:
            key = fd.FontFile.objgen
        except Exception:
            key = None
        try:
            if key not in done or key is None:
                cff = type1_to_cff(fd.FontFile.read_bytes())
                stream = pdf.make_stream(cff)
                stream["/Subtype"] = pikepdf.Name("/CIDFontType0C")
                fd["/FontFile3"] = stream
                del fd["/FontFile"]
                done.add(key)
            n += 1
        except Exception:
            continue
    return n
