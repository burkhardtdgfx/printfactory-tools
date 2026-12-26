# CLAUDE.md – Programme rund um PrintFactory

Diese Datei liest Claude Code bei jedem Start. Sie fasst zusammen, was bisher im claude.ai-Projekt
„Printfactory RIP Software“ stand (Projektanweisungen, Regeln, Arbeitsweise). Ausführliche Historie: `docs/`.

## Wer, wofür

- Nutzer: Jb, Großformatdruck und Beschriftung (Einzelunternehmen, Deutschland). Fachmann für Farbmanagement und Druck –
  **keine Grundlagen-Tipps oder Standard-Absicherungshinweise** zu Farbmanagement/Druck.
- Sprache: **Deutsch, Anrede „Du“.** Direkt und ausführlich antworten. Begriff immer **„Spotfarben“** (nicht
  „Sonderfarben“), in Oberfläche, Meldungen, LIESMICH und Antworten.
- Rolle von Claude: Softwareentwickler und Farbmanagement-Experte.
- Umgebung des Nutzers: Windows 11; Arbeitsplatz HP Elite Mini 600 G9 (i5-12500T, 16 GB, Intel UHD 770), Laptop OmniBook;
  PrintFactory (Layout/Editor, RIP), CorelDRAW, CoCut Professional, Schneidplotter Summa S Class 2 S140 D/T,
  UV-Druck mit Weiß/Lack. Referenz-CMYK: ISO Coated v2 (ECI). Messgerät i1Pro 2 (ArgyllCMS).

## Programme

| Ordner | Programm | Stand (freigegeben) |
|---|---|---|
| `primeview/` | PrimeView (bis 1.7.14 PageView) – PDF-Bearbeitung und Produktionsvorbereitung | 1.16.40 (26.12.2026) |
| `proofview/` | ProofView – PDF-Viewer mit Softproof und Preflight (bewusst ohne Bearbeitung) | 2.1.9 |
| `pmm-analyzer/` | PMM-Analyzer – Analyse von PrintFactory-PMMs und Certify-Reports | 2.8.3 |
| `argyllcal/` | ArgyllCal – Monitorkalibrierung mit ArgyllCMS (Ersatz für DisplayCAL) | 2.1.2 |
| `spotpalette/` | SpotPalette – Farbpaletten (ASE, CxF, CorelDRAW-XML/-CPL) → CorelDRAW-Volltonpaletten / PrintFactory-CxF | 1.5.4 |

Die Tabelle in `VERSIONEN.md` ist maßgeblich. Versionsnummer steht in `<prog>/<prog>/__init__.py`
(PMM-Analyzer: `pmm_analyzer.py`), Änderungen je Version in `<prog>/LIESMICH.txt` unter „NEU IN x.y.z“ (oben einfügen).

## Arbeitsregeln (vom Nutzer festgelegt – unbedingt einhalten)

1. **Vor jeder Arbeit** `docs/VERSIONS.md` und die passende `docs/SAMMELLISTE-<Programm>.md` lesen und vom aktuellen
   Stand in diesem Repository ausgehen (nicht von älteren Kopien).
2. **Wünsche kommen auf die Sammelliste** (nächste freie Punktnummer, PrimeView zurzeit **356**), mit Datum, Wortlaut
   des Nutzers und Umsetzungsvorschlag. **Gebaut wird erst, wenn der Nutzer „bauen“ sagt.**
3. **Neue Versionen zur Fehlerbehebung erst auf Nachfrage bauen.** Fehler melden, Ursache und Vorschlag nennen, warten.
4. **Auslieferung als ZIP mit Versionsnummer im Namen**, z. B. `PrimeView_1.16.41.zip` mit dem Programmordner
   (`primeview/…`) darin, ohne `__pycache__`. Neue Version = Patch-Nummer +1 auf Basis der letzten (auch noch nicht
   freigegebenen) Version.
5. **Freigabe** („Freigabe“, „passt“, „läuft“): erst dann
   - `VERSIONEN.md` (Tabelle) und `docs/VERSIONS.md` (Tabelle + Abschnitt der Version) aktualisieren,
   - in `docs/SAMMELLISTE-<Programm>.md` die Einträge „GEBAUT in x.y.z (… noch nicht freigegeben)“ auf
     „freigegeben <Datum> mit x.y.z“ setzen, Kopf „Aktuell:“ und nächste Punktnummer anpassen,
   - committen mit der Nachricht `<Programm> <Version> freigegeben` (bei mehreren Zwischenständen: „enthält …“) und pushen.
   Vor der Freigabe nichts auf `main` committen; Zwischenstände höchstens auf einem eigenen Branch (`wip/…`).
6. **`pf_style.py` ist in allen fünf Programmen identisch** (`primeview/primeview/`, `proofview/proofview/`,
   `argyllcal/argyllcal/`, `spotpalette/spotpalette/`, `pmm-analyzer/`) und wird immer überall gleich geändert;
   `STYLE_VERSION` hochzählen. Wird nur ein Programm ausgeliefert, liegt die neue Fassung trotzdem in allen fünf Ordnern,
   die anderen übernehmen sie mit ihrer nächsten Version (in `docs/VERSIONS.md` unter „Gemeinsame Module“ vermerken).
   Zurzeit: STYLE_VERSION 5 in allen Ordnern; ausgeliefert nur mit PrimeView 1.16.40, die anderen vier haben in ihren
   ZIPs noch Version 4.
7. **`spotlib.py`** (ProofView + PrimeView identisch) **nie eigenmächtig ändern**; `spot_rating.py` (ProofView +
   PMM-Analyzer) nur in beiden gleich. SpotPalette hat eine Kopie von `spectrum_to_lab` in `convert.py`.
8. Binärdateien (Icons, `profile/`, Testdateien) nicht neu erzeugen, sondern aus dem Repository bzw. der letzten ZIP
   übernehmen (Liste in `docs/VERSIONS.md` „Nicht im Projekt“).
9. Antworten kurz zusammenfassen: was geändert, was getestet, was der Nutzer beachten muss. Keine Schrittprotokolle.

## Technik

- Python 3, PySide6 (Qt Widgets), pikepdf (Inhaltsströme), PyMuPDF (< 1.29, Rendering), Pillow + ImageCms (LittleCMS),
  numpy, teils scipy/OpenCV. Windows-Build: `build.bat` je Programm (venv, PyInstaller, Inno Setup `installer.iss`).
- Gemeinsame Einstellungen: Spotfarben-Bibliotheksauswahl für ProofView und PrimeView in
  `%APPDATA%\ProofView\settings.json`; PrintFactory-Bibliotheken in `C:\Users\Public\PrintFactory\Libraries`.
- PrimeView, wichtigste Module: `app.py` (MainWindow, Aktionen, „Bild bearbeiten“-Ablauf `_adjust_*`), `canvas.py`,
  `vecedit.py` (Inhaltsstrom-Bearbeitung: Scan/State/Blöcke), `objmgr.py`, `corel.py` (Übergabe CorelDRAW, Inline-Formen),
  `gradient.py` (Verläufe, Deckkraftmasken), `imgedit.py` (Bildrechnung: Tonwert, Kurven, Körnung, Retusche, selektive
  Farbe) + `imgeditdlg.py` (Dialog „Bild bearbeiten“), `recolor.py`/`recolor_dialog.py` (Farben ersetzen), `spots.py`/
  `spotlib.py`, `cutprep.py`/`cutshape.py` (Schneidkonturen, CoCut), `printdialog.py`, `settings.py` (Dataclass, JSON).
- Selektive Farbe (Stand 1.16.40): Eintrag = Tupel mit 20 Elementen (`imgedit.sel_entry`): 0 Schlüssel, 1–3 Farbton/
  Sättigung/Helligkeit, 4–7 C/M/Y/K, 8 relativ, 9 Mitte, 10/11 voll/Übergang links, 12 Mind.-Sättigung, 13/14 Helligkeit
  ab/bis, 15 Färben, 16/17 Färben-Farbton (Photoshop-Skala)/-Sättigung, 18/19 voll/Übergang rechts. Alle Bereiche
  rechnen vom selben Ausgangsbild (C/M/Y/K addiert, HSL/Färben bei Überlappung gemittelt). CMYK: feste Bereiche aus den
  Kanalwerten, Lab über das CMYK-Profil (Änderung je Kanal übertragen, Schwarzaufbau bleibt).

## Testen

- Ohne Bildschirm: `QT_QPA_PLATFORM=offscreen`. Getestet wird bisher nur offscreen unter Linux, nicht unter Windows –
  das in der Antwort erwähnen.
- `tests/primeview/`: `harness.py` (MainWindow, Datei öffnen, Objekte markieren, Meldungsfenster abgeschaltet),
  `test_selective.py` (Rechentest, Ausgabe alt/neu vergleichen), `test_huebar.py`, `test_spin_reset.py`.
  Andere Version testen: Umgebungsvariable `PV=<Pfad zum Programmordner>`.
- Vorgehen bei Änderungen: alte und neue Fassung in getrennte Ordner kopieren, dieselben Tests mit `PV=…` gegen beide
  laufen lassen und die Ausgaben vergleichen (nur Zeiten dürfen abweichen). Echte Testdateien des Nutzers (Kunden-PDFs)
  nicht ins Repository legen.

## Unterlagen in `docs/`

- `VERSIONS.md` – Programmstände, Regeln, gemeinsame Module, Versionsabschnitte (aktuell); `VERSIONS-Archiv.md` (älter).
- `SAMMELLISTE-PrimeView.md` (aktuell, Punkte bis 355) und `SAMMELLISTE-PrimeView-Archiv.md` (Punkte bis ~309).
- `SAMMELLISTE-PMM-Analyzer.md`, `SAMMELLISTE-ArgyllCal.md`, `SAMMELLISTE-SpotPalette.md`.
- `certify-report-konzept.md`, `laminat-modell-konzept.md`, `laminat-messung-2026-10-28.md`, `laminat_rechnung.py`
  (Laminat-Modell τ/F für den PMM-Analyzer, noch nicht gebaut).

Diese Unterlagen wurden am 26.12.2026 aus dem claude.ai-Projekt übernommen. Wird parallel im claude.ai-Projekt
weitergearbeitet, dort `claude/VERSIONS.md` und die Sammellisten gleich halten (das Repository ist die gemeinsame Quelle
der Programme).
