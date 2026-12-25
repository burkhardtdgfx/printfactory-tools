"""Einstellungen (JSON unter %APPDATA%\\ArgyllCal)."""
from dataclasses import dataclass, field, asdict
import json
import os
import sys


def app_dir():
    """Ordner der .exe bzw. des Projekts."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~/.config")


def config_dir():
    d = os.path.join(_appdata(), "ArgyllCal")
    os.makedirs(d, exist_ok=True)
    return d


def config_path():
    return os.path.join(config_dir(), "settings.json")


# Vorgänger „ArgyllKalibrator“: 2.0.x (Python) und 1.x (PowerShell)
OLD_DIR = "ArgyllKalibrator"


DEFAULT_STEPS = [1, 2, 3, 4, 5, 6]


@dataclass
class Settings:
    theme: str = "auto"                 # "auto" | "light" | "dark"
    argyll_dir: str = ""                # bin-Ordner von ArgyllCMS ("" = automatisch suchen)
    out_dir: str = r"C:\Monitorprofile"
    display: int = 1                    # Argyll -d
    instrument: int = 1                 # Argyll -c
    patch_size: str = "1.0"             # Messfeldgröße (-P0.5,0.5,x)
    hires: bool = True                  # -H (Spektrometer)
    drift_white: bool = True            # -Iw (OLED)
    drift_black: bool = False           # -Ib
    white_native: bool = False
    white_k: int = 5800
    tone: str = "g2.2"                  # g2.2 | g2.4 | gs | gl
    cal_quality: str = "m"              # l | m | h | u
    patches: int = 1000
    profile_type: str = "lutmtx"        # lutmtx | mtx
    profile_quality: str = "h"
    steps: list = field(default_factory=lambda: list(DEFAULT_STEPS))
    last_name: str = ""
    splitter: list = field(default_factory=list)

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
            s._import_old()
        return s

    def _import_old(self):
        """Erster Start: Einstellungen von ArgyllKalibrator 2.0.x übernehmen, sonst Ordner aus 1.x."""
        old_dir = os.path.join(_appdata(), OLD_DIR)
        try:
            with open(os.path.join(old_dir, "settings_v2.json"), "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if hasattr(self, k):
                    setattr(self, k, v)
            self.save()
            return
        except (OSError, ValueError):
            pass
        try:
            with open(os.path.join(old_dir, "settings.json"), "r", encoding="utf-8-sig") as f:
                old = json.load(f)
        except (OSError, ValueError):
            return
        if isinstance(old.get("Argyll"), str):
            self.argyll_dir = old["Argyll"]
        if isinstance(old.get("OutDir"), str) and old["OutDir"]:
            self.out_dir = old["OutDir"]
        if isinstance(old.get("Patches"), int):
            self.patches = old["Patches"]

    def save(self):
        try:
            with open(config_path(), "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        except OSError:
            pass
