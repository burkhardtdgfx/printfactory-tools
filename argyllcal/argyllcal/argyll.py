"""ArgyllCMS: Programme finden, Anzeigen/Messgeräte auslesen, Befehlszeilen bauen."""
import glob
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_CONSOLE = 0x00000010

TONES = (("g2.2", "Gamma 2,2"), ("g2.4", "Gamma 2,4"), ("gs", "sRGB-Kurve"), ("gl", "L*-Kurve"))
QUALITIES = (("l", "niedrig"), ("m", "mittel"), ("h", "hoch"), ("u", "ultra"))
PROFILE_TYPES = (("lutmtx", "XYZ-LUT + Matrix"), ("mtx", "Shaper + Matrix"))
PATCH_SIZES = ("0.75", "1.0", "1.5", "2.0")

# Sekunden je Messfeld (i1Pro 2 auf OLED, gemessen: 600 Felder HiRes = 34 min)
SEC_PER_PATCH = {True: 3.4, False: 2.9}


def exe(bin_dir, name):
    return os.path.join(bin_dir, name + (".exe" if os.name == "nt" else ""))


def is_bin(d):
    return bool(d) and os.path.isfile(exe(d, "dispcal"))


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def find_bin(hint=""):
    """bin-Ordner von ArgyllCMS suchen (Einstellung, PATH, Programme, C:\\, DisplayCAL-Download)."""
    cands = []
    if hint:
        cands += [hint, os.path.join(hint, "bin")]
    w = shutil.which("dispcal")
    if w:
        cands.append(os.path.dirname(w))
    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
             "C:\\", "C:\\bin", os.path.expanduser("~")]
    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(os.path.join(appdata, "DisplayCAL", "dl"))
    for r in roots:
        if r and os.path.isdir(r):
            for d in sorted(glob.glob(os.path.join(r, "Argyll*")), key=_natural, reverse=True):
                cands.append(os.path.join(d, "bin"))
    for c in cands:
        if is_bin(c):
            return os.path.normpath(c)
    return ""


# ---------------------------------------------------------------------------
# dispcal -? : Version, Anzeigen und Messgeräte
# ---------------------------------------------------------------------------
@dataclass
class Probe:
    version: str = ""
    displays: list = field(default_factory=list)      # [(nr, beschreibung)]
    instruments: list = field(default_factory=list)   # [(nr, beschreibung)]
    error: str = ""


_OPT = re.compile(r"^\s{1,2}-(\S+)")
_ITEM = re.compile(r"^\s+(\d+)\s*=\s*'(.*)'\s*$")


def parse_usage(text):
    """Liest Version, Anzeigeliste (-d) und Messgeräteliste (-c) aus der Usage von dispcal."""
    p = Probe()
    m = re.search(r"Version\s+(\d+\.\d+(?:\.\d+)?)", text)
    if m:
        p.version = m.group(1)
    cur = None
    for line in text.splitlines():
        line = line.rstrip()
        mo = _OPT.match(line)
        if mo:
            opt = mo.group(1)
            cur = p.displays if opt == "d" else p.instruments if opt == "c" else None
            continue
        mi = _ITEM.match(line)
        if mi and cur is not None:
            cur.append((int(mi.group(1)), mi.group(2)))
    return p


def probe(bin_dir, timeout=45):
    """dispcal -? ausführen (zählt Anzeigen und angeschlossene Messgeräte auf)."""
    if not is_bin(bin_dir):
        return Probe(error="dispcal nicht gefunden")
    try:
        r = subprocess.run([exe(bin_dir, "dispcal"), "-?"], capture_output=True, timeout=timeout,
                           cwd=bin_dir, creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired) as e:
        return Probe(error=str(e))
    text = (r.stdout or b"").decode(console_encoding(), "replace") + "\n" + \
           (r.stderr or b"").decode(console_encoding(), "replace")
    return parse_usage(text)


def gdi_name(display_desc):
    """'\\\\.\\DISPLAY1' aus der Argyll-Anzeigebeschreibung."""
    m = re.search(r"(\\\\\.\\DISPLAY\d+)", display_desc or "")
    return m.group(1) if m else ""


def short_display(desc):
    """'Monitor 1, Output \\\\.\\DISPLAY1 at 0, 0, width 2880, height 1800 (Primary Display)'
    → 'Monitor 1 · 2880×1800 · Haupt'"""
    m = re.match(r"(.*?), Output .*? width (\d+), height (\d+)(.*)$", desc or "")
    if not m:
        return desc
    t = f"{m.group(1)} · {m.group(2)}×{m.group(3)}"
    if "Primary" in m.group(4):
        t += " · Haupt"
    return t


def short_instrument(desc):
    """'usb:/bus0/dev1/ (X-Rite i1 Pro 2)' → 'X-Rite i1 Pro 2'"""
    m = re.search(r"\(([^()]*)\)\s*$", desc or "")
    return m.group(1) if m else desc


def console_encoding():
    if os.name == "nt":
        try:
            import ctypes
            return "cp%d" % ctypes.windll.kernel32.GetOEMCP()
        except Exception:
            return "cp850"
    return "utf-8"


# ---------------------------------------------------------------------------
# Dateien und Namen
# ---------------------------------------------------------------------------
_UML = (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue"), ("ß", "ss"))


def safe_name(s):
    for a, b in _UML:
        s = s.replace(a, b)
    s = re.sub(r"[^A-Za-z0-9_\-.]", "_", s)
    return s.strip("_.")


EXTS = (".cal", ".ti1", ".ti3", ".icm")


def existing(out_dir, base):
    return [e for e in EXTS if base and os.path.isfile(os.path.join(out_dir, base + e))]


def find_profile(out_dir, base):
    for e in (".icm", ".icc"):
        p = os.path.join(out_dir, base + e)
        if os.path.isfile(p):
            return p
    return ""


def measurements(out_dir):
    """Namen vorhandener Kalibrierungen/Messungen, neueste zuerst."""
    if not out_dir or not os.path.isdir(out_dir):
        return []
    files = []
    for e in EXTS:
        files += glob.glob(os.path.join(out_dir, "*" + e))
    files.sort(key=lambda f: os.path.getmtime(f), reverse=True)
    seen, names = set(), []
    for f in files:
        b = os.path.splitext(os.path.basename(f))[0]
        if b.endswith("_matrix") or b in seen:
            continue
        seen.add(b)
        names.append(b)
    return names


def count_sets(path):
    """NUMBER_OF_SETS aus einer .ti1/.ti3 (CGATS)."""
    try:
        with open(path, "r", encoding="latin-1") as f:
            for line in f:
                m = re.match(r"\s*NUMBER_OF_SETS\s+(\d+)", line)
                if m:
                    return int(m.group(1))
    except OSError:
        pass
    return 0


# ---------------------------------------------------------------------------
# Befehlszeilen
# ---------------------------------------------------------------------------
def common_args(job):
    a = [f"-d{job.display}", f"-c{job.instrument}"]
    if job.hires:
        a.append("-H")
    drift = ("b" if job.drift_black else "") + ("w" if job.drift_white else "")
    if drift:
        a.append("-I" + drift)
    a.append("-P0.5,0.5," + job.patch_size)
    return a


def dispcal_args(job):
    a = ["-v"] + common_args(job) + ["-m", "-q" + job.cal_quality]
    if not job.white_native:
        a.append(f"-t{int(job.white_k)}")
    a += ["-" + job.tone, "-f1.0", "-k0", job.base]
    return a


def targen_args(job):
    return ["-v", "-d3", "-e4", "-s9", "-g17", f"-f{int(job.patches)}", job.base]


def dispread_args(job, with_cal):
    a = ["-v"] + common_args(job)
    if with_cal:
        a += ["-k", job.base + ".cal"]
    return a + [job.base]


def colprof_args(job, matrix, out_name=None):
    a = ["-v", "-q" + job.profile_quality, "-as" if matrix else "-ax",
         "-D", job.desc + (" Matrix" if matrix and out_name else "")]
    if out_name:
        a += ["-O", out_name]
    return a + [job.base]


def quote(a):
    return '"' + a.replace('"', "") + '"' if re.search(r'[\s&|<>^()]', a) else a
