"""Spotfarben: Lab-Sollwert aus der PDF lesen und gegen den Farbraum des Ausgabeprofils prüfen."""
import math
import struct

import pikepdf
from PIL import Image, ImageCms

_LAB = None


def _lab_profile():
    global _LAB
    if _LAB is None:
        _LAB = ImageCms.createProfile("LAB")
    return _LAB


def _num(v):
    return [float(x) for x in v]


def _eval_tint(fn):
    """Tint-Transformation bei 100 % auswerten. Gibt Liste der Ausgabewerte oder None."""
    try:
        ft = int(fn.get("/FunctionType"))
    except Exception:
        return None
    if ft == 2:
        if "/C1" in fn:
            return _num(fn.C1)
        return [1.0]
    if ft == 0:
        size = _num(fn.get("/Size", [0]))
        if len(size) != 1:
            return None
        n_in = int(size[0])
        rng = _num(fn.Range)
        n_out = len(rng) // 2
        bps = int(fn.get("/BitsPerSample", 8))
        data = fn.read_bytes()
        enc = _num(fn.get("/Encode", [0, n_in - 1]))
        idx = int(round(enc[1]))   # Index bei Eingang 1.0
        dec = _num(fn.get("/Decode", rng))
        if bps == 8:
            vals = list(data[idx * n_out:(idx + 1) * n_out])
            mx = 255
        elif bps == 16:
            off = idx * n_out * 2
            vals = list(struct.unpack(">" + "H" * n_out, data[off:off + 2 * n_out]))
            mx = 65535
        else:
            return None
        if len(vals) != n_out:
            return None
        return [dec[2 * i] + v / mx * (dec[2 * i + 1] - dec[2 * i]) for i, v in enumerate(vals)]
    if ft == 3:
        fns = fn.get("/Functions")
        if fns:
            return _eval_tint(fns[-1])
    return None


def _spot_from_cs(cs):
    """(name, (L,a,b)) für Separation/DeviceN mit einer Farbe und Lab-Alternativfarbraum."""
    if not isinstance(cs, pikepdf.Array) or len(cs) < 4:
        return None
    fam = str(cs[0])
    if fam == "/Separation":
        name = str(cs[1]).lstrip("/")
    elif fam == "/DeviceN" and isinstance(cs[1], pikepdf.Array) and len(cs[1]) == 1:
        name = str(cs[1][0]).lstrip("/")
    else:
        return None
    if name in ("All", "None", "Cyan", "Magenta", "Yellow", "Black"):
        return None
    alt = cs[2]
    if not (isinstance(alt, pikepdf.Array) and str(alt[0]) == "/Lab"):
        return name, None
    vals = _eval_tint(cs[3])
    if not vals or len(vals) != 3:
        return name, None
    return name, tuple(vals)


def collect_spot_labs(pdf, all_defs=False, prefer="colorants"):
    """{Name: (L,a,b) oder None} für alle Spotfarben im Dokument.

    all_defs=True: {Name: [alle unterschiedlichen Lab-Definitionen]} – eine Datei kann
    dieselbe Spotfarbe mehrfach mit abweichendem Lab-Wert definieren.
    """
    found = {}
    found_col = {}
    defs = {}
    seen = set()

    def take(cs, colorant=False):
        try:
            r = _spot_from_cs(cs)
        except Exception:
            r = None
        if r:
            name, lab = r
            target = found_col if colorant else found
            if target.get(name) is None:
                target[name] = lab
            if lab is not None:
                lst = defs.setdefault(name, [])
                if all(max(abs(x - y) for x, y in zip(lab, o)) > 0.5 for o in lst):
                    lst.append(lab)
            else:
                defs.setdefault(name, [])
        # DeviceN-Attribute: /Colorants enthält eigene Separation-Definitionen
        try:
            if isinstance(cs, pikepdf.Array) and str(cs[0]) == "/DeviceN" and len(cs) > 4:
                for v in cs[4].get("/Colorants", {}).values():
                    take(v, colorant=True)
        except Exception:
            pass

    def walk(res, depth=0):
        if res is None or depth > 10:
            return
        try:
            key = res.objgen if res.is_indirect else None
        except Exception:
            key = None
        if key and key in seen:
            return
        if key:
            seen.add(key)
        for v in res.get("/ColorSpace", {}).values():
            take(v)
        for sh in res.get("/Shading", {}).values():
            take(sh.get("/ColorSpace"))
        for x in res.get("/XObject", {}).values():
            st = str(x.get("/Subtype"))
            if st == "/Form":
                walk(x.get("/Resources"), depth + 1)
            elif st == "/Image" and "/ColorSpace" in x:
                take(x.ColorSpace)
        for p in res.get("/Pattern", {}).values():
            walk(p.get("/Resources"), depth + 1)
            if "/Shading" in p:
                take(p.Shading.get("/ColorSpace"))

    for page in pdf.pages:
        res = page.obj.get("/Resources")
        if res is None:
            o = page.obj.get("/Parent")
            while o is not None and res is None:
                res = o.get("/Resources")
                o = o.get("/Parent")
        walk(res)
    if all_defs:
        return defs
    if prefer == "colorants":
        merged = dict(found)
        for k, v in found_col.items():
            if v is not None or k not in merged:
                merged[k] = v
        return merged
    merged = dict(found_col)
    for k, v in found.items():
        if v is not None or k not in merged:
            merged[k] = v
    return merged


def delta_e2000(lab1, lab2):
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
        dhp = 0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp) / 2)
    Lpm = (L1 + L2) / 2
    Cpm = (C1p + C2p) / 2
    if C1p * C2p == 0:
        hpm = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hpm = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hpm = (h1p + h2p + 360) / 2
    else:
        hpm = (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hpm - 30)) + 0.24 * math.cos(math.radians(2 * hpm))
         + 0.32 * math.cos(math.radians(3 * hpm + 6)) - 0.20 * math.cos(math.radians(4 * hpm - 63)))
    dtheta = 30 * math.exp(-((hpm - 275) / 25) ** 2)
    Rc = 2 * math.sqrt(Cpm ** 7 / (Cpm ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lpm - 50) ** 2 / math.sqrt(20 + (Lpm - 50) ** 2)
    Sc = 1 + 0.045 * Cpm
    Sh = 1 + 0.015 * Cpm * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2
                     + Rt * (dCp / Sc) * (dHp / Sh))


_tcache = {}


def reproduce(lab, out_profile):
    """Lab -> Ausgabeprofil -> Lab (rel. farbmetrisch, Gleitkomma über spot_rating).
    Gibt (cmyk_prozent oder None, lab_erreicht)."""
    from .spot_rating import predict
    got, cmyk = predict(lab, out_profile)
    return (list(cmyk) if cmyk else None), got


def tint_lut(fn, n_out, steps=256):
    """Tint-Transformation für Tonwerte 0..1 in steps Stufen auswerten -> Liste von Tupeln
    (Typ 2 exponentiell, Typ 0 eindimensional gesampelt, Typ 3 zusammengesetzt). None, wenn
    die Funktion nicht auswertbar ist (z. B. Typ 4 PostScript)."""
    ts = [i / (steps - 1) for i in range(steps)]
    try:
        ft = int(fn.get("/FunctionType"))
    except Exception:
        return None
    if ft == 2:
        c0 = _num(fn.get("/C0", [0.0]))
        c1 = _num(fn.get("/C1", [1.0]))
        nexp = float(fn.get("/N", 1))
        if len(c0) != n_out or len(c1) != n_out:
            return None
        return [tuple(a + (t ** nexp) * (b - a) for a, b in zip(c0, c1)) for t in ts]
    if ft == 0:
        size = _num(fn.get("/Size", [0]))
        if len(size) != 1:
            return None
        n_in = int(size[0])
        rng = _num(fn.Range)
        if len(rng) // 2 != n_out:
            return None
        bps = int(fn.get("/BitsPerSample", 8))
        data = fn.read_bytes()
        enc = _num(fn.get("/Encode", [0, n_in - 1]))
        dec = _num(fn.get("/Decode", rng))
        if bps == 8:
            raw, mx = list(data[:n_in * n_out]), 255.0
        elif bps == 16:
            raw = list(struct.unpack(">" + "H" * (n_in * n_out), data[:2 * n_in * n_out]))
            mx = 65535.0
        else:
            return None
        if len(raw) < n_in * n_out:
            return None
        out = []
        for t in ts:
            e = enc[0] + t * (enc[1] - enc[0])
            e = min(max(e, 0.0), n_in - 1.0)
            i0 = int(e)
            i1 = min(i0 + 1, n_in - 1)
            f = e - i0
            row = []
            for k in range(n_out):
                v = raw[i0 * n_out + k] * (1 - f) + raw[i1 * n_out + k] * f
                row.append(dec[2 * k] + v / mx * (dec[2 * k + 1] - dec[2 * k]))
            out.append(tuple(row))
        return out
    if ft == 3:
        fns = fn.get("/Functions")
        bounds = _num(fn.get("/Bounds", []))
        if fns is not None and len(fns) == 1:
            return tint_lut(fns[0], n_out, steps)
        return None
    return None


def spot_alternates(pdf):
    """{Name: (Familie, LUT)} für Separationen mit einfachem Alternativfarbraum:
    Familie 'CMYK', 'RGB', 'Gray' oder 'Lab', LUT = 256 Alternativwerte für Tonwert 0..100 %."""
    out = {}
    seen = set()

    def take(cs):
        if not isinstance(cs, pikepdf.Array) or len(cs) < 4 or str(cs[0]) != "/Separation":
            return
        name = str(cs[1]).lstrip("/")
        if name in out or name in ("All", "None"):
            return
        alt = cs[2]
        fam = None
        if isinstance(alt, pikepdf.Name):
            fam = {"/DeviceCMYK": "CMYK", "/DeviceRGB": "RGB", "/DeviceGray": "Gray"}.get(str(alt))
        elif isinstance(alt, pikepdf.Array) and len(alt):
            if str(alt[0]) == "/Lab":
                fam = "Lab"
            elif str(alt[0]) == "/ICCBased":
                try:
                    fam = {4: "CMYK", 3: "RGB", 1: "Gray"}.get(int(alt[1].get("/N", 0)))
                except Exception:
                    fam = None
        if fam is None:
            return
        n = {"CMYK": 4, "RGB": 3, "Gray": 1, "Lab": 3}[fam]
        try:
            lut = tint_lut(cs[3], n)
        except Exception:
            lut = None
        if lut is not None:
            out[name] = (fam, lut)

    def walk(res, depth=0):
        if res is None or depth > 10:
            return
        try:
            key = res.objgen if res.is_indirect else None
        except Exception:
            key = None
        if key and key in seen:
            return
        if key:
            seen.add(key)
        for v in res.get("/ColorSpace", {}).values():
            take(v)
            try:
                if isinstance(v, pikepdf.Array) and str(v[0]) == "/DeviceN" and len(v) > 4:
                    for c in v[4].get("/Colorants", {}).values():
                        take(c)
            except Exception:
                pass
        for x in res.get("/XObject", {}).values():
            if str(x.get("/Subtype")) == "/Form":
                walk(x.get("/Resources"), depth + 1)

    for page in pdf.pages:
        try:
            walk(page.obj.get("/Resources"))
        except Exception:
            pass
    return out


_PROCESS = {"Cyan", "Magenta", "Yellow", "Black", "None", "All"}


def devicen_mixes(pdf):
    """Namen von Spotfarben, die in DeviceN-Farbräumen mit mehreren Farbmitteln vorkommen
    (dort rechnet die Anzeige weiter mit der Ersatzfunktion der Datei)."""
    out = set()
    seen = set()

    def walk(res, depth=0):
        if res is None or depth > 10:
            return
        try:
            key = res.objgen if res.is_indirect else None
        except Exception:
            key = None
        if key and key in seen:
            return
        if key:
            seen.add(key)
        try:
            for v in res.get("/ColorSpace", {}).values():
                if isinstance(v, pikepdf.Array) and len(v) >= 4 and str(v[0]) == "/DeviceN":
                    names = [str(n).lstrip("/") for n in v[1]]
                    if len(names) > 1:
                        out.update(n for n in names if n not in _PROCESS)
            for x in res.get("/XObject", {}).values():
                if str(x.get("/Subtype")) == "/Form":
                    walk(x.get("/Resources"), depth + 1)
        except Exception:
            pass

    for page in pdf.pages:
        try:
            walk(page.obj.get("/Resources"))
        except Exception:
            pass
    return out
