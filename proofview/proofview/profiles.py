"""ICC-Profile suchen und klassifizieren."""
import hashlib
import io
import os
import sys
import tempfile
import zipfile
from dataclasses import dataclass

from PIL import ImageCms

from .settings import app_dir


@dataclass
class IccInfo:
    path: str
    description: str
    color_space: str      # 'CMYK', 'RGB ', 'GRAY' ...
    device_class: str     # 'prtr', 'mntr', 'scnr', ...
    source: str           # 'Programm', 'System', 'Eigener Ordner', 'Output Intent'

    @property
    def label(self):
        cs = "" if self.color_space == "CMYK" else f", {self.color_space}"
        return f"{self.description}  [{self.source}{cs}]"

    @property
    def is_printer(self):
        """Druckerprofil, in das ein RIP umrechnet (statt CMYK-Werte zu erhalten)."""
        return self.source == "PMM" or self.color_space != "CMYK"


def read_icc(path_or_bytes):
    if isinstance(path_or_bytes, (bytes, bytearray)):
        prof = ImageCms.ImageCmsProfile(io.BytesIO(path_or_bytes))
    else:
        prof = ImageCms.ImageCmsProfile(path_or_bytes)
    p = prof.profile
    desc = (p.profile_description or "").strip() or "(ohne Name)"
    return desc, p.xcolor_space, p.device_class


def system_color_dir():
    if sys.platform == "win32":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        return os.path.join(windir, "System32", "spool", "drivers", "color")
    for d in ("/usr/share/color/icc", os.path.expanduser("~/.local/share/icc"),
              "/Library/ColorSync/Profiles"):
        if os.path.isdir(d):
            return d
    return None


def _scan(folder, source, recursive=True):
    found = []
    if not folder or not os.path.isdir(folder):
        return found
    walker = os.walk(folder) if recursive else [(folder, [], os.listdir(folder))]
    for root, _dirs, files in walker:
        for fn in files:
            if fn.lower().endswith(".pmm"):
                found += _scan_pmm(os.path.join(root, fn))
                continue
            if not fn.lower().endswith((".icc", ".icm")):
                continue
            p = os.path.join(root, fn)
            try:
                desc, cs, cls = read_icc(p)
            except Exception:
                continue
            found.append(IccInfo(p, desc, cs.strip(), cls, source))
    return found


def _pmm_cache():
    from .settings import work_dir
    return work_dir("pmm")


def _scan_pmm(path):
    """Druckerprofile aus einer PrintFactory-PMM (ZIP-Archiv) holen."""
    out = []
    try:
        st = os.stat(path)
        with zipfile.ZipFile(path) as z:
            members = [m for m in z.namelist() if m.lower().endswith((".icc", ".icm"))]
            for m in members:
                data = z.read(m)
                try:
                    desc, cs, cls = read_icc(data)
                except Exception:
                    continue
                if cls != "prtr":
                    continue       # Devicelinks u. ä. überspringen
                h = hashlib.sha1(f"{path}|{st.st_mtime}|{m}".encode("utf-8")).hexdigest()[:16]
                fn = os.path.join(_pmm_cache(), h + ".icc")
                if not os.path.isfile(fn):
                    with open(fn, "wb") as f:
                        f.write(data)
                _write_linearization(z, fn)
                stem = os.path.splitext(os.path.basename(path))[0]
                name = stem if len(members) == 1 else f"{stem} – {desc}"
                out.append(IccInfo(fn, name, cs.strip(), cls, "PMM"))
    except (OSError, zipfile.BadZipFile):
        pass
    return out


def _write_linearization(z, icc_fn):
    """Linearisierung + Total Ink Limit der PMM neben dem Profil ablegen (einmalig)."""
    from .pmmlin import sidecar, extract
    import json
    side = sidecar(icc_fn)
    if os.path.isfile(side):
        return
    try:
        xml = next((m for m in z.namelist() if m.lower().endswith(".xml")
                    and b"<Linearization" in z.read(m)), None)
        data = extract(z.read(xml)) if xml else None
        if data:
            with open(side, "w", encoding="utf-8") as f:
                json.dump(data, f)
    except Exception:
        pass


def _usable_output(info):
    if info.device_class != "prtr":
        return False
    cs = info.color_space
    if cs == "CMYK":
        return True
    # RGB- und Mehrkanal-Druckerprofile nur aus eigenen Ordnern/PMMs
    # (im Windows-Farbordner liegen sonst viele Bürodrucker-Profile)
    return info.source != "System" and (cs == "RGB" or cs.endswith("CLR"))


def find_output_profiles(extra_folders=()):
    """Ausgabeprofile: CMYK-Druckbedingungen und Druckerprofile (auch aus PMM-Dateien)."""
    result, seen = [], set()
    sources = [(os.path.join(app_dir(), "profile"), "Programm")]
    sources += [(f, "Eigener Ordner") for f in extra_folders]
    sources.append((system_color_dir(), "System"))
    for folder, src in sources:
        for info in _scan(folder, src):
            if not _usable_output(info):
                continue
            key = os.path.normcase(os.path.abspath(info.path))
            if key in seen:
                continue
            seen.add(key)
            result.append(info)
    result.sort(key=lambda i: (i.source != "PMM", i.source != "Programm",
                               i.source != "Eigener Ordner", i.description.lower()))
    return result


def find_monitor_profiles():
    return [i for i in _scan(system_color_dir(), "System")
            if i.color_space == "RGB" and i.device_class in ("mntr", "spac")]


def default_monitor_profile():
    """Pfad zum aktuellen Monitorprofil (Windows) oder None (=> sRGB)."""
    try:
        prof = ImageCms.get_display_profile()
        if prof is not None:
            fn = getattr(prof, "filename", None) or getattr(prof.profile, "filename", None)
            if fn and os.path.isfile(fn):
                return fn
            return prof
    except Exception:
        pass
    return None
