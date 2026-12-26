"""Bildbearbeitung in der Objektauswahl (seit 1.9.6, Sammelliste Punkte 104–107).

- Schneidekontur aus dem Bildumriss (104): Transparenz (SMask) lesen, Schwelle, Umrisse per Marching Squares (numpy,
  ohne OpenCV), Inseln/Löcher unter einer Mindestfläche verwerfen, Kurven mit dem Bézier-Fit aus `cutprep` glätten,
  mit der Bildmatrix auf die Seite rechnen → Form-Kontur (`cutshape`).
- Farbe anpassen (105): Helligkeit, Kontrast, Sättigung. RGB/Grau direkt (Tonwertkurven je Kanal, Sättigung in Lab mit
  Gleitkomma – Farbton bleibt), CMYK über Lab mit LittleCMS (Pillow ImageCms, Bildprofil bzw. ISO Coated v2 – der
  Schwarzaufbau entsteht dabei neu), Lab direkt, Spotfarben-/DeviceN-Bilder nur Tonwertkurve. Gerechnet wird immer vom
  Bild vor der ersten Anpassung aus (Werte je Bild im Dokument, `Document.img_adjust`) – keine Rundungsfehler durch
  mehrfaches Nachregeln.
- Freistellen (106): Hintergrundfarbe vom Bildrand aus mit Toleranz füllen (zusammenhängende Fläche, Lauflängen-
  Verknüpfung in numpy), Kante weich, Ergebnis als Transparenzmaske (SMask) – die Bildpixel bleiben.
- Freistellen mit KI (107): externes Programm rembg (`rembg i -m Modell -om ein.png aus.png`), Pfad in den
  Einstellungen, nicht mitgeliefert. CMYK/Lab nur für die Maske nach RGB; die Bildpixel bleiben.
- Tonwertkorrektur und Gradationskurve (seit 1.9.7, Punkt 112): je Kanal bzw. „Gesamt“, gerechnet als Tabelle (LUT) im
  Helligkeitsbereich (1 = hell; bei CMYK/Spotfarben 1 − Farbauftrag). Werte als `tone` in den Anpassungswerten.
- Freistellen mit Bereich und Pinsel (seit 1.9.7, Punkt 114): Rechteck/Lasso begrenzt, was freigestellt wird; Pinsel
  „behalten“/„entfernen“ bessert die Maske nach. Angaben in Bildkoordinaten 0–1, gerechnet in voller Auflösung.
"""
import hashlib
import io
import math
import os
import subprocess
import tempfile
import threading
import time
import zlib

import pikepdf

from . import upscale

MM = 72.0 / 25.4
CONTOUR_MAX = 3000          # Maske für die Umrisse höchstens so groß (längere Seite, Pixel)
SMOOTH = [(0, "aus (Pixelkante)"), (1, "leicht"), (2, "mittel"), (3, "stark")]
SMOOTH_BLUR = {0: 0, 1: 1, 2: 2, 3: 3}          # Weichzeichnen der Maske vor den Umrissen (Pixel der Maske)
SMOOTH_TOL = {0: 0.03, 1: 0.08, 2: 0.15, 3: 0.3}  # erlaubte Abweichung der Kurven (pt)
REMBG_MAX = 3000            # Bild für rembg höchstens so groß (längere Seite)
FLOOD, AI = "flood", "ai"
REMBG_MODELS = [("birefnet-general", "BiRefNet allgemein (beste Kanten, langsam)"),
                ("bria-rmbg", "BRIA RMBG (nimmt Gehaltenes mit) – CC BY-NC, nicht gewerblich"),
                ("birefnet-massive", "BiRefNet massive (größerer Trainingssatz)"),
                ("birefnet-general-lite", "BiRefNet lite (schneller)"),
                ("birefnet-portrait", "BiRefNet Personen"),
                ("isnet-general-use", "ISNet allgemein"),
                ("u2net", "U²-Net (schnell, gröber)"),
                ("isnet-anime", "ISNet Grafik / Anime")]
# Modelle mit Lizenz nur für nicht gewerbliche Nutzung (Hinweis im Dialog, seit 1.9.9)
REMBG_NC = {"bria-rmbg": "BRIA RMBG steht unter einer Creative-Commons-Lizenz nur für nicht gewerbliche Nutzung; "
                         "gewerblich nur mit Vertrag mit BRIA AI (huggingface.co/briaai)."}
REMBG_NAMES = ("rembg.exe", "rembg")


def _np():
    import numpy as np
    return np


def image_key(x):
    """Kennung eines Bild-XObjects über die gespeicherten Daten (wie beim Hochrechnen)."""
    raw = bytes(x.read_raw_bytes())
    return (int(x.get("/Width", 0)), int(x.get("/Height", 0)), len(raw), hashlib.md5(raw).hexdigest())


def find_image(pdf, key):
    """Bild-XObject mit dieser Kennung in einer PDF oder None."""
    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Stream) and str(obj.get("/Subtype", "")) == "/Image":
            try:
                if (int(obj.get("/Width", 0)), int(obj.get("/Height", 0))) == key[:2] and image_key(obj) == key:
                    return obj
            except Exception:
                continue
    return None


def _decode_inverted(x, n):
    """Kanäle mit umgekehrtem /Decode (z. B. Adobe-CMYK-JPEG [1 0 …])."""
    d = x.get("/Decode")
    try:
        if isinstance(d, pikepdf.Array) and len(d) >= 2 * n:
            return [float(d[2 * i]) > float(d[2 * i + 1]) for i in range(n)]
    except Exception:
        pass
    return [False] * n


# ---------------------------------------------------------------------------
# Transparenz
# ---------------------------------------------------------------------------
def alpha_of(x):
    """Transparenz (SMask) als float32 (h, w) 0–1 in der Pixelgröße des Bildes, None ohne SMask."""
    np = _np()
    sm = x.get("/SMask")
    if not isinstance(sm, pikepdf.Stream):
        return None
    si = upscale.Info(sm)
    if (not si.ok or si.n != 1) and int(sm.get("/BitsPerComponent", 8) or 8) in (1, 2, 4):
        try:                                # 322: 1/2/4-Bit-Maske (z. B. aus MuPDF/Ghostscript) über pikepdf
            im = pikepdf.PdfImage(sm).as_pil_image().convert("L")
            a = np.asarray(im, dtype=np.float32) / 255.0
        except Exception:
            raise ValueError("Transparenz (SMask) nicht lesbar")
    elif not si.ok or si.n != 1:
        raise ValueError("Transparenz (SMask) nicht lesbar")
    else:
        a = upscale.read_pixels(sm, si)[..., 0].astype(np.float32) / (65535.0 if si.bpc == 16 else 255.0)
    if _decode_inverted(sm, 1)[0]:
        a = 1.0 - a
    w, h = int(x.get("/Width", 0)), int(x.get("/Height", 0))
    if a.shape != (h, w) and w > 0 and h > 0:
        Image = upscale._pil()
        a = np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR), dtype=np.float32)
    return a


def set_smask(x, pdf, mask):
    """Transparenzmaske (uint8 (h, w), 255 = deckend) als SMask setzen bzw. ersetzen. Die Bildpixel bleiben."""
    np = _np()
    m = np.ascontiguousarray(mask, dtype=np.uint8)
    h, w = m.shape
    sm = pikepdf.Stream(pdf, zlib.compress(m.tobytes(), 6))
    sm["/Type"] = pikepdf.Name.XObject
    sm["/Subtype"] = pikepdf.Name.Image
    sm["/Width"] = w
    sm["/Height"] = h
    sm["/ColorSpace"] = pikepdf.Name.DeviceGray
    sm["/BitsPerComponent"] = 8
    sm["/Filter"] = pikepdf.Name.FlateDecode
    x["/SMask"] = pdf.make_indirect(sm)
    if "/Mask" in x:                      # Farbmaske (Array) – die SMask hat ohnehin Vorrang
        del x["/Mask"]


def remove_smask(x):
    if "/SMask" in x:
        del x["/SMask"]


# ---------------------------------------------------------------------------
# Umrisse (Marching Squares)
# ---------------------------------------------------------------------------
# Kanten einer Zelle: 0 oben, 1 rechts, 2 unten, 3 links; Ecken tl=1, tr=2, br=4, bl=8
_CASES = {1: [(3, 0)], 2: [(0, 1)], 3: [(3, 1)], 4: [(1, 2)], 6: [(0, 2)], 7: [(3, 2)], 8: [(2, 3)], 9: [(0, 2)],
          11: [(1, 2)], 12: [(1, 3)], 13: [(0, 1)], 14: [(3, 0)]}
# Sattel: (Mitte innen, Mitte außen)
_SADDLE = {5: ([(0, 1), (2, 3)], [(3, 0), (1, 2)]), 10: ([(3, 0), (1, 2)], [(0, 1), (2, 3)])}


def _soft3(v, r):
    """Leichtes Weichzeichnen (3×3, Gewicht nach r) für kleine Vorschau-Masken."""
    np = _np()
    k = min(1.0, r)
    p = np.pad(v, 1, mode="edge")
    nb = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) * 0.25
    return v * (1 - 0.5 * k) + nb * 0.5 * k


def marching_rings(m, t):
    """Umrisse der Fläche m ≥ t (m: float (H, W), außen 0 – vorher mit Rand aufgefüllt). Rückgabe: Liste von Ringen
    [(x, y), …] in Gitterkoordinaten (x = Spalte, y = Zeile)."""
    np = _np()
    H, W = m.shape
    a, b, c, d = m[:-1, :-1], m[:-1, 1:], m[1:, 1:], m[1:, :-1]          # tl, tr, br, bl
    idx = (a >= t).astype(np.uint8) + 2 * (b >= t) + 4 * (c >= t) + 8 * (d >= t)
    nh = H * (W - 1)

    def frac(p, q):
        den = q - p
        with np.errstate(divide="ignore", invalid="ignore"):
            f = np.where(np.abs(den) > 1e-12, (t - p) / den, 0.5)
        return np.clip(f, 0.0, 1.0)
    # Koordinaten aller Kanten: waagerecht (i, j)–(i, j+1), senkrecht (i, j)–(i+1, j)
    hx = np.arange(W - 1)[None, :] + frac(m[:, :-1], m[:, 1:])
    hy = np.repeat(np.arange(H)[:, None], W - 1, axis=1).astype(np.float64)
    vx = np.repeat(np.arange(W)[None, :], H - 1, axis=0).astype(np.float64)
    vy = np.arange(H - 1)[:, None] + frac(m[:-1, :], m[1:, :])
    ex = np.concatenate([hx.ravel(), vx.ravel()])
    ey = np.concatenate([hy.ravel(), vy.ravel()])
    ii, jj = np.nonzero((idx > 0) & (idx < 15))
    if not len(ii):
        return []
    cases = idx[ii, jj]
    center = (a[ii, jj] + b[ii, jj] + c[ii, jj] + d[ii, jj]) * 0.25 >= t
    edge_id = [ii * (W - 1) + jj, nh + ii * W + jj + 1, (ii + 1) * (W - 1) + jj, nh + ii * W + jj]   # oben, rechts, unten, links
    sa, sb = [], []
    for cs, segs in _CASES.items():
        sel = cases == cs
        if sel.any():
            for e1, e2 in segs:
                sa.append(edge_id[e1][sel])
                sb.append(edge_id[e2][sel])
    for cs, (inside, outside) in _SADDLE.items():
        for flag, segs in ((True, inside), (False, outside)):
            sel = (cases == cs) & (center == flag)
            if sel.any():
                for e1, e2 in segs:
                    sa.append(edge_id[e1][sel])
                    sb.append(edge_id[e2][sel])
    seg_a = np.concatenate(sa)
    seg_b = np.concatenate(sb)
    n = len(seg_a)
    ends = np.concatenate([seg_a, seg_b])
    order = np.argsort(ends, kind="stable")
    pos = np.empty_like(order)
    pos[order] = np.arange(2 * n)
    mate = order[pos ^ 1]                         # andere Fundstelle derselben Kante
    mate_l = mate.tolist()
    a_l, b_l = seg_a.tolist(), seg_b.tolist()
    exl, eyl = ex.tolist(), ey.tolist()
    seen = bytearray(n)
    rings = []
    for s0 in range(n):
        if seen[s0]:
            continue
        ring = [(exl[a_l[s0]], eyl[a_l[s0]])]
        seen[s0] = 1
        occ = n + s0                              # wir stehen am Ende b von s0
        guard = 0
        while guard < 4 * n:
            guard += 1
            e = b_l[occ - n] if occ >= n else a_l[occ]
            ring.append((exl[e], eyl[e]))
            mo = mate_l[occ]
            s = mo % n
            if s == s0 or seen[s]:
                break
            seen[s] = 1
            occ = (n + s) if mo < n else s        # zum anderen Ende des nächsten Stücks
        if len(ring) >= 4:
            rings.append(ring)
    return rings


def _ring_area(r):
    s = 0.0
    for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]):
        s += x0 * y1 - x1 * y0
    return 0.5 * s


def _sample_fit(coords, tol):
    """Ring glätten: Bézier-Fit aus cutprep, danach fein abgetastet (Linienzug, Abschnitte ≤ ca. 0,4 pt)."""
    from . import cutprep
    r = cutprep.fit_ring(coords, tol)
    if not r:
        return coords
    out, cur = [], None
    for op, v in r:
        if op == "m":
            cur = (v[0], v[1])
            out.append(cur)
        elif op == "l":
            cur = (v[0], v[1])
            out.append(cur)
        elif op == "c":
            p0, p1, p2, p3 = cur, (v[0], v[1]), (v[2], v[3]), (v[4], v[5])
            ln = math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)
            k = max(4, min(48, int(ln / 0.4)))
            for j in range(1, k + 1):
                t = j / k
                u = 1 - t
                out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
            cur = p3
    return out


def contour_geom(alpha, ctm, threshold=0.5, min_mm2=1.0, smooth=1, clip=None, maxdim=CONTOUR_MAX):
    """Umriss der deckenden Fläche eines Bildes als shapely-Fläche in PDF-Koordinaten (oder None).
    alpha: float (h, w) 0–1; ctm: Bildmatrix (a b c d e f); min_mm2: kleinere Inseln/Löcher entfallen;
    smooth 0–3 (SMOOTH); clip: sichtbare Bildfläche (Beschneidung) – das Ergebnis wird darauf begrenzt."""
    np = _np()
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree
    from shapely.ops import unary_union
    h, w = alpha.shape
    if h < 2 or w < 2:
        return None
    a = alpha
    ref = min(max(w, h), CONTOUR_MAX)             # Bezugsauflösung für das Weichzeichnen (Vorschau kleiner)
    f = max(w, h) / float(maxdim)
    if f > 1.0:                                   # große Bilder: Maske verkleinern (Umriss reicht in dieser Auflösung)
        Image = upscale._pil()
        nw, nh = max(2, int(round(w / f))), max(2, int(round(h / f)))
        a = np.asarray(Image.fromarray(a.astype(np.float32)).resize((nw, nh), Image.BOX), dtype=np.float32)
    mh, mw = a.shape
    r = SMOOTH_BLUR.get(int(smooth), 1) * max(mh, mw) / float(ref)
    if r >= 0.35:
        a = upscale._blur(a.astype(np.float32), r * 1.25) if r >= 0.8 else _soft3(a.astype(np.float32), r)
    m = np.zeros((mh + 2, mw + 2), dtype=np.float32)
    m[1:-1, 1:-1] = a
    rings = marching_rings(m, float(threshold))
    if not rings:
        return None
    A, B, C, D, E, F = [float(v) for v in ctm[:6]]
    det = abs(A * D - B * C)
    px_pt2 = det / float(mw * mh) if mw * mh else 0.0
    min_px = (float(min_mm2) * MM * MM / px_pt2) if px_pt2 > 0 else 0.0
    keep = []
    for rg in rings:
        ar = abs(_ring_area(rg))
        if ar >= max(min_px, 0.5):
            keep.append((ar, rg))
    if not keep:
        return None
    tol = SMOOTH_TOL.get(int(smooth), 0.08)

    def to_pdf(pt):
        u = (pt[0] - 0.5) / mw                    # Gitterpunkt (Mitte des Maskenpixels) → Einheitsquadrat des Bildes
        v = 1.0 - (pt[1] - 0.5) / mh
        u = min(1.0, max(0.0, u))
        v = min(1.0, max(0.0, v))
        return (A * u + C * v + E, B * u + D * v + F)
    polys = []
    for ar, rg in keep:
        pts = [to_pdf(p) for p in rg]
        try:
            p = Polygon(pts)
            if not p.is_valid:
                p = p.buffer(0)
            if p.is_empty:
                continue
            if p.geom_type != "Polygon":
                p = max(p.geoms, key=lambda g: g.area)
            polys.append(p)
        except Exception:
            continue
    if not polys:
        return None
    polys.sort(key=lambda p: -p.area)
    tree = STRtree(polys)
    parent = [-1] * len(polys)
    depth = [0] * len(polys)
    for i, p in enumerate(polys):
        rp = p.representative_point()
        best = None
        for j in tree.query(rp):
            j = int(j)
            if j == i or polys[j].area <= p.area:
                continue
            if polys[j].contains(rp) and (best is None or polys[j].area < polys[best].area):
                best = j
        parent[i] = -1 if best is None else best
    for i in range(len(polys)):                   # Tiefe (Eltern sind größer, stehen also vorne)
        depth[i] = 0 if parent[i] < 0 else depth[parent[i]] + 1
    holes = {}
    for i in range(len(polys)):
        if depth[i] % 2 == 1:
            holes.setdefault(parent[i], []).append(i)
    out = []
    for i, p in enumerate(polys):
        if depth[i] % 2:
            continue
        ext = _sample_fit(list(p.exterior.coords), tol) if smooth else list(p.exterior.coords)
        hs = []
        for k in holes.get(i, []):
            hc = list(polys[k].exterior.coords)
            hs.append(_sample_fit(hc, tol) if smooth else hc)
        try:
            q = Polygon(ext, hs)
            if not q.is_valid:
                q = q.buffer(0)
            if not q.is_empty:
                out.append(q.simplify(0.02))
        except Exception:
            continue
    if not out:
        return None
    g = unary_union(out)
    if clip is not None and not clip.is_empty:
        try:
            g = g.intersection(clip)
        except Exception:
            pass
    return None if g.is_empty else g


# ---------------------------------------------------------------------------
# Farben (Lab in Gleitkomma, ohne Profil – für Sättigung bei RGB)
# ---------------------------------------------------------------------------
_M_RGB2XYZ = ((0.4124564, 0.3575761, 0.1804375), (0.2126729, 0.7151522, 0.0721750), (0.0193339, 0.1191920, 0.9503041))
_WHITE = (0.95047, 1.0, 1.08883)


def _srgb_to_lab(rgb):
    np = _np()
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    M = np.array(_M_RGB2XYZ, dtype=np.float32)
    xyz = c @ M.T / np.array(_WHITE, dtype=np.float32)
    e = 216 / 24389
    k = 24389 / 27
    fx = np.where(xyz > e, np.cbrt(xyz), (k * xyz + 16) / 116)
    L = 116 * fx[..., 1] - 16
    A = 500 * (fx[..., 0] - fx[..., 1])
    B = 200 * (fx[..., 1] - fx[..., 2])
    return np.stack([L, A, B], axis=-1)


def _lab_to_srgb(lab):
    np = _np()
    L, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
    fy = (L + 16) / 116
    fx = fy + A / 500
    fz = fy - B / 200
    e = 216 / 24389
    k = 24389 / 27

    def inv(f):
        f3 = f ** 3
        return np.where(f3 > e, f3, (116 * f - 16) / k)
    xyz = np.stack([inv(fx), np.where(L > k * e, fy ** 3, L / k), inv(fz)], axis=-1) * np.array(_WHITE, np.float32)
    M = np.linalg.inv(np.array(_M_RGB2XYZ, dtype=np.float64)).astype(np.float32)
    c = xyz @ M.T
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


# ---------------------------------------------------------------------------
# Farbe anpassen (105)
# ---------------------------------------------------------------------------
TONE_NEUTRAL = (0.0, 255.0, 1.0, 0.0, 255.0, ((0.0, 0.0), (255.0, 255.0)))
ALL = "all"


def _norm_spec(spec):
    """Kanalwerte (Eingabe schwarz, Eingabe weiß, Gamma, Ausgabe schwarz, Ausgabe weiß, Kurvenpunkte) bereinigt."""
    ib, iw, g, ob, ow, pts = (list(spec) + list(TONE_NEUTRAL[len(spec):]))[:6]
    ib, iw = round(min(max(float(ib), 0.0), 254.0), 1), round(min(max(float(iw), 1.0), 255.0), 1)
    if iw <= ib:
        iw = min(255.0, ib + 1.0)
    g = round(min(max(float(g), 0.1), 9.99), 2)
    ob, ow = round(min(max(float(ob), 0.0), 255.0), 1), round(min(max(float(ow), 0.0), 255.0), 1)
    pp = {}
    for x, y in (pts or TONE_NEUTRAL[5]):
        pp[round(min(max(float(x), 0.0), 255.0), 1)] = round(min(max(float(y), 0.0), 255.0), 1)
    pts = tuple(sorted(pp.items()))
    if len(pts) < 2:
        pts = TONE_NEUTRAL[5]
    return (ib, iw, g, ob, ow, pts)


def spec_neutral(spec):
    ib, iw, g, ob, ow, pts = _norm_spec(spec)
    return (ib == 0 and iw == 255 and abs(g - 1.0) < 0.005 and ob == 0 and ow == 255
            and all(abs(x - y) < 0.05 for x, y in pts))


def tone_dict(vals):
    """{Kanal: Werte} aus Anpassungswerten (Kanal = "all" oder Kanalnummer)."""
    out = {}
    if vals and len(vals) > 3 and vals[3]:
        for e in vals[3]:
            out[e[0]] = tuple(e[1:7])
    return out


# Körnung (Punkt 115, seit 1.9.8): (Stärke %, Korngröße mm im Druck, Korngröße σ in Bildpixeln, Struktur %, nur glatte
# Flächen, Zufallszahl, Pinselstriche, Original vor dem Hochrechnen oder None)
GRAIN_DEFAULT = (2.5, 0.35, 0.7, 0, True, 1, (), None)


def norm_grain(g):
    """Körnungswerte bereinigt bzw. () wenn ohne Wirkung."""
    if not g:
        return ()
    g = (list(g) + list(GRAIN_DEFAULT[len(g):]))[:8]
    amt = round(min(max(float(g[0]), 0.0), 20.0), 1)
    mm = round(min(max(float(g[1]), 0.02), 5.0), 2)
    px = round(min(max(float(g[2]), 0.0), 50.0), 2)
    st = int(round(min(max(float(g[3]), 0.0), 100.0)))
    auto = bool(g[4])
    seed = int(g[5]) & 0x7FFFFFFF
    strokes = tuple((str(m), round(float(sz), 4), round(float(h), 2), tuple((round(float(u), 4), round(float(v), 4))
                                                                            for u, v in pts))
                    for m, sz, h, pts in (g[6] or ()))
    origin = None
    if g[7]:
        try:
            path, page, key = g[7][:3]
            origin = (str(path), int(page), tuple(key))
            if len(g[7]) > 3 and g[7][3]:
                origin = origin + (tuple(int(v) for v in g[7][3]),)
        except Exception:
            origin = None
    if amt < 0.05 and (st < 1 or origin is None):
        return ()
    return (amt, mm, px, st, auto, seed, strokes, origin)


# Retusche/Kopierstempel (Punkt 137, seit 1.10.1): Striche (dx, dy, Größe, Härte, Deckkraft, Punkte) – Punkte und
# Versatz zur Quelle (Quelle = Ziel + Versatz) normiert auf das ganze Bild (u = x / Breite, v = y / Höhe), Größe =
# Pinseldurchmesser als Anteil der längeren Seite. Gerechnet wird vor der Farbanpassung, auf den gespeicherten Werten
# (jeder Farbraum, CMYK bleibt CMYK); jeder Strich nimmt seine Quelle aus dem Stand nach den vorigen Strichen.
ERASE = "e"                 # 338: Radierer-Strich (7. Element) – Pixel werden durchsichtig (SMask)


def norm_retouch(r):
    """Retusche-Striche (dx, dy, Größe, Härte, Deckkraft, Punkte[, "e"]) – Kopierstempel bzw. seit 1.16.27 Radierer
    (7. Element ERASE, dx = dy = 0)."""
    out = []
    for st in (r or ()):
        try:
            erase = len(st) >= 7 and st[6] == ERASE
            if len(st) >= 6:
                dx, dy, sz, hd, op, pts = st[:6]
            else:
                (dx, dy, sz, hd, pts), op = st[:5], 1.0
            pts = tuple((round(min(max(float(u), -0.5), 1.5), 5), round(min(max(float(v), -0.5), 1.5), 5))
                        for u, v in pts)
            if not pts:
                continue
            t = (0.0 if erase else round(float(dx), 5), 0.0 if erase else round(float(dy), 5),
                 round(min(max(float(sz), 0.0005), 0.5), 5),
                 round(min(max(float(hd), 0.0), 1.0), 2), round(min(max(float(op), 0.05), 1.0), 2), pts)
            out.append(t + (ERASE,) if erase else t)
        except Exception:
            continue
    return tuple(out)


def is_erase(st):
    return len(st) >= 7 and st[6] == ERASE


def _stroke_mask(pp, d, hd, op, x0, y0, cw, ch):
    """Pinselmaske eines Strichs (float32 ch × cw, 0–1) im Ausschnitt ab (x0, y0); pp Punkte in Pixeln."""
    np = _np()
    Image = upscale._pil()
    from PIL import ImageDraw
    r = d / 2.0
    im = Image.new("L", (cw, ch), 0)
    dr = ImageDraw.Draw(im)
    q = [(x - x0, y - y0) for x, y in pp]
    if len(q) > 1:
        dr.line(q, fill=255, width=max(1, int(round(d))))
    for x, y in q:
        dr.ellipse((x - r, y - r, x + r, y + r), fill=255)
    m = np.asarray(im, dtype=np.float32) / 255.0
    sig = r * (1.0 - hd) * 0.5
    if sig >= 0.6:
        m = np.clip(upscale._blur(m, sig), 0.0, 1.0)
    return m * op


def erase_mask(strokes, shape, view=None):
    """338: Radierer-Striche als Maske (float32 h × w, 1 = ganz durchsichtig) für ein Array der Größe shape, das den
    Ausschnitt view = (W, H, vx, vy, vw, vh) des ganzen Bildes zeigt (wie apply_retouch). None ohne Radierer."""
    np = _np()
    er = [st for st in norm_retouch(strokes) if is_erase(st)]
    if not er:
        return None
    h, w = int(shape[0]), int(shape[1])
    W, H, vx, vy, vw, vh = view or (w, h, 0, 0, w, h)
    sx, sy = w / float(vw), h / float(vh)
    keep = np.ones((h, w), np.float32)                  # Anteil, der bleibt (mehrere Striche multiplizieren)
    for _dx, _dy, sz, hd, op, pts, _e in er:
        d = max(1.0, sz * max(W, H) * sx)
        r = d / 2.0
        pp = [((u * W - vx) * sx, (v * H - vy) * sy) for u, v in pts]
        x0 = max(0, int(math.floor(min(x for x, _ in pp) - r - 2)))
        y0 = max(0, int(math.floor(min(y for _, y in pp) - r - 2)))
        x1 = min(w, int(math.ceil(max(x for x, _ in pp) + r + 2)))
        y1 = min(h, int(math.ceil(max(y for _, y in pp) + r + 2)))
        if x1 <= x0 or y1 <= y0:
            continue
        m = _stroke_mask(pp, d, hd, op, x0, y0, x1 - x0, y1 - y0)
        keep[y0:y1, x0:x1] *= (1.0 - m)
    return 1.0 - keep


def erased_alpha(alpha, strokes, shape, view=None):
    """Transparenz nach dem Radieren: alpha (float 0–1, beliebige Größe oder None) × (1 − Radiermaske)."""
    np = _np()
    m = erase_mask(strokes, shape, view)
    if m is None:
        return alpha
    if alpha is None:
        base = np.ones(m.shape, np.float32)
    elif alpha.shape[:2] != m.shape:
        Image = upscale._pil()
        base = np.asarray(Image.fromarray(np.ascontiguousarray(alpha, dtype=np.float32)).resize(
            (m.shape[1], m.shape[0]), Image.BILINEAR), dtype=np.float32)
    else:
        base = alpha.astype(np.float32)
    return base * (1.0 - m)


def apply_retouch(arr, strokes, view=None):
    """Kopierstempel-Striche auf arr (Pixel wie gespeichert, H × B × Kanäle). view = (W, H, vx, vy, vw, vh): arr zeigt
    den Ausschnitt (vx, vy, vw, vh) des ganzen Bildes W × H (ggf. verkleinert) – sonst das ganze Bild. Quellpixel
    außerhalb von arr werden nicht kopiert (Vorschau beschnittener Bilder). Rückgabe: neues Array (gleicher Typ)."""
    np = _np()
    strokes = norm_retouch(strokes)
    if not strokes:
        return arr
    h, w = arr.shape[:2]
    W, H, vx, vy, vw, vh = view or (w, h, 0, 0, w, h)
    sx, sy = w / float(vw), h / float(vh)
    top = 65535.0 if arr.dtype == np.uint16 else 255.0
    out = arr.astype(np.float32)
    for st in strokes:
        if is_erase(st):                              # 338: Radierer wirkt auf die Maske, nicht auf die Pixel
            continue
        dx, dy, sz, hd, op, pts = st[:6]
        d = max(1.0, sz * max(W, H) * sx)             # Durchmesser in Pixeln von arr
        r = d / 2.0
        pp = [((u * W - vx) * sx, (v * H - vy) * sy) for u, v in pts]
        ox, oy = int(round(dx * W * sx)), int(round(dy * H * sy))
        x0 = max(0, int(math.floor(min(x for x, _ in pp) - r - 2)))
        y0 = max(0, int(math.floor(min(y for _, y in pp) - r - 2)))
        x1 = min(w, int(math.ceil(max(x for x, _ in pp) + r + 2)))
        y1 = min(h, int(math.ceil(max(y for _, y in pp) + r + 2)))
        if x1 <= x0 or y1 <= y0:
            continue
        cw, ch = x1 - x0, y1 - y0
        m = _stroke_mask(pp, d, hd, op, x0, y0, cw, ch)
        # Quelle: derselbe Bereich um (ox, oy) versetzt; außerhalb des Bildes keine Wirkung
        sx0, sy0, sx1, sy1 = x0 + ox, y0 + oy, x1 + ox, y1 + oy
        cx0, cy0, cx1, cy1 = max(0, sx0), max(0, sy0), min(w, sx1), min(h, sy1)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        src = np.zeros((ch, cw, out.shape[2]), np.float32)
        valid = np.zeros((ch, cw), np.float32)
        src[cy0 - sy0:cy1 - sy0, cx0 - sx0:cx1 - sx0] = out[cy0:cy1, cx0:cx1]
        valid[cy0 - sy0:cy1 - sy0, cx0 - sx0:cx1 - sx0] = 1.0
        m = (m * valid)[..., None]
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1.0 - m) + src * m
    return np.clip(np.rint(out), 0, top).astype(arr.dtype)


def norm_vals(vals):
    """Anpassungswerte vereinheitlicht: (Helligkeit, Kontrast, Sättigung, Tonwert, Körnung, Retusche) – Tonwert = Tupel
    aus (Kanal, ib, iw, Gamma, ob, ow, Punkte) nur für nicht neutrale Kanäle (bis 1.9.6 nur drei Zahlen), Körnung siehe
    norm_grain (seit 1.9.8), Retusche siehe norm_retouch (seit 1.10.1)."""
    vals = tuple(vals or ())
    b, c, s = [round(float(v), 1) for v in (list(vals[:3]) + [0, 0, 0])[:3]]
    tone = []
    for k, spec in tone_dict(vals).items():
        if not spec_neutral(spec):
            tone.append((k,) + _norm_spec(spec))
    tone.sort(key=lambda e: (e[0] != ALL, str(e[0])))
    grain = norm_grain(vals[4]) if len(vals) > 4 else ()
    ret = norm_retouch(vals[5]) if len(vals) > 5 else ()
    sel = norm_selective(vals[6]) if len(vals) > 6 else ()
    return (b, c, s, tuple(tone), grain, ret, sel)


def is_neutral(vals):
    v = norm_vals(vals)
    return all(abs(float(x)) < 0.5 for x in v[:3]) and not v[3] and not v[4] and not v[5] and not v[6]


def color_neutral(vals):
    """Ohne Farbanpassung/Körnung (Retusche kann gesetzt sein)."""
    v = norm_vals(vals)
    return all(abs(float(x)) < 0.5 for x in v[:3]) and not v[3] and not v[4] and not v[6]


def describe_vals(vals):
    v = norm_vals(vals)
    parts = []
    if any(abs(x) >= 0.5 for x in v[:3]):
        parts.append(f"Helligkeit {v[0]:+.0f}, Kontrast {v[1]:+.0f}, Sättigung {v[2]:+.0f}")
    if v[3]:
        n_lv = sum(1 for e in v[3] if (e[1], e[2], e[3], e[4], e[5]) != TONE_NEUTRAL[:5])
        n_cv = sum(1 for e in v[3] if any(abs(x - y) >= 0.05 for x, y in e[6]))
        n_ch = sum(1 for e in v[3] if e[0] != ALL)
        ks = (["Gesamt"] if any(e[0] == ALL for e in v[3]) else []) + \
            ([f"{n_ch} Kanal" if n_ch == 1 else f"{n_ch} Kanäle"] if n_ch else [])
        what = " und ".join(w for w, n in (("Tonwertkorrektur", n_lv), ("Gradationskurve", n_cv)) if n)
        parts.append(f"{what} ({' + '.join(ks)})")
    if v[6]:
        parts.append("Selektive Farbe (" + ", ".join(SEL_NAMES.get(e[0], e[0]) + (" gefärbt" if len(e) > 15 and e[15]
                                                                                    else "") for e in v[6]) + ")")
    if v[4]:
        g = v[4]
        t = f"Körnung {g[0]:.1f} % · {g[1]:.2f} mm".replace(".", ",")
        if g[3] and g[7]:
            t += f" · Struktur {g[3]} %"
        parts.append(t)
    if v[5]:
        ne = sum(1 for st in v[5] if is_erase(st))
        if len(v[5]) - ne:
            parts.append(f"Retusche {len(v[5]) - ne} Strich(e)")
        if ne:
            parts.append(f"Radierer {ne} Strich(e)")
    return "; ".join(parts) if parts else "unverändert"


def _pchip(xs, ys, t):
    """Monotone kubische Interpolation (Fritsch–Carlson) – die Kurve schwingt zwischen den Punkten nicht über."""
    np = _np()
    xs, ys = np.asarray(xs, np.float64), np.asarray(ys, np.float64)
    n = len(xs)
    if n == 2:
        return np.interp(t, xs, ys)
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.zeros(n)
    for k in range(1, n - 1):
        if d[k - 1] * d[k] <= 0:
            m[k] = 0.0
        else:
            w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    m[0] = d[0] if n < 3 else ((2 * h[0] + h[1]) * d[0] - h[0] * d[1]) / (h[0] + h[1])
    m[-1] = d[-1] if n < 3 else ((2 * h[-1] + h[-2]) * d[-1] - h[-1] * d[-2]) / (h[-1] + h[-2])
    for e, k in ((0, 0), (-1, -1)):
        if m[e] * d[k] <= 0:
            m[e] = 0.0
        elif abs(m[e]) > 3 * abs(d[k]):
            m[e] = 3 * d[k]
    t = np.clip(t, xs[0], xs[-1])
    i = np.clip(np.searchsorted(xs, t, side="right") - 1, 0, n - 2)
    hh = h[i]
    s = (t - xs[i]) / hh
    h00, h10, h01, h11 = 2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s, -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2
    return h00 * ys[i] + h10 * hh * m[i] + h01 * ys[i + 1] + h11 * hh * m[i + 1]


def levels_map(spec, t):
    """Tonwertkorrektur + Gradationskurve auf Werte t (0–255, Helligkeit) → 0–255."""
    np = _np()
    ib, iw, g, ob, ow, pts = _norm_spec(spec)
    u = np.clip((np.asarray(t, np.float64) - ib) / max(iw - ib, 1e-6), 0.0, 1.0)
    if abs(g - 1.0) > 1e-6:
        u = np.power(u, 1.0 / g)
    v = ob + u * (ow - ob)
    xs, ys = zip(*pts)
    if any(abs(x - y) >= 0.05 for x, y in pts):
        v = _pchip(xs, ys, v)
    return np.clip(v, 0.0, 255.0)


LUT_N = 4096


def tone_lut(spec):
    """Tabelle für Werte 0–1 (Helligkeit) → 0–1."""
    np = _np()
    return (levels_map(spec, np.linspace(0.0, 255.0, LUT_N)) / 255.0).astype(np.float32)


def apply_lut(v, lut):
    np = _np()
    i = np.clip(np.rint(v * (LUT_N - 1)), 0, LUT_N - 1).astype(np.int32)
    return lut[i]


def light_channels(info, n):
    """Kanäle, deren gespeicherter Wert Helligkeit ist (True) bzw. Farbauftrag (False)."""
    if info.family in ("rgb", "lab") or (info.family == "gray" and not info_is_separation(info)):
        return [True] * n
    return [False] * n


def channel_names(info, n):
    """Kanäle für die Tonwertkorrektur: [(Schlüssel, Name)] – „Gesamt“ und Einzelkanäle (Grau/Lab nur Gesamt)."""
    fam = info.family
    out = [(ALL, "Gesamt")]
    if fam == "rgb" and n == 3:
        out += [(0, "Rot"), (1, "Grün"), (2, "Blau")]
    elif fam == "cmyk" and n == 4:
        out += [(0, "Cyan"), (1, "Magenta"), (2, "Gelb"), (3, "Schwarz")]
    elif fam not in ("gray", "lab") and n > 1:
        names = list(getattr(info, "chan_names", None) or [])
        out += [(i, names[i] if i < len(names) else f"Kanal {i + 1}") for i in range(n)]
    return out


def _apply_channels(v, info, tone):
    """Einzelkanäle der Tonwertkorrektur auf v (0–1 wie gespeichert, /Decode berücksichtigt) anwenden."""
    n = v.shape[2]
    light = light_channels(info, n)
    for i in range(n):
        spec = tone.get(i)
        if spec is None or spec_neutral(spec):
            continue
        lut = tone_lut(spec)
        if light[i]:
            v[..., i] = apply_lut(v[..., i], lut)
        else:
            v[..., i] = 1.0 - apply_lut(1.0 - v[..., i], lut)
    return v


def composite_light(v, info, prof=None):
    """Helligkeit 0–1 je Pixel für Histogramm/Pipette „Gesamt“: RGB Luminanz, CMYK L* (mit Profil), Lab L, sonst
    1 − mittlerer Farbauftrag bzw. Grau."""
    np = _np()
    n = v.shape[2]
    fam = info.family
    if fam == "rgb" and n == 3:
        return v[..., 0] * 0.2126 + v[..., 1] * 0.7152 + v[..., 2] * 0.0722
    if fam == "lab":
        return v[..., 0]
    if fam == "cmyk" and n == 4 and prof:
        try:
            from PIL import ImageCms
            Image = upscale._pil()
            fwd, _b = _icc_transforms(prof, "CMYK")
            a8 = np.clip(np.rint(v * 255.0), 0, 255).astype(np.uint8)
            lab = np.asarray(ImageCms.applyTransform(Image.fromarray(np.ascontiguousarray(a8), "CMYK"), fwd))
            return lab[..., 0].astype(np.float32) / 255.0
        except Exception:
            pass
    if light_channels(info, n)[0]:
        return v.mean(axis=2)
    return 1.0 - v.mean(axis=2)


def unit_values(arr, inverted=None):
    """Pixel (wie gespeichert) → Gleitkomma 0–1 mit umgekehrtem /Decode."""
    np = _np()
    top = 65535.0 if arr.dtype == np.uint16 else 255.0
    v = arr.astype(np.float32) / top
    for i, f in enumerate(inverted or []):
        if f and i < v.shape[2]:
            v[..., i] = 1.0 - v[..., i]
    return v


def histogram(arr, info, key, inverted=None, prof=None):
    """256 Werte (Helligkeit 0 → 255) für Kanal key."""
    np = _np()
    v = unit_values(arr, inverted)
    if key == ALL:
        t = composite_light(v, info, prof)
    else:
        t = v[..., int(key)]
        if not light_channels(info, v.shape[2])[int(key)]:
            t = 1.0 - t
    h, _e = np.histogram(np.clip(t, 0, 1) * 255.0, bins=256, range=(0, 255))
    return h


def auto_levels(hist, clip=0.001):
    """(Eingabe schwarz, Eingabe weiß) bei clip Anteil der Pixel an beiden Enden."""
    np = _np()
    c = np.cumsum(hist).astype(np.float64)
    tot = c[-1] if len(c) and c[-1] > 0 else 1.0
    lo = int(np.searchsorted(c, tot * clip))
    hi = int(np.searchsorted(c, tot * (1.0 - clip)))
    lo, hi = max(0, min(lo, 253)), max(lo + 2, min(hi, 255))
    return float(lo), float(hi)


def _gamma_for(p, target, spec):
    """Gamma, mit dem der Eingabewert p (0–255) auf target (0–255) abgebildet wird (übrige Werte bleiben)."""
    ib, iw, _g, ob, ow, _pts = _norm_spec(spec)
    t = (p - ib) / max(iw - ib, 1e-6)
    tt = (target - ob) / max(ow - ob, 1e-6)
    if not (0.001 < t < 0.999 and 0.001 < tt < 0.999):
        return None
    return min(max(math.log(t) / math.log(tt), 0.1), 9.99)


def pipette(arr, info, x, y, kind, tone, inverted=None, prof=None):
    """Pipette (seit 1.9.7): Schwarz-, Weiß- oder Graupunkt am Pixel (x, y) setzen. tone = {Kanal: Werte}; Rückgabe
    neues tone und Hinweis. RGB: Schwarz/Weiß je Kanal, Grau neutralisiert je Kanal (Gamma). CMYK: Schwarz/Weiß auf
    „Gesamt“ (sonst würde Schwarz 400 % Farbauftrag), Grau über das Profil (Lab-Neutralgrau → CMYK, C/M/Y je Kanal).
    Grau/Lab/Spotfarben: Schwarz/Weiß auf „Gesamt“, kein Graupunkt."""
    np = _np()
    h, w = arr.shape[:2]
    x0, x1 = max(0, int(x) - 1), min(w, int(x) + 2)
    y0, y1 = max(0, int(y) - 1), min(h, int(y) + 2)
    v = unit_values(arr[y0:y1, x0:x1], inverted)
    tone = dict(tone)
    fam, n = info.family, v.shape[2]
    light = light_channels(info, n)
    # Kanalwerte nach den bestehenden Einzelkanal-Korrekturen (Helligkeit 0–255)
    vv = _apply_channels(v.copy(), info, tone)
    chan = [float((vv[..., i] if light[i] else 1.0 - vv[..., i]).mean()) * 255.0 for i in range(n)]
    raw = [float((v[..., i] if light[i] else 1.0 - v[..., i]).mean()) * 255.0 for i in range(n)]
    comp = float(composite_light(vv, info, prof).mean()) * 255.0

    def setspec(k, **kw):
        sp = list(tone.get(k, TONE_NEUTRAL))
        for name, val in kw.items():
            sp[("ib", "iw", "g", "ob", "ow", "pts").index(name)] = val
        tone[k] = tuple(sp)
    if fam == "rgb" and n == 3:
        if kind in ("black", "white"):
            for i in range(3):
                if kind == "black":
                    setspec(i, ib=min(raw[i], _norm_spec(tone.get(i, TONE_NEUTRAL))[1] - 2))
                else:
                    setspec(i, iw=max(raw[i], _norm_spec(tone.get(i, TONE_NEUTRAL))[0] + 2))
            return tone, ("Schwarzpunkt" if kind == "black" else "Weißpunkt") + " je Kanal gesetzt"
        target = sum(chan) / 3.0
        done = 0
        for i in range(3):
            sp = tone.get(i, TONE_NEUTRAL)
            g = _gamma_for(raw[i], target, sp)
            if g is not None:
                setspec(i, g=round(g, 2))
                done += 1
        return tone, "Graupunkt: Kanäle neutralisiert" if done else "Graupunkt: Pixel zu dunkel/hell"
    if kind in ("black", "white"):
        spec = _norm_spec(tone.get(ALL, TONE_NEUTRAL))
        # Gesamt: Wert vor der Gesamt-Korrektur
        if kind == "black":
            setspec(ALL, ib=min(comp, spec[1] - 2))
        else:
            setspec(ALL, iw=max(comp, spec[0] + 2))
        return tone, ("Schwarzpunkt" if kind == "black" else "Weißpunkt") + " auf „Gesamt“ gesetzt"
    if fam == "cmyk" and n == 4:
        target = None
        if prof:
            try:
                from PIL import ImageCms
                Image = upscale._pil()
                fwd, back = _icc_transforms(prof, "CMYK")
                a8 = np.clip(np.rint(vv.reshape(-1, 1, 4).mean(axis=0, keepdims=True) * 255), 0, 255).astype(np.uint8)
                lab = np.asarray(ImageCms.applyTransform(Image.fromarray(a8, "CMYK"), fwd)).copy()
                lab[..., 1:] = 0                         # a = b = 0 (Pillow: vorzeichenbehaftet)
                cm = np.asarray(ImageCms.applyTransform(Image.fromarray(lab, "LAB"), back))
                target = [(1.0 - float(cm[0, 0, i]) / 255.0) * 255.0 for i in range(4)]
            except Exception:
                target = None
        if target is None:
            m = sum(chan[:3]) / 3.0
            target = [m, m, m, chan[3]]
        done = 0
        for i in range(3):
            g = _gamma_for(raw[i], target[i], tone.get(i, TONE_NEUTRAL))
            if g is not None:
                setspec(i, g=round(g, 2))
                done += 1
        return tone, ("Graupunkt: C/M/Y neutralisiert" + (" (über das Profil)" if prof else " (ohne Profil, Näherung)")) \
            if done else "Graupunkt: Pixel zu dunkel/hell"
    return tone, "Graupunkt nur bei RGB- und CMYK-Bildern"


def _curve(v, bright, contrast):
    """Tonwertkurve für Werte 0–1 (1 = hell): Helligkeit als Gamma (Schwarz und Weiß bleiben), Kontrast als
    S-Kurve um die Mitte (negativ = flacher)."""
    np = _np()
    if bright:
        g = 2.0 ** (-float(bright) / 60.0)          # +100 → γ ≈ 0,31 (heller), −100 → γ ≈ 3,2
        v = np.power(np.clip(v, 0.0, 1.0), g)
    k = float(contrast) / 100.0
    if k > 0:
        s = 1.0 + 9.0 * k                           # Steilheit der Sigmoide
        lo, hi = 1 / (1 + math.exp(s * 0.5)), 1 / (1 + math.exp(-s * 0.5))
        v = (1.0 / (1.0 + np.exp(-s * (v - 0.5))) - lo) / (hi - lo)
    elif k < 0:
        v = 0.5 + (v - 0.5) * (1.0 + 0.7 * k)
    return np.clip(v, 0.0, 1.0)


def _icc_transforms(profile, mode):
    """(Gerät → Lab, Lab → Gerät) über LittleCMS; profile = Pfad oder Bytes."""
    from PIL import ImageCms
    prof = ImageCms.ImageCmsProfile(io.BytesIO(profile)) if isinstance(profile, (bytes, bytearray)) \
        else ImageCms.ImageCmsProfile(profile)
    lab = ImageCms.createProfile("LAB", 5000)
    flags = ImageCms.Flags.BLACKPOINTCOMPENSATION if hasattr(ImageCms, "Flags") else 0x2000
    intent = ImageCms.Intent.RELATIVE_COLORIMETRIC if hasattr(ImageCms, "Intent") else 1
    fwd = ImageCms.buildTransform(prof, lab, mode, "LAB", intent, flags)
    back = ImageCms.buildTransform(lab, prof, "LAB", mode, intent, flags)
    return fwd, back


def embedded_icc(x):
    """Bytes des eingebetteten ICC-Profils (ICCBased) oder None."""
    cs = x.get("/ColorSpace")
    try:
        if isinstance(cs, pikepdf.Array) and len(cs) > 1 and str(cs[0]) == "/ICCBased":
            return bytes(cs[1].read_bytes())
    except Exception:
        pass
    return None


def grain_light(v, info):
    """Näherung der Helligkeit 0–1 für die Körnung (ohne Profil, schnell): RGB Luminanz, CMYK (1−K)·(1−Farbauftrag
    CMY), Lab L, Grau, Spotfarben 1 − mittlerer Farbauftrag."""
    np = _np()
    n = v.shape[2]
    fam = info.family
    if fam == "rgb" and n == 3:
        return v[..., 0] * 0.2126 + v[..., 1] * 0.7152 + v[..., 2] * 0.0722
    if fam == "lab":
        return v[..., 0].copy()
    if fam == "cmyk" and n == 4:
        return (1.0 - v[..., 3]) * (1.0 - np.clip(v[..., 0] * 0.3 + v[..., 1] * 0.59 + v[..., 2] * 0.11, 0, 1))
    if light_channels(info, n)[0]:
        return v.mean(axis=2)
    return 1.0 - v.mean(axis=2)


def _gauss(v, sigma):
    """Gauß-Weichzeichnung (getrennt je Achse, Rand gespiegelt) – genau auch für kleine σ."""
    np = _np()
    if sigma < 0.25:
        return v
    r = max(1, int(math.ceil(sigma * 3.0)))
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    out = v
    for ax in (0, 1):
        p = np.pad(out, [(r, r) if a == ax else (0, 0) for a in (0, 1)], mode="reflect")
        acc = np.zeros_like(out)
        n = out.shape[ax]
        for i, w in enumerate(k):
            acc += w * (p[i:i + n] if ax == 0 else p[:, i:i + n])
        out = acc
    return out


def grain_noise(h, w, sigma, seed):
    """Rauschfeld (h, w), Standardabweichung 1, weichgezeichnet mit σ (Pixel) – Korngröße. Große σ über ein kleineres
    Feld, das hochgerechnet wird (gleiche Wirkung, schneller)."""
    np = _np()
    rng = np.random.default_rng(int(seed))
    if sigma <= 2.0:
        n = rng.standard_normal((h, w)).astype(np.float32)
        n = _gauss(n, sigma)
    else:
        f = sigma / 1.0
        sh, sw = max(2, int(math.ceil(h / f)) + 2), max(2, int(math.ceil(w / f)) + 2)
        n = _gauss(rng.standard_normal((sh, sw)).astype(np.float32), 1.0)
        Image = upscale._pil()
        im = Image.fromarray(n, "F").resize((int(round(sw * f)), int(round(sh * f))), Image.BICUBIC)
        n = np.asarray(im, dtype=np.float32)[:h, :w]
    sd = float(n.std())
    return n / sd if sd > 1e-6 else n


def smooth_mask(y255):
    """Glätte-Maske (0–1): 1 auf Flächen mit wenig Struktur (Haut, Himmel, Verläufe), 0 an Kanten, Haaren, Text –
    lokale Struktur (Hochpass σ 1,5 px, quadratisches Mittel über σ 6 px) unter 1 → voll, über 3 → aus."""
    np = _np()
    hp = y255 - upscale._blur(y255, 1.5)
    act = np.sqrt(np.maximum(upscale._blur(hp * hp, 6.0), 0.0))
    m = np.clip((3.0 - act) / 2.0, 0.0, 1.0)
    return np.clip(upscale._blur(m, 4.0), 0.0, 1.0)


def stroke_region(stroke, W, H, x0=0, y0=0, cw=None, ch=None):
    """Deckung eines Pinselstrichs (normierte Koordinaten im Bild W × H) im Ausschnitt ab (x0, y0), cw × ch."""
    np = _np()
    Image = upscale._pil()
    from PIL import ImageDraw
    cw, ch = cw or W, ch or H
    _mode, size, hard, pts = stroke
    d = max(1.0, float(size) * max(W, H))
    r = d / 2.0
    im = Image.new("L", (cw, ch), 0)
    dr = ImageDraw.Draw(im)
    pp = [(u * W - x0, v * H - y0) for u, v in pts]
    if len(pp) > 1:
        dr.line(pp, fill=255, width=max(1, int(round(d))))
    for x, y in pp:
        dr.ellipse((x - r, y - r, x + r, y + r), fill=255)
    a = np.asarray(im, dtype=np.float32) / 255.0
    sig = r * (1.0 - min(max(float(hard), 0.0), 1.0)) * 0.5
    if sig >= 0.6:
        a = np.clip(upscale._blur(a, sig), 0.0, 1.0)
    return a


def grain_mask(y, g, W=None, H=None, x0=0, y0=0):
    """Wirkungsbereich der Körnung (0–1) für Helligkeit y (Ausschnitt ab x0/y0 eines Bilds W × H): automatisch (nur
    glatte Flächen) oder überall, danach die Pinselstriche („Korn hier“ = behalten, „hier nicht“ = entfernen)."""
    np = _np()
    h, w = y.shape
    W, H = W or w, H or h
    m = smooth_mask(y * 255.0) if g[4] else np.ones((h, w), np.float32)
    for st in g[6]:
        lay = stroke_region(st, W, H, x0, y0, w, h)
        m = m * (1.0 - lay) + lay if st[0] == KEEP else m * (1.0 - lay)
    return m


def origin_detail(oy, W, H, x0=0, y0=0, cw=None, ch=None):
    """Hochpass der klassisch (Lanczos) hochgerechneten Helligkeit oy des Originals für den Ausschnitt ab (x0, y0),
    cw × ch eines Bilds W × H (Struktur des Originals, Punkt 115)."""
    np = _np()
    Image = upscale._pil()
    cw, ch = cw or W, ch or H
    h0, w0 = oy.shape
    sx, sy = W / float(w0), H / float(h0)
    m = 24
    ox0, oy0 = max(0, int(math.floor((x0 - m) / sx))), max(0, int(math.floor((y0 - m) / sy)))
    ox1, oy1 = min(w0, int(math.ceil((x0 + cw + m) / sx))), min(h0, int(math.ceil((y0 + ch + m) / sy)))
    if ox1 <= ox0 or oy1 <= oy0:
        return np.zeros((ch, cw), np.float32)
    tw, th = max(1, int(round((ox1 - ox0) * sx))), max(1, int(round((oy1 - oy0) * sy)))
    d = np.asarray(Image.fromarray(np.ascontiguousarray(oy[oy0:oy1, ox0:ox1], dtype=np.float32), "F")
                   .resize((tw, th), Image.LANCZOS), dtype=np.float32)
    hp = d - upscale._blur(d, 5.0)
    ix, iy = int(round(x0 - ox0 * sx)), int(round(y0 - oy0 * sy))
    out = np.zeros((ch, cw), np.float32)
    part = hp[max(0, iy):max(0, iy) + ch, max(0, ix):max(0, ix) + cw]
    out[:part.shape[0], :part.shape[1]] = part
    return out


def apply_grain(v, info, g, origin_y=None, W=None, H=None, x0=0, y0=0, noise=None):
    """Körnung (und Struktur des Originals) auf v (0–1 wie gespeichert, /Decode berücksichtigt). Nur auf der
    Helligkeit: RGB/Grau/Lab direkt, CMYK und Spotfarben anteilig am Farbauftrag (reines K bleibt rein).
    W, H, x0, y0: Lage des Ausschnitts im ganzen Bild (Vorschau)."""
    np = _np()
    g = norm_grain(g)
    if not g:
        return v
    h, w = v.shape[:2]
    W, H = W or w, H or h
    y = np.clip(grain_light(v, info), 0.0, 1.0)
    m = grain_mask(y, g, W, H, x0, y0)
    mid = np.sqrt(np.clip(4.0 * y * (1.0 - y), 0.0, 1.0))
    delta = np.zeros((h, w), np.float32)
    if g[0] > 0:
        n = noise if noise is not None else grain_noise(h, w, g[2], g[5])
        delta += (g[0] / 100.0) * n * mid
    if g[3] and origin_y is not None:
        delta += (g[3] / 100.0) * 1.8 * origin_detail(origin_y, W, H, x0, y0, w, h)
    delta *= m
    n = v.shape[2]
    fam = info.family
    if light_channels(info, n)[0]:
        if fam == "lab":
            v[..., 0] += delta
        else:
            v += delta[..., None]
    else:
        f = np.clip(1.0 - delta / np.maximum(1.0 - y, 0.05), 0.0, 3.0)
        v *= f[..., None]
    return np.clip(v, 0.0, 1.0)


# ---------------------------------------------------------------------------
# Selektive Farbkorrektur (Punkt 346, seit 1.16.33)
# ---------------------------------------------------------------------------
# Eintrag je Farbbereich: (Bereich, Farbton °, Sättigung, Helligkeit, C, M, Y, K, relativ, Mitte °, Breite °, Übergang °,
# Mindestsättigung, Helligkeit von, Helligkeit bis). Feste Bereiche wie Photoshop (Rot … Schwarz) über RGB-Anteile,
# eigene Bereiche (e1–e3) über Farbton/Buntheit/Helligkeit in LCh (Lab). Farbton/Sättigung/Helligkeit wirken in LCh,
# C/M/Y/K bei CMYK-Bildern direkt auf den Kanälen (Schwarzaufbau bleibt), bei RGB auf den Gegenfarben (C = 1 − R …,
# K auf alle drei). Gewicht 0–1 je Pixel – weiche Übergänge; die Bereiche werden vom Stand vor dieser Stufe bestimmt.
# 352 (1.16.38): alle Bereiche rechnen ihre Änderung vom selben Ausgangsbild (keine Reihenfolge, kein Überschreiben):
# C/M/Y/K-Änderungen addieren sich wie in Photoshop, Farbton/Sättigung/Helligkeit/Färben werden bei Überlappung
# (Summe der Gewichte > 1) nach Gewicht gemittelt. Feste Bereiche bei CMYK aus den Kanalwerten (wie Photoshop),
# das Profil nur für eigene Bereiche und die Lab-Rechnung.
SEL_FIXED = ("red", "yellow", "green", "cyan", "blue", "magenta", "white", "neutral", "black")
SEL_CUSTOM = ("e1", "e2", "e3")
SEL_ALL = "all"             # 350: ganzes Bild (z. B. zum Färben)
SEL_KEYS = (SEL_ALL,) + SEL_FIXED + SEL_CUSTOM
SEL_NAMES = {"all": "Alle Farben", "red": "Rot", "yellow": "Gelb", "green": "Grün", "cyan": "Cyan", "blue": "Blau", "magenta": "Magenta",
             "white": "Weiß", "neutral": "Neutral", "black": "Schwarz", "e1": "Eigener Bereich 1",
             "e2": "Eigener Bereich 2", "e3": "Eigener Bereich 3"}
SEL_DEFAULT = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, True, 0.0, 15.0, 45.0, 10.0, 0.0, 100.0, False, 0.0, 25.0)
# 350 (1.16.36): Elemente 15–17 = Färben (wie Photoshop „Farbton/Sättigung › Färben“), Farbton 0–360°, Sättigung 0–100
COLORIZE_C = 0.8            # Sättigung 100 beim Färben = Buntheit C* 80
# 353 (1.16.39): Elemente 18/19 = voll/Übergang rechts der Mitte (10/11 = links); fehlen sie, gelten die linken Werte


def sel_entry(key, vals=None):
    """Vollständiger, bereinigter Eintrag für Bereich key."""
    v = (list(vals or ()) + list(SEL_DEFAULT[len(vals or ()):]))[:17]
    h = round(min(max(float(v[0]), -180.0), 180.0), 1)
    sl = [round(min(max(float(x), -100.0), 100.0), 1) for x in v[1:7]]
    rel = bool(v[7])
    hc = round(float(v[8]) % 360.0, 1)
    hin = round(min(max(float(v[9]), 0.0), 180.0), 1)
    hout = round(min(max(float(v[10]), hin), 180.0), 1)
    minc = round(min(max(float(v[11]), 0.0), 100.0), 1)
    llo = round(min(max(float(v[12]), 0.0), 100.0), 1)
    lhi = round(min(max(float(v[13]), llo), 100.0), 1)
    col = bool(v[14])
    ch = round(float(v[15]) % 360.0, 1)
    cs = round(min(max(float(v[16]), 0.0), 100.0), 1)
    raw = list(vals or ())
    hin_r = round(min(max(float(raw[17]), 0.0), 180.0), 1) if len(raw) > 17 else hin
    hout_r = round(min(max(float(raw[18]), hin_r), 180.0), 1) if len(raw) > 18 else max(hout, hin_r)
    return (str(key), h) + tuple(sl) + (rel, hc, hin, hout, minc, llo, lhi, col, ch, cs, hin_r, hout_r)


def sel_active(e):
    return abs(e[1]) >= 0.05 or any(abs(x) >= 0.05 for x in e[2:8]) or (len(e) > 15 and bool(e[15]))


def norm_selective(sel):
    out = {}
    for e in (sel or ()):
        try:
            if str(e[0]) not in SEL_KEYS:
                continue
            n = sel_entry(e[0], e[1:])
            if sel_active(n):
                out[n[0]] = n
        except Exception:
            continue
    return tuple(out[k] for k in SEL_KEYS if k in out)


def _sel_rgb_lab(v, info, prof, need_lab):
    """(RGB 0–1, Lab oder None, Hinweis) als Grundlage der Bereiche."""
    np = _np()
    fam, n = info.family, v.shape[2]
    if fam == "rgb" and n == 3:
        return v, (_srgb_to_lab(v) if need_lab else None), ""
    if fam == "cmyk" and n == 4:
        if prof:
            try:
                Image = upscale._pil()
                from PIL import ImageCms
                fwd, _b = _icc_transforms(prof, "CMYK")
                a8 = np.clip(np.rint(v * 255.0), 0, 255).astype(np.uint8)
                lab8 = np.asarray(ImageCms.applyTransform(Image.fromarray(np.ascontiguousarray(a8), "CMYK"), fwd))
                lab = np.empty(lab8.shape, np.float32)
                lab[..., 0] = lab8[..., 0].astype(np.float32) * (100.0 / 255.0)
                lab[..., 1:] = lab8[..., 1:].view(np.int8).astype(np.float32)
                return _cmyk_dev_rgb(v), lab, ""          # 352: feste Bereiche aus den Kanalwerten
            except Exception:
                pass
        rgb = _cmyk_dev_rgb(v)
        return rgb, (_srgb_to_lab(rgb) if need_lab else None), \
            ("Eigene Bereiche ohne Profil (Näherung)" if need_lab else "")
    return None, None, "Selektive Farbe nur bei RGB- und CMYK-Bildern"


def _cmyk_dev_rgb(v):
    """352: Gegenfarben der CMYK-Kanäle (1 − C)·(1 − K) … – Grundlage der festen Bereiche wie in Photoshop."""
    return ((1.0 - v[..., :3]) * (1.0 - v[..., 3:4])).astype(_np().float32)


def _fixed_weight(rgb, key):
    np = _np()
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    md = r + g + b - mx - mn
    if key == SEL_ALL:
        return np.ones_like(r)
    if key == "white":
        return np.clip((mn - 0.5) * 2.0, 0.0, 1.0)
    if key == "black":
        return np.clip((0.5 - mx) * 2.0, 0.0, 1.0)
    if key == "neutral":
        return np.clip(1.0 - (np.abs(mx - 0.5) + np.abs(mn - 0.5)), 0.0, 1.0)
    top = {"red": r, "green": g, "blue": b}.get(key)
    if top is not None:                                 # Primärfarbe: Kanal ist der größte
        return np.where(top >= mx, mx - md, 0.0)
    low = {"yellow": b, "cyan": r, "magenta": g}[key]    # Mischfarbe: Gegenkanal ist der kleinste
    return np.where(low <= mn, md - mn, 0.0)


def _smooth(t):
    np = _np()
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _custom_weight(lab, e):
    np = _np()
    hc, hin, hout, minc, llo, lhi = e[9:15]
    hin_r, hout_r = (e[18], e[19]) if len(e) > 19 else (hin, hout)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    C = np.hypot(a, b)
    h = np.degrees(np.arctan2(b, a)) % 360.0
    ds = (h - hc + 180.0) % 360.0 - 180.0              # 353: < 0 links der Mitte, > 0 rechts
    d = np.abs(ds)
    hi_ = np.where(ds < 0, hin, hin_r)
    ho_ = np.where(ds < 0, hout, hout_r)
    span = ho_ - hi_
    wh = np.where(span > 1e-6, 1.0 - _smooth((d - hi_) / np.maximum(span, 1e-6)), (d <= hi_).astype(np.float32))
    wc = _smooth((C - (minc - 4.0)) / 8.0) if minc > 0 else np.ones_like(C)
    wl = _smooth((L - (llo - 4.0)) / 8.0) * (1.0 - _smooth((L - (lhi - 4.0)) / 8.0)) \
        if (llo > 0 or lhi < 100) else np.ones_like(L)
    return (wh * wc * wl).astype(np.float32)


def selective_weight(v, info, e, prof=None):
    """Gewicht 0–1 je Pixel für Bereich e (Werte 0–1 wie in adjust_array) bzw. None (Bildart nicht möglich)."""
    e = sel_entry(e[0], e[1:]) if len(e) < 20 else e
    custom = e[0] in SEL_CUSTOM
    rgb, lab, _n = _sel_rgb_lab(v, info, prof, custom)
    if rgb is None:
        return None
    return _custom_weight(lab, e) if custom else _fixed_weight(rgb, e[0]).astype(_np().float32)


def ps_hue_rgb(h):
    """Farbe (sRGB 0–1) zu einem Farbton auf der Photoshop-Skala (HSB: 0° Rot, 60° Gelb, 120° Grün … voll gesättigt)."""
    h = (float(h) % 360.0) / 60.0
    k = lambda n: max(0.0, min(1.0, abs((h + n) % 6.0 - 3.0) - 1.0))
    return k(0.0), k(4.0), k(2.0)


def ps_hue_to_lch(h):
    """350: Farbton der Photoshop-Skala → Farbton in LCh (Grad)."""
    np = _np()
    lab = _srgb_to_lab(np.array([[ps_hue_rgb(h)]], np.float32))[0, 0]
    return math.degrees(math.atan2(float(lab[2]), float(lab[1]))) % 360.0


def lch_to_ps_hue(hl):
    """Umkehrung von ps_hue_to_lch (auf 1° genau) – für die Pipette „Ton übernehmen“."""
    best, bd = 0, 999.0
    for h in range(360):
        d = abs((ps_hue_to_lch(h) - hl + 180.0) % 360.0 - 180.0)
        if d < bd:
            best, bd = h, d
    return float(best)


def _lch_adjust(lab, w, e):
    np = _np()
    out = lab.copy()
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    C = np.hypot(a, b)
    h = np.arctan2(b, a)
    if len(e) > 15 and e[15]:                           # 350: Färben – ein Farbton für alle Pixel des Bereichs
        if abs(e[3]) >= 0.05:
            k = w * e[3] / 100.0
            L = np.where(k > 0, L + k * (100.0 - L), L + k * L)
        L = np.clip(L, 0.0, 100.0)
        ct = e[17] * COLORIZE_C * (1.0 - np.abs(L / 50.0 - 1.0))     # wie HSL: zu Schwarz/Weiß hin ohne Farbe
        ht = math.radians(ps_hue_to_lch(e[16]))
        out[..., 0] = L
        out[..., 1] = a * (1.0 - w) + ct * math.cos(ht) * w
        out[..., 2] = b * (1.0 - w) + ct * math.sin(ht) * w
        return out
    if abs(e[1]) >= 0.05:
        h = h + np.radians(e[1]) * w
    if abs(e[2]) >= 0.05:
        C = C * np.maximum(0.0, 1.0 + w * e[2] / 100.0)
    if abs(e[3]) >= 0.05:
        k = w * e[3] / 100.0
        L = np.where(k > 0, L + k * (100.0 - L), L + k * L)
    out[..., 0] = np.clip(L, 0.0, 100.0)
    out[..., 1] = C * np.cos(h)
    out[..., 2] = C * np.sin(h)
    return out


def apply_selective(v, info, sel, prof=None):
    """Selektive Farbkorrektur auf v (0–1 wie gespeichert nach /Decode, CMYK = Farbauftrag). Rückgabe (v, Hinweis).
    352: alle Bereiche vom selben Ausgangsbild – C/M/Y/K-Änderungen addiert, Farbton/Sättigung/Helligkeit/Färben bei
    Überlappung nach Gewicht gemittelt."""
    np = _np()
    sel = norm_selective(sel)
    if not sel:
        return v, ""
    fam, n = info.family, v.shape[2]
    custom = any(e[0] in SEL_CUSTOM for e in sel)
    rgb, lab, note = _sel_rgb_lab(v, info, prof, custom)
    if rgb is None:
        return v, note
    is_cmyk = fam == "cmyk" and n == 4
    v0 = v.astype(np.float32, copy=True)
    ws = [(e, _custom_weight(lab, e) if e[0] in SEL_CUSTOM else _fixed_weight(rgb, e[0]).astype(np.float32))
          for e in sel]
    ws = [(e, np.clip(w, 0.0, 1.0)) for e, w in ws if np.any(w > 1e-4)]
    hsl_of = lambda e: abs(e[1]) >= 0.05 or abs(e[2]) >= 0.05 or abs(e[3]) >= 0.05 or bool(e[15])
    d_hsl = np.zeros_like(v0)
    w_hsl = np.zeros(v0.shape[:2], np.float32)
    d_cmyk = np.zeros_like(v0)
    hs = [(e, w) for e, w in ws if hsl_of(e)]
    if hs:
        conv = None                                     # Ausgangsbild einmal nach Lab: (lab, base, to_dev)
        if not is_cmyk:
            lab0 = _srgb_to_lab(v0)
            conv = (lab0, _lab_to_srgb(lab0).astype(np.float32), lambda nl: _lab_to_srgb(nl).astype(np.float32))
        else:
            if prof:
                try:
                    Image = upscale._pil()
                    from PIL import ImageCms
                    fwd, back = _icc_transforms(prof, "CMYK")
                    a8 = np.clip(np.rint(v0 * 255.0), 0, 255).astype(np.uint8)
                    lab8 = np.asarray(ImageCms.applyTransform(Image.fromarray(np.ascontiguousarray(a8), "CMYK"),
                                                              fwd)).copy()
                    lab_c = np.empty(lab8.shape, np.float32)
                    lab_c[..., 0] = lab8[..., 0] * (100.0 / 255.0)
                    lab_c[..., 1:] = lab8[..., 1:].view(np.int8).astype(np.float32)
                    base = np.asarray(ImageCms.applyTransform(Image.fromarray(lab8, "LAB"), back),
                                      dtype=np.float32) / 255.0

                    def to_dev(nl, back=back, shape=lab8.shape):
                        l8 = np.empty(shape, np.uint8)
                        l8[..., 0] = np.clip(np.rint(nl[..., 0] * 2.55), 0, 255).astype(np.uint8)
                        l8[..., 1:] = np.clip(np.rint(nl[..., 1:]), -128, 127).astype(np.int8).view(np.uint8)
                        return np.asarray(ImageCms.applyTransform(Image.fromarray(l8, "LAB"), back),
                                          dtype=np.float32) / 255.0
                    conv = (lab_c, base, to_dev)
                    note = note or "Farbton/Sättigung/Helligkeit bei CMYK über Lab (Änderung je Kanal übertragen)"
                except Exception:
                    conv = None
                    note = "CMYK-Profil nicht nutzbar – Farbton/Sättigung/Helligkeit als Näherung ohne Profil"
            if conv is None:                            # ohne Profil: auf C/M/Y als RGB, Schwarz bleibt
                rgb3 = 1.0 - v0[..., :3]
                lab0 = _srgb_to_lab(rgb3)
                base4 = v0.copy()
                base4[..., :3] = 1.0 - _lab_to_srgb(lab0).astype(np.float32)

                def to_dev(nl, v0=v0):
                    out = v0.copy()
                    out[..., :3] = 1.0 - _lab_to_srgb(nl).astype(np.float32)
                    return out
                conv = (lab0, base4, to_dev)
                note = note or "Farbton/Sättigung/Helligkeit bei CMYK ohne Profil (Näherung)"
        lab0, base, to_dev = conv
        for e, w in hs:
            d_hsl += to_dev(_lch_adjust(lab0, w, e)) - base
            w_hsl += w
        d_hsl /= np.maximum(1.0, w_hsl)[..., None]      # Überlappung: Mittelwert statt Summe
    for e, w in ws:
        adj = e[4:8]
        if not any(abs(x) >= 0.05 for x in adj):
            continue
        rel = e[8]
        if is_cmyk:
            for i in range(4):
                if abs(adj[i]) >= 0.05:
                    d_cmyk[..., i] += w * adj[i] / 100.0 * (v0[..., i] if rel else 1.0)
        elif fam == "rgb" and n == 3:
            for i in range(3):
                a_ = adj[i] + adj[3]
                if abs(a_) >= 0.05:                     # Gegenfarbe 1 − R … ändern
                    d_cmyk[..., i] -= w * a_ / 100.0 * ((1.0 - v0[..., i]) if rel else 1.0)
    return np.clip(v0 + d_hsl + d_cmyk, 0.0, 1.0), note


def sel_overlaps(v, info, sel, prof=None, frac=0.005):
    """352: Paare aktiver Bereiche, die dieselben Pixel stark erfassen (beide Gewichte ≥ 0,5 auf mindestens frac
    des Bildes) – [(Name, Name)]."""
    np = _np()
    sel = norm_selective(sel)
    if len(sel) < 2:
        return []
    custom = any(e[0] in SEL_CUSTOM for e in sel)
    rgb, lab, _n = _sel_rgb_lab(v, info, prof, custom)
    if rgb is None:
        return []
    ws = [(e[0], (_custom_weight(lab, e) if e[0] in SEL_CUSTOM else _fixed_weight(rgb, e[0])) >= 0.5)
          for e in sel if e[0] != SEL_ALL]
    out = []
    for i in range(len(ws)):
        for j in range(i + 1, len(ws)):
            if float(np.mean(ws[i][1] & ws[j][1])) >= frac:
                out.append((SEL_NAMES[ws[i][0]], SEL_NAMES[ws[j][0]]))
    return out


def sel_probe(arr, info, x, y, inverted=None, prof=None):
    """Pipette „Bereich wählen“: Farbe am Pixel (x, y) (3 × 3 gemittelt) → dict(L, C, h, fixed={Bereich: Gewicht})
    bzw. None."""
    np = _np()
    h, w = arr.shape[:2]
    x0, x1 = max(0, int(x) - 1), min(w, int(x) + 2)
    y0, y1 = max(0, int(y) - 1), min(h, int(y) + 2)
    v = unit_values(arr[y0:y1, x0:x1], inverted).reshape(1, -1, arr.shape[2]).mean(axis=1, keepdims=True)
    rgb, lab, _n = _sel_rgb_lab(v.astype(np.float32), info, prof, True)
    if rgb is None:
        return None
    L, a, b = (float(t) for t in lab[0, 0])
    fixed = {k: float(_fixed_weight(rgb, k)[0, 0]) for k in SEL_FIXED}
    return {"L": L, "C": math.hypot(a, b), "h": math.degrees(math.atan2(b, a)) % 360.0, "fixed": fixed}


def lch_to_rgb8(L, C, h):
    """Anzeigefarbe für den Farbtonbalken."""
    np = _np()
    lab = np.array([[[L, C * math.cos(math.radians(h)), C * math.sin(math.radians(h))]]], np.float32)
    r = _lab_to_srgb(lab)[0, 0]
    return tuple(int(round(float(t) * 255)) for t in r)


def adjust_array(arr, info, vals, inverted=None, cmyk_profile=None, origin_y=None, region=None, grain=True,
                 view=None, retouch=True):
    """Pixel (wie gespeichert) anpassen. vals = (Helligkeit, Kontrast, Sättigung[, Tonwert[, Körnung]]) – siehe
    norm_vals. Reihenfolge: Einzelkanäle der Tonwertkorrektur/Gradation → „Gesamt“ → Helligkeit/Kontrast → Sättigung →
    Körnung. origin_y: Helligkeit des Originals vor dem Hochrechnen (Struktur), region = (W, H, x0, y0) wenn arr ein
    Ausschnitt ist (Vorschau); grain=False lässt die Körnung weg (verkleinerte Vorschau).
    inverted: Kanäle mit umgekehrtem /Decode. cmyk_profile: Pfad/Bytes für CMYK (sonst Näherung ohne Profil).
    Retusche (seit 1.10.1) zuerst, auf den gespeicherten Werten: view = (W, H, vx, vy, vw, vh) wie bei apply_retouch
    (sonst aus region bzw. das ganze Bild); retouch=False, wenn arr schon retuschiert ist.
    Rückgabe: (Array, Hinweis)."""
    np = _np()
    vals = norm_vals(vals)
    if retouch and vals[5]:
        if view is None and region is not None:
            view = (region[0], region[1], region[2], region[3], arr.shape[1], arr.shape[0])
        arr = apply_retouch(arr, vals[5], view)
    b, c, s = vals[:3]
    tone = tone_dict(vals)
    n = arr.shape[2]
    top = 65535.0 if arr.dtype == np.uint16 else 255.0
    v = unit_values(arr, inverted)
    inv = list(inverted or [False] * n)
    fam = info.family
    note = ""
    v = _apply_channels(v, info, tone)
    allspec = tone.get(ALL)
    lut_all = tone_lut(allspec) if allspec is not None and not spec_neutral(allspec) else None
    bcs = any(abs(x) >= 0.5 for x in (b, c, s))

    def curve(t):
        if lut_all is not None:
            t = apply_lut(t, lut_all)
        return _curve(t, b, c) if (b or c) else t
    if fam == "cmyk" and n == 4 and cmyk_profile and (lut_all is not None or bcs):
        a8 = np.clip(np.rint(v * 255.0), 0, 255).astype(np.uint8)
        Image = upscale._pil()
        from PIL import ImageCms
        fwd, back = _icc_transforms(cmyk_profile, "CMYK")
        lab8 = np.asarray(ImageCms.applyTransform(Image.fromarray(a8, "CMYK"), fwd)).copy()
        # Pillow-LAB: L 0–255, a/b als vorzeichenbehaftete Bytes (0 = neutral; bis 1.9.6 fälschlich 128 angenommen)
        L = curve(lab8[..., 0].astype(np.float32) / 255.0) * 255.0
        ab = lab8[..., 1:].view(np.int8).astype(np.float32)
        if s:
            ab = ab * max(0.0, 1.0 + s / 100.0)
        lab8[..., 0] = np.clip(np.rint(L), 0, 255).astype(np.uint8)
        lab8[..., 1:] = np.clip(np.rint(ab), -128, 127).astype(np.int8).view(np.uint8)
        out8 = np.asarray(ImageCms.applyTransform(Image.fromarray(lab8, "LAB"), back), dtype=np.float32)
        v = out8 / 255.0
        note = "CMYK über Lab (Schwarzaufbau neu)"
    elif fam == "cmyk" and n == 4:
        if lut_all is not None or b or c:
            for i in range(4):
                v[..., i] = 1.0 - curve(1.0 - v[..., i])
        if s:
            k = v[..., 3:4]
            cmy = v[..., :3]
            g = cmy.mean(axis=2, keepdims=True)
            v[..., :3] = np.clip(g + (cmy - g) * max(0.0, 1.0 + s / 100.0), 0.0, 1.0)
            v[..., 3:4] = k
        if lut_all is not None or bcs:
            note = "CMYK ohne Profil (Näherung)"
    elif fam == "rgb" and n == 3:
        v = curve(v)
        if s:
            lab = _srgb_to_lab(v)
            f = max(0.0, 1.0 + s / 100.0)
            lab[..., 1:] *= f
            v = _lab_to_srgb(lab).astype(np.float32)
    elif fam == "gray" and n == 1 and not info_is_separation(info):
        v = curve(v)
    elif fam == "lab" and n == 3:
        v[..., 0] = curve(v[..., 0])
        if s:
            v[..., 1:] = np.clip((v[..., 1:] - 0.5) * max(0.0, 1.0 + s / 100.0) + 0.5, 0.0, 1.0)
    else:
        # Spotfarben/DeviceN: Werte sind Farbauftrag (1 = voll) – nur Tonwertkurve, Sättigung ohne Wirkung
        v = 1.0 - curve(1.0 - v)
        if s:
            note = "Sättigung nicht bei Spotfarben-Bildern"
    if vals[6]:                                          # 346: selektive Farbkorrektur
        v, n2 = apply_selective(v, info, vals[6], cmyk_profile)
        if n2:
            note = (note + " · " if note else "") + n2
    if grain and vals[4]:
        W, H, x0, y0 = region or (arr.shape[1], arr.shape[0], 0, 0)
        v = apply_grain(v, info, vals[4], origin_y, W, H, x0, y0)
    for i in range(n):
        if inv[i]:
            v[..., i] = 1.0 - v[..., i]
    out = np.clip(np.rint(v * top), 0, top).astype(arr.dtype)
    return out, note


def info_is_separation(info):
    return bool(getattr(info, "separation", False))


def info_of(x):
    """upscale.Info mit Kennzeichen für Separation (ein Kanal Farbauftrag statt Grau). Indizierte Bilder und Bilder mit
    Farb-/Bildmaske werden vorher in place vereinfacht (197, seit 1.15.1)."""
    try:
        upscale.normalize(x)
    except Exception:
        pass
    inf = upscale.Info(x)
    cs = x.get("/ColorSpace")
    try:
        inf.separation = isinstance(cs, pikepdf.Array) and len(cs) and str(cs[0]) in ("/Separation", "/DeviceN")
    except Exception:
        inf.separation = False
    inf.chan_names = []
    try:
        if isinstance(cs, pikepdf.Array) and len(cs) > 1:
            if str(cs[0]) == "/DeviceN":
                inf.chan_names = [str(nm).lstrip("/") for nm in cs[1]]
            elif str(cs[0]) == "/Separation":
                inf.chan_names = [str(cs[1]).lstrip("/")]
    except Exception:
        pass
    return inf


class BaseCache:
    """Geöffnete Ausgangsdateien für „Farbe anpassen“ (Bild vor der ersten Anpassung)."""

    def __init__(self):
        self._open = {}

    def image(self, base):
        path, page, key = base[:3]
        k = (path, page)
        if k not in self._open:
            from . import outline
            try:
                self._open[k] = outline._single_page(path, page)
            except Exception:
                self._open[k] = None
        pair = self._open[k]
        if not pair:
            return None
        return find_image(pair[1], key)

    def close(self):
        for pair in self._open.values():
            if not pair:
                continue
            for p in pair:
                try:
                    p.close()
                except Exception:
                    pass
        self._open = {}


def _plain(o):
    """Direkte Kopie einfacher PDF-Werte (Name, Zahl, Array, Dictionary) – ohne Bindung an die Quelldatei."""
    if o is None:
        return None
    if isinstance(o, pikepdf.Name):
        return pikepdf.Name(str(o))
    if isinstance(o, pikepdf.Array):
        return pikepdf.Array([_plain(v) for v in o])
    if isinstance(o, pikepdf.Dictionary):
        return pikepdf.Dictionary({str(k): _plain(v) for k, v in o.items()})
    try:
        if isinstance(o, (int, float, bool)):
            return o
        if o._type_code == pikepdf.ObjectType.integer:
            return int(o)
        if o._type_code == pikepdf.ObjectType.real:
            return float(o)
        if o._type_code == pikepdf.ObjectType.boolean:
            return bool(o)
    except Exception:
        pass
    return o


ORIGIN_KEY = "/PVOrigin"


def origin_of(x):
    """Original vor dem Hochrechnen (Pfad, Seite, Kennung[, Ausschnitt]) aus dem Bild-XObject (von PrimeView beim
    Hochrechnen vermerkt, seit 1.9.8; Ausschnitt (x0, y0, x1, y1) in Pixeln des Originals seit 1.9.10, wenn nur der
    sichtbare Teil hochgerechnet wurde) oder None."""
    import json
    try:
        t = x.get(ORIGIN_KEY)
        if t is None:
            return None
        d = json.loads(str(t))
        path, page, key = d[:3]
        o = (str(path), int(page), tuple(key))
        if len(d) > 3 and d[3]:
            o = o + (tuple(int(v) for v in d[3]),)
        return o
    except Exception:
        return None


def set_origin(x, path, page, key, crop=None):
    import json
    d = [path, int(page), list(key)]
    if crop:
        d.append([int(v) for v in crop])
    x[ORIGIN_KEY] = pikepdf.String(json.dumps(d))


def compose_crop(origin, w, h, box):
    """Ausschnitt box (Pixel des Bildes w × h) in Pixeln des Originals – berücksichtigt einen früheren Ausschnitt."""
    if len(origin) > 3 and origin[3]:
        c = origin[3]
        sx, sy = (c[2] - c[0]) / float(w), (c[3] - c[1]) / float(h)
        return (int(round(c[0] + box[0] * sx)), int(round(c[1] + box[1] * sy)),
                int(round(c[0] + box[2] * sx)), int(round(c[1] + box[3] * sy)))
    return tuple(box)


def origin_light(g, cache, cmyk_profile=None):
    """Helligkeit (0–1) des Originals vor dem Hochrechnen für die Struktur der Körnung oder None."""
    if not g or not g[3] or not g[7]:
        return None
    o = cache.image(g[7])
    if o is None:
        return None
    inf = info_of(o)
    if not inf.ok:
        return None
    a = upscale.read_pixels(o, inf)
    if len(g[7]) > 3 and g[7][3]:                 # nur der sichtbare Ausschnitt wurde hochgerechnet (130a)
        x0, y0, x1, y1 = g[7][3]
        a = a[max(0, y0):y1, max(0, x0):x1]
    return grain_light(unit_values(a, _decode_inverted(o, a.shape[2])), inf)


def apply_adjust(x, vals, base, cur_path, page, cache, cmyk_profile=None, pdf=None):
    """Farbanpassung auf das Bild-XObject x (in place). base = (Pfad, Seite, Kennung) des Bildes vor der ersten
    Anpassung oder None (x ist noch unverändert). Rückgabe: (Hinweis, neue Ausgangsangabe oder None = keine Anpassung
    mehr)."""
    np = _np()
    try:
        upscale.normalize(x)                      # indiziert/Maske → einfaches Bild (197)
    except Exception:
        pass
    orig = None
    if base is not None:
        orig = cache.image(base)
    if orig is None:                              # noch keine Anpassung (bzw. Ausgang nicht mehr da): x selbst
        base = (cur_path, page, image_key(x))
        orig = x
    info = info_of(orig)
    if not info.ok:
        raise ValueError(info.reason)
    if is_neutral(vals):
        if orig is not x:                         # Ausgangsbild zurück (gespeicherte Daten unverändert)
            raw = bytes(orig.read_raw_bytes())
            dp = orig.get("/DecodeParms")
            x.write(raw, filter=_plain(orig.get("/Filter")), decode_parms=_plain(dp) if dp is not None else None)
            for k in ("/Width", "/Height", "/BitsPerComponent"):
                v = orig.get(k)                   # JPEG 2000: /BitsPerComponent darf fehlen (143)
                x[k] = int(v) if v is not None else int(info.bpc)
            _erase_smask(x, orig, (), info, pdf)  # 338: Maske des Ausgangsbildes zurück
        return "", None
    arr = upscale.read_pixels(orig, info)
    prof = None
    if info.family == "cmyk":
        prof = embedded_icc(orig) or cmyk_profile
    oy = origin_light(norm_vals(vals)[4], cache, cmyk_profile)
    out, note = adjust_array(arr, info, vals, _decode_inverted(orig, arr.shape[2]), prof, origin_y=oy)
    if orig is not x:
        # Daten des Ausgangsbildes (Filter/Größe) übernehmen, bevor neu geschrieben wird
        for k in ("/Width", "/Height", "/BitsPerComponent"):
            v = orig.get(k)
            x[k] = int(v) if v is not None else int(info.bpc)
    upscale.write_image(x, out, info, upscale.JPEG_KEEP)
    _erase_smask(x, orig, norm_vals(vals)[5], info, pdf)   # 338: Radierer → Maske (vom Ausgangsbild aus)
    return note, base


def _erase_smask(x, orig, strokes, info, pdf):
    """338: Radierer in die Maske rechnen: Maske von x = Maske des Ausgangsbildes × (1 − Radiermaske). Die so erzeugte
    SMask trägt /PVErase; ohne Radierer-Striche wird nur eine solche Maske wieder zurückgesetzt (andere Masken bleiben
    unberührt). Ohne PDF (alte Aufrufer) nichts."""
    if pdf is None:
        return
    er = [st for st in norm_retouch(strokes) if is_erase(st)]
    cur = x.get("/SMask")
    ours = isinstance(cur, pikepdf.Stream) and bool(cur.get("/PVErase", False))
    if not er and not ours:
        return
    try:
        base_a = alpha_of(orig) if orig is not x or not ours else None
    except Exception:
        base_a = None
    h, w = int(info.h), int(info.w)
    if not er:                                    # Radierer entfernt → Maske des Ausgangsbildes zurück
        if base_a is None:
            del x["/SMask"]
        else:
            _put_mask(x, pdf, base_a, h, w, False)
        return
    a = erased_alpha(base_a, er, (h, w))
    _put_mask(x, pdf, a, h, w, True)


def _put_mask(x, pdf, a, h, w, tag):
    np = _np()
    if a.shape[:2] != (h, w):
        Image = upscale._pil()
        a = np.asarray(Image.fromarray(np.ascontiguousarray(a, dtype=np.float32)).resize((w, h), Image.BILINEAR),
                       dtype=np.float32)
    set_smask(x, pdf, np.clip(np.rint(a * 255.0), 0, 255).astype(np.uint8))
    if tag:
        x["/SMask"]["/PVErase"] = True


# ---------------------------------------------------------------------------
# Freistellen (106): zusammenhängende Hintergrundfläche vom Rand aus
# ---------------------------------------------------------------------------
def _runs(cand):
    """Lauflängen je Zeile: (Zeile, Anfang, Ende exkl.) als numpy-Arrays."""
    np = _np()
    h, w = cand.shape
    p = np.zeros((h, w + 2), dtype=np.int8)
    p[:, 1:-1] = cand
    d = np.diff(p, axis=1)
    rs, cs = np.nonzero(d == 1)
    re_, ce = np.nonzero(d == -1)
    return rs, cs, ce


def border_components(cand):
    """Pixel der Kandidatenmaske, die über 4er-Nachbarschaft mit dem Bildrand verbunden sind (bool (h, w))."""
    np = _np()
    h, w = cand.shape
    rows, s, e = _runs(cand)
    n = len(rows)
    if n == 0:
        return np.zeros_like(cand, dtype=bool)
    # Verknüpfungen zwischen Läufen benachbarter Zeilen
    starts_of_row = np.searchsorted(rows, np.arange(h + 1))
    ea, eb = [], []
    for r in range(h - 1):
        a0, a1 = starts_of_row[r], starts_of_row[r + 1]
        b0, b1 = starts_of_row[r + 1], starts_of_row[r + 2]
        if a1 <= a0 or b1 <= b0:
            continue
        sa, ea_ = s[a0:a1], e[a0:a1]
        sb, eb_ = s[b0:b1], e[b0:b1]
        lo = np.searchsorted(ea_, sb, side="right")        # erster Lauf oben mit Ende > Anfang unten
        hi = np.searchsorted(sa, eb_, side="left")         # Läufe oben mit Anfang < Ende unten
        cnt = np.maximum(0, hi - lo)
        if not cnt.any():
            continue
        jb = np.repeat(np.arange(b0, b1), cnt)
        offs = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        ja = np.repeat(lo, cnt) + offs + a0
        ea.append(ja)
        eb.append(jb)
    lab = np.arange(n)
    if ea:
        A = np.concatenate(ea)
        B = np.concatenate(eb)
        for _ in range(10000):
            m = np.minimum(lab[A], lab[B])
            old = lab.copy()
            np.minimum.at(lab, A, m)
            np.minimum.at(lab, B, m)
            for _j in range(32):                          # Zeiger verkürzen
                nl = lab[lab]
                if np.array_equal(nl, lab):
                    break
                lab = nl
            if np.array_equal(lab, old):
                break
    edge = (rows == 0) | (rows == h - 1) | (s == 0) | (e == w)
    keep_labels = np.unique(lab[edge])
    sel = np.isin(lab, keep_labels)
    out = np.zeros((h, w + 1), dtype=np.int32)
    np.add.at(out, (rows[sel], s[sel]), 1)
    np.add.at(out, (rows[sel], e[sel]), -1)
    return np.cumsum(out, axis=1)[:, :w] > 0


def flood_mask(arr, tol=12.0, soft=1.0, outside=None):
    """Transparenzmaske für einfarbigen Hintergrund: Hintergrundfarbe = Median der Randpixel, Fläche aller vom Rand aus
    zusammenhängenden Pixel innerhalb der Toleranz (% je Kanal) wird transparent. soft: Kante weich (Pixel).
    outside (bool (h, w), seit 1.9.7): Pixel außerhalb des gewählten Bereichs – gelten als Hintergrund, die
    Hintergrundfarbe kommt dann aus ihnen (Lasso-/Rechteckrand statt Bildrand).
    Rückgabe: (uint8-Maske (h, w), Anteil transparent)."""
    np = _np()
    a = arr if arr.dtype == np.uint8 else (arr >> 8).astype(np.uint8)
    h, w, n = a.shape
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]], axis=0).astype(np.int16)
    if outside is not None and outside.any():
        ring = outside & ~_erode(outside, 2)
        border = a[ring if ring.any() else outside].astype(np.int16)
    ref = np.median(border, axis=0)
    lim = float(tol) * 2.55
    dist = np.max(np.abs(a.astype(np.int16) - ref.astype(np.int16)), axis=2)
    cand = dist <= lim
    if outside is not None:
        cand = cand | outside
    bg = border_components(cand)
    alpha = np.where(bg, 0.0, 1.0).astype(np.float32)
    if soft and soft > 0:
        alpha = np.clip(upscale._blur(alpha, float(soft)), 0.0, 1.0)
    return np.clip(np.rint(alpha * 255.0), 0, 255).astype(np.uint8), float(np.mean(bg))


def _erode(m, r):
    """Boolesche Maske um r Pixel schrumpfen (Quadrat)."""
    np = _np()
    out = m.copy()
    for _ in range(int(r)):
        e = out.copy()
        e[1:] &= out[:-1]
        e[:-1] &= out[1:]
        e[:, 1:] &= out[:, :-1]
        e[:, :-1] &= out[:, 1:]
        out = e
    return out


# ---------------------------------------------------------------------------
# Freistellen mit Bereich und Pinsel (114, seit 1.9.7). Koordinaten normiert (0–1, links oben = 0/0), damit Vorschau
# und volle Auflösung dieselben Werte nutzen. Bereich: None | ("rect", (u0, v0, u1, v1)) | ("lasso", ((u, v), …)).
# Pinselstrich: ("keep" | "remove", Durchmesser als Anteil der längeren Bildseite, Härte 0–1, ((u, v), …)).
# ---------------------------------------------------------------------------
KEEP, REMOVE = "keep", "remove"
# Klickpunkte (121, seit 1.9.10): Objekt unter dem Punkt mit SAM erkennen – („sam+“ | „sam-“, 0, 0, ((u, v),))
SAM_ADD, SAM_SUB = "sam+", "sam-"
SAM_MODES = (SAM_ADD, SAM_SUB)
SAM_MODEL = "sam"
SAM_MB = 360                 # Größe des SAM-Modells beim ersten Laden (Encoder + Decoder)
# Modell je Bereich (122, seit 1.9.10): im Lasso rechnet ein anderes rembg-Modell – („model“, Modell, 0, ((u, v), …))
MODEL = "model"
EXTRA_MODES = SAM_MODES + (MODEL,)


def region_ok(region):
    if not region:
        return False
    kind, data = region
    if kind == "rect":
        u0, v0, u1, v1 = data
        return abs(u1 - u0) > 0.005 and abs(v1 - v0) > 0.005
    return kind == "lasso" and len(data) >= 3


def region_poly(region):
    """Eckpunkte (normiert) des Bereichs."""
    kind, data = region
    if kind == "rect":
        u0, v0, u1, v1 = data
        u0, u1 = sorted((u0, u1))
        v0, v1 = sorted((v0, v1))
        return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return [tuple(q) for q in data]


def region_bbox(region, w, h, pad=0.02):
    """Pixel-Hüllrechteck (x0, y0, x1, y1) des Bereichs, um pad (Anteil der längeren Seite) erweitert, im Bild."""
    pts = region_poly(region)
    p = int(round(pad * max(w, h))) + 1
    xs = [u * w for u, _v in pts]
    ys = [v * h for _u, v in pts]
    x0, x1 = max(0, int(min(xs)) - p), min(w, int(math.ceil(max(xs))) + p)
    y0, y1 = max(0, int(min(ys)) - p), min(h, int(math.ceil(max(ys))) + p)
    return x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)


def region_mask(region, w, h, x0=0, y0=0, cw=None, ch=None):
    """Bool-Maske (ch, cw) „im Bereich“ für den Ausschnitt ab (x0, y0) eines Bilds w × h."""
    np = _np()
    Image = upscale._pil()
    from PIL import ImageDraw
    cw, ch = cw or w, ch or h
    im = Image.new("L", (cw, ch), 0)
    pts = [(u * w - x0, v * h - y0) for u, v in region_poly(region)]
    ImageDraw.Draw(im).polygon(pts, fill=255, outline=255)
    return np.asarray(im) > 127


def stroke_layer(stroke, w, h):
    """Deckung (float 0–1, (h, w)) eines Pinselstrichs."""
    np = _np()
    Image = upscale._pil()
    from PIL import ImageDraw
    _mode, size, hard, pts = stroke
    d = max(1.0, float(size) * max(w, h))
    r = d / 2.0
    im = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(im)
    pp = [(u * w, v * h) for u, v in pts]
    if len(pp) > 1:
        dr.line(pp, fill=255, width=max(1, int(round(d))))
    for x, y in pp:
        dr.ellipse((x - r, y - r, x + r, y + r), fill=255)
    a = np.asarray(im, dtype=np.float32) / 255.0
    sig = r * (1.0 - min(max(float(hard), 0.0), 1.0)) * 0.5
    if sig >= 0.6:
        a = np.clip(upscale._blur(a, sig), 0.0, 1.0)
    return a


def np_full(shape, v):
    np = _np()
    return np.full(shape, v, np.uint8)


def apply_strokes(mask, strokes):
    """Pinselstriche der Reihe nach auf eine uint8-Maske (h, w): „behalten“ deckt auf, „entfernen“ macht transparent."""
    np = _np()
    if not strokes:
        return mask
    h, w = mask.shape
    a = mask.astype(np.float32) / 255.0
    strokes = [st for st in strokes if st[0] in (KEEP, REMOVE)]
    if not strokes:
        return mask
    for st in strokes:
        lay = stroke_layer(st, w, h)
        a = a * (1.0 - lay) + lay if st[0] == KEEP else a * (1.0 - lay)
    return np.clip(np.rint(a * 255.0), 0, 255).astype(np.uint8)


def edge_ops(m, shift=0.0, feather=0.0):
    """Kante verschieben (px, + = nach außen, − = nach innen) und weich machen (px) – auf einer uint8-Maske (123)."""
    np = _np()
    if not shift and not feather:
        return m
    a = m.astype(np.float32) / 255.0
    r = int(round(abs(float(shift))))
    if r:
        grow = shift > 0
        for k in range(r):
            b = a.copy()
            f = np.maximum if grow else np.minimum
            b[1:] = f(b[1:], a[:-1])
            b[:-1] = f(b[:-1], a[1:])
            b[:, 1:] = f(b[:, 1:], a[:, :-1])
            b[:, :-1] = f(b[:, :-1], a[:, 1:])
            if k % 2:                                   # abwechselnd Kreuz und Quadrat → annähernd rund
                c = b.copy()
                c[1:, 1:] = f(c[1:, 1:], a[:-1, :-1])
                c[:-1, :-1] = f(c[:-1, :-1], a[1:, 1:])
                c[1:, :-1] = f(c[1:, :-1], a[:-1, 1:])
                c[:-1, 1:] = f(c[:-1, 1:], a[1:, :-1])
                b = c
            a = b
    if feather and feather >= 0.3:
        a = np.clip(upscale._blur(a, float(feather)), 0.0, 1.0)
    return np.clip(np.rint(a * 255.0), 0, 255).astype(np.uint8)


def _spread(f, wgt, need, sig):
    """Farben (f, (h, w, n)) der Pixel mit Gewicht wgt in die Pixel need tragen (normierte Faltung, wachsender Radius).
    Rückgabe: (Schätzung, versorgt (bool))."""
    np = _np()
    est = np.zeros_like(f)
    got = np.zeros(need.shape, bool)
    left = need.copy()
    for _ in range(7):
        wb = upscale._blur(wgt, sig)
        ok = left & (wb > 1e-3)
        if ok.any():
            for c in range(f.shape[2]):
                cb = upscale._blur(f[..., c] * wgt, sig)
                est[..., c] = np.where(ok, cb / np.maximum(wb, 1e-6), est[..., c])
            got |= ok
            left &= ~ok
        if not left.any():
            break
        sig *= 2.0
    return est, got


def defringe(arr, mask, radius=3.0):
    """Farbsaum entfernen (123): in halbtransparenten Randpixeln den Anteil des alten Hintergrunds herausrechnen
    (Pixel = a · Motiv + (1 − a) · Hintergrund, Hintergrund aus den transparenten Pixeln daneben). Die Zeichnung (Haare)
    bleibt; bei sehr geringer Deckung kommt die Farbe aus den deckenden Motivpixeln daneben. Deckende Pixel bleiben
    unverändert. Ändert Bildpixel (alle Kanäle, wie gespeichert). Rückgabe: neues Array gleichen Typs."""
    np = _np()
    a = mask.astype(np.float32) / 255.0
    band = (a > 0.004) & (a < 0.98)
    solid = a >= 0.98
    clear = a < 0.02
    if not band.any() or not solid.any() or not clear.any():
        return arr
    rr = max(1.0, float(radius))
    f = arr.astype(np.float32)
    bg, gb = _spread(f, clear.astype(np.float32), band, rr)
    fg, gf = _spread(f, solid.astype(np.float32), band, rr)
    top = 65535.0 if arr.dtype == np.uint16 else 255.0
    ac = np.maximum(a, 0.05)[..., None]
    un = np.clip((f - (1.0 - a[..., None]) * bg) / ac, 0.0, top)
    w = np.clip((a - 0.05) / 0.25, 0.0, 1.0)[..., None]          # wenig Deckung: Motivfarbe von innen
    est = np.where(gb[..., None], un * w + fg * (1.0 - w), fg)
    cap = (0.45 * top) * (1.0 - a[..., None])                    # Ausreißer (Rauschen, falscher Hintergrund) dämpfen
    est = f + np.clip(est - f, -cap, cap)
    use = band & (gb | gf)
    out = np.where(use[..., None], est, f)
    return np.clip(np.rint(out), 0, top).astype(arr.dtype)


def defringe_radius(opts, n):
    """Breite (px der vollen Auflösung) für „Farbsaum entfernen“: mindestens 2 px, mit der Bildgröße und der weichen
    Kante wachsend."""
    return max(2.0, 0.0015 * float(n), float(opts.get("feather", 0.0) or 0.0) + 2.0)


def model_area_layer(pts, w, h):
    """Deckung (float 0–1) eines Modell-Bereichs (Lasso) mit weicher Kante."""
    np = _np()
    lay = region_mask(("lasso", tuple(pts)), w, h).astype(np.float32)
    sig = max(0.6, 0.003 * max(w, h))
    return np.clip(upscale._blur(lay, sig), 0.0, 1.0)


def apply_extra(m, strokes, extra, w, h):
    """Modell-Bereiche (122) und Klickpunkte (121) der Reihe nach auf die Maske m (uint8 (h, w)). extra(Strich, w, h) →
    Maske des Strichs als float 0–1 (h, w) oder None (nicht verfügbar). Rückgabe: (Maske, Anzahl nicht verfügbarer)."""
    np = _np()
    st = [s_ for s_ in (strokes or ()) if s_[0] in EXTRA_MODES]
    if not st or extra is None:
        return m, len(st)
    a = m.astype(np.float32) / 255.0
    miss = 0
    # Modell-Bereiche zuerst (ersetzen die Grundmaske), dann Klickpunkte in der gemalten Reihenfolge
    for s_ in [x for x in st if x[0] == MODEL] + [x for x in st if x[0] in SAM_MODES]:
        r = extra(s_, w, h)
        if r is None:
            miss += 1
            continue
        if s_[0] == MODEL:
            lay = model_area_layer(s_[3], w, h)
            a = a * (1.0 - lay) + r * lay
        elif s_[0] == SAM_ADD:
            a = np.maximum(a, r)
        else:
            a = np.minimum(a, 1.0 - r)
    return np.clip(np.rint(a * 255.0), 0, 255).astype(np.uint8), miss


def cutout_mask(arr, info, opts, region=None, strokes=None, inverted=None, prof=None, rgb=None, base=None,
                progress=None, cancel=None, extra=None):
    """Freistellmaske mit optionalem Bereich, Modell-Bereichen, Klickpunkten, Kante und Pinsel. arr: Bildpixel (h, w, n);
    rgb: dasselbe als uint8-RGB (optional, sonst umgerechnet); base: schon berechnete Maske ohne Zusätze (Vorschau).
    Außerhalb des Bereichs transparent; rembg bekommt nur das Hüllrechteck des Bereichs. Reihenfolge: Grundmaske →
    Modell-Bereiche → Klickpunkte (extra, siehe apply_extra) → Kante verschieben/weich (opts „shift“/„feather“ in px
    dieser Auflösung) → Pinsel „behalten“/„entfernen“. Rückgabe: (Maske uint8 (h, w), Grundmaske, Hinweis)."""
    np = _np()
    h, w = arr.shape[:2]
    note = ""
    reg = region if region_ok(region) else None
    if base is None:
        if reg:
            x0, y0, x1, y1 = region_bbox(reg, w, h, 0.0 if opts["method"] == AI else 0.02)
            inside = region_mask(reg, w, h, x0, y0, x1 - x0, y1 - y0)
            sub = arr[y0:y1, x0:x1]
        else:
            x0, y0, x1, y1, inside, sub = 0, 0, w, h, None, arr
        if opts["method"] == AI:
            srgb = rgb[y0:y1, x0:x1] if rgb is not None else to_rgb8(sub, info, inverted, prof)
            m = rembg_mask(opts["exe"], np.ascontiguousarray(srgb), opts["model"], progress, cancel)
            share = float(np.mean(m < 128))
        else:
            if progress:
                progress("Hintergrund suchen")
            m, share = flood_mask(sub, opts["tol"], opts["soft"] * opts.get("scale", 1.0),
                                  None if inside is None else ~inside)
        if inside is not None:
            m = np.where(inside, m, 0).astype(np.uint8)
            full = np.zeros((h, w), np.uint8)
            full[y0:y1, x0:x1] = m
            m = full
        elif opts["method"] == FLOOD and share <= 0.0 and not strokes:
            raise ValueError("kein Hintergrund in der Toleranz am Bildrand")
        base = m
    m = base
    if any(st[0] in EXTRA_MODES for st in strokes or ()):
        if progress:
            progress("Modell-Bereiche und Klickpunkte")
        m, miss = apply_extra(m, strokes, extra, w, h)
        if miss:
            note = f"{miss} Klickpunkt(e)/Modell-Bereich(e) noch nicht gerechnet"
    sc = float(opts.get("scale", 1.0))
    m = edge_ops(m, float(opts.get("shift", 0.0)) * sc, float(opts.get("feather", 0.0)) * sc)
    m = apply_strokes(m, strokes)
    return m, base, note


def sam_prompt(label, x, y):
    """Zusatz für rembg (-x) beim Modell „sam“: ein Punkt in Pixeln des Eingabebildes."""
    import json
    return json.dumps({"sam_prompt": [{"type": "point", "data": [int(round(x)), int(round(y))],
                                       "label": int(label)}]})


def sam_mask(exe, rgb, u, v, progress=None, cancel=None):
    """Objekt unter dem Punkt (u, v normiert) mit SAM: uint8-Maske in der Größe von rgb."""
    h, w = rgb.shape[:2]
    return rembg_mask(exe, rgb, SAM_MODEL, progress, cancel,
                      extra=sam_prompt(1, min(w - 1, max(0, u * w)), min(h - 1, max(0, v * h))))


def model_area_mask(exe, rgb, model, pts, progress=None, cancel=None):
    """Maske eines anderen rembg-Modells für das Hüllrechteck des Lassos (pts normiert), in der Größe von rgb
    (außerhalb des Hüllrechtecks 0)."""
    np = _np()
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = region_bbox(("lasso", tuple(pts)), w, h, 0.03)
    m = rembg_mask(exe, np.ascontiguousarray(rgb[y0:y1, x0:x1]), model, progress, cancel)
    out = np.zeros((h, w), np.uint8)
    out[y0:y1, x0:x1] = m
    return out


def sam_model_present():
    """True, wenn rembg das SAM-Modell schon geladen hat: neue Ablage ~/.rembg/models/sam (REMBG_HOME bzw.
    XDG_DATA_HOME/rembg), alte ~/.u2net (U2NET_HOME)."""
    home = os.path.expanduser("~")
    xdg = os.environ.get("XDG_DATA_HOME")
    dirs = []
    if os.environ.get("U2NET_HOME"):
        dirs.append(os.path.join(os.environ["U2NET_HOME"], "models", "sam"))
    dirs.append(os.path.join(os.environ.get("REMBG_HOME") or (os.path.join(xdg, "rembg") if xdg else
                                                               os.path.join(home, ".rembg")), "models", "sam"))
    dirs.append(os.environ.get("U2NET_HOME") or os.path.join(xdg or home, ".u2net"))
    for d in dirs:
        try:
            if any(nm.lower().startswith("sam") and nm.lower().endswith(".onnx") for nm in os.listdir(d)):
                return True
        except OSError:
            pass
    return False


# ---------------------------------------------------------------------------
# Freistellen mit KI (107): rembg
# ---------------------------------------------------------------------------
def _rembg_candidates():
    out = []
    for env in ("LOCALAPPDATA", "USERPROFILE", "ProgramFiles"):
        b = os.environ.get(env)
        if b:
            out += [os.path.join(b, "rembg", ".venv", "Scripts"), os.path.join(b, "rembg", "Scripts"),
                    os.path.join(b, "Programs", "Python", "Scripts")]
    out += [r"C:\Tools\rembg\.venv\Scripts", r"C:\Tools\rembg\Scripts", r"C:\Tools\rembg", r"C:\rembg\.venv\Scripts"]
    out += [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return out


def find_rembg(cfg=""):
    """Pfad zu rembg.exe oder ""."""
    if cfg and os.path.isfile(cfg):
        return cfg
    for d in _rembg_candidates():
        for nm in REMBG_NAMES:
            p = os.path.join(d, nm)
            if os.path.isfile(p):
                return p
    return ""


# ---------------------------------------------------------------------------
# Lage auf der Seite (120): Bildpixel so drehen/spiegeln, wie das Bild auf der Seite erscheint – KI-Modelle erwarten
# aufrechte Fotos. orient = (Achsen getauscht, links-rechts gespiegelt, oben-unten gespiegelt).
# ---------------------------------------------------------------------------
ORIENT_NONE = (False, False, False)


def orient_of(ctm, page_rot=0):
    """Lage aus der Platzierungsmatrix (a, b, c, d, e, f) und der Seitendrehung (Grad im Uhrzeigersinn), in
    90°-Schritten gerundet."""
    try:
        a, b, c, d = (float(t) for t in tuple(ctm)[:4])
    except Exception:
        return ORIENT_NONE
    cols = [(a, -b), (-c, d)]                     # Bildspalte → rechts, Bildzeile → unten, am Schirm (y nach unten)
    for _ in range((int(page_rot) // 90) % 4):
        cols = [(-y, x) for x, y in cols]         # 90° im Uhrzeigersinn

    def snap(v):
        x, y = v
        return (1 if x >= 0 else -1, 0) if abs(x) >= abs(y) else (0, 1 if y >= 0 else -1)
    c0, c1 = snap(cols[0]), snap(cols[1])
    if (c0[0] == 0) == (c1[0] == 0):              # entartet (Scherung o. Ä.)
        return ORIENT_NONE
    swap = c0[0] == 0
    if swap:
        c0, c1 = c1, c0
    return swap, c0[0] < 0, c1[1] < 0


def orient(a, o):
    """Array (h, w[, n]) in Lage o bringen."""
    if not o or o == ORIENT_NONE:
        return a
    swap, fx, fy = o
    if swap:
        a = a.swapaxes(0, 1)
    if fx:
        a = a[:, ::-1]
    if fy:
        a = a[::-1]
    np = _np()
    return np.ascontiguousarray(a)


def orient_uv(u, v, o):
    """Normierten Bildpunkt (u nach rechts, v nach unten) in die Lage o bringen – wie orient für Arrays."""
    if not o or o == ORIENT_NONE:
        return u, v
    swap, fx, fy = o
    if swap:
        u, v = v, u
    if fx:
        u = 1.0 - u
    if fy:
        v = 1.0 - v
    return u, v


def unorient_uv(u, v, o):
    """Umkehrung von orient_uv (347)."""
    if not o or o == ORIENT_NONE:
        return u, v
    swap, fx, fy = o
    if fy:
        v = 1.0 - v
    if fx:
        u = 1.0 - u
    if swap:
        u, v = v, u
    return u, v


def _orient_vec(dx, dy, o, inverse=False):
    if not o or o == ORIENT_NONE:
        return dx, dy
    swap, fx, fy = o
    if not inverse:
        if swap:
            dx, dy = dy, dx
        if fx:
            dx = -dx
        if fy:
            dy = -dy
    else:
        if fy:
            dy = -dy
        if fx:
            dx = -dx
        if swap:
            dx, dy = dy, dx
    return dx, dy


def orient_dims(w, h, o):
    """Breite, Höhe in Lage o."""
    return (h, w) if o and o != ORIENT_NONE and o[0] else (w, h)


def orient_box(box, w, h, o):
    """Pixelrechteck (x0, y0, x1, y1) eines Bildes w × h in Lage o."""
    if not o or o == ORIENT_NONE or box is None:
        return box
    x0, y0, x1, y1 = box
    swap, fx, fy = o
    if swap:
        x0, y0, x1, y1 = y0, x0, y1, x1
        w, h = h, w
    if fx:
        x0, x1 = w - x1, w - x0
    if fy:
        y0, y1 = h - y1, h - y0
    return x0, y0, x1, y1


def orient_vals(vals, o, inverse=False):
    """347: Pinselstriche der Körnung und Retusche-Striche (normierte Bildkoordinaten) in die Lage o umrechnen
    (inverse=True: zurück in die gespeicherte Lage). Größen beziehen sich auf die längere Seite und bleiben."""
    v = norm_vals(vals)
    if not o or o == ORIENT_NONE:
        return v
    pt = unorient_uv if inverse else orient_uv
    g = v[4]
    if g and g[6]:
        g = g[:6] + (tuple((m, sz, hd, tuple(pt(u, w_, o) for u, w_ in pts)) for m, sz, hd, pts in g[6]),) + g[7:]
    rt = []
    for st in v[5]:
        dx, dy = _orient_vec(st[0], st[1], o, inverse)
        rt.append((dx, dy) + tuple(st[2:5]) + (tuple(pt(u, w_, o) for u, w_ in st[5]),) + tuple(st[6:]))
    return norm_vals(v[:4] + (g, tuple(rt)) + v[6:])


def unorient(a, o):
    """Umkehrung von orient."""
    if not o or o == ORIENT_NONE:
        return a
    swap, fx, fy = o
    if fy:
        a = a[::-1]
    if fx:
        a = a[:, ::-1]
    if swap:
        a = a.swapaxes(0, 1)
    np = _np()
    return np.ascontiguousarray(a)


def resize_mask(m, w, h):
    """uint8-Maske auf w × h (bilinear)."""
    np = _np()
    Image = upscale._pil()
    if m.shape[1] == w and m.shape[0] == h:
        return m
    return np.asarray(Image.fromarray(np.ascontiguousarray(m)).resize((w, h), Image.BILINEAR), np.uint8).copy()


def to_rgb8(arr, info, inverted=None, cmyk_profile=None):
    """Bild (wie gespeichert) → uint8-RGB für rembg/Vorschau. CMYK mit Profil über LittleCMS, sonst Näherung."""
    np = _np()
    n = arr.shape[2]
    a = arr if arr.dtype == np.uint8 else (arr >> 8).astype(np.uint8)
    inv = list(inverted or [False] * n)
    if any(inv):
        a = a.copy()
        for i in range(n):
            if inv[i]:
                a[..., i] = 255 - a[..., i]
    if info.family == "cmyk" and n == 4:
        if cmyk_profile:
            try:
                from PIL import ImageCms
                Image = upscale._pil()
                prof = ImageCms.ImageCmsProfile(io.BytesIO(cmyk_profile)) \
                    if isinstance(cmyk_profile, (bytes, bytearray)) else ImageCms.ImageCmsProfile(cmyk_profile)
                t = ImageCms.buildTransform(prof, ImageCms.createProfile("sRGB"), "CMYK", "RGB")
                return np.asarray(ImageCms.applyTransform(Image.fromarray(np.ascontiguousarray(a), "CMYK"), t))
            except Exception:
                pass
        f = a.astype(np.float32) / 255.0
        c, m, y, k = [f[..., i] for i in range(4)]
        rgb = np.stack([(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)], axis=2)
        return np.clip(np.rint(rgb * 255), 0, 255).astype(np.uint8)
    if info.family == "lab" and n == 3:
        f = a.astype(np.float32)
        lab = np.stack([f[..., 0] / 2.55, f[..., 1] - 128.0, f[..., 2] - 128.0], axis=-1)
        return np.clip(np.rint(_lab_to_srgb(lab) * 255), 0, 255).astype(np.uint8)
    if n == 1:
        g = a[..., 0]
        if info_is_separation(info):
            g = 255 - g
        return np.repeat(g[..., None], 3, axis=2)
    if n == 3:
        return np.ascontiguousarray(a)
    g = 255 - a.max(axis=2)                       # DeviceN: grob als Graustufen
    return np.repeat(g[..., None], 3, axis=2)


def rembg_mask(exe, rgb, model, progress=None, cancel=None, extra=None):
    """Maske mit rembg (uint8 (h, w) in der Größe von rgb). progress(Text); cancel() → True bricht ab; extra: JSON für
    die Option -x (Klickpunkte bei SAM, seit 1.9.10)."""
    np = _np()
    Image = upscale._pil()
    h, w = rgb.shape[:2]
    f = max(w, h) / float(REMBG_MAX)
    src_img = Image.fromarray(np.ascontiguousarray(rgb, dtype=np.uint8))
    if f > 1.0:
        src_img = src_img.resize((max(1, int(round(w / f))), max(1, int(round(h / f)))), Image.LANCZOS)
    tmp = tempfile.mkdtemp(prefix="pv_rembg_")
    src = os.path.join(tmp, "in.png")
    dst = os.path.join(tmp, "out.png")
    try:
        src_img.save(src, compress_level=1)
        if extra:                                               # Punkte in Pixeln des (ggf. verkleinerten) Bildes
            if f > 1.0:
                import json
                d = json.loads(extra)
                for q in d.get("sam_prompt", []):
                    q["data"] = [int(round(t / f)) for t in q["data"]]
                extra = json.dumps(d)
        cmd = [exe, "i", "-m", model, "-om"] + (["-x", extra] if extra else []) + [src, dst]
        flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags, env=env,
                                cwd=os.path.dirname(exe) or None)
        lines = []

        def reader(stream):
            for raw in iter(stream.readline, b""):
                t = raw.decode("utf-8", "replace").strip()
                if t:
                    lines.append(t)
        ts = [threading.Thread(target=reader, args=(st,), daemon=True) for st in (proc.stderr, proc.stdout)]
        for t in ts:
            t.start()
        t0 = time.time()
        while proc.poll() is None:
            if cancel and cancel():
                proc.kill()
                raise upscale.Cancelled()
            if progress:
                last = lines[-1] if lines else ""
                if "download" in last.lower() or "%" in last:
                    progress(f"rembg lädt das Modell ({time.time() - t0:.0f} s) – {last[-60:]}")
                else:
                    progress(f"rembg arbeitet ({time.time() - t0:.0f} s)")
            time.sleep(0.1)
        for t in ts:
            t.join(1.0)
        if proc.returncode != 0 or not os.path.isfile(dst):
            msg = "; ".join(lines[-3:]) or f"Rückgabewert {proc.returncode}"
            raise RuntimeError(f"rembg: {msg}")
        with Image.open(dst) as im:
            im.load()
            if im.mode in ("RGBA", "LA"):
                im = im.getchannel("A")
            elif im.mode != "L":
                im = im.convert("L")
            if im.size != (w, h):
                im = im.resize((w, h), Image.BILINEAR)
            return np.asarray(im, dtype=np.uint8).copy()
    finally:
        for p in (src, dst):
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(tmp)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Vorschau
# ---------------------------------------------------------------------------
def small(arr, maxdim=420):
    """Verkleinertes Array (gleicher Typ) für Vorschauen."""
    np = _np()
    h, w = arr.shape[:2]
    f = max(w, h) / float(maxdim)
    if f <= 1.0:
        return arr
    nw, nh = max(1, int(round(w / f))), max(1, int(round(h / f)))
    Image = upscale._pil()
    out = np.empty((nh, nw, arr.shape[2]), dtype=arr.dtype)
    for ch in range(arr.shape[2]):
        im = Image.fromarray(np.ascontiguousarray(arr[..., ch], dtype=np.float32)).resize((nw, nh), Image.BOX)
        out[..., ch] = np.clip(np.rint(np.asarray(im)), 0, 65535 if arr.dtype == np.uint16 else 255).astype(arr.dtype)
    return out


def checker(rgb, alpha):
    """RGB vor Schachbrett (Transparenz sichtbar), alpha uint8/float (h, w)."""
    np = _np()
    h, w = alpha.shape
    a = alpha.astype(np.float32)
    if a.max() > 1.0:
        a = a / 255.0
    yy, xx = np.mgrid[0:h, 0:w]
    bg = np.where(((yy // 8) + (xx // 8)) % 2 == 0, 255.0, 204.0).astype(np.float32)[..., None]
    out = rgb.astype(np.float32) * a[..., None] + bg * (1 - a[..., None])
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Freistellen mit Bereich: Bild auf den Bereich zuschneiden (Punkt 212, seit 1.15.4)
# ---------------------------------------------------------------------------
def mask_box(m, ori, pad=1):
    """Pixelrechteck (x0, y0, x1, y1) der nicht transparenten Pixel der aufgerichteten Maske m im Bild, wie es in der
    Datei steht (Lage ori rückgängig), oder None (leer)."""
    np = _np()
    ys, xs = np.nonzero(np.asarray(m) > 0)
    if not len(xs):
        return None
    h, w = m.shape[:2]
    b = np.zeros((h, w), bool)
    b[max(0, ys.min() - pad):min(h, ys.max() + 1 + pad), max(0, xs.min() - pad):min(w, xs.max() + 1 + pad)] = True
    u = unorient(b, ori)
    ys, xs = np.nonzero(u)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def _wrap_do(pdf, holder, names, mat, seen):
    """In Inhalt holder (Seite bzw. Form) „/Name Do“ für names durch „q mat cm /Name Do Q“ ersetzen; Formen rekursiv."""
    res = holder.get("/Resources")
    xod = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
    if not isinstance(xod, pikepdf.Dictionary):
        return 0
    hit = set()
    for k in list(xod.keys()):
        v = xod[k]
        try:
            if v.objgen in names:
                hit.add(str(k))
            elif str(v.get("/Subtype", "")) == "/Form" and v.objgen not in seen:
                seen.add(v.objgen)
                _wrap_do(pdf, v, names, mat, seen)
        except Exception:
            continue
    if not hit:
        return 0
    if isinstance(holder, pikepdf.Stream):
        instrs = pikepdf.parse_content_stream(holder)
    else:
        instrs = pikepdf.parse_content_stream(pikepdf.Page(holder))
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out, n = [], 0
    for ins in instrs:
        if isinstance(ins, CSI) and str(ins.operator) == "Do" and ins.operands and str(ins.operands[0]) in hit:
            from decimal import Decimal         # volle Genauigkeit (float würde auf 6 Stellen geschrieben)
            out += [CSI([], OP("q")), CSI([Decimal(f"{float(v):.10f}").normalize() for v in mat], OP("cm")), ins,
                    CSI([], OP("Q"))]
            n += 1
        else:
            out.append(ins)
    data = pikepdf.unparse_content_stream(out)
    if isinstance(holder, pikepdf.Stream):
        holder.write(data)
    else:
        holder.Contents = pdf.make_stream(data)
    return n


def crop_placed(pdf, x, box, read_pixels, write_image, info, jpeg_mode, mask=None):
    """Bild-XObject x (in pdf) auf das Pixelrechteck box zuschneiden, ohne dass es sich auf der Seite verschiebt: die
    Bilddaten (und die Maske mask bzw. eine vorhandene SMask) werden beschnitten, jeder Aufruf des Bildes bekommt eine
    Matrix, die das kleinere Bild an die alte Stelle setzt (Seite und Formen; gleiche Bilder unter anderem Namen mit).
    Rückgabe: Anzahl der angepassten Aufrufe (0 = nicht zugeschnitten)."""
    np = _np()
    w, h = int(x.get("/Width")), int(x.get("/Height"))
    x0, y0, x1, y1 = box
    if x1 - x0 < 2 or y1 - y0 < 2 or (x1 - x0) * (y1 - y0) >= 0.995 * w * h:
        return 0
    key = image_key(x)
    names = {x.objgen}
    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Stream) and str(obj.get("/Subtype", "")) == "/Image" and obj.objgen != x.objgen:
            try:
                if image_key(obj) == key:
                    names.add(obj.objgen)
            except Exception:
                pass
    mat = [(x1 - x0) / w, 0, 0, (y1 - y0) / h, x0 / w, 1.0 - y1 / h]
    seen = set()
    n = sum(_wrap_do(pdf, pg.obj, names, mat, seen) for pg in pdf.pages)
    if not n:
        return 0
    arr = read_pixels(x, info)
    if mask is None and "/SMask" in x:
        sm = x.get("/SMask")
        try:
            from . import upscale
            si = upscale.Info(sm)
            a = read_pixels(sm, si)
            a = a[..., 0] if a.ndim == 3 else a
            if a.shape[:2] != (h, w):
                from PIL import Image
                a = np.asarray(Image.fromarray(a).resize((w, h)))
            mask = a
        except Exception:
            mask = None
    write_image(x, np.ascontiguousarray(arr[y0:y1, x0:x1]), info, jpeg_mode)
    if mask is not None:
        set_smask(x, pdf, np.ascontiguousarray(np.asarray(mask)[y0:y1, x0:x1]))
    o = origin_of(x)
    if o is not None:
        set_origin(x, o[0], o[1], o[2], compose_crop(o, w, h, box))
    return n
