"""Tintenaufteilung laut Druckerprofil (B2A-Tabelle) für die Messwerte im Druckermodus.

Liest die BToA-Tabelle eines ICC-Druckerprofils (lut16 'mft2' / lut8 'mft1', Lab-PCS)
und rechnet Lab -> Gerätewerte (z. B. C, M, Y, K, Orange, Rot) per trilinearer
Interpolation. Das ist die Separation des Profils – ohne die Linearisierung der PMM.

Absolut farbmetrisch (intent 3, PrintFactory „Proofing“): Lab kommt absolut (Papierton der
Quelle enthalten) und wird wie in LittleCMS über das Medienweiß des Profils (wtpt) auf
relatives Lab umgerechnet (XYZ_rel = XYZ_abs · D50 / Medienweiß). Heller als das Medienweiß
-> L 100 (keine Tinte, Bunt­anteil bleibt); dunkler oder bunter -> Tinte für den Papierton.
"""
import struct

import numpy as np

D50 = np.array([0.9642, 1.0, 0.8249])


def _lab_to_xyz(L, a, b):
    fy = (np.asarray(L, dtype=np.float64) + 16) / 116
    fx, fz = fy + np.asarray(a) / 500, fy - np.asarray(b) / 200

    def inv(t):
        return np.where(t > 6 / 29, t ** 3, 3 * (6 / 29) ** 2 * (t - 4 / 29))
    return inv(fx) * D50[0], inv(fy) * D50[1], inv(fz) * D50[2]


def _xyz_to_lab(X, Y, Z):
    def f(t):
        t = np.maximum(t, 0)
        return np.where(t > (6 / 29) ** 3, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    fx, fy, fz = f(X / D50[0]), f(Y / D50[1]), f(Z / D50[2])
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def read_wtpt(d, tags):
    """Medienweiß (XYZ) aus dem wtpt-Tag oder None."""
    if b"wtpt" not in tags:
        return None
    off, sz = tags[b"wtpt"]
    t = d[off:off + sz]
    if t[:4] != b"XYZ " or len(t) < 20:
        return None
    return np.array([v / 65536.0 for v in struct.unpack(">iii", t[8:20])])

DEFAULT_NAMES = {4: ["Cyan", "Magenta", "Gelb", "Schwarz"]}
NAME_DE = {"Cyan": "Cyan", "Magenta": "Magenta", "Yellow": "Gelb", "Black": "Schwarz",
           "Orange": "Orange", "Red": "Rot", "Green": "Grün", "Blue": "Blau",
           "Violet": "Violett", "Light Cyan": "Light Cyan", "Light Magenta": "Light Magenta",
           "Light Black": "Light Black", "White": "Weiß"}


class PrinterLut:
    def __init__(self, path, intent=1):
        with open(path, "rb") as f:
            d = f.read()
        if d[20:24] != b"Lab ":
            raise ValueError("nur Profile mit Lab-PCS")
        n = struct.unpack(">I", d[128:132])[0]
        tags = {}
        for i in range(n):
            sig, off, sz = struct.unpack(">4sII", d[132 + 12 * i:144 + 12 * i])
            tags[sig] = (off, sz)
        self.absolute = int(intent) == 3
        self.media_white = read_wtpt(d, tags)
        if self.media_white is None or min(self.media_white) <= 0:
            self.absolute = False
        sig = {0: b"B2A0", 1: b"B2A1", 2: b"B2A2", 3: b"B2A1"}.get(intent, b"B2A1")
        if sig not in tags:
            sig = b"B2A0"
        off, sz = tags[sig]
        t = d[off:off + sz]
        typ = t[:4]
        if typ == b"mft2":
            self._parse(t, 2)
        elif typ == b"mft1":
            self._parse(t, 1)
        else:
            raise ValueError(f"Tabellentyp {typ!r} nicht unterstützt")
        self.names = self._colorants(d, tags)

    # ------------------------------------------------------------------
    def _parse(self, t, bytes_per):
        ni, no, g = t[8], t[9], t[10]
        if ni != 3:
            raise ValueError("B2A mit 3 Eingängen erwartet")
        self.no, self.g = no, g
        if bytes_per == 2:
            nin, nout = struct.unpack(">HH", t[48:52])
            p = 52
            dt, scale = ">u2", 65535.0
        else:
            nin, nout = 256, 256
            p = 48
            dt, scale = "u1", 255.0
        size = np.dtype(dt).itemsize
        self.in_curves = np.frombuffer(t, dt, ni * nin, p).reshape(ni, nin) / scale
        p += ni * nin * size
        clut_n = g ** ni * no
        self.clut = (np.frombuffer(t, dt, clut_n, p).reshape(g, g, g, no) / scale).astype(np.float64)
        p += clut_n * size
        self.out_curves = np.frombuffer(t, dt, no * nout, p).reshape(no, nout) / scale
        self.v2 = bytes_per == 2
        # L 100 (Papierweiß) soll genau auf dem obersten Gitterpunkt landen. In der v2-
        # 16-Bit-Kodierung liegt L 100 bei 0xFF00, der letzte Gitterpunkt bei 0xFFFF
        # (L 100,4). Viele Profile gleichen das über die Eingangskurve aus; wo nicht,
        # wird die oberste Gitterzelle so gestreckt, dass L 100 auf den Gitterpunkt fällt.
        self._l_top = None
        if self.v2:
            xw = float(self._curve(self.in_curves[0], np.array(100 * 652.80 / 65535.0)))
            t0 = (g - 2) / (g - 1)
            if t0 < xw < 0.9995:
                self._l_top = (t0, xw)

    @staticmethod
    def _colorants(d, tags):
        if b"clrt" in tags:
            off, sz = tags[b"clrt"]
            t = d[off:off + sz]
            cnt = struct.unpack(">I", t[8:12])[0]
            names = []
            for i in range(cnt):
                raw = t[12 + 38 * i:12 + 38 * i + 32].split(b"\0")[0].decode("latin-1").strip()
                names.append(raw or f"Kanal {i + 1}")
            return names
        return None

    # ------------------------------------------------------------------
    @staticmethod
    def _curve(curve, x):
        n = len(curve)
        pos = np.clip(x, 0, 1) * (n - 1)
        i = np.minimum(pos.astype(int), n - 2)
        f = pos - i
        return curve[i] * (1 - f) + curve[i + 1] * f

    def media_white_lab(self):
        """Medienweiß als Lab (absolut) oder None."""
        if self.media_white is None:
            return None
        return tuple(float(v) for v in _xyz_to_lab(*self.media_white))

    def abs_to_rel(self, L, a, b):
        """Absolutes Lab -> relatives Lab bezogen auf das Medienweiß (wie LittleCMS);
        heller als das Medium: L auf 100 begrenzt."""
        X, Y, Z = _lab_to_xyz(L, a, b)
        s = D50 / self.media_white
        L2, a2, b2 = _xyz_to_lab(X * s[0], Y * s[1], Z * s[2])
        return np.minimum(L2, 100.0), a2, b2

    def lab_to_device(self, L, a, b):
        """Lab (D50) -> Gerätewerte 0..1 je Kanal (bei absolut: Lab absolut)."""
        if self.absolute:
            L, a, b = (float(v) for v in self.abs_to_rel(L, a, b))
        if self.v2:      # ICC v2 16-Bit-Lab: L 0..100 -> 0..0xFF00, a/b +128 -> *256
            x = np.array([L * 652.80, (a + 128) * 256.0, (b + 128) * 256.0]) / 65535.0
        else:
            x = np.array([L / 100.0, (a + 128) / 255.0, (b + 128) / 255.0])
        x = np.array([self._curve(self.in_curves[k], x[k]) for k in range(3)])
        if self._l_top is not None and x[0] > self._l_top[0]:
            t0, xw = self._l_top
            x[0] = min(1.0, t0 + (x[0] - t0) * (1.0 - t0) / (xw - t0))
        pos = np.clip(x, 0, 1) * (self.g - 1)
        i = np.minimum(pos.astype(int), self.g - 2)
        f = pos - i
        c = self.clut
        out = np.zeros(self.no)
        for dx in (0, 1):
            wx = f[0] if dx else 1 - f[0]
            for dy in (0, 1):
                wy = f[1] if dy else 1 - f[1]
                for dz in (0, 1):
                    wz = f[2] if dz else 1 - f[2]
                    out += wx * wy * wz * c[i[0] + dx, i[1] + dy, i[2] + dz]
        return np.array([self._curve(self.out_curves[k], out[k]) for k in range(self.no)])

    def raw_names(self):
        """Kanalnamen wie im Profil (englisch, für die Zuordnung zur PMM)."""
        if self.names and len(self.names) == self.no:
            return list(self.names)
        return ["Cyan", "Magenta", "Yellow", "Black"] if self.no == 4 else \
            [f"Kanal {k + 1}" for k in range(self.no)]

    def channel_names(self):
        if self.names and len(self.names) == self.no:
            return [NAME_DE.get(n, n) for n in self.names]
        return DEFAULT_NAMES.get(self.no, [f"Kanal {k + 1}" for k in range(self.no)])

    def lab_to_device_array(self, L, a, b, chunk=400000):
        """Wie lab_to_device, aber für Arrays (N,) -> (N, Kanäle) 0..1."""
        L, a, b = (np.asarray(v, dtype=np.float64).ravel() for v in (L, a, b))
        if self.absolute:
            L, a, b = self.abs_to_rel(L, a, b)
        out = np.empty((L.size, self.no), dtype=np.float32)
        g = self.g
        for s in range(0, L.size, chunk):
            e = min(L.size, s + chunk)
            if self.v2:
                x = np.stack([L[s:e] * 652.80, (a[s:e] + 128) * 256.0,
                              (b[s:e] + 128) * 256.0]) / 65535.0
            else:
                x = np.stack([L[s:e] / 100.0, (a[s:e] + 128) / 255.0, (b[s:e] + 128) / 255.0])
            x = np.stack([self._curve(self.in_curves[k], x[k]) for k in range(3)])
            if self._l_top is not None:
                t0, xw = self._l_top
                hi = x[0] > t0
                x[0][hi] = np.minimum(1.0, t0 + (x[0][hi] - t0) * (1.0 - t0) / (xw - t0))
            pos = np.clip(x, 0, 1) * (g - 1)
            i = np.minimum(pos.astype(int), g - 2)
            f = pos - i
            acc = np.zeros((e - s, self.no))
            for dx in (0, 1):
                wx = f[0] if dx else 1 - f[0]
                for dy in (0, 1):
                    wy = f[1] if dy else 1 - f[1]
                    for dz in (0, 1):
                        wz = f[2] if dz else 1 - f[2]
                        acc += (wx * wy * wz)[:, None] * self.clut[i[0] + dx, i[1] + dy, i[2] + dz]
            out[s:e] = np.stack([self._curve(self.out_curves[k], acc[:, k])
                                 for k in range(self.no)], 1)
        return out
