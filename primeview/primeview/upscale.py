"""Bild hochrechnen (Punkt 101, seit 1.9.0).

Zwei Verfahren:
- „Klassisch“: Lanczos je Kanal (Pillow, Gleitkomma) mit wählbarem Nachschärfen (Unscharf maskieren). Farbraum
  (Grau/RGB/CMYK/Lab), 8 und 16 Bit, ICC-Profil, /Decode und Alpha (SMask) bleiben unverändert.
- „KI (Real-ESRGAN)“: externes Programm realesrgan-ncnn-vulkan.exe (bzw. upscayl-bin.exe, gleiche Befehlszeile),
  nicht mitgeliefert, Pfad in den Einstellungen. Die Modelle rechnen meist 4× (seit 1.9.8 alle Modelle im Ordner
  models wählbar, Faktor aus dem Namen); die Zielgröße wird danach klassisch
  (ohne Schärfen) erreicht. RGB direkt, Grau über drei gleiche Kanäle, CMYK als zwei Pseudo-RGB-Bilder (C/M/Y und
  K/K/K – mögliche Farbsäume), Lab und 16 Bit nur klassisch. Alpha wird immer klassisch hochgerechnet.

Das Bild wird in einer Kopie der Seite ersetzt (gleiche Lage und Größe, nur mehr Pixel); der Seiteninhalt bleibt
unverändert (kein Text in Kurven wie bei anderen Objekt-Bearbeitungen)."""
import io
import math
import os
import subprocess
import tempfile
import threading
import time
import zlib

import pikepdf

CLASSIC, AI = "classic", "ai"
MODELS = [("realesrgan-x4plus", "Foto (realesrgan-x4plus)"),
          ("realesrgan-x4plus-anime", "Grafik / Flächen (realesrgan-x4plus-anime)")]
SHARPEN = [(0, "aus"), (1, "leicht"), (2, "mittel")]
SHARPEN_AMOUNT = {0: 0.0, 1: 0.35, 2: 0.7}
JPEG_KEEP, JPEG_LOSSLESS = "jpeg", "flate"
EXE_NAMES = ("realesrgan-ncnn-vulkan.exe", "upscayl-bin.exe", "realesrgan-ncnn-vulkan", "upscayl-bin")
MAX_PIXELS = 250e6           # Zielgröße höchstens (Pixel)
AI_MAX_PIXELS = 400e6        # Zwischenbild der KI (4×) höchstens
_PLAIN = {"/FlateDecode", "/LZWDecode", "/ASCII85Decode", "/ASCIIHexDecode", "/RunLengthDecode"}


class Cancelled(Exception):
    pass


class GpuFailed(RuntimeError):
    """Real-ESRGAN hat einen Vulkan-Fehler gemeldet (z. B. „vkQueueSubmit failed -4“ = Gerät verloren) oder ein leeres
    Bild geliefert – mit kleinerer Kachel neu versuchen."""
    pass


# Meldungen von realesrgan-ncnn-vulkan, nach denen die übrigen Kacheln leer (schwarz) geschrieben werden; das Programm
# beendet sich trotzdem mit Rückgabewert 0 (gesehen mit Intel UHD Graphics 770: ab ca. 28 % „vkQueueSubmit failed -4“).
GPU_ERRORS = ("vkqueuesubmit failed", "vkwaitforfences failed", "vkallocatememory failed", "vkcreate", "device lost",
              "vk_error", "out of device memory")
TILES = (128, 64, 32)          # Kachelgrößen für neue Versuche (nach „automatisch“ bzw. dem eingestellten Wert)
TILE_CHOICES = (0, 400, 200, 128, 64, 32)
LAST_TILE = None               # Kachelgröße des letzten erfolgreichen KI-Laufs (0 = automatisch) – app merkt sie sich


def _gpu_error(line):
    t = line.lower()
    return any(k in t for k in GPU_ERRORS)


def _empty_result(src, out):
    """Hat Real-ESRGAN (teilweise) schwarz geliefert, wo das Original Inhalt hat? Vergleich der Anteile reiner
    Nullpixel (alle Kanäle 0) – ESRGAN macht aus dunklen Stellen kaum exakte Nullen. Zusätzlich je Zeilenband (leere
    Kacheln liegen als Rechtecke im Bild)."""
    import numpy as np
    if out.size == 0:
        return True
    src_dark = float(np.mean(np.all(src <= 3, axis=2)))
    zero = np.all(out == 0, axis=2)
    if float(np.mean(zero)) > src_dark + 0.03:
        return True
    h = zero.shape[0]
    hs = src.shape[0]
    for k in range(8):                                     # je Achtel der Höhe
        a, b = h * k // 8, h * (k + 1) // 8
        sa, sb = hs * k // 8, max(hs * k // 8 + 1, hs * (k + 1) // 8)
        if b > a and float(np.mean(zero[a:b])) > float(np.mean(np.all(src[sa:sb] <= 3, axis=2))) + 0.25:
            return True
    return False


def _pil():
    """Pillow ohne Grenze „Decompression Bomb“ (Real-ESRGAN liefert bis 400 MP, Pillow bricht ab 179 MP ab)."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    return Image


# ---------------------------------------------------------------------------
# Programm suchen
# ---------------------------------------------------------------------------
def _candidates():
    out = []
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "USERPROFILE"):
        b = os.environ.get(env)
        if b:
            out += [os.path.join(b, "Real-ESRGAN"), os.path.join(b, "realesrgan-ncnn-vulkan"),
                    os.path.join(b, "Upscayl", "resources", "bin"), os.path.join(b, "Programs", "Upscayl",
                                                                                "resources", "bin")]
    out += [r"C:\Tools\Real-ESRGAN", r"C:\Real-ESRGAN", r"C:\Tools\realesrgan-ncnn-vulkan"]
    out += [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return out


def find_esrgan(cfg=""):
    """Pfad zu realesrgan-ncnn-vulkan.exe / upscayl-bin.exe oder ""."""
    if cfg and os.path.isfile(cfg):
        return cfg
    for d in _candidates():
        for n in EXE_NAMES:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return ""


def models_dir(exe):
    """Ordner mit den Modellen (models neben dem Programm, bei Upscayl ../models)."""
    d = os.path.dirname(exe)
    for m in (os.path.join(d, "models"), os.path.join(os.path.dirname(d), "models")):
        if os.path.isdir(m):
            return m
    return os.path.join(d, "models")


# Bekannte Modelle (seit 1.9.8, Punkt 116): Schlüssel = Dateiname ohne Endung → (Anzeige, Hinweis, Lizenz). Weitere
# Modelle im Ordner models erscheinen mit ihrem Dateinamen. Lizenzen laut OpenModelDB bzw. Real-ESRGAN (ohne Gewähr).
KNOWN = {
    "realesrgan-x4plus": ("Foto (realesrgan-x4plus)", "scharf, glättet Haut und Flächen stark", "BSD-3"),
    "realesr-general-x4v3": ("Foto natürlich (realesr-general-x4v3)", "weniger Glättung als x4plus, schnell",
                             "BSD-3"),
    "RealESRGAN_General_x4_v3": ("Foto natürlich (RealESRGAN_General_x4_v3)", "weniger Glättung als x4plus, schnell",
                                 "BSD-3"),
    "RealESRGAN_General_WDN_x4_v3": ("Foto entrauscht (RealESRGAN_General_WDN_x4_v3)",
                                     "wie General x4v3, entrauscht stärker (glatter)", "BSD-3"),
    "4x_NMKD-Superscale-SP_178000_G": ("Foto Details (NMKD-Superscale-SP)", "ausgewogen, erhält Details; groß, "
                                       "langsam", "WTFPL"),
    "4x_NMKD-Siax_200k": ("Foto JPEG (NMKD-Siax)", "gut bei JPEG-Bildern, behält Struktur; groß, langsam", ""),
    "4xLSDIRplusC": ("Foto JPEG (LSDIRplusC)", "realistische Fotos, entfernt JPEG-Artefakte", "CC BY 4.0"),
    "4xLSDIR": ("Foto (LSDIR)", "realistische Fotos", "CC BY 4.0"),
    "4xLSDIRCompactC3": ("Foto schnell (LSDIRCompactC3)", "sehr schnell, für Probeläufe", ""),
    "4xNomos8kSC": ("Foto natürlich (Nomos8kSC)", "natürliche Fotos, JPEG-fest", ""),
    "4x-UltraSharp": ("Foto sehr scharf (4x-UltraSharp)", "sehr scharf, kann überschärfen", "CC BY-NC-SA 4.0"),
    "4x_foolhardy_Remacri": ("Foto Struktur (Remacri)", "natürliche Struktur", "CC BY-NC-SA 4.0"),
    "realesrgan-x4plus-anime": ("Grafik / Flächen (realesrgan-x4plus-anime)", "klare Kanten, flache Farben", "BSD-3"),
    "realesr-animevideov3-x4": ("Grafik 4× (realesr-animevideov3-x4)", "klare Kanten, schnell", "BSD-3"),
    "realesr-animevideov3-x3": ("Grafik 3× (realesr-animevideov3-x3)", "klare Kanten, schnell", "BSD-3"),
    "realesr-animevideov3-x2": ("Grafik 2× (realesr-animevideov3-x2)", "klare Kanten, schnell, erfindet am wenigsten",
                                "BSD-3"),
}
NON_COMMERCIAL = ("-NC",)


def model_scale(key):
    """Vergrößerung eines Modells aus dem Namen (4x…, …_x4…, -x2); unbekannt = 4."""
    import re
    m = re.match(r"(?i)^(\d)x", key) or re.search(r"(?i)(?:^|[-_ ])x(\d)(?![0-9])", key)
    if m and m.group(1) in "234":
        return int(m.group(1))
    return 4


def model_hint(key):
    """Kurzer Hinweis zum Modell für den Dialog."""
    lab, hint, lic = KNOWN.get(key, ("", "", ""))
    parts = [hint] if hint else ["eigenes Modell – Wirkung unbekannt"]
    parts.append(f"rechnet {model_scale(key)}×")
    if lic:
        parts.append(f"Lizenz {lic}" + (" – nicht für gewerbliche Nutzung" if any(n in lic for n in NON_COMMERCIAL)
                                        else ""))
    return ", ".join(parts)


def available_models(exe):
    """Alle Modelle im Ordner models, für die .param und .bin vorhanden sind (seit 1.9.8): bekannte zuerst in der
    Reihenfolge von KNOWN, danach weitere mit Dateinamen."""
    if not exe:
        return []
    md = models_dir(exe)
    try:
        names = os.listdir(md)
    except OSError:
        return []
    keys = {n[:-6] for n in names if n.lower().endswith(".param")}
    bins = {n[:-4] for n in names if n.lower().endswith(".bin")}
    keys &= bins
    out = [(k, KNOWN[k][0]) for k in KNOWN if k in keys]
    out += [(k, f"{k} ({model_scale(k)}×)") for k in sorted(keys - set(KNOWN), key=str.lower)]
    return out


# ---------------------------------------------------------------------------
# Bilddaten
# ---------------------------------------------------------------------------
class Info:
    """Eigenschaften eines Bild-XObjects: w, h, bpc, n (Kanäle), family gray|rgb|cmyk|lab|?, jpeg, smask, reason."""

    def __init__(self, x):
        self.w = int(x.get("/Width", 0) or 0)
        self.h = int(x.get("/Height", 0) or 0)
        self.bpc = int(x.get("/BitsPerComponent", 8) or 8)
        flt = x.get("/Filter")
        self.filters = [str(f) for f in flt] if isinstance(flt, pikepdf.Array) else ([str(flt)] if flt else [])
        self.jpeg = bool(self.filters) and self.filters[-1] == "/DCTDecode"
        self.jpx = self.filters == ["/JPXDecode"]        # JPEG 2000 (seit 1.9.11, Punkt 143)
        self.smask = isinstance(x.get("/SMask"), pikepdf.Stream)
        self.family, self.n = _family(x.get("/ColorSpace"))
        self.reason = ""
        self.jpx_mode = None
        if self.jpx:
            self._jpx_header(x)
        if self.reason:
            pass
        elif bool(x.get("/ImageMask", False)):
            self.reason = "Bildmaske (1 Bit)"
        elif isinstance(x.get("/Mask"), pikepdf.Stream):
            self.reason = "Bild mit Maskenbild"
        elif self.family == "indexed":
            self.reason = "Farbpalette (indiziert)"
        elif self.family == "?" or self.n not in (1, 3, 4):
            self.reason = "Farbraum nicht unterstützt"
        elif self.bpc not in (8, 16) or (self.jpeg and self.bpc != 8):
            self.reason = f"{self.bpc} Bit nicht unterstützt"
        elif not (self.jpeg and all(f in _PLAIN for f in self.filters[:-1]) and len(self.filters) == 1) \
                and not self.jpx and not all(f in _PLAIN for f in self.filters):
            self.reason = "Kompression " + "/".join(f.lstrip("/") for f in self.filters) + " nicht unterstützt"
        elif self.w < 2 or self.h < 2:
            self.reason = "zu klein"

    def _jpx_header(self, x):
        """JPEG 2000: Größe, Kanäle und Bittiefe aus dem Bildstrom (Farbraum und /BitsPerComponent fehlen in der PDF
        oft – dann gilt der Bildstrom)."""
        try:
            Image = _pil()
            with Image.open(io.BytesIO(bytes(x.read_raw_bytes()))) as im:
                mode, (w, h) = im.mode, im.size
        except Exception as e:
            self.reason = f"JPEG 2000 nicht lesbar ({e.__class__.__name__})"
            return
        self.jpx_mode = mode
        self.w, self.h = w or self.w, h or self.h
        self.bpc = 16 if mode.startswith("I;16") else 8
        bands = {"L": 1, "LA": 2, "I;16": 1, "I;16B": 1, "I;16L": 1, "RGB": 3, "RGBA": 4, "CMYK": 4,
                 "YCbCr": 3}.get(mode, 0)
        sid = int(x.get("/SMaskInData", 0) or 0)
        if sid and mode in ("LA", "RGBA") and "/ColorSpace" not in x:
            self.reason = "JPEG 2000 mit eingebetteter Transparenz nicht unterstützt"
            return
        if "/ColorSpace" not in x:
            self.family, self.n = {1: ("gray", 1), 3: ("rgb", 3)}.get(bands, ("?", 0))
            if mode == "CMYK":
                self.family, self.n = "cmyk", 4
        if bands < self.n:
            self.reason = "JPEG 2000: Kanäle passen nicht zum Farbraum"

    @property
    def ok(self):
        return not self.reason

    def text(self):
        fam = {"gray": "Grau", "rgb": "RGB", "cmyk": "CMYK", "lab": "Lab"}.get(self.family, self.family)
        return f"{self.w} × {self.h} px, {fam}, {self.bpc} Bit" + (", JPEG" if self.jpeg else "") + \
               (", JPEG 2000" if self.jpx else "") + \
               (", freigestellt" if self.smask else "")


def _family(cs):
    try:
        if isinstance(cs, pikepdf.Name):
            return {"/DeviceGray": ("gray", 1), "/DeviceRGB": ("rgb", 3), "/DeviceCMYK": ("cmyk", 4),
                    "/CalGray": ("gray", 1), "/CalRGB": ("rgb", 3)}.get(str(cs), ("?", 0))
        if isinstance(cs, pikepdf.Array) and len(cs):
            k = str(cs[0])
            if k == "/ICCBased":
                n = int(cs[1].get("/N", 0))
                return ({1: "gray", 3: "rgb", 4: "cmyk"}.get(n, "?"), n)
            if k in ("/CalGray", "/CalRGB"):
                return _family(pikepdf.Name(k))
            if k == "/Lab":
                return ("lab", 3)
            if k == "/Indexed":
                return ("indexed", 1)
            if k in ("/Separation",):
                return ("gray", 1)          # Ein Kanal: wie Grau behandeln (Tonwerte)
            if k == "/DeviceN":
                n = len(cs[1])
                return ("devn", n) if n in (1, 3, 4) else ("?", n)
        if cs is None:
            return ("?", 0)
    except Exception:
        pass
    return ("?", 0)


# ---------------------------------------------------------------------------
# Vereinfachen (Punkt 197, seit 1.15.1): indizierte Bilder und Masken
# ---------------------------------------------------------------------------
def _unpack(data, w, h, bpc):
    """Abtastwerte mit 1/2/4/8 Bit (Zeilen auf Bytes aufgefüllt) als uint8 (h, w)."""
    import numpy as np
    stride = (w * bpc + 7) // 8
    raw = np.frombuffer(data[:stride * h], dtype=np.uint8)
    if raw.size < stride * h:
        raise ValueError("zu wenig Bilddaten")
    raw = raw.reshape(h, stride)
    if bpc == 8:
        return raw[:, :w].copy()
    bits = np.unpackbits(raw, axis=1)[:, :w * bpc]
    if bpc == 1:
        return bits.astype(np.uint8)
    bits = bits.reshape(h, w, bpc)
    weights = (1 << np.arange(bpc - 1, -1, -1)).astype(np.uint8)
    return (bits * weights).sum(axis=2).astype(np.uint8)


def _new_stream(x, data):
    """Neuer Stream in derselben PDF wie x (pikepdf kennt den Besitzer eines Objekts nicht direkt)."""
    tmp = pikepdf.new()
    st = tmp.make_indirect(pikepdf.Stream(tmp, data))
    return st, tmp


def _set_alpha(x, alpha):
    """uint8 (h, w), 255 = deckend, als SMask setzen; /Mask entfällt."""
    import numpy as np
    m = np.ascontiguousarray(alpha, dtype=np.uint8)
    h, w = m.shape
    st, tmp = _new_stream(x, zlib.compress(m.tobytes(), 6))
    st["/Type"] = pikepdf.Name.XObject
    st["/Subtype"] = pikepdf.Name.Image
    st["/Width"] = w
    st["/Height"] = h
    st["/ColorSpace"] = pikepdf.Name.DeviceGray
    st["/BitsPerComponent"] = 8
    st["/Filter"] = pikepdf.Name.FlateDecode
    x["/SMask"] = st.with_same_owner_as(x)
    tmp.close()
    if "/Mask" in x:
        del x["/Mask"]


def needs_normalize(x):
    """Indiziert oder mit Farb-/Bildmaske (ohne SMask, die hätte Vorrang)?"""
    try:
        if bool(x.get("/ImageMask", False)):
            return False
        cs = x.get("/ColorSpace")
        if isinstance(cs, pikepdf.Array) and len(cs) == 4 and str(cs[0]) == "/Indexed":
            return True
        return "/Mask" in x
    except Exception:
        return False


def normalize(x):
    """Bild-XObject in place vereinfachen, damit Hochrechnen, Freistellen, Bearbeiten und Vektorisieren es annehmen:
    indiziert → Grundfarbraum der Palette (8 Bit, Flate, verlustfrei); Farbmaske (/Mask als Bereich) bzw. Maskenbild
    (/Mask als 1-Bit-Bild) → Transparenzmaske (SMask). Rückgabe: Liste der Änderungen (leer = nichts geändert)."""
    import numpy as np
    if not needs_normalize(x):
        return []
    done = []
    w, h = int(x.get("/Width", 0) or 0), int(x.get("/Height", 0) or 0)
    bpc = int(x.get("/BitsPerComponent", 8) or 8)
    if w < 1 or h < 1:
        return []
    cs = x.get("/ColorSpace")
    indexed = isinstance(cs, pikepdf.Array) and len(cs) == 4 and str(cs[0]) == "/Indexed"
    flt = x.get("/Filter")
    filters = [str(f) for f in flt] if isinstance(flt, pikepdf.Array) else ([str(flt)] if flt else [])
    raw = None                                          # Abtastwerte wie gespeichert (für die Farbmaske)
    mask = x.get("/Mask")
    if indexed:
        if any(f in ("/DCTDecode", "/JPXDecode", "/CCITTFaxDecode", "/JBIG2Decode") for f in filters) or \
                bpc not in (1, 2, 4, 8):
            return []
        base, hival, look = cs[1], int(cs[2]), cs[3]
        lut = bytes(look.read_bytes()) if isinstance(look, pikepdf.Stream) else bytes(look)
        nb = _family(base)[1]
        if str(base) == "/DeviceGray" or (isinstance(base, pikepdf.Array) and len(base) and
                                          str(base[0]) in ("/Separation",)):
            nb = 1
        if nb < 1 or len(lut) < (hival + 1) * nb:
            if isinstance(base, pikepdf.Array) and str(base[0]) == "/DeviceN":
                nb = len(base[1])
            if nb < 1 or len(lut) < (hival + 1) * nb:
                return []
        idx = _unpack(bytes(x.read_bytes()), w, h, bpc)
        dec = x.get("/Decode")
        if isinstance(dec, pikepdf.Array) and len(dec) == 2 and float(dec[0]) > float(dec[1]):
            idx = (hival - idx.astype(np.int32)).clip(0, 255).astype(np.uint8)
        raw = idx[..., None]
        pal = np.frombuffer(lut[:(hival + 1) * nb], dtype=np.uint8).reshape(hival + 1, nb)
        pal = np.vstack([pal, np.repeat(pal[-1:], 256 - len(pal), axis=0)]) if len(pal) < 256 else pal
        arr = pal[np.minimum(idx, len(pal) - 1)]
        x.write(zlib.compress(np.ascontiguousarray(arr).tobytes(), 6), filter=pikepdf.Name.FlateDecode)
        x["/ColorSpace"] = base
        x["/BitsPerComponent"] = 8
        for k in ("/Decode", "/DecodeParms"):
            if k in x:
                del x[k]
        done.append(f"Farbpalette ({hival + 1} Farben) aufgelöst")
    if mask is not None and not isinstance(x.get("/SMask"), pikepdf.Stream):
        alpha = None
        if isinstance(mask, pikepdf.Array):             # Farbmaske: Bereiche der gespeicherten Abtastwerte
            rng = [int(float(v)) for v in mask]
            if raw is None:
                info = Info(x)
                if info.ok:
                    raw = read_pixels(x, info)
                    if raw.dtype == np.uint16 and bpc == 8:
                        raw = (raw // 257).astype(np.uint8)
            if raw is not None and len(rng) >= 2 * raw.shape[2]:
                hit = np.ones(raw.shape[:2], dtype=bool)
                for c in range(raw.shape[2]):
                    v = raw[..., c].astype(np.int32)
                    hit &= (v >= rng[2 * c]) & (v <= rng[2 * c + 1])
                alpha = np.where(hit, 0, 255).astype(np.uint8)
                done.append("Farbmaske → Transparenzmaske")
        elif isinstance(mask, pikepdf.Stream):          # Maskenbild (1 Bit): 0 = malen, 1 = ausgespart
            mw, mh = int(mask.get("/Width", 0) or 0), int(mask.get("/Height", 0) or 0)
            try:
                mb = _unpack(bytes(mask.read_bytes()), mw, mh, 1)
                dec = mask.get("/Decode")
                inv = isinstance(dec, pikepdf.Array) and len(dec) == 2 and float(dec[0]) > float(dec[1])
                alpha = np.where((mb == 1) ^ inv, 0, 255).astype(np.uint8)
                done.append("Maskenbild → Transparenzmaske")
            except Exception:
                alpha = None
        if alpha is not None:
            _set_alpha(x, alpha)
        elif not indexed:
            return done
    elif mask is not None and "/Mask" in x:
        del x["/Mask"]                                  # SMask hat ohnehin Vorrang
    return done


def read_pixels(x, info=None):
    """Pixel wie gespeichert (vor /Decode): numpy (h, w, n), uint8 bzw. uint16."""
    import numpy as np
    info = info or Info(x)
    if getattr(info, "jpx", False):         # JPEG 2000 über Pillow/OpenJPEG (143)
        Image = _pil()
        with Image.open(io.BytesIO(bytes(x.read_raw_bytes()))) as im:
            im.load()
            if im.mode == "YCbCr":
                im = im.convert("RGB")
            a = np.asarray(im)
        if a.dtype not in (np.uint8, np.uint16):
            a = np.clip(a, 0, 65535).astype(np.uint16)
        if a.ndim == 3 and a.shape[2] > info.n:
            a = a[..., :info.n]            # Alphakanal ohne SMaskInData: nicht Teil der Bilddaten
        if info.bpc == 16 and a.dtype != np.uint16:
            a = a.astype(np.uint16) * 257
    elif info.jpeg:
        Image = _pil()
        raw = bytes(x.read_raw_bytes())
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            a = np.asarray(im)
            if im.mode == "CMYK":
                from .imagedoc import _jpeg_adobe
                if _jpeg_adobe(raw):
                    a = 255 - a          # Pillow kehrt Adobe-CMYK beim Lesen um – zurück auf die gespeicherten Werte
    else:
        data = bytes(x.read_bytes())
        if info.bpc == 16:
            a = np.frombuffer(data[:info.w * info.h * info.n * 2], dtype=">u2").astype(np.uint16)
        else:
            a = np.frombuffer(data[:info.w * info.h * info.n], dtype=np.uint8)
        a = a.reshape(info.h, info.w, info.n)
    if a.ndim == 2:
        a = a[..., None]
    if a.shape[0] != info.h or a.shape[1] != info.w:
        raise ValueError("Bildgröße passt nicht zu den Daten")
    return a


def effective_ppi(ctm, w, h):
    """(ppi waagerecht, ppi senkrecht) eines Bildes mit w × h Pixeln bei der Bildmatrix ctm."""
    a, b, c, d = [float(v) for v in ctm[:4]]
    wpt, hpt = math.hypot(a, b), math.hypot(c, d)
    return (w * 72.0 / wpt if wpt > 1e-9 else 0.0, h * 72.0 / hpt if hpt > 1e-9 else 0.0)


def target_size(w, h, ppi, target_ppi):
    """Neue Pixelgröße für die Ziel-Auflösung (Faktor nach der kleineren Auflösung) oder None (nicht nötig)."""
    cur = min(ppi) if ppi and min(ppi) > 0 else 0.0
    if cur <= 0 or target_ppi <= cur * 1.01:
        return None
    f = target_ppi / cur
    return max(w + 1, int(round(w * f))), max(h + 1, int(round(h * f)))


# ---------------------------------------------------------------------------
# Rechnen
# ---------------------------------------------------------------------------
def resize_classic(arr, nw, nh, sharpen=1):
    """Lanczos je Kanal in Gleitkomma, danach optional Unscharf maskieren. Gleicher Datentyp wie arr."""
    import numpy as np
    Image = _pil()
    top = 65535.0 if arr.dtype == np.uint16 else 255.0
    amount = SHARPEN_AMOUNT.get(int(sharpen), 0.0)
    f = max(nw / max(1, arr.shape[1]), nh / max(1, arr.shape[0]))
    radius = max(0.8, min(3.0, 0.5 * f))
    out = np.empty((nh, nw, arr.shape[2]), dtype=arr.dtype)
    for ch in range(arr.shape[2]):
        im = Image.fromarray(np.ascontiguousarray(arr[..., ch], dtype=np.float32)).resize((nw, nh), Image.LANCZOS)
        v = np.asarray(im, dtype=np.float32)
        if amount > 0:
            bl = _blur(v, radius)
            v = v + amount * (v - bl)
        out[..., ch] = np.clip(np.rint(v), 0, top).astype(arr.dtype)
    return out


def _box(v, r, axis):
    """Mittelwert über 2r+1 Pixel entlang axis (Ränder fortgesetzt), über kumulierte Summen."""
    import numpy as np
    if r < 1:
        return v
    pad = [(0, 0), (0, 0)]
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(v, pad, mode="edge"), axis=axis, dtype=np.float64)
    n = v.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def _blur(v, sigma):
    """Gauß-Näherung (dreimal Kastenfilter je Richtung)."""
    r = max(1, int(round(sigma * 0.8)))
    for _ in range(3):
        v = _box(_box(v, r, 0), r, 1)
    return v


def _run(exe, rgb, model, tile, progress, cancel, label, share):
    """Ein Lauf von Real-ESRGAN (Faktor des Modells, meist 4×) für ein uint8-RGB-Bild. progress(Anteil 0–1, Text); cancel() → True bricht ab."""
    import numpy as np
    Image = _pil()
    tmp = tempfile.mkdtemp(prefix="pv_up_")
    src = os.path.join(tmp, "in.png")
    dst = os.path.join(tmp, "out.png")
    try:
        Image.fromarray(np.ascontiguousarray(rgb, dtype=np.uint8)).save(src, compress_level=1)
        cmd = [exe, "-i", src, "-o", dst, "-n", model, "-s", str(model_scale(model)), "-f", "png"]
        if tile:
            cmd += ["-t", str(int(tile))]
        md = models_dir(exe)
        if os.path.isdir(md):
            cmd += ["-m", md]
        flags = 0x08000000 if os.name == "nt" else 0         # CREATE_NO_WINDOW
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=os.path.dirname(exe),
                                creationflags=flags)
        state = {"pct": 0.0, "lines": [], "t": time.time()}

        def reader(stream):
            buf = b""
            while True:
                ch = stream.read(1)
                if not ch:
                    break
                if ch in (b"\r", b"\n"):
                    line = buf.decode("utf-8", "replace").strip()
                    buf = b""
                    if line.endswith("%"):
                        try:
                            state["pct"] = float(line.rstrip("%").replace(",", "."))
                            state["t"] = time.time()
                        except ValueError:
                            pass
                    elif line:
                        state["lines"].append(line)
                        if _gpu_error(line):
                            state["gpu"] = line
                else:
                    buf += ch
        ts = [threading.Thread(target=reader, args=(st,), daemon=True) for st in (proc.stderr, proc.stdout)]
        for t in ts:
            t.start()
        t0 = time.time()
        while proc.poll() is None:
            if cancel and cancel():
                proc.kill()
                raise Cancelled()
            if state.get("gpu"):                         # Rest würde schwarz – nicht abwarten
                proc.kill()
                break
            if progress:
                # Real-ESRGAN meldet den Anteil zu Beginn jeder Kachel – nach der letzten Meldung rechnet es noch die
                # letzte Kachel und schreibt dann das (große) PNG. Damit es nicht wie stehengeblieben aussieht:
                idle = time.time() - state["t"]
                txt = f"{label}: {state['pct']:.0f} %"
                if idle > 3:
                    txt += f" – Real-ESRGAN arbeitet ({time.time() - t0:.0f} s)"
                progress(share[0] + share[1] * state["pct"] / 100.0, txt)
            time.sleep(0.05)
        for t in ts:
            t.join(1.0)
        if state.get("gpu"):
            raise GpuFailed(f"Grafikkarte: {state['gpu']}")
        if proc.returncode != 0 or not os.path.isfile(dst):
            msg = "; ".join(state["lines"][-3:]) or f"Rückgabewert {proc.returncode}"
            raise RuntimeError(f"Real-ESRGAN: {msg}")
        if progress:
            progress(share[0] + share[1], f"{label}: Ergebnis der KI einlesen")
        with Image.open(dst) as im:
            im.load()
            out = np.asarray(im).copy() if im.mode == "RGB" else np.asarray(im.convert("RGB"))
        if _empty_result(rgb, out):
            raise GpuFailed("Ergebnis (teilweise) leer/schwarz")
        return out
    finally:
        for f in (src, dst):
            try:
                os.remove(f)
            except OSError:
                pass
        try:
            os.rmdir(tmp)
        except OSError:
            pass


def _tiles(tile):
    """Reihenfolge der Versuche: eingestellte Kachel (0 = automatisch), danach kleinere aus TILES."""
    t = int(tile or 0)
    return [t] + [x for x in TILES if t == 0 or x < t]


def _run_retry(exe, rgb, model, tile, progress, cancel, label, share):
    """_run mit neuen Versuchen bei Grafikfehler bzw. leerem Ergebnis. Rückgabe (Bild, benutzte Kachel, Hinweis)."""
    global LAST_TILE
    tries = _tiles(tile)
    errs = []
    for k, t in enumerate(tries):
        lab = label if k == 0 else f"{label} – neuer Versuch mit Kachel {t}"
        try:
            out = _run(exe, rgb, model, t, progress, cancel, lab, share)
        except GpuFailed as e:
            errs.append(f"Kachel {t or 'automatisch'}: {e}")
            continue
        LAST_TILE = t
        note = f"Kachel {t} (nach Grafikfehler verkleinert)" if k else ""
        return out, t, note
    raise RuntimeError("Real-ESRGAN: Die Grafikkarte hat auch mit kleinster Kachel versagt (" + "; ".join(errs)
                       + "). Bitte „Klassisch“ verwenden oder den Grafiktreiber aktualisieren.")


def upscale_array(arr, info, nw, nh, method=CLASSIC, exe="", model=MODELS[0][0], sharpen=1, tile=0,
                  progress=None, cancel=None, label="Bild"):
    """Pixel hochrechnen. Rückgabe: (neues Array, Hinweis oder "")."""
    import numpy as np
    note = ""
    use_ai = method == AI
    if use_ai:
        if not exe:
            use_ai, note = False, "Real-ESRGAN nicht gefunden – klassisch"
        elif arr.dtype != np.uint8:
            use_ai, note = False, "16 Bit – klassisch"
        elif info.family in ("lab", "devn") or arr.shape[2] not in (1, 3, 4):
            use_ai, note = False, "Farbraum – klassisch"
        elif arr.shape[0] * arr.shape[1] * model_scale(model) ** 2 > AI_MAX_PIXELS:
            use_ai, note = False, "zu groß für die KI – klassisch"
    if not use_ai:
        if progress:
            progress(0.1, f"{label}: klassisch")
        return resize_classic(arr, nw, nh, sharpen), note
    n = arr.shape[2]
    notes = []
    if n == 3:
        out, _t, nt = _run_retry(exe, arr, model, tile, progress, cancel, label, (0.0, 0.9))
        notes.append(nt)
    elif n == 1:
        rgb = np.repeat(arr, 3, axis=2)
        out, _t, nt = _run_retry(exe, rgb, model, tile, progress, cancel, label, (0.0, 0.9))
        notes.append(nt)
        out = np.rint(out.astype(np.float32).mean(axis=2, keepdims=True)).astype(np.uint8)
    else:
        cmy, t1, nt = _run_retry(exe, arr[..., :3], model, tile, progress, cancel, label + " (C/M/Y)", (0.0, 0.45))
        notes.append(nt)
        k, _t, nt = _run_retry(exe, np.repeat(arr[..., 3:4], 3, axis=2), model, t1, progress, cancel, label + " (K)",
                               (0.45, 0.45))
        notes.append(nt)
        kk = np.rint(k.astype(np.float32).mean(axis=2, keepdims=True)).astype(np.uint8)
        out = np.concatenate([cmy, kk], axis=2)
        notes.append("CMYK über die KI (Farbsäume möglich)")
    note = ", ".join(x for x in dict.fromkeys(notes) if x)
    if progress:
        progress(0.92, f"{label}: auf Zielgröße")
    if out.shape[1] != nw or out.shape[0] != nh:
        out = resize_classic(out, nw, nh, 0)
    return out, note


def write_image(x, arr, info, jpeg_mode=JPEG_KEEP, alpha=None):
    """Bilddaten des XObjects x ersetzen (Farbraum, /Decode, /Intent bleiben). alpha: neues SMask-Array (h, w, 1)."""
    import numpy as np
    Image = _pil()
    h, w, n = arr.shape
    if info.jpeg and jpeg_mode == JPEG_KEEP and arr.dtype == np.uint8 and n in (1, 3):
        buf = io.BytesIO()
        Image.fromarray(np.ascontiguousarray(arr[..., 0] if n == 1 else arr)).save(
            buf, "JPEG", quality=95, subsampling=0, optimize=True)
        x.write(buf.getvalue(), filter=pikepdf.Name.DCTDecode)
    else:
        if arr.dtype == np.uint16:
            data = np.ascontiguousarray(arr.astype(">u2")).tobytes()
        else:
            data = np.ascontiguousarray(arr).tobytes()
        x.write(zlib.compress(data, 6), filter=pikepdf.Name.FlateDecode)
        x["/BitsPerComponent"] = 16 if arr.dtype == np.uint16 else 8
    for k in ("/DecodeParms", "/Length1", "/SMaskInData"):
        if k in x:
            del x[k]
    if "/ColorSpace" not in x:              # JPEG 2000 ohne Farbraum in der PDF (Farbraum stand im Bildstrom)
        cs = {"gray": "/DeviceGray", "rgb": "/DeviceRGB", "cmyk": "/DeviceCMYK"}.get(getattr(info, "family", ""))
        if cs:
            x["/ColorSpace"] = pikepdf.Name(cs)
    x["/Width"] = w
    x["/Height"] = h
    if alpha is not None:
        sm = x.get("/SMask")
        if isinstance(sm, pikepdf.Stream):
            a16 = alpha.dtype == np.uint16
            data = np.ascontiguousarray(alpha.astype(">u2") if a16 else alpha).tobytes()
            sm.write(zlib.compress(data, 6), filter=pikepdf.Name.FlateDecode)
            for k in ("/DecodeParms",):
                if k in sm:
                    del sm[k]
            sm["/Width"] = w
            sm["/Height"] = h
            sm["/BitsPerComponent"] = 16 if a16 else 8


def crop_box(vis, w, h, reserve=0.02):
    """Pixelrechteck (x0, y0, x1, y1) des sichtbaren Ausschnitts vis = (u0, v0, u1, v1, …) (Bildkoordinaten 0–1, v = 0
    oben) mit Reserve (Anteil der Ausschnittgröße, mindestens 2 px) oder None, wenn sich Zuschneiden nicht lohnt."""
    u0, v0, u1, v1 = [float(t) for t in vis[:4]]
    mx = max(2.0, (u1 - u0) * w * reserve)
    my = max(2.0, (v1 - v0) * h * reserve)
    x0 = max(0, int(math.floor(u0 * w - mx)))
    y0 = max(0, int(math.floor(v0 * h - my)))
    x1 = min(w, int(math.ceil(u1 * w + mx)))
    y1 = min(h, int(math.ceil(v1 * h + my)))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    if (x1 - x0) * (y1 - y0) >= 0.97 * w * h:
        return None
    return x0, y0, x1, y1


IMAGE_KEYS = ("/Width", "/Height", "/BitsPerComponent", "/ColorSpace", "/SMask", "/Decode", "/Intent", "/Interpolate",
              "/ImageMask", "/Mask", "/Filter", "/DecodeParms", "/Alternates", "/SMaskInData", "/Name", "/Length1",
              "/PVOrigin", "/Metadata", "/OC")


def crop_to_form(pdf, x, box):
    """Hochrechnen nur des sichtbaren Ausschnitts (Punkt 130a, seit 1.9.10): das Bild-XObject x wird zur Form, die ein
    neues Bild (vorerst mit den Originaldaten) genau an die Stelle des Pixelrechtecks box = (x0, y0, x1, y1) im
    Einheitsquadrat setzt – Seiteninhalt, Lage und Beschneidung bleiben unverändert, alle Verweise auf x gelten weiter.
    Rückgabe: das innere Bild-XObject (danach mit process_xobject(…, crop=box) auf den Ausschnitt rechnen)."""
    w, h = int(x.get("/Width")), int(x.get("/Height"))
    x0, y0, x1, y1 = box
    inner = pikepdf.Stream(pdf, bytes(x.read_raw_bytes()))
    for k in list(x.keys()):
        if k in ("/Length",):
            continue
        inner[k] = x[k]
    inner = pdf.make_indirect(inner)
    a, d = (x1 - x0) / w, (y1 - y0) / h
    e, f = x0 / w, 1.0 - y1 / h
    content = f"q {a:.8f} 0 0 {d:.8f} {e:.8f} {f:.8f} cm /PVi Do Q".encode()
    x.write(content)
    for k in IMAGE_KEYS:
        if k in x:
            del x[k]
    x["/Type"] = pikepdf.Name.XObject
    x["/Subtype"] = pikepdf.Name.Form
    x["/FormType"] = 1
    x["/BBox"] = pikepdf.Array([0, 0, 1, 1])
    x["/Resources"] = pikepdf.Dictionary(XObject=pikepdf.Dictionary(PVi=inner))
    return inner


def process_xobject(x, nw, nh, method=CLASSIC, exe="", model=MODELS[0][0], sharpen=1, tile=0,
                    jpeg_mode=JPEG_KEEP, progress=None, cancel=None, label="Bild", crop=None):
    """Ein Bild-XObject auf nw × nh Pixel hochrechnen (in place); crop = (x0, y0, x1, y1): vorher auf dieses
    Pixelrechteck zuschneiden (Punkt 130a). Rückgabe: Hinweis oder ""."""
    normalize(x)                                        # indiziert/Maske → einfaches Bild (197)
    info = Info(x)
    if not info.ok:
        raise ValueError(info.reason)
    if nw * nh > MAX_PIXELS:
        raise ValueError(f"Zielgröße {nw} × {nh} px zu groß")
    arr = read_pixels(x, info)
    if crop:
        arr = np_crop(arr, crop)
    out, note = upscale_array(arr, info, nw, nh, method, exe, model, sharpen, tile, progress, cancel, label)
    alpha = None
    if info.smask:
        sm = x.get("/SMask")
        si = Info(sm)
        if si.ok and si.n == 1:
            if progress:
                progress(0.94, f"{label}: Transparenz")
            a = read_pixels(sm, si)
            if crop:
                if a.shape[0] != info.h or a.shape[1] != info.w:
                    a = resize_classic(a, info.w, info.h, 0)
                a = np_crop(a, crop)
            alpha = resize_classic(a, nw, nh, 0)
        else:
            raise ValueError("Transparenz (SMask) nicht lesbar")
    if cancel and cancel():
        raise Cancelled()
    if progress:
        progress(0.96, f"{label}: Bild schreiben")
    write_image(x, out, info, jpeg_mode, alpha)
    return note


def np_crop(arr, box):
    import numpy as np
    x0, y0, x1, y1 = box
    return np.ascontiguousarray(arr[y0:y1, x0:x1])


# ---------------------------------------------------------------------------
# Vorschau
# ---------------------------------------------------------------------------
def to_rgb_preview(arr, info):
    """Einfaches RGB für die Vorschau (ohne Farbmanagement)."""
    import numpy as np
    a = arr.astype(np.float32)
    if arr.dtype == np.uint16:
        a = a / 257.0
    n = a.shape[2]
    if info.family == "cmyk" and n == 4:
        c, m, y, k = [a[..., i] / 255.0 for i in range(4)]
        rgb = np.stack([(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)], axis=2) * 255.0
    elif info.family == "lab" and n == 3:
        rgb = np.repeat(a[..., :1], 3, axis=2)
    elif n == 1:
        rgb = np.repeat(a, 3, axis=2)
    else:
        rgb = a[..., :3]
    return np.clip(rgb, 0, 255).astype(np.uint8)


def preview_crop(x, f, size=160, center=None, **kw):
    """(vorher, nachher) als RGB-Arrays: Ausschnitt size × size Pixel (Mitte `center` als Anteil 0–1 der Bildbreite/
    -höhe, sonst Bildmitte), vorher pixelweise vergrößert, nachher mit dem gewählten Verfahren – beides in
    Zielauflösung (Faktor f)."""
    import numpy as np
    Image = _pil()
    info = Info(x)
    arr = read_pixels(x, info)
    s = min(size, info.w, info.h)
    cx, cy = center if center else (0.5, 0.5)
    x0 = int(round(cx * info.w - s / 2.0))
    y0 = int(round(cy * info.h - s / 2.0))
    x0 = max(0, min(info.w - s, x0))
    y0 = max(0, min(info.h - s, y0))
    crop = np.ascontiguousarray(arr[y0:y0 + s, x0:x0 + s])
    nw = max(s + 1, int(round(s * f)))
    after, note = upscale_array(crop, info, nw, nw, **kw)
    before = np.asarray(Image.fromarray(to_rgb_preview(crop, info)).resize((nw, nw), Image.NEAREST))
    return before, to_rgb_preview(after, info), note


def thumbnail(x, maxdim=240, box=None):
    """Übersicht des Bildes als RGB-Array (für die Wahl des Vorschauausschnitts, seit 1.9.6); box = (u0, v0, u1, v1)
    als Anteil 0–1 (v = 0 oben): nur dieser Teil (sichtbarer Ausschnitt, seit 1.9.11)."""
    import math
    from .imgedit import small
    info = Info(x)
    arr = read_pixels(x, info)
    if box:
        H, W = arr.shape[:2]
        x0, y0 = max(0, int(math.floor(box[0] * W))), max(0, int(math.floor(box[1] * H)))
        x1, y1 = min(W, int(math.ceil(box[2] * W))), min(H, int(math.ceil(box[3] * H)))
        if x1 - x0 >= 2 and y1 - y0 >= 2:
            arr = arr[y0:y1, x0:x1]
    return to_rgb_preview(small(arr, maxdim), info)
