"""Ebenen in der Anzeige auch ohne PrimeView-Ebenen (seit 1.8.36).

Die Ebenen Druck/Weiß/Lack/Überfüllung schreibt PrimeView nur auf Seiten, die es ergänzt (layers.py). Damit das Menü
„Ebenen ▾“ überall wirkt, wird für die Anzeige eine Kopie der Anzeigedatei erzeugt, in der die Objekte der
ausgeblendeten Ebenen nicht gemalt werden – zugeordnet über ihre Farbe wie beim Sperren (`layers.classify`):

  - Konturen/Flächen in Schneide-Spotfarben (CutContour, CutPath …)  → „Schnittkontur + Überfüllung“
  - Weiß- bzw. Lack-Spotfarben (RDG_WHITE, RDG_GLOSS …)              → Weiß bzw. Lack
  - alles andere (auch Bilder, Verläufe)                             → Druck

Der Block `/OC /PVLueb` (Überfüllung) bleibt unangetastet – er hängt an der Ebene „Schnittkontur + Überfüllung“ und
wird wie bisher über den Optional Content geschaltet. Datei, Speichern, Druck und Übergaben sind nicht betroffen.
"""
import hashlib
import os
import tempfile
import threading

import pikepdf

from . import recolor

DRUCK, WEISS, LACK, SCHNITT = "druck", "weiss", "lack", "schnitt"
KINDS = (DRUCK, WEISS, LACK, SCHNITT)

_lock = threading.Lock()
_made = {}                  # (Pfad, mtime, Größe, ausgeblendet) -> Kopie


def key_class(key):
    """Ebene eines Farbschlüssels aus `recolor` (Gerätefarbe, ICC, („SPOT“, Name))."""
    from .outline import is_cut_name, finish_kind
    try:
        space = key[0]
        if isinstance(space, tuple) and space and space[0] == "SPOT":
            name = space[1]
            if is_cut_name(name) and finish_kind(name) is None:
                return SCHNITT
            k = finish_kind(name)
            if k == "white":
                return WEISS
            if k == "varnish":
                return LACK
    except Exception:
        pass
    return DRUCK


class _Hide:
    """Menge für `recolor._walk(hide=…)`: enthält alle Regel-Schlüssel (Farbe, f/s), deren Ebene ausgeblendet ist."""

    def __init__(self, hidden):
        self.hidden = frozenset(hidden)

    def __contains__(self, rk):
        try:
            key = rk[0]
        except Exception:
            return False
        if key is None:
            return False
        if key == recolor.INHERIT:
            return DRUCK in self.hidden
        return key_class(key) in self.hidden

    def __bool__(self):
        return bool(self.hidden)


def _is_ueb(ins):
    return (isinstance(ins, pikepdf.ContentStreamInstruction) and str(ins.operator) == "BDC"
            and len(ins.operands) >= 2 and str(ins.operands[0]) == "/OC" and str(ins.operands[1]) == "/PVLueb")


def _split_ueb(instrs):
    """[(Befehle, geschützt?)]: Überfüllungsblöcke bleiben unverändert."""
    out, cur, i = [], [], 0
    while i < len(instrs):
        ins = instrs[i]
        if _is_ueb(ins):
            if cur:
                out.append((cur, False))
                cur = []
            depth, j = 0, i
            while j < len(instrs):
                op = str(instrs[j].operator) if isinstance(instrs[j], pikepdf.ContentStreamInstruction) else ""
                if op in ("BMC", "BDC"):
                    depth += 1
                elif op == "EMC":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            out.append((instrs[i:j + 1], True))
            i = j + 1
            continue
        cur.append(ins)
        i += 1
    if cur:
        out.append((cur, False))
    return out


def _drop_images(instrs, res):
    """Bilder, Inline-Bilder und Verläufe (sh) entfernen – sie gehören zur Ebene Druck."""
    xd = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
    out, n = [], 0
    for ins in instrs:
        if isinstance(ins, pikepdf.ContentStreamInlineImage):
            n += 1
            continue
        op = str(ins.operator)
        if op == "sh":
            n += 1
            continue
        if op == "Do" and ins.operands and isinstance(xd, pikepdf.Dictionary):
            x = xd.get(ins.operands[0])
            try:
                if x is not None and str(x.get("/Subtype")) == "/Image":
                    n += 1
                    continue
            except Exception:
                pass
        out.append(ins)
    return out, n


def _filter(instrs, res, hide, inherit=False):
    """Befehlsliste ohne die ausgeblendeten Ebenen; None = unverändert."""
    changed = False
    out = []
    for part, protect in _split_ueb(list(instrs)):
        if protect:
            out.extend(part)
            continue
        new, ch = recolor._walk(part, res, lambda *_a: None, rewrite={}, hide=hide, inherit=inherit)
        changed |= bool(ch)
        if DRUCK in hide.hidden:
            new, n = _drop_images(new, res)
            changed |= bool(n)
        out.extend(new)
    return out if changed else None


def _forms(res, seen):
    xd = res.get("/XObject") if isinstance(res, pikepdf.Dictionary) else None
    if not isinstance(xd, pikepdf.Dictionary):
        return
    for k in list(xd.keys()):
        x = xd[k]
        try:
            if str(x.get("/Subtype")) != "/Form":
                continue
            og = x.objgen
        except Exception:
            continue
        if og in seen:
            continue
        seen.add(og)
        yield x


def build(src, out, hidden):
    """Kopie von src ohne die Objekte der ausgeblendeten Ebenen nach out schreiben."""
    hide = _Hide(hidden)
    with pikepdf.open(src) as pdf:
        seen = set()
        for page in pdf.pages:
            res = recolor._page_resources(page)
            try:
                new = _filter(pikepdf.parse_content_stream(page), res, hide)
            except Exception:
                new = None
            if new is not None:
                page.obj["/Contents"] = pdf.make_stream(pikepdf.unparse_content_stream(new))
            todo = list(_forms(res, seen))
            while todo:
                f = todo.pop()
                fres = f.get("/Resources")
                todo.extend(_forms(fres, seen))
                try:
                    new = _filter(pikepdf.parse_content_stream(f), fres, hide, inherit=True)
                except Exception:
                    new = None
                if new is not None:
                    f.write(pikepdf.unparse_content_stream(new))
        pdf.save(out)


def variant(path, hidden):
    """Anzeigedatei mit ausgeblendeten Ebenen (zwischengespeichert je Datei-Stand und Ebenen); ohne ausgeblendete
    Ebene oder bei Fehlern der Pfad selbst."""
    hidden = frozenset(h for h in (hidden or ()) if h in KINDS)
    if not hidden or not str(path).lower().endswith(".pdf"):
        return path
    try:
        st = os.stat(path)
    except OSError:
        return path
    k = (os.path.abspath(path), st.st_mtime, st.st_size, hidden)
    with _lock:
        hit = _made.get(k)
        if hit and os.path.isfile(hit):
            return hit
        d = recolor.temp_dir()
        h = hashlib.sha1(repr(k).encode("utf-8", "replace")).hexdigest()[:16]
        out = os.path.join(d, f"ebenen_{h}.pdf")
        tmp = None
        try:
            if not os.path.isfile(out):
                fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=d)
                os.close(fd)
                build(path, tmp, hidden)
                os.replace(tmp, out)
        except Exception:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            return path
        if len(_made) > 40:
            _made.clear()
        _made[k] = out
        return out
