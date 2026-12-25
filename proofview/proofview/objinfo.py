"""Aufbereitung der Objekt-Eigenschaften für das Infofenster."""
import html
import math

from .geometry import MM_PER_PT

PROCESS_SHORT = {"Cyan": "C", "Magenta": "M", "Yellow": "Y", "Black": "K"}

FILTERS = {
    "DCTDecode": "JPEG", "FlateDecode": "ZIP (verlustfrei)", "JPXDecode": "JPEG 2000",
    "JBIG2Decode": "JBIG2", "CCITTFaxDecode": "CCITT (Fax, 1 Bit)", "RunLengthDecode": "RLE",
    "LZWDecode": "LZW", "ASCII85Decode": "ASCII85", "ASCIIHexDecode": "ASCIIHex",
}

TEXT_MODES = {
    0: "Fläche (normal)", 1: "nur Kontur", 2: "Fläche + Kontur", 3: "unsichtbar (z. B. OCR-Text)",
    4: "Fläche, als Beschneidungspfad", 5: "Kontur, als Beschneidungspfad",
    6: "Fläche + Kontur, als Beschneidungspfad", 7: "nur Beschneidungspfad (unsichtbar)",
}


def _n(v, dec=1):
    s = f"{v:.{dec}f}".replace(".", ",")
    if dec and s.endswith("," + "0" * dec):
        s = s[: -(dec + 1)]
    return s


def _pct(v):
    return _n(v * 100, 1)


def fmt_color(col):
    """col = (Familie, Bezeichnung, Werte|None, Kanalnamen)."""
    if col is None:
        return "–"
    fam, label, vals, names = col
    e = html.escape
    icc = ""
    if label.startswith("ICC") and "(" in label:
        icc = " <span style='color:gray'>(" + e(label[label.index("(") + 1:].rstrip(")")) + ")</span>"
    if vals is None:
        return e(label)
    if names:
        parts = []
        for nm, v in zip(names, vals):
            if nm in PROCESS_SHORT:
                parts.append(f"{PROCESS_SHORT[nm]} {_pct(v)}")
            else:
                parts.append(f"„{e(nm)}“ {_pct(v)}")
        return " · ".join(parts) + " %"
    if fam == "CMYK" and len(vals) >= 4:
        return "C {} · M {} · Y {} · K {} %".format(*(_pct(v) for v in vals[:4])) + icc
    if fam == "Gray" and vals:
        return f"Grau: K {_pct(1 - vals[0])} %" + icc
    if fam == "RGB" and len(vals) >= 3:
        return "R {} · G {} · B {}".format(*(round(v * 255) for v in vals[:3])) + \
               (icc or " <span style='color:gray'>(DeviceRGB)</span>")
    if fam == "Lab" and len(vals) >= 3:
        return f"L* {_n(vals[0])} · a* {_n(vals[1])} · b* {_n(vals[2])}"
    if fam == "Pattern":
        return "Muster / Verlauf"
    if "Indexed" in label and vals:
        return f"{e(label)}, Index {int(vals[0])}"
    return f"{e(label)} " + " / ".join(_n(v, 3) for v in vals)


def _ncomp(cs):
    fam, label, _vals, names = cs
    if "Indexed" in label:
        return 1
    if names:
        return len(names)
    return {"Gray": 1, "RGB": 3, "CMYK": 4, "Lab": 3}.get(fam, 1)


def _size(nbytes):
    if nbytes >= 1024 * 1024:
        return f"{_n(nbytes / 1024 / 1024, 1)} MB"
    if nbytes >= 1024:
        return f"{_n(nbytes / 1024, 0)} KB"
    return f"{nbytes} Byte"


def _overprint(o):
    parts = []
    if o.get("op_fill") is not None:
        parts.append("Fläche " + ("<b>ja</b>" if o["op_fill"] else "nein"))
    if o.get("op_stroke") is not None:
        parts.append("Kontur " + ("<b>ja</b>" if o["op_stroke"] else "nein"))
    if not parts:
        return None
    s = " · ".join(parts)
    if o.get("op_fill") or o.get("op_stroke"):
        s += (" · Modus OPM 1 (nicht-null)" if o.get("opm") == 1 else " · Modus OPM 0 (Standard)")
    return s


def _transparency(o, image=False):
    parts = []
    if image:
        if o.get("smask"):
            parts.append("Alphakanal (Soft-Maske)")
        if o.get("mask"):
            parts.append("Freistellungsmaske")
        if o.get("gs_smask"):
            parts.append("Soft-Maske (Grafikzustand)")
    elif o.get("smask"):
        parts.append("Soft-Maske")
    ca, CA = o.get("ca", 1.0), o.get("CA", 1.0)
    if ca < 1 or CA < 1:
        if abs(ca - CA) < 0.005 or o.get("stroke") is None:
            parts.append(f"Deckkraft {round(ca * 100)} %")
        else:
            parts.append(f"Deckkraft Fläche {round(ca * 100)} %, Kontur {round(CA * 100)} %")
    if o.get("bm") not in (None, "Normal", "Compatible"):
        parts.append(f"Füllmethode {html.escape(o['bm'])}")
    return ", ".join(parts) if parts else "keine"


def _position(o, geom, view_rot=0):
    """Position (links/oben) und Größe in mm, bezogen auf das Endformat – wie angezeigt."""
    left, top, w, h = geom.view_rect_mm(o["bbox"], view_rot)
    txt = (f"x {_n(left)} · y {_n(top)} mm (ab Endformat links oben), "
           f"Größe {_n(w)} × {_n(h)} mm")
    if view_rot % 360:
        txt += f" <span style='color:gray'>(Ansicht {view_rot % 360}° gedreht)</span>"
    return txt


def _bleed_relation(box, geom, view_rot=0):
    over, touch = geom.view_sides(box, view_rot)
    if over:
        return "reicht in den Beschnitt: " + ", ".join(over)
    if touch:
        return "<b>endet genau am Endformat</b> (" + ", ".join(touch) + ") – kein Beschnitt"
    return "liegt innerhalb des Endformats"


def _image_rows(o, geom, image_uses, view_rot=0):
    rows = []
    a, b, c, d = o["ctm"]
    wpt, hpt = math.hypot(a, b), math.hypot(c, d)
    f = MM_PER_PT * geom.user_unit
    w, h = o["w"], o["h"]
    rows.append(("Pixel", f"{w} × {h} px, {o['bpc']} Bit"))
    rows.append(("Platziert", f"{_n(wpt * f)} × {_n(hpt * f)} mm"))
    if wpt > 0 and hpt > 0:
        px, py = w / (wpt * geom.user_unit / 72), h / (hpt * geom.user_unit / 72)
        res = f"{px:.0f} × {py:.0f} ppi"
        rows.append(("Effektive Auflösung", res))
    # Lage
    lage = []
    det = a * d - b * c
    if det < 0:
        # Spiegelung an der Bildvertikalen herausrechnen, dann Restdrehung bestimmen
        rot = math.degrees(math.atan2(-b, -a))
        if abs(abs(rot) - 180) <= 0.05:
            lage.append("<b>vertikal gespiegelt</b>")
            rot = 0.0
        else:
            lage.append("<b>horizontal gespiegelt</b>")
    else:
        rot = math.degrees(math.atan2(b, a))
    if abs(rot) > 0.05 and abs(abs(rot) - 360) > 0.05:
        lage.append(f"gedreht um {_n(rot)}°")
    if wpt > 0 and hpt > 0:
        cosang = (a * c + b * d) / (wpt * hpt)
        shear = 90 - math.degrees(math.acos(max(-1, min(1, abs(cosang)))))
        if shear > 0.2:
            lage.append(f"<b>geschert um {_n(shear)}°</b>")
        if w and h:
            sx, sy = (wpt / w), (hpt / h)
            if abs(sx - sy) / max(sx, sy) > 0.01:
                lage.append(f"<b>verzerrt</b> (horizontal {_n(sx / sy * 100)} % der vertikalen Skalierung)")
    rows.append(("Lage", ", ".join(lage) if lage else "unverändert (nicht gedreht, gespiegelt oder verzerrt)"))
    rows.append(("Beschnitt", _bleed_relation(o.get("full_bbox", o["bbox"]), geom, view_rot)))
    # Farbe
    cs = o["cs"]
    rows.append(("Farbraum", fmt_color(cs)))
    if o.get("spots"):
        names = cs[3]
        kind = {2: "Duplex", 3: "Triplex", 4: "Quadruplex"}.get(len(names), "Mehrkanal") if names else ""
        rows.append(("Spotfarben im Bild",
                     (kind + ": " if kind else "") + ", ".join(f"„{html.escape(s)}“" for s in names)))
    # Kompression
    filters = [FILTERS.get(x, x) for x in o.get("filters", []) if x not in ("ASCII85Decode", "ASCIIHexDecode")]
    comp = " + ".join(filters) if filters else "unkomprimiert"
    raw = w * h * _ncomp(cs) * o["bpc"] / 8
    data = o.get("length", 0)
    size = _size(data) if data else "?"
    if data and raw and filters:
        size += f" (unkomprimiert {_size(raw)}, Faktor 1:{_n(raw / data, 1)})"
    rows.append(("Kompression", comp))
    rows.append(("Datenmenge", size))
    rows.append(("Transparenz", _transparency(o, image=True)))
    uses = image_uses.get(o.get("objgen"), 1) if o.get("objgen") else 1
    rows.append(("Verwendung", f"<b>wird {uses}× im Dokument verwendet</b>" if uses > 1
                 else "einmal im Dokument verwendet"))
    if o.get("op_fill"):
        rows.append(("Überdrucken", _overprint(o)))
    return rows


def object_rows(o, geom, image_uses=None, doc_has_layers=False, view_rot=0):
    """Liste von (Bezeichnung, HTML-Wert)."""
    image_uses = image_uses or {}
    rows = [("Position", _position(o, geom, view_rot))]
    if o.get("annot"):
        from .annots import annot_rows
        return rows + annot_rows(o)
    kind = o["kind"]
    if kind == "Bild":
        rows += _image_rows(o, geom, image_uses, view_rot)
    elif kind == "Text":
        font = o.get("font") or "?"
        if len(font) > 7 and font[6] == "+" and font[:6].isupper():
            font = font[7:] + " <span style='color:gray'>(Teilmenge)</span>"
        else:
            font = html.escape(font)
        rows.append(("Schrift", font))
        size = o.get("size_pt", 0)
        cap = o.get("cap", 0)
        if cap and cap > 0:
            cap_mm = size * cap / 1000 * MM_PER_PT
            cap_txt = f"{_n(cap_mm, 2)} mm"
        else:
            cap_txt = f"ca. {_n(size * 0.7 * MM_PER_PT, 2)} mm (geschätzt)"
        rows.append(("Schriftgröße", f"{_n(size, 2)} pt · Versalhöhe {cap_txt}"))
        rows.append(("Darstellung", TEXT_MODES.get(o.get("tr", 0), str(o.get("tr")))))
        if o.get("fill") is not None:
            rows.append(("Farbe", fmt_color(o["fill"])))
        if o.get("stroke") is not None:
            rows.append(("Kontur", fmt_color(o["stroke"]) + f", {_n(o.get('lw_mm') or 0, 3)} mm"))
        op = _overprint(o)
        if op:
            rows.append(("Überdrucken", op))
        rows.append(("Transparenz", _transparency(o)))
    else:
        if o.get("fill") is not None:
            rows.append(("Füllung", fmt_color(o["fill"])))
        if o.get("stroke") is not None:
            lw = o.get("lw_mm") or 0
            rows.append(("Kontur", fmt_color(o["stroke"])))
            rows.append(("Linienstärke", f"{_n(lw, 3)} mm ({_n(lw / MM_PER_PT, 2)} pt)"
                         + (" – <b>Haarlinie</b>" if lw == 0 else "")))
        if o.get("_geo"):
            rows.append(("Pfad", _path_info(o["_geo"])))
        op = _overprint(o)
        if op:
            rows.append(("Überdrucken", op))
        rows.append(("Transparenz", _transparency(o)))
    if o.get("layer"):
        rows.append(("Ebene", html.escape(o["layer"])))
    elif doc_has_layers:
        rows.append(("Ebene", "<span style='color:gray'>keiner Ebene zugeordnet</span>"))
    return rows


def _path_info(geo):
    """Pfadangaben aus der Geometrie (Szenenkoordinaten = pt)."""
    import math
    length, closed_n = 0.0, 0
    for closed, pts in geo:
        seq = list(pts) + ([pts[0]] if closed and len(pts) > 2 else [])
        length += sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(seq, seq[1:]))
        closed_n += bool(closed)
    n = len(geo)
    if n == 1:
        kind = "geschlossen" if closed_n else "offen"
    else:
        kind = f"{n} Teilpfade ({closed_n} geschlossen)"
    return f"{kind}, Länge {_n(length * MM_PER_PT, 1)} mm"


def object_html(o, geom, image_uses=None, doc_has_layers=False, view_rot=0):
    rows = object_rows(o, geom, image_uses, doc_has_layers, view_rot)
    trs = "".join(f"<tr><td style='color:gray;padding-right:10px;white-space:nowrap'>{k}</td>"
                  f"<td>{v}</td></tr>" for k, v in rows)
    return f"<table cellspacing='0' cellpadding='1'>{trs}</table>"


def object_colors(o):
    """Alle Farb-Tupel des Objekts (für die Zuordnung zu Spotfarben-Einträgen)."""
    out = []
    for key in ("fill", "stroke", "cs"):
        c = o.get(key)
        if c:
            out.append(c)
    return out
