# -*- coding: utf-8 -*-
"""
Certify-Auswertung (ohne GUI): Felder einordnen, Toleranzen, Zuordnung zu einer PMM,
Einstellungen der Variante, a*/b*-Pfeildiagramm und HTML-Abschnitt fuer den Report.

Die eigentlichen Daten liefert pf_certify.read_certify_report().
"""
import html
import io
import base64
import os

import numpy as np

import pmm_analyzer as core
import spot_rating

esc = html.escape

SUMMARY_ORDER = ["Substrate", "Average", "Maximum", "Primary C", "Primary M", "Primary Y",
                 "Primary K", "Spot maximum", "Primaries", "Grays Average", "Grays Maximum"]
SUMMARY_LABEL = {"Substrate": "Substrat", "Average": "Mittelwert", "Maximum": "Maximum",
                 "Primary C": "Primär C", "Primary M": "Primär M", "Primary Y": "Primär Y",
                 "Primary K": "Primär K", "Spot maximum": "Spot Maximum",
                 "Primaries": "Primärfarben", "Grays Average": "Grau Mittel",
                 "Grays Maximum": "Grau Maximum"}

FILTERS = [("Alle Felder", "all"), ("Alle außer Spotfarben", "nospot"),
           ("Nur Abweichungen über Toleranz", "fail"),
           ("Spotfarben (Spot)", "spot"), ("Spotfarben nicht im Farbraum", "gamut"),
           ("Grau", "gray"), ("Primärfarben", "primary")]

# Welche Kennzahlen je Feldfilter gezeigt werden (Reihenfolge wie SUMMARY_ORDER)
_BASE = ["Substrate", "Average", "Maximum"]
MODE_KEYS = {
    "all": None, "fail": None,                      # alle Kennzahlen, Werte aus dem Report
    "nospot": None,                                 # alle ausser Spot maximum, Primaries = CMYK
    "spot": _BASE + ["Spot maximum"],
    "gamut": _BASE + ["Spot maximum"],
    "gray": _BASE + ["Grays Average", "Grays Maximum"],
    "primary": _BASE + ["Primary C", "Primary M", "Primary Y", "Primary K", "Primaries"],
}
GAMUT_ROW_MODES = ("all", "fail", "spot", "gamut")


# ---------------------------------------------------------------------------
# Felder einordnen
# ---------------------------------------------------------------------------

def _cmyk(name):
    try:
        v = tuple(int(x) for x in name.split("/"))
        return v if len(v) == 4 else None
    except ValueError:
        return None


def patch_class(p):
    """'spot' | 'paper' | 'primary:C|M|Y|K' | 'gray' | 'process'"""
    if p["kind"] == "spot":
        return "spot"
    v = _cmyk(p["name"])
    if v is None:
        return "process"
    c, m, y, k = v
    if v == (0, 0, 0, 0):
        return "paper"
    for i, ch in enumerate("CMYK"):
        if v[i] == 100 and sum(v) == 100:
            return "primary:" + ch
    if k == 0 and c == m == y:
        return "gray"
    if k == 0 and c > 0 and m == y and 0.55 <= m / c <= 0.9:      # CMY-Graurampe (z. B. 40/27/27/0)
        return "gray"
    return "process"


def patch_tol(p, summary):
    """Toleranz fuer ein einzelnes Feld aus den Kennzahlen des Reports (oder None)."""
    cls = patch_class(p)
    key = {"spot": "Spot maximum", "paper": "Substrate", "gray": "Grays Maximum",
           "process": "Maximum"}.get(cls)
    if cls.startswith("primary:"):
        key = "Primary " + cls[-1]
    s = (summary or {}).get(key)
    return s["tol"] if s else None


def patch_fail(p, summary):
    t = patch_tol(p, summary)
    return t is not None and p["dE"] > t


def patch_display_name(p):
    if p["kind"] == "spot":
        return p["name"]
    v = _cmyk(p["name"])
    if v is None:
        return p["name"]
    names = [f"{ch} {n}" for ch, n in zip("CMYK", v) if n]
    return " ".join(names) if names else "Papier (0/0/0/0)"


def filter_patches(patches, mode, summary, outside=None):
    """outside: Menge der Feldnamen ausserhalb des Farbraums (fuer Filter 'gamut')."""
    out = []
    for p in patches:
        cls = patch_class(p)
        if mode == "gamut" and not (cls == "spot" and p["name"] in (outside or ())):
            continue
        if mode == "fail" and not patch_fail(p, summary):
            continue
        if mode == "spot" and cls != "spot":
            continue
        if mode == "nospot" and cls == "spot":
            continue
        if mode == "gray" and cls not in ("gray",) and not (cls.startswith("primary:K")):
            continue
        if mode == "primary" and not cls.startswith("primary:"):
            continue
        out.append(p)
    return out


def lab_hex(lab):
    try:
        rgb = core.lab_to_srgb_display(np.array(lab, float))
        return "#%02x%02x%02x" % tuple(int(round(float(v) * 255)) for v in rgb)
    except Exception:
        return "#808080"


def dE00(a, b):
    return float(core._delta_e00(a, b))


# ---------------------------------------------------------------------------
# Zuordnung Report <-> PMM
# ---------------------------------------------------------------------------

def _norm(s):
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def profile_parts(report):
    """('Medium', 'Modus', 'Variante') aus 'Medium > Modus > Variante'."""
    parts = [x.strip() for x in (report.get("header", {}).get("printer_profile") or "").split(">")]
    parts += [""] * (3 - len(parts))
    return parts[0], parts[1], parts[-1] if len(parts) > 2 else parts[-1]


def match_score(report, cal):
    """0..2: Medium und Modus des Reports gegen Media/Mode der PMM."""
    if cal is None:
        return 0
    media, mode, _v = profile_parts(report)
    hf = cal.header_fields or {}
    m = hf.get("Media") or hf.get("MediaName")
    md = hf.get("Mode") or hf.get("ModeName")
    if isinstance(m, list):
        m = m[0]
    if isinstance(md, list):
        md = md[0]
    return int(bool(m) and _norm(m) == _norm(media)) + int(bool(md) and _norm(md) == _norm(mode))


def find_variant(report, cal):
    if cal is None:
        return None
    _m, _md, var = profile_parts(report)
    for v in cal.variants:
        if _norm(v.get("Name")) == _norm(var):
            return v
    return None


def variant_rows(report, cal):
    """Einstellungen der Variante (laut PMM) als [(Name, Wert, Hinweis)]."""
    if cal is None:
        return []
    v = find_variant(report, cal)
    var = profile_parts(report)[2]
    if v is None:
        return [("Variante", var, "in der PMM nicht gefunden")]
    rows = [("Variante", v.get("Name"), "")]
    rows.append(("Intent", v.get("Intent", "–"), ""))
    rows.append(("DeviceLinkType", v.get("DeviceLinkType", "–"), ""))
    mc = v.get("MulticolorStart")
    rows.append(("MulticolorStart", mc if mc is not None else "aus",
                 "" if mc is not None else "fehlt in dieser PMM = aus"))
    rows.append(("BlackGeneration", v.get("BlackGeneration", "–"), ""))
    for k in ("BlackStart", "BlackMaximum", "InkLimit"):
        if k in v:
            rows.append((k, v[k], ""))
    sp = cal.spot_settings or {}
    for k in ("SpotBlackStart", "SpotBlackMax"):
        if k in sp:
            rows.append((k, sp[k], ""))
    return rows


def special_field_info(report, cal, profile):
    """Zusatzinfos fuer Substrat (0/0/0/0) und K 100 %: Messung gegen ICC-Weiss-/Schwarzpunkt."""
    out = []
    if profile is None:
        return out
    for p in report["patches"]:
        if p["name"] == "0/0/0/0" and profile.white_lab:
            out.append(("Substrat: Messung ↔ ICC-Weißpunkt", p["meas"], profile.white_lab, "white"))
        if p["name"] == "0/0/0/100" and profile.black_lab:
            out.append(("K 100 %: Messung ↔ ICC-Schwarzpunkt", p["meas"], profile.black_lab, "black"))
    return out


# ---------------------------------------------------------------------------
# Vergleich A/B
# ---------------------------------------------------------------------------

def compare_patches(rep_a, rep_b, outer=False):
    """Liste (name, pa, pb). Standard: nur Felder, die in beiden Reports vorkommen.
    outer=True: alle Felder beider Reports; fehlt ein Feld in einem Report, ist es None."""
    pb = {p["name"]: p for p in rep_b["patches"]}
    if not outer:
        return [(p["name"], p, pb[p["name"]]) for p in rep_a["patches"] if p["name"] in pb]
    out = [(p["name"], p, pb.get(p["name"])) for p in rep_a["patches"]]
    seen = {p["name"] for p in rep_a["patches"]}
    out += [(p["name"], None, p) for p in rep_b["patches"] if p["name"] not in seen]
    return out


_RATING_CACHE = {}


def spot_ratings(rep, prof):
    """Bewertung der Spotfarben eines Reports mit dem Druckprofil (gemeinsames Modul
    spot_rating, identisch mit ProofView): {Name: (ΔE00 Referenz<->Vorhersage, Stufe, Vorhersage)}.
    Vorhersage = Lab -> Profil -> Lab, relativ farbmetrisch (B2A1/A2B1). None, wenn nicht
    ermittelbar (z. B. berechneter RGB-Referenzraum ohne ICC-Daten)."""
    raw = getattr(prof, "raw", None)
    if raw is None or rep is None:
        return None
    key = (id(rep), id(prof))
    hit = _RATING_CACHE.get(key)
    if hit is not None:
        return hit
    out = {}
    try:
        for p in rep.get("patches", []):
            if p["kind"] != "spot" or p["name"] in out:
                continue
            de, stage, got, _cmyk = spot_rating.rate(tuple(p["ref"]), raw)
            out[p["name"]] = (de, stage, got)
    except Exception:
        return None
    _RATING_CACHE[key] = out
    return out


def spots_outside_gamut(rep, prof, tol=None):
    """Spotfarben, die das Druckprofil nicht trifft (Bewertung wie in ProofView: ΔE00
    Referenz <-> Profil-Vorhersage ab spot_rating.DE_INSIDE).
    Rueckgabe: (Namen nicht im Farbraum, Anzahl Spotfarben, davon nur knapp außerhalb)
    oder None, wenn nicht ermittelbar."""
    r = spot_ratings(rep, prof)
    if r is None:
        return None
    names = {n for n, (_de, st, _g) in r.items() if st != spot_rating.INSIDE}
    near = {n for n, (_de, st, _g) in r.items() if st == spot_rating.NEAR}
    return names, len(r), near


# ---------------------------------------------------------------------------
# Diagramm
# ---------------------------------------------------------------------------

def draw_arrows(ax, series, dark=False, highlight=None):
    """a*/b*-Pfeile Referenz -> Messung. series: Liste (label, patches, farbe).
    highlight: Feldname, der hervorgehoben wird."""
    from matplotlib.lines import Line2D
    fg = "#e6e6e6" if dark else "#222222"
    grid = "#555555" if dark else "#cccccc"
    ax.set_facecolor("#1f1f1f" if dark else "#ffffff")
    ax.figure.set_facecolor("#1f1f1f" if dark else "#ffffff")
    for sp in ax.spines.values():
        sp.set_color(grid)
    ax.tick_params(colors=fg, labelsize=8)
    ax.xaxis.label.set_color(fg); ax.yaxis.label.set_color(fg)
    ax.grid(color=grid, alpha=0.5, linewidth=0.6)
    ax.axhline(0, color=grid, linewidth=0.8); ax.axvline(0, color=grid, linewidth=0.8)
    pts = []
    for label, patches, color in series:
        for p in patches:
            r, m = p["ref"], p["meas"]
            hl = highlight is not None and p["name"] == highlight
            dim = highlight is not None and not hl
            ax.annotate("", xy=(m[1], m[2]), xytext=(r[1], r[2]),
                        arrowprops=dict(arrowstyle="-|>", color=color, lw=2.2 if hl else 1.0,
                                        alpha=0.25 if dim else 0.9, shrinkA=0, shrinkB=0,
                                        mutation_scale=9 if hl else 6), zorder=4 if hl else 3)
            ax.plot([r[1]], [r[2]], marker="o", markersize=3.2, color=fg, alpha=0.3 if dim else 0.7,
                    linestyle="none", zorder=2)
            pts += [(r[1], r[2]), (m[1], m[2])]
            if hl:
                ax.annotate(p["name"], (m[1], m[2]), textcoords="offset points", xytext=(6, 6),
                            color=fg, fontsize=8, zorder=5)
    if pts:
        a = np.array(pts)
        lo, hi = a.min(axis=0), a.max(axis=0)
        padx, pady = max(4.0, (hi[0] - lo[0]) * 0.08), max(4.0, (hi[1] - lo[1]) * 0.08)
        ax.set_xlim(lo[0] - padx, hi[0] + padx); ax.set_ylim(lo[1] - pady, hi[1] + pady)
    else:
        ax.text(0.5, 0.5, "Keine Felder", transform=ax.transAxes, ha="center", va="center", color=fg)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("a*"); ax.set_ylabel("b*")
    handles = [Line2D([], [], color=c, linewidth=2) for _l, _p, c in series]
    texts = [l for l, _p, _c in series]
    handles.append(Line2D([], [], color=fg, marker="o", markersize=3.5, linestyle="none", alpha=0.7))
    texts.append("Referenz (Pfeil → Messung)")
    leg = ax.legend(handles, texts, fontsize=7, loc="best", frameon=True)
    leg.get_frame().set_facecolor("#2a2a2a" if dark else "#ffffff")
    leg.get_frame().set_edgecolor(grid)
    for t in leg.get_texts():
        t.set_color(fg)


def draw_deltas(ax, series, dark=False, highlight=None):
    """Abweichungsvektoren (da*, db*) je Feld vom Nullpunkt aus - zeigt systematische
    Farbstiche (z. B. alle Grautoene Richtung Rot) deutlicher als die Pfeile in der a*/b*-Ebene."""
    from matplotlib.lines import Line2D
    fg = "#e6e6e6" if dark else "#222222"
    grid = "#555555" if dark else "#cccccc"
    ax.set_facecolor("#1f1f1f" if dark else "#ffffff")
    ax.figure.set_facecolor("#1f1f1f" if dark else "#ffffff")
    for sp in ax.spines.values():
        sp.set_color(grid)
    ax.tick_params(colors=fg, labelsize=8)
    ax.xaxis.label.set_color(fg); ax.yaxis.label.set_color(fg)
    ax.grid(color=grid, alpha=0.4, linewidth=0.6)
    ax.axhline(0, color=grid, linewidth=0.9); ax.axvline(0, color=grid, linewidth=0.9)
    rmax = 1.5
    for _l, patches, _c in series:
        for p in patches:
            rmax = max(rmax, abs(p["da"]), abs(p["db"]))
    rmax = float(np.ceil(rmax * 1.15))
    th = np.linspace(0, 2 * np.pi, 120)
    for r in (1, 2, 3, 5, 8, 12):
        if r < rmax * 1.2:
            ax.plot(r * np.cos(th), r * np.sin(th), color=grid, linewidth=0.7, linestyle=(0, (3, 3)),
                    zorder=1)
            ax.text(r * 0.72, -r * 0.72, f"{r}", color=fg, alpha=0.5, fontsize=7, zorder=1)
    for label, patches, color in series:
        for p in patches:
            hl = highlight is not None and p["name"] == highlight
            dim = highlight is not None and not hl
            ax.plot([0, p["da"]], [0, p["db"]], color=color, linewidth=2.0 if hl else 0.7,
                    alpha=0.2 if dim else 0.55, zorder=2)
            ax.plot([p["da"]], [p["db"]], marker="o", markersize=7 if hl else 3.6, color=color,
                    alpha=0.3 if dim else 0.95, markeredgecolor=fg if hl else "none",
                    linestyle="none", zorder=4 if hl else 3)
            if hl:
                ax.annotate(p["name"], (p["da"], p["db"]), textcoords="offset points",
                            xytext=(6, 6), color=fg, fontsize=8, zorder=5)
    ax.set_xlim(-rmax, rmax); ax.set_ylim(-rmax, rmax)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Δa*  (− grüner | roter +)"); ax.set_ylabel("Δb*  (− bläulicher | gelblicher +)")
    handles = [Line2D([], [], color=c, marker="o", markersize=5, linewidth=1) for _l, _p, c in series]
    leg = ax.legend(handles, [l for l, _p, _c in series], fontsize=7, loc="best", frameon=True)
    leg.get_frame().set_facecolor("#2a2a2a" if dark else "#ffffff")
    leg.get_frame().set_edgecolor(grid)
    for t in leg.get_texts():
        t.set_color(fg)


def delta_chart_b64(series, width_in=5.2, height_in=5.2, dark=False):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fig = Figure(figsize=(width_in, height_in))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    draw_deltas(ax, series, dark=dark)
    ax.set_title("Farbabweichung Messung − Referenz (Δa*/Δb*)", fontsize=10)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, facecolor=fig.get_facecolor())
    return base64.b64encode(buf.getvalue()).decode("ascii")


def arrow_chart_b64(series, width_in=6.4, height_in=5.2, dark=False):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fig = Figure(figsize=(width_in, height_in))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    draw_arrows(ax, series, dark=dark)
    ax.set_title("Abweichung je Feld in der a*/b*-Ebene", fontsize=10)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, facecolor=fig.get_facecolor())
    return base64.b64encode(buf.getvalue()).decode("ascii")


# ---------------------------------------------------------------------------
# HTML: Kacheln (GUI + Report)
# ---------------------------------------------------------------------------

def summary_rows(rep, mode="all"):
    """Kennzahlen eines Reports als Liste (key, Bezeichnung, dE, Toleranz, innerhalb).
    mode 'nospot': 'Spot maximum' entfaellt; 'Maximum' und 'Mittelwert' werden aus den
    verbleibenden Feldern (ohne Spotfarben) neu berechnet, die Toleranz bleibt die des Reports."""
    sm = rep.get("summary") or {}
    non_spot = [p["dE"] for p in rep.get("patches", []) if p["kind"] != "spot"]
    keys = MODE_KEYS.get(mode) or SUMMARY_ORDER
    cmyk = [sm["Primary " + ch]["dE"] for ch in "CMYK" if sm.get("Primary " + ch)]
    rows = []
    for key in SUMMARY_ORDER:
        v = sm.get(key)
        if not v or key not in keys:
            continue
        label, de = SUMMARY_LABEL[key], v["dE"]
        if mode == "nospot" and key == "Spot maximum":
            continue
        if mode == "nospot" and key in ("Maximum", "Average") and non_spot:
            de = round(max(non_spot) if key == "Maximum" else sum(non_spot) / len(non_spot), 2)
            label += " (ohne Spotfarben)"
        if key == "Primaries" and mode in ("nospot", "primary") and len(cmyk) == 4:
            de = round(sum(cmyk) / 4.0, 2)          # nur CMYK als Primaerfarben
            label = "Primärfarben (CMYK)"
        rows.append((key, label, de, v["tol"], de <= v["tol"]))
    return rows


def summary_html(reps, colors, tags=("A", "B"), tag_colors=("#3f7ad6", "#d6803f"), mode="all",
                 gamut=None):
    """Auswertung als einfache Liste: Kennzahl | dE je Report | Toleranz (nur einmal, rechts).
    Nur Werte ausserhalb der Toleranz sind rot; sonst keine Farbflaechen.
    gamut: je Report (Anzahl ausserhalb, Anzahl Spotfarben) oder None - Zeile
    'Spotfarben nicht im Farbraum' (nur in den Modi GAMUT_ROW_MODES)."""
    c = colors
    per = [{r[0]: r for r in summary_rows(rep, mode)} for rep in reps]
    keys = [k for k in SUMMARY_ORDER if any(k in d for d in per)]
    use_gamut = (mode in GAMUT_ROW_MODES and gamut and any(g is not None for g in gamut))
    if not keys and not use_gamut:
        return ""
    two = len(reps) > 1
    muted = f'color:{c["muted"]};font-size:8pt'
    head = f'<td style="{muted}">Kennzahl (dE2000)</td>'
    for i in range(len(reps)):
        pre = (f'<span style="color:{tag_colors[i]}"><b>{tags[i]}</b></span> ' if two else "")
        head += f'<td align="right" style="{muted}">{pre}dE</td>'
    head += f'<td align="right" style="{muted}">Toleranz</td>'
    rows = f"<tr>{head}</tr>"
    for k in keys:
        label = next((d[k][1] for d in per if k in d), SUMMARY_LABEL[k])
        cells = f'<td style="padding-right:18px">{esc(label)}</td>'
        tol = None
        for d in per:
            if k not in d:
                cells += '<td align="right" style="padding-left:14px">–</td>'
                continue
            _k, _l, de, t_, ok = d[k]
            tol = t_ if tol is None else tol
            val = (f'{de:.2f}' if ok else
                   f'<span style="color:{c["err"]}"><b>{de:.2f}</b></span>')
            cells += f'<td align="right" style="padding-left:14px">{val}</td>'
        cells += (f'<td align="right" style="color:{c["muted"]};padding-left:14px">'
                  f'{"≤ " + format(tol, "g") if tol is not None else ""}</td>')
        rows += f"<tr>{cells}</tr>"
    if use_gamut:
        cells = '<td style="padding-right:18px;white-space:nowrap">Spotfarben nicht im Farbraum</td>'
        for g in gamut:
            knapp = f" (davon {g[2]} knapp)" if g is not None and len(g) > 2 and g[2] else ""
            cells += ('<td align="right" style="padding-left:14px">–</td>' if g is None else
                      f'<td align="right" style="padding-left:14px">{g[0]} von {g[1]}{knapp}</td>')
        cells += '<td></td>'
        rows += f"<tr>{cells}</tr>"
    return f'<table cellspacing="0" cellpadding="2">{rows}</table>'


def header_rows(rep):
    h = rep.get("header", {})
    media, mode, var = profile_parts(rep)
    rows = [("Medium", media), ("Modus", mode), ("Variante", var),
            ("Datum", h.get("date", "–")), ("Messbedingung", h.get("measurement", "–"))]
    return [(k, v) for k, v in rows if v]


def variant_note(rep):
    var = profile_parts(rep)[2].lower()
    if var == "proofing":
        return ("Proofing prüft die Spotfarb-Tonwerte (z. B. 50 %) gegen echte Referenzwerte.")
    return ("Produktionsvariante: laut PrintFactory-Support werden die Spotfarben gegen "
            "Lab 100/0/0 geprüft, nicht gegen echte Referenzwerte.")


def report_section_html(entries):
    """HTML-Abschnitt fuer den Report. entries: Liste (tag, farbe, pfad, report, cal)."""
    if not entries:
        return ""
    light = dict(ok="#1a7f37", err="#b02a00", muted="#777", border="#ddd")
    reps = [e[3] for e in entries]
    body = "<h2>Zertifizierung (PrintFactory Certify)</h2>"
    for tag, color, path, rep, cal in entries:
        hdr = "; ".join(f"{k}: {v}" for k, v in header_rows(rep))
        body += (f'<p><b style="color:{color}">{esc(tag)}</b> {esc(os.path.basename(path))}<br>'
                 f'<span class="muted">{esc(hdr)}</span><br>'
                 f'<span class="muted">{esc(variant_note(rep))}</span></p>')
    body += summary_html(reps, light, tags=[e[0] for e in entries], tag_colors=[e[1] for e in entries])
    series = [(f"{e[0]}: {profile_parts(e[3])[2]}", e[3]["patches"], e[1]) for e in entries]
    try:
        img = delta_chart_b64(series)
        body += f'<img src="data:image/png;base64,{img}" style="max-width:520px">'
        img = arrow_chart_b64(series)
        body += f'<img src="data:image/png;base64,{img}" style="max-width:640px">'
    except Exception:
        pass
    # Felder ueber Toleranz bzw. A/B-Vergleich
    if len(entries) == 2:
        pairs = compare_patches(reps[0], reps[1])
        pairs.sort(key=lambda t: abs(t[2]["dE"] - t[1]["dE"]), reverse=True)
        rows = ""
        for name, pa, pb in pairs[:25]:
            d = pb["dE"] - pa["dE"]
            col = "#1a7f37" if d < -0.05 else ("#b02a00" if d > 0.05 else "#777")
            rows += (f"<tr><td>{esc(patch_display_name(pa))}</td><td>{pa['dE']:.2f}</td>"
                     f"<td>{pb['dE']:.2f}</td><td style='color:{col}'><b>{d:+.2f}</b></td></tr>")
        body += ("<h3>Größte Änderungen A → B (dE2000)</h3><table><tr><th>Feld</th><th>dE A</th>"
                 f"<th>dE B</th><th>Differenz</th></tr>{rows}</table>")
    else:
        tag, color, path, rep, cal = entries[0]
        bad = [p for p in rep["patches"] if patch_fail(p, rep.get("summary"))]
        bad.sort(key=lambda p: p["dE"], reverse=True)
        if bad:
            rows = ""
            for p in bad[:30]:
                sw_r, sw_m = lab_hex(p["ref"]), lab_hex(p["meas"])
                rows += (f"<tr><td><span style='background:{sw_r}'>&nbsp;&nbsp;&nbsp;</span> "
                         f"<span style='background:{sw_m}'>&nbsp;&nbsp;&nbsp;</span></td>"
                         f"<td>{esc(patch_display_name(p))}</td>"
                         f"<td>{p['dL']:+.2f}</td><td>{p['da']:+.2f}</td><td>{p['db']:+.2f}</td>"
                         f"<td class='warn'>{p['dE']:.2f}</td>"
                         f"<td>{patch_tol(p, rep.get('summary')):g}</td></tr>")
            body += ("<h3>Felder über der Toleranz</h3><table><tr><th>Ref / Messung</th><th>Feld</th>"
                     "<th>ΔL*</th><th>Δa*</th><th>Δb*</th><th>dE2000</th><th>Toleranz</th></tr>"
                     f"{rows}</table>")
        else:
            body += "<p>Alle Felder liegen innerhalb der Toleranz.</p>"
        vr = variant_rows(rep, cal)
        if vr:
            body += ("<h3>Einstellungen der Variante (laut PMM)</h3><table>"
                     + "".join(f"<tr><td>{esc(str(k))}</td><td>{esc(str(v))}</td>"
                               f"<td class='muted'>{esc(n)}</td></tr>" for k, v, n in vr)
                     + "</table>")
    return body


# ---------------------------------------------------------------------------
# Zuordnung von Reports zu A/B (CLI und GUI)
# ---------------------------------------------------------------------------

TAG_COLORS = {"A": "#3f7ad6", "B": "#d6803f"}


def best_slot(report, cal_a, cal_b):
    """'A' oder 'B' nach Medium/Modus; None wenn nicht eindeutig (gleicher Treffer)."""
    sa, sb = match_score(report, cal_a), match_score(report, cal_b) if cal_b is not None else -1
    if sa == sb:
        return None
    return "A" if sa > sb else "B"


def build_entries(paths, cal_a, cal_b=None):
    """Liest Certify-PDFs und ordnet sie A/B zu (CLI). Rueckgabe: Liste (tag, farbe, pfad, report, cal)."""
    import pf_certify
    entries, used = [], set()
    for path in paths:
        rep = pf_certify.read_certify_report(path)
        slot = best_slot(rep, cal_a, cal_b)
        if slot is None or slot in used:
            slot = next((t for t in ("A", "B") if t not in used and (t == "A" or cal_b is not None)), "A")
        used.add(slot)
        entries.append((slot, TAG_COLORS[slot], path, rep, cal_a if slot == "A" else cal_b))
    entries.sort(key=lambda e: e[0])
    return entries


def console_summary(entries):
    lines = ["", "--- Zertifizierung (PrintFactory Certify) ---"]
    for tag, _c, path, rep, _cal in entries:
        lines.append(f"  {tag}: {os.path.basename(path)}  ({profile_parts(rep)[2]}, "
                     f"{rep['header'].get('date', '-')})")
        for k in SUMMARY_ORDER:
            v = (rep.get("summary") or {}).get(k)
            if v:
                lines.append(f"    {SUMMARY_LABEL[k]:14s} {v['dE']:5.2f} / {v['tol']:g}"
                             f"{'' if v['pass'] else '   <-- ueber Toleranz'}")
    return "\n".join(lines)
