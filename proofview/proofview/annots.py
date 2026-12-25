"""Anmerkungen (Kommentare, Formularfelder …) einer Seite – für Klick-Infos und Preflight.

Anmerkungen gehören nicht zum Seiteninhalt, werden aber angezeigt und je nach
RIP-Einstellung mitgedruckt. Formularfelder (Widgets) können mit ihrem Hintergrund
Seiteninhalt verdecken.
"""
import html
import math

TYPE_DE = {
    "Text": "Notiz", "FreeText": "Freitext", "Line": "Linie", "Square": "Rechteck",
    "Circle": "Ellipse", "Polygon": "Polygon", "PolyLine": "Polylinie", "Ink": "Freihand",
    "Highlight": "Hervorhebung", "Underline": "Unterstreichung", "StrikeOut": "Durchstreichung",
    "Squiggly": "Wellenlinie", "Stamp": "Stempel", "Caret": "Einfügemarke",
    "FileAttachment": "Dateianhang", "Sound": "Ton", "Movie": "Film", "Screen": "Bildschirm",
    "Widget": "Formularfeld", "Redact": "Schwärzung", "Watermark": "Wasserzeichen",
    "PrinterMark": "Druckermarke", "TrapNet": "Überfüllungsnetz", "3D": "3D-Objekt",
    "RichMedia": "Multimedia",
}
SKIP = {"Link", "Popup"}

# Annotation-Flags (PDF 12.5.3)
F_HIDDEN, F_PRINT, F_NOVIEW = 2, 4, 32


def _num(v, default=0.0):
    try:
        return float(v)
    except Exception:
        return default


def _inh(a, key):
    """Feldattribut, ggf. vom übergeordneten Feld geerbt (Formularfelder)."""
    node, depth = a, 0
    while node is not None and depth < 20:
        if key in node:
            return node.get(key)
        node = node.get("/Parent")
        depth += 1
    return None


def _field_name(a):
    parts, node, depth = [], a, 0
    while node is not None and depth < 20:
        t = node.get("/T")
        if t is not None:
            parts.append(str(t))
        node = node.get("/Parent")
        depth += 1
    return ".".join(reversed(parts))


def _widget_type(a):
    ft = str(_inh(a, "/FT") or "").lstrip("/")
    ff = int(_num(_inh(a, "/Ff"), 0))
    if ft == "Tx":
        return "Textfeld"
    if ft == "Ch":
        return "Kombinationsfeld" if ff & (1 << 17) else "Listenfeld"
    if ft == "Btn":
        if ff & (1 << 16):
            return "Schaltfläche"
        return "Optionsfeld" if ff & (1 << 15) else "Kontrollkästchen"
    if ft == "Sig":
        return "Unterschriftsfeld"
    return "Formularfeld"


def _color(arr):
    try:
        v = [float(x) for x in arr]
    except Exception:
        return None
    if len(v) == 1:
        return ("Grau", v)
    if len(v) == 3:
        return ("RGB", v)
    if len(v) == 4:
        return ("CMYK", v)
    return None


def _pairs(arr):
    v = [_num(x) for x in arr]
    return [(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]


def page_annotations(page_obj):
    """Liste der druck-/anzeigerelevanten Anmerkungen einer pikepdf-Seite."""
    out = []
    annots = page_obj.get("/Annots")
    if not annots:
        return out
    for a in annots:
        try:
            st = str(a.get("/Subtype", "")).lstrip("/")
            if st in SKIP or "/Rect" not in a:
                continue
            r = [_num(x) for x in a.Rect]
            box = (min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))
            flags = int(_num(a.get("/F"), 0))
            bs = a.get("/BS")
            if bs is not None and "/W" in bs:
                bw = _num(bs.W, 1)
            elif "/Border" in a and len(a.Border) >= 3:
                bw = _num(a.Border[2], 1)
            else:
                bw = 1.0
            be = a.get("/BE")
            cloudy = bool(be is not None and str(be.get("/S", "")) == "/C")
            d = {
                "annot": True, "subtype": st, "bbox": box, "flags": flags, "bw": bw,
                "cloudy": cloudy, "has_ap": "/AP" in a,
                "color": _color(a.get("/C") or []) if "/C" in a else None,
                "icolor": _color(a.get("/IC") or []) if "/IC" in a else None,
            }
            name = TYPE_DE.get(st, st)
            if st == "Widget":
                d["wtype"] = _widget_type(a)
                d["fname"] = _field_name(a)
                mk = a.get("/MK")
                if mk is not None and "/BG" in mk:
                    d["bg"] = _color(mk.BG)
                d["kind"] = f"Formularfeld · {d['wtype']}"
            else:
                if "/T" in a:
                    d["author"] = str(a.T)
                if "/Contents" in a:
                    d["contents"] = str(a.Contents)
                d["kind"] = f"Anmerkung · {name}" + (" (Wolke)" if cloudy else "")
            # Geometrie für die Trefferprüfung (PDF-Koordinaten)
            geo = []
            if st == "Ink" and "/InkList" in a:
                geo = [(False, _pairs(lst)) for lst in a.InkList]
            elif st in ("Polygon", "PolyLine") and "/Vertices" in a:
                geo = [(st == "Polygon", _pairs(a.Vertices))]
            elif st == "Line" and "/L" in a:
                geo = [(False, _pairs(a.L))]
            elif st in ("Square", "Circle") and d["icolor"] is None:
                rd = [_num(x) for x in a.get("/RD", [0, 0, 0, 0])] + [0, 0, 0, 0]
                x0, y0 = box[0] + rd[0], box[1] + rd[3]
                x1, y1 = box[2] - rd[2], box[3] - rd[1]
                if st == "Square":
                    geo = [(True, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])]
                else:
                    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
                    geo = [(True, [(cx + rx * math.cos(t * math.pi / 24),
                                    cy + ry * math.sin(t * math.pi / 24)) for t in range(48)])]
            d["geo"] = [g for g in geo if len(g[1]) >= 2]
            out.append(d)
        except Exception:
            continue
    return out


def _fmt_col(c):
    if not c:
        return None
    fam, v = c
    if fam == "RGB":
        rgb = tuple(int(round(max(0, min(1, x)) * 255)) for x in v)
        sw = (f"<span style='background:#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x};"
              f"color:#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}'>████</span> ")
        return sw + "RGB " + " / ".join(str(x) for x in rgb)
    if fam == "CMYK":
        return "CMYK " + " / ".join(f"{x * 100:.0f}" for x in v) + " %"
    return f"Grau {v[0] * 100:.0f} %"


def annot_rows(o):
    """Zusätzliche Infozeilen (Bezeichnung, HTML) für eine Anmerkung."""
    rows = []
    fl = o.get("flags", 0)
    if fl & F_HIDDEN:
        pr = "<b>ausgeblendet</b> – wird weder angezeigt noch gedruckt"
    elif fl & F_PRINT:
        pr = "<b>ja</b> (Druck-Flag gesetzt) – erscheint im Druck, wenn das RIP Anmerkungen " \
             "mitdruckt"
    else:
        pr = "nein (kein Druck-Flag) – nur Bildschirmanzeige"
    if fl & F_NOVIEW and not fl & F_HIDDEN:
        pr += ", am Bildschirm nicht sichtbar"
    rows.append(("Druckbar", pr))
    if o.get("subtype") == "Widget":
        if o.get("fname"):
            rows.append(("Feldname", html.escape(o["fname"])))
        if o.get("bg"):
            rows.append(("Hintergrund", _fmt_col(o["bg"]) +
                         " <span style='color:gray'>– kann darunterliegenden Inhalt "
                         "verdecken</span>"))
    else:
        if o.get("author"):
            rows.append(("Autor", html.escape(o["author"])))
        if o.get("contents"):
            t = o["contents"].strip()
            rows.append(("Kommentar", html.escape(t[:300] + (" …" if len(t) > 300 else ""))))
    col = _fmt_col(o.get("color"))
    if col:
        rows.append(("Farbe", col))
    icol = _fmt_col(o.get("icolor"))
    if icol:
        rows.append(("Füllung", icol))
    if o.get("subtype") not in ("Widget", "Text", "FileAttachment", "Sound") and o.get("bw"):
        from .geometry import MM_PER_PT
        rows.append(("Linienstärke", f"{o['bw']:g} pt ({o['bw'] * MM_PER_PT:.2f} mm)".replace(".", ",")))
    rows.append(("Hinweis", "<span style='color:gray'>Anmerkung, kein Seiteninhalt – liegt "
                            "über der Seite und hat keine Druckfarben-Auszüge</span>"))
    return rows


def hit(o, x, y, to_px, tol):
    """Trifft der Klick (Szenenkoordinaten) die Anmerkung? to_px: PDF -> Szene (72 dpi)."""
    geo = o.get("geo")
    if not geo:
        return True                          # flächige Anmerkung: Rechteck genügt
    extra = o.get("bw", 1) / 2 + (8 if o.get("cloudy") else 0)
    for closed, pts in geo:
        spts = [to_px(px, py) for px, py in pts]
        if _seg_dist(x, y, spts, closed) <= tol + extra:
            return True
    return False


def _seg_dist(px, py, pts, closed):
    best = 1e18
    seq = list(pts) + ([pts[0]] if closed and len(pts) > 2 else [])
    for (x0, y0), (x1, y1) in zip(seq, seq[1:]):
        dx, dy = x1 - x0, y1 - y0
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L))
        ex, ey = x0 + t * dx - px, y0 + t * dy - py
        best = min(best, ex * ex + ey * ey)
    return best ** 0.5


def summary_text(annots_by_page):
    """Detailtext für den Preflight-Eintrag."""
    kinds, widgets, printing = {}, 0, 0
    for lst in annots_by_page.values():
        for o in lst:
            k = o["kind"].split(" · ", 1)[1].replace(" (Wolke)", "") if " · " in o["kind"] else o["kind"]
            if o["subtype"] == "Widget":
                widgets += 1
                k = "Formularfeld (" + k + ")"
            kinds[k] = kinds.get(k, 0) + 1
            if o["flags"] & F_PRINT and not o["flags"] & F_HIDDEN:
                printing += 1
    total = sum(kinds.values())
    lines = ["Typen: " + ", ".join(f"{n}× {k}" for k, n in sorted(kinds.items()))]
    lines.append("Seiten: " + ", ".join(str(p) for p in sorted(annots_by_page)))
    lines.append(f"Druck-Flag gesetzt: {printing} von {total}")
    if widgets:
        lines.append(f"{widgets} Formularfeld(er) – können mit ihrem Hintergrund "
                     "Seiteninhalt verdecken.")
    lines.append("Anmerkungen werden je nach RIP-Einstellung mitgedruckt. "
                 "Klick auf eine Markierung zeigt die Details.")
    return "\n".join(lines)
