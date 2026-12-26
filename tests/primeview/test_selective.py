"""Rechentest selektive Farbe (RGB/CMYK, mit und ohne Profil) – Ausgabe vergleichen, z. B. alt gegen neu:
python test_selective.py > neu.txt"""
import os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.environ.get("PV", os.path.join(ROOT, "primeview")))
import math
PROFILE = os.path.join(ROOT, "pmm-analyzer", "ISOcoated_v2_eci.icc")
import numpy as np
from primeview import imgedit as ie
class I: pass
rgbI = I(); rgbI.family = "rgb"; cmykI = I(); cmykI.family = "cmyk"
P = PROFILE
cols = {"Rot":(1,0,0),"Orange":(1,.5,0),"Gelb":(1,1,0),"Grün":(0,1,0),"Cyan":(0,1,1),"Blau":(0,0,1),"Magenta":(1,0,1),
        "Weiß":(1,1,1),"Grau":(.5,.5,.5),"Schwarz":(0,0,0),"Haut":(.87,.67,.55),"Himmel":(.45,.65,.9)}
a = np.array([list(cols.values())], np.float32)
def lch(x):
    l = ie._srgb_to_lab(x)[0]; return [(round(float(p[0])), round(float(math.hypot(p[1],p[2]))), round(math.degrees(math.atan2(p[2],p[1]))%360)) for p in l]
print("== Gewichte feste Bereiche (RGB)")
print("%-8s"%"", " ".join("%5s"%k[:5] for k in ie.SEL_FIXED))
for i,n in enumerate(cols):
    print("%-8s"%n, " ".join("%5.2f"%float(ie._fixed_weight(a[:, i:i+1], k)[0,0]) for k in ie.SEL_FIXED))
def run(title, sel, img=a, info=rgbI, prof=None):
    out, note = ie.apply_selective(img, info, sel, prof)
    print("==", title, ("["+note+"]") if note else "")
    if info is rgbI:
        b, c = lch(img), lch(out)
        for n, x, y, o in zip(cols, b, c, out[0]):
            if x != y: print("   %-8s LCh %s -> %s  rgb %s" % (n, x, y, tuple(round(float(t),2) for t in o)))
    return out
run("Rot Farbton +30", [("red", 30)])
run("Rot Sättigung -100", [("red", 0, -100)])
run("Rot Helligkeit +50", [("red", 0, 0, 50)])
run("Gelb Cyan +50 relativ", [("yellow", 0,0,0, 50,0,0,0, True)])
run("Gelb Cyan +50 absolut", [("yellow", 0,0,0, 50,0,0,0, False)])
run("Neutral Schwarz +20 abs", [("neutral", 0,0,0, 0,0,0,20, False)])
run("Färben alle 35/25 (Sepia)", [("all", 0,0,0, 0,0,0,0, True, 0,15,45,10,0,100, True, 35, 25)])
run("Färben Blau 0/100", [("blue", 0,0,0, 0,0,0,0, True, 0,15,45,10,0,100, True, 0, 100)])
hs = lch(a)[10][2]
run("Eigener Bereich Haut (h=%d) Farbton -20"%hs, [("e1", -20,0,0, 0,0,0,0, True, hs,15,45,10,0,100)])
run("Zwei Bereiche: Rot S+100 und Gelb H+40", [("red",0,100),("yellow",40)])
# CMYK
print("== Lab-Vorzeichen CMYK-Profil (Cyan 100 muss a<0,b<0)")
cm = np.array([[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1],[0,0,0,0],[.6,.5,.5,.3]]], np.float32)
rgb, lab, n = ie._sel_rgb_lab(cm, cmykI, P, True)
for p, r in zip(lab[0], rgb[0]): print("   Lab", tuple(round(float(t)) for t in p), "rgb", tuple(round(float(t),2) for t in r))
for k in ie.SEL_FIXED[:6]: print("   w", k, [round(float(x),2) for x in ie._fixed_weight(rgb, k)[0]])
for title, sel in (("CMYK Rot S-100", [("red",0,-100)]), ("CMYK Cyan-Bereich H+60", [("cyan",60)]),
                   ("CMYK Gelb: Magenta +30 rel", [("yellow",0,0,0,0,30,0,0,True)]),
                   ("CMYK Färben alle 35/25", [("all",0,0,0,0,0,0,0,True,0,15,45,10,0,100,True,35,25)])):
    for p in (P, None):
        o, note = ie.apply_selective(cm, cmykI, sel, p)
        print("==", title, "Profil" if p else "ohne", "["+note+"]")
        for x, y in zip(cm[0], o[0]):
            print("   ", tuple(round(float(t),2) for t in x), "->", tuple(round(float(t),2) for t in y))
