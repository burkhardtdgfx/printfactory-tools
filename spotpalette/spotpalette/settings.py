"""Einstellungen (JSON unter %APPDATA%\\SpotPalette)."""
from dataclasses import dataclass, field, asdict
import json
import os


def _appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~/.config")


def config_dir():
    d = os.path.join(_appdata(), "SpotPalette")
    os.makedirs(d, exist_ok=True)
    return d


def config_path():
    return os.path.join(config_dir(), "settings.json")


@dataclass
class Settings:
    theme: str = "auto"                 # "auto" | "light" | "dark"
    spot: bool = True                   # Volltonfarben (sonst Prozessfarben)
    out_format: str = "xml"             # "xml" | "cxf" | "both"
    cmyk_profile: str = ""              # CMYK-Profil für den CxF-Export
    out_mode: str = "source"            # bis 1.3.0 (gemeinsamer Ordner), wird übernommen
    out_dir: str = ""
    out_dir_xml: str = ""               # leer = neben der Quelldatei
    out_dir_cxf: str = ""
    rename_rules: dict = field(default_factory=dict)   # Dateiname (klein) -> Regeln
    match_lab: list = field(default_factory=lambda: [50.0, 0.0, 0.0])   # Farbe suchen
    match_n: int = 10
    match_formula: str = "de00"         # "de00" | "de76"
    match_libs: bool = True
    match_pals: bool = False
    match_off: bool = False             # auch in ProofView ausgeschaltete Bibliotheken
    match_dir: str = ""                 # "" = Ordner aus ProofView bzw. PrintFactory-Standard
    match_cats: list = field(default_factory=lambda: ["foil", "print", "other"])   # Suche in …
    lib_cat: dict = field(default_factory=dict)    # Bibliothek (normcase-Pfad) -> foil|print|other
    pick_cats: list = field(default_factory=lambda: ["foil", "print", "other"])    # „Aus Bibliothek“
    pick_lib: str = ""                  # zuletzt gewählte Bibliothek im Auswahlfenster ("" = alle)
    pick_geometry: str = ""
    suffix_spot: str = "_spot"
    suffix_process: str = "_process"
    overwrite: bool = False
    strip_dots: bool = False
    natural_sort: bool = False
    name_lang: str = "DE"               # Sprache mehrsprachiger Corel-Paletten (resid/<localization>)
    last_dir: str = ""
    splitter: list = field(default_factory=list)
    geometry: str = ""

    @classmethod
    def load(cls):
        s = cls()
        try:
            with open(config_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if hasattr(s, k):
                    setattr(s, k, v)
        except (OSError, ValueError):
            return s
        if "out_dir_xml" not in data and data.get("out_mode") == "folder" and data.get("out_dir"):
            s.out_dir_xml = s.out_dir_cxf = data["out_dir"]          # Übernahme aus 1.0–1.3
        if not isinstance(s.rename_rules, dict):
            s.rename_rules = {}
        if not isinstance(s.lib_cat, dict):
            s.lib_cat = {}
        for k in ("match_cats", "pick_cats"):
            v = getattr(s, k)
            if not isinstance(v, list):
                setattr(s, k, ["foil", "print", "other"])
        return s

    def save(self):
        try:
            with open(config_path(), "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        except OSError:
            pass
