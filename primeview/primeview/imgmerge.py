"""Bilder zusammenfassen (Punkt 272, seit PrimeView 1.16.2).

Zwei oder mehr platzierte Bilder einer Seite werden zu einem Bild über den gemeinsamen Rahmen zusammengesetzt:
gleiche Auflösung, ohne Drehung und auf dem Pixelraster → Pixel nur kopiert (verlustfrei), sonst auf die höchste
Auflösung umgerechnet. Überlappung: das obere Bild gewinnt (mit seiner Transparenz), Lücken bleiben transparent.
Sichtbar ist dabei nur, was auch auf der Seite sichtbar ist (Beschnitt/Clip, Freistellung). Gleicher Farbraum nötig.
"""
import math

import pikepdf

from . import objsel, upscale, imgedit


class MergeError(ValueError):
    pass


def _quad_area(ctm):
    a, b, c, d = ctm[:4]
    return abs(a * d - b * c)


def collect(path, page, po, idxs):
    """Bilder der Auswahl lesen. Rückgabe: Liste von dict (o, x, info, arr, alpha) in Stapelfolge (unten → oben)."""
    np = imgedit._np()
    _src, prep, _n = objsel.prepared_page(path, page)
    res = prep.pages[0].obj.get("/Resources")
    xod = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
    out = []
    for i in sorted({objsel.base_index(i) for i in idxs}):
        o = po.objs[i]
        if o.kind != "image":
            raise MergeError("Nur Bilder markieren – die Auswahl enthält andere Objekte")
        x = xod.get(o.xname) if (o.xname and isinstance(xod, pikepdf.Dictionary)) else None
        if x is None or o.ctm is None:
            raise MergeError("Ein Bild liegt in einer Gruppe/Form bzw. ist ein Inline-Bild – nicht zusammenfassbar")
        info = upscale.Info(x)
        if not info.ok:
            raise MergeError(f"Bild nicht lesbar: {info.reason}")
        arr = upscale.read_pixels(x, info)
        if arr.ndim == 2:
            arr = arr[..., None]
        inv = imgedit._decode_inverted(x, info.n)
        if any(inv):                          # auf „logische“ Werte bringen (Adobe-CMYK-JPEG u. ä.)
            mx = 65535 if arr.dtype == np.uint16 else 255
            arr = arr.copy()
            for c, f in enumerate(inv):
                if f:
                    arr[..., c] = mx - arr[..., c]
        a = imgedit.alpha_of(x)
        out.append({"o": o, "x": x, "info": info, "arr": arr, "alpha": a, "inv": inv})
    if len(out) < 2:
        raise MergeError("Mindestens zwei Bilder markieren")
    fam = {(e["info"].family, e["info"].n) for e in out}
    if len(fam) > 1:
        names = ", ".join(sorted({f"{f.upper()}" for f, _n in fam}))
        raise MergeError(f"Die Bilder haben verschiedene Farbräume ({names}) – zusammenfassen nur bei gleichem Farbraum")
    if out[0]["info"].family not in ("gray", "rgb", "cmyk"):
        raise MergeError("Farbraum nicht unterstützt (nur Grau, RGB, CMYK)")
    return out


def plan(items):
    """Ausgaberaster: (X0, Y0, X1, Y1, ppt, W, H, exakt)."""
    xs0, ys0, xs1, ys1, ppts = [], [], [], [], []
    exact = True
    for e in items:
        o, info = e["o"], e["info"]
        g = o.geom
        if g is None or g.is_empty:
            raise MergeError("Ein Bild ist nicht sichtbar")
        b = g.bounds
        xs0.append(b[0])
        ys0.append(b[1])
        xs1.append(b[2])
        ys1.append(b[3])
        a, bb, c, d = o.ctm[:4]
        sx = info.w / max(math.hypot(a, bb), 1e-9)
        sy = info.h / max(math.hypot(c, d), 1e-9)
        ppts += [sx, sy]
        if abs(bb) > 1e-6 or abs(c) > 1e-6 or a <= 0 or d <= 0:
            exact = False
    ppt = max(ppts)
    if any(abs(p - ppt) > 1e-6 * ppt for p in ppts):
        exact = False
    X0, Y0, X1, Y1 = min(xs0), min(ys0), max(xs1), max(ys1)
    if exact:
        # Raster am unteren Bild ausrichten; alle Bildecken müssen darauf liegen
        e0 = items[0]["o"].ctm
        gx, gy = e0[4], e0[5]
        for e in items:
            c = e["o"].ctm
            for v in ((c[4] - gx) * ppt, (c[5] - gy) * ppt):
                if abs(v - round(v)) > 0.02:
                    exact = False
        if exact:
            X0 = gx + math.floor((X0 - gx) * ppt + 0.02) / ppt
            Y0 = gy + math.floor((Y0 - gy) * ppt + 0.02) / ppt
            X1 = gx + math.ceil((X1 - gx) * ppt - 0.02) / ppt
            Y1 = gy + math.ceil((Y1 - gy) * ppt - 0.02) / ppt
    W = max(1, int(round((X1 - X0) * ppt)))
    H = max(1, int(round((Y1 - Y0) * ppt)))
    if W * H > upscale.MAX_PIXELS:
        raise MergeError(f"Ergebnis zu groß ({W} × {H} Pixel)")
    return X0, Y0, X1, Y1, ppt, W, H, exact


def _geom_mask(g, X0, Y1, ppt, W, H):
    """Sichtbare Fläche g (Seitenkoordinaten) als Maske (H, W) uint8 im Ausgaberaster."""
    from PIL import Image, ImageDraw
    np = imgedit._np()
    m = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(m)

    def pix(c):
        return [((x - X0) * ppt, (Y1 - y) * ppt) for x, y in c]
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        dr.polygon(pix(p.exterior.coords), fill=255)
        for r in p.interiors:
            dr.polygon(pix(r.coords), fill=0)
    return np.asarray(m, dtype=np.uint8)


def compose(items, grid):
    """Bilder ins Ausgaberaster setzen (unten → oben, „über“-Mischung). Rückgabe (arr (H, W, n) wie das obere Bild
    gespeichert – Decode des oberen Bildes, alpha uint8 (H, W) oder None, wenn überall deckend)."""
    from PIL import Image
    np = imgedit._np()
    X0, Y0, X1, Y1, ppt, W, H, exact = grid
    n = items[0]["arr"].shape[2]
    deep = any(e["arr"].dtype == np.uint16 for e in items)
    mx = 65535.0 if deep else 255.0
    C = np.zeros((H, W, n), np.float32)
    A = np.zeros((H, W), np.float32)
    for e in items:
        o, arr, info = e["o"], e["arr"], e["info"]
        src = arr.astype(np.float32) * (257.0 if deep and arr.dtype == np.uint8 else 1.0)
        al = e["alpha"]
        h, w = arr.shape[:2]
        vis = _geom_mask(o.geom, X0, Y1, ppt, W, H).astype(np.float32) / 255.0
        if exact:
            ox = int(round((o.ctm[4] - X0) * ppt))
            oy = int(round((Y1 - (o.ctm[5] + o.ctm[3])) * ppt))
            S = np.zeros((H, W, n), np.float32)
            cov = np.zeros((H, W), np.float32)
            x0, y0 = max(0, ox), max(0, oy)
            x1, y1 = min(W, ox + w), min(H, oy + h)
            if x1 <= x0 or y1 <= y0:
                continue
            S[y0:y1, x0:x1] = src[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
            cov[y0:y1, x0:x1] = 1.0 if al is None else al[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        else:
            inv = objsel._inv(o.ctm)
            if inv is None:
                continue
            Ai, Bi, Ci, Di, Ei, Fi = inv
            # Ausgabe (jo, io) → Seite (X0 + jo/ppt, Y1 − io/ppt) → Einheitsquadrat → Bildpixel (u, v)
            coef = (w * Ai / ppt, -w * Ci / ppt, w * (Ai * X0 + Ci * Y1 + Ei),
                    -h * Bi / ppt, h * Di / ppt, h - h * (Bi * X0 + Di * Y1 + Fi))
            S = np.zeros((H, W, n), np.float32)
            for ch in range(n):
                im = Image.fromarray(np.ascontiguousarray(src[..., ch]), "F")
                S[..., ch] = np.asarray(im.transform((W, H), Image.AFFINE, coef, resample=Image.BILINEAR),
                                        dtype=np.float32)
            base = np.ones((h, w), np.float32) if al is None else al.astype(np.float32)
            im = Image.fromarray(base, "F")
            cov = np.asarray(im.transform((W, H), Image.AFFINE, coef, resample=Image.BILINEAR, fill=0),
                             dtype=np.float32)
            # außerhalb des Bildes 0 (transform füllt mit 0)
        a = np.clip(cov * vis, 0.0, 1.0)
        An = a + A * (1.0 - a)
        with np.errstate(invalid="ignore", divide="ignore"):
            C = np.where(An[..., None] > 1e-6,
                         (S * a[..., None] + C * (A * (1.0 - a))[..., None]) / np.maximum(An, 1e-6)[..., None], C)
        A = An
    top = items[-1]
    dt = np.uint16 if deep else np.uint8
    out = np.clip(C + 0.5, 0, mx).astype(dt)
    for c, f in enumerate(top["inv"]):         # zurück in die Speicherform des oberen Bildes
        if f:
            out[..., c] = int(mx) - out[..., c]
    alpha = None
    if float(A.min()) < 0.999:
        alpha = np.clip(A * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return out, alpha


def check_top(items, grid):
    """Ist das obere Bild (Träger des Ergebnisses) durch einen Clip beschnitten, der kleiner als das neue Bild ist?
    Dann wird der Clip beim Schreiben entfernt (`unclip_do`) – die sichtbaren Flächen stecken schon in der Maske."""
    from shapely.geometry import box, Polygon
    X0, Y0, X1, Y1 = grid[:4]
    o = items[-1]["o"]
    c = o.ctm
    q = Polygon([(c[4], c[5]), (c[4] + c[0], c[5] + c[1]), (c[4] + c[0] + c[2], c[5] + c[1] + c[3]),
                 (c[4] + c[2], c[5] + c[3])])
    return o.geom.area < 0.995 * q.area and box(X0, Y0, X1, Y1).area > o.geom.area * 1.005


_PAINT_OPS = {"f", "F", "f*", "S", "s", "B", "B*", "b", "b*", "sh", "Do", "BI", "Tj", "TJ", "'", '"'}
_PATH_OPS = {"m", "l", "c", "v", "y", "h", "re"}


def unclip_do(pdf, xname):
    """Clip-Pfade vor dem Aufruf „/xname Do“ entfernen, soweit sie in einer q…Q-Gruppe liegen, die nur dieses Bild malt
    (typisch: Bildrahmen aus InDesign/Illustrator). Rückgabe: Anzahl entfernter Clips (0 = nichts zu tun/nicht möglich)."""
    page = pdf.pages[0]
    instrs = list(pikepdf.parse_content_stream(page))
    CSI = pikepdf.ContentStreamInstruction
    hits = [i for i, ins in enumerate(instrs) if isinstance(ins, CSI) and str(ins.operator) == "Do"
            and ins.operands and str(ins.operands[0]) == str(xname)]
    if len(hits) != 1:
        return 0
    a = hits[0]
    stack = []
    for p in range(a):
        ins = instrs[p]
        if not isinstance(ins, CSI):
            continue
        op = str(ins.operator)
        if op == "q":
            stack.append(p)
        elif op == "Q" and stack:
            stack.pop()

    def close(q0):
        d = 0
        for p in range(q0, len(instrs)):
            ins = instrs[p]
            if not isinstance(ins, CSI):
                continue
            op = str(ins.operator)
            if op == "q":
                d += 1
            elif op == "Q":
                d -= 1
                if d == 0:
                    return p
        return None
    grp = None
    for q0 in stack:                                   # von außen nach innen: äußerste Gruppe nur mit diesem Bild
        q1 = close(q0)
        if q1 is None or q1 < a:
            continue
        if any(isinstance(instrs[p], CSI) and str(instrs[p].operator) in _PAINT_OPS and p != a
               for p in range(q0, q1 + 1)):
            continue
        grp = q0
        break
    if grp is None:
        return 0
    drop, n = set(), 0
    p = grp
    while p < a:
        ins = instrs[p]
        if isinstance(ins, CSI) and str(ins.operator) in ("W", "W*"):
            j = p + 1
            if j < len(instrs) and isinstance(instrs[j], CSI) and str(instrs[j].operator) == "n":
                k = p - 1                                  # Pfadaufbau davor mit entfernen
                while k >= grp and isinstance(instrs[k], CSI) and str(instrs[k].operator) in _PATH_OPS:
                    k -= 1
                drop |= set(range(k + 1, j + 1))
                n += 1
                p = j + 1
                continue
        p += 1
    if not n:
        return 0
    out = [ins for i, ins in enumerate(instrs) if i not in drop]
    page.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))
    return n


def write_into(x, pdf, arr, alpha, grid, ctm_top, unclip=None):
    """Ergebnis in das Bild-XObject x des oberen Bildes schreiben und jeden Aufruf auf den neuen Rahmen setzen.
    unclip: Ressourcenname des oberen Bildes – dessen eigener Clip wird entfernt (oberes Bild war beschnitten)."""
    from . import corel
    if unclip and not unclip_do(pdf, unclip):
        raise MergeError("Das obere Bild ist durch einen Clip-Pfad beschnitten, der auch andere Objekte betrifft – "
                         "das zusammengefasste Bild würde mit beschnitten.")
    X0, Y0, X1, Y1 = grid[:4]
    key = imgedit.image_key(x)                 # vor dem Schreiben: gleiche Bilder unter anderem Namen finden
    names = {x.objgen}
    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Stream) and str(obj.get("/Subtype", "")) == "/Image" and obj.objgen != x.objgen:
            try:
                if imgedit.image_key(obj) == key:
                    names.add(obj.objgen)
            except Exception:
                pass
    info = upscale.Info(x)
    upscale.write_image(x, arr, info, upscale.JPEG_LOSSLESS)
    if alpha is not None:
        imgedit.set_smask(x, pdf, alpha)
    else:
        imgedit.remove_smask(x)
    if imgedit.ORIGIN_KEY in x:                # Hochrechnen-Original passt nicht mehr
        del x[imgedit.ORIGIN_KEY]
    inv = objsel._inv(ctm_top)
    mat = corel._mul([X1 - X0, 0.0, 0.0, Y1 - Y0, X0, Y0], inv)
    seen = set()
    n = sum(imgedit._wrap_do(pdf, pg.obj, names, mat, seen) for pg in pdf.pages)
    if not n:
        raise MergeError("Aufruf des Bildes nicht gefunden")
    return n
