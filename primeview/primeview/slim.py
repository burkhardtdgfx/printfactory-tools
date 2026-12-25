"""Seiteninhalte entschlacken (Punkt 311, seit 1.16.14).

Manche Seiteninhalte bestehen größtenteils aus Zustandsbefehlen ohne Wirkung: Linienwerte und Farben, die gesetzt und
gleich wieder überschrieben werden, ohne dass dazwischen etwas gemalt wird (z. B. `1 j 0 j 1 j 0 j …`). Das kostet
beim Auslesen (Objektauswahl, Farbscan, Bearbeiten) viel Zeit. Bis 1.16.13 hat PrimeView solche Inhalte beim
Verschieben/Skalieren selbst erzeugt (vecedit.block schrieb den ganzen Zustandsverlauf vor jedes Objekt).

`squash` entfernt nur, was nachweislich keine Wirkung hat:
- in einer Folge von Zustandsbefehlen ohne anderen Befehl dazwischen bleibt je Linienwert (w, J, j, M, d, ri, i) nur
  der letzte, je Füll- bzw. Konturfarbe nur die letzte vollständige Angabe (letztes cs/g/rg/k und die Werte danach);
- leere `q … Q`-Klammern;
- auf Wunsch PrimeView-Textmarkierungen `/PVt… BMC … EMC` (Wortnummern aus „Text in Kurven“). Standard: sie bleiben –
  objsel liest daraus beim nächsten Öffnen wieder die Wörter (Buchstaben in Kurven bleiben als Wort wählbar), RIPs
  übergehen Markierungen;
- Textzustand (Tf, Tc, Tw, Tz, TL, Ts, Tr) in Inhalten ganz ohne Text (BT) und ohne Formen.
cm, gs, Beschneidungen, Malbefehle, Markierungen und alles andere bleiben unverändert und in ihrer Reihenfolge.

`slim_copy` legt beim Öffnen eine bereinigte Kopie an (%TEMP%\\PrimeView\\Bereinigt, die Datei selbst bleibt
unverändert), wenn der Inhalt überwiegend aus solchen Befehlen besteht. `tidy` läuft beim Speichern.
"""
import hashlib
import os
import re
import tempfile

import pikepdf

SINGLE = frozenset(("w", "J", "j", "M", "d", "ri", "i"))
FILL = frozenset(("cs", "sc", "scn", "g", "rg", "k"))
FILL_START = frozenset(("cs", "g", "rg", "k"))
STROKE = frozenset(("CS", "SC", "SCN", "G", "RG", "K"))
STROKE_START = frozenset(("CS", "G", "RG", "K"))
STATE = SINGLE | FILL | STROKE
TEXT_STATE = frozenset(("Tf", "Tc", "Tw", "Tz", "TL", "Ts", "Tr"))
PVT_RE = re.compile(r"^/PVt\d")

MIN_BYTES = 1_000_000          # Seiteninhalt ab dieser Größe (entpackt) prüfen
MIN_SHARE = 0.5                # Anteil der Zustandsbefehle (grob gezählt), ab dem die genaue Bereinigung lohnt
MIN_GAIN = 0.25                # Kopie nur, wenn mindestens so viele Befehle wegfallen

_TOK = re.compile(rb"(?<![A-Za-z0-9/#\\])(j|J|w|M|d|ri|i|cs|sc|scn|CS|SC|SCN|g|rg|k|G|RG|K)(?=[\s\[\]()<>/%]|\Z)")
_ANY = re.compile(rb"(?<![A-Za-z0-9/#\\])([A-Za-z'\"][A-Za-z*'\"0-9]?[A-Za-z*]?)(?=[\s\[\]()<>/%]|\Z)")


def _op(ins):
    if isinstance(ins, pikepdf.ContentStreamInlineImage):
        return "BI"
    return str(ins.operator)


def _squash_run(run):
    """Folge reiner Zustandsbefehle → nur die wirksamen (Reihenfolge bleibt)."""
    if len(run) < 2:
        return run
    ops = [_op(x) for x in run]
    keep = set()
    last = {}
    for k, op in enumerate(ops):
        if op in SINGLE:
            last[op] = k
    keep.update(last.values())
    for group, start in ((FILL, FILL_START), (STROKE, STROKE_START)):
        idx = [k for k, op in enumerate(ops) if op in group]
        if not idx:
            continue
        st = [k for k in idx if ops[k] in start]
        keep.update(k for k in idx if k >= st[-1]) if st else keep.add(idx[-1])
    return [x for k, x in enumerate(run) if k in keep]


def squash(instrs, text=None, strip_pvt=False):
    """Befehlsliste bereinigen (siehe Moduldoku). text=False: Textzustand entfernen (Aufrufer weiß, dass kein Text
    folgt); None = selbst prüfen (kein BT und kein Do im Inhalt). Rückgabe: neue Liste."""
    ops = [_op(x) for x in instrs]
    if text is None:
        text = "BT" in ops or "Do" in ops
    out, run = [], []
    for ins, op in zip(instrs, ops):
        if op in STATE:
            run.append(ins)
            continue
        if run:
            out.extend(_squash_run(run))
            run = []
        if not text and op in TEXT_STATE:
            continue
        out.append(ins)
    if run:
        out.extend(_squash_run(run))
    # PVt-Markierungen samt passendem EMC
    res, stack = [], []
    for ins in out:
        op = _op(ins)
        if strip_pvt and op == "BMC" and ins.operands and PVT_RE.match(str(ins.operands[0])):
            stack.append(True)
            continue
        if op in ("BMC", "BDC"):
            stack.append(False)
        elif op == "EMC" and stack and stack.pop():
            continue
        res.append(ins)
    # leere q … Q
    out = []
    for ins in res:
        if out and _op(ins) == "Q" and _op(out[-1]) == "q":
            out.pop()
            continue
        out.append(ins)
    return out


def _raw(page_obj):
    c = page_obj.get("/Contents")
    if c is None:
        return b""
    if isinstance(c, pikepdf.Array):
        return b"".join(x.read_bytes() for x in c if isinstance(x, pikepdf.Stream))
    return c.read_bytes() if isinstance(c, pikepdf.Stream) else b""


def bloated(raw):
    """Grobe Prüfung ohne Zerlegen: großer Inhalt, überwiegend Zustandsbefehle."""
    if len(raw) < MIN_BYTES:
        return False
    n_state = sum(1 for _ in _TOK.finditer(raw))
    n_all = sum(1 for _ in _ANY.finditer(raw))
    return n_all > 0 and n_state / n_all >= MIN_SHARE


def needs_slim(path):
    """Schnelle Prüfung beim Öffnen: hat eine Seite einen aufgeblähten Inhalt?"""
    try:
        with pikepdf.open(path) as pdf:
            for page in pdf.pages:
                if bloated(_raw(page.obj)):
                    return True
    except Exception:
        return False
    return False


def _clean_page(pdf, page):
    instrs = list(pikepdf.parse_content_stream(page))
    new = squash(instrs)
    if len(new) >= len(instrs):
        return len(instrs), len(instrs)
    page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(new))
    return len(instrs), len(new)


def _work_dir():
    d = os.path.join(tempfile.gettempdir(), "PrimeView", "Bereinigt")
    os.makedirs(d, exist_ok=True)
    return d


class SlimResult:
    def __init__(self, pdf, before, after):
        self.pdf, self.before, self.after = pdf, before, after

    def message(self):
        def mio(n):
            return f"{n / 1e6:.1f}".replace(".", ",") + " Mio." if n >= 1e6 else f"{n:,}".replace(",", ".")
        return f"Seiteninhalt bereinigt: {mio(self.before)} → {mio(self.after)} Befehle (wirkungslose " \
               f"Zustandsbefehle entfernt, Aussehen unverändert)"


def slim_copy(path, progress=None):
    """Bereinigte Kopie anlegen, wenn sie sich lohnt → SlimResult, sonst None. Die Datei selbst bleibt unverändert."""
    if not needs_slim(path):
        return None
    st = os.stat(path)
    key = hashlib.sha1(f"slim|{os.path.abspath(path)}|{st.st_mtime}|{st.st_size}".encode("utf-8")).hexdigest()[:10]
    folder = os.path.join(_work_dir(), key)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".pdf")
    meta = out + ".n"
    if os.path.exists(out) and os.path.getsize(out) > 0 and os.path.exists(meta):
        try:
            with open(meta, encoding="ascii") as f:
                b, a = (int(x) for x in f.read().split())
            return SlimResult(out, b, a)
        except Exception:
            pass
    before = after = 0
    with pikepdf.open(path) as pdf:
        pages = list(pdf.pages)
        for k, page in enumerate(pages):
            if progress:
                progress(k, len(pages))
            raw = _raw(page.obj)
            if not bloated(raw):
                continue
            b, a = _clean_page(pdf, page)
            before += b
            after += a
        if not before or after > before * (1 - MIN_GAIN):
            return None
        try:
            pdf.remove_unreferenced_resources()
        except Exception:
            pass
        tmp = out + ".tmp"
        pdf.save(tmp, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
        os.replace(tmp, out)
    with open(meta, "w", encoding="ascii") as f:
        f.write(f"{before} {after}")
    return SlimResult(out, before, after)


# ---- 335: Linien zusammenfassen (CAD-Pläne) ---------------------------------------------------------------------
PATH_OPS = frozenset(("m", "l", "c", "v", "y", "re", "h"))
MERGE_MIN = 20000              # Seite mit mindestens so vielen Konturen (S/s) prüfen
MERGE_GAIN = 5                 # Kopie nur, wenn die Zahl der Konturen mindestens auf ein Fünftel sinkt
MERGE_MAX = 400                # höchstens so viele Linien je zusammengefasstem Objekt (Auswahl/Geometrie bleiben handlich)
_S_TOK = re.compile(rb"(?<![A-Za-z0-9/#\\])[Ss](?=[\s\[\]()<>/%]|\Z)")


def stroke_count(raw):
    """Grob: Zahl der Kontur-Malbefehle im Seiteninhalt (ohne Zerlegen)."""
    return sum(1 for _ in _S_TOK.finditer(raw))


def _opaque_gs(res, name):
    """Grafikzustand ohne Transparenz für Konturen (CA = 1, Füllmethode Normal, keine Maske)?"""
    try:
        gs = res.ExtGState[name]
        if float(gs.get("/CA", 1)) < 1:
            return False
        bm = gs.get("/BM")
        if bm is not None:
            bms = [str(x) for x in bm] if isinstance(bm, pikepdf.Array) else [str(bm)]
            if bms and bms[0] not in ("/Normal", "/Compatible"):
                return False
        sm = gs.get("/SMask")
        if sm is not None and str(sm) != "/None":
            return False
        return True
    except Exception:
        return False


def merge_strokes(instrs, res, max_sub=MERGE_MAX):
    """Aufeinanderfolgende Konturen ohne Zustandswechsel dazwischen zu einem Pfad mit EINEM S zusammenfassen.
    Gleiches Aussehen: gleiche Farbe/Linienstärke/Strichelung (das Muster beginnt je Teilpfad neu), nur deckende
    Konturen (bei Transparenz würden sich Überlappungen sonst anders addieren), keine Beschneidungspfade, kein Text.
    Rückgabe: (neue Befehle, Konturen vorher, Konturen nachher)."""
    CSI, OP = pikepdf.ContentStreamInstruction, pikepdf.Operator
    out, run, cur = [], [], []
    n_run = 0
    before = after = 0
    stack, opaque, in_text, clip = [], True, False, False

    def flush():
        nonlocal run, n_run, after
        if n_run:
            out.extend(run)
            out.append(CSI([], OP("S")))
            after += 1
        run, n_run = [], 0
    for ins in instrs:
        if isinstance(ins, pikepdf.ContentStreamInlineImage):
            flush()
            out.extend(cur)
            cur = []
            out.append(ins)
            continue
        op = str(ins.operator)
        if op in PATH_OPS:
            cur.append(ins)
            continue
        if op in ("W", "W*"):
            clip = True
            cur.append(ins)
            continue
        if op in ("S", "s"):
            before += 1
            if not clip and opaque and not in_text and cur:
                run.extend(cur)
                if op == "s":
                    run.append(CSI([], OP("h")))
                n_run += 1
                cur = []
                if n_run >= max_sub:
                    flush()
                continue
            flush()
            out.extend(cur)
            out.append(ins)
            after += 1
            cur, clip = [], False
            continue
        flush()
        if cur:
            out.extend(cur)
            cur = []
        out.append(ins)
        if op in ("f", "F", "f*", "B", "B*", "b", "b*", "n"):
            clip = False
        elif op == "q":
            stack.append(opaque)
        elif op == "Q":
            opaque = stack.pop() if stack else True
        elif op == "gs" and ins.operands:
            opaque = _opaque_gs(res, ins.operands[0])
        elif op == "BT":
            in_text = True
        elif op == "ET":
            in_text = False
    flush()
    out.extend(cur)
    return out, before, after


def needs_merge(path):
    try:
        with pikepdf.open(path) as pdf:
            for page in pdf.pages:
                if stroke_count(_raw(page.obj)) >= MERGE_MIN:
                    return True
    except Exception:
        return False
    return False


def merge_copy(path, progress=None):
    """Kopie mit zusammengefassten Linien anlegen, wenn es sich lohnt → SlimResult (vorher/nachher = Zahl der
    Konturen), sonst None. Die Datei selbst bleibt unverändert."""
    if not needs_merge(path):
        return None
    st = os.stat(path)
    key = hashlib.sha1(f"merge|{MERGE_MAX}|{os.path.abspath(path)}|{st.st_mtime}|{st.st_size}".encode("utf-8")
                       ).hexdigest()[:10]
    folder = os.path.join(_work_dir(), key)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".pdf")
    meta = out + ".m"
    if os.path.exists(out) and os.path.getsize(out) > 0 and os.path.exists(meta):
        try:
            with open(meta, encoding="ascii") as f:
                b, a = (int(x) for x in f.read().split())
            return MergeResult(out, b, a)
        except Exception:
            pass
    before = after = 0
    with pikepdf.open(path) as pdf:
        pages = list(pdf.pages)
        for k, page in enumerate(pages):
            if progress:
                progress(k, len(pages))
            if stroke_count(_raw(page.obj)) < MERGE_MIN:
                continue
            instrs = list(pikepdf.parse_content_stream(page))
            new, b, a = merge_strokes(instrs, page.obj.get("/Resources") or pikepdf.Dictionary())
            if a * MERGE_GAIN > b:
                continue
            page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(new))
            before += b
            after += a
        if not before:
            return None
        tmp = out + ".tmp"
        pdf.save(tmp, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
        os.replace(tmp, out)
    with open(meta, "w", encoding="ascii") as f:
        f.write(f"{before} {after}")
    return MergeResult(out, before, after)


class MergeResult(SlimResult):
    def message(self):
        def n(x):
            return f"{x:,}".replace(",", ".")
        return f"Linien zusammengefasst: {n(self.before)} → {n(self.after)} Konturobjekte (gleiche Farbe und " \
               f"Strichstärke direkt hintereinander, Druckbild unverändert)"


def tidy(pdf):
    """Beim Speichern: Textzustand ohne Text entfernen, aufgeblähte Inhalte bereinigen.
    Nur Seiten, bei denen ein schneller Blick auf die Bytes etwas erwarten lässt. Rückgabe: Anzahl geänderter Seiten."""
    n = 0
    for page in pdf.pages:
        try:
            raw = _raw(page.obj)
            if not raw:
                continue
            want = bloated(raw) or (b"Tf" in raw and b"BT" not in raw)
            if not want:
                continue
            b, a = _clean_page(pdf, page)
            n += a < b
        except Exception:
            continue
    if n:
        try:
            pdf.remove_unreferenced_resources()
        except Exception:
            pass
    return n


def cleanup(max_age=3 * 86400):
    """Alte Kopien löschen (Ordner je Datei)."""
    import shutil
    import time
    d = _work_dir()
    now = time.time()
    for name in os.listdir(d):
        p = os.path.join(d, name)
        try:
            if now - os.path.getmtime(p) > max_age:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass
