"""Spotfarben mit Bibliothekswerten anzeigen (ohne Ausgabesimulation).

Für die Anzeige wird die Alternativfarbe einer Spotfarbe (Separation bzw. DeviceN mit
einer Farbe), deren Name in einer Spotfarben-Bibliothek steht, durch den Lab-Wert der
Bibliothek ersetzt – nur im Speicher der Anzeige, die Datei bleibt unverändert. Tonwerte
verlaufen linear von Papierweiß (Lab 100/0/0) zum Bibliothekswert, wie in ProofView.

Schnell, weil:
  - je Seite erst beim ersten Rendern geprüft wird (Seiten ohne Spotfarben kosten fast nichts),
  - die Bibliotheken erst geladen werden, wenn eine Seite wirklich Spotfarben enthält
    (oder vorab im Hintergrund), und danach im Speicher bleiben.

Die Bibliothekseinstellungen (Ordner, Reihenfolge, ausgeschaltete Bibliotheken, ähnliche
Namen, Modus) teilen sich PrimeView und ProofView (ProofView-Einstellungen); PrimeView liest
sie dort und schreibt Änderungen aus „Spotfarben-Bibliotheken“ dorthin zurück.
"""
import json
import os
import threading

from . import spotlib

_lock = threading.RLock()
_libs = None            # aktive Bibliotheken (Liste) oder None = noch nicht geladen
_cfg = None             # Konfiguration, mit der _libs geladen wurde
_hits = {}              # Name -> Lab oder None


class LibConfig:
    """Bibliothekseinstellungen (aus ProofView, sonst Standard)."""

    def __init__(self, data=None):
        d = data or {}
        self.spotlib_dir = d.get("spotlib_dir", "") or ""
        self.spotlib_order = list(d.get("spotlib_order", []) or [])
        self.spotlib_off = list(d.get("spotlib_off", []) or [])
        self.spotlib_similar = bool(d.get("spotlib_similar", True))
        self.spotlib_mode = d.get("spotlib_mode", "always") or "always"
        self.from_proofview = data is not None

    def key(self):
        return (self.spotlib_dir, tuple(self.spotlib_order), tuple(self.spotlib_off),
                self.spotlib_similar, self.spotlib_mode)

    def folder(self):
        return self.spotlib_dir or spotlib.default_dir()


LIB_KEYS = ("spotlib_dir", "spotlib_order", "spotlib_off", "spotlib_similar", "spotlib_mode")


def proofview_settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    return os.path.join(base, "ProofView", "settings.json")


def save_proofview_config(cfg):
    """Bibliothekseinstellungen in die Einstellungen von ProofView schreiben (gemeinsam für
    beide Programme). Nur die Spotfarben-Schlüssel werden ersetzt, alles andere bleibt."""
    p = proofview_settings_path()
    data = {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as e:
        raise OSError(f"ProofView-Einstellungen nicht lesbar ({p}): {e}")
    for k in LIB_KEYS:
        data[k] = getattr(cfg, k)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".primeview.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, p)


def proofview_config():
    """Einstellungen aus %APPDATA%\\ProofView\\settings.json (falls vorhanden)."""
    p = proofview_settings_path()
    try:
        with open(p, "r", encoding="utf-8") as f:
            return LibConfig(json.load(f))
    except (OSError, ValueError):
        return LibConfig()


def configure(cfg):
    """Neue Konfiguration setzen (Bibliotheken werden bei Bedarf neu geladen).
    Gibt True zurück, wenn sie sich geändert hat."""
    global _cfg, _libs
    with _lock:
        if _cfg is None or _cfg.key() != cfg.key():
            changed = _cfg is not None
            _cfg = cfg
            _libs = None
            _hits.clear()
            return changed
        return False


def config():
    with _lock:
        return _cfg


def libs():
    """Aktive Bibliotheken (lädt beim ersten Aufruf)."""
    global _libs
    with _lock:
        if _libs is None:
            cfg = _cfg or LibConfig()
            try:
                _libs = spotlib.active(cfg)
            except Exception:
                _libs = []
        return _libs


def preload():
    """Bibliotheken im Hintergrund laden (z. B. beim Programmstart)."""
    threading.Thread(target=libs, daemon=True).start()


def lookup(name):
    """Lab-Wert der Spotfarbe oder None."""
    with _lock:
        if name in _hits:
            return _hits[name]
        cfg = _cfg or LibConfig()
        hit = spotlib.lookup(name, libs(), similar=cfg.spotlib_similar)
        lab = tuple(float(v) for v in hit[0]) if hit else None
        _hits[name] = lab
        return lab


# ---------------------------------------------------------------------------
# Seite im Anzeige-Dokument (PyMuPDF) anpassen; gelesen wird die Struktur mit pikepdf
# ---------------------------------------------------------------------------
_LAB_CS = "[/Lab<</WhitePoint[0.9642 1 0.8249]/Range[-128 127 -128 127]>>]"


def _fn(lab):
    l, a, b = (round(float(v), 3) for v in lab)
    return f"<</FunctionType 2/Domain[0 1]/C0[100 0 0]/C1[{l:g} {a:g} {b:g}]/N 1>>"


def _num(obj):
    try:
        return obj.objgen[0] if obj.is_indirect else 0
    except Exception:
        return 0


def _loc(obj, parent, key):
    """Ort eines Objekts für PyMuPDF: (xref, Schlüsselpfad) – Pfad '' = das Objekt selbst."""
    n = _num(obj)
    if n:
        return (n, "")
    x, p = parent
    return (x, f"{p}/{key}" if p else key)


def _spot_name(arr):
    import pikepdf
    fam = str(arr[0])
    if fam == "/Separation" and isinstance(arr[1], pikepdf.Name):
        return str(arr[1])[1:]
    if (fam == "/DeviceN" and isinstance(arr[1], pikepdf.Array) and len(arr[1]) == 1
            and isinstance(arr[1][0], pikepdf.Name)):
        return str(arr[1][0])[1:]
    return None


def _is_finish(name):
    try:
        from .outline import finish_kind
        return bool(finish_kind(name))
    except Exception:
        return False


def _alt_is_lab(arr):
    import pikepdf
    try:
        alt = arr[2]
        return isinstance(alt, pikepdf.Array) and str(alt[0]) == "/Lab"
    except Exception:
        return False


class PagePatcher:
    """Ersetzt in einem PyMuPDF-Dokument die Alternativfarben der Spotfarben einer Seite."""

    def __init__(self, path):
        import pikepdf
        self.pdf = pikepdf.open(path)
        self.done = set()           # bereits geänderte Farbräume (Ort)
        self.seen = set()           # besuchte Ressourcen/XObjects (Objektnummer)

    def close(self):
        try:
            self.pdf.close()
        except Exception:
            pass

    def patch(self, doc, index):
        """Gibt die Anzahl geänderter Farbräume zurück."""
        try:
            page = self.pdf.pages[index].obj
        except Exception:
            return 0
        found = []
        res, loc = self._page_resources(page)
        if res is not None:
            self._resources(res, loc, found)
        if not found:
            return 0
        cfg = config() or LibConfig()
        n = 0
        for arr, where in found:
            name = _spot_name(arr)
            if not name or name in ("All", "None"):
                continue
            if _is_finish(name):
                continue            # Weiß/Lack: Darstellung als Schicht (render.finish_info)
            if cfg.spotlib_mode == "nolab" and _alt_is_lab(arr):
                continue            # „nur ohne Lab in der PDF“ (Einstellung in ProofView)
            lab = lookup(name)
            if lab is None:
                continue
            try:
                head = f"[{arr[0].unparse().decode('latin-1')} {arr[1].unparse().decode('latin-1')}"
                new = f"{head} {_LAB_CS} {_fn(lab)}]"
                x, p = where
                if p:
                    doc.xref_set_key(x, p, new)
                else:
                    doc.update_object(x, new)
                n += 1
            except Exception:
                continue
        return n

    # ------------------------------------------------------------------
    def _page_resources(self, page):
        node, k = page, 0
        while node is not None and k < 50:
            if "/Resources" in node:
                r = node.get("/Resources")
                return r, _loc(r, (_num(node), ""), "Resources")
            node = node.get("/Parent")
            k += 1
        return None, None

    def _check(self, cs, where, found):
        import pikepdf
        if not isinstance(cs, pikepdf.Array) or len(cs) < 4:
            return
        if str(cs[0]) not in ("/Separation", "/DeviceN"):
            return
        if where in self.done:
            return
        self.done.add(where)
        found.append((cs, where))

    def _resources(self, res, loc, found, depth=0):
        import pikepdf
        if depth > 12 or not isinstance(res, pikepdf.Dictionary):
            return
        n = _num(res)
        if n:
            if n in self.seen:
                return
            self.seen.add(n)
        csd = res.get("/ColorSpace")
        if isinstance(csd, pikepdf.Dictionary):
            cl = _loc(csd, loc, "ColorSpace")
            for k in list(csd.keys()):
                v = csd[k]
                self._check(v, _loc(v, cl, k[1:]), found)
        shd = res.get("/Shading")
        if isinstance(shd, pikepdf.Dictionary):
            sl = _loc(shd, loc, "Shading")
            for k in list(shd.keys()):
                sh = shd[k]
                self._shading(sh, _loc(sh, sl, k[1:]), found)
        xd = res.get("/XObject")
        if isinstance(xd, pikepdf.Dictionary):
            for k in list(xd.keys()):
                x = xd[k]
                xn = _num(x)
                if not xn or xn in self.seen:
                    continue
                self.seen.add(xn)
                st = str(x.get("/Subtype"))
                if st == "/Form":
                    r = x.get("/Resources")
                    if r is not None:
                        self._resources(r, _loc(r, (xn, ""), "Resources"), found, depth + 1)
                elif st == "/Image":
                    cs = x.get("/ColorSpace")
                    if cs is not None:
                        self._check(cs, _loc(cs, (xn, ""), "ColorSpace"), found)
        pd = res.get("/Pattern")
        if isinstance(pd, pikepdf.Dictionary):
            pl = _loc(pd, loc, "Pattern")
            for k in list(pd.keys()):
                pat = pd[k]
                ploc = _loc(pat, pl, k[1:])
                pn = _num(pat)
                if pn:
                    if pn in self.seen:
                        continue
                    self.seen.add(pn)
                if "/Shading" in pat:
                    sh = pat.get("/Shading")
                    self._shading(sh, _loc(sh, ploc, "Shading"), found)
                r = pat.get("/Resources")
                if r is not None:
                    self._resources(r, _loc(r, ploc, "Resources"), found, depth + 1)

    def _shading(self, sh, where, found):
        try:
            cs = sh.get("/ColorSpace")
        except Exception:
            return
        if cs is not None:
            self._check(cs, _loc(cs, where, "ColorSpace"), found)
