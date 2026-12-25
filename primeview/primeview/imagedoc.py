"""Bilddateien öffnen (JPG, PNG, TIFF) – seit 1.8.37.

Wie SVG (svgdoc.py) und Illustrator (aidoc.py): das Bild wird beim Öffnen in eine temporäre PDF verpackt
(%TEMP%\\PrimeView\\Bilder\\<hash>\\<Name>.pdf), danach funktioniert alles wie bei PDFs (Umrisse, Objektauswahl,
Schneidekontur/Lack/Weiß, Überfüllung, Zuschneiden, Übergaben, Drucken). Die Bilddatei selbst wird nie verändert,
gespeichert wird als PDF.

Grundlage ist `imagedoc.py` aus ProofView 2.0.23 (Kopie, nicht gemeinsam gepflegt – ProofView hat dazu Bildgröße-
Dialog und Preflight). Abweichungen in PrimeView:
  * Seitengröße aus der Einstellung „Bilder öffnen mit … ppi“ (`image_ppi`, Standard 120); die Auflösungsangabe der
    Datei steht nur als Info in der Statuszeile. Größe danach über „Zuschneiden und skalieren“.
  * Mehrseitige TIFFs: jede Seite der Datei wird eine Seite (ProofView zeigt nur die erste).
  * EXIF-/TIFF-Ausrichtung (Drehung 90/180/270°) wird als /Rotate der Seite übernommen (die Pixel bleiben unverändert);
    gespiegelte Ausrichtungen werden nur gemeldet.
  * TrimBox = MediaBox = Bild.

Bilddaten: JPEG unverändert als DCTDecode (Adobe-APP14-CMYK mit /Decode [1 0 …]), sonst Flate; eingebettetes
ICC-Profil nur, wenn es zum Farbraum passt; Alpha als SMask; 16-Bit-Graustufen als 16 Bit; Lab mit /Decode.
"""
import hashlib
import io
import os
import tempfile
import zlib

IMAGE_EXT = (".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff")
FILTER_PART = "*.jpg *.jpeg *.jpe *.png *.tif *.tiff"
MM_PER_IN = 25.4
MIN_PPI, MAX_PPI = 1.0, 2400.0
DEFAULT_PPI = 120.0
ROTATE = {3: 180, 6: 90, 8: 270}          # EXIF-Ausrichtung → /Rotate (im Uhrzeigersinn)


def is_image(path):
    return os.path.splitext(str(path))[1].lower() in IMAGE_EXT


def _fmt(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


def _work_dir():
    d = os.path.join(tempfile.gettempdir(), "PrimeView", "Bilder")
    os.makedirs(d, exist_ok=True)
    return d


class ImageEntry:
    """Ein Bild (bzw. eine Seite eines mehrseitigen TIFFs)."""

    def __init__(self, path, ppi, frame=0):
        self.path = os.path.abspath(path)
        self.name = os.path.basename(path)
        self.frame = frame
        self.ppi = float(ppi)
        self.notes = []
        self.w = self.h = 0
        self.mode = ""
        self.space = ""                  # „RGB“, „CMYK“, „Graustufen“, „Lab“
        self.bits = 8
        self.icc = None
        self.icc_desc = ""
        self.file_dpi = None
        self.alpha = False
        self.fmt = ""
        self.kind = ""                   # „JPEG“, „PNG“, „TIFF“
        self.orientation = 1
        self.layers = False
        self.frames = 1

    def size_pt(self):
        return self.w / self.ppi * 72.0, self.h / self.ppi * 72.0

    def size_mm(self):
        """Größe wie angezeigt (mit Drehung)."""
        w, h = self.w / self.ppi * MM_PER_IN, self.h / self.ppi * MM_PER_IN
        return (h, w) if ROTATE.get(self.orientation) in (90, 270) else (w, h)

    def describe(self):
        w, h = self.size_mm()
        prof = f"Profil „{self.icc_desc}“" if self.icc is not None and self.icc_desc else \
            ("Profil eingebettet" if self.icc is not None else "ohne Profil")
        dpi = f", Datei {_fmt(self.file_dpi, 0)} dpi" if self.file_dpi else ""
        return (f"{self.w} × {self.h} px, {self.space} {self.bits} Bit"
                + (" mit Transparenz" if self.alpha else "") + f", {prof}, {_fmt(self.ppi, 0)} ppi{dpi} → "
                f"{_fmt(w)} × {_fmt(h)} mm")


def _icc_space(data):
    try:
        return data[16:20].decode("ascii").strip()
    except Exception:
        return ""


def _icc_desc(data):
    try:
        from PIL import ImageCms
        p = ImageCms.ImageCmsProfile(io.BytesIO(data))
        return (p.profile.profile_description or "").strip()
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
        if marker == 0xDA:
            break
        i += 2 + seg
    return False


def read_entries(path, ppi):
    """Alle Bilder einer Datei (mehrseitige TIFFs: je Seite ein Eintrag)."""
    from PIL import Image
    with Image.open(path) as im:
        try:
            n = int(getattr(im, "n_frames", 1) or 1)
        except Exception:
            n = 1
    out = []
    for k in range(n):
        e = _read_one(path, ppi, k)
        e.frames = n
        out.append(e)
    return out


def _read_one(path, ppi, frame):
    from PIL import Image
    e = ImageEntry(path, ppi, frame)
    with Image.open(path) as im:
        if frame:
            im.seek(frame)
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
        try:
            e.orientation = int(im.getexif().get(0x0112, 1) or 1)
        except Exception:
            e.orientation = 1
        if e.kind == "TIFF":
            try:
                tags = im.tag_v2
                if 37724 in tags:
                    e.layers = True
                bps = tags.get(258)
                if bps:
                    e.bits = int(bps[0] if isinstance(bps, (tuple, list)) else bps)
                if tags.get(338):
                    e.alpha = True
            except Exception:
                pass
        if e.kind == "PNG":
            bd = im.info.get("bitdepth")
            if bd:
                e.bits = int(bd)
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):
            e.bits = 16
        if im.mode == "P" and "transparency" in im.info:
            e.alpha = True
    m = e.mode
    e.space = ("CMYK" if m == "CMYK" else "Lab" if m == "LAB" else
               "Graustufen" if m in ("1", "L", "LA", "I", "I;16", "I;16B", "I;16L", "F", "La") else "RGB")
    if m in ("RGBA", "LA", "PA", "La", "RGBa"):
        e.alpha = True
    if e.icc is not None:
        sp = _icc_space(e.icc)
        want = {"RGB": "RGB", "CMYK": "CMYK", "Graustufen": "GRAY", "Lab": "Lab"}[e.space]
        if sp != want:
            e.notes.append(f"eingebettetes Profil passt nicht zum Farbraum ({sp} statt {want}) – ignoriert")
            e.icc = None
        else:
            e.icc_desc = _icc_desc(e.icc)
    if e.orientation in (2, 4, 5, 7):
        e.notes.append(f"EXIF-Ausrichtung {e.orientation} (gespiegelt) nicht übernommen")
    if e.layers:
        e.notes.append("TIFF mit Photoshop-Ebenen – gezeigt wird die gespeicherte Gesamtansicht")
    return e


def _gray16(im):
    import numpy as np
    a = np.asarray(im)
    a = np.clip(a.astype(np.int64), 0, 65535).astype(np.uint16)
    return a.astype(">u2").tobytes()


def _image_xobject(pdf, e):
    """Bild-XObject (JPEG unverändert, sonst Flate)."""
    import numpy as np
    import pikepdf
    from PIL import Image
    d = pikepdf.Dictionary(Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image, Width=e.w, Height=e.h)
    ncomp = {"RGB": 3, "CMYK": 4, "Graustufen": 1, "Lab": 3}[e.space]
    if e.space == "Lab":
        cs = pikepdf.Array([pikepdf.Name.Lab, pikepdf.Dictionary(
            WhitePoint=[0.9642, 1.0, 0.8249], Range=[-128, 127, -128, 127])])
    elif e.icc is not None:
        icc = pikepdf.Stream(pdf, e.icc)
        icc["/N"] = ncomp
        cs = pikepdf.Array([pikepdf.Name.ICCBased, icc])
    else:
        cs = pikepdf.Name({"RGB": "/DeviceRGB", "CMYK": "/DeviceCMYK", "Graustufen": "/DeviceGray"}[e.space])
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
    smask = None
    with Image.open(e.path) as im:
        if e.frame:
            im.seek(e.frame)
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
        elif m in ("RGBX", "YCbCr"):
            im = im.convert("RGB")
        if im.mode in ("I", "I;16", "I;16B", "I;16L"):
            data = _gray16(im)
            bits = 16
        elif im.mode == "LAB":
            a = np.asarray(im).copy()
            a[..., 1:] = (a[..., 1:].view(np.int8).astype(np.int16) + 128).astype(np.uint8)
            data = a.tobytes()
        else:
            data = im.tobytes()
        if alpha is not None and np.asarray(alpha).min() < 255:
            sm = pikepdf.Stream(pdf, zlib.compress(alpha.tobytes(), 6))
            sm.update(pikepdf.Dictionary(Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image,
                                         Width=e.w, Height=e.h, BitsPerComponent=8,
                                         ColorSpace=pikepdf.Name.DeviceGray, Filter=pikepdf.Name.FlateDecode))
            smask = sm
    st = pikepdf.Stream(pdf, zlib.compress(data, 6))
    st.update(d)
    st["/ColorSpace"] = cs
    st["/BitsPerComponent"] = bits
    st["/Filter"] = pikepdf.Name.FlateDecode
    if e.space == "Lab":
        st["/Decode"] = pikepdf.Array([0, 100, -128, 127, -128, 127])
    if smask is not None:
        st["/SMask"] = smask
    return st


class ImgResult:
    def __init__(self, pdf, entries):
        self.pdf = pdf
        self.entries = entries

    @property
    def notes(self):
        out = []
        for e in self.entries:
            for n in e.notes:
                if n not in out:
                    out.append(n)
        return out

    def message(self):
        e = self.entries[0]
        head = f"Bild {e.name}: " + e.describe()
        if len(self.entries) > 1:
            head += f" · {len(self.entries)} Seiten"
        return head + "".join(" · " + n for n in self.notes)


def convert(path, ppi=DEFAULT_PPI):
    """Bilddatei in eine temporäre PDF verpacken (Cache je Pfad, Stand, Größe und ppi)."""
    import pikepdf
    ppi = min(MAX_PPI, max(MIN_PPI, float(ppi or DEFAULT_PPI)))
    entries = read_entries(path, ppi)
    if not entries:
        raise ValueError("keine Bilddaten gefunden")
    st = os.stat(path)
    key = hashlib.sha1(f"{os.path.abspath(path)}|{st.st_mtime}|{st.st_size}|{ppi:.3f}".encode("utf-8")
                       ).hexdigest()[:10]
    folder = os.path.join(_work_dir(), key)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".pdf")
    if os.path.isfile(out) and os.path.getsize(out) > 0:
        return ImgResult(out, entries)
    pdf = pikepdf.new()
    for e in entries:
        xo = _image_xobject(pdf, e)
        wpt, hpt = e.size_pt()
        box = pikepdf.Array([0, 0, round(wpt, 4), round(hpt, 4)])
        page = pikepdf.Dictionary(
            Type=pikepdf.Name.Page, MediaBox=box, TrimBox=box,
            Resources=pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=xo)),
            Contents=pikepdf.Stream(pdf, f"q {wpt:.4f} 0 0 {hpt:.4f} 0 0 cm /Im0 Do Q\n".encode("ascii")))
        if e.orientation in ROTATE:
            page["/Rotate"] = ROTATE[e.orientation]
        pdf.pages.append(pikepdf.Page(page))
    pdf.docinfo["/Title"] = os.path.basename(path)
    pdf.docinfo["/Creator"] = "PrimeView"
    tmp = out + ".tmp"
    pdf.save(tmp)
    pdf.close()
    os.replace(tmp, out)
    return ImgResult(out, entries)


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
