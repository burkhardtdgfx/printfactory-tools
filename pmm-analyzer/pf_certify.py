"""pf_certify.py - PrintFactory Certify-Report (PDF) einlesen.

Liest Kopfdaten, Kennzahlen und die Feldtabelle aus einem PrintFactory
"Certify Report". Manche dieser PDFs haben eine defekte Schriftkodierung
(Text erscheint als Sonderzeichen). PyMuPDF liefert dann eine feste
Zeichenverschiebung, die hier zurueckgerechnet wird.

Abhaengigkeit: pymupdf
"""
import re

pymupdf = None


def _load_pymupdf():
    """PyMuPDF erst bei Bedarf laden: ein Fehler beim Import (z. B. fehlende Layout-Ressourcen
    im gebauten Programm) darf nicht den Programmstart verhindern."""
    global pymupdf
    if pymupdf is None:
        try:
            import pymupdf as _m
        except Exception as e:
            try:
                import fitz as _m
            except Exception:
                raise RuntimeError(f"PyMuPDF konnte nicht geladen werden: {e}")
        pymupdf = _m
    return pymupdf


# Bekannte Referenz ISO Coated v2 (C100) zur Plausibilitaetspruefung
_REF_C100 = (54.99, -37.00, -49.99)

_SPECIAL = {'Þ': '.', 'ñ': '-', 'ß': ':', 'Ĩ': ' ', 'ô': '(', 'õ': ')',
            'į': '>', 'ĸ': '_', 'ī': '+', 'ð': ',', 'ĕ': '%'}


def _decode_char(c):
    o = ord(c)
    if 166 <= o <= 191:            # a..z  (+69)
        return chr(o - 69)
    if 133 <= o <= 158:            # A..Z  (+68)
        return chr(o - 68)
    if 203 <= o <= 211:            # 1..9
        return str(o - 202)
    if c == 'Ô':                   # 0
        return '0'
    return _SPECIAL.get(c, c)


def _decode(text):
    return ''.join(_decode_char(c) for c in text)


def _is_garbled(text):
    return 'Certif' not in text and 'Reference' not in text and 'Substrate' not in text


def _num(tok):
    try:
        return float(tok)
    except ValueError:
        return None


def read_certify_report(path):
    doc = _load_pymupdf().open(path)
    raw = '\n'.join(p.get_text() for p in doc)
    garbled = _is_garbled(raw)
    text = _decode(raw) if garbled else raw
    lines = [l.strip() for l in text.split('\n')]

    rep = {'path': path, 'garbled_font': garbled, 'header': {}, 'summary': {}, 'patches': []}

    # --- Kopfdaten
    prof = None
    for i, l in enumerate(lines):          # normales PDF: Wert nach "Printer / profile:"
        if l == 'profile:' and i > 0 and lines[i - 1] == 'Printer':
            buf = []
            for x in lines[i + 1:i + 6]:
                if x in ('Reference', 'Certification'):
                    break
                buf.append(x)
            prof = ' '.join(buf)
            break
    if prof is None:                       # dekodiertes PDF: eine Zeile mit '>'
        prof = next((l for l in lines if l.count('>') >= 2), None)
    if prof:
        prof = prof.replace('→', '>')
        rep['header']['printer_profile'] = prof
        rep['header']['variant'] = prof.split('>')[-1].strip()
    m = re.search(r'(\d{1,2}[./]\d{1,2}[./]\d{4}[^\n]*)', text)
    if m:
        rep['header']['date'] = m.group(1).strip()
    m = re.search(r'\((M[0-3])\)|\n(M[0-3])\n', text)
    if m:
        rep['header']['measurement'] = next(g for g in m.groups() if g)

    # --- Kennzahlen: Label (ggf. ueber 2 Zeilen, endet auf ':'), dann Wert + Toleranz
    canon = [('grays average', 'Grays Average'), ('grays maximum', 'Grays Maximum'),
             ('spot maximum', 'Spot maximum'), ('primaries', 'Primaries'),
             ('primary c', 'Primary C'), ('primary m', 'Primary M'), ('primary y', 'Primary Y'),
             ('primary k', 'Primary K'), ('substrate', 'Substrate'), ('average', 'Average'),
             ('maximum', 'Maximum')]
    label, buf, vals = None, [], []
    for l in lines:
        if label is None or len(vals) >= 2:
            if label and len(vals) >= 2 and label not in rep['summary']:
                rep['summary'][label] = {'dE': vals[0], 'tol': vals[1], 'pass': vals[0] <= vals[1]}
            if label and len(vals) >= 2:
                label, vals = None, []
            if not l or re.search(r'\d', l):
                continue
            buf.append(l)
            if l.endswith(':'):
                key = ' '.join(buf).lower().replace(':', '').strip()
                key = re.sub(r'\s+', ' ', key)
                label = next((n for k, n in canon if key.endswith(k)), None)
                buf = []
                if 'single' in key or len(rep['summary']) >= 11:
                    break
        else:
            for tok in l.replace('+', ' ').split():
                v = _num(tok)
                if v is not None and '.' in tok:
                    vals.append(v)
    if label and len(vals) >= 2 and label not in rep['summary']:
        rep['summary'][label] = {'dE': vals[0], 'tol': vals[1], 'pass': vals[0] <= vals[1]}

    # --- Feldtabelle
    # CMYK-Felder: 4 Ganzzahlen + 6 Lab + dE
    nums = []
    for l in lines:
        for tok in l.split():
            nums.append(_num(tok))
    k = 0
    while k < len(nums) - 10:
        w = nums[k:k + 11]
        if (None not in w and all(v == int(v) and 0 <= v <= 100 for v in w[:4])
                and all(abs(v) < 130 for v in w[4:]) and 0 <= w[10] < 40
                and any(v != int(v) for v in w[4:10])):
            rep['patches'].append({'name': '%d/%d/%d/%d' % tuple(w[:4]), 'kind': 'process',
                                   'A': tuple(w[4:7]), 'B': tuple(w[7:10]), 'dE': w[10]})
            k += 11
        else:
            k += 1

    # Spotfelder: Name endet auf '%', danach 6 Lab + dE
    def _is_val_line(x):
        t = x.split()
        return bool(t) and all(_num(v) is not None for v in t)
    for i, l in enumerate(lines):
        if re.search(r'\d+%$', l):
            parts = [l]               # umbrochene Namen: bis zu 3 Zeilen davor dazunehmen
            j = i - 1
            while j >= 0 and len(parts) < 4:
                x = lines[j]
                xs = x.strip()
                if (not xs or xs == '\xa0' or _is_val_line(x) or re.search(r'\d+%$', x)
                        or xs in ('a', 'b', 'L', 'ΔE', '+E00', 'E00', 'ΔE00', 'dE')
                        or len(xs) <= 2 or 'eference' in xs or 'easured' in xs):
                    break
                parts.insert(0, x)
                j -= 1
            name = ' '.join(parts)
            if len(name) <= 4 or name.lower().startswith(('result', 'single')):
                continue
            vals = []
            j = i + 1
            while j < len(lines) and len(vals) < 7:
                vv = [_num(t) for t in lines[j].split()]
                if not vv:
                    j += 1
                    continue
                if None in vv:
                    break
                vals += vv
                j += 1
            if len(vals) >= 7:
                rep['patches'].append({'name': name, 'kind': 'spot', 'A': tuple(vals[0:3]),
                                       'B': tuple(vals[3:6]), 'dE': vals[6]})

    # --- Spaltenreihenfolge (Referenz/Messung) ueber C100 bestimmen + pruefen
    c100 = next((p for p in rep['patches'] if p['name'] == '100/0/0/0'), None)
    if c100 is None:
        raise ValueError('Feld C100 nicht gefunden - Report-Format unbekannt.')
    da = sum(abs(a - b) for a, b in zip(c100['A'], _REF_C100))
    db = sum(abs(a - b) for a, b in zip(c100['B'], _REF_C100))
    if min(da, db) > 0.05:
        raise ValueError('Referenzwert C100 nicht erkannt - Dekodierung unsicher, Abbruch.')
    ref_is_a = da < db
    for p in rep['patches']:
        p['ref'], p['meas'] = (p['A'], p['B']) if ref_is_a else (p['B'], p['A'])
        p['dL'] = round(p['meas'][0] - p['ref'][0], 2)
        p['da'] = round(p['meas'][1] - p['ref'][1], 2)
        p['db'] = round(p['meas'][2] - p['ref'][2], 2)
        del p['A'], p['B']
    return rep


if __name__ == '__main__':
    import sys, json
    r = read_certify_report(sys.argv[1])
    print(json.dumps({k: r[k] for k in ('garbled_font', 'header', 'summary')}, indent=1, ensure_ascii=False))
    print(len(r['patches']), 'Felder')
    for p in r['patches']:
        if p['name'] in ('0/0/0/100', '0/0/0/0') or '751' in p['name']:
            print(p)
