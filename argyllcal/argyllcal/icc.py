"""ICC: Matrix-/TRC-Tags aus einem Matrixprofil in ein XYZ-LUT-Profil übernehmen.

Windows (Farbverwaltung, InstallColorProfile) zeigt reine LUT-Anzeigeprofile nicht an.
Mit zusätzlichen rXYZ/gXYZ/bXYZ/rTRC/gTRC/bTRC aus demselben Messdatensatz entsteht ein
„XYZ-LUT + Matrix“-Profil wie bei DisplayCAL: farbgemanagte Programme nutzen die LUT,
Windows und einfache Programme die Matrix.
"""
import struct

MATRIX_TAGS = ("rXYZ", "gXYZ", "bXYZ", "rTRC", "gTRC", "bTRC")


def read_tags(data):
    n = struct.unpack(">I", data[128:132])[0]
    tags = []
    for i in range(n):
        o = 132 + 12 * i
        sig = data[o:o + 4].decode("latin-1")
        off, ln = struct.unpack(">II", data[o + 4:o + 12])
        tags.append((sig, off, ln))
    return tags


def tag_list(path):
    with open(path, "rb") as f:
        return [t[0] for t in read_tags(f.read())]


def merge_matrix_tags(lut_path, mtx_path):
    """Ergänzt die Matrix-Tags im LUT-Profil (in place). Rückgabe: Text fürs Protokoll.
    Wirft ValueError, wenn das Matrixprofil die Tags nicht enthält."""
    with open(lut_path, "rb") as f:
        a = f.read()
    with open(mtx_path, "rb") as f:
        m = f.read()
    ta, tm = read_tags(a), read_tags(m)
    have = {t[0] for t in ta}
    entries = [("a", sig, off, ln) for sig, off, ln in ta]
    added = []
    for sig, off, ln in tm:
        if sig in MATRIX_TAGS and sig not in have:
            entries.append(("m", sig, off, ln))
            added.append(sig)
    if not added:
        return "Matrix-Tags bereits vorhanden"
    if len(added) < len([s for s in MATRIX_TAGS if s not in have]):
        raise ValueError("Matrixprofil unvollständig")

    count = len(entries)
    data_start = 128 + 4 + 12 * count
    table = bytearray(struct.pack(">I", count))
    body = bytearray()
    placed = {}
    for src, sig, off, ln in entries:
        key = (src, off, ln)
        if key not in placed:
            while (data_start + len(body)) % 4:
                body.append(0)
            placed[key] = data_start + len(body)
            buf = a if src == "a" else m
            body += buf[off:off + ln]
        table += sig.encode("latin-1") + struct.pack(">II", placed[key], ln)
    while (data_start + len(body)) % 4:
        body.append(0)

    header = bytearray(a[:128])
    header[84:100] = bytes(16)                    # Profil-ID ungültig geworden → 0
    total = 128 + len(table) + len(body)
    header[0:4] = struct.pack(">I", total)
    with open(lut_path, "wb") as f:
        f.write(bytes(header) + bytes(table) + bytes(body))
    return "ergänzt: " + " ".join(added)
