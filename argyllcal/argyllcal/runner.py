"""Ablauf der Schritte in einem eigenen Thread.

Kalibrieren (dispcal) und Messen (dispread) laufen in einem eigenen, echten Konsolenfenster:
dort fordert Argyll dazu auf, das Messgerät auf die Kachel bzw. das Messfeld zu setzen, und
wartet auf eine Taste. (DisplayCAL hängt sich per AttachConsole an diese Konsole – genau das
schlägt auf Windows-Build 26300 fehl.) Alle übrigen Schritte laufen unsichtbar, ihre Ausgabe
erscheint direkt im Protokoll.
"""
import os
import re
import subprocess
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QThread, Signal

from . import argyll, icc, wincolor

STEPS = ((1, "Kalibrieren", "dispcal – Weißpunkt und Tonwertkurve → .cal"),
         (2, "Messfelder erzeugen", "targen – Testfarben → .ti1"),
         (3, "Messen", "dispread – Messfelder mit Kalibrierung messen → .ti3"),
         (4, "Profil berechnen", "colprof – ICC-Profil mit eingebetteter Kalibrierung → .icm"),
         (5, "Profil prüfen", "profcheck – Profil gegen die Messdaten (ΔE00)"),
         (6, "Installieren", "Profil installieren, der Anzeige als Standard zuordnen, "
                             "Kalibrierung laden"))
STEP_IDS = [s[0] for s in STEPS]
INTERACTIVE = (1, 3)

BAT = """@echo off
title ArgyllCal - {title}
echo ==== {title} ====
echo.
{cmd}
set RC=%ERRORLEVEL%
echo.
if "%RC%"=="0" (
  echo Schritt erfolgreich beendet. Fenster schliesst in 3 Sekunden...
  timeout /t 3 >nul
) else (
  echo FEHLER - Exitcode %RC%
  echo Bitte Meldung oben lesen und dann eine Taste druecken.
  pause >nul
)
exit /b %RC%
"""


@dataclass
class Job:
    bin_dir: str
    out_dir: str
    base: str
    steps: list
    display: int = 1
    instrument: int = 1
    gdi: str = ""                 # \\.\DISPLAYn der gewählten Anzeige
    patch_size: str = "1.0"
    hires: bool = True
    drift_white: bool = True
    drift_black: bool = False
    white_native: bool = False
    white_k: int = 5800
    tone: str = "g2.2"
    cal_quality: str = "m"
    patches: int = 1000
    profile_type: str = "lutmtx"
    profile_quality: str = "h"
    desc: str = ""
    extra: dict = field(default_factory=dict)

    def path(self, ext):
        return os.path.join(self.out_dir, self.base + ext)


_NOISE = re.compile(r"^(\d{1,3}%|\*+|Added \d+/\d+)$")


def _de(v):
    return f"{v:.2f}".replace(".", ",")


class Runner(QThread):
    line = Signal(str, str)           # Text, Art: info | ok | warn | err | cmd | out | head
    state = Signal(int, str, str)     # Schritt, Zustand (run|ok|err|cancel|wait|skip), Ergebnis
    console = Signal(bool)            # True: Konsolenfenster wartet auf Eingaben
    finished_run = Signal(bool, bool)  # ok, abgebrochen

    def __init__(self, job, parent=None):
        super().__init__(parent)
        self.job = job
        self._cancel = False
        self._proc = None
        self._log = None

    # ---- Steuerung --------------------------------------------------------
    def cancel(self):
        self._cancel = True
        p = self._proc
        if p is not None and p.poll() is None:
            try:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                               creationflags=argyll.CREATE_NO_WINDOW if os.name == "nt" else 0)
            except OSError:
                p.kill()

    def _emit(self, text, kind="info"):
        self.line.emit(text, kind)
        if self._log:
            try:
                with open(self._log, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%H:%M:%S  ") + text + "\n")
            except OSError:
                pass

    # ---- Prozesse -----------------------------------------------------------
    def _console_step(self, name, args, title):
        """Argyll-Programm in eigenem Konsolenfenster (für Eingaben am Messgerät)."""
        j = self.job
        exe = argyll.exe(j.bin_dir, name)
        self._emit(f"{name} {' '.join(args)}", "cmd")
        cmd = " ".join(argyll.quote(a) for a in [exe] + args)
        bat = os.path.join(j.out_dir, "_ak_schritt.bat")
        with open(bat, "w", encoding=argyll.console_encoding(), errors="replace",
                  newline="\r\n") as f:
            f.write(BAT.format(title=title, cmd=cmd))
        flags = argyll.CREATE_NEW_CONSOLE if os.name == "nt" else 0
        shell = ["cmd.exe", "/c", bat] if os.name == "nt" else ["sh", bat]
        self._proc = subprocess.Popen(shell, cwd=j.out_dir, creationflags=flags)
        self.console.emit(True)
        try:
            while self._proc.poll() is None:
                if self._cancel:
                    self.cancel()
                    break
                time.sleep(0.2)
            self._proc.wait()
        finally:
            self.console.emit(False)
        rc = self._proc.returncode
        self._proc = None
        try:
            os.remove(bat)
        except OSError:
            pass
        return rc

    def _quiet_step(self, name, args):
        """Argyll-Programm ohne Fenster; Ausgabe ins Protokoll. Rückgabe (rc, text)."""
        j = self.job
        exe = argyll.exe(j.bin_dir, name)
        self._emit(f"{name} {' '.join(args)}", "cmd")
        flags = argyll.CREATE_NO_WINDOW if os.name == "nt" else 0
        self._proc = subprocess.Popen([exe] + args, cwd=j.out_dir, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      creationflags=flags)
        enc, lines = argyll.console_encoding(), []
        for raw in iter(self._proc.stdout.readline, b""):
            for part in raw.decode(enc, "replace").replace("\r", "\n").split("\n"):
                t = part.rstrip()
                if t:
                    lines.append(t)
                    if not _NOISE.match(t.strip()):     # Fortschrittszeilen nicht ins Protokoll
                        self._emit("   " + t, "out")
        self._proc.wait()
        rc = self._proc.returncode
        self._proc = None
        return rc, "\n".join(lines)

    # ---- Ablauf -----------------------------------------------------------
    def run(self):
        j = self.job
        self._log = j.path("_log.txt")
        self._emit(f"===== {j.base} =====", "head")
        self._emit(f"Ordner: {j.out_dir}")
        ok = True
        for sid, title, _d in STEPS:
            if sid not in j.steps:
                continue
            if not ok or self._cancel:
                self.state.emit(sid, "skip", "nicht ausgeführt")
                continue
            self.state.emit(sid, "run", "")
            self._emit(f">> Schritt {sid}: {title}", "head")
            try:
                ok, detail = getattr(self, f"_step{sid}")()
            except Exception as e:                # noqa: BLE001 – ins Protokoll, nicht abstürzen
                ok, detail = False, f"Fehler: {e}"
                self._emit(detail, "err")
            if self._cancel:
                self.state.emit(sid, "cancel", "abgebrochen")
                self._emit("abgebrochen", "warn")
                ok = False
            else:
                self.state.emit(sid, "ok" if ok else "err", detail)
                self._emit(("OK – " if ok else "FEHLER – ") + detail if detail else
                           ("OK" if ok else "FEHLER"), "ok" if ok else "err")
        self._emit("===== " + ("abgebrochen" if self._cancel else "fertig" if ok
                               else "mit Fehler beendet") + " =====", "head")
        self.finished_run.emit(ok and not self._cancel, self._cancel)

    def _need(self, ext, step):
        if not os.path.isfile(self.job.path(ext)):
            self._emit(f"{self.job.base}{ext} fehlt – zuerst Schritt {step} ausführen.", "err")
            return False
        return True

    def _step1(self):
        rc = self._console_step("dispcal", argyll.dispcal_args(self.job), "Schritt 1: Kalibrieren")
        if rc != 0:
            return False, f"Exitcode {rc}"
        if not os.path.isfile(self.job.path(".cal")):
            return False, "Kalibrierdatei fehlt"
        return True, self.job.base + ".cal"

    def _step2(self):
        rc, _t = self._quiet_step("targen", argyll.targen_args(self.job))
        if rc != 0 or not os.path.isfile(self.job.path(".ti1")):
            return False, f"Exitcode {rc}"
        return True, f"{argyll.count_sets(self.job.path('.ti1'))} Felder"

    def _step3(self):
        if not self._need(".ti1", 2):
            return False, ".ti1 fehlt"
        cal = os.path.isfile(self.job.path(".cal"))
        if not cal:
            self._emit("Keine .cal vorhanden – Messung ohne Kalibrierung.", "warn")
        rc = self._console_step("dispread", argyll.dispread_args(self.job, cal),
                                "Schritt 3: Messen")
        if rc != 0 or not os.path.isfile(self.job.path(".ti3")):
            return False, f"Exitcode {rc}"
        return True, f"{argyll.count_sets(self.job.path('.ti3'))} Felder gemessen"

    def _step4(self):
        j = self.job
        if not self._need(".ti3", 3):
            return False, ".ti3 fehlt"
        if j.profile_type == "mtx":
            rc, _t = self._quiet_step("colprof", argyll.colprof_args(j, True))
            if rc != 0:
                return False, f"Exitcode {rc}"
            return True, "Shaper + Matrix"
        rc, _t = self._quiet_step("colprof", argyll.colprof_args(j, False))
        if rc != 0:
            return False, f"LUT-Profil: Exitcode {rc}"
        mtx = j.base + "_matrix.icm"
        rc, _t = self._quiet_step("colprof", argyll.colprof_args(j, True, mtx))
        if rc != 0:
            return False, f"Matrix-Profil: Exitcode {rc}"
        lut = argyll.find_profile(j.out_dir, j.base)
        if not lut:
            return False, "Profildatei fehlt"
        msg = icc.merge_matrix_tags(lut, os.path.join(j.out_dir, mtx))
        self._emit("LUT + Matrix zusammenführen: " + msg)
        return True, "XYZ-LUT + Matrix"

    def _step5(self):
        j = self.job
        prof = argyll.find_profile(j.out_dir, j.base)
        if not prof or not self._need(".ti3", 3):
            return False, "Profil oder .ti3 fehlt"
        rc, text = self._quiet_step("profcheck", ["-k", j.base + ".ti3", os.path.basename(prof)])
        # Argyll 3.x: "errors(CIEDE2000): max. = x, avg. = y" – ältere: "peak err = x, avg err = y"
        m = (re.search(r"max\.\s*=\s*([\d.]+),\s*avg\.\s*=\s*([\d.]+)", text) or
             re.search(r"peak err\s*=\s*([\d.]+),\s*avg err\s*=\s*([\d.]+)", text))
        if rc != 0 and not m:
            return False, f"Exitcode {rc}"
        if not m:
            return True, "geprüft"
        peak, avg = float(m.group(1)), float(m.group(2))
        j.extra["profcheck"] = (avg, peak)
        return True, f"ΔE00 Ø {_de(avg)} · max {_de(peak)}"

    def _step6(self):
        j = self.job
        prof = argyll.find_profile(j.out_dir, j.base)
        if not prof:
            return False, "kein Profil zum Installieren"
        name = os.path.basename(prof)
        self._emit("Profil installieren (Administratorabfrage) …")
        ok, msg = wincolor.install_elevated(prof)
        self._emit("   " + msg, "out" if ok else "err")
        if not ok:
            return False, msg
        if not j.gdi:
            return False, "Anzeige (\\\\.\\DISPLAYn) nicht ermittelt"
        mon = wincolor.monitor_name(j.gdi)
        self._emit(f"Anzeige {j.display}: {j.gdi}" + (f" ({mon})" if mon else ""))
        r1, r2 = wincolor.associate(j.gdi, name)
        self._emit(f"   Zuordnung (Windows-11-API): {r1}", "out")
        self._emit(f"   Zuordnung (WCS-API): {r2}", "out")
        if r1 != "OK" and r2 != "OK":
            return False, "Zuordnung fehlgeschlagen"
        rc, _t = self._quiet_step("dispwin", [f"-d{j.display}", name])
        if rc != 0:
            return False, f"installiert, Kalibrierung laden: Exitcode {rc}"
        return True, "installiert · Standard · Kalibrierung geladen"
