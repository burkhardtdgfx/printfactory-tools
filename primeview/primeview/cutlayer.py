"""Schneidelinien der Datei in die Ebene „Schnittkontur + Überfüllung“ (Punkt 103, seit 1.9.4).

Linien in Schneide-Spotfarben (CutContour, CutPath, Thru-cut … laut `outline.is_cut_name`), die schon in der PDF stehen,
liegen mitten im Seiteninhalt (Ebene „Druck“). Beim Schreiben der Anzeige-/Ausgabekopie (`recolor.rewrite_source`)
werden sie im Seiteninhalt nicht mehr gemalt (Kontur → `n`, bei Fläche + Kontur bleibt die Fläche – wie „nicht
drucken“ für die Kontur dieser Spotfarbe) und als exakte Kopie obenauf in der gemeinsamen Ebene geschrieben: gleicher
Pfad (Kurven unverändert), gleiche Transformation, Spotfarbe (Farbraum der Datei), Linienbreite, Enden, Ecken,
Strichelung. Der Seiteninhalt wird dafür NICHT aufbereitet (Text bleibt Text, Formen bleiben).

Nicht verschoben: Linien, deren Spotfarbe per „Farben ersetzen“ umgewandelt (Punkt 85/89) oder ausgeblendet ist;
Linien, die zugleich Beschneidungspfad sind (bleiben, wie sie sind)."""
import pikepdf

from . import corel, objsel

_PATH_OPS = {"m", "l", "c", "v", "y", "re", "h"}
_STROKE_OF = {"S": "S", "s": "s", "B": "S", "B*": "S", "b": "s", "b*": "s"}


def names_in_scan(scan, skip_keys=()):
    """Schneide-Spotfarben, die in der Quelle als Kontur verwendet werden: {Name}. skip_keys: Farbschlüssel, die
    nicht verschoben werden (umgewandelt/ausgeblendet)."""
    from .outline import is_cut_name, finish_kind
    out = set()
    for cols in scan.page_colors.values():
        for key, cnt in cols.items():
            try:
                sp = key[0]
                if not (isinstance(sp, tuple) and sp and sp[0] == "SPOT"):
                    continue
                if not cnt or len(cnt) < 2 or not cnt[1] or key in skip_keys:
                    continue
                name = str(sp[1])
                if is_cut_name(name) and not finish_kind(name):
                    out.add(name)
            except Exception:
                continue
    return out


def _state_at(instrs, end):
    """Linienzustand (w, J, j, M, d) beim Befehl `end` (q/Q-Stapel verfolgt)."""
    st = {}
    stack = []
    for k in range(min(end, len(instrs))):
        ins = instrs[k]
        if not isinstance(ins, pikepdf.ContentStreamInstruction):
            continue
        op = str(ins.operator)
        if op == "q":
            stack.append(dict(st))
        elif op == "Q":
            st = stack.pop() if stack else {}
        elif op in ("w", "J", "j", "M", "d"):
            st[op] = list(ins.operands)
    return st


def page_ops(src_path, index, names, pdf, page_res):
    """Befehle der Kopien aller Schneidelinien in `names` auf Seite `index` (Seitenkoordinaten, ohne Ebene).
    Benötigte Farbräume werden in `page_res` (Ressourcen der Zielseite in `pdf`) eingetragen.
    Rückgabe (Befehle, Anzahl Linien)."""
    if not names:
        return [], 0
    po = objsel.page_objects(src_path, index, raw=True)
    want = []
    for o in po.objs:
        if not o.visible or o.span is None or o.scol is None or o.kind not in ("stroke", "both"):
            continue
        if not corel.is_cut_space(o.scol[0]):
            continue
        if not (set(objsel._spot_names(o.scol[0])) & set(names)):
            continue
        if o.span[2]:
            continue                        # zugleich Beschneidung: bleibt im Inhalt
        want.append(o)
    if not want:
        return [], 0
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    src = one = None
    out = []
    n = 0
    try:
        src, one = objsel.prepared_page(src_path, index)[:2]
        page = one.pages[0]
        instrs = list(pikepdf.parse_content_stream(page))
        res = corel._page_resources(page.obj)
        csd = res.get("/ColorSpace") if isinstance(res, pikepdf.Dictionary) else None
        tcs = page_res.get("/ColorSpace")
        if not isinstance(tcs, pikepdf.Dictionary):
            tcs = pikepdf.Dictionary()
            page_res["/ColorSpace"] = tcs
        mapping = {}

        def map_cs(nm):
            if nm in mapping:
                return mapping[nm]
            obj = csd.get(nm) if isinstance(csd, pikepdf.Dictionary) else None
            if obj is None:
                mapping[nm] = None
                return None
            k = 1
            while f"/PVCut{k}" in tcs:
                k += 1
            try:
                if isinstance(obj, pikepdf.Name):
                    tcs[f"/PVCut{k}"] = obj
                else:
                    if not obj.is_indirect:
                        obj = one.make_indirect(obj)
                    tcs[f"/PVCut{k}"] = pdf.copy_foreign(obj)
                mapping[nm] = pikepdf.Name(f"/PVCut{k}")
            except Exception:
                mapping[nm] = None
            return mapping[nm]

        for o in want:
            a, b, _clip = o.span
            if b >= len(instrs):
                continue
            paint = str(instrs[b].operator)
            sop = _STROKE_OF.get(paint)
            if sop is None:
                continue
            path = [ins for ins in instrs[a:b]
                    if isinstance(ins, CSI) and str(ins.operator) in _PATH_OPS]
            if not path:
                continue
            cols = []
            ok = True
            for ins in (o.srec or ()):
                op = str(ins.operator)
                if op == "CS" and ins.operands:
                    nm = str(ins.operands[0])
                    if nm in ("/DeviceGray", "/DeviceRGB", "/DeviceCMYK"):
                        cols.append(CSI(list(ins.operands), OP("CS")))
                        continue
                    m = map_cs(nm)
                    if m is None:
                        ok = False
                        break
                    cols.append(CSI([m], OP("CS")))
                elif op in ("SC", "SCN", "G", "RG", "K"):
                    if op == "SCN" and ins.operands and isinstance(ins.operands[-1], pikepdf.Name):
                        ok = False          # Muster
                        break
                    cols.append(CSI(list(ins.operands), OP(op)))
            if not ok or not cols:
                continue
            st = _state_at(instrs, b)
            blk = [CSI([], OP("q"))]
            ctm = o.ctm or [1, 0, 0, 1, 0, 0]
            if list(ctm) != [1, 0, 0, 1, 0, 0]:
                blk.append(CSI([float(v) for v in ctm], OP("cm")))
            blk += cols
            for op in ("w", "J", "j", "M", "d"):
                if op in st:
                    blk.append(CSI(st[op], OP(op)))
            blk += path
            blk.append(CSI([], OP(sop)))
            blk.append(CSI([], OP("Q")))
            out += blk
            n += 1
    finally:
        for p in (one, src):
            try:
                if p is not None:
                    p.close()
            except Exception:
                pass
    return out, n
