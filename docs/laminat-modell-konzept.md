# Laminat-Modell für den PMM-Analyzer (Konzept, Stand 24.10.2026 – noch nicht gebaut)

Status: Idee/Konzept, vom Nutzer als "hoch interessant" eingestuft. Wird erst nach seinem Auftrag gebaut (Sammelliste, nicht Teil von 2.6.x).

## Anlass

Frage des Nutzers (24.10.2026): Die Farbänderung durch das Laminat wurde bisher nur an den neutralen Graufeldern bestimmt – sie müsste sich doch in allen Messwerten zeigen. Auswertung aller 72 ISO-12647-7-Felder + 8 Pantone-Spots aus drei Certify-Berichten vom 05.10.2026 (gleicher Druck, MD5_100G 16 Pass (09c) WP93, Proofing, ISO Coated v2, i1Pro2 M0): `..._oL.pdf` (unlaminiert), `..._metaL.pdf`, `..._decalL.pdf`. Differenz = laminiert − unlaminiert je Feld.

## Befunde (Lab, gemessen)

- ΔL ist fast reine Funktion der Feldhelligkeit (Korrelation mit L_oL = −0,96): Papier −3,0; Lichter −2…−3; Nulldurchgang bei L≈52 (metaL) bzw. ≈60 (decalL); Tiefen +5…+13 (K100: +8,2 meta / +11,6 decal; C100/K100: +9,7 / +13,9).
- Δa/Δb sind keine Konstante: helle Neutralfelder ca. +2,4…+3,7 in b (Gelbstich), aber Gelb100 Δb −9,0 (meta)/−12,7 (decal), Magenta100 Δa −5,6/−8,1, Grün Δa +8,1/+11,7, Rot (M100Y100) Δb −13,0/−18,5, Orange 021 100 % Δb −13/−24 → Sättigungsabnahme grob 10–18 % bei Chroma 60–100.
- Graufelder erfassen nur die neutrale Achse; dafür reichen sie (Lichter/Mitten), für gesättigte Farben nicht.
- meta vs. decal: Lichter/Mitten (L>70) unterscheiden sich nur ΔE76 ≈ 0,5–1,5 → gemeinsame M/Y-/Master-Korrektur reicht; Tiefen/gesättigte Farben ΔE76 3–6 (decal stärker) → nicht mit Kurven ausgleichbar.

## Modell

XYZ_lam = τ · XYZ_oL + F   (je Kanal X/Y/Z: Steigung τ_i und Offset F_i, Least-Squares über alle Felder; Lab→XYZ mit D50-Weiß 96,422/100/82,521)

| | τ (X/Y/Z) | F (X/Y/Z, Weiß Y=100) | ΔE00 roh → Modell (Mittel / Max) |
|---|---|---|---|
| metaL | 0,8915 / 0,8974 / 0,8552 | 1,955 / 2,034 / 1,729 | 3,43 / 8,79 → 1,01 / 2,83 |
| decalL | 0,8760 / 0,8830 / 0,8561 | 3,078 / 3,189 / 2,618 | 4,24 / 11,35 → 1,06 / 2,65 |

Vereinfacht (ein τ, F proportional zu Weiß): metaL τ=0,884, F=2,07; decalL τ=0,873, F=3,20; Mittel ΔE00 1,7 / 1,5, Max 5,1 / 4,6 (3-Kanal-Variante besser).
Größte Restfehler: (0/20/0/0), (20/20/20/0), (0/40/0/0), (70/0/70/80) ca. 2,3–2,8; Messrauschen i1 ca. ΔE 0,3–0,5.

Physik: τ<1 = Durchlass des Laminats (Z etwas niedriger → Gelbstich), F = diffuses Oberflächenstreulicht der matten Folie (hebt Tiefen, entsättigt). Crossover ΔL=0 bei Y = F/(1−τ) → L≈52 / ≈60 (passt zu Messwerten). Schwarzboden des Laminats: τ·Y_min + F (ca. L 18–20), Papierweiß immer ca. 3 L* dunkler als unlaminiert (WP-Anpassung kann das nicht zurückholen).

## Vorgeschlagene Funktionen im Analyzer (noch nicht beauftragt)

1. Zertifizierungsansicht: Report "unlaminiert" + Report "laminiert" (gleicher Druck, A/B-Vergleich) → τ, F, Fit-Güte (ΔE00 mittel/max), Crossover-L*, Schwarzboden anzeigen.
2. Je Feld: Spalten Δ (gemessen), Δ (Modell), Rest; Markierung "mit Kurven korrigierbar" / "scheitert an Boden (Tiefen)" / "scheitert an Gamut/Tintenlimit (gesättigt)".
3. Vorhersage: aus einem unlaminierten Report das laminierte Ergebnis vorhersagen; umgekehrt Ziel-Lab → nötiges unlaminiertes Lab (XYZ_oL' = (XYZ_t − F)/τ) und Erreichbarkeit (benötigtes Y > Papierweiß bzw. < F → unerreichbar).
4. Laminat-Vergleich (meta vs. decal): Bereiche, in denen eine gemeinsame Korrektur reicht (L>70) und Bereiche, die abweichen.
5. Technik: Felder aus Certify-PDF über vorhandenes pf_certify.py lesen (Text-Layer ist per Ziffernsubstitution verschlüsselt: Ô=0 Ë=1 Ì=2 Í=3 Î=4 Ï=5 Ð=6 Ñ=7 Ò=8 Ó=9 Þ=. ñ=−; Felder zeilenweise aus pymupdf-Wörtern nach y gruppieren, 11 Zahlen = C M Y K + Ref-Lab + Mess-Lab + dE00; Spot-Zeilen 7 Zahlen).

## Offene Punkte / Vorbehalte

- Nur eine Messung je Laminat (meta/decal), ein Druck, i1Pro2 M0; weitere Laminat-Paare nötig, um τ/F als Laminat-Konstanten zu bestätigen.
- Modell beschreibt additiv/multiplikativ in XYZ; mögliche Nichtlinearität bei Magenta-Lichtern (Rest ~2,8).
- Folgerung für die Praxis: gemeinsame M/Y-/Master-Korrektur nur für Lichter/Mitten; Sättigungsverlust und Schwarzboden nicht per Kurve behebbar.

## Entscheidung 24.10.2026 (Umsetzungsrichtung)

- Nur Variante "Dot-Gain-Kurvenwerte" (Master, M, Y, ggf. K). Kompensiertes Referenzprofil (ICC) ist verworfen: Spotfarben aus der Bibliothek laufen nicht über das Referenzprofil und blieben unkompensiert; Drucker-ICC in der PMM wird nicht angefasst.
- Laminat einmal kalibrieren (τ, F aus oL- + Laminat-Report desselben Drucks), danach Kurvenwerte für beliebige Medien aus dem oL-Report ableiten (Laminat-Profile meta/decal im Analyzer speichern). Der Nutzer akzeptiert, dass die Werte nur Näherungen sind (±1 % Tinte), Feinabstimmung per Iteration.
- Standard-Ziel: papierrelativ (absolut als Option); Stützpunkte begrenzt (20/40/70/100), Anker bei 0 und 100; unerreichbare Felder (Schwarzboden, Sättigung) markieren.
- Offen: Stehen die aktiven Dot-Gain-Kurven im PMM-XML (Tunings)? Prüfen mit einer PMM mit gesetzten Kurven, sonst manuelle Eingabe der aktiven Kurven im Analyzer.
- Spots: Kurven wirken auf Bibliotheks-Spots nur teilweise (Solver kompensiert); Spot-Verhalten separat über Kontrollfelder prüfen.

## Entscheidung 24.10.2026 (Nutzer)

- Umsetzung nur als Kurvenwerte für die Dot Gain Correction (Master/C/M/Y/K): ISO-Coated-Referenzprofil mit vorkompensierten Lab-Werten (Stufe 2) verworfen, weil Spotfarben aus der Bibliothek nicht über das Referenzprofil laufen und unkompensiert blieben. Modifiziertes Drucker-ICC in der PMM ebenfalls verworfen.
- Gefallen hat dem Nutzer: Laminat einmal kalibrieren (τ, F aus oL- + Laminat-Report desselben Drucks), danach Korrekturwerte aus dem oL-Report beliebiger Medien ableiten; ihm ist klar, dass die Werte nicht zu 100 % stimmen (Näherung, ±1 % Tinte, Nachkorrektur per Iteration).
- Dot-Gain-Kurven: ENTGEGEN der Vermutung des Nutzers stehen sie in der PMM (geprüft 24.10.2026 an MD5_100G 16 Pass (09c) WP93 (M).pmm): PrinterCalibration.xml, `<TonalCorrection Name="Master">` in `<Linearization><Settings>` und `<TonalCorrection Name="Magenta|Yellow|…">` im `<Settings>` des jeweiligen `<Color>`-Blocks; Knoten `<Node X=Eingang Y=Ausgang [Corner="true"]>` (Anteile 0–1). Gefunden: Master 20→21,5 / 40→42 / 70→71; Magenta 25→27 / 60→61; Yellow 20→17 / 40→38 / 70→70 (jeweils 0→0 und 100→100 als Corner). Die ältere PMM (09a) hat keine TonalCorrection-Blöcke (= linear). Unveränderte Kanäle haben keinen Block. Der Analyzer liest die aktiven Kurven also aus der PMM; manuelle Eingabe nur als Überschreibung; Warnung, wenn PMM-Stand und Report nicht zusammenpassen (Varianten-/PMM-Name, Änderungsdatum).

## Trockentest 24.10.2026 (Reports 05.10., PMM 09c WP93 mit aktiven Kurven vom 30.09.)

Methode: Ziel = oL-Messwert (absolut, Proofing); nötiger unlaminierter Wert X' = (X_Ziel − F)/τ (3-Kanal-Modell je Laminat); Δln XYZ des CMY-Grauverlaufs (t,t,t) wird über die gemessene Graurampe (Master-Richtung) plus M-/Y-Einzelrampen-Empfindlichkeit (Log-Reflexionsraum) in Tintenverschiebungen gelöst, mit g'(t) der aktiven Kurven in Ausgabewerte umgerechnet.
Zusätzliche Korrektur auf die aktiven Kurven (%-Punkte Ausgabe), meta / decal:
- Master: Eingang 20 −3,1 / −3,2; 40 −1,7 / −1,0; 70 +2,5 / +5,9 (neu bei Mittel: 20→18,3, 40→40,6, 70→75,2)
- M-Kurve: 20 +1,9 / +2,4; 40 +1,6 / +2,0; 70 +3,9 / +6,7
- Y-Kurve: 20 −1,8 / −0,8; 40 −1,3 / −0,5; 70 +1,2 / +3,7
Robustheit: Master in Lichtern/Mitten stabil (einfaches 1-τ-Modell: −3,4/−3,0 bei 20, −1,7/−0,9 bei 40); M/Y hängen am 3-Kanal-Modell (Gelbstich durch τ_Z), Vorzeichen von Y wechselt im einfachen Modell → ±1; bei 70 % Spannweite meta/decal 3–4 Punkte, Messrauschen ca. ±0,5 (20 %) bis ±0,8 (70 %) → Tiefenwerte nur testweise.
Produktmodell C·M·Y gegen gemessene CMY-Grauwerte: ΔE00 1,5 (10 %), 3,0 (20 %), 5,3 (40 %), 10,4 (70 %) – Einzelrampen taugen nur für kleine Zusatzkorrekturen; Master daher direkt aus der gemessenen Graurampe.
Einzelrampen-Gegenprobe: C/M/Y/K-Lichter brauchen im absoluten Modus deutlich weniger Tinte (bis −8…−11 % bei 10 %), teils nicht erreichbar (Papier); K −6/−4/−2/≈0 bei 10/20/40/60 %. Papierrelativer Modus: Lichter ≈ 0, Tiefen sehr viel stärker (+8…+14 bei 70 %) → nicht empfohlen ohne Schwarzpunktkompensation.
Eigener Vorschlag des Nutzers (grob, 0,9 L*/1 %): Master 20→19, 40→41,5, 70→72,5 – Richtung stimmt, Rechnung ergibt in den Lichtern etwas mehr.

## Leitlinie (Nutzer, 24.10.2026)

Ziel ist keine Laborlösung, sondern eine möglichst gute Umsetzung in der laufenden Produktion mit hohem Anspruch (Beleuchtung, Chargenstreuung, Temperatur/Luftfeuchtigkeit wirken mit). Für den Analyzer heißt das: praxistaugliche Näherungswerte mit ausgewiesener Unsicherheit, schnelle Nachkorrektur per Iteration, keine Scheingenauigkeit; bei wirklich farbkritischen Anwendungen bleibt die direkte Übertragung nicht die beste Lösung.


## Datensatz 27.10.2026 – OJ_3551GRA, Color 720x1440, 16 Pass (10)

Grundlage für die Kurvenberechnung (Master/M/Y). Reports oL und ML (Metamark) vom 26.10.2026 14:03, PMM 10 und PMM+.

### Befunde
- Fit oL → ML je Kanal (XYZ_lam = τ·XYZ_oL + F, kleinste Quadrate über alle 96 Felder): τ 0,881 / 0,884 / 0,846, F 1,303 / 1,418 / 1,209 (Y-Anteil, Weiß = 100).
- dE00 oL→ML: roh Mittel 2,95 / Max 7,57 → mit Fit Mittel 1,12 / Max 3,88.
- τ ist zwischen den Datensätzen ähnlich (0,85–0,89), F schwankt (1,3–1,4 hier, ca. 2,0 im Datensatz vom 24.10.).

### PMM+ (geänderter Weißpunkt)
- PaperColorList: #Original XYZ 0,8071 / 0,8365 / 0,7239 → #Modified 0,7161 / 0,7460 / 0,6136 (Verhältnis 0,887 / 0,892 / 0,848).
- Tuning „Proofing“ mit DeviceLink auf ISO Coated v2 (ECI); PMM-ICC mit geändertem wtpt/bkpt und leicht geänderter A2B/B2A (vor allem Tiefen).
- Wirkung = praktisch nur der τ-Anteil (kein F): Lichter/Mitten und Graubalance besser (Grays Average 2,57 → 1,09), Tiefen/Dunkel und einzelne Primärfarben schlechter.
- KPIs ML → ML+: Substrate 4,13 → 3,60; Average 3,29 → 2,78; Max 6,65 → 5,50; Primary C/M/Y/K 2,07/1,22/2,99/4,73 → 1,34/1,76/3,37/4,48; Spot max 11,39 → 10,96. oL (ohne Laminat): 1,53 / 1,36 / 3,87 / 0,48/0,61/1,13/3,87 / 6,52.
- Der Bericht „ML+“ war laminiert gedruckt (Papier L* 89,25 vs. oL 92,69 / ML 89,39; K100 L* 21,5 vs. 17,94 / 21,82; Cyan-Chroma-Verlust). Fall vorerst zurückgestellt.
- dE00 je Zone (oL / ML / ML+): Lichter L>80: 1,26 / 3,83 / 2,70; Mitten 55–80: 1,19 / 3,10 / 2,11; Tiefen 35–55: 1,60 / 2,29 / 2,95; Dunkel ≤35: 2,04 / 4,14 / 4,17.

### Methode Kurvenberechnung (Vorwärtsmodell)
1. ISO Coated v2 CMYK → absolutes Lab (= Referenz im Report) → druckerrelativ (÷ wtpt der PMM-ICC).
2. B2A1 der PMM-ICC (3→6, mft2, Raster 33) → Tintenwerte C M Y K Orange Rot.
3. Korrektur a' = a + Δ_Master(a) (alle Kanäle) + Δ_M (Kanal M) + Δ_Y (Kanal Y); Knoten 10/20/40/70 %, 0 und 100 fest, PCHIP.
4. A2B1 (6 Eingänge, Raster 6) → Lab, × Restfehler (gemessen oL / Profilvorhersage).
5. Laminatmodell (τ, F) + Restfehler je Feld → Vergleich mit der oL-Messung (Ziel).
6. Optimierung `scipy.least_squares`, `soft_l1`, Grenzen ±10 Punkte, Regularisierung 0,02·|Punkte|; Stabilität per Jackknife.
- Kettenprüfung gegen gemessenes oL: dE00 Mittel 1,32 (Prozessfelder 1,23).
- Rechenskizze: `docs/laminat_rechnung.py` (Pfade anpassen; noch nicht Teil des Analyzers).

### Ergebnis / Vorschlag (Eingang → Ausgang in %)
| Kurve | 10 | 20 | 40 | 70 |
|---|---|---|---|---|
| Master | 7 | 19 | 39 | 70 |
| M | 11,5 | 21,5 | 42 | 71 |
| Y | 7,5 | 16 | 37 | 70 |

Gerundet (Punkte): Master −3/−1/−1/0, M +1,5/+1,5/+2/+1, Y −2,5/−4/−3/0.
- Fitwerte bei 70 %: Master +0,4…+1,1, M +1…+2,8, Y 0…+2,9 – unzuverlässig (Vorzeichen von Y kippt im einfachen τ/F-Modell).
- Vorhersage dE00 Mittel 2,94 → 2,12 (Lichter 3,43 → 1,91; Mitten 2,96 → 1,21; Tiefen 1,78 → 1,79; Dunkel 3,56 → 3,61). Graufelder 10/10/10: dE 4,33 → 1,12; 20/20/20: 5,25 → 0,44 (Modell, Basis ML-Messung).
- Master allein bringt kaum etwas (2,94 → 2,77); der Gewinn kommt aus der M/Y-Farbbalance (Gelbstich, Rotverlust durch Laminat).
- Nicht per Kurve korrigierbar: Papierweiß, Schwarzboden, Sättigung (Primärfarben, Sonderfarben wie PANTONE Blue 072).

### Offene Annahmen
- Die Kurven wirken auf die Tintenwerte der Profilausgabe (0–100 % je Kanal); die genaue Anwendungsstufe in PF ist ungeprüft.
- Genauigkeit ca. ±1 Punkt; M/Y unsicherer als Master; 70-%-Knoten nicht belastbar.

### Nächste Schritte
- Bericht mit eingetragenen Kurven (laminiert) folgt am 28.10.2026 → Abgleich Modell/Messung, M/Y nachführen (siehe `laminat-messung-2026-10-28.md`).
- Danach ggf. PMM-Analyzer 2.7.0: τ/F aus oL + Laminat-Report kalibrieren, Kurvenvorschlag, Warnhinweise.
