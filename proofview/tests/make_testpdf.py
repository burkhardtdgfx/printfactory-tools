"""Erzeugt ein Test-PDF mit bekannten Preflight-Problemen.

Seite 1 (A4 + 3 mm Beschnitt, TrimBox/BleedBox gesetzt):
  - DeviceCMYK-Flächen, 340 % TAC-Fläche
  - DeviceRGB-Fläche (Vektor)
  - Sonderfarbe "HKS 43 K" (Separation)
  - weiß überdruckende Fläche
  - Haarlinie 0,05 pt
  - Transparenz (ca 0.5)
  - RGB-Bild mit niedriger Auflösung, CMYK-Bild mit hoher Auflösung
  - Text mit nicht eingebetteter Helvetica
Seite 2 (1000 x 500 mm Plakat, ohne TrimBox, 1 mm Beschnitt-Fehlanzeige)
"""
import sys
import zlib
import pikepdf
from pikepdf import Name, Dictionary, Array, Stream

MM = 72 / 25.4


def make(path):
    pdf = pikepdf.new()

    # --- Seite 1 -----------------------------------------------------------
    bleed = 3 * MM
    w, h = 210 * MM, 297 * MM
    media = [0, 0, w + 2 * bleed, h + 2 * bleed]
    trim = [bleed, bleed, bleed + w, bleed + h]

    # RGB-Bild 40x40 px, platziert auf 60 mm -> ca. 17 ppi
    rgb_px = bytes()
    for y in range(40):
        for x in range(40):
            rgb_px += bytes([(x * 6) % 256, (y * 6) % 256, 200])
    img_rgb = Stream(pdf, zlib.compress(rgb_px))
    img_rgb.Type = Name.XObject
    img_rgb.Subtype = Name.Image
    img_rgb.Width = 40
    img_rgb.Height = 40
    img_rgb.ColorSpace = Name.DeviceRGB
    img_rgb.BitsPerComponent = 8
    img_rgb.Filter = Name.FlateDecode

    # CMYK-Bild 400x400 px auf 30 mm -> ca. 339 ppi
    cmyk_px = bytearray()
    for y in range(400):
        for x in range(400):
            cmyk_px += bytes([x * 255 // 399, y * 255 // 399, 0, 0])
    img_cmyk = Stream(pdf, zlib.compress(bytes(cmyk_px)))
    img_cmyk.Type = Name.XObject
    img_cmyk.Subtype = Name.Image
    img_cmyk.Width = 400
    img_cmyk.Height = 400
    img_cmyk.ColorSpace = Name.DeviceCMYK
    img_cmyk.BitsPerComponent = 8
    img_cmyk.Filter = Name.FlateDecode

    # Sonderfarbe mit Alternate DeviceCMYK über Type-2-Funktion
    tint = Dictionary(FunctionType=2, Domain=[0, 1], C0=[0, 0, 0, 0],
                      C1=[0.9, 0.0, 1.0, 0.1], N=1)
    spot = Array([Name.Separation, Name("/HKS 43 K"), Name.DeviceCMYK,
                  pdf.make_indirect(tint)])

    gs_op = Dictionary(Type=Name.ExtGState, OP=True, op=True, OPM=1)
    gs_tr = Dictionary(Type=Name.ExtGState, ca=0.5, CA=0.5)

    font = Dictionary(Type=Name.Font, Subtype=Name.Type1,
                      BaseFont=Name.Helvetica, Encoding=Name.WinAnsiEncoding)

    b = bleed
    content = f"""
q
0 0 0 0.1 k 0 0 {media[2]:.2f} {media[3]:.2f} re f
0.2 0.0 0.0 0.0 k {b+20*MM:.2f} {b+200*MM:.2f} {60*MM:.2f} {40*MM:.2f} re f
1 0.8 0.6 0.95 k {b+100*MM:.2f} {b+200*MM:.2f} {60*MM:.2f} {40*MM:.2f} re f
0.9 0.1 0.1 rg {b+20*MM:.2f} {b+150*MM:.2f} {60*MM:.2f} {30*MM:.2f} re f
/CS0 cs 1 scn {b+100*MM:.2f} {b+150*MM:.2f} {60*MM:.2f} {30*MM:.2f} re f
q /GSop gs 0 0 0 0 k {b+120*MM:.2f} {b+160*MM:.2f} {30*MM:.2f} {10*MM:.2f} re f Q
0 0 0 1 K 0.05 w {b+20*MM:.2f} {b+130*MM:.2f} m {b+180*MM:.2f} {b+130*MM:.2f} l S
0 0 0 1 K 1 w {b+20*MM:.2f} {b+125*MM:.2f} m {b+180*MM:.2f} {b+125*MM:.2f} l S
q /GStr gs 0 1 0 0 k {b+20*MM:.2f} {b+100*MM:.2f} {40*MM:.2f} {15*MM:.2f} re f Q
q {60*MM:.2f} 0 0 {60*MM:.2f} {b+20*MM:.2f} {b+30*MM:.2f} cm /ImRGB Do Q
q {30*MM:.2f} 0 0 {30*MM:.2f} {b+100*MM:.2f} {b+30*MM:.2f} cm /ImCMYK Do Q
BT /F1 18 Tf 0 0 0 1 k {b+20*MM:.2f} {b+270*MM:.2f} Td (Testseite ProofView) Tj ET
Q
"""
    page1 = Dictionary(
        Type=Name.Page,
        MediaBox=media,
        TrimBox=trim,
        BleedBox=media,
        Resources=Dictionary(
            XObject=Dictionary(ImRGB=img_rgb, ImCMYK=img_cmyk),
            ColorSpace=Dictionary(CS0=spot),
            ExtGState=Dictionary(GSop=gs_op, GStr=gs_tr),
            Font=Dictionary(F1=font),
        ),
        Contents=Stream(pdf, content.encode("latin-1")),
    )
    pdf.pages.append(pikepdf.Page(page1))

    # --- Seite 2: Plakat 1000 x 500 mm, keine TrimBox ---------------------
    pw, ph = 1000 * MM, 500 * MM
    c2 = f"""
0.0 0.6 1.0 0.0 k 0 0 {pw:.2f} {ph:.2f} re f
0 0 0 1 k {100*MM:.2f} {100*MM:.2f} {300*MM:.2f} {300*MM:.2f} re f
"""
    page2 = Dictionary(Type=Name.Page, MediaBox=[0, 0, pw, ph],
                       Resources=Dictionary(),
                       Contents=Stream(pdf, c2.encode()))
    pdf.pages.append(pikepdf.Page(page2))
    pdf.docinfo["/Producer"] = "ProofView Testgenerator"
    pdf.save(path)


if __name__ == "__main__":
    make(sys.argv[1] if len(sys.argv) > 1 else "test.pdf")
