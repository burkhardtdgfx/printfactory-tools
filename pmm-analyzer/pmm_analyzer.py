#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PMM-Analyzer
============
Analysiert und vergleicht PrintFactory-PMM-Dateien (Print Media Mode).

Eine PMM-Datei ist technisch ein ZIP-Archiv (meist ohne .zip/.pmm-Endung)
und enthaelt typischerweise:
  - PrinterCalibration.xml   (Linearisierung je Farbkanal, Tintenlimits, Settings)
  - ein oder mehrere .icc-Dateien (Druckerprofil und/oder DeviceLinks)
  - ein Messtarget (.txt, CGATS-Format)

Nutzung:
    python pmm_analyzer.py info <pmm-datei> [--report bericht.html]
    python pmm_analyzer.py compare <pmm-datei-1> <pmm-datei-2> [--report vergleich.html]

Abhaengigkeiten (siehe requirements.txt):
    numpy, scipy, colour-science, matplotlib
"""

__version__ = "2.8.1"


import sys
import os
import io
import re
import struct
import zipfile
import argparse
import base64
import colorsys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import numpy as np

try:
    import colour
    HAVE_COLOUR = True
except ImportError:
    HAVE_COLOUR = False

try:
    from scipy.spatial import ConvexHull
    HAVE_SCIPY = True
except ImportError:
    HAVE_SCIPY = False

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAVE_MPL = True
except ImportError:
    HAVE_MPL = False


# ---------------------------------------------------------------------------
# 1. PMM-Container einlesen (ZIP, auch ohne Dateiendung)
# ---------------------------------------------------------------------------

class PMMFile:
    """Container fuer den entpackten Inhalt einer PMM-Datei."""

    def __init__(self, path):
        self.path = path
        self.xml_bytes = None
        self.xml_name = None
        self.icc_files = {}   # name -> bytes
        self.other_files = {} # name -> bytes
        self._load()

    def _load(self):
        if not zipfile.is_zipfile(self.path):
            raise ValueError(
                f"'{self.path}' ist kein gueltiges PMM/ZIP-Archiv. "
                "PrintFactory-PMMs sind ZIP-Container, auch ohne Dateiendung."
            )
        xml_candidates = []  # (name, data) - koennen mehrere sein (z.B. zusaetzliche
                              # "Spot colors.xml"), die eigentliche Kalibrierung wird
                              # danach am Inhalt erkannt, nicht an der Reihenfolge im Zip.
        with zipfile.ZipFile(self.path, "r") as zf:
            for info in zf.infolist():
                name = info.filename
                data = zf.read(info)
                lower = name.lower()
                if lower.endswith(".xml"):
                    xml_candidates.append((name, data))
                elif lower.endswith(".icc") or lower.endswith(".icm"):
                    self.icc_files[name] = data
                else:
                    self.other_files[name] = data

        if xml_candidates:
            # Die Kalibrierungs-XML enthaelt immer einen <Linearization>-Block -
            # eine begleitende "Spot colors.xml" o.ae. nicht. Bei mehreren
            # Kandidaten wird am Inhalt entschieden statt einfach die letzte
            # gefundene .xml-Datei zu nehmen.
            calibration = next((c for c in xml_candidates if b"<Linearization" in c[1]), None)
            if calibration is None:
                calibration = xml_candidates[0]
            self.xml_name, self.xml_bytes = calibration
            for name, data in xml_candidates:
                if name != self.xml_name:
                    self.other_files[name] = data

    def summary_files(self):
        lines = []
        if self.xml_name:
            lines.append(f"  {self.xml_name}  ({len(self.xml_bytes):,} Bytes)")
        for n, d in self.icc_files.items():
            lines.append(f"  {n}  ({len(d):,} Bytes)")
        for n, d in self.other_files.items():
            lines.append(f"  {n}  ({len(d):,} Bytes)")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# 2. PrinterCalibration.xml parsen
# ---------------------------------------------------------------------------

@dataclass
class SubInk:
    """Ein einzelner <Ink>-Block innerhalb eines Farbkanals - bei Light/Heavy-
    Tintensystemen enthaelt ein Color-Block mehrere davon (z.B. Cyan + Light Cyan)."""
    name: str
    clip: float = None   # <Clip>-Wert = der von PrintFactory gewaehlte Saettigungspunkt (%)
    ink_points: list = field(default_factory=list)
    result_end: float = None  # Ende der <ResultCurve> (X=1) in % = gedruckte Tintenmenge bei
                              # 100 % Eingabe ("Ink clip" im PrintFactory Calibrator)


@dataclass
class ColorLinearization:
    name: str
    linearize_by: str = None
    mix_type: str = None
    target_lab: tuple = None          # (L, a, b) oder None
    max_ink_start: float = None
    max_ink_end: float = None
    dark_ink_start: float = None      # <DarkInkStart> - ab hier blendet die RIP die Light-Tinte
                                       # ein (Uebergangspunkt), ergaenzt den Clip-Saettigungspunkt
    target_curve: list = field(default_factory=list)  # [(x,y), ...]
    ink_points: list = field(default_factory=list)     # [(ink_percent, L, a, b), ...] sortiert - Hauptkanal
    clip: float = None                                  # Saettigungspunkt des Hauptkanals
    sub_inks: list = field(default_factory=list)        # alle Ink-Bloecke (inkl. Hauptkanal), Typ SubInk
    tonal: list = field(default_factory=list)           # <TonalCorrection> (Dot-Gain-Kurve des Kanals): [(in%, out%), ...]


@dataclass
class TuningInfo:
    """Ein <Tuning>-Eintrag - dokumentiert, gegen welches Referenzprofil ein
    DeviceLink (z.B. 'EcoSave') normalisiert wurde, inkl. MD5 der Referenz."""
    tuning_id: str = None
    modification: str = None
    normalization_name: str = None
    normalization_md5: str = None
    normalization_space: str = None
    devicelink_filename: str = None
    gray_correction: str = None  # <GrayCorrection> - manuelle Grau-/Neutralkorrektur
                                  # des DeviceLinks, z.B. "+ 2.0 Blue"


@dataclass
class PMMCalibration:
    header_fields: dict = field(default_factory=dict)   # generische Kopfdaten (Tag -> Text)
    inks: list = field(default_factory=list)             # Namen aus <RIPSetup>/<InkSet> o.ae.
    total_ink_limit: float = None    # <Linearization><Settings><TotalInkLimit> - TAC-Obergrenze
    gamut_volume: float = None       # <GamutVolume> - PrintFactorys eigene Gamut-Kennzahl (nicht
                                      # direkt vergleichbar mit unserem Convex-Hull-Volumen aus A2B0)
    profile_group: str = None        # <ProfileGroup> - das tatsaechliche Druckermodell
    creation: str = None             # <Creation> - wann die Kalibrierung angelegt wurde
    modification: str = None         # <Modification> - wann sie zuletzt geaendert wurde
    driver_settings: dict = field(default_factory=dict)  # <DriverSettings> Tag -> Text (Quality,
                                      # Screen, Contrast, DensityAdjust*, Drytimepp, ...)
    tunings: list = field(default_factory=list)          # Liste von TuningInfo
    spot_settings: dict = field(default_factory=dict)    # Top-Level-Tags Smoothing / Spot* (z.B.
                                      # SpotBlackStart, SpotBlackMax, SpotStepGradation, SpotCleaning)
    variants: list = field(default_factory=list)         # <Profiles>/<Profile>: je Dict mit Name,
                                      # Intent, DeviceLinkType, BlackGeneration, InkLimit, ... + PrinterICC
    target_fields: int = None        # Anzahl Messfelder im Kalibrierungs-Messtarget (CGATS)
    target_instrument: str = None    # TARGET_INSTRUMENT aus dem CGATS-Messtarget
    target_filter: str = None        # INSTRUMENT_FILTER (z.B. M0/M1/M2)
    colors: dict = field(default_factory=dict)           # Name -> ColorLinearization
    master_tonal: list = field(default_factory=list)     # <Linearization><Settings><TonalCorrection Name="Master">: [(in%, out%), ...]


NM_RANGE = [str(n) for n in range(380, 731, 10)]  # 380..730nm, 10nm-Schritte (i1Pro-Standard)

# Feste, RIP-uebliche Kanal-/Tintenreihenfolge statt alphabetischer Sortierung -
# betrifft v.a. Vergleichs-Tabellen, in denen Namen aus zwei PMMs zusammengefuehrt
# werden. Unbekannte/zusaetzliche Tintennamen landen sortiert dahinter.
CANONICAL_INK_ORDER = [
    "Cyan", "Light Cyan", "Magenta", "Light Magenta", "Yellow",
    "Black", "Light Black", "Orange", "Red",
]


def _ink_sort_key(name):
    try:
        return (0, CANONICAL_INK_ORDER.index(name))
    except ValueError:
        return (1, name)


def _local(tag):
    """Entfernt ein eventuelles XML-Namespace-Praefix von einem Tag-Namen."""
    return tag.split("}")[-1]


def _collect_leaf_text(root, skip_subtrees=("Linearization",)):
    """
    Sammelt generisch alle 'Blatt'-Tags (Tags ohne Kind-Elemente) mit Text
    ausserhalb der grossen/bekannten Messdaten-Bloecke. Das macht den Parser
    robust gegenueber PrintFactory-Versionen mit leicht abweichendem Schema,
    ohne dass jedes einzelne Tag hart codiert werden muss.
    """
    out = {}

    def walk(el):
        tag = _local(el.tag)
        if tag in skip_subtrees:
            return
        children = list(el)
        if not children:
            text = (el.text or "").strip()
            if text:
                # bei Namenskollisionen den letzten Fund behalten, aber
                # die ersten Vorkommen nicht verlieren -> Liste sammeln
                out.setdefault(tag, []).append(text)
        else:
            for c in children:
                walk(c)

    walk(root)
    # Mehrfachtreffer desselben Tag-Namens (aus unterschiedlichen, unverwandten
    # XML-Kontexten) bereinigen: zuerst exakte Duplikate entfernen, dann bei
    # Identitaets-Feldern (Media/Mode/Printer) rein numerische "Rauschwerte"
    # verwerfen, wenn daneben ein aussagekraeftiger String-Wert existiert.
    identity_fields = {"Media", "Mode", "ModeName", "MediaName", "Printer", "PrinterName"}
    simplified = {}
    for k, v in out.items():
        vals = list(dict.fromkeys(v))  # Reihenfolge erhalten, exakte Duplikate raus
        if k in identity_fields and len(vals) > 1:
            non_numeric = [x for x in vals if not re.fullmatch(r"-?\d+(\.\d+)?", x)]
            if non_numeric:
                vals = non_numeric
        simplified[k] = vals[0] if len(vals) == 1 else vals
    return simplified


def _parse_spectrum_points(ink_el, color_name):
    """Liest alle <Spectrum Value="..">...</Spectrum>-Messpunkte eines Ink-Blocks
    und wandelt sie ueber CIE 1931 2Grad / D50 in Lab um."""
    if not HAVE_COLOUR:
        return []

    cmfs = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"]
    illuminant = colour.SDS_ILLUMINANTS["D50"]
    D50_xy = colour.CCS_ILLUMINANTS["CIE 1931 2 Degree Standard Observer"]["D50"]

    points = []
    meas = ink_el.find("Measurements")
    if meas is None:
        return points
    for spec in meas.findall("Spectrum"):
        val = spec.get("Value")
        if val is None:
            continue
        refl = {}
        for v_el in spec.findall("Value"):
            nm = v_el.get("nm")
            if nm is None or v_el.text is None:
                continue
            refl[nm] = float(v_el.text)
        if len(refl) < 30:  # unvollstaendiger Punkt -> ueberspringen
            continue
        try:
            sd = colour.SpectralDistribution(refl, name="sd")
            XYZ = colour.sd_to_XYZ(sd, cmfs, illuminant)
            Lab = colour.XYZ_to_Lab(XYZ / 100.0, illuminant=D50_xy)
            points.append((float(val), float(Lab[0]), float(Lab[1]), float(Lab[2])))
        except Exception:
            continue
    points.sort(key=lambda p: p[0])
    return points


def _parse_tonal(el):
    """<TonalCorrection>: Knoten X (Eingang) / Y (Ausgang) als Anteile 0-1 -> [(in %, out %), ...]."""
    pts = []
    for node in el.findall("Node"):
        try:
            pts.append((float(node.get("X")) * 100.0, float(node.get("Y")) * 100.0))
        except (TypeError, ValueError):
            pass
    return sorted(pts)


def _tonal_active(pts):
    return bool(pts) and any(abs(y - x) > 0.05 for x, y in pts)


def tonal_corrections(cal):
    """Aktive Dot-Gain-Korrekturen einer PMM: Name -> [(in %, out %), ...] (Master zuerst, dann
    Kanaele in Tintenreihenfolge). Lineare Kurven (Ausgang = Eingang) und fehlende Bloecke fehlen."""
    out = {}
    if cal is None:
        return out
    if _tonal_active(getattr(cal, "master_tonal", None)):
        out["Master"] = list(cal.master_tonal)
    names = [n for n in CANONICAL_INK_ORDER if n in cal.colors] + \
            [n for n in cal.colors if n not in CANONICAL_INK_ORDER]
    for n in names:
        pts = getattr(cal.colors[n], "tonal", None)
        if _tonal_active(pts):
            out[n] = list(pts)
    return out


def tonal_inner_text(pts, sep="  "):
    """Stuetzpunkte ohne die Eckpunkte (0,0) und (100,100) als Text, z. B. '20→21,5  40→42'."""
    def f(v):
        t = f"{v:.1f}".rstrip("0").rstrip(".")
        return t.replace(".", ",")
    inner = [(x, y) for x, y in pts if not (abs(x) < 1e-6 and abs(y) < 1e-6)
             and not (abs(x - 100) < 1e-6 and abs(y - 100) < 1e-6)]
    return sep.join(f"{f(x)}→{f(y)}" for x, y in inner)


def parse_calibration_xml(xml_bytes):
    root = ET.fromstring(xml_bytes)
    cal = PMMCalibration()

    # generische Kopfdaten (alles ausserhalb von <Linearization>)
    cal.header_fields = _collect_leaf_text(root)

    # Tintennamen aus RIPSetup/InkSet o.ae. (Type="Process" Attribute wie beobachtet)
    inks = []
    for ink_el in root.iter():
        if _local(ink_el.tag) == "Ink" and ink_el.get("Type") == "Process":
            n = ink_el.get("Name")
            if n and n not in inks:
                inks.append(n)
    cal.inks = inks

    # Linearization-Block
    lin_el = None
    for el in root.iter():
        if _local(el.tag) == "Linearization":
            lin_el = el
            break

    # TotalInkLimit steckt in <Linearization><Settings>, wird also vom generischen
    # Header-Collector (der Linearization bewusst ausklammert) nie gefunden -
    # deshalb hier gezielt separat auslesen.
    if lin_el is not None:
        lin_settings = lin_el.find("Settings")
        if lin_settings is not None:
            for tc_el in lin_settings.findall("TonalCorrection"):
                if (tc_el.get("Name") or "Master") == "Master":
                    cal.master_tonal = _parse_tonal(tc_el)
            til = lin_settings.find("TotalInkLimit")
            if til is not None and til.text:
                try:
                    cal.total_ink_limit = float(til.text)
                except ValueError:
                    pass

    # GamutVolume ist ein Top-Level-Tag direkt nach </Linearization> - PrintFactorys
    # eigene Gamut-Kennzahl. Andere Berechnungsgrundlage als unser Convex-Hull-
    # Volumen aus der A2B0-LUT, daher separat ausweisen statt zu vermischen.
    for el in root.iter():
        if _local(el.tag) == "GamutVolume" and el.text:
            try:
                cal.gamut_volume = float(el.text)
            except ValueError:
                pass
            break

    # ProfileGroup (echtes Druckermodell), Creation/Modification (Kalibrierungsdatum) -
    # einfache Top-Level-Tags, ein Vorkommen genuegt.
    for tag_name, attr in (("ProfileGroup", "profile_group"),
                           ("Creation", "creation"),
                           ("Modification", "modification")):
        for el in root.iter():
            if _local(el.tag) == tag_name and el.text:
                setattr(cal, attr, el.text.strip())
                break

    # DriverSettings: flache Liste generischer Treiber-Einstellungen (Quality,
    # Screen, Contrast, DensityAdjust* je Kanal, Drytimepp, ...). Unterscheidet
    # sich je nach RIP/Drucker (Roland vs. Epson), daher bewusst generisch als
    # Tag->Text-Dict statt einzeln hart codierter Felder.
    for el in root.iter():
        if _local(el.tag) == "DriverSettings":
            for child in el:
                if list(child):
                    continue  # verschachtelte Bloecke ueberspringen, nur Blaetter
                text = (child.text or "").strip()
                if text:
                    cal.driver_settings[_local(child.tag)] = text
            break

    # Spot-Color-Einstellungen: Top-Level-Tags direkt unter <PrinterCalibration>
    # (Smoothing, SpotBlackStart, SpotBlackMax, SpotStepGradation, SpotCleaning, ...).
    # Generisch ueber das Namensmuster gelesen, damit auch kuenftige Spot*-Tags
    # (z.B. SpotCleaning, in aelteren PMMs nicht vorhanden) ohne Codeaenderung auftauchen.
    for child in root:
        name = _local(child.tag)
        if (name == "Smoothing" or name.startswith("Spot")) and not list(child):
            text = (child.text or "").strip()
            if text:
                cal.spot_settings[name] = text

    # Profile/Varianten (<Profiles>): Visual Match, EcoSave, Perceptual, ... mit
    # Intent, DeviceLinkType, BlackGeneration, InkLimit usw.
    for profs_el in root.iter():
        if _local(profs_el.tag) != "Profiles":
            continue
        for prof_el in profs_el:
            if _local(prof_el.tag) != "Profile":
                continue
            v = {"Name": prof_el.get("Name") or "?"}
            eng = prof_el.find("Engine")
            if eng is not None and eng.text:
                v["Engine"] = eng.text.strip()
            st_el = prof_el.find("Settings")
            if st_el is not None:
                for ch in st_el:
                    if not list(ch) and (ch.text or "").strip():
                        v[_local(ch.tag)] = ch.text.strip()
            pi = prof_el.find("PrinterICC")
            if pi is not None and (pi.text or "").strip():
                v["PrinterICC"] = pi.text.strip()
            cal.variants.append(v)
        break

    # Tunings: dokumentiert, gegen welches Referenzprofil ein DeviceLink (z.B.
    # 'EcoSave') normalisiert wurde, inkl. MD5-Hash der damals verwendeten
    # Referenzdatei - ermoeglicht spaeter einen Abgleich mit einem mitgebrachten
    # Referenzprofil.
    for tunings_el in root.iter():
        if _local(tunings_el.tag) != "Tunings":
            continue
        for tuning_el in tunings_el:
            if _local(tuning_el.tag) != "Tuning":
                continue
            ti = TuningInfo(
                tuning_id=tuning_el.get("ID"),
                modification=tuning_el.get("Modification"),
            )
            norm_el = tuning_el.find("Normalization")
            if norm_el is not None:
                ti.normalization_md5 = norm_el.get("MD5")
                ti.normalization_space = norm_el.get("Space")
                ti.normalization_name = (norm_el.text or "").strip() or None
            dl_el = tuning_el.find("DeviceLink")
            if dl_el is not None:
                ti.devicelink_filename = (dl_el.text or "").strip() or None
            gc_el = tuning_el.find("GrayCorrection")
            if gc_el is not None:
                ti.gray_correction = (gc_el.text or "").strip() or None
            cal.tunings.append(ti)

    if lin_el is not None:
        for color_el in lin_el.iter():
            if _local(color_el.tag) != "Color":
                continue
            name = color_el.get("Name")
            if not name:
                continue
            cl = ColorLinearization(name=name)

            settings = color_el.find("Settings")
            if settings is not None:
                lb = settings.find("LinearizeBy")
                if lb is not None:
                    cl.linearize_by = lb.text
                mt = settings.find("MixType")
                if mt is not None:
                    cl.mix_type = mt.text
                tgt = settings.find("Target")
                if tgt is not None:
                    try:
                        cl.target_lab = (
                            float(tgt.get("CIELab_L")),
                            float(tgt.get("CIELab_a")),
                            float(tgt.get("CIELab_b")),
                        )
                    except (TypeError, ValueError):
                        pass
                mis = settings.find("MaxInkVolumeStart")
                if mis is not None:
                    try:
                        cl.max_ink_start = float(mis.text)
                    except (TypeError, ValueError):
                        pass
                mie = settings.find("MaxInkVolumeEnd")
                if mie is not None:
                    try:
                        cl.max_ink_end = float(mie.text)
                    except (TypeError, ValueError):
                        pass
                dis = settings.find("DarkInkStart")
                if dis is not None:
                    try:
                        cl.dark_ink_start = float(dis.text)
                    except (TypeError, ValueError):
                        pass
                for tc_el in settings.findall("TonalCorrection"):
                    cl.tonal = _parse_tonal(tc_el)
                tc = settings.find("TargetCurve")
                if tc is not None:
                    for node in tc.findall("Node"):
                        try:
                            cl.target_curve.append(
                                (float(node.get("X")), float(node.get("Y")))
                            )
                        except (TypeError, ValueError):
                            pass

            # Alle Ink-Bloecke innerhalb dieses Farbkanals erfassen (nicht nur den
            # mit gleichem Namen) - bei Light/Heavy-Tintensystemen (z.B. Epson mit
            # Light Cyan) steckt die helle Variante als zweiter <Ink>-Block im
            # selben <Color>-Element und hat einen eigenen <Clip>-Saettigungswert.
            inkset = color_el.find("InkSet")
            if inkset is not None:
                for ink_el in inkset.findall("Ink"):
                    ink_name = ink_el.get("Name")
                    if not ink_name:
                        continue
                    clip_el = ink_el.find("Clip")
                    clip_val = None
                    if clip_el is not None and clip_el.text:
                        try:
                            clip_val = float(clip_el.text)
                        except ValueError:
                            pass
                    sub = SubInk(name=ink_name, clip=clip_val,
                                 ink_points=_parse_spectrum_points(ink_el, ink_name),
                                 result_end=_result_curve_end(ink_el))
                    cl.sub_inks.append(sub)
                    if ink_name == name:
                        cl.ink_points = sub.ink_points
                        cl.clip = clip_val

            cal.colors[name] = cl

    return cal


def _result_curve_end(ink_el):
    """Y-Wert (in %) der <ResultCurve> am Ende (groesstes X, normal X=1) - die Tintenmenge,
    die PrintFactory bei 100 % Eingabe tatsaechlich druckt. Entspricht dem 'Ink clip' im
    PrintFactory Calibrator (geprueft an mehreren PMMs)."""
    rc = ink_el.find("ResultCurve")
    if rc is None:
        return None
    best = None
    for node in rc.findall("Node"):
        try:
            x, y = float(node.get("X")), float(node.get("Y"))
        except (TypeError, ValueError):
            continue
        if best is None or x >= best[0]:
            best = (x, y)
    return None if best is None else best[1] * 100.0


# ---------------------------------------------------------------------------
# 3. ICC-Profile parsen (Header, Tags, mft2-LUTs)
# ---------------------------------------------------------------------------

@dataclass
class ICCProfile:
    filename: str
    profile_class: str = None
    color_space: str = None
    pcs: str = None
    created: str = None
    creator: str = None
    description: str = None
    copyright: str = None
    white_xyz: tuple = None
    black_xyz: tuple = None
    rendering_intent: int = None
    tags: dict = field(default_factory=dict)          # sig -> (offset, size)
    raw: bytes = None
    # abgeleitete Werte
    white_lab: tuple = None
    black_lab: tuple = None
    gamut_hull_volume: float = None
    gamut_points_lab: np.ndarray = None
    channel_names: list = field(default_factory=list)
    a2b0_in_ch: int = None   # Eingangskanaele der A2B0-LUT (z.B. 6 bei 6CLR)
    a2b0_grid: int = None    # Gitterpunkte je Kanal (z.B. 6) - Voraussetzung fuer den
                             # Knoten-fuer-Knoten-Vergleich zweier Profile
    a2b0_lab: np.ndarray = None  # nur bei <=4 Eingangskanaelen: Lab-Gitter (grid^n x 3), fuer die
                                  # Verdichtung der Kontur (siehe _dense_gamut_points)
    tac_limit: float = None  # TotalInkLimit der PMM als Anteil (1.8 = 180 %), nur fuer die 3D-Darstellung (ab 2.8.0)
    gamt: dict = None  # geparstes 'gamt'-Tag (ICC Gamut Boundary), falls vorhanden
                        # und wohlgeformt - {"grid": int, "clut": np.ndarray[grid^3]}


def _read_icc_header_and_tags(data):
    info = {}
    info["size"] = struct.unpack(">I", data[0:4])[0]
    info["version"] = data[8:12].hex()
    info["class"] = data[12:16].decode("ascii", errors="replace").strip()
    info["colorspace"] = data[16:20].decode("ascii", errors="replace").strip()
    info["pcs"] = data[20:24].decode("ascii", errors="replace").strip()
    y, mo, d, h, mi, s = struct.unpack(">HHHHHH", data[24:36])
    info["created"] = f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d}"
    info["rendering_intent"] = struct.unpack(">I", data[64:68])[0]
    info["creator"] = data[80:84].decode("ascii", errors="replace").strip()

    tag_count = struct.unpack(">I", data[128:132])[0]
    tags = {}
    for i in range(tag_count):
        off = 132 + i * 12
        sig = data[off:off + 4].decode("ascii", errors="replace")
        toff, tsize = struct.unpack(">II", data[off + 4:off + 12])
        tags[sig] = (toff, tsize)
    info["tags"] = tags
    return info


def _read_text_tag(data, tags, sig):
    if sig not in tags:
        return None
    off, size = tags[sig]
    ttype = data[off:off + 4].decode("ascii", errors="replace")
    try:
        if ttype == "desc":
            n = struct.unpack(">I", data[off + 8:off + 12])[0]
            return data[off + 12:off + 12 + n].decode("ascii", errors="replace").rstrip("\x00")
        elif ttype == "text":
            return data[off + 8:off + size].decode("ascii", errors="replace").rstrip("\x00")
        elif ttype == "mluc":
            num_recs = struct.unpack(">I", data[off + 8:off + 12])[0]
            rec_size = struct.unpack(">I", data[off + 12:off + 16])[0]
            if num_recs == 0:
                return None
            rbase = off + 16
            length = struct.unpack(">I", data[rbase + 4:rbase + 8])[0]
            rec_off = struct.unpack(">I", data[rbase + 8:rbase + 12])[0]
            txt = data[off + rec_off:off + rec_off + length].decode("utf-16-be", errors="replace")
            return txt
    except Exception:
        return None
    return None


def _read_xyz_tag(data, tags, sig):
    if sig not in tags:
        return None
    off, size = tags[sig]
    try:
        x, y, z = struct.unpack(">iii", data[off + 8:off + 20])
        return tuple(v / 65536.0 for v in (x, y, z))
    except Exception:
        return None


def _xyz_to_lab(X, Y, Z, Xn=0.9642, Yn=1.0, Zn=0.8249):
    def f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t + 16.0 / 116.0)
    fx, fy, fz = f(X / Xn), f(Y / Yn), f(Z / Zn)
    L = 116 * fy - 16
    a = 500 * (fx - fy)
    b = 200 * (fy - fz)
    return (L, a, b)


def _parse_mft2(data, tags, sig):
    """Parst ein lut16Type-Tag (mft2) -> (in_ch, out_ch, grid, clut[Lab-dekodiert], channel_names_unknown)."""
    if sig not in tags:
        return None
    off, size = tags[sig]
    ttype = data[off:off + 4].decode("ascii", errors="replace")
    if ttype != "mft2":
        return None
    in_ch = data[off + 8]
    out_ch = data[off + 9]
    grid = data[off + 10]
    n_in = struct.unpack(">H", data[off + 48:off + 50])[0]
    n_out = struct.unpack(">H", data[off + 50:off + 52])[0]
    p = off + 52
    p += in_ch * n_in * 2  # Input-Kurven ueberspringen (fuer Grid-Eckpunkte irrelevant)
    clut_count = grid ** in_ch
    clut_bytes = data[p:p + clut_count * out_ch * 2]
    if len(clut_bytes) < clut_count * out_ch * 2:
        return None
    clut = np.frombuffer(clut_bytes, dtype=">u2").reshape(*([grid] * in_ch), out_ch).astype(np.float64)
    # ICC v2 LUT-Lab-Encoding: L 0..100 -> 0..65280 ; a,b -128..127 -> 0..65280
    L = clut[..., 0] / 65280.0 * 100.0
    a = clut[..., 1] / 65280.0 * 255.0 - 128.0
    b = clut[..., 2] / 65280.0 * 255.0 - 128.0
    return {"in_ch": in_ch, "out_ch": out_ch, "grid": grid, "L": L, "a": a, "b": b}


def _parse_gamt_tag(data, tags):
    """Parst das 'gamt'-Tag (ICC Gamut Boundary, Typ mft2/lut16) - anders als
    A2B0 ist hier Lab der INPUT (3 Kanaele) und der Output ein einzelner Wert,
    der abbildet, wie weit ein Lab-Punkt ausserhalb des Gamuts liegt (klein =
    innerhalb, gross = weit ausserhalb). Deutlich feiner aufgeloest als A2B0
    (haeufig 33 statt 6 Gitterstufen) und vermutlich die Datengrundlage fuer
    PrintFactorys eigenes Gamut-Diagramm. Gibt None zurueck, wenn das Tag
    fehlt oder eine nicht unterstuetzte (nicht-identische) Inputkurve hat -
    dann greift der Aufrufer auf die A2B0-basierte Kontur zurueck."""
    if "gamt" not in tags:
        return None
    off, size = tags["gamt"]
    ttype = data[off:off + 4].decode("ascii", errors="replace")
    if ttype != "mft2":
        return None
    in_ch = data[off + 8]
    out_ch = data[off + 9]
    grid = data[off + 10]
    if in_ch != 3 or out_ch != 1 or grid < 2:
        return None
    n_in = struct.unpack(">H", data[off + 48:off + 50])[0]
    n_out = struct.unpack(">H", data[off + 50:off + 52])[0]
    p = off + 52
    in_tables = np.frombuffer(data[p:p + in_ch * n_in * 2], dtype=">u2").reshape(in_ch, n_in)
    # Nur die haeufig beobachtete einfache Identitaets-Inputkurve (2 Stuetzstellen
    # 0->0, 65535->65535) unterstuetzen - alles andere (z.B. degenerierte
    # 1-Punkt-Kurven, wie sie in manchen extern erzeugten ICCs vorkommen) ist
    # nicht zuverlaessig auswertbar, daher lieber sauber abbrechen als raten.
    if not (n_in == 2 and np.array_equal(in_tables[0], [0, 65535])
            and np.array_equal(in_tables[1], [0, 65535]) and np.array_equal(in_tables[2], [0, 65535])):
        return None
    p += in_ch * n_in * 2
    clut_bytes = data[p:p + grid ** 3 * 2]
    if len(clut_bytes) < grid ** 3 * 2:
        return None
    clut = np.frombuffer(clut_bytes, dtype=">u2").reshape(grid, grid, grid).astype(np.float64)
    return {"grid": grid, "clut": clut}


def _gamt_interpolate(gamt, L, a, b):
    """Trilineare Interpolation im gamt-Gitter fuer beliebige (L*,a*,b*)-Punkte
    (nicht nur Gitterknoten). Encoding wie ICC-Standard-Lab fuer LUT-Input:
    L 0..100 -> 0..65535, a*/b* -128..127 -> 0..65535."""
    grid, clut = gamt["grid"], gamt["clut"]
    fl = np.clip(np.asarray(L) / 100.0, 0, 1) * (grid - 1)
    fa = np.clip((np.asarray(a) + 128.0) / 255.0, 0, 1) * (grid - 1)
    fb = np.clip((np.asarray(b) + 128.0) / 255.0, 0, 1) * (grid - 1)
    l0 = np.floor(fl).astype(int); l1 = np.minimum(l0 + 1, grid - 1)
    a0 = np.floor(fa).astype(int); a1 = np.minimum(a0 + 1, grid - 1)
    b0 = np.floor(fb).astype(int); b1 = np.minimum(b0 + 1, grid - 1)
    dl, da, db = fl - l0, fa - a0, fb - b0
    val = np.zeros_like(fl, dtype=np.float64) if fl.ndim else 0.0
    for li, lw in ((l0, 1 - dl), (l1, dl)):
        for ai, aw in ((a0, 1 - da), (a1, da)):
            for bi, bw in ((b0, 1 - db), (b1, db)):
                val = val + clut[li, ai, bi] * lw * aw * bw
    return val


# Schwellenwert, ab dem ein gamt-Wert als "ausserhalb des Gamuts" gilt. Empirisch
# kalibriert: an echten, gemessenen Solid-Punkten mehrerer Kanaele liegen die
# gamt-Werte zwischen ca. 1.300 und 12.000 (deutlich unter "tief innen" ~100-300
# und weit unter "klar ausserhalb" >40.000) - 10.000 liegt im oberen Bereich
# dieser Streuung und damit tendenziell grosszuegig, aehnlich wie PrintFactorys
# eigene, generoesere Gamut-Darstellung.
GAMT_BOUNDARY_THRESHOLD = 10000.0


def _gamt_contour_points(gamt, sectors=144, l_target=None, threshold=GAMT_BOUNDARY_THRESHOLD,
                          l_scan_steps=25, c_max=200.0, bisect_iters=10):
    """Liefert die Gamut-Kontur (Liste von (a*,b*)-Punkten, ein Punkt je
    Hue-Sektor) direkt aus dem gamt-Tag statt aus einer Punktwolke - per
    Bisektion entlang jeder Hue-Richtung wird die Chroma gesucht, bei der der
    gamt-Wert die Schwelle ueberschreitet. Mit l_target: Kontur bei genau
    dieser Helligkeit (Iso-Helligkeitsschnitt, kein Toleranzband noetig, da
    die Interpolation kontinuierlich ist). Ohne l_target: Huelle ueber alle
    Helligkeiten (wie beim A2B0-basierten Gesamt-Chart)."""
    l_values = [l_target] if l_target is not None else list(np.linspace(2, 98, l_scan_steps))
    step = 360.0 / sectors
    pts = []
    for i in range(sectors):
        hue_deg = (i + 0.5) * step
        hue_rad = np.radians(hue_deg)
        ca, cb = np.cos(hue_rad), np.sin(hue_rad)
        best_c = 0.0
        best_L = l_values[0]
        for L in l_values:
            lo, hi = 0.0, c_max
            # falls schon bei c_max innerhalb (sehr grosser/offener Gamut in
            # diese Richtung) - c_max als Ergebnis nehmen, kein Fehler
            if _gamt_interpolate(gamt, L, ca * hi, cb * hi) < threshold:
                c = hi
            else:
                for _ in range(bisect_iters):
                    mid = (lo + hi) / 2.0
                    val = _gamt_interpolate(gamt, L, ca * mid, cb * mid)
                    if val < threshold:
                        lo = mid
                    else:
                        hi = mid
                c = lo
            if c > best_c:
                best_c = c
                best_L = L
        pts.append((ca * best_c, cb * best_c))
    return pts


def parse_icc(filename, data):
    prof = ICCProfile(filename=filename, raw=data)
    hdr = _read_icc_header_and_tags(data)
    prof.profile_class = hdr["class"]
    prof.color_space = hdr["colorspace"]
    prof.pcs = hdr["pcs"]
    prof.created = hdr["created"]
    prof.creator = hdr["creator"]
    prof.rendering_intent = hdr["rendering_intent"]
    prof.tags = hdr["tags"]

    prof.description = _read_text_tag(data, prof.tags, "desc")
    prof.copyright = _read_text_tag(data, prof.tags, "cprt")

    wtpt = _read_xyz_tag(data, prof.tags, "wtpt")
    if wtpt:
        prof.white_xyz = wtpt
        prof.white_lab = _xyz_to_lab(*wtpt)
    bkpt = _read_xyz_tag(data, prof.tags, "bkpt")
    if bkpt:
        prof.black_xyz = bkpt
        prof.black_lab = _xyz_to_lab(*bkpt)

    # Gamut aus A2B0 (Device->Lab) berechnen, falls vorhanden und Klasse "prtr"
    if prof.profile_class == "prtr" and "A2B0" in prof.tags and HAVE_SCIPY:
        lut = _parse_mft2(data, prof.tags, "A2B0")
        if lut is not None:
            pts = np.stack([lut["L"].ravel(), lut["a"].ravel(), lut["b"].ravel()], axis=1)
            prof.gamut_points_lab = pts
            prof.a2b0_in_ch = lut["in_ch"]
            prof.a2b0_grid = lut["grid"]
            if lut["in_ch"] <= 4:
                prof.a2b0_lab = np.stack([lut["L"], lut["a"], lut["b"]], axis=-1)
            try:
                hull = ConvexHull(pts)
                prof.gamut_hull_volume = float(hull.volume)
            except Exception:
                prof.gamut_hull_volume = None

    # gamt-Tag (falls vorhanden und wohlgeformt) - feiner aufgeloeste
    # Gamut-Grenze, wird von den Chart-Funktionen bevorzugt genutzt, wenn
    # verfuegbar (siehe chart_gamut_contour/chart_gamut_lightness_slices).
    prof.gamt = _parse_gamt_tag(data, prof.tags)

    return prof


def load_reference_icc(path):
    """Laedt ein eigenstaendiges Referenz-ICC-Profil (z.B. ISOcoated_v2_eci.icc)
    von der Festplatte - eine vom Nutzer separat bereitgestellte Datei, keine
    aus einer PMM entpackte. Gamut wird wie bei jedem anderen 'prtr'-Profil aus
    A2B0 berechnet, damit es direkt vergleichbar im Gamut-Diagramm landet."""
    with open(path, "rb") as f:
        data = f.read()
    return parse_icc(os.path.basename(path), data)


# Eingebaute RGB-Standardfarbraeume als Referenz, ohne dass der Nutzer eine
# ICC-Datei mitbringen muss - Kurzname (fuer --reference-space) -> Name in
# colour.RGB_COLOURSPACES.
RGB_REFERENCE_SPACES = {
    "sRGB": "sRGB",
    "AdobeRGB": "Adobe RGB (1998)",
    "DisplayP3": "Display P3",
}

# Mitgelieferte echte ICC-Referenzprofile (CMYK/gemessene Daten lassen sich
# nicht wie RGB-Farbraeume aus Primaervalenzen berechnen) - Kurzname ->
# Dateiname, die Datei liegt im selben Ordner wie dieses Skript (bzw. im
# PyInstaller-Bundle, siehe _bundled_data_dir).
BUNDLED_REFERENCE_PROFILES = {
    "ISOcoated_v2": "ISOcoated_v2_eci.icc",
}


def _bundled_data_dir():
    """Ordner, in dem mitgelieferte Zusatzdateien (z.B. Referenz-ICCs) liegen -
    normalerweise neben dem Skript, bei einer mit PyInstaller --onefile
    gebauten exe stattdessen der temporaere Entpack-Ordner (sys._MEIPASS)."""
    if hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def load_bundled_reference(space_key):
    """Laedt ein mitgeliefertes Referenz-ICC-Profil (z.B. ISOcoated v2) anhand
    seines Kurznamens. Wirft FileNotFoundError mit verstaendlicher Meldung,
    falls die Datei fehlt (z.B. bei einem eigenen Build ohne die Zusatzdatei)."""
    filename = BUNDLED_REFERENCE_PROFILES.get(space_key)
    if filename is None:
        raise ValueError(f"Unbekanntes mitgeliefertes Referenzprofil '{space_key}'.")
    path = os.path.join(_bundled_data_dir(), filename)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Mitgeliefertes Referenzprofil '{filename}' nicht gefunden "
                                 f"(erwartet unter '{path}') - liegt die Datei neben dem Skript?")
    return load_reference_icc(path)


def load_reference_rgb_space(space_key, grid=120):
    """Baut ein Referenz-'Profil' (gleiche Form wie ICCProfile, insbesondere
    .gamut_points_lab) fuer einen eingebauten RGB-Standardfarbraum - berechnet
    direkt aus den genormten Primaervalenzen via colour-science, ganz ohne
    ICC-Datei. Dazu wird die Oberflaeche des RGB-Wuerfels (0..1 je Kanal)
    abgetastet und nach Lab umgerechnet; das reicht, um denselben Hue-Sektor-
    Konturalgorithmus wie bei echten ICC-Profilen zu verwenden."""
    if not HAVE_COLOUR:
        raise RuntimeError("Paket 'colour-science' fehlt - RGB-Referenzfarbraeume "
                            "koennen nicht berechnet werden.")
    cs_name = RGB_REFERENCE_SPACES.get(space_key)
    if cs_name is None:
        raise ValueError(f"Unbekannter RGB-Farbraum '{space_key}'. Verfuegbar: "
                          f"{', '.join(RGB_REFERENCE_SPACES)}")
    cs = colour.RGB_COLOURSPACES[cs_name]

    lin = np.linspace(0.0, 1.0, grid)
    ga, gb = np.meshgrid(lin, lin)
    ones, zeros = np.ones_like(ga), np.zeros_like(ga)
    faces = [
        np.stack([zeros, ga, gb], axis=-1), np.stack([ones, ga, gb], axis=-1),
        np.stack([ga, zeros, gb], axis=-1), np.stack([ga, ones, gb], axis=-1),
        np.stack([ga, gb, zeros], axis=-1), np.stack([ga, gb, ones], axis=-1),
    ]
    rgb_pts = np.concatenate([f.reshape(-1, 3) for f in faces], axis=0)
    # Wichtig: Lab im ICC-PCS (D50) rechnen, damit die Kontur mit den
    # D50-basierten Druckerprofilen vergleichbar ist (Bradford-Adaption von
    # D65 nach D50). Dichtes Raster (grid=120 -> ~86k Punkte): bei den
    # L*-Schnitten liegen sonst nur wenige Oberflaechenpunkte im Toleranzband,
    # viele Hue-Sektoren bleiben leer und die Kontur wird falsch.
    d50 = colour.CCS_ILLUMINANTS["CIE 1931 2 Degree Standard Observer"]["D50"]
    XYZ = colour.RGB_to_XYZ(rgb_pts, cs, illuminant=d50,
                            chromatic_adaptation_transform="Bradford")
    Lab = colour.XYZ_to_Lab(XYZ, illuminant=d50)

    prof = ICCProfile(filename=f"{cs_name} (Standard)", raw=None)
    prof.profile_class = "prtr"
    prof.description = f"{cs_name} (eingebauter Referenzfarbraum)"
    prof.gamut_points_lab = Lab
    white_Lab = colour.XYZ_to_Lab(
        colour.RGB_to_XYZ(np.array([1.0, 1.0, 1.0]), cs, illuminant=d50,
                          chromatic_adaptation_transform="Bradford"), illuminant=d50)
    black_Lab = colour.XYZ_to_Lab(
        colour.RGB_to_XYZ(np.array([0.0, 0.0, 0.0]), cs, illuminant=d50,
                          chromatic_adaptation_transform="Bradford"), illuminant=d50)
    prof.white_lab = tuple(white_Lab)
    prof.black_lab = tuple(black_Lab)
    if HAVE_SCIPY:
        try:
            prof.gamut_hull_volume = float(ConvexHull(Lab).volume)
        except Exception:
            prof.gamut_hull_volume = None
    return prof


_REFERENCE_CACHE = {}


def _resolve_reference(reference_path=None, reference_space=None):
    """Wie _resolve_reference_uncached, aber mit Cache (GUI: Analyse, 3D-Ansicht
    und Report nutzen dieselbe Referenz, ohne sie neu zu berechnen)."""
    key = (reference_path, reference_space)
    if key not in _REFERENCE_CACHE:
        res = _resolve_reference_uncached(reference_path, reference_space)
        if res[0] is None:
            return res
        _REFERENCE_CACHE[key] = res
    return _REFERENCE_CACHE[key]


def _resolve_reference_uncached(reference_path=None, reference_space=None):
    """Loest die Referenz fuer das Gamut-Diagramm auf - Prioritaet:
    1) --reference-space mit einem mitgelieferten echten ICC-Profil (z.B.
       ISOcoated_v2, siehe BUNDLED_REFERENCE_PROFILES)
    2) --reference-space mit einem eingebauten, aus Primaervalenzen
       berechneten RGB-Standardfarbraum (siehe RGB_REFERENCE_SPACES)
    3) --reference mit einer selbst mitgebrachten ICC-Datei
    Gibt (profil_oder_None, label_oder_None) zurueck; Fehler werden als
    Warnung ausgegeben, nicht geworfen, damit ein Report auch ohne
    funktionierende Referenz entsteht."""
    if reference_space:
        if reference_space in BUNDLED_REFERENCE_PROFILES:
            try:
                prof = load_bundled_reference(reference_space)
                return prof, reference_space.replace("_", " ")
            except Exception as e:
                print(f"  [Warnung] Mitgeliefertes Referenzprofil '{reference_space}' konnte "
                      f"nicht geladen werden: {e}", file=sys.stderr)
                return None, None
        try:
            prof = load_reference_rgb_space(reference_space)
            return prof, RGB_REFERENCE_SPACES.get(reference_space, reference_space)
        except Exception as e:
            print(f"  [Warnung] RGB-Referenzfarbraum '{reference_space}' konnte nicht "
                  f"berechnet werden: {e}", file=sys.stderr)
            return None, None
    if reference_path:
        try:
            return load_reference_icc(reference_path), os.path.basename(reference_path)
        except Exception as e:
            print(f"  [Warnung] Referenzprofil '{reference_path}' konnte nicht "
                  f"geladen werden: {e}", file=sys.stderr)
            return None, None
    return None, None


def missing_targetcurve_warning(linearize_by, target_curve):
    """True, wenn ein SCTV-linearisierter Kanal (LinearizeBy 'ISO 20654 SCTV')
    kein <TargetCurve>-Tag hat. Bei anderen Linearisierungsmethoden (z.B.
    CIELab Lightness bei Black, CIELab Distance bei Yellow) fehlt die
    TargetCurve erwartungsgemaess und ist kein Warnsignal. Empirisch bestaetigt
    (siehe PMM-Vergleich Magenta @50% ohne TargetCurve vs. @60% mit Cutback
    96.0%): PrintFactory scheint die TargetCurve nur ab einem gewissen
    Clip-Niveau zu schreiben - die genaue Schwelle ist nicht bekannt, daher
    bewusst einfache Regel ohne Grenzwert-Behandlung."""
    return linearize_by == "ISO 20654 SCTV" and not target_curve


def search_range_too_narrow(clip, max_ink_end, threshold_pct=2.0):
    """True, wenn der gefundene Saettigungspunkt (Clip) so nah am oberen Rand
    des konfigurierten Suchbereichs (MaxInkVolumeEnd) liegt, dass der Bereich
    vermutlich zu eng war, um die echte physikalische Saettigung zu erkennen -
    der Clip waere dann nur ein Abschneiden am Bereichsrand, kein tatsaechlich
    gemessenes Dichte-Plateau. Relevant fuer den Workflow 'erst mit weitem
    Bereich messen, dann mit Marge oberhalb des gefundenen Clips einschraenken'
    - zeigt an, wenn die gewaehlte Marge zu knapp war."""
    if clip is None or max_ink_end is None:
        return False
    return (max_ink_end - clip) <= threshold_pct


def chroma_max_info(ink_points, fold_threshold_pct=10.0, min_peak_chroma=15.0):
    """Ermittelt das Ink%, bei dem die Chroma (C*) ihr Maximum erreicht, sowie
    C* an diesem Punkt und C* am tatsaechlichen Saettigungspunkt (letzter
    gemessener Punkt). Zeigt 'Gamut-Faltung': manche Kanaele (v.a. haeufig
    Cyan) erreichen ihr Chroma-Maximum deutlich vor dem eigentlichen
    Saettigungspunkt und fallen danach leicht zurueck, waehrend Helligkeit/
    Tonwert weiter sinken - das erklaert, warum ein tonwertbasierter Cutback
    (SCTV-Linearisierung) und ein gamutbasierter Clip (z.B. PrintFactorys
    Ink-Clip-Dialog) bei genau diesen Kanaelen auseinanderlaufen koennen.
    'folds' ist nur dann True, wenn das Maximum um mehr als fold_threshold_pct
    Prozentpunkte vor dem Saettigungspunkt liegt, C* dort tatsaechlich (leicht)
    zurueckgegangen ist, UND die Chroma ueberhaupt nennenswert war (min_peak_chroma)
    - sonst wuerde z.B. Black faelschlich markiert, weil es beim Abdunkeln ganz
    normal (und erwuenscht) neutraler wird, also Richtung C*=0 laeuft."""
    if not ink_points:
        return None
    chromas = [(p[0], (p[2] ** 2 + p[3] ** 2) ** 0.5) for p in ink_points]
    peak_ink, peak_c = max(chromas, key=lambda x: x[1])
    final_ink, final_c = chromas[-1]
    folds = ((final_ink - peak_ink) > fold_threshold_pct and final_c < peak_c
             and peak_c >= min_peak_chroma)
    return {
        "peak_ink": peak_ink, "peak_chroma": peak_c,
        "final_ink": final_ink, "final_chroma": final_c,
        "folds": folds,
    }


def delta_e76(lab1, lab2):
    return float(np.sqrt(sum((a - b) ** 2 for a, b in zip(lab1, lab2))))

# ---------------------------------------------------------------------------
# 4. Text-Report (Konsole)
# ---------------------------------------------------------------------------

_DENSITY_ADJUST_PREFIX = "DensityAdjust"

# Reihenfolge/Auswahl der "allgemeinen" DriverSettings-Felder, die als Kontext
# angezeigt werden - variiert je nach RIP/Drucker, daher tolerant (nur zeigen,
# was tatsaechlich vorhanden ist).
_DRIVER_SETTINGS_GENERAL_KEYS = [
    "Quality", "Screen", "ScreenType", "Contrast", "Drytimepp",
    "Bidirectional", "Bi-direction", "CutLine", "Cut_after_print",
    "PapFeedOffset", "ScanSpeed", "FeedSpeed",
]


def _summarize_driver_settings(driver_settings):
    """Trennt die DriverSettings in (a) allgemeine Kontext-Werte und (b) die
    DensityAdjust*-Werte je Kanal, plus eine Warnliste fuer alle DensityAdjust-
    Werte ungleich 100% (= manuelle Dichte-Korrektur im Treiber, unabhaengig
    von Linearisierung/ICC-Profil)."""
    general = [(k, driver_settings[k]) for k in _DRIVER_SETTINGS_GENERAL_KEYS
               if k in driver_settings]
    density = []
    warnings = []
    for k, v in driver_settings.items():
        if k.startswith(_DENSITY_ADJUST_PREFIX):
            channel = k[len(_DENSITY_ADJUST_PREFIX):]
            density.append((channel, v))
            try:
                if abs(float(v) - 100.0) > 0.01:
                    warnings.append(f"{channel}: {v}%")
            except ValueError:
                pass
    return general, density, warnings


def diff_driver_settings(driver_settings_a, driver_settings_b):
    """Vergleicht ALLE DriverSettings-Felder zweier PMMs (nicht nur
    DensityAdjust) und gibt eine Liste (feld, wert_a, wert_b) fuer jedes Feld
    zurueck, das in mindestens einer der beiden Dateien vorkommt und
    unterschiedliche Werte hat (fehlt ein Feld auf einer Seite, gilt das als
    Unterschied, Wert dann None). Deckt z.B. Quality, Bi-direction, Screen,
    Contrast usw. ab - genau die Faelle, in denen ein Mode-Name manuell
    angelegt, das dahinterliegende Treiber-Setting aber nicht angepasst wurde."""
    keys = sorted(set(driver_settings_a) | set(driver_settings_b))
    diffs = []
    for k in keys:
        va = driver_settings_a.get(k)
        vb = driver_settings_b.get(k)
        if va != vb:
            diffs.append((k, va, vb))
    return diffs


# --- Spot-Settings, Profil-Varianten, Weisspunkt-dE, A2B0-Vergleich (ab 1.16) ---

VARIANT_COLUMNS = ["Intent", "DeviceLinkType", "BlackGeneration", "InkLimit", "MulticolorStart",
                   "BlackStart", "BlackMaximum", "BlackWidth", "ProfileSize", "InkType", "PrinterICC"]
_VARIANT_CONSTANT_KEYS = ["InkLimit", "MulticolorStart", "BlackStart", "BlackMaximum", "BlackWidth",
                          "BlackGeneration", "InkType", "ProfileSize", "PrinterICC"]


def _delta_e00(lab1, lab2):
    """CIEDE2000 (colour-science); ohne das Paket Rueckfall auf dE76.
    Akzeptiert einzelne Lab-Tripel oder Arrays (N,3)."""
    l1, l2 = np.asarray(lab1, dtype=float), np.asarray(lab2, dtype=float)
    if HAVE_COLOUR:
        try:
            return colour.delta_E(l1, l2, method="CIE 2000")
        except Exception:
            pass
    return np.sqrt(((l1 - l2) ** 2).sum(axis=-1))


def analyze_variants(variants):
    """Wertet die <Profiles>-Varianten einer PMM aus. Gibt (spalten, zeilen,
    hinweise, warnungen) zurueck. Hinweise sind normal (z.B. Varianten, die sich
    nur im Intent unterscheiden - bei PrintFactory ueblich), Warnungen nicht
    (z.B. unterschiedliches InkLimit oder identische Doppel-Varianten)."""
    if not variants:
        return [], [], [], []
    cols = [c for c in VARIANT_COLUMNS if any(c in v for v in variants)]
    rows = [[v["Name"]] + [v.get(c, "-") for c in cols] for v in variants]
    notes, warns = [], []
    groups = {}
    for v in variants:
        key = tuple(sorted((k, val) for k, val in v.items() if k not in ("Name", "Intent")))
        groups.setdefault(key, []).append(v)
    for members in groups.values():
        if len(members) > 1:
            names = ", ".join(m["Name"] if m["Name"] == m.get("Intent")
                              else f"{m['Name']} (Intent {m.get('Intent', '-')})" for m in members)
            notes.append(f"{names} unterscheiden sich nur im Intent - Einstellungen "
                         f"(InkLimit, Schwarzaufbau, DeviceLinkType usw.) sind identisch.")
    seen = {}
    for v in variants:
        key = tuple(sorted((k, val) for k, val in v.items() if k != "Name"))
        if key in seen:
            warns.append(f"'{v['Name']}' und '{seen[key]}' sind in allen Einstellungen identisch "
                         f"(auch im Intent).")
        else:
            seen[key] = v["Name"]
    for k in _VARIANT_CONSTANT_KEYS:
        vals = {}
        for v in variants:
            if k in v:
                vals.setdefault(v[k], []).append(v["Name"])
        if len(vals) > 1:
            parts = "; ".join(f"{val}: {', '.join(names)}" for val, names in vals.items())
            warns.append(f"{k} ist nicht in allen Varianten gleich ({parts}).")
    return cols, rows, notes, warns


def diff_variants(variants_a, variants_b):
    """Vergleicht die Varianten zweier PMMs (gleiche Namen): Liste (variante,
    feld, wert_a, wert_b) fuer jeden Unterschied; Varianten, die nur in einer
    Datei existieren, kommen als (name, '(Variante)', 'vorhanden', 'fehlt')."""
    a = {v["Name"]: v for v in variants_a}
    b = {v["Name"]: v for v in variants_b}
    diffs = []
    for name in list(a) + [n for n in b if n not in a]:
        if name not in b:
            diffs.append((name, "(Variante)", "vorhanden", "fehlt"))
        elif name not in a:
            diffs.append((name, "(Variante)", "fehlt", "vorhanden"))
        else:
            for k in sorted((set(a[name]) | set(b[name])) - {"Name"}):
                if a[name].get(k) != b[name].get(k):
                    diffs.append((name, k, a[name].get(k), b[name].get(k)))
    return diffs


def diff_spot_settings(spot_a, spot_b):
    return [(k, spot_a.get(k), spot_b.get(k))
            for k in sorted(set(spot_a) | set(spot_b)) if spot_a.get(k) != spot_b.get(k)]


def white_point_delta(prof, ref):
    """Weisspunkt (Medienweiss aus wtpt) eines Druckerprofils gegen den eines
    Referenz-ICC-Profils. Liefert dict mit dL/da/db/dE76/dE00 oder None, wenn
    eines der beiden keinen Weisspunkt hat bzw. die Referenz ein berechneter
    RGB-Farbraum ist (dessen 'Weiss' ist Displayweiss, kein Papierweiss)."""
    if prof is None or ref is None or prof.white_lab is None or ref.white_lab is None:
        return None
    if ref.raw is None:  # berechneter RGB-Referenzraum
        return None
    w, r = np.array(prof.white_lab, float), np.array(ref.white_lab, float)
    d = w - r
    return {"dL": d[0], "da": d[1], "db": d[2], "dE76": float(np.sqrt((d ** 2).sum())),
            "dE00": float(_delta_e00(w, r))}


def a2b0_compare(prof_a, prof_b):
    """Knoten-fuer-Knoten-Vergleich der A2B0-LUTs zweier Druckerprofile
    (Farbdifferenz dE2000 zwischen den Lab-Werten desselben Geraete-Gitterpunkts).
    Nur sinnvoll, wenn beide Profile dieselbe Kanalzahl und Gitterdichte haben
    (normalerweise bei gleichem Drucker/Tintensatz). Liefert dict oder
    {'error': text}. Hinweis: Knoten mit sehr hoher Tintensumme liegen ueber dem
    TotalInkLimit und sind real nicht druckbar - sie ziehen v.a. die dunkelsten
    L*-Baender; die helleren Baender sind praxisrelevanter."""
    if prof_a is None or prof_b is None or prof_a.gamut_points_lab is None \
            or prof_b.gamut_points_lab is None:
        return {"error": "mindestens ein Profil hat keine A2B0-LUT"}
    if (prof_a.a2b0_in_ch, prof_a.a2b0_grid) != (prof_b.a2b0_in_ch, prof_b.a2b0_grid):
        return {"error": f"A2B0-Gitter unterschiedlich ({prof_a.a2b0_in_ch} Kanaele / "
                         f"Raster {prof_a.a2b0_grid} vs. {prof_b.a2b0_in_ch} / {prof_b.a2b0_grid})"
                         f" - kein Knoten-Vergleich moeglich"}
    A, B = prof_a.gamut_points_lab, prof_b.gamut_points_lab
    if A.shape != B.shape:
        return {"error": "A2B0-LUTs haben unterschiedliche Groesse"}
    de = np.asarray(_delta_e00(A, B), dtype=float)
    n_ch, grid = prof_a.a2b0_in_ch, prof_a.a2b0_grid
    imax = int(np.argmax(de))
    idx = np.unravel_index(imax, [grid] * n_ch)
    max_node = [round(100.0 * i / (grid - 1)) for i in idx]
    bands = []
    for lo, hi in ((0, 20), (20, 40), (40, 60), (60, 80), (80, 100.01)):
        m = (A[:, 0] >= lo) & (A[:, 0] < hi)
        if m.any():
            bands.append({"band": f"L* {lo}-{min(hi, 100):.0f}", "n": int(m.sum()),
                          "mean": float(de[m].mean()), "p95": float(np.percentile(de[m], 95)),
                          "max": float(de[m].max())})
    return {"nodes": len(de), "mean": float(de.mean()), "median": float(np.median(de)),
            "p95": float(np.percentile(de, 95)), "max": float(de.max()),
            "max_node_percent": max_node, "in_ch": n_ch, "grid": grid, "bands": bands,
            "metric": "dE2000" if HAVE_COLOUR else "dE76"}


def _first_prtr(profiles):
    return next((p for p in profiles if p.profile_class == "prtr"), None)


def _fmt_lab(lab):
    if lab is None:
        return "-"
    return f"L*{lab[0]:.1f} a*{lab[1]:.1f} b*{lab[2]:.1f}"


def parse_measurement_target(text):
    """Liest die Kopfdaten einer CGATS-Messtarget-Datei (z.B. 'VISU Target.txt')
    - Anzahl Messfelder (NUMBER_OF_SETS), Messgeraet und Messfilter. Nur die
    Kopfzeilen werden angefasst, nicht die eigentlichen (oft sehr grossen)
    Messdaten."""
    result = {"fields": None, "instrument": None, "filter": None}
    m = re.search(r'NUMBER_OF_SETS\s+(\d+)', text)
    if m:
        result["fields"] = int(m.group(1))
    m = re.search(r'TARGET_INSTRUMENT\s+"([^"]*)"', text)
    if m:
        result["instrument"] = m.group(1)
    m = re.search(r'INSTRUMENT_FILTER\s+"([^"]*)"', text)
    if m:
        result["filter"] = m.group(1)
    return result


def load_pmm(path):
    pmm = PMMFile(path)
    if pmm.xml_bytes is None:
        raise ValueError(f"'{path}': keine PrinterCalibration.xml im Archiv gefunden.")
    cal = parse_calibration_xml(pmm.xml_bytes)
    icc_profiles = []
    for name, data in pmm.icc_files.items():
        try:
            icc_profiles.append(parse_icc(name, data))
        except Exception as e:
            print(f"  [Warnung] ICC '{name}' konnte nicht geparst werden: {e}", file=sys.stderr)
    if cal.total_ink_limit:
        for p in icc_profiles:
            if p.profile_class == "prtr":
                p.tac_limit = float(cal.total_ink_limit) / 100.0
    for name, data in pmm.other_files.items():
        if name.lower().endswith(".txt") and b"CGATS" in data[:50]:
            try:
                tgt = parse_measurement_target(data.decode("utf-8", errors="replace"))
                cal.target_fields = tgt["fields"]
                cal.target_instrument = tgt["instrument"]
                cal.target_filter = tgt["filter"]
            except Exception as e:
                print(f"  [Warnung] Messtarget '{name}' konnte nicht gelesen werden: {e}",
                      file=sys.stderr)
            break
    return pmm, cal, icc_profiles


def print_info(path, reference_path=None, reference_space=None):
    pmm, cal, icc_profiles = load_pmm(path)
    ref_prof, ref_label = _resolve_reference(reference_path, reference_space)

    print("=" * 70)
    print(f"PMM-Datei: {path}")
    print("=" * 70)
    print("\nEnthaltene Dateien:")
    print(pmm.summary_files())

    print("\n--- Kalibrierung ---")
    if cal.profile_group:
        print(f"  Druckermodell (ProfileGroup): {cal.profile_group}")
    if cal.inks:
        print(f"Tintensatz: {', '.join(cal.inks)}")
    if cal.total_ink_limit is not None:
        print(f"  TotalInkLimit (TAC-Obergrenze der Linearisierung): {cal.total_ink_limit:.0f}%")
    if cal.gamut_volume is not None:
        print(f"  GamutVolume (PrintFactory-eigene Kennzahl): {cal.gamut_volume:,.0f}")
    else:
        print("  GamutVolume (PrintFactory-eigene Kennzahl): nicht in der PMM vorhanden")
    if cal.creation or cal.modification:
        print(f"  Kalibrierung erstellt: {cal.creation or '-'}   "
              f"zuletzt geaendert: {cal.modification or '-'}")
    if cal.target_fields:
        instr = f", {cal.target_instrument}" if cal.target_instrument else ""
        filt = f" ({cal.target_filter})" if cal.target_filter else ""
        print(f"  Messtarget: {cal.target_fields} Felder{instr}{filt}")
    interesting_keys = [
        "Printer", "PrinterName", "Model", "Media", "MediaName", "Mode",
        "ModeName", "Resolution", "Passes", "ScanSpeed", "Bidirectional",
        "Screening",
    ]
    shown = False
    for k in interesting_keys:
        if k in cal.header_fields:
            v = cal.header_fields[k]
            print(f"  {k}: {v}")
            shown = True
            if k in ("Mode", "ModeName") and "Quality" in cal.driver_settings:
                print(f"    -> Quality-Rohwert im Treiber: {cal.driver_settings['Quality']} "
                      f"(unbestaetigter interner Code - vergleiche mit einem bekannten Modus, "
                      f"um Mode-Name-vs-tatsaechliche-Einstellung-Abweichungen zu erkennen)")
    if not shown:
        print("  (keine der ueblichen Kopf-Tags gefunden - siehe --dump-header fuer Rohdaten)")

    if cal.driver_settings:
        general, density, warnings = _summarize_driver_settings(cal.driver_settings)
        if general or density:
            print("\n--- Treiber-Einstellungen (DriverSettings) ---")
            for k, v in general:
                print(f"  {k}: {v}")
            if density:
                dstr = ", ".join(f"{c}: {v}%" for c, v in density)
                print(f"  Dichte-Anpassungen (DensityAdjust*): {dstr}")
            if warnings:
                print(f"  WARNUNG: Dichte-Anpassung ungleich 100% bei {', '.join(warnings)} - "
                      f"das verschiebt die Farbe zusaetzlich zur Linearisierung, unabhaengig "
                      f"vom ICC-Profil!")

    if cal.tunings:
        print("\n--- Tunings (DeviceLink-Normalisierung) ---")
        for t in cal.tunings:
            print(f"  {t.tuning_id}: normalisiert gegen '{t.normalization_name}' "
                  f"({t.normalization_space}), DeviceLink: {t.devicelink_filename}")
            if t.gray_correction:
                print(f"    GrayCorrection (manuelle Grau-/Neutralkorrektur): {t.gray_correction}")

    if cal.spot_settings:
        print("\n--- Spot-Color-Einstellungen ---")
        for k, v in cal.spot_settings.items():
            print(f"  {k}: {v}")
        if "SpotCleaning" not in cal.spot_settings:
            print("  (SpotCleaning ist in dieser PMM nicht gesetzt)")

    if cal.variants:
        cols, vrows, vnotes, vwarns = analyze_variants(cal.variants)
        print(f"\n--- Profile/Varianten ({len(cal.variants)}) ---")
        for r in vrows:
            print(f"  {r[0]}: " + ", ".join(f"{c}={val}" for c, val in zip(cols, r[1:])))
        for n in vnotes:
            print(f"  Hinweis: {n}")
        for w in vwarns:
            print(f"  WARNUNG: {w}")

    if cal.colors:
        print(f"\n--- Linearisierung ({len(cal.colors)} Farbkanaele) ---")
        if cal.inks and len(cal.inks) > len(cal.colors):
            light_inks = [i for i in cal.inks if i.replace(" ", "") not in
                          [c.replace(" ", "") for c in cal.colors]]
            if light_inks:
                print(f"  Hinweis: {', '.join(light_inks)} haben keinen eigenen "
                      f"Settings-Block, stecken aber als eigener <Ink>-Eintrag mit "
                      f"eigenem Saettigungspunkt (Clip) im jeweiligen Hauptkanal - "
                      f"siehe 'Saettigungspunkt' je Farbe unten.")
        for name, cl in cal.colors.items():
            print(f"\n  {name}:")
            print(f"    LinearizeBy: {cl.linearize_by}   MixType: {cl.mix_type}")
            print(f"    Target Lab: {_fmt_lab(cl.target_lab)}")
            print(f"    Such-Bereich (MaxInkVolumeStart/End): {cl.max_ink_start} - {cl.max_ink_end} %")
            if cl.dark_ink_start is not None:
                print(f"    DarkInkStart (Uebergang zur Light-Tinte beginnt hier): "
                      f"{cl.dark_ink_start:.0f}%")
            if cl.target_curve:
                cutback = cl.target_curve[-1][1] if len(cl.target_curve) > 1 else None
                if cutback is not None:
                    print(f"    TargetCurve-Cutback bei 100%: {cutback*100:.1f}% des Zieltonwerts")
            elif missing_targetcurve_warning(cl.linearize_by, cl.target_curve):
                print(f"    WARNUNG: SCTV-linearisierter Kanal ohne TargetCurve-Tag - "
                      f"unklar, ob/wie stark PrintFactory diesen Kanal beim Tonwert "
                      f"gekappt hat (siehe Sättigungspunkt unten).")
            if cl.sub_inks:
                clip_str = ", ".join(
                    f"{si.name} @ {si.clip:.0f}%" if si.clip is not None else f"{si.name}: -"
                    for si in cl.sub_inks
                )
                print(f"    Saettigungspunkt (Clip - hier begrenzt PrintFactory den Kanal): {clip_str}")
                narrow = [si.name for si in cl.sub_inks
                          if search_range_too_narrow(si.clip, cl.max_ink_end)]
                if narrow:
                    print(f"    WARNUNG: Clip liegt bei {', '.join(narrow)} direkt am oberen Rand "
                          f"des Suchbereichs ({cl.max_ink_end}%) - moeglicherweise wurde die echte "
                          f"Saettigung nicht erreicht, weil der Suchbereich zu eng gewaehlt war. "
                          f"MaxInkVolumeEnd ggf. grosszuegiger setzen.")
            ink_str = ", ".join(f"{si.name} {si.result_end:.0f}%" for si in cl.sub_inks
                                if si.result_end is not None)
            if ink_str:
                print(f"    Ink clip (gedruckte Tintenmenge bei 100% Eingabe): {ink_str}")
            cmax = chroma_max_info(cl.ink_points)
            if cmax:
                fold_note = ""
                if cmax["folds"]:
                    fold_note = ("  <-- Gamut-Faltung: Chroma faellt danach leicht zurueck, "
                                  "obwohl Helligkeit/Tonwert weiter sinkt")
                print(f"    Chroma-Maximum: {cmax['peak_ink']:.0f}% Ink (C*={cmax['peak_chroma']:.1f})"
                      f"  ->  bei Saettigungspunkt {cmax['final_ink']:.0f}%: "
                      f"C*={cmax['final_chroma']:.1f}{fold_note}")
            if cl.ink_points:
                p0 = cl.ink_points[0]
                p100 = cl.ink_points[-1]
                print(f"    Messpunkte {name}: {len(cl.ink_points)}  "
                      f"(0%: L*{p0[1]:.1f}  ->  {p100[0]:.0f}%: L*{p100[1]:.1f}, "
                      f"a*{p100[2]:.1f}, b*{p100[3]:.1f})")
            elif not HAVE_COLOUR:
                print("    (Messpunkte nicht ausgewertet - Paket 'colour-science' fehlt)")

        clip_rows = []
        for name, cl in cal.colors.items():
            for si in cl.sub_inks:
                clip_rows.append((si.name, si.clip))
        if clip_rows:
            print(f"\n--- Saettigungspunkte aller Tintenkanaele (inkl. Light-Varianten) ---")
            for iname, clip_val in sorted(clip_rows, key=lambda r: _ink_sort_key(r[0])):
                v = f"{clip_val:.0f}%" if clip_val is not None else "-"
                print(f"  {iname:14s}  {v:>5s}")
        ink_rows = [(si.name, si.result_end) for cl in cal.colors.values() for si in cl.sub_inks
                    if si.result_end is not None]
        if ink_rows:
            print("\n--- Ink clip (gedruckte Tintenmenge bei 100% Eingabe, wie im PrintFactory "
                  "Calibrator) ---")
            for iname, v in sorted(ink_rows, key=lambda r: _ink_sort_key(r[0])):
                print(f"  {iname:14s}  {v:.0f}%")
        tcs = tonal_corrections(cal)
        print("\n--- Dot-Gain-Korrektur (aus der PMM, Eingang→Ausgang in %) ---")
        if tcs:
            for tname, pts in tcs.items():
                print(f"  {tname:14s}  {tonal_inner_text(pts)}")
        else:
            print("  keine (alle Kurven linear)")

    if icc_profiles:
        print(f"\n--- ICC-Profile ({len(icc_profiles)}) ---")
        for p in icc_profiles:
            print(f"\n  {p.filename}")
            print(f"    Klasse: {p.profile_class}   Farbraum: {p.color_space} -> PCS: {p.pcs}")
            print(f"    Beschreibung: {p.description}")
            print(f"    Erstellt: {p.created}   Ersteller: {p.creator}")
            if p.white_lab:
                print(f"    Weisspunkt: {_fmt_lab(p.white_lab)}")
            if p.black_lab:
                print(f"    Schwarzpunkt: {_fmt_lab(p.black_lab)}")
            if p.gamut_hull_volume:
                print(f"    Gamut-Huellvolumen (Lab^3, aus A2B0): {p.gamut_hull_volume:,.0f}")
            elif p.profile_class == "prtr":
                print("    Gamut-Huellvolumen: nicht berechenbar (A2B0 fehlt oder scipy nicht installiert)")
            lut_tags = [t for t in ("A2B0", "A2B1", "A2B2", "B2A0", "B2A1", "B2A2") if t in p.tags]
            if lut_tags:
                print(f"    LUT-Tags vorhanden: {', '.join(lut_tags)}")
            if p.profile_class == "prtr":
                wd = white_point_delta(p, ref_prof)
                if wd:
                    print(f"    Weisspunkt-Abweichung zu {ref_label}: dE2000={wd['dE00']:.2f} "
                          f"(dE76={wd['dE76']:.2f}; dL*={wd['dL']:+.2f}, da*={wd['da']:+.2f}, "
                          f"db*={wd['db']:+.2f})")

    return pmm, cal, icc_profiles


# ---------------------------------------------------------------------------
# 5. Vergleich zweier PMMs
# ---------------------------------------------------------------------------

def _lab_at_ink_percent(ink_points, target_pct):
    """Interpoliert Lab linear zwischen den beiden naechstgelegenen Messpunkten."""
    pts = ink_points
    if target_pct <= pts[0][0]:
        return pts[0][1:4]
    if target_pct >= pts[-1][0]:
        return pts[-1][1:4]
    for i in range(len(pts) - 1):
        x0, x1 = pts[i][0], pts[i + 1][0]
        if x0 <= target_pct <= x1:
            t = 0 if x1 == x0 else (target_pct - x0) / (x1 - x0)
            return tuple(pts[i][j] + t * (pts[i + 1][j] - pts[i][j]) for j in (1, 2, 3))
    return pts[-1][1:4]


def compare_pmms(path_a, path_b, reference_path=None, reference_space=None):
    pmm_a, cal_a, icc_a = load_pmm(path_a)
    pmm_b, cal_b, icc_b = load_pmm(path_b)

    print("=" * 70)
    print(f"Vergleich: {path_a}  <->  {path_b}")
    print("=" * 70)

    if cal_a.profile_group or cal_b.profile_group:
        print(f"\nDruckermodell A: {cal_a.profile_group or '-'}")
        print(f"Druckermodell B: {cal_b.profile_group or '-'}")
    if cal_a.creation or cal_b.creation:
        print(f"Kalibrierung A erstellt: {cal_a.creation or '-'}   "
              f"zuletzt geaendert: {cal_a.modification or '-'}")
        print(f"Kalibrierung B erstellt: {cal_b.creation or '-'}   "
              f"zuletzt geaendert: {cal_b.modification or '-'}")
    if cal_a.target_fields or cal_b.target_fields:
        fa = f"{cal_a.target_fields} Felder" if cal_a.target_fields else "-"
        fb = f"{cal_b.target_fields} Felder" if cal_b.target_fields else "-"
        print(f"Messtarget A: {fa}   Messtarget B: {fb}")

    inks_a, inks_b = set(cal_a.inks), set(cal_b.inks)
    common_inks = cal_a.inks and cal_b.inks
    print(f"\nTintensatz A: {', '.join(cal_a.inks) if cal_a.inks else '-'}")
    print(f"Tintensatz B: {', '.join(cal_b.inks) if cal_b.inks else '-'}")
    only_a = inks_a - inks_b
    only_b = inks_b - inks_a
    if only_a:
        print(f"  Nur in A: {', '.join(sorted(only_a))}")
    if only_b:
        print(f"  Nur in B: {', '.join(sorted(only_b))}")

    def _clip_map(cal):
        m = {}
        for cl in cal.colors.values():
            for si in cl.sub_inks:
                m[si.name] = si.clip
        return m

    clip_a, clip_b = _clip_map(cal_a), _clip_map(cal_b)
    all_ink_names = sorted(set(clip_a) | set(clip_b), key=_ink_sort_key)
    print(f"\n--- Saettigungspunkte (Clip - wo PrintFactory je Kanal begrenzt) ---")
    for iname in all_ink_names:
        va = f"{clip_a[iname]:.0f}%" if clip_a.get(iname) is not None else "-"
        vb = f"{clip_b[iname]:.0f}%" if clip_b.get(iname) is not None else "-"
        print(f"  {iname:14s}  A: {va:>5s}   B: {vb:>5s}")

    def _ink_map(cal):
        return {si.name: si.result_end for cl in cal.colors.values() for si in cl.sub_inks
                if si.result_end is not None}

    ink_a, ink_b = _ink_map(cal_a), _ink_map(cal_b)
    if ink_a or ink_b:
        print("\n--- Ink clip (gedruckte Tintenmenge bei 100% Eingabe, wie im PrintFactory "
              "Calibrator) ---")
        for iname in sorted(set(ink_a) | set(ink_b), key=_ink_sort_key):
            va = f"{ink_a[iname]:.0f}%" if iname in ink_a else "-"
            vb = f"{ink_b[iname]:.0f}%" if iname in ink_b else "-"
            print(f"  {iname:14s}  A: {va:>5s}   B: {vb:>5s}")

    ta, tb = tonal_corrections(cal_a), tonal_corrections(cal_b)
    print("\n--- Dot-Gain-Korrektur (aus der PMM, Eingang→Ausgang in %) ---")
    if ta or tb:
        for tname in sorted(set(ta) | set(tb), key=lambda n: (n != "Master", _ink_sort_key(n))):
            print(f"  {tname:14s}  A: {tonal_inner_text(ta[tname]) if tname in ta else 'linear'}")
            print(f"  {'':14s}  B: {tonal_inner_text(tb[tname]) if tname in tb else 'linear'}")
    else:
        print("  keine (alle Kurven linear)")

    _, _, warn_a = _summarize_driver_settings(cal_a.driver_settings)
    _, _, warn_b = _summarize_driver_settings(cal_b.driver_settings)
    if warn_a or warn_b:
        print("\n--- Treiber-Dichte-Anpassungen ungleich 100% (DensityAdjust*) ---")
        if warn_a:
            print(f"  A: {', '.join(warn_a)}")
        if warn_b:
            print(f"  B: {', '.join(warn_b)}")
        print("  Das verschiebt die Farbe zusaetzlich zur Linearisierung, unabhaengig vom ICC-Profil.")

    same_printer_family = (cal_a.profile_group and cal_b.profile_group
                            and cal_a.profile_group == cal_b.profile_group)
    driver_diffs = [d for d in diff_driver_settings(cal_a.driver_settings, cal_b.driver_settings)
                     if not d[0].startswith(_DENSITY_ADJUST_PREFIX)]
    if driver_diffs and same_printer_family:
        print("\n--- Treiber-Einstellungen unterscheiden sich ---")
        for k, va, vb in driver_diffs:
            print(f"  {k:16s}  A: {va if va is not None else '-':>8s}   "
                  f"B: {vb if vb is not None else '-':>8s}")
        print("  (z.B. Quality/Bi-direction/Screen - kann ein Hinweis sein, dass ein Mode-Name "
              "manuell angelegt, das dahinterliegende Treiber-Setting aber nicht angepasst wurde)")

    if cal_a.tunings or cal_b.tunings:
        print("\n--- Tunings (DeviceLink-Normalisierung) ---")
        for label, cal in (("A", cal_a), ("B", cal_b)):
            for t in cal.tunings:
                print(f"  {label} - {t.tuning_id}: normalisiert gegen '{t.normalization_name}' "
                      f"({t.normalization_space})")
                if t.gray_correction:
                    print(f"      GrayCorrection: {t.gray_correction}")
        tunings_a = {t.tuning_id: t for t in cal_a.tunings}
        tunings_b = {t.tuning_id: t for t in cal_b.tunings}
        for tid in sorted(set(tunings_a) & set(tunings_b)):
            gc_a = tunings_a[tid].gray_correction
            gc_b = tunings_b[tid].gray_correction
            if gc_a != gc_b:
                print(f"  [unterschiedlich] GrayCorrection bei '{tid}': "
                      f"A={gc_a or '-'}   B={gc_b or '-'}")

    spot_diffs = diff_spot_settings(cal_a.spot_settings, cal_b.spot_settings)
    if cal_a.spot_settings or cal_b.spot_settings:
        print("\n--- Spot-Color-Einstellungen ---")
        if spot_diffs:
            for k, va, vb in spot_diffs:
                print(f"  [unterschiedlich] {k:18s} A: {va if va is not None else '-':>6s}   "
                      f"B: {vb if vb is not None else '-':>6s}")
        else:
            print("  identisch in A und B: " + ", ".join(
                f"{k}={v}" for k, v in cal_a.spot_settings.items()))

    variant_diffs = diff_variants(cal_a.variants, cal_b.variants)
    if cal_a.variants or cal_b.variants:
        print("\n--- Profile/Varianten ---")
        for label, cal in (("A", cal_a), ("B", cal_b)):
            _c, _r, vnotes, vwarns = analyze_variants(cal.variants)
            for n in vnotes:
                print(f"  {label} - Hinweis: {n}")
            for w in vwarns:
                print(f"  {label} - WARNUNG: {w}")
        if variant_diffs:
            for name, k, va, vb in variant_diffs:
                print(f"  [unterschiedlich] {name} / {k}: A={va if va is not None else '-'}   "
                      f"B={vb if vb is not None else '-'}")
        else:
            print("  Varianten (Intent, DeviceLinkType, BlackGeneration, InkLimit ...) sind "
                  "in A und B identisch.")

    common_colors = sorted(set(cal_a.colors) & set(cal_b.colors), key=_ink_sort_key)
    print(f"\n--- Solidfarben-Vergleich ({len(common_colors)} gemeinsame Kanaele) ---")
    print("    (jeweils beim Saettigungspunkt = <Clip>-Wert aus der PMM, also dem "
          "Ink-Volumen, bei dem PrintFactory den Kanal begrenzt hat, weil keine "
          "weitere Dichtezunahme mehr messbar ist - das ist der jeweils echte "
          "Solid-Wert, auch wenn das Niveau zwischen den Kanaelen/Druckern variiert)")
    de_results = {}
    for name in common_colors:
        ca, cb = cal_a.colors[name], cal_b.colors[name]
        if ca.ink_points and cb.ink_points:
            pa, pb = ca.ink_points[-1], cb.ink_points[-1]
            clip_a_val = ca.clip if ca.clip is not None else pa[0]
            clip_b_val = cb.clip if cb.clip is not None else pb[0]
            lab_a, lab_b = pa[1:4], pb[1:4]
            de = delta_e76(lab_a, lab_b)
            de_results[name] = de
            flag = "  <-- deutliche Abweichung" if de > 3 else ""
            note = ""
            if abs(clip_a_val - clip_b_val) > 5:
                note = "  [unterschiedlicher Saettigungspunkt - je Kurve normal]"
            print(f"  {name:10s}  A ({clip_a_val:.0f}%): {_fmt_lab(lab_a):24s}  "
                  f"B ({clip_b_val:.0f}%): {_fmt_lab(lab_b):24s}  dE76={de:5.2f}{flag}{note}")

    print("\n--- ICC-Gamut-Vergleich (eigene Berechnung aus A2B0-LUT) ---")
    prtr_a = next((p for p in icc_a if p.profile_class == "prtr" and p.gamut_points_lab is not None), None)
    prtr_b = next((p for p in icc_b if p.profile_class == "prtr" and p.gamut_points_lab is not None), None)
    if prtr_a and prtr_b:
        wa = _fmt_lab(prtr_a.white_lab) if prtr_a.white_lab else "-"
        wb = _fmt_lab(prtr_b.white_lab) if prtr_b.white_lab else "-"
        print(f"  Weisspunkt    A: {wa:28s}  B: {wb}")
        ba = _fmt_lab(prtr_a.black_lab) if prtr_a.black_lab else "-"
        bb = _fmt_lab(prtr_b.black_lab) if prtr_b.black_lab else "-"
        print(f"  Schwarzpunkt  A: {ba:28s}  B: {bb}")
        va, vb = prtr_a.gamut_hull_volume, prtr_b.gamut_hull_volume
        if va is not None and vb is not None:
            diff_pct = (vb / va - 1) * 100 if va else float("nan")
            print(f"  A ({prtr_a.filename}): {va:,.0f} Lab^3")
            print(f"  B ({prtr_b.filename}): {vb:,.0f} Lab^3")
            print(f"  Differenz B vs A: {diff_pct:+.1f}%")
        else:
            print(f"  A ({prtr_a.filename}): {f'{va:,.0f} Lab^3' if va is not None else '-'}")
            print(f"  B ({prtr_b.filename}): {f'{vb:,.0f} Lab^3' if vb is not None else '-'}")
            print("  (Huellvolumen fuer mind. eine Datei nicht berechenbar - z.B. scipy fehlt "
                  "oder ConvexHull ist an den Messpunkten gescheitert; die Gamut-Charts weiter "
                  "unten funktionieren trotzdem, da sie nicht auf dem Volumen beruhen)")
    else:
        print("  (kein Vergleich moeglich - in mind. einer Datei fehlt ein 'prtr'-Profil mit A2B0)")

    ref_prof, ref_label = _resolve_reference(reference_path, reference_space)
    wd_a = white_point_delta(_first_prtr(icc_a), ref_prof)
    wd_b = white_point_delta(_first_prtr(icc_b), ref_prof)
    if wd_a or wd_b:
        print(f"\n--- Weisspunkt-Abweichung zu {ref_label} ---")
        for label, wd in (("A", wd_a), ("B", wd_b)):
            if wd:
                print(f"  {label}: dE2000={wd['dE00']:.2f} (dE76={wd['dE76']:.2f}; "
                      f"dL*={wd['dL']:+.2f}, da*={wd['da']:+.2f}, db*={wd['db']:+.2f})")
            else:
                print(f"  {label}: -")

    a2b0 = None
    pa_all, pb_all = _first_prtr(icc_a), _first_prtr(icc_b)
    if pa_all and pb_all:
        if cal_a.inks and cal_b.inks and list(cal_a.inks) != list(cal_b.inks):
            a2b0 = {"error": f"Tintensaetze/Kanalreihenfolge unterscheiden sich "
                             f"(A: {', '.join(cal_a.inks)} | B: {', '.join(cal_b.inks)}) - "
                             f"gleiche Gitterknoten bedeuten dann nicht dieselben Geraetewerte"}
        else:
            a2b0 = a2b0_compare(pa_all, pb_all)
        if "error" in a2b0:
            lim_a = lim_b = set()
        else:
            lim_a = {v.get("InkLimit") for v in cal_a.variants if v.get("InkLimit")}
            lim_b = {v.get("InkLimit") for v in cal_b.variants if v.get("InkLimit")}
        if len(lim_a) == 1 and len(lim_b) == 1 and lim_a != lim_b:
            ia, ib = next(iter(lim_a)), next(iter(lim_b))
            neg = " (-1 bei PrintFactory 2026.2.1: vermutlich kein festes Limit)" \
                if "-1" in (ia, ib) else ""
            a2b0["inklimit_note"] = (
                f"Das InkLimit der Profil-Varianten unterscheidet sich (A: {ia}, "
                f"B: {ib}){neg} - ein Teil der Abweichung bei hohen Tintensummen "
                f"(dunkle Bereiche) geht darauf zurueck, dass dieselben Geraetewerte in einem "
                f"der beiden Profile ueber dem Limit liegen.")
        print("\n--- A2B0-Vergleich der Druckerprofile (Knoten fuer Knoten) ---")
        if "error" in a2b0:
            print(f"  nicht moeglich: {a2b0['error']}")
        else:
            print(f"  {a2b0['nodes']:,} Gitterknoten ({a2b0['in_ch']} Kanaele, Raster "
                  f"{a2b0['grid']}), Farbdifferenz {a2b0['metric']} zwischen A und B:")
            print(f"  mittel {a2b0['mean']:.2f}   Median {a2b0['median']:.2f}   "
                  f"95%-Perzentil {a2b0['p95']:.2f}   max {a2b0['max']:.2f}")
            print(f"  Maximum bei Geraetewerten (Kanal 1..{a2b0['in_ch']}, in %): "
                  f"{a2b0['max_node_percent']}")
            for b_ in a2b0["bands"]:
                print(f"    {b_['band']:11s} n={b_['n']:6d}  mittel {b_['mean']:5.2f}  "
                      f"p95 {b_['p95']:5.2f}  max {b_['max']:5.2f}")
            if a2b0.get("inklimit_note"):
                print(f"  Hinweis: {a2b0['inklimit_note']}")
            print("  (zeigt, wie stark sich die beiden Druckerprofile bei identischen Geraete-"
                  "werten tatsaechlich unterscheiden; die dunkelsten L*-Baender enthalten "
                  "Knoten ueber dem TotalInkLimit, die real nicht druckbar sind)")

    if cal_a.total_ink_limit is not None or cal_b.total_ink_limit is not None:
        print("\n--- TotalInkLimit / GamutVolume (PrintFactory-eigene Werte aus der PMM) ---")
        tia = f"{cal_a.total_ink_limit:.0f}%" if cal_a.total_ink_limit is not None else "-"
        tib = f"{cal_b.total_ink_limit:.0f}%" if cal_b.total_ink_limit is not None else "-"
        print(f"  TotalInkLimit  A: {tia:>6s}   B: {tib:>6s}")
        gva = f"{cal_a.gamut_volume:,.0f}" if cal_a.gamut_volume is not None else "nicht in PMM"
        gvb = f"{cal_b.gamut_volume:,.0f}" if cal_b.gamut_volume is not None else "nicht in PMM"
        print(f"  GamutVolume    A: {gva:>12s}   B: {gvb:>12s}")
        print("  (GamutVolume ist eine PrintFactory-eigene Kennzahl, keine gemeinsame "
              "Skala mit unserem oben berechneten Lab^3-Huellvolumen)")

    return {
        "pmm_a": pmm_a, "cal_a": cal_a, "icc_a": icc_a,
        "pmm_b": pmm_b, "cal_b": cal_b, "icc_b": icc_b,
        "common_colors": common_colors, "delta_e": de_results,
        "prtr_a": prtr_a, "prtr_b": prtr_b,
        "clip_a": clip_a, "clip_b": clip_b, "all_ink_names": all_ink_names,
        "spot_diffs": spot_diffs, "variant_diffs": variant_diffs,
        "white_delta_a": wd_a, "white_delta_b": wd_b, "white_ref_label": ref_label,
        "a2b0": a2b0,
    }


# ---------------------------------------------------------------------------
# 6. Charts (matplotlib -> PNG -> base64 fuer HTML-Report)
# ---------------------------------------------------------------------------

def _fig_to_base64(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("ascii")


def _lighten_color(hex_color, factor=0.5):
    """Mischt eine Hex-Farbe mit Weiss (factor=0 -> Originalfarbe, 1 -> weiss).
    Wird genutzt, um Light-Tinten-Varianten (Light Cyan etc.) automatisch aus
    der Farbe des zugehoerigen Hauptkanals abzuleiten, statt jede Variante
    einzeln hart zu kodieren."""
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    r = int(r + (255 - r) * factor)
    g = int(g + (255 - g) * factor)
    b = int(b + (255 - b) * factor)
    return f"#{r:02x}{g:02x}{b:02x}"


# ---------------------------------------------------------------------------
# Tonwertkurven (relativer Farbabstand zum Papier, normiert auf den Saettigungspunkt)
# ---------------------------------------------------------------------------

_INK_PLOT_COLORS = {
    "Cyan": "#00AEEF", "Magenta": "#EC008C", "Yellow": "#F2C200", "Black": "#000000",
    "Orange": "#FF7A00", "Red": "#E4002B", "Green": "#00A651", "Blue": "#0033A0",
    "White": "#BBBBBB",
}


def ink_plot_color(name, dark=False):
    """Darstellungsfarbe einer Tinte. 'Light X' = aufgehellte Farbe des Hauptkanals;
    Schwarz wird im dunklen Design hell dargestellt."""
    light = name.startswith("Light ")
    base = name[6:] if light else name
    if base == "Black":
        if dark:
            return "#8c8c8c" if light else "#f0f0f0"
        return "#8c8c8c" if light else "#000000"
    col = _INK_PLOT_COLORS.get(base, "#888888")
    if base == "Yellow" and not dark:
        col = "#E0B000"
    return _lighten_color(col, 0.5) if light else col


def master_plot_color(dark=False):
    """Darstellungsfarbe des Masters (Dot-Gain-Korrektur): immer Schwarz (auch im dunklen Design;
    die Tinte Black ist dort hell, so bleiben beide unterscheidbar)."""
    return "#000000"


def tone_curve(ink_points, clip=None):
    """Tonwertkurve einer Tinte: relativer Farbabstand (dE76) zum Papier (Messpunkt bei
    0 %), normiert auf den Abstand am Saettigungspunkt (clip; ohne Angabe der letzte
    Messpunkt). Rueckgabe: (x_ink_percent[], tonwert_percent[], clip) oder None."""
    pts = sorted(ink_points or [], key=lambda p: p[0])
    if len(pts) < 2:
        return None
    clip = float(clip) if clip else float(pts[-1][0])
    paper = pts[0][1:4]
    solid = _lab_at_ink_percent(pts, clip)
    d_solid = float(delta_e76(solid, paper))
    if d_solid <= 0:
        return None
    xs, ys = [], []
    for p in pts:
        if p[0] > clip + 1e-9:
            break
        xs.append(float(p[0]))
        ys.append(100.0 * float(delta_e76(p[1:4], paper)) / d_solid)
    return xs, ys, clip


def tone_curve_set(cal):
    """Alle Tonwertkurven einer Kalibrierung (Hauptkanaele + Light-Tinten) als Liste von
    Dicts: name, channel, light, xs, ys, clip. Reihenfolge wie CANONICAL_INK_ORDER."""
    out = []
    if cal is None:
        return out
    for ch in sorted(cal.colors, key=_ink_sort_key):
        cl = cal.colors[ch]
        subs = cl.sub_inks or ([SubInk(ch, cl.clip, cl.ink_points)] if cl.ink_points else [])
        for si in subs:
            tc = tone_curve(si.ink_points, si.clip)
            if tc is None:
                continue
            pts = sorted(si.ink_points or [], key=lambda p: p[0])
            ls = [float(p[1]) for p in pts if p[0] <= tc[2] + 1e-9]
            out.append(dict(name=si.name, channel=ch, light=si.name != ch,
                            xs=tc[0], ys=tc[1], clip=tc[2], ls=ls,
                            clip_l=float(_lab_at_ink_percent(pts, tc[2])[0])))
    out.sort(key=lambda c: _ink_sort_key(c["name"]))
    return out


def tone_curve_names(cals):
    """Namen aller Kurven ueber alle uebergebenen Kalibrierungen (kanonische Reihenfolge)."""
    names = []
    for cal in cals:
        for c in tone_curve_set(cal):
            if c["name"] not in names:
                names.append(c["name"])
    return sorted(names, key=_ink_sort_key)


def draw_dot_gain(ax, cals, labels, dark=False, visible=None, sim=None):
    """Dot-Gain-Korrektur aus der PMM (<TonalCorrection>): Differenz Ausgang - Eingang in
    %-Punkten ueber dem Eingangs-Tonwert; Master und Kanaele, A durchgezogen / B gestrichelt,
    Stuetzpunkte markiert. Rueckgabe: Zahl der gezeichneten Kurven.
    sim = {Name: (x, aktuell, Vorschlag)} (Ausgang in %) zeigt statt der PMM-Kurven den Kurvenvorschlag der Ansicht
    "Laminat": aktuell duenn durchgezogen, Vorschlag kraeftig gestrichelt; sim == {} = kein Vorschlag verfuegbar."""
    from matplotlib.lines import Line2D
    fg = "#e6e6e6" if dark else "#222222"
    grid = "#555555" if dark else "#cccccc"
    ax.set_facecolor("#1f1f1f" if dark else "#ffffff")
    ax.figure.set_facecolor("#1f1f1f" if dark else "#ffffff")
    for sp in ax.spines.values():
        sp.set_color(grid)
    ax.tick_params(colors=fg)
    ax.xaxis.label.set_color(fg); ax.yaxis.label.set_color(fg)
    ax.grid(color=grid, alpha=0.5, linewidth=0.6)
    ax.axhline(0, color=fg, alpha=0.45, linewidth=0.9, zorder=1)
    styles = ["-", (0, (5, 3))]
    shown, ymax = 0, 2.0
    try:
        from scipy.interpolate import PchipInterpolator
    except Exception:
        PchipInterpolator = None
    if sim is not None:
        return _draw_dot_gain_sim(ax, sim, dark, visible, fg, grid)
    for idx, cal in enumerate(cals):
        if cal is None:
            continue
        ls = styles[min(idx, 1)]
        for name, pts in tonal_corrections(cal).items():
            if visible is not None and name not in visible:
                continue
            col = master_plot_color(dark) if name == "Master" else ink_plot_color(name, dark)
            xs = np.array([p[0] for p in pts]); ys = np.array([p[1] - p[0] for p in pts])
            if PchipInterpolator is not None and len(xs) >= 3:
                xx = np.linspace(xs.min(), xs.max(), 200); yy = PchipInterpolator(xs, ys)(xx)
            else:
                xx, yy = xs, ys
            ax.plot(xx, yy, color=col, linestyle=ls, linewidth=2.6 if name == "Master" else 1.8, zorder=3)
            inner = [(x, y) for x, y in zip(xs, ys) if 0 < x < 100]
            if inner:
                ax.plot([p[0] for p in inner], [p[1] for p in inner], marker="o", markersize=4.5,
                        color=col, markeredgecolor=fg, markeredgewidth=0.6, linestyle="none", zorder=4)
            ymax = max(ymax, float(np.abs(ys).max()))
            shown += 1
    lim = float(np.ceil(ymax * 1.25))
    ax.set_xlim(0, 100); ax.set_ylim(-lim, lim)
    ax.set_xlabel("Eingangs-Tonwert [%]")
    ax.set_ylabel("Korrektur: Ausgang − Eingang [%-Punkte]")
    if shown:
        shown_idx = [i for i, cal in enumerate(cals) if cal is not None]
        handles = [Line2D([], [], color=fg, linestyle=styles[min(i, 1)], linewidth=1.8) for i in shown_idx]
        names_ab = (["A (durchgezogen)", "B (gestrichelt)"] if len(cals) > 1 else ["A"])
        texts = [names_ab[i] for i in shown_idx]
        handles += [Line2D([], [], color=fg, marker="o", markersize=4.5, linestyle="none")]
        texts += ["Stützpunkt der Kurve"]
        leg = ax.legend(handles, texts, fontsize=8, loc="lower right", frameon=True)
        leg.get_frame().set_facecolor("#2a2a2a" if dark else "#ffffff")
        leg.get_frame().set_edgecolor(grid)
        for t in leg.get_texts():
            t.set_color(fg)
    else:
        ax.text(50, 0.5, "Keine Dot-Gain-Korrektur in der PMM (alle Kurven linear)", ha="center",
                va="bottom", color=fg)
    return shown


def _sim_table(ax, rows, dark, fg, grid):
    """Korrekturwerte unter dem Diagramm der Ansicht Correction (ab 2.7.5 kompakt): links der Kanalname in Kanalfarbe,
    mittig unter jedem Stützpunkt der x-Achse nur die Änderung („→ 7,5“); „aktuell“ ist an der dünnen Kurve abzulesen.
    Vorschlag fett, wenn er vom aktuellen Wert abweicht, sonst grau. Legt die Achsen selbst an (Diagramm oben, Werte unten,
    gemeinsame x-Achse)."""
    fig = ax.figure
    n = len(rows)
    rowh = 0.042                                          # Zeilenhoehe (Anteil der Figurhoehe)
    h = rowh * n
    left, width = 0.08, 0.89
    gap = 0.085                                           # Platz fuer Tonwertbeschriftung und Achsentitel
    ax.set_position([left, 0.02 + h + gap, width, 0.97 - (0.02 + h + gap)])
    tax = fig.add_axes([left, 0.02, width, h], sharex=ax)
    tax.axis("off")
    tax.set_xlim(0, 100); tax.set_ylim(n, 0)               # Zeile 0 oben
    from matplotlib.transforms import blended_transform_factory
    lab_tr = blended_transform_factory(tax.transAxes, tax.transData)
    xs = rows[0][2]
    for x in xs:                                          # Fuehrung vom Stuetzpunkt in die Wertezeile
        tax.axvline(x, color=grid, alpha=0.35, linewidth=0.6, linestyle=":")
    for i, (nm, col, _x, cur, new) in enumerate(rows):
        yc = i + 0.5
        if i > 0:
            tax.axhline(i, color=grid, alpha=0.5, linewidth=0.5)
        tax.text(-0.012, yc, nm, transform=lab_tr, ha="right", va="center", fontsize=9, fontweight="bold",
                 color=fg if nm == "Master" else col)
        for x, c, w in zip(xs, cur, new):
            changed = abs(w - c) > 0.25
            tax.text(x, yc, "→ " + f"{w:.1f}".replace(".", ","), ha="center", va="center", fontsize=9,
                     fontweight="bold" if changed else "normal", color=fg if changed else "#8c8c8c")
    tax.axhline(0, color=grid, alpha=0.5, linewidth=0.5); tax.axhline(n, color=grid, alpha=0.5, linewidth=0.5)


def _draw_dot_gain_sim(ax, sim, dark, visible, fg, grid):
    """Teil von draw_dot_gain: Kurvenvorschlag (Simulation) statt der PMM-Kurven."""
    from matplotlib.lines import Line2D
    try:
        from scipy.interpolate import PchipInterpolator
    except Exception:
        PchipInterpolator = None

    def line(xs, ys):
        xs = np.array([0.0] + [float(v) for v in xs] + [100.0]); ys = np.array([0.0] + [float(v) for v in ys] + [0.0])
        if PchipInterpolator is not None and len(xs) >= 3:
            xx = np.linspace(0, 100, 200); return xx, PchipInterpolator(xs, ys)(xx), xs, ys
        return xs, ys, xs, ys

    shown, ymax, rows = 0, 2.0, []
    for name, (xs, cur, new) in (sim or {}).items():
        if visible is not None and name not in visible:
            continue
        col = master_plot_color(dark) if name == "Master" else ink_plot_color(name, dark)
        lw = 2.6 if name == "Master" else 1.8
        xx, yy, _px, _py = line(xs, [c - x for c, x in zip(cur, xs)])
        ax.plot(xx, yy, color=col, linestyle="-", linewidth=max(1.0, lw * 0.6), alpha=0.55, zorder=2)
        xx, yy, px, py = line(xs, [n - x for n, x in zip(new, xs)])
        ax.plot(xx, yy, color=col, linestyle=(0, (5, 3)), linewidth=lw, zorder=3)
        ax.plot(px[1:-1], py[1:-1], marker="o", markersize=4.8, color=col, markeredgecolor=fg,
                markeredgewidth=0.6, linestyle="none", zorder=4)
        ymax = max(ymax, float(np.abs(py).max()))
        rows.append((name, col, xs, cur, new))
        shown += 1
    lim = float(np.ceil(ymax * 1.25))
    ax.set_xlim(0, 100); ax.set_ylim(-lim, lim)
    ax.set_xticks([0, 10, 20, 40, 60, 70, 80, 100])        # Stützpunkte 10/20/40/70 beschriftet
    ax.set_xlabel("Eingangs-Tonwert [%]")
    ax.set_ylabel("Korrektur: Ausgang − Eingang [%-Punkte]")
    if shown:
        _sim_table(ax, rows, dark, fg, grid)
        handles = [Line2D([], [], color=fg, linestyle="-", linewidth=1.2, alpha=0.6),
                   Line2D([], [], color=fg, linestyle=(0, (5, 3)), linewidth=2.2),
                   Line2D([], [], color=fg, marker="o", markersize=4.8, linestyle="none")]
        leg = ax.legend(handles, ["aktuell (PMM)", "Vorschlag (Correction)", "Stützpunkt des Vorschlags"],
                        fontsize=8, loc="lower right", frameon=True)
        leg.get_frame().set_facecolor("#2a2a2a" if dark else "#ffffff")
        leg.get_frame().set_edgecolor(grid)
        for t in leg.get_texts():
            t.set_color(fg)
    else:
        ax.text(50, 0.5, "Kein Vorschlag verfügbar – zwei Certify-Reports (ohne / mit Laminat) laden,\n"
                         "Auswahl in der Ansicht „Laminat“", ha="center", va="bottom", color=fg)
    return shown


def draw_tone_curves(ax, cals, labels, dark=False, visible=None, mode="tone", sim=None):
    """Zeichnet die Tonwertkurven von 1-2 Kalibrierungen (A durchgezogen, B gestrichelt)
    in die Achse ax. visible: Menge der Kurvennamen (None = alle). Saettigungspunkt
    je Kurve markiert, gestrichelte Hilfslinien = ideale (lineare) Kurve bis zum Clip."""
    if mode == "dotgain":
        return draw_dot_gain(ax, cals, labels, dark=dark, visible=visible)
    if mode == "sim":
        return draw_dot_gain(ax, cals, labels, dark=dark, visible=visible, sim=sim if sim is not None else {})
    from matplotlib.lines import Line2D
    fg = "#e6e6e6" if dark else "#222222"
    grid = "#555555" if dark else "#cccccc"
    ax.set_facecolor("#1f1f1f" if dark else "#ffffff")
    ax.figure.set_facecolor("#1f1f1f" if dark else "#ffffff")
    for sp in ax.spines.values():
        sp.set_color(grid)
    ax.tick_params(colors=fg)
    ax.xaxis.label.set_color(fg); ax.yaxis.label.set_color(fg)
    ax.grid(color=grid, alpha=0.5, linewidth=0.6)
    styles = ["-", (0, (5, 3))]
    shown = 0
    drawn_ideal = set()
    for idx, (cal, label) in enumerate(zip(cals, labels)):
        ls = styles[min(idx, 1)]
        if cal is None:              # ausgeblendete Datei (Index bleibt fuer den Linienstil)
            continue
        for c in tone_curve_set(cal):
            if visible is not None and c["name"] not in visible:
                continue
            col = ink_plot_color(c["name"], dark)
            key = (c["name"], round(c["clip"], 3))
            if mode == "lstar":               # L*-Verlauf: Helligkeit ueber dem Farbauftrag
                ax.plot(c["xs"], c["ls"], color=col, linestyle=ls,
                        linewidth=1.2 if c["light"] else 1.8, zorder=3)
                ax.plot([c["clip"]], [c["clip_l"]], marker="o", markersize=5.5, color=col,
                        markeredgecolor=fg, markeredgewidth=0.8, linestyle="none", zorder=4)
                shown += 1
                continue
            if key not in drawn_ideal:        # ideale Gerade (0,0) -> (Clip,100)
                drawn_ideal.add(key)
                ax.plot([0, c["clip"]], [0, 100], color=col, alpha=0.35, linewidth=0.8,
                        linestyle=(0, (1, 2.5)), zorder=1)
            ax.plot(c["xs"], c["ys"], color=col, linestyle=ls,
                    linewidth=1.2 if c["light"] else 1.8, zorder=3)
            ax.plot([c["clip"]], [100], marker="o", markersize=5.5, color=col,
                    markeredgecolor=fg, markeredgewidth=0.8, linestyle="none", zorder=4)
            shown += 1
    ax.set_xlim(0, 100)
    ax.set_xlabel("Farbauftrag [%]")
    if mode == "lstar":
        ax.set_ylim(0, 100)
        ax.set_ylabel("L* (Helligkeit)")
    else:
        ax.set_ylim(0, 105)
        ax.set_ylabel("Tonwert (rel. Farbabstand zum Papier) [%]")
    shown_idx = [i for i, cal in enumerate(cals) if cal is not None]
    handles = [Line2D([], [], color=fg, linestyle=styles[min(i, 1)], linewidth=1.8)
               for i in shown_idx]
    names_ab = (["A (durchgezogen)", "B (gestrichelt)"] if len(cals) > 1 else ["A"])
    texts = [names_ab[i] for i in shown_idx]
    if mode != "lstar":
        handles += [Line2D([], [], color=fg, alpha=0.5, linestyle=(0, (1, 2.5)), linewidth=1)]
        texts += ["ideal (linear bis Sättigungspunkt)"]
    handles += [Line2D([], [], color=fg, marker="o", markersize=5, linestyle="none")]
    texts += ["Sättigungspunkt (Clip)"]
    if shown:
        leg = ax.legend(handles, texts, fontsize=8, loc="upper right" if mode == "lstar" else "lower right", frameon=True)
        leg.get_frame().set_facecolor("#2a2a2a" if dark else "#ffffff")
        leg.get_frame().set_edgecolor(grid)
        for t in leg.get_texts():
            t.set_color(fg)
    else:
        ax.text(50, 50, "Keine Kurve ausgewählt", ha="center", va="center", color=fg)
    return shown



def chart_linearization(cal_list, labels, colors_to_plot=None):
    """Tonwertkurven fuer 1-2 PMMs (Report) - dieselbe Darstellung/Achsen wie die Ansicht
    'Tonwertkurven' in der GUI (siehe draw_tone_curves): X = Farbauftrag [%], Y = relativer
    Tonwert [%], Light-Tinten dünner und aufgehellt, Saettigungspunkt markiert."""
    if not HAVE_MPL:
        return None
    fig, ax = plt.subplots(figsize=(7.8, 4.8))
    visible = set(colors_to_plot) if colors_to_plot else None
    draw_tone_curves(ax, list(cal_list), list(labels), dark=False, visible=visible)
    ax.set_title("Tonwertkurven (Linearisierung)")
    fig.tight_layout()
    return _fig_to_base64(fig)


def _gamut_contour_points(points_lab, sectors=144, l_target=None, l_tolerance=5.0):
    """Liefert je Hue-Sektor den (a*,b*)-Punkt der Gamut-Kontur (Blick von
    oben auf den Lab-Raum).

    Ohne l_target: Punkt mit maximaler Chroma je Sektor (Huelle ueber alle L*).

    Mit l_target: echter Iso-L*-Schnitt, soweit die Punktwolke das hergibt.
    Frueher wurde hier das Chroma-Maximum im Band l_target +- Toleranz genommen -
    das ueberschaetzt die Kontur dort, wo der Gamut sich mit L* stark aendert
    (z.B. Blau-Spitze bei L*~30 bei einem Schnitt auf L*=25). Jetzt wird je
    Sektor lokal unter- und oberhalb von l_target der jeweils naechstgelegene
    Randpunkt gesucht und linear auf l_target interpoliert. Liegt nur auf einer
    Seite ein Punkt im Toleranzband, wird dieser unveraendert verwendet."""
    L, a, b = points_lab[:, 0], points_lab[:, 1], points_lab[:, 2]
    C = np.sqrt(a ** 2 + b ** 2)
    H = (np.degrees(np.arctan2(b, a)) + 360) % 360
    step = 360.0 / sectors
    pts = []
    if l_target is None:
        for i in range(sectors):
            mask = (H >= i * step) & (H < (i + 1) * step)
            if mask.any():
                idx = np.argmax(C[mask])
                pts.append((a[mask][idx], b[mask][idx]))
        return pts

    band = (L >= l_target - l_tolerance) & (L <= l_target + l_tolerance)
    L, a, b, C, H = L[band], a[band], b[band], C[band], H[band]
    if len(L) == 0:
        return []
    local = max(1.0, l_tolerance / 4.0)  # "lokal" = innerhalb ~1..1.25 L* vom naechsten Punkt
    for i in range(sectors):
        mask = (H >= i * step) & (H < (i + 1) * step)
        if not mask.any():
            continue
        Ls, as_, bs, Cs = L[mask], a[mask], b[mask], C[mask]
        sides = []
        for side_mask in (Ls <= l_target, Ls > l_target):
            if not side_mask.any():
                sides.append(None)
                continue
            Lside = Ls[side_mask]
            near = np.min(np.abs(Lside - l_target))
            cand = side_mask & (np.abs(Ls - l_target) <= near + local)
            j = np.argmax(np.where(cand, Cs, -1.0))
            sides.append((Ls[j], as_[j], bs[j]))
        lo, hi = sides
        if lo is not None and hi is not None and hi[0] > lo[0]:
            t = (l_target - lo[0]) / (hi[0] - lo[0])
            pts.append((lo[1] + t * (hi[1] - lo[1]), lo[2] + t * (hi[2] - lo[2])))
        else:
            pt = lo if lo is not None else hi
            pts.append((pt[1], pt[2]))
    return pts


def _smooth_closed_contour(pts, window=5):
    """Glaettet eine geschlossene Punktfolge (a*,b*) mit einem zirkulaeren
    gleitenden Mittelwert - rein zur Darstellung, veraendert nicht die
    zugrunde liegenden Rohdaten. Sinnvoll bei grob aufgeloesten Geraeteprofilen
    (z.B. A2B0-Gitter mit nur 6 Stufen/Kanal), deren Kontur sonst durch die
    Gitterspruenge zackig wirkt, auch wenn der wahre Gamut glatt ist."""
    n = len(pts)
    if n < window or window < 2:
        return pts
    half = window // 2
    arr = np.array(pts)
    smoothed = []
    for i in range(n):
        idxs = [(i + off) % n for off in range(-half, half + 1)]
        smoothed.append(tuple(arr[idxs].mean(axis=0)))
    return smoothed


def _dense_gamut_points(prof, target_nodes=200000):
    """Verdichtet die A2B0-Punktwolke fuer die Konturdarstellung: Profile mit
    wenigen Eingangskanaelen und grobem Gitter (typisch CMYK wie ISOcoated v2,
    9^4 Knoten) liefern sonst nur wenige Randpunkte, die Kontur wird zackig.
    Das Lab-Gitter wird multilinear auf ein feineres Gitter interpoliert
    (Eingangskurven der LUT werden dabei nicht beruecksichtigt). Die konvexe
    Huelle - und damit Huellvolumen und 3D-Darstellung - bleibt dadurch
    unveraendert, nur die Randabtastung wird dichter. Ergebnis wird am
    Profil gecacht."""
    cached = getattr(prof, "_dense_pts", None)
    if cached is not None:
        return cached
    pts = prof.gamut_points_lab
    lab = getattr(prof, "a2b0_lab", None)
    if lab is not None and prof.a2b0_in_ch and prof.a2b0_in_ch <= 4 and HAVE_SCIPY:
        try:
            from scipy.ndimage import map_coordinates
            n_in, g = prof.a2b0_in_ch, prof.a2b0_grid
            n = int(round(target_nodes ** (1.0 / n_in)))
            if n > g:
                axes = [np.linspace(0, g - 1, n)] * n_in
                coords = np.stack([m.ravel() for m in np.meshgrid(*axes, indexing="ij")])
                comps = [map_coordinates(lab[..., k], coords, order=1) for k in range(3)]
                pts = np.stack(comps, axis=1)
        except Exception:
            pts = prof.gamut_points_lab
    try:
        prof._dense_pts = pts
    except Exception:
        pass
    return pts


def _contour_points_for_profile(prof, sectors=144, l_target=None, l_tolerance=5.0):
    """Ermittelt die (bereits geglaetteten) Gamut-Konturpunkte fuer ein Profil -
    bevorzugt das feiner aufgeloeste gamt-Tag (siehe _gamt_contour_points),
    faellt andernfalls auf die A2B0-Punktwolke zurueck (_gamut_contour_points,
    mit L*-Toleranzband statt exaktem L*-Schnitt, da dort nur diskrete
    Messpunkte existieren). Der A2B0-Fallback-Pfad ist deutlich rauschiger
    (grobes Geraetegitter, z.B. oft nur 6 Stufen/Kanal) als der gamt-Pfad
    (i.d.R. 33 Gitterstufen) und bekommt daher ein groesseres Glaettungsfenster."""
    if prof is None:
        return []
    if prof.gamt is not None:
        pts = _gamt_contour_points(prof.gamt, sectors=sectors, l_target=l_target)
        return _smooth_closed_contour(pts, window=5)
    if prof.gamut_points_lab is not None:
        pts = _gamut_contour_points(_dense_gamut_points(prof), sectors,
                                     l_target=l_target, l_tolerance=l_tolerance)
        return _smooth_closed_contour(pts, window=11)
    return []


def chart_gamut_contour(profiles, labels, reference=None, reference_label=None, sectors=144):
    """2D-Konturdarstellung des Gamuts in der a*/b*-Ebene (Blick von oben auf
    den Lab-Raum) fuer 1-2 ICC-Profile, mit einem Hue-Farbring als
    Orientierungshilfe und optionaler Referenzkurve (z.B. ISO Coated v2)."""
    if not HAVE_MPL:
        return None
    fig, ax = plt.subplots(figsize=(7.5, 7.5))
    color_cycle = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    max_r = 0.0

    for i, (prof, label) in enumerate(zip(profiles, labels)):
        pts = _contour_points_for_profile(prof, sectors)
        if not pts:
            continue
        pts = pts + [pts[0]]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        color = color_cycle[i % len(color_cycle)]
        ax.plot(xs, ys, linewidth=1.8, color=color, label=label)
        ax.fill(xs, ys, color=color, alpha=0.10)
        max_r = max(max_r, max(np.hypot(xs, ys)))

    if reference is not None:
        pts = _contour_points_for_profile(reference, sectors)
        if pts:
            pts = pts + [pts[0]]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            ax.plot(xs, ys, linestyle="-", linewidth=2.0, color="black",
                    label=reference_label or "Referenzprofil")
            max_r = max(max_r, max(np.hypot(xs, ys)))

    # Hue-Farbring als Orientierungshilfe - liegt in derselben a*/b*-Ebene wie
    # die Kontur selbst, daher hier geometrisch (nicht nur symbolisch) korrekt.
    if max_r <= 0:
        max_r = 100.0
    ring_r = max_r * 1.15
    angles_deg = np.arange(360)
    angles_rad = np.radians(angles_deg)
    ring_x = ring_r * np.cos(angles_rad)
    ring_y = ring_r * np.sin(angles_rad)
    ring_colors = [colorsys.hsv_to_rgb(d / 360.0, 0.85, 0.95) for d in angles_deg]
    ax.scatter(ring_x, ring_y, c=ring_colors, s=8, marker="o", zorder=3)

    ax.axhline(0, color="#999999", linewidth=0.8, zorder=1)
    ax.axvline(0, color="#999999", linewidth=0.8, zorder=1)
    ax.set_xlabel("a*  (- Gruen | + Rot)")
    ax.set_ylabel("b*  (- Blau | + Gelb)")
    ax.set_title("Gamut: a*/b*-Kontur (Blick von oben auf den Lab-Raum)")
    ax.set_aspect("equal", adjustable="box")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8, loc="upper right")
    return _fig_to_base64(fig)


def chart_gamut_lightness_slices(profiles, labels, reference=None, reference_label=None,
                                  l_values=(25.0, 50.0, 75.0), l_tolerance=5.0, sectors=144):
    """Gamut-Kontur als Iso-Helligkeitsschnitte: je ein a*/b*-Diagramm pro
    Ziel-L*-Wert, untereinander gestapelt - zeigt den tatsaechlich bei dieser
    Helligkeit nutzbaren Farbraum, statt wie beim Gesamt-Chart eine Huelle
    ueber alle Helligkeiten hinweg zu vermischen. Wegen grober Geraetegitter
    wird um jeden Ziel-L*-Wert ein Toleranzband (l_tolerance) ausgewertet."""
    if not HAVE_MPL:
        return None
    n = len(l_values)
    fig, axes = plt.subplots(n, 1, figsize=(7.0, 6.6 * n))
    if n == 1:
        axes = [axes]
    color_cycle = plt.rcParams["axes.prop_cycle"].by_key()["color"]

    for ax, l_target in zip(axes, l_values):
        max_r = 0.0
        for i, (prof, label) in enumerate(zip(profiles, labels)):
            pts = _contour_points_for_profile(prof, sectors, l_target=l_target,
                                               l_tolerance=l_tolerance)
            if not pts:
                continue
            pts = pts + [pts[0]]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            color = color_cycle[i % len(color_cycle)]
            ax.plot(xs, ys, linewidth=1.8, color=color, label=label)
            ax.fill(xs, ys, color=color, alpha=0.10)
            max_r = max(max_r, max(np.hypot(xs, ys)))

        if reference is not None:
            pts = _contour_points_for_profile(reference, sectors, l_target=l_target,
                                               l_tolerance=l_tolerance)
            if pts:
                pts = pts + [pts[0]]
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                ax.plot(xs, ys, linestyle="-", linewidth=2.0, color="black",
                        label=reference_label or "Referenzprofil")
                max_r = max(max_r, max(np.hypot(xs, ys)))

        if max_r <= 0:
            max_r = 100.0
        ring_r = max_r * 1.15
        angles_deg = np.arange(360)
        angles_rad = np.radians(angles_deg)
        ring_x = ring_r * np.cos(angles_rad)
        ring_y = ring_r * np.sin(angles_rad)
        ring_colors = [colorsys.hsv_to_rgb(d / 360.0, 0.85, 0.95) for d in angles_deg]
        ax.scatter(ring_x, ring_y, c=ring_colors, s=6, marker="o", zorder=3)

        ax.axhline(0, color="#999999", linewidth=0.8, zorder=1)
        ax.axvline(0, color="#999999", linewidth=0.8, zorder=1)
        ax.set_xlabel("a*  (- Gruen | + Rot)")
        ax.set_ylabel("b*  (- Blau | + Gelb)")
        ax.set_title(f"Gamut bei L*={l_target:.0f}")
        ax.set_aspect("equal", adjustable="box")
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8, loc="upper right")

    fig.tight_layout()
    return _fig_to_base64(fig)


# ---------------------------------------------------------------------------
# 6b. 3D-Gamut (Volumen + Drahtgitter, in Lab-Koordinaten)
# ---------------------------------------------------------------------------

_M_XYZD50_TO_LIN_SRGB = np.array([[3.1338561, -1.6168667, -0.4906146],
                                  [-0.9787684, 1.9161415, 0.0334540],
                                  [0.0719453, -0.2289914, 1.4052427]])
_WHITE_D50 = np.array([0.9642, 1.0, 0.8249])


def _lab_to_linear_srgb(lab):
    lab = np.asarray(lab, dtype=float)
    fy = (lab[..., 0] + 16.0) / 116.0
    fx = fy + lab[..., 1] / 500.0
    fz = fy - lab[..., 2] / 200.0
    f = np.stack([fx, fy, fz], axis=-1)
    eps, kappa = 216.0 / 24389.0, 24389.0 / 27.0
    f3 = f ** 3
    xyz = np.where(f3 > eps, f3, (116.0 * f - 16.0) / kappa) * _WHITE_D50
    return xyz @ _M_XYZD50_TO_LIN_SRGB.T


def lab_to_srgb_display(lab):
    """Lab (D50) -> sRGB 0..1 fuer die Darstellung. Farben ausserhalb von sRGB
    werden bei konstantem L* und Hue in der Chroma reduziert (statt hart
    abgeschnitten), damit Farbtoene erhalten bleiben."""
    lab = np.asarray(lab, dtype=float)
    shp = lab.shape[:-1]
    lab = lab.reshape(-1, 3).copy()
    lab[:, 0] = np.clip(lab[:, 0], 0, 100)

    def _inside(l):
        lin = _lab_to_linear_srgb(l)
        return np.all((lin >= -1e-4) & (lin <= 1.0001), axis=-1)

    out = ~_inside(lab)
    if out.any():
        base = lab[out]
        lo = np.zeros(len(base)); hi = np.ones(len(base))
        for _ in range(14):
            mid = (lo + hi) / 2.0
            test = base.copy()
            test[:, 1:] *= mid[:, None]
            ok = _inside(test)
            lo = np.where(ok, mid, lo)
            hi = np.where(ok, hi, mid)
        lab[out, 1:] *= lo[:, None]
    lin = np.clip(_lab_to_linear_srgb(lab), 0.0, 1.0)
    srgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    return np.clip(srgb, 0.0, 1.0).reshape(*shp, 3)


def gamut_surface(prof, n_l=45, n_h=90):
    """Parametrisierte Gamut-Oberflaeche (konvexe Huelle der Profilpunkte) als
    Raster P[n_l, n_h, 3] in (L*, a*, b*): vom Mittelpunkt der Weiss-Schwarz-
    Achse aus wird je Richtung (Elevation von unten nach oben x Hue) per
    Strahl-Schnitt die Huellflaeche bestimmt. Die erste/letzte Zeile ist der
    Schwarz-/Weisspol. Ergebnis wird am Profil gecacht. None, wenn das Profil
    keine Punktwolke hat oder scipy fehlt."""
    if prof is None or prof.gamut_points_lab is None or not HAVE_SCIPY:
        return None
    cache = getattr(prof, "_surface_cache", None)
    if cache is None:
        cache = {}
        try:
            prof._surface_cache = cache
        except Exception:
            pass
    key = (n_l, n_h)
    if key in cache:
        return cache[key]
    pts = np.asarray(prof.gamut_points_lab, dtype=float)
    hull = ConvexHull(pts)
    eq = hull.equations
    c0 = (pts[np.argmin(pts[:, 0])] + pts[np.argmax(pts[:, 0])]) / 2.0
    el = np.linspace(-np.pi / 2, np.pi / 2, n_l)
    hue = np.linspace(0, 2 * np.pi, n_h, endpoint=False)
    E, H = np.meshgrid(el, hue, indexing="ij")
    dirs = np.stack([np.sin(E) * 100.0, np.cos(E) * np.cos(H) * 100.0,
                     np.cos(E) * np.sin(H) * 100.0], axis=-1).reshape(-1, 3)
    nd = eq[:, :3] @ dirs.T                       # (m, K)
    nc = float(0) + eq[:, :3] @ c0 + eq[:, 3]     # (m,) <= 0 innen
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (-nc[:, None]) / nd
    t = np.where(nd > 1e-12, t, np.inf).min(axis=0)
    t = np.clip(np.where(np.isfinite(t), t, 0.0), 0.0, None)
    P = (c0[None, :] + t[:, None] * dirs).reshape(n_l, n_h, 3)
    P = _smooth_surface(P, c0)
    cache[key] = P
    return P


SURFACE_N_L, SURFACE_N_H = 90, 180   # Strahlen der 3D-Huelle (Elevation x Farbton); 45 x 90 aliast an den Gamutspitzen
SURFACE_FILL_EL, SURFACE_FILL_HUE, SURFACE_FILL_MAX = 9, 7, 25.0   # Spitzen-Einhuellende: Fenster (Strahlen) und max. Anhebung
SURFACE_SMOOTH_PASSES = 5       # Auffuell-Durchgaenge der 3D-Huelle (0 = aus)
SURFACE_SIGMA_EL, SURFACE_SIGMA_HUE = 1.5, 2.0   # Filterbreite in Strahlen (Elevation, Farbton)
SURFACE_EXPAND_MAX = 30.0       # Lab-Einheiten, um die die Darstellung hoechstens ueber die Huelle hinausgeht


def _smooth_surface(P, c0, passes=None, max_expand=None):
    """Nur Darstellung: die konvexe Huelle der A2B0-Knoten ist facettiert (PMM-Profile haben
    oft nur 6 Stufen je Kanal) und zackt an der Silhouette. Die Zackenspitzen sind echte
    Gamutpunkte (Knoten); zwischen ihnen woelbt sich der tatsaechliche Gamut aber nach
    aussen. Der Radius je Strahl wird deshalb wiederholt geglaettet (3x3-Filter, rund um den
    Farbton) und nach jedem Schritt wieder auf mindestens den Huellenradius gehoben: das
    Ergebnis ist eine glatte Flaeche, die alle Knoten und damit alle erreichbaren Farben
    umschliesst (nie innerhalb der konvexen Huelle) und hoechstens max_expand darueber liegt.
    Huellvolumen und die Pruefung 'ausserhalb des Farbraums' bleiben bei der konvexen
    Huelle; Schwarz-/Weisspol bleiben fest."""
    passes = SURFACE_SMOOTH_PASSES if passes is None else passes
    max_expand = SURFACE_EXPAND_MAX if max_expand is None else max_expand
    if passes <= 0:
        return P
    try:
        d = P - c0[None, None, :]
        rh = np.linalg.norm(d, axis=2)
        from scipy.ndimage import gaussian_filter, maximum_filter
        # 1) Taeler zwischen den Spitzen bis zur Einhuellenden durch die Spitzen fuellen
        #    (Dilatation ueber wenige Strahlen, je Strahl hoechstens SURFACE_FILL_MAX darueber)
        env = maximum_filter(rh, size=(SURFACE_FILL_EL, SURFACE_FILL_HUE), mode=("nearest", "wrap"))
        r = np.minimum(env, rh + SURFACE_FILL_MAX)
        # 2) glaetten, nach jedem Schritt wieder mindestens die konvexe Huelle
        sig = (SURFACE_SIGMA_EL, SURFACE_SIGMA_HUE)
        for _ in range(passes):
            r = gaussian_filter(r, sigma=sig, mode=("nearest", "wrap"))
            r = np.maximum(r, rh)                                  # nie innerhalb der konvexen Huelle
        r = np.maximum(r, rh)
        taper = (np.cos(np.linspace(-np.pi / 2, np.pi / 2, r.shape[0])) ** 2)[:, None]
        r = rh + np.clip(r - rh, 0.0, max_expand) * taper          # an den Polen (Schwarz/Weiss) nichts anheben
        scale = np.where(rh > 1e-9, r / np.maximum(rh, 1e-9), 1.0)
        return c0[None, None, :] + d * scale[..., None]
    except Exception:
        return P


# --- ab 2.8.0: Gamut-Flaeche aus abgetasteten Geraeteflaechen + GBD (Segment-Maximum) ---------------
GAMUT_STYLE = "gbd"        # "gbd" = neue Darstellung (schattiert, ohne Zacken), "hull" = konvexe Huelle (bis 2.7.x)
GBD_NL, GBD_NH = 100, 144   # Anzeigeraster der Gamut-Flaeche: L* (cos-verteilt) x Farbton
GBD_NLC, GBD_NHC = 56, 108  # grobes Datenraster (vor dem Spline)
GBD_FACE_N = 28            # Raster je Geraeteflaeche (zwei Kanaele 0-100 %)
GBD_MAX_CH = 7             # darueber (Kanalpaare x 2^(n-2) Flaechen) nur noch die A2B-Knoten verwenden
GBD_LIGHT_AZ, GBD_LIGHT_EL = 300.0, 45.0   # Lichtrichtung der Schattierung (Grad)


def _device_surface_points(prof, tac=None):
    """Lab-Punkte auf der Oberflaeche des Geraetewuerfels (A2B1, farbmetrisch): je Kanalpaar zwei Kanaele 0-100 % in
    feinem Raster, die uebrigen Kanaele auf 0 oder 100 %; dazu Punkte auf der TAC-Ebene (Tintensumme = TotalInkLimit).
    Punkte ueber dem TAC fallen weg. None, wenn das Profil keine nutzbare A2B1/A2B0-Tabelle hat."""
    import itertools
    raw = getattr(prof, "raw", None)
    if raw is None or not HAVE_SCIPY:
        return None
    tag = "A2B1" if "A2B1" in prof.tags else "A2B0"
    lut = _parse_mft2(raw, prof.tags, tag)
    if lut is None:
        return None
    n, g = lut["in_ch"], lut["grid"]
    if n < 3 or n > GBD_MAX_CH or g < 2:
        return None
    from scipy.ndimage import map_coordinates
    lab = np.stack([lut["L"], lut["a"], lut["b"]], axis=-1)

    def ev(c):
        co = np.asarray(c, dtype=float).T * (g - 1)
        return np.stack([map_coordinates(lab[..., k], co, order=1, mode="nearest") for k in range(3)], axis=1)

    u = np.linspace(0.0, 1.0, GBD_FACE_N)
    U, V = np.meshgrid(u, u)
    U, V = U.ravel(), V.ravel()
    lim = (tac + 1e-9) if tac else None
    out = []
    for i, j in itertools.combinations(range(n), 2):
        others = [k for k in range(n) if k not in (i, j)]
        for bits in itertools.product((0.0, 1.0), repeat=len(others)):
            c = np.zeros((len(U), n))
            c[:, i], c[:, j] = U, V
            for k, b in zip(others, bits):
                c[:, k] = b
            if lim is not None:
                c = c[c.sum(axis=1) <= lim]
            if len(c):
                out.append(ev(c))
    if lim is not None and lim < n:
        rng = np.random.default_rng(1)
        c = rng.random((400000, n))
        c = c / c.sum(axis=1, keepdims=True) * tac
        c = c[(c <= 1.0).all(axis=1)]
        if len(c):
            out.append(ev(c))
    # die A2B-Knoten selbst (soweit unter dem TAC) schliessen Luecken
    nodes = np.stack(np.meshgrid(*([np.linspace(0, 1, g)] * n), indexing="ij"), axis=-1).reshape(-1, n)
    ok = nodes.sum(axis=1) <= lim if lim is not None else np.ones(len(nodes), bool)
    out.append(lab.reshape(-1, 3)[ok])
    return np.vstack(out)


def gamut_surface_gbd(prof):
    """Gamut-Oberflaeche als Raster P[ne+2, nh, 3] (L*, a*, b*) nach dem Segment-Maximum (GBD): Punkte von der Mitte der
    L-Achse (L* 50) aus nach Elevation x Farbton einsortiert, je Segment der groesste Radius, Luecken fuellen, glaetten.
    Erste/letzte Zeile = Schwarz-/Weisspol. Datenbasis: abgetastete Geraeteflaechen (siehe _device_surface_points),
    sonst die Punktwolke des Profils (RGB-Referenzraeume). Ergebnis am Profil gecacht. None ohne Punktwolke/scipy."""
    if prof is None or getattr(prof, "gamut_points_lab", None) is None or not HAVE_SCIPY:
        return None
    key = ("gbd", getattr(prof, "tac_limit", None))
    cache = getattr(prof, "_surface_cache", None)
    if cache is None:
        cache = {}
        try:
            prof._surface_cache = cache
        except Exception:
            pass
    if key in cache:
        return cache[key]
    from scipy.ndimage import gaussian_filter, maximum_filter
    pts = None
    try:
        pts = _device_surface_points(prof, getattr(prof, "tac_limit", None))
    except Exception:
        pts = None
    if pts is None:
        pts = np.asarray(prof.gamut_points_lab, dtype=float)
    # zylindrisch (ab 2.8.1): grobes Datenraster L* (cos-verteilt, dichter an den Polen) x Farbton, je Segment die groesste
    # Chroma, Luecken je Farbton in L* interpoliert (Pole = Chroma 0), leicht geglaettet (Rand nie unter 98 % der Rohwerte) und
    # per kubischem Spline auf das feine Anzeigeraster gebracht. (Feines Datenraster = Treppenmuster, Elevation um L* 50 = Wellen
    # am Schwarzpol.)
    from scipy.interpolate import RectBivariateSpline
    NLc, NHc, NL, NH = GBD_NLC, GBD_NHC, GBD_NL, GBD_NH
    L = pts[:, 0]
    C = np.hypot(pts[:, 1], pts[:, 2])
    H = np.arctan2(pts[:, 2], pts[:, 1]) % (2 * np.pi)
    lo, hi = float(L.min()), float(L.max())

    def lgrid(n):
        return lo + (hi - lo) * (1 - np.cos(np.linspace(0, np.pi, n))) / 2
    Lc = lgrid(NLc)
    edges = np.concatenate([[-1e9], (Lc[1:] + Lc[:-1]) / 2, [1e9]])
    il = np.clip(np.searchsorted(edges, L) - 1, 0, NLc - 1)
    ih = (H / (2 * np.pi) * NHc).astype(int) % NHc
    R = np.zeros((NLc, NHc))
    np.maximum.at(R, (il, ih), C)
    for j in range(NHc):
        col = R[:, j]
        have = col > 0
        R[:, j] = np.interp(Lc, np.r_[Lc[0], Lc[have], Lc[-1]], np.r_[0.0, col[have], 0.0])
    R0 = maximum_filter(R, size=(3, 3), mode=("nearest", "wrap"))
    R = R0.copy()
    for _ in range(4):
        R = np.maximum(gaussian_filter(R, (0.8, 0.8), mode=("nearest", "wrap")), R0 * 0.98)
    R = gaussian_filter(R, (0.8, 0.8), mode=("nearest", "wrap"))
    pad = 4
    Rp = np.concatenate([R[:, -pad:], R, R[:, :pad]], axis=1)
    hcp = (np.arange(-pad, NHc + pad) + 0.5) / NHc * 2 * np.pi
    sp = RectBivariateSpline(Lc, hcp, Rp, kx=3, ky=3)
    Lg = lgrid(NL)
    hc = (np.arange(NH) + 0.5) / NH * 2 * np.pi
    Rg = np.maximum(sp(Lg, hc), 0.0)
    Rg[0] = 0.0
    Rg[-1] = 0.0
    P = np.stack([np.repeat(Lg[:, None], NH, 1), Rg * np.cos(hc)[None], Rg * np.sin(hc)[None]], axis=-1)
    cache[key] = P
    return P


def _surface_for(prof, style):
    """Oberflaeche fuer die 3D-Darstellung nach Stil ('gbd' neu, 'hull' konvexe Huelle wie bis 2.7.x)."""
    if (style or GAMUT_STYLE) == "gbd":
        P = gamut_surface_gbd(prof)
        if P is not None:
            return P
    return gamut_surface(prof, n_l=SURFACE_N_L, n_h=SURFACE_N_H)


def _shade_quads(quads_alb, base, alpha=1.0):
    """Schattierung nach Flaechennormale (Quads in a*,b*,L*-Koordinaten): Intensitaet 0,45-1,0, Licht aus
    GBD_LIGHT_AZ / GBD_LIGHT_EL. base: (n,3) RGB 0..1."""
    q = quads_alb
    nrm = np.cross(q[:, 1] - q[:, 0], q[:, 3] - q[:, 0])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    az, al = np.radians(GBD_LIGHT_AZ), np.radians(GBD_LIGHT_EL)
    light = np.array([np.cos(al) * np.cos(az), np.cos(al) * np.sin(az), np.sin(al)])
    inten = np.abs(nrm @ light) * 0.55 + 0.45
    rgb = np.clip(base * inten[:, None], 0.0, 1.0)
    return np.concatenate([rgb, np.full((len(rgb), 1), alpha)], axis=1)


def profile_hull_volume(prof):
    """Hüllvolumen (Lab³) eines Profils; fehlt der gespeicherte Wert, wird es aus den
    Gamutpunkten nachberechnet. None, wenn nicht ermittelbar."""
    if prof is None:
        return None
    v = getattr(prof, "gamut_hull_volume", None)
    if v:
        return float(v)
    try:
        pts = getattr(prof, "gamut_points_lab", None)
        if pts is not None and len(pts) >= 5 and HAVE_SCIPY:
            from scipy.spatial import ConvexHull
            return float(ConvexHull(np.asarray(pts, dtype=float)).volume)
    except Exception:
        pass
    return None


class _SpectrumKey:
    """Platzhalter-Legendeneintrag: spektraler Farbverlauf statt grauem Feld."""


def _spectrum_handler():
    from matplotlib.legend_handler import HandlerBase
    from matplotlib.patches import Rectangle
    import colorsys

    class _H(HandlerBase):
        def create_artists(self, legend, orig_handle, xdescent, ydescent, width, height,
                           fontsize, trans):
            n = 14
            out = []
            for i in range(n):
                r, g, b = colorsys.hsv_to_rgb(0.0 + 0.78 * i / (n - 1), 0.75, 0.95)
                out.append(Rectangle((xdescent + i * width / n, ydescent), width / n + 0.4,
                                     height, facecolor=(r, g, b), edgecolor="none", transform=trans))
            return out
    return _H()


def draw_gamut_3d(ax, volume=None, volume_label=None, wire=None, wire_label=None,
                  dark=False, transparent=False, elev=24, azim=-62, spots=None, style=None):
    """Zeichnet die 3D-Gamutansicht in eine matplotlib-Axes3D: 'volume' als
    Flaeche in den echten Lab-Farben, 'wire' (Parametername aus Alt-Versionen)
    als transparent graues Huellvolumen (Profile wie ICCProfile).
    x = a*, y = b*, z = L*."""
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection, Line3DCollection
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    fg = "#e6e6e6" if dark else "#222222"
    grid_c = "#555a60" if dark else "#c8c8c8"
    pane = (0.16, 0.17, 0.19, 1.0) if dark else (0.96, 0.96, 0.96, 1.0)
    wire_c = "#f4f4f4" if dark else "#1c1c1c"
    bg = "#2b2d30" if dark else "#ffffff"
    ax.set_facecolor(bg)
    try:
        ax.computed_zorder = False
    except Exception:
        pass
    handles, rmax = [], 40.0
    handler_map, legend_labels = {}, []

    style = style or GAMUT_STYLE
    sv = _surface_for(volume, style)
    if sv is not None:
        n_l, n_h, _ = sv.shape
        P = np.concatenate([sv, sv[:, :1, :]], axis=1)       # Hue-Ring schliessen
        c = (P[:-1, :-1] + P[1:, :-1] + P[1:, 1:] + P[:-1, 1:]) / 4.0
        quads = np.stack([P[:-1, :-1], P[1:, :-1], P[1:, 1:], P[:-1, 1:]], axis=2).reshape(-1, 4, 3)
        quads = quads[..., [1, 2, 0]]                          # (L,a,b) -> (a,b,L)
        base = lab_to_srgb_display(c).reshape(-1, 3)
        if style == "gbd":                                     # beleuchtet: Schattierung nach Flaechennormale
            fc = _shade_quads(quads, base, 0.72 if transparent else 1.0)
            ec = fc
        else:
            fc = np.concatenate([base, np.ones((len(base), 1)) * (0.62 if transparent else 1.0)], axis=1)
            ec = fc
        coll = Poly3DCollection(quads, facecolors=fc, edgecolors=ec, linewidths=0.35)
        coll.set_zorder(1)
        ax.add_collection3d(coll)
        rmax = max(rmax, float(np.abs(sv[..., 1:]).max()))
        key = _SpectrumKey()
        handles.append(key)
        handler_map[_SpectrumKey] = _spectrum_handler()
        legend_labels.append(f"Volumen: {volume_label or ''}")
    sw = _surface_for(wire, style)
    if sw is not None:
        P = np.concatenate([sw, sw[:, :1, :]], axis=1)
        quads = np.stack([P[:-1, :-1], P[1:, :-1], P[1:, 1:], P[:-1, 1:]], axis=2).reshape(-1, 4, 3)
        quads = quads[..., [1, 2, 0]]
        shell = "#c8ccd2" if dark else "#7d838c"
        if style == "gbd":
            gray = np.tile(np.array([0.78, 0.80, 0.82] if dark else [0.46, 0.50, 0.55]), (len(quads), 1))
            hfc = _shade_quads(quads, gray, 0.26)
            hc = Poly3DCollection(quads, facecolors=hfc, edgecolors=hfc, linewidths=0.1)
        else:
            hc = Poly3DCollection(quads, facecolors=shell, edgecolors=shell, linewidths=0.15,
                                  alpha=0.30)
        hc.set_zorder(2)
        ax.add_collection3d(hc)
        rmax = max(rmax, float(np.abs(sw[..., 1:]).max()))
        handles.append(Patch(facecolor=shell, edgecolor="none", alpha=0.5))
        legend_labels.append(f"Hüllvolumen: {wire_label or ''}")

    if spots:
        rmax = max(rmax, _draw_spots_3d(ax, spots, fg, handles, legend_labels))

    lim = float(np.ceil(rmax / 20.0) * 20.0)
    ax.plot([0, 0], [0, 0], [0, 100], color="#888888", lw=1.0, zorder=3)
    ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim); ax.set_zlim(0, 100)
    ax.set_box_aspect((1, 1, 0.85))
    ax.set_xlabel("a*", color=fg); ax.set_ylabel("b*", color=fg); ax.set_zlabel("L*", color=fg)
    ax.tick_params(colors=fg, labelsize=8)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_pane_color(pane)
        axis._axinfo["grid"]["color"] = grid_c
        axis._axinfo["grid"]["linewidth"] = 0.5
    ax.view_init(elev=elev, azim=azim)
    if handles:
        leg = ax.legend(handles, legend_labels, handler_map=handler_map, handlelength=2.4, loc="upper left",
                        fontsize=8, frameon=False)
        for t in leg.get_texts():
            t.set_color(fg)
    return handles


def _draw_spots_3d(ax, spots, fg, handles, legend_labels):
    """Spotfarben im 3D-Gamut: Referenz (Ring), Profil-Vorhersage (Raute), Messung (Punkt,
    Rand in der Farbe des Reports A/B); Linie Referenz -> Messung, gepunktet Referenz -> Vorhersage.
    spots: Liste von Dicts mit ref, meas, pred (oder None), tag_color. x = a*, y = b*, z = L*."""
    from matplotlib.lines import Line2D
    rmax = 0.0

    def hexes(labs):
        return [tuple(c) for c in lab_to_srgb_display(np.array(labs, float)).reshape(-1, 3)]

    seen_ref = set()
    refs = []
    for s in spots:
        if s["name"] not in seen_ref:
            seen_ref.add(s["name"]); refs.append(s["ref"])
    if refs:
        R = np.array(refs, float)
        ax.scatter(R[:, 1], R[:, 2], R[:, 0], s=70, facecolors="none", edgecolors=hexes(R),
                   linewidths=2.0, depthshade=False, zorder=6)
        rmax = max(rmax, float(np.abs(R[:, 1:]).max()))
    for s in spots:
        r, m, p = np.array(s["ref"], float), np.array(s["meas"], float), s.get("pred")
        ax.plot([r[1], m[1]], [r[2], m[2]], [r[0], m[0]], color=s["tag_color"], lw=1.1,
                alpha=0.9, zorder=5)
        if p is not None:
            p = np.array(p, float)
            ax.plot([r[1], p[1]], [r[2], p[2]], [r[0], p[0]], color=fg, lw=0.7, alpha=0.55,
                    linestyle=(0, (1, 2)), zorder=5)
            ax.scatter([p[1]], [p[2]], [p[0]], s=30, marker="D", c=[hexes([p])[0]],
                       edgecolors=fg, linewidths=0.7, depthshade=False, zorder=7)
            rmax = max(rmax, float(np.abs(p[1:]).max()))
        ax.scatter([m[1]], [m[2]], [m[0]], s=46, marker="o", c=[hexes([m])[0]],
                   edgecolors=s["tag_color"], linewidths=1.6, depthshade=False, zorder=8)
        rmax = max(rmax, float(np.abs(m[1:]).max()))
    handles.append(Line2D([], [], marker="o", markerfacecolor="none", markeredgecolor=fg,
                          markeredgewidth=1.6, markersize=8, linestyle="none"))
    legend_labels.append("Spotfarbe: Referenz (Ring)")
    if any(s.get("pred") is not None for s in spots):
        handles.append(Line2D([], [], marker="D", markerfacecolor="none", markeredgecolor=fg,
                              markersize=5, linestyle="none"))
        legend_labels.append("Spotfarbe: Profil-Vorhersage (Raute)")
    handles.append(Line2D([], [], marker="o", markerfacecolor=fg, markeredgecolor=fg,
                          markersize=6, linestyle="none"))
    legend_labels.append("Spotfarbe: Messung (Punkt)")
    return rmax


def chart_gamut_3d(volume, volume_label, wire=None, wire_label=None, elev=24, azim=-62,
                   transparent=False, style=None):
    """3D-Gamutansicht als PNG (base64) fuer den HTML-Report - heller
    Hintergrund, gleiche Zeichenroutine wie im GUI; Blickwinkel (elev/azim)
    kann aus der GUI uebernommen werden."""
    if not HAVE_MPL or (volume is None and wire is None):
        return None
    fig = plt.figure(figsize=(8.0, 7.2))
    ax = fig.add_subplot(111, projection="3d")
    draw_gamut_3d(ax, volume, volume_label, wire, wire_label, dark=False,
                  transparent=transparent, elev=elev, azim=azim, style=style)
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


# ---------------------------------------------------------------------------
# 7. HTML-Report
# ---------------------------------------------------------------------------

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, Arial, sans-serif; max-width: 980px;
         margin: 2rem auto; padding: 0 1rem; color: #1a1a1a; line-height: 1.5; }}
  h1 {{ font-size: 1.5rem; border-bottom: 2px solid #333; padding-bottom: .3rem; }}
  h2 {{ font-size: 1.15rem; margin-top: 2rem; color: #333; }}
  table {{ border-collapse: collapse; width: 100%; margin: .8rem 0; font-size: .9rem; }}
  th, td {{ border: 1px solid #ddd; padding: .4rem .6rem; text-align: left; }}
  th {{ background: #f2f2f2; }}
  img {{ max-width: 100%; margin: .8rem 0; border: 1px solid #eee; }}
  .warn {{ color: #b02a00; font-weight: 600; }}
  .muted {{ color: #777; font-size: .85rem; }}
  code {{ background: #f5f5f5; padding: .1rem .3rem; border-radius: 3px; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""


def _table(rows, header=None):
    h = ""
    if header:
        h = "<tr>" + "".join(f"<th>{c}</th>" for c in header) + "</tr>"
    body = ""
    for row in rows:
        body += "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>"
    return f"<table>{h}{body}</table>"


def _certify_html(entries):
    """Abschnitt 'Zertifizierung' (PrintFactory Certify) - entries siehe certify_view."""
    if not entries:
        return ""
    import certify_view
    return certify_view.report_section_html(entries)


def _spot_html(cal):
    if not cal.spot_settings:
        return ""
    rows = [[k, v] for k, v in cal.spot_settings.items()]
    out = "<h2>Spot-Color-Einstellungen</h2>" + _table(rows, header=["Einstellung", "Wert"])
    if "SpotCleaning" not in cal.spot_settings:
        out += '<p class="muted">SpotCleaning ist in dieser PMM nicht gesetzt.</p>'
    return out


def _variants_html(cal, title="Profile/Varianten"):
    if not cal.variants:
        return ""
    cols, rows, notes, warns = analyze_variants(cal.variants)
    out = f"<h2>{title}</h2>" + _table(rows, header=["Variante"] + cols)
    for n in notes:
        out += f'<p class="muted">\u2139\ufe0f {n}</p>'
    for w in warns:
        out += f'<p class="warn">\u26a0 {w}</p>'
    return out


def _a2b0_html(a2b0):
    if not a2b0:
        return ""
    out = "<h2>A2B0-Vergleich der Druckerprofile</h2>"
    if "error" in a2b0:
        return out + f'<p class="muted">Nicht möglich: {a2b0["error"]}.</p>'
    out += _table([
        ["Gitterknoten", f"{a2b0['nodes']:,} ({a2b0['in_ch']} Kanäle, Raster {a2b0['grid']})"],
        ["Mittlere Abweichung", f"{a2b0['mean']:.2f}"], ["Median", f"{a2b0['median']:.2f}"],
        ["95%-Perzentil", f"{a2b0['p95']:.2f}"], ["Maximum", f"{a2b0['max']:.2f}"],
        ["Maximum bei Gerätewerten (Kanal 1\u2013%d, %%)" % a2b0["in_ch"],
         str(a2b0["max_node_percent"])],
    ], header=["Kennzahl", f"{a2b0['metric']} A vs. B"])
    out += "<h3>Nach Helligkeitsbereichen (L* von A)</h3>" + _table(
        [[b["band"], f"{b['n']:,}", f"{b['mean']:.2f}", f"{b['p95']:.2f}", f"{b['max']:.2f}"]
         for b in a2b0["bands"]], header=["Bereich", "Knoten", "Mittel", "p95", "Max"])
    if a2b0.get("inklimit_note"):
        out += f'<p class="warn">\u26a0 {a2b0["inklimit_note"]}</p>'
    out += ('<p class="muted">Farbdifferenz zwischen den Lab-Werten desselben Geräte-Gitterpunkts '
            'in beiden Profilen - zeigt, wie stark sich zwei ICC-Berechnungen bei identischen '
            'Gerätewerten tatsächlich unterscheiden. Die dunkelsten Bänder enthalten Knoten über '
            'dem TotalInkLimit, die real nicht druckbar sind; die helleren Bänder sind '
            'praxisrelevanter.</p>')
    return out


def _gamut3d_section(img_b64, note=""):
    if not img_b64:
        return ""
    return ("<h2>3D-Gamut</h2>" + (f'<p class="muted">{note}</p>' if note else "")
            + f'<img src="data:image/png;base64,{img_b64}">')


_GAMUT3D_NOTE = ("Gamut-Oberfläche in Lab (x = a*, y = b*, Hoehe = L*), aus den abgetasteten Geraeteflaechen des Profils "
                 "(Tintensumme bis TotalInkLimit) als Segment-Maximum um die Mitte der L-Achse, beleuchtet. "
                 "Das Volumen ist in den echten Lab-Farben eingefaerbt (Farben ausserhalb von sRGB "
                 "am Bildschirm in der Chroma reduziert), das transparent graue Hüllvolumen zeigt das Vergleichsprofil.")


def build_info_report(path, out_path, reference_path=None, reference_space=None, loaded=None,
                       l_values=(), l_tolerance=5.0, gamut3d_b64=None, certify=None):
    pmm, cal, icc_profiles = loaded if loaded is not None else load_pmm(path)
    body = f"<h1>PMM-Analyse: {path}</h1>"
    body += "<h2>Enthaltene Dateien</h2><pre>" + pmm.summary_files() + "</pre>"

    if (cal.total_ink_limit is not None or cal.gamut_volume is not None
            or cal.profile_group or cal.creation or cal.modification or cal.target_fields
            or cal.header_fields.get("Mode") or cal.header_fields.get("ModeName")):
        kv_rows = []
        if cal.profile_group:
            kv_rows.append(["Druckermodell (ProfileGroup)", cal.profile_group])
        mode_name = cal.header_fields.get("Mode") or cal.header_fields.get("ModeName")
        if mode_name:
            kv_rows.append(["Mode", mode_name if isinstance(mode_name, str) else str(mode_name)])
        if "Quality" in cal.driver_settings:
            kv_rows.append(["Quality-Rohwert im Treiber", cal.driver_settings["Quality"]])
        if cal.total_ink_limit is not None:
            kv_rows.append(["TotalInkLimit (TAC-Obergrenze der Linearisierung)",
                             f"{cal.total_ink_limit:.0f}%"])
        if cal.gamut_volume is not None:
            kv_rows.append(["GamutVolume (PrintFactory-eigene Kennzahl)",
                             f"{cal.gamut_volume:,.0f}"])
        else:
            kv_rows.append(["GamutVolume (PrintFactory-eigene Kennzahl)",
                             "nicht in der PMM vorhanden"])
        if cal.creation:
            kv_rows.append(["Kalibrierung erstellt", cal.creation])
        if cal.modification:
            kv_rows.append(["Kalibrierung zuletzt geändert", cal.modification])
        if cal.target_fields:
            instr = f", {cal.target_instrument}" if cal.target_instrument else ""
            filt = f" ({cal.target_filter})" if cal.target_filter else ""
            kv_rows.append(["Messtarget", f"{cal.target_fields} Felder{instr}{filt}"])
        body += "<h2>Kenndaten</h2>" + _table(kv_rows)

    if cal.driver_settings:
        general, density, warnings = _summarize_driver_settings(cal.driver_settings)
        if general or density:
            body += "<h2>Treiber-Einstellungen (DriverSettings)</h2>"
            if general:
                body += _table(general)
            if density:
                body += "<h3>Dichte-Anpassungen (DensityAdjust*)</h3>"
                body += _table([[c, f"{v}%"] for c, v in density], header=["Kanal", "Wert"])
                if warnings:
                    cls = ' class="warn"'
                    body += (f'<p{cls}>Achtung: Dichte-Anpassung ungleich 100% bei '
                             f'{", ".join(warnings)} - das verschiebt die Farbe zusätzlich '
                             f'zur Linearisierung, unabhängig vom ICC-Profil.</p>')

    if cal.tunings:
        body += "<h2>Tunings (DeviceLink-Normalisierung)</h2>"
        trows = [[t.tuning_id, t.normalization_name or "-", t.normalization_space or "-",
                  t.devicelink_filename or "-", t.gray_correction or "-"] for t in cal.tunings]
        body += _table(trows, header=["ID", "Referenzprofil", "Farbraum", "DeviceLink-Datei",
                                       "GrayCorrection"])

    body += _spot_html(cal)
    body += _variants_html(cal)

    body += "<h2>Linearisierung</h2>"
    rows = []
    any_narrow = False
    any_missing_tc = False
    for name, cl in cal.colors.items():
        solid = cl.ink_points[-1] if cl.ink_points else None
        cutback = f"{cl.target_curve[-1][1]*100:.1f}%" if len(cl.target_curve) > 1 else "-"
        if missing_targetcurve_warning(cl.linearize_by, cl.target_curve):
            cutback = '<span class="warn">⚠ fehlt</span>'
            any_missing_tc = True
        clip_str = f"{cl.clip:.0f}%" if cl.clip is not None else "-"
        if search_range_too_narrow(cl.clip, cl.max_ink_end):
            clip_str = f'<span class="warn">⚠ {clip_str}</span>'
            any_narrow = True
        dark_str = f"{cl.dark_ink_start:.0f}%" if cl.dark_ink_start is not None else "-"
        cmax = chroma_max_info(cl.ink_points)
        if cmax:
            cmax_str = f"{cmax['peak_ink']:.0f}% (C*={cmax['peak_chroma']:.1f})"
            if cmax["folds"]:
                cmax_str = f'<span class="warn">⚠ {cmax_str}</span>'
        else:
            cmax_str = "-"
        rows.append([
            name, cl.linearize_by or "-", _fmt_lab(cl.target_lab),
            _fmt_lab(solid[1:4]) if solid else "-", clip_str, dark_str, cutback, cmax_str,
            f"{cl.max_ink_start}-{cl.max_ink_end}%" if cl.max_ink_start is not None else "-",
        ])
        # Light-Tinten-Varianten (eigene <Ink>-Bloecke ohne eigenen Settings-
        # Block - LinearizeBy/Target/DarkInkStart/Cutback/Such-Bereich teilen
        # sie sich mit dem Hauptkanal, daher dort "-"; Solid Lab, Clip und
        # Chroma-Maximum haben sie aber eigenstaendig.
        for si in cl.sub_inks:
            if si.name == name:
                continue
            si_solid = si.ink_points[-1] if si.ink_points else None
            si_clip = f"{si.clip:.0f}%" if si.clip is not None else "-"
            if search_range_too_narrow(si.clip, cl.max_ink_end):
                si_clip = f'<span class="warn">⚠ {si_clip}</span>'
                any_narrow = True
            si_cmax = chroma_max_info(si.ink_points)
            if si_cmax:
                si_cmax_str = f"{si_cmax['peak_ink']:.0f}% (C*={si_cmax['peak_chroma']:.1f})"
                if si_cmax["folds"]:
                    si_cmax_str = f'<span class="warn">⚠ {si_cmax_str}</span>'
            else:
                si_cmax_str = "-"
            rows.append([
                f"↳ {si.name}", "-", "-",
                _fmt_lab(si_solid[1:4]) if si_solid else "-", si_clip, "-", "-", si_cmax_str, "-",
            ])
    body += _table(rows, header=["Kanal", "LinearizeBy", "Target Lab", "Solid Lab (gemessen)",
                                  "Sättigungspunkt (Clip)", "DarkInkStart", "Cutback @100%",
                                  "Chroma-Maximum", "Such-Bereich"])
    body += ('<p class="muted">Light-Tinten-Varianten (↳) teilen sich Linearisierungsmethode, '
             'Zielwert, DarkInkStart, Cutback und Such-Bereich mit ihrem Hauptkanal - nur '
             'Solid Lab, Sättigungspunkt und Chroma-Maximum sind eigenständig.</p>')
    if any_missing_tc:
        body += ('<p class="warn">⚠ bei Cutback @100%: SCTV-linearisierter Kanal ohne '
                 'TargetCurve-Tag - unklar, ob/wie stark PrintFactory diesen Kanal beim '
                 'Tonwert gekappt hat. Kommt beobachtungsgemäß eher bei früh begrenzten '
                 'Kanälen vor (siehe Sättigungspunkt).</p>')
    if any_narrow:
        body += ('<p class="warn">⚠ bei Sättigungspunkt: der Clip liegt direkt am oberen Rand '
                 'des Suchbereichs (Such-Bereich-Spalte) - möglicherweise wurde die echte '
                 'physikalische Sättigung nicht erreicht, weil der Suchbereich zu eng gewählt '
                 'war. MaxInkVolumeEnd für einen erneuten Messdurchlauf ggf. großzügiger setzen.</p>')
    body += ('<p class="muted">⚠ bei Chroma-Maximum: die Chroma (C*) erreicht ihr Maximum '
             'deutlich vor dem Sättigungspunkt und fällt danach leicht zurück ("Gamut-Faltung") '
             '- ein bekanntes Phänomen v.a. bei Cyan. Das erklärt, warum ein tonwertbasierter '
             'Cutback und ein gamutbasierter Clip bei diesem Kanal auseinanderlaufen können.</p>')

    # Saettigungspunkt-Uebersicht inkl. Light-Tinten (eigene <Ink>-Bloecke ohne
    # eigenen Settings-Block, aber mit eigenem Clip-Wert)
    clip_rows = []
    for name, cl in cal.colors.items():
        for si in cl.sub_inks:
            clip_rows.append([si.name, f"{si.clip:.0f}%" if si.clip is not None else "-",
                              f"{si.result_end:.0f}%" if si.result_end is not None else "-"])
    if clip_rows:
        body += "<h3>Sättigungspunkte und Ink clip aller Tintenkanäle (inkl. Light-Varianten)</h3>"
        body += _table(clip_rows, header=["Tinte", "Clip (Sättigungspunkt)",
                                          "Ink clip (Druck bei 100 % Eingabe)"])
        body += ('<p class="muted">Der Clip-Wert ist das von PrintFactory bei der '
                 'Linearisierung ermittelte Ink-Volumen, ab dem keine weitere '
                 'Dichtezunahme mehr messbar war - hier begrenzt PrintFactory den '
                 'jeweiligen Kanal.</p>')

    tcs = tonal_corrections(cal)
    body += "<h3>Dot-Gain-Korrektur (aus der PMM)</h3>"
    if tcs:
        body += _table([[n, tonal_inner_text(pts)] for n, pts in tcs.items()],
                       header=["Kanal", "Eingang→Ausgang [%]"])
    else:
        body += '<p class="muted">Keine Dot-Gain-Korrektur in der PMM (alle Kurven linear).</p>'

    img = chart_linearization([cal], [path.split("/")[-1]])
    if img:
        body += f'<img src="data:image/png;base64,{img}">'

    reference, reference_label = _resolve_reference(reference_path, reference_space)
    body += "<h2>ICC-Profile</h2>"
    prtr = None
    for p in icc_profiles:
        rows = [
            ["Klasse", p.profile_class], ["Farbraum -> PCS", f"{p.color_space} -> {p.pcs}"],
            ["Beschreibung", p.description], ["Erstellt", p.created],
            ["Weisspunkt", _fmt_lab(p.white_lab)], ["Schwarzpunkt", _fmt_lab(p.black_lab)],
            ["Gamut-Huellvolumen", f"{p.gamut_hull_volume:,.0f} Lab^3" if p.gamut_hull_volume else "-"],
        ]
        if p.profile_class == "prtr":
            wd = white_point_delta(p, reference)
            if wd:
                rows.append([f"Weißpunkt-Abweichung zu {reference_label}",
                             f"\u0394E2000 = {wd['dE00']:.2f} (\u0394E76 = {wd['dE76']:.2f}; "
                             f"\u0394L* {wd['dL']:+.2f}, \u0394a* {wd['da']:+.2f}, "
                             f"\u0394b* {wd['db']:+.2f})"])
        body += f"<h3>{p.filename}</h3>" + _table(rows)
        if p.profile_class == "prtr" and p.gamut_points_lab is not None:
            prtr = p

    if prtr:
        if gamut3d_b64 is None:
            vp, vr = profile_hull_volume(prtr), profile_hull_volume(reference)
            if reference is not None and vp is not None and vr is not None and vr < vp:
                gamut3d_b64 = chart_gamut_3d(reference, reference_label, prtr, prtr.filename,
                                             transparent=True)      # kleineres Volumen farbig
            else:
                gamut3d_b64 = chart_gamut_3d(prtr, prtr.filename, reference, reference_label,
                                             transparent=reference is not None)
        body += _gamut3d_section(gamut3d_b64, _GAMUT3D_NOTE)
        if l_values:
            body += "<h2>Gamut nach Helligkeitsstufen (L*-Schnitte)</h2>"
            body += ('<p class="muted">Iso-Helligkeitsschnitte statt einer Huelle ueber alle '
                     'L*-Werte - zeigt den bei genau dieser Helligkeit tatsaechlich nutzbaren '
                     'Farbraum. Mit gamt-Tag exakt; bei Punktwolken (A2B0-Fallback, RGB-Referenzen) '
                     'wird je Hue-Sektor aus den naechstgelegenen Randpunkten unter- und '
                     'oberhalb (Suchbereich \u00b1{:.0f}) linear auf den Ziel-L* interpoliert.</p>'.format(l_tolerance))
            img = chart_gamut_lightness_slices([prtr], [prtr.filename], reference=reference,
                                                reference_label=reference_label,
                                                l_values=l_values, l_tolerance=l_tolerance)
            if img:
                body += f'<img src="data:image/png;base64,{img}">'

    body += _certify_html(certify)
    html = HTML_TEMPLATE.format(title=f"PMM-Analyse: {path}", body=body)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\nHTML-Report geschrieben: {out_path}")


def build_compare_report(path_a, path_b, out_path, result=None, reference_path=None,
                          reference_space=None, l_values=(), l_tolerance=5.0, gamut3d_b64=None,
                          certify=None):
    if result is None:
        result = compare_pmms(path_a, path_b, reference_path=reference_path,
                              reference_space=reference_space)
    cal_a, cal_b = result["cal_a"], result["cal_b"]
    label_a, label_b = path_a.split("/")[-1], path_b.split("/")[-1]

    body = f"<h1>PMM-Vergleich</h1><p><b>A:</b> {path_a}<br><b>B:</b> {path_b}</p>"

    if (cal_a.total_ink_limit is not None or cal_b.total_ink_limit is not None
            or cal_a.gamut_volume is not None or cal_b.gamut_volume is not None
            or cal_a.profile_group or cal_b.profile_group
            or cal_a.creation or cal_b.creation):
        kv_rows = []
        if cal_a.profile_group or cal_b.profile_group:
            kv_rows.append(["Druckermodell (ProfileGroup)",
                             cal_a.profile_group or "-", cal_b.profile_group or "-"])
        mode_a = cal_a.header_fields.get("Mode") or cal_a.header_fields.get("ModeName")
        mode_b = cal_b.header_fields.get("Mode") or cal_b.header_fields.get("ModeName")
        if mode_a or mode_b:
            kv_rows.append(["Mode", str(mode_a) if mode_a else "-", str(mode_b) if mode_b else "-"])
        if "Quality" in cal_a.driver_settings or "Quality" in cal_b.driver_settings:
            qa = cal_a.driver_settings.get("Quality", "-")
            qb = cal_b.driver_settings.get("Quality", "-")
            cls = ' class="warn"' if qa != qb else ""
            kv_rows.append(["Quality-Rohwert im Treiber", f'<span{cls}>{qa}</span>',
                             f'<span{cls}>{qb}</span>'])
        tia = f"{cal_a.total_ink_limit:.0f}%" if cal_a.total_ink_limit is not None else "-"
        tib = f"{cal_b.total_ink_limit:.0f}%" if cal_b.total_ink_limit is not None else "-"
        kv_rows.append(["TotalInkLimit (TAC-Obergrenze der Linearisierung)", tia, tib])
        gva = (f"{cal_a.gamut_volume:,.0f}" if cal_a.gamut_volume is not None
               else "nicht in der PMM vorhanden")
        gvb = (f"{cal_b.gamut_volume:,.0f}" if cal_b.gamut_volume is not None
               else "nicht in der PMM vorhanden")
        kv_rows.append(["GamutVolume (PrintFactory-eigene Kennzahl)", gva, gvb])
        if cal_a.creation or cal_b.creation:
            kv_rows.append(["Kalibrierung erstellt", cal_a.creation or "-", cal_b.creation or "-"])
        if cal_a.modification or cal_b.modification:
            kv_rows.append(["Kalibrierung zuletzt geändert",
                             cal_a.modification or "-", cal_b.modification or "-"])
        if cal_a.target_fields or cal_b.target_fields:
            fa = f"{cal_a.target_fields} Felder" if cal_a.target_fields else "-"
            fb = f"{cal_b.target_fields} Felder" if cal_b.target_fields else "-"
            kv_rows.append(["Messtarget", fa, fb])
        body += "<h2>Kenndaten</h2>" + _table(kv_rows, header=["", f"A: {label_a}", f"B: {label_b}"])
        body += ('<p class="muted">GamutVolume ist eine PrintFactory-eigene Kennzahl, keine '
                 'gemeinsame Skala mit dem weiter unten berechneten Lab³-Hüllvolumen aus A2B0.</p>')

    _, _, warn_a = _summarize_driver_settings(cal_a.driver_settings)
    _, _, warn_b = _summarize_driver_settings(cal_b.driver_settings)
    if warn_a or warn_b:
        body += "<h2>Treiber-Dichte-Anpassungen ungleich 100% (DensityAdjust*)</h2>"
        wrows = []
        if warn_a:
            wrows.append(["A: " + label_a, ", ".join(warn_a)])
        if warn_b:
            wrows.append(["B: " + label_b, ", ".join(warn_b)])
        body += _table(wrows)
        body += ('<p class="warn">Das verschiebt die Farbe zusätzlich zur Linearisierung, '
                 'unabhängig vom ICC-Profil.</p>')

    same_printer_family = (cal_a.profile_group and cal_b.profile_group
                            and cal_a.profile_group == cal_b.profile_group)
    driver_diffs = [d for d in diff_driver_settings(cal_a.driver_settings, cal_b.driver_settings)
                     if not d[0].startswith(_DENSITY_ADJUST_PREFIX)]
    if driver_diffs and same_printer_family:
        body += "<h2>Treiber-Einstellungen unterscheiden sich</h2>"
        drows = [[k, va if va is not None else "-", vb if vb is not None else "-"]
                 for k, va, vb in driver_diffs]
        body += _table(drows, header=["Feld", f"A: {label_a}", f"B: {label_b}"])
        body += ('<p class="muted">Kann ein Hinweis sein, dass ein Mode-Name manuell angelegt, '
                 'das dahinterliegende Treiber-Setting (z.B. Quality/Bi-direction/Screen) aber '
                 'nicht mit angepasst wurde.</p>')

    if cal_a.tunings or cal_b.tunings:
        body += "<h2>Tunings (DeviceLink-Normalisierung)</h2>"
        tunings_a = {t.tuning_id: t for t in cal_a.tunings}
        tunings_b = {t.tuning_id: t for t in cal_b.tunings}
        differing_ids = {tid for tid in set(tunings_a) & set(tunings_b)
                          if tunings_a[tid].gray_correction != tunings_b[tid].gray_correction}
        trows = []
        for label, cal in ((f"A: {label_a}", cal_a), (f"B: {label_b}", cal_b)):
            for t in cal.tunings:
                gc = t.gray_correction or "-"
                if t.tuning_id in differing_ids:
                    gc = f'<span class="warn">⚠ {gc}</span>'
                trows.append([label, t.tuning_id, t.normalization_name or "-",
                              t.devicelink_filename or "-", gc])
        body += _table(trows, header=["PMM", "ID", "Referenzprofil", "DeviceLink-Datei",
                                       "GrayCorrection"])
        if differing_ids:
            body += ('<p class="warn">⚠ GrayCorrection unterscheidet sich zwischen A und B bei: '
                     f'{", ".join(sorted(differing_ids))}.</p>')

    if cal_a.spot_settings or cal_b.spot_settings:
        body += "<h2>Spot-Color-Einstellungen</h2>"
        keys = sorted(set(cal_a.spot_settings) | set(cal_b.spot_settings))
        srows = []
        for k in keys:
            va, vb = cal_a.spot_settings.get(k), cal_b.spot_settings.get(k)
            if va != vb:
                srows.append([k, f'<span class="warn">{va if va is not None else "-"}</span>',
                              f'<span class="warn">{vb if vb is not None else "-"}</span>'])
            else:
                srows.append([k, va, vb])
        body += _table(srows, header=["Einstellung", f"A: {label_a}", f"B: {label_b}"])
        if any(r[1] != r[2] for r in srows):
            body += ('<p class="warn">⚠ Spot-Color-Einstellungen unterscheiden sich zwischen A '
                     'und B - das beeinflusst Volltonflächen/Spotfarben unabhängig von der '
                     'Linearisierung.</p>')
    if cal_a.variants or cal_b.variants:
        body += _variants_html(cal_a, f"Profile/Varianten A: {label_a}")
        body += _variants_html(cal_b, f"Profile/Varianten B: {label_b}")
        vd = result.get("variant_diffs") or []
        if vd:
            body += "<h3>Unterschiede der Varianten zwischen A und B</h3>" + _table(
                [[n, k, f'<span class="warn">{a if a is not None else "-"}</span>',
                  f'<span class="warn">{b if b is not None else "-"}</span>'] for n, k, a, b in vd],
                header=["Variante", "Einstellung", "A", "B"])
        else:
            body += '<p class="muted">Die Varianten sind in A und B identisch.</p>'

    body += "<h2>Solidfarben (dE76, jeweils beim Sättigungspunkt/Clip)</h2>"
    rows = []
    for name in result["common_colors"]:
        ca, cb = cal_a.colors[name], cal_b.colors[name]
        if ca.ink_points and cb.ink_points:
            pa, pb = ca.ink_points[-1], cb.ink_points[-1]
            clip_a_v = ca.clip if ca.clip is not None else pa[0]
            clip_b_v = cb.clip if cb.clip is not None else pb[0]
            de = result["delta_e"].get(name, float("nan"))
            cls = ' class="warn"' if de > 3 else ""
            note = " \u2139\ufe0f unterschiedl. Sättigungspunkt" if abs(clip_a_v-clip_b_v) > 5 else ""
            rows.append([name, f"{_fmt_lab(pa[1:4])} ({clip_a_v:.0f}%)",
                         f"{_fmt_lab(pb[1:4])} ({clip_b_v:.0f}%)",
                         f'<span{cls}>{de:.2f}</span>{note}'])
    body += _table(rows, header=["Kanal", f"A: {label_a}", f"B: {label_b}", "\u0394E76"])
    body += ('<p class="muted">Der Sättigungspunkt (Clip-Wert aus der PMM) ist das '
             'Ink-Volumen, bei dem PrintFactory den Kanal begrenzt hat, weil keine '
             'weitere Dichtezunahme mehr messbar war - das ist der jeweils echte '
             'Solid-Wert, auch wenn das Niveau zwischen den Kanälen/Druckern variiert.</p>')

    clip_a, clip_b = result.get("clip_a", {}), result.get("clip_b", {})
    if clip_a or clip_b:
        body += "<h3>Sättigungspunkte aller Tintenkanäle (inkl. Light-Varianten)</h3>"
        ink_a = {si.name: si.result_end for cl in result["cal_a"].colors.values()
                 for si in cl.sub_inks if si.result_end is not None}
        ink_b = {si.name: si.result_end for cl in result["cal_b"].colors.values()
                 for si in cl.sub_inks if si.result_end is not None}
        crows = []
        for iname in result.get("all_ink_names", []):
            va = f"{clip_a[iname]:.0f}%" if clip_a.get(iname) is not None else "-"
            vb = f"{clip_b[iname]:.0f}%" if clip_b.get(iname) is not None else "-"
            ia = f"{ink_a[iname]:.0f}%" if iname in ink_a else "-"
            ib = f"{ink_b[iname]:.0f}%" if iname in ink_b else "-"
            crows.append([iname, va, vb, ia, ib])
        body += _table(crows, header=["Tinte", f"Clip A: {label_a}", f"Clip B: {label_b}",
                                      "Ink clip A", "Ink clip B"])

    ta, tb = tonal_corrections(cal_a), tonal_corrections(cal_b)
    body += "<h3>Dot-Gain-Korrektur (aus der PMM)</h3>"
    if ta or tb:
        trows = []
        for tname in sorted(set(ta) | set(tb), key=lambda n: (n != "Master", _ink_sort_key(n))):
            trows.append([tname, tonal_inner_text(ta[tname]) if tname in ta else "linear",
                          tonal_inner_text(tb[tname]) if tname in tb else "linear"])
        body += _table(trows, header=["Kanal", f"A: {label_a}", f"B: {label_b}"])
    else:
        body += '<p class="muted">Keine Dot-Gain-Korrektur in den PMMs (alle Kurven linear).</p>'

    dark_rows = []
    for name in sorted(set(cal_a.colors) | set(cal_b.colors), key=_ink_sort_key):
        da = cal_a.colors[name].dark_ink_start if name in cal_a.colors else None
        db = cal_b.colors[name].dark_ink_start if name in cal_b.colors else None
        if da is not None or db is not None:
            dark_rows.append([name, f"{da:.0f}%" if da is not None else "-",
                               f"{db:.0f}%" if db is not None else "-"])
    if dark_rows:
        body += "<h3>DarkInkStart (Übergang zur Light-Tinte)</h3>"
        body += _table(dark_rows, header=["Kanal", f"A: {label_a}", f"B: {label_b}"])

    img = chart_linearization([cal_a, cal_b], [label_a, label_b])
    if img:
        body += f'<img src="data:image/png;base64,{img}">'

    body += "<h2>Gamut-Vergleich</h2>"
    prtr_a, prtr_b = result["prtr_a"], result["prtr_b"]
    if prtr_a and prtr_b:
        wp_rows = [
            ["Weißpunkt", _fmt_lab(prtr_a.white_lab) if prtr_a.white_lab else "-",
             _fmt_lab(prtr_b.white_lab) if prtr_b.white_lab else "-"],
            ["Schwarzpunkt", _fmt_lab(prtr_a.black_lab) if prtr_a.black_lab else "-",
             _fmt_lab(prtr_b.black_lab) if prtr_b.black_lab else "-"],
        ]
        wda, wdb = result.get("white_delta_a"), result.get("white_delta_b")
        if wda or wdb:
            fmt_wd = lambda wd: (f"\u0394E2000 = {wd['dE00']:.2f} (\u0394L* {wd['dL']:+.2f}, "  # noqa: E731
                                  f"\u0394a* {wd['da']:+.2f}, \u0394b* {wd['db']:+.2f})") if wd else "-"
            wp_rows.append([f"Weißpunkt-Abweichung zu {result.get('white_ref_label')}",
                            fmt_wd(wda), fmt_wd(wdb)])
        body += _table(wp_rows, header=["", f"A: {label_a}", f"B: {label_b}"])
        va, vb = prtr_a.gamut_hull_volume, prtr_b.gamut_hull_volume
        if va is not None and vb is not None:
            body += _table([
                [label_a, f"{va:,.0f} Lab^3"],
                [label_b, f"{vb:,.0f} Lab^3"],
                ["Differenz B vs A", f"{(vb/va-1)*100:+.1f}%"],
            ])
        else:
            body += _table([
                [label_a, f"{va:,.0f} Lab^3" if va is not None else "-"],
                [label_b, f"{vb:,.0f} Lab^3" if vb is not None else "-"],
            ])
            body += ('<p class="muted">Hüllvolumen für mind. eine Datei nicht berechenbar - '
                     'die Gamut-Charts unten funktionieren trotzdem, da sie nicht auf dem '
                     'Volumen beruhen.</p>')
        reference, reference_label = _resolve_reference(reference_path, reference_space)
        if gamut3d_b64 is None:
            va = profile_hull_volume(prtr_a)
            vb = profile_hull_volume(prtr_b)
            if va is not None and vb is not None and vb < va:     # kleineres Volumen farbig
                gamut3d_b64 = chart_gamut_3d(prtr_b, label_b, prtr_a, label_a, transparent=True)
            else:
                gamut3d_b64 = chart_gamut_3d(prtr_a, label_a, prtr_b, label_b, transparent=True)
        body += _gamut3d_section(gamut3d_b64, _GAMUT3D_NOTE)
        if l_values:
            body += "<h2>Gamut nach Helligkeitsstufen (L*-Schnitte)</h2>"
            body += ('<p class="muted">Iso-Helligkeitsschnitte statt einer Huelle ueber alle '
                     'L*-Werte - zeigt den bei genau dieser Helligkeit tatsaechlich nutzbaren '
                     'Farbraum. Mit gamt-Tag exakt; bei Punktwolken (A2B0-Fallback, RGB-Referenzen) '
                     'wird je Hue-Sektor aus den naechstgelegenen Randpunkten unter- und '
                     'oberhalb (Suchbereich \u00b1{:.0f}) linear auf den Ziel-L* interpoliert.</p>'.format(l_tolerance))
            img = chart_gamut_lightness_slices([prtr_a, prtr_b], [label_a, label_b],
                                                reference=reference, reference_label=reference_label,
                                                l_values=l_values, l_tolerance=l_tolerance)
            if img:
                body += f'<img src="data:image/png;base64,{img}">'
    else:
        body += "<p class='muted'>Kein Gamut-Vergleich moeglich (fehlendes prtr-ICC-Profil in A oder B).</p>"

    body += _a2b0_html(result.get("a2b0"))
    body += _certify_html(certify)

    html = HTML_TEMPLATE.format(title="PMM-Vergleich", body=body)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\nHTML-Report geschrieben: {out_path}")


# ---------------------------------------------------------------------------
# 8. CLI
# ---------------------------------------------------------------------------

def _load_certify(paths, cal_a, cal_b):
    """Certify-PDFs einlesen (CLI): Zusammenfassung ausgeben, Eintraege fuer den Report."""
    if not paths:
        return None
    try:
        import certify_view
        entries = certify_view.build_entries(paths[:2], cal_a, cal_b)
        print(certify_view.console_summary(entries))
        return entries
    except Exception as e:
        print(f"  [Warnung] Certify-Report konnte nicht gelesen werden: {e}", file=sys.stderr)
        return None


def main():
    parser = argparse.ArgumentParser(
        description="Analysiert und vergleicht PrintFactory-PMM-Dateien."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="Eine PMM-Datei analysieren")
    p_info.add_argument("pmm", help="Pfad zur PMM-Datei")
    p_info.add_argument("--report", metavar="datei.html", help="HTML-Report schreiben")
    p_info.add_argument("--reference", metavar="referenz.icc",
                         help="Referenz-ICC-Profil (z.B. ISOcoated_v2_eci.icc) als "
                              "zusaetzliche Kurve im Gamut-Diagramm einblenden")
    _all_reference_spaces = list(BUNDLED_REFERENCE_PROFILES) + list(RGB_REFERENCE_SPACES)
    p_info.add_argument("--reference-space", metavar="NAME", choices=_all_reference_spaces,
                         help=f"Eingebautes Referenzprofil statt Datei "
                              f"({', '.join(_all_reference_spaces)}) - hat Vorrang vor --reference")
    p_info.add_argument("--l-values", metavar="L1,L2,L3", default="",
                         help="Kommagetrennte L*-Werte fuer die Iso-Helligkeitsschnitte "
                              "im Report (Standard: keine)")
    p_info.add_argument("--certify", metavar="report.pdf", action="append", default=[],
                       help="PrintFactory-Certify-Report (PDF) auswerten und im HTML-Report "
                            "ergaenzen (bis zu 2, Zuordnung zu A/B ueber Medium/Modus)")
    p_info.add_argument("--l-tolerance", metavar="N", type=float, default=5.0,
                         help="Toleranzband +/- um jeden L*-Wert (Standard: 5)")

    p_cmp = sub.add_parser("compare", help="Zwei PMM-Dateien vergleichen")
    p_cmp.add_argument("pmm_a", help="Pfad zur ersten PMM-Datei")
    p_cmp.add_argument("pmm_b", help="Pfad zur zweiten PMM-Datei")
    p_cmp.add_argument("--report", metavar="datei.html", help="HTML-Report schreiben")
    p_cmp.add_argument("--reference", metavar="referenz.icc",
                        help="Referenz-ICC-Profil (z.B. ISOcoated_v2_eci.icc) als "
                             "zusaetzliche Kurve im Gamut-Diagramm einblenden")
    p_cmp.add_argument("--reference-space", metavar="NAME", choices=_all_reference_spaces,
                        help=f"Eingebautes Referenzprofil statt Datei "
                             f"({', '.join(_all_reference_spaces)}) - hat Vorrang vor --reference")
    p_cmp.add_argument("--l-values", metavar="L1,L2,L3", default="",
                        help="Kommagetrennte L*-Werte fuer die Iso-Helligkeitsschnitte "
                             "im Report (Standard: keine)")
    p_cmp.add_argument("--certify", metavar="report.pdf", action="append", default=[],
                       help="PrintFactory-Certify-Report (PDF) auswerten und im HTML-Report "
                            "ergaenzen (bis zu 2, Zuordnung zu A/B ueber Medium/Modus)")
    p_cmp.add_argument("--l-tolerance", metavar="N", type=float, default=5.0,
                        help="Toleranzband +/- um jeden L*-Wert (Standard: 5)")

    args = parser.parse_args()

    if not HAVE_COLOUR:
        print("[Hinweis] Paket 'colour-science' nicht gefunden - Linearisierungs-"
              "Messpunkte werden nicht ausgewertet. Installieren mit:\n"
              "  pip install colour-science\n", file=sys.stderr)
    if not HAVE_SCIPY:
        print("[Hinweis] Paket 'scipy' nicht gefunden - Gamut-Huellvolumen wird "
              "nicht berechnet. Installieren mit:\n  pip install scipy\n", file=sys.stderr)

    def _parse_l_values(raw):
        try:
            return tuple(float(v.strip()) for v in (raw or "").split(",") if v.strip())
        except ValueError:
            print(f"[Warnung] --l-values '{raw}' ungueltig, verwende Standard 25,50,75.",
                  file=sys.stderr)
            return (25.0, 50.0, 75.0)

    if args.command == "info":
        loaded = print_info(args.pmm, reference_path=args.reference,
                            reference_space=args.reference_space)
        cert = _load_certify(args.certify, loaded[1], None)
        if args.report:
            if not HAVE_MPL:
                print("[Warnung] matplotlib fehlt - Report wird ohne Charts erzeugt.",
                      file=sys.stderr)
            build_info_report(args.pmm, args.report, reference_path=args.reference,
                               reference_space=args.reference_space, loaded=loaded,
                               l_values=_parse_l_values(args.l_values), l_tolerance=args.l_tolerance,
                               certify=cert)

    elif args.command == "compare":
        result = compare_pmms(args.pmm_a, args.pmm_b, reference_path=args.reference,
                              reference_space=args.reference_space)
        cert = _load_certify(args.certify, result["cal_a"], result["cal_b"])
        if args.report:
            if not HAVE_MPL:
                print("[Warnung] matplotlib fehlt - Report wird ohne Charts erzeugt.",
                      file=sys.stderr)
            build_compare_report(args.pmm_a, args.pmm_b, args.report, result=result,
                                  reference_path=args.reference,
                                  reference_space=args.reference_space,
                                  l_values=_parse_l_values(args.l_values),
                                  l_tolerance=args.l_tolerance, certify=cert)


if __name__ == "__main__":
    main()
