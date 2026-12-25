"""Bild vektorisieren (Punkt 148, Stufe 1, seit 1.11.0): Bitmap → echte Vektorflächen mit VTracer (MIT-Lizenz,
visioncortex). Vorrang farbige Grafiken (Logos, Schriftzüge, Cliparts):

1. Pixel lesen (wie gespeichert, /Decode beachtet) – die Farben bleiben im Farbraum des Bildes (CMYK bleibt CMYK,
   ICC-/Separation-/DeviceN-Farbräume werden als Füllfarbraum übernommen).
2. Farben reduzieren: k-Means in Lab (aus der RGB-Vorschau) auf `n` Farben; die Füllfarbe einer Farbgruppe ist der
   Mittelwert der Originalwerte ihrer Pixel. Alternativ Schwarzweiß mit Schwelle (dunkle Pixel → Schwarz).
3. Optional Kanten glätten (Modusfilter auf den Farbgruppen) und Hintergrund (häufigste Randfarbe) weglassen;
   Transparenz (SMask unter 50 %) wird nicht nachgezeichnet.
4. VTracer zeichnet die Farbgruppen nach (feste Palette = genau diese Farben), übereinander gestapelt oder
   ausgeschnitten (Mosaik), Kurven oder Geraden, Flecken bis x px entfernt, Eckenwinkel.
5. Das SVG wird in PDF-Pfade (m/l/c/h, f) im Pixelraster des Bildes umgerechnet; eingesetzt an der Stelle des
   Bildes (q … cm … Q) – Lage, Beschneidung und Deckkraft bleiben.
"""
import re

import pikepdf

from . import upscale

MODE_COLOR, MODE_BW = "color", "bw"
BG_MODES = ("keep", "edge", "all")           # Hintergrund behalten / vom Rand aus weglassen / überall weglassen
STACKED, CUTOUT = "stacked", "cutout"
TRACE_SIZES = (1000, 2000, 3000, 0)          # längere Seite fürs Nachzeichnen (0 = Originalgröße)
MAX_TRACE = 6000                             # auch „Original“ wird darauf begrenzt
MAX_PATHS = 20000
SIMPLIFY = (None, 0.5, 1.0, 2.0)             # Knoten reduzieren: aus / leicht / mittel / stark (Toleranz in px)

RESET_KEYS = ("colors", "mode", "threshold")      # beginnen bei jedem Aufruf mit dem Standard (230)
DEFAULTS = dict(mode=MODE_COLOR, colors=8, threshold=128, smooth=1, speckle=4, corner=60, curves=True, simplify=1,
                stack=STACKED, bg="keep", keep_image=False, size=2000)


def available():
    """(True, Version) bzw. (False, Grund)."""
    try:
        import vtracer
    except Exception as e:
        return False, f"VTracer nicht installiert ({e.__class__.__name__})"
    if not hasattr(vtracer, "Config"):
        return False, "VTracer zu alt (ab Version 1.0 nötig)"
    try:
        import importlib.metadata as md
        return True, md.version("vtracer")
    except Exception:
        return True, getattr(vtracer, "__version__", "?")


def _np():
    import numpy as np
    return np


def norm_opts(o):
    d = dict(DEFAULTS)
    d.update({k: v for k, v in (o or {}).items() if k in DEFAULTS})
    d["colors"] = max(2, min(64, int(d["colors"])))
    d["threshold"] = max(1, min(254, int(d["threshold"])))
    d["smooth"] = max(0, min(3, int(d["smooth"])))
    d["speckle"] = max(0, min(128, int(d["speckle"])))
    d["corner"] = max(0, min(180, int(d["corner"])))
    d["simplify"] = max(0, min(len(SIMPLIFY) - 1, int(d["simplify"])))
    d["size"] = int(d["size"]) if int(d["size"]) in TRACE_SIZES else 2000
    d["mode"] = d["mode"] if d["mode"] in (MODE_COLOR, MODE_BW) else MODE_COLOR
    d["stack"] = d["stack"] if d["stack"] in (STACKED, CUTOUT) else STACKED
    d["bg"] = d["bg"] if d["bg"] in BG_MODES else "keep"
    for k in ("curves", "keep_image"):
        d[k] = bool(d[k])
    return d


# ---------------------------------------------------------------------------
# Bild lesen
# ---------------------------------------------------------------------------
class Source:
    """Ein Bild zum Vektorisieren: vals (h, w, n) float32 in Farbwerten des Farbraums (nach /Decode), alpha (h, w)
    0–1 oder None, rgb (h, w, 3) uint8 für Vorschau und Farbgruppen, color = Füllfarbe: ("dev", Operator) |
    ("cs", Farbraum-Objekt) | ("mask", None) (Bildmaske: aktuelle Füllfarbe)."""

    def __init__(self, x, cmyk_profile=None):
        np = _np()
        from . import imgedit
        self.w = int(x.get("/Width", 0) or 0)
        self.h = int(x.get("/Height", 0) or 0)
        self.mask = bool(x.get("/ImageMask", False))
        self.alpha = None
        info = imgedit.info_of(x)
        self.info = info
        if info.ok:
            arr = upscale.read_pixels(x, info)
            n = arr.shape[2]
            inv = imgedit._decode_inverted(x, n)
            prof = (imgedit.embedded_icc(x) or cmyk_profile) if info.family == "cmyk" else None
            self.rgb = imgedit.to_rgb8(arr, info, inv, prof)
            mx = 65535.0 if arr.dtype == np.uint16 else 255.0
            rng = _decode_ranges(x, info.family, n)
            v = arr.astype(np.float32) / mx
            for i in range(n):
                d0, d1 = rng[i]
                v[..., i] = d0 + v[..., i] * (d1 - d0)
            self.vals = v
            cs = x.get("/ColorSpace")
            if isinstance(cs, pikepdf.Name) and str(cs) in ("/DeviceGray", "/DeviceRGB", "/DeviceCMYK"):
                self.color = ("dev", {"/DeviceGray": "g", "/DeviceRGB": "rg", "/DeviceCMYK": "k"}[str(cs)])
            elif cs is None:          # JPEG 2000 ohne Farbraum in der PDF
                self.color = ("dev", {"gray": "g", "rgb": "rg", "cmyk": "k"}.get(info.family, "rg"))
            else:
                self.color = ("cs", cs)
            try:
                self.alpha = imgedit.alpha_of(x)
            except Exception:
                self.alpha = None
        else:
            self._read_fallback(x)
        if self.rgb.shape[0] != self.h or self.rgb.shape[1] != self.w:
            raise ValueError("Bildgröße passt nicht zu den Daten")

    crop_uv = None                # sichtbarer Ausschnitt (u0, v0, u1, v1; v = 0 oben) im Einheitsquadrat (229)

    def cropped(self, vis):
        """Nur den sichtbaren Ausschnitt vis = (u0, v0, u1, v1, …) nachzeichnen (Punkt 229, seit 1.15.9): Pixel
        außerhalb (+ 1 px Rand) fallen weg, `content` setzt die Flächen an die richtige Stelle des Bildes."""
        if not vis:
            return self
        import math
        u0, v0, u1, v1 = [float(t) for t in vis[:4]]
        x0 = max(0, int(math.floor(u0 * self.w)) - 1)
        y0 = max(0, int(math.floor(v0 * self.h)) - 1)
        x1 = min(self.w, int(math.ceil(u1 * self.w)) + 1)
        y1 = min(self.h, int(math.ceil(v1 * self.h)) + 1)
        if x1 - x0 < 2 or y1 - y0 < 2 or (x1 - x0) * (y1 - y0) >= 0.995 * self.w * self.h:
            return self
        W, H = self.w, self.h
        self.rgb = self.rgb[y0:y1, x0:x1].copy()
        self.vals = self.vals[y0:y1, x0:x1].copy()
        if self.alpha is not None:
            self.alpha = self.alpha[y0:y1, x0:x1].copy()
        self.full = (W, H)
        self.w, self.h = x1 - x0, y1 - y0
        self.crop_uv = (x0 / W, y0 / H, x1 / W, y1 / H)
        return self

    def _read_fallback(self, x):
        """Bildmasken, 1/2/4 Bit, indizierte Bilder, CCITT … über pikepdf/Pillow (Farben als DeviceGray/RGB/CMYK)."""
        np = _np()
        from pikepdf import PdfImage
        try:
            im = PdfImage(x).as_pil_image()
        except Exception as e:
            raise ValueError(f"Bild nicht lesbar ({self.info.reason or e.__class__.__name__})")
        if self.mask:
            a = np.asarray(im.convert("L"), dtype=np.uint8)
            dec = x.get("/Decode")
            paint0 = not (isinstance(dec, pikepdf.Array) and len(dec) >= 2 and float(dec[0]) > float(dec[1]))
            # Bildmaske: gemalt wird, wo der Wert 0 ist (Decode [0 1]); ungemalt = transparent
            ink = (a < 128) if paint0 else (a >= 128)
            self.rgb = np.zeros(a.shape + (3,), np.uint8)
            self.vals = np.zeros(a.shape + (1,), np.float32)
            self.alpha = ink.astype(np.float32)
            self.color = ("mask", None)
            return
        if im.mode in ("1", "L", "LA", "I", "I;16"):
            g = np.asarray(im.convert("L"), dtype=np.uint8)
            self.rgb = np.repeat(g[..., None], 3, axis=2)
            self.vals = (g.astype(np.float32) / 255.0)[..., None]
            self.color = ("dev", "g")
        elif im.mode == "CMYK":
            c = np.asarray(im, dtype=np.uint8)
            self.vals = c.astype(np.float32) / 255.0
            f = self.vals
            self.rgb = np.clip(np.rint(np.stack([(1 - f[..., 0]) * (1 - f[..., 3]), (1 - f[..., 1]) * (1 - f[..., 3]),
                                                 (1 - f[..., 2]) * (1 - f[..., 3])], axis=2) * 255), 0, 255
                               ).astype(np.uint8)
            self.color = ("dev", "k")
        else:
            rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
            self.rgb = rgb
            self.vals = rgb.astype(np.float32) / 255.0
            self.color = ("dev", "rg")
        self.h, self.w = self.rgb.shape[:2]


def _decode_ranges(x, family, n):
    d = x.get("/Decode")
    try:
        if isinstance(d, pikepdf.Array) and len(d) >= 2 * n:
            return [(float(d[2 * i]), float(d[2 * i + 1])) for i in range(n)]
    except Exception:
        pass
    if family == "lab" and n == 3:
        r = [-100.0, 100.0, -100.0, 100.0]
        try:
            cs = x.get("/ColorSpace")
            rr = cs[1].get("/Range")
            if isinstance(rr, pikepdf.Array) and len(rr) == 4:
                r = [float(v) for v in rr]
        except Exception:
            pass
        return [(0.0, 100.0), (r[0], r[1]), (r[2], r[3])]
    return [(0.0, 1.0)] * n


# ---------------------------------------------------------------------------
# Farben reduzieren
# ---------------------------------------------------------------------------
def _resize(a, w, h, nearest=False):
    """numpy (h, w[, c]) auf w × h (Box-Filter bzw. nächster Nachbar)."""
    np = _np()
    Image = upscale._pil()
    if a.shape[1] == w and a.shape[0] == h:
        return a
    flt = Image.NEAREST if nearest else Image.BOX
    if a.ndim == 2:
        return np.asarray(Image.fromarray(np.ascontiguousarray(a, dtype=np.float32)).resize((w, h), flt))
    out = np.empty((h, w, a.shape[2]), np.float32)
    for c in range(a.shape[2]):
        out[..., c] = np.asarray(Image.fromarray(np.ascontiguousarray(a[..., c], dtype=np.float32)).resize((w, h), flt))
    return out


def trace_dims(w, h, size):
    m = max(w, h)
    lim = MAX_TRACE if not size else min(size, MAX_TRACE)
    if m <= lim:
        return w, h
    f = lim / float(m)
    return max(2, int(round(w * f))), max(2, int(round(h * f)))


def _kmeans(X, k, iters=16, seed=1):
    """k-Means++ (numpy), X (N, d) float32. Rückgabe Zentren (k', d)."""
    np = _np()
    rng = np.random.default_rng(seed)
    n = X.shape[0]
    if n == 0:
        return np.zeros((0, X.shape[1]), np.float32)
    uniq = np.unique(np.round(X, 1), axis=0)
    if len(uniq) <= k:
        return uniq.astype(np.float32)
    C = [X[rng.integers(n)]]
    d2 = ((X - C[0]) ** 2).sum(1)
    for _ in range(1, k):
        s = d2.sum()
        if s <= 0:
            break
        C.append(X[rng.choice(n, p=d2 / s)])
        d2 = np.minimum(d2, ((X - C[-1]) ** 2).sum(1))
    C = np.array(C, np.float32)
    for _ in range(iters):
        lab = _nearest(X, C)
        newc = C.copy()
        for j in range(len(C)):
            m = lab == j
            if m.any():
                newc[j] = X[m].mean(0)
        if np.abs(newc - C).max() < 0.05:
            C = newc
            break
        C = newc
    return C


def _nearest(X, C, chunk=400000):
    np = _np()
    out = np.empty(X.shape[0], np.int32)
    cc = (C ** 2).sum(1)
    for s in range(0, X.shape[0], chunk):
        x = X[s:s + chunk]
        d = cc[None, :] - 2.0 * (x @ C.T)
        out[s:s + chunk] = d.argmin(1)
    return out


def _mode_filter(lbl, size, valid):
    """Kanten glätten: häufigste Farbgruppe im Fenster size × size (nur deckende Pixel)."""
    np = _np()
    Image = upscale._pil()
    from PIL import ImageFilter
    k = int(lbl.max()) + 2 if lbl.size else 2
    if k > 255:
        return lbl
    a = np.where(valid, lbl + 1, 0).astype(np.uint8)
    b = np.asarray(Image.fromarray(a, "L").filter(ImageFilter.ModeFilter(size)))
    b = np.where(b == 0, a, b)                   # transparente Mehrheit: Pixel behält seine Gruppe
    return np.where(valid, b.astype(np.int32) - 1, -1)


class Groups:
    """Farbgruppen für VTracer: lbl (h, w) int (−1 = nicht nachzeichnen), native (k, n), rgb (k, 3) uint8."""

    def __init__(self, lbl, native, rgb):
        self.lbl, self.native, self.rgb = lbl, native, rgb


GROUP_KEYS = ("mode", "colors", "threshold", "smooth", "bg", "size")      # Optionen, die die Farbgruppen ändern


def group_key(o):
    o = norm_opts(o)
    return tuple(o[k] for k in GROUP_KEYS)


def make_groups(src, o, cache=None):
    """Farbgruppen in Rechengröße. cache: dict für die verkleinerten Bilddaten."""
    np = _np()
    from . import imgedit
    o = norm_opts(o)
    tw, th = trace_dims(src.w, src.h, o["size"])
    key = (tw, th)
    c = cache.get(key) if cache is not None else None
    if c is None:
        rgb = _resize(src.rgb.astype(np.float32), tw, th)
        vals = _resize(src.vals, tw, th)
        alpha = _resize(src.alpha, tw, th) if src.alpha is not None else None
        c = (rgb, vals, alpha, [None])
        if cache is not None:
            cache.clear()
            cache[key] = c
    rgb, vals, alpha, labc = c
    valid = alpha >= 0.5 if alpha is not None else np.ones((th, tw), bool)
    if src.color[0] == "mask":
        lbl = np.where(valid, 0, -1).astype(np.int32)
        g = Groups(lbl, np.zeros((1, 1), np.float32), np.zeros((1, 3), np.uint8))
    elif o["mode"] == MODE_BW:
        y = rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722
        ink = valid & (y < o["threshold"])
        lbl = np.where(ink, 0, -1).astype(np.int32)
        g = Groups(lbl, _black(src)[None, :], np.zeros((1, 3), np.uint8))
    else:
        if labc[0] is None:
            labc[0] = imgedit._srgb_to_lab(np.clip(rgb, 0, 255) / 255.0).reshape(-1, 3).astype(np.float32)
        lab = labc[0]
        vm = valid.reshape(-1)
        X = lab[vm]
        if X.shape[0] == 0:
            raise ValueError("Bild ist ganz transparent")
        step = max(1, X.shape[0] // 150000)
        C = _kmeans(X[::step], o["colors"])
        lbl = np.full(lab.shape[0], -1, np.int32)
        lbl[vm] = _nearest(X, C)
        lbl = lbl.reshape(th, tw)
        g = _finish(lbl, vals, rgb, len(C))
    if o["smooth"] and g.lbl.max() >= 0:
        g.lbl = _mode_filter(g.lbl, 2 * o["smooth"] + 1, g.lbl >= 0)
    if o["bg"] != "keep" and src.color[0] != "mask" and o["mode"] == MODE_COLOR:
        b = np.concatenate([g.lbl[0], g.lbl[-1], g.lbl[:, 0], g.lbl[:, -1]])
        b = b[b >= 0]
        if b.size:
            bg = np.bincount(b).argmax()
            cand = g.lbl == bg
            if o["bg"] == "edge":
                cand = imgedit.border_components(cand)
            g.lbl = np.where(cand, -1, g.lbl)
    return g


def _finish(lbl, vals, rgb, k):
    """Füllfarben je Gruppe = Mittelwert der Originalwerte; leere Gruppen entfallen."""
    np = _np()
    flat = lbl.reshape(-1)
    v = vals.reshape(-1, vals.shape[2])
    r = rgb.reshape(-1, 3)
    cnt = np.bincount(flat[flat >= 0], minlength=k)
    keep = [j for j in range(k) if cnt[j] > 0]
    remap = np.full(k, -1, np.int32)
    for n_, j in enumerate(keep):
        remap[j] = n_
    native = np.zeros((len(keep), v.shape[1]), np.float32)
    col = np.zeros((len(keep), 3), np.float32)
    m = flat >= 0
    fl = remap[flat[m]]
    for c in range(v.shape[1]):
        native[:, c] = np.bincount(fl, weights=v[m, c], minlength=len(keep)) / np.maximum(1, cnt[keep])
    for c in range(3):
        col[:, c] = np.bincount(fl, weights=r[m, c], minlength=len(keep)) / np.maximum(1, cnt[keep])
    out = np.full(flat.shape, -1, np.int32)
    out[m] = fl
    return Groups(out.reshape(lbl.shape), native, np.clip(np.rint(col), 0, 255).astype(np.uint8))


def _black(src):
    np = _np()
    n = src.vals.shape[2]
    op = src.color[1] if src.color[0] == "dev" else None
    if op == "k" or (src.info.family == "cmyk" and n == 4):
        return np.array([0, 0, 0, 1], np.float32)
    if src.info.family == "lab" and n == 3:
        return np.array([0, 0, 0], np.float32)
    if getattr(src.info, "separation", False) or src.info.family == "devn":
        return np.ones(n, np.float32)          # Separation/DeviceN: voller Farbauftrag
    return np.zeros(n, np.float32)


# ---------------------------------------------------------------------------
# Nachzeichnen
# ---------------------------------------------------------------------------
class Shape:
    """Eine Fläche: Gruppe (Farbe), Teilpfade [(x0, y0, [Segmente], geschlossen)] in Pixeln der Rechengröße;
    Segment = ("L", x, y) | ("C", x1, y1, x2, y2, x, y)."""
    __slots__ = ("group", "subs")

    def __init__(self, group, subs):
        self.group, self.subs = group, subs


class Result:
    def __init__(self, shapes, groups, tw, th):
        self.shapes, self.groups, self.tw, self.th = shapes, groups, tw, th

    @property
    def nodes(self):
        return sum(1 + len(s[2]) for sh in self.shapes for s in sh.subs)

    def used_colors(self):
        return len({s.group for s in self.shapes})


def _unique_hex(rgb):
    """Eindeutige Palettenfarben für VTracer (gleiche Vorschaufarben leicht verschoben)."""
    seen, out = set(), []
    for r, g, b in rgb.tolist():
        c = (int(r), int(g), int(b))
        step = 0
        while c in seen:
            step += 1
            c = ((c[0] + step) % 256, (c[1] + 2 * step) % 256, (c[2] + 3 * step) % 256)
        seen.add(c)
        out.append(c)
    return out


def trace(groups, o, cancel=None):
    """Farbgruppen mit VTracer nachzeichnen → Result."""
    np = _np()
    import vtracer
    o = norm_opts(o)
    lbl = groups.lbl
    th, tw = lbl.shape
    k = len(groups.rgb)
    cols = _unique_hex(groups.rgb) if k else []
    lut = np.zeros((k + 1, 4), np.uint8)
    for j, c in enumerate(cols):
        lut[j] = (c[0], c[1], c[2], 255)
    lut[k] = (0, 0, 0, 0)
    rgba = lut[np.where(lbl >= 0, lbl, k)]
    if not (lbl >= 0).any():
        return Result([], groups, tw, th)
    cfg = vtracer.Config(clustering="color-cluster", hierarchical=o["stack"],
                         mode="spline" if o["curves"] else "polygon", filter_speckle=o["speckle"],
                         color_precision=8, layer_difference=0, corner_threshold=o["corner"],
                         length_threshold=4.0, max_iterations=10, splice_threshold=45, path_precision=3,
                         simplify=SIMPLIFY[o["simplify"]], optimize=1,
                         palette=["#%02x%02x%02x" % c for c in cols])
    svg = cfg.convert_pixels(np.ascontiguousarray(rgba).tobytes(), tw, th)
    if cancel and cancel():
        from .upscale import Cancelled
        raise Cancelled()
    index = {c: j for j, c in enumerate(cols)}
    shapes = []
    for d, fill, tr in parse_svg(svg):
        c = _hex(fill)
        j = index.get(c)
        if j is None:                     # Farbe außerhalb der Palette: nächste Gruppe
            if c is None or not cols:
                continue
            j = int(np.argmin([(c[0] - a[0]) ** 2 + (c[1] - a[1]) ** 2 + (c[2] - a[2]) ** 2 for a in cols]))
        subs = parse_path(d, tr)
        if subs:
            shapes.append(Shape(j, subs))
        if len(shapes) > MAX_PATHS:
            raise ValueError(f"mehr als {MAX_PATHS} Flächen – weniger Farben oder größere Flecken wählen")
    return Result(shapes, groups, tw, th)


def _hex(s):
    s = (s or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)
    if re.fullmatch(r"#[0-9a-fA-F]{3}", s):
        return tuple(int(ch * 2, 16) for ch in s[1:])
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", s)
    if m:
        return tuple(int(v) for v in m.groups())
    return None


_PATH_RE = re.compile(r"<path\b([^>]*)/?>", re.S)
_ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*"([^"]*)"')


def parse_svg(svg):
    """[(d, fill, (tx, ty))] der <path>-Elemente in Dokumentreihenfolge (unten → oben)."""
    out = []
    for m in _PATH_RE.finditer(svg):
        at = dict(_ATTR_RE.findall(m.group(1)))
        d = at.get("d", "")
        fill = at.get("fill")
        if fill is None and "style" in at:
            mm = re.search(r"fill\s*:\s*([^;]+)", at["style"])
            fill = mm.group(1) if mm else None
        tx = ty = 0.0
        t = at.get("transform", "")
        mt = re.search(r"translate\(\s*([-\d.eE+]+)(?:[\s,]+([-\d.eE+]+))?\s*\)", t)
        if mt:
            tx = float(mt.group(1))
            ty = float(mt.group(2) or 0.0)
        if d:
            out.append((d, fill, (tx, ty)))
    return out


_TOK_RE = re.compile(r"[MmLlHhVvCcSsQqTtZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def parse_path(d, tr=(0.0, 0.0)):
    """SVG-Pfaddaten → Teilpfade [(x0, y0, [Segmente], geschlossen)] (absolute Koordinaten, Q/T/S als C)."""
    toks = _TOK_RE.findall(d)
    tx, ty = tr
    subs, cur = [], None
    x = y = sx = sy = 0.0
    lc = None                # letzter Kontrollpunkt (für S/T)
    cmd = None
    i = 0

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    def start(nx, ny):
        nonlocal cur, sx, sy
        if cur is not None and cur[2]:
            subs.append(cur)
        cur = [nx + tx, ny + ty, [], False]
        sx, sy = nx, ny

    def seg(s):
        if cur is None:
            start(x, y)
        cur[2].append(s)

    while i < len(toks):
        t = toks[i]
        if t[0] in "MmLlHhVvCcSsQqTtZz":
            cmd = t
            i += 1
            if cmd in "Zz":
                if cur is not None:
                    cur[3] = True
                    subs.append(cur)
                    cur = None
                x, y = sx, sy
                lc = None
                continue
        elif cmd is None:
            i += 1
            continue
        try:
            rel = cmd.islower()
            c = cmd.upper()
            if c == "M":
                nx, ny = num(), num()
                if rel:
                    nx, ny = x + nx, y + ny
                start(nx, ny)
                x, y = nx, ny
                cmd = "l" if rel else "L"        # weitere Zahlenpaare = Linien
                lc = None
            elif c == "L":
                nx, ny = num(), num()
                if rel:
                    nx, ny = x + nx, y + ny
                seg(("L", nx + tx, ny + ty))
                x, y = nx, ny
                lc = None
            elif c == "H":
                nx = num()
                x = x + nx if rel else nx
                seg(("L", x + tx, y + ty))
                lc = None
            elif c == "V":
                ny = num()
                y = y + ny if rel else ny
                seg(("L", x + tx, y + ty))
                lc = None
            elif c == "C":
                v = [num() for _ in range(6)]
                if rel:
                    v = [v[0] + x, v[1] + y, v[2] + x, v[3] + y, v[4] + x, v[5] + y]
                seg(("C", v[0] + tx, v[1] + ty, v[2] + tx, v[3] + ty, v[4] + tx, v[5] + ty))
                lc = (v[2], v[3])
                x, y = v[4], v[5]
            elif c == "S":
                v = [num() for _ in range(4)]
                if rel:
                    v = [v[0] + x, v[1] + y, v[2] + x, v[3] + y]
                c1 = (2 * x - lc[0], 2 * y - lc[1]) if lc else (x, y)
                seg(("C", c1[0] + tx, c1[1] + ty, v[0] + tx, v[1] + ty, v[2] + tx, v[3] + ty))
                lc = (v[0], v[1])
                x, y = v[2], v[3]
            elif c in ("Q", "T"):
                if c == "Q":
                    v = [num() for _ in range(4)]
                    if rel:
                        v = [v[0] + x, v[1] + y, v[2] + x, v[3] + y]
                    q = (v[0], v[1])
                    e = (v[2], v[3])
                else:
                    v = [num(), num()]
                    if rel:
                        v = [v[0] + x, v[1] + y]
                    q = (2 * x - lc[0], 2 * y - lc[1]) if lc else (x, y)
                    e = (v[0], v[1])
                c1 = (x + 2.0 / 3.0 * (q[0] - x), y + 2.0 / 3.0 * (q[1] - y))
                c2 = (e[0] + 2.0 / 3.0 * (q[0] - e[0]), e[1] + 2.0 / 3.0 * (q[1] - e[1]))
                seg(("C", c1[0] + tx, c1[1] + ty, c2[0] + tx, c2[1] + ty, e[0] + tx, e[1] + ty))
                lc = q
                x, y = e
            else:
                i += 1
        except (IndexError, ValueError):
            break
    if cur is not None and cur[2]:
        subs.append(cur)
    return [tuple(s) for s in subs if s[2]]


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def _f(v):
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def color_ops(src, native, cs_name=None):
    """Füllfarbe als PDF-Befehl (Text) für eine Gruppe."""
    kind, val = src.color
    if kind == "mask":
        return ""
    vals = " ".join(_f(round(float(v), 4)) for v in native)
    if kind == "dev":
        return f"{vals} {val}\n"
    return f"/{cs_name} cs {vals} scn\n"


def content(res, src, cs_name=None, keep_image=False, xname=None):
    """PDF-Inhalt (bytes) der Flächen im Einheitsquadrat des Bildes (eingesetzt an der Stelle des Bildes)."""
    tw, th = res.tw, res.th
    cu = getattr(src, "crop_uv", None)
    if cu:                                  # nur sichtbarer Ausschnitt (229): an seine Stelle im Bild
        u0, v0, u1, v1 = cu
        out = [f"q {(u1 - u0) / tw:.10g} 0 0 {-(v1 - v0) / th:.10g} {u0:.10g} {1.0 - v0:.10g} cm\n"]
    else:
        out = [f"q {1.0 / tw:.10g} 0 0 {-1.0 / th:.10g} 0 1 cm\n"]
    if keep_image:
        out = [f"{xname} Do\n"] + out
    last = None
    for sh in res.shapes:
        col = color_ops(src, res.groups.native[sh.group], cs_name)
        if col != last:
            out.append(col)
            last = col
        parts = []
        for x0, y0, segs, closed in sh.subs:
            parts.append(f"{_f(x0)} {_f(y0)} m")
            for s in segs:
                if s[0] == "L":
                    parts.append(f"{_f(s[1])} {_f(s[2])} l")
                else:
                    parts.append(" ".join(_f(v) for v in s[1:]) + " c")
            parts.append("h")
        parts.append("f\n")
        out.append("\n".join(parts))
    out.append("Q\n")
    return "".join(out).encode("latin-1")


def vectorize_page(one, jobs):
    """In der aufbereiteten Einzelseite `one` (Objektnummern wie objsel) die Bilder `jobs` = {Objektnummer:
    (Result, Source, Bild behalten)} durch ihre Flächen ersetzen. Rückgabe: {Objektnummer: Anzahl Flächen}."""
    from . import objsel, outline, corel
    page = one.pages[0]
    info = objsel._info(page.obj)
    media = outline.display_box(info, "media")
    res = corel._page_resources(page.obj)
    instrs = list(pikepdf.parse_content_stream(page))
    objs = objsel._walk(instrs, res, media)
    resd = page.obj.get("/Resources")
    if not isinstance(resd, pikepdf.Dictionary):
        page.obj.Resources = resd = pikepdf.Dictionary()
    repl, counts = {}, {}
    for oi, (r, src, keep) in jobs.items():
        o = objs[oi] if 0 <= oi < len(objs) else None
        if o is None or o.kind != "image" or o.span is None or not o.xname:
            continue
        cs_name = None
        if src.color[0] == "cs":
            csd = resd.get("/ColorSpace")
            if not isinstance(csd, pikepdf.Dictionary):
                resd.ColorSpace = csd = pikepdf.Dictionary()
            n = 0
            while f"/PVv{n}" in csd:
                n += 1
            cs_name = f"PVv{n}"
            xo = resd.get("/XObject")
            x = xo.get(o.xname) if isinstance(xo, pikepdf.Dictionary) else None
            cs = x.get("/ColorSpace") if x is not None else None
            if cs is None:
                continue
            csd[f"/{cs_name}"] = cs
        data = content(r, src, cs_name, keep, o.xname)
        repl[o.span[0]] = list(pikepdf.parse_content_stream(pikepdf.Stream(one, data)))
        counts[oi] = len(r.shapes)
    if not repl:
        return counts
    out = []
    for k, ins in enumerate(instrs):
        if k in repl:
            out += repl[k]
        else:
            out.append(ins)
    page.obj.Contents = one.make_stream(pikepdf.unparse_content_stream(out))
    try:
        one.remove_unreferenced_resources()
    except Exception:
        pass
    return counts


# ---------------------------------------------------------------------------
# Vorschau
# ---------------------------------------------------------------------------
def preview_rgb(res):
    """RGB-Farben der Gruppen (für die Vorschau im Dialog)."""
    return [tuple(int(v) for v in c) for c in res.groups.rgb.tolist()]
