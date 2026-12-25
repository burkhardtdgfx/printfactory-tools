"""Prozessfarben durch Spotfarben ersetzen (nur Vektorobjekte, exakter Farbwert).

Gelesen und geschrieben wird der Seiteninhalt mit pikepdf:
  - Farboperatoren g/G, rg/RG, k/K sowie sc/scn/SC/SCN in DeviceGray/RGB/CMYK und ICCBased
    (Flächen, Konturen, Text), auch in Form-XObjects.
  - Eine ersetzte Farbe wird zu „/PVSpotN cs 1 scn“ (Kontur: CS/SCN). Der neue Separation-
    Farbraum trägt exakt den Namen der Spotfarbe. Alternativfarbe (Tint-Funktion Typ 2,
    Papierweiß → Vollton), je nach Wahl im Dialog:
      * Bibliothekswert: Lab D50 der Bibliothek – Viewer ohne Farbbibliothek (Acrobat,
        PrintFactory Layout) zeigen die Spotfarbe richtig an (Standard);
      * bisheriger Farbwert: ursprünglicher Farbraum und Wert – kennt der RIP den Namen nicht,
        wird wie vorher gedruckt.
  - Bilder, Verläufe (sh, Shading-Muster), Kachelmuster und Anmerkungen bleiben unverändert;
    Grafikzustände (Überdrucken, Transparenz) ebenso.

Farbschlüssel: (Farbraum, Werte) mit Farbraum "G" | "RGB" | "CMYK" | ("ICC", Objektnummer, N);
Werte auf 4 Nachkommastellen gerundet – verglichen wird exakt.

Regel-Schlüssel (seit 1.4.0): (Farbschlüssel, Verwendung) mit Verwendung "f" (Fläche/Text),
"s" (Kontur) oder "a" (alle Verwendungen). So lassen sich Fläche und Kontur derselben Farbe
getrennt ersetzen bzw. ausblenden.
"""
import os

import pikepdf

DEVICE = {"/DeviceGray": "G", "/DeviceRGB": "RGB", "/DeviceCMYK": "CMYK",
          "/G": "G", "/RGB": "RGB", "/CMYK": "CMYK"}
_NCOMP = {"G": 1, "RGB": 3, "CMYK": 4}
_DEV_OPS = {"g": ("G", False), "G": ("G", True), "rg": ("RGB", False), "RG": ("RGB", True),
            "k": ("CMYK", False), "K": ("CMYK", True)}
_SC_OPS = {"sc": False, "scn": False, "SC": True, "SCN": True}
_DEV_NAME = {"G": "/DeviceGray", "RGB": "/DeviceRGB", "CMYK": "/DeviceCMYK"}
HIDE = "\x00nicht drucken"      # Regelwert: Objekte in dieser Farbe nicht drucken (entfernen)
# Malbefehle bei ausgeblendeter Fläche (f) bzw. Kontur (s): (nur f aus, nur s aus, beide aus)
_PAINT = {"f": ("n", None, "n"), "F": ("n", None, "n"), "f*": ("n", None, "n"),
          "S": (None, "n", "n"), "s": (None, "n", "n"),
          "B": ("S", "f", "n"), "B*": ("S", "f*", "n"),
          "b": ("s", "h f", "n"), "b*": ("s", "h f*", "n")}
_TEXT_SHOW = {"Tj", "TJ", "'", '"'}


def ncomp(space):
    # ICC: ("ICC", Objekt, N) in einer Quelle bzw. ("ICC", Quelle, Objekt, N) im Dokument
    if is_spot(space):
        return 1
    return space[-1] if isinstance(space, tuple) else _NCOMP[space]


def is_spot(space):
    """Vorhandene Spotfarbe: ("SPOT", Name)."""
    return isinstance(space, tuple) and space[0] == "SPOT"


def is_spot_key(key):
    return is_spot(key[0])


def spot_key(name):
    """Schlüssel einer vorhandenen Spotfarbe (unabhängig vom Tonwert)."""
    return (("SPOT", name), ())


def spot_name_of(arr):
    """Name einer Separation bzw. DeviceN mit einer Farbe, sonst None."""
    try:
        if not (isinstance(arr, pikepdf.Array) and len(arr) >= 4):
            return None
        fam = str(arr[0])
        if fam == "/Separation" and isinstance(arr[1], pikepdf.Name):
            n = str(arr[1])[1:]
        elif (fam == "/DeviceN" and isinstance(arr[1], pikepdf.Array) and len(arr[1]) == 1
              and isinstance(arr[1][0], pikepdf.Name)):
            n = str(arr[1][0])[1:]
        else:
            return None
        return None if n in ("All", "None") else n
    except Exception:
        return None


def spot_alt_info(arr):
    """(Farbraum-Text, Vollton-Werte oder None) der Alternativfarbe einer Spotfarbe."""
    try:
        alt, fn = arr[2], arr[3]
        if isinstance(alt, pikepdf.Name):
            sp = DEVICE.get(str(alt))
        elif isinstance(alt, pikepdf.Array) and str(alt[0]) == "/ICCBased":
            sp = {1: "G", 3: "RGB", 4: "CMYK"}.get(int(alt[1].get("/N")))
        elif isinstance(alt, pikepdf.Array) and str(alt[0]) == "/Lab":
            sp = "Lab"
        else:
            sp = None
        c1 = None
        if isinstance(fn, pikepdf.Dictionary) and int(fn.get("/FunctionType", -1)) == 2:
            c1 = tuple(float(v) for v in fn.get("/C1", [1]))
        elif isinstance(fn, pikepdf.Stream) and int(fn.get("/FunctionType", -1)) == 0:
            c1 = _sampled_last(fn)
        return sp, c1
    except Exception:
        return None, None


def _sampled_last(fn):
    """Vollton (Tint 1) einer Typ-0-Funktion mit einer Eingabe (letzter Stützpunkt)."""
    try:
        bps = int(fn.get("/BitsPerSample"))
        rng = [float(v) for v in fn.get("/Range")]
        dec = [float(v) for v in fn.get("/Decode", rng)]
        n = len(rng) // 2
        data = fn.read_bytes()
        if bps not in (8, 16):
            return None
        step = bps // 8
        last = data[-n * step:]
        out = []
        for i in range(n):
            raw = int.from_bytes(last[i * step:(i + 1) * step], "big")
            mx = (1 << bps) - 1
            out.append(dec[2 * i] + raw / mx * (dec[2 * i + 1] - dec[2 * i]))
        return tuple(out)
    except Exception:
        return None


def _vals(ops, n):
    try:
        vals = tuple(round(float(o), 4) for o in ops)
    except (TypeError, ValueError):
        return None
    return vals if len(vals) == n else None


class _Res:
    """Farbraum-Auflösung über ein Resources-Dictionary."""

    def __init__(self, res):
        self.res = res if isinstance(res, pikepdf.Dictionary) else None
        self.icc = {}               # Objektnummer -> Farbraum-Array (für die Alternativfarbe)
        self.spots = {}             # Spotfarbenname -> Farbraum-Array

    def space(self, name):
        """Farbraum zu einem cs-Operanden: "G"/"RGB"/"CMYK"/("ICC", n, N) oder None."""
        s = str(name)
        if s in DEVICE:
            return DEVICE[s]
        if self.res is None:
            return None
        csd = self.res.get("/ColorSpace")
        if not isinstance(csd, pikepdf.Dictionary) or s not in csd:
            return None
        cs = csd[s]
        if isinstance(cs, pikepdf.Name):
            return DEVICE.get(str(cs))
        if isinstance(cs, pikepdf.Array) and len(cs) >= 2 and str(cs[0]) == "/ICCBased":
            st = cs[1]
            try:
                n = int(st.get("/N"))
                num = st.objgen[0]
            except Exception:
                return None
            if n not in (1, 3, 4) or not num:
                return None
            self.icc[num] = cs
            return ("ICC", num, n)
        name = spot_name_of(cs)
        if name is not None:
            self.spots.setdefault(name, cs)
            return ("SPOT", name)
        return None


class _State:
    __slots__ = ("fs", "fn", "fe", "ss", "sn", "se", "fh", "sh", "tr", "fk", "sk", "fp", "sp",
                 "sci", "lw", "ld")

    def __init__(self):
        # f… = Fläche, s… = Kontur: Farbraum, cs-Operand (Name), „ersetzt ausgegeben“,
        # …h = aktuelle Farbe wird nicht gedruckt; tr = Textdarstellungsmodus
        g = "G"
        self.fs, self.fn, self.fe = g, pikepdf.Name("/DeviceGray"), False
        self.ss, self.sn, self.se = g, pikepdf.Name("/DeviceGray"), False
        self.fh = self.sh = False
        self.tr = 0
        # aktuelle Farbschlüssel (None = nicht gesetzt, INHERIT = vom Aufrufer der Form geerbt) und
        # „noch nicht als verwendet gezählt“ – gezählt wird eine Farbangabe erst, wenn damit gemalt wird
        self.fk = self.sk = None
        self.fp = self.sp = False
        # zuletzt ausgegebene Befehle für Konturfarbe, Linienbreite, Strichmuster (zum Wiederherstellen
        # nach einer eingefügten Schneidekontur an Text)
        self.sci = ()
        self.lw = self.ld = None

    def copy(self):
        c = _State.__new__(_State)
        for k in _State.__slots__:
            setattr(c, k, getattr(self, k))
        return c


def _hidden(st, stroke, flag):
    if stroke:
        st.sh = flag
    else:
        st.fh = flag


def _rk(key, stroke):
    """Regel-Schlüssel einer Farbangabe (Farbschlüssel, "f"/"s")."""
    return None if key is None else (key, "s" if stroke else "f")


INHERIT = "inherit"


CUT = "c"                   # Verwendung „Schneidekontur“: Regel ((Farbschlüssel), "c") -> (Spotfarbe, Lab)
_PATH_OPS = {"m", "l", "c", "v", "y", "re", "h"}
_FILL_TO_BOTH = {"f": "B", "F": "B", "f*": "B*"}


GLOSS, WHITE = "g", "w"         # Verwendung wie CUT: Lack- bzw. Weißfläche der verschmolzenen Form
SHAPE_USES = (CUT, GLOSS, WHITE)
FILL_USES = (GLOSS, WHITE)
# Vorgaben je Funktion: Spotfarbenname und Alternativfarbe (Lab), wenn die Bibliothek sie nicht kennt
# (Weiß mint, Lack rosa – wie die Darstellung in ProofView/PrimeView)
CUT_LAB = (52.0, 81.0, -7.0)          # Alternativfarbe der Schneidekontur (magenta), wenn die Bibliothek sie nicht kennt
SHAPE_DEFAULT = {CUT: ("CutPath", CUT_LAB),          # seit 1.8.39 CutPath (Einstellung „Spotfarbe der Schneidekontur“)
                 GLOSS: ("Varnish", (77.0, 29.0, 6.0)),       # seit 1.16.4 (Punkt 278): Kanalnamen des Editors
                 WHITE: ("White", (83.0, -33.0, -4.0))}       # (bis 1.16.3 RDG_GLOSS / RDG_WHITE)
# 278: alte Namen beim Speichern und bei allen Übergaben umbenennen – der PrintFactory Editor ordnet „Varnish“/„White“
# ohne Spotfarben-Mapping seinen Kanälen zu
FINISH_RENAME = {"RDG_GLOSS": "Varnish", "RDG_WHITE": "White"}


def set_cut_default(name):
    """Spotfarbe für neue Schneidekonturen setzen (Einstellung `cut_spot`, Vorgabe „CutPath“)."""
    name = (name or "").strip() or "CutPath"
    SHAPE_DEFAULT[CUT] = (name, CUT_LAB)


def cut_default():
    """Name der Spotfarbe für neue Schneidekonturen."""
    return SHAPE_DEFAULT[CUT][0]


FLEX_LAB = (60.0, -50.0, 40.0)        # Alternativfarbe der Flex-cut-Kontur (grün), wenn die Bibliothek sie nicht kennt
_FLEX = ["Thru-cut"]
# Kiss-cut-Namen, die beim Öffnen ohne Rückfrage in PrimeView-Schneidekonturen umgewandelt werden (Punkt 263)
KISS_NAMES = ("CutContour", "Cut Contour", "CutPath", "Kiss-cut", "Kisscut", "Kiss cut", "Cut", "Cutlines", "CutLine",
              "Cut Line", "Contour Cut", "ContourCut", "Kontur", "Schnittkontur", "Schneidekontur", "Konturschnitt")


def set_flex_default(name):
    """Spotfarbe für Flex-cut-Konturen setzen (Einstellung `cut_flex_spot`, Vorgabe „Thru-cut“, Punkt 259)."""
    _FLEX[0] = (name or "").strip() or "Thru-cut"


def flex_default():
    """Name der Spotfarbe für Flex-cut-Konturen (der PrintFactory Editor legt daraus eine Flex-cut-Ebene an)."""
    return _FLEX[0]


def is_flex_name(name):
    """Spotfarbe einer Flex-cut-Kontur (eingestellter Name oder Thru-cut in beliebiger Schreibweise)?"""
    from . import spotlib
    n = spotlib.norm(name or "")
    return bool(n) and n in {spotlib.norm(_FLEX[0]), spotlib.norm("Thru-cut"), spotlib.norm("Thrucut"),
                             spotlib.norm("Thru cut"), spotlib.norm("Through-cut")}


def is_kiss_name(name):
    """Bekannter Kiss-cut-Name (wird beim Öffnen automatisch umgewandelt, Punkt 263)?"""
    from . import spotlib
    n = spotlib.norm(name or "")
    return bool(n) and not is_flex_name(name) and n in {spotlib.norm(k) for k in KISS_NAMES}


def cut_bleed_of(k):
    """Eigene Überfüllung einer Schneidekontur-Zuweisung (seit 1.8.40, 10. Element des `sel_rules`-Schlüssels):
    (mm, Bildverfahren) oder None = Vorgabe der Seite."""
    return k[9] if len(k) > 9 else None


def with_cut_bleed(k, b):
    """Schlüssel einer Zuweisung mit eigener Überfüllung b = (mm, Bildverfahren) bzw. None."""
    k = tuple(k)
    if len(k) < 9:
        k = k + (None,) * (9 - len(k))
    if b is not None:
        b = (round(float(b[0] or 0.0), 2), "mirror" if b[1] == "mirror" else "edges")
    return k[:9] + (b,) + k[10:]


def cut_combo_of(k):
    """Kombinierte Schneidekontur (seit 1.8.41, 11. Element des `sel_rules`-Schlüssels): alle Konturen der Zuweisung
    gelten in PrimeView als eine Einheit."""
    return len(k) > 10 and bool(k[10])


def with_cut_combo(k, on):
    """Schlüssel mit bzw. ohne Kennzeichen „kombiniert“ (ohne: auch nicht mehr in einer Gruppe, Punkt 99)."""
    k = tuple(k)
    if len(k) < 10:
        k = with_cut_bleed(k, None)
    return k[:10] + (((True,) + tuple(k[11:12])) if on else ())


def cut_group_of(k):
    """Gruppe verschmolzener Schneidekonturen mit eigenen Werten (seit 1.9.0, Punkt 99; 12. Element des
    `sel_rules`-Schlüssels): alle Zuweisungen mit derselben Gruppe auf einer Seite werden je mit ihren Werten gebildet
    und dann zu EINER Kontur vereinigt; in PrimeView eine Einheit."""
    return k[11] if len(k) > 11 and cut_combo_of(k) else None


def with_cut_group(k, gid):
    """Schlüssel in der Gruppe gid (kombiniert) bzw. ohne Gruppe (gid None, bleibt kombiniert)."""
    k = with_cut_combo(k, True)
    return k[:11] + ((gid,) if gid is not None else ())


def _own_bleed_pages(welded):
    """Seiten mit Schneidekonturen der Objektauswahl, die eine eigene Überfüllung > 0 haben (ohne Abstand)."""
    out = set()
    for rk, pages_ in welded.items():
        sp = rk[0][0]
        try:
            if rk[1] == CUT and isinstance(sp, tuple) and sp and sp[0] == "SEL" and len(sp) > 5 and sp[5] \
                    and float(sp[2] or 0) < 0.05 and float(sp[5][0] or 0) > 0:       # 339: auch negativer Abstand
                out |= set(pages_)
            elif rk[1] == CUT and isinstance(sp, tuple) and sp and sp[0] == "SELG":     # Gruppe (Punkt 99)
                for pi_, ent in pages_.items():
                    if len(ent) > 3 and any(float(off or 0) < 0.05 and own and float(own[0] or 0) > 0
                                            for _g, off, own in ent[3]):
                        out.add(pi_)
        except Exception:
            continue
    return out


_CUTCS_MEMO = {}


def file_has_cut_cs(path):
    """324: Kommt in der Datei irgendwo ein Separation-/DeviceN-Farbraum mit Schneide-Spotfarbe vor (alle Objekte,
    auch Formen, Muster, Indexed-Basis)? Schnelle, vorsichtige Vorprüfung: im Zweifel True. Zwischengespeichert je
    Datei und Stand."""
    import os
    from .outline import is_cut_name
    try:
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size)
    except OSError:
        return True
    hit = _CUTCS_MEMO.get(key)
    if hit is not None:
        return hit

    def names(cs):
        if len(cs) >= 2:
            fam = str(cs[0])
            if fam == "/Separation":
                return [str(cs[1])]
            if fam == "/DeviceN" and isinstance(cs[1], pikepdf.Array):
                return [str(x) for x in cs[1]]
        return []

    def look(v, depth):
        if depth > 6:
            return False
        if isinstance(v, pikepdf.Array):
            try:
                if len(v) >= 2 and isinstance(v[0], pikepdf.Name) and any(
                        is_cut_name(n.lstrip("/")) for n in names(v)):
                    return True
            except Exception:
                return True
            return any(look(x, depth + 1) for x in v if not getattr(x, "is_indirect", False))
        if isinstance(v, pikepdf.Dictionary):
            return any(look(x, depth + 1) for _k, x in v.items() if not getattr(x, "is_indirect", False))
        return False

    res = False
    try:
        with pikepdf.open(path) as pdf:
            for ob in pdf.objects:
                try:
                    if isinstance(ob, pikepdf.Stream):
                        if look(ob.stream_dict, 0):
                            res = True
                            break
                    elif isinstance(ob, (pikepdf.Array, pikepdf.Dictionary)) and look(ob, 0):
                        res = True
                        break
                except Exception:
                    res = True
                    break
    except Exception:
        res = True
    if len(_CUTCS_MEMO) > 64:
        _CUTCS_MEMO.clear()
    _CUTCS_MEMO[key] = res
    return res


def file_cut_spots(path, limit_pages=400):
    """Schneide-Spotfarben (Separation bzw. DeviceN mit einer Farbe, Name laut `outline.is_cut_name`, ohne Weiß/Lack),
    die in den Farbräumen der Seiten und ihrer Formen definiert sind – schnelle Vorprüfung ohne Inhaltsanalyse.
    Rückgabe: Menge der Namen (ohne Schrägstrich)."""
    from .outline import finish_kind, is_cut_name
    out = set()
    seen = set()

    def cs_name(cs):
        try:
            if isinstance(cs, pikepdf.Array) and len(cs) >= 2:
                fam = str(cs[0])
                if fam == "/Separation":
                    return str(cs[1]).lstrip("/")
                if fam == "/DeviceN" and isinstance(cs[1], pikepdf.Array) and len(cs[1]) == 1:
                    return str(cs[1][0]).lstrip("/")
        except Exception:
            pass
        return None

    def walk(res, depth):
        if not isinstance(res, pikepdf.Dictionary) or depth > 4:
            return
        try:
            og = res.objgen
            if og != (0, 0):
                if og in seen:
                    return
                seen.add(og)
        except Exception:
            pass
        css = res.get("/ColorSpace")
        if isinstance(css, pikepdf.Dictionary):
            for _k, cs in css.items():
                n = cs_name(cs)
                if n and is_cut_name(n) and finish_kind(n) is None:
                    out.add(n)
        xo = res.get("/XObject")
        if isinstance(xo, pikepdf.Dictionary):
            for _k, x in xo.items():
                try:
                    if str(x.get("/Subtype", "")) == "/Form":
                        walk(x.get("/Resources"), depth + 1)
                except Exception:
                    pass
    try:
        with pikepdf.open(path) as pdf:
            for i, pg in enumerate(pdf.pages):
                if i >= limit_pages:
                    break
                r = pg.obj.get("/Resources")
                node = pg.obj
                while r is None and node is not None and "/Parent" in node:
                    node = node.Parent
                    r = node.get("/Resources")
                walk(r, 0)
    except Exception:
        return set()
    return out


def _fill_setup(resname, gsname):
    """Füllzustand für Lack-/Weißflächen: Spotfarbe 100 %, überdruckend (Motiv bleibt erhalten)."""
    CSI = pikepdf.ContentStreamInstruction
    return [CSI([pikepdf.Name(gsname)], pikepdf.Operator("gs")),
            CSI([pikepdf.Name(resname)], pikepdf.Operator("cs")), CSI([1], pikepdf.Operator("scn"))]


def _overprint_gs(pdf, res, cache):
    """ExtGState „überdrucken“ in die Ressourcen eintragen, Name zurückgeben."""
    gsd = res.get("/ExtGState")
    if not isinstance(gsd, pikepdf.Dictionary):
        gsd = pikepdf.Dictionary()
        res["/ExtGState"] = gsd
    if "gs" not in cache:
        cache["gs"] = pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name("/ExtGState"), OP=True, op=True, OPM=1, ca=1.0, CA=1.0,
            BM=pikepdf.Name("/Normal")))
    g = cache["gs"]
    for k in list(gsd.keys()):
        try:
            if gsd[k].is_indirect and gsd[k].objgen == g.objgen:
                return k
        except Exception:
            continue
    n = 1
    while f"/PVop{n}" in gsd:
        n += 1
    gsd[f"/PVop{n}"] = g
    return f"/PVop{n}"


def _cut_setup(resname):
    """Konturzustand für die Schneidekontur: Spotfarbe 100 %, Haarlinie, durchgezogen."""
    CSI = pikepdf.ContentStreamInstruction
    return [CSI([pikepdf.Name(resname)], pikepdf.Operator("CS")), CSI([1], pikepdf.Operator("SCN")),
            CSI([0], pikepdf.Operator("w")), CSI([pikepdf.Array([]), 0], pikepdf.Operator("d"))]


def _walk(instrs, res, on_color, rewrite=None, hide=None, on_use=None, on_do=None, inherit=False,
          stats=None, conv=None):
    """Inhalt durchlaufen. on_color(key, stroke) wird je Farbangabe aufgerufen.
    on_use(key, stroke): je Farbangabe einmal, sobald damit wirklich gemalt wird (Fläche, Kontur, Text
    laut Tr, Bildmaske); key INHERIT = in einer Form mit der Farbe des Aufrufers gemalt (inherit=True).
    on_do(Name, Flächenschlüssel, Konturschlüssel): XObject-Aufruf mit den gerade gültigen Farben.
    rewrite: dict (key, "f"/"s") -> Ressourcenname; dann wird eine neue Befehlsliste
    zurückgegeben. hide: Menge von (key, "f"/"s"), deren Objekte nicht gedruckt werden
    (Malbefehle → n, Text → unsichtbar). conv: Menge von (key, "s") – Konturen dieser Farben mit nur geschlossenen
    Teilpfaden werden nicht gemalt (sie werden als PrimeView-Schneidekontur neu geschrieben, seit 1.8.38)."""
    hide = hide or set()
    conv = conv or set()
    psubs = []                  # geschlossen? je Teilpfad des laufenden Pfads (nur für conv)
    r = _Res(res)
    st = _State()
    if inherit:
        st.fk = st.sk = INHERIT
        st.fp = st.sp = True
    stack = []
    out = [] if rewrite is not None else None
    # Schneidekontur: Flächen/Text in diesen Farben bekommen zusätzlich eine Kontur in der Spotfarbe
    cut = {k: r_ for (k, u), r_ in (rewrite or {}).items() if u == CUT}
    pathbuf = []

    def use(fill, stroke):
        if on_use is None:
            return
        if fill and st.fp and st.fk is not None:
            st.fp = False
            on_use(st.fk, False)
        if stroke and st.sp and st.sk is not None:
            st.sp = False
            on_use(st.sk, True)

    changed = False
    CSI = pikepdf.ContentStreamInstruction
    for ins in instrs:
        if not isinstance(ins, CSI):
            use(True, False)             # Inline-Bild: als Maske mit der Flächenfarbe gemalt (vorsichtig)
            if out is not None:
                out.append(ins)
            continue
        op = str(ins.operator)
        ops = ins.operands
        csh = False
        if conv:
            if op == "m":
                psubs.append(False)
            elif op == "re":
                psubs.append(True)
            elif op == "h" and psubs:
                psubs[-1] = True
            elif op in _PAINT or op == "n":
                if (op in _PAINT and op not in ("f", "F", "f*") and psubs and st.sk is not None
                        and (st.sk, "s") in conv and all(psubs[:-1]) and (psubs[-1] or op in ("s", "b", "b*"))):
                    csh = True
                psubs = []
        if on_use is not None:
            if op in ("f", "F", "f*"):
                use(True, False)
            elif op in ("S", "s"):
                use(False, True)
            elif op in ("B", "B*", "b", "b*"):
                use(True, True)
            elif op in _TEXT_SHOW:
                use(st.tr in (0, 2, 4, 6), st.tr in (1, 2, 5, 6))
            elif op == "Do" and on_do is not None and ops:
                on_do(ops[0], st, use)
        if cut:
            if op in _PATH_OPS:
                pathbuf.append(ins)          # Pfad zurückhalten, bis der Malbefehl bekannt ist
                continue
            if pathbuf:
                if op in _FILL_TO_BOTH and st.fk in cut and not st.fh:
                    # Fläche + Schneidekontur auf derselben Bahn (ohne Abstand), Zustand per q/Q gekapselt
                    out.append(CSI([], pikepdf.Operator("q")))
                    out.extend(_cut_setup(cut[st.fk]))
                    out.extend(pathbuf)
                    out.append(CSI([], pikepdf.Operator(_FILL_TO_BOTH[op])))
                    out.append(CSI([], pikepdf.Operator("Q")))
                    pathbuf = []
                    changed = True
                    if stats is not None:
                        stats["cut"] = stats.get("cut", 0) + 1
                    continue
                out.extend(pathbuf)
                pathbuf = []
            if op in _TEXT_SHOW and st.tr == 0 and st.fk in cut and not st.fh:
                # Text: gefüllt + Kontur (Tr 2), danach Konturzustand wiederherstellen
                out.extend(_cut_setup(cut[st.fk]))
                out.append(CSI([2], pikepdf.Operator("Tr")))
                out.append(ins)
                out.append(CSI([0], pikepdf.Operator("Tr")))
                out.extend(st.sci or (CSI([0], pikepdf.Operator("G")),))
                out.append(st.lw if st.lw is not None else CSI([1], pikepdf.Operator("w")))
                if st.ld is not None:
                    out.append(st.ld)
                changed = True
                if stats is not None:
                    stats["cut"] = stats.get("cut", 0) + 1
                continue
        if op == "w":
            st.lw = ins
        elif op == "d":
            st.ld = ins
        if op == "q":
            stack.append(st.copy())
        elif op == "Q":
            if stack:
                st = stack.pop()
        elif op in _DEV_OPS:
            space, stroke = _DEV_OPS[op]
            v = _vals(ops, _NCOMP[space])
            key = (space, v) if v is not None else None
            if key is not None:
                on_color(key, stroke)
            _key(st, stroke, key)
            name = pikepdf.Name(_DEV_NAME[space])
            rk = _rk(key, stroke)
            _hidden(st, stroke, rk is not None and rk in hide)
            if rewrite is not None and rk is not None and rk in rewrite:
                so = _spot_ops(rewrite[rk], stroke)
                out.extend(so)
                if stroke:
                    st.sci = tuple(so)
                changed = True
                _set(st, stroke, space, name, True)
                continue
            if stroke:
                st.sci = (ins,)
            _set(st, stroke, space, name, False)
        elif op in ("cs", "CS"):
            stroke = op == "CS"
            nm = ops[0] if ops else None
            _set(st, stroke, r.space(nm) if nm is not None else None, nm, False)
            _hidden(st, stroke, False)
            _key(st, stroke, None)
            if stroke:
                st.sci = (ins,)
        elif op in _SC_OPS:
            stroke = _SC_OPS[op]
            space = st.ss if stroke else st.fs
            emitted_spot = st.se if stroke else st.fe
            key = None
            if space is not None and not (ops and isinstance(ops[-1], pikepdf.Name)):
                v = _vals(ops, ncomp(space))
                if v is not None:
                    key = (space, ()) if is_spot(space) else (space, v)
            if key is not None:
                on_color(key, stroke)
            _key(st, stroke, key)
            rk = _rk(key, stroke)
            _hidden(st, stroke, rk is not None and rk in hide)
            if rewrite is not None:
                if rk is not None and rk in rewrite:
                    # vorhandene Spotfarbe: Tonwert bleibt, sonst Vollton der neuen Spotfarbe
                    tint = ops[0] if is_spot(space) and ops else 1
                    so = _spot_ops(rewrite[rk], stroke, tint)
                    out.extend(so)
                    if stroke:
                        st.sci = tuple(so)
                    changed = True
                    _set_emit(st, stroke, True)
                    continue
                if emitted_spot:
                    # ursprünglichen Farbraum wiederherstellen, bevor sein Farbwert folgt
                    nm = st.sn if stroke else st.fn
                    out.append(CSI([nm], pikepdf.Operator("CS" if stroke else "cs")))
                    _set_emit(st, stroke, False)
                    if stroke:
                        st.sci = (CSI([nm], pikepdf.Operator("CS")),)
            if stroke:
                st.sci = tuple(c for c in st.sci if str(c.operator) == "CS")[:1] + (ins,)
        elif op == "Tr":
            try:
                st.tr = int(ops[0])
            except Exception:
                pass
        elif out is not None and op in _PAINT and (st.fh or st.sh or csh):
            sh_eff = st.sh or csh
            alt = _PAINT[op][2 if (st.fh and sh_eff) else (0 if st.fh else 1)]
            if alt is not None:
                for o in alt.split():
                    out.append(CSI([], pikepdf.Operator(o)))
                changed = True
                if csh and stats is not None:
                    stats["conv"] = stats.get("conv", 0) + 1
                continue
        elif out is not None and op in _TEXT_SHOW and (st.fh or st.sh):
            mode = st.tr
            uses_f = mode in (0, 2, 4, 6)
            uses_s = mode in (1, 2, 5, 6)
            f_ok = uses_f and not st.fh
            s_ok = uses_s and not st.sh
            if (uses_f and st.fh) or (uses_s and st.sh):
                clip = mode >= 4
                if f_ok and s_ok:
                    new = mode
                elif f_ok:
                    new = 4 if clip else 0
                elif s_ok:
                    new = 5 if clip else 1
                else:
                    new = 7 if clip else 3
                if new != mode:
                    out.append(CSI([new], pikepdf.Operator("Tr")))
                    out.append(ins)
                    out.append(CSI([mode], pikepdf.Operator("Tr")))
                    changed = True
                    continue
        if out is not None:
            out.append(ins)
    if out is not None and pathbuf:
        out.extend(pathbuf)
    return (out, changed) if rewrite is not None else None


def _key(st, stroke, key):
    if stroke:
        st.sk, st.sp = key, key is not None
    else:
        st.fk, st.fp = key, key is not None


def _set(st, stroke, space, name, emitted):
    if stroke:
        st.ss, st.sn, st.se = space, name, emitted
    else:
        st.fs, st.fn, st.fe = space, name, emitted


def _set_emit(st, stroke, emitted):
    if stroke:
        st.se = emitted
    else:
        st.fe = emitted


def _spot_ops(resname, stroke, tint=1):
    CSI = pikepdf.ContentStreamInstruction
    return [CSI([pikepdf.Name(resname)], pikepdf.Operator("CS" if stroke else "cs")),
            CSI([tint], pikepdf.Operator("SCN" if stroke else "scn"))]


def _page_resources(page):
    node, k = page.obj, 0
    while node is not None and k < 50:
        if "/Resources" in node:
            return node.get("/Resources")
        node = node.get("/Parent")
        k += 1
    return None


def _forms(res):
    """Form-XObjects eines Resources-Dictionarys: [(Objektnummer, Stream)]."""
    out = []
    if not isinstance(res, pikepdf.Dictionary):
        return out
    xd = res.get("/XObject")
    if not isinstance(xd, pikepdf.Dictionary):
        return out
    for k in list(xd.keys()):
        x = xd[k]
        try:
            if str(x.get("/Subtype")) == "/Form" and x.objgen[0]:
                out.append((x.objgen[0], x))
        except Exception:
            continue
    return out


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------
class ColorUse:
    __slots__ = ("count", "fill", "stroke", "other", "pages", "fpages", "spages")

    def __init__(self):
        self.count = 0
        self.fill = 0
        self.stroke = 0
        self.other = 0              # Bilder/Verläufe (nur bei vorhandenen Spotfarben)
        self.pages = set()          # Seitennummern (Positionen in PrimeView)
        self.fpages = set()         # … mit Fläche/Text (bzw. Bild/Verlauf)
        self.spages = set()         # … mit Kontur


def icc_description(data):
    """Profilbeschreibung (Tag „desc“, Typ desc oder mluc) aus ICC-Daten oder ""."""
    import struct
    try:
        n = struct.unpack(">I", data[128:132])[0]
        for i in range(min(n, 200)):
            sig, off, size = struct.unpack(">4sII", data[132 + 12 * i:144 + 12 * i])
            if sig != b"desc":
                continue
            typ = data[off:off + 4]
            if typ == b"desc":
                ln = struct.unpack(">I", data[off + 8:off + 12])[0]
                return data[off + 12:off + 12 + ln].split(b"\0")[0].decode("latin-1").strip()
            if typ == b"mluc":
                cnt = struct.unpack(">I", data[off + 8:off + 12])[0]
                if cnt:
                    ln, o2 = struct.unpack(">II", data[off + 20:off + 28])
                    return data[off + o2:off + o2 + ln].decode("utf-16-be", "replace").strip("\0 ")
            return ""
    except Exception:
        pass
    return ""


class SourceScan:
    """Farben einer Quelldatei: je Seite (inkl. Form-XObjects) und je Form."""

    def __init__(self):
        self.page_colors = {}       # Seite -> {key: [Fläche, Kontur, Bild/Verlauf]}
        self.form_keys = {}         # Form-Objektnummer -> set(keys)
        self.page_forms = {}        # Seite -> set(Form-Objektnummern, auch verschachtelt)
        self.spots = {}             # vorhandene Spotfarben: Name -> (Alt.-Farbraum, Vollton)
        self.icc_desc = {}          # ICC-Objektnummer -> Profilbeschreibung
        self.icc_hash = {}          # ICC-Objektnummer -> Prüfsumme der Profildaten (244: gleiche Profile zusammenfassen)


def _note_icc(res, sc):
    """Profilbeschreibungen der ICCBased-Farbräume eines Resources-Dictionarys merken."""
    if not isinstance(res, pikepdf.Dictionary):
        return
    try:
        csd = res.get("/ColorSpace")
        if not isinstance(csd, pikepdf.Dictionary):
            return
        for k in list(csd.keys()):
            cs = csd[k]
            if isinstance(cs, pikepdf.Array) and len(cs) >= 2 and str(cs[0]) == "/ICCBased":
                num = cs[1].objgen[0]
                if num and num not in sc.icc_desc:
                    try:
                        data = cs[1].read_bytes()
                        sc.icc_desc[num] = icc_description(data)
                        import hashlib
                        getattr(sc, "icc_hash", {})[num] = hashlib.sha1(data).hexdigest()
                    except Exception:
                        sc.icc_desc[num] = ""
    except Exception:
        pass


def _res_spots(res, sc, cols):
    """Spotfarben eines Resources-Dictionarys erfassen (Definition für die Anzeige) und in
    Verläufen/Bildern verwendete als „Bild/Verlauf“ zählen."""
    if not isinstance(res, pikepdf.Dictionary):
        return

    def note(cs, used):
        name = spot_name_of(cs)
        if name is None:
            return
        if name not in sc.spots:
            sc.spots[name] = spot_alt_info(cs)
        if used:
            c = cols.setdefault(spot_key(name), [0, 0, 0])
            c[2] += 1
    try:
        csd = res.get("/ColorSpace")
        if isinstance(csd, pikepdf.Dictionary):
            for k in list(csd.keys()):
                note(csd[k], False)
        shd = res.get("/Shading")
        if isinstance(shd, pikepdf.Dictionary):
            for k in list(shd.keys()):
                note(shd[k].get("/ColorSpace"), True)
        pd = res.get("/Pattern")
        if isinstance(pd, pikepdf.Dictionary):
            for k in list(pd.keys()):
                sh = pd[k].get("/Shading")
                if sh is not None:
                    note(sh.get("/ColorSpace"), True)
        xd = res.get("/XObject")
        if isinstance(xd, pikepdf.Dictionary):
            for k in list(xd.keys()):
                x = xd[k]
                if str(x.get("/Subtype")) == "/Image":
                    note(x.get("/ColorSpace"), True)
    except Exception:
        pass


def scan_source(path, indices=None, progress=None):
    """Alle Vektorfarben einer PDF lesen (optional nur bestimmte Seiten)."""
    sc = SourceScan()
    with pikepdf.open(path) as pdf:
        pages = list(range(len(pdf.pages))) if indices is None else sorted(set(indices))
        form_cache = {}             # Objektnummer -> ({key: [f, s]}, set(verschachtelte Formen))
        form_inh = {}               # Objektnummer -> [malt mit geerbter Fläche, … Kontur] (inkl. Unterformen)

        def make_cb(cols, res, depth, inh=None):
            """Zähler: eine Farbangabe zählt erst, wenn damit gemalt wird."""
            def on(key, stroke):
                cols.setdefault(key, [0, 0, 0])          # Schlüssel bekannt (auch ohne Verwendung)

            def on_use(key, stroke):
                if key == INHERIT:
                    if inh is not None:
                        inh[1 if stroke else 0] = True
                    return
                cols.setdefault(key, [0, 0, 0])[1 if stroke else 0] += 1

            def on_do(name, st, use):
                xd = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
                x = xd.get(name) if isinstance(xd, pikepdf.Dictionary) else None
                if x is None:
                    return
                try:
                    sub = str(x.get("/Subtype"))
                    if sub == "/Image":
                        if bool(x.get("/ImageMask", False)):
                            use(True, False)             # Bildmaske wird mit der Flächenfarbe gemalt
                        return
                    if sub != "/Form" or not x.objgen[0] or depth >= 12:
                        return
                    scan_form(x.objgen[0], x, depth + 1)
                    fi = form_inh.get(x.objgen[0], [False, False])
                    use(fi[0], fi[1])
                except Exception:
                    pass
            return on, on_use, on_do

        def scan_form(num, form, depth):
            if num in form_cache:
                return form_cache[num]
            form_cache[num] = ({}, set())          # gegen Rekursion
            cols = {}
            subs = set()
            res = form.get("/Resources")
            try:
                instrs = pikepdf.parse_content_stream(form)
            except Exception:
                instrs = []

            inh = [False, False]
            form_inh[num] = inh
            on, on_use, on_do = make_cb(cols, res, depth, inh)
            _walk(instrs, res, on, on_use=on_use, on_do=on_do, inherit=True)
            _res_spots(res, sc, cols)
            _note_icc(res, sc)
            if depth < 12:
                for n2, f2 in _forms(res):
                    c2, s2 = scan_form(n2, f2, depth + 1)
                    subs.add(n2)
                    subs |= s2
            form_cache[num] = (cols, subs)
            sc.form_keys[num] = set(cols)
            return form_cache[num]

        for k, i in enumerate(pages):
            if progress and k % 10 == 0:
                progress(k, len(pages))
            try:
                page = pdf.pages[i]
            except Exception:
                continue
            res = _page_resources(page)
            cols = {}

            on, on_use, on_do = make_cb(cols, res, 0)
            try:
                _walk(pikepdf.parse_content_stream(page), res, on, on_use=on_use, on_do=on_do)
            except Exception:
                pass
            _res_spots(res, sc, cols)
            _note_icc(res, sc)
            forms = set()
            for num, form in _forms(res):
                fc, subs = scan_form(num, form, 1)
                forms.add(num)
                forms |= subs
            for num in forms:
                for key, cnt in form_cache.get(num, ({}, set()))[0].items():
                    c = cols.setdefault(key, [0, 0, 0])
                    for j in range(3):
                        c[j] += cnt[j]
            sc.page_colors[i] = cols
            sc.page_forms[i] = forms
    return sc


# ---------------------------------------------------------------------------
# Schreiben
# ---------------------------------------------------------------------------
def _white(space):
    n = ncomp(space)
    if space == "CMYK" or (isinstance(space, tuple) and n == 4):
        return [0] * n
    return [1] * n


def _spot_space(pdf, name, key, icc_arrays, lab=None, spot_arrays=None):
    space, vals = key
    if lab is None and is_spot(space):
        # vorhandene Spotfarbe (Kontur getrennt): Alternativfarbe und Funktion übernehmen
        orig = (spot_arrays or {}).get(space[1])
        if orig is not None:
            alt, fn = orig[2], orig[3]
        else:
            alt = pikepdf.Name("/DeviceCMYK")
            fn = pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[0, 0, 0, 0],
                                    C1=[0, 0, 0, 1], N=1)
        return pdf.make_indirect(pikepdf.Array([pikepdf.Name("/Separation"),
                                                pikepdf.Name("/" + name), alt, fn]))
    if lab is not None:
        alt = pikepdf.Array([pikepdf.Name("/Lab"), pikepdf.Dictionary(
            WhitePoint=[0.9642, 1.0, 0.8249], Range=[-128, 127, -128, 127])])
        fn = pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[100.0, 0.0, 0.0],
                                C1=[round(float(v), 3) for v in lab], N=1)
        return pdf.make_indirect(pikepdf.Array([pikepdf.Name("/Separation"),
                                                pikepdf.Name("/" + name), alt, fn]))
    if isinstance(space, tuple):
        alt = icc_arrays.get(space[1])
        if alt is None:
            try:
                alt = pikepdf.Array([pikepdf.Name("/ICCBased"), pdf.get_object((space[1], 0))])
            except Exception:
                alt = pikepdf.Name(_DEV_NAME.get({1: "G", 3: "RGB", 4: "CMYK"}[space[2]]))
    else:
        alt = pikepdf.Name(_DEV_NAME[space])
    fn = pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=_white(space),
                            C1=[float(v) for v in vals], N=1)
    return pdf.make_indirect(pikepdf.Array([pikepdf.Name("/Separation"),
                                            pikepdf.Name("/" + name), alt, fn]))


def _rule_name(v):
    return v[0] if isinstance(v, tuple) else v


def rule_specs(rules):
    """284: Methode je Farbregel für Weiß/Lack – Wert (Name, Lab, spec, Spread mm) → {(Schlüssel, Funktion): (spec,
    Spread mm)}; ohne Methode (Shape 100 %, 0 mm) kein Eintrag."""
    from . import finishgen
    out = {}
    for (key, use), v in (rules or {}).items():
        if use in (GLOSS, WHITE) and isinstance(v, tuple) and len(v) > 2 and (finishgen.is_spec(v[2]) or
                                                                              (len(v) > 3 and v[3])):
            sp = v[2] if finishgen.is_spec(v[2]) else ("M", "shape", 100, 10, "sel")
            out[(key, use)] = (sp, float(v[3]) if len(v) > 3 and v[3] else 0.0)
    return out


def conv_rules(rules):
    """Farbregeln, die Konturen in eine Schneide-Spotfarbe setzen (seit 1.8.38: Umwandeln statt Umfärben):
    {Farbschlüssel: ((Name, Lab), Verwendung)} – Verwendung „s“ (Kontur) bzw. „a“ (alle)."""
    from .outline import finish_kind, is_cut_name
    out = {}
    for (key, use), v in rules.items():
        if use not in ("s", "a") or v is None:
            continue
        name = _rule_name(v)
        if name == HIDE or not is_cut_name(name) or finish_kind(name) is not None:
            continue
        if use == "a" and key in out:
            continue                    # eigene Regel für die Kontur hat Vorrang
        out[key] = (v if isinstance(v, tuple) else (v, None), use)
    return out


def scol_matches(col, key):
    """Farbe eines Objekts aus `objsel` (Vergleichsschlüssel) gleich dem Farbschlüssel einer Quelle aus `recolor`?"""
    if col is None:
        return False
    try:
        fam, vals = col
        space, kv = key
        if is_spot(space):
            if isinstance(fam, tuple) and fam and fam[0] == "Sep":
                return str(fam[1]).lstrip("/") == space[1]
            if isinstance(fam, tuple) and fam and fam[0] == "DevN" and len(fam[1]) == 1:
                return str(fam[1][0]).lstrip("/") == space[1]
            return False
        if isinstance(space, tuple):                     # ICC: ("ICC", Objekt, N) – objsel kennt nur N
            if not (isinstance(fam, tuple) and fam and fam[0] == "ICC" and int(fam[1]) == int(space[2])):
                return False
        else:
            names = {"G": ("gray", "/DeviceGray"), "RGB": ("rgb", "/DeviceRGB"), "CMYK": ("cmyk", "/DeviceCMYK")}[space]
            f = fam if isinstance(fam, str) else (fam[0] if isinstance(fam, tuple) and fam else None)
            if f not in names:
                return False
        vs = tuple(round(float(v), 4) for v in vals)
        return len(vs) == len(kv) and all(abs(a - b) <= 1e-4 for a, b in zip(vs, kv))
    except Exception:
        return False


def conv_shapes(src_path, page, keys):
    """Flächen innerhalb der geschlossenen Konturen der Farben `keys` auf einer Seite (Originalquelle): eine Fläche je
    Objekt mit nur geschlossenen Teilpfaden (umgewandelte Buchstaben ausgenommen), vereinigt. None = keine."""
    from shapely.ops import unary_union
    from . import objsel
    po = objsel.page_objects(src_path, page, raw=True)
    gs = []
    for o in po.objs:
        if (not o.visible or o.kind not in ("stroke", "both") or o.word is not None or not o.subs
                or not all(sb[3] for sb in o.subs)):
            continue
        if not any(scol_matches(o.scol, k) for k in keys):
            continue
        g = objsel.cut_region(o)
        if g is not None and not g.is_empty:
            gs.append(g)
    if not gs:
        return None
    try:
        return unary_union(gs)
    except Exception:
        return gs[0]


def conv_curves(src_path, page, keys):
    """Wie conv_shapes, aber je Objekt (Fläche, Bézier-Teilpfade in Seitenkoordinaten, False) – für die Ausgabe der
    umgewandelten Konturen als Kurven (Punkt 263). None, wenn die Pfade nicht ermittelt werden können."""
    from . import objsel, vecedit
    po = objsel.page_objects(src_path, page, raw=True)
    want = []
    for o in po.objs:
        if (not o.visible or o.kind not in ("stroke", "both") or o.word is not None or not o.subs
                or not all(sb[3] for sb in o.subs)):
            continue
        if not any(scol_matches(o.scol, k) for k in keys):
            continue
        g = objsel.cut_region(o)
        if g is not None and not g.is_empty:
            want.append((o.idx, g))
    if not want:
        return None
    _src, one, _n = objsel.prepared_page(src_path, page)
    pg = vecedit.Page(one, objsel.raw_cached(src_path, page))
    out = []
    for i, g in want:
        try:
            subs = vecedit.object_subpaths(pg, i)
        except Exception:
            return None
        for sb in subs:
            sb["closed"] = True
        out.append((g, subs, False))
    return out


def curve_ops(subs, open_=False):
    """Bézier-Teilpfade → Pfadbefehle ohne Malbefehl (geschlossen mit h, offene Linien ohne)."""
    from . import vecedit
    return vecedit.to_ops(subs, closed_all=not open_)


def split_rules(rules):
    """{(key, use): Wert} -> {key: {"f": Wert|None, "s": Wert|None}} – „a“ gilt für beide,
    eine Regel für eine einzelne Verwendung hat Vorrang."""
    per = {}
    for (key, use), v in rules.items():
        if use == "a":
            per.setdefault(key, {"f": None, "s": None}).update(f=v, s=v)
    for (key, use), v in rules.items():
        if use in ("f", "s"):
            per.setdefault(key, {"f": None, "s": None})[use] = v
    return per


def _spot_usage(scan, key):
    """(Fläche/Text + Bild/Verlauf, Kontur) einer vorhandenen Spotfarbe in der Quelle."""
    fl = st = 0
    for cols in scan.page_colors.values():
        c = cols.get(key)
        if c:
            fl += c[0] + (c[2] if len(c) > 2 else 0)
            st += c[1]
    return fl, st


def plan_rules(rules, scan):
    """Regeln einer Quelle aufteilen: (content, hides, renames).
    content: {(key, "f"/"s"): (Name, Lab)} – Farbangaben im Inhalt durch neue Spotfarbe ersetzen,
    hides: {(key, "f"/"s")} – nicht drucken, renames: {spot_key: (Name, Lab)} – umbenennen."""
    content, hides, renames = {}, set(), {}

    def norm(v):
        return (v[0], v[1] if len(v) > 1 else None) if isinstance(v, tuple) else (v, None)
    for key, d in split_rules(rules).items():
        f, s = d["f"], d["s"]
        fh = f is not None and _rule_name(f) == HIDE
        sh = s is not None and _rule_name(s) == HIDE
        if fh:
            hides.add((key, "f"))
        if sh:
            hides.add((key, "s"))
        if not is_spot_key(key):
            if f is not None and not fh:
                content[(key, "f")] = norm(f)
            if s is not None and not sh:
                content[(key, "s")] = norm(s)
            continue
        # vorhandene Spotfarbe: möglichst umbenennen (wirkt überall, auch in Bildern/Verläufen)
        F = None if (f is None or fh) else norm(f)
        S = None if (s is None or sh) else norm(s)
        if sh:
            S = F                   # ausgeblendete Kontur: egal, wie sie heißt
        fl, st = _spot_usage(scan, key)
        if st == 0 or fl == 0 or F == S:
            v = F if st == 0 else (S if fl == 0 else F)
            if v is not None:
                renames[key] = v
        else:
            # Fläche und Kontur verschieden: Fläche (und Bilder/Verläufe) per Umbenennen, die
            # Kontur bekommt im Inhalt einen eigenen Separation-Farbraum
            if F is not None:
                renames[key] = F
            content[(key, "s")] = S if S is not None else (key[0][1], None)
    # Schneidekontur: unabhängig von der Zuordnung der Fläche (Schlüssel = ursprüngliche Farbe)
    for (key, use), v in rules.items():
        if use in SHAPE_USES and v is not None and _rule_name(v) != HIDE:
            content[(key, use)] = norm(v)
    return content, hides, renames


_KEEP_OPS = {"q", "Q", "cm", "m", "l", "c", "v", "y", "h", "re", "W", "W*", "n"}
_PAINT_OPS = {"f", "F", "f*", "B", "B*", "b", "b*", "S", "s"}


_FILL_KEEP = {"f": "f", "F": "f", "f*": "f*", "B": "f", "B*": "f*", "b": "f", "b*": "f*"}


def _contour_ops(instrs, fill=False):
    """Aus einem (von cutprep neu aufgebauten) Seiteninhalt nur die Bahnen übernehmen und als
    geschlossene Konturen zeichnen – mit fill=True stattdessen als Flächen füllen (Füllregel wie im
    aufbereiteten Inhalt). Rückgabe (Anweisungen, Anzahl Objekte)."""
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out, n, open_sub, has_path = [], 0, False, False
    for ins in instrs:
        if isinstance(ins, pikepdf.ContentStreamInlineImage):
            continue
        op = str(ins.operator)
        if op in _PAINT_OPS:
            if has_path:
                if fill:
                    if op in _FILL_KEEP:
                        out.append(CSI([], OP(_FILL_KEEP[op])))
                        n += 1
                    else:
                        out.append(CSI([], OP("n")))
                else:
                    if open_sub:
                        out.append(CSI([], OP("h")))
                    out.append(CSI([], OP("S")))
                    n += 1
            open_sub = has_path = False
            continue
        if op not in _KEEP_OPS:
            continue
        if op == "m":
            if open_sub:
                out.append(CSI([], OP("h")))
            open_sub = has_path = True
        elif op == "re":
            has_path = True
        elif op == "h":
            open_sub = False
        elif op == "n":
            open_sub = has_path = False
        out.append(ins)
    return out, n


CUT_TOL = 0.02          # wie corel.COLOR_TOL: fast gleiche Farben zählen als dieselbe Farbe


def near_color(a, b, tol=CUT_TOL):
    """Gleiche Farbe im Sinn des Verschmelzens: gleiche Art (Kanalzahl), Abweichung ≤ tol je Kanal."""
    if a == b:
        return True
    if is_spot_key(a) or is_spot_key(b):
        return False
    try:
        if ncomp(a[0]) != ncomp(b[0]) or len(a[1]) != len(b[1]):
            return False
        return max((abs(x - y) for x, y in zip(a[1], b[1])), default=0.0) <= tol
    except Exception:
        return False


def _scan_keys(scan):
    keys = set()
    for cols in scan.page_colors.values():
        keys.update(cols)
    for ks in scan.form_keys.values():
        keys.update(ks)
    return keys


GROUP_NAME = "PVForm"            # Hilfsfarbe: alle Farben einer Gruppe werden vor dem Verschmelzen gleich gefärbt


_WELD_MEMO = {}
BLEED_STATS = {}                # Anzeige-Datei -> {Seite: verlängerte Objekte} (Rückmeldung zur Überfüllung)
BLEED_IMG = {}                  # Anzeige-Datei -> {Seite: davon überfüllte Bilder} (seit 1.8.37)
BLEED_OUT = {}                  # Anzeige-Datei -> {Seite: Überfüllung ragt über die MediaBox} (seit 1.8.37)
BLEED_BOUNDS = {}               # Anzeige-Datei -> {Seite: Hüllrechteck der Überfüllung (x0, y0, x1, y1)} (seit 1.9.10)
GROWN = {}                      # Anzeige-Datei -> {Seite: Erweiterung der Seite in mm} (Boxen schon in der Anzeige, 1.9.12)
SEL_MIXED = {}                  # 288: Anzeige-Datei -> {Seiten, auf denen eine Kontur der Objektauswahl mit einer aus einer
                                # Farbregel verschmolzen ist} – dort kein Wiederherstellen nach dem Öffnen
SEL_TAG = "/PVsel"              # 288: Block einer Schneidekontur der Objektauswahl (beim Öffnen entfernt und neu berechnet)
SEL_TAGS = {"c": "/PVsel", "w": "/PVselW", "g": "/PVselG"}    # 289: auch Weiß/Lack der Objektauswahl


def _box(obj, key):
    v = obj.get(key)
    if v is None:
        return None
    try:
        a = [float(t) for t in v]
        return [min(a[0], a[2]), min(a[1], a[3]), max(a[0], a[2]), max(a[1], a[3])]
    except Exception:
        return None


def grow_boxes(page, bx, tol=0.5):
    """MediaBox/CropBox/BleedBox einer Seite um das Rechteck bx (Überfüllung, PDF-Koordinaten) erweitern, TrimBox bleibt
    das Endformat (fehlt sie, wird sie aus der bisherigen Crop- bzw. MediaBox gesetzt) – Punkt 129. Die Boxen wachsen nur
    nach außen, Koordinaten des Inhalts bleiben. Rückgabe: größte Erweiterung in mm (0 = nichts geändert).
    Seit 1.9.12 schon in der Anzeige-Kopie (Punkt 134), damit „Media“ den Beschnitt samt Trim-Linie zeigt."""
    import math
    mb = _box(page, "/MediaBox")
    if mb is None:
        return 0.0
    cb = _box(page, "/CropBox")
    nb = [min(mb[0], bx[0] - tol), min(mb[1], bx[1] - tol), max(mb[2], bx[2] + tol), max(mb[3], bx[3] + tol)]
    nb = [math.floor(nb[0] * 100) / 100, math.floor(nb[1] * 100) / 100, math.ceil(nb[2] * 100) / 100,
          math.ceil(nb[3] * 100) / 100]
    grow = max(mb[0] - nb[0], mb[1] - nb[1], nb[2] - mb[2], nb[3] - mb[3])
    if grow <= tol + 0.01:
        return 0.0
    if _box(page, "/TrimBox") is None:
        page["/TrimBox"] = pikepdf.Array([round(v, 4) for v in (cb or mb)])
    page["/MediaBox"] = pikepdf.Array(nb)
    if cb is None or all(abs(a - b) < 0.01 for a, b in zip(cb, mb)):
        page["/CropBox"] = pikepdf.Array(nb)
    else:                                      # eigene CropBox: nur so weit nötig mitwachsen
        page["/CropBox"] = pikepdf.Array([min(cb[0], nb[0] if bx[0] < cb[0] else cb[0]),
                                          min(cb[1], nb[1] if bx[1] < cb[1] else cb[1]),
                                          max(cb[2], nb[2] if bx[2] > cb[2] else cb[2]),
                                          max(cb[3], nb[3] if bx[3] > cb[3] else cb[3])])
    page["/BleedBox"] = pikepdf.Array(nb)
    return grow * 25.4 / 72.0


def _welded_memo(src_path, keys, scan):
    """_welded_shapes mit Zwischenspeicher je Datei (Änderungszeit) und Farbmenge – die Formen hängen nur von der
    Datei und den Farben ab; auch die Treffer auf Konturen aus Farbregeln (rule_cut_shapes) nutzen sie."""
    try:
        st = os.stat(src_path)
        mk = (os.path.abspath(src_path), st.st_mtime, st.st_size, frozenset(keys))
    except OSError:
        return _welded_shapes(src_path, keys, scan)
    if mk not in _WELD_MEMO:
        if len(_WELD_MEMO) > 40:
            _WELD_MEMO.clear()
        _WELD_MEMO[mk] = _welded_shapes(src_path, keys, scan)
    return _WELD_MEMO[mk]


def rule_cut_shapes(src_path, rules, scan, page):
    """Schneidekonturen aus Farbregeln auf einer Seite (ohne Ausnahmen): [(Regel-Schlüssel der Quelle [(Farbe, "c")],
    (Name, Lab), Fläche innerhalb der Kontur)]."""
    from . import objsel
    content, _h, _r = plan_rules(rules, scan)
    groups = {}
    for (k, u), tgt in content.items():
        if u == CUT:
            groups.setdefault(repr(tgt), (tgt, []))[1].append(k)
    out = []
    cv = {}
    for k, (tgt, u) in conv_rules(rules).items():
        cv.setdefault(repr(tgt), (tgt, []))[1].append((k, u))
    for tgt, ku in cv.values():
        if not any(scan.page_colors.get(page, {}).get(k, [0, 0])[1] for k, _u in ku):
            continue
        g = conv_shapes(src_path, page, [k for k, _u in ku])
        if g is not None:
            out.append((ku, tgt, g))
    for tgt, keys in groups.values():
        w = _welded_memo(src_path, keys, scan)
        if not w or page not in w:
            continue
        ops, n = _combined_ops(w[page], fill=False)
        if not n:
            continue
        g = objsel.geom_from_ops(ops, eo=True)
        if g is not None and not g.is_empty:
            out.append(([(k, CUT) for k in keys], tgt, g))
    return out


def _welded_shapes(src_path, keys, scan):
    """Verschmolzene Form aller Objekte der Farben `keys` (und fast gleicher Farben) je Seite:
    {Seitenindex: Anweisungen des aufbereiteten Seiteninhalts}.
    Erst verschmelzen, dann Kontur/Fläche: alle anderen Farben werden ausgeblendet, die Farben der Gruppe
    auf eine gemeinsame Hilfsfarbe gesetzt und die Seite wie für CoCut aufbereitet (Text in Kurven, Linien
    in Objekte, alles verschmolzen) – überlappende Formen verschiedener Ausgangsfarben ergeben so EINE Form.
    None, wenn eine Seite nicht aufbereitet werden kann."""
    import tempfile
    from . import corel
    allkeys = _scan_keys(scan)
    group = {k for k in allkeys if any(near_color(k, key) for key in keys)}
    rules = {(k, u): (HIDE, None) for k in allkeys if k not in group for u in ("f", "s")}
    if len(group) > 1:
        for k in group:
            rules[(k, "a")] = (GROUP_NAME, (50.0, 0.0, 0.0))
    d = tempfile.mkdtemp(prefix="pv_kontur_")
    a, b = os.path.join(d, "a.pdf"), os.path.join(d, "b.pdf")
    try:
        rewrite_source(src_path, a, rules, scan, cut_layer=False)
        # ohne Glätten: die Kontur liegt exakt auf der Kante der verschmolzenen Objekte
        info = corel.export(a, b, flatten=False, strokes=True, doubles=False, text=True, weld=True,
                            hidden=False, white=False, smooth=False)
        if any("nicht aufbereitet" in t for t in info):
            return None
        res = {}
        with pikepdf.open(b) as pdf:
            for i, page in enumerate(pdf.pages):
                cols = scan.page_colors.get(i, {})
                if not any(sum(cols[k][:2]) for k in group if k in cols):
                    continue
                res[i] = list(pikepdf.parse_content_stream(page))
        return res
    except Exception:
        return None
    finally:
        for f in (a, b):
            try:
                os.remove(f)
            except OSError:
                pass
        try:
            os.rmdir(d)
        except OSError:
            pass


def _mat_mul(m, n):
    """m danach n (PDF: cm-Matrix m wirkt vor der bisherigen Matrix n)."""
    return (m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3],
            m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
            m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5])


def _sub_area(sub):
    """Vorzeichenbehaftete Fläche eines Teilpfads (Kontrollpolygon) – > 0 = gegen den Uhrzeigersinn."""
    pts = [sub[0]]
    for seg in sub[1]:
        pts.extend(seg[1:])
    a = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2.0


def _sub_reverse(sub):
    start, segs = sub
    pts = [start] + [seg[-1] for seg in segs]          # Anfangspunkt jedes Segments = pts[i]
    out = []
    for i in range(len(segs) - 1, -1, -1):
        seg = segs[i]
        if seg[0] == "l":
            out.append(("l", pts[i]))
        else:
            out.append(("c", seg[2], seg[1], pts[i]))
    return (pts[-1], out)


def _combined_ops(instrs, fill=False):
    """Alle Bahnen eines (von cutprep neu aufgebauten) Seiteninhalts als EIN Pfad: Koordinaten in
    Seitenkoordinaten umgerechnet (q/cm aufgelöst), Beschneidungspfade weggelassen. fill=False: ein
    Pfad aus geschlossenen Teilpfaden mit einem `S` (Schneidekontur); fill=True: ein Pfad mit einem `f`
    (nonzero) – Teilpfade aus `f*`-Objekten (Außenring zuerst, dann Löcher) werden passend orientiert,
    Buchstaben (`f`) bleiben wie sie sind. Rückgabe (Anweisungen, Anzahl Teilpfade)."""
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    ctm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    stack = []
    subs, cur, clip = [], None, False        # subs: Teilpfade des laufenden Pfads
    result = []

    def tp(x, y):
        return (ctm[0] * x + ctm[2] * y + ctm[4], ctm[1] * x + ctm[3] * y + ctm[5])

    def close():
        nonlocal cur
        if cur is not None and cur[1]:
            subs.append(cur)
        cur = None

    for ins in instrs:
        if isinstance(ins, pikepdf.ContentStreamInlineImage):
            continue
        op = str(ins.operator)
        try:
            v = [float(x) for x in ins.operands] if op in ("cm", "m", "l", "c", "v", "y", "re") else None
        except Exception:
            v = None
        if op == "q":
            stack.append(ctm)
        elif op == "Q":
            if stack:
                ctm = stack.pop()
        elif op == "cm" and v and len(v) == 6:
            ctm = _mat_mul(tuple(v), ctm)
        elif op == "m" and v:
            close()
            cur = (tp(v[0], v[1]), [])
        elif op == "l" and v and cur is not None:
            cur[1].append(("l", tp(v[0], v[1])))
        elif op == "c" and v and cur is not None:
            cur[1].append(("c", tp(v[0], v[1]), tp(v[2], v[3]), tp(v[4], v[5])))
        elif op == "v" and v and cur is not None:
            last = cur[1][-1][-1] if cur[1] else cur[0]
            cur[1].append(("c", last, tp(v[0], v[1]), tp(v[2], v[3])))
        elif op == "y" and v and cur is not None:
            e = tp(v[2], v[3])
            cur[1].append(("c", tp(v[0], v[1]), e, e))
        elif op == "re" and v:
            close()
            x, y, w, h = v
            subs.append((tp(x, y), [("l", tp(x + w, y)), ("l", tp(x + w, y + h)), ("l", tp(x, y + h))]))
        elif op == "h":
            close()
        elif op in ("W", "W*"):
            clip = True
        elif op == "n" or op in _PAINT_OPS:
            close()
            if op != "n" and not clip and subs and (not fill or op in _FILL_KEEP):
                if fill and _FILL_KEEP[op] == "f*":
                    # Außenring gegen den Uhrzeigersinn, Löcher im Uhrzeigersinn (für nonzero)
                    for i, sub in enumerate(subs):
                        ccw = _sub_area(sub) > 0
                        if ccw != (i == 0):
                            subs[i] = _sub_reverse(sub)
                result.extend(subs)
            subs, clip = [], False
    out = []

    def num(x):
        return round(x, 3)

    for start, segs in result:
        out.append(CSI([num(start[0]), num(start[1])], OP("m")))
        for seg in segs:
            if seg[0] == "l":
                out.append(CSI([num(seg[1][0]), num(seg[1][1])], OP("l")))
            else:
                out.append(CSI([num(c) for pt in seg[1:] for c in pt], OP("c")))
        out.append(CSI([], OP("h")))
    if out:
        out.append(CSI([], OP("f" if fill else "S")))
    return out, len(result)


MM = 72.0 / 25.4


def _edge_forbid(objs, er, ering, bb):
    """Seitenrand-Überfüllung (258): Bereich außerhalb des Endformats, in dem schon echter Inhalt steht und der deshalb
    nicht überdeckt werden darf. Echt ist ein Teil außerhalb nur, wenn kein darüberliegendes Objekt, das bis an die
    Endformat-Kante reicht, dorthin verlängert würde (Punkt 261, seit 1.15.19): sonst blieb z. B. ein vom Gestalter
    nur für den Hintergrund angelegter Beschnitt stehen und verdeckte die Verlängerung der Objekte darüber (weiße
    Trennlinie, Bildfläche – am Rand lief nur der Hintergrund weiter)."""
    from shapely import affinity
    from shapely.geometry import box as _box
    from shapely.ops import unary_union as _uu
    x0, y0, x1, y1 = er.bounds
    w = 1.0                                         # Streifen innerhalb der Kante, dessen Verlängerung zählt
    sides = (                                       # (Streifen innen, Skalierung (fx, fy), Ursprung)
        (_box(x1 - w, y0, x1, y1), ((w + bb + 1.0) / w, 1.0), (x1 - w, 0.0)),
        (_box(x0, y0, x0 + w, y1), ((w + bb + 1.0) / w, 1.0), (x0 + w, 0.0)),
        (_box(x0, y1 - w, x1, y1), (1.0, (w + bb + 1.0) / w), (0.0, y1 - w)),
        (_box(x0, y0, x1, y0 + w), (1.0, (w + bb + 1.0) / w), (0.0, y0 + w)),
    )
    items = []
    for o_ in objs:
        g = o_.geom
        if g is None or not o_.visible or g.is_empty:
            continue
        try:
            out = g.intersection(ering) if g.intersects(ering) else None
            ext = []
            for band, (fx, fy), org in sides:
                if g.intersects(band):
                    sb = g.intersection(band)
                    if not sb.is_empty and sb.area > 1e-6:
                        ext.append(affinity.scale(sb, xfact=fx, yfact=fy, origin=(org[0], org[1])))
            ext = _uu(ext).intersection(ering) if ext else None
        except Exception:
            continue
        if (out is not None and not out.is_empty) or (ext is not None and not ext.is_empty):
            items.append((out, ext))
    keep = []
    above = None                                    # Verlängerungszonen aller darüberliegenden Objekte
    for out, ext in reversed(items):
        if out is not None and not out.is_empty and out.area > 1e-6:
            try:
                k = out.difference(above) if above is not None else out
            except Exception:
                k = out
            if not k.is_empty:
                keep.append(k)
        if ext is not None and not ext.is_empty:
            try:
                above = ext if above is None else above.union(ext)
            except Exception:
                pass
    return _uu(keep) if keep else None


def rewrite_source(src_path, out_path, rules, scan, progress=None, sel=None, skip=None, bleed=None, cut_layer=True,
                   grow=False, curves=None):
    """Kopie der PDF mit ersetzten Farben schreiben. rules: {(key, use): (Name, Lab)} – mit Lab
    wird der Bibliothekswert Alternativfarbe, mit None der bisherige Farbwert; Name = HIDE:
    nicht drucken. sel: Schneidekontur/Lack/Weiß für ausgewählte Objekte {(Seite, use, Name, Lab,
    Abstand mm): shapely-Fläche in Seitenkoordinaten} – wird mit der Form der Farbregeln derselben
    Funktion und Spotfarbe vereinigt (Schneidekontur mit Abstand: eigene Kontur).
    skip: {Seite: Regel-Schlüssel (Farbe, "c")} – Schneidekonturen aus Farbregeln, die auf dieser Seite nicht gelten
    (in eine Zuweisung der Objektauswahl umgewandelt bzw. entfernt). bleed: {Seite: mm oder (mm, Form)} – Überfüllung
    für Objekte an Schneidekonturen ohne Abstand (siehe bleed.py; Form „edges“ | „round“).
    Seiten mit Ergänzungen bekommen Ebenen (layers.py): Druck = ursprünglicher Inhalt, Überfüllung, Weiß, Lack;
    die Schneidekontur steht ohne Ebene in `/PVcut BMC … EMC`.
    curves (seit 1.16.0, Punkt 263/259): {sel-Schlüssel: [(Fläche, Teilpfade, offen)]} – Schneidekonturen ohne Abstand
    werden mit diesen Bézierkurven geschrieben statt als Linienzug (offene Linien = Flex-cut-Linien, nur so).
    Gibt die Anzahl ersetzter Farbangaben zurück."""
    total = 0
    skip = skip or {}
    curves = dict(curves or {})
    bleed = bleed or {}
    content, hides, renames = plan_rules(rules, scan)
    # Schneidelinien der Datei in die Ebene „Schnittkontur + Überfüllung“ (Punkt 103): im Inhalt nicht mehr malen,
    # Kopie obenauf (cutlayer.py) – nicht bei umgewandelten bzw. ausgeblendeten Spotfarben
    from . import cutlayer as _cutlayer
    cl_names = _cutlayer.names_in_scan(scan, set(conv_rules(rules)) | {k for k, _u in hides}) if cut_layer else set()
    cl_keys = {spot_key(n) for n in cl_names}
    hides = set(hides) | {(k, "s") for k in cl_keys}
    # Schneidekontur: Kontur um die verschmolzenen Flächen je Farbe (oben auf der Seite); nur wenn das
    # nicht geht, je Objekt direkt im Inhalt (inline)
    # Schneidekontur / Lack / Weiß: je Funktion und Spotfarbe EIN kombiniertes Objekt je Seite – alle
    # zugeordneten Farben werden gemeinsam verschmolzen (überlappende Formen = eine gemeinsame Form)
    welded, inline = {}, set()             # welded: {(key, use): {Seite: (Anweisungen, n)}}
    groups = {}
    rspecs = rule_specs(rules)              # 284: Weiß/Lack mit Methode aus Farbregeln
    for (k, u), tgt in content.items():
        if u in SHAPE_USES:
            groups.setdefault((u, repr(tgt), rspecs.get((k, u))), []).append(k)
    shape_cache = {}
    color_parts = {}                       # 280: ((Schlüssel, Funktion), Seite) -> Flächen je Element (Weiß/Lack)
    for (u, _t, rsp), keys in list(groups.items()):
        if u == CUT:
            continue
        res_u = {}
        ok = True
        for i, cols in scan.page_colors.items():
            if any((k, u) in skip.get(i, ()) for k in keys):
                continue
            grp = _near_group(scan, keys)
            if not any(sum(cols[k][:2]) for k in grp if k in cols):
                continue
            try:
                pieces = _color_element_pieces(src_path, i, grp, detail=rsp is not None)
            except Exception:
                pieces = None
            if not pieces:
                ok = False                  # nicht ermittelbar: wie bisher eine verschmolzene Fläche
                break
            if rsp is not None:             # 284: Methode
                from . import finishgen
                spec, spread = rsp
                trim = None
                cutg = []
                if spec[1] == "flood":
                    try:
                        trim = finishgen.page_trim(src_path, i)
                    except Exception:
                        trim = None
                    for sk2, g2 in (sel or {}).items():
                        if sk2[0] == i and sk2[1] == CUT and g2 is not None:
                            try:
                                cutg.append(sel_cut_shape(g2, sk2[4], bool(len(sk2) > 5 and sk2[5]),
                                                          bool(sk2[6]) if len(sk2) > 6 else True))
                            except Exception:
                                pass
                lums = [p[2] for p in pieces]
                lum = sum(lums) / len(lums) if lums else 0.0
                fin = finishgen.color_rule_result(spec, spread, [(p[0], p[1], p[3]) for p in pieces], lum, trim,
                                                  cutg)
                ops, G = finish_ops(fin)
                if ops:
                    res_u[i] = (ops, 1, G)
                continue
            ops, G = _fill_pieces_ops(pieces)
            if ops:
                res_u[i] = (ops, 1, G)
                color_parts[((keys[0], u), i)] = list(pieces)
        if ok:
            if rsp is not None:
                tgt0 = content[(keys[0], u)]
                rk = ((("RULEF", tgt0[0], rsp[0], round(rsp[1], 3), keys[0]), ()), u)
                content[rk] = tgt0
                welded[rk] = res_u
            else:
                welded[(keys[0], u)] = res_u
            groups.pop((u, _t, rsp))
        else:
            for kk in [x for x in color_parts if x[0] == (keys[0], u)]:
                color_parts.pop(kk, None)
    for (u, _t, _rsp), keys in groups.items():
        fs = frozenset(keys)
        if fs not in shape_cache:
            shape_cache[fs] = _welded_memo(src_path, keys, scan)
        w = shape_cache[fs]
        if w is None:
            if u == CUT:
                inline.update(keys)        # Lack/Weiß: ohne Aufbereitung keine Fläche
            continue
        res_u = {}
        for i, instrs in w.items():
            if any((k, u) in skip.get(i, ()) for k in keys):
                continue                    # auf dieser Seite ausgenommen
            ops, n = _combined_ops(instrs, fill=(u != CUT))
            if n:
                res_u[i] = (ops, 1)
        welded[(keys[0], u)] = res_u
    # Konturen in Schneide-Spotfarben aus Farbregeln: geschlossene Konturen werden PrimeView-Schneidekonturen (je Seite und
    # Spotfarbe verschmolzen, Haarlinie obenauf, mit Überfüllung); offene bleiben umgefärbte Linien
    convr = conv_rules(rules)
    convset = {(k, "s") for k in convr}
    extra = {}
    if convr:
        groups_c = {}
        for k, (tgt, u) in convr.items():
            groups_c.setdefault(repr(tgt), (tgt, []))[1].append((k, u))
        for i, cols in scan.page_colors.items():
            for tgt, ku in groups_c.values():
                ks = [k for k, u in ku if cols.get(k, [0, 0])[1] and (k, u) not in skip.get(i, ())]
                if not ks:
                    continue
                g = conv_shapes(src_path, i, ks)
                if g is None:
                    continue
                name, lab = tgt
                ek = (i, CUT, name, tuple(lab) if lab is not None else None, 0.0, True, True)
                extra[ek] = g if ek not in extra else extra[ek].union(g)
                try:                        # 263: Bézierkurven der Vorlage übernehmen
                    cv = conv_curves(src_path, i, ks)
                except Exception:
                    cv = None
                if cv:
                    curves.setdefault(ek, []).extend(cv)
                else:
                    curves[ek] = None       # nicht ermittelbar: Linienzug wie bisher
    if sel or extra:
        allsel = dict(extra)
        for k, g in (sel or {}).items():
            allsel[k] = g if k not in allsel or g is None else allsel[k].union(g)
        _MIXED_NOW.clear()
        _merge_selection(allsel, welded, content, curves, color_parts)
        SEL_MIXED[os.path.abspath(out_path)] = set(_MIXED_NOW)
    relevant = {k for k, u in content if u not in SHAPE_USES or (u == CUT and k in inline)} | {k for k, _u in hides} | set(convr)
    with pikepdf.open(src_path) as pdf:
        spaces = {}                 # (key, use) -> indirektes Separation-Array
        protect = set()             # neu angelegte Arrays (nicht umbenennen)

        def add_res(res, rk):
            """Separation-Farbraum ins Resources-Dictionary eintragen, Name zurückgeben."""
            csd = res.get("/ColorSpace")
            if not isinstance(csd, pikepdf.Dictionary):
                csd = pikepdf.Dictionary()
                res["/ColorSpace"] = csd
            arr = spaces[rk]
            for k in list(csd.keys()):
                try:
                    if csd[k].is_indirect and csd[k].objgen == arr.objgen:
                        return k
                except Exception:
                    continue
            n = 1
            while f"/PVSpot{n}" in csd:
                n += 1
            csd[f"/PVSpot{n}"] = arr
            return f"/PVSpot{n}"

        def ensure_spaces(res, wanted):
            r = _Res(res)
            # ICC- und Spotfarben-Arrays für Alternativfarben einsammeln
            csd = res.get("/ColorSpace") if isinstance(res, pikepdf.Dictionary) else None
            if isinstance(csd, pikepdf.Dictionary):
                for k in list(csd.keys()):
                    r.space(k)
            for rk in wanted:
                if rk not in spaces:
                    name, lab = content[rk]
                    spaces[rk] = _spot_space(pdf, name, rk[0], r.icc, lab, r.spots)
                    protect.add(spaces[rk].objgen)

        def rewrite(obj_res, instrs, keys):
            nonlocal total
            wanted = [(k, u) for k in keys for u in ("f", "s", CUT) if (k, u) in content
                      and (u != CUT or k in inline)]
            hidden = {(k, u) for k in keys for u in ("f", "s") if (k, u) in hides}
            cv_here = {(k, "s") for k in keys if (k, "s") in convset}
            if not wanted and not hidden and not cv_here:
                return None
            if wanted:
                ensure_spaces(obj_res, wanted)
            names = {rk: add_res(obj_res, rk) for rk in wanted}
            cnt = [0]

            def on(key, stroke):
                rk = _rk(key, stroke)
                if rk in names or rk in hidden:
                    cnt[0] += 1
            stt = {}
            new, changed = _walk(instrs, obj_res, on, rewrite=names, hide=hidden, stats=stt, conv=cv_here)
            if not changed:
                return None
            total += cnt[0] + stt.get("cut", 0)
            return pikepdf.unparse_content_stream(new)

        done_forms = set()
        pages = sorted(scan.page_colors)
        for k, i in enumerate(pages):
            if progress and k % 10 == 0:
                progress(k, len(pages))
            cols = scan.page_colors.get(i, {})
            if not any(key in relevant for key in cols):
                continue
            page = pdf.pages[i]
            res = _page_resources(page)
            if res is None:
                res = pikepdf.Dictionary()
                page.obj["/Resources"] = res
            # Seiteninhalt
            try:
                data = rewrite(res, pikepdf.parse_content_stream(page), cols.keys())
            except Exception:
                data = None
            if data is not None:
                page.obj["/Contents"] = pdf.make_stream(data)
            # Form-XObjects (einmal je Form, auch verschachtelt)
            todo = list(_forms(res))
            seen = set()
            while todo:
                num, form = todo.pop()
                if num in seen:
                    continue
                seen.add(num)
                fres = form.get("/Resources")
                todo.extend(_forms(fres))
                if num in done_forms:
                    continue
                done_forms.add(num)
                keys = scan.form_keys.get(num, set())
                if not any(key in relevant for key in keys):
                    continue
                if not isinstance(fres, pikepdf.Dictionary):
                    fres = pikepdf.Dictionary()
                    form["/Resources"] = fres
                try:
                    data = rewrite(fres, pikepdf.parse_content_stream(form), keys)
                except Exception:
                    data = None
                if data is not None:
                    form.write(data)
        # Überfüllung: Objekte an Schneidekonturen ohne Abstand nach außen verlängern (über dem Seiteninhalt, unter den
        # erzeugten Konturen/Flächen, ohne Beschneidung)
        # Ergänzungen je Seite: Überfüllung, Weiß, Lack, Schneidekontur – in PDF-Ebenen (layers.py)
        from . import layers as _layers
        lb = _layers.Builder(pdf)
        CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
        own_pages = _own_bleed_pages(welded)
        anyb = bool(bleed or own_pages)
        stats = BLEED_STATS.setdefault(os.path.abspath(out_path), {}) if anyb else {}
        istats = BLEED_IMG.setdefault(os.path.abspath(out_path), {}) if anyb else {}
        ostats = BLEED_OUT.setdefault(os.path.abspath(out_path), {}) if anyb else {}
        bstats = BLEED_BOUNDS.setdefault(os.path.abspath(out_path), {}) if anyb else {}
        bleed_ops = {}
        cut_copy = {}                       # Seite -> Befehle der Kopien der Schneidelinien der Datei
        if cl_keys:
            for i, cols in scan.page_colors.items():
                if i >= len(pdf.pages) or not any((cols.get(k) or [0, 0])[1] for k in cl_keys):
                    continue
                try:
                    ops_c, n_c = _cutlayer.page_ops(src_path, i, cl_names, pdf, _own_resources(pdf.pages[i]))
                except Exception:
                    ops_c, n_c = [], 0
                if n_c:
                    cut_copy[i] = ops_c
        def bleed_color(res, cols, stroke):
            """Farbe der Überfüllung nach den Farbregeln: ersetzte Spotfarbe, None = nicht drucken."""
            r = _Res(res)
            space = vals = None
            for ins in cols:
                op = str(ins.operator)
                if op in _DEV_OPS:
                    space = _DEV_OPS[op][0]
                    vals = _vals(ins.operands, _NCOMP[space])
                elif op == "cs" and ins.operands:
                    space = r.space(ins.operands[0])
                elif op in ("sc", "scn") and space is not None:
                    vals = _vals(ins.operands, ncomp(space))
            if space is None or vals is None:
                return cols
            tint = 1
            if is_spot(space):
                key, tint = spot_key(space[1]), (vals[0] if vals else 1)
            else:
                key = (space, vals)
            uses = ("s",) if stroke else ("f",)
            for u in uses:
                if (key, u) in hides:
                    return None
            for u in uses:
                rk = (key, u)
                if rk in content:
                    ensure_spaces(res, [rk])
                    return _spot_ops(add_res(res, rk), False, tint)
            return cols

        if anyb:
            from . import bleed as _bleed, objsel
            from shapely.ops import unary_union as _uu

            def _val(v):
                if v is None:
                    return None
                mm_ = float(v[0] if isinstance(v, tuple) else v)
                im_ = "mirror" if isinstance(v, tuple) and len(v) > 1 and v[1] == "mirror" else "edges"
                return (round(mm_, 2), im_) if mm_ > 0 else None
            for i in sorted(set(bleed) | own_pages):
                mode = _bleed.EDGES                 # „rundum“ entfällt seit 1.8.33
                default = _val(bleed.get(i))
                stats[i] = 0
                istats[i] = 0
                if i >= len(pdf.pages):
                    continue
                groups = {}                         # (mm, Bildverfahren) -> Flächen innerhalb der Schneidekonturen
                for rk, pages_ in welded.items():
                    if rk[1] != CUT or i not in pages_:
                        continue
                    sp = rk[0][0]
                    val = default
                    if isinstance(sp, tuple) and sp and sp[0] == "SELG":
                        # Gruppe verschmolzener Konturen (Punkt 99): Überfüllung je Ausgangskontur mit deren Wert
                        ent = pages_[i]
                        for g_m, off_m, own_m in (ent[3] if len(ent) > 3 else ()):
                            if float(off_m or 0) >= 0.05:
                                continue            # 339: negativer Abstand mit Überfüllung
                            v_m = _val(own_m) if own_m is not None else default
                            if v_m is not None and g_m is not None and not g_m.is_empty:
                                groups.setdefault(v_m, []).append(g_m)
                        continue
                    if isinstance(sp, tuple) and sp and sp[0] == "SELO":
                        continue                # offene Flex-cut-Linien (259): ohne Überfüllung
                    if isinstance(sp, tuple) and sp and sp[0] == "SEL":
                        if float(sp[2] or 0) >= 0.05:
                            continue            # Kontur mit Abstand nach außen: weißer Zwischenraum bleibt (339)
                        if len(sp) > 5 and sp[5] is not None:
                            val = _val(sp[5])   # eigene Überfüllung der Kontur
                    if val is None:
                        continue
                    g = objsel.geom_from_ops(pages_[i][0], eo=True)
                    if g is not None and not g.is_empty:
                        groups.setdefault(val, []).append(g)
                if default is not None:
                    fr = _bleed.file_regions(src_path, i)
                    if fr is not None:
                        groups.setdefault(default, []).append(fr)
                edge_forbid = None
                bv = bleed.get(i)
                if not groups and default is not None and isinstance(bv, tuple) and len(bv) > 2 and bv[2] == "edge":
                    # 258: Überfüllung an den Seitenrändern – die Endformat-Kante (TrimBox, sonst CropBox) gilt als
                    # unsichtbare Schnittlinie; Inhalt, der schon über die Kante reicht (echter Beschnitt), bleibt
                    try:
                        from shapely.geometry import box as _sbox
                        from . import outline as _outline
                        tb = _outline.display_box(pdf.pages[i].obj, "trim")
                        er = _sbox(*tb)
                        bb = default[0] * _bleed.MM
                        ering = er.buffer(bb, join_style="mitre", mitre_limit=5.0).difference(er)
                        edge_forbid = _edge_forbid(objsel.page_objects(src_path, i).objs, er, ering, bb)
                        groups[default] = [er]
                    except Exception:
                        groups = {}
                if not groups:
                    continue
                try:
                    gu = {v: _uu(gs_) for v, gs_ in groups.items()}
                except Exception:
                    continue
                res = _own_resources(pdf.pages[i])
                all_ops, n_all, img_all, bnds = [], 0, 0, []
                for val, region in sorted(gu.items()):
                    # andere Konturen: nie hinein; im Zwischenraum zu einer Kontur mit kleinerer Überfüllung gilt die
                    # kleinere (seit 1.8.40, Konturen mit eigener Überfüllung)
                    forbid = []
                    bA = val[0] * _bleed.MM
                    for v2, r2 in gu.items():
                        if v2 == val:
                            continue
                        forbid.append(r2)
                        bB = v2[0] * _bleed.MM
                        if bB < bA:
                            try:
                                near = r2.buffer(bA + bB)
                                band = region.buffer(bA, join_style="mitre", mitre_limit=5.0).difference(
                                    region.buffer(bB, join_style="mitre", mitre_limit=5.0))
                                forbid.append(near.intersection(band))
                            except Exception:
                                pass
                    if edge_forbid is not None and not edge_forbid.is_empty:
                        forbid.append(edge_forbid)
                    try:
                        fb = _uu(forbid) if forbid else None
                        cnt = {}
                        ops, n = _bleed.page_ops(src_path, i, [region], val[0], pdf, res, mode,
                                                 recolor=lambda cols, stk, res=res: bleed_color(res, cols, stk),
                                                 img_mode=val[1], counts=cnt, forbid=fb)
                    except Exception:
                        ops, n, cnt = [], 0, {}
                    if n:
                        all_ops += ops
                        n_all += n
                        img_all += cnt.get("img", 0)
                        if cnt.get("bounds"):
                            bnds.append(cnt["bounds"])
                stats[i] = n_all
                istats[i] = img_all if n_all else 0
                ostats[i] = False
                bstats.pop(i, None)
                if n_all and bnds:
                    try:
                        mb = [float(v) for v in pdf.pages[i].obj.get("/MediaBox", [0, 0, 0, 0])]
                        bx = [min(b_[0] for b_ in bnds), min(b_[1] for b_ in bnds),
                              max(b_[2] for b_ in bnds), max(b_[3] for b_ in bnds)]
                        ostats[i] = (bx[0] < min(mb[0], mb[2]) - 0.5 or bx[1] < min(mb[1], mb[3]) - 0.5
                                     or bx[2] > max(mb[0], mb[2]) + 0.5 or bx[3] > max(mb[1], mb[3]) + 0.5)
                        if ostats[i]:
                            bstats[i] = tuple(bx)
                    except Exception:
                        pass
                if n_all:
                    bleed_ops[i] = all_ops
                    total += n_all
        per_page = {}
        for rk in sorted(welded, key=lambda r: (WHITE, GLOSS, CUT).index(r[1])):   # Weiß, Lack, Kontur zuletzt
            for i, v in welded[rk].items():
                per_page.setdefault(i, []).append((rk, v))
        gs_cache = {}
        for i in sorted(set(per_page) | set(bleed_ops) | set(cut_copy)):
            page = pdf.pages[i]
            res = _own_resources(page)
            new = []
            # Ebene „Schnittkontur + Überfüllung“ (seit 1.9.4 gemeinsam): Überfüllung `/PVbleed BMC … EMC` über dem Druck und
            # unter Weiß/Lack (die überdrucken), Schneidekonturen `/PVcut BMC … EMC` ganz oben – zwei Blöcke derselben Ebene
            ueb = []
            if i in bleed_ops:
                ueb += [CSI([pikepdf.Name(_layers.BLEED_TAG)], OP("BMC"))] + bleed_ops[i] + [CSI([], OP("EMC"))]
            cutblk = list(cut_copy.get(i, ()))
            if cutblk:
                total += 1
            rest = []
            for rk, (ops, n, *_g) in per_page.get(i, ()):
                ensure_spaces(res, [rk])
                blk = [CSI([], OP("q"))]
                if rk[1] == CUT:
                    blk.extend(_cut_setup(add_res(res, rk)))
                    blk.append(CSI([1], OP("j")))
                else:
                    blk.extend(_fill_setup(add_res(res, rk), _overprint_gs(pdf, res, gs_cache)))
                    ops = _materialize(pdf, res, ops, spaces[rk])         # 284: Graustufenbilder
                blk.extend(ops)
                blk.append(CSI([], OP("Q")))
                total += n
                sp_ = rk[0][0]
                if isinstance(sp_, tuple) and sp_ and sp_[0] in ("SEL", "SELG", "SELO", "SELF"):    # 288/289
                    blk = [CSI([pikepdf.Name(SEL_TAGS.get(rk[1], SEL_TAG))], OP("BMC"))] + blk + [CSI([], OP("EMC"))]
                if rk[1] == CUT:
                    cutblk += blk
                else:
                    rest += _layers.wrap(blk, lb.prop(res, _layers.WEISS if rk[1] == WHITE else _layers.LACK))
            if ueb:                         # Überfüllung: unter Weiß/Lack (die überdrucken sie)
                new += _layers.wrap(ueb, lb.prop(res, _layers.UEB))
            new += rest
            if cutblk:                      # Schneidekonturen obenauf, in derselben Ebene
                new += _layers.wrap([CSI([pikepdf.Name(_layers.CUT_TAG)], OP("BMC"))] + cutblk + [CSI([], OP("EMC"))],
                                    lb.prop(res, _layers.UEB))
            druck = lb.prop(res, _layers.DRUCK)
            page.contents_add(pdf.make_stream(b"/OC " + bytes(str(druck), "ascii") + b" BDC\nq\n"), prepend=True)
            page.contents_add(pdf.make_stream(b"Q\nEMC\n" + pikepdf.unparse_content_stream(new)))
        lb.finish()
        if renames:
            total += _rename_spots(pdf, renames, protect)
        GROWN.pop(os.path.abspath(out_path), None)
        if grow and bstats:             # Überfüllung über den Rand: Seite schon in der Anzeige erweitern (Punkt 134)
            gr = {}
            for i, bx in bstats.items():
                try:
                    mm = grow_boxes(pdf.pages[i].obj, bx)
                    if mm > 0:
                        gr[i] = mm
                except Exception:
                    pass
            if gr:
                GROWN[os.path.abspath(out_path)] = gr
        pdf.save(out_path)
    return total


def _own_resources(page):
    """Ressourcen der Seite als eigenes Dictionary (geerbte werden für diese Seite kopiert)."""
    res = _page_resources(page)
    if res is None:
        res = pikepdf.Dictionary()
        page.obj["/Resources"] = res
    elif "/Resources" not in page.obj:
        res = pikepdf.Dictionary(res)
        page.obj["/Resources"] = res
    return res


def _outer_only(g):
    """Fläche ohne Löcher (je Teilfläche nur der Außenring) – für die Schneidekontur der Objektauswahl."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    try:
        polys = [Polygon(p.exterior) for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]
        return unary_union(polys) if polys else g
    except Exception:
        return g


def sel_cut_shape(g, off, holes, rnd=True):
    """Fläche innerhalb der Schneidekontur einer Objektauswahl-Zuweisung: ohne Löcher nur außen, mit Abstand gepuffert
    (rund bzw. Gehrung)."""
    if g is None or g.is_empty:
        return g
    if not holes:
        g = _outer_only(g)                  # Schneidekontur nur außen (Löcher/Punzen geschlossen)
    if off:
        try:
            if rnd:
                g = g.buffer(float(off) * MM, join_style="round", quad_segs=16)
            else:                           # Ecken spitz wie das Objekt (Gehrung, sehr spitze Ecken gekappt)
                g = g.buffer(float(off) * MM, join_style="mitre", mitre_limit=4.0)
        except Exception:
            pass
        if not holes:
            g = _outer_only(g)              # der Abstand kann Lücken zu neuen Löchern schließen (z. B. im „k“)
    return g


_PAINT_ALL = frozenset(("S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n"))   # nicht _PAINT (Ausblenden, Zeile 36)
_PATHONLY = frozenset(("m", "l", "c", "v", "y", "re", "h"))


def _cut_pieces_ops(pieces):
    """Schneidekontur-Teile [(Fläche, Pfadbefehle oder None, glätten)] → (Befehle mit S, Anzahl, vereinigte Fläche).
    Teile, die sich nicht berühren, behalten ihre Kurven (Punkt 263); sich überlappende werden vereinigt (Linienzug)."""
    from shapely.ops import unary_union
    from . import objsel
    n = len(pieces)
    par = list(range(n))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a in range(n):
        ga = pieces[a][0]
        if ga is None:
            continue
        for b in range(a + 1, n):
            gb = pieces[b][0]
            if gb is None:
                continue
            try:
                hit = ga.intersects(gb) and not ga.touches(gb)
            except Exception:
                hit = True
            if hit:
                par[find(b)] = find(a)
    cl = {}
    for a in range(n):
        cl.setdefault(find(a), []).append(pieces[a])
    out, cnt, gs = [], 0, []
    for lst in cl.values():
        gl = [p[0] for p in lst if p[0] is not None]
        if len(lst) == 1 and lst[0][1]:
            out.extend(lst[0][1])
            cnt += 1
            gs.extend(gl)
            continue
        if not gl:
            continue
        try:
            g = unary_union(gl)
            if len(gl) > 1:
                g = objsel.close_gaps(g)
        except Exception:
            g = gl[0]
        ops, k = objsel.geom_ops(g, fill=False, smooth=all(p[2] for p in lst))
        if k:
            out.extend(o for o in ops if str(o.operator) not in _PAINT_ALL)
            cnt += k
            gs.append(g)
    if not out:
        return [], 0, None
    try:
        G = unary_union(gs) if gs else None
    except Exception:
        G = gs[0] if gs else None
    return out + [pikepdf.ContentStreamInstruction([], pikepdf.Operator("S"))], cnt, G


def element_curve_ops(src_path, page, items):
    """287: Kurven der Vorlage für Weiß/Lack. items = [(Fläche, Mitglieder)] – ein Element aus genau einem Objekt
    (Fläche bzw. Flächenteil, nicht beschnitten) bekommt dessen Bézier-Teilpfade samt Füllregel (f/f*); passt die
    Fläche nicht exakt (Beschneidung, Konturanteil), None. Rückgabe [(Fläche, Befehle oder None)]."""
    from . import objsel, vecedit
    out = []
    pg = None
    keep = []
    try:
        po = objsel.page_objects(src_path, page)
    except Exception:
        return [(g, None) for g, _m in items]
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    for g, members in items:
        ops = None
        try:
            if len(members) == 1 and isinstance(members[0], int) and 0 <= members[0] < len(po.objs):
                o = po.objs[members[0]]
                if (o.kind in ("fill", "both") and getattr(o, "word", None) is None
                        and not objsel.has_overlaps(o)):      # 328: Überlappungen → Umriss der Fläche statt Vorlage
                    if pg is None:
                        _src, one, _n = objsel.prepared_page(src_path, page)
                        keep += [_src, one]
                        pg = vecedit.Page(one, objsel.raw_cached(src_path, page))
                    subs = vecedit.object_subpaths(pg, members[0])
                    for sb in subs:
                        sb["closed"] = True
                    body = vecedit.to_ops(subs, closed_all=True)
                    if body:
                        cand = body + [CSI([], OP("f*" if o.eo else "f"))]
                        gc = objsel.geom_from_ops(cand, eo=bool(o.eo))
                        if (gc is not None and not gc.is_empty and g is not None
                                and gc.symmetric_difference(g).area <= max(0.05, 0.003 * g.area)):
                            ops = cand
        except Exception:
            ops = None
        out.append((g, ops))
    for x in keep:
        try:
            x.close()
        except Exception:
            pass
    return out


def _fill_pieces_ops(pieces):
    """274: Flächen je Element → Befehle mit je einem Pfad (f) je Gruppe sich überlappender Elemente, vereinigte
    Gesamtfläche. Sich nur berührende Elemente bleiben getrennt. 287: Teile dürfen (Fläche, Befehle) sein – einzelne
    Elemente behalten dann die Kurven der Vorlage; Vereinigungen und berechnete Flächen werden als Kurven angepasst
    (Abweichung ≤ 0,1 pt), nur wo das nicht gelingt als Linienzug."""
    from shapely.ops import unary_union
    from . import objsel
    exact = {}
    pl = []
    for p in pieces:
        g, ops = (p[0], p[1]) if isinstance(p, tuple) else (p, None)
        if g is None or g.is_empty:
            continue
        if ops:
            exact[len(pl)] = ops
        pl.append(g)
    pieces = pl
    n = len(pieces)
    par = list(range(n))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a in range(n):
        for b in range(a + 1, n):
            try:
                if pieces[a].intersects(pieces[b]) and pieces[a].intersection(pieces[b]).area > 1e-3:
                    par[find(b)] = find(a)
            except Exception:
                pass
    cl = {}
    for a in range(n):
        cl.setdefault(find(a), []).append(a)
    out, gs = [], []
    for ids in cl.values():
        lst = [pieces[a] for a in ids]
        if len(ids) == 1 and ids[0] in exact:           # 287: Kurven der Vorlage
            out.extend(exact[ids[0]])
            gs.append(lst[0])
            continue
        try:
            g = lst[0] if len(lst) == 1 else objsel.close_gaps(unary_union(lst))
        except Exception:
            g = lst[0]
        ops, k = objsel.geom_ops(g, fill=True, smooth=True)     # 287: als Kurven angepasst
        if not k or not _fit_ok(ops, g):
            ops, k = objsel.geom_ops(g, fill=True, smooth=False)
        if k:
            out.extend(ops)
            gs.append(g)
    if not out:
        return [], None
    try:
        G = unary_union(gs)
    except Exception:
        G = gs[0]
    return out, G


def _fit_ok(ops, g):
    """287: weicht die als Kurven angepasste Fläche höchstens um den Anpass-Spielraum ab?"""
    from . import objsel
    try:
        gf = objsel.geom_from_ops(ops, eo=False)
        if gf is None or gf.is_empty:
            return False
        tol = 0.25 * max(1.0, g.length)       # 0,25 pt² je pt Umfang (≈ halbe Anpass-Toleranz entlang des Rands)
        return gf.symmetric_difference(g).area <= max(0.5, tol * 0.5)
    except Exception:
        return False


def _ops_path_only(ops):
    """Pfadbefehle ohne Malbefehl, wenn ops nur aus Pfad- und Malbefehlen besteht, sonst None."""
    out = []
    for o in ops:
        if not isinstance(o, pikepdf.ContentStreamInstruction):
            return None
        op = str(o.operator)
        if op in _PATHONLY:
            out.append(o)
        elif op not in _PAINT_ALL:
            return None
    return out or None


def finish_ops(fin):
    """284: Ergebnis von finishgen ({"vec", "img", "G"}) → Befehle (Tonwert je Gruppe; Graustufenbilder als Platzhalter
    („PVIMG“, …), die beim Schreiben zu Bildern in der Spotfarbe werden) und vereinigte Fläche."""
    from . import objsel
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out = []
    for t, pieces in fin.get("vec") or ():
        ops, _G = _fill_pieces_ops(list(pieces))         # Teile: Fläche oder (Fläche, Kurven der Vorlage)
        if ops:
            out.append(CSI([round(float(t), 4)], OP("scn")))
            out.extend(ops)
    for data, w, h, mtx, clipg in fin.get("img") or ():
        cops = None
        try:
            g_ops, k = objsel.geom_ops(clipg, fill=True, smooth=False)
            cops = _ops_path_only(g_ops) if k else None
        except Exception:
            cops = None
        out.append(("PVIMG", data, w, h, tuple(mtx), cops))
    return out, fin.get("G")


def _materialize(pdf, res, ops, space):
    """Platzhalter („PVIMG“, Daten, w, h, Matrix, Beschnitt) → Bild-XObject in der Spotfarbe (Separation, 8 bit) und
    Befehle q / Beschnitt W n / cm / Do / Q."""
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    if not any(isinstance(o, tuple) for o in ops):
        return ops
    xo = res.get("/XObject")
    if not isinstance(xo, pikepdf.Dictionary):
        xo = pikepdf.Dictionary()
        res["/XObject"] = xo
    out = []
    for o in ops:
        if not (isinstance(o, tuple) and o and o[0] == "PVIMG"):
            out.append(o)
            continue
        _t, data, w, h, mtx, cops = o
        im = pdf.make_stream(data)
        im["/Type"] = pikepdf.Name.XObject
        im["/Subtype"] = pikepdf.Name.Image
        im["/Width"], im["/Height"] = int(w), int(h)
        im["/ColorSpace"] = space
        im["/BitsPerComponent"] = 8
        im["/Filter"] = pikepdf.Name.FlateDecode
        im["/Mask"] = pikepdf.Array([0, 0])      # 322: 0-%-Pixel nicht malen (sonst löschen sie Weiß/Lack darunter)
        n = 1
        while f"/PVWimg{n}" in xo:
            n += 1
        nm = pikepdf.Name(f"/PVWimg{n}")
        xo[nm] = im
        out.append(CSI([], OP("q")))
        if cops:
            out.extend(cops)
            out += [CSI([], OP("W")), CSI([], OP("n"))]
        out.append(CSI([round(float(v), 4) for v in mtx], OP("cm")))
        out.append(CSI([nm], OP("Do")))
        out.append(CSI([], OP("Q")))
    return out


def _near_group(scan, keys):
    """Farbschlüssel der Quelle, die zu `keys` gehören (gleich oder fast gleich, wie beim Verschmelzen)."""
    allkeys = _scan_keys(scan)
    return {k for k in allkeys if any(near_color(k, key) for key in keys)}


def _color_element_pieces(src_path, page, grp, detail=False):
    """280: Weiß/Lack aus einer Farbregel je Element – Flächen der Objekte (Objekt bzw. Kombination, ganzes Wort bei
    Text) in den Farben `grp` (Fläche und/oder Kontur), wie 274 bei markierten Objekten. Liste von Flächen."""
    from shapely.ops import unary_union
    from . import objsel
    from . import outline as _ol
    po = objsel.page_objects(src_path, page)
    by, meta, mem, nofill = {}, {}, {}, set()

    def _cutcol(col):
        fam = col[0] if col else None
        return isinstance(fam, tuple) and fam and fam[0] == "Sep" and _ol.is_cut_name(str(fam[1]).lstrip("/"))
    for o in po.objs:
        if not getattr(o, "visible", True) or o.geom is None or o.geom.is_empty or o.kind == "image":
            continue
        if _cutcol(o.fcol) or _cutcol(o.scol):
            continue                        # Schneidelinien bekommen keinen Lack/kein Weiß
        fm = o.fcol is not None and any(scol_matches(o.fcol, k) for k in grp)
        sm = o.scol is not None and any(scol_matches(o.scol, k) for k in grp)
        gs = []
        if o.kind == "both":
            if fm:
                gs.append(o.fgeom if o.fgeom is not None else o.geom)
            if sm:
                gs.append(o.sgeom if o.sgeom is not None else o.geom)
        elif (o.kind == "stroke" and sm) or (o.kind != "stroke" and (fm or (sm and not o.fcol))):
            gs.append(o.geom)
        gs = [g for g in gs if g is not None and not g.is_empty]
        if not gs:
            continue
        key = ("w", o.word) if getattr(o, "word", None) is not None else ("e", o.idx)
        by.setdefault(key, []).extend(gs)
        mem.setdefault(key, []).append(o.idx)
        if sm or o.kind == "stroke":
            nofill.add(key)                 # Konturanteil: keine Kurven der Vorlage (287)
        if detail:                          # 284: Deckkraft und Helligkeit je Element
            col = o.fcol if fm else o.scol
            rgb = objsel.color_rgb(col)
            lum = (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0 if rgb else 0.0
            meta.setdefault(key, (float(getattr(o, ("fa0" if fm else "sa0"), getattr(o, "fa" if fm else "sa", 1.0))
                                        or 1.0), lum))      # 321: ohne die in PrimeView zugewiesene Deckkraft
    items, keys_ = [], []
    for key, gs in by.items():
        try:
            g = gs[0] if len(gs) == 1 else unary_union(gs)
        except Exception:
            g = gs[0]
        if g is not None and not g.is_empty:
            items.append((g, mem[key] if key not in nofill else []))
            keys_.append(key)
    try:
        cur = element_curve_ops(src_path, page, items)          # 287: Kurven der Vorlage
    except Exception:
        cur = [(g, None) for g, _m in items]
    out = []
    for key, (g, ops) in zip(keys_, cur):
        out.append((g,) + meta.get(key, (1.0, 0.0)) + (ops,) if detail else (g, ops))
    return out


_MIXED_NOW = set()


def _merge_selection(sel, welded, content, curves=None, color_parts=None):
    """Formen ausgewählter Objekte in `welded` eintragen: gleiche Funktion und Spotfarbe wie eine Farbregel
    (bei der Schneidekontur nur ohne Abstand) → mit deren Form vereinigt, sonst eigenes Objekt.
    curves: siehe rewrite_source (Bézier-Ausgabe, offene Flex-cut-Linien)."""
    from shapely.ops import unary_union
    from . import objsel, spotlib
    curves = curves or {}
    parts = {}                              # (Ziel, Seite) -> [(Fläche, Pfadbefehle|None, glätten)] (Schneidekontur)
    fparts = {}                             # (Ziel, Seite) -> [Flächen je Element] (Weiß/Lack, 274)
    # Gruppen (Punkt 99, seit 1.9.0): jede Kontur mit ihren Werten bilden, dann je Seite/Spotfarbe/Gruppe vereinigen
    grp = {}
    for (pi, u, name, lab, off, *rest), g in sel.items():
        gid = rest[5] if (u == CUT and len(rest) > 5 and len(rest) > 4 and rest[4]) else None
        if gid is None or g is None or g.is_empty:
            continue
        rnd = bool(rest[1]) if len(rest) > 1 else True
        try:
            gm = sel_cut_shape(g, off, bool(rest and rest[0]), rnd)
        except Exception:
            continue
        if gm is None or gm.is_empty:
            continue
        e = grp.setdefault((pi, spotlib.norm(name), gid), {"name": name, "lab": lab, "m": []})
        e["m"].append((gm, float(off or 0.0), rest[3] if len(rest) > 3 else None))
    for (pi, _nn, gid), e in grp.items():
        try:
            G = unary_union([m[0] for m in e["m"]])
        except Exception:
            continue
        target = ((("SELG", e["name"], gid), ()), CUT)
        content[target] = (e["name"], tuple(e["lab"]) if e["lab"] is not None else None)
        welded.setdefault(target, {})
        ops, n = objsel.geom_ops(G, fill=False, smooth=all(m[1] for m in e["m"]))
        if n:
            welded[target][pi] = (ops, 1, G, e["m"])
    for skey, g in sel.items():
        pi, u, name, lab, off, *rest = skey
        fin = curves.get(("FINISH",) + tuple(skey)) if u != CUT else None
        if fin is not None:                 # 284: Weiß/Lack mit Methode – eigenes Ziel je Spotfarbe/Methode
            spec = rest[0]
            target = ((("SELF", name, spec, round(float(off or 0), 3)), ()), u)
            content[target] = (name, tuple(lab) if lab is not None else None)
            welded.setdefault(target, {})
            ops, G = finish_ops(fin)
            if ops:
                prev = welded[target].get(pi)
                if prev is not None:
                    ops = list(prev[0]) + ops
                    try:
                        G = unary_union([x for x in (prev[2], G) if x is not None])
                    except Exception:
                        pass
                welded[target][pi] = (ops, 1, G)
            continue
        if g is None or g.is_empty:
            continue
        if u == CUT and len(rest) > 5 and rest[4] and rest[5] is not None:
            continue                       # Mitglied einer Gruppe (oben)
        cv = curves.get(skey) if u == CUT else None
        if cv and any(c[2] for c in cv):   # offene Flex-cut-Linien (259): eigenes Ziel, nur als Kurven, ohne Überfüllung
            target = ((("SELO", name), ()), CUT)
            content[target] = (name, tuple(lab) if lab is not None else None)
            welded.setdefault(target, {})
            lst = parts.setdefault((target, pi), [])
            for gc, subs, op_ in cv:
                ops_c = curve_ops(subs, op_)
                if ops_c:
                    lst.append((None, ops_c, False))
            out = [o for p in lst for o in p[1]]
            if out:
                welded[target][pi] = (out + [pikepdf.ContentStreamInstruction([], pikepdf.Operator("S"))], 1, None)
            continue
        rnd = bool(rest[1]) if len(rest) > 1 else True
        own = rest[3] if (u == CUT and len(rest) > 3) else None     # eigene Überfüllung (seit 1.8.40)
        if u == CUT:
            g = sel_cut_shape(g, off, bool(rest and rest[0]), rnd)
        target = None
        if not (u == CUT and off) and own is None:
            for rk in welded:
                k0, uu = rk
                if isinstance(k0[0], tuple) and k0[0] and k0[0][0] in ("SELG", "SELF", "RULEF"):
                    continue                  # Gruppen mit eigenen Werten (99) und Weiß/Lack mit Methode (284) für sich
                if uu == u and rk in content and spotlib.norm(content[rk][0]) == spotlib.norm(name):
                    target = rk
                    if not (isinstance(k0[0], tuple) and k0[0] and k0[0][0] in ("SEL", "SELO")):
                        _MIXED_NOW.add((pi, u))     # 288/289: mit einer Farbregel-Fläche/-Kontur verschmolzen
                    break
        if target is not None and pi in welded[target]:
            ops0 = welded[target][pi][0]
            g0 = objsel.geom_from_ops(ops0, eo=(u == CUT))
            if g0 is not None:
                g = objsel.close_gaps(unary_union([g0, g]))
        if target is None:
            sk = ("SEL", name, round(float(off or 0), 2), bool(rest and rest[0]), rnd)
            if own is not None:
                sk = sk + (tuple(own),)
            target = ((sk, ()), u)
            content[target] = (name, tuple(lab) if lab is not None else None)
            welded.setdefault(target, {})
            if pi in welded[target]:          # zweite Zuweisung mit gleichen Werten (z. B. Form-Kontur): vereinigen
                g0 = welded[target][pi][2] if len(welded[target][pi]) > 2 else None
                if g0 is not None:
                    try:
                        g = unary_union([g0, g])
                    except Exception:
                        pass
        if u == CUT and target[0][0][0] != "SELG":
            # Teile sammeln: Kurven (263) bleiben, solange sich die Teile nicht überlappen
            lst = parts.get((target, pi))
            if lst is None:
                lst = []
                prev = welded[target].get(pi)
                if prev is not None:        # Kontur aus einer Farbregel bzw. schon eingetragen
                    g0 = prev[2] if len(prev) > 2 and prev[2] is not None else objsel.geom_from_ops(prev[0], eo=True)
                    lst.append((g0, _ops_path_only(prev[0]), False))
                parts[(target, pi)] = lst
            g_raw = sel_cut_shape(sel[skey], off, bool(rest and rest[0]), rnd) if cv else None
            if cv and not off and g_raw is not None:
                for gc, subs, _op in cv:
                    gp = gc
                    try:
                        if not bool(rest and rest[0]):
                            gp = _outer_only(gc)
                            subs = [sb for sb in subs if _outer_sub(sb, gp)]
                    except Exception:
                        pass
                    lst.append((gp, curve_ops(subs) or None, False))
            else:
                lst.append((sel_cut_shape(sel[skey], off, bool(rest and rest[0]), rnd), None, bool(off)))
            ops, n, G = _cut_pieces_ops(lst)
            if n:
                welded[target][pi] = (ops, 1, G)
            continue
        if u != CUT:
            # 274: Weiß/Lack je Element (Kombination aus PrimeView) ein eigener Pfad; nur Überlappendes wird vereinigt
            lst = fparts.get((target, pi))
            if lst is None:
                lst = []
                prev = welded[target].get(pi)
                cp = (color_parts or {}).get((target, pi))
                if cp:                              # 280: Elemente der Farbregel bleiben einzeln
                    lst.extend(cp)
                elif prev is not None:
                    g0 = prev[2] if len(prev) > 2 and prev[2] is not None else objsel.geom_from_ops(prev[0], eo=False)
                    if g0 is not None and not g0.is_empty:
                        lst.append(g0)
                fparts[(target, pi)] = lst
            el = curves.get(("FILLPARTS",) + tuple(skey))
            lst.extend(el if el else [sel[skey]])
            ops, G = _fill_pieces_ops(lst)
            if ops:
                welded[target][pi] = (ops, 1, G)
            continue
        # ohne Abstand exakt auf der Objektkante (keine neu angepassten Kurven), mit Abstand geglättet
        ops, n = objsel.geom_ops(g, fill=(u != CUT), smooth=bool(u == CUT and off))
        if n:
            welded[target][pi] = (ops, 1, g)


def _outer_sub(sub, outer):
    """Liegt der Teilpfad auf dem Außenrand der Fläche (nicht auf einem geschlossenen Loch)?"""
    from . import vecedit
    pts = vecedit.flatten(dict(sub, closed=True))
    if len(pts) < 2:
        return False
    from shapely.geometry import LineString
    try:
        return LineString(pts).distance(outer.boundary) < 0.5 and \
            outer.boundary.buffer(0.5).contains(LineString(pts).interpolate(0.5, normalized=True))
    except Exception:
        return True


def rename_finish_spots(pdf):
    """278: RDG_GLOSS → Varnish, RDG_WHITE → White in allen Farbräumen der Datei (Alternativfarbe bleibt).
    Rückgabe: Anzahl umbenannter Farbräume."""
    ren = {(("Sep", old),): (new, None) for old, new in FINISH_RENAME.items()}
    try:
        return _rename_spots(pdf, ren)
    except Exception:
        return 0


def _rename_spots(pdf, renames, protect=()):
    """Vorhandene Spotfarben umbenennen (Seiteninhalt bleibt unverändert, Tonwerte bleiben).
    renames: {spot_key(alt): (neuer Name, Lab oder None)} – mit Lab wird die Alternativfarbe der
    Bibliothekswert, sonst bleibt die bisherige Alternativfarbe."""
    by_name = {}
    for k, v in renames.items():
        name, lab = (v[0], v[1] if len(v) > 1 else None) if isinstance(v, tuple) else (v, None)
        by_name[k[0][1]] = (name, lab)
    n = 0
    done = set()

    def fix(arr):
        nonlocal n
        old = spot_name_of(arr)
        if old is None or old not in by_name:
            return
        try:
            if arr.is_indirect:
                if arr.objgen in protect:
                    return
                if arr.objgen in done:
                    return
                done.add(arr.objgen)
        except Exception:
            pass
        name, lab = by_name[old]
        if str(arr[0]) == "/Separation":
            arr[1] = pikepdf.Name("/" + name)
        else:
            arr[1] = pikepdf.Array([pikepdf.Name("/" + name)])
            if len(arr) > 4:
                del arr[4]          # Attribute (Colorants) gehören zum alten Namen
        if lab is not None:
            arr[2] = pikepdf.Array([pikepdf.Name("/Lab"), pikepdf.Dictionary(
                WhitePoint=[0.9642, 1.0, 0.8249], Range=[-128, 127, -128, 127])])
            arr[3] = pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[100.0, 0.0, 0.0],
                                        C1=[round(float(v), 3) for v in lab], N=1)
        n += 1

    for obj in pdf.objects:
        if isinstance(obj, pikepdf.Array):
            fix(obj)
    seen = set()

    def walk(res, depth=0):
        if not isinstance(res, pikepdf.Dictionary) or depth > 12:
            return
        try:
            if res.is_indirect:
                if res.objgen in seen:
                    return
                seen.add(res.objgen)
        except Exception:
            pass
        csd = res.get("/ColorSpace")
        if isinstance(csd, pikepdf.Dictionary):
            for k in list(csd.keys()):
                fix(csd[k])
        shd = res.get("/Shading")
        if isinstance(shd, pikepdf.Dictionary):
            for k in list(shd.keys()):
                cs = shd[k].get("/ColorSpace")
                if cs is not None:
                    fix(cs)
        xd = res.get("/XObject")
        if isinstance(xd, pikepdf.Dictionary):
            for k in list(xd.keys()):
                x = xd[k]
                st = str(x.get("/Subtype"))
                if st == "/Form":
                    walk(x.get("/Resources"), depth + 1)
                elif st == "/Image" and x.get("/ColorSpace") is not None:
                    fix(x.get("/ColorSpace"))
        pd = res.get("/Pattern")
        if isinstance(pd, pikepdf.Dictionary):
            for k in list(pd.keys()):
                pat = pd[k]
                walk(pat.get("/Resources"), depth + 1)
                sh = pat.get("/Shading")
                if sh is not None and sh.get("/ColorSpace") is not None:
                    fix(sh.get("/ColorSpace"))
    for page in pdf.pages:
        node, k = page.obj, 0
        while node is not None and k < 50:
            if "/Resources" in node:
                walk(node.get("/Resources"))
                break
            node = node.get("/Parent")
            k += 1
    return n


# ---------------------------------------------------------------------------
# Anzeige der Farbwerte
# ---------------------------------------------------------------------------
def _f(v):
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def space_label(space):
    if is_spot(space):
        return "Spotfarbe"
    if isinstance(space, tuple):
        return {1: "Grau (ICC)", 3: "RGB (ICC)", 4: "CMYK (ICC)"}.get(space[-1], "ICC")
    return {"G": "Grau", "RGB": "RGB", "CMYK": "CMYK"}[space]


def values_label(key):
    space, vals = key
    if is_spot(space):
        return space[1]
    n = ncomp(space)
    if n == 4:
        return " · ".join(f"{c} {_f(v * 100)}" for c, v in zip("CMYK", vals))
    if n == 3:
        return " · ".join(f"{c} {round(v * 255)}" for c, v in zip("RGB", vals))
    return f"Schwarz {_f((1 - vals[0]) * 100)} %"


def temp_dir():
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "PrimeView", "Farben")
    os.makedirs(d, exist_ok=True)
    return d


def cleanup_old(max_age=86400):
    import glob
    import time
    now = time.time()
    for f in glob.glob(os.path.join(temp_dir(), "*.pdf")):
        try:
            if now - os.path.getmtime(f) > max_age:
                os.remove(f)
        except OSError:
            pass
