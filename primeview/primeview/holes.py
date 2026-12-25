"""Bohrmarken als Einstellung je Seite (Punkt 312, seit 1.16.15).

Bis 1.16.14 wurden Bohrmarken als Objekte in den Seiteninhalt geschrieben (über die Aufbereitung der ganzen Seite –
bei großen CAD-Plänen 10–20 s je Seite, Text wurde dabei zu Kurven). Jetzt merkt sich PrimeView je Seite nur die Werte
(`Document.page_holes`, Schlüssel = Seiten-uid). Angezeigt werden die Marken als Überlagerung in der Seitenansicht;
in die Datei kommen sie nur bei „An PrintFactory Layout übergeben“ – als eigener, angehängter Inhaltsstrom (vorne `q`,
hinten `Q` + Marken in `/PVholes BMC q … Q EMC`), der vorhandene Inhalt wird dafür nicht gelesen. Beim Speichern steht
die Einstellung als JSON in `/PVHoles` am Seitenobjekt und wird beim Öffnen wieder übernommen.

spec = {"d": Durchmesser mm, "mx", "my": Randabstand mm, "nh", "nv": Anzahl je Kante, "lw": Linienstärke mm}.
"""
import json

import pikepdf

MM = 72.0 / 25.4
KAPPA = 0.5522847498
KEY = "/PVHoles"
TAG = "/PVholes"
FIELDS = ("d", "mx", "my", "nh", "nv", "lw")


def norm(spec):
    """Gültige Angabe oder None (keine Marken)."""
    if not spec:
        return None
    try:
        s = {"d": float(spec["d"]), "mx": float(spec["mx"]), "my": float(spec["my"]), "nh": int(spec["nh"]),
             "nv": int(spec["nv"]), "lw": float(spec.get("lw", 0.25))}
    except Exception:
        return None
    if s["d"] <= 0 or (s["nh"] <= 0 and s["nv"] <= 0):
        return None
    return s


def freeze(spec):
    """Unveränderliche Form für Zustandsvergleiche (Document._state)."""
    s = norm(spec)
    return None if s is None else tuple(s[k] for k in FIELDS)


def points(box, rot, spec):
    """Mittelpunkte (PDF-Koordinaten) im Endformat box=(x0, y0, x1, y1): nh Marken je waagerechter Kante (oben/unten),
    nv je senkrechter Kante (links/rechts), gleichmäßig zwischen den Eckpositionen; Abstand der Mittelpunkte vom Rand
    mx (von links/rechts) bzw. my (von oben/unten) – bezogen auf die angezeigte Lage. Ecken zählen in beiden
    Richtungen."""
    x0, y0, x1, y1 = box
    mx_mm, my_mm, nh, nv = spec["mx"], spec["my"], spec["nh"], spec["nv"]
    if rot % 180:                                   # gedrehte Seite: Richtungen tauschen
        mx_mm, my_mm, nh, nv = my_mm, mx_mm, nv, nh
    mx, my = mx_mm * MM, my_mm * MM
    ax, bx, ay, by = x0 + mx, x1 - mx, y0 + my, y1 - my
    if ax > bx or ay > by:
        return []

    def spread(a, b, n):
        if n <= 0:
            return []
        if n == 1:
            return [(a + b) / 2]
        return [a + (b - a) * i / (n - 1) for i in range(n)]
    pts = []
    for x in spread(ax, bx, nh):
        pts += [(x, by), (x, ay)]
    for y in spread(ay, by, nv):
        pts += [(ax, y), (bx, y)]
    out = []
    for p in pts:
        if all(abs(p[0] - q[0]) > 0.01 or abs(p[1] - q[1]) > 0.01 for q in out):
            out.append(p)
    return out


def page_box(page_obj):
    """(Endformat, Gesamtdrehung /Rotate) einer Seite."""
    from . import outline
    box = outline.display_box(page_obj, "trim")
    try:
        rot = int(page_obj.get("/Rotate", 0) or 0)
    except Exception:
        rot = 0
    return box, rot


def shapes(box, rot, spec):
    """[(Mittelpunkt, Radius, halbe Kreuzlänge)] in PDF-Koordinaten."""
    r = spec["d"] / 2 * MM
    return [((cx, cy), r, r / 2) for cx, cy in points(box, rot, spec)]     # Kreuz = halber Durchmesser (302)


def _f(v):
    return f"{v:.3f}".rstrip("0").rstrip(".")


def content(box, rot, spec):
    """Inhaltsstrom der Marken (Kontur 100 % Schwarz in DeviceCMYK, runde Enden aus, gerade Linien) oder b""."""
    sh = shapes(box, rot, spec)
    if not sh:
        return b""
    lw = spec["lw"] * MM
    out = [f"{TAG} BMC q 0 0 0 1 K {_f(lw)} w 0 J 0 j 10 M [] 0 d"]
    for (cx, cy), r, h in sh:
        k = r * KAPPA
        out.append(f"{_f(cx + r)} {_f(cy)} m "
                   f"{_f(cx + r)} {_f(cy + k)} {_f(cx + k)} {_f(cy + r)} {_f(cx)} {_f(cy + r)} c "
                   f"{_f(cx - k)} {_f(cy + r)} {_f(cx - r)} {_f(cy + k)} {_f(cx - r)} {_f(cy)} c "
                   f"{_f(cx - r)} {_f(cy - k)} {_f(cx - k)} {_f(cy - r)} {_f(cx)} {_f(cy - r)} c "
                   f"{_f(cx + k)} {_f(cy - r)} {_f(cx + r)} {_f(cy - k)} {_f(cx + r)} {_f(cy)} c h S")
        out.append(f"{_f(cx - h)} {_f(cy)} m {_f(cx + h)} {_f(cy)} l {_f(cx)} {_f(cy - h)} m {_f(cx)} {_f(cy + h)} l S")
    out.append("Q EMC")
    return ("\n".join(out) + "\n").encode("ascii")


def apply(pdf, page, spec):
    """Marken an eine Seite anhängen, ohne den vorhandenen Inhalt zu lesen. Rückgabe: Anzahl Marken."""
    s = norm(spec)
    if s is None:
        return 0
    box, rot = page_box(page.obj)
    data = content(box, rot, s)
    if not data:
        return 0
    page.contents_add(pdf.make_stream(b"q\n"), prepend=True)
    page.contents_add(pdf.make_stream(b"Q\n" + data), prepend=False)
    return len(shapes(box, rot, s))


def store(page_obj, spec):
    """Einstellung am Seitenobjekt vermerken (/PVHoles) bzw. entfernen."""
    s = norm(spec)
    if s is None:
        if KEY in page_obj:
            del page_obj[KEY]
        return
    page_obj[KEY] = pikepdf.String(json.dumps(s, separators=(",", ":")))


def read(page_obj):
    """Vermerkte Einstellung einer Seite oder None."""
    try:
        v = page_obj.get(KEY)
        return norm(json.loads(str(v))) if v is not None else None
    except Exception:
        return None
