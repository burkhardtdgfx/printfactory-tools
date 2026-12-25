# -*- coding: utf-8 -*-
"""
Profil-Vorhersage fuer Spotfarben: Lab (Referenz) -> B2A -> Geraetewerte -> A2B -> Lab.
Das zeigt, welche Farbe das Druckprofil fuer einen Ziel-Lab-Wert tatsaechlich erzeugen wuerde
(inkl. Gamut-Abbildung des Profils). Unterstuetzt ICC-v2-LUTs vom Typ 'mft2' (lut16), wie sie
PrintFactory-Profile verwenden; bei anderen Typen liefert predict_lab() None.
"""
import struct

import numpy as np

try:
    from scipy.ndimage import map_coordinates
except Exception:           # scipy fehlt: keine Vorhersage
    map_coordinates = None


class _Lut16:
    def __init__(self, data, off):
        if data[off:off + 4] != b"mft2":
            raise ValueError("kein mft2")
        self.n_in = data[off + 8]
        self.n_out = data[off + 9]
        self.grid = data[off + 10]
        n_in_t = struct.unpack(">H", data[off + 48:off + 50])[0]
        n_out_t = struct.unpack(">H", data[off + 50:off + 52])[0]
        p = off + 52
        k = self.n_in * n_in_t
        self.in_t = (np.frombuffer(data[p:p + k * 2], dtype=">u2").astype(np.float64) / 65535.0
                     ).reshape(self.n_in, n_in_t)
        p += k * 2
        c = self.grid ** self.n_in * self.n_out
        self.clut = (np.frombuffer(data[p:p + c * 2], dtype=">u2").astype(np.float64) / 65535.0
                     ).reshape(*([self.grid] * self.n_in), self.n_out)
        p += c * 2
        k = self.n_out * n_out_t
        self.out_t = (np.frombuffer(data[p:p + k * 2], dtype=">u2").astype(np.float64) / 65535.0
                      ).reshape(self.n_out, n_out_t)

    @staticmethod
    def _curve(tab, x):
        xs = np.linspace(0.0, 1.0, len(tab))
        return np.interp(np.clip(x, 0.0, 1.0), xs, tab)

    def apply(self, x):
        """x: (N, n_in) in 0..1 -> (N, n_out) in 0..1."""
        x = np.asarray(x, float)
        xi = np.stack([self._curve(self.in_t[i], x[:, i]) for i in range(self.n_in)], axis=0)
        coords = xi * (self.grid - 1)
        out = np.stack([map_coordinates(self.clut[..., j], coords, order=1, mode="nearest")
                        for j in range(self.n_out)], axis=1)
        return np.stack([self._curve(self.out_t[j], out[:, j]) for j in range(self.n_out)], axis=1)


def _lab_encode(lab):
    lab = np.asarray(lab, float)
    return np.stack([lab[:, 0] / 100.0 * 65280.0, (lab[:, 1] + 128.0) / 255.0 * 65280.0,
                     (lab[:, 2] + 128.0) / 255.0 * 65280.0], axis=1) / 65535.0


def _lab_decode(v):
    v = np.asarray(v, float) * 65535.0
    return np.stack([v[:, 0] / 65280.0 * 100.0, v[:, 1] / 65280.0 * 255.0 - 128.0,
                     v[:, 2] / 65280.0 * 255.0 - 128.0], axis=1)


def predict_lab(prof, labs, intent=0):
    """Lab-Zielwerte (N,3) -> (N,3) Lab, die das Profil dafuer druckt (B2A<intent> dann A2B<intent>).
    None, wenn das Profil das nicht hergibt."""
    if map_coordinates is None or prof is None or getattr(prof, "raw", None) is None:
        return None
    try:
        a2b = _Lut16(prof.raw, prof.tags[f"A2B{intent}"][0])
        b2a = _Lut16(prof.raw, prof.tags[f"B2A{intent}"][0])
        if (b2a.n_in, a2b.n_out, b2a.n_out, a2b.n_in) != (3, 3, a2b.n_in, b2a.n_out):
            return None
        dev = b2a.apply(_lab_encode(labs))
        return _lab_decode(a2b.apply(dev))
    except Exception:
        return None
