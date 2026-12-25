# -*- coding: utf-8 -*-
"""
Laminat-Modell (ohne GUI)
=========================
Aus zwei Certify-Reports derselben PMM/Variante – einmal ohne Laminat (oL), einmal mit Laminat –
wird die Wirkung des Laminats auf die Messwerte beschrieben:

    XYZ_lam = tau * XYZ_oL + F        (je Kanal X, Y, Z; kleinste Quadrate über alle gemeinsamen Felder)

tau = Durchlässigkeit des Laminats (macht alles dunkler, skaliert die Farbe), F = Streulicht-/
Oberflächenanteil (hebt die Tiefen an, färbt sie ein). Daraus folgt für jedes Feld:

  * wie gut das Modell die Laminat-Messung erklärt (Fit-Güte),
  * welche Zielwerte (= die unlaminierte Messung) mit dem Laminat überhaupt erreichbar sind:
    das Druckbild müsste dafür XYZ_ink = (XYZ_Ziel - F) / tau haben; hellere Werte als das Papier und
    dunklere als der Schwarzboden gibt es nicht (Papierweiß-Grenze / Schwarzboden),
  * wie groß die Abweichung bei bestmöglicher Korrektur (Dot-Gain-Kurven o. ä.) noch bliebe
    (Ziel: möglichst gute Annäherung, nicht exakte Farbe; Spotfarben bleiben außen vor).

Alle Rechnungen mit D50-Lab aus den Reports (Messung, nicht die Referenz). Nur numpy.
Kurvenvorschläge (Master/M/Y) gehören nicht in dieses Modul (siehe claude/laminat-modell-konzept.md).
"""
import math

import numpy as np

D50 = np.array([96.422, 100.0, 82.521])
ZONES = [("Lichter", ">80", 80.0, 101.0), ("Mitten", "55–80", 55.0, 80.0),
         ("Tiefen", "35–55", 35.0, 55.0), ("Dunkel", "≤35", -1.0, 35.0)]

OK, PAPER, BLACK = "ok", "paper", "black"
CLASS_LABEL = {OK: "korrigierbar", PAPER: "Papierweiß-Grenze", BLACK: "Schwarzboden"}

REACH_DE = 1.0          # bleibender Rest bei bestmöglicher Korrektur bis hierhin = korrigierbar (ΔE00)


# ---------------------------------------------------------------------------
# Farbrechnung
# ---------------------------------------------------------------------------

def lab_to_xyz(lab):
    lab = np.asarray(lab, float)
    fy = (lab[..., 0] + 16.0) / 116.0
    fx = fy + lab[..., 1] / 500.0
    fz = fy - lab[..., 2] / 200.0
    f = np.stack([fx, fy, fz], axis=-1)
    f3 = f ** 3
    return D50 * np.where(f3 > 0.008856, f3, (f - 16.0 / 116.0) / 7.787)


def xyz_to_lab(xyz):
    t = np.asarray(xyz, float) / D50
    f = np.where(t > 0.008856, np.cbrt(np.maximum(t, 0.0)), 7.787 * t + 16.0 / 116.0)
    return np.stack([116.0 * f[..., 1] - 16.0, 500.0 * (f[..., 0] - f[..., 1]),
                     200.0 * (f[..., 1] - f[..., 2])], axis=-1)


def de2000(l1, l2):
    """CIEDE2000, vektorisiert (Arrays (...,3))."""
    l1, l2 = np.asarray(l1, float), np.asarray(l2, float)
    L1, a1, b1 = l1[..., 0], l1[..., 1], l1[..., 2]
    L2, a2, b2 = l2[..., 0], l2[..., 1], l2[..., 2]
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    Cm = (C1 + C2) / 2.0
    G = 0.5 * (1.0 - np.sqrt(Cm ** 7 / (Cm ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1 = np.degrees(np.arctan2(b1, a1p)) % 360.0
    h2 = np.degrees(np.arctan2(b2, a2p)) % 360.0
    dL, dC = L2 - L1, C2p - C1p
    dh = h2 - h1
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(C1p * C2p == 0, 0.0, dh)
    dH = 2.0 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh / 2.0))
    Lb, Cb = (L1 + L2) / 2.0, (C1p + C2p) / 2.0
    hs = h1 + h2
    hb = np.where(np.abs(h1 - h2) <= 180, hs / 2.0, np.where(hs < 360, (hs + 360) / 2.0, (hs - 360) / 2.0))
    hb = np.where(C1p * C2p == 0, hs, hb)
    T = (1 - 0.17 * np.cos(np.radians(hb - 30)) + 0.24 * np.cos(np.radians(2 * hb))
         + 0.32 * np.cos(np.radians(3 * hb + 6)) - 0.20 * np.cos(np.radians(4 * hb - 63)))
    Sl = 1 + 0.015 * (Lb - 50) ** 2 / np.sqrt(20 + (Lb - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cb, 1 + 0.015 * Cb * T
    dth = 30 * np.exp(-(((hb - 275) / 25) ** 2))
    Rc = 2 * np.sqrt(Cb ** 7 / (Cb ** 7 + 25.0 ** 7))
    Rt = -np.sin(np.radians(2 * dth)) * Rc
    return np.sqrt((dL / Sl) ** 2 + (dC / Sc) ** 2 + (dH / Sh) ** 2 + Rt * (dC / Sc) * (dH / Sh))


def _cmyk(name):
    try:
        v = tuple(int(x) for x in name.split("/"))
        return v if len(v) == 4 else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Fit
# ---------------------------------------------------------------------------

def fit(rep_ol, rep_lam):
    """Laminat-Modell aus zwei Certify-Reports (Dicts von pf_certify.read_certify_report).
    rep_ol = ohne Laminat (Ziel), rep_lam = mit Laminat. Gibt ein Ergebnis-Dict oder None zurück,
    wenn zu wenige gemeinsame Felder vorhanden sind."""
    pl = {p["name"]: p for p in rep_lam["patches"]}
    pairs = [(p, pl[p["name"]]) for p in rep_ol["patches"] if p["name"] in pl]
    # Spotfarben gehen bei PrintFactory ihren eigenen Weg: nicht in Modell und Bewertung (Ziel ist die Annäherung
    # des laminierten an den unlaminierten Druck über die Prozessfarben)
    proc_pairs = [pr for pr in pairs if pr[0].get("kind") == "process"]
    if len(proc_pairs) >= 8:
        pairs = proc_pairs
    if len(pairs) < 8:
        return None
    names = [o["name"] for o, _l in pairs]
    kinds = [o["kind"] for o, _l in pairs]
    Lo = np.array([o["meas"] for o, _l in pairs], float)
    Ll = np.array([l["meas"] for _o, l in pairs], float)
    Xo, Xl = lab_to_xyz(Lo), lab_to_xyz(Ll)

    tau, F = np.zeros(3), np.zeros(3)
    for i in range(3):
        A = np.c_[Xo[:, i], np.ones(len(Xo))]
        s = np.linalg.lstsq(A, Xl[:, i], rcond=None)[0]
        tau[i], F[i] = s
    Xf = Xo * tau + F                       # Modell: so sieht das Laminat aus dem oL-Druck aus
    Lf = xyz_to_lab(Xf)
    de_raw = de2000(Lo, Ll)                 # Abweichung Laminat <-> oL (das, was korrigiert werden soll)
    de_fit = de2000(Lf, Ll)                 # Modellfehler

    # Grenzen des Druckbilds (unlaminierte Messung): Papier und dunkelster Schwarzboden je Kanal
    paper_i = next((i for i, n in enumerate(names) if n == "0/0/0/0"), None)
    proc = [i for i, k in enumerate(kinds) if k == "process"] or list(range(len(names)))
    paper = Xo[paper_i] if paper_i is not None else Xo[proc].max(axis=0)
    floor = Xo[proc].min(axis=0)
    need = (Xo - F) / tau                   # Druckbild-Wert, damit das Laminat den oL-Wert zeigt
    clipped = np.clip(need, floor, paper)
    Lbest = xyz_to_lab(clipped * tau + F)   # beste mit Laminat erreichbare Farbe (ideale Korrektur)
    de_ideal = de2000(Lo, Lbest)
    # Spaltenweises Klemmen kann Farben ergeben, die es nicht gibt (Floor aus verschiedenen Feldern; nötiges XYZ' u. U.
    # negativ). Wo geklemmt werden musste, gilt als erreichbar höchstens das beste tatsächlich gemessene Druckbild.
    outside = np.any((need < floor - 1e-9) | (need > paper + 1e-9), axis=1)
    if outside.any():
        cand = np.vstack([xyz_to_lab(Xo[proc] * tau + F), Ll[proc]])   # real gedruckte Farben: Modell + Messung
        for i in np.where(outside)[0]:
            d_all = de2000(np.broadcast_to(Lo[i], cand.shape), cand)
            j = int(np.argmin(d_all))
            if d_all[j] < de_ideal[i]:
                de_ideal[i] = d_all[j]; Lbest[i] = cand[j]
    # "Nichts ändern" geht immer: die Annäherung ist nie schlechter als die rohe Abweichung
    worse = de_ideal > de_raw
    de_ideal = np.where(worse, de_raw, de_ideal); Lbest[worse] = Ll[worse]
    over = np.max((need - paper) / np.maximum(paper, 1e-6), axis=1)     # relativ über Papier
    under = np.max((floor - need) / np.maximum(floor, 1e-6), axis=1)    # relativ unter Schwarzboden
    cls = []
    for i in range(len(names)):
        if de_ideal[i] <= REACH_DE:
            cls.append(OK)
        else:
            cls.append(PAPER if over[i] >= under[i] else BLACK)

    # Crossover: ab dieser Helligkeit macht das Laminat dunkler (darunter heller)
    cross = None
    if tau[1] < 1.0 and F[1] > 0:
        yc = F[1] / (1.0 - tau[1])
        if 0 < yc < 100:
            cross = float(xyz_to_lab(np.array([yc * D50[0] / 100.0, yc, yc * D50[2] / 100.0]))[0])

    zones = []
    for title, rng, lo, hi in ZONES:
        m = (Lo[:, 0] > lo) & (Lo[:, 0] <= hi)
        if m.any():
            zones.append(dict(title=title, rng=rng, n=int(m.sum()), raw=float(de_raw[m].mean()),
                              fit=float(de_fit[m].mean()), ideal=float(de_ideal[m].mean()),
                              dL=float((Ll[m, 0] - Lo[m, 0]).mean())))

    def pick(n):
        i = names.index(n) if n in names else None
        return None if i is None else (Lo[i], Ll[i])

    return dict(
        names=names, kinds=kinds, n=len(names), tau=tau, F=F, Lo=Lo, Ll=Ll, Lf=Lf, Lbest=Lbest,
        de_raw=de_raw, de_fit=de_fit, de_ideal=de_ideal, cls=cls, need=need, paper=paper, floor=floor,
        raw_mean=float(de_raw.mean()), raw_max=float(de_raw.max()),
        fit_mean=float(de_fit.mean()), fit_max=float(de_fit.max()),
        ideal_mean=float(de_ideal.mean()), ideal_max=float(de_ideal.max()),
        crossover=cross, zones=zones, white=pick("0/0/0/0"), k100=pick("0/0/0/100"),
        counts={c: cls.count(c) for c in (OK, PAPER, BLACK)},
    )


def check(rep_ol, rep_lam, res):
    """Plausibilitätshinweise: Liste (Stufe 'warn'|'info', Text)."""
    out = []
    ho, hl = rep_ol.get("header", {}), rep_lam.get("header", {})
    if ho.get("printer_profile") and hl.get("printer_profile") and \
            ho["printer_profile"].replace(" ", "").lower() != hl["printer_profile"].replace(" ", "").lower():
        out.append(("warn", "Die Reports gehören zu verschiedenen Profilen/Varianten "
                            f"({ho['printer_profile']} ↔ {hl['printer_profile']}) – das Modell ist nur "
                            "sinnvoll, wenn dasselbe Profil einmal ohne und einmal mit Laminat gemessen wurde."))
    if ho.get("measurement") and hl.get("measurement") and ho["measurement"] != hl["measurement"]:
        out.append(("warn", f"Verschiedene Messbedingungen ({ho['measurement']} ↔ {hl['measurement']})."))
    if res is None:
        return out
    n_o = sum(1 for p in rep_ol["patches"] if p.get("kind") == "process") or len(rep_ol["patches"])
    n_l = sum(1 for p in rep_lam["patches"] if p.get("kind") == "process") or len(rep_lam["patches"])
    if res["n"] < 0.9 * min(n_o, n_l):
        out.append(("warn", f"Nur {res['n']} gemeinsame Prozessfelder (Reports: {n_o} / {n_l})."))
    if res["white"] is not None and res["white"][1][0] > res["white"][0][0] + 0.5:
        out.append(("warn", "Das Papier im Laminat-Report ist heller als im unlaminierten – "
                            "ist die Zuordnung (ohne/mit Laminat) vertauscht?"))
    if not all(0.7 <= t <= 1.02 for t in res["tau"]):
        out.append(("warn", "τ liegt außerhalb des üblichen Bereichs (0,70–1,02) – Reports prüfen."))
    if res["fit_mean"] > 2.0:
        out.append(("warn", f"Das Modell erklärt die Laminat-Messung nur mäßig (Modellfehler im Mittel "
                            f"ΔE00 {res['fit_mean']:.2f}) – anderes Medium, Messbedingung oder Wartezeit?"))
    return out


# ---------------------------------------------------------------------------
# Darstellung
# ---------------------------------------------------------------------------

def _fmt(v, d=2):
    return f"{v:.{d}f}".replace(".", ",")


def chart_png_b64(res, dark=False, width_in=7.0, height_in=4.6):
    """ΔL* und Δb* (Laminat − oL) über L* der oL-Messung, mit Modellkurve. None ohne matplotlib."""
    try:
        import base64
        import io
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
    except Exception:
        return None
    fg = "#e6e6e6" if dark else "#222222"
    grid = "#555555" if dark else "#cccccc"
    bg = "#1f1f1f" if dark else "#ffffff"
    fig = Figure(figsize=(width_in, height_in), facecolor=bg)
    FigureCanvasAgg(fig)
    Lo, Ll = res["Lo"], res["Ll"]
    # Modellkurve entlang der neutralen Achse (L* 8..98), nur für ΔL*
    ls = np.linspace(8, 98, 120)
    xyz = lab_to_xyz(np.stack([ls, np.zeros_like(ls), np.zeros_like(ls)], axis=1))
    lam = xyz_to_lab(xyz * res["tau"] + res["F"])
    for k, (ax, key, ylab) in enumerate(((fig.add_subplot(211), 0, "ΔL*  (Laminat − oL)"),
                                          (fig.add_subplot(212), 2, "Δb*  (Laminat − oL)"))):
        ax.set_facecolor(bg)
        for sp in ax.spines.values():
            sp.set_color(grid)
        ax.tick_params(colors=fg, labelsize=8)
        ax.yaxis.label.set_color(fg); ax.xaxis.label.set_color(fg)
        ax.grid(color=grid, alpha=0.5, linewidth=0.6)
        ax.axhline(0, color=fg, alpha=0.5, linewidth=0.9)
        d = Ll[:, key] - Lo[:, key]
        spot = np.array([k_ == "spot" for k_ in res["kinds"]])
        ax.plot(Lo[~spot, 0], d[~spot], "o", markersize=3.6, color="#3f7ad6", alpha=0.85, label="Prozessfelder")
        if spot.any():
            ax.plot(Lo[spot, 0], d[spot], "o", markersize=3.6, color="#d6803f", alpha=0.85, label="Spotfarben")
        if key == 0:
            ax.plot(ls, lam[:, 0] - ls, color=fg, linewidth=1.6, label="Modell (neutral)")
            if res["crossover"] is not None:
                ax.axvline(res["crossover"], color=fg, alpha=0.35, linestyle=(0, (3, 3)), linewidth=0.9)
        ax.set_ylabel(ylab, fontsize=9)
        if k == 1:
            ax.set_xlabel("L* der unlaminierten Messung", fontsize=9)
        if k == 0:
            leg = ax.legend(fontsize=7, loc="upper right", frameon=True)
            leg.get_frame().set_facecolor("#2a2a2a" if dark else "#ffffff")
            leg.get_frame().set_edgecolor(grid)
            for t in leg.get_texts():
                t.set_color(fg)
    fig.subplots_adjust(left=0.10, right=0.98, bottom=0.11, top=0.97, hspace=0.18)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor=fig.get_facecolor())
    return base64.b64encode(buf.getvalue()).decode("ascii")


def report_html(res, warnings, colors, names=("A", "B"), chart_src=None, chart_w=640, top=14, extra="", hints=True):
    """Qt-Rich-Text (HTML-Teilmenge). names = (Name oL, Name Laminat)."""
    import html
    esc = html.escape
    c = colors
    muted = f'color:{c["muted"]}'
    out = []

    def head(t):
        return (f'<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:16px"><tr>'
                f'<td style="border-bottom:1px solid {c["border"]};padding-bottom:3px">'
                f'<span style="color:{c["head"]};font-size:12pt;font-weight:600">{esc(t)}</span>'
                f'</td></tr></table><div style="margin-top:4px"></div>')

    def grid(header, rows, align=None):
        t = '<table cellspacing="0" cellpadding="4">'
        t += "<tr>" + "".join(
            f'<td style="{muted};font-size:9pt;font-weight:600;border-bottom:1px solid {c["border"]};'
            f'padding-right:14px"{(" align=" + chr(34) + align[i] + chr(34)) if align else ""}>{esc(h)}</td>'
            for i, h in enumerate(header)) + "</tr>"
        for r in rows:
            t += "<tr>" + "".join(
                f'<td style="padding-right:14px"{(" align=" + chr(34) + align[i] + chr(34)) if align else ""}>{x}</td>'
                for i, x in enumerate(r)) + "</tr>"
        return t + "</table>"

    out.append('<div style="font-size:15pt;font-weight:600">Laminat-Modell</div>')
    out.append(f'<div style="font-size:10pt"><span style="{muted}">ohne Laminat (Ziel):</span> '
               f'<b>{esc(names[0])}</b><br><span style="{muted}">mit Laminat:</span> <b>{esc(names[1])}</b></div>')
    for lvl, txt in warnings:
        col = c["warn"] if lvl == "warn" else c["head"]
        out.append(f'<div style="margin:5px 0;color:{col}">{"⚠" if lvl == "warn" else "ⓘ"}&nbsp;{esc(txt)}</div>')
    if res is None:
        out.append(f'<div style="margin-top:12px;{muted}">Zu wenige gemeinsame Felder in beiden Reports.</div>')
        return '<div style="margin:6px 10px 20px 10px">' + "".join(out) + "</div>"

    # --- Kennwerte
    out.append(head("Laminat-Kennwerte (XYZ_Laminat = τ · XYZ_ohne + F)"))
    tau, F = res["tau"], res["F"]
    rows = [["τ (Durchlässigkeit)"] + [_fmt(v, 3) for v in tau],
            ["F (Streulicht, % vom D50-Weiß)"] + [_fmt(v / D50[i] * 100.0, 2) for i, v in enumerate(F)]]
    out.append(grid(["", "X", "Y", "Z"], rows, align=["left", "right", "right", "right"]))
    notes = []
    if res["crossover"] is not None:
        notes.append(f"Crossover bei L* ≈ {_fmt(res['crossover'], 0)}: darüber macht das Laminat dunkler, "
                     "darunter heller.")
    if res["white"] is not None:
        wo, wl = res["white"]
        notes.append(f"Papier L* {_fmt(wo[0], 1)} → {_fmt(wl[0], 1)} (b* {_fmt(wo[2], 1)} → {_fmt(wl[2], 1)}).")
    if res["k100"] is not None:
        ko, kl = res["k100"]
        notes.append(f"K 100 % L* {_fmt(ko[0], 1)} → {_fmt(kl[0], 1)} (Schwarzboden).")
    for n in notes:
        out.append(f'<div style="margin:2px 0;{muted};font-size:9pt">{esc(n)}</div>')

    # --- Güte
    out.append(head("Abweichung und Modellgüte (ΔE2000)"))
    rows = [["Laminat ↔ unlaminiert (zu korrigieren)", _fmt(res["raw_mean"]), _fmt(res["raw_max"])],
            ["Modell ↔ Laminat-Messung (Modellfehler)", _fmt(res["fit_mean"]), _fmt(res["fit_max"])],
            ["bestmögliche Annäherung (Rest bei bestmöglicher Korrektur)", _fmt(res["ideal_mean"]), _fmt(res["ideal_max"])]]
    out.append(grid(["", "Mittel", "Maximum"], rows, align=["left", "right", "right"]))
    out.append(f'<div style="margin:2px 0;{muted};font-size:9pt">{res["n"]} gemeinsame Prozessfelder (Spotfarben bleiben außen vor).'
               + (' Ziel ist nicht die exakte Farbe, sondern eine möglichst gute Annäherung des laminierten an den '
                  'unlaminierten Druck: bestmöglich = jedes Feld so gedruckt, dass das Laminat dem unlaminierten Wert '
                  'am nächsten kommt, soweit Papierweiß und Schwarzboden das zulassen.' if hints else '') + '</div>')

    # --- Zonen
    out.append(head("Nach Helligkeitszonen (L* der unlaminierten Messung)"))
    rows = []
    for z in res["zones"]:
        dl = z["dL"]
        rows.append([f'<b>{esc(z["title"])}</b> <span style="{muted}">L* {esc(z["rng"])}</span>', str(z["n"]),
                     _fmt(z["raw"]), _fmt(z["fit"]), _fmt(z["ideal"]), f'{dl:+.1f}'.replace(".", ",")])
    out.append(grid(["Zone", "Felder", "Abweichung", "Modellfehler", "bestmögliche Annäherung", "mittl. ΔL*"],
                    rows, align=["left", "right", "right", "right", "right", "right"]))
    if chart_src:
        out.append(f'<div style="margin:10px 0"><img src="{chart_src}" width="{chart_w}" '
                   f'height="{int(chart_w * 4.6 / 7.0)}"></div>')

    # --- Erreichbarkeit
    out.append(head("Annäherung mit Korrekturkurven"))
    cn = res["counts"]
    rows = [[CLASS_LABEL[k], str(cn[k]),
             {OK: "Abweichung lässt sich über Kurven (Master/Kanäle) auf ΔE ≤ 1 annähern.",
              PAPER: "Das Druckbild müsste heller als das Papier sein – nur bis zum Papierweiß annäherbar.",
              BLACK: "Das Druckbild müsste dunkler als der Schwarzboden sein – nur bis zum Schwarzboden annäherbar."}[k]]
            for k in (OK, PAPER, BLACK)]
    out.append(grid(["", "Felder", "Bedeutung"], rows, align=["left", "right", "left"]))
    worst = sorted(range(res["n"]), key=lambda i: -res["de_ideal"][i])[:top]
    worst = [i for i in worst if res["de_ideal"][i] > REACH_DE * 0.5]
    if worst:
        rows = []
        for i in worst:
            col = c["err"] if res["de_ideal"][i] > 3 else c["warn"]
            rows.append([esc(res["names"][i]), CLASS_LABEL[res["cls"][i]], _fmt(res["de_raw"][i]),
                         f'<span style="color:{col}"><b>{_fmt(res["de_ideal"][i])}</b></span>'])
        out.append('<div style="margin-top:8px"></div>' + grid(
            ["Feld mit größter bleibender Abweichung", "Einstufung", "Abweichung", "bestmögliche Annäherung"],
            rows, align=["left", "left", "right", "right"]))
    if hints:
        out.append(f'<div style="margin:8px 0;{muted};font-size:9pt">Nicht erfasst: Sättigung (Primärfarben und '
                   'Mischfarben mit hoher Chroma verlieren durch das Laminat Chroma, das Kurven nicht '
                   'zurückholen) und die tatsächliche Wirkung der Kurven im RIP. Die Einstufung gilt je Feld '
                   'für die drei Kanäle X/Y/Z einzeln, nicht für den echten Gamut.</div>')
    out.append(extra)
    return '<div style="margin:6px 10px 20px 10px">' + "".join(out) + "</div>"


# ---------------------------------------------------------------------------
# Kurvenvorschlag (Dot Gain Correction) – ab 2.7.1
# ---------------------------------------------------------------------------
# Verfahren (empirische Rampeninversion, ohne ICC-Kette): Für jede Einzeltinte (C, M, Y, K) wird aus der
# Rampe des Ziel-Reports (unlaminiert, ohne Kurven = physikalische Antwort der Tinte) bestimmt, welcher
# effektive Tonwert nötig wäre, damit das Laminat (τ, F) den Zielwert zeigt. Ist-Zustand: effektiver Tonwert
# des unlaminierten Reports MIT den aktuellen Kurven, auf derselben Zielrampe abgelesen. Differenz = nötige
# Zusatzkorrektur in %-Punkten je Stützpunkt (erster Näherung additiv zur aktuellen Kurve).
NODES = (10, 20, 40, 70)
INKS = (("C", "Cyan"), ("M", "Magenta"), ("Y", "Yellow"), ("K", "Black"))
INK_CH = {"C": 0, "M": 1, "Y": 2, "K": 1}        # XYZ-Kanal, der die Tinte am deutlichsten trägt
DAMP = 0.85               # Schrittweite (Lauf-zu-Lauf-Drift ca. 1–2 Punkte, daher nicht den vollen Weg)
MAX_STEP = 6.0            # größte Änderung je Stützpunkt in %-Punkten
SLOPE_MIN, SLOPE_MAX = 0.65, 1.5   # Steigung zwischen Stützpunkten (Master 10 % → mind. 6,5; sonst Tonwertabrisse)
CHANNEL_MIN = 1.0         # Kanalkurve nur, wenn der Rest zum Master mindestens so groß ist


def _ramp(rep, ink_idx):
    """{Tonwert %: XYZ} der Einzeltintenrampe inkl. Papier (0)."""
    out = {}
    for p in rep["patches"]:
        v = _cmyk(p["name"])
        if v is None:
            continue
        others = [x for i, x in enumerate(v) if i != ink_idx]
        if any(others):
            continue
        out[float(v[ink_idx])] = lab_to_xyz(np.array(p["meas"], float))
    return out


def _curve_at(points, x):
    if not points:
        return float(x)
    pts = sorted(points)
    return float(np.interp(x, [a for a, _ in pts], [b for _, b in pts]))


def _clamp_curve(vals):
    """vals = Ausgang an NODES; 0→0 und 100→100 fest. Steigung begrenzen, monoton."""
    xs = [0.0] + [float(n) for n in NODES] + [100.0]
    out = [0.0] + [float(v) for v in vals] + [100.0]
    for i in range(1, len(xs) - 1):
        dx = xs[i] - xs[i - 1]
        lo = out[i - 1] + SLOPE_MIN * dx
        hi = out[i - 1] + SLOPE_MAX * dx
        lo2 = 100.0 - SLOPE_MAX * (100.0 - xs[i])      # muss 100 noch erreichen können
        hi2 = 100.0 - SLOPE_MIN * (100.0 - xs[i])
        out[i] = min(max(out[i], lo, lo2), hi, hi2)
        out[i] = max(out[i], lo2) if lo2 > hi else out[i]
    return [round(v * 2.0) / 2.0 for v in out[1:-1]]


def _gray_balance(rep_t, rep_u, tau, F, damp):
    """Graubalance (CMY-Grauverlauf t/t/t/0): Rest in a*/b* zwischen vorhergesagtem Laminat-Druck und Ziel,
    in M-/Y-Zusatzkorrektur (%-Punkte) umgerechnet über die Empfindlichkeit der Einzelrampen. None ohne Felder."""
    pt = {p["name"]: p for p in rep_t["patches"]}
    pu = {p["name"]: p for p in rep_u["patches"]}
    ramps = {}
    for abbr, idx in (("M", 1), ("Y", 2)):
        r = {}
        for p in rep_t["patches"]:
            v = _cmyk(p["name"])
            if v is not None and not any(x for i, x in enumerate(v) if i != idx):
                r[float(v[idx])] = np.array(p["meas"], float)
        p0 = pt.get("0/0/0/0")
        if p0 is not None:
            r[0.0] = np.array(p0["meas"], float)
        if len(r) < 3:
            return None
        ramps[abbr] = (np.array(sorted(r)), np.array([r[t] for t in sorted(r)]))
    out = dict(dM=[], dY=[], err=[])
    found = False
    for n in NODES:
        nm = f"{n}/{n}/{n}/0"
        if nm not in pt or nm not in pu:
            out["dM"].append(0.0); out["dY"].append(0.0); out["err"].append((0.0, 0.0)); continue
        found = True
        lab_t = np.array(pt[nm]["meas"], float)
        lab_p = xyz_to_lab(lab_to_xyz(np.array(pu[nm]["meas"], float)) * tau + F)
        err = lab_p[1:] - lab_t[1:]                      # a*, b* (Vorhersage − Ziel)
        S = np.zeros((2, 2))
        for j, abbr in enumerate(("M", "Y")):
            tt, labs = ramps[abbr]
            h = 15.0
            lo, hi = max(n - h, 0.0), min(n + h, tt[-1])
            a = np.array([np.interp(hi, tt, labs[:, k]) - np.interp(lo, tt, labs[:, k]) for k in (1, 2)]) / (hi - lo)
            S[:, j] = a
        # M wirkt auf a*, Y auf b*; Kopplung berücksichtigen, aber stabil lösen (Ridge)
        lam = 0.02 * np.trace(S.T @ S)
        sol = np.linalg.solve(S.T @ S + lam * np.eye(2), S.T @ (-err))
        sol = np.clip(sol * damp, -3.0, 3.0)
        out["dM"].append(float(sol[0])); out["dY"].append(float(sol[1])); out["err"].append((float(err[0]), float(err[1])))
    return out if found else None


def _suggest_ramps(rep_target, rep_unlam, rep_lam, curves=None, damp=DAMP):
    """Kurvenvorschlag. rep_target = unlaminierter Report OHNE Kurven (Ziel), rep_unlam / rep_lam = unlaminiert /
    laminiert mit den aktuellen Kurven (gleicher Druckzustand). curves = {Name: [(ein %, aus %), ...]} der aktuell
    aktiven Kurven (Master, Cyan, Magenta, Yellow, Black); fehlend = linear. None, wenn keine Rampen/kein Fit."""
    curves = curves or {}
    fm = fit(rep_unlam, rep_lam)
    if fm is None:
        return None
    tau, F = fm["tau"], fm["F"]
    per = {}
    for ink_idx, (abbr, name) in enumerate(INKS):
        rt, ru = _ramp(rep_target, ink_idx), _ramp(rep_unlam, ink_idx)
        paper_t = next((v for k, v in rt.items() if k == 0.0), None)
        if paper_t is None:
            p0 = next((p for p in rep_target["patches"] if p["name"] == "0/0/0/0"), None)
            paper_t = None if p0 is None else lab_to_xyz(np.array(p0["meas"], float))
        if paper_t is None or len(rt) < 3 or len(ru) < 3:
            continue
        rt[0.0] = paper_t
        ch = INK_CH[abbr]
        tt = np.array(sorted(rt))
        yt = np.minimum.accumulate(np.array([rt[t][ch] for t in tt]))     # fallend, monoton
        tu = np.array(sorted(ru))
        yu = np.array([ru[t][ch] for t in tu]) if 0.0 in ru else np.array([paper_t[ch]] + [ru[t][ch] for t in tu])
        tu = tu if 0.0 in ru else np.r_[0.0, tu]
        inv = lambda y: float(np.interp(-y, -yt, tt))
        row = dict(need=[], now=[], d=[], flag=[])
        for n in NODES:
            y_tgt = float(np.interp(n, tt, yt))
            p_need = (y_tgt - F[ch]) / tau[ch]
            flag = "paper" if p_need > yt[0] else ("black" if p_need < yt[-1] else "")
            e_need = inv(min(max(p_need, yt[-1]), yt[0]))
            e_now = inv(float(np.interp(n, tu, yu)))
            d = max(-MAX_STEP, min(MAX_STEP, (e_need - e_now) * damp))
            row["need"].append(e_need); row["now"].append(e_now); row["d"].append(d); row["flag"].append(flag)
        per[abbr] = row
    if not per:
        return None
    cmy = [per[a]["d"] for a in ("C", "M", "Y") if a in per] or [per[a]["d"] for a in per]
    dm = np.mean(cmy, axis=0)
    gray = _gray_balance(rep_target, rep_unlam, tau, F, damp)
    if gray is not None and "M" in per and "Y" in per:
        for abbr, key in (("M", "dM"), ("Y", "dY")):
            per[abbr]["d"] = [d + g for d, g in zip(per[abbr]["d"], gray[key])]
    cur_m = [_curve_at(curves.get("Master"), n) for n in NODES]
    master = _clamp_curve([c + d for c, d in zip(cur_m, dm)])
    res = dict(tau=tau, F=F, fit_mean=fm["fit_mean"], fit_max=fm["fit_max"], damp=damp,
               master=dict(cur=cur_m, new=master, d=[float(x) for x in dm]), ch={}, per=per, gray=gray)
    for abbr, name in INKS:
        if abbr not in per:
            continue
        r = np.array(per[abbr]["d"]) - dm
        cur = [_curve_at(curves.get(name), n) for n in NODES]
        shown = bool(np.max(np.abs(r)) >= CHANNEL_MIN) or bool(curves.get(name))
        new = _clamp_curve([c + x for c, x in zip(cur, r)]) if shown else cur
        res["ch"][name] = dict(abbr=abbr, cur=cur, new=new, r=[float(x) for x in r], shown=shown,
                               flag=per[abbr]["flag"], changed=bool(np.max(np.abs(r)) >= CHANNEL_MIN))
    return res


def suggestion_text(s):
    """Reiner Text zum Eintragen in die Dot Gain Correction (Eingang → Ausgang)."""
    if not s:
        return ""
    xs = " / ".join(f"{n}" for n in NODES)
    rows = [f"Master: {xs} → " + " / ".join(_fmt(v, 1) for v in s["master"]["new"])]
    for name, c in s["ch"].items():
        if c["changed"] or any(abs(a - b) > 0.25 for a, b in zip(c["new"], c["cur"])):
            rows.append(f"{name}: {xs} → " + " / ".join(_fmt(v, 1) for v in c["new"]))
    return "\n".join(rows)


def suggestion_html(s, colors, note=None, hints=True):
    import html
    c = colors
    muted = f'color:{c["muted"]}'
    if not s:
        return ""

    def head(t):
        return (f'<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:16px"><tr>'
                f'<td style="border-bottom:1px solid {c["border"]};padding-bottom:3px">'
                f'<span style="color:{c["head"]};font-size:12pt;font-weight:600">{html.escape(t)}</span>'
                f'</td></tr></table><div style="margin-top:4px"></div>')

    def cell(cur, new, flag=""):
        diff = new - cur
        col = c["muted"] if abs(diff) < 0.25 else c["head"]
        mark = {"paper": " ¹", "black": " ²"}.get(flag, "")
        return (f'<td align="right" style="padding-right:14px"><span style="{muted}">{_fmt(cur, 1)}</span> → '
                f'<b style="color:{col}">{_fmt(new, 1)}</b>{mark}</td>')

    out = [head("Kurvenvorschlag (Dot Gain Correction, Eingang → Ausgang in %)")]
    if hints:
        out.append(f'<div style="{muted};font-size:9pt;margin-bottom:4px">aktuell → Vorschlag; Optimierung mit dem '
                   f'Vorwärtsmodell (ΔE00 zum Ziel über alle Prozessfelder), Schrittweite '
                   f'{int(round(s["damp"] * 100))} % des berechneten Wegs, Steigung zwischen den Stützpunkten '
                   f'{_fmt(SLOPE_MIN)}–{_fmt(SLOPE_MAX)}.</div>')
    t = '<table cellspacing="0" cellpadding="4"><tr><td></td>' + "".join(
        f'<td align="right" style="{muted};font-size:9pt;font-weight:600;border-bottom:1px solid {c["border"]};'
        f'padding-right:14px">{n} %</td>' for n in NODES) + "</tr>"
    t += '<tr><td style="padding-right:14px"><b>Master</b></td>' + "".join(
        cell(a, b) for a, b in zip(s["master"]["cur"], s["master"]["new"])) + "</tr>"
    for name, ch in s["ch"].items():
        if not ch["shown"]:
            continue
        t += f'<tr><td style="padding-right:14px"><b>{html.escape(name)}</b></td>' + "".join(
            cell(a, b, f) for a, b, f in zip(ch["cur"], ch["new"], ch["flag"])) + "</tr>"
    t += "</table>"
    out.append(t)
    skipped = [n for n, ch in s["ch"].items() if not ch["shown"]]
    if skipped:
        out.append(f'<div style="{muted};font-size:9pt;margin-top:4px">Unverändert (Rest zum Master unter '
                   f'{_fmt(CHANNEL_MIN, 0)} Punkt): {html.escape(", ".join(skipped))}.</div>')
    if s.get("ck_used") is False:
        out.append(f'<div style="{muted};font-size:9pt;margin-top:4px">Cyan und Black: keine Kurve – der Gewinn '
                   f'wäre nur {_fmt(s.get("ck_gain", 0.0), 2)} ΔE00 im Mittel (Schwelle {_fmt(OPT_CK_GAIN, 1)}).</div>')
    if hints and (any(f for ch in s["ch"].values() for f in ch["flag"]) or any(
            f for p in s["per"].values() for f in p["flag"])):
        out.append(f'<div style="{muted};font-size:9pt;margin-top:4px">¹ Ziel würde heller als das Papier '
                   f'(Papierweiß-Grenze, Kurve am Limit)  ² dunkler als der Schwarzboden.</div>')
    if note:
        out.append(f'<div style="margin:6px 0;color:{c["warn"]}">⚠&nbsp;{html.escape(note)}</div>')
    if hints:
        out.append(f'<div style="{muted};font-size:9pt;margin-top:8px">Richtwert, keine Garantie: Lauf-zu-Lauf-Drift '
                   f'ca. 1–2 Punkte, Reihenfolge Master/Kanalkurve in PrintFactory und Wirkung auf Mischfarben nicht '
                   f'erfasst. Eintragen, drucken, beide Reports (ohne/mit Laminat) neu messen und wiederholen. Die '
                   f'Kurven nur in einer eigenen Laminat-Variante der PMM verwenden – ohne Laminat wird der Druck '
                   f'damit schlechter. Master bei 10 % nicht unter ca. 6,5 (sonst Tonwertabrisse in hellen Verläufen).</div>')
    return "".join(out)


# ---------------------------------------------------------------------------
# Vorwärtsmodell, Kurvenvorschlag per Optimierung, Simulation – ab 2.7.1
# ---------------------------------------------------------------------------
# Vorwärtsmodell: Die Kurvenänderung verschiebt den effektiven Tonwert je Tinte (Master + Kanalanteil). Die Wirkung
# auf ein Feld folgt dem Produktmodell in kleinen Schritten: Δln XYZ = Σ_Tinte S(Tonwert) · Δe, S = Empfindlichkeit
# d ln XYZ / d Tonwert aus der Einzeltintenrampe des unlaminierten Reports. Laminat: XYZ_neu = XYZ_lam + τ · XYZ_ohne · (exp(Δ) − 1).
# Gilt nur für Prozessfelder (CMYK-Namen); Spotfarben bleiben unverändert.
OPT_REG_MASTER, OPT_REG_CHANNEL = 0.15, 0.6     # Regularisierung (Master darf mehr, Kanalkurven nur bei klarem Nutzen)
OPT_CK_GAIN = 0.3                              # Cyan/Black nur, wenn das mittlere ΔE00 dadurch mindestens so viel besser wird (2.7.4)
OPT_BOUND = 8.0                                # Grenze je Stützpunkt vor der Dämpfung (%-Punkte)


def _sens(ramp, ch):
    """Empfindlichkeit d ln XYZ_ch / d Tonwert (je %) als Funktion des Tonwerts, aus {Tonwert: XYZ}."""
    t = np.array(sorted(ramp), float)
    y = np.log(np.maximum(np.array([ramp[x][ch] for x in sorted(ramp)]), 1e-6))
    g = np.gradient(y, t)
    return lambda v: float(np.interp(v, t, g))


class _Model:
    """Vorwärtsmodell aus einem Report-Paar (unlaminiert / laminiert mit den aktuellen Kurven)."""

    def __init__(self, rep_unlam, rep_lam):
        fm = fit(rep_unlam, rep_lam)
        if fm is None:
            raise ValueError("zu wenige gemeinsame Felder")
        self.tau = fm["tau"]
        pu = {p["name"]: p for p in rep_unlam["patches"]}
        sens = []
        for i in range(4):
            ramp = _ramp(rep_unlam, i)
            p0 = pu.get("0/0/0/0")
            if p0 is not None:
                ramp[0.0] = lab_to_xyz(np.array(p0["meas"], float))
            sens.append([_sens(ramp, c) for c in range(3)] if len(ramp) >= 3 else None)
        self.idx, self.tones, self.xu, self.xl, self.S = [], [], [], [], []
        for n, p in enumerate(rep_lam["patches"]):
            v = _cmyk(p["name"]) if p["kind"] == "process" else None
            if v is None or p["name"] not in pu:
                continue
            self.idx.append(n); self.tones.append(v)
            self.xu.append(lab_to_xyz(np.array(pu[p["name"]]["meas"], float)))
            self.xl.append(lab_to_xyz(np.array(p["meas"], float)))
            self.S.append([[sens[k][c](v[k]) if (sens[k] is not None and v[k]) else 0.0 for c in range(3)]
                           for k in range(4)])
        self.tones, self.xu, self.xl, self.S = (np.array(a, float) for a in (self.tones, self.xu, self.xl, self.S))
        self.names = [rep_lam["patches"][n]["name"] for n in self.idx]

    def predict(self, dtone):
        """dtone: (4, len(NODES)) Gesamtänderung je Tinte (C, M, Y, K) in %-Punkten -> Lab (N, 3)."""
        xs = [0.0] + [float(n) for n in NODES] + [100.0]
        dln = np.zeros((len(self.idx), 3))
        for k in range(4):
            d = np.interp(self.tones[:, k], xs, [0.0] + list(dtone[k]) + [0.0])
            dln += self.S[:, k, :] * d[:, None]
        xn = np.maximum(self.xl + self.tau * self.xu * (np.exp(dln) - 1.0), 1e-4)
        return xyz_to_lab(xn)


def suggest(rep_target, rep_unlam, rep_lam, curves=None, damp=DAMP):
    """Kurvenvorschlag per Optimierung mit dem Vorwärtsmodell: Master + Kanalkurven (C, M, Y, K) an den Stützpunkten
    NODES so, dass der laminierte Druck dem unlaminierten Ziel (rep_target = Report OHNE Kurven) möglichst nahekommt
    (ΔE00 über alle Prozessfelder, robuster Verlust). curves = aktive Kurven {Name: [(ein, aus), ...]}.
    Ergebnisformat wie `_suggest_ramps` (zusätzlich 'model' = True). Ohne scipy Rückfall auf die Einzelrampen-Variante."""
    curves = curves or {}
    base = _suggest_ramps(rep_target, rep_unlam, rep_lam, curves, damp)
    if base is None:
        return None
    try:
        from scipy.optimize import least_squares
        mdl = _Model(rep_unlam, rep_lam)
    except Exception:
        return base
    pt = {p["name"]: p for p in rep_target["patches"]}
    keep = [i for i, n in enumerate(mdl.names) if n in pt]
    if len(keep) < 20:
        return base
    tgt = np.array([pt[mdl.names[i]]["meas"] for i in keep], float)
    nn = len(NODES)
    cur_m = np.array([_curve_at(curves.get("Master"), n) for n in NODES])

    def split(p):
        m, ch = p[:nn], p[nn:].reshape(4, nn)
        return m, ch, m[None, :] + ch

    def resid(p):
        m, ch, tot = split(p)
        lab = mdl.predict(tot)[keep]
        r = de2000(tgt, lab)
        return np.r_[r, OPT_REG_MASTER * m, OPT_REG_CHANNEL * ch.ravel()]

    lo = np.full(nn * 5, -OPT_BOUND); hi = np.full(nn * 5, OPT_BOUND)
    lo[0] = max(lo[0], 6.5 - cur_m[0] - 0.0)             # Master bei 10 % nie unter 6,5 (Tonwertabrisse)

    def run(active):
        """Optimierung nur mit den Kanälen in `active` (Indizes in INKS); die übrigen bleiben bei 0."""
        idx = list(range(nn)) + [nn + k * nn + j for k in active for j in range(nn)]

        def full(q):
            p = np.zeros(nn * 5); p[idx] = q
            return p
        r = least_squares(lambda q: resid(full(q)), np.zeros(len(idx)), bounds=(lo[idx], hi[idx]),
                          loss="soft_l1", f_scale=1.5, max_nfev=60)
        x = full(r.x) * damp
        m_, ch_, tot_ = split(x)
        de_mean = float(np.mean(de2000(tgt, mdl.predict(tot_)[keep])))
        return x, de_mean

    x_all, de_all = run([0, 1, 2, 3])
    x_myk, de_myk = run([1, 2])                           # nur Magenta und Yellow (plus Master)
    ck_gain = de_myk - de_all
    use_ck = ck_gain >= OPT_CK_GAIN                       # Cyan/Black nur bei deutlichem Gewinn (2.7.4)
    m, ch, tot = split(x_all if use_ck else x_myk)
    out = dict(base)
    out["model"] = True
    out["ck_gain"] = float(ck_gain); out["ck_used"] = bool(use_ck)
    out["master"] = dict(cur=[float(x) for x in cur_m],
                         new=_clamp_curve([c + d for c, d in zip(cur_m, m)]), d=[float(x) for x in m])
    chans = {}
    for k, (abbr, name) in enumerate(INKS):
        cur = [_curve_at(curves.get(name), n) for n in NODES]
        changed = bool(np.max(np.abs(ch[k])) >= CHANNEL_MIN)
        shown = changed or bool(curves.get(name))
        new = _clamp_curve([c + d for c, d in zip(cur, ch[k])]) if shown else cur
        flags = base["ch"][name]["flag"] if name in base["ch"] else [""] * nn
        chans[name] = dict(abbr=abbr, cur=cur, new=new, r=[float(x) for x in ch[k]], shown=shown, flag=flags,
                           changed=changed)
    out["ch"] = chans
    return out


def _recompute_summary(rep, sim_patches, base_summary):
    """Kennzahlen aus Feldern; Primaries/Grays nur als Veränderung eines Näherungssatzes zum Report-Wert."""
    P = {p["name"]: p for p in sim_patches}
    B = {p["name"]: p for p in rep["patches"]}
    proc = [p for p in sim_patches if p["kind"] == "process"]
    spot = [p for p in sim_patches if p["kind"] == "spot"]
    out = {}

    def put(key, val):
        v = base_summary.get(key)
        if v:
            out[key] = dict(dE=round(float(val), 2), tol=v["tol"], **{"pass": float(val) <= v["tol"]})

    if "0/0/0/0" in P:
        put("Substrate", P["0/0/0/0"]["dE"])
    if proc:
        put("Average", np.mean([p["dE"] for p in proc])); put("Maximum", max(p["dE"] for p in proc))
    for ch, n in zip("CMYK", ("100/0/0/0", "0/100/0/0", "0/0/100/0", "0/0/0/100")):
        if n in P:
            put("Primary " + ch, P[n]["dE"])
    if spot:
        put("Spot maximum", max(p["dE"] for p in spot))
    prim = [n for n in ("100/0/0/0", "0/100/0/0", "0/0/100/0", "0/0/0/100", "0/100/100/0", "100/0/100/0", "100/100/0/0") if n in P]
    if prim and base_summary.get("Primaries"):
        d = np.mean([P[n]["dE"] for n in prim]) - np.mean([B[n]["dE"] for n in prim if n in B])
        put("Primaries", base_summary["Primaries"]["dE"] + d)
    gr = [n for n in B if n in P and ((len(set(n.split("/")[:3])) == 1 and n.split("/")[0] != "0" and n.endswith("/0"))
                                      or n in ("10/6/6/0", "20/12/12/0", "40/27/27/0", "60/45/45/0", "80/65/65/0", "100/85/85/0"))]
    if gr:
        for key, fn in (("Grays Average", np.mean), ("Grays Maximum", max)):
            if base_summary.get(key):
                d = fn([P[n]["dE"] for n in gr]) - fn([B[n]["dE"] for n in gr])
                put(key, max(0.0, base_summary[key]["dE"] + d))
    return out


def simulate(rep_unlam, rep_lam, sugg, label="Simulation (Kurvenvorschlag)"):
    """Simulierter Laminat-Report nach Anwendung des Kurvenvorschlags (Kopie von rep_lam mit neuen Messwerten)."""
    if not sugg:
        return None
    try:
        mdl = _Model(rep_unlam, rep_lam)
    except Exception:
        return None
    dm = [n - c for n, c in zip(sugg["master"]["new"], sugg["master"]["cur"])]
    tot = np.zeros((4, len(NODES)))
    for k, (_abbr, name) in enumerate(INKS):
        ch = sugg["ch"].get(name)
        dch = [n - c for n, c in zip(ch["new"], ch["cur"])] if ch else [0.0] * len(NODES)
        tot[k] = np.array(dm) + np.array(dch)
    lab = mdl.predict(tot)
    sim_patches = [dict(p) for p in rep_lam["patches"]]
    for j, n in enumerate(mdl.idx):
        q = sim_patches[n]
        ref = np.array(q["ref"], float)
        q["meas"] = tuple(round(float(x), 2) for x in lab[j])
        q["dE"] = round(float(de2000(ref, lab[j])), 2)
        q["dL"], q["da"], q["db"] = (round(float(lab[j][i] - ref[i]), 2) for i in range(3))
    out = dict(rep_lam)
    out["patches"] = sim_patches
    out["summary"] = _recompute_summary(rep_lam, sim_patches, rep_lam.get("summary") or {})
    out["path"] = label
    out["simulated"] = True
    out["header"] = dict(rep_lam.get("header", {}), date="Simulation")
    return out
