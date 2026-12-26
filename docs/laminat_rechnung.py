"""Laminat-Modell, Rechenskizze vom 27.10.2026 (Paar OJ_3551GRA 10: oL / ML), noch kein Teil des Analyzers.

Ablauf: Certify-Reports (pf_certify.read_certify_report) -> R['oL'], R['ML']; PMM-ICC (A2B1/B2A1);
Referenz-Lab -> Tintenwerte (Profilkette) -> Korrektur (Master/M/Y, PCHIP, Knoten 10/20/40/70 %)
-> Profil-A2B1 * Rest (gemessen/Profil) -> Laminat XYZ_lam = tau*XYZ + F (+ Restfehler je Feld)
-> dE00 gegen oL gemessen, least_squares. Pfade unten anpassen.
Voraussetzung: pmm-analyzer/pf_certify.py, icc_predict.py (_Lut16), numpy, scipy, Pillow.
(Aus dem claude.ai-Projekt übernommen; die Pfade stammen aus der damaligen Sitzung.)
"""
import sys, pickle
sys.path.insert(0, '/home/claude/PMM-Analyzer_2.6.9')
import pf_certify as pc
A = '/mnt/user-data/attachments/...'
R = {k: pc.read_certify_report(A + '/' + f) for k, f in {
    'oL': 'ed9e2051-OJ_35551GRA_10_oL.pdf', 'ML': 'f6226a63-OJ_35551GRA_10_ML.pdf'}.items()}
pickle.dump(R, open('/tmp/rep.pkl', 'wb'))
import pickle,numpy as np
D50=np.array([96.422,100.0,82.521])
def lab2xyz(L,a,b):
    fy=(L+16)/116; fx=fy+a/500; fz=fy-b/200
    f=lambda t: np.where(t**3>0.008856,t**3,(t-16/116)/7.787)
    return D50*np.array([f(fx),f(fy),f(fz)])
def xyz2lab(X):
    t=np.asarray(X)/D50
    f=np.where(t>0.008856,np.cbrt(t),7.787*t+16/116)
    return np.array([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])])
def de00(l1,l2):
    from math import sqrt,atan2,degrees,radians,sin,cos,exp
    L1,a1,b1=l1;L2,a2,b2=l2
    C1=sqrt(a1*a1+b1*b1);C2=sqrt(a2*a2+b2*b2);Cb=(C1+C2)/2
    G=0.5*(1-sqrt(Cb**7/(Cb**7+25**7)))
    a1p=(1+G)*a1;a2p=(1+G)*a2
    C1p=sqrt(a1p**2+b1**2);C2p=sqrt(a2p**2+b2**2)
    h1=degrees(atan2(b1,a1p))%360;h2=degrees(atan2(b2,a2p))%360
    dL=L2-L1;dC=C2p-C1p
    dh=h2-h1
    if C1p*C2p==0: dh=0
    elif dh>180: dh-=360
    elif dh<-180: dh+=360
    dH=2*sqrt(C1p*C2p)*sin(radians(dh/2))
    Lb=(L1+L2)/2;Cbp=(C1p+C2p)/2
    if C1p*C2p==0: hb=h1+h2
    elif abs(h1-h2)<=180: hb=(h1+h2)/2
    elif h1+h2<360: hb=(h1+h2+360)/2
    else: hb=(h1+h2-360)/2
    T=1-0.17*cos(radians(hb-30))+0.24*cos(radians(2*hb))+0.32*cos(radians(3*hb+6))-0.2*cos(radians(4*hb-63))
    Sl=1+0.015*(Lb-50)**2/sqrt(20+(Lb-50)**2);Sc=1+0.045*Cbp;Sh=1+0.015*Cbp*T
    dth=30*exp(-((hb-275)/25)**2);Rc=2*sqrt(Cbp**7/(Cbp**7+25**7));Rt=-sin(radians(2*dth))*Rc
    return sqrt((dL/Sl)**2+(dC/Sc)**2+(dH/Sh)**2+Rt*(dC/Sc)*(dH/Sh))
def arr(k,key): return np.array([p[key] for p in R[k]['patches']])
names=[p['name'] for p in R['oL']['patches']]

import struct
def a2b(path,tag=b'A2B1'):
    d=open(path,'rb').read(); n=struct.unpack('>I',d[128:132])[0]
    for i in range(n):
        s,o,l=struct.unpack('>4sII',d[132+12*i:144+12*i])
        if s==tag: break
    ni,no,g=struct.unpack('>BBB',d[o+8:o+11]);
    ine,oute=struct.unpack('>HH',d[o+48:o+52])
    p=o+52+ni*ine*2
    cl=np.frombuffer(d[p:p+g**ni*no*2],dtype='>u2').reshape([g]*ni+[no]).astype(float)
    return cl,ni,g
def v2lab(c):
    return np.stack([c[...,0]/65280*100,c[...,1]/256-128,c[...,2]/256-128],-1)

import sys,struct,numpy as np
sys.path.insert(0,'/home/claude/PMM-Analyzer_2.6.9')
from icc_predict import _Lut16,_lab_encode,_lab_decode
from PIL import Image, ImageCms
ICC='/tmp/pmm/cb97abf9/VISU Color - 720x1440 - 16 Pass (10).icc'
raw=open(ICC,'rb').read()
n=struct.unpack('>I',raw[128:132])[0]; tg={}
for i in range(n):
    s,o,l=struct.unpack('>4sII',raw[132+12*i:144+12*i]); tg[s.decode()]=o
a2b=_Lut16(raw,tg['A2B1']); b2a=_Lut16(raw,tg['B2A1'])
wt=np.array(struct.unpack('>3i',raw[tg['wtpt']+8:tg['wtpt']+20]))/65536.0   # XYZ rel D50 (Y~0.8365)
W=wt*np.array([1,1,1])  # in 0..1 scale where D50 = (0.9642,1,0.8249)
D50u=D50/100
def lab_abs_to_rel(labs):
    X=np.array([lab2xyz(*l) for l in labs])/100.0   # abs XYZ 0..1
    Xr=X/wt*D50u
    return xyz2lab(Xr*100).T
def lab_rel_to_abs(labs):
    X=np.array([lab2xyz(*l) for l in labs])/100.0
    return xyz2lab(X*wt/D50u*100).T
def ink_from_lab_abs(labs):
    rel=lab_abs_to_rel(labs); return b2a.apply(_lab_encode(rel))
def lab_abs_from_ink(a):
    rel=_lab_decode(a2b.apply(a)); return lab_rel_to_abs(rel)

from scipy.optimize import least_squares
from scipy.interpolate import PchipInterpolator
kinds=np.array([p['kind'] for p in R['oL']['patches']])
ref=arr('oL','ref'); Mo=arr('oL','meas'); Ml=arr('ML','meas')
Xo=np.array([lab2xyz(*m) for m in Mo]); Xl=np.array([lab2xyz(*m) for m in Ml])
a0=ink_from_lab_abs(ref)
Xprof0=np.array([lab2xyz(*l) for l in lab_abs_from_ink(a0)])
Rr=Xo/np.maximum(Xprof0,1e-3)           # Residuum Profilmodell -> Messung (unlaminiert)
def fit_lam(mask=None, simple=False):
    m=np.ones(len(Xo),bool) if mask is None else mask
    T=[];F=[]
    if simple:
        t=np.sum(Xo[m]*Xl[m])/np.sum(Xo[m]**2)  # placeholder
    for i in range(3):
        A=np.c_[Xo[m,i],np.ones(m.sum())]; s=np.linalg.lstsq(A,Xl[m,i],rcond=None)[0]; T.append(s[0]);F.append(s[1])
    return np.array(T),np.array(F)
KN=np.array([0,.1,.2,.4,.7,1.0])
def curve(vals):    # vals: Δ bei .1,.2,.4,.7  (0 und 1 fest)
    y=np.r_[0,vals,0]; return PchipInterpolator(KN,y)
def corrected_ink(a,p):   # p: 12 Parameter (Master, M, Y je 4)  in Anteilen (0.01 = 1 %-Punkt)
    fm,fM,fY=curve(p[0:4]),curve(p[4:8]),curve(p[8:12])
    a2=a+fm(np.clip(a,0,1))
    a2[:,1]+=fM(np.clip(a[:,1],0,1)); a2[:,2]+=fY(np.clip(a[:,2],0,1))
    return np.clip(a2,0,1)
def predict_lam(p,T,F,idx):
    a2=corrected_ink(a0[idx],p)
    Xp=np.array([lab2xyz(*l) for l in lab_abs_from_ink(a2)])*Rr[idx]
    return Xp*T+F
def run(T,F,mask,lam=0.002,x0=None,scale=1.0):
    idx=np.where(mask)[0]
    tgt=Mo[idx]
    def res(p):
        X=predict_lam(p,T,F,idx); L=xyz2lab(X).T
        r=np.array([de00(tgt[k],L[k]) for k in range(len(idx))])
        return np.r_[r, lam*p*100]   # Regularisierung: λ·(%-Punkte)
    p0=np.zeros(12) if x0 is None else x0
    sol=least_squares(res,p0,bounds=(-0.10,0.10),diff_step=0.005,loss='soft_l1',f_scale=1.0)
    return sol.x


if __name__ == '__main__':
    T, F = fit_lam()
    mask = (kinds == 'process'); idx = np.where(mask)[0]
    print('tau', T.round(4), 'F', F.round(3))
