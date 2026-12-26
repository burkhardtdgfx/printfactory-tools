# Aktuelle Programmstände

Stand: 26.12.2026

| Programm | Version | Ordner im Projekt | Auslieferung |
|---|---|---|---|
| PMM-Analyzer | 2.8.3 | `pmm-analyzer/` | `PMM-Analyzer_2.8.3.zip` |
| ProofView | 2.1.9 | `proofview/` | `ProofView_2.1.9.zip` |
| PrimeView (bis 1.7.14 PageView) | 1.16.40 | `primeview/` | `PrimeView_1.16.40.zip` |
| ArgyllCal | 2.1.2 | `argyllcal/` | `ArgyllCal_2.1.2.zip` |
| SpotPalette | 1.5.4 | `spotpalette/` | `SpotPalette_1.5.4.zip` |

## Regeln

- Quellen zusätzlich im privaten GitHub-Repository `burkhardtdgfx/printfactory-tools` (seit 25.12.2026, Branch `main`,
  je Programm ein Ordner wie hier; freigegebene Stände in `VERSIONEN.md` des Repositorys, Commit „<Programm> <Version>
  freigegeben“; Git-Tags lassen sich aus Claude-Sitzungen nicht setzen). Nach einer Freigabe Projekt UND Repository
  aktualisieren. Alle fünf Programme sind dort (seit 25.12.2026).
- Vor jeder Änderung von den Quellen in diesen Ordnern ausgehen, nicht von älteren Kopien.
- Erst nach Bestätigung durch den Nutzer („läuft“, „passt“) die geänderten Quelldateien
  mit project_write in den passenden Ordner schreiben und diese Tabelle aktualisieren.
- Diese Datei vor dem Schreiben immer frisch lesen und nur die eigenen Abschnitte ändern (mehrere Chats pflegen sie;
  am 6.11. hatte ein Schreiben aus älterem Stand die PageView-Einträge 1.3.6/1.3.7 überschrieben).
- Auslieferung an den Nutzer weiterhin als ZIP mit Versionsnummer im Namen.
- Begriff (Nutzer, 7.11.2026): in allen Programmen „Spotfarben“ statt „Sonderfarben“ (Oberfläche, Meldungen, LIESMICH,
  neue Texte). ProofView ab 2.1.3 umgestellt; PageView, SpotPalette und ArgyllCal bei der nächsten Version
  mitziehen (PageView ab 1.5.2, PMM-Analyzer ab 2.8.0, SpotPalette ab 1.5.0 umgestellt). Gemeinsame Module
  (`spot_rating.py`, `spotlib.py`) nur gleichzeitig in allen Ordnern ändern.
- Gesammelte Wünsche für die nächste Version (noch nicht bauen, bis der Nutzer „bauen“ sagt):
  PMM-Analyzer → `claude/SAMMELLISTE-PMM-Analyzer.md`, ArgyllCal → `claude/SAMMELLISTE-ArgyllCal.md`,
  PrimeView → `claude/SAMMELLISTE-PrimeView.md`, SpotPalette → `claude/SAMMELLISTE-SpotPalette.md`.

## Nicht im Projekt (Binärdateien, nur in den ZIPs)

- PMM-Analyzer: `ISOcoated_v2_eci.icc` (1,8 MB, nötig für `--reference-space ISOcoated_v2`),
  `pmm_analyzer.ico`, `pmm_analyzer_icon.png`
- ProofView: `proofview.ico`, `proofview/icon.png`, `tests/test.pdf`
- PrimeView: `primeview.ico`, `primeview/icon.png` (seit 1.8.0: Gamutkörper aus `proofview.ico` vor einer Seite mit
  umgeklappter Ecke, dunkelgrauer Pfeil mit hellem Rand; per PIL/OpenCV-Skript erzeugt, Skript nicht im Projekt)
- ArgyllCal: `argyllcal.ico`, `argyllcal/icon.png` (Icon C3: Monitor mit dem Gamutkörper aus dem
  PMM-Analyzer-Icon, oben/unten angeschnitten, Messgerät am Kabel; Herstellung in
  `claude/SAMMELLISTE-ArgyllCal.md`)
- SpotPalette: `spotpalette.ico`, `spotpalette/icon.png` (Farbfächer aus sechs Streifen Blau/Petrol/Grün/Gelb/
  Orange/Rot mit weißen Etiketten, unten rechts dunkle Kreismarke mit rotem Punkt = Volltonfarbe; per PIL-Skript
  erzeugt, Skript nicht im Projekt)

Wer einen Build oder eine neue ZIP erstellt, braucht diese Dateien aus der letzten ZIP.

## Gemeinsame Module

- `pf_style.py` ist in allen Programmen identisch (gemeinsame Optik): PMM-Analyzer, ProofView, PrimeView (vorher PageView),
  ArgyllCal (`argyllcal/argyllcal/pf_style.py`, unverändert aus PageView kopiert) und SpotPalette
  (`spotpalette/spotpalette/pf_style.py`, unverändert aus ArgyllCal kopiert).
  Änderungen immer in allen fünf Ordnern übernehmen.
  Stand 26.12.2026: `STYLE_VERSION = 5` (Punkt 351b, freigegeben mit PrimeView 1.16.40 – ausgeliefert ab 1.16.37; in alle
  fünf Ordner geschrieben, ProofView, PMM-Analyzer, ArgyllCal und SpotPalette übernehmen ihn mit ihrer nächsten Version,
  ihre ZIPs bis dahin mit `STYLE_VERSION = 4`): Doppelklick in ein Zahlenfeld setzt den Neutralwert (`_InputHelper.neutral_of`,
  `_reset`): Widget-Eigenschaft `pfNeutral`, sonst 0, wenn 0 erlaubt ist, sonst der Wert beim ersten Anzeigen (`_pf_first`);
  `pfNoReset` schließt ein Feld aus; Felder ohne Pfeilspalte, schreibgeschützte und Doppelklick auf die Pfeile ausgenommen;
  danach Text markiert.
  Stand 25.12.2026: `STYLE_VERSION = 4` (Punkt 349, freigegeben mit PrimeView 1.16.36, ProofView 2.1.9, PMM-Analyzer 2.8.3,
  ArgyllCal 2.1.2, SpotPalette 1.5.4; in alle fünf Ordner geschrieben): Zahlenfelder mit 24 px breiter Pfeilspalte
  (`SPIN_BTN_W`), Pfeile 9 × 5 px (`_spin_arrow`, Bilder `pfspin2_…` im Temp-Ordner; in der ersten Fassung 1.16.34/2.1.8/…
  11 × 6 px), Ziehleiste wie CorelDRAW (`_InputHelper`: Linie 12 × 2 px zwischen den Pfeilen, nur unter der Maus; Lage über
  `style().subControlRect`; Ziehen 1 Schritt je `DRAG_PX = 4` px über `stepBy`, Umschalt ×10, Strg Zehntelschritt bei
  `QDoubleSpinBox`, Esc = Startwert); Felder mit ausgeblendeten Pfeilen brauchen in ihrem eigenen Stylesheet zusätzlich
  `::up-arrow, ::down-arrow { image: none; width: 0; height: 0; }` (in allen fünf Programmen ergänzt).
  Stand 19.11.2026: `STYLE_VERSION = 3` (mit PrimeView 1.8.22 freigegeben, in alle fünf Ordner geschrieben):
  `_InputHelper`/`install_input_helper` (von `apply_app_theme` einmal an der QApplication installiert) – Klick in ein
  Zahlen-/Textfeld markiert den ganzen Inhalt (FocusIn mit MouseFocusReason → `selectAll` per `QTimer.singleShot(0)`),
  Spinboxen mit `keyboardTracking(False)` übernehmen den Wert nach `LIVE_DELAY_MS = 450` Tipp-Pause (`interpretText`,
  danach getippten Text und Cursor wiederherstellen; formatiert beim Verlassen/Enter). Wirksam in PMM-Analyzer, ProofView,
  ArgyllCal und SpotPalette mit deren nächster Version (SpotPalette ab 1.5.0) (ZIPs bis dahin mit `STYLE_VERSION = 2`).
- `spot_rating.py` ist in ProofView (`proofview/proofview/spot_rating.py`) und im PMM-Analyzer
  (`pmm-analyzer/spot_rating.py`) identisch: einheitliche Sonderfarben-Bewertung (Vorhersage Lab → Profil →
  Lab relativ farbmetrisch über LittleCMS mit `NOOPTIMIZE`, trilinear aus 8-Bit-Lab interpoliert;
  Stufen `DE_INSIDE = 1.0` / `DE_REACH = 3.0`: „im Farbraum“ / „knapp außerhalb, erreichbar bis ΔE x“ /
  „außerhalb des Farbraums“). Änderungen immer in beiden Ordnern gleich übernehmen.
- `spotlib.py` (Sonderfarben-Bibliotheken) ist seit PageView 1.2.1 in ProofView
  (`proofview/proofview/spotlib.py`) und PrimeView (`primeview/primeview/spotlib.py`, bis 1.7.14 PageView) identisch.
  Änderungen immer in beiden Ordnern gleich übernehmen. SpotPalette nutzt eine Kopie von `spectrum_to_lab` samt
  Gewichtstabelle in `spotpalette/spotpalette/convert.py` – bei Korrekturen dort mitziehen.
- Bibliotheksauswahl (`spotlib_dir/_order/_off/_similar/_mode`) gilt gemeinsam für ProofView und PrimeView und steht in
  `%APPDATA%\ProofView\settings.json`; seit PageView 1.3.7 schreibt PageView diese fünf Schlüssel dort hinein
  (`spots.save_proofview_config`, alle anderen Schlüssel bleiben). Neue Bibliotheksschlüssel in ProofView daher auch in
  `spots.LIB_KEYS`/`LibConfig` und `spotlib_dialog.py` von PageView nachziehen.

## Archiv

Ältere Versionsabschnitte (SpotPalette 1.0–1.4, PrimeView 1.8.0–1.16.17, PageView 1.1.9–1.7.14, ProofView
2.0.11–2.0.23, PMM-Analyzer 2.4.x–2.7.x) stehen seit 25.12.2026 im GitHub-Repository `burkhardtdgfx/printfactory-tools`
unter `docs/VERSIONS-Archiv.md` (dort unverändert übernommen). Bei Fragen zu alten Ständen dort nachsehen bzw. den
Nutzer um den Inhalt bitten.

## Punkt 349 – Zahlenfelder mit Ziehleiste (alle fünf Programme)

- Freigegeben am 25.12.2026 („Freigabe für alle Programme“): PMM-Analyzer 2.8.3, ProofView 2.1.9, ArgyllCal 2.1.2,
  SpotPalette 1.5.4 (enthalten 2.8.2/2.1.8/2.1.1/1.5.3) und PrimeView 1.16.36 (siehe unten). Je Programm geändert:
  `pf_style.py` (STYLE_VERSION 4, siehe „Gemeinsame Module“), Version (`__init__` bzw. `pmm_analyzer.py`), LIESMICH (PMM
  zusätzlich README.md) und die Ausblend-Hilfe der Zahlenfelder ohne Pfeile: ProofView `app.py` (Seitenfeld), ArgyllCal
  `app._hide_spin_buttons`, SpotPalette `match_dialog._hide_spin_buttons`, PrimeView `app._hide_spin_buttons` und
  `printdialog.py`. Muster vorab in der Design-Fläche „Zahlenfelder mit Ziehleiste“ vom Nutzer bestätigt.
  Offscreen getestet (alle fünf starten, Ziehen/Umschalt/Strg/Esc, StepSpin, Felder ohne Pfeile), nicht unter Windows.

## SpotPalette 1.5.2

- 1.5.2 (am 25.12.2026 vom Nutzer freigegeben „Freigabe für beide“; in einem anderen Chat gebaut, Quellen aus
  `SpotPalette_1.5.2.zip`). Bezugsfarbe aus der Bibliothek: „Aus Bibliothek …“ (Strg+B) im Fenster „Farbe suchen“ (neues
  Modul `libpick_dialog.py`) mit Suchfeld und Auswahl einer Bibliothek; gewählte Farbe = Bezugsfarbe (Zeile „Bezug: Name ·
  Bibliothek“, nicht in den Treffern), Doppelklick auf einen Treffer = neuer Bezug, Änderung an L/a/b hebt ihn auf.
  Bibliotheken eingeordnet als Folie (Oracal, X-Film, Grafitack, MACal, PMF, Avery, 3M …; nur Spektren = Folie), Druckfarbe
  (PANTONE, HKS, CMYK) oder Sonstige (RAL, RGB, RDG, unbekannte); Häkchen „Bibliotheken: Folien / Druckfarben / Sonstige“
  schränken die Suche ein; Einordnung per Rechtsklick änderbar (nur SpotPalette). Ins Projekt: alle Text-Dateien außer
  `pf_style.py` (unverändert, STYLE_VERSION 3) und `profile/…txt` gelöscht und neu angelegt (Inhalt vorher nicht gelesen;
  Einzelheiten der übrigen Änderungen gegenüber 1.5.1 siehe LIESMICH/Quellen).

## SpotPalette 1.5.0 – 1.5.1

- 1.5.0 (04.12.2026 ins Projekt, vom Nutzer bestätigt „1.5.0 läuft“): Farbe suchen. Neues Modul `match.py` (keine
  Qt-Abhängigkeit): `Library`, `delta_e2000`/`delta_e76` (`FORMULAS` de00/de76), `proofview_config()` (liest
  `spotlib_dir/_order/_off` aus `%APPDATA%\ProofView\settings.json`), `default_dir()` (sonst `PF_LIBRARY_DIR`
  `C:\Users\Public\PrintFactory\Libraries`), `read_library` (.cxf über `convert`, .csv), `scan`, `libraries(folder,
  include_off)`, `nearest(target, sources, n, formula)`, `parse_lab` (Lab-Text in verschiedenen Schreibweisen).
  Neues Modul `match_dialog.py` (`MatchDialog`: Lab-Eingabe, Anzahl, ΔE00/ΔE76, Quellen „Bibliotheken“ (Ordner aus
  ProofView bzw. PrintFactory-Standard, optional auch in ProofView ausgeschaltete) und „geladene Paletten“, Ergebnisliste
  mit Farbfeld, Name, Bibliothek, Lab, ΔE). `app.py`: Aktion „Farbe suchen …“ (Strg+F, Werkzeugleiste), Rechtsklick in der
  Farbliste „Ähnliche Spotfarben suchen …“ mit dem Lab der markierten Farbe (`selected_lab`, `palette_labs`). Einstellungen
  `match_lab`, `match_n` (10), `match_formula`, `match_libs`, `match_pals`, `match_off`, `match_dir`. Begriff „Spotfarben“
  statt „Sonderfarben“ in allen Texten. Mit `pf_style.py` STYLE_VERSION 3 (Eingabefelder). Zahlenfelder ohne Pfeile
  (`_hide_spin_buttons`: up/down-button per Stylesheet width 0 – `NoButtons` ließ die Felder unter Fusion auf 1 px
  schrumpfen). Geändert gegenüber 1.4.0: LIESMICH, `__init__`, `app.py`, `convert.py`, `settings.py`; neu `match.py`,
  `match_dialog.py`; `icc.py`, `rename_dialog.py`, `pf_style.py` (bereits Stand 3 im Ordner), build.bat, installer.iss
  unverändert.
- 1.5.1 (04.12.2026 ausgeliefert, am 20.12.2026 vom Nutzer freigegeben „1.5.1 ins Projekt“; geändert gegenüber 1.5.0:
  LIESMICH, `__init__`, `app.py`, `convert.py`, `settings.py`): mehrsprachige CorelDRAW-Paletten
  (Anlass `cmyk.xml` = Standard-CMYK-Palette mit `<color resid>` und `<localization>`). `convert.read_palette(path,
  lang)`/`read_corel_xml(path, lang)`, `COREL_LANGS`, `_corel_localization`, `_loc_text` (Sprache → EN → erste),
  `value_name` („C0 M80 Y40 K0“); Name: name-Attribut > Lokalisierung > aus den Werten > cs; Palettenname aus der
  Ressource ohne Farbe; `Palette.languages`. UI: Combo „Corel-Sprache“ (`name_lang`, Standard DE), `_reload_palettes`.
  Test cmyk.xml: 100 Farben, „Standard-CMYK-Palette“, 99 Namen aus der Lokalisierung, 6 ohne deutschen Text → EN
  (Cyan, Magenta, Orange, Khaki, Gold, Sand). Einschränkung: Einzelnamen-Regeln hängen am Quellnamen – nach einem
  Sprachwechsel greifen sie nicht mehr.

## ArgyllCal 2.1.0 (vorher ArgyllKalibrator)

- 2.1.0 (30.10.2026, vom Nutzer freigegeben): Umbenennung ArgyllKalibrator → ArgyllCal. Paket `argyllcal/`,
  `ArgyllCal.exe`, Setup `ArgyllCal_Setup_x.exe`, Konsolentitel „ArgyllCal - …“, AppUserModelID „ArgyllCal“.
  Einstellungen `%APPDATA%\ArgyllCal\settings.json`; erster Start übernimmt `%APPDATA%\ArgyllKalibrator\settings_v2.json`
  (2.0.x) bzw. die Ordner aus `settings.json` der PowerShell-Version 1.x (`Settings._import_old`, `OLD_DIR`).
  installer.iss: AppId unverändert (ersetzt die alte Installation), `UsePreviousAppDir=no`/`UsePreviousGroup=no`,
  `[InstallDelete]` entfernt `{autopf}\ArgyllKalibrator`, `{autoprograms}\ArgyllKalibrator`, Desktop-Verknüpfung.
  Icon C3 (siehe oben). Hinweis: Nach dem Icon-Wechsel zeigte Windows für die gleiche .exe weiter das alte Symbol
  (Icon-Cache) – behoben durch Löschen von `IconCache.db` und `Explorer\iconcache*` bei beendetem Explorer.
- 2.0.1 (in 2.1.0 enthalten): profcheck-Ausgabe von Argyll 3.5 „errors(CIEDE2000): max. = x, avg. = y“ erkannt (vorher
  nur „peak err/avg err“ → Übersicht zeigte „geprüft“ statt ΔE); Fortschrittszeilen (`_NOISE`: „NN%“, Sternchen,
  „Added n/m“) nicht im Protokoll (Testlauf 397 → 120 Zeilen); Messdauer 3,4 s je Feld mit HiRes, 2,9 s ohne
  (gemessen: 600 Felder = 34 min auf dem OmniBook-OLED); build.bat wiederholt ISCC bis zu 3× mit 5 s Pause (Fehler 110
  „EndUpdateResource“ durch Virenscanner/OneDrive).
- Erster echter Lauf (30.10.2026, OmniBook, i1Pro 2, 6000 K, Gamma 2,2, 600 Felder): alle Schritte OK inkl.
  Administratorabfrage, beider Zuordnungen und dispwin; profcheck ΔE00 Ø 0,12 / max 0,66; Weiß 197 cd/m²;
  Matrix-Anteil allein ΔE76 Ø 0,76 / max 1,83. dispcal (Qualität mittel, HiRes) dauerte 32 min.

## ArgyllKalibrator 2.0.0 (Grundaufbau, gilt für ArgyllCal weiter)

- Zweck: Bildschirm kalibrieren und profilieren mit ArgyllCMS ohne DisplayCAL. Auf dem OmniBook (Windows-Build
  26300) bricht DisplayCAL bei dispcal mit `AttachConsole … Unzulässige Funktion` ab; `dispwin -I` scheitert dort
  auch als Administrator. Ersetzt die PowerShell-Version 1.0–1.2 (`ArgyllKalibrator.ps1`, nicht im Projekt).
- Aufbau (PySide6, Stil wie die anderen Programme): `app.py` (Hauptfenster: links Einstellungen in Gruppen
  Messung / Anzeige und Messgerät / Kalibrierung / Profil / ArgyllCMS, rechts Ablaufliste mit Haken, Status,
  Ergebnis und Restzeit plus Protokoll; Vorauswahl „Alle“ / „Ab Profil“ / „Nur installieren“; F5 Start, F1 Hilfe),
  `argyll.py` (bin-Ordner suchen, `dispcal -?` auslesen → Version, Anzeigen, Messgeräte im Klartext, `\\.\DISPLAYn`;
  Befehlszeilen), `runner.py` (QThread; dispcal/dispread in eigenem Konsolenfenster über `_ak_schritt.bat` mit
  `CREATE_NEW_CONSOLE`, übrige Schritte ohne Fenster mit Ausgabe im Protokoll; Abbruch per `taskkill /T /F`),
  `icc.py` (Matrix-/TRC-Tags aus `NAME_matrix.icm` ins LUT-Profil, Profil-ID genullt), `wincolor.py`
  (`InstallColorProfileW` im erhöhten Hilfsprozess: Programm startet sich per ShellExecuteEx „runas“ mit
  `--install-profile <pfad>` selbst; Zuordnung `ColorProfileAddDisplayAssociation` über Adapter-LUID/Source-ID und
  zusätzlich WCS mit Monitorschlüssel = letzte zwei Teile von `DeviceKey` wie DisplayCAL; `SetThreadExecutionState`
  gegen Standby; Prüfung auf laufendes DisplayCAL), `settings.py` (seit 2.1.0 `%APPDATA%\ArgyllCal\settings.json`).
- Ablauf: 1 dispcal `-v -dN -cN [-H] [-Iw/-Ib] -P0.5,0.5,x -m -qX [-tK] -g2.2|-g2.4|-gs|-gl -f1.0 -k0` → `.cal`;
  2 targen `-v -d3 -e4 -s9 -g17 -fN` → `.ti1`; 3 dispread mit `-k NAME.cal` → `.ti3`; 4 colprof `-ax` + `-as -O
  NAME_matrix.icm`, dann Zusammenführen (Profiltyp „XYZ-LUT + Matrix“, Standard; reines LUT-Profil zeigt Windows
  nicht in der Farbverwaltung an – vom Nutzer am 29.10. bestätigt: Matrixprofil erscheint, LUT-Profil nicht) bzw. nur
  `-as`; 5 profcheck `-k` (ΔE00 Mittel/Max in der Übersicht); 6 Installieren, Zuordnen, `dispwin -dN profil.icm`.
- Vor dem Start: Hinweis bei fehlenden Dateien (z. B. Messen ohne `.ti1`) blockiert, Rückfrage beim Überschreiben
  von `.cal/.ti1/.ti3`, Checkliste (Aufwärmen, Helligkeit, Netzteil, ACM/HDR aus, Touchscreen aus). Sind die Schritte
  1–3 abgewählt, wird die neueste Messung mit `.ti3` (bzw. `.icm`) gewählt. Messdauer-Schätzung 3,0 s je Feld mit
  HiRes (gemessen: 1000 Felder ≈ 50 min), sonst 2,5 s.
- Getestet ohne Windows: Usage-Parser, Strukturgrößen (72/64/84/840), Befehlszeilen, ICC-Merge (littleCMS), kompletter
  Ablauf mit Schein-Programmen; auf Windows siehe Lauf vom 30.10. oben.

## PrimeView 1.16.37 – 1.16.40

- 1.16.40 (26.12.2026, vom Nutzer freigegeben „Freigabe für alle Versionen von PrimeView“; enthält 1.16.37–1.16.39,
  Sammelliste Punkte 351–355; Einzelheiten in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber 1.16.36: LIESMICH,
  `__init__`, `app.py`, `imgedit.py`, `imgeditdlg.py`, `settings.py`, `spin.py`, `pf_style.py` (STYLE_VERSION 5).
  1.16.37 (351): Fenstergröße/-lage von „Bild bearbeiten“ (`settings.adjust_geom`), Doppelklick = Neutralwert (pf_style 5;
  `pfNeutral`/`pfNoReset` in `app.py`, `spin.BleedSpin`, `imgeditdlg.py`).
  1.16.38 (352): selektive Farbe parallel – alle Bereiche vom selben Ausgangsbild, C/M/Y/K addiert, Farbton/Sättigung/
  Helligkeit/Färben bei Überlappung nach Gewicht gemittelt (`apply_selective`), Hinweis `sel_overlaps`; „Auswahl zeigen“ nur
  mit dem gewählten Bereich; „Ton übernehmen“ auch im Bild „nachher“; CMYK: feste Bereiche aus den Kanalwerten
  (`_cmyk_dev_rgb`), Profil nur für eigene Bereiche/Lab; Profilfehler → Näherung mit Hinweis; Felder des eigenen Bereichs
  ziehen nach.
  1.16.39 (353): eigener Bereich links/rechts getrennt – Eintrag 20 Elemente (18/19 = voll/Übergang rechts, fehlend =
  links), `HueBar` mit vier einzeln ziehbaren Griffen (Umschalt = beide Seiten), Felder „Voll“/„Übergang“ L/R, Pipette mit
  Umschalt/Alt nur auf der Seite der Farbe.
  1.16.40 (354, 355): übereinanderliegende Griffe nach Zugrichtung, äußerer schiebt inneren nach innen; ◀/▶ am
  Farbtonbalken (1°, Umschalt 10°, Wiederholung 2°/5°) und Pfeiltasten ←/→.
  Ins Projekt geschrieben am 26.12.2026 (gelöscht und neu angelegt). Offscreen getestet, nicht unter Windows.

## PrimeView 1.16.34 – 1.16.36

- 1.16.36 (25.12.2026, vom Nutzer freigegeben „Freigabe für alle Programme“; enthält 1.16.34 und 1.16.35, Sammelliste
  Punkte 349 und 350; Einzelheiten in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber 1.16.33: LIESMICH,
  `__init__`, `app.py` (Ausblend-Hilfe), `printdialog.py`, `pf_style.py`, `imgedit.py`, `imgeditdlg.py`.
  1.16.34/1.16.35 (349): Zahlenfelder mit Ziehleiste über `pf_style.py` (siehe „Gemeinsame Module“).
  1.16.36 (350): „Färben“ in der selektiven Farbkorrektur wie Photoshop: Eintrag um Elemente 15–17 erweitert (Färben,
  Farbton 0–360 Photoshop-Skala, Sättigung 0–100; alte Einträge aufgefüllt), Bereich `SEL_ALL` „Alle Farben“, Rechnung in
  `_lch_adjust` (L wie Helligkeit, Buntheit `COLORIZE_C` 0,8 × Sättigung × (1 − |L/50 − 1|), Farbton `ps_hue_to_lch`),
  Dialog mit Häkchen „Färben“, Farbfeld und Pipette „Ton übernehmen“ (`lch_to_ps_hue`).
  Ins Projekt geschrieben am 25.12.2026 (gelöscht und neu angelegt). Offscreen getestet, nicht unter Windows.

## PrimeView 1.16.32 – 1.16.33

- 1.16.33 (25.12.2026, vom Nutzer freigegeben „Freigabe für 1.16.32 und 1.16.33“; enthält 1.16.32, Sammelliste Punkte
  345–348; Einzelheiten unter „GEBAUT in 1.16.32/1.16.33“ in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber
  1.16.31: LIESMICH, `__init__`, `app.py`, `canvas.py`, `corel.py`, `gradient.py`, `imgedit.py`, `imgeditdlg.py`,
  `objmgr.py`, `vecedit.py`; build.bat, installer.iss, requirements.txt, `pf_style.py`, `spotlib.py` und die übrigen Module
  unverändert.
  1.16.32 (345 = 210 Stufe 2, Behälter wie PowerClip): Inhalt im Behälter bearbeiten (Doppelklick, Seite abgeblendet, Esc;
  `vecedit.transform(..., inside=)` mit `_inside_block` – Matrix nach dem Behälterpfad), fremde Bildrahmen (ein Bild, genau
  eine Beschneidung in eigener q…Q-Gruppe; `_frame_of`, `clip_frames`, `adopt_clip` → /PVbox-Gruppe ohne Form, Aussehen
  gleich, Markierungen bleiben) werden bei Doppelklick/Einpassen/Entnehmen/Zuschneiden automatisch übernommen (ein
  Rückgängig-Schritt), Objektmanager mit Behälterknoten (`vecedit.box_tree`, `objmgr._nest_box`).
  1.16.33: (346) selektive Farbkorrektur in „Bild bearbeiten › Farbe und Tonwert“ (`imgedit` 7. Wert der Anpassungen,
  `apply_selective`, feste Bereiche wie Photoshop + drei eigene in LCh; `imgeditdlg.HueBar`, `SelectiveSection`);
  (347) Ansichten in „Bild bearbeiten“ aufrecht wie auf der Seite (`imgedit.orient_vals/orient_box/orient_dims`, Striche
  beim Öffnen/Übernehmen umgerechnet); (348) Deckkraftverläufe (weiche Luminanz-Maske mit Grauverlauf) bearbeiten/entfernen
  (`gradient.opacity_mask`, `set_opacity_mask`, `remove_opacity_mask`, Menü „Verlauf“); Korrektur `corel._inline_once`:
  Formen, die mit weicher Maske aufgerufen werden und intern „/SMask /None“ setzen, verloren beim Aufbereiten die Maske
  (bis 1.16.32 zerstörte jede Objektbearbeitung auf solchen Seiten den Verlauf, z. B. FlowFactory-Plakat,
  Unternehmensbroschüre). Ghostscript zeigt eine weiche Maske mit CMYK-Maskengruppe nach dem Einsetzen etwas heller (MuPDF
  und PDF-Regeln: gleich).
  Ins Projekt geschrieben am 25.12.2026: die zehn Dateien gelöscht und neu angelegt. Offscreen getestet (Regression
  runreg32/33, Behälter-Tests t1–t11, t12–t14), nicht unter Windows.

## PrimeView 1.16.23 – 1.16.31

- 1.16.31 (25.12.2026, vom Nutzer freigegeben „Beide aktuellen Versionen ins Projekt“; enthält 1.16.23–1.16.30, Sammelliste
  Punkte 329–344; Einzelheiten je Version unter „GEBAUT in 1.16.xx“ in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber
  1.16.22: LIESMICH, build.bat (hidden-import `primeview.palette`, `.presets`, `.check`, `.checkdock`, `.spin`), `__init__`,
  `app.py`, `bleed.py`, `canvas.py`, `corel.py`, `dialogs.py`, `document.py`, `finishdlg.py`, `finishgen.py`, `fitpage.py`,
  `imgedit.py`, `imgeditdlg.py`, `nodeedit.py`, `outline.py`, `recolor.py`, `render.py`, `settings.py`, `slim.py`,
  `splitdlg.py`; neu `palette.py`, `presets.py`, `check.py`, `checkdock.py`, `spin.py`; installer.iss, requirements.txt,
  `pf_style.py`, `spotlib.py` und die übrigen Module unverändert.
  1.16.23 (329–333): Output Intent bleibt nach Vektorbearbeitung erhalten (`fitpage.carry_oi`), dazu Paletten, Vorgaben,
  Prüfung mit Prüfleiste (`palette.py`, `presets.py`, `check.py`, `checkdock.py`).
  1.16.24/1.16.25 (334, 335): „Objektkopien auf eigene Seite …“ (`app._copies_to_page`, Fix mitgewanderte Form-Konturen
  `_drop_orphan_cuts`), Geschwindigkeit (u. a. `corel.py`, `slim.py`).
  1.16.26 (336, 337): dynamische Hilfslinien beim Verschieben (`canvas._align_cands/_align_best/_align_lines`), Knoten
  numerisch (`nodeedit.py`).
  1.16.27 (338): Retusche zoombar (`imgeditdlg.CloneCanvas` mit Zoom/Anker, Tasten 0/1).
  1.16.28 (339, 340): Überfüllung bei negativem Konturabstand (`off < 0.05`), Saum freigestellter Bilder (`bleed.alpha_geom`
  mit Schwelle, `SAUM_THR`, `_saum_gap`, Mischung `_image_ext(..., mix=True)`); StepSpin mit progressiver Schrittweite.
  1.16.29 (341): `bleed._alpha_shapes` (Umriss bei 50 % und Saum), `alpha_at` nur bei Berührung der Kontur, Blocker mit
  dem g50-Umriss.
  1.16.30 (342, 343): Hybrid-Überfüllung (`bleed._hybrid_ops`: Vektorpass nur für freigestellte Bilder, sonst Raster mit
  `omit`), Anzeige `render._soft_bleed` für jeden `/PVbleed`-Block; `spin.py` (StepSpin, BleedSpin bis 3 mm 0,1, darüber
  0,5) in Schneidekontur-Dialog, FitDialog, Zerlegen, Vorgaben.
  1.16.31 (344): Bildverlängerung auf das Hüllrechteck von `keep` zugeschnitten (`_image_ext_calc`), Daten identisch,
  Dateien kleiner.
  Ins Projekt geschrieben am 25.12.2026: 20 Dateien wurden gelöscht und neu angelegt (das Projektwerkzeug ersetzt nur
  Dateien, deren Inhalt vorher vollständig im Chat gelesen wurde – bei 2,1 MB nicht möglich).
  Offscreen getestet (Regressionen runreg28–31, t338–t343), nicht unter Windows.

## PrimeView 1.16.18 – 1.16.22

- 1.16.22 (23.12.2026, vom Nutzer freigegeben „Freigabe für 1.16.22“; enthält 1.16.18–1.16.21, Sammelliste Punkte
  319–328; Einzelheiten je Punkt in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber 1.16.17: LIESMICH, build.bat
  (hidden-import `primeview.guides`), `__init__`, `app.py`, `canvas.py`, `dialogs.py`, `document.py`, `finishgen.py`,
  `fitpage.py`, `icons.py`, `imgedit.py`, `nodeedit.py`, `objmgr.py`, `objsel.py`, `recolor.py`, `settings.py`, `snap.py`,
  `vecedit.py`; neu `guides.py`; installer.iss, requirements.txt, `pf_style.py`, `spotlib.py` und die übrigen Module
  unverändert.
  1.16.18: (319) Zuweisungen beim Zerlegen auf alle Teile (`fitpage.remap_many(groups=)`); (320) Lineale und Hilfslinien
  je Seite, beim Schließen verworfen (`guides.py`, Fang `snap` GUIDE/GUIDEPT, Aktion `a_rulers` Alt+Umschalt+R,
  Einstellung `rulers_on`); (321) gleichmäßige Deckkraft in % für Objekte und Bilder (`vecedit.set_opacity`, ExtGState
  `/PVOpac`), ohne Einfluss auf Weiß/Lack.
  1.16.19: (322) Weiß/Lack bei freigestellten Bildern nur auf dem freigestellten Objekt (`finishgen.alpha_geoms`, Alpha
  hart bei 50 %, immer); (323) Lineal-Schaltfläche in der Werkzeugleiste neben dem Messlineal (`icons._rulers`).
  1.16.20: (324) schnelleres Öffnen: `recolor.file_has_cut_cs`, `Document.cut_possible`.
  1.16.21: (325) Vorprüfung `document._inside_media` für Ansicht „Alles“; (326) Objektmanager analysiert im
  Hintergrund-Thread (Anlassdatei öffnet in ca. 6 s statt mehreren Minuten).
  1.16.22: (327) Fenstergeometrie und Breiten von Seitenleiste/Objektmanager werden gemerkt (`win_geom`, `panel_w`,
  `objmgr_w`; `app._remember_layout`, `restore_window`, `restore_dock_widths`; unabhängig von der Miniaturgröße,
  Vorgabe 50 : 50); (328) „Überlappungen entfernen“ wie CorelDRAW-Verschmelzen bei einem Objekt (`objsel.has_overlaps`
  mit Flächen- und Umlaufsummentest, `vecedit.remove_overlaps`; Verschmelzen mit einem Objekt nutzt es,
  `recolor.element_curve_ops` überspringt Objekte mit Überlappungen).
  Offscreen getestet (Regression gegen 1.16.21, t327, ov.pdf, pyflakes ohne Befund), nicht unter Windows. Offen:
  Punkt 329 (Output Intent fehlt nach Vektorbearbeitung → Farbverschiebung).

## ProofView 2.1.5 – 2.1.7

- 2.1.7 (25.12.2026, vom Nutzer freigegeben „Beide aktuellen Versionen ins Projekt“; enthält 2.1.5 und 2.1.6, gebaut am
  18.12.2026 in einem anderen Chat und bis dahin nicht im Projekt – Quellen aus `ProofView_2.1.6.zip` des Nutzers).
  Geändert gegenüber 2.1.4: LIESMICH, `__init__`, `app.py`, `dialogs.py`, `iccgen.py`, `icons.py`, `imagedoc.py`,
  `preflight.py`, `render.py`, `settings.py`; build.bat, installer.iss, requirements.txt, `pf_style.py`, `spotlib.py`,
  `spot_rating.py` und die übrigen Module unverändert.
  2.1.5: CutContour in den Umrissen magenta (Doppelkontur-Regel wie PrimeView 1.8.35: Schneide-Spotfarben als eine Gruppe),
  voller Dateipfad in der Dokumentinfo, vier getrennte Rendering Intents RGB/CMYK × Bild/Vektor (`intents`, Objektklassen
  `CLS_DEFAULT/CLS_RGB_IMG/CLS_RGB_VEC/CLS_CMYK_IMG` über Markerprofile im Maskendurchgang, `RenderResult.cls_map`,
  `cls_intents`), Wide-Gamut-Warnung im Preflight.
  2.1.6: Medium in der Werkzeugleiste (weiß / farbig mit Farbauswahl / transparent als Schachbrett; Tinte multipliziert auf
  das Medium bezogen auf das Papierweiß des Softproofs, Weiß-Spotfarben decken, Lack durchsichtig; Einstellungen `medium`,
  `medium_color`); Grau-Profil für DeviceGray getrennt für Bild und Vektor (`iccgen.GRAY_PROFILES` Dot Gain 10–30 %,
  Gray Gamma 1.8/2.2, `gray_path`, `render.gray_soi` über SourceObjectICC Image_GRAY/Graphic_GRAY/Text_GRAY mit
  `-dDeviceGrayToK=false`; Einstellungen `gray_img`, `gray_vec`, "" = Ghostscript-Standard).
  2.1.7: Pixelrauschen im Softproof behoben (Anlass Wappen_clean_Butterfly_GS.pdf aus PrimeView, freigestellter Schmetterling
  mit Überfüllung, Druckerprofil APA_909, „Überdrucken auch bei Druckerprofilen simulieren“ an). Ursache Ghostscript
  (10.02 und 10.08.0): tiff48nc mit `-dOverprint=/simulate`, Seite mit Separation-Farbräumen und Überdrucken-ExtGState →
  Bilder mit SMask über leerem Papier werden zu Rauschen (tiff24nc, ohne Überdrucksimulation, ohne Spotfarben-Farbräume
  oder ohne OP-ExtGState sauber). `render._strip_devicen_attributes(..., paper=False)`: ganz unten auf jeder Seite
  `q 1 g x0 y0 w h re f Q` (MediaBox + 1 pt, `page.contents_add(..., prepend=True)`); `_display_source(pdf, composite,
  paper)` mit eigener Kopie `d{n}_w.pdf`; nur der 16-Bit-ProPhoto-Durchgang im Druckermodus mit Überdrucksimulation nutzt
  sie (`src3`), Maskendurchgang, CMYK-Komposit, `render_wide`, Auszüge unverändert. Getestet mit GS 10.08 (aus den Quellen
  gebaut): Schmetterling sauber, Papier exakt weiß (16 Bit 65535, auch mit Grau-Profil Dot Gain 15 %), übrige Seite
  pixelgleich zu 2.1.6; tests/test.pdf mit/ohne Überdrucksimulation pixelgleich. Nicht unter Windows getestet.

## ProofView 2.1.0 – 2.1.4

- 2.1.0 (3.11.2026, vom Nutzer bestätigt): Vergleich in einem Fenster wie in PageView (ersetzt die Kopplung zweier
  Programmfenster aus 2.0.20; 2.0.24 – Kette schaltet beide Fenster, eine Messwerte-Leiste im rechten Fenster – wurde
  gebaut, aber durch 2.1.0 ersetzt und nicht übernommen). Aufbau: die rechte Seite B ist eine zweite, nie selbst
  angezeigte `MainWindow(host=A)`; A baut ihre Teile ein: `B.pane_box` (Kopfzeile `pane_hdr` + Ansicht + B-Statuszeile)
  in den Splitter `A.split`, `B.tb1`/`B.tb2` per `addToolBarBreak`/`addToolBar` in A, `B.pf_dock` per
  `tabifyDockWidget`. Neue Methoden in `app.py`: `_win()` (Fenster), `_pane_letter`, `_make_pane_box`,
  `_update_pane_header` („A/B · Datei · Profil ● aktiv“, blaue Linie, Fenstertitel der aktiven Seite), `start_compare(same)`
  (dieselbe Datei/andere Datei rechts; im Vergleich lädt es B neu), `stop_compare` (Teile von B lösen, Threads abbrechen,
  B nach 5 s freigeben, `_drop_pane`), `set_active(pane)` (nur die Werkzeugleisten der aktiven Seite sichtbar;
  fensterweite Tastenkürzel: `_a_actions`/`_b_actions` – B-Aktionen werden A hinzugefügt und je nach aktiver Seite
  aktiviert), `_apply_compare_panels` (Preflight der aktiven Seite, eine Messwerte-Leiste `A.dens_dock`, F9 für beide),
  `_on_cmp_btn`/`_sync_cmp_btns`. Klick in eine Seite (Eventfilter auf `view.viewport()`) macht sie aktiv; ←/→ wirken auf
  die aktive Seite. Schaltfläche `cmp_btn` (Symbol `compare` in `icons.py`, Menü: Diese Datei rechts / Andere Datei rechts …
  / Vergleich beenden; auch im Datei-Menü), Kette `link_btn` = Synchron (nur im Vergleich aktiv, wirkt auf beide).
  Messwerte: `_show_density` → `_density_lines` + `_render_density(lines, header)`; im Vergleich rendert die Seite unter
  dem Mauszeiger bzw. mit dem Messpunkt in die Leiste von A mit Kopf „A/B: Datei · Profil“, vom fremden Cursor/Messpunkt
  ausgelöste Messungen (origin „remote“) werden nicht gezeigt; `_pin_origin`. Esc beendet zuletzt den Vergleich.
  Einstellungen gelten für beide Seiten (`_after_settings` auch auf der anderen Seite). `link.py` enthält nur noch
  `PaneBus` (Nachrichten zwischen A und B über `QTimer.singleShot`, Typen view/cur/pin/hello/link); entfernt:
  `LinkHub`/QLocalServer, `open_second_window`, `set_compact_bars`, `set_follower`, `place_half`, `--link/--follower`,
  build.bat ohne `--hidden-import PySide6.QtNetwork`. LIESMICH: Abschnitt „VERGLEICH (ZWEI SEITEN IN EINEM FENSTER)“.
- 2.1.1 (4.11.2026, vom Nutzer bestätigt): Statuszeilen im Vergleich auf einer Linie. Jede Seitenansicht hat eine
  eigene `QStatusBar` (`self._sbar`, ohne Größengriff) unten in `pane_box`; `MainWindow.statusBar()` ist überschrieben und
  liefert sie (auch in der Einzelansicht – die Statuszeile steht unter der Seite, Preflight/Messwerte reichen bis unten).
  Vorher stand A in der Fensterstatusleiste und B unter der rechten Seite (andere Höhe; auf Windows mit Skalierung auch
  größere Schrift, weil B ein eigenes, nie angezeigtes Fenster ist). `_match_status_font(sb)` gibt der Statuszeile von B
  Schrift und Höhe von A. Hinweis: eine QStatusBar aus einem QMainWindow herauszulösen (Reparent) funktioniert nicht
  sauber – `statusBar()` legt dann eine neue an.
- 2.1.2 (4.11.2026, vom Nutzer bestätigt): DefaultCMYK. Anlass `dia_beschilderung_druck.pdf` (kein Output Intent, Seiten-
  Ressourcen `/ColorSpace /DefaultCMYK` = ICCBased U.S. Web Coated (SWOP) v2, `/DefaultRGB` sRGB) – Messwerte zeigten
  „Papiersimulation U.S. Web Coated“ ohne erkennbare Herkunft. Mit GS 10.07 geprüft: ein Seiten-DefaultCMYK hat Vorrang vor
  `-sDefaultCMYKProfile` (DeviceCMYK wird damit gerendert); `-dOverrideICC` würde das umgehen, überschreibt aber alle
  ICCBased-Farbräume – nicht verwendet. `preflight.py`: `_page_resources` (geerbte Resources), `default_spaces(pdf)`
  (DefaultCMYK/RGB/Gray je Seite, auch in Form-XObjects, → (Seite, Art, Beschreibung, ICC, Ort)), `_pages_txt`,
  `_default_cs_checks` (nach `_doc_checks`): Farben-Eintrag „S. n: DefaultCMYK = <Profil>“ – WARN ohne Output Intent oder bei
  anderem Profil, sonst INFO; Text zu Herkunft (InDesign/Illustrator), Referenzprofil in ProofView und RIP-Verhalten;
  DefaultRGB/Gray nur INFO; `summary["default_cmyk"]`; „Kein Output Intent“ nennt das stattdessen geltende Profil
  (DefaultCMYK bzw. „DeviceCMYK interpretieren als“/ISO Coated v2). `app.py`: `_extract_doc_profiles` füllt
  `self.default_cmyk` {Seite: Profilpfad} (Quelle „DefaultCMYK der Datei“), `page_default_cmyk()`, `ref_note()`;
  `reference_cmyk()` = Einstellung → DefaultCMYK der aktuellen Seite → Output Intent → ISO Coated v2/FOGRA39 (nur in Bildern
  eingebettete CMYK-Profile zählen nicht mehr als Referenz, bleiben aber im Profil-Menü); `ersatz_ref()` mit `ref_note()`,
  im CMYK-Modus „DefaultCMYK der Datei, umgerechnet ins Ausgabeprofil“ bzw. „= Ausgabeprofil“; Messwerte „inkl.
  Papiersimulation <Profil> · <Herkunft>“. Fix Vergleich: die Statuszeilen je Seite (2.1.1) hatten als Mindestbreite die
  volle Textbreite (lange PMM-Namen ≈ 850 px je Seite) → maximiertes Fenster wurde breiter als der Bildschirm, Preflight-/
  Messwerte-Leiste rechts abgeschnitten. Jetzt `ElideLabel` (kürzt mit „…“, voller Text im Tooltip) für `status_lbl`,
  `pane_hdr` mit `QSizePolicy.Ignored`. LIESMICH: Absatz DefaultCMYK, Reihenfolge des Referenzprofils.
- 2.1.3 (7.11.2026, vom Nutzer bestätigt): Spotfarben-Auszüge. Anlass `A4_2024P_test_vital.pdf` (RDG_WHITE/RDG_GLOSS als
  DeviceN/Separation mit Lab-Alternativfarbe): der Lack-Auszug zeigte seit 2.0.17 den ganzen Softproof aufgehellt mit
  türkisem Hauch – kleine Lackflächen kaum erkennbar. `render.py`: `FINISH_RGB` (Muster des Nutzers `White_Gloss.pdf`:
  White türkis 122/222/214, Varnish/Gloss rosa 244/171/183), `SPOT_FULL = 64`, `gray_base(proof)` (Motiv abgeblasst in Grau
  150–255 wie `gamut_overlay`), `finish_layer`, `spot_alpha` (weich bis ≈ 25 %, dann voll deckend), `compose_on_gray(proof,
  layers)` (Schichten linear multipliziert, Deckkraft = Maximum); entfernt: `white_separation_image`,
  `varnish_separation_image`. `app.py`: `_spot_sep_image` = `compose_on_gray` mit `_spot_layer` (Weiß/Lack über
  `outline.finish_kind` → `finish_layer`, sonst `_spot_color_image` = bisheriger Weg Alternativfarbe/Bibliothek/
  Softproof-Vollton auf Weiß); neuer Ansichtsmodus „Auszug Spotfarben“ (`spots`, `_all_spots_image`, nur wenn die Seite
  Spotfarben hat). C/M/Y/K-Auszüge unverändert. Begriff „Sonderfarben“ → „Spotfarben“ in allen Texten von ProofView
  (app, dialogs inkl. Reiter „Spotfarben“, preflight, report, objinfo, outline, render, spots, icons, LIESMICH inkl.
  „SPOTFARBEN-BIBLIOTHEKEN“); `spot_rating.py`/`spotlib.py` unverändert (dort nur im Docstring).
- 2.1.4 (10.11.2026, vom Nutzer bestätigt): (1) Weiß/Lack in der Farbdarstellung unsichtbar. Anlass `FW_Büro.pdf`/
  `A4_2024P_test_vital.pdf`: RDG_GLOSS liegt überdruckend (OP true) über PANTONE Blue 072 C; die Farbdarstellung läuft
  ohne Überdrucksimulation → dort stand die Lab-Ersatzfarbe des Lacks (Graublau) – Farbraum-Warnung markierte Blue 072 C
  nicht, Softproof und Druckertinte falsch. `render._strip_devicen_attributes(..., hide_finish=True)`: Weiß/Lack
  (`outline.finish_kind`) → Separation `/None` (einfarbige DeviceN werden in `[/Separation /None alt fn]` umgebaut –
  GS 10 ignoriert DeviceN `[/None]` im Komposit nicht, Separation /None schon; getestet); DeviceN-Mischungen: Weiß-/
  Lack-Namen → `/None` (Näherung). `_display_source(pdf, composite=False)`: zweite Kopie für die Farbdarstellung
  (Druckermodus-ProPhoto-Rendering + Maskendurchgang, CMYK-Anzeige-Komposit, `render_wide`); tiffsep (Auszüge,
  Messwerte-Kanäle, Farbauftrag), Umrisse und Preflight mit der normalen Kopie. Ergebnis: Blue+Gloss ProPhoto 49/23/134
  statt 135/149/164, CMYK-Modus C100/M90/Y10, Farbraum max. ΔE00 10 (Preflight 9,3).
  (2) Ansichtswechsel mit Zwischenspeicher (ohne Vorrechnen): `_cached_proof` (Softproof je RenderResult, Papier,
  Monitor, Intent, `_disp_rev`; Lock), `_make_display` → `_disp_cache` je RenderResult (max. 8 QImages, `_disp_key` =
  Modus, Papier, Monitor, `_disp_rev`), `_make_display_img`; `_spot_layer` mit `_layer_cache` (Rechnung in
  `_spot_layer_calc`), Farbraum-ΔE als `res._gamut_de`; Statistik `res._gstats`/`_tstats`; `_refresh_display` zeigt
  Treffer sofort, sonst Thread mit `_disp_req` (nur letzte Anfrage); `_after_settings` erhöht `_disp_rev`. Neues
  Rendering = leerer Speicher. Statuszeile: `_base_status`, beim Verlassen von Farbraum/Farbauftrag wiederhergestellt.
  Gemessen (offscreen): erster Wechsel Farbraum 0,42 s / Spotfarben 0,6 s, erneut ≈ 5 ms; Durchklicken ≈ 30 ms.
  (3) Fix FileNotFoundError `proofview_prophoto.icc`: `_clean_old_tmp` (löscht tmp-Ordner > 6 h) lief bei jedem
  `MainWindow` – auch für Seite B im Vergleich und für weitere Instanzen – und löschte den Cache-Ordner des laufenden
  Fensters. Jetzt nur einmal je Prozess (`MainWindow._tmp_cleaned`), `GhostscriptRenderer.keep_alive()` (makedirs +
  utime, Timer `_alive_timer` alle 20 min, auch in `_display_source`/`_make_local_copy`), `prophoto_path`/`marker_path`
  mit `os.makedirs`, fehlende aufbereitete Kopien werden neu erzeugt; Dateinamen der Kopien mit fortlaufendem Zähler
  (`d{n}_p.pdf`/`d{n}_c.pdf`) – vorher konnten nach dem Neuanlegen zwei Kopien denselben Namen bekommen.
  Hinweis Build: Klick ins Konsolenfenster startet den QuickEdit-Markiermodus („Auswählen …“ im Titel) und hält ISCC an –
  Esc oder Rechtsklick setzt fort.

## PMM-Analyzer 2.8.1

- 2.8.1 (am 25.12.2026 vom Nutzer freigegeben „Freigabe für beide“; in einem anderen Chat gebaut, Quellen aus
  `PMM-Analyzer_2.8.1.zip`). 3D-Gamut: Hülle am Schwarzpol ohne Wellen – GBD-Fläche zylindrisch (Raster L* × Farbton,
  `GBD_NL = 100` Stufen cos-verteilt, je Segment größte Chroma, Lücken je Farbton in L* interpoliert, Chroma 0 an den Polen;
  vorher Sortierung nach Elevation um L* 50 → Wellen/Trichter am Schwarzpol). Datenraster grob 56 × 108 (`GBD_NLC/NHC`),
  leicht geglättet (Rand ≥ 98 % der Rohwerte), kubischer Spline auf 100 × 144; feines Raster zeigte Treppen (erste
  2.8.1-Fassung). Test 6-Kanal-PMM und ISOcoated: 0,1–0,3 % der Punkte um ≤ 3 Lab außerhalb; Hüllvolumen und „außerhalb
  Farbraum“ unverändert. Ins Projekt: alle Text-Dateien außer `pf_style.py` und `spot_rating.py` (beide identisch zum
  Stand in den anderen Ordnern) gelöscht und neu angelegt; Binärdateien (Icons, ISOcoated) weiter nur in der ZIP.

## PMM-Analyzer 2.8.0

- 2.8.0 (23.12.2026 ins Projekt, vom Nutzer freigegeben „Freigabe für 2.8.0“; Sammelliste Punkte 2 und 3, Punkt 1 – Test
  weiterer Laminate – bleibt offen). Geändert gegenüber 2.7.6: `pmm_analyzer.py`, `pmm_analyzer_gui.py`, `certify_view.py`,
  `laminat.py`, `icc_predict.py`, README.md, LIESMICH.txt; build.bat, installer.iss, requirements.txt, `pf_style.py`
  (STYLE_VERSION 3, identisch in allen fünf Ordnern), `spot_rating.py`, `pf_certify.py`, `pmm_output.py`, `monitor_color.py`
  und die Binärdateien (Icons, ISOcoated) unverändert.
  (3) Neue 3D-Gamut-Darstellung (Variante 1): kleineres Profil als farbiges, beleuchtetes Volumen in echten Lab-Farben,
  größeres als transparent graue Schale (alpha 0,26). Fläche nicht mehr aus der konvexen Hülle, sondern aus abgetasteten
  Geräteflächen über A2B1: `_device_surface_points(prof, tac)` (je Kanalpaar zwei Kanäle fein 28 × 28, übrige Kanäle 0/100 %,
  Punkte über TAC verworfen = `ICCProfile.tac_limit` aus `TotalInkLimit` der PMM, dazu Zufallspunkte auf der TAC-Ebene und
  A2B-Knoten unter TAC; Interpolation multilinear über `scipy.ndimage.map_coordinates`; bis `GBD_MAX_CH = 7` Kanäle;
  ohne `prof.raw` → None), `gamut_surface_gbd(prof)` (GBD: je Elevation × Hue-Bin (70 × 144) größter Radius um c0 = (L 50, 0, 0),
  leere Bins in der Elevation zum Polradius interpoliert – verhindert die Delle am Weißpol –, `maximum_filter(5, 5)`, 4 × Gauß
  (1,2 / 1,6) mit `max(…, R · 0,97)`, Polzeilen bei min/max L der Punkte; Cache-Schlüssel („gbd“, tac_limit), Ergebnis
  (72, 144, 3)), `_surface_for(prof, style)` (Rückfall auf `gamut_surface` = konvexe Hülle, wenn keine Geräteflächen
  verfügbar), `_shade_quads` (Beleuchtung über die Flächennormale, Intensität |n·l| · 0,55 + 0,45, Licht Azimut 300°, Höhe 45°).
  Konstanten `GAMUT_STYLE = "gbd"`, `GBD_NE/NH`, `GBD_FACE_N`, `GBD_MAX_CH`, `GBD_LIGHT_AZ/EL`. `draw_gamut_3d(..., style=)` und
  `chart_gamut_3d(..., style=)` (auch der HTML-Report). GUI: Auswahl „Darstellung der Hülle“ (`combo_style`: „Glatt,
  schattiert (Geräteflächen)“ = gbd / „Konvexe Hülle (wie bis 2.7)“ = hull; Einstellung `gamut_style` in `settings.json`,
  Standard gbd), Hilfetext erweitert. Hüllvolumen und die Prüfung „außerhalb Farbraum“ bleiben bei der konvexen Hülle.
  Test 6-Kanal-PMM (OJ-3551GRA: C/M/Y/K/Orange/Red, 6^6 Gitter, TAC 180 %) mit ISOcoated v2: glatte Fläche ohne Zacken,
  Hüllvolumen mit TAC ca. 4 % unter dem aus den Knoten (836.000 gegen 868.000 Lab³).
  (2) Eingabefelder: kommt über `pf_style.py` STYLE_VERSION 3 (seit PrimeView 1.8.22 im Ordner) automatisch mit; nur geprüft.
  Begriff „Spotfarben“ statt „Sonderfarben“ in allen Texten (GUI, Hilfe, Report, README, LIESMICH); `spot_rating.py` bleibt
  unverändert (identisch zu ProofView, nur der Docstring sagt noch „Sonderfarben“).
  Offen: wie PrintFactory Orange/Red beim TAC zählt (im Test einfache Summe aller sechs Kanäle); L*-Schnitte müssten aus der
  geglätteten 3D-Fläche kommen, nicht aus L*-Bändern der Rohpunkte. Getestet im Sandkasten (offscreen, PySide6): Analyse,
  Neuzeichnen gbd/Hülle, Umschalten und Speichern der Einstellung, CLI-Report; Windows-Build vom Nutzer am 23.12.2026.
  Build-Hinweis: der erste ZIP-Stand enthielt `pmm_analyzer.ico` und `pmm_analyzer_icon.png` nicht (PyInstaller-Fehler
  „Unable to find …pmm_analyzer.ico“) – die Icons stammen aus der letzten ZIP (2.7.6), müssen neben `build.bat` liegen.

