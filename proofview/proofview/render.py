"""Rendering über Ghostscript (tiffsep) und Softproof über LittleCMS (Pillow ImageCms).

Ablauf:
  PDF --Ghostscript tiffsep, Ausgabeprofil--> CMYK-Komposit + Einzelauszüge (inkl. Spotfarben)
  CMYK-Komposit --LittleCMS: Ausgabeprofil -> Monitorprofil--> Bildschirmdarstellung

DeviceCMYK wird standardmäßig mit dem Ausgabeprofil interpretiert, d.h. die CMYK-Werte
der Datei bleiben unverändert (wie bei einem Proof mit „Werte beibehalten“).
"""
import glob
import os
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageCms

from .gslocate import no_window
from .settings import long_path, new_work_dir, work_dir

Image.MAX_IMAGE_PIXELS = None

PROCESS = ("Cyan", "Magenta", "Yellow", "Black")
INTENT_NAMES = ["Perzeptiv", "Relativ farbmetrisch", "Sättigung", "Absolut farbmetrisch"]


class RenderError(Exception):
    pass


# Objektklassen für getrennte Rendering Intents (wie PrintFactory → Preferences → Color)
CLS_DEFAULT, CLS_RGB_IMG, CLS_RGB_VEC, CLS_CMYK_IMG = 0, 1, 2, 3
CLS_NAMES = {CLS_DEFAULT: "CMYK-Vektor / Grau / Lab / Spotfarbe", CLS_RGB_IMG: "RGB-Bild",
             CLS_RGB_VEC: "RGB-Vektor/Text", CLS_CMYK_IMG: "CMYK-Bild"}
INTENT_KEYS = {CLS_DEFAULT: "cmyk_vec", CLS_RGB_IMG: "rgb_img", CLS_RGB_VEC: "rgb_vec",
               CLS_CMYK_IMG: "cmyk_img"}


def lcms_intent(i):
    """Intent für LittleCMS im Druckermodus: absolut = relativ + Papiersimulation (paper_scale)."""
    return 1 if int(i) == 3 else int(i)


@dataclass
class RenderResult:
    page: int
    dpi: float
    composite: Image.Image                 # CMYK, im Farbraum des Ausgabeprofils
    separations: list = field(default_factory=list)   # [(name, ndarray uint8, 255 = 100 %)]
    profile: str = ""
    # Druckermodus (RGB-/Mehrkanal-Druckerprofil): Darstellung kommt aus einem
    # ProPhoto-RGB-Rendering, das per Softproof-Transformation durchs Druckerprofil läuft.
    rgb: Image.Image = None
    printer_profile: str = ""
    rgb16: object = None                   # Druckermodus: ProPhoto-RGB 16 Bit (H, W, 3) für Messwerte
    intent: int = 1                        # verwendeter Rendering Intent
    paper_scale: object = None             # Proofing: Papierton-Faktoren (XYZ) oder None
    rgb_intent: int = 1                    # Intent für RGB-Bilder (nur noch für Cache-Schlüssel)
    rgb_mask: object = None                # veraltet (bis 2.1.4), immer None
    # Getrennte Intents (ab 2.1.5): Objektklasse je Pixel (None = überall Klasse 0) und Intent je
    # Klasse (0 perzeptiv, 1 relativ, 2 Sättigung, 3 absolut = relativ + Papiersimulation)
    cls_map: object = None                 # uint8 (H, W): CLS_DEFAULT/CLS_RGB_IMG/CLS_RGB_VEC/CLS_CMYK_IMG
    cls_intents: dict = field(default_factory=dict)

    @property
    def size(self):
        return self.composite.size

    def sep(self, name):
        for n, a in self.separations:
            if n == name:
                return a
        return None

    def tac(self, include_spots=False):
        """Gesamtfarbauftrag in Prozent (float32-Array)."""
        acc = np.zeros(self.separations[0][1].shape, dtype=np.uint16) if self.separations else None
        for n, a in self.separations:
            if n in PROCESS or include_spots:
                acc += a
        return acc.astype(np.float32) / 2.55

    def values_at(self, x, y):
        """Farbwerte in Prozent an Pixelposition."""
        out = []
        for n, a in self.separations:
            if 0 <= y < a.shape[0] and 0 <= x < a.shape[1]:
                out.append((n, a[y, x] / 2.55))
        return out


def _is_unc(p):
    return p.startswith("\\\\") or p.startswith("//")


def _gs_path(p):
    # Lokale Pfade mit Vorwärts-Schrägstrichen; Netzwerkpfade (\\server\freigabe)
    # müssen unter Windows ihre Backslashes behalten, sonst findet Ghostscript sie nicht.
    p = long_path(p)
    if _is_unc(p):
        return p.replace("/", "\\") if os.sep == "\\" else p
    return p.replace("\\", "/")


def _permits(path, is_dir=False):
    """--permit-file-read für Datei und Ordner, in allen Schreibweisen, die Ghostscript
    unter Windows vergleichen könnte (Kurz-/Langname, Laufwerksbuchstabe groß/klein)."""
    variants = set()
    for p in {path, long_path(path)}:
        p = os.path.abspath(p)
        d = p if is_dir else os.path.dirname(p)
        for x in (d.replace("\\", "/").rstrip("/") + "/", d.rstrip("\\/") + os.sep):
            variants.add(x)
            if len(x) > 1 and x[1] == ":":
                variants.add(x[0].lower() + x[1:])
                variants.add(x[0].upper() + x[1:])
        if not is_dir:
            for x in (p, p.replace("\\", "/")):
                variants.add(x)
    return [f"--permit-file-read={v}" for v in sorted(variants)]


def _lab_spot(pdf, lab):
    """(Lab-Alternativfarbraum, Tint-Funktion Papierweiß -> lab) für eine Bibliotheksfarbe."""
    import pikepdf
    cs = pikepdf.Array([pikepdf.Name.Lab, pikepdf.Dictionary(
        WhitePoint=[0.9642, 1.0, 0.8249], Range=[-128, 127, -128, 127])])
    fn = pdf.make_indirect(pikepdf.Dictionary(
        FunctionType=2, Domain=[0, 1], C0=[100.0, 0.0, 0.0],
        C1=[round(float(v), 3) for v in lab], N=1))
    return cs, fn


def _strip_devicen_attributes(src, dst, mode="object", annot_mode="all", extlib=None,
                              extmode="always", hide_finish=False, paper=False):
    """Kopie der PDF mit eindeutigen Spotfarben-Definitionen. Gibt Anzahl der Änderungen zurück.

    Manche Programme (z. B. PrintFactory) legen eine Spotfarbe im DeviceN-Farbraum und
    zusätzlich in dessen /Colorants mit abweichendem Lab-Wert (dem Bibliothekswert) an.
    Ghostscript rechnet die Colorants nur über einen CMYK-Umweg (Farbraum wird beschnitten).

    mode="object":    Colorants entfernen -> Alternativfarbe des Objekts (wie Acrobat).
    mode="colorants": Alternativfarbe + Tint-Funktion aller gleichnamigen Spotfarben durch
                      die Colorants-Definition ersetzen (wie ein RIP mit Farbbibliothek).
    hide_finish:      Weiß und Lack (Erkennung am Namen) bekommen den Farbmittelnamen /None –
                      laut PDF-Norm zeichnen sie dann nichts. Nur für die Farbdarstellung
                      (Softproof, Farbraum-Warnung, Druckertinte): wie PrintFactory, wo White und
                      Varnish mit Deckkraft 0 angelegt sind; darunterliegende Farben bleiben sichtbar.
    paper:            ganz unten auf jeder Seite eine weiße Fläche in Seitengröße (Papier).
                      Umgeht einen Ghostscript-Fehler (10.02 bis 10.08): Beim 16-Bit-RGB-Rendering
                      (tiff48nc) mit -dOverprint=/simulate werden Bilder mit Transparenzmaske (SMask)
                      über leerem Papier zu Pixelrauschen, wenn die Seite Spotfarben-Farbräume und
                      ein Überdrucken-ExtGState enthält. Über einer weißen Fläche rechnet er richtig.
    """
    from .outline import finish_kind
    import pikepdf
    n = 0
    with pikepdf.open(src) as pdf:
        library = {}     # Name -> (Alternativfarbraum, Tint-Funktion) aus /Colorants
        if mode == "colorants":
            for obj in pdf.objects:
                try:
                    if (isinstance(obj, pikepdf.Array) and len(obj) > 4
                            and str(obj[0]) == "/DeviceN"):
                        for name, sep in obj[4].get("/Colorants", {}).items():
                            if (isinstance(sep, pikepdf.Array) and len(sep) >= 4
                                    and str(sep[0]) == "/Separation"):
                                library.setdefault(str(name).lstrip("/"), (sep[2], sep[3]))
                except Exception:
                    continue

        # Spotfarben-Bibliothek (z. B. PrintFactory): Name -> Lab, hat Vorrang
        ext = {}
        for name, lab in (extlib or {}).items():
            ext[name] = _lab_spot(pdf, lab)

        def spot_name(arr):
            fam = str(arr[0])
            if fam == "/Separation":
                return str(arr[1]).lstrip("/")
            if fam == "/DeviceN" and isinstance(arr[1], pikepdf.Array) and len(arr[1]) == 1:
                return str(arr[1][0]).lstrip("/")
            return None

        done = set()

        def fix(arr):
            nonlocal n
            if not (isinstance(arr, pikepdf.Array) and len(arr) >= 4):
                return
            fam = str(arr[0])
            if fam not in ("/DeviceN", "/Separation"):
                return
            try:
                key = arr.objgen if arr.is_indirect else None
            except Exception:
                key = None
            if key and key in done:
                return
            if key:
                done.add(key)
            if hide_finish:
                try:
                    if fam == "/Separation":
                        if finish_kind(str(arr[1]).lstrip("/")):
                            arr[1] = pikepdf.Name("/None")
                            n += 1
                            return
                    elif isinstance(arr[1], pikepdf.Array):
                        names = [str(x).lstrip("/") for x in arr[1]]
                        if names and all(finish_kind(x) for x in names):
                            # nur Weiß/Lack: als Separation /None (Ghostscript ignoriert ein
                            # DeviceN [/None] im Komposit nicht, Separation /None schon)
                            alt, fn = arr[2], arr[3]
                            while len(arr):
                                del arr[0]
                            for x in (pikepdf.Name("/Separation"), pikepdf.Name("/None"), alt, fn):
                                arr.append(x)
                            n += 1
                            return
                        if any(finish_kind(x) for x in names):
                            # Mischung mit anderen Farben: Näherung, Weiß/Lack-Anteil als /None
                            arr[1] = pikepdf.Array([pikepdf.Name("/None") if finish_kind(x)
                                                    else pikepdf.Name("/" + x) for x in names])
                            n += 1
                except Exception:
                    pass
            name = spot_name(arr)
            if name and name in ext:
                alt_is_lab = isinstance(arr[2], pikepdf.Array) and str(arr[2][0]) == "/Lab"
                if extmode == "always" or not alt_is_lab:
                    arr[2], arr[3] = ext[name]
                    n += 1
                    if fam == "/DeviceN" and len(arr) > 4:
                        del arr[4]
                    return
            if name and name in library:
                alt, fn = library[name]
                try:
                    if repr(arr[2]) != repr(alt) or repr(arr[3]) != repr(fn):
                        arr[2] = alt
                        arr[3] = fn
                        n += 1
                except Exception:
                    pass
            if fam == "/DeviceN" and len(arr) > 4:
                del arr[4]
                n += 1

        for obj in pdf.objects:
            fix(obj)
        seen = set()

        def walk(res, depth=0):
            if res is None or depth > 12:
                return
            try:
                if res.is_indirect:
                    if res.objgen in seen:
                        return
                    seen.add(res.objgen)
            except Exception:
                pass
            csd = res.get("/ColorSpace")
            if csd is not None:
                for k in list(csd.keys()):
                    fix(csd[k])
            for sh in res.get("/Shading", {}).values():
                fix(sh.get("/ColorSpace"))
            for x in res.get("/XObject", {}).values():
                st = str(x.get("/Subtype"))
                if st == "/Form":
                    walk(x.get("/Resources"), depth + 1)
                elif st == "/Image":
                    fix(x.get("/ColorSpace"))
            for pat in res.get("/Pattern", {}).values():
                walk(pat.get("/Resources"), depth + 1)
                if "/Shading" in pat:
                    fix(pat.Shading.get("/ColorSpace"))
        for page in pdf.pages:
            walk(page.obj.get("/Resources"))
        try:        # nicht normgerecht eingebettete Schriften (Type1 als CID-Schrift)
            from .fontfix import fix_fonts
            n += fix_fonts(pdf)
        except Exception:
            pass
        if paper:
            for page in pdf.pages:
                try:
                    x0, y0, x1, y1 = (float(v) for v in page.mediabox)
                    x0, x1 = min(x0, x1), max(x0, x1)
                    y0, y1 = min(y0, y1), max(y0, y1)
                    pad = 1.0           # etwas größer als die Seite (Rundung am Rand)
                    data = (f"q 1 g {x0 - pad:.3f} {y0 - pad:.3f} {x1 - x0 + 2 * pad:.3f} "
                            f"{y1 - y0 + 2 * pad:.3f} re f Q\n").encode("ascii")
                    page.contents_add(pikepdf.Stream(pdf, data), prepend=True)
                    n += 1
                except Exception:
                    continue
        if annot_mode in ("noforms", "none"):
            # Anzeige ohne Formularfelder bzw. ohne alle Anmerkungen (wie RIP-Einstellung)
            for page in pdf.pages:
                try:
                    annots = page.obj.get("/Annots")
                    if not annots:
                        continue
                    keep = [a for a in annots
                            if annot_mode == "noforms" and str(a.get("/Subtype", "")) != "/Widget"]
                    if len(keep) != len(annots):
                        page.obj["/Annots"] = pikepdf.Array(keep)
                        n += 1
                except Exception:
                    continue
        if n:
            pdf.save(dst)
    return n


def gray_soi(cache_dir, gray, intent, bpc):
    """SourceObjectICC-Zeilen für Graustufen: gray = (Bild, Vektor), Schlüssel aus
    iccgen.GRAY_PROFILES oder "" (Ghostscript-Standard). Eingebettete Profile bleiben (Override 0)."""
    if not gray:
        return []
    from .iccgen import gray_path
    g_img, g_vec = gray
    out = []
    rest = f"{int(intent)} {1 if bpc else 0} 0"
    if g_img:
        out.append(("Image_GRAY", gray_path(cache_dir, g_img), rest))
    if g_vec:
        p = gray_path(cache_dir, g_vec)
        out += [("Graphic_GRAY", p, rest), ("Text_GRAY", p, rest)]
    return [e for e in out if e[1]]


def _soi_args(tmp, entries, name="soi.txt"):
    """Ghostscript-SourceObjectICC-Datei schreiben. Profile werden in den Arbeitsordner kopiert
    und relativ angegeben (die Datei wird an Leerzeichen getrennt – Pfade wie
    „C:\\Users\\Vor Name“ gingen sonst nicht); Ghostscript läuft dafür im Arbeitsordner."""
    import hashlib
    lines, names = [], {}
    for key, prof, rest in entries:
        if prof not in names:
            with open(prof, "rb") as f:
                data = f.read()
            fn = "p_" + hashlib.sha1(data).hexdigest()[:12] + ".icc"
            dst = os.path.join(tmp, fn)
            if not os.path.isfile(dst):
                with open(dst, "wb") as f:
                    f.write(data)
            names[prof] = fn
        lines.append(f"{key} {names[prof]} {rest}")
    with open(os.path.join(tmp, name), "w", encoding="ascii") as f:
        f.write("\n".join(lines) + "\n")
    return [f"-sSourceObjectICC={name}"] + _permits(tmp, is_dir=True)


def _unquote_sep(name):
    """Ghostscript kodiert Sonderzeichen im Dateinamen der Auszüge (Weiß -> Wei%C3%9F)."""
    if "%" not in name:
        return name
    from urllib.parse import unquote_to_bytes
    raw = unquote_to_bytes(name)
    for enc in ("utf-8", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return name


class GhostscriptRenderer:
    def __init__(self, gs_exe, spot_mode="colorants", bpc=True, overprint_printer=False,
                 overprint_cmyk=True):
        self.gs = gs_exe
        self.overprint_printer = overprint_printer
        self.overprint_cmyk = overprint_cmyk
        self.bpc = bpc
        self.spot_mode = spot_mode        # "colorants" = wie RIP, "object" = wie Acrobat
        self.annot_mode = "all"           # "all", "noforms" (ohne Formularfelder), "none"
        self.spot_library = {}            # Spotfarben-Bibliothek: Name -> Lab
        self.spot_library_mode = "always"
        self._lock = threading.Lock()
        self._sanitized = {}
        self._cache_dir = new_work_dir("cache_")

    def cleanup(self):
        shutil.rmtree(self._cache_dir, ignore_errors=True)

    def keep_alive(self):
        """Arbeitsordner als benutzt markieren (Aufräumen anderer Fenster lässt ihn stehen) und
        neu anlegen, falls er trotzdem gelöscht wurde."""
        try:
            os.makedirs(self._cache_dir, exist_ok=True)
            os.utime(self._cache_dir, None)
        except OSError:
            pass

    def _input_path(self, pdf_path):
        """Pfad, unter dem Ghostscript die PDF öffnen kann.

        Liegt die Datei auf einem Netzlaufwerk und Ghostscript konnte sie dort schon einmal
        nicht öffnen, wird eine lokale Kopie verwendet (je Datei/Änderungsstand nur einmal).
        """
        key = ("local", os.path.abspath(pdf_path))
        with self._lock:
            local = self._sanitized.get(key)
        if local and os.path.isfile(local):
            return local
        return pdf_path

    def _input_path_nolock(self, pdf_path):
        local = self._sanitized.get(("local", os.path.abspath(pdf_path)))
        return local if local and os.path.isfile(local) else pdf_path

    def _make_local_copy(self, pdf_path):
        try:
            st = os.stat(pdf_path)
        except OSError:
            return None
        self.keep_alive()
        dst = os.path.join(self._cache_dir, f"local_{abs(hash((pdf_path, st.st_mtime, st.st_size)))}.pdf")
        if not os.path.isfile(dst):
            shutil.copyfile(pdf_path, dst)
        with self._lock:
            self._sanitized[("local", os.path.abspath(pdf_path))] = dst
        return dst

    def _display_source(self, pdf_path, composite=False, paper=False):
        """Aufbereitete Kopie für Ghostscript. composite=True: für die Farbdarstellung
        (Weiß/Lack unsichtbar); False: für Auszüge, Messwerte, Farbauftrag (wie gedruckt).
        paper=True (nur mit composite): zusätzlich weiße Papierfläche unter der Seite – für das
        16-Bit-Rendering im Druckermodus (Ghostscript-Fehler, siehe _strip_devicen_attributes)."""
        paper = bool(paper and composite)
        try:
            st = os.stat(pdf_path)
            lib = tuple(sorted((k, tuple(v)) for k, v in (self.spot_library or {}).items()))
            key = (os.path.abspath(pdf_path), st.st_mtime, st.st_size, self.annot_mode,
                   lib, self.spot_library_mode, bool(composite), paper)
        except OSError:
            return self._input_path(pdf_path)
        self.keep_alive()
        with self._lock:
            if key in self._sanitized:
                hit = self._sanitized[key]
                if hit is None or os.path.isfile(hit):
                    return hit or self._input_path_nolock(pdf_path)
                del self._sanitized[key]          # Kopie fehlt (Ordner aufgeräumt) -> neu
            self._seq = getattr(self, "_seq", 0) + 1     # nie wiederverwendeter Name
            dst = os.path.join(self._cache_dir,
                               f"d{self._seq}_{('w' if paper else 'c') if composite else 'p'}.pdf")
            try:
                n = _strip_devicen_attributes(self._input_path_nolock(pdf_path), dst,
                                              self.spot_mode, self.annot_mode,
                                              self.spot_library, self.spot_library_mode,
                                              hide_finish=composite, paper=paper)
            except Exception:
                n = 0
            self._sanitized[key] = dst if n else None
            return dst if n else self._input_path_nolock(pdf_path)

    def render(self, pdf_path, page, dpi, out_profile, cmyk_in_profile="",
               rgb_intent=1, password=None, cancel_event=None, bpc=None,
               printer_profile=None, paper_scale=None, cmyk_intent=None, intents=None,
               gray=None):
        """Rendert eine Seite (1-basiert). Gibt RenderResult zurück.
        rgb_intent: RGB (und alles ohne eigene Angabe); cmyk_intent: CMYK-Quellen (None = wie
        rgb_intent). Unterschiedlich: Ghostscript bekommt eine SourceObjectICC-Datei, im
        Druckermodus zusätzlich eine Maske der RGB-Objekte für den zweiten Schritt.
        paper_scale: Druckermodus „Proofing“ – XYZ-Faktoren für den Papierton (paper_scale_factors)."""
        if cmyk_intent is None:
            cmyk_intent = rgb_intent
        if intents is None:
            intents = {"rgb_img": int(rgb_intent), "rgb_vec": int(rgb_intent),
                       "cmyk_img": int(cmyk_intent), "cmyk_vec": int(cmyk_intent)}
        intents = {k: int(intents.get(k, 1)) for k in ("rgb_img", "rgb_vec", "cmyk_img", "cmyk_vec")}
        args = (pdf_path, page, dpi, out_profile, cmyk_in_profile, rgb_intent, password,
                cancel_event, bpc, printer_profile, int(cmyk_intent), intents, gray)
        res = self._render_retry(args)
        if res is not None:
            res.paper_scale = None
            if printer_profile and paper_scale is not None and res.rgb is not None:
                absc = [c for c, i in res.cls_intents.items() if int(i) == 3]
                if absc:
                    if res.cls_map is None:
                        mask = None if CLS_DEFAULT in absc else False
                    else:
                        mask = np.isin(res.cls_map, absc)
                    if mask is not False:
                        apply_paper_scale(res, paper_scale, mask)
                        res.paper_scale = paper_scale
        return res

    def _render_retry(self, args):
        pdf_path = args[0]
        try:
            return self._render(*args)
        except RenderError as e:
            # Ghostscript findet die Datei nicht (z. B. Netzwerkpfad mit Sonderzeichen):
            # lokale Kopie anlegen und noch einmal versuchen.
            if "undefinedfilename" in str(e) and self._input_path(pdf_path) == pdf_path:
                try:
                    self._make_local_copy(pdf_path)
                except OSError:
                    raise e
                with self._lock:   # bereinigte Kopie neu aus der lokalen Kopie erzeugen
                    for k in [k for k in self._sanitized if k and k[0] == os.path.abspath(pdf_path)]:
                        del self._sanitized[k]
                return self._render(*args)
            raise

    def _render(self, pdf_path, page, dpi, out_profile, cmyk_in_profile="",
                rgb_intent=1, password=None, cancel_event=None, bpc=None,
                printer_profile=None, cmyk_intent=None, intents=None, gray=None):
        """Getrennte Intents je Objektklasse (RGB-Bild, RGB-Vektor/Text, CMYK-Bild, Rest):
        - Maskendurchgang mit Markerprofilen (SourceObjectICC, Override) → Klasse je Pixel,
        - Ghostscript rendert je benötigtem Intent einmal (eingebettete ICC-Profile behalten
          ihre Gültigkeit – SourceObjectICC ohne Override übernimmt bei ihnen den Intent nicht),
        - Druckermodus: der Intent ins Druckerprofil (LittleCMS) gilt je Klasse; RGB → ProPhoto
          ist eine Matrix-Umrechnung, dort spielt der Intent keine Rolle."""
        if cmyk_intent is None:
            cmyk_intent = rgb_intent
        if intents is None:
            intents = {"rgb_img": int(rgb_intent), "rgb_vec": int(rgb_intent),
                       "cmyk_img": int(cmyk_intent), "cmyk_vec": int(cmyk_intent)}
        I = {c: int(intents[k]) for c, k in INTENT_KEYS.items()}
        printer = bool(printer_profile)
        if printer:
            gsi = {CLS_DEFAULT: lcms_intent(I[CLS_DEFAULT]), CLS_RGB_IMG: None, CLS_RGB_VEC: None,
                   CLS_CMYK_IMG: lcms_intent(I[CLS_CMYK_IMG])}
        else:
            gsi = {CLS_DEFAULT: I[CLS_DEFAULT], CLS_RGB_IMG: I[CLS_RGB_IMG],
                   CLS_RGB_VEC: I[CLS_RGB_VEC],
                   CLS_CMYK_IMG: I[CLS_CMYK_IMG] if cmyk_in_profile else None}
        base = gsi[CLS_DEFAULT]
        need = [c for c in (CLS_RGB_IMG, CLS_RGB_VEC, CLS_CMYK_IMG)
                if (gsi[c] is not None and gsi[c] != base) or (printer and I[c] != I[CLS_DEFAULT])]
        if not self.gs:
            raise RenderError("Ghostscript wurde nicht gefunden.")
        tmp = new_work_dir("r_")
        use_bpc = bool(self.bpc if bpc is None else bpc)
        try:
            soi_n = [0]

            def common(intent, extra_soi=()):
                """Ghostscript-Grundargumente; Graustufenprofile (Bild/Vektor) und weitere
                SourceObjectICC-Zeilen landen in einer gemeinsamen Datei."""
                entries = gray_soi(self._cache_dir, gray, intent, use_bpc) + list(extra_soi)
                a = [self.gs, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE",
                     f"-r{dpi:.3f}", f"-dFirstPage={page}", f"-dLastPage={page}",
                     f"-dRenderIntent={int(intent)}",
                     f"-dBlackPtComp={1 if use_bpc else 0}"]
                if out_profile:
                    a.append(f"-sOutputICCProfile={_gs_path(out_profile)}")
                    a.append(f"-sDefaultCMYKProfile={_gs_path(cmyk_in_profile or out_profile)}")
                    a += _permits(out_profile)
                    if cmyk_in_profile:
                        a += _permits(cmyk_in_profile)
                if password:
                    a.append(f"-sPDFPassword={password}")
                if gray and any(gray):
                    a.append("-dDeviceGrayToK=false")      # Grau über das Profil, nicht als K
                if entries:
                    soi_n[0] += 1
                    a += _soi_args(tmp, entries, name=f"soi_{soi_n[0]}.txt")
                return a

            from .iccgen import prophoto_path, marker_path
            pp = prophoto_path(self._cache_dir)

            def as_prophoto(a):
                # Ohne Tiefenkompensierung: Quellfarben bleiben farbmetrisch unverändert (wie im
                # RIP: Quelle -> Lab -> Druckerprofil).
                a = [x for x in a if not x.startswith(("-sOutputICCProfile=", "-dBlackPtComp="))]
                return a + ["-dBlackPtComp=0", f"-sOutputICCProfile={_gs_path(pp)}"] + _permits(pp)

            src = ["-f", _gs_path(self._display_source(pdf_path))]
            src2 = ["-f", _gs_path(self._display_source(pdf_path, composite=True))]
            op_p = "/simulate" if self.overprint_printer else "/disable"
            # 16-Bit-Druckermodus mit Überdrucksimulation: weiße Papierfläche unterlegen
            # (sonst Pixelrauschen in Bildern mit Transparenzmaske, Ghostscript-Fehler)
            src3 = (["-f", _gs_path(self._display_source(pdf_path, composite=True, paper=True))]
                    if printer and op_p == "/simulate" else src2)

            # 0) Maske der Objektklassen (nur wenn sich Intents unterscheiden)
            cls_map = None
            if need:
                soi = []
                if CLS_RGB_IMG in need:
                    soi.append(("Image_RGB", marker_path(self._cache_dir, "g"), "0 0 1"))
                if CLS_RGB_VEC in need:
                    mr = marker_path(self._cache_dir, "r")
                    soi += [("Graphic_RGB", mr, "0 0 1"), ("Text_RGB", mr, "0 0 1")]
                if CLS_CMYK_IMG in need:
                    soi.append(("Image_CMYK", marker_path(self._cache_dir, "cmyk"), "0 0 0 1"))
                out4 = os.path.join(tmp, "m.tif")
                margs = as_prophoto(common(base, soi))
                if not self._run(margs + ["-sDEVICE=tiff24nc", "-sCompression=none",
                                          f"-dOverprint={op_p if printer else '/disable'}",
                                          f"-sOutputFile={_gs_path(out4)}"] + src2,
                                 out4, cancel_event):
                    return None
                m = Image.open(out4)
                m.load()
                a = np.asarray(m.convert("RGB"))
                hi, lo = a > 235, a < 20
                cls_map = np.zeros(a.shape[:2], dtype=np.uint8)
                cls_map[hi[..., 1] & lo[..., 0] & lo[..., 2]] = CLS_RGB_IMG
                cls_map[hi[..., 0] & lo[..., 1] & lo[..., 2]] = CLS_RGB_VEC
                cls_map[hi[..., 2] & lo[..., 0] & lo[..., 1]] = CLS_CMYK_IMG
                present = set(np.unique(cls_map).tolist())
                need = [c for c in need if c in present]
                if not need:
                    cls_map = None
            extra = sorted({gsi[c] for c in need if gsi[c] is not None and gsi[c] != base})

            def fit(arr, shape, nearest=True):
                if arr.shape[:2] == shape:
                    return arr
                im = Image.fromarray(arr)
                return np.asarray(im.resize((shape[1], shape[0]),
                                            Image.NEAREST if nearest else Image.BILINEAR))

            def merge(base_arr, other, v):
                """Pixel der Klassen mit Ghostscript-Intent v aus dem zweiten Durchgang."""
                sel = np.isin(cmap_fit(base_arr.shape[:2]), [c for c in need if gsi[c] == v])
                if base_arr.ndim == 3:
                    sel = sel[..., None]
                return np.where(sel, fit(other, base_arr.shape[:2]), base_arr)

            def cmap_fit(shape):
                return fit(cls_map, shape)

            # 1) Auszüge (inkl. Spotfarben) für Messwerte, Farbauftrag, Auszugsansicht
            def tiffsep(intent, tag):
                out = os.path.join(tmp, f"p{tag}.tif")
                if not self._run(common(intent) + ["-sDEVICE=tiffsep", "-dMaxSpots=58",
                                                   f"-sOutputFile={_gs_path(out)}"] + src,
                                 out, cancel_event):
                    return None
                comp = Image.open(out)
                comp.load()
                if comp.mode != "CMYK":
                    comp = comp.convert("CMYK")
                seps = []
                for f in glob.glob(os.path.join(tmp, f"p{tag}(*).tif")):
                    b = os.path.basename(f)
                    name = _unquote_sep(b[b.index("(") + 1: b.rindex(")")])
                    im = Image.open(f)
                    im.load()
                    arr = 255 - np.asarray(im.convert("L"), dtype=np.uint8)
                    seps.append((name, np.ascontiguousarray(arr)))
                return comp, seps

            r = tiffsep(base, "")
            if r is None:
                return None
            comp, seps = r
            if not printer:
                for v in extra:            # CMYK-Modus: Prozessfarben je Klasse aus eigenem Durchgang
                    r2 = tiffsep(v, f"i{v}")
                    if r2 is None:
                        return None
                    comp = Image.fromarray(merge(np.asarray(comp), np.asarray(r2[0]), v), "CMYK")
                    other = dict(r2[1])
                    seps = [(n, merge(a, other[n], v) if n in PROCESS and n in other else a)
                            for n, a in seps]

            def order(item):
                n = item[0]
                return (PROCESS.index(n), "") if n in PROCESS else (9, n.lower())
            seps.sort(key=order)

            if printer:
                # Druckermodus: farbverbindliches Rendering in großen RGB-Farbraum,
                # die Umrechnung ins Druckerprofil macht anschließend LittleCMS (je Klasse).
                def prophoto(intent, tag):
                    out3 = os.path.join(tmp, f"r{tag}.tif")
                    # 16 Bit: die Messwerte (Tintenaufteilung) brauchen in den Tiefen mehr als 8 Bit
                    if not self._run(as_prophoto(common(intent)) + [
                            "-sDEVICE=tiff48nc", "-sCompression=none", f"-dOverprint={op_p}",
                            f"-sOutputFile={_gs_path(out3)}"] + src3, out3, cancel_event):
                        return None
                    return read_tiff16(out3), out3
                r3 = prophoto(base, "")
                if r3 is None:
                    return None
                rgb16, out3 = r3
                for v in extra:            # CMYK-Bilder mit eigenem Intent (Referenz -> ProPhoto)
                    r4 = prophoto(v, f"i{v}")
                    if r4 is None:
                        return None
                    if rgb16 is not None and r4[0] is not None:
                        rgb16 = merge(rgb16, r4[0], v)
                if rgb16 is not None:
                    rgb = Image.fromarray((rgb16 >> 8).astype(np.uint8), "RGB")
                else:
                    rgb = Image.open(out3)
                    rgb.load()
                    rgb = rgb.convert("RGB")
                if rgb.size != comp.size:
                    rgb = rgb.resize(comp.size)
                    rgb16 = None
                res = RenderResult(page, dpi, comp, seps, out_profile, rgb, printer_profile,
                                   rgb16)
                res.cls_map = None if cls_map is None else cmap_fit(comp.size[::-1])
                res.cls_intents = dict(I)
                res.intent = lcms_intent(I[CLS_DEFAULT])
                res.rgb_intent = lcms_intent(I[CLS_RGB_IMG])
                return res

            # Ohne Überdrucksimulation (Schalter) immer eigenes Komposit für die Anzeige;
            # Auszüge und Messwerte bleiben wie im Druck (tiffsep).
            if not self.overprint_cmyk or any(n not in PROCESS for n, _ in seps):
                op = "/simulate" if self.overprint_cmyk else "/disable"

                def composite(intent, tag):
                    out2 = os.path.join(tmp, f"c{tag}.tif")
                    if not self._run(common(intent) + ["-sDEVICE=tiff32nc", f"-dOverprint={op}",
                                                       f"-sOutputFile={_gs_path(out2)}"] + src2,
                                     out2, cancel_event):
                        return None
                    c2 = Image.open(out2)
                    c2.load()
                    return c2 if c2.mode == "CMYK" else c2.convert("CMYK")
                comp2 = composite(base, "")
                if comp2 is None:
                    return None
                for v in extra:
                    c3 = composite(v, f"i{v}")
                    if c3 is None:
                        return None
                    comp2 = Image.fromarray(merge(np.asarray(comp2), np.asarray(c3), v), "CMYK")
                if comp2.size == comp.size:
                    comp = comp2
            res = RenderResult(page, dpi, comp, seps, out_profile)
            res.cls_map = None if cls_map is None else cmap_fit(comp.size[::-1])
            res.cls_intents = {c: (gsi[c] if gsi[c] is not None else base) for c in gsi}
            res.intent = base
            res.rgb_intent = gsi[CLS_RGB_IMG]
            return res
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def render_wide(self, pdf_path, page, dpi, cmyk_profile, rgb_intent=1, cancel_event=None,
                    gray=None):
        """Seite in großen RGB-Farbraum (ProPhoto) rendern – Quellfarben vor der
        Umrechnung ins Ausgabeprofil, z. B. für die Farbraum-Warnung."""
        from .iccgen import prophoto_path
        tmp = new_work_dir("w_")
        try:
            pp = prophoto_path(self._cache_dir)
            args = [self.gs, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE",
                    f"-r{dpi:.3f}", f"-dFirstPage={page}", f"-dLastPage={page}",
                    f"-dRenderIntent={int(rgb_intent)}",
                    "-dBlackPtComp=0",          # Quellfarben unverändert (ohne Tiefenkompensierung)
                    f"-sOutputICCProfile={_gs_path(pp)}"] + _permits(pp)
            if cmyk_profile:
                args += [f"-sDefaultCMYKProfile={_gs_path(cmyk_profile)}"] + _permits(cmyk_profile)
            ge = gray_soi(self._cache_dir, gray, int(rgb_intent), False)
            if ge:
                args += ["-dDeviceGrayToK=false"] + _soi_args(tmp, ge, name="soi_w.txt")
            out = os.path.join(tmp, "w.tif")
            op = "/simulate" if self.overprint_printer else "/disable"
            args += ["-sDEVICE=tiff24nc", f"-dOverprint={op}", f"-sOutputFile={_gs_path(out)}",
                     "-f", _gs_path(self._display_source(pdf_path, composite=True))]
            if not self._run(args, out, cancel_event):
                return None
            im = Image.open(out)
            im.load()
            return im.convert("RGB")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _run(self, args, out, cancel_event):
        try:
            return self._run_once(args, out, cancel_event)
        except RenderError as e:
            # Notlösung: Wenn Ghostscript die Profildatei wegen -dSAFER nicht lesen darf
            # (Pfadvergleich unter Windows), einmal ohne diese Sperre wiederholen.
            if "invalidfileaccess" in str(e) and "-dSAFER" in args:
                args2 = ["-dNOSAFER" if a == "-dSAFER" else a for a in args
                         if not a.startswith("--permit-file-read=")]
                return self._run_once(args2, out, cancel_event)
            raise

    def _run_once(self, args, out, cancel_event):
        # mit SourceObjectICC: im Arbeitsordner laufen (relative Profilnamen)
        cwd = os.path.dirname(out) if any(a.startswith("-sSourceObjectICC=") for a in args) \
            else None
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                                **no_window())
        while True:
            try:
                stdout, stderr = proc.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                if cancel_event is not None and cancel_event.is_set():
                    proc.kill()
                    proc.communicate()
                    return False
        if not os.path.isfile(out):
            msg = ((stdout or b"") + b"\n" + (stderr or b"")).decode("utf-8", "replace").strip()
            lines = [l for l in msg.splitlines() if l.strip()]
            detail = "\n".join(lines[:12])
            if len(lines) > 12:
                detail += "\n…\n" + lines[-1]
            raise RenderError("Ghostscript konnte die Seite nicht rendern.\n\n" + detail[-2500:])
        return True


_D50 = (0.9642, 1.0, 0.8249)


def _lab_to_xyz(lab):
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    fy = (L + 16) / 116
    fx = fy + a / 500
    fz = fy - b / 200
    e = 6 / 29

    def finv(t):
        return np.where(t > e, t ** 3, 3 * e * e * (t - 4 / 29))
    return np.stack([finv(fx) * _D50[0], finv(fy) * _D50[1], finv(fz) * _D50[2]], axis=-1)


def _xyz_to_lab(xyz):
    e = (6 / 29) ** 3

    def f(t):
        return np.where(t > e, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    fx, fy, fz = (f(xyz[..., i] / _D50[i]) for i in range(3))
    return np.stack([116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)], axis=-1)


class Proofer:
    """Wandelt CMYK (Ausgabefarbraum) in Monitor-RGB."""

    def __init__(self):
        self._cache = {}
        self._srgb = ImageCms.createProfile("sRGB")

    def _monitor(self, monitor):
        if monitor is None or monitor == "":
            return self._srgb
        return monitor

    def transform(self, out_profile, monitor, simulate_paper):
        key = (out_profile, str(monitor), simulate_paper)
        t = self._cache.get(key)
        if t is None:
            if simulate_paper:
                intent = ImageCms.Intent.ABSOLUTE_COLORIMETRIC
                flags = 0
            else:
                intent = ImageCms.Intent.RELATIVE_COLORIMETRIC
                flags = ImageCms.Flags.BLACKPOINTCOMPENSATION
            t = ImageCms.buildTransform(out_profile, self._monitor(monitor), "CMYK", "RGB",
                                        renderingIntent=intent, flags=flags)
            self._cache[key] = t
        return t

    def proof(self, composite, out_profile, monitor, simulate_paper):
        t = self.transform(out_profile, monitor, simulate_paper)
        return ImageCms.applyTransform(composite, t)

    def printer_transform(self, rgb_profile, printer_profile, monitor, simulate_paper, intent):
        """ProPhoto-RGB -> (Drucker) -> Monitor bzw. -> Lab (ohne Papiersimulation)."""
        key = ("printer", rgb_profile, printer_profile, str(monitor), simulate_paper, intent)
        t = self._cache.get(key)
        if t is None:
            if simulate_paper:
                t = ImageCms.buildProofTransform(
                    rgb_profile, self._monitor(monitor), printer_profile, "RGB", "RGB",
                    renderingIntent=int(intent),
                    proofRenderingIntent=ImageCms.Intent.ABSOLUTE_COLORIMETRIC,
                    flags=ImageCms.Flags.SOFTPROOFING)
            else:
                lab = ImageCms.createProfile("LAB")
                to_lab = ImageCms.buildProofTransform(
                    rgb_profile, lab, printer_profile, "RGB", "LAB",
                    renderingIntent=int(intent),
                    proofRenderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                    flags=ImageCms.Flags.SOFTPROOFING)
                # Schwarzpunkt des Drucks (rel. farbmetrisch) für die Tiefenkompensierung
                bp = ImageCms.applyTransform(Image.new("RGB", (1, 1), (0, 0, 0)), to_lab)
                L, a, b = bp.getpixel((0, 0))
                black = _lab_to_xyz(np.array([[[L / 2.55, a - 128, b - 128]]], dtype=np.float32))[0, 0]
                to_mon = ImageCms.buildTransform(lab, self._monitor(monitor), "LAB", "RGB",
                                                 renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
                t = (to_lab, black, to_mon)
            self._cache[key] = t
        return t

    def proof_result(self, res, monitor, simulate_paper, intent=1, cache_dir=None):
        """Bildschirmdarstellung für ein RenderResult (CMYK- oder Druckermodus)."""
        if res.rgb is not None and res.printer_profile:
            cm = getattr(res, "cls_map", None)
            ci = getattr(res, "cls_intents", None) or {}
            base = lcms_intent(ci.get(CLS_DEFAULT, intent))
            if cm is None:
                return self._printer_proof(res, monitor, simulate_paper, base, cache_dir)
            # getrennte Intents: je Objektklasse die Tabelle ihres Intents ins Druckerprofil
            out = np.asarray(self._printer_proof(res, monitor, simulate_paper, base, cache_dir))
            groups = {}
            for c in np.unique(cm).tolist():
                e = lcms_intent(ci.get(c, base))
                if e != base:
                    groups.setdefault(e, []).append(c)
            for e, cls in groups.items():
                b = np.asarray(self._printer_proof(res, monitor, simulate_paper, e, cache_dir))
                out = np.where(np.isin(cm, cls)[..., None], b, out)
            return Image.fromarray(out.astype(np.uint8), "RGB")
        if res.profile:
            return self.proof(res.composite, res.profile, monitor, simulate_paper)
        return res.composite.convert("RGB")

    def _printer_proof(self, res, monitor, simulate_paper, intent, cache_dir):
        if True:
            from .iccgen import prophoto_path
            pp = prophoto_path(cache_dir or work_dir("cache"))
            t = self.printer_transform(pp, res.printer_profile, monitor, simulate_paper, intent)
            if not isinstance(t, tuple):
                return ImageCms.applyTransform(res.rgb, t).convert("RGB")
            to_lab, black, to_mon = t
            raw = np.asarray(ImageCms.applyTransform(res.rgb, to_lab))
            # Pillow speichert a*/b* im Rohpuffer als vorzeichenbehaftete Bytes
            ab = raw[..., 1:].view(np.int8).astype(np.float32)
            lab = np.stack([raw[..., 0].astype(np.float32) / 2.55, ab[..., 0], ab[..., 1]], axis=-1)
            xyz = _lab_to_xyz(lab)
            wp = np.array(_D50, dtype=np.float32)
            xyz = (xyz - black) * (wp / (wp - black))     # Tiefenkompensierung (BPC)
            lab = _xyz_to_lab(np.clip(xyz, 0, None))
            enc = np.empty(lab.shape, dtype=np.uint8)
            enc[..., 0] = np.rint(np.clip(lab[..., 0] * 2.55, 0, 255))
            enc[..., 1:] = np.rint(np.clip(lab[..., 1:], -128, 127)).astype(np.int8).view(np.uint8)
            lab_img = Image.frombytes("LAB", res.rgb.size, enc.tobytes())
            return ImageCms.applyTransform(lab_img, to_mon).convert("RGB")


def _wtpt(path):
    from .icclut import read_wtpt
    import struct
    with open(path, "rb") as f:
        d = f.read()
    n = struct.unpack(">I", d[128:132])[0]
    tags = {}
    for i in range(n):
        sig, off, sz = struct.unpack(">4sII", d[132 + 12 * i:144 + 12 * i])
        tags[sig] = (off, sz)
    return read_wtpt(d, tags)


def paper_scale_factors(ref_profile, printer_profile):
    """Druckermodus „Proofing“ (absolut wie PrintFactory): Papierton des Referenzprofils auf dem
    Medium. Absolut gilt XYZ_Drucker_rel = XYZ_Quelle_rel · Weiß_Referenz / Medienweiß; wo das
    Referenzpapier heller ist als das Medium (Faktor > 1), wird auf das Medienweiß begrenzt.
    Gibt (Faktoren oder None, Papier-Lab Referenz, Medienweiß-Lab) zurück; Faktoren None =
    nirgends dunkler/bunter -> rechnet wie Produktion. None, wenn ein Weißpunkt fehlt."""
    if not ref_profile or not printer_profile:
        return None
    ws, wm = _wtpt(ref_profile), _wtpt(printer_profile)
    if ws is None or wm is None or min(wm) <= 0:
        return None
    k = np.minimum(np.asarray(ws, dtype=np.float64) / np.asarray(wm, dtype=np.float64), 1.0)
    lab = lambda xyz: tuple(float(v) for v in _xyz_to_lab(np.asarray(xyz, dtype=np.float32)))
    scale = tuple(float(v) for v in k) if float(k.min()) < 0.998 else None
    return scale, lab(ws), lab(wm)


def apply_paper_scale(res, k, mask=None):
    """ProPhoto-Rendering (relativ) um den Papierton ergänzen: XYZ je Kanal mit k skalieren.
    mask (bool H×W): nur diese Pixel (Klassen mit absolutem Intent)."""
    k = np.asarray(k, dtype=np.float64)
    m = _PP_M
    minv = np.linalg.inv(_PP_M)
    # in XYZ skalieren, zurück in ProPhoto (lineare Matrix)
    conv = minv @ np.diag(k) @ m
    if res.rgb16 is not None:
        v = (res.rgb16.astype(np.float64) / 65535.0) ** _PP_GAMMA
        v = np.clip(v @ conv.T, 0, 1) ** (1 / _PP_GAMMA)
        new = np.rint(v * 65535).astype(np.uint16)
        res.rgb16 = new if mask is None else np.where(mask[..., None], new, res.rgb16)
        res.rgb = Image.fromarray((res.rgb16 >> 8).astype(np.uint8), "RGB")
    else:
        old = np.asarray(res.rgb)
        v = (old.astype(np.float64) / 255.0) ** _PP_GAMMA
        v = np.clip(v @ conv.T, 0, 1) ** (1 / _PP_GAMMA)
        new = np.rint(v * 255).astype(np.uint8)
        if mask is not None:
            new = np.where(mask[..., None], new, old)
        res.rgb = Image.fromarray(new, "RGB")


def read_tiff16(path):
    """Unkomprimiertes 48-Bit-RGB-TIFF (Ghostscript tiff48nc) als uint16-Array (H, W, 3).
    None, wenn das Format nicht passt (dann 8-Bit-Weg)."""
    import struct
    try:
        with open(path, "rb") as f:
            d = f.read()
        bo = {b"II": "<", b"MM": ">"}[d[:2]]
        off = struct.unpack(bo + "I", d[4:8])[0]
        n = struct.unpack(bo + "H", d[off:off + 2])[0]
        tags = {}
        for k in range(n):
            e = off + 2 + 12 * k
            tag, typ, cnt = struct.unpack(bo + "HHI", d[e:e + 8])
            size = {3: 2, 4: 4}.get(typ)
            if size is None:
                continue
            fmt = bo + ("H" if typ == 3 else "I") * cnt
            raw = d[e + 8:e + 12] if size * cnt <= 4 else \
                d[struct.unpack(bo + "I", d[e + 8:e + 12])[0]:][:size * cnt]
            tags[tag] = struct.unpack(fmt, raw[:size * cnt])
        w, h = tags[256][0], tags[257][0]
        if tags.get(259, (1,))[0] != 1 or tags.get(258, (16,))[0] != 16 or \
                tags.get(277, (3,))[0] != 3:
            return None
        buf = b"".join(d[o:o + c] for o, c in zip(tags[273], tags[279]))
        arr = np.frombuffer(buf, dtype=np.dtype(bo + "u2"), count=w * h * 3)
        return arr.reshape(h, w, 3).astype(np.uint16)
    except Exception:
        return None


_PP_M = np.array([[0.7976749, 0.1351917, 0.0313534],
                  [0.2880402, 0.7118741, 0.0000857],
                  [0.0000000, 0.0000000, 0.8252100]], dtype=np.float64)
_PP_GAMMA = round(1.8 * 256) / 256.0      # wie im erzeugten ProPhoto-Profil (u8Fixed8)


def prophoto16_to_lab(rgb16):
    """ProPhoto-RGB (uint16, ProofView-Profil, Gamma 1,8) -> Lab D50 (float, ... × 3)."""
    v = (np.asarray(rgb16, dtype=np.float64) / 65535.0) ** _PP_GAMMA
    xyz = v @ _PP_M.T
    wp = np.array([0.9642, 1.0, 0.8249])
    t = xyz / wp
    f = np.where(t > (6 / 29) ** 3, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def tac_overlay(proof_rgb, tac, limit):
    """Bild abgeblasst in Graustufen, Flächen über dem Limit rot, knapp darunter gelb."""
    base = np.asarray(proof_rgb.convert("L"), dtype=np.float32)
    base = 150 + base * (105 / 255)
    rgb = np.stack([base, base, base], axis=-1)
    near = (tac > limit - 20) & (tac <= limit)
    over = tac > limit
    rgb[near] = [250, 200, 40]
    rgb[over] = [230, 30, 50]
    return Image.fromarray(rgb.astype(np.uint8), "RGB")


SEP_TINT = {
    "Cyan": (0, 160, 230), "Magenta": (230, 0, 130), "Yellow": (255, 230, 0),
    "Black": (0, 0, 0),
}


def separation_image(arr, name, colored=True):
    """Einzelauszug darstellen: Deckung als Farbton (bzw. Graustufen) auf Weiß."""
    cov = arr.astype(np.float32) / 255.0
    if colored and name in SEP_TINT:
        tint = np.array(SEP_TINT[name], dtype=np.float32)
    else:
        tint = np.array((0, 0, 0), dtype=np.float32)
    rgb = 255 - cov[..., None] * (255 - tint)
    return Image.fromarray(rgb.astype(np.uint8), "RGB")


def _to_lin(rgb):
    c = np.asarray(rgb, dtype=np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _to_srgb(lin):
    lin = np.clip(lin, 0.0, 1.0)
    c = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    return np.clip(c * 255.0 + 0.5, 0, 255).astype(np.uint8)


def spot_separation_image(arr, solid_rgb, paper_rgb):
    """Spotfarben-Auszug wie gedruckt: Deckung als Mischung der Remissionen von Papier
    und Vollton (Murray-Davies, linear). solid_rgb = Vollton auf weißem Papier (Anzeige-RGB),
    paper_rgb = Papierton der Anzeige (bei Papiersimulation)."""
    t = (arr.astype(np.float32) / 255.0)[..., None]
    paper = _to_lin(paper_rgb)
    solid = _to_lin(solid_rgb) * paper          # Vollton auf diesem Papier
    lin = paper * (1.0 - t) + solid * t
    return Image.fromarray(_to_srgb(lin), "RGB")


# Weiß und Lack: Farben laut Muster des Nutzers (White_Gloss.pdf, 07.11.2026) –
# White türkis, Varnish rosa; im PrintFactory Editor White Lab 100/−9/9, Varnish 96/9/9
FINISH_RGB = {"white": (122, 222, 214), "varnish": (244, 171, 183)}
SPOT_FULL = 64          # ab dieser Deckung (≈ 25 %) deckt die Spotfarbe das graue Motiv voll ab


def gray_base(proof_rgb, shape=None):
    """Motiv abgeblasst in Grau (wie die Farbraum-Warnung), float32 0–255, (h, w)."""
    base = np.asarray(proof_rgb.convert("L"), dtype=np.float32)
    base = 150 + base * (105 / 255)
    if shape is not None and base.shape != tuple(shape):
        base = np.asarray(Image.fromarray(base.astype(np.uint8), "L").resize(
            (shape[1], shape[0]), Image.BILINEAR), dtype=np.float32)
    return base


def finish_layer(arr, kind):
    """Weiß/Lack als Farbschicht auf Weiß: 100 % voller Farbton, Tonwerte abgestuft."""
    t = (arr.astype(np.float32) / 255.0)[..., None]
    col = np.array(FINISH_RGB.get(kind, FINISH_RGB["varnish"]), dtype=np.float32)
    return 255.0 * (1 - t) + col * t


def spot_alpha(arr):
    """Deckkraft einer Spotfarbe über dem grauen Motiv (weich bis SPOT_FULL, dann voll)."""
    return np.clip(arr.astype(np.float32) / SPOT_FULL, 0.0, 1.0)


def compose_on_gray(proof_rgb, layers):
    """Spotfarben-Schichten [(rgb float (h,w,3) wie gedruckt auf Weiß, alpha (h,w))] auf dem
    grauen Motiv: übereinander wie Druckfarben multipliziert (linear), Deckkraft = Maximum."""
    if not layers:
        return proof_rgb
    shape = layers[0][1].shape
    base = gray_base(proof_rgb, shape)[..., None]
    lin = np.ones(shape + (3,), dtype=np.float32)
    a = np.zeros(shape, dtype=np.float32)
    for rgb, al in layers:
        lin *= _to_lin(np.clip(rgb, 0, 255))
        a = np.maximum(a, al)
    top = _to_srgb(lin).astype(np.float32)
    out = base * (1 - a[..., None]) + top * a[..., None]
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGB")


# ---------------------------------------------------------------------------
# Farbraum-Warnung
# ---------------------------------------------------------------------------

def _lab_array(img):
    """Pillow-LAB-Bild -> float-Array (L, a, b)."""
    raw = np.asarray(img)
    ab = raw[..., 1:].view(np.int8).astype(np.float32)
    return np.stack([raw[..., 0].astype(np.float32) / 2.55, ab[..., 0], ab[..., 1]], axis=-1)


def delta_e00(lab1, lab2):
    """CIEDE2000 elementweise für Arrays (..., 3)."""
    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]
    C1 = np.hypot(a1, b1)
    C2 = np.hypot(a2, b2)
    Cm = (C1 + C2) / 2
    G = 0.5 * (1 - np.sqrt(Cm ** 7 / (Cm ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dLp = L2 - L1
    dCp = C2p - C1p
    dh = h2p - h1p
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(C1p * C2p == 0, 0, dh)
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh) / 2)
    Lpm = (L1 + L2) / 2
    Cpm = (C1p + C2p) / 2
    hsum = h1p + h2p
    hpm = np.where(C1p * C2p == 0, hsum,
                   np.where(np.abs(h1p - h2p) <= 180, hsum / 2,
                            np.where(hsum < 360, (hsum + 360) / 2, (hsum - 360) / 2)))
    T = (1 - 0.17 * np.cos(np.radians(hpm - 30)) + 0.24 * np.cos(np.radians(2 * hpm))
         + 0.32 * np.cos(np.radians(3 * hpm + 6)) - 0.20 * np.cos(np.radians(4 * hpm - 63)))
    dtheta = 30 * np.exp(-((hpm - 275) / 25) ** 2)
    Rc = 2 * np.sqrt(Cpm ** 7 / (Cpm ** 7 + 25.0 ** 7))
    Sl = 1 + 0.015 * (Lpm - 50) ** 2 / np.sqrt(20 + (Lpm - 50) ** 2)
    Sc = 1 + 0.045 * Cpm
    Sh = 1 + 0.015 * Cpm * T
    Rt = -np.sin(np.radians(2 * dtheta)) * Rc
    return np.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2
                   + Rt * (dCp / Sc) * (dHp / Sh))


_GAMUT_T = {}


def gamut_delta(wide_rgb, wide_profile, out_profile, intent=1):
    """ΔE00 je Pixel zwischen Quellfarbe und der mit dem Ausgabeprofil erreichbaren Farbe."""
    key = (wide_profile, out_profile, intent)
    t = _GAMUT_T.get(key)
    if t is None:
        src = ImageCms.getOpenProfile(wide_profile)
        lab = ImageCms.createProfile("LAB", 5000)
        out = ImageCms.getOpenProfile(out_profile)
        to_lab = ImageCms.buildTransform(src, lab, "RGB", "LAB", 1)
        # Quellfarbe -> Ausgabeprofil -> Lab: erreichbare Farbe (relativ farbmetrisch)
        via = ImageCms.buildProofTransform(src, lab, out, "RGB", "LAB",
                                           renderingIntent=1, proofRenderingIntent=1)
        t = _GAMUT_T[key] = (to_lab, via)
    to_lab, via = t
    a = _lab_array(ImageCms.applyTransform(wide_rgb, to_lab))
    b = _lab_array(ImageCms.applyTransform(wide_rgb, via))
    # Tiefen, die nur dunkler als das Druckerschwarz sind, nicht als „außerhalb“ werten –
    # das gleicht der RIP mit der Tiefenkompensierung aus. Farbton/Buntheit zählen weiter.
    black_l = _lab_array(ImageCms.applyTransform(Image.new("RGB", (1, 1)), via))[0, 0, 0]
    a[..., 0] = np.maximum(a[..., 0], black_l)
    return delta_e00(a, b)


def gamut_overlay(proof_rgb, de, limit=3.0):
    """Bild abgeblasst, Stellen außerhalb des Farbraums gelb (ΔE limit–2×limit) bzw. rot."""
    base = np.asarray(proof_rgb.convert("L"), dtype=np.float32)
    base = 150 + base * (105 / 255)
    rgb = np.stack([base, base, base], axis=-1)
    if de.shape != base.shape:
        de = np.asarray(Image.fromarray(de.astype(np.float32), "F").resize(
            (base.shape[1], base.shape[0]), Image.NEAREST))
    near = (de > limit) & (de <= 2 * limit)
    over = de > 2 * limit
    rgb[near] = [250, 200, 40]
    rgb[over] = [230, 30, 50]
    return Image.fromarray(rgb.astype(np.uint8), "RGB")
