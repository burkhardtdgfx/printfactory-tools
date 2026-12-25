"""Produktionscheck (Punkt 331, seit 1.16.23).

Prüft im Hintergrund, was PrimeView ohnehin erkennt, und sammelt es an einer Stelle: niedrige Bildauflösung,
Schneidekonturen in fremden Spotfarben und offene Schneidelinien, doppelte Konturen in Spotfarben, Haarlinien,
Spotfarben ohne Bibliothekseintrag, RGB-Output-Intent, nicht eingebettete Schriften, Objekte außerhalb der Seite.
Kleine Schneidekonturen prüft das Hauptfenster danach selbst (braucht die Zuweisungen des Dokuments).

Die Analyse kennt kein Qt: `analyze_source`/`analyze_page` liefern Befunde als dicts
  {id, level "error"|"warn"|"info", title, detail, page (1-basiert oder None), idxs [Objekte], fix, fix_label}
und werden je Datei/Änderungszeit/Seite zwischengespeichert.
"""
import os
import threading
import time

LEVELS = ("error", "warn", "info")
LEVEL_NAME = {"error": "Fehler", "warn": "Warnung", "info": "Hinweis"}
CHECKS = (("lowres", "Bildauflösung"), ("cutspot", "Fremde Schneide-Spotfarben"), ("opencut", "Offene Schneidelinien"),
          ("double", "Doppelte Konturen"), ("hair", "Haarlinien"), ("spotlib", "Spotfarben ohne Bibliothek"),
          ("rgboi", "RGB-Output-Intent"), ("fonts", "Schriften"), ("outside", "Objekte außerhalb der Seite"),
          ("smallcut", "Kleine Schneidekonturen"))
PROCESS = {"cyan", "magenta", "yellow", "black", "all", "none"}

_lock = threading.Lock()
_src_cache = {}
_page_cache = {}


def _stamp(path):
    try:
        st = os.stat(path)
        return (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return (os.path.abspath(path), 0, 0)


def _num(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


def _spot_names_of(pdf):
    """Namen aller Separation-/DeviceN-Farben der Seiten (auch in Formen, Mustern, Verläufen)."""
    import pikepdf
    names, seen = set(), set()

    def cs(o):
        try:
            if isinstance(o, pikepdf.Array) and len(o) >= 2:
                k = str(o[0])
                if k == "/Separation":
                    names.add(str(o[1])[1:])
                elif k == "/DeviceN":
                    for n in o[1]:
                        names.add(str(n)[1:])
                elif k == "/Indexed":
                    cs(o[1])
        except Exception:
            pass

    def res(r):
        if not isinstance(r, pikepdf.Dictionary):
            return
        try:
            og = r.objgen
        except Exception:
            og = None
        if og and og != (0, 0):
            if og in seen:
                return
            seen.add(og)
        for v in (r.get("/ColorSpace") or {}).values() if isinstance(r.get("/ColorSpace"), pikepdf.Dictionary) else ():
            cs(v)
        sh = r.get("/Shading")
        if isinstance(sh, pikepdf.Dictionary):
            for v in sh.values():
                try:
                    cs(v.get("/ColorSpace"))
                except Exception:
                    pass
        for key in ("/XObject", "/Pattern"):
            d = r.get(key)
            if isinstance(d, pikepdf.Dictionary):
                for v in d.values():
                    try:
                        if key == "/XObject" and str(v.get("/Subtype")) == "/Image":
                            cs(v.get("/ColorSpace"))
                        else:
                            res(v.get("/Resources"))
                            if v.get("/Shading") is not None:
                                cs(v.Shading.get("/ColorSpace"))
                    except Exception:
                        pass
    for i, p in enumerate(pdf.pages):
        if i >= 400:
            break
        try:
            res(p.obj.get("/Resources"))
        except Exception:
            pass
    return names


def analyze_source(path, opts):
    """Befunde zur ganzen Datei: RGB-Output-Intent, Schriften, Spotfarben ohne Bibliothek, fremde Schneide-
    Spotfarben. opts: cut_default, flex_default, weed, libs (spots.libs() oder None)."""
    key = (_stamp(path), tuple(sorted((k, str(v)) for k, v in opts.items() if k != "libs")))
    with _lock:
        if key in _src_cache:
            return list(_src_cache[key])
    import pikepdf
    from . import outline, spotlib, corel
    out = []
    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        return [dict(id="open", level="error", title="Datei nicht lesbar", detail=str(e), page=None, idxs=[],
                     fix=None, fix_label="")]
    try:
        oi = pdf.Root.get("/OutputIntents")
        if oi is not None:
            for o in oi:
                try:
                    prof = o.get("/DestOutputProfile")
                    n = int(prof.get("/N", 0)) if prof is not None else 0
                except Exception:
                    n = 0
                if n == 3:
                    ident = str(o.get("/OutputConditionIdentifier", "") or o.get("/Info", "") or "RGB")
                    out.append(dict(id="rgboi", level="info", title="RGB-Output-Intent („" + ident.strip()[:40] + "“)",
                                    detail="Typisch für Canva/PDF-A. Bei der Übergabe an PrintFactory entfernt PrimeView "
                                           "ihn automatisch – sonst ordnet der Editor Weiß/Lack nicht den Kanälen zu.",
                                    page=None, idxs=[], fix=None, fix_label=""))
                    break
        miss = _unembedded(pdf)
        if miss:
            try:
                inst = corel.installed_font_keys()
            except Exception:
                inst = None
            hard = []
            if inst:
                for f in miss:
                    try:
                        if corel._norm_font(f["name"]) not in inst:
                            hard.append(f)
                    except Exception:
                        pass
            names = ", ".join(sorted({f.get("name", "?") for f in miss}))[:200]
            out.append(dict(id="fonts", level="error" if hard else "warn",
                            title=f"{len(miss)} Schrift(en) nicht eingebettet" +
                                  (f", davon {len(hard)} nicht installiert" if hard else ""),
                            detail=names + " – beim RIP droht Ersatzschrift; Text in Kurven wandeln (Übergabe-Dialoge) "
                                           "oder Schrift einbetten.",
                            page=None, idxs=[], fix="fonts", fix_label="Schriften …"))
        names = _spot_names_of(pdf)
        cut_n = spotlib.norm(opts.get("cut_default") or "CutPath")
        weed_n = spotlib.norm(opts.get("weed") or "WeedLine")
        libs = opts.get("libs")
        unknown, foreign = [], []
        for n in sorted(names):
            low = n.lower()
            if low in PROCESS or not n:
                continue
            nn = spotlib.norm(n)
            if outline.is_cut_name(n) and not outline.finish_kind(n):
                if nn not in (cut_n, weed_n) and not _is_flex(n, opts):
                    foreign.append(n)
                continue
            if outline.finish_kind(n):
                continue
            if libs is not None:
                try:
                    hit = spotlib.lookup(n, libs)
                except Exception:
                    hit = None
                if not hit:
                    unknown.append(n)
        if foreign:
            out.append(dict(id="cutspot", level="warn",
                            title="Schneidekontur in fremder Spotfarbe: " + ", ".join(foreign[:6]),
                            detail=f"PrintFactory Layout erkennt nur die eingestellte Schneide-Spotfarbe "
                                   f"({opts.get('cut_default') or 'CutPath'}). Umwandeln macht daraus "
                                   "PrimeView-Schneidekonturen.",
                            page=None, idxs=[], fix="cutspot", fix_label="Umwandeln …"))
        if unknown:
            out.append(dict(id="spotlib", level="warn",
                            title=f"{len(unknown)} Spotfarbe(n) ohne Bibliothekseintrag: " + ", ".join(unknown[:5]) +
                                  (" …" if len(unknown) > 5 else ""),
                            detail="Diese Namen kennt keine aktive Bibliothek – der RIP nimmt dann die Alternativfarbe "
                                   "der PDF. „Farben ersetzen“ ordnet eine Bibliotheksfarbe zu.",
                            page=None, idxs=[], fix="spotlib", fix_label="Farben ersetzen …"))
    finally:
        pdf.close()
    with _lock:
        if len(_src_cache) > 40:
            _src_cache.clear()
        _src_cache[key] = list(out)
    return out


def _unembedded(pdf):
    """Nicht eingebettete Schriften aus den Ressourcen der Seiten und Formen (ohne Inhalte zu lesen): [{name}]."""
    import pikepdf
    out, seen, names = [], set(), set()

    def font(f):
        try:
            og = f.objgen
            if og in seen:
                return
            seen.add(og)
            st = str(f.get("/Subtype", ""))
            if st == "/Type3":
                return
            d = f
            if st == "/Type0":
                df = f.get("/DescendantFonts")
                d = df[0] if df is not None and len(df) else f
            fd = d.get("/FontDescriptor")
            emb = fd is not None and any(k in fd for k in ("/FontFile", "/FontFile2", "/FontFile3"))
            if not emb:
                nm = str(f.get("/BaseFont", "?"))[1:]
                nm = nm.split("+", 1)[1] if len(nm) > 7 and nm[6] == "+" else nm
                if nm not in names:
                    names.add(nm)
                    out.append({"name": nm})
        except Exception:
            pass

    def res(r, depth=0):
        if not isinstance(r, pikepdf.Dictionary) or depth > 8:
            return
        fd = r.get("/Font")
        if isinstance(fd, pikepdf.Dictionary):
            for v in fd.values():
                font(v)
        xo = r.get("/XObject")
        if isinstance(xo, pikepdf.Dictionary):
            for v in xo.values():
                try:
                    if str(v.get("/Subtype")) == "/Form" and v.objgen not in seen:
                        seen.add(v.objgen)
                        res(v.get("/Resources"), depth + 1)
                except Exception:
                    pass
    for i, p in enumerate(pdf.pages):
        if i >= 400:
            break
        try:
            res(p.obj.get("/Resources"))
        except Exception:
            pass
    return out


def _is_flex(n, opts):
    try:
        from . import recolor
        return recolor.is_flex_name(n)
    except Exception:
        return False


DOUBLE_MAX_OBJS = 4000     # doppelte Konturen (aufwendig) im Hintergrund nur bis zu so vielen Objekten je Seite
BUDGET_OBJS = 40000        # Summe geschätzter Objekte, die die Hintergrundprüfung neu analysiert
MAX_OBJS = 15000           # dichtere Seiten prüft die Hintergrundprüfung nicht (CAD-Pläne) – nur „Neu prüfen“


def page_weight(path, index):
    """Geschätzte Zahl der Malobjekte einer Seite aus der Länge der Inhaltsströme (wie document.estimate_prep)."""
    import pikepdf
    from .document import FLATE_RATIO, BYTES_PER_OBJ
    seen = set()

    def slen(st):
        try:
            og = st.objgen
            if og != (0, 0):
                if og in seen:
                    return 0
                seen.add(og)
            n = int(st.get("/Length", 0) or 0)
            return n * (FLATE_RATIO if st.get("/Filter") is not None else 1.0)
        except Exception:
            return 0

    def forms(res, depth=0):
        tot = 0
        if not isinstance(res, pikepdf.Dictionary) or depth > 8:
            return 0
        xo = res.get("/XObject")
        if isinstance(xo, pikepdf.Dictionary):
            for _k, x in xo.items():
                try:
                    if isinstance(x, pikepdf.Stream) and x.get("/Subtype") == "/Form" and x.objgen not in seen:
                        tot += slen(x) + forms(x.get("/Resources"), depth + 1)
                except Exception:
                    continue
        return tot
    try:
        with pikepdf.open(path) as pdf:
            pg = pdf.pages[index].obj
            c = pg.get("/Contents")
            b = 0.0
            if isinstance(c, pikepdf.Array):
                b += sum(slen(x) for x in c if isinstance(x, pikepdf.Stream))
            elif isinstance(c, pikepdf.Stream):
                b += slen(c)
            b += forms(pg.get("/Resources"))
        return int(b / BYTES_PER_OBJ)
    except Exception:
        return 0


def analyze_page(path, index, opts):
    """Befunde einer Seite (page wird vom Aufrufer gesetzt): Bildauflösung, Haarlinien, offene Schneidelinien,
    doppelte Konturen, Objekte außerhalb der Seite. opts: low_ppi, hair_mm, doubles (bool)."""
    key = (_stamp(path), index, tuple(sorted((k, str(v)) for k, v in opts.items())))
    with _lock:
        if key in _page_cache:
            return [dict(f) for f in _page_cache[key]]
    from . import objsel, outline, upscale
    out = []
    lim_objs = opts.get("max_objs") or 0
    if lim_objs and not objsel.is_cached(path, index):
        w = page_weight(path, index)
        if w > lim_objs:
            return [dict(id="dense", level="info", page=None, idxs=[], fix="recheck", fix_label="Vollständig prüfen",
                         title=f"Sehr dichte Seite (ca. {w:,} Objekte) – nicht im Hintergrund geprüft".replace(",", "."),
                         detail="Seiten mit sehr vielen Objekten (z. B. CAD-Pläne) prüft PrimeView beim Öffnen nicht, "
                                "damit das Programm flüssig bleibt. „Vollständig prüfen“ holt es nach.")]
    po = objsel.page_objects(path, index)
    lim = float(opts.get("low_ppi") or 0.0)
    hair = float(opts.get("hair_mm") or 0.0) * 72.0 / 25.4
    low, worst = [], None
    hl = []
    openc, nopen = [], 0
    outside = []
    try:
        media = outline.display_box(po.info, "media")
    except Exception:
        media = None
    for o in po.objs:
        if not o.visible:
            continue
        if o.kind == "image" and lim > 0 and o.px and o.ctm:
            try:
                p = min(upscale.effective_ppi(o.ctm, *o.px))
            except Exception:
                p = 0
            if 0 < p < lim:
                low.append(o.idx)
                worst = p if worst is None else min(worst, p)
        if o.kind in ("stroke", "both") and o.lw is not None:
            cut = False
            try:
                cut = objsel.is_cut_obj(o)
            except Exception:
                pass
            if cut:
                n = sum(1 for sb in (o.subs or ()) if not sb[3])
                if n:
                    openc.append(o.idx)
                    nopen += n
            elif (o.lw <= 1e-6 or o.lw < hair) and not _finish_obj(o):
                hl.append(o.idx)
        if media is not None and o.geom is not None and not o.geom.is_empty:
            b = o.geom.bounds
            if b[0] < media[0] - 0.5 or b[1] < media[1] - 0.5 or b[2] > media[2] + 0.5 or b[3] > media[3] + 0.5:
                outside.append(o.idx)
    if low:
        out.append(dict(id="lowres", level="error" if worst < lim / 2 else "warn",
                        title=f"{len(low)} Bild(er) unter {lim:.0f} ppi (kleinste {worst:.0f} ppi)",
                        detail="Effektive Auflösung in der Platzierung. „Bild hochrechnen“ (Real-ESRGAN oder klassisch).",
                        idxs=low, fix="upscale", fix_label="Hochrechnen …"))
    if hl:
        out.append(dict(id="hair", level="warn",
                        title=f"{len(hl)} Haarlinie(n)" + (f" (unter {_num(opts.get('hair_mm') or 0, 2)} mm)" if hair else ""),
                        detail="Sehr dünne Linien verschwinden im Druck oder werden im RIP auf Gerätepixel gesetzt. "
                               "„Umriss …“ setzt eine Linienstärke.",
                        idxs=hl, fix="hair", fix_label="Umriss …"))
    if openc:
        out.append(dict(id="opencut", level="warn",
                        title=f"{nopen} offene Schneidelinie(n) in {len(openc)} Objekt(en)",
                        detail="Offene Konturen schneidet der Plotter als Linie – Überfüllung und Entgittern brauchen "
                               "geschlossene Formen. Umwandeln schließt/verkettet Enden bis zur Toleranz.",
                        idxs=openc, fix="opencut", fix_label="Schließen …"))
    if outside:
        out.append(dict(id="outside", level="info",
                        title=f"{len(outside)} Objekt(e) ragen über die Seite (MediaBox)",
                        detail="Teile außerhalb werden nicht gedruckt. Anzeige „Alles“ (Taste B) zeigt sie; „Seite auf "
                               "alle Objekte erweitern“ nimmt sie mit.",
                        idxs=outside[:500], fix="outside", fix_label="Seite erweitern"))
    spot_strokes = False
    for o in po.objs:
        try:
            if o.kind in ("stroke", "both") and o.scol and objsel._spot_names(o.scol[0]):
                spot_strokes = True
                break
        except Exception:
            pass
    if opts.get("doubles") and spot_strokes and (not lim_objs or len(po.objs) <= DOUBLE_MAX_OBJS):
        try:
            r = outline.compute(path, index, "media", 0, outline.PLAIN)
            dd = (r.get("layers") or {}).get("_doubles") or []
        except Exception:
            dd = []
        if dd:
            mm = sum(float(d.get("mm") or 0) for d in dd)
            cut = any(d.get("cut") for d in dd)
            names = sorted({n for d in dd for n in (d.get("names") or ())})
            out.append(dict(id="double", level="warn",
                            title=("Doppelte Schneidekontur" if cut else "Doppelte Kontur in Spotfarbe") +
                                  f" ({_num(mm)} mm): " + ", ".join(names[:4]),
                            detail="Übereinanderliegende Linien schneiden doppelt bzw. drucken doppelt. Anzeige "
                                   "„Umrisse“ markiert sie rot.",
                            idxs=[], fix="double", fix_label="Anzeigen"))
    for f in out:
        f.setdefault("page", None)
    with _lock:
        if len(_page_cache) > 600:
            _page_cache.clear()
        _page_cache[key] = [dict(f) for f in out]
    return out


def _finish_obj(o):
    from . import outline, objsel
    try:
        for c in (o.scol, o.fcol):
            if c:
                for n in objsel._spot_names(c[0]):
                    if outline.finish_kind(n):
                        return True
    except Exception:
        pass
    return False


def run(jobs, src_jobs, opts, cancel=None):
    """jobs = [(Seitennummer, uid, Pfad, Index)], src_jobs = [Pfad]. Rückgabe: Befunde (mit page/uid)."""
    found = []
    for path in src_jobs:
        if cancel and cancel():
            return None
        try:
            found += analyze_source(path, opts["src"])
        except Exception:
            pass
    from . import objsel
    budget = opts["page"].get("max_objs") and BUDGET_OBJS
    used, skipped = 0, []
    for no, uid, path, index in jobs:
        if cancel and cancel():
            return None
        time.sleep(0.01)                    # dem Hauptfenster Luft lassen
        if budget and not objsel.is_cached(path, index):
            w = page_weight(path, index)
            if w <= MAX_OBJS:
                if used + w > budget:
                    skipped.append(no)
                    continue
                used += w
        try:
            fs = analyze_page(path, index, opts["page"])
        except Exception:
            continue
        if len(fs) == 1 and fs[0]["id"] == "dense":
            skipped.append(no)
            continue
        for f in fs:
            f["page"] = no
            f["uid"] = uid
        found += fs
    if skipped:
        found.append(dict(id="dense", level="info", page=None, uid=None, idxs=[], fix="recheck",
                          fix_label="Vollständig prüfen",
                          title=f"{len(skipped)} Seite(n) nicht im Hintergrund geprüft (sehr viele Objekte)",
                          detail="Seiten " + _pages_txt(skipped) + ": Die Hintergrundprüfung analysiert beim Öffnen nur "
                                 "so viele Objekte, dass PrimeView flüssig bleibt. „Vollständig prüfen“ holt den Rest "
                                 "nach; einmal analysierte Seiten werden danach immer geprüft."))
    return found


def _pages_txt(nums):
    out, start, prev = [], None, None
    for n in sorted(nums) + [None]:
        if start is None:
            start = prev = n
        elif n is not None and n == prev + 1:
            prev = n
        else:
            out.append(str(start) if start == prev else f"{start}–{prev}")
            start = prev = n
    return ", ".join(out)


def summary(findings):
    n = {lv: 0 for lv in LEVELS}
    for f in findings:
        n[f["level"]] = n.get(f["level"], 0) + 1
    return n


def light(findings):
    """Ampelfarbe: red/yellow/green."""
    n = summary(findings)
    return "red" if n["error"] else ("yellow" if n["warn"] else "green")
