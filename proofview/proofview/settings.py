"""Einstellungen (persistiert über QSettings, hier ohne Qt-Abhängigkeit nutzbar)."""
from dataclasses import dataclass, field, asdict
import json
import os
import sys


def app_dir():
    """Ordner der .exe bzw. des Projekts (für mitgelieferte Profile/Ghostscript)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def long_path(p):
    """Absoluter Pfad in Langform (Windows: keine 8.3-Kurznamen wie JBURKH~1)."""
    p = os.path.abspath(p)
    if sys.platform == "win32":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(32768)
            n = ctypes.windll.kernel32.GetLongPathNameW(p, buf, len(buf))
            if 0 < n < len(buf):
                p = buf.value
        except Exception:
            pass
    else:
        # realpath nur außerhalb von Windows: dort würde ein verbundenes
        # Netzlaufwerk (Z:) in einen UNC-Pfad (\\\\server\\freigabe) umgewandelt
        try:
            p = os.path.realpath(p)
        except OSError:
            pass
    return p


def work_dir(name):
    """Eigener Arbeitsordner (nicht der Windows-Temp-Ordner)."""
    base = (os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
            or os.path.expanduser("~/.cache"))
    d = os.path.join(base, "ProofView", name)
    os.makedirs(d, exist_ok=True)
    return long_path(d)


def new_work_dir(prefix):
    import tempfile
    return long_path(tempfile.mkdtemp(prefix=prefix, dir=work_dir("tmp")))


def config_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    d = os.path.join(base, "ProofView")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "settings.json")


@dataclass
class Settings:
    # Grenzwerte Preflight
    img_ppi_warn: float = 150.0
    img_ppi_error: float = 72.0
    tac_limit: float = 300.0          # Prozent
    hairline_mm: float = 0.1
    bleed_min_mm: float = 3.0
    blackop_k: float = 95.0           # Schwarz überdruckend: ab K (%)
    blackop_min_cm2: float = 4.0      # … Fläche ab (cm²)
    blackop_min_mm: float = 5.0       # … Breite und Höhe ab (mm)
    # Farbe
    last_profile: str = ""
    cmyk_input_profile: str = ""      # "" = wie Ausgabeprofil (CMYK-Werte bleiben erhalten)
    rgb_intent: int = 1               # 0 perzeptiv, 1 rel. farbmetrisch, 2 Sättigung, 3 absolut
    cmyk_intent: int = 1              # CMYK-Quellen -> Druckerprofil (Produktion) bzw. eigenes DeviceCMYK
    image_ppi: float = 120.0          # Bilder (JPG/PNG/TIFF): Ausgabegröße aus dieser Auflösung
    printer_intent: str = "relative"  # bis 2.1.4 (Produktion/Proofing) – ab 2.1.5 die vier Intents unten
    # Rendering Intents je Objektklasse (wie PrintFactory → Preferences → Color), ab 2.1.5:
    # 0 perzeptiv, 1 relativ farbmetrisch, 2 Sättigung, 3 absolut farbmetrisch (Proofing).
    # Grau, Lab und Spotfarben folgen „CMYK Vektor“.
    intent_rgb_img: int = 0
    intent_rgb_vec: int = 1
    intent_cmyk_img: int = 1
    intent_cmyk_vec: int = 1
    # Graustufenprofil für DeviceGray (wie Photoshop → Farbeinstellungen → Grau), ab 2.1.6:
    # "" = Ghostscript-Standard (im CMYK-Modus Grau als K), sonst Schlüssel aus iccgen.GRAY_PROFILES
    gray_img: str = ""
    gray_vec: str = ""
    # Medium im Softproof (ab 2.1.6): "white" | "color" | "transparent"
    medium: str = "white"
    medium_color: str = "#e8dcc0"
    simulate_paper: bool = True
    black_point_comp: bool = True     # Tiefenkompensierung (wie Acrobat-Standard)
    spot_mode: str = "colorants"      # "colorants" = wie RIP, "object" = wie Acrobat-Normalansicht
    overprint_printer: bool = False   # Überdrucken im Druckermodus simulieren
    overprint_cmyk: bool = True       # Überdrucken im CMYK-Modus simulieren (wie im Druck)
    spotlib_dir: str = ""             # "" = C:\Users\Public\PrintFactory\Libraries
    spotlib_order: list = field(default_factory=list)   # Reihenfolge (Pfade)
    spotlib_off: list = field(default_factory=list)     # ausgeschaltete Bibliotheken (Pfade)
    link_mode: bool = False           # gekoppelte Fenster: auch den Ansichtsmodus übernehmen
    spotlib_similar: bool = True      # abgekürzte PANTONE-Namen („PANT 2955 C“) zuordnen
    spotlib_mode: str = "always"      # "always" = wie RIP, "nolab" = nur ohne Lab in der PDF
    settings_rev: int = 5
    monitor_profile: str = ""         # "" = Windows-Monitorprofil automatisch
    profile_folders: list = field(default_factory=list)
    ghostscript: str = ""             # "" = automatisch suchen
    max_megapixel: float = 40.0
    show_boxes: bool = True
    panel_visible: bool = True
    theme: str = "auto"                # "auto" = wie Windows, "light", "dark"
    recent_files: list = field(default_factory=list)   # zuletzt geöffnete PDFs, neueste zuerst
    pf_layout_exe: str = ""            # "" = Standardpfad von PrintFactory Layout.exe
    pf_editor_exe: str = ""            # "" = Standardpfad von PrintFactory Editor.exe

    @classmethod
    def load(cls):
        s = cls()
        try:
            with open(config_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if hasattr(s, k):
                    setattr(s, k, v)
            if int(data.get("settings_rev", 0)) < 2:
                # bis 1.1.2 war „wie Acrobat“ Standard – jetzt „wie im RIP“
                s.spot_mode = "colorants"
                s.settings_rev = 2
            if int(data.get("settings_rev", 0)) < 3:
                # bis 2.0.21 eine gemeinsame Einstellung: „Absolut“ stand für PrintFactory-Proofing
                s.printer_intent = "absolute" if int(s.rgb_intent) == 3 else "relative"
                if int(s.rgb_intent) == 3:
                    s.rgb_intent = 1
                s.settings_rev = 3
            if int(data.get("settings_rev", 0)) < 4:
                # bis 2.0.22 galt im Druckermodus ein Intent für alle Farben
                ri = int(s.rgb_intent)
                s.cmyk_intent = 1 if ri == 3 else ri
                s.settings_rev = 4
            if int(data.get("settings_rev", 0)) < 5:
                # bis 2.1.4: RGB/CMYK-Intent + Druckerprofil Produktion/Proofing (Proofing = alles
                # absolut). Jetzt vier Intents; Proofing -> CMYK absolut, RGB behält seinen Intent.
                ri = int(s.rgb_intent)
                ci = 3 if s.printer_intent == "absolute" else int(s.cmyk_intent)
                s.intent_rgb_img = s.intent_rgb_vec = ri
                s.intent_cmyk_img = s.intent_cmyk_vec = ci
                s.settings_rev = 5
        except (OSError, ValueError):
            pass
        return s

    def save(self):
        try:
            with open(config_path(), "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        except OSError:
            pass
