"""Bilddateien (JPG, PNG, flache TIFFs) in ProofView: werden in eine PDF verpackt (eine Seite je
Bild, Seitengröße = Ausgabegröße), damit Softproof, Messwerte, Farbauftrag und Preflight wie bei
PDFs funktionieren. Die Originaldateien bleiben unverändert.

Aufbau: Beim Öffnen wird einmal eine Basis-PDF mit allen Bilddaten erzeugt (JPEG unverändert als
DCTDecode, sonst Flate). Eine geänderte Ausgabegröße schreibt nur Seitengröße und Platzierung neu
(die Bilddaten werden von pikepdf ohne neue Kodierung übernommen).
"""
import hashlib
import os
import zlib

import numpy as np
import pikepdf
from PIL import Image

IMAGE_EXT = (".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff")
CM_PER_IN = 2.54
MIN_PPI, MAX_PPI = 1.0, 2400.0


def is_image(path):
    return os.path.splitext(str(path))[1].lower() in IMAGE_EXT


def _fmt(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


class ImageEntry:
    """Ein Bild: Pixelmaß, Farbraum, Profil, Ausgabeauflösung (ppi)."""

    def __init__(self, path, ppi):
        self.path = os.path.abspath(path)
        self.name = os.path.basename(path)
        self.ppi = float(ppi)
        self.notes = []                  # Hinweise fürs Preflight
        self.w = self.h = 0
        self.mode = ""                   # Pillow-Modus der Datei
        self.space = ""                  # „RGB“, „CMYK“, „Graustufen“, „Lab“
        self.bits = 8
        self.icc = None                  # eingebettetes Profil (bytes) oder None
        self.icc_desc = ""
        self.file_dpi = None             # Auflösungsangabe der Datei
        self.alpha = False
        self.fmt = ""
        self.kind = ""                   # „JPEG“, „PNG“, „TIFF“
        self.orientation = 1
        self.layers = False
        self.frames = 1
        self.compression = ""

    # Ausgabegröße
    def size_cm(self):
        return self.w / self.ppi * CM_PER_IN, self.h / self.ppi * CM_PER_IN

    def size_pt(self):
        return self.w / self.ppi * 72.0, self.h / self.ppi * 72.0

    def label(self):
        bw, bh = self.size_cm()
        return f"{_fmt(bw)} × {_fmt(bh)} cm · {_fmt(self.ppi, 0)} ppi"


def _icc_space(data):
    try:
        return data[16:20].decode("ascii").strip()
    except Exception:
        return ""


def _icc_desc(data):
    try:
        from .profiles import read_icc
        return read_icc(data)[0]
    except Exception:
        return ""


def _jpeg_adobe(data):
    """Adobe-APP14-Marker (CMYK/YCCK-JPEGs aus Photoshop speichern dann invertiert)."""
    i = 2
    n = len(data)
    while i + 4 <= n and data[i] == 0xFF:
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg = int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xEE and data[i + 4:i + 9] == b"Adobe":
            return True
        if marker == 0xDA:                   # Bilddaten beginnen
            break
        i += 2 + seg
    return False


def read_entry(path, ppi):
    """Bild lesen (nur Kopf und Eigenschaften)."""
    e = ImageEntry(path, ppi)
    with Image.open(path) as im:
        e.fmt = (im.format or "").upper()
        e.kind = {"JPEG": "JPEG", "MPO": "JPEG", "PNG": "PNG", "TIFF": "TIFF"}.get(e.fmt, e.fmt)
        e.w, e.h = im.size
        e.mode = im.mode
        e.icc = im.info.get("icc_profile") or None
        dpi = im.info.get("dpi")
        if dpi:
            try:
                d = float(dpi[0])
                if d > 1:
                    e.file_dpi = d
            except Exception:
                pass
        e.compression = str(im.info.get("compression") or "")
        try:
            e.frames = int(getattr(im, "n_frames", 1) or 1)
        except Exception:
            e.frames = 1
        if e.kind == "TIFF":
            try:
                tags = im.tag_v2
                if 37724 in tags:                  # Photoshop-Ebenen (ImageSourceData)
                    e.layers = True
                bps = tags.get(258)
                if bps:
                    e.bits = int(bps[0] if isinstance(bps, (tuple, list)) else bps)
                extra = tags.get(338)
                if extra:
                    e.alpha = True
            except Exception:
                pass
        if e.kind == "JPEG":
            try:
                exif = im.getexif()
                e.orientation = int(exif.get(0x0112, 1) or 1)
            except Exception:
                pass
        if e.kind == "PNG":
            bd = im.info.get("bitdepth") or (16 if im.mode.startswith("I;16") else None)
            if bd:
                e.bits = int(bd)
            elif im.mode in ("I", "I;16", "I;16B"):
                e.bits = 16
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):
            e.bits = 16
    m = e.mode
    e.space = ("CMYK" if m == "CMYK" else "Lab" if m == "LAB" else
               "Graustufen" if m in ("1", "L", "LA", "I", "I;16", "I;16B", "I;16L", "F", "La")
               else "RGB")
    if m in ("RGBA", "LA", "PA", "La", "RGBa") or (m == "P" and _has_trns(path)):
        e.alpha = True
    if e.icc is not None:
        sp = _icc_space(e.icc)
        want = {"RGB": "RGB", "CMYK": "CMYK", "Graustufen": "GRAY", "Lab": "Lab"}[e.space]
        if sp != want:
            e.notes.append(f"Eingebettetes Profil passt nicht zum Farbraum ({sp} statt {want}) – "
                           "ignoriert.")
            e.icc = None
        else:
            e.icc_desc = _icc_desc(e.icc)
    return e


def _has_trns(path):
    try:
        with Image.open(path) as im:
            return "transparency" in im.info
    except Exception:
        return False


def _gray16(im):
    a = np.asarray(im, dtype=np.uint32 if im.mode == "I" else np.uint16)
    if im.mode == "I":
        a = np.clip(a, 0, 65535).astype(np.uint16)
    return a.astype(">u2").tobytes()


def _image_xobject(pdf, e):
    """Bild-XObject für ein Bild (JPEG unverändert, sonst Flate)."""
    d = pikepdf.Dictionary(Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image,
                           Width=e.w, Height=e.h)
    ncomp = {"RGB": 3, "CMYK": 4, "Graustufen": 1, "Lab": 3}[e.space]
    if e.space == "Lab":
        cs = pikepdf.Array([pikepdf.Name.Lab, pikepdf.Dictionary(
            WhitePoint=[0.9642, 1.0, 0.8249], Range=[-128, 127, -128, 127])])
    elif e.icc is not None:
        icc = pikepdf.Stream(pdf, e.icc)
        icc["/N"] = ncomp
        cs = pikepdf.Array([pikepdf.Name.ICCBased, icc])
    else:
        cs = pikepdf.Name({"RGB": "/DeviceRGB", "CMYK": "/DeviceCMYK",
                           "Graustufen": "/DeviceGray"}[e.space])
    smask = None
    if e.kind == "JPEG" and e.mode in ("RGB", "L", "CMYK") and e.frames == 1:
        with open(e.path, "rb") as f:
            raw = f.read()
        st = pikepdf.Stream(pdf, raw)
        st.update(d)
        st["/ColorSpace"] = cs
        st["/BitsPerComponent"] = 8
        st["/Filter"] = pikepdf.Name.DCTDecode
        if e.mode == "CMYK" and _jpeg_adobe(raw):
            st["/Decode"] = pikepdf.Array([1, 0] * 4)
        return st
    with Image.open(e.path) as im:
        im.seek(0)
        im.load()
        m = im.mode
        alpha = None
        bits = 8
        if m == "P":
            im = im.convert("RGBA" if e.alpha else "RGB")
            m = im.mode
        if m in ("RGBA", "RGBa"):
            alpha = im.getchannel("A")
            im = im.convert("RGB")
        elif m in ("LA", "La"):
            alpha = im.getchannel("A")
            im = im.convert("L")
        elif m == "PA":
            im = im.convert("RGBA")
            alpha = im.getchannel("A")
            im = im.convert("RGB")
        elif m == "1":
            im = im.convert("L")
        elif m == "F":
            a = np.asarray(im, dtype=np.float32)
            hi = float(a.max()) or 1.0
            im = Image.fromarray(np.clip(a / hi * 255, 0, 255).astype(np.uint8), "L")
        elif m == "RGBX":
            im = im.convert("RGB")
        elif m == "YCbCr":
            im = im.convert("RGB")
        if im.mode in ("I", "I;16", "I;16B", "I;16L"):
            data = _gray16(im)
            bits = 16
        elif im.mode == "LAB":
            a = np.asarray(im).copy()
            data = a.tobytes()               # L 0..255, a/b als vorzeichenbehaftete Bytes
        else:
            data = im.tobytes()
        if alpha is not None and np.asarray(alpha).min() < 255:
            sm = pikepdf.Stream(pdf, zlib.compress(alpha.tobytes(), 3))
            sm.update(pikepdf.Dictionary(Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image,
                                         Width=e.w, Height=e.h, BitsPerComponent=8,
                                         ColorSpace=pikepdf.Name.DeviceGray,
                                         Filter=pikepdf.Name.FlateDecode))
            smask = sm
    st = pikepdf.Stream(pdf, zlib.compress(data, 3))
    st.update(d)
    st["/ColorSpace"] = cs
    st["/BitsPerComponent"] = bits
    st["/Filter"] = pikepdf.Name.FlateDecode
    if e.space == "Lab":
        # Pillow-LAB: a/b als Bytes mit Vorzeichen -> 0..255 entspricht -128..127 nach +128
        a = np.frombuffer(data, dtype=np.uint8).reshape(e.h, e.w, 3).copy()
        a[..., 1:] = (a[..., 1:].view(np.int8).astype(np.int16) + 128).astype(np.uint8)
        st.write(zlib.compress(a.tobytes(), 3), filter=pikepdf.Name.FlateDecode)
        st["/Decode"] = pikepdf.Array([0, 100, -128, 127, -128, 127])
    if smask is not None:
        st["/SMask"] = smask
    return st


def _content(wpt, hpt):
    return f"q {wpt:.4f} 0 0 {hpt:.4f} 0 0 cm /Im0 Do Q\n".encode("ascii")


class ImageDoc:
    """Mehrere Bilder als eine PDF (eine Seite je Bild)."""

    def __init__(self, paths, ppi, work):
        self.work = work
        self.entries = []
        self.errors = []
        for p in paths:
            try:
                self.entries.append(read_entry(p, ppi))
            except Exception as ex:
                self.errors.append((p, str(ex)))
        key = "|".join(f"{e.path}:{os.path.getmtime(e.path):.0f}:{os.path.getsize(e.path)}"
                       for e in self.entries)
        self.key = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
        self.base = os.path.join(work, f"img_{self.key}.pdf")

    def build_base(self):
        """Basis-PDF mit allen Bilddaten (einmal je Bildsatz)."""
        if os.path.isfile(self.base):
            return self.base
        pdf = pikepdf.new()
        for e in self.entries:
            xo = _image_xobject(pdf, e)
            wpt, hpt = e.size_pt()
            page = pikepdf.Dictionary(
                Type=pikepdf.Name.Page,
                MediaBox=[0, 0, wpt, hpt],
                Resources=pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=xo)),
                Contents=pikepdf.Stream(pdf, _content(wpt, hpt)))
            pdf.pages.append(pikepdf.Page(page))
        pdf.docinfo["/Title"] = ", ".join(e.name for e in self.entries)[:200]
        tmp = self.base + ".tmp"
        pdf.save(tmp)
        pdf.close()
        os.replace(tmp, self.base)
        return self.base

    def pdf_for_sizes(self):
        """PDF mit den aktuellen Ausgabegrößen (Dateiname enthält die Größen)."""
        self.build_base()
        sig = hashlib.sha1(";".join(f"{e.ppi:.4f}" for e in self.entries)
                           .encode("ascii")).hexdigest()[:10]
        out = os.path.join(self.work, f"img_{self.key}_{sig}.pdf")
        if os.path.isfile(out):
            return out
        with pikepdf.open(self.base) as pdf:
            for e, page in zip(self.entries, pdf.pages):
                wpt, hpt = e.size_pt()
                box = pikepdf.Array([0, 0, round(wpt, 4), round(hpt, 4)])
                page.obj["/MediaBox"] = box
                page.obj["/TrimBox"] = box
                page.obj["/Contents"] = pikepdf.Stream(pdf, _content(wpt, hpt))
            tmp = out + ".tmp"
            pdf.save(tmp)
        os.replace(tmp, out)
        return out


def clean_work(work, keep_hours=24):
    import time
    now = time.time()
    try:
        for n in os.listdir(work):
            p = os.path.join(work, n)
            if now - os.path.getmtime(p) > keep_hours * 3600:
                try:
                    os.remove(p)
                except OSError:
                    pass
    except OSError:
        pass


def entry_findings(e, index, n_total, ppi_warn, ppi_err):
    """Preflight-Einträge für ein Bild: (Stufe, Titel, Text)."""
    out = []
    pre = f"Bild {index + 1}: " if n_total > 1 else ""
    bw, bh = e.size_cm()
    info = [f"Datei: {e.path}" if getattr(e, "path", "") else f"Datei: {e.name}",
            f"Format: {e.kind}",
            f"Pixelmaß: {e.w} × {e.h} px",
            f"Farbraum: {e.space}, {e.bits} Bit" + (", mit Transparenz" if e.alpha else ""),
            "Profil: " + (e.icc_desc or "eingebettet") if e.icc is not None else
            "Profil: keines eingebettet",
            f"Auflösungsangabe der Datei: {_fmt(e.file_dpi, 0)} dpi" if e.file_dpi else
            "Auflösungsangabe der Datei: keine",
            f"Ausgabegröße: {_fmt(bw)} × {_fmt(bh)} cm bei {_fmt(e.ppi, 0)} ppi "
            "(änderbar über die Größe in der Werkzeugleiste)"]
    out.append(("info", f"{pre}{e.name}: {e.w} × {e.h} px, {_fmt(bw)} × {_fmt(bh)} cm",
                "\n".join(info)))
    if e.ppi < ppi_err:
        out.append(("error", f"{pre}Auflösung {_fmt(e.ppi, 0)} ppi bei {_fmt(bw)} × {_fmt(bh)} cm",
                    f"Bei der gewählten Ausgabegröße hat das Bild nur {_fmt(e.ppi, 0)} ppi "
                    f"(Fehler unter {_fmt(ppi_err, 0)} ppi, Einstellungen → Prüfung)."))
    elif e.ppi < ppi_warn:
        out.append(("warn", f"{pre}Auflösung {_fmt(e.ppi, 0)} ppi bei {_fmt(bw)} × {_fmt(bh)} cm",
                    f"Bei der gewählten Ausgabegröße hat das Bild {_fmt(e.ppi, 0)} ppi "
                    f"(Warnung unter {_fmt(ppi_warn, 0)} ppi, Einstellungen → Prüfung). "
                    "Für große Formate mit Betrachtungsabstand oft ausreichend."))
    # RGB ohne Profil meldet die Farbprüfung („RGB-Bild (DeviceRGB)“, abhängig vom Profil)
    if e.icc is None and e.space == "CMYK":
        out.append(("info", f"{pre}CMYK ohne eingebettetes Profil",
                    "Die CMYK-Werte werden wie DeviceCMYK behandelt: im CMYK-Modus unverändert, im "
                    "Druckermodus über das Referenzprofil (Einstellungen → Farbe, sonst ISO Coated "
                    "v2)."))
    elif e.icc is not None and e.space == "CMYK":
        out.append(("info", f"{pre}CMYK mit eingebettetem Profil",
                    f"Profil „{e.icc_desc or 'eingebettet'}“ – die CMYK-Werte werden über dieses "
                    "Profil umgerechnet (im CMYK-Modus nur, wenn es vom Ausgabeprofil abweicht)."))
    if e.bits > 8:
        out.append(("info", f"{pre}{e.bits} Bit je Kanal",
                    "Angezeigt und gemessen wird mit 8 Bit je Kanal; für den Softproof ohne "
                    "sichtbaren Unterschied."))
    if e.alpha:
        out.append(("info", f"{pre}Transparenz (Alphakanal)",
                    "Transparente Bereiche werden auf dem Papier dargestellt (nicht bedruckt). "
                    "Ob der RIP den Alphakanal auswertet, hängt von dessen Einstellungen ab."))
    if e.layers:
        out.append(("warn", f"{pre}TIFF mit Photoshop-Ebenen",
                    "Gezeigt wird die gespeicherte Gesamtansicht (das Composite), nicht die "
                    "einzelnen Ebenen. Fehlt beim Speichern die Kompatibilitätsansicht, kann sie "
                    "veraltet oder leer sein."))
    if e.frames > 1:
        out.append(("info", f"{pre}{e.frames} Seiten/Bilder in der Datei",
                    "Gezeigt wird nur das erste Bild der Datei."))
    if e.orientation not in (1, 0):
        out.append(("info", f"{pre}EXIF-Ausrichtung {e.orientation}",
                    "Die Datei enthält eine Drehanweisung (EXIF). ProofView zeigt die Pixel so, "
                    "wie sie gespeichert sind; Fotoprogramme drehen das Bild meist automatisch, "
                    "RIPs nicht immer."))
    for n in e.notes:
        out.append(("info", f"{pre}Hinweis", n))
    return out
