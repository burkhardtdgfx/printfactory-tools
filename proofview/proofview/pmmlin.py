"""Linearisierung und Total Ink Limit aus einer PrintFactory-PMM.

Die Kanalwerte eines PMM-Druckerprofils (B2A) sind noch nicht die Tintenmengen, die der
Drucker setzt: PrintFactory schickt jeden Kanal danach durch die Linearisierung
(<ResultCurve> je Tinte, inkl. Light-Tinten). Das Total Ink Limit (<TotalInkLimit>) gilt
für diese echte Tintenmenge. Beim Einlesen der PMM wird beides als kleine JSON-Datei neben
dem zwischengespeicherten Profil abgelegt.
"""
import json
import os
import xml.etree.ElementTree as ET

import numpy as np


def sidecar(icc_path):
    return os.path.splitext(icc_path)[0] + ".lin2.json"


def extract(xml_bytes):
    """PrinterCalibration.xml -> {'til': float|None, 'colors': {Name: [[x..],[y..]], ...}}
    Die Kurven aller Tinten einer Farbe (dunkel + hell) sind bereits addiert."""
    root = ET.fromstring(xml_bytes)
    lin = root.find(".//Linearization")
    if lin is None:
        return None
    til = None
    t = lin.find("./Settings/TotalInkLimit")
    try:
        if t is not None and float(t.text) > 0:
            til = float(t.text)
    except (TypeError, ValueError):
        pass
    colors, inks = {}, {}
    cs = lin.find("ColorSet")
    for col in (cs if cs is not None else []):
        name = col.get("Name")
        curves, parts = [], []
        ink_elems = col.findall("./InkSet/Ink") or [col]
        for k, ink in enumerate(ink_elems):
            for rc in ink.iter("ResultCurve"):
                pts = sorted((float(n.get("X")), float(n.get("Y"))) for n in rc.findall("Node"))
                if len(pts) >= 2:
                    arr = np.array(pts)
                    curves.append(arr)
                    iname = ink.get("Name") or (name if k == 0 else f"{name} {k + 1}")
                    parts.append([iname, arr[:, 0].round(6).tolist(), arr[:, 1].round(6).tolist()])
        if not name or not curves:
            continue
        xs = np.unique(np.concatenate([c[:, 0] for c in curves] + [np.linspace(0, 1, 101)]))
        ys = sum(np.interp(xs, c[:, 0], c[:, 1]) for c in curves)
        colors[name] = [xs.round(6).tolist(), ys.round(6).tolist()]
        inks[name] = parts
    if not colors:
        return None
    return {"til": til, "colors": colors, "inks": inks}


class Linearization:
    def __init__(self, data, channel_names):
        self.til = data.get("til")
        cols = data["colors"]
        self.curves, self.parts = [], []
        names = list(cols)
        for i, n in enumerate(channel_names):
            key = n if n in cols else (names[i] if len(names) == len(channel_names) else None)
            if key is None:
                raise ValueError(f"Kanal {n} nicht in der Linearisierung")
            x, y = cols[key]
            self.curves.append((np.asarray(x), np.asarray(y)))
            self.parts.append([(nm, np.asarray(px), np.asarray(py))
                               for nm, px, py in data.get("inks", {}).get(key, [])])

    def split(self, k, v):
        """Kanalwert 0..1 -> [(Tintenname, Menge 0..1), ...] je Einzeltinte (dunkel/hell)."""
        return [(nm, float(np.interp(v, x, y))) for nm, x, y in self.parts[k]]

    def ink(self, k, v):
        """Kanalwert 0..1 (Profil) -> echte Tintenmenge 0..1 (inkl. Light-Tinte)."""
        x, y = self.curves[k]
        return np.interp(v, x, y)


def load(icc_path, channel_names):
    p = sidecar(icc_path)
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return Linearization(json.load(f), channel_names)
    except Exception:
        return None
