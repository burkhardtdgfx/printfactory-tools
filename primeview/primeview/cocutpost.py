"""Übergabe an CoCut: Farbauswahl, Seitenumriss als Schneidekontur, Kombination je Seite und Farbe (Punkt 237, seit
1.15.10).

CoCut fasst jeden Import zu EINER Gruppe zusammen; nach „Gruppierung auflösen“ bleibt jedes Objekt der PDF für sich.
Eine Kombination (ein Pfad mit mehreren Teilpfaden) bleibt dabei ein Objekt – und die Folienoptimierung behandelt
Gruppen und Kombinationen als je ein Optimierungsobjekt (Handbuch CoCut Professional 2017, Kap. 3.10.1.1). Darum:
je Seite und Farbe alle Pfade zu einer Kombination, auf Wunsch mit dem Seitenumriss (Endformat) in der Spotfarbe der
Schneidekontur. Eine Kombination hat immer genau eine Farbe (in CoCut ein Schneide-Layer).

Farben: Spotfarben nach Namen, Prozessfarben nach dem angezeigten RGB-Wert (die Aufbereitung vereinheitlicht fast gleiche
Farben – verglichen wird mit Toleranz).
"""
import pikepdf

RGB_TOL = 14              # Abstand im RGB-Würfel, ab dem eine Prozessfarbe als andere Farbe gilt
IMAGES = ("images", None)  # Pseudo-Farbe: Bilder, Verläufe, Text ohne Kurven


def _spot_name(col):
    try:
        fam = col[0]
        if isinstance(fam, tuple) and fam and fam[0] == "Sep":
            return str(fam[1]).lstrip("/")
        if isinstance(fam, tuple) and fam and fam[0] == "DevN" and len(fam[1]) == 1:
            return str(fam[1][0]).lstrip("/")
    except Exception:
        pass
    return None


def color_key(col):
    """Schlüssel einer Objektfarbe: ("spot", Name) | ("proc", (r, g, b)) | None."""
    from . import objsel
    if not col:
        return None
    nm = _spot_name(col)
    if nm:
        return ("spot", nm)
    try:
        rgb = objsel.color_rgb(col)
    except Exception:
        rgb = None
    if rgb is None:
        return None
    return ("proc", tuple(int(v) for v in rgb[:3]))


def obj_key(o):
    """Farbe, nach der ein Objekt ausgewählt/kombiniert wird (Kontur bei Konturen, sonst Fläche)."""
    if o.kind in ("image", "shade") or (o.kind == "text"):
        return IMAGES
    if o.kind == "stroke":
        return color_key(o.scol)
    if o.kind == "both":
        from . import objsel
        if objsel.is_cut_obj(o):
            return color_key(o.scol)
        return color_key(o.fcol)
    return color_key(o.fcol if o.fcol is not None else getattr(o, "color", None))


def same(a, b):
    if a is None or b is None:
        return False
    if a[0] != b[0]:
        return False
    if a[0] == "proc":
        return sum((x - y) ** 2 for x, y in zip(a[1], b[1])) <= RGB_TOL ** 2
    return a[1] == b[1]


def is_cut_key(k):
    from . import outline
    return bool(k and k[0] == "spot" and outline.is_cut_name(k[1]) and outline.finish_kind(k[1]) is None)


def collect(path, pages):
    """Farben der Seiten (vor der Aufbereitung) für den Dialog: [dict(key, label, rgb, count, cut)]."""
    from . import objsel
    out = []
    for i in pages:
        try:
            po = objsel.page_objects(path, i)
        except Exception:
            continue
        for o in po.objs:
            if not getattr(o, "visible", True) or o.geom is None:
                continue
            k = obj_key(o)
            if k is None:
                continue
            e = next((x for x in out if same(x["key"], k)), None)
            if e is None:
                col = None if k == IMAGES else (o.scol if o.kind == "stroke" or (o.kind == "both" and
                                                                               objsel.is_cut_obj(o)) else o.fcol)
                if k == IMAGES:
                    label, rgb = "Bilder, Verläufe, Text ohne Kurven", None
                else:
                    label = objsel.color_text(col) or str(k[1])
                    if k[0] == "spot":
                        label = k[1]
                    try:
                        rgb = objsel.color_rgb(col)
                    except Exception:
                        rgb = None
                e = dict(key=k, label=label, rgb=tuple(rgb[:3]) if rgb else None, count=0, cut=is_cut_key(k))
                out.append(e)
            e["count"] += 1
    out.sort(key=lambda e: (not e["cut"], e["key"] == IMAGES, e["label"]))
    return out


def _cut_space(pdf, name):
    from . import recolor, spotlib, spots
    lab = recolor.CUT_LAB
    try:
        hit = spotlib.lookup(name, spots.libs())
        if hit:
            lab = tuple(float(v) for v in hit[0])
    except Exception:
        pass
    fn = pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[100, 0, 0], C1=[float(v) for v in lab], N=1)
    labcs = pikepdf.Array([pikepdf.Name.Lab, pikepdf.Dictionary(WhitePoint=[0.9642, 1, 0.8249],
                                                                Range=[-128, 127, -128, 127])])
    return pdf.make_indirect(pikepdf.Array([pikepdf.Name.Separation, pikepdf.Name("/" + name), labcs, fn]))


def _walk(one):
    from . import corel, objsel, outline
    page = one.pages[0]
    info = objsel._info(page.obj)
    media = outline.display_box(info, "media")
    res = corel._page_resources(page.obj)
    instrs = list(pikepdf.parse_content_stream(page))
    return objsel._walk(instrs, res, media)


def _groups(objs):
    """Objekte je Farbe (ohne Bilder/Verläufe/Text): [[Schlüssel, [Nummern]]] in Stapelreihenfolge."""
    out = []
    for o in objs:
        if o.kind not in ("fill", "stroke", "both") or o.span is None or not o.subs or o.span[2]:
            continue
        k = obj_key(o)
        if k is None or k == IMAGES:
            continue
        g = next((g for g in out if same(g[0], k)), None)
        if g is None:
            out.append([k, [o.idx]])
        else:
            g[1].append(o.idx)
    return out


def process_page(one, keep, frame_name=None, combine=True, frame=False):
    """Eine aufbereitete Einzelseite bearbeiten. keep: Liste ausgewählter Farbschlüssel (None = alle).
    frame: Seitenumriss je Farbe – die Objekte selbst sind in CoCut die Schnittlinie, daher werden Flächen zum
    Haarlinien-Umriss in ihrer Füllfarbe und jede Farbe bekommt das Rechteck des Endformats als weiteren Teilpfad
    (Nutzer, 10.12.2026). frame_name: Spotfarbe für den Rahmen, wenn auf der Seite keine Objekte übrig sind.
    Rückgabe: (entfernt, kombiniert)."""
    from . import objsel, vecedit
    objs = _walk(one)
    removed = 0
    if keep is not None:
        drop = [o.idx for o in objs if not any(same(obj_key(o), k) for k in keep)]
        if drop:
            removed = objsel.delete_from_page(one, drop)
    page = one.pages[0]
    bx = page.obj.get("/TrimBox") or page.obj.get("/MediaBox")
    rect = tuple(float(v) for v in bx)
    if frame:
        groups = _groups(_walk(one))
        if groups:
            pg = vecedit.Page(one)
            fr = {ids[0]: rect for _k, ids in groups}
            fills = [o.idx for o in pg.objs if o.kind in ("fill", "both") and any(o.idx in ids for _k, ids in groups)]
            try:
                vecedit.fill_to_stroke(pg, sorted(set(fills) | set(fr)), frame=fr)
            except Exception:
                pass
        elif frame_name:
            _add_rect(one, rect, frame_name)
    combined = 0
    if combine:
        done = set()
        while True:
            objs = _walk(one)
            groups = []
            for o in objs:
                if o.kind not in ("fill", "stroke", "both") or o.span is None or not o.subs or o.span[2]:
                    continue
                k = obj_key(o)
                if k is None or k == IMAGES or o.kind == "both" and not objsel.is_cut_obj(o):
                    continue
                g = next((g for g in groups if same(g[0], k) and g[1] == o.kind), None)
                if g is None:
                    groups.append([k, o.kind, [o.idx]])
                else:
                    g[2].append(o.idx)
            todo = [g for g in groups if len(g[2]) > 1 and (g[0], g[1]) not in done]
            if not todo:
                break
            k, kind, ids = todo[0]
            done.add((k, kind))
            r = objsel.combine_page(one, ids, max(ids))
            if not isinstance(r, str):
                combined += len(ids) - 1
    return removed, combined


def _add_rect(one, rect, name):
    page = one.pages[0]
    x0, y0, x1, y1 = rect
    res = page.obj.get("/Resources")
    if not isinstance(res, pikepdf.Dictionary):
        page.obj.Resources = res = pikepdf.Dictionary()
    csd = res.get("/ColorSpace")
    if not isinstance(csd, pikepdf.Dictionary):
        res.ColorSpace = csd = pikepdf.Dictionary()
    csd["/PVcutFrame"] = _cut_space(one, name)
    ops = (f"\nq /PVcutFrame CS 1 SCN 0 w [] 0 d {x0:.4f} {y0:.4f} {x1 - x0:.4f} {y1 - y0:.4f} re S Q\n").encode()
    old = page.obj.get("/Contents")
    data = b""
    if isinstance(old, pikepdf.Array):
        data = b"\n".join(s_.read_bytes() for s_ in old)
    elif isinstance(old, pikepdf.Stream):
        data = old.read_bytes()
    page.obj.Contents = one.make_stream(b"q\n" + data + b"\nQ" + ops)


def post(path, keep=None, frame_name=None, combine=True):
    """frame_name gesetzt = Seitenumriss je Farbe (Rückfall-Spotfarbe frame_name für leere Seiten)."""
    """Übergebene CoCut-PDF in place nachbearbeiten (alle Seiten). Rückgabe: Hinweistexte."""
    notes = []
    if keep is None and not frame_name and not combine:
        return notes
    pdf = pikepdf.open(path, allow_overwriting_input=True)
    tot_rm, tot_cb = 0, 0
    try:
        n = len(pdf.pages)
        new = pikepdf.new()
        for i in range(n):
            one = pikepdf.new()
            one.pages.append(pdf.pages[i])
            rm, cb = process_page(one, keep, frame_name, combine, frame=bool(frame_name))
            tot_rm += rm
            tot_cb += cb
            buf = __import__("io").BytesIO()
            one.save(buf)
            one.close()
            with pikepdf.open(buf) as tmp:
                new.pages.append(tmp.pages[0])
        for k in ("/OutputIntents",):
            if k in pdf.Root:
                try:
                    new.Root[k] = new.copy_foreign(pdf.Root[k])
                except Exception:
                    pass
        pdf.close()
        new.save(path)
        new.close()
    finally:
        try:
            pdf.close()
        except Exception:
            pass
    if keep is not None:
        notes.append(f"{tot_rm} Objekt(e) anderer Farben weggelassen" if tot_rm else "nur gewählte Farben")
    if frame_name:
        notes.append("Seitenumriss je Farbe")
    if combine:
        notes.append("je Seite und Farbe kombiniert")
    return notes
