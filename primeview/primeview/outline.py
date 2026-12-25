"""Umrissansicht wie in ProofView – ohne Ghostscript.

Je Seite wird eine Kopie mit Text in Kurven gelesen (pikepdf, `corel.collect_strokes`):
Flächen und Konturen als Linienzüge mit Farbschlüssel, Bilder als Rahmen. Hervorgehoben werden
Konturen/Flächen in Spotfarbe (Schnitt-/Stanzkonturen magenta, Weiß/Lack türkis, andere orange)
und doppelte Konturen (rot, `spot_doubles` – dieselbe Regel wie in ProofView: doppelte Schnittkontur bzw.
doppelte Kontur in derselben Spotfarbe).

„Schnittvorschau“ (allein oder über der Seite): dieselbe Darstellung für die Fassung, die „An CoCut übergeben“ erzeugen würde
(`corel.export` mit den CoCut-Einstellungen).

Koordinaten der Ergebnisse: Anzeige von PrimeView (pt, oben links, angezeigte Box, inkl. /Rotate
und PrimeView-Drehung) – direkt für die Seiten-Items der Ansicht.
"""
import os
import re
import tempfile
import threading

import pikepdf

PROCESS = {"Cyan", "Magenta", "Yellow", "Black", "All", "None"}

# Namen wie in ProofView (outline.py): Schneide-, Stanz-, Rill- und Falzkonturen
CUT_RE = re.compile(r"cut|contour|kontur|stanz|thru|kiss|crease|rill|nut|perf|die|schneid|"
                    r"schnitt|plot|falz|fold|zund|zünd|laser|fräs|fraes|route|score|ritz",
                    re.IGNORECASE)
WHITE_RE = re.compile(r"white|wei(ß|ss)|blanc|bianco", re.IGNORECASE)      # nur Vorauswahl, siehe finish_kind
VARNISH_RE = re.compile(r"varnish|(?<!b)lack|gloss|glanz|matte\b|primer|coating|spotlack|uv[-_ ]?lack",
                        re.IGNORECASE)
# Weiß/Lack als eigenes Wort (seit 1.10.0): „RDG_WHITE“, „Spot White“, „WhiteInk“, „Weiß“, „Deckweiß“, „Klarlack“ – aber
# nicht Farbtöne mit „weiß“ im Namen („RAL Winterweiss“, „Reinweiß“, „Signalweiß“, „Perlweiß“), die als Farbe gelten
_TOKEN_RE = re.compile(r"[A-ZÄÖÜ]?[a-zäöüß]+|[A-ZÄÖÜ]+(?![a-zäöüß])|\d+")
WHITE_WORDS = {"white", "weiss", "weiß", "blanc", "blanco", "bianco", "deckweiss", "deckweiß", "underwhite",
               "whiteink", "spotwhite"}
VARNISH_WORDS = {"varnish", "lack", "gloss", "glanz", "matte", "matt", "primer", "coating", "spotlack", "uvlack",
                 "klarlack", "drucklack", "glanzlack", "hochglanz", "mattlack", "schutzlack", "spotvarnish", "spotgloss"}


def _words(name):
    return [w.lower() for w in _TOKEN_RE.findall(str(name or ""))]


def _white_word(name):
    return bool(WHITE_RE.search(name or "")) and any(w in WHITE_WORDS for w in _words(name))


def _varnish_word(name):
    return bool(VARNISH_RE.search(name or "")) and any(w in VARNISH_WORDS for w in _words(name))

PLAIN, OVER, CUT, CUT_OVER, FINISH = "outline", "outline_page", "cut", "cut_page", "finish"     # Modi (aus = None)
CUTS = (CUT, CUT_OVER)              # Schnittvorschau: aufbereitete Fassung
MODES = [(None, "Aus"), (PLAIN, "Umrisse"), (OVER, "Umrisse über der Seite"),
         (CUT, "Schnittvorschau (wie an CoCut)"),
         (FINISH, "Lack / Weiß / Schnittkontur")]       # „Schnittvorschau über der Seite“ (CUT_OVER) entfällt seit 1.8.36
FILL_KEYS = {"white": "_white", "varnish": "_varnish"}      # gefüllte Lack-/Weißflächen in `layers`
LAYERS = ("base", "images", "spot", "finish", "cut", "double")


# Schneide-/Stanzkontur als Wort (seit 1.10.1): am Wortanfang („CutContour“, „Kiss-cut“, „Stanzkontur“, „Rillung“),
# am Wortende („Diecut“, „Konturschnitt“) bzw. kurze Wörter nur ganz („Nut“, „Die“) – nicht Farbtöne wie
# „RAL 5007 Brillantblau“ (enthält „rill“) oder „Nutmeg“
CUT_PREFIX = ("cut", "contour", "kontur", "stanz", "thru", "kiss", "crease", "rill", "schneid", "schnitt", "falz",
              "fold", "zund", "zünd", "laser", "fräs", "fraes", "ritz", "perf", "plot", "score")
CUT_SUFFIX = ("cut", "kontur", "contour", "schnitt")
CUT_EXACT = {"nut", "die", "route", "router", "routing"}


EXTRA_CUT = set()          # 333: weitere Schneide-Spotfarben (Entgitter-Spotfarbe aus den Einstellungen), klein


def set_extra_cut(names):
    EXTRA_CUT.clear()
    EXTRA_CUT.update(n.strip().lower() for n in names if n and n.strip())


def is_cut_name(name):
    if EXTRA_CUT and (name or "").strip().lower() in EXTRA_CUT:
        return True
    if not CUT_RE.search(name or ""):
        return False
    for w in _words(name):
        if w in CUT_EXACT or w.startswith(CUT_PREFIX) or w.endswith(CUT_SUFFIX):
            return True
    return False


def finish_kind(name):
    """Weiß- bzw. Lack-Spotfarbe nach dem Namen ("white" / "varnish" / None). Seit 1.10.0 muss „Weiß“/„White“ bzw.
    „Lack“/„Gloss“ … ein eigenes Wort im Namen sein – Farbtöne wie „RAL Winterweiss“ oder „Signalweiß“ sind normale
    Spotfarben und werden mit ihren Lab-Werten dargestellt."""
    if not name:
        return None
    white = _white_word(name)
    if is_cut_name(name) and not white:
        return None
    if white:
        return "white"
    if _varnish_word(name):
        return "varnish"
    return None


def spot_names(col):
    """Spotfarbennamen eines Farbschlüssels aus `corel.collect_strokes`."""
    if not col or not isinstance(col[0], tuple):
        return ()
    fam = col[0]
    if fam[0] == "Sep":
        names = (fam[1].lstrip("/"),)
    elif fam[0] == "DevN":
        names = tuple(n.lstrip("/") for n in fam[1])
    else:
        return ()
    vals = col[1] or ()
    out = []
    for k, n in enumerate(names):
        if n in PROCESS:
            continue
        try:
            if k < len(vals) and float(vals[k]) <= 0.001:
                continue
        except (TypeError, ValueError):
            pass
        out.append(n)
    return tuple(out)


def layer_of(col):
    names = spot_names(col)
    if not names:
        return "base"
    if any(is_cut_name(n) for n in names):
        return "cut"
    if any(finish_kind(n) for n in names):
        return "finish"
    return "spot"


# ---------------------------------------------------------------------------
# Doppelte Konturen (Regel wie in ProofView `outline.find_overlaps` / Preflight)
# ---------------------------------------------------------------------------
DOUBLE_MIN_MM = 0.5             # kürzere Überlappungen zählen nicht
DOUBLE_TIP = ("Rot = doppelte Konturen, die zweimal geschnitten bzw. bearbeitet würden:\n"
              "· doppelte Schnittkontur – Konturen in Schneide-/Stanz-Spotfarben liegen übereinander\n"
              "  (auch verschiedene, z. B. CutContour auf CutPath)\n"
              "· doppelte Kontur in derselben Spotfarbe\n"
              "Konturen in Prozessfarben werden nicht geprüft (gleiche Regel wie in ProofView).")


def double_title(d):
    """Text einer Doppelkontur-Meldung, z. B. „Doppelte Schnittkontur „CutContour“ (12,3 mm)“."""
    names = " + ".join(f"„{n}“" for n in d["names"])
    mm = f"{d['mm']:.1f}".replace(".", ",")
    return (f"Doppelte Schnittkontur {names} ({mm} mm)" if d["cut"]
            else f"Doppelte Kontur in Spotfarbe {names} ({mm} mm)")


def spot_doubles(objs):
    """Übereinanderliegende Konturen in Spotfarbe: alle Schneide-/Stanz-Spotfarben bilden EINE Gruppe (auch
    CutContour über CutPath schneidet doppelt), andere Spotfarben je Name. objs aus `corel.collect_strokes(…,
    fills)`. Rückgabe [{cut, names, pieces [(p, q)], mm}] (nur ab DOUBLE_MIN_MM)."""
    from . import corel
    groups = {}
    for o in objs:
        if o.get("kind") != "stroke":
            continue
        names = spot_names(o.get("col"))
        if not names:
            continue
        cut = any(is_cut_name(n) for n in names)
        g = groups.setdefault("\x00cut" if cut else names[0], {"cut": cut, "names": set(), "strokes": []})
        g["names"].update(n for n in names if is_cut_name(n)) if cut else g["names"].add(names[0])
        g["strokes"].append((("grp", ()), o.get("geo") or ()))
    out = []
    for g in groups.values():
        try:
            pieces = corel.find_overlaps(g["strokes"])
        except Exception:
            continue
        mm = corel.overlap_length_mm(pieces) if pieces else 0.0
        if mm >= DOUBLE_MIN_MM:
            out.append({"cut": g["cut"], "names": sorted(g["names"]), "pieces": pieces, "mm": mm})
    out.sort(key=lambda d: (not d["cut"], d["names"]))
    return out


# ---------------------------------------------------------------------------
# Koordinaten
# ---------------------------------------------------------------------------
def _num(a, default):
    try:
        return [float(v) for v in a]
    except Exception:
        return list(default)


def _isect(a, b):
    r = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return r if r[2] > r[0] + 1 and r[3] > r[1] + 1 else None


def _norm(r):
    return (min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))


def display_box(page_obj, box):
    """Angezeigte Box in PDF-Koordinaten – wie `boxes.PageBoxes.box` (TRIM = TrimBox ∩ MediaBox,
    sonst CropBox; MEDIA = MediaBox; None = CropBox)."""
    media = _norm(_num(page_obj.get("/MediaBox", [0, 0, 595, 842]), (0, 0, 595, 842)))
    crop = page_obj.get("/CropBox")
    crop = _isect(_norm(_num(crop, media)), media) if crop is not None else media
    crop = crop or media
    if box in ("media", "all"):
        return media
    if box == "trim":
        t = page_obj.get("/TrimBox")
        if t is not None:
            t = _isect(_norm(_num(t, media)), media)
            if t:
                return t
    return crop


class Mapper:
    """PDF-Benutzerraum -> Anzeige (pt, oben links, gedreht um /Rotate + rot im Uhrzeigersinn)."""

    def __init__(self, page_obj, box, rot):
        self.b = display_box(page_obj, box)
        try:
            prot = int(page_obj.get("/Rotate", 0))
        except Exception:
            prot = 0
        self.r = (prot + int(rot)) % 360
        self.bw = self.b[2] - self.b[0]
        self.bh = self.b[3] - self.b[1]

    def __call__(self, p):
        x = p[0] - self.b[0]
        y = self.b[3] - p[1]
        r = self.r
        if r == 90:
            return (self.bh - y, x)
        if r == 180:
            return (self.bw - x, self.bh - y)
        if r == 270:
            return (y, self.bw - x)
        return (x, y)


# ---------------------------------------------------------------------------
# Bilder (Rahmen)
# ---------------------------------------------------------------------------
def _image_quads(page_obj, fin_imgs=None):
    from .corel import _page_resources, _mul, _tp
    quads = []
    if fin_imgs is None:
        fin_imgs = []

    def walk(instrs, res, ctm, depth):
        stack = []
        m = ctm
        for ins in instrs:
            if isinstance(ins, pikepdf.ContentStreamInlineImage):
                quads.append([_tp(m, 0, 0), _tp(m, 1, 0), _tp(m, 1, 1), _tp(m, 0, 1)])
                continue
            op = str(ins.operator)
            a = list(ins.operands)
            if op == "q":
                stack.append(m)
            elif op == "Q":
                if stack:
                    m = stack.pop()
            elif op == "cm":
                try:
                    m = _mul([float(v) for v in a], m)
                except Exception:
                    pass
            elif op == "Do" and isinstance(res, pikepdf.Dictionary) and depth < 12:
                xd = res.get("/XObject")
                x = xd.get(a[0]) if isinstance(xd, pikepdf.Dictionary) and a else None
                if x is None:
                    continue
                st = str(x.get("/Subtype", ""))
                if st == "/Image":
                    quads.append([_tp(m, 0, 0), _tp(m, 1, 0), _tp(m, 1, 1), _tp(m, 0, 1)])
                    try:                        # 284: Graustufen in White/Varnish für die Ansicht „Lack / Weiß“
                        csx = x.get("/ColorSpace")
                        if isinstance(csx, pikepdf.Array) and len(csx) > 1 and str(csx[0]) == "/Separation":
                            fk = finish_kind(str(csx[1]).lstrip("/"))
                            if fk in ("white", "varnish"):
                                fin_imgs.append((fk, quads[-1]))
                    except Exception:
                        pass
                elif st == "/Form":
                    fm = _num(x.get("/Matrix", [1, 0, 0, 1, 0, 0]), (1, 0, 0, 1, 0, 0))
                    try:
                        walk(pikepdf.parse_content_stream(x), x.get("/Resources", res),
                             _mul(fm, m), depth + 1)
                    except Exception:
                        pass

    walk(pikepdf.parse_content_stream(pikepdf.Page(page_obj)), _page_resources(page_obj),
         [1, 0, 0, 1, 0, 0], 0)
    return quads


# ---------------------------------------------------------------------------
# Seite berechnen
# ---------------------------------------------------------------------------
def _single_page(path, index):
    """Neue PDF nur mit dieser Seite (geerbte Attribute werden von pikepdf übernommen)."""
    src = pikepdf.open(path)
    out = pikepdf.new()
    out.pages.append(src.pages[index])
    return src, out


def _collect(pdf, mapper, doubles=True):
    """Ebenen {Name: [Linienzüge (geschlossen, [(x, y)…])]} in Anzeige-Koordinaten."""
    from . import corel
    page = pdf.pages[0]
    layers = {k: [] for k in LAYERS}
    objs = []
    try:
        corel.collect_strokes(page.obj, objs)
    except Exception:
        objs = []
    for fk in FILL_KEYS.values():
        layers[fk] = []             # [(even-odd, [Teilpfade])] – für die Ansicht „Lack / Weiß“
    for o in objs:
        lay = layer_of(o.get("col"))
        if o["kind"] == "fill":
            subs = []
            for sub in o.get("subs") or ():
                if len(sub) > 1:
                    pts = [mapper(p) for p in sub]
                    layers[lay].append((True, pts))
                    subs.append(pts)
            if lay == "finish" and subs:
                kinds = {finish_kind(n) for n in spot_names(o.get("col"))}
                try:                            # 284: Tonwert der Fläche (Deckkraft/Density) für die Anzeige
                    tv = o.get("col")[1]
                    tint = float(tv[0]) if tv and len(tv) == 1 else 1.0
                except Exception:
                    tint = 1.0
                for kd in ("white", "varnish"):
                    if kd in kinds:
                        layers[FILL_KEYS[kd]].append((bool(o.get("eo")), subs, tint))
        else:
            for closed, pts in o.get("geo") or ():
                if len(pts) > 1:
                    layers[lay].append((closed, [mapper(p) for p in pts]))
    try:
        fin_imgs = []
        for q in _image_quads(page.obj, fin_imgs):
            layers["images"].append((True, [mapper(p) for p in q]))
        for fk, q in fin_imgs:                  # 284: Graustufenbild in White/Varnish (Rahmen, halbe Deckkraft)
            layers[FILL_KEYS[fk]].append((False, [[mapper(p) for p in q]], 0.5))
    except Exception:
        pass
    layers["_doubles"] = []
    if doubles:
        try:
            for d in spot_doubles(objs):
                for p, q in d["pieces"]:
                    layers["double"].append((False, [mapper(p), mapper(q)]))
                layers["_doubles"].append({k: d[k] for k in ("cut", "names", "mm")})
        except Exception:
            pass
    return layers


def compute(path, index, box, rot, mode, cut_opts=None):
    """Umrisse einer Seite. mode PLAIN/OVER: Originalseite; CUT: aufbereitete Fassung wie für
    CoCut (cut_opts: dict für `corel.export`). Rückgabe dict: layers, info (Text), error."""
    from . import corel
    src, one = _single_page(path, index)
    tmpdir = None
    try:
        mapper = Mapper(one.pages[0].obj, box, rot)
        info = ""
        if mode in CUTS:
            tmpdir = tempfile.mkdtemp(prefix="pv_cut_")
            a = os.path.join(tmpdir, "a.pdf")
            b = os.path.join(tmpdir, "b.pdf")
            one.save(a)
            o = dict(cut_opts or {})
            steps = corel.export(a, b, flatten=o.get("flatten", False), strokes=True, doubles=False,
                                 text=True, weld=o.get("weld", True), hidden=o.get("hidden", True),
                                 white=o.get("white", True), smooth=o.get("smooth", True), strip_bleed=True)
            info = "; ".join(s for s in steps if not s.startswith(("Struktur", "Überfüllung")))
            with pikepdf.open(b) as cut:
                layers = _collect(cut, mapper)
        else:
            try:
                corel.remove_invisible(one)        # Deckkraft 0 (z. B. Canvas unsichtbare Textkopien)
            except Exception:
                pass
            try:
                _g, kept, _f = corel.text_to_curves(one)       # Text als Buchstabenkonturen
                if kept:
                    info = f"{kept} Textblock/-blöcke ohne nutzbare Schrift – nicht als Umriss"
            except Exception:
                pass
            layers = _collect(one, mapper)
        return {"layers": layers, "info": info, "error": None}
    finally:
        try:
            src.close()
        except Exception:
            pass
        if tmpdir:
            for f in os.listdir(tmpdir):
                try:
                    os.remove(os.path.join(tmpdir, f))
                except OSError:
                    pass
            try:
                os.rmdir(tmpdir)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Hintergrund-Thread
# ---------------------------------------------------------------------------
try:
    from PySide6.QtCore import QThread, Signal
except Exception:      # pragma: no cover – nur für Tests ohne Qt
    QThread, Signal = object, None


class OutlineWorker(QThread):
    """Berechnet Umrisse nacheinander; neuere Aufträge zuerst, Ergebnisse im Speicher (LRU)."""
    done = Signal(object, object)        # key, data

    MAX_CACHE = 60

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cond = threading.Condition()
        self._jobs = {}
        self._seq = 0
        self._stop = False
        self.cache = {}
        self._order = []

    def get(self, key):
        with self._cond:
            return self.cache.get(key)

    def request(self, key, args):
        with self._cond:
            if key in self.cache or key in self._jobs:
                return
            self._seq += 1
            self._jobs[key] = (self._seq, args)
            self._cond.notify()

    def clear(self):
        with self._cond:
            self.cache.clear()
            self._order.clear()
            self._jobs.clear()

    def stop(self):
        with self._cond:
            self._stop = True
            self._cond.notify()
        self.wait(5000)

    def run(self):
        while True:
            with self._cond:
                while not self._jobs and not self._stop:
                    self._cond.wait()
                if self._stop:
                    return
                key = max(self._jobs, key=lambda k: self._jobs[k][0])
                _s, args = self._jobs.pop(key)
            try:
                data = compute(*args)
            except Exception as e:
                data = {"layers": {k: [] for k in LAYERS}, "info": "",
                        "error": f"{type(e).__name__}: {e}"}
            with self._cond:
                self.cache[key] = data
                self._order.append(key)
                while len(self._order) > self.MAX_CACHE:
                    self.cache.pop(self._order.pop(0), None)
            self.done.emit(key, data)
