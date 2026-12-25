"""CMYK → Lab D50 über ein ICC-Profil, relativ farbmetrisch, in Gleitkomma.

Ausgewertet wird die A2B1-Tabelle (sonst A2B0) direkt aus der Profildatei – wie LittleCMS:
Eingangskurven linear interpoliert, CLUT tetraedrisch (bei vier Eingängen linear im ersten
Kanal zwischen zwei Tetraeder-Auswertungen), Ausgangskurven linear. Unterstützt ICC-v2-LUTs
„mft2“ (lut16) und „mft1“ (lut8) mit Lab- oder XYZ-PCS – das deckt die üblichen CMYK-Druckprofile
(ISO Coated v2, PSO Coated v3, FOGRA39/51 …) ab. Andere Profile (v4 „mAB “) rechnet Pillow/LittleCMS
mit 8-Bit-Lab (Genauigkeit etwa ±0,5) – dann steht das in `method`.

Pillow wird nur für den Rückfall gebraucht; das Modul hat keine Qt-Abhängigkeit.
"""
import glob
import os
import struct

D50 = (0.9642, 1.0, 0.8249)


class ProfileError(Exception):
    pass


def _xyz_to_lab(X, Y, Z):
    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = f(X / D50[0]), f(Y / D50[1]), f(Z / D50[2])
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _curve(tab, x):
    x = min(1.0, max(0.0, x))
    n = len(tab) - 1
    if n <= 0:
        return tab[0] if tab else x
    p = x * n
    i = int(p)
    if i >= n:
        return tab[n]
    t = p - i
    return tab[i] + (tab[i + 1] - tab[i]) * t


class _Lut:
    """mft1/mft2: Eingangskurven → CLUT → Ausgangskurven, Werte 0..1."""

    def __init__(self, data, off):
        sig = data[off:off + 4]
        if sig not in (b"mft2", b"mft1"):
            raise ProfileError(f"LUT-Typ {sig!r} nicht direkt auswertbar")
        self.n_in, self.n_out, self.grid = data[off + 8], data[off + 9], data[off + 10]
        if self.n_in < 3 or self.grid < 2:
            raise ProfileError("LUT-Aufbau nicht unterstützt")
        if sig == b"mft2":
            n_it, n_ot = struct.unpack(">HH", data[off + 48:off + 52])
            p, size, scale, fmt = off + 52, 2, 65535.0, ">%dH"
        else:
            n_it = n_ot = 256
            p, size, scale, fmt = off + 48, 1, 255.0, "%dB"

        def read(n):
            nonlocal p
            vals = struct.unpack(fmt % n, data[p:p + n * size])
            p += n * size
            return [v / scale for v in vals]
        self.in_t = [read(n_it) for _ in range(self.n_in)]
        self.clut = read(self.grid ** self.n_in * self.n_out)
        self.out_t = [read(n_ot) for _ in range(self.n_out)]
        # Schrittweiten im CLUT (erster Eingang ändert sich am langsamsten)
        self.stride = [self.n_out * self.grid ** (self.n_in - 1 - i) for i in range(self.n_in)]

    def _node(self, base):
        return self.clut[base:base + self.n_out]

    def _tetra(self, base, dims, fr):
        """Tetraedrische Interpolation über die letzten drei Eingänge."""
        sx, sy, sz = (self.stride[d] for d in dims)
        rx, ry, rz = fr
        g = self.grid - 1
        # an der oberen Gittergrenze kein Schritt nach außen
        dx = sx if self._idx[dims[0]] < g else 0
        dy = sy if self._idx[dims[1]] < g else 0
        dz = sz if self._idx[dims[2]] < g else 0
        P0 = self._node(base)
        P = lambda o: self._node(base + o)
        if rx >= ry >= rz:
            A, B, C = P(dx), P(dx + dy), P(dx + dy + dz)
            c1 = [a - b for a, b in zip(A, P0)]; c2 = [b - a for a, b in zip(A, B)]
            c3 = [c - b for b, c in zip(B, C)]
        elif rx >= rz >= ry:
            A, B, C = P(dx), P(dx + dz), P(dx + dy + dz)
            c1 = [a - b for a, b in zip(A, P0)]; c3 = [b - a for a, b in zip(A, B)]
            c2 = [c - b for b, c in zip(B, C)]
        elif rz >= rx >= ry:
            A, B, C = P(dz), P(dx + dz), P(dx + dy + dz)
            c3 = [a - b for a, b in zip(A, P0)]; c1 = [b - a for a, b in zip(A, B)]
            c2 = [c - b for b, c in zip(B, C)]
        elif ry >= rx >= rz:
            A, B, C = P(dy), P(dx + dy), P(dx + dy + dz)
            c2 = [a - b for a, b in zip(A, P0)]; c1 = [b - a for a, b in zip(A, B)]
            c3 = [c - b for b, c in zip(B, C)]
        elif ry >= rz >= rx:
            A, B, C = P(dy), P(dy + dz), P(dx + dy + dz)
            c2 = [a - b for a, b in zip(A, P0)]; c3 = [b - a for a, b in zip(A, B)]
            c1 = [c - b for b, c in zip(B, C)]
        else:                                           # rz >= ry >= rx
            A, B, C = P(dz), P(dy + dz), P(dx + dy + dz)
            c3 = [a - b for a, b in zip(A, P0)]; c2 = [b - a for a, b in zip(A, B)]
            c1 = [c - b for b, c in zip(B, C)]
        return [p0 + a * rx + b * ry + c * rz for p0, a, b, c in zip(P0, c1, c2, c3)]

    def _eval(self, dim, base, pos):
        if self.n_in - dim == 3:
            dims = (dim, dim + 1, dim + 2)
            base += sum(self._idx[d] * self.stride[d] for d in dims)
            return self._tetra(base, dims, [pos[d] - self._idx[d] for d in dims])
        i, t = self._idx[dim], pos[dim] - self._idx[dim]
        lo = self._eval(dim + 1, base + i * self.stride[dim], pos)
        if t <= 0 or i >= self.grid - 1:
            return lo
        hi = self._eval(dim + 1, base + (i + 1) * self.stride[dim], pos)
        return [a + (b - a) * t for a, b in zip(lo, hi)]

    def apply(self, x):
        g = self.grid - 1
        pos = [_curve(self.in_t[i], x[i]) * g for i in range(self.n_in)]
        self._idx = [min(int(p), g) for p in pos]
        out = self._eval(0, 0, pos)
        return [_curve(self.out_t[j], out[j]) for j in range(self.n_out)]


def _text_tag(data, off, size):
    sig = data[off:off + 4]
    try:
        if sig == b"desc":
            n = struct.unpack(">I", data[off + 8:off + 12])[0]
            return data[off + 12:off + 12 + n].split(b"\0")[0].decode("latin-1").strip()
        if sig == b"mluc":
            cnt, rec = struct.unpack(">II", data[off + 8:off + 16])
            if cnt:
                ln, o = struct.unpack(">II", data[off + 16 + 4:off + 16 + 12])
                return data[off + o:off + o + ln].decode("utf-16-be").strip()
        if sig == b"text":
            return data[off + 8:off + size].split(b"\0")[0].decode("latin-1").strip()
    except (struct.error, UnicodeDecodeError):
        pass
    return ""


class CmykToLab:
    """lab(c, m, y, k) mit Werten 0..1 → (L, a, b) D50, relativ farbmetrisch."""

    def __init__(self, path):
        self.path = path
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            raise ProfileError(f"Profil nicht lesbar: {e}")
        if len(data) < 132 or data[36:40] != b"acsp":
            raise ProfileError("keine ICC-Profildatei")
        if data[16:20] != b"CMYK":
            raise ProfileError(f"kein CMYK-Profil (Farbraum {data[16:20].decode('latin-1').strip()})")
        self.pcs = data[20:24]
        n = struct.unpack(">I", data[128:132])[0]
        tags = {}
        for i in range(n):
            sig, off, size = struct.unpack(">4sII", data[132 + 12 * i:144 + 12 * i])
            tags[sig] = (off, size)
        self.description = (_text_tag(data, *tags[b"desc"]) if b"desc" in tags else "") or \
            os.path.splitext(os.path.basename(path))[0]
        self.lut = None
        self.table = ""
        for sig in (b"A2B1", b"A2B0"):
            if sig in tags:
                try:
                    lut = _Lut(data, tags[sig][0])
                    if lut.n_in == 4 and lut.n_out == 3 and self.pcs in (b"Lab ", b"XYZ "):
                        self.lut, self.table = lut, sig.decode()
                        break
                except ProfileError:
                    continue
        self._pil = None
        if self.lut is None:
            self._pil = self._pillow_transform()
        self.method = (f"{self.table}, Gleitkomma" if self.lut else "LittleCMS 8 Bit, ±0,5")

    def _pillow_transform(self):
        try:
            from PIL import ImageCms
            prof = ImageCms.getOpenProfile(self.path)
            return ImageCms.buildTransform(prof, ImageCms.createProfile("LAB", 5000), "CMYK", "LAB",
                                           renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                                           flags=ImageCms.Flags.NOOPTIMIZE)
        except Exception as e:
            raise ProfileError(f"Profil nicht auswertbar: {e}")

    def lab(self, c, m, y, k):
        if self.lut is not None:
            v = self.lut.apply([c, m, y, k])
            if self.pcs == b"Lab ":
                s = 65535.0 / 65280.0                    # ICC-v2-Lab-Kodierung (100 = 0xFF00)
                L, a, b = v[0] * s * 100.0, v[1] * s * 255.0 - 128.0, v[2] * s * 255.0 - 128.0
            else:
                s = 65535.0 / 32768.0                    # u1.15-XYZ
                L, a, b = _xyz_to_lab(v[0] * s, v[1] * s, v[2] * s)
        else:
            from PIL import Image
            im = Image.new("CMYK", (1, 1), tuple(int(round(min(1, max(0, x)) * 255))
                                                 for x in (c, m, y, k)))
            Lr, ar, br = self._pil.apply(im).getpixel((0, 0))
            L, a, b = Lr / 255.0 * 100.0, ar - 128.0, br - 128.0
        return round(L, 2), round(a, 2), round(b, 2)


def srgb_to_lab(r, g, b):
    """sRGB 0..1 → Lab D50 (Bradford D65→D50)."""
    def lin(c):
        c = min(1.0, max(0.0, c))
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    R, G, B = lin(r), lin(g), lin(b)
    X = 0.4124564 * R + 0.3575761 * G + 0.1804375 * B
    Y = 0.2126729 * R + 0.7151522 * G + 0.0721750 * B
    Z = 0.0193339 * R + 0.1191920 * G + 0.9503041 * B
    X, Y, Z = (1.0478112 * X + 0.0228866 * Y - 0.0501270 * Z,
               0.0295424 * X + 0.9904844 * Y - 0.0170491 * Z,
               -0.0092345 * X + 0.0150436 * Y + 0.7521316 * Z)
    L, a, bb = _xyz_to_lab(X, Y, Z)
    return round(L, 2), round(a, 2), round(bb, 2)


# ---------------------------------------------------------------------------
# Profil suchen
# ---------------------------------------------------------------------------
PREFERRED = ("isocoated_v2", "iso coated v2", "fogra39", "coated fogra39", "psocoated_v3", "fogra51")


def color_dirs(extra=()):
    dirs = list(extra)
    sr = os.environ.get("SystemRoot")
    if sr:
        dirs.append(os.path.join(sr, "System32", "spool", "drivers", "color"))
    dirs += ["/Library/ColorSync/Profiles", os.path.expanduser("~/Library/ColorSync/Profiles"),
             "/usr/share/color/icc", os.path.expanduser("~/.local/share/color/icc")]
    return [d for d in dirs if d and os.path.isdir(d)]


def find_cmyk_profiles(extra_dirs=()):
    """Alle CMYK-Profile (Pfad, Beschreibung) in den bekannten Ordnern, bevorzugte zuerst."""
    seen, out = set(), []
    for d in color_dirs(extra_dirs):
        for p in sorted(glob.glob(os.path.join(d, "**", "*.ic[cm]"), recursive=True)):
            key = os.path.normcase(os.path.abspath(p))
            if key in seen:
                continue
            seen.add(key)
            try:
                with open(p, "rb") as f:
                    head = f.read(24)
                if head[16:20] != b"CMYK":
                    continue
                desc = CmykToLab(p).description
            except (OSError, ProfileError):
                continue
            out.append((p, desc))

    def rank(item):
        s = (os.path.basename(item[0]) + " " + item[1]).lower()
        for i, k in enumerate(PREFERRED):
            if k in s:
                return (i, s)
        return (len(PREFERRED), s)
    out.sort(key=rank)
    return out
