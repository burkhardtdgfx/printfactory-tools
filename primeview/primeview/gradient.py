"""Verläufe bearbeiten, erste Stufe (Punkt 297, seit 1.16.10).

  - Verlauf in eine Vollfläche umwandeln (Farbe wählbar, auch Spotfarbe): der Verlauf wird durch eine Fläche in
    derselben Beschneidung ersetzt (Form, Kurven und Deckkraft bleiben).
  - Farben der Verlaufsstufen ändern (CMYK, RGB, Grau, Spotfarben): Positionen bleiben, Farbraum und Funktion werden
    neu geschrieben. Gemischte Stufen (Spotfarbe + Prozessfarbe oder mehrere Spotfarben) ergeben einen DeviceN-Farbraum
    mit den Spotfarben und Cyan/Magenta/Gelb/Schwarz (Alternative CMYK über eine Rechenfunktion).

Bearbeitbar sind axiale und radiale Verläufe (ShadingType 2/3) – als eigener Verlauf (`sh`) oder als Verlaufsmuster
einer Fläche (PatternType 2) – mit Funktionen vom Typ 2 (zwei Farben) bzw. 3 (Stufen aus Typ-2-Funktionen) in
DeviceGray/RGB/CMYK, ICC, Separation oder DeviceN mit einer Farbe. Andere Verläufe meldet `info` als nicht bearbeitbar.

Farbangaben wie `vecedit._color_ops`: ("cmyk", (c, m, y, k)), ("rgb", …), ("gray", (g,)), ("spot", Name, Lab, Tonwert).
Ein geteilter Verlauf wird nie verändert: jede Änderung legt eine Kopie unter neuem Namen an.
"""
import pikepdf

from . import corel, objsel
from . import vecedit as V

CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
PROCESS = ("Cyan", "Magenta", "Yellow", "Black")


class GradError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------------------------------------------------
def _res_dict(page, kind):
    res = page.page.obj.get("/Resources")
    d = res.get(kind) if isinstance(res, pikepdf.Dictionary) else None
    return d if isinstance(d, pikepdf.Dictionary) else None


def shading_of(page, o):
    """(Verlauf-Dictionary, Art "sh"/"pattern", Ressourcenname) eines Objekts oder None."""
    if o.kind == "shade":
        nm = getattr(o, "xname", None)
        d = _res_dict(page, "/Shading")
        if nm and d is not None and nm in d:
            return d[nm], "sh", nm
        return None
    if o.kind in ("fill", "both"):
        fc = getattr(o, "fcol", None)
        if fc and fc[0] == "pattern":
            d = _res_dict(page, "/Pattern")
            pat = d.get(fc[1]) if d is not None else None
            try:
                if pat is not None and int(pat.get("/PatternType", 0)) == 2 and pat.get("/Shading") is not None:
                    return pat.Shading, "pattern", fc[1]
            except Exception:
                return None
    return None


def is_gradient(page_or_po, o):
    if o.kind == "shade":
        return True
    fc = getattr(o, "fcol", None)
    return o.kind in ("fill", "both") and bool(fc) and fc[0] == "pattern"


def _space(cs):
    """Farbraum → ("cmyk"|"rgb"|"gray", None) bzw. ("spot", (Name, Lab oder None)) oder None."""
    if isinstance(cs, pikepdf.Name):
        return {"/DeviceCMYK": ("cmyk", None), "/DeviceRGB": ("rgb", None), "/DeviceGray": ("gray", None)}.get(str(cs))
    if isinstance(cs, pikepdf.Array) and len(cs):
        fam = str(cs[0])
        if fam == "/ICCBased":
            try:
                n = int(cs[1].get("/N"))
            except Exception:
                return None
            return {1: ("gray", None), 3: ("rgb", None), 4: ("cmyk", None)}.get(n)
        if fam == "/DeviceN" and isinstance(cs[1], pikepdf.Array) and len(cs[1]) > 1:
            names = [str(n)[1:] for n in cs[1]]
            labs = {}
            try:
                col = cs[4].get("/Colorants") if len(cs) > 4 and isinstance(cs[4], pikepdf.Dictionary) else None
                for n in names:
                    sp = _space(col[pikepdf.Name("/" + n)]) if col is not None and ("/" + n) in col else None
                    if sp and sp[0] == "spot":
                        labs[n] = sp[1][1]
            except Exception:
                pass
            return ("devn", (names, labs))
        if fam in ("/Separation", "/DeviceN"):
            from . import recolor
            name = recolor.spot_name_of(cs)
            if name is None:
                return None
            lab = None
            try:
                alt, fn = cs[2], cs[3]
                if isinstance(alt, pikepdf.Array) and str(alt[0]) == "/Lab" and isinstance(fn, pikepdf.Dictionary):
                    lab = tuple(float(v) for v in fn.get("/C1"))
            except Exception:
                lab = None
            return ("spot", (name, lab))
    return None


def _spec(space, vals):
    kind, extra = space
    if kind == "devn":                   # 297: DeviceN (Spotfarben + Prozessfarben)
        names, labs = extra
        vals = [float(v) for v in vals]
        proc = [vals[names.index(p)] if p in names else 0.0 for p in PROCESS]
        spots = [(n, v) for n, v in zip(names, vals) if n not in PROCESS and v > 1e-6]
        if len(spots) == 1 and max(proc) < 1e-6:
            return ("spot", spots[0][0], labs.get(spots[0][0]), spots[0][1])
        if not spots:
            return ("cmyk", tuple(proc))
        c = list(proc)                  # gemischt: als CMYK angenähert
        for n, v in spots:
            a = _spot_cmyk(n, labs.get(n))
            c = [min(1.0, c[j] + a[j] * v) for j in range(4)]
        return ("cmyk", tuple(c))
    if kind == "spot":
        return ("spot", extra[0], extra[1], float(vals[0]) if vals else 1.0)
    return (kind, tuple(float(v) for v in vals))


def _f2_ends(fn):
    if not isinstance(fn, pikepdf.Dictionary) or int(fn.get("/FunctionType", -1)) != 2:
        raise GradError("Verlaufsfunktion nicht bearbeitbar")
    c0 = [float(v) for v in fn.get("/C0", [0.0])]
    c1 = [float(v) for v in fn.get("/C1", [1.0])]
    return c0, c1


def read(sh):
    """Stufen eines Verlaufs: dict(type, domain, stops=[(Position, Farbe)]). GradError, wenn nicht bearbeitbar."""
    try:
        st = int(sh.get("/ShadingType", 0))
    except Exception:
        st = 0
    if st not in (2, 3):
        raise GradError("nur lineare und radiale Verläufe lassen sich bearbeiten")
    space = _space(sh.get("/ColorSpace"))
    if space is None:
        raise GradError("Farbraum des Verlaufs nicht bearbeitbar")
    fn = sh.get("/Function")
    if isinstance(fn, pikepdf.Array):
        raise GradError("Verlauf mit einer Funktion je Farbkanal – nicht bearbeitbar")
    dom = [float(v) for v in sh.get("/Domain", [0, 1])]
    stops = []
    ft = int(fn.get("/FunctionType", -1)) if isinstance(fn, (pikepdf.Dictionary, pikepdf.Stream)) else -1
    if ft == 2:
        c0, c1 = _f2_ends(fn)
        stops = [(dom[0], _spec(space, c0)), (dom[1], _spec(space, c1))]
    elif ft == 3:
        fdom = [float(v) for v in fn.get("/Domain", dom)]
        bounds = [float(v) for v in fn.get("/Bounds", [])]
        enc = [float(v) for v in fn.get("/Encode", [])]
        fns = list(fn.get("/Functions", []))
        if len(fns) != len(bounds) + 1 or len(enc) != 2 * len(fns):
            raise GradError("Verlaufsstufen nicht lesbar")
        edges = [fdom[0]] + bounds + [fdom[1]]
        for i, f in enumerate(fns):
            c0, c1 = _f2_ends(f)
            e0, e1 = enc[2 * i], enc[2 * i + 1]
            a = c0 if e0 <= 0.5 else c1
            b = c1 if e1 >= 0.5 else c0
            sa, sb = _spec(space, a), _spec(space, b)
            if not stops or abs(stops[-1][0] - edges[i]) > 1e-9 or stops[-1][1] != sa:
                stops.append((edges[i], sa))
            stops.append((edges[i + 1], sb))
    else:
        raise GradError(f"Verlaufsfunktion Typ {ft} nicht bearbeitbar")
    return {"type": st, "domain": dom, "stops": stops}


# ---------------------------------------------------------------------------------------------------------------------
# Anzeige
# ---------------------------------------------------------------------------------------------------------------------
def spec_rgb(spec):
    from . import colors
    try:
        if spec[0] == "cmyk":
            return tuple(colors.cmyk_to_rgb(*spec[1]))
        if spec[0] == "rgb":
            return tuple(int(round(v * 255)) for v in spec[1])
        if spec[0] == "gray":
            return (int(round(spec[1][0] * 255)),) * 3
        if spec[0] == "spot":
            base = objsel._lab_rgb(spec[2]) if spec[2] else (230, 0, 126)
            t = max(0.0, min(1.0, float(spec[3])))
            return tuple(int(round(255 - (255 - c) * t)) for c in base[:3])
    except Exception:
        pass
    return (128, 128, 128)


def spec_text(spec):
    if spec[0] == "cmyk":
        return "CMYK " + "/".join(f"{v * 100:.0f}" for v in spec[1])
    if spec[0] == "rgb":
        return "RGB " + "/".join(f"{v * 255:.0f}" for v in spec[1])
    if spec[0] == "gray":
        return f"Grau K {(1 - spec[1][0]) * 100:.0f} %"
    if spec[0] == "spot":
        return f"{spec[1]} {spec[3] * 100:.0f} %"
    return "?"


# ---------------------------------------------------------------------------------------------------------------------
# Schreiben
# ---------------------------------------------------------------------------------------------------------------------
def _to_cmyk(spec):
    from . import colors
    if spec[0] == "cmyk":
        return tuple(float(v) for v in spec[1])
    if spec[0] == "gray":
        return (0.0, 0.0, 0.0, 1.0 - float(spec[1][0]))
    if spec[0] == "rgb":
        return tuple(colors.rgb_to_cmyk(*spec[1]))
    raise GradError("keine Prozessfarbe")


def _spot_cmyk(name, lab):
    from . import colors
    if lab:
        r, g, b = objsel._lab_rgb(lab)[:3]
        return tuple(colors.rgb_to_cmyk(r / 255.0, g / 255.0, b / 255.0))
    return (0.0, 0.0, 0.0, 1.0)


def _num(v):
    s = f"{float(v):.5f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _tint_ps(alts, n_proc):
    """PostScript-Rechenfunktion (Typ 4): Eingaben = Tonwerte der Spotfarben, dann n_proc Prozessfarben (CMYK);
    Ausgabe CMYK = Summe der Alternativfarben × Tonwert + Prozessanteil, auf 1 begrenzt."""
    n = len(alts) + n_proc
    weights = [list(a) for a in alts] + [[1.0 if j == c else 0.0 for j in range(4)] for c in range(n_proc)]
    code = []
    for c in range(4):
        code.append("0")
        size = n + c + 1
        for i in range(n):
            w = weights[i][c]
            if abs(w) < 1e-6:
                continue
            code.append(f"{size - 1 - i} index {_num(w)} mul add")
        code.append("dup 1 gt { pop 1 } if")
    code.append(f"{n + 4} 4 roll")
    code += ["pop"] * n
    return "{ " + " ".join(code) + " }"


def _build_space(pdf, specs):
    """Farbraum und Werte für neue Stufen. Rückgabe (Farbraum, [Werte je Stufe])."""
    from . import recolor
    spots = []
    for s in specs:
        if s[0] == "spot" and s[1] not in [x[0] for x in spots]:
            spots.append((s[1], s[2]))
    dev = [s for s in specs if s[0] != "spot"]
    if not spots:
        kinds = {s[0] for s in dev}
        if len(kinds) == 1:
            k = kinds.pop()
            return pikepdf.Name({"cmyk": "/DeviceCMYK", "rgb": "/DeviceRGB", "gray": "/DeviceGray"}[k]), \
                [list(s[1]) for s in specs]
        return pikepdf.Name("/DeviceCMYK"), [list(_to_cmyk(s)) for s in specs]
    blank = all(max(_to_cmyk(s)) < 1e-6 for s in dev)
    if len(spots) == 1 and blank:                       # eine Spotfarbe (und Papierweiß): Separation
        name, lab = spots[0]
        cs = recolor._spot_space(pdf, name, (("Sep", "/" + name), (1.0,)), {}, lab=lab)
        return cs, [[float(s[3]) if s[0] == "spot" else 0.0] for s in specs]
    names = [pikepdf.Name("/" + recolor_safe(n)) for n, _l in spots]
    n_proc = 0 if blank else 4
    names += [pikepdf.Name("/" + p) for p in PROCESS[:n_proc]]
    alts = [_spot_cmyk(n, l) for n, l in spots]
    code = _tint_ps(alts, n_proc).encode("ascii")
    fn = pdf.make_stream(code)
    fn["/FunctionType"] = 4
    fn["/Domain"] = pikepdf.Array([0, 1] * len(names))
    fn["/Range"] = pikepdf.Array([0, 1] * 4)
    attrs = pikepdf.Dictionary(Subtype=pikepdf.Name("/NChannel"))
    colorants = pikepdf.Dictionary()
    for (n, l) in spots:
        colorants["/" + recolor_safe(n)] = recolor._spot_space(pdf, n, (("Sep", "/" + n), (1.0,)), {}, lab=l)
    attrs["/Colorants"] = colorants
    if n_proc:
        attrs["/Process"] = pikepdf.Dictionary(ColorSpace=pikepdf.Name("/DeviceCMYK"),
                                               Components=pikepdf.Array([pikepdf.Name("/" + p) for p in PROCESS]))
    cs = pdf.make_indirect(pikepdf.Array([pikepdf.Name("/DeviceN"), pikepdf.Array(names),
                                          pikepdf.Name("/DeviceCMYK"), fn, attrs]))
    vals = []
    for s in specs:
        v = [0.0] * len(names)
        if s[0] == "spot":
            v[[n for n, _l in spots].index(s[1])] = float(s[3])
        elif n_proc:
            v[len(spots):] = list(_to_cmyk(s))
        vals.append(v)
    return cs, vals


def recolor_safe(name):
    """Spotfarbname als PDF-Name (Leerzeichen sind in pikepdf-Namen erlaubt, sie werden beim Schreiben kodiert)."""
    return str(name)


def build_shading(pdf, sh, stops):
    """Kopie des Verlaufs mit neuen Stufen [(Position, Farbe)] (Positionen aufsteigend im Bereich /Domain)."""
    if len(stops) < 2:
        raise GradError("mindestens zwei Stufen")
    stops = sorted(stops, key=lambda s: s[0])
    cs, vals = _build_space(pdf, [s[1] for s in stops])
    dom = [float(v) for v in sh.get("/Domain", [0, 1])]
    segs = []
    for i in range(len(stops) - 1):
        segs.append(pikepdf.Dictionary(FunctionType=2, Domain=pikepdf.Array([0, 1]), N=1,
                                       C0=pikepdf.Array([float(v) for v in vals[i]]),
                                       C1=pikepdf.Array([float(v) for v in vals[i + 1]])))
    if len(segs) == 1:
        fn = pikepdf.Dictionary(FunctionType=2, Domain=pikepdf.Array(dom), N=1, C0=segs[0].C0, C1=segs[0].C1)
    else:
        bounds = [min(max(float(s[0]), dom[0]), dom[1]) for s in stops[1:-1]]
        fn = pikepdf.Dictionary(FunctionType=3, Domain=pikepdf.Array(dom), Functions=pikepdf.Array(segs),
                                Bounds=pikepdf.Array(bounds), Encode=pikepdf.Array([0, 1] * len(segs)))
    new = pikepdf.Dictionary()
    for k in sh.keys():
        if k in ("/ColorSpace", "/Function", "/Background"):
            continue
        new[k] = sh[k]
    new["/ColorSpace"] = cs
    new["/Function"] = fn
    return pdf.make_indirect(new)


def _free_name(d, prefix):
    n = 0
    while f"/{prefix}{n}" in d:
        n += 1
    return f"/{prefix}{n}"


def _ensure(page, kind):
    res = page.page.obj.get("/Resources")
    if not isinstance(res, pikepdf.Dictionary):
        page.page.obj.Resources = res = pikepdf.Dictionary()
    d = res.get(kind)
    if not isinstance(d, pikepdf.Dictionary):
        res[kind] = d = pikepdf.Dictionary()
    return d


# ---------------------------------------------------------------------------------------------------------------------
# Seite bearbeiten (vecedit-Plan wie set_outline)
# ---------------------------------------------------------------------------------------------------------------------
def _grad_objs(page, idxs):
    objs = []
    for i in sorted({objsel.base_index(i) for i in idxs}):
        o = page.obj(i)
        if not is_gradient(page, o):
            continue
        if o.span is None or o.span[2]:
            continue
        objs.append(o)
    if not objs:
        raise V.Refused("keine Verläufe markiert")
    return objs


def _rewrite(page, objs, body_of):
    scan = V.Scan(page.instrs, [o.span[0] for o in objs])
    removes, inserts, done = set(), {}, []
    for o in objs:
        st = scan.states[o.span[0]]
        body = body_of(o, st)
        if body is None:
            continue
        removes.update(range(o.span[0], o.span[1] + 1))
        inserts.setdefault(o.span[0], []).append((("m", o.idx), V.block(page, o, st, st, body=body)))
        done.append(o)
    if not done:
        return None, 0
    markers = {("m", o.idx): o.idx for o in done}
    out, seq = V.assemble(page, removes, inserts, markers)
    perm, _new = V._perm(page, out, seq)
    page.write(out)
    return {"delete": [], "partial": [], "perm": perm, "hidden": 0, "front": 0}, len(done)


def to_solid(page, idxs, color):
    """Verläufe → Vollfläche in `color`. Rückgabe (Plan, Anzahl)."""
    objs = _grad_objs(page, idxs)

    def body(o, st):
        if o.kind == "shade":
            g = o.geom
            if g is None or g.is_empty:
                return None
            x0, y0, x1, y1 = g.bounds
            x0, y0, x1, y1 = x0 - 1, y0 - 1, x1 + 1, y1 + 1
            inv = objsel._inv(st.ctm)
            if inv is None:
                return None
            pts = [(inv[0] * x + inv[2] * y + inv[4], inv[1] * x + inv[3] * y + inv[5])
                   for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            path = [V._ins(list(pts[0]), "m")] + [V._ins(list(p), "l") for p in pts[1:]] + [CSI([], OP("h"))]
            return V._color_ops(page, color, False) + path + [CSI([], OP("f"))]
        ins = V._obj_instrs(page, o)
        return V._color_ops(page, color, False) + list(ins)
    return _rewrite(page, objs, body)


def set_stops(page, idxs, stops_of):
    """Neue Stufen je Verlauf: stops_of(Objektnummer, alte Stufen) → neue Stufen oder None (unverändert)."""
    objs = _grad_objs(page, idxs)
    pdf = page.one

    def body(o, st):
        info = shading_of(page, o)
        if info is None:
            return None
        sh, how, _nm = info
        try:
            old = read(sh)["stops"]
        except GradError:
            return None
        new = stops_of(o.idx, old)
        if not new:
            return None
        nsh = build_shading(pdf, sh, new)
        if how == "sh":
            d = _ensure(page, "/Shading")
            nm = _free_name(d, "PVsh")
            d[nm] = nsh
            page.res = corel._page_resources(page.page.obj)
            return [CSI([pikepdf.Name(nm)], OP("sh"))]
        pd = _ensure(page, "/Pattern")
        old_pat = pd[getattr(o, "fcol")[1]]
        pat = pikepdf.Dictionary()
        for k in old_pat.keys():
            pat[k] = old_pat[k]
        pat["/Shading"] = nsh
        nm = _free_name(pd, "PVpt")
        pd[nm] = pdf.make_indirect(pat)
        page.res = corel._page_resources(page.page.obj)
        ins = V._obj_instrs(page, o)
        return [CSI([pikepdf.Name("/Pattern")], OP("cs")), CSI([pikepdf.Name(nm)], OP("scn"))] + list(ins)
    return _rewrite(page, objs, body)
