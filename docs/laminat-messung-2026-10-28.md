# Laminat-Modell – Messung mit Kurven, 28.10.2026

Fortsetzung von `laminat-modell-konzept.md` (Datensatz 27.10.2026). OJ_3551GRA, Color 720x1440, 16 Pass (10), Metamark-Laminat. Ziel = unlaminierter Report ohne Kurven vom 27.10. (altOL).

## Durchlauf 1: Master + Y (PMM „…_ML“)
- Kurven: Master 10→7, 20→19, 40→39, 70→70; Yellow 10→7,5, 20→16, 40→37, 70→70. Keine M-Kurve.
- Reports nOL (ohne Laminat) und nML (mit Laminat).

| Vergleich | ΔE00 Mittel / Max |
|---|---|
| Ziel ↔ altML (ohne Kurven) | 2,95 / 7,57 |
| Ziel ↔ nML | 2,36 / 6,92 |
| Ziel ↔ nOL (Kurven, unlaminiert) | 1,62 / 3,61 |
| Certify-Mittel zur Referenz: oL / altML / nML / nOL | 1,51 / 3,43 / 3,01 / 2,43 |

Zonen (altML → nML): Lichter 3,34 → 2,10; Mitten 2,94 → 2,04; Tiefen 2,02 → 2,12; Dunkel 3,71 → 3,74.

Modellprüfung: τ/F neu 0,885 / 0,888 / 0,856 und F 1,62 / 1,64 / 1,72 % (alt 0,881 / 0,884 / 0,845, F 1,35 / 1,42 / 1,47 %), Modellfehler Mittel 0,83 / Max 2,42. Das alte Modell sagt nML aus nOL mit Mittel 0,97 / Max 2,55 voraus → Modell trägt bei geänderten Kurven.

## Verworfen: Master 10→3 / 20→16 / 40→36 / 70→68 zusätzlich zur M-Kurve
Nutzer (28.10.): optisch völlig daneben – zu hell, Tonwertabrisse in hellen Verläufen (Steigung 0,3 zwischen 0 und 10 % zu flach). Nicht wieder vorschlagen; Master bei 10 % nicht unter ca. 7.

## Durchlauf 2: Master 10→8 / 20→19 / 40→39 / 70→70 + Magenta 10→11,5 / 20→21,5 / 40→42 / 70→71 + Yellow wie oben (PMM „…_ML-MMY“, Report ML1)
| | ΔE00 zum Ziel Mittel / Max |
|---|---|
| altML (ohne Kurven) | 2,95 / 7,57 |
| nML (Master + Y) | 2,36 / 6,92 |
| m3 (Master + M + Y) | **2,15 / 6,02** |

Certify-Mittel zur Referenz 2,98 (Max 10,4; Spots ML → nML → m3: 3,00 → 2,33 → 2,12 ΔE zum Ziel).
Zonen altML → nML → m3: Lichter 3,34 → 2,10 → 1,88; Mitten 2,94 → 2,04 → 1,65; Tiefen 2,02 → 2,12 → 2,14; Dunkel 3,71 → 3,74 → 3,60.
Graufelder: 20/20/20 ΔE 2,2 → 0,7; CMY-Grauverlauf 20/12/12 2,5 → 1,2; 40/27/27 2,2 → 0,5; K-Rampe 20/40 % 2,6/2,0 → 1,2/0,7. Schwächer: 70/70/70 1,2 → 1,9; Cyan 20–40 % ca. 2,1–2,5 (Cyan nicht korrigiert).
Papier laminiert L* 89,4 (Ziel 92,7) – nicht über Kurven erreichbar; Tiefen/Dunkel unverändert (Schwarzboden), Sättigung (Blau 100/100/0/0, Rot 0/100/100/0) bleibt bei ΔE ca. 3,2–3,6.

## Restabweichung / Folgerung
- Mittel ΔE00 2,15; „ideal“ nach Modell wäre ca. 1,2–1,5 → noch ca. 0,3–0,6 durch Cyan/Feinabstimmung erreichbar; der Rest ist Papierweiß, Schwarzboden und Sättigung (nur über geänderten Weißpunkt PMM+ bzw. Referenz).
- Unlaminiert verschlechtert sich der Druck mit Kurven (Certify 1,51 → 2,43): Kurven nur in einer eigenen „…_ML“-PMM-Variante.
- Cyan-Korrektur wäre Kompromiss (Lichtkorrektur senkt Chroma weiter) – nur klein testen (z. B. 10→8, 20→17,5, 40→37,5).
- Nächster Schritt PMM-Analyzer 2.7.1: Kurvenvorschlag aus der empirischen Rampeninversion (Einzelrampen + τ/F, ohne ICC-Kette), Basis = Report mit aktuellen Kurven; Master bei 10 % nicht unter ca. 7 (Tonwertabrisse).
