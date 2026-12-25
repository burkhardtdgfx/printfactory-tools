"""Eigenschaften der Datei und der markierten Seiten (Punkt 198, seit 1.15.1): Rechtsklick in der Miniaturleiste
„Eigenschaften …“. Liest die Angaben aus der Datei (Metadaten, Output Intent, Boxen, Farbräume, Schriften, Bilder,
Ebenen …) und gibt sie als HTML (Dialog) und als Text (Kopieren) zurück."""

import html
import os
import re
from collections import Counter

import pikepdf

MM = 25.4 / 72.0
MAX_PAGES = 30


def _date(v):
    """PDF-Datum „D:20261204215500+01'00'“ → „04.12.2026 21:55“."""
    s = str(v or "").strip()
    m = re.match(r"(?:D:)?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?", s)
    if not m:
        return s
    y, mo, d, hh, mi = m.groups()
    out = f"{d or '01'}.{mo or '01'}.{y}"
    if hh:
        out += f" {hh}:{mi or '00'}"
    return out


def _text(v):
    try:
        return str(v).strip()
    except Exception:
        return ""


def _size(n):
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB".replace(".", ",")
    return f"{max(1, round(n / 1024))} KB"


def _mm(v):
    return f"{v * MM:.1f}".replace(".", ",")


def _icc_desc(st):
    try:
        from .objsel import _icc_desc as d
        return d(st)
    except Exception:
        return ""


def _box(page, key):
    """(x0, y0, x1, y1) einer Box oder None, wenn sie in der Seite nicht steht (geerbte MediaBox zählt)."""
    try:
        b = page.obj.get(key)
        if b is None and key == "/MediaBox":
            b = page.mediabox
        if b is None:
            return None
        v = [float(x) for x in b]
        return min(v[0], v[2]), min(v[1], v[3]), max(v[0], v[2]), max(v[1], v[3])
    except Exception:
        return None


class _Scan:
    """Farbräume, Spotfarben, Überdrucken, Transparenz und Farbbefehle einer Seite samt Formen und Mustern."""

    def __init__(self):
        self.spaces = Counter()          # Beschreibung → Anzahl Verweise
        self.spots = {}                  # Name → Alternativfarbraum
        self.devices = Counter()         # "CMYK" / "RGB" / "Grau" aus k/rg/g
        self.overprint = False
        self.transp = set()
        self.seen = set()

    def cs_desc(self, cs, depth=0):
        try:
            if isinstance(cs, pikepdf.Name):
                return {"/DeviceCMYK": "DeviceCMYK", "/DeviceRGB": "DeviceRGB", "/DeviceGray": "DeviceGray",
                        "/Pattern": "Muster"}.get(str(cs), str(cs).lstrip("/"))
            if isinstance(cs, pikepdf.Array) and len(cs):
                fam = str(cs[0])
                if fam == "/ICCBased":
                    n = int(cs[1].get("/N", 0))
                    d = _icc_desc(cs[1])
                    return f"ICC {({1: 'Grau', 3: 'RGB', 4: 'CMYK'}).get(n, n)}" + (f" ({d})" if d else "")
                if fam == "/Separation":
                    name = str(cs[1]).lstrip("/")
                    if name not in ("All", "None"):
                        self.spots.setdefault(name, self.cs_desc(cs[2], depth + 1) if depth < 3 else "")
                    return f"Separation {name}"
                if fam == "/DeviceN":
                    names = [str(n).lstrip("/") for n in cs[1]]
                    alt = self.cs_desc(cs[2], depth + 1) if depth < 3 else ""
                    for n in names:
                        if n not in ("Cyan", "Magenta", "Yellow", "Black", "None", "All"):
                            self.spots.setdefault(n, alt)
                    return "DeviceN " + "/".join(names)
                if fam == "/Indexed":
                    return f"Indiziert ({int(cs[2]) + 1} Farben, Basis {self.cs_desc(cs[1], depth + 1)})"
                if fam == "/Lab":
                    return "Lab"
                if fam in ("/CalRGB", "/CalGray"):
                    return fam.lstrip("/")
                if fam == "/Pattern":
                    return "Muster"
                return fam.lstrip("/")
        except Exception:
            pass
        return "?"

    def walk(self, instrs, res, depth=0):
        if depth > 8 or not isinstance(res, pikepdf.Dictionary):
            return
        csd = res.get("/ColorSpace")
        egs = res.get("/ExtGState")
        xod = res.get("/XObject")
        pats = res.get("/Pattern")
        sh = res.get("/Shading")
        used_gs = {str(i.operands[0]) for i in instrs if not isinstance(i, pikepdf.ContentStreamInlineImage)
                   and str(i.operator) == "gs" and i.operands}
        if isinstance(egs, pikepdf.Dictionary):
            for _n, g in egs.items():
                if str(_n) not in used_gs:
                    continue
                try:
                    if bool(g.get("/OP", False)) or bool(g.get("/op", False)):
                        self.overprint = True
                    if float(g.get("/ca", 1)) < 0.999 or float(g.get("/CA", 1)) < 0.999:
                        self.transp.add("Deckkraft unter 100 %")
                    sm = g.get("/SMask")
                    if isinstance(sm, pikepdf.Dictionary):
                        self.transp.add("Weiche Maske (SMask im Grafikzustand)")
                    bm = g.get("/BM")
                    if bm is not None and str(bm if not isinstance(bm, pikepdf.Array) else bm[0]) not in (
                            "/Normal", "/Compatible"):
                        self.transp.add(f"Füllmethode {str(bm if not isinstance(bm, pikepdf.Array) else bm[0]).lstrip('/')}")
                except Exception:
                    continue
        used_sh = {str(i.operands[0]) for i in instrs if not isinstance(i, pikepdf.ContentStreamInlineImage)
                   and str(i.operator) == "sh" and i.operands}
        if isinstance(sh, pikepdf.Dictionary):
            for _n, s in sh.items():
                if str(_n) not in used_sh:
                    continue
                try:
                    self.spaces[self.cs_desc(s.get("/ColorSpace"))] += 1
                except Exception:
                    pass
        for ins in instrs:
            if isinstance(ins, pikepdf.ContentStreamInlineImage):
                continue
            op = str(ins.operator)
            if op in ("k", "K"):
                self.devices["CMYK"] += 1
            elif op in ("rg", "RG"):
                self.devices["RGB"] += 1
            elif op in ("g", "G"):
                self.devices["Grau"] += 1
            elif op in ("cs", "CS") and ins.operands:
                n = ins.operands[0]
                cs = csd.get(n) if isinstance(csd, pikepdf.Dictionary) and str(n) in csd else n
                self.spaces[self.cs_desc(cs)] += 1
            elif op in ("scn", "SCN") and ins.operands and isinstance(ins.operands[-1], pikepdf.Name):
                p = pats.get(ins.operands[-1]) if isinstance(pats, pikepdf.Dictionary) else None
                if isinstance(p, pikepdf.Object):
                    self._pattern(p, depth)
            elif op == "Do" and ins.operands and isinstance(xod, pikepdf.Dictionary):
                x = xod.get(ins.operands[0])
                if not isinstance(x, pikepdf.Stream):
                    continue
                try:
                    key = x.objgen
                except Exception:
                    key = None
                st = str(x.get("/Subtype", ""))
                if st == "/Image":
                    if not bool(x.get("/ImageMask", False)):
                        self.spaces[self.cs_desc(x.get("/ColorSpace"))] += 1
                    if isinstance(x.get("/SMask"), pikepdf.Stream):
                        self.transp.add("Bilder mit Transparenz (SMask)")
                elif st == "/Form" and key not in self.seen:
                    if key and key != (0, 0):
                        self.seen.add(key)
                    g = x.get("/Group")
                    if isinstance(g, pikepdf.Dictionary) and str(g.get("/S", "")) == "/Transparency":
                        self.transp.add("Transparenzgruppen")
                    try:
                        self.walk(list(pikepdf.parse_content_stream(x)), x.get("/Resources", res), depth + 1)
                    except Exception:
                        pass

    def _pattern(self, p, depth):
        try:
            if int(p.get("/PatternType", 0)) == 2:
                s = p.get("/Shading")
                if isinstance(s, pikepdf.Object):
                    self.spaces[self.cs_desc(s.get("/ColorSpace"))] += 1
                    self.spaces["Verlauf (Muster)"] += 1
            elif isinstance(p, pikepdf.Stream):
                self.spaces["Kachelmuster"] += 1
                self.walk(list(pikepdf.parse_content_stream(p)), p.get("/Resources"), depth + 1)
        except Exception:
            pass


def file_info(path, display_path=None):
    """[(Abschnitt, [(Feld, Wert)])] für die Datei."""
    rows = []
    dp = display_path or path
    try:
        size = os.path.getsize(dp)
    except OSError:
        size = 0
    rows.append(("Name", os.path.basename(dp)))
    rows.append(("Ordner", os.path.dirname(os.path.abspath(dp))))
    if size:
        rows.append(("Dateigröße", _size(size)))
    if display_path and os.path.abspath(display_path) != os.path.abspath(path):
        rows.append(("Hinweis", "kein PDF – Angaben aus der beim Öffnen erzeugten PDF"))
    extra = []
    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        rows.append(("Fehler", f"nicht lesbar ({e})"))
        return [("Datei", rows)]
    with pdf:
        rows.append(("PDF-Version", str(pdf.pdf_version)))
        rows.append(("Seiten", str(len(pdf.pages))))
        try:
            rows.append(("Verschlüsselt", "ja" if pdf.is_encrypted else "nein"))
            if pdf.is_encrypted:
                a = pdf.allow
                rows.append(("Rechte", ", ".join(t for t, ok in (("drucken", a.print_highres), ("ändern", a.modify_other),
                                                                 ("kopieren", a.extract)) if ok) or "eingeschränkt"))
        except Exception:
            pass
        try:
            rows.append(("Schnelle Webanzeige", "ja" if pdf.is_linearized else "nein"))
        except Exception:
            pass
        info = pdf.docinfo if pdf.trailer.get("/Info") is not None else {}
        for key, lab in (("/Title", "Titel"), ("/Author", "Autor"), ("/Subject", "Thema"), ("/Keywords", "Stichwörter"),
                         ("/Creator", "Erstellt mit"), ("/Producer", "PDF erzeugt von")):
            v = info.get(key) if info else None
            if v is not None and _text(v):
                rows.append((lab, _text(v)))
        for key, lab in (("/CreationDate", "Erstellt"), ("/ModDate", "Geändert")):
            v = info.get(key) if info else None
            if v is not None and _text(v):
                rows.append((lab, _date(v)))
        try:
            meta = pdf.open_metadata()
            px = meta.get("pdfx:GTS_PDFXVersion")
            if px:
                rows.append(("PDF/X", str(px)))
            pa = meta.get("pdfaid:part")
            if pa:
                rows.append(("PDF/A", f"{pa}{meta.get('pdfaid:conformance', '')}".upper()))
            ct = meta.get("xmp:CreatorTool")
            if ct and not any(r[0] == "Erstellt mit" for r in rows):
                rows.append(("Erstellt mit", str(ct)))
        except Exception:
            pass
        root = pdf.Root
        oi = root.get("/OutputIntents")
        if isinstance(oi, pikepdf.Array) and len(oi):
            for it in oi:
                try:
                    ident = _text(it.get("/OutputConditionIdentifier", ""))
                    inf = _text(it.get("/Info", ""))
                    prof = it.get("/DestOutputProfile")
                    d = _icc_desc(prof) if isinstance(prof, pikepdf.Stream) else ""
                    n = int(prof.get("/N", 0)) if isinstance(prof, pikepdf.Stream) else 0
                    sub = _text(it.get("/S", "")).lstrip("/")
                    rows.append(("Output Intent", ", ".join(t for t in (ident, d or inf, {1: "Grau", 3: "RGB", 4: "CMYK"}.get(n, ""),
                                                                        sub) if t)))
                except Exception:
                    continue
        else:
            rows.append(("Output Intent", "keiner"))
        ocp = root.get("/OCProperties")
        if isinstance(ocp, pikepdf.Dictionary):
            try:
                off = {o.objgen for o in (ocp.get("/D", {}).get("/OFF") or [])}
                names = [(_text(g.get("/Name", "?")), g.objgen in off) for g in ocp.get("/OCGs") or []]
                extra.append(("Ebenen", [(n, "aus" if o else "an") for n, o in names] or [("–", "keine")]))
            except Exception:
                pass
        try:
            mk = root.get("/MarkInfo")
            rows.append(("Getaggt", "ja" if isinstance(mk, pikepdf.Dictionary) and bool(mk.get("/Marked", False)) else "nein"))
        except Exception:
            pass
        af = root.get("/AcroForm")
        if isinstance(af, pikepdf.Dictionary):
            try:
                rows.append(("Formularfelder", str(len(af.get("/Fields") or []))))
            except Exception:
                pass
        try:
            n_att = len(pdf.attachments)
            if n_att:
                rows.append(("Angehängte Dateien", str(n_att)))
        except Exception:
            pass
        names = root.get("/Names")
        if isinstance(names, pikepdf.Dictionary) and "/JavaScript" in names:
            rows.append(("JavaScript", "ja"))
    return [("Datei", rows)] + extra


def page_info(path, index, po=None, title="Seite", fonts=None, prep_images=None):
    """[(Abschnitt, [(Feld, Wert)])] für eine Seite der Datei path. po = objsel.PageObjects (Objekte, Bilder)."""
    from . import outline
    out = []
    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        return [(title, [("Fehler", f"nicht lesbar ({e})")])]
    with pdf:
        page = pdf.pages[index]
        rows = []
        media = _box(page, "/MediaBox")
        for key, lab in (("/MediaBox", "MediaBox"), ("/CropBox", "CropBox"), ("/BleedBox", "BleedBox"),
                         ("/TrimBox", "TrimBox (Endformat)"), ("/ArtBox", "ArtBox")):
            b = _box(page, key)
            if b is None:
                continue
            txt = f"{_mm(b[2] - b[0])} × {_mm(b[3] - b[1])} mm"
            if media and key != "/MediaBox":
                ins = (b[0] - media[0], b[1] - media[1], media[2] - b[2], media[3] - b[3])
                if any(abs(v) > 0.05 for v in ins):
                    txt += " · Abstand zur MediaBox l/u/r/o " + "/".join(_mm(v) for v in ins) + " mm"
            rows.append((lab, txt))
        try:
            rot = int(page.obj.get("/Rotate", 0) or 0) % 360
            rows.append(("Drehung", f"{rot}°"))
        except Exception:
            pass
        uu = page.obj.get("/UserUnit")
        if uu is not None and abs(float(uu) - 1) > 1e-6:
            rows.append(("UserUnit", f"{float(uu):g} (Maße × {float(uu):g})"))
        annots = page.obj.get("/Annots")
        if isinstance(annots, pikepdf.Array) and len(annots):
            c = Counter(_text(a.get("/Subtype", "?")).lstrip("/") for a in annots if isinstance(a, pikepdf.Dictionary))
            rows.append(("Anmerkungen", ", ".join(f"{n}× {k}" for k, n in c.most_common())))
        g = page.obj.get("/Group")
        sc = _Scan()
        if isinstance(g, pikepdf.Dictionary) and str(g.get("/S", "")) == "/Transparency":
            sc.transp.add("Seite als Transparenzgruppe")
        try:
            sc.walk(list(pikepdf.parse_content_stream(page)), page.obj.get("/Resources"))
        except Exception:
            pass
        out.append((title, rows))
        crow = []
        spaces = [(k, n) for k, n in sc.spaces.most_common() if not k.startswith("Separation ")
                  and not k.startswith("DeviceN ")]
        if sc.devices:
            crow.append(("Prozessfarben direkt", ", ".join(f"{k}" for k, _n in sc.devices.most_common())))
        if spaces:
            crow.append(("Farbräume", "; ".join(k for k, _n in spaces)))
        for name in sorted(sc.spots, key=str.lower):
            kind = ""
            try:
                if outline.is_cut_name(name):
                    kind = " – Schneidekontur"
                else:
                    fk = outline.finish_kind(name)
                    kind = {"white": " – Weiß", "varnish": " – Lack"}.get(fk, f" – {fk}" if fk else "")
            except Exception:
                pass
            crow.append(("Spotfarbe", f"{name}{kind}" + (f" (Alternativfarbe {sc.spots[name]})" if sc.spots[name] else "")))
        if not sc.spots:
            crow.append(("Spotfarben", "keine"))
        crow.append(("Überdrucken", "ja" if sc.overprint else "nein"))
        crow.append(("Transparenz", ", ".join(sorted(sc.transp)) if sc.transp else "keine"))
        out.append(("Farben", crow))
    if fonts is not None:
        frow = []
        for f in fonts:
            emb = "eingebettet" + (" (Teilmenge)" if f.get("subset") else "") if f.get("embedded") else "NICHT eingebettet"
            frow.append((f.get("name", "?"), f"{f.get('kind', '?')}, {emb}"))
        out.append(("Schriften", frow or [("–", "kein Text")]))
    if po is not None:
        kinds = Counter(o.kind for o in po.objs)
        names = {"fill": "Flächen", "stroke": "Konturen", "both": "Fläche+Kontur", "text": "Text (nicht umwandelbar)",
                 "image": "Bilder", "shade": "Verläufe"}
        orow = [(names.get(k, k), str(n)) for k, n in kinds.most_common()]
        out.append(("Objekte", orow or [("–", "keine")]))
        irow = []
        import math
        for o in po.objs:
            if o.kind != "image":
                continue
            inf = getattr(o, "imginfo", None) or {}
            t = inf.get("text", "Bild")
            extra = []
            x = (prep_images or {}).get(getattr(o, "xname", None))
            if isinstance(x, pikepdf.Stream):
                cs = x.get("/ColorSpace")
                if isinstance(cs, pikepdf.Array) and len(cs) and str(cs[0]) == "/Indexed":
                    extra.append(f"indiziert ({int(cs[2]) + 1} Farben)")
                m = x.get("/Mask")
                if isinstance(m, pikepdf.Array):
                    extra.append("Farbmaske")
                elif isinstance(m, pikepdf.Stream):
                    extra.append("Maskenbild")
                if bool(x.get("/ImageMask", False)):
                    extra.append("1-Bit-Schablone")
            if o.ctm and getattr(o, "px", None):
                try:
                    from .upscale import effective_ppi
                    ppx, ppy = effective_ppi(o.ctm, *o.px)
                    a, b, c, d = [float(v) for v in o.ctm[:4]]
                    extra.append(f"effektiv {ppx:.0f} × {ppy:.0f} ppi, {math.hypot(a, b) * MM:.0f} × "
                                 f"{math.hypot(c, d) * MM:.0f} mm")
                except Exception:
                    pass
            irow.append((f"Bild {len(irow) + 1}", t + ("; " + "; ".join(extra) if extra else "")))
        if irow:
            out.append(("Bilder", irow))
    return out


def to_html(sections):
    h = ["<style>td{padding:1px 10px 1px 0;vertical-align:top} td.k{color:#8b949e;white-space:nowrap} "
         "h3{margin:12px 0 4px 0}</style>"]
    for title, rows in sections:
        h.append(f"<h3>{html.escape(title)}</h3><table>")
        for k, v in rows:
            h.append(f"<tr><td class='k'>{html.escape(str(k))}</td><td>{html.escape(str(v))}</td></tr>")
        h.append("</table>")
    return "".join(h)


def to_text(sections):
    lines = []
    for title, rows in sections:
        lines.append(title.upper())
        w = max((len(str(k)) for k, _v in rows), default=0)
        for k, v in rows:
            lines.append(f"  {str(k).ljust(w)}  {v}")
        lines.append("")
    return "\n".join(lines)
