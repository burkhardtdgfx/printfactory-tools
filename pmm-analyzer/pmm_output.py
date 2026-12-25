# -*- coding: utf-8 -*-
"""
Strukturierte Darstellung der Textausgabe (Ausgabe-Ansicht der GUI)
===================================================================
Die Analyse-Funktionen in pmm_analyzer.py erzeugen weiterhin Konsolentext
(Abschnitte "--- Titel ---", Schluessel: Wert, Tabellen mit festen Spalten).
Dieses Modul wandelt diesen Text in Qt-Rich-Text (HTML-Teilmenge) um:
Abschnitte mit Ueberschriften, Tabellen statt Fliesstext, je Kanal eine Karte,
Hinweise und Abweichungen farbig abgesetzt.

render_output_html(text, colors, dark, chart_src) -> HTML-String
"""

import html
import os
import re

import pmm_analyzer as core

esc = html.escape

# Ueberschriften huebscher schreiben (Konsolentext ist ASCII)
_TITLE_FIX = [("Saettigungspunkte", "Sättigungspunkte"), ("Kanaele", "Kanäle"),
              ("Tintenkanaele", "Tintenkanäle"), ("Huellvolumen", "Hüllvolumen"),
              ("Geraete", "Geräte"), ("Baender", "Bänder"), ("Weisspunkt", "Weißpunkt"),
              ("Saettigung", "Sättigung"), ("unterscheiden", "unterscheiden")]


def _pretty(s):
    for a, b in _TITLE_FIX:
        s = s.replace(a, b)
    return s


# ---------------------------------------------------------------------------
# Bausteine
# ---------------------------------------------------------------------------

def _heading(title, c):
    return (f'<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:20px">'
            f'<tr><td style="border-bottom:1px solid {c["border"]}; padding-bottom:3px">'
            f'<span style="color:{c["head"]}; font-size:12pt; font-weight:600">'
            f'{esc(_pretty(title))}</span></td></tr></table><div style="margin-top:4px"></div>')


def _note(text, c, kind="note"):
    col = {"note": c["muted"], "info": c["head"], "warn": c["warn"], "err": c["err"]}[kind]
    mark = {"note": "", "info": "ⓘ&nbsp;", "warn": "⚠&nbsp;", "err": "✖&nbsp;"}[kind]
    size = "9pt" if kind == "note" else "10pt"
    return (f'<div style="margin:3px 0 3px 0; color:{col}; font-size:{size}">'
            f'{mark}{esc(text)}</div>')


def _kv_table(rows, c, keyw=240, pad=3):
    t = f'<table cellspacing="0" cellpadding="{pad}">'
    for k, v in rows:
        t += (f'<tr><td width="{keyw}" style="color:{c["muted"]}; padding-right:14px">'
              f'{esc(k)}</td><td>{v}</td></tr>')
    return t + "</table>"


def _grid(header, rows, c, align=None):
    """Tabelle mit Kopfzeile; rows = Liste von Listen (Zellen bereits HTML)."""
    t = '<table cellspacing="0" cellpadding="4">'
    if header:
        t += "<tr>" + "".join(
            f'<td style="color:{c["muted"]}; font-size:9pt; font-weight:600; '
            f'border-bottom:1px solid {c["border"]}; padding-right:14px"'
            f'{(" align=" + chr(34) + align[i] + chr(34)) if align else ""}>{esc(h)}</td>'
            for i, h in enumerate(header)) + "</tr>"
    for r in rows:
        t += "<tr>" + "".join(
            f'<td style="padding-right:14px"'
            f'{(" align=" + chr(34) + align[i] + chr(34)) if align else ""}>{cell}</td>'
            for i, cell in enumerate(r)) + "</tr>"
    return t + "</table>"


def _card(title_html, body_html, c):
    return (f'<table width="100%" cellspacing="0" cellpadding="8" style="margin-top:8px">'
            f'<tr><td bgcolor="{c["bar"]}" style="border:1px solid {c["border"]}">'
            f'{title_html}{body_html}</td></tr></table>')


def _swatch(name, dark):
    return (f'<span style="color:{core.ink_plot_color(name, dark)}">■</span>&nbsp;')


# ---------------------------------------------------------------------------
# Zeilenklassen
# ---------------------------------------------------------------------------

_AB_RE = re.compile(r"^(?P<k>.+?)\s+A:\s*(?P<a>.+?)\s+B:\s*(?P<b>.+?)\s*$")
_REPEAT_AB_RE = re.compile(r"^(?P<k>\w[\w ]*?) A: (?P<a>.+?)\s{3,}(?P=k) B: (?P<b>.+)$")
_KV_RE = re.compile(r"^(?P<k>[^:=]{1,70}?):\s+(?P<v>.+)$")
_SPLIT_RE = re.compile(r"\s{3,}(?=[A-Za-zÄÖÜ][^:]{0,30}:\s)")
_BAND_RE = re.compile(r"^L\*\s*([\d-]+)\s+n=\s*(\d+)\s+mittel\s+([\d.]+)\s+p95\s+([\d.]+)"
                      r"\s+max\s+([\d.]+)")
_SOLID_RE = re.compile(
    r"^(?P<k>\w[\w ]*?)\s+A \((?P<ca>[\d.]+)%\): (?P<la>L\*\S+ a\*\S+ b\*\S+)\s+"
    r"B \((?P<cb>[\d.]+)%\): (?P<lb>L\*\S+ a\*\S+ b\*\S+)\s+dE76=\s*(?P<de>[\d.]+)(?P<rest>.*)$")
_DIFF_RE = re.compile(r"^\[unterschiedlich\]\s+(?P<k>.+?):\s+A=(?P<a>.*?)\s{2,}B=(?P<b>.*)$")
_PCT_RE = re.compile(r"^(-?[\d.]+)\s*%$")


def _classify(raw):
    s = raw.strip()
    if not s:
        return "blank", s
    if s.startswith("(") and s.endswith(")"):
        return "note", s[1:-1]
    if re.match(r"^([AB] - )?Hinweis:", s):
        return "info", s
    if s.startswith("WARNUNG") or re.match(r"^[AB] - WARNUNG", s):
        return "warn", s
    if s.startswith("FEHLER") or "FEHLER" in s[:12]:
        return "err", s
    if _SOLID_RE.match(s):
        return "solid", s
    if _DIFF_RE.match(s):
        return "diff", s
    if _BAND_RE.match(s):
        return "band", s
    if _AB_RE.match(s):
        return "ab", s
    if _KV_RE.match(s) and not s.endswith(":"):
        return "kv", s
    return "text", s


def _kv_pairs(s):
    """Eine Zeile kann mehrere 'Schluessel: Wert' enthalten (durch >=3 Leerzeichen getrennt)."""
    out = []
    for part in _SPLIT_RE.split(s):
        m = _KV_RE.match(part.strip())
        if m:
            out.append((m.group("k").strip(), m.group("v").strip()))
        else:
            out.append(("", part.strip()))
    return out


def _delta_cell(a, b, c):
    ma, mb = _PCT_RE.match(a.strip()), _PCT_RE.match(b.strip())
    if not (ma and mb):
        return ""
    d = float(mb.group(1)) - float(ma.group(1))
    if abs(d) < 0.05:
        return f'<span style="color:{c["muted"]}">±0</span>'
    col = c["warn"] if abs(d) >= 5 else c["fg"]
    return f'<span style="color:{col}">{d:+.0f}&nbsp;%</span>'


def _fmt_lab(s):
    return esc(s.replace("L*", "L* ").replace(" a*", "  a* ").replace(" b*", "  b* "))


# ---------------------------------------------------------------------------
# Generischer Abschnitts-Renderer
# ---------------------------------------------------------------------------

def _render_lines(lines, c, dark, tag_colors=("#3f7ad6", "#d6803f"), keyw=240, pad=3):
    """Rendert eine Zeilenfolge; gleichartige Zeilen werden zu einer Tabelle zusammengefasst."""
    out = []
    buf_kind, buf = None, []

    def flush():
        nonlocal buf_kind, buf
        if not buf:
            return
        k = buf_kind
        if k == "kv":
            rows = []
            for s in buf:
                for key, val in _kv_pairs(s):
                    rows.append((key, esc(val)) if key else ("", esc(val)))
            out.append(_kv_table(rows, c, keyw, pad))
        elif k == "ab":
            rows = []
            for s in buf:
                m = _AB_RE.match(s)
                a, b = m.group("a"), m.group("b")
                same = a.strip() == b.strip()
                rows.append([esc(m.group("k")),
                             f'<span style="color:{tag_colors[0]}">{esc(a)}</span>',
                             f'<span style="color:{tag_colors[1]}">{esc(b)}</span>',
                             _delta_cell(a, b, c) if not same else
                             f'<span style="color:{c["muted"]}">±0</span>' if _PCT_RE.match(a.strip()) else ""])
            if any(r[3] for r in rows):
                out.append(_grid(["", "A", "B", "Δ"], rows, c))
            else:
                out.append(_grid(["", "A", "B"], [r[:3] for r in rows], c))
        elif k == "band":
            rows = []
            for s in buf:
                g = _BAND_RE.match(s).groups()
                rows.append([f"L* {esc(g[0])}", f"{int(g[1]):,}".replace(",", "."), g[2], g[3], g[4]])
            out.append(_grid(["Helligkeit", "Knoten", "mittel ΔE2000", "p95", "max"], rows, c,
                             align=["left", "right", "right", "right", "right"]))
        elif k == "solid":
            rows = []
            for s in buf:
                m = _SOLID_RE.match(s)
                de = float(m.group("de"))
                col = c["err"] if de > 3 else (c["warn"] if de > 2 else c["ok"])
                rest = m.group("rest").strip()
                flag = ""
                if "deutliche" in rest:
                    flag += f'<span style="color:{c["err"]}">deutliche Abweichung</span> '
                if "Saettigungspunkt" in rest:
                    flag += f'<span style="color:{c["muted"]}">anderer Sättigungspunkt</span>'
                rows.append([_swatch(m.group("k"), dark) + esc(m.group("k")),
                             f'{m.group("ca")}&nbsp;%', _fmt_lab(m.group("la")),
                             f'{m.group("cb")}&nbsp;%', _fmt_lab(m.group("lb")),
                             f'<span style="color:{col}"><b>{de:.2f}</b></span>', flag])
            out.append(_grid(["Kanal", "Clip A", "Lab A", "Clip B", "Lab B", "ΔE76", ""],
                             rows, c))
        elif k == "diff":
            rows = []
            for s in buf:
                m = _DIFF_RE.match(s)
                rows.append([esc(m.group("k")),
                             f'<span style="color:{tag_colors[0]}">{esc(m.group("a"))}</span>',
                             f'<span style="color:{tag_colors[1]}">{esc(m.group("b"))}</span>'])
            out.append(_grid(["Einstellung", "A", "B"], rows, c))
        elif k in ("info", "warn", "err", "note"):
            for s in buf:
                out.append(_note(s, c, "info" if k == "info" else k))
        else:  # text
            for s in buf:
                out.append(f'<div style="margin:2px 0">{esc(s)}</div>')
        buf_kind, buf = None, []

    for raw in lines:
        # "Messtarget A: x   Messtarget B: y" -> "Messtarget  A: x  B: y"
        raw = _REPEAT_AB_RE.sub(lambda m: f"{m.group('k')}  A: {m.group('a')}  B: {m.group('b')}", raw)
        kind, s = _classify(raw)
        if kind == "blank":
            flush()
            continue
        if kind != buf_kind:
            flush()
            buf_kind = kind
        buf.append(s)
    flush()
    return "".join(out)


# ---------------------------------------------------------------------------
# Spezielle Abschnitte
# ---------------------------------------------------------------------------

def _variants_table(lines, c):
    """'Name: k=v, k=v, ...' -> Tabelle Einstellung x Variante, gleiche Werte nur einmal."""
    names, data, others = [], [], []
    for raw in lines:
        s = raw.strip()
        m = re.match(r"^(.+?):\s+(\w+=.*)$", s)
        if m and "[unterschiedlich]" not in s:
            kv = {}
            for part in re.split(r",\s(?=\w+=)", m.group(2)):
                if "=" in part:
                    k, v = part.split("=", 1)
                    kv[k.strip()] = v.strip()
            names.append(m.group(1)); data.append(kv)
        else:
            others.append(raw)
    html_out = ""
    if names:
        keys = []
        for kv in data:
            for k in kv:
                if k not in keys:
                    keys.append(k)
        common, varying = [], []
        for k in keys:
            vals = [kv.get(k, "–") for kv in data]
            (common if len(set(vals)) == 1 else varying).append((k, vals))
        if common:
            html_out += _kv_table([(k, esc(v[0])) for k, v in common], c)
        if varying:
            rows = [[esc(k)] + [esc(v) for v in vals] for k, vals in varying]
            html_out += '<div style="margin-top:8px"></div>' + _grid(["Abweichend"] + names, rows, c)
        elif len(names) > 1:
            html_out += _note("Alle Varianten haben dieselben Einstellungen.", c, "note")
    return html_out, others


def _linearization(lines, c, dark, chart_html):
    notes, cards, cur = [], [], None
    for raw in lines:
        if not raw.strip():
            continue
        m = re.match(r"^ {1,3}(\S.*):\s*$", raw)
        if m and not raw.startswith("    "):
            cur = [m.group(1).strip(), []]
            cards.append(cur)
        elif cur is None:
            notes.append(raw)
        else:
            cur[1].append(raw)
    out = _render_lines(notes, c, dark) + chart_html
    for name, body in cards:
        out += _card(f'<div style="font-size:11pt"><b>{_swatch(name, dark)}{esc(name)}</b></div>',
                     _render_lines(body, c, dark, keyw=330, pad=2), c)
    return out


def _icc_profiles(lines, c, dark):
    cards, cur = [], None
    for raw in lines:
        if not raw.strip():
            continue
        if re.match(r"^ {1,3}\S", raw):
            cur = [raw.strip(), []]
            cards.append(cur)
        elif cur is not None:
            cur[1].append(raw)
    out = ""
    for name, body in cards:
        out += _card(f'<div><b>{esc(name)}</b></div>', _render_lines(body, c, dark), c)
    return out


def _clip_table(lines, c, dark, ink_lines=None):
    """Info: Saettigungspunkt (Clip) je Kanal, optional zusammen mit Ink clip."""
    ink = {}
    for raw in ink_lines or []:
        m = re.match(r"^\s*(.+?)\s+(-?[\d.]+%|-)\s*$", raw)
        if m:
            ink[m.group(1).strip()] = m.group(2)
    rows = []
    for raw in lines:
        m = re.match(r"^\s*(.+?)\s+(-?[\d.]+%|-)\s*$", raw)
        if not m:
            continue
        n = m.group(1).strip()
        row = [_swatch(n, dark) + esc(n), esc(m.group(2))]
        if ink_lines is not None:
            row.append(esc(ink.get(n, "–")))
        rows.append(row)
    hdr = ["Kanal", "Sättigungspunkt (Clip)"] + (["Ink clip"] if ink_lines is not None else [])
    return _grid(hdr, rows, c)


# ---------------------------------------------------------------------------
# Hauptfunktion
# ---------------------------------------------------------------------------

def _split_sections(text):
    pre, sections, cur = [], [], None
    for line in text.splitlines():
        m = re.match(r"^---\s*(.+?)\s*---\s*$", line.strip())
        if m and not line.startswith(" "):
            cur = [m.group(1), []]
            sections.append(cur)
        elif line.startswith("====="):
            continue
        elif cur is None:
            pre.append(line)
        else:
            cur[1].append(line)
    return pre, sections


def render_output_html(text, c, dark=False, chart_src=None, chart_w=760):
    chart_html = ""
    if chart_src:
        chart_html = (f'<div style="margin:8px 0"><img src="{chart_src}" width="{chart_w}" '
                      f'height="{int(chart_w * 5.2 / 9.0)}"></div>')
    pre, sections = _split_sections(text)
    out = []

    # --- Titel + Vorspann -------------------------------------------------
    rest = []
    files = []
    in_files = False
    title = None
    for line in pre:
        s = line.strip()
        m = re.match(r"^PMM-Datei:\s*(.+)$", s)
        mv = re.match(r"^Vergleich:\s*(.+?)\s+<->\s+(.+)$", s)
        if m:
            p = m.group(1)
            title = (f'<div style="font-size:15pt; font-weight:600">{esc(os.path.basename(p))}</div>'
                     f'<div style="color:{c["muted"]}; font-size:9pt">{esc(p)}</div>')
        elif mv:
            a, b = mv.group(1), mv.group(2)
            title = (f'<div style="font-size:15pt; font-weight:600">PMM-Vergleich</div>'
                     f'<div style="font-size:10pt"><span style="color:#3f7ad6"><b>A</b></span> '
                     f'{esc(os.path.basename(a))}</div>'
                     f'<div style="font-size:10pt"><span style="color:#d6803f"><b>B</b></span> '
                     f'{esc(os.path.basename(b))}</div>')
        elif s.startswith("Enthaltene Dateien"):
            in_files = True
        elif in_files and s:
            files.append(s)
        elif s:
            rest.append(line)
    if title:
        out.append(title)
    if rest:
        out.append('<div style="margin-top:10px"></div>' + _render_lines(rest, c, dark))
    if files:
        rows = []
        for f in files:
            m = re.match(r"^(.*?)\s+\(([\d,\.]+) Bytes\)$", f)
            if m:
                kb = float(m.group(2).replace(",", "")) / 1024
                size = f"{kb / 1024:.1f} MB" if kb >= 1024 else f"{kb:.0f} kB"
                rows.append([esc(m.group(1)), f'<span style="color:{c["muted"]}">{size}</span>'])
            else:
                rows.append([esc(f), ""])
        out.append(_heading("Enthaltene Dateien", c))
        out.append(_grid(None, rows, c, align=["left", "right"]))

    # --- Abschnitte -------------------------------------------------------
    chart_done = False
    by_title = {t: l for t, l in sections}
    skip = set()
    for title_s, lines in sections:
        if title_s in skip:
            continue
        low = title_s.lower()
        # Info: Saettigungspunkte + Ink clip zu einer Tabelle zusammenfassen
        if low.startswith("saettigungspunkte aller"):
            ink_t = next((t for t in by_title if t.lower().startswith("ink clip")), None)
            out.append(_heading("Sättigungspunkte und Ink clip" if ink_t else title_s, c))
            out.append(_clip_table(lines, c, dark, by_title.get(ink_t) if ink_t else None))
            if ink_t:
                skip.add(ink_t)
                out.append(_note("Ink clip = gedruckte Tintenmenge bei 100 % Eingabe (Ende der "
                                 "ResultCurve), so zeigt es auch der PrintFactory Calibrator. "
                                 "Light-Tinten werden dort nicht aufgeführt.", c, "note"))
            continue
        if low.startswith("linearisierung"):
            out.append(_heading(title_s, c))
            out.append(_linearization(lines, c, dark, chart_html))
            chart_done = True
            continue
        if low.startswith("solidfarben-vergleich") and chart_html and not chart_done:
            out.append(_heading("Linearisierungsdiagramm (Tonwertkurven)", c))
            out.append(chart_html)
            chart_done = True
        if low.startswith("icc-profile"):
            out.append(_heading(title_s, c))
            out.append(_icc_profiles(lines, c, dark))
            continue
        out.append(_heading(title_s, c))
        if low.startswith("profile/varianten") and any(re.match(r"^\s*.+?:\s+\w+=", l) for l in lines):
            tbl, others = _variants_table(lines, c)
            out.append(tbl + _render_lines(others, c, dark))
            continue
        out.append(_render_lines(lines, c, dark))
    if chart_html and not chart_done:
        out.append(_heading("Linearisierungsdiagramm (Tonwertkurven)", c))
        out.append(chart_html)
    return '<div style="margin:6px 10px 20px 10px">' + "".join(out) + "</div>"
