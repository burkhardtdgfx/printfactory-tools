# PMM-Analyzer

Tool (Kommandozeile + Qt-Oberfläche) zum Analysieren und Vergleichen von PrintFactory-PMM-Dateien
(Print Media Mode). Liest die in der PMM enthaltene `PrinterCalibration.xml`
(Linearisierung je Farbkanal) und die eingebetteten ICC-Profile aus und wertet
sie aus - inklusive Gamut-Berechnung direkt aus dem Farbprofil-LUT.

Eine PMM ist technisch ein ZIP-Archiv, meist ohne `.zip`/`.pmm`-Endung - das
Tool erkennt das automatisch, egal welche (oder keine) Endung die Datei hat.

## Installation

Python 3.10 bis 3.13 (colour-science unterstützt 3.14 noch nicht).

```bash
pip install -r requirements.txt
```

Die mitgelieferte `ISOcoated_v2_eci.icc` muss im selben Ordner wie
`pmm_analyzer.py`/`pmm_analyzer_gui.py` liegen bleiben (wird für
`--reference-space ISOcoated_v2` gebraucht, siehe unten).

## Nutzung

**Eine PMM analysieren** (Ausgabe in der Konsole):
```bash
python pmm_analyzer.py info "APA_909-FS_-_720x720_12p_A"
```

**Mit HTML-Report** (Charts + Tabellen, öffnet sich im Browser):
```bash
python pmm_analyzer.py info "APA_909-FS_-_720x720_12p_A" --report bericht.html
```

**Zwei PMMs vergleichen** (z.B. zwei Chargen desselben Modus, oder zwei
verschiedene Druckmodi):
```bash
python pmm_analyzer.py compare alte_kalibrierung.pmm neue_kalibrierung.pmm --report vergleich.html
```

**Mit Referenzprofil im Gamut-Diagramm** - entweder eine eigene Datei:
```bash
python pmm_analyzer.py info "APA_909-FS_-_720x720_12p_A" --report bericht.html --reference eigene_datei.icc
```
oder eines der eingebauten Referenzprofile, ganz ohne Datei-Upload
(`ISOcoated_v2` ist mitgeliefert, `sRGB`/`AdobeRGB`/`DisplayP3` werden direkt
aus den genormten Primärvalenzen berechnet) - funktioniert bei `info` und
`compare` gleichermaßen, immer zusammen mit `--report`:
```bash
python pmm_analyzer.py info "APA_909-FS_-_720x720_12p_A" --report bericht.html --reference-space ISOcoated_v2
python pmm_analyzer.py compare alt.pmm neu.pmm --report vergleich.html --reference-space sRGB
```
Das Referenzprofil erscheint als durchgängige schwarze Kontur über dem eigenen
Gamut im Chart - so lässt sich auf einen Blick sehen, wo der eigene Drucker den
Referenzfarbraum über- oder unterschreitet.

**Mit eigenen L*-Helligkeitsschnitten** (Standard: keine, Toleranzband ±5):
```bash
python pmm_analyzer.py info "APA_909-FS_-_720x720_12p_A" --report bericht.html --l-values "20,50,80" --l-tolerance 8
```

## Was wird ausgewertet?

*Aktuelle Version: siehe Fenstertitel der GUI bzw. `pmm_analyzer.__version__`*

**Aus `PrinterCalibration.xml`:**
- Druckermodell (`ProfileGroup`), Tintensatz, Medium, Modus, Auflösung, Scan-Speed,
  TotalInkLimit, GamutVolume, Kalibrierungs-Erstellungs-/Änderungsdatum
- Messtarget: Anzahl Messfelder, Messgerät und Messfilter (aus dem CGATS-Kopf
  der mitgelieferten `VISU Target.txt`, z.B. "1092 Felder, X-Rite i1 Pro v2 (M0)")
- Je Farbkanal: Linearisierungsmethode (SCTV/CIELab), Zielwert, Ink-Volumen-Bereich,
  TargetCurve-Cutback (z.B. wenn Cyan absichtlich nicht auf 100% Tonwert gefahren wird),
  Sättigungspunkt (Clip) inkl. Light-Tinten-Varianten, DarkInkStart (Übergangspunkt
  zur Light-Tinte bei Light/Heavy-Tintensystemen)
- **Warnung bei zu engem Suchbereich**: liegt der Sättigungspunkt (Clip) direkt am
  oberen Rand des konfigurierten Suchbereichs (`MaxInkVolumeEnd`), war der Bereich
  vermutlich zu eng, um die echte physikalische Sättigung zu erkennen - der Clip
  wäre dann nur ein Abschneiden am Bereichsrand. Praktisch relevant für den
  Workflow "erst mit weitem Suchbereich messen, dann mit Marge oberhalb des
  gefundenen Clips einschränken, um die Messfelder-Auflösung im relevanten
  Bereich zu konzentrieren" - zeigt an, wenn die gewählte Marge zu knapp war
- **Chroma-Maximum je Kanal**: Ink%, bei dem die Chroma (C*) ihr Maximum erreicht,
  im Vergleich zum tatsächlichen Sättigungspunkt - zeigt "Gamut-Faltung" (z.B. bei
  Cyan häufig zu beobachten: die Chroma erreicht ihr Maximum spürbar vor 100% Ink
  und fällt danach leicht zurück, während Helligkeit/Tonwert weiter sinken). Das
  erklärt, warum ein tonwertbasierter Cutback und ein gamutbasierter Clip
  (z.B. PrintFactorys Ink-Clip-Dialog) bei genau diesen Kanälen auseinanderlaufen
  können. Wird nur markiert, wenn das Maximum deutlich (>10 Prozentpunkte) vor dem
  Sättigungspunkt liegt UND eine nennenswerte Chroma vorlag (Schwelle, damit z.B.
  Black nicht fälschlich markiert wird, nur weil es beim Abdunkeln neutraler wird)
- **Warnung bei fehlender TargetCurve**: hat ein SCTV-linearisierter Kanal
  (`LinearizeBy: ISO 20654 SCTV`) kein `TargetCurve`-Tag, ist unklar, ob/wie
  stark PrintFactory ihn beim Tonwert gekappt hat. Andere Linearisierungs-
  methoden (z.B. CIELab Lightness bei Black) sind ausgenommen, da dort keine
  TargetCurve erwartet wird. Beobachtung: tritt eher bei sehr früh begrenzten
  Kanälen auf (z.B. Magenta @50% ohne, @60% mit Cutback-Tag) - die genaue
  Schwelle ist nicht dokumentiert, daher bewusst ohne Grenzwert-Feinjustierung
- **Spot-Color-Einstellungen** (ab 1.16): `Smoothing`, `SpotBlackStart`, `SpotBlackMax`,
  `SpotStepGradation` und - falls in der PMM vorhanden - `SpotCleaning`; im Vergleich
  werden Unterschiede hervorgehoben (relevant z.B. für ΔE-Abweichungen bei Tonwerten
  trotz gutem Solid)
- **Profile/Varianten** (ab 1.16): Tabelle aller Varianten (Visual Match, EcoSave,
  Perceptual, ...) mit Intent, DeviceLinkType, BlackGeneration, InkLimit,
  Schwarzaufbau und Drucker-ICC. Hinweis, wenn Varianten sich nur im Intent
  unterscheiden; Warnung bei unterschiedlichem InkLimit/Schwarzaufbau innerhalb einer
  PMM oder identischen Doppel-Varianten; im Vergleich die Unterschiede je Variante
- Treiber-Einstellungen (`DriverSettings`): Quality, Screen, Contrast, Drytimepp
  als Kontext, sowie eine automatische Warnung, falls eine `DensityAdjust*`-Dichte-
  Anpassung ungleich 100% steht (verschiebt die Farbe zusätzlich zur Linearisierung,
  unabhängig vom ICC-Profil). Der Quality-Rohwert steht zusätzlich direkt unter dem
  Mode-Namen, damit ein Mode-Name-vs-tatsächliche-Einstellung-Mismatch auffällt
  (Mode manuell umbenannt, aber Quality-Feld nicht mit angepasst) - bei Roland-
  artigen PMMs direkt als Auflösung/Passes lesbar (`Resolution`/`ScanSpeed`),
  bei Epson-artigen PMMs nur als opaker Zahlencode (z.B. "9") ohne bekannte
  Zuordnungstabelle zu Auflösung/Passes
- Beim Vergleich (`compare`, siehe unten) werden zusätzlich **alle** DriverSettings-
  Felder (nicht nur Density) automatisch A/B gegenübergestellt, sofern beide PMMs
  vom selben Druckermodell sind - deckt z.B. unterschiedliches Quality oder
  Bi-direction zwischen zwei ansonsten gleich benannten Modi auf
- Tunings (`<Tunings>`): dokumentiert, gegen welches Referenzprofil ein DeviceLink
  (z.B. "EcoSave") normalisiert wurde, inkl. `GrayCorrection` (manuelle Grau-/
  Neutralkorrektur, z.B. "+ 2.0 Blue") - beim Vergleich wird hervorgehoben, wenn
  sich die GrayCorrection zwischen zwei PMMs unterscheidet
- Spektrale Messpunkte werden über CIE 1931 2°/D50 in Lab umgerechnet, daraus
  ergibt sich die vollständige Linearisierungskurve je Kanal - inkl. Light-Tinten-
  Varianten (Light Cyan/Magenta/Black) als hellere, durchgehende Linien in
  derselben Farbfamilie wie der zugehörige Hauptkanal im selben Chart
- Kanäle/Tinten werden immer in fester, RIP-üblicher Reihenfolge angezeigt
  (Cyan, Light Cyan, Magenta, Light Magenta, Yellow, Black, Light Black,
  Orange, Red) statt alphabetisch

**Aus den ICC-Profilen:**
- Header (Klasse, Farbraum, PCS, Erstelldatum, Beschreibung)
- Weiß-/Schwarzpunkt
- Bei Druckerprofilen (Klasse `prtr`): der reale Gamut wird primär aus dem
  `gamt`-Tag berechnet (ICC-Gamut-Boundary, meist 33 Gitterstufen - deutlich
  feiner als die A2B0-Farbtabelle mit oft nur 6 Stufen/Kanal bei Extended-
  Gamut-Druckern). Das ist vermutlich dieselbe Datengrundlage, die PrintFactory
  für sein eigenes "Color Gamut of the Printer"-Diagramm nutzt - unsere Kontur
  liegt dadurch spürbar näher an PrintFactorys eigener, "großzügigerer"
  Darstellung als zuvor. Fehlt das `gamt`-Tag oder hat es eine nicht
  unterstützte Inputkurve (kommt bei manchen extern erzeugten ICC-Profilen vor,
  z.B. bestimmten ISOcoated-Verteilungskopien), fällt das Tool automatisch auf
  die gröbere A2B0-Farbtabelle zurück. Zwei Diagramme:
  - **Gesamt-Kontur**: leicht geglättete 2D-Kontur in der a*/b*-Ebene (Blick von
    oben auf den Lab-Raum, Convex-Hull-Volumen in Lab³ weiterhin aus A2B0), mit
    Hue-Farbring als Orientierungshilfe. Die Glättung (gleitender Mittelwert
    über benachbarte Winkelsegmente) ist rein visuell, ohne die Rohdaten zu
    verändern
  - **L*-Helligkeitsschnitte**: dieselbe Kontur, aber getrennt nach 3 (editierbaren)
    L*-Werten - zeigt den bei genau dieser Helligkeit tatsächlich nutzbaren
    Farbraum, statt einer Hülle über alle Helligkeiten hinweg. Bei Nutzung des
    `gamt`-Tags exakt bei der Ziel-Helligkeit berechnet (kein Toleranzband
    nötig, da kontinuierlich interpoliert statt aus Messpunkten gesucht)
- Optional: ein selbst mitgebrachtes Referenzprofil (z.B. ISO Coated v2) wird als
  durchgängige schwarze Kontur in beiden Gamut-Diagrammen überlagert (`--reference`),
  oder alternativ ein eingebautes Referenzprofil ohne eigenen Datei-Upload
  (`--reference-space NAME`):
  - `ISOcoated_v2` - mitgeliefertes echtes ICC-Profil (`ISOcoated_v2_eci.icc`,
    liegt neben dem Skript bzw. ist in der exe eingebettet)
  - `sRGB`, `AdobeRGB`, `DisplayP3` - direkt aus den genormten Primärvalenzen
    berechnet, keine Datei nötig

**Beim Vergleich (`compare`):**
- ΔE76 zwischen den Solidfarben beider PMMs je Kanal (>3 wird markiert)
- Überlagerte Linearisierungskurven im Chart
- **Weiß-/Schwarzpunkt beider Druckerprofile gegenübergestellt** (aus den ICC-Profilen)
- Gamut-Volumen-Differenz zwischen beiden Profilen (eigene Berechnung + PrintFactorys GamutVolume) -
  fehlt das Hüllvolumen bei einer der beiden Dateien (z.B. wenn `scipy` fehlt oder die
  Berechnung an den Messpunkten scheitert), werden die Gamut-Charts trotzdem erzeugt;
  nur die Volumenzahl selbst zeigt dann "-"
- Sättigungspunkt- und DarkInkStart-Übersicht aller Tintenkanäle beider PMMs nebeneinander
- Druckermodell, Kalibrierungsdatum, Messtarget-Größe und Treiber-Dichte-Anpassungen
  im direkten A/B-Vergleich

## Neu in 1.16

- **Weißpunkt-ΔE zur Referenz**: Papierweiß (`wtpt`) jedes Druckerprofils gegen das
  Referenzprofil (ISOcoated_v2 oder eigene ICC-Datei) als ΔE2000/ΔE76 mit ΔL*/Δa*/Δb*.
  Bei den berechneten RGB-Referenzen entfällt die Zeile (deren Weiß ist Displayweiß).
- **A2B0-Vergleich** (compare): zwei Druckerprofile Knoten für Knoten (gleiche
  Kanalzahl/Gitterdichte vorausgesetzt) - mittlere/95%/max. ΔE2000, Maximum mit
  Gerätewerten und Aufschlüsselung nach Helligkeitsbereichen. Knoten oberhalb des
  TotalInkLimit sind real nicht druckbar und ziehen v.a. die dunklen Bänder.
- **Gamut-Schnitte (L*)**: Bei Punktwolken (RGB-Referenzen, A2B0-Fallback) wird jetzt
  auf den Ziel-L* interpoliert statt das Chroma-Maximum im Band zu nehmen -
  die Konturen sind damit exakter (v.a. bei L*=25 und Blau).
- **GamutVolume**: fehlt das Tag in der PMM, steht "nicht in der PMM vorhanden".
- **Icon**: Programm-/Fenster-Icon (`pmm_analyzer.ico`, `pmm_analyzer_icon.png`);
  `build.bat` bettet es in die exe ein.

## Neu in 2.0

- **Neue Qt-Oberfläche (PySide6)** im Stil von ProofView: Fusion-Style, scharf bei
  jeder Skalierung, helles/dunkles Design (Standard = Windows-Einstellung, umschaltbar).
  Die alte Tk-Oberfläche entfällt, `tkinterdnd2` wird nicht mehr gebraucht.
- **3D-Gamut-Ansicht** (Reiter „3D-Gamut“): Profil A als Volumen in den echten
  Lab-Farben, B (bzw. die Referenz) als Drahtgitter. Mit der Maus drehen (linke Taste)
  und zoomen (rechte Taste / Mausrad). Welches Profil Volumen bzw. Drahtgitter ist,
  lässt sich per Auswahl ändern. Gezeichnet wird die konvexe Hülle der Profilpunkte
  (wie beim Hüllvolumen).
- **Report mit 3D-Bild**: „Report öffnen“ erzeugt den HTML-Report erst jetzt aus den
  bereits berechneten Daten und übernimmt die aktuelle 3D-Ansicht (Blickwinkel) als
  Bild – im Browser ist die Ansicht nicht interaktiv. Die L*-Schnitte entfallen im
  Report (per CLI mit `--l-values 25,50,75` weiterhin möglich).
- **ISOcoated-Gamutkontur geglättet**: Profile mit grobem Gitter (z. B. CMYK 9⁴ Knoten)
  werden für die Kontur multilinear verdichtet; Hüllvolumen und 3D-Hülle bleiben
  unverändert.
- **Referenzprofil in der Werkzeugleiste** (Keine / ISOcoated v2 / sRGB / AdobeRGB /
  Display P3 / eigene ICC-Datei); die Seitenleiste entfällt.

## Neu in 2.8.3

- **Pfeile der Zahlenfelder eine Nummer kleiner** (`pf_style.py`): 9 × 5 px statt 11 × 6 px, mit Abstand zum Rand und zur Ziehleiste.

## Neu in 2.8.2

- **Zahlenfelder mit Ziehleiste** (`pf_style.py` STYLE_VERSION 4, in allen fünf Programmen gleich): größere Pfeile (11 × 6 px in 24 px breiter Spalte). Steht die Maus über einem Zahlenfeld, erscheint zwischen Pfeil hoch und Pfeil runter eine kurze Linie (wie in CorelDRAW); daran den Wert hoch-/runterziehen (ein Schritt je 4 px, Umschalt = 10 Schritte, Strg = Zehntelschritte, Esc = Startwert). Pfeile, Mausrad und Eintippen wie bisher.

## Neu in 2.8.1

- **3D-Gamut: Hülle am Schwarzpol ohne Wellen.** Die GBD-Fläche wird jetzt zylindrisch aufgebaut (Raster L\* × Farbton, `GBD_NL = 100` Stufen, cos-verteilt und damit an den Polen dichter; je Segment die größte Chroma, Lücken je Farbton in L\* interpoliert, Chroma 0 an Schwarz- und Weißpol). Vorher sortierte das GBD die Punkte nach Elevation um L\* 50, was nahe dem Schwarzpol Wellen und einen Trichter erzeugte. Das Datenraster ist grob (56 × 108, `GBD_NLC/NHC`), wird leicht geglättet (Rand nie unter 98 % der Rohwerte) und per kubischem Spline auf das Anzeigeraster (100 × 144) gebracht – ein feines Datenraster zeigte ein Treppenmuster (erste 2.8.1-Fassung). Test 6-Kanal-PMM und ISOcoated: 0,1–0,3 % der Punkte um höchstens 3 Lab-Einheiten außerhalb. Hüllvolumen und „außerhalb Farbraum“ unverändert.

## Neu in 2.8.0

- **3D-Gamut: neue Darstellung der Hüllen.** Das kleinere Profil ist ein farbiges, beleuchtetes Volumen in echten Lab-Farben (Schattierung nach Flächennormale, Licht aus ca. 300° / 45° Höhe), das größere eine transparente graue Schale darum. Die Fläche kommt nicht mehr aus der konvexen Hülle der A2B-Knoten, sondern aus den **abgetasteten Geräteflächen** des Profils (A2B1, multilinear interpoliert): je Kanalpaar zwei Kanäle 0–100 % im feinen Raster (28 × 28), die übrigen Kanäle auf 0 oder 100 % (bei 6 Kanälen 240 Flächen), dazu Punkte auf der TAC-Ebene; Punkte über dem **TotalInkLimit der PMM** fallen weg (`ICCProfile.tac_limit`). Daraus entsteht das **Segment-Maximum** (GBD): je Elevation × Farbton der größte Radius um die Mitte der L-Achse (L* 50), Lücken nahe Weiß/Schwarz zum Pol hin interpoliert, geglättet. Ergebnis: glatte Fläche ohne die Zacken der konvexen Hülle. RGB-Referenzräume und Profile ohne A2B-Tabelle nutzen ihre Punktwolke.
- **Umschalter „Darstellung der Hülle“** in der 3D-Seitenleiste: „Glatt, schattiert (Geräteflächen)“ (Standard) oder „Konvexe Hülle (wie bis 2.7)“; wird gemerkt (`gamut_style` in `settings.json`) und gilt auch für den HTML-Report.
- **Hüllvolumen** und die Prüfung „Spotfarbe außerhalb Farbraum“ rechnen weiter mit der konvexen Hülle der A2B-Knoten (unverändert, damit die Zahlen vergleichbar bleiben).
- **Eingabefelder:** `pf_style.py` (STYLE_VERSION 3, in allen fünf Programmen identisch) ist unverändert; Klick ins Feld markiert den Inhalt, Zahlen werden beim Tippen übernommen.
- **„Spotfarben“ statt „Sonderfarben“** in Oberfläche, Meldungen, Hilfe, LIESMICH und README. (`spot_rating.py` bleibt unverändert, identisch mit ProofView; nur der Docstring nennt noch „Sonderfarben“.)

## Neu in 2.7.6

- **Laminat übersichtlicher.** Sind zwei PMMs geladen (A/B-Vergleich), ist der Reiter „Laminat“ ausgegraut (auch Strg+5; Tooltip: „Laminat arbeitet mit einer PMM und zwei Certify-Reports“), ebenso fallen „Correction“ in der Linearisierung und „Simulation“ in der Zertifizierung weg. Mit einer PMM funktioniert alles wie bisher, auch bei weniger als zwei Reports (die Ansicht zeigt, was zu laden ist).
- **Einstellungen ▸ „Laminat-Funktionen anzeigen“** (Standard an, wird gemerkt als `show_lam` in `settings.json`): aus = Reiter Laminat, Correction und Simulation sind ausgeblendet, der Analyzer verhält sich wie ein reiner PMM-/Certify-Vergleich.
- **Geführter Ablauf in der Ansicht Laminat:** Schrittleiste „① Report ohne Laminat laden › ② Report mit Laminat laden › ③ Vorschlag prüfen › ④ Simulation in Zertifizierung“ (erledigte Schritte mit ✓, der nächste fett; mit „i“ ausblendbar). Unter 2 Reports steht die Schaltfläche „Certify-Report hinzufügen …“, ab 2 Reports „Simulation ansehen ▸“ (wechselt in die Zertifizierung und schaltet die Simulation ein). Die Zuordnung ohne/mit Laminat erfolgt nach dem Dateinamen (…_oL / …_mL / …_ML), sonst nach Ladereihenfolge; die Zertifizierung zieht mit (A = ohne, B = mit Laminat). Tauschen (⇄) und „Ziel“-Report liegen hinter „Mehr …“; die Auswahl öffnet sich von selbst, wenn die PMM aktive Kurven hat.
- **build.bat:** die Setup-Erzeugung (ISCC) wird bei Fehler bis zu dreimal mit 5 s Pause wiederholt (Fehler 110 „EndUpdateResource“ auf dem OmniBook, wie bei ArgyllCal und ProofView).

## Neu in 2.7.5

- **Linearisierung ▸ „Correction“: kompakte Wertetabelle.** Links der Kanalname in Kanalfarbe, mittig unter jedem Stützpunkt der x-Achse nur noch die Änderung („→ 7,5“; Vorschlag fett, Unverändertes grau); der aktuelle Wert ist an der dünnen Kurve abzulesen. Die Zeilen sind niedrig und fest, das Diagramm bekommt die Höhe. Die x-Achse ist bei allen Stützpunkten beschriftet (0 / 10 / 20 / 40 / 60 / 70 / 80 / 100).
- **„i“-Schaltfläche** links neben dem „?“: blendet die Erklärtexte ein/aus – Hinweiszeilen und Simulationshinweis in der Zertifizierung, Erklärzeilen unter den Kennzahlen, Hinweis zum Profil-Schwarzpunkt, 3D-Bedienhinweis, Tooltips der Diagrammumschalter, Erklär- und Fußnotentexte der Ansicht Laminat und des Kurvenvorschlags. Messwerte, Tabellen und Warnungen bleiben sichtbar. Der Zustand wird gemerkt (`show_hints` in `settings.json`, Standard: an).

## Neu in 2.7.4

- **Kurvenvorschlag bleibt bei Master / Magenta / Yellow.** Cyan und Black bekommen nur dann eine Kurve, wenn sie das mittlere ΔE00 zum Ziel um mindestens 0,3 verbessern (`OPT_CK_GAIN` in `laminat.py`; es werden beide Varianten gerechnet und verglichen). Sonst bleibt die Kurve unverändert, und der Vorschlag nennt den Grund.
- **Zertifizierung ▸ „Simulation“:** A bleibt der Report ohne Laminat (Werte unverändert), nur B springt auf die erwarteten Werte. Die Sortierung der Felder bleibt wie ohne Simulation (nach der echten Abweichung ML gegen ohne Laminat), damit sich A, B und Simulation Zeile für Zeile vergleichen lassen.
- **Datei ▸ „Neu“** (Strg+N) setzt den PMM-Analyzer in die Ausgangsstellung zurück: keine PMM, Reports, Simulation und Auswahlen; Thema, Monitorprofil, Ordner und Referenzprofil bleiben.
- **Laminat ▸ Tauschen (⇄)** und die Auswahl „ohne / mit Laminat“ ziehen die Zertifizierung mit: A = ohne Laminat, B = mit Laminat (Tabelle, Kennzahlen, Sortierung folgen). Die Auswahl in der Ansicht Laminat bleibt nach dem Tausch erhalten.

## Neu in 2.7.3

- **Linearisierung ▸ „Correction“** (vorher „Simulation“; die Schaltfläche in der Zertifizierung heißt weiter „Simulation“). Unter dem Diagramm steht jetzt die **Tabelle der Korrekturwerte**: Zeilen Master / Cyan / Magenta / Yellow / Black, Spalten 10 / 20 / 40 / 70 %, je „aktuell → Vorschlag“, der Vorschlag fett (unveränderte Werte grau). Sie erscheint auch in der Ausgabe (HTML/PDF).
- **Kanalauswahl mit „Master“** (immer schwarz, auch im dunklen Thema; die Tinte Black ist dort hell) an erster Stelle. Es sind nur die Kanäle wählbar, die im jeweiligen Diagramm vorkommen: bei Tonwert / L*-Verlauf ist Master deaktiviert, bei Dot Gain / Correction sind LC / LM / LK / O / R deaktiviert. „Alle“ / „Keine“ wirken nur auf wählbare Kanäle.
- **Reihenfolge „Kanäle anzeigen“:** Farbfeld · Abkürzung · Checkbox (ein Klick auf die Abkürzung schaltet ebenfalls um).

## Neu in 2.7.2

- **Linearisierung ▸ „Simulation“:** neben „Dot Gain“ gibt es die Schaltfläche „Simulation“. Das Dot-Gain-Diagramm zeigt dann die **vorgeschlagenen Kurven** (Master, C/M/Y/K) der Ansicht „Laminat“: dünn die aktuellen Kurven der PMM, gestrichelt mit Stützpunkten der Vorschlag; die Kanalauswahl links gilt weiter. „Dot Gain“ und „Simulation“ sitzen als eigene Gruppe, durch einen Trennstrich abgesetzt von „Tonwert“ / „L*-Verlauf“. Ohne zwei Certify-Reports (ohne / mit Laminat) erscheint ein Hinweis statt des Diagramms. Die Ausgabe folgt wie bisher der Darstellung.
- **Zertifizierung: Kopfzeile R / A / B** über den Farbspalten (R = Referenz, A, B; im Einzelreport R und A bzw. B). Der Abstand zwischen Referenzspalte und A bzw. A/B ist immer gleich (7 px, auch im Einzelreport); zwischen A und B gibt es keinen Abstand.
- **Ansicht „Laminat“: nur Prozessfelder.** Spotfarben gehen bei PrintFactory ihren eigenen Weg und bleiben aus Modell (τ, F), Einstufung, Zonentabelle und Fehlerliste draußen. Ziel ist nicht die exakte Farbe, sondern eine möglichst gute **Annäherung** des laminierten an den unlaminierten Druck, primär optisch.
- **Annäherung nie schlechter als die rohe Abweichung:** „bestmögliche Annäherung“ ist höchstens so groß wie die Abweichung ohne Korrektur (vorher konnte sie bei Klemmung größer sein, z. B. 0/100/0/100: 7,57 → 7,88). Bei Klemmung zählt auch die reale laminierte Messung des Feldes selbst als Kandidat.
- **Wortwahl:** „Annäherung mit Korrekturkurven“ statt „Erreichbarkeit“, „bestmögliche Annäherung“ statt „bei idealer Korrektur“; die Einstufungen korrigierbar / Papierweiß-Grenze / Schwarzboden bleiben.

## Neu in 2.7.1

- **Kurvenvorschlag in der Ansicht „Laminat“** (Dot Gain Correction, Eingang → Ausgang in %): Master, Cyan, Magenta, Yellow und Black an den Stützpunkten 10 / 20 / 40 / 70 % (`laminat.suggest`). Grundlage ist ein **Vorwärtsmodell** aus dem Report-Paar unlaminiert/laminiert: eine Kurvenänderung verschiebt den effektiven Tonwert je Tinte, die Wirkung auf jedes Prozessfeld folgt dem Produktmodell (Empfindlichkeit d ln XYZ / d Tonwert aus den Einzeltintenrampen), das Laminat über τ und F (`XYZ_neu = XYZ_lam + τ·XYZ_ohne·(exp(Δ)−1)`). Eine Optimierung (`scipy.optimize.least_squares`, robuster Verlust) sucht die Kurven, mit denen der laminierte Druck dem Ziel (unlaminiert, ohne Kurven) über alle Prozessfelder am nächsten kommt; Master bekommt den gemeinsamen Anteil, Kanalkurven nur bei klarem Nutzen. Ohne scipy Rückfall auf die Einzelrampen-Variante.
- Probe mit den Daten vom 26.–28.10.: aus dem ersten Report-Paar (ohne Kurven) kommt Master 7,5/18/37,5/70, M 12/22/42, Y 7/16,5/39 heraus – fast genau die empirisch gefundenen Werte; die Simulation sagt für den Handwerte-Stand ΔE00 2,15 zum Ziel voraus, gemessen waren 2,17.
- Schutz vor Tonwertabrissen: Steigung zwischen den Stützpunkten 0,65–1,5 (Master bei 10 % nie unter 6,5), höchstens 8 Punkte Änderung je Stützpunkt, Schrittweite 85 % des Optimums. Ziel am Papierweiß wird mit ¹, am Schwarzboden mit ² markiert.
- Auswahl „Ziel (ohne Laminat, ohne Kurven)“ und „Vorschlag kopieren“ in der Ansicht „Laminat“; aktuelle Kurven aus der geladenen PMM (ohne PMM linear). Mit aktiven Kurven als Ziel den unlaminierten Report des ersten Durchlaufs ohne Kurven wählen.
- **Simulation in der Zertifizierung:** Schaltfläche „Simulation“ neben „Diagramm“ – A = laminierter Report, B = erwartete Werte mit dem Kurvenvorschlag (`laminat.simulate`; Auswahl wie in der Ansicht „Laminat“). Tabelle, Kennzahlen und Diagramm zeigen B als Vergleich. Nur Prozessfelder werden gerechnet; Spotfarben bleiben unverändert, „Primärfarben“ und „Grau“ nur als Veränderung eines Näherungssatzes geschätzt. Keine Messung.
- Korrektur der Erreichbarkeits-Rechnung: Wo das nötige Druckbild außerhalb von Papierweiß/Schwarzboden lag, wurde je Kanal geklemmt – das ergab teils nicht existierende Farben (z. B. ΔE 29 bei 0/100/0/100). Jetzt gilt dort als erreichbar höchstens das beste tatsächlich gemessene Druckbild.
- Richtwert, kein Garantiewert: Reihenfolge Master/Kanalkurve in PrintFactory und Wirkung auf Mischfarben sind nur genähert; eintragen, drucken, neu messen, wiederholen. Kurven nur in einer eigenen Laminat-Variante der PMM verwenden.

## Neu in 2.7.0

- **Ansicht „Laminat“ (Strg+5):** Aus zwei Certify-Reports derselben PMM/Variante – einmal ohne, einmal mit Laminat – wird das Modell `XYZ_Laminat = τ · XYZ_ohne + F` je Kanal (kleinste Quadrate über alle gemeinsamen Felder) bestimmt (neues Modul `laminat.py`, nur numpy). Die Ansicht zeigt τ und F, den Crossover (ab dieser Helligkeit macht das Laminat dunkler, darunter heller), Abweichung Laminat ↔ ohne Laminat, Modellfehler, Zonentabelle (Lichter >80, Mitten 55–80, Tiefen 35–55, Dunkel ≤35), Diagramm ΔL*/Δb* über L* und eine Einstufung je Feld: **korrigierbar** (bei idealer Korrektur ΔE00 ≤ 1), **Papierweiß-Grenze** (Druckbild müsste heller als das Papier sein) oder **Schwarzboden** (dunkler als der Schwarzboden). Plausibilitätshinweise bei verschiedenen Profilen, vertauschter Zuordnung oder schlechtem Fit.
- Noch kein Kurvenvorschlag (Master/M/Y) – folgt in 2.7.1 nach Prüfung mit einem Report der eingetragenen Kurven.

## Neu in 2.6.10

- **Spotfarben-Bewertung wie in ProofView:** gemeinsames Modul `spot_rating.py` (in ProofView identisch, wird immer überall gleich geändert). Profil-Vorhersage Lab → Profil → Lab **relativ farbmetrisch (B2A1/A2B1)** über LittleCMS ohne Vorberechnung, Ergebnis in Gleitkomma (statt bisher B2A0/A2B0 mit `icc_predict`). Bewertung nach ΔE00 Referenz ↔ Vorhersage: unter 1 **im Farbraum**, bis 3 **knapp außerhalb, erreichbar bis ΔE x**, darüber **außerhalb des Farbraums** (Tooltip im 3D-Gamut, Auswertung, Filter).
- Auswertung „Spotfarben nicht im Farbraum: x von n (davon y knapp)“, Namen mit „(knapp)“; Filter „Spotfarben nicht im Farbraum“ und 3D-Auswahl „Nicht im Farbraum (knapp + außerhalb)“. „Profil innerhalb, Messung über dE4 Toleranz“ schließt nur noch Farben aus, die außerhalb liegen (ΔE > 3).
- Die bisherige Prüfung über die konvexe Hülle der Profilpunkte (Toleranz 0,5) entfällt für die Spotfarben; Hüllvolumen und 3D-Hülle bleiben unverändert.

## Neu in 2.6.9

- **Dot-Gain-Korrektur aus der PMM anzeigen:** Der Analyzer liest die aktiven `<TonalCorrection>`-Kurven (Master und Kanäle; Knoten Eingang→Ausgang, Eckpunkte 0 und 100 mit) aus der `PrinterCalibration.xml` (`parse_calibration_xml`, `tonal_corrections`). Kanäle ohne Block oder mit linearer Kurve gelten als linear. Anzeige: Dateikarte („Dot Gain: aktiv: Master, M, Y“ bzw. „linear“), Seitenleiste „Dot-Gain-Korrektur“ (Stützpunkte, im Vergleich A/B), Ausgabe und HTML-Report (Abschnitt „Dot-Gain-Korrektur“) sowie im Diagramm unter Linearisierung → **Dot Gain** (Differenz Ausgang − Eingang in %-Punkten, A durchgezogen / B gestrichelt, Master immer sichtbar, Kanäle folgen der Auswahl).
- **3D-Gamut per Touchpad drehen:** Zwei Finger horizontal wischen dreht die Ansicht um die L-Achse (wie ← →). Vertikales Wischen bleibt wirkungslos. `TOUCH_ROTATE_DEG = 6` Grad je 120 Einheiten (negativ = Richtung umkehren).
- **Neues Programm-Icon** (Gamutkörper mit transparenter Hülle und Kurvenfeld; `pmm_analyzer.ico`, `pmm_analyzer_icon.png`).

## Neu in 2.6.8

- **3D-Hülle zwischen den Spitzen geglättet (nur Darstellung):** Die Zacken an der Silhouette (z. B. bei b* max) sind die Facetten der konvexen Hülle des groben Profilgitters. Die Täler zwischen den Spitzen werden jetzt zuerst bis zur Einhüllenden durch die Spitzen gefüllt (Dilatation über wenige Strahlen: `SURFACE_FILL_EL/HUE = 9/7`, je Strahl höchstens `SURFACE_FILL_MAX = 25` darüber) und anschließend leicht geglättet (`SURFACE_SIGMA_EL/HUE`, `SURFACE_SMOOTH_PASSES = 5`). Die Eckpunkte bleiben unverändert, die Fläche liegt nie innerhalb der konvexen Hülle und wird zu den Polen hin (Schwarz/Weiß) nicht angehoben. Im Test beträgt die Anhebung im Mittel 3,6 (ISOcoated 2,8), maximal 25 Lab-Einheiten. Hüllvolumen und „außerhalb Farbraum“ bleiben bei der ungeglätteten konvexen Hülle. 2.6.7 (nur Abtastung 90 × 180, schwächere Füllung) ist damit ersetzt.

## Neu in 2.6.7

- **Spotfarben (Certify) im 3D-Gamut:** Die Checkbox „Spotfarben anzeigen“ entfällt. Das Drop-Down hat als ersten Eintrag „Aus“ (Standard); jede andere Auswahl blendet die Spotfarben ein. Ohne Certify-Report bleibt das Drop-Down gesperrt.
- **3D-Hülle bei b* max weiter aufgefüllt:** Die Hülle wird mit doppelter Auflösung abgetastet (`SURFACE_N_L/N_H` = 90 × 180 statt 45 × 90; die Zacken an der Silhouette entstanden zum großen Teil durch zu grobes Abtasten der spitzen Gamutecken) und mit einem breiteren Gauß-Filter aufgefüllt (`SURFACE_SIGMA_EL/HUE`, `SURFACE_SMOOTH_PASSES = 15`). Die Fläche liegt weiterhin nie innerhalb der konvexen Hülle, die Eckpunkte bleiben unverändert; Anhebung höchstens `SURFACE_EXPAND_MAX = 30` und zu den Polen hin (Schwarz/Weiß) auf 0 verjüngt. Hüllvolumen und „außerhalb Farbraum“ rechnen weiter mit der konvexen Hülle.

## Neu in 2.6.6

- **Zwei Reports vergleichen mit nur einer PMM:** Ist nur eine PMM geladen, wird der erste Certify-Report Slot A, ein weiterer (anderer) Report Slot B. Beide gehören zum Profil/zur Variante der geladenen PMM (z. B. Vorher/Nachher, Proofing vs. Visual Match). Der Vergleich in der Report-Ansicht, die Spotfarben-Checkboxen „Report A / Report B“ in der 3D-Ansicht und die Filter funktionieren wie bei zwei PMMs. Mit zwei geladenen PMMs bleibt die automatische Zuordnung unverändert.

## Neu in 2.6.5

- **3D-Hülle nur noch aufgefüllt, nie abgeschnitten (nur Darstellung):** 2.6.3 und 2.6.4 haben die Zacken der Hülle abgeschnitten – dabei lagen echte Gamutpunkte (z. B. Gelb 9809-09 100 %) sichtbar außerhalb der gezeichneten Fläche. Die Zackenspitzen sind Knoten des Profils und damit echte Gamutpunkte. Die Fläche wird jetzt wiederholt geglättet und nach jedem Schritt wieder auf mindestens den Radius der konvexen Hülle angehoben (`SURFACE_SMOOTH_PASSES = 24`): sie liegt nie innerhalb der Hülle, umschließt also alle Knoten und Spotfarben, die „innerhalb des Farbraums“ gelten, und liegt höchstens `SURFACE_EXPAND_MAX = 30` Lab-Einheiten darüber (im Test im Mittel 1,8, maximal 11,5). Die Zacken werden dadurch flacher, verschwinden aber nicht ganz. Hüllvolumen und die Prüfung „außerhalb des Farbraums“ bleiben bei der konvexen Hülle. Mit `SURFACE_SMOOTH_PASSES = 0` ist die Glättung aus.

## Neu in 2.6.3

- **3D-Hülle geglättet (nur Darstellung):** Die konvexe Hülle der A2B0-Knoten zackt bei PMM-Profilen mit grobem Gitter (z. B. 6 Stufen je Kanal) an der Silhouette. Der Radius je Strahl wird jetzt mehrfach leicht gemittelt (`SURFACE_SMOOTH_PASSES = 8`) und höchstens um `SURFACE_SMOOTH_MAX = 16` Lab-Einheiten hinter die Hülle zurückgenommen; nach außen wird nichts erweitert. Hüllvolumen (Kennzahl, Report) und die Prüfung „außerhalb des Farbraums“ bleiben bei der konvexen Hülle. Dadurch kann eine Spotfarbe nahe der Zacken knapp außerhalb der gezeichneten Hülle liegen, obwohl sie als „innerhalb“ gilt. Mit `SURFACE_SMOOTH_PASSES = 0` ist die Glättung aus.

## Neu in 2.6.2

- **3D-Gamut, Spotfarben:** Der Eintrag heißt jetzt „Profil innerhalb, Messung über dE4 Toleranz“. Angezeigt werden Felder, deren Referenz innerhalb des Profil-Farbraums liegt (nicht in „Nur außerhalb“), die das Profil nach Vorhersage innerhalb der Spot-Toleranz erreicht (dE00 Vorhersage ↔ Referenz) und deren Messung im Report ein dE über 4 hat – z. B. 751C-306 50 %.
- **Werkzeugleiste:** ganz rechts die Schaltfläche „?“ (Taste F1) mit Info und Bedienung.
- Verdichten des Gitters ändert die konvexe Hülle nicht (PMM-Profile haben 6 Kanäle mit 6 Stufen); die Glättung der Darstellung kam in 2.6.3.

## Neu in 2.6.1

- **3D-Gamut, Spotfarben:** Das Drop-Down enthält zusätzlich „Nur außerhalb“ (Referenz außerhalb des Profil-Farbraums) und „Profil innerhalb, Messung über Toleranz“ (nach Profil-Vorhersage erreichbar, dE Vorhersage ↔ Referenz innerhalb der Spot-Toleranz, aber die Messung liegt darüber; typisch 751C-306 50 %).
- **A/B-Vergleich:** Bei zwei geladenen Reports erscheinen unter dem Drop-Down die Checkboxen „Report A“ und „Report B“, um die Spotfarben je Report ein- und auszublenden.
- **Linearisierung, Seitenleiste:** Kanäle kompakt nebeneinander mit Kürzeln (voller Name als Tooltip). Der Erklärtext ist jetzt Tooltip der Umschalter „Tonwert“ und „L*-Verlauf“ über dem Diagramm.
- **Tinten-Kürzel einheitlich:** C / LC / M / LM / Y / K / LK / O / R (bisher CL/ML) – auf den Dateikarten und in der Kanalauswahl.

## Neu in 2.6.0

- **3D-Gamut, Seitenleiste:** Auswahl (Volumen/Hüllvolumen), „halbtransparent“, „Ansicht zurücksetzen“ und die neuen Spotfarben-Optionen stehen jetzt in einem festen, nicht scrollenden Bereich oben; darunter scrollen wie bisher die Kerndaten. Der Bedienhinweis steht unten im scrollenden Teil.
- **Spotfarben im 3D-Gamut (aus dem Certify-Report):** Checkbox „Spotfarben anzeigen“, Auswahl „100 % und 50 %“ / „nur 100 %“ / „nur 50 %“. Je Spotfarbe: **Ring** = Referenz-Lab, **Punkt** = Messung (Rand in der Farbe von A bzw. B), **Raute** = Profil-Vorhersage; Linie Referenz → Messung, gepunktet Referenz → Vorhersage. Die Hülle des Profils bleibt zur Orientierung sichtbar. Maus über einen Punkt: Feldname, Referenz, Messung mit dE, Vorhersage, „Profil ↔ Referenz“, „Vorhersage ↔ Messung“ und ob die Farbe innerhalb oder außerhalb des Farbraums liegt.
- **Profil-Vorhersage:** neues Modul `icc_predict.py` – Referenz-Lab → B2A0 → Gerätewerte → A2B0 → Lab, also die Farbe, die das PMM-Druckprofil für den Zielwert tatsächlich erzeugen würde (ICC-v2-LUTs vom Typ lut16). Liegt die Messung nahe an der Vorhersage, aber weit von der Referenz, liegt die Abweichung am Profil bzw. Farbraum; weicht die Messung auch von der Vorhersage ab, liegt sie in der Umsetzung im Druck (z. B. bei 751C-306 50 %).
- Der HTML-Report enthält die Spotfarben im 3D-Bild noch nicht.

## Neu in 2.5.8

- **Auswertungsliste (Zertifizierung):** Die Toleranz steht im A/B-Vergleich nur noch einmal rechts (Kennzahl | A dE | B dE | Toleranz). Rot markiert weiterhin Werte außerhalb der Toleranz.
- **Kennzahlen je Feldfilter:** *Alle Felder* und *Nur Abweichungen über Toleranz* wie bisher (Report-Werte). *Alle außer Spotfarben* wie bisher, aber mit „Primärfarben (CMYK)“ (Mittelwert von C, M, Y, K). *Spotfarben* zeigt Substrat/Mittelwert/Maximum/Spot Maximum, *Grau* Substrat/Mittelwert/Maximum/Grau Mittel/Grau Maximum, *Primärfarben* Substrat/Mittelwert/Maximum/Primär C/M/Y/K/Primärfarben (CMYK). Mittelwert und Maximum sind dabei die Report-Werte.
- **Spotfarben außerhalb Farbraum:** neue Zeile in der Auswertung (Anzahl und Namen) und neuer Feldfilter. Geprüft wird, ob das Referenz-Lab der Spotfarbe außerhalb des Gamuts (konvexe Hülle) des PMM-Druckprofils liegt; bei A/B gegen das jeweilige Profil.
- **A/B-Tabelle:** zeigt alle Felder beider Reports; fehlt ein Feld in einem Report, steht dort „–“.
- **Einstellungen → Ordner:** fester Startordner für PMM-Dateien und für Certify-Reports (Öffnen-Dialoge); „Ordner zurücksetzen“ stellt den zuletzt benutzten Ordner wieder her.
- **Dateikarten A/B:** neue Zeile „Erstellt“ (Datum der Kalibrierung) über „Kalibriert“; Tinten abgekürzt (C/LC/M/LM/Y/K/LK/O/R seit 2.6.1, andere Tinten mit Namen).

## Neu in 2.5.7

- Linearisierung: Der Erklärtext in der Seitenleiste folgt der gewählten Darstellung (Tonwert / L*-Verlauf).
- Zertifizierung, A/B-Vergleich: Lücke zwischen Referenz- und A/B-Farbfeldern 7 px.

## Neu in 2.5.6

- Werkzeugleiste: „Tonwertkurven“ heißt jetzt „Linearisierung“.
- In der Ansicht Linearisierung schaltet ein Umschalter über dem Diagramm zwischen **Tonwert** (relativer Tonwert, wie bisher) und **L*-Verlauf** (Helligkeit L* über dem Farbauftrag je Kanal; Sättigungspunkt markiert). Kanalauswahl und A/B-Anzeige gelten für beide; die Ausgabe folgt der gewählten Darstellung.

## Neu in 2.5.5

- Lücke zwischen Referenz-Farbfeld und den A/B-Farbfeldern im Vergleich: 12 px (beim einzelnen Report weiterhin keine Lücke).

## Neu in 2.5.4

- Farbfeld-Abstand in der Zertifizierungstabelle korrigiert: Qt weitete die schmalen Abstandsspalten auf die Mindestbreite auf. Jetzt ist die Lücke zwischen Referenz-Farbfeld und A/B-Farbfeldern wirklich nur 1 px und es gibt sie nur im A/B-Vergleich (beim einzelnen Report stehen Referenz und Messung direkt nebeneinander). Der Abstand zum Messtext ist 24 px.

## Neu in 2.5.3

- **Optionen der Zertifizierung oben statt in der Seitenleiste:** Reports A/B (Auswahl, ×), Diagramm-Art, Feldfilter und „Certify-Report hinzufügen …“ stehen jetzt im oberen Bereich neben der Auswertung und bleiben beim Scrollen sichtbar. Die Seitenleiste zeigt nur noch das gewählte Feld und die Einstellungen laut PMM. Der Hinweistext zum Diagramm ist ein Tooltip. Ohne geladenen Report gibt es die Schaltfläche in der Mitte der Ansicht.
- Abstand zwischen Referenz-Farbfeld und den Messfarbfeldern schmaler (3 px).

## Neu in 2.5.2

- **Seitenleiste ein-/ausklappen** wie in ProofView: Pfeil ▸ oben in der Seitenleiste blendet sie aus, am rechten Rand bleibt eine schmale Leiste mit ◂ zum Wiedereinblenden. Taste F9. Gilt für alle Ansichten und wird gemerkt.
- **Zertifizierungstabelle:** Überschriften linksbündig bündig zu den Werten (nur „Feld“ wie bisher); die Zahlenspalten sind dafür ebenfalls linksbündig. Die Referenz-Farbspalte ist etwas von den Messfarbspalten abgesetzt, mehr Abstand zwischen den Farbspalten und dem Messtext. Spaltenkopf „Differenz B−A“ heißt jetzt „ΔBA“ (Tooltip erklärt es).

## Neu in 2.5.1

Zertifizierungstabelle:

- **Neue Spaltenreihenfolge:** Feld · Referenz (Lab) · Farbfelder (ohne Kopftext) · Messung (Lab) · dE2000 · ΔL* · Δa* · Δb*. Im A/B-Vergleich: Feld · Referenz · Farbfelder (Ref/A/B) · Messung A · Messung B · dE A · dE B · Differenz B−A · ΔL*/Δa*/Δb* für A und B. Sortierung bleibt dE absteigend (Vergleich: größte Differenz).
- **Zeilenmarkierung** (blaue Outline) eine Stufe dicker (2 px).
- **Farbfelder mit Monitorprofil:** Lab (D50) wird mit dem Windows-Monitorprofil (relativ farbmetrisch, Tiefenkompensierung) angezeigt. Datei → Einstellungen → Monitorprofil: Automatisch (Windows), sRGB oder eigene ICC-Datei. Ohne Profil bleibt es bei der bisherigen sRGB-Darstellung. Gilt nur für die Zertifizierungstabelle (neues Modul `monitor_color.py`, braucht Pillow – kommt mit matplotlib).

## Neu in 2.5.0

Zertifizierungsansicht überarbeitet:

- Gewählte Tabellenzeile nur noch mit dünner blauer Outline (keine Füllung, Farbfelder bleiben sichtbar).
- Auswertung als einfache Liste (Kennzahl · dE · Toleranz je Report) statt Kacheln; nur Werte über der Toleranz sind rot. Gilt auch im HTML-Report.
- Dünne Trennlinien zwischen Dateien, Auswertung und Tabelle (Griffe zum Verschieben bleiben).
- Diagramm als Overlay über der Tabelle, per Schaltfläche „Diagramm“ (Strg+D) ein-/ausblendbar.
- Neuer Feldfilter „Alle außer Spotfarben“: Spot-Felder entfallen aus Tabelle und Diagramm, „Spot maximum“ entfällt in der Auswertung, Maximum und Mittelwert werden aus den übrigen Feldern neu berechnet (Toleranz aus dem Report). Beim geprüften Report (OJ_3551GRA) liegen Maximum/Mittelwert schon im Original ohne Spotfarben – die Werte bleiben dort gleich.

## Neu in 2.4.1

- Fehler behoben: das installierte Programm startete nicht („layout_rf2.4.1+imf1.yaml nicht gefunden“) – PyMuPDF wird jetzt erst beim Einlesen eines Certify-Reports geladen, das Layout-Modul ist aus dem Build ausgeschlossen.

## Neu in 2.4.0

- **Windows-Installer** wie bei ProofView/PageView: `build.bat` (ersetzt `build_windows.bat`)
  baut `PMM-Analyzer.exe` und daraus mit Inno Setup `dist\PMM-Analyzer_Setup_<Version>.exe`
  (Startmenü, optional Desktop und „Öffnen mit“ für `.pmm`, Update ersetzt die alte Version).
- **PrintFactory-Certify-Reports einlesen** (neue Ansicht *Zertifizierung*, Strg+4):
  - Datei → „Certify-Report hinzufügen …“ (Strg+Umschalt+C) oder PDF ins Fenster ziehen;
    Zuordnung zu A/B automatisch über Medium + Modus der PMM, sonst Rückfrage.
    Mehrere Reports je PMM (z. B. Proofing und Visual Match) über die Auswahl rechts.
  - Kopfdaten (Medium, Modus, Variante, Datum, Messbedingung) und die elf Kennzahlen als Kacheln
    (Wert / Toleranz, grün/rot; bei A+B beide).
  - Feldtabelle: Referenz- und Messfarbe, ΔL*/Δa*/Δb*, dE2000, rot bei Überschreitung der
    Toleranz; sortierbar, Filter Alle / nur über Toleranz / Spot / Grau / Primär.
  - Diagramm: Abweichung Δa*/Δb* vom Nullpunkt (zeigt Farbstiche der ganzen Rampe) oder Pfeile
    Referenz → Messung in der a*/b*-Ebene; Klick auf eine Zeile hebt das Feld hervor.
  - Seitenleiste: Einstellungen der Variante aus der PMM (Intent, DeviceLinkType, MulticolorStart –
    fehlend = „aus“ –, BlackGeneration, Spot-Schwarzaufbau), Substrat gegen ICC-Weißpunkt.
  - Zwei Reports (A/B): Tabelle mit dE A | dE B | Differenz, Standard nach größter Änderung.
  - HTML-Report und CLI: `--certify report.pdf` (bis zu 2) ergänzt den Abschnitt „Zertifizierung“.
  - Braucht `pymupdf` (in `requirements.txt`). Prüft über den bekannten Referenzwert C100, ob
    die (bei PrintFactory-PDFs oft defekte) Schriftkodierung richtig zurückgerechnet wurde.
- Programm nimmt PMM-/PDF-Dateien auch von der Kommandozeile bzw. „Öffnen mit“ an.

## Neu in 2.3.0

- **Ausgabe strukturiert**: das Ausgabefenster zeigt die Analyse nicht mehr als Konsolentext,
  sondern mit Abschnittsüberschriften, Tabellen (Kalibrierung, Profil-Varianten mit gemeinsamen
  Einstellungen oben und abweichenden darunter, Sättigungspunkte A/B mit Differenz,
  Solidfarben-Vergleich mit ΔE76-Farbcodierung, A2B0-Bänder), einer Karte je Tintenkanal und
  farbig abgesetzten Hinweisen. Die Konsolenausgabe bleibt unverändert (Modul `pmm_output.py`).
- **Linearisierungsdiagramm in der Ausgabe**: dasselbe Tonwertdiagramm wie in der Ansicht
  Tonwertkurven (bei Einzelanalyse im Abschnitt Linearisierung, beim Vergleich vor den
  Solidfarben), im aktuellen Design und passend zur Kanal-/Dateiauswahl.
- **Gleiche Achsen im Report**: das Linearisierungsdiagramm im HTML-Report ist jetzt ebenfalls
  das Tonwertdiagramm (X = Farbauftrag %, Y = Tonwert %), nicht mehr Farbauftrag gegen L*.
- **Checkboxen hinter A und B** (Seitenleiste, nur in der Ansicht Tonwertkurven): Kurven der Datei
  A bzw. B ein-/ausblenden; B bleibt auch allein gestrichelt.
- **Ink clip** wie im PrintFactory Calibrator: gedruckte Tintenmenge bei 100 % Eingabe = Ende der
  `<ResultCurve>` je Tintenblock (nicht das `<Clip>`-Tag). Anzeige in der Seitenleiste (beim
  Vergleich mit Differenz), in der Ausgabe, im Kanalblock und in beiden HTML-Reports.

## Neu in 2.2.0

- **Ansicht Tonwertkurven** (Schaltfläche in der Werkzeugleiste, Strg+3): relativer Tonwert
  (Farbabstand ΔE76 zum Papier, auf den Sättigungspunkt/Clip normiert – Prinzip ISO 20654 SCTV)
  über der Tintenmenge. Eine Kurve je Kanal in Tintenfarbe, Light-Tinten dünner und aufgehellt
  im selben Diagramm, Sättigungspunkt als Punkt, gepunktete Gerade = ideal linear bis zum Clip.
  A durchgezogen, B gestrichelt; Kanäle in der Seitenleiste einzeln ein-/ausblendbar (Alle/Keine).
- **Werkzeugleiste**: Datei, Referenz und die drei Ansichts-Schaltflächen
  *Ausgabe* / *3D-Gamut* / *Tonwertkurven* (Strg+1/2/3) statt des Ansicht-Menüs.
- **Hell / Dunkel / System** liegen jetzt unter *Datei* → *Einstellungen*, vor *Beenden*.
- **3D-Ansicht**: dasselbe Profil wird nie gleichzeitig als Volumen und als Hülle gezeigt.
  Wählt man in einem Feld das Profil, das im anderen schon steht, wandert das bisherige Profil
  des geänderten Feldes dorthin (Tausch). War die Hülle auf „Kein Hüllvolumen“, übernimmt das
  Volumen ein anderes vorhandenes Profil; gibt es keins, bleibt die Hülle aus.

## Neu in 2.1.6

- **Referenzprofil in der Vergleichsregel**: bei einer PMM mit Referenz (z. B. ISOcoated v2) wird
  ebenfalls das Profil mit dem kleineren Hüllvolumen farbig und halbtransparent gezeichnet, das
  größere als graue Hülle (3D-Ansicht und Report). Bei zwei PMMs gilt die Regel für A und B.
  Der Tausch-Schalter aus 2.1.5 ist wieder entfernt; die Auswahl bleibt unten in der
  Seitenleiste von Hand änderbar.

## Neu in 2.1.4

- **3D-Ansicht ist Standard**: nach dem Laden neuer Datei(en) erscheint sofort die 3D-Ansicht
  (die Textausgabe bleibt über die Schaltfläche *Ausgabe* erreichbar; Referenzwechsel schaltet nicht um).
- **Profilvergleich**: das Profil mit dem kleineren Hüllvolumen wird automatisch als farbiges,
  halbtransparentes Volumen gezeichnet, das größere als transparent graue Hülle (auch im
  Report). Die Auswahl lässt sich von Hand ändern.
- **Legende**: das Volumen-Feld zeigt einen spektralen Farbverlauf statt Grau.

## Neu in 2.1.3

- `pf_style.py` angepasst (Spinbox-Regeln entfernt, gemeinsam mit ProofView 1.9.8); keine sichtbare Änderung.

## Neu in 2.1.2

- `pf_style.py` auf Stand 2 (gemeinsam mit ProofView 1.9.7: Werkzeugleisten-Abstände,
  schmale Symbolschaltflächen). Im Analyzer selbst keine sichtbare Änderung.

## Neu in 2.1.1

- **Gemeinsamer Look mit ProofView**: Paletten, Farben und Stylesheet liegen in
  `pf_style.py` (identische Datei in ProofView 1.9.6). Neu u. a. Ausklapp- und
  Spinbox-Pfeile, Scrollbars, Tabs, Menüleiste und Tooltips im selben Stil.

## Neu in 2.1

- **Seitenleiste wie in ProofView**: Datei-Karten für A/B (Drucker, Medium, Modus,
  Kalibrierdatum, TotalInkLimit, Tinten, Messfelder), Weiß-/Schwarzpunkt, Hüllvolumen
  und GamutVolume mit Differenzen, Sättigungspunkte, Weißpunkt-Abweichung.
- **Keine Adresszeilen mehr**: Laden über *Datei* → *Öffnen*, *Datei zum Vergleich
  hinzufügen*, *Report speichern unter*; oder Drag & Drop. Zwei Dateien = automatisch
  Vergleich, die Modusauswahl entfällt.
- **Werkzeugleiste**: Datei, Referenz, Ansicht (Ausgabe / 3D-Gamut, Hell / Dunkel / System).
- **3D**: zweites Profil als transparente graue Hülle; Pfeiltasten links/rechts drehen
  um die Vertikalachse (5° je Taste, Shift = 1°).
- **Report speichern unter** erzeugt den Report und zeigt ihn direkt im Browser.
  Die 2D-a*/b*-Kontur ist aus dem Report entfallen.
- Parser: `MulticolorStart` (PrintFactory 2026.2.1) in den Varianten; InkLimit -1 mit Hinweis.

## Grafische Oberfläche (GUI)

```bash
python pmm_analyzer_gui.py
```

(`pmm_analyzer.py`, `pmm_output.py` und `pf_style.py` müssen im selben Ordner liegen.)

- **Werkzeugleiste:** Datei, Referenz, Ausgabe / 3D-Gamut / Tonwertkurven / Zertifizierung.
- **Hauptbereich:** *Ausgabe* (Textauswertung), *3D-Gamut* oder *Tonwertkurven*; rechts die Seitenleiste.
- **Einstellungen** (Datei → Einstellungen: Hell/Dunkel/System; außerdem Referenz, zuletzt benutzte Dateien, Fenstergröße)
  werden unter `%APPDATA%\PMM-Analyzer\settings.json` gemerkt.

## Als Windows-Programm bauen

Das muss auf einem Windows-Rechner passieren (PyInstaller baut nicht übergreifend).

1. [Python](https://python.org) **3.12 oder 3.13** installieren (3.10–3.13 gehen; mit 3.14 gibt es noch kein passendes colour-science)
2. ZIP vor dem Entpacken freigeben (Rechtsklick → Eigenschaften → „Zulassen“), dann alle Dateien in einen Ordner entpacken
3. `build.bat` doppelklicken – legt eine virtuelle Umgebung an, installiert die Pakete, baut
   `dist\PMM-Analyzer\PMM-Analyzer.exe` und daraus mit Inno Setup (wird beim ersten Mal über
   winget installiert) das Setup `dist\PMM-Analyzer_Setup_<Version>.exe`
4. Das Setup auf jedem Rechner ausführen (Python wird dort nicht gebraucht). Ohne Setup geht auch
   das Kopieren des ganzen Ordners `dist\PMM-Analyzer`.

Hinweise:
- Es wird ein Ordner statt einer Einzel-exe gebaut (schnellerer Start mit Qt).
  Größe ca. 300–450 MB wegen Qt, scipy, matplotlib und colour-science.
- Antivirus/SmartScreen melden bei frisch gebauten PyInstaller-Programmen gelegentlich
  False Positives – ggf. Ausnahme hinzufügen.
- Die Kommandozeilen-Version lässt sich separat bauen (Befehl am Ende der Build-Ausgabe).

- DeviceLink-Profile (Klasse `link`, z.B. "EcoSave > ISO Coated v2") werden
  erkannt und ihre Metadaten ausgegeben, aber nicht für die Gamut-Berechnung
  herangezogen (deren Eingang ist kein Lab-PCS, sondern meist CMYK).
- Referenzprofile, die nur als Pfad in der PMM verlinkt sind (z.B. das externe
  ISO-Coated-Referenzprofil eines DeviceLinks), liegen der PMM nicht bei und
  können daher nicht mit ausgewertet werden.
- Die generische Kopfdaten-Erkennung sucht nach gängigen Tag-Namen (Media,
  Mode, Resolution, ...). Falls eine PMM-Version abweichende Tag-Namen nutzt,
  werden diese Felder u.U. nicht angezeigt - die Linearisierungs- und
  ICC-Auswertung ist davon unabhängig und funktioniert trotzdem.

## Technischer Hintergrund

Das mitgelieferte ICC-Parsing ist eine eigene, schlanke Implementierung
(kein LittleCMS o.ä.) und deckt genau das ab, was für diese Analyse gebraucht
wird: Header, Text-Tags (`desc`, `cprt`, `mluc`), XYZ-Tags (`wtpt`, `bkpt`)
und `mft2`-LUT-Tabellen (`A2B0` etc., ICC-v2-Lab-Encoding mit Skalierung
durch 65280). Exotischere Tag-Typen (z.B. `mAB `/`mBA ` aus ICC v4) werden
aktuell nicht ausgelesen - PrintFactory-Profile nutzen durchgehend v2/`mft2`.
