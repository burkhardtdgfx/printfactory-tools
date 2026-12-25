"""Sonderfarben: Erreichbarkeit mit einem Ausgabeprofil – gemeinsame Bewertung.

Diese Datei ist in ProofView (proofview/spot_rating.py) und im PMM-Analyzer (spot_rating.py)
identisch und wird immer überall gleich geändert (wie pf_style.py).

Vorhersage: Lab -> Ausgabeprofil -> Lab, relativ farbmetrisch (B2A1/A2B1) über LittleCMS.
LittleCMS rechnet über Pillow nur mit 8-Bit-Lab; damit das Ergebnis nicht auf ganze a*/b*
gerundet wird, wird der Zielwert trilinear aus den 8 umliegenden 8-Bit-Lab-Punkten
interpoliert (Gleitkomma-Ergebnis); LittleCMS ohne Vorberechnung (NOOPTIMIZE), damit die
Tabellen des Profils exakt ausgewertet werden.

Bewertung (ΔE00 Referenz <-> Vorhersage):
    < DE_INSIDE            „im Farbraum“
    <= DE_REACH            „knapp außerhalb, erreichbar bis ΔE x“
    > DE_REACH             „außerhalb“
"""
import math

from PIL import Image, ImageCms

DE_INSIDE = 1.0
DE_REACH = 3.0

INSIDE, NEAR, OUTSIDE = "inside", "near", "outside"

_cache = {}


def fmt(v, digits=1):
    """Zahl mit deutschem Komma."""
    return f"{v:.{digits}f}".replace(".", ",")


def classify(de):
    """'inside' | 'near' | 'outside' für ΔE00 Referenz <-> Vorhersage."""
    if de is None:
        return None
    if de < DE_INSIDE:
        return INSIDE
    if de <= DE_REACH:
        return NEAR
    return OUTSIDE


def label(de):
    """Einheitlicher Text, z. B. „knapp außerhalb, erreichbar bis ΔE 2,5“."""
    c = classify(de)
    if c == INSIDE:
        return f"im Farbraum (ΔE {fmt(de)})"
    if c == NEAR:
        return f"knapp außerhalb, erreichbar bis ΔE {fmt(de)}"
    if c == OUTSIDE:
        return f"außerhalb des Farbraums (ΔE {fmt(de)})"
    return "nicht prüfbar"


def delta_e2000(lab1, lab2):
    """CIEDE2000."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1 = math.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    Cm = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cm ** 7 / (Cm ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lm = (L1 + L2) / 2
    Cmp = (C1p + C2p) / 2
    if C1p * C2p == 0:
        hm = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hm = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hm = (h1p + h2p + 360) / 2
    else:
        hm = (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hm - 30)) + 0.24 * math.cos(math.radians(2 * hm))
         + 0.32 * math.cos(math.radians(3 * hm + 6)) - 0.20 * math.cos(math.radians(4 * hm - 63)))
    dtheta = 30 * math.exp(-(((hm - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cmp ** 7 / (Cmp ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lm - 50) ** 2 / math.sqrt(20 + (Lm - 50) ** 2)
    Sc = 1 + 0.045 * Cmp
    Sh = 1 + 0.015 * Cmp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2
                     + Rt * (dCp / Sc) * (dHp / Sh))


def _open(profile):
    if isinstance(profile, ImageCms.ImageCmsProfile):
        return profile
    if isinstance(profile, (bytes, bytearray)):
        import io
        return ImageCms.ImageCmsProfile(io.BytesIO(bytes(profile)))
    return ImageCms.ImageCmsProfile(profile)


def _key(profile):
    if isinstance(profile, (bytes, bytearray)):
        import hashlib
        return hashlib.sha1(bytes(profile)).hexdigest()
    if isinstance(profile, str):
        return profile
    return id(profile)


def _transforms(profile):
    key = _key(profile)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    prof = _open(profile)
    lab = ImageCms.createProfile("LAB", 5000)
    cs = prof.profile.xcolor_space.strip()
    rel = ImageCms.Intent.RELATIVE_COLORIMETRIC
    exact = ImageCms.Flags.NOOPTIMIZE          # keine 8-Bit-Vorberechnung: exakte LUT-Auswertung
    if cs == "CMYK":
        to = ImageCms.buildTransform(lab, prof, "LAB", "CMYK", renderingIntent=rel, flags=exact)
        back = ImageCms.buildTransform(prof, lab, "CMYK", "LAB", renderingIntent=rel,
                                       flags=exact)
        hit = ("cmyk", to, back)
    else:
        # Mehrkanal-/RGB-Druckerprofile: Lab -> Profil -> Lab als Proof-Transformation
        t = ImageCms.buildProofTransform(lab, lab, prof, "LAB", "LAB", renderingIntent=rel,
                                         proofRenderingIntent=rel,
                                         flags=ImageCms.Flags.SOFTPROOFING | exact)
        hit = ("proof", t, None)
    _cache[key] = hit
    return hit


def predict(lab, profile):
    """Vorhersage für einen Zielwert: (Lab erreicht, CMYK in % oder None).
    CMYK nur bei CMYK-Profilen; bei Druckerprofilen (Mehrkanal) None."""
    kind, to, back = _transforms(profile)
    L, a, b = (float(v) for v in lab)
    fl = min(max(L, 0.0), 100.0) * 2.55
    fa = min(max(a, -128.0), 127.0) + 128.0
    fb = min(max(b, -128.0), 127.0) + 128.0
    i0, j0, k0 = int(math.floor(fl)), int(math.floor(fa)), int(math.floor(fb))
    i1, j1, k1 = min(i0 + 1, 255), min(j0 + 1, 255), min(k0 + 1, 255)
    ti, tj, tk = fl - i0, fa - j0, fb - k0
    corners, w = [], []
    for di, wi in ((i0, 1 - ti), (i1, ti)):
        for dj, wj in ((j0, 1 - tj), (j1, tj)):
            for dk, wk in ((k0, 1 - tk), (k1, tk)):
                corners.append((di, dj, dk))
                w.append(wi * wj * wk)
    im = Image.new("LAB", (8, 1))
    im.putdata(corners)
    if kind == "cmyk":
        dev = ImageCms.applyTransform(im, to)
        res = ImageCms.applyTransform(dev, back)
        dev_px = list(dev.getdata())
    else:
        res = ImageCms.applyTransform(im, to)
        dev_px = None
    res_px = list(res.getdata())
    Lr = sum(wi * p[0] for wi, p in zip(w, res_px)) / 2.55
    ar = sum(wi * p[1] for wi, p in zip(w, res_px)) - 128.0
    br = sum(wi * p[2] for wi, p in zip(w, res_px)) - 128.0
    cmyk = None
    if dev_px is not None:
        cmyk = tuple(sum(wi * p[c] for wi, p in zip(w, dev_px)) / 2.55 for c in range(4))
    return (Lr, ar, br), cmyk


def rate(lab, profile):
    """(ΔE00, Stufe, Lab erreicht, CMYK oder None) für einen Zielwert."""
    got, cmyk = predict(lab, profile)
    de = delta_e2000(lab, got)
    return de, classify(de), got, cmyk
