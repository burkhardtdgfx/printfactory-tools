"""Ebenen (PDF Optional Content) für Druck, Weiß, Lack und „Schnittkontur + Überfüllung“ (PrimeView 1.8.32, 1.9.4).

Seiten, die PrimeView ergänzt (Weiß, Lack, Schneidekontur, Überfüllung) oder die Schneidelinien enthalten, bekommen
PDF-Ebenen:
  Druck                         der ursprüngliche Seiteninhalt
  Schnittkontur + Überfüllung   die Verlängerung der Objekte an der Schneidekontur (`/PVbleed BMC … EMC`) und alle
                                Schneidekonturen (`/PVcut BMC … EMC`): von PrimeView erzeugte und – seit 1.9.4 –
                                die Schneidelinien der Datei (cutlayer.py); Überfüllung über dem Druck und unter
                                Weiß/Lack, Schneidekonturen ganz oben (zwei Blöcke derselben Ebene)
  Weiß                          die verschmolzene Weißfläche (White)
  Lack                          die verschmolzene Lackfläche (Varnish)
Bis 1.9.3 hieß die Ebene „Überfüllung“ und enthielt nur die Überfüllung (Schlüssel `ueb` bleibt für ältere Dateien).
Der PrintFactory Editor legt die Schneidelinien anhand der Spotfarbe ohnehin in seine Ebene „CutContour“.

Alle Ebenen werden eingeschaltet geschrieben: eine im PDF ausgeschaltete Ebene übernimmt der PrintFactory Editor als
„No Output“ (wird nicht ausgegeben). Ebenennamen als UTF-16 (sonst liest PrintFactory „ß“ nicht).
Ein- und Ausblenden in PrimeView wirkt nur auf die Anzeige (render.PdfOpener), nie auf die Datei.
"""
import pikepdf

DRUCK, WEISS, LACK, UEB = "druck", "weiss", "lack", "ueb"
SCHNITT = "schnitt"                      # Eintrag in PrimeView: Schneidekontur + Überfüllung
ORDER = (DRUCK, UEB, WEISS, LACK)     # Stapelfolge (unten → oben)
NAMES = {DRUCK: "Druck", WEISS: "Weiß", LACK: "Lack", UEB: "Schnittkontur + Überfüllung"}
PROP = {k: f"/PVL{k}" for k in ORDER}    # Name in /Properties der Seite
CUT_TAG = "/PVcut"
BLEED_TAG = "/PVbleed"
UI = ((DRUCK, "Druck"), (WEISS, "Weiß"), (LACK, "Lack"), (SCHNITT, "Schnittkontur + Überfüllung"))


def u16(text):
    return pikepdf.String(b"\xfe\xff" + text.encode("utf-16-be"))


class Builder:
    """Ebenen einer PDF beim Schreiben (je Datei ein OCG je Ebene)."""

    def __init__(self, pdf):
        self.pdf = pdf
        self.ocgs = {}

    def ocg(self, key):
        g = self.ocgs.get(key)
        if g is None:
            g = self.pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.OCG, Name=u16(NAMES[key]),
                                                          PVLayer=pikepdf.Name("/" + key)))
            self.ocgs[key] = g
        return g

    def prop(self, res, key):
        """OCG der Ebene in die Ressourcen der Seite eintragen, Name für `/OC <Name> BDC` zurückgeben."""
        props = res.get("/Properties")
        if not isinstance(props, pikepdf.Dictionary):
            props = pikepdf.Dictionary()
            res["/Properties"] = props
        props[PROP[key]] = self.ocg(key)
        return pikepdf.Name(PROP[key])

    def finish(self):
        if self.ocgs:
            finalize(self.pdf)


def wrap(ops, name):
    """Befehle in `/OC name BDC … EMC` klammern."""
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    return [CSI([pikepdf.Name("/OC"), name], OP("BDC"))] + list(ops) + [CSI([], OP("EMC"))]


def _is_ours(g):
    try:
        return isinstance(g, pikepdf.Dictionary) and "/PVLayer" in g
    except Exception:
        return False


def finalize(pdf):
    """Ebenen von PrimeView vereinheitlichen (je Ebene EIN OCG, auch nach dem Zusammenstellen mehrerer Quellen) und in
    /OCProperties eintragen – eingeschaltet, Reihenfolge Druck, Weiß, Lack, Überfüllung. Fremde Ebenen bleiben.
    Rückgabe: Anzahl Ebenen von PrimeView."""
    canon = {}
    for page in pdf.pages:
        res = page.obj.get("/Resources")
        props = res.get("/Properties") if isinstance(res, pikepdf.Dictionary) else None
        if not isinstance(props, pikepdf.Dictionary):
            continue
        for k in list(props.keys()):
            g = props[k]
            if not _is_ours(g):
                continue
            key = str(g.get("/PVLayer"))[1:]
            if key not in canon:
                canon[key] = g if g.is_indirect else pdf.make_indirect(g)
            props[k] = canon[key]
    ocp = pdf.Root.get("/OCProperties")
    old = []
    if isinstance(ocp, pikepdf.Dictionary):
        old = [g for g in ocp.get("/OCGs", []) if not _is_ours(g)]
    if not canon:
        if isinstance(ocp, pikepdf.Dictionary):
            _drop_from(ocp)
        return 0
    ours = [canon[k] for k in ORDER if k in canon]
    if not isinstance(ocp, pikepdf.Dictionary):
        ocp = pikepdf.Dictionary(OCGs=pikepdf.Array([]), D=pikepdf.Dictionary(Name=pikepdf.String("PrimeView")))
        pdf.Root["/OCProperties"] = ocp
    d = ocp.get("/D")
    if not isinstance(d, pikepdf.Dictionary):
        d = pikepdf.Dictionary()
        ocp["/D"] = d
    ocp["/OCGs"] = pikepdf.Array(old + ours)
    order = [x for x in (d.get("/Order") or []) if not _is_ours(x)]
    d["/Order"] = pikepdf.Array(ours + order)
    on = [x for x in (d.get("/ON") or []) if not _is_ours(x)]
    d["/ON"] = pikepdf.Array(on + ours)
    if "/OFF" in d:
        d["/OFF"] = pikepdf.Array([x for x in d["/OFF"] if not _is_ours(x)])
    if "/BaseState" in d and str(d["/BaseState"]) != "/ON":
        pass                                  # fremde Grundeinstellung bleibt; unsere stehen in /ON
    return len(ours)


def _drop_from(ocp):
    ocp["/OCGs"] = pikepdf.Array([g for g in ocp.get("/OCGs", []) if not _is_ours(g)])
    d = ocp.get("/D")
    if isinstance(d, pikepdf.Dictionary):
        for k in ("/Order", "/ON", "/OFF"):
            if k in d:
                d[k] = pikepdf.Array([x for x in d[k] if not _is_ours(x)])


def drop(pdf):
    """Ebenen von PrimeView entfernen (nach dem Entfernen des Marked Content, z. B. für CorelDRAW/CoCut)."""
    ocp = pdf.Root.get("/OCProperties")
    if isinstance(ocp, pikepdf.Dictionary):
        _drop_from(ocp)
        if not len(ocp.get("/OCGs", [])):
            del pdf.Root["/OCProperties"]
    for page in pdf.pages:
        res = page.obj.get("/Resources")
        props = res.get("/Properties") if isinstance(res, pikepdf.Dictionary) else None
        if isinstance(props, pikepdf.Dictionary):
            for k in list(props.keys()):
                if _is_ours(props[k]):
                    del props[k]


def classify(o):
    """Ebene eines Objekts der Objektauswahl (PageObj): Schneidekontur → SCHNITT, Weiß-/Lackfläche → WEISS/LACK,
    sonst DRUCK."""
    from . import corel
    from .outline import finish_kind
    try:
        if o.scol is not None and isinstance(o.scol[0], tuple) and corel.is_cut_space(o.scol[0]):
            return SCHNITT
        col = o.fcol if o.fills else o.scol
        if col is not None and isinstance(col[0], tuple) and col[0] and col[0][0] == "Sep":
            k = finish_kind(str(col[0][1]).lstrip("/"))
            if k == "white":
                return WEISS
            if k == "varnish":
                return LACK
    except Exception:
        pass
    return DRUCK
