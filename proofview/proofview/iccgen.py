"""Erzeugt ein ICC-v2-Profil für einen großen RGB-Arbeitsfarbraum (ProPhoto/ROMM RGB).

Dient als verlustarmer Zwischenfarbraum, wenn die Datei für ein Druckerprofil
(RGB oder Mehrkanal, z. B. aus einer PrintFactory-PMM) geproofet wird.
"""
import os
import struct

# ProPhoto-Primärvalenzen, D50-adaptiert (Spalten von M)
PRIMARIES = {
    b"rXYZ": (0.7976749, 0.2880402, 0.0000000),
    b"gXYZ": (0.1351917, 0.7118741, 0.0000000),
    b"bXYZ": (0.0313534, 0.0000857, 0.8252100),
}
D50 = (0.9642, 1.0, 0.8249)


def _s15(v):
    return struct.pack(">i", int(round(v * 65536)))


def _xyz(x, y, z):
    return b"XYZ " + b"\0" * 4 + _s15(x) + _s15(y) + _s15(z)


def _desc(text):
    a = text.encode("ascii") + b"\0"
    return (b"desc" + b"\0" * 4 + struct.pack(">I", len(a)) + a
            + b"\0" * 8 + b"\0\0" + b"\0" + b"\0" * 67)


def _text(text):
    return b"text" + b"\0" * 4 + text.encode("ascii") + b"\0"


def _curv(gamma):
    return b"curv" + b"\0" * 4 + struct.pack(">IH", 1, int(round(gamma * 256))) + b"\0\0"


def build_prophoto(gamma=1.8):
    return _build_rgb("ProofView ProPhoto RGB", PRIMARIES, _curv(gamma))


def build_marker(channel="g"):
    """RGB-Quellprofil, das jede RGB-Farbe auf eine reine ProPhoto-Primärfarbe abbildet
    (g = Grün 0/1/0, r = Rot) – damit lassen sich in einem eigenen Ghostscript-Durchgang die
    Stellen mit RGB-Objekten finden (getrennte Intents im Druckermodus)."""
    g = PRIMARIES[{"r": b"rXYZ", "g": b"gXYZ", "b": b"bXYZ"}[channel]]
    prim = {sig: tuple(v / 3 for v in g) for sig in PRIMARIES}
    const = b"curv" + b"\0" * 4 + struct.pack(">IHH", 2, 65535, 65535)
    return _build_rgb("ProofView RGB marker " + channel, prim, const)


def build_cmyk_marker():
    """CMYK-Quellprofil (A2B0/A2B1, PCS XYZ), das jede CMYK-Farbe auf das reine ProPhoto-Blau
    abbildet – Maske der CMYK-Bilder (getrennte Intents Bild/Vektor)."""
    X, Y, Z = PRIMARIES[b"bXYZ"]
    enc = [min(65535, int(round(v * 32768))) for v in (X, Y, Z)]
    lut = b"mft2" + b"\0" * 4 + bytes([4, 3, 2, 0])
    for i in range(9):
        lut += _s15(1.0 if i in (0, 4, 8) else 0.0)
    lut += struct.pack(">HH", 2, 2)
    lut += struct.pack(">HH", 0, 65535) * 4                  # Eingangskurven linear
    lut += struct.pack(">HHH", *enc) * (2 ** 4)              # CLUT: überall Blau
    lut += struct.pack(">HH", 0, 65535) * 3                  # Ausgangskurven linear
    tags = [(b"desc", _desc("ProofView CMYK marker")), (b"cprt", _text("No copyright, use freely")),
            (b"wtpt", _xyz(*D50)), (b"A2B0", lut), (b"A2B1", lut)]
    return _pack(tags, b"prtrCMYKXYZ ")


def _pack(tags, cls_space_pcs):
    n = len(tags)
    offset = 128 + 4 + 12 * n
    table, data = b"", b""
    for sig, blob in tags:
        while (offset + len(data)) % 4:
            data += b"\0"
        table += sig + struct.pack(">II", offset + len(data), len(blob))
        data += blob
    while len(data) % 4:
        data += b"\0"
    body = struct.pack(">I", n) + table + data
    size = 128 + len(body)
    header = (struct.pack(">I", size) + b"\0" * 4 + struct.pack(">I", 0x02100000)
              + cls_space_pcs + struct.pack(">6H", 2026, 1, 1, 0, 0, 0)
              + b"acsp" + b"\0" * 4 + b"\0" * 4 + b"\0" * 4 + b"\0" * 4 + b"\0" * 8
              + struct.pack(">I", 0) + _s15(D50[0]) + _s15(D50[1]) + _s15(D50[2])
              + b"\0" * 4 + b"\0" * 16 + b"\0" * 28)
    assert len(header) == 128
    return header + body


# Graustufenprofile wie in Photoshop (Farbeinstellungen → Grau): Tonwertzuwachs bei 50 % bzw. Gamma
GRAY_PROFILES = {
    "dg10": "Dot Gain 10 %", "dg15": "Dot Gain 15 %", "dg20": "Dot Gain 20 %",
    "dg25": "Dot Gain 25 %", "dg30": "Dot Gain 30 %",
    "g18": "Gray Gamma 1.8", "g22": "Gray Gamma 2.2",
}


def build_gray(kind):
    """Graustufen-ICC (v2, GRAY → XYZ, kTRC). Dot Gain: Flächendeckung a = 1 − Grauwert, gedruckt
    a' = a + 4·G·a·(1 − a) (bei 50 % genau +G), Leuchtdichte Y = 1 − a'. Gamma: Y = Grauwert^γ."""
    if kind.startswith("dg"):
        G = int(kind[2:]) / 100.0

        def fn(g):
            a = 1.0 - g
            return 1.0 - (a + 4 * G * a * (1 - a))
    else:
        gam = {"g18": 1.8, "g22": 2.2}[kind]

        def fn(g):
            return g ** gam
    n = 256
    curv = b"curv" + b"\0" * 4 + struct.pack(">I", n) + b"".join(
        struct.pack(">H", max(0, min(65535, int(round(fn(i / (n - 1)) * 65535))))) for i in range(n))
    tags = [(b"desc", _desc("ProofView " + GRAY_PROFILES[kind])),
            (b"cprt", _text("No copyright, use freely")),
            (b"wtpt", _xyz(*D50)), (b"kTRC", curv)]
    return _pack(tags, b"mntrGRAYXYZ ")


def gray_path(folder, kind):
    """Graustufenprofil im Arbeitsordner (kind aus GRAY_PROFILES) oder "" (Ghostscript-Standard)."""
    if kind not in GRAY_PROFILES:
        return ""
    os.makedirs(folder, exist_ok=True)
    p = os.path.join(folder, f"proofview_gray_{kind}.icc")
    if not os.path.isfile(p):
        with open(p, "wb") as f:
            f.write(build_gray(kind))
    return p


def marker_path(folder, kind="g"):
    """Markerprofil im Arbeitsordner: "g"/"r" = RGB → ProPhoto-Grün/-Rot, "cmyk" = CMYK → Blau."""
    os.makedirs(folder, exist_ok=True)     # Ordner kann vom Aufräumen gelöscht worden sein
    name = {"g": "proofview_rgbmarker.icc", "r": "proofview_rgbmarker_r.icc",
            "cmyk": "proofview_cmykmarker.icc"}[kind]
    p = os.path.join(folder, name)
    if not os.path.isfile(p):
        with open(p, "wb") as f:
            f.write(build_cmyk_marker() if kind == "cmyk" else build_marker(kind))
    return p


def _build_rgb(desc, primaries, curv):
    tags = [(b"desc", _desc(desc)),
            (b"cprt", _text("No copyright, use freely")),
            (b"wtpt", _xyz(*D50))]
    for sig, v in primaries.items():
        tags.append((sig, _xyz(*v)))
    for sig in (b"rTRC", b"gTRC", b"bTRC"):
        tags.append((sig, curv))

    n = len(tags)
    offset = 128 + 4 + 12 * n
    table, data = b"", b""
    for sig, blob in tags:
        while (offset + len(data)) % 4:
            data += b"\0"
        table += sig + struct.pack(">II", offset + len(data), len(blob))
        data += blob
    body = struct.pack(">I", n) + table + data
    size = 128 + len(body)
    header = (struct.pack(">I", size) + b"\0" * 4 + struct.pack(">I", 0x02100000)
              + b"mntrRGB XYZ " + struct.pack(">6H", 2026, 1, 1, 0, 0, 0)
              + b"acsp" + b"\0" * 4 + b"\0" * 4 + b"\0" * 4 + b"\0" * 4 + b"\0" * 8
              + struct.pack(">I", 0) + _s15(D50[0]) + _s15(D50[1]) + _s15(D50[2])
              + b"\0" * 4 + b"\0" * 16 + b"\0" * 28)
    assert len(header) == 128
    return header + body


def prophoto_path(folder):
    os.makedirs(folder, exist_ok=True)     # Ordner kann vom Aufräumen gelöscht worden sein
    p = os.path.join(folder, "proofview_prophoto.icc")
    if not os.path.isfile(p):
        with open(p, "wb") as f:
            f.write(build_prophoto())
    return p
