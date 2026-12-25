# VERSIONS – Archiv (ältere Versionsabschnitte)

Aus `claude/VERSIONS.md` des claude.ai-Projekts „Printfactory RIP Software“ am 25.12.2026 ausgelagert,
unverändert. Aktuelle Stände und Regeln: dort bzw. `VERSIONEN.md` in diesem Repository.

## SpotPalette 1.3.0 – 1.4.0

- 1.3.0 (6.11.2026, CxF von PrintFactory gelesen – vom Nutzer bestätigt): CxF-Export. Zeile „Format“ mit
  „CorelDRAW-XML“ / „PrintFactory-CxF“ (beide möglich, eins muss an bleiben; Einstellung `out_format` xml|cxf|both);
  „Farbart“ und „Zusatz“ nur für XML. `convert.write_cxf/build_cxf` im Aufbau der PrintFactory-Bibliotheken (Vorlage
  `HKS K.cxf`: CxF3-Namespace, FileInformation Description/Creator „SpotPalette“/CreationDate/GUID, je Farbe
  `ColorCIELab ColorSpecification="1"`, ColorSpecification D50/2_Degree/E308_Table5, CRLF); Dateiname und Description
  ohne „_spot“/„_process“ (`library_title`, `target_path(..., ext=".cxf")`), Bibliotheksname = Dateiname.
  `cxf_labs`: Lab direkt, CMYK über Profil, RGB/Grau über sRGB (`icc.srgb_to_lab`, Bradford). Neues Modul `icc.py`:
  `CmykToLab` wertet A2B1 (sonst A2B0) direkt aus (mft2/mft1, Lab- oder XYZ-PCS) – Kurven linear, CLUT tetraedrisch,
  bei 4 Eingängen linear im ersten Kanal wie LittleCMS –, Gleitkomma ohne numpy/scipy; v4-„mAB “ → Pillow 8 Bit
  (±0,5, steht in `method`). Prüfung mit FOGRA39L: 400 Zufallsfarben gegen LittleCMS (NOOPTIMIZE) innerhalb der 8-Bit-
  Rundung (ΔL ≤ 0,2, Δa/Δb ≤ 0,5); Avery849 0/97,4/58,8/0 → 51,2/71,57/28,82 (PrintFactory Editor 51,1/71,4/28,7).
  `find_cmyk_profiles`: Windows-Farbordner, macOS/Linux-Ordner und `profile/` neben dem Programm, ISO Coated v2/FOGRA39
  bevorzugt. UI: Zeile „CMYK-Profil“ (Combo + „…“, Einstellung `cmyk_profile`), Hinweis unter der Farbliste
  (Anzahl umgerechneter Farben, Profil, Verfahren), Tooltip der Werte mit dem CxF-Lab; CMYK ohne Profil → Abbruch mit
  Hinweis. Ordner `profile/` (Platzhaltertext) im Build (build.bat kopiert, installer.iss `onlyifdoesntexist
  uninsneveruninstall`). Kein Profil wird mitgeliefert.
- 1.4.0 (6.11.2026, vom Nutzer freigegeben): (1) Getrennte Ausgabeordner: Zeilen „XML-Ordner“ / „CxF-Ordner“
  (`ed_out[".xml"/".cxf"]`, leer = neben der Quelldatei, Einstellungen `out_dir_xml`/`out_dir_cxf`; Übernahme aus
  `out_mode == "folder"`/`out_dir` in `Settings.load`), nur für angekreuzte Formate aktiv; Datei-Menü „XML-/CxF-Ordner
  öffnen“, `last_out` je Endung; Statuszeile zeigt alle Zieldateien. (2) Farbnamen anpassen: `convert.rename/
  apply_names/rule_errors/duplicate_names/empty_rules/rules_active`; Regeln `{"replace": [[suchen, ersetzen, regex]],
  "prefix", "suffix", "clean", "overrides": {Originalname: Name}}`, Reihenfolge Einzelname > Punkt entfernen >
  Ersetzen > Präfix/Suffix > Leerzeichen; `Swatch.name_src` = Originalname. Gespeichert je Quelldateiname (klein) in
  `settings.rename_rules`. Neues Modul `rename_dialog.py` (`RenameDialog`: Regeltabelle Suchen/Ersetzen/RegEx,
  Präfix/Suffix, „Leerzeichen bereinigen“, Vorschau alt → neu mit Fett/Rot für doppelte Namen, Übernehmen gesperrt bei
  fehlerhaftem RegEx, „für alle Paletten“ übernimmt die Regeln ohne Einzelnamen, „Alles zurücksetzen“). Farbliste:
  Schaltfläche „Namen anpassen …“, Spalte „Original“ (nur bei Änderungen sichtbar), Doppelklick auf den Namen =
  Einzelname (blau; gleich der Regel oder leer → zurück zur Regel), Rechtsklick „Einzelnamen zurücksetzen“; Palettenliste
  „✎“ bei aktiven Regeln; Suche auch im Originalnamen. `_swatches()` liefert für Vorschau, XML und CxF dieselben Namen.
  Getestet (offscreen): Mactac „MACal“ entfernen + Präfix „Mactac “ → `Mactac 9801-40 Orange Gloss`, XML- und
  CxF-Namen identisch, getrennte Ordner, Migration.

## SpotPalette 1.0.0 – 1.2.0

- Zweck: Farbpaletten in CorelDRAW-Paletten mit **Volltonfarben** umwandeln. CorelDRAW schreibt Volltonfarben beim
  PDF-Export als Separation mit Namen (Alternativfarbe laut „Volltonfarbdefinition“ in den Farbmanagement-
  Standardeinstellungen), benannte Prozessfarben verlieren den Namen. Damit greift das Mapping in der
  PrintFactory-Sonderfarbenbibliothek. Entstanden am 4.11.2026 aus `ase2corel.py` (Kommandozeile, nicht im Projekt).
- Aufbau (PySide6, Stil wie die anderen Programme, `pf_style.py` unverändert): `convert.py` (Lesen/Schreiben, keine
  Qt-Abhängigkeit), `app.py` (Hauptfenster: links Gruppe „Ausgabe“ und Palettenliste, rechts Farbliste mit Farbfeld,
  Name, Modell, Werten, Suchfeld und Hinweiszeile; Werkzeugleiste Datei ▾ / Hinzufügen (Strg+O) / Ordner / Entfernen
  (Entf) / ▶ Umwandeln (F5) / Zielordner öffnen / ? (F1); Ziehen & Ablegen; Befehlszeile = Dateien laden),
  `settings.py` (`%APPDATA%\SpotPalette\settings.json`). Einstellungen: Farbart Vollton/Prozess (`spot`), Speichern
  neben der Quelldatei oder in Ordner (`out_mode`, `out_dir`), Zusatz je Farbart (`suffix_spot` „_spot“,
  `suffix_process` „_process“, wird auch an den Palettennamen angehängt), Überschreiben, `strip_dots`,
  `natural_sort`, Design, Fenster/Splitter.
- CorelDRAW-XML (Corel SDK „Creating color palettes“): Volltonfarbe = `<cs name fixedID version="1500">` in
  `<colorspaces>` mit einer `<color cs="LAB|CMYK|RGB" tints>`, Palettenfarbe `<color cs="Name" name="Name" tints="1"/>`.
  Tints 0..1; Lab als L/100, (a+128)/255, (b+128)/255 (geprüft mit Mactac 9801-40: Lab 67/66/60 → 0.67/0.7608/0.7373).
  Grau wird als RGB geschrieben. Doppelte Namen → „(2)“, „(3)“ (`unique_names`). Neue GUID je Palette.
  `write_corel_xml` prüft die XML vor dem Schreiben und schreibt über eine .tmp-Datei. Die Quelldatei wird nie
  überschrieben (`target_path` hängt sonst „_neu“ an); gleiche Zieldatei aus zwei Quellen → Abbruch mit Hinweis.
- Eingabe: `.ase` (Lab, CMYK, RGB, Gray; Lab L 0..1 → ×100; Gruppenname = Palettenname), CorelDRAW-`.xml`
  (Prozess- und Volltonfarben, CMY wird CMYK), CorelDRAW-`.cpl` (binär, Kennung 0xDCDD ab CorelDRAW 12; Aufbau aus
  `Metamark_M7_RGB.cpl` abgeleitet: u16 Version, u32 Anzahl Kopfeinträge, je Eintrag (Id, Offset) – 0 Name,
  1 Palettentyp, 2 Farbanzahl; je Farbe u16 Modell, u16 Modell 2, 4 Byte unbekannt, 4 Byte Farbwert, u8 Namenslänge,
  Name UTF-16LE. Modell 5 = RGB (Bytes B, G, R, 0) geprüft; 2 = CMYK %, 3/17 = CMYK 0–255, 4 = CMY ungetestet;
  andere Modelle/Varianten werden gemeldet), `.cxf` (CxF3 seit 1.2.0: ColorCIELab, sonst ReflectanceSpectrum →
  Lab D50/2° nach ASTM E308 – `spectrum_to_lab` und Gewichte aus `proofview/spotlib.py` kopiert –, sonst ColorCMYK
  (%), ColorSRGB/ColorRGB/ColorAdobeRGB; Hinweis bei Lichtart ≠ D50, übersprungene Farben mit Namen; Palettenname aus
  FileInformation/Description). Fremde XML-Dateien im Ordner werden still übergangen.
- Optionen „Punkt am Ende von Farbnamen entfernen“ (Metamark-CPL: 93 von 94 Namen mit Punkt) und „nach Nummer
  sortieren“ (`natural_sorted`, z. B. PrintFactory-HKS-Bibliothek alphabetisch 1, 10, 11 … 2); Hinweiszeile, wenn eine
  Palette betroffen ist (`trailing_dots`, `is_lexically_numbered`).
- Farbfelder nur Näherung (Lab D50 → sRGB über Bradford, CMYK ohne Profil).
- 1.0.1: build.bat schreibt das Setup zuerst nach `%LOCALAPPDATA%\Temp\SpotPalette_Setup` (ISCC `/O`) und kopiert es
  nach `dist` – auf dem Desktop (OneDrive/Defender) scheiterte ISCC dreimal mit Fehler 110 „EndUpdateResource“; bis zu
  5 Versuche mit 10 s Pause, danach Hinweis auf die fertige .exe und den Ordner für eine Defender-Ausnahme.
  Kandidat für die anderen Programme, falls dort auch auf dem Desktop gebaut wird.
- 1.1.0: `.cpl`-Import, Option Punkt entfernen. 1.2.0 (5.11.2026, vom Nutzer übernommen): `.cxf`-Import, Option
  „nach Nummer sortieren“. Getestet ohne Windows (offscreen): RAL.xml, ORACAL_751_C.xml, Mactac-ASE, Metamark-CPL,
  HKS_K.cxf (= von Hand erzeugte HKS_K_spot.xml), Spektren-Testdatei (50 % konstant → Lab 76,07/0/0). Build unter
  Windows mit 1.0.0 erfolgreich (Programm), Setup erst ab 1.0.1. Echte PrintFactory-Folienbibliothek (nur Spektren)
  noch nicht gegengeprüft.
- installer.iss: eigene AppId, Aufgabe `aseopenwith` (ProgId `SpotPalette.ase`, „Öffnen mit“ für .ase).
- Am 4./5.11.2026 erzeugte Paletten (nur als Dateien ausgeliefert): ORACAL 751 C/551/631 mit Namen „751C-026“,
  „551-201“, „631-000“ (Nutzer: Lab-Werte); Ri-Mark Platinum aus der Hersteller-PDF (70 Farben Lab, „Platinum 804 Pastel
  Yellow“; 841 Petrol ≈ 832 Marine Blue in den Herstellerdaten); Metamark M7 mit „M7-130 Lemon“ aus der Referenz-PDF
  (90 von 94; Dusted/Silver/Crystal Etch, Opal Haze ohne Nummer); HKS K aus PrintFactory-CxF.
- CorelDRAW zeigt bei RAL_spot (CMYK-definierte Volltonfarben) im Paletten-Tooltip „Dichte 100“, bei den Lab-/RGB-
  Paletten nicht – nur Anzeige, im PDF steht der reine Name; vom Nutzer als unwichtig eingestuft.

## PrimeView 1.16.14 – 1.16.17

- 1.16.17 (20.12.2026, vom Nutzer freigegeben „Freigabe für 1.16.17“; enthält 1.16.14–1.16.16, Sammelliste Punkte
  310–318, 317 durch 318 ersetzt; Einzelheiten je Punkt in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber
  1.16.13: LIESMICH, build.bat (hidden-import `primeview.slim`, `primeview.holes`), `__init__`, `app.py`, `canvas.py`,
  `dialogs.py`, `document.py`, `finishdlg.py`, `fitpage.py`, `groups.py`, `nodeedit.py`, `settings.py`, `thumbs.py`,
  `vecedit.py`; neu `slim.py`, `holes.py`; installer.iss, requirements.txt, `pf_style.py`, `spotlib.py` und die übrigen
  Module unverändert.
  1.16.14: (310) Rechtsklickmenü neu gegliedert (`_obj_menu`, ein Eintrag „Weiß / Lack …“ mit Bearbeiten/Entfernen,
  Schneidekontur-Block `_cut_menu`/`_cut_submenu`, Knoten bearbeiten für Schneide- und normale Kontur über
  `_edit_cut_nodes`); (311) aufgeblähte Dateien: `vecedit.compact_replay` in `block()` (nur wirksame Zustandsbefehle),
  `slim.py` (`squash`, `bloated`, `slim_copy` beim Öffnen/Einfügen in `%TEMP%\PrimeView\Bereinigt`, `tidy` beim Schreiben;
  `/PVt`-Marken bleiben).
  1.16.15: (312) Bohrmarken als Seiteneinstellung (`holes.py`, `Document.page_holes` in `_state`/`_snap` (13 Teile),
  `/PVHoles` JSON auf der Seite, Marken nur bei „An PrintFactory Layout übergeben“ angehängt (`write(..., holes_out=True)`),
  Overlay `canvas._add_holes`); `_state_page` überspringt Seiten ohne Zuweisungen (Schreiben großer Pläne 65 s → 2,6 s);
  (313) Miniaturen bis 640 px, lazy im Sichtbereich, Cache `THUMB_BYTES` 300 MB, `ThumbList.eff()`.
  1.16.16: (315) „An Knoten trennen“ mit genau zwei Knoten auf einem geschlossenen Teilpfad schließt beide Stücke;
  (316) Fang an Kanten/Kantenmitten der eigenen Kontur (`nodeedit._own_edge_snap`, eigene Schneidekontur über
  `cv.cut_owner` ausgenommen). (314, Aufhellung der Löcher aufgelöster Kombinationen) in 1.16.17 wieder entfernt.
  1.16.17: (318) Kombination aufheben wie CorelDRAW – Strg+K trennt echt in der Datei: `vecedit.stack_subpaths`
  (umgebende Formen unten, enthaltene darüber), `vecedit.break_apart` (Pläne verkettet, „split“ = {altes Objekt: [neue]}),
  `app._break_apart`; `fitpage.remap_many` überträgt Zuweisungen (`_adopt`), Gruppen (`groups.remap` mit Listen) und
  Sperren (`_remap_adjust`) auf alle Teile; Strg+L kombiniert mit Farbe/Füllregel des zuletzt angeklickten (Löcher kommen
  zurück); Nur-Auswahl-Kombinationen älterer Stände bleiben lesbar.
  Offscreen getestet (Regression gegen den Vorstand je Version, Wappen getrennt/kombiniert pixelgleich), nicht unter
  Windows.

## PrimeView 1.15.17 – 1.16.13

- 1.16.13 (17.12.2026, vom Nutzer freigegeben „Freigabe für 1.16.13“; enthält 1.15.17 und 1.16.0–1.16.12, Sammelliste
  Punkte bis 309, 293 gestrichen; Einzelheiten je Punkt in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber
  1.15.16: LIESMICH, build.bat, `__init__`, `app.py`, `bleed.py`, `canvas.py`, `corel.py`, `cutprep.py`, `cutshape.py`,
  `dialogs.py`, `document.py`, `fitpage.py`, `icons.py`, `imgedit.py`, `kiosk.py`, `layers.py`, `nodeedit.py`,
  `objmgr.py`, `objsel.py`, `outline.py`, `recolor.py`, `recolor_dialog.py`, `render.py`, `settings.py`, `snap.py`,
  `vecedit.py`; neu `finishdlg.py`, `finishgen.py`, `gradient.py`, `imgmerge.py`; installer.iss, requirements.txt,
  `pf_style.py`, `spotlib.py` und die übrigen Module unverändert. (1.15.17 vom Nutzer als ZIP geliefert, änderte nur
  `bleed.py`; diente als Vergleichsstand.)
  1.16.10 (Punkte 292–304): ProofView-Übergabe nur mit sichtbaren Ebenen, Knoteneditor mit offenen Enden und
  automatischem Verbinden, Verläufe (`gradient.py`), Lochmarken, StepSpin, schnelleres Trennen.
  1.16.11: Fix doppelte Knoten beim Trennen an Knoten (294), Zentrierkreuz halbe Größe (302), schnelles Löschen über
  `vec_edit` (304).
  1.16.12: offene Teilpfade werden Konturobjekte ohne Füllung, `_dest_near`; (305) Lupe im Knotenmodus deaktiviert das
  Auswahlwerkzeug und stellt es per Klick wieder her; (306) Kombination aufheben löst bei an Knoten getrennten Objekten
  auch die Gruppierung auf.
  1.16.13: (307) Linienstärke beim Skalieren nur mit Haken „Linien mitskalieren“ (`_stroke_xform_body`, auch bei
  „Kontur in Fläche umwandeln“ richtig); (308) Weiß/Lack anlegen mit Option „vorhandene Farbe ersetzen“ – nur Flächen
  von Shapes, Kontur bleibt (`finishgen.build_geom`, `remove_fills`, `_finish_replace`); (309) „Farbe zuordnen“ ändert bei
  Objekten mit Fläche und Kontur nur die Fläche, legt in geschlossene Konturen ohne Fläche eine Fläche bis zur halben
  Linienstärke, offene Konturen bleiben unverändert (Ziel `fill_only`); Umrissfarbe weiter über „Umriss …“.
  Offscreen getestet (t294b/d, t295–t298, t302, t305, t307, t308 inkl. Wiederöffnen, t309/t309b, tdel, treg; pyflakes
  ohne Befund), nicht unter Windows.

## PrimeView 1.15.0 – 1.15.16

- 1.15.16 (10.12.2026, vom Nutzer freigegeben „Freigabe für 1.15.16“; enthält 1.15.0–1.15.15, Sammelliste Punkte
  189–254, 199 und 247 gestrichen; Einzelheiten je Punkt in `claude/SAMMELLISTE-PrimeView.md`). Geändert gegenüber
  1.14.0: LIESMICH, build.bat (hidden-import `primeview.cocutpost`, `primeview.objmgr`, `primeview.props`; CRLF),
  `__init__`, `app.py`, `bleed.py`, `boxes.py`, `canvas.py`, `corel.py`, `cutprep.py`, `cutshape.py`, `dialogs.py`,
  `document.py`, `fitpage.py`, `imgedit.py`, `imgeditdlg.py`, `nodeedit.py`, `objsel.py`, `outline.py`, `recolor.py`,
  `recolor_dialog.py`, `settings.py`, `snap.py`, `text.py`, `upscale.py`, `vecedit.py`, `vectorize.py`,
  `vectorizedlg.py`; neu `cocutpost.py` (CoCut-Nachbearbeitung), `objmgr.py` (Objektmanager), `props.py`
  (Eigenschaften); installer.iss, requirements.txt, `pf_style.py`, `spotlib.py` unverändert.
  1.15.0 (189–194, 200, 201): Knotenmodus per Strg+Doppelklick/F10, schnellere Knotenbearbeitung, Bibliotheksname in der
  Statusleiste nur bei Zahlencodes, Kopie beim Ziehen (Rechtsklick bzw. Alt beim Loslassen), Strg+R „Befehl
  wiederholen“, Seite drehen auf Strg+Alt+L/R; Fix Weiß aussparen bei ICC-RGB, Fix Ressourcen-Vervielfachung beim
  Kopieren (unbenutzte Einträge je Seitenfassung entfernt).
  1.15.1 (195–198): Zeichenleiste mit RGB/Grau/Paletten, neu gezeichnete Form bleibt markiert, `upscale.normalize`
  (indizierte/maskierte Bilder vereinfachen), „Eigenschaften …“ (Alt+Enter, `props.py`).
  1.15.2 (202–205): Anzeige „Alles“ (auch außerhalb der Seite), Kopieren in Reihe, Objektmanager Stufe 1 (F8,
  `objmgr.py`), Kopien außerhalb der Seite werden mit weitergegeben.
  1.15.3 (206–209): Objektmanager ein-/ausklappen, Text › Wort › Buchstaben, Kennzeichen-Spalte, Zuweisungen am Objekt.
  1.15.4 (210 Stufe 1, 211–214): Behälter wie PowerClip, Esc beendet das Messwerkzeug, Freistellen mit Rechteck
  zuschneiden, Körnung-Übersicht links, Formen-Menü bleibt beim Häkchen offen.
  1.15.5/1.15.6 (215, 216, 218–221): unsichtbarer Behälter, Objekte in Behälter platzieren, ausgeblendete Farben in den
  Umrissen gestrichelt, Menüschalter bleiben offen, weggeschnittene Objekte kennzeichnen/entfernen, Überfüllung an
  Schneidekonturen verbessert.
  1.15.7/1.15.8 (222–228): Fenster-Mindestbreite, Geometrie-Cache (`objsel._GEO_CACHE`), flüssigeres Bearbeiten
  (Platzhalterbild beim Loslassen), neuer Fang (`snap.SnapBase`), Ersatzfarbe im Objektmanager, Form-Konturen ziehen
  mit dem Objekt mit, Umschalt beim Knotenziehen.
  1.15.9 (226, 229–233): Vektorisieren nur im sichtbaren Ausschnitt und mit Standardwerten, Bild auf Behälter
  zuschneiden, Knoten löschen mit Bézier-Anpassung, ✂ nur an der Form-Kontur.
  1.15.10/1.15.11 (226, 234–237): Ersatzname/-farbe in der Statusleiste, Schrift im Textmodus, gerasterte Überfüllung
  (Verfahren „automatisch“), Fugen schließen (auch ein Objekt), CoCut-Übergabe mit Seitenumriss/Farbauswahl/
  Kombination je Seite und Farbe (`cocutpost.py`).
  1.15.12 (238–240): Fix QComboBox-Import in `_cut_dialog`, `corel._weld_groups` neu (Union-Find, Trimmen,
  Bilder-Abdichtung), Formen › „In Farbflächen umwandeln“.
  1.15.13 (241–243): Fix Überfüllung `alpha_at` bei freigestellten Bildern, Fang beim Skalieren, Doppelklick übernimmt
  Knotenänderung sofort.
  1.15.14 (244–246, 248, 249): ICC-Zwillinge in „Farben ersetzen“ zusammengefasst (`Scan.icc_hash`), Fang am Cursor
  beim Verschieben (`Snapper.snap_at`), Objektmanager kompakter, freie Schneidekonturen transformierbar, Messfang an
  Schneidekonturen.
  1.15.15/1.15.16 (250–254): Messen als eigenes Werkzeug, Skalierfang wie das Messwerkzeug (in 1.15.16 überarbeitet),
  Kopieren/Einfügen/Duplizieren von Schneidekonturen (in 1.15.16 behoben), Objekte ausblenden „⊝“ über ExtGState
  `/PVHide`, gemischte Auswahl mit Ausrichten am zuletzt gewählten Objekt.
  Offscreen getestet (e2e-Skripte je Version, zuletzt e2e251/e2e252b/e2e225/e2e248/e2e254 ohne Fehler, e2e10 ohne
  Abweichung). Offen: 210 Stufe 2, 237(d) „Jede Seite als eigene Datei“.

## PrimeView 1.8.0 – 1.14.0 (bis 1.7.14 PageView)

- Hinweis: Die Abschnitte „PageView …“ unten beschreiben dasselbe Programm vor der Umbenennung; Pfade dort heißen
  heute `primeview/primeview/…` statt `pageview/pageview/…`. Die alten Projektdateien unter `pageview/` wurden am
  16.11.2026 entfernt; maßgeblich ist `primeview/`.
- 1.8.0 (16.11.2026, mit 1.8.1 freigegeben): Sammelliste Punkte 31 und 32.
  (32) Umbenennung PageView → PrimeView (Nutzer: aus dem Viewer ist ein Werkzeug zur Produktionsvorbereitung geworden;
  zwei Programme wollte er nicht). Paket `primeview/`, `PrimeView.exe`, `primeview.ico`, `primeview/icon.png`, Setup
  `PrimeView_Setup_x.exe`; alle Texte per Ersetzung PageView → PrimeView (`pf_style.py`/`spotlib.py` unverändert).
  `settings.config_path`: erster Start kopiert `%APPDATA%\PageView` (Einstellungen + Farbzuordnungen) nach
  `%APPDATA%\PrimeView` (`OLD_NAME`, `shutil.copytree`, alter Ordner bleibt). `recolor_dialog.FILE_FORMATS` liest
  „PageView-Farbzuordnungen“ weiter, geschrieben wird „PrimeView-Farbzuordnungen“; Endung `.pvcolors` bleibt.
  `dialogs.default_cocut_dir`: vorhandenes `Dokumente\PageView-CoCut` (CoCut-Hotfolder) wird weiter benutzt, sonst
  `PrimeView-CoCut`. Temp-Ordner `%TEMP%\PrimeView`; `app._clean_old_temp` löscht `%TEMP%\PageView` 3 s nach dem Start.
  Drag-MIME `application/x-primeview-pages`. installer.iss: AppId unverändert (ersetzt die PageView-Installation),
  `UsePreviousAppDir=no`/`UsePreviousGroup=no`, eigene Profile aus `{autopf}\PageView\profile` per `external` übernommen,
  `[Code] CurStepChanged(ssPostInstall)` löscht `{autopf}\PageView`, `{autoprograms}\PageView`, Desktop-`PageView.lnk`;
  `[Registry]` entfernt `PageView.PDF`, `Applications\PageView.exe`, OpenWithProgids-Wert `PageView.PDF`. Keine
  AppUserModelID (wie bisher). Icon: Gamutkörper aus `proofview.ico` (Lupe entfernt, Lücke per Inpainting ergänzt) vor
  einer Seite mit umgeklappter Ecke, davor ein Pfeil nach rechts (dunkelgrau 96/105/120 mit hellem Rand 208/212/218 wie
  die ProofView-Lupe und grauer Außenlinie 128/136/150); `.ico` 16/20/24/32/40/48/64/128/256.
  (31) Übergabe an PrintFactory Layout/Editor: `app._remove_invisible_file(path)` (pikepdf, `corel.remove_invisible`,
  speichert nur bei Treffern über `.tmp` + `os.replace`); `_hand_over(..., clean=)` mit Einstellung `pf_invisible`
  (Standard an, Häkchen in den Einstellungen unter den PrintFactory-Pfaden); Statuszeile nennt die Anzahl.
  Pixelvergleich: Herbstmarkt 63 entfernt, Praxisschild 2, Guacamole 10, A4_2024P_test 0 – jeweils ohne Abweichung.
  Doppelte/verdeckte Objekte bei der PrintFactory-Übergabe entfernen wollte der Nutzer nicht (nur Canva-Reste).
- 1.8.1 (16.11.2026, vom Nutzer freigegeben „1.8.1 ins Projekt“): SVG-Dateien öffnen (Sammelliste Punkt 33). Neues
  Modul `svgdoc.py` (build.bat hidden-import `primeview.svgdoc`, `svglib.svglib`, `reportlab.graphics.renderPDF`,
  `--collect-data reportlab`, Submodule `reportlab.pdfbase`/`reportlab.graphics`; requirements `svglib>=1.5,<3`,
  `reportlab>=4.0`). Umwandlung mit svglib + reportlab statt MuPDF: Test mit vier Dateien des Nutzers gegen den Browser –
  MuPDF nur Suzuki richtig (ridestall „100%“ → US-Letter, tspan-x-Listen verstreut; Malteser mit DTD-Entities leer;
  3defacto `data:img/png` leer; 1 px = 1 pt), svglib alle vier richtig mit 96 px/in. `convert(path)` →
  `SvgResult(pdf, notes, size_mm)`: `.svgz` entpacken, `_repair` (`data:img/` → `data:image/`), `_inspect` (lxml mit
  Entities; nur Elemente im SVG-Namensraum, `foreignObject` mit `requiredExtensions` zählt nicht; Schriften sammeln),
  `_register_fonts` (Windows-Registry .ttf/.ttc über `_pick_font` nach Familie, Stärke 100–900, kursiv →
  `svglib.svglib.register_font`; sonst svglib/fontconfig), `svg2rlg` + `renderPDF.drawToFile(autoSize=1)` nach
  `%TEMP%\PrimeView\SVG\<hash>\<Name>.pdf`, `_patch_images` (reportlab-Bilder mit `mask="auto"`, Palettenbilder → RGBA:
  Transparenz bleibt), `_clean_pdf` (leere BT/ET-Blöcke und unbenutzte Schriften entfernen – reportlab setzt immer
  Times-Roman). Hinweise: Datei repariert, Text eingebettet/Ersatzschrift, Pixelbilder, nicht umgesetzte Elemente.
  `cleanup()` löscht Umwandlungen > 3 Tage. `Document.origin`/`display_path`; in `app.py` alle `doc.path` →
  `display_path`. `open_file` → `_convert_svg` (Wartecursor, Fehlermeldung), Statuszeile „SVG umgewandelt: B × H mm ·
  Hinweise“; `_insert_files` wandelt SVGs vorher um; Dialoge `svgdoc.FILE_FILTER`; Ziehen & Ablegen und Befehlszeile
  .svg/.svgz. installer.iss: Aufgabe `svgopenwith` (ProgId `PrimeView.SVG`). Ergebnisse: ridestall 735,3 × 172,0 mm
  (Ersatzschrift; „Text in Kurven“ wandelt 12 Textblöcke), Suzuki 132,3 × 89,0, Malteser 544,9 × 132,3, 3defacto
  309,3 × 207,4 (repariert, Pixelbild mit Transparenz). Unter Windows vom Nutzer bestätigt (16.11.2026):
  Installation läuft durch, installierte Schrift (JetBrains Mono) wird über die Registry gefunden und eingebettet.
- 1.8.2 (16.11.2026, vom Nutzer freigegeben „Sieht gut aus. Ins Projekt.“): Übergabe an den PrintFactory Editor mit
  Aufbereitung (Sammelliste Punkte 34/35). Geändert: LIESMICH, `__init__`, `app.py`, `corel.py`, `cutprep.py`,
  `dialogs.py`, `settings.py`. Rechtsklick „In PrintFactory Editor öffnen …“ → `app._open_in_pf_editor(exe)` →
  `_export_for(refs, nums, target, "pfe")` (Schriftliste, `CorelDialog(mode="pfe")`, Einstellungen `pfe_text` aus,
  `pfe_strokes`/`_weld`/`_hidden`/`_smooth`/`_hair` an, `pfe_white` aus, `pfe_hair_mm` 0,1, `pfe_hair_all` aus) → Start über
  `shell_open_with` (Rückfall `startDetached`); Layout weiter ohne Dialog über `_hand_over`. Dialog: Infotext, Gruppe
  „Aufbereitung“ (erzwingt wie bei CoCut Text in Kurven und Linien in Objekte – Hinweis: für bearbeitbaren Text die vier
  Optionen abwählen), Zeile Haarlinien (Häkchen, `QDoubleSpinBox` 0,02–2 mm, Auswahl „nur Haarlinien (Breite 0)“ /
  „alle dünneren Linien“), kein „Formen auflösen“, keine Doppelkonturen; `options()` liefert `hair`, `hair_mm`, `hair_all`.
  `corel.export(..., hair=, hair_all=, target="pf")`: kein `clean_structure` (Output Intent, Metadaten, Ebenen,
  Lesezeichen bleiben), nur beim Neuaufbau `clean_marked_content` (BMC/BDC/EMC, StructTreeRoot, MarkInfo,
  StructParents); kein `fix_fonts` (CorelDRAW-Workaround); Speichern ohne `force_version`/Objektstrom-Vorgabe;
  unsichtbare Elemente laut `pf_invisible`. Neu `corel.fix_hairlines(pdf, min_mm, all_thin)`: wirksame Breite = w × √|det
  CTM|, auch in Formen (CTM des ersten Aufrufs, `/Matrix`), ExtGState LW; vor dem Pfad `neue w`, nach dem Malbefehl die
  alte Breite (kein q/Q, damit „W S“-Beschneidung gilt); Schneide-Spotfarben (`is_cut_space`) bleiben; läuft vor
  `inline_forms`/`strokes_to_fills`. `inline_forms(pdf, keep_groups=)` / `_inline_once(..., keep_groups)`: für PrintFactory
  bleiben Formen erhalten, die mit ca/CA < 1, Füllmethode ≠ Normal oder als Knockout-Gruppe aufgerufen werden (Rückgabe
  Anzahl; gelöscht werden nur eingesetzte Formen); `_weld_collect` reicht eine verbliebene Form wie ein Bild durch
  (`form: True`, Fläche = BBox × Matrix × CTM ∩ Clip, Befehle q + alle gs (`gsl`) + Clip + cm + Do + Q); `cutprep` zählt sie
  nicht als Bild. Anlass: Guacamole – aufgelöst wurde die halbtransparente Schüssel dunkler und die Chips schienen durch
  (3,8 % abweichende Pixel; betrifft auch CoCut/CorelDRAW seit jeher, dort bewusst unverändert, Ausgabe byte-gleich zu
  1.8.1). Tests (offscreen, Editor-Übergabe mit Standardwerten, 900 px): Praxisschild 113 → 33 Objekte, Guacamole
  (2 Gruppen erhalten), Design, Herbstmarkt – nur Kantenpixel abweichend (0,2–1,0 %, keine Flächen); A4_2024P_test nicht
  aufbereitet (Verlauf), Output Intent überall erhalten; Haarlinien-Testdatei: Breite 0, skaliert (cm 10), in Form
  (Matrix 2), per ExtGState LW 0 angehoben, CutContour unverändert. Rückmeldung des Nutzers: „Sieht gut aus.“
- 1.8.3 (17.11.2026, mit 1.8.5 freigegeben): Illustrator-Dateien öffnen (Sammelliste Punkt 36). Neues Modul `aidoc.py`
  (build.bat hidden-import `primeview.aidoc`): `convert(path)` → `AiResult(pdf, notes, pages)`; Dateianfang `%!PS`
  (bzw. DOS-EPS C5D0D3C6) → `AiError` „ältere, PostScript-basierte AI-Datei … in Illustrator als PDF speichern“; ohne
  `%PDF` → unbekanntes Format; Hinweisseite (ohne PDF-Kompatibilität) sprachunabhängig über `is_placeholder`: AIPrivateData
  vorhanden UND Text enthält „Illustrator“ und „PDF“ UND keine Pfade/Bilder (Illustrator schreibt sie mehrsprachig, deutsch
  zuerst) → `AiError` mit Abhilfe. Sonst `/PieceInfo` der Seiten und des Root entfernt, `remove_unreferenced_resources`,
  mit Objektströmen nach `%TEMP%\PrimeView\AI\<hash>\<Name>.pdf` (Cache je Pfad/mtime/Größe); Hinweise „n Zeichenflächen“,
  „Illustrator-Daten entfernt (alt → neu)“; `cleanup()` > 3 Tage. `svgdoc.OPEN_EXT`/`FILE_FILTER` um `.ai` erweitert
  (zentral für alle Dateiarten), Ziehen & Ablegen in `canvas.py`/`thumbs.py`; `app.open_file` → `_convert_ai`
  (Meldung als Information bei `AiError`), `doc.origin` = AI-Datei, Statuszeile „Illustrator-Datei: …“; `_insert_files`
  wandelt AI vorher um; `aidoc.cleanup` 4,5 s nach Start. installer.iss: Aufgabe `aiopenwith` (ProgId `PrimeView.AI`).
  Tests: REA TTO 590 → 32 KB, REA JET 65 → 25 KB, TYROLIT 117 → 23 KB, MRZ (2 Zeichenflächen, Spotfarbe „Fensterrahmen“)
  1,6 MB → 613 KB – pixelgleich; MRZ_opdf, Audi (Illustrator 6), Husqvarna (CorelDRAW-8-Export) → Meldungen. Hinweis:
  einzeln hochgeladene AI-Dateien kamen beschädigt an (Bytes > 127 → EF BF BD), als ZIP unversehrt.
- 1.8.4 (17.11.2026, mit 1.8.5 freigegeben): Werkzeug „Objekte auswählen“ (Sammelliste Punkt 37; Vorgaben des Nutzers:
  Schneidekontur mit einstellbarem Abstand, Weiß/Lack auf der Kante, Bilder als Rechteck, Doppelklick = gleiche Farbe).
  Neues Modul `objsel.py` (build.bat hidden-import `primeview.objsel`): `page_objects(path, index)` (Cache 12 Seiten) auf
  einer Einzelseiten-Kopie der ORIGINALDATEI der Quelle: `corel.inline_forms`, `corel.text_to_curves(mark=True)`, dann
  `_walk` – jeder Malbefehl ein `PageObj(idx, kind fill|stroke|both|image|shade|text, geom, color, word, visible)`;
  Flächen über `_obj_geometry`, Konturen `_stroke_area` (Haarlinie 0,3 pt), Bilder Einheitsquadrat × CTM, `sh` = aktuelle
  Beschneidung, alles ∩ Clip; nicht umwandelbarer Text ohne Geometrie (nicht wählbar). `to_pdf` (Umkehrung von
  `outline.Mapper`), `hits` (oberstes zuerst, Toleranz 3 px), `with_word`, `in_rect` (vollständig im Rahmen),
  `same_color` (Toleranz 0,02), `describe`, `shape` (Vereinigung), `geom_from_ops`, `geom_ops` (`orient`, `cutprep._ring_ops`
  geglättet; `f` bzw. `S`). `canvas.py`: `select_tool`, `set_select_tool`, `obj_context`, `obj_selection`,
  `set_obj_selection(add/toggle)`, `_draw_osel` (blaue Umrisse + Fläche α 45, nach `rebuild` neu), `_osel_pick` (Klick,
  Umschalt = umschalten, Alt = darunter, Doppelklick = gleiche Farbe), `_osel_rect`, `obj_menu_select`, Signal
  `obj_selection_changed`. `app.py`: `a_select` (Taste V, Symbol `select` in `icons.py`, nach „T“), schließt Lupe/Text aus;
  Esc: erst Auswahl, dann Werkzeug; `_canvas_menu` → `_obj_menu` (Kopfzeile, ✂ Schneidekontur … / ◆ Lack / ◻ Weiß / Alle
  drei … / Lack + Weiß / Zuweisung entfernen / Auswahl aufheben); `_assign_sel` (Abstand per `QInputDialog`, Einstellung
  `sel_cut_mm` 2,0; dieselbe Funktion für dieselben Objekte wird ersetzt), `_shape_target` (Bibliotheksschreibweise und Lab
  über `spotlib.lookup`, sonst `SHAPE_DEFAULT`), `_on_obj_selection` (Statuszeile mit Zuweisungen). `document.py`:
  `sel_rules` {(Quelle, Seite, c/g/w, Name, Lab, Abstand): frozenset(Objekte)} in `_state`, Rückgängig/Wiederholen,
  `set_sel_rules`, `sel_assigned`, `_src_sel`; `_apply_rules` reicht `objsel.shape` je Eintrag an
  `recolor.rewrite_source(..., sel=)`. `recolor._merge_selection`: gleiche Funktion + Spotfarbe wie eine Farbregel (Kontur
  nur ohne Abstand) → Geometrie vereinigt, sonst eigenes Objekt (`(("SEL", Name, Abstand), ())`); Abstand = `buffer`
  rund. NICHT in `.pvcolors`. Farbregeln ohne Auswahl byte-gleich zu 1.8.3. Erste Auswahl je Seite: Design 0,3 s,
  Praxisschild 1 s, Guacamole 4,7 s. Bekannt: die Wortgruppierung aus `text_to_curves` fasst bei Canva-Text ganze Zeilen
  zusammen (Praxisschild 34 Buchstaben).
- 1.8.5 (17.11.2026, vom Nutzer freigegeben „1.8.5 ins Projekt“): (1) `corel._obj_geometry`/`_fill_geometry_many` werten
  nonzero exakt aus (`_nonzero_faces`: `polygonize` aller Ringe, Umlaufzahl je Flächenstück, gefüllt bei ≠ 0) statt
  „erster Ring bestimmt die Richtung“ – Illustrator schreibt die Punze vor den Außenring, die Punzen fehlten (Auswahl
  UND CoCut/CorelDRAW/Editor-Aufbereitung; MRZ-CoCut 0,38 → 0,09 % abweichende Pixel, andere Testdateien unverändert).
  (2) `objsel.close_gaps` (Schließen mit 0,1 pt, Gehrung, mitre_limit 5) in `shape` und beim Vereinigen in
  `_merge_selection`: Haarfugen zwischen aneinanderstoßenden Teilen (MRZ-Bogen aus drei Stücken, Überlappung 0,18–0,54 pt²
  mit Splitterloch) ergeben keine Schnittlinien mehr. Farbregeln/CoCut-Verschmelzen ohne Schließen (bewusst).
  Getestet offscreen; Windows-Test (Rechtsklick-Menü, Mausbedienung, Kontur mit Abstand am Plotter) steht aus.
- 1.8.6 (17.11.2026, mit 1.8.7 freigegeben): Füllregel auch bei sich selbst schneidenden Teilpfaden exakt. Anlass
  Herbstmarkt (neu geschickt, `f04c0bc2-…Herbstmarkt.pdf`): das orange „b“ der Canva-Pinselschrift (Außenumriss mit Schleife,
  1054 Punkte, ungültiger Ring) bekam 0,4 statt 1794 pt² – Klick traf Schatten/Hintergrund, Rahmen fand es nicht. Ursache:
  1.8.5 nahm `make_valid` je Ring mit der Richtung des ganzen Rings. Neu in `corel.py`: `_fill_area(subs, eo)` (einfache
  Fälle direkt: ein gültiger Ring, nonzero mit gleicher Richtung → Vereinigung, eo bis 40 Ringe → symmetrische Differenz),
  sonst `_rule_faces` – Ringe als Linien verknotet (`polygonize`), je Flächenstück Umlaufzahl über die ROHEN Ringe
  (`_winding`, numpy, STRtree auf Hüllrechtecken), gefüllt bei ≠ 0 bzw. ungerade; `_obj_geometry` (Fläche) und
  `_fill_geometry_many` rufen `_fill_area`, `_nonzero_faces` entfällt. Wirkt auch für CoCut/CorelDRAW/Editor
  (Pixelabweichung aller Testdateien unverändert; Herbstmarkt verschmolzen 180 → 162 Objekte). MRZ-Punzen bleiben,
  Guacamole-Objekte 2,1 s.
- 1.8.7 (17.11.2026, vom Nutzer freigegeben „1.8.7 ins Projekt“): Alt + Rahmen wählt ab (`canvas._osel_rect`): vollständig
  umschlossene Objekte fallen aus der Auswahl, Buchstaben nur wortweise (Wort nur, wenn alle Buchstaben im Rahmen liegen).
  Umschalt + Rahmen weiter hinzufügen, Strg + Rahmen bleibt Lupe. Tooltip, Statuszeile, Hilfe, LIESMICH ergänzt. Offscreen
  getestet (Design.pdf 125 → 118 → 118 → 125).
- 1.8.8 (17.11.2026, mit 1.8.9 freigegeben): Kennzeichen statt Textsymbole (◆ ◻ – Windows setzte für ◻ eine
  Emoji-Schrift ein, Weiß erschien lila): `icons.FINISH_RGB` (w mint 122/222/214, g rosa 244/171/183, c magenta 230/0/126)
  und `icons.finish_icon(use)` (Fläche mit grauem Rand bzw. magenta Rahmen); verwendet im Rechtsklickmenü der Objektauswahl
  (`app._obj_menu`), im Menü `cut_menu` und in der Verwendungsspalte von „Farben ersetzen“ (`SHAPE_ROW` ohne Symbole).
- 1.8.9 (17.11.2026, vom Nutzer freigegeben „Passt. Ins Projekt.“): Weiß-/Lackflächen bleiben beim Aufbereiten EIN Objekt.
  Anlass: im PrintFactory Editor war die Schneidekontur ein Objekt, Weiß/Lack aber wieder zerlegt (Design.pdf 39 Teile) –
  cutprep baute die überdruckende Fläche neu auf. `corel.is_finish_space(cs_key)` (Separation mit `outline.finish_kind`
  white/varnish); `_weld_collect` reicht solche Flächen wie Bilder durch (`image`/`finish`: q + alle gs + Clip + cm +
  Farbe + Original-Pfad + f/f* + Q; deckt bei „verdeckte entfernen“ nichts ab, wird nicht ausgespart); `cutprep` zählt
  sie nicht als Bild. Gilt für Editor, CorelDRAW und CoCut (vom Grafiker angelegte Weiß-/Lackflächen werden dort nicht
  mehr verschmolzen – Nutzer einverstanden). Test: Design/Praxisschild mit Weiß (Farbregel), Lack + Kontur 2 mm (Auswahl)
  → je 1 Objekt RDG_WHITE/RDG_GLOSS/CutContour; verdeckte-Zählung unverändert; Testdateien ohne Weiß/Lack unverändert.
- 1.8.10 (18.11.2026, mit 1.8.15 freigegeben): „Zuschneiden und skalieren …“ (Sammelliste Punkt 38; Vorgaben des
  Nutzers: Rand gehört zum Endformat, Option „Hintergrund in Seitengröße ignorieren“, Rand ab Schneidekontur, Linienbreiten
  mitskalieren, Abstand der Schneidekonturen bleibt in mm). Neues Modul `fitpage.py` (build.bat hidden-import
  `primeview.fitpage`): `FitParams(crop, ignore_bg, mode none|percent|width|height, value, margins oben/unten/links/rechts
  mm, white)`; `content_box` (sichtbare Objekte aus `objsel.page_objects`, ∩ sichtbare Seite `outline.display_box`, ohne
  Objekte ≥ 98 % Breite UND Höhe der Seite bei ignore_bg; nicht umwandelbarer Text über PyMuPDF-Wörter); `plan` (Maßstab:
  Prozent bzw. Breite/Höhe des Motivs wie angezeigt; Rechteck × s ∪ Schneidekonturen aus `sel_rules` (Form × s, dann
  `buffer(Abstand mm)`); Ränder über `_pdf_margins` je Gesamtdrehung (/Rotate + PrimeView-Drehung) auf PDF-Seiten
  umgelegt; Hinweis bei vergrößerten Bildern); `build` kopiert die Seiten der ORIGINALQUELLE in eine neue PDF
  (`%TEMP%\PrimeView\Farben\format_*.pdf`), `q s 0 0 s −x0 −y0 cm … Q`, Media/Crop/Trim/BleedBox = [0 0 w h], ArtBox und
  UserUnit entfernt, Anmerkungen umgerechnet. `Document.fit_pages(refs, params, progress)`: neue Quelle, ICC-Farbregeln
  über `fitpage.icc_map` (gleiche Profildaten) umgehängt, `sel_rules` (Objektnummern bleiben gültig) auf die neue Quelle
  kopiert, PageRefs ersetzt, `_apply_rules`; Rückgängig über `_push`; `temp_files` mit den neuen Dateien.
  `dialogs.FitDialog` (Häkchen, Größe + Wert, vier Ränder mit „alle gleich“, Vorschau „Neue Größe … (Maßstab …)“ der ersten
  Seite), Einstellungen `fit_crop/_bg/_mode/_value/_margins/_link/_white`; `app.a_fitpage` im Seiten-Kontextmenü nach
  „+90°“, `fit_pages()`. Test: Design 5 mm Rand 96,4 × 146,2 mm; Praxisschild Breite 500 mm + 10 mm Rand 520 × 311 mm,
  50 % + 5 mm 229,3 × 137,6 mm; Schneidekontur 3 mm bleibt bei 50/100/200 % 3 mm.
- 1.8.11 (18.11.2026, mit 1.8.15 freigegeben): weiße Streifen, wenn der Rand über die alte Seite hinausgeht bzw. der
  ignorierte Hintergrund kleiner als die Seite ist. `fitpage.background` (oberstes seitengroßes Objekt), `_fill_color`,
  `plan` → `fill`; `build` legt `q Farbe 0 0 w h re f Q` VOR den umgerechneten Inhalt (Grau/RGB/CMYK direkt, ICC/
  Separation/DeviceN über `_find_cs` in den Seiten-/Form-Ressourcen, eingetragen als `/PVfitbg`); Bild-/Verlaufs-
  hintergrund → Hinweis.
- 1.8.12 (18.11.2026, mit 1.8.15 freigegeben, Sammelliste Punkt 39): `app._suggest_name` schlägt den Ordner von
  `doc.display_path` vor (SVG/AI: Original); `last_save_dir` nur, wenn der Ordner fehlt oder im Temp-Ordner liegt
  (sonst Benutzerordner). Gilt für „Speichern unter“ und „Markierte Seiten speichern“.
- 1.8.13 (18.11.2026, mit 1.8.15 freigegeben, Sammelliste Punkt 41, Variante A vom Nutzer gewählt): Option „Weißen Rand
  hinzufügen (Hintergrund am Motiv abschneiden)“: `plan` liefert `clip` = Motiv-Rechteck (mit Schneidekonturen) im
  Zielmaßstab, `build` setzt `re W n` vor das `cm`; keine Randfläche. Test Design 10 mm: 106,4 × 156,2 mm, mit Kontur 3 mm
  110,4 × 159,2 mm.
- 1.8.14/1.8.15 (18.11.2026, vom Nutzer freigegeben „1.8.15 ins Projekt“, Sammelliste Punkt 40): helle Linie an der alten
  Seitengrenze nach „Zuschneiden und skalieren“. Ursache (erst mit der Originaldatei des Nutzers gefunden; die Testkopie
  `reg_new_f4e72bdf-Design.pdf` hatte sie nicht): Canva legt eine weiße Seitenfläche 297,75 × 419,25 pt unter den in
  Form X11 (isolierte Transparenzgruppe) liegenden beigen Hintergrund, der rechts/oben/unten ≈ 0,2 pt kleiner ist – ein
  echter weißer Streifen in der Datei, der nach dem Erweitern mitten in der Seite lag (Erklärung „Darstellungsfehler/
  Detailbild“ war falsch). `fitpage._hide_background(page_obj, bounds, fill)`: führende Rechtecke (re bzw. m/l-Rechteck,
  CTM verfolgt) vor dem ersten anderen sichtbaren Objekt, deckungsgleich ± 1 pt mit dem obersten Hintergrund, werden
  beliebiger Farbe auf `n` gesetzt (1.8.14 nur gleiche Farbe – reichte nicht); Formen werden nicht durchsucht. Nur wenn
  eine Randfläche gelegt wird. Ergebnis: ein Hintergrundobjekt je Seite (auch Praxisschild: die zwei weißen Flächen →
  eine). Pixelvergleich: sieben Testdateien unverändert, Nutzerdatei nur an der Naht.
- 1.8.16 (18.11.2026, mit 1.8.18 freigegeben, Sammelliste Punkte 42 und 43): (42) „Element entfernen“ im Rechtsklickmenü
  der Objektauswahl (ganz unten) bzw. Entf bei aktivem Werkzeug mit Auswahl (`app.delete_pages` → `_delete_sel`).
  `objsel.prepared_page(path, index)` (Einzelseite mit `inline_forms` + `text_to_curves(mark=True)` – dieselbe
  Aufbereitung wie für die Objektnummern), `PageObj.span` = (erster Pfadbefehl, Malbefehl, Beschneidung) im aufbereiteten
  Inhalt (`_walk` zählt `pstart`; Fehler im Malbefehl setzen den Pfad zurück), `objsel.delete_from_page(one, idxs)`:
  Pfadaufbau + Malbefehl bzw. Do/Inline-Bild/sh/Tj entfernen, Beschneidungspfad → `n`, danach
  `remove_unreferenced_resources`. `fitpage._append_page` (unverändert aus der Quelle oder aufbereitet ohne Objekte),
  `fitpage.build_deleted`, `remap_index(i, plan)` (gelöscht → None; minus vorher gelöschte, minus ausgeblendete
  Hintergrund-Rechtecke `hidden` (die ersten h Objekte), plus vorangestellte Randfläche `front`). `Document.delete_objects`,
  gemeinsames `_adopt` (neue Quelle, ICC-Regeln, `sel_rules` über `remap_index`, Rückgängig) und `_new_geo_file`; dabei
  behoben: seit 1.8.11 wurden `sel_rules` beim Zuschneiden mit Randfläche/Ausblenden unverändert übernommen (Nummern
  teils um eins verschoben). Folge: auf Seiten mit entfernten Objekten ist Text in Kurven, Formen sind aufgelöst
  (halbtransparente Gruppen Guacamole ≈ 2,6 % Pixelabweichung); Save the Date ohne Bild 183 → 23 KB.
  (43) Beschneiden per Rahmen: Werkzeug C (`a_crop`, Symbol `crop` = zwei Beschnittwinkel in `icons.py`, nach dem
  Auswahlpfeil, schließt Lupe/Text/Auswahl aus). `canvas.py`: `crop_tool`, `set_crop_tool`, `crop_rect`, `set_crop_rect`,
  `clear_crop`, `_draw_crop` (Abdunklung außerhalb α 115, Rahmen weiß + blau gestrichelt, 8 Griffe
  `ItemIgnoresTransformations`), `_crop_mode_at` (Kanten/Ecken ± 7 px, move), `_crop_hover` (Zeiger), `_crop_snap_lines`
  (Seitenkanten, Inhalt-Rechteck ohne Seitenhintergrund, Hüllrechtecke bis 600 Objekte; je Seite gecacht),
  `_snap` (8 px, Alt aus), `_crop_press/_crop_move` (neu, move, Kanten; Umschalt bzw. `crop_ratio` = Seitenverhältnis),
  Signale `crop_changed`/`crop_apply` (Enter), Rahmen übersteht `rebuild`. `app.py`: Leiste `crop_bar`
  (X/Y/B/H in mm, Bezugspunkt 9 Punkte `CROP_ANCHORS`, „Seitenverhältnis“, „Einrasten“, Hinweis, „Anwenden …“,
  „Abbrechen“), `_crop_fill_spins`, `_crop_spin`, `_crop_apply` → `FitDialog(..., rect=)` (ohne Zuschneiden-/
  Hintergrund-Häkchen, Größe „des Rahmens“, Rand weiß oder Hintergrundfarbe) → `doc.fit_pages`. `fitpage.FitParams.rect`
  (PDF-Koordinaten): Motiv = Rahmen, keine Schneidekonturen-Erweiterung, Clip immer, Objekte ohne Schnitt mit dem
  Rahmen → `delete`. Esc: Rahmen weg, dann Werkzeug aus.
- 1.8.17 (18.11.2026, mit 1.8.18 freigegeben): Größenfeld in „Zuschneiden und skalieren“/„Beschneiden“ zeigt die aktuelle
  Größe statt des gespeicherten Werts: `FitDialog(..., motif=)` + `_fill_value` (Prozent/unverändert 100 %, Breite/Höhe
  des Motivs bzw. Rahmens aus `plan(...)["motif_mm"]`, neu bei Moduswechsel und beim Umschalten von Zuschneiden/
  Hintergrund).
- 1.8.18 (19.11.2026, vom Nutzer freigegeben „1.8.18 ins Projekt“, Sammelliste Punkt 46): Beschneiden gilt für alle in
  der Miniaturleiste markierten Seiten (Nutzer: Änderungen immer nur auf die markierten Seiten; ohne Markierung die
  aktuelle). `_crop_apply`: Rahmen je Seite mit gleicher Größe und gleicher Lage zum Bezugspunkt (dx/dy zum
  Bezugspunkt der angezeigten Seite), auf die Seite begrenzt, je Seite eigener Mapper → `rects[uid]`;
  `fitpage.build(..., rects=)` / `with_rect`, `Document.fit_pages(..., rects=)`; Vorschau der angezeigten Seite, Hinweis
  „gilt für n markierte Seiten“ bzw. bei verschiedenen Seitengrößen. Fix: ohne Rahmen sprang B nach Tab auf 0 (Rahmen
  mit Höhe 0 → leeres Rechteck) – Felder ohne Rahmen mit der ganzen Seite vorbelegt (auch nach Seitenwechsel/
  Markierung), Rahmen ohne Fläche wird nie angelegt. Test: 3 Seiten verschieden groß, Bezug Mitte, 50 × 60 mm überall.
- 1.8.19 (19.11.2026, mit 1.8.20 freigegeben, Sammelliste Punkt 47): Größe „Endformat (Seite in mm)“ in „Zuschneiden und
  skalieren“ und im Beschneiden-Dialog (Anlass: A2 quer 594 × 420 mit 7 mm weißem Rand wieder auf 594 × 420; Nutzer hatte
  Breite/Ränder von Hand gerechnet). `fitpage.FitParams(..., fmt=None, fill=, align=(ax, ay))`, Modus `"format"`,
  `key()` (Vorschau-Cache in `app`), `ALIGN` (9 Punkte wie `CROP_ANCHORS`), `with_rect` per `copy.copy`. `plan`:
  `page_mm` (sichtbare Seite wie angezeigt = „Ausgangsformat“, fmt None), verfügbare Fläche = Endformat − Ränder
  (Fehler, wenn ≤ 0). Einpassen: s = min(aw/B, ah/H), Schneidekonturen-Abstand per Iteration (4×) nachgeführt, Rest
  ex/ey nach Ausrichtung auf die Ränder (l += ex·ax, r += ex·(1−ax), t += ey·ay, b += ey·(1−ay)). Füllen (Motiv wird
  beschnitten): s = max(...), sichtbarer Anteil kw/kh, Teilrechteck der Box über `_shown_sub(box, r, fx0, fx1, fy0, fy1)`
  (Anteile wie angezeigt → PDF bei Drehung 0/90/180/270), Clip = Motiv, keine Schneidekonturen, Hintergrund-Randfläche
  wie beim Zuschneiden, Objekte werden NICHT gelöscht (nur Clip – sonst Text in Kurven); Hinweis „Füllen: vom Motiv
  fallen x mm in der Höhe/Breite weg“. Rückgabe zusätzlich `page_mm`, `margins_mm` (tatsächliche Ränder, ≥ 0).
  `dialogs.FitDialog(..., page_size=)`: Eintrag „Endformat (Seite in mm)“, Block `fmt_box` (nur bei Endformat sichtbar,
  `sp_val` dann aus): „Ausgangsformat beibehalten“ (`cb_keep`, B/H gesperrt und mit der Seitengröße der ersten Seite
  gefüllt, Text bei mehreren Seiten „jede Seite ihre eigene Größe“), B/H, „Motiv:“ `cb_fill`, „Ausrichtung:“ `cb_align`;
  Randbeschriftung „Rand (mm, mindestens):“ bei Einpassen. Einstellungen `fit_fmt_keep` (an), `fit_fmt_w/_h` (594/420),
  `fit_fill`, `fit_align` (4 = Mitte). `app._fit_margin_txt`: Vorschau „Ränder: oben … · unten … · links … · rechts … mm“.
  Hilfetext ergänzt. Test (offscreen, A2 quer + A3 quer, auch um 90° gedreht): Einpassen 7 mm → oben/unten 7, links/rechts
  9,9, 96,7 %; Füllen oben/Mitte/unten/links → 7 mm ringsum, 97,6 %, Kopfzeile je nach Ausrichtung ganz bzw. beschnitten
  (Pixelmessung); übrige Größenarten rechnen identisch zu 1.8.18.
- 1.8.20 (19.11.2026, vom Nutzer freigegeben „Freigabe. Ab ins Projekt.“): dritte Art „Füllen – Rand wird schmaler“ =
  Ergebnis wie die Handrechnung des Nutzers (Breite 580, oben 7, unten 2,9 mm). `FitParams.fill` jetzt "" (Einpassen) |
  "shrink" | "crop" (True → "crop"); `fit_fill` als Text (alte Einstellung True → "crop"). shrink: s = max(aw/B, ah/H)
  (Konturen-Iteration mit max), Überstand ex/ey ≤ 0 nach Ausrichtung vom Rand der Gegenseite abgezogen (gleiche Formel
  wie Einpassen, ohne Klemmen), nichts abgeschnitten; reicht ein Rand nicht (< 0), ragt das Motiv über die Seite (Rand 0
  angezeigt) – Hinweis „Rand reicht nicht: das Motiv wird … um x mm abgeschnitten“. Dialog: drei Einträge mit Tooltips
  (Einpassen / Füllen – Rand wird schmaler / Füllen – Motiv wird beschnitten). Test: A2 quer 7 mm, oben Mitte → 7/2,9/7/7,
  97,6 %; Mitte → 4,95/4,95; unten → 2,9/7; gedreht 90° richtig; Querformat auf 420 × 594 → Hinweis 200 mm links/rechts.
- 1.8.21 (19.11.2026, vom Nutzer freigegeben „1.8.21 ins Projekt“, Sammelliste Punkt 48): Beschneiden (C) und „Zuschneiden
  und skalieren“ getrennt. Rechtsklick „Zuschneiden und skalieren …“ unverändert. `app._crop_apply` ohne Dialog:
  `FitParams(False, True, "none", 100, (0,0,0,0), white=True, rect)` + `rects` je markierter Seite → Seite = Rahmen,
  Objekte außerhalb entfernt, kein Skalieren/Rand; Seiten, die der Rahmen ganz umfasst, werden übersprungen (Meldung,
  wenn keine übrig bleibt). Schaltfläche „Anwenden“ (ohne „…“), Tooltips/Hilfe angepasst. `canvas.crop_is_full(it, r)`
  (± 0,5 pt), `crop_full_page(it)`; `_crop_mode_at`: innen im seitengroßen Rahmen kein „move“ → neuer Rahmen; Klick ohne
  Ziehen setzt wieder die ganze Seite; Enter nur, wenn nicht seitengroß. `app._set_crop_tool`: beim Einschalten ganze Seite
  als Rahmen; `_crop_follow_page` (statt `_crop_fill_spins` in `_on_current`): unveränderter Rahmen wandert zur neuen
  Seite; `_crop_fill_spins`: „Anwenden“ gesperrt bei seitengroßem Rahmen, Hinweis „ganze Seite – Kanten nach innen
  ziehen …“; Esc: Rahmen verändert → zurück auf ganze Seite, sonst Werkzeug aus. `FitDialog(rect=)` bleibt im Code
  (ungenutzt). Test (offscreen, QTest): Start 594 × 420 ganz, Enter ohne Wirkung, Ziehen innen → neuer Rahmen, Esc →
  ganze Seite, Seitenwechsel, Bezug Mitte 500 × 380 auf 2 markierten Seiten (A3-Seite übersprungen), Strg+Z.
- 1.8.22 (19.11.2026, vom Nutzer freigegeben „Freigabe für 1.8.22“, Sammelliste Punkt 49): Eingabefelder für alle Programme
  über `pf_style.py` (siehe „Gemeinsame Module“, STYLE_VERSION 3). Geändert nur `pf_style.py`, `__init__`, LIESMICH.
  In PrimeView betroffen: Beschneiden-Leiste X/Y/B/H, Seitenzahl, Vergleich links/rechts (keyboardTracking aus); Dialogfelder
  übernehmen wie bisher sofort. Test (offscreen, QTest): Klick markiert „594,0“ ohne Einheit, „500“ → nach 0,45 s Rahmen
  500 mm, zweiter Klick setzt Cursor, „300“ Pause „,5“ → 300,5, Enter/Tab wie bisher, Seitenzahl „2“ → Seite 2.
- 1.8.23 (20.11.2026, mit 1.8.24 freigegeben, Sammelliste Punkte 50 und 51): (50) „Zuschneiden und skalieren“, Größe
  Endformat: berechnete Ränder stehen direkt in den Randfeldern (`FitDialog._entered`/`_computed`/`_show_computed`; Seiten
  mit Zuschlag bzw. Gegenseite der Ausrichtung gesperrt, Suffix „ mm unten · berechnet“, Tooltip mit dem eingegebenen Wert;
  `params()` rechnet mit der Eingabe, „alle gleich“ wirkt auf die Eingabe; `app.fit_pages` mit `plan_of`-Cache und
  `margins_fn`). (51) Rechtsklick „In Einzelobjekte zerlegen …“ (`a_split` nach `a_fitpage`, `app.split_pages`). Neues Modul
  `splitdlg.py` (build.bat hidden-import `primeview.splitdlg`): `SplitDialog(refs, detect, render, label, settings)` mit
  Vorschau `_Preview` (nummerierte Rahmen, Klick = weglassen, Umschalt+Klick = markieren), Abstand (Vorgabe 3 mm),
  „Hintergrund ignorieren“, „Markierte zusammenfassen“, „Zurücksetzen“, ◀ ▶ bei mehreren Seiten; Einstellungen `split_gap`,
  `split_bg`. `fitpage.find_objects(doc, ref, gap_mm, ignore_bg)` (Hüllrechtecke in Anzeige-Koordinaten, um gap/2
  gepuffert vereinigt, innen liegende zum umgebenden, `order_rects` zeilenweise von oben links mit 10 mm Toleranz),
  `shown_to_pdf`. `Document.split_objects(jobs, progress)`: je Rahmen eine neue Seite über `fitpage.build` mit
  `FitParams(False, True, "none", 100, (0,0,0,0), True, None)` + `rects` (Objekte außerhalb entfernt, Text dort in Kurven),
  neue Quelle mit ICC-Regeln und umgerechneten `sel_rules`, neue PageRefs direkt hinter der Originalseite (bleibt), ein
  Rückgängig-Schritt. Colandis.pdf: 8 Objekte wie sichtbar.
- 1.8.24 (20.11.2026, vom Nutzer freigegeben „So ins Projekt.“, Sammelliste Punkte 52 und 53): (52) `objsel.PageObj.core`:
  bei Konturen in Schneide-Spotfarben (`corel.is_cut_space`) Hüllrechteck der Pfadpunkte ohne Linienbreite (bei Fläche +
  Kontur ∪ Fläche, ∩ Geometrie wegen Beschneidung); `fitpage.find_objects` nimmt `core`, sonst `geom.bounds`. Colandis-Tafeln
  jetzt 400,0 × 640,0 mm, CutPath-Kontur bleibt in der Datei auf der Seitenkante. (53) `corel.WELD_CLOSE = 0.01` pt und
  `corel.close_hairlines(g)` (buffer +d/−d mit Gehrung, mitre_limit 5) vor dem Simplify in `_weld_groups` und im Einzelobjekt-
  Weg von `cutprep.prepare`: QR-Code aus 342 gerundeten `re` 204 → 55 Ringe, Darstellung bei 300 dpi gleich. (Anzeige)
  Heller Strich am rechten/unteren Seitenrand: MuPDF rundete das Seitenbild nach außen (letzte Spalte teils/ganz weiß).
  `render.grid_scale(w, h, s)` (Skala je Achse auf ganze Pixel), `snap_clip` (Detailausschnitt auf dasselbe Raster),
  `_pixmap` liefert (pix, Sollgröße), `_render_one` schneidet überzählige Pixel ab bzw. füllt mit dem Randpixel auf;
  `canvas.PageItem.set_base`/`set_tile` legen das Bild per `QTransform.fromScale` genau auf die Seite (statt `setScale`).
  Geprüft offscreen mit Zoom 0,3–0,9 (Rand ohne hellen Pixel) und Detailausschnitt bei Zoom 3.
- 1.8.25 (20.11.2026, vom Nutzer freigegeben „1.8.25 ins Projekt“): RGB-Output-Intent bei der Übergabe an PrintFactory
  entfernen. Anlass: Canva-PDFs (PDF/A, Output Intent GTS_PDFA1 „IEC 61966-2-1:1999“, sRGB) – im Editor stand das
  Output-Fenster auf sRGB (Red/Green/Blue), RDG_WHITE/RDG_GLOSS wurden nicht den Kanälen White/Varnish zugeordnet, sondern
  als zusätzliche Farben geführt; beim Erzeugen der Weiß-/Lackflächen bekamen alle Elemente beide Füllungen, beim Löschen
  der RDG-Farben im Output verschwanden die Flächen. Colandis (CMYK-Output-Intent) korrekt. Vom Nutzer mit Testdateien
  (Weiß / Lack / beides auf getrennten Objekten, mit und ohne Output Intent) bestätigt. `corel.remove_rgb_output_intent(pdf)`
  (Output Intents mit DestOutputProfile N = 3 bzw. Farbraum „RGB “ entfernt, andere bleiben; ohne verbleibende wird
  `/OutputIntents` gelöscht), in `corel.export(..., target="pf")` immer (auch ohne Aufbereitung), Statuszeile „RGB-Output-
  Intent entfernt“; Layout: `app._clean_pf_file(path, invisible, pf)` ersetzt `_remove_invisible_file`, `_hand_over(...,
  pf=True)`. Speichern unter, CorelDRAW, CoCut und ProofView unverändert. Editor-Dialogtext und LIESMICH angepasst.
- 1.8.26 (21.11.2026, vom Nutzer freigegeben „1.8.26 ins Projekt“, Sammelliste Punkte 54 und 55): (54) `icons.finish_icon`
  auch für „gw“ (ein Feld in der Mischfarbe der Seitenansicht, `_mix_rgb` = Papierweiß + 0,5 × (Schicht − Weiß) je Art ≈
  183/197/199) und „cgw“ (dasselbe mit magenta Rahmen); im Rechtsklickmenü der Objektauswahl und im Menü „Kontur · Lack ·
  Weiß“ (`recolor_dialog`). (55) Auswahlhilfe ohne Änderung der Datei: `Document.sel_split` {(Quelle, Seite): (Wörter mit
  aufgehobener Gruppierung, Objekte mit aufgehobener Kombination)}, `split_of`/`set_split` (mit Rückgängig, Undo-Schnappschuss
  jetzt `_snap()` mit 4 Teilen, nicht in `_state`), `_remap_split` beim Umbau einer Seite (`_adopt`, `split_objects`).
  Auswahl-Elemente sind Objektnummern ODER (Objekt, Teil). `objsel`: `PageObj.subs` = Teilpfade (erster/letzter Befehl,
  Punkte, geschlossen; in `_walk` über `subrec`/`wpos`), `hw` (halbe Linienbreite), `fills`; `parts(po, i)` je Teilpfad ein
  Teil wie „Trennen“ in CorelDRAW (Fläche = Polygon des Teilpfads, Kontur = Band, ∩ Hüllrechteck des Objekts; Punzen eigene
  Teile, Außenform voll) – erste Fassung nach Flächenstücken ließ ein „g“ (eine Außenform mit zwei Punzen) nicht trennen;
  `part_subs`, `splittable`, `item_geom`, `base_index`, `_items_of`; `hits(..., split)` (je Objekt kleinster Teil zuerst –
  Klick in die Punze), `with_word(..., free)`, `in_rect(..., split)`, `same_color(..., split)`, `describe` (Teile), `shape`
  über `item_geom`; `delete_from_page` löscht bei (Objekt, Teil) nur die Befehle dieser Teilpfade. `Document.delete_objects`
  normalisiert (alle Teile = ganzes Objekt); `fitpage.build_deleted` → plan `partial`; `remap_index` für Teile: verworfen bei
  teilweise gelöschtem oder beschnittenem Objekt (`clip`), sonst (neue Nummer, Teil). `canvas.split_of(it)`, Auswahl/Rahmen/
  Alt-Rahmen/Rechtsklick mit Teilen und freien Wörtern, `_draw_osel` über `item_geom`. `app._obj_menu`: „Gruppierung
  aufheben (Buchstaben einzeln)“, „Gruppieren (ganzes Wort)“, „Kombination aufheben (Teile einzeln)“, „Kombinieren“
  (`_split_state`, `_split_sel`). Weitergabe unverändert: Weiß/Lack/Schneidekontur je ein Element. Dazu: Ansicht bleibt
  stehen – `_after_change(..., keep_view=True)` (`_view_state`/`_restore_view`, auch per `QTimer.singleShot(0)` nach
  verzögertem Einpassen; nur wenn dieselbe Seite in gleicher Größe) für Element entfernen, Zuweisen, Farben ersetzen,
  Rückgängig/Wiederholen (vorher sprang die Ansicht an den Seitenanfang). Tests offscreen: Herbstmarkt Wort 11 Buchstaben →
  einzeln → wieder gruppiert; Colandis-QR 342 Teile, 5 entfernt → 337, Rückgängig; Zoom 150 % bleibt nach Entfernen/
  Rückgängig; Löschen ganzer Objekte bildgleich zu 1.8.25.

- 1.8.27 (21.11.2026, vom Nutzer freigegeben „Schreibe 1.8.27 ins Projekt“, Sammelliste Punkt 56 + Kombinieren): (56)
  Rechtsklick „Spotfarbe zuordnen …“ → `recolor_dialog.SpotPickDialog(n_objs, kinds, manage_libs, last_target, last_name)`
  (Suchfeld, Farbfeld, Name · Bibliothek, ⚠ doppelt, „Bibliotheken …“, „Anwenden auf: Fläche / Kontur / Fläche und Kontur“;
  `choice()`/`target()`; Einstellungen `sel_spot_target`, `sel_spot_last`) → `app._spot_sel` → `Document.recolor_objects(ref,
  idxs, name, lab, target)` → `fitpage.build_recolored` → `objsel.recolor_page(one, idxs, name, lab, target)` auf der
  aufbereiteten Seite: ganzes Objekt `q /PVspN cs t scn` bzw. `CS t SCN` vor dem Pfad, `Q` nach dem Malbefehl; Teile (auch
  eigene Kombinationen) werden herausgelöst – Teilpfade aus dem Objekt gelöscht und direkt dahinter mit demselben Malbefehl
  in der Spotfarbe neu gemalt (plan `partial`/`after` = eingefügte Objekte, `remap_index` zählt sie). Farbraum über
  `recolor._spot_space` (Lab-Alternativfarbe); `_tint` behält den Tonwert vorhandener Separation/einfarbiger DeviceN, sonst
  100 %. Übersprungen (Statuszeile): Bilder, Verläufe, Text ohne Kurven, Beschneidungspfade. `PageObj` neu `fcol`, `scol`,
  `ctm`, `eo`. (Kombinieren wie CorelDRAW) Auswahl-Element `(Objekt, (Teile …))` = eigene Kombination: `objsel.item_parts`,
  `_combo_geom` (Teilpfade mit der Füllregel des Objekts über `corel._fill_area`, Punzen bleiben Löcher, Konturen als Band),
  `item_geom`, `_items_of`/`hits`/`in_rect`/`same_color(..., combos)`, `describe`; `Document.sel_split`-Werte jetzt
  (Wörter, Objekte, Kombinationen), `combos_of`, `set_split(..., combos=)`, `_remap_split` übernimmt Kombinationen;
  `canvas.combos_of`. `app._split_state`/`_split_sel`: Teile EINES Objekts → eigene Kombination (alle Teile oder einer →
  Objekt wieder ganz; „Kombination aufheben“ löst sie auf), nur Auswahl; mehrere Objekte/Teile verschiedener Objekte →
  `_combine_file` → `Document.combine_objects` → `fitpage.build_combined` → `objsel.combine_page`: Ziel = oberstes
  Objekt (Farbe, Grafikzustand, Malbefehl), Teilpfade der anderen per `corel._mul(ctm_quelle, inv(ctm_ziel))` exakt
  umgerechnet (`_moved_path`, `re` → m/l/h) und vor dem Malbefehl des Ziels eingefügt, Quellen entfernt; plan `delete`,
  `partial`, `merge` (Quellen → Ziel in `remap_index`); Ziel danach ungetrennt und markiert. Tests: PTW-„D“ Außenform +
  Punze = Fläche außen − Punze, Klick auf den Rand trifft, in die Punze nicht; Herbstmarkt zwei Buchstaben kombiniert,
  Seite pixelgleich zur aufbereiteten Seite; Colandis Objekte mit verschiedener CTM deckungsgleich; Rückgängig.

- 1.8.28 (21.11.2026, vom Nutzer freigegeben „Freigabe“, Sammelliste Punkte 57–59; geändert LIESMICH, `__init__`,
  `app.py`, `objsel.py`, `recolor_dialog.py`). Anlass `REA_Strategie_A1_06-2026.pdf` (InDesign): Mission-Fläche Separation
  „Black“ 8,3 %, Kasten-Konturen „Black“ 0 % → nach „Spotfarbe zuordnen“ PANTONE 210 C mit 8,3 % (fast weiß) bzw.
  unsichtbare Kontur. (59) `objsel._tint`: Tonwert nur bei echten Spotfarben; Separation/einfarbige DeviceN mit den Namen
  Cyan/Magenta/Yellow/Black (`PROCESS_NAMES`, `_spot_names`) zählen als Prozessfarbe → 100 %. (57) `objsel.zero_tint(col)`
  (Separation/einfarbige DeviceN mit 0, auch Prozesskanäle); `describe` nennt „1 Kontur (Tonwert 0 %)“ bzw. „davon n
  Kontur(en) mit Tonwert 0 %“ (Statuszeile und Kopfzeile des Rechtsklickmenüs); `app._spot_sel` gibt die Zahl auch an die
  Auswahlzeile des Dialogs. (58) `SpotPickDialog(..., n_both=)`: Zeile „Anwenden auf“ (`target_row`) nur bei Objekten mit
  Fläche UND Kontur, Hinweis „gilt für n Objekt(e) mit Fläche und Kontur …“; sonst `target()` = „auto“.
  `recolor_page`: target wirkt nur bei `kind == "both"`, reine Flächen/Konturen immer auf dem, was sie haben;
  `sel_spot_target` wird nur bei echter Wahl gemerkt; Statusmeldung „(bei Fläche+Kontur: …)“. Tests: REA 645/652 →
  PANTONE 210 C 100 %; echte Spotfarbe 50 % bleibt 50 %; Dialog ohne/mit Fläche+Kontur.

- 1.8.29 (22.11.2026, vom Nutzer freigegeben „Freigabe für 1.8.29“, Sammelliste Punkte 60, 61, 63; geändert LIESMICH,
  `__init__`, `app.py`, `canvas.py`, `dialogs.py`, `render.py`). (60) Anzeige „Lack + Weiß“: `render_pil` mischte je
  Schicht `+0,5 × (Schicht − Motiv)` – bei zwei Schichten hob sich das Motiv auf (deckend grau). Jetzt
  `out = Motiv + FINISH_ALPHA × Σ(Schicht − Motiv) / max(1, Σ m)`, Deckung m je Schicht = max. Kanalabweichung /
  `FINISH_COVER` (24) → Überlappung in der Mischfarbe mit 50 % Transparenz. (61) Strg+L/Strg+K: `a_rotl` ohne Kürzel;
  eigene Aktionen → `_key_ctrl_l` (mit Objektauswahl `_key_split("combine")`, sonst `rotate_pages(-90)`) und
  `_key_split("uncombine")`; `_obj_canvas`; gesperrt laut `_split_state` → Statuszeile „… nicht möglich“; Menütexte mit
  „\tStrg+K“/„\tStrg+L“, Hilfe. (63) Neuaufbau nach Zuweisungen: `canvas.rebuild` übernimmt bei gleicher Seite (uid,
  Drehung, Box, Größe) das bisherige Bild (`base_scale` None → neu anfordern), Detailbild als `tile_stale` (in `set_base`
  verworfen); `app._reset_renders` gibt keine Seitenbilder mehr frei; Miniaturen über `thumb_last` (bei `open_file`
  geleert). `render._finish_regions`: Bereich der Weiß-/Lackflächen je Art aus 700-px-Vorschau (`REGION_PX`, Cache
  `_regions` je Datei/Seite/Drehung/Box/spot; in der Vorschau unsichtbar → ganze Seite), `render_pil` rendert die
  Schichten nur in diesem Bereich (an `snap_clip` ausgerichtet, eingesetzt). REA A1 Zoom 200 %, Lack + Weiß: neues Bild
  2,9 s statt 6,3 s, Abweichung zur Ganzseiten-Schicht ≤ 5/255 an Kanten.

- 1.8.30 (22.11.2026, vom Nutzer freigegeben „Freigabe“, Sammelliste Punkt 62; geändert LIESMICH, `__init__`, `app.py`,
  `document.py`, `fitpage.py`, `recolor.py`, `settings.py`). Schneidekontur der Objektauswahl standardmäßig nur außen.
  `sel_rules`-Schlüssel jetzt 7-teilig (Quelle, Seite, Funktion, Name, Lab, Abstand, Löcher); Entpacken mit `*_r` in
  `sel_assigned`, `fitpage.plan`; `_src_sel` liefert (Seite, Funktion, Name, Lab, Abstand, Löcher). `recolor._outer_only`
  (je Polygon nur der Außenring) in `_merge_selection` für c ohne Löcher – vor UND nach dem `buffer(Abstand)` (der
  Abstand schließt Lücken zu neuen Löchern, Anlass Herbstmarkt „Oktober“: k/e); SEL-Ziel-Schlüssel mit Löcher-Flag.
  `app._cut_dialog` (Abstand + Häkchen „Innere Konturen (Löcher, Punzen) mitschneiden“, Einstellung `sel_cut_holes`,
  Standard aus) ersetzt `QInputDialog.getDouble`; Statuszeile „nur Außenkontur“ / „mit inneren Konturen“. Lack/Weiß und
  Farbregeln unverändert. Tests: REA Rahmen (Linienband) + Auge 2 mm: 2 statt 3 Teilpfade; Herbstmarkt längstes Wort
  2 mm: 1 statt 2.

- 1.8.31 (22.11.2026, vom Nutzer freigegeben „Freigabe für 1.8.31“, Sammelliste Punkte 64–67; geändert LIESMICH, build.bat,
  `__init__`, `app.py`, `canvas.py`, `corel.py`, `dialogs.py`, `document.py`, `fitpage.py`, `objsel.py`, `outline.py`,
  `recolor.py`, `settings.py`, `splitdlg.py`; neu `bleed.py` (build.bat hidden-import `primeview.bleed`, CRLF beibehalten)).
  (64) Rahmen wie CorelDRAW (`canvas._osel_rect`): ohne Taste vollständig umschlossene Objekte (Wörter nur, wenn alle
  Buchstaben drin liegen), Alt = berührte Objekte (`objsel.in_rect(..., touch=True)` + `with_word`), Umschalt = umschalten
  (`objsel.word_units`), Alt+Umschalt = berührte umschalten; Abwählen mit Alt aus 1.8.7 entfällt, Strg + Rahmen bleibt Lupe.
  (65) „Seite duplizieren“ (Strg+D, `app.a_dup`/`duplicate_pages`, Seitenmenü „Markierte Seiten duplizieren (n)“):
  `Document.duplicate(uids)` kopiert die Seiten in eine NEUE Quelle (OutputIntents der ersten Quelle übernommen), Kopie
  direkt hinter dem Original, `sel_rules`/`sel_split`/Überfüllung/`rule_skip` übertragen (`_carry_extra`), ein Rückgängig.
  (66) Überfüllung: neues Modul `bleed.py` – `file_regions` (Flächen innerhalb der Schneidekontur-Linien der Datei),
  `page_ops(src, index, regions, bleed_mm, pdf, page_res)`: Objekt „an der Kontur“ = Kante ≥ 3 pt (`MIN_EDGE`) innerhalb
  0,5 pt (`TOL`) auf der Schnittlinie und ≥ 95 % der Fläche innen (`INSIDE`); Weiß/Lack/Schneidekontur (`_is_finish`, Farbe
  die die Überfüllung bekäme) ausgenommen; Verlängerung = `buffer(b + TOL, mitre)` ∩ Ring (Region gepuffert − Region), minus
  darüberliegende Objekte (STRtree) und Motive neben der Kontur (ohne seitengroßen Hintergrund und ohne Objekte, die die
  Region > 0,05 pt² überlappen); Farbe = Füllfarbe bzw. Konturfarbe als Füllbefehle (`_fill_rec`, PageObj `frec`/`srec`),
  Muster nicht; Farbräume aus `prepared_page` per `copy_foreign` (Namen direkt, direkte Objekte vorher indirekt) als
  `/PVBl<n>`. Block `/PVbleed BMC q … Q EMC` nach dem Seiteninhalt, vor den verschmolzenen Konturen/Flächen;
  `bleed.strip(pdf)` entfernt ihn für CoCut und Schnittvorschau (`corel.export(..., strip_bleed=True)`, `outline` für CUTS;
  „Überfüllung“ aus der Info gefiltert). `Document.page_bleed` {(Quelle, Seite): mm} in `_state`, `_snap` (6-teilig),
  Rückgängig, Variantenschlüssel von `_apply_rules`, `rewrite_source(..., bleed=)`; `recolor.BLEED_STATS[out]`,
  `Document.bleed_count`, Statuszeile `app._bleed_note`. Feld „Überfüllung“ im Schneidekontur-Dialog (nur bei Abstand 0),
  in „Zuschneiden und skalieren“ (`FitParams.bleed`, `fit_bleed_on`/`fit_bleed`, Teil von `key()`) und „In Einzelobjekte
  zerlegen“ (`splitdlg.cb_bleed/sp_bleed`, `split_objects(..., bleed=)`); Einstellungen `sel_cut_bleed` 2,0, `fit_bleed` 2,0.
  `fitpage.plan`: mit Schneidekontur (`has_cut`, `_bleed_of`) werden Clip und Löschrahmen um die Überfüllung erweitert,
  Media/Crop/Bleed größer, TrimBox = Schnittlinie; `content_box` nimmt `o.core` (Schneidekonturen mit Linienmitte).
  Exakte Kontur ohne Abstand: `objsel.geom_ops(g, fill, smooth=True)` – `_merge_selection` glättet nur bei Kontur mit
  Abstand, `_welded_shapes` ruft `corel.export(..., smooth=False)` (Hausdorff zur Objektkante 0,001 pt); Abstand ohne
  „Ecken abrunden“ = `buffer(join_style="mitre", mitre_limit=4)`. `sel_rules`-Schlüssel jetzt 8-teilig (… Abstand, Löcher,
  Rundung), `_src_sel` liefert (Seite, Funktion, Name, Lab, Abstand, Löcher, Rundung), Rundung Standard True
  (`sel_cut_round`); Häkchen „Ecken abrunden (nur mit Abstand)“.
  (67) Rechtsklick „Schneidekontur bearbeiten (versetzen, Überfüllung) …“ / „Schneidekontur entfernen“
  (`app._cut_targets`, `_edit_cut`, `_cut_dialog(off, holes, bleed, holes_on, edit, note, rnd)`): (a) Objektauswahl-Kontur
  = Schlüssel ändern; (b) Farbregel-Kontur: Treffer über `recolor.rule_cut_shapes`/`Document.color_cuts` (Cache
  `_welded_memo` je Pfad/mtime/Größe/Farben), auf den markierten Seiten in eine Objektauswahl-Zuweisung umgewandelt und die
  Farbregel dort ausgenommen (`Document.rule_skip` {(Quelle, Seite): frozenset(Regelschlüssel)}, `rewrite_source(skip=)`);
  (c) Linien der Datei: `objsel.offset_cut_page` / `fitpage.build_cut_offset` / `Document.offset_cuts` (reine Konturen →
  Pfad ersetzt, Fläche+Kontur → Fläche bleibt, neue Kontur dahinter), `objsel.cut_region`, `is_cut_obj`.
  `Document.set_cut_edits(sel, bleed, skip, progress)`. Tests offscreen: Colandis-Tafeln mit Überfüllung, Zerlegen mit
  2 mm (Trim 400 × 640, Media 402 × 642), CutPath um 3 mm versetzt, Farbregel-Kontur auf markierten Seiten (Design.pdf),
  REA-Wortkontur mit Überfüllung (10 Buchstaben verlängert), Rahmen/Umschalten/Duplizieren/Menüs per GUI. Bekannt (nicht
  geändert): nach `build_*` (versetzen, entfernen, umfärben) fehlt der neuen Einzelseiten-PDF der Output Intent.

- 1.8.32 (22.11.2026, vom Nutzer freigegeben „Freigabe!“, Sammelliste Punkte 68–74; geändert LIESMICH, build.bat
  (hidden-import `primeview.layers`, CRLF), `__init__`, `app.py`, `bleed.py`, `canvas.py`, `corel.py`, `dialogs.py`,
  `document.py`, `fitpage.py`, `icons.py`, `recolor.py`, `render.py`, `settings.py`, `splitdlg.py`; neu `layers.py`).
  (68) Überfüllung exakt: `bleed.page_ops` schreibt mit `geom_ops(..., smooth=False)`, zusätzlich `INNER = 0.3` pt nach
  innen (`o.geom ∩ (Schnittlinie.buffer(0.3) ∩ Region)`), Verlängerungen gleicher Farbe vereinigt (Schlüssel = Farbbefehle).
  REA: weiße Pixel im 0,3-pt-Band außen 10.241 → 0. (69) Form `EDGES`/`ROUND` („Kanten verlängern“ Vorgabe / „rundum“):
  `bleed._edge_ext` – Umrisspunkte auf der Schnittlinie (`shapely.dwithin`), Läufe, Kanten in ihrer Richtung verlängert
  (flacher als `MIN_SIN = 0.26` → senkrecht, Länge ≤ 4 × Reichweite), Viereck ∪ Band, Halbebenen-Beschnitt ∩ Ring; ganz auf
  der Kontur liegende Umrisse rundum. `Document.page_bleed_mode` {(Quelle, Seite): "round"} in `_state`, `_snap` (7-teilig),
  Rückgängig, `_carry_extra`, `set_cut_edits(..., mode=)`; Werte an `rewrite_source` als mm oder (mm, Modus).
  `dialogs.bleed_mode_combo`/`BLEED_MODE_TIP`, Auswahl im Schneidekontur-Dialog (`_cut_dialog(..., bmode)` → 5-Tupel),
  Bearbeiten, FitDialog (`FitParams.bleed_mode`, Teil von `key()`), SplitDialog (`split_objects(..., bleed_mode)`);
  Einstellung `bleed_mode`. (70) Letzte Kontur der Seite weg → `page_bleed`/Modus der Seite gelöscht: `app._no_cuts_left`
  (nur ganz gelöschte Konturlinien zählen), `_bleed_after_removal`; in Zuweisung entfernen, `_edit_cut(remove)`,
  `_delete_cuts` und „Element entfernen“ (`_delete_sel`: zuerst Überfüllung, dann Objekte). (71) `canvas._osel_rect`: von
  außen aufgezogen → PageItem mit der größten Überdeckung. (72) Strg+A (`app.thumbs_select_all`, Fokus in der
  Seitenansicht, Werkzeug Objektauswahl) → `canvas.select_all_objects` (sichtbare Objekte, Teile bei aufgehobener
  Kombination, Wörter ganz, ohne gesperrte/ausgeblendete Ebenen); Fokus in der Miniaturleiste wie bisher.
  (73) Schneidekonturen direkt markieren: `Document.cut_units(si, pi)` (Cache `_cut_cache` mit Schlüssel aus sel_rules der
  Seite, rule_skip, CUT-Farbregeln) – Einheiten je Polygon der Objektauswahl-Kontur (`recolor.sel_cut_shape`, aus
  `_merge_selection` herausgelöst; objs = Elemente, die das Polygon ± 0,6 pt berühren), je Polygon der Farbregel-Kontur
  (`color_cuts`; objs = sichtbare Objekte innerhalb), je Teilpfad bzw. Objekt der Konturlinien der Datei; `line` =
  MultiLineString. `Document.cut_removal(si, pi, ids)` → (sel_rules, rule_skip, Konturlinien der Datei; alle Teile eines
  Objekts = ganzes Objekt; übrige Polygone einer Farbregel bleiben als Zuweisung (Abstand 0, Löcher, rund)).
  `canvas`: `_csel` {uid, ids}, `_cut_hit` (± 3 px, Vorrang vor Objekten), `set_cut_selection(toggle=)` (Umschalt),
  `select_all_cuts`, `clear_cut_selection`, `_draw_csel` (magenta 3 px, Z 12), Signal `cut_selection_changed`; Objekt- und
  Konturauswahl schließen sich aus; `obj_menu_select` liefert "cut". `app`: `_cut_menu` („Schneidekontur entfernen (inkl.
  Überfüllung)“, „Alle Schneidekonturen der Seite“, „Auswahl aufheben“), `_delete_cuts` (Entf über `delete_pages`),
  `_on_cut_selection`, Esc hebt auf. (74) Ebenen: neues Modul `layers.py` – `Builder(pdf)` (je Datei ein OCG je Ebene mit
  `/PVLayer`, Name UTF-16 mit BOM), `wrap` (`/OC /PVL<key> BDC … EMC`), `finalize` (OCGs über Seiten vereinheitlicht,
  /OCProperties OCGs/Order/ON, alle an, fremde Ebenen bleiben; in `Document.write`), `drop` (bei CorelDRAW/CoCut und
  Editor mit Aufbereitung in `corel.export`), `classify(PageObj)`. `rewrite_source`: ergänzte Seiten = `/OC /PVLdruck BDC q
  … Q EMC` + Überfüllung in UEB + je Funktion Weiß/Lack in WEISS/LACK, Schneidekontur in `/PVcut BMC … EMC` (keine Ebene –
  PrintFactory legt sie selbst in „CutContour“). `bleed._is_block`/`strip` erkennen `/OC /PVLueb BDC` und `/PVbleed BMC`.
  Anzeige: `render.PdfOpener` (`hidden`, `soft`, `_layer_patch` je Seite im Speicher: ExtGState `/PVsoft` ca/CA 0,5 nach dem
  `q` des Überfüllungsblocks, bei ausgeblendeter Schnittkontur S → n im `/PVcut`-Block; `_oc` über
  `layer_ui_configs`/`set_layer_ui_config`), `render_pil(..., layers=)` (Weiß/Lack-Schichten nach `hidden` gefiltert),
  `RenderWorker.request(..., layers=)`; Seitenansicht, Miniaturen und Zerlegen-Vorschau mit `doc.view_layers`, Druck ohne
  (volle Ausgabe). `app._build_layers_menu`: Schaltfläche „Ebenen ▾“ (Symbol `layers`, Menü mit QWidgetAction: Druck, Weiß,
  Lack, „Schnittkontur + Überfüllung“ je Auge `eye/eye_off` und Schloss `lock/unlock`, „Alle einblenden, nichts gesperrt“),
  `_on_layers_changed` setzt `doc.view_layers`/`doc.layer_lock` (gilt auch für neu geöffnete Dokumente), Ausblenden →
  `gen += 1` + Neuaufbau; gesperrt/ausgeblendet → `canvas._layer_filter` in Klick, Rahmen, gleiche Farbe, Strg+A,
  Konturtreffer. Grenzen: Ebenen nur auf von PrimeView ergänzten Seiten; Konturlinien der Datei liegen in „Druck“.
  Tests offscreen (REA, Colandis 578 Konturen, Ebenentest2_flach mit Datei-Konturen, Design): Markieren, Umschalt, Strg+A,
  Entfernen mit/ohne Überfüllung, Rückgängig, Alt-Rahmen von außen, Sperren/Ausblenden, geschriebene Ebenen
  Druck/Lack/Überfüllung. Nicht unter Windows getestet.

- 1.8.33 (22.11.2026, vom Nutzer freigegeben „Freigabe“; geändert LIESMICH, `__init__`, `app.py`, `bleed.py`, `dialogs.py`,
  `recolor.py`, `settings.py`, `splitdlg.py`). „Kanten verlängern“ an Ecken der Schneidekontur in beide Richtungen (Anlass
  Colandis-Pfeil-Logo: Winkel oben waagerecht und rechts schräg auf der Kontur, nur rechts verlängert – der ganze Lauf auf
  der Kontur hatte eine gemeinsame Sehnen-Normale, die Halbebenen schnitten den oberen Teil weg). `bleed._edge_ext`: Läufe
  an Richtungswechseln > `CORNER_DEG = 20°` (Segmente ≥ 0,5 pt) in gerade Abschnitte geteilt, je Abschnitt eigene
  Normale; an Teilungspunkten senkrechte Enden, an den Laufenden wie bisher Kantenrichtung; Gehrungskeil an jeder Ecke der
  Kontur mit drei Punkten auf der Linie (`p, p+nA·r, p+(nA+nB)·r/(1+nA·nB), p+nB·r`, nicht bei nA·nB < −0,8);
  Halbebenen über `bleed._half`. „rundum“ entfernt: keine Auswahl mehr in Schneidekontur-Dialog, FitDialog, SplitDialog
  (`bleed_mode_combo`/`BLEED_MODE_TIP` und Einstellung `bleed_mode` entfernt), `rewrite_source` nutzt immer `EDGES`
  (`page_bleed_mode`/`ROUND` bleiben intern, werden nicht mehr gesetzt). Tests: Colandis 3 mm – zweiter Winkel oben,
  rechts und unten mit Gehrungsecke; REA 0 weiße Pixel im 0,3-pt-Band.

- 1.8.34 (23.11.2026, vom Nutzer freigegeben „Freigabe“; geändert LIESMICH, `__init__`, `bleed.py`, `recolor.py`).
  Überfüllung in der ersetzten Spotfarbe (Anlass `REA_TTO_Pfade_spot.pdf`: Farbregel ICC-RGB 0/0,2/0,4 → PANTONE 2955 C,
  die Überfüllung stand weiter im ICC-RGB). `bleed.page_ops(..., recolor=None)`: Callback `recolor(Farbbefehle, Kontur?)`
  je Fläche (Picks tragen `stk` = aus Konturfarbe), None = nicht drucken → keine Überfüllung. `bleed._icc_lookup(pdf)`:
  ICC-Farbräume der aufbereiteten Seite werden auf den Profil-Stream der Quelle gelegt (gleiche Daten → gleiche
  Objektnummer = gleicher Farbschlüssel `("ICC", num, N)`), statt per `copy_foreign` ein neues Objekt anzulegen.
  `recolor.rewrite_source` → `bleed_color(res, cols, stroke)`: Schlüssel aus g/rg/k bzw. cs + sc/scn (`_Res`, Spotfarben
  `spot_key` mit Tonwert), Verwendung "f" bzw. "s" bei Konturobjekten; `hides` → None, `content` → `ensure_spaces` +
  `add_res` + `_spot_ops(…, Tonwert)`; Umbenennungen erfassen kopierte Separationen über `_rename_spots`. Tests mit aus der
  Nutzer-PDF rekonstruierter Quelle (hochgeladene AI-Datei beschädigt): Überfüllung `/PVSpotN` PANTONE 2955 C (6 Objekte),
  Farbe ausgeblendet → keine Überfüllung, nur Kontur ohne Farbregel → Original-ICC-RGB wie bisher.

- 1.8.35 (23.11.2026, mit 1.8.36 freigegeben „Freigabe für 1.8.36“; geändert LIESMICH, `__init__`, `app.py`, `dialogs.py`,
  `outline.py`). Doppelte Konturen in den Umrissen nach der ProofView-Regel (Wunsch: Anzeige/Warnungen in ProofView und
  PrimeView vereinheitlichen). `outline.spot_doubles(objs)`: Konturen in Spotfarben gruppiert – alle Schneide-Spotfarben
  (`is_cut_name`) als EINE Gruppe (CutContour auf CutPath = doppelter Schnitt), andere Spotfarben je Name –,
  `corel.find_overlaps` je Gruppe, Länge `corel.overlap_length_mm`, ab `DOUBLE_MIN_MM = 0.5`; Rückgabe
  [{cut, names, pieces, mm}]. `_collect` füllt damit `layers["double"]` (statt `corel.find_double_contours`; Prozessfarben
  und deckungsgleiche Flächen nicht mehr rot) und `layers["_doubles"]` (cut, names, mm), auch für die Schnittvorschau.
  `double_title(d)`: „Doppelte Schnittkontur „…“ (x mm)“ bzw. „Doppelte Kontur in Spotfarbe „…“ (x mm)“ wie im
  ProofView-Preflight; `DOUBLE_TIP` als Tooltip der Legende. `app._on_outline_shown` nennt die Stellen. CorelDRAW
  „Doppelkonturen kennzeichnen“ unverändert. ProofView 2.1.5 mit derselben Regel (Schnitt-Spotfarben gruppiert, Titel,
  Legende) wartet auf `ProofView_2.1.4.zip` vom Nutzer.

- 1.8.36 (23.11.2026, vom Nutzer freigegeben „Freigabe für 1.8.36“, Sammelliste Punkte 75–78; geändert LIESMICH, build.bat
  (hidden-import `primeview.viewlayers`, CRLF), `__init__`, `app.py`, `dialogs.py`, `fitpage.py`, `outline.py`, `render.py`;
  neu `viewlayers.py`). (75) Ebenen auf jeder Seite (Anlass Testform „Cleverprinting“: Auge „Druck“ ohne Wirkung, weil
  `_oc` ohne PrimeView-OCGs zurückkehrt). `viewlayers.build(src, out, hidden)`: Anzeigekopie ohne die Objekte der
  ausgeblendeten Ebenen – `key_class(key)` ordnet Farbschlüssel aus `recolor` zu (Schneide-Spotfarbe → schnitt,
  Weiß/Lack → weiss/lack, sonst druck), `_Hide` als Menge für `recolor._walk(hide=…)` (INHERIT zählt zu Druck),
  `_split_ueb` lässt `/OC /PVLueb BDC`-Blöcke unangetastet (die schaltet weiter der Optional Content), `_drop_images`
  entfernt bei ausgeblendetem Druck Bilder, Inline-Bilder und `sh`; Seiten und Formen (`inherit=True`).
  `variant(path, hidden)` cacht `ebenen_<hash>.pdf` in `recolor.temp_dir()` je Pfad/mtime/Größe/Ebenen (Fehler → Pfad
  selbst); `render.render_pil` ersetzt den Pfad bei ausgeblendeten Ebenen. Test REA mit Überfüllung: Druck aus → Kontur
  und Überfüllung bleiben, Druck + Schnitt aus → leere Seite. (76) `app._cut_dialog`: Abstand −20 … 100 mm auch beim
  Anlegen, `sel_cut_mm` immer gespeichert, Überfüllung bei negativem Abstand gesperrt; `_shrink_note(si, pi, items, off,
  holes, rnd)` hängt „n Teil(e) zu klein, entfallen“ bzw. zerfallene Teile an die Meldung; `fitpage.plan` erweitert das
  Motiv nicht um Konturen mit negativem Abstand. (77) `outline.MODES` ohne `CUT_OVER` (Konstante bleibt intern),
  FINISH heißt „Lack / Weiß / Schnittkontur“ (Menü, Tooltip, Statuszeile, Hilfe). (78) `FitDialog`: Schaltfläche
  „Zurücksetzen“ → `reset_defaults()` mit den Vorgaben aus `Settings()` (Zuschneiden an, Hintergrund ignorieren an,
  unverändert, Ränder 0 „alle gleich“, weißer Rand aus, Ausgangsformat/Einpassen/Mitte, Überfüllung aus 2 mm);
  gespeichert erst mit „Anwenden“. Offscreen getestet, nicht unter Windows.

- 1.8.37 (24.11.2026, vom Nutzer freigegeben „Freigabe für 1.8.37“, Sammelliste Punkte 79–81; geändert LIESMICH, build.bat
  (hidden-import `primeview.imagedoc`, CRLF), installer.iss, `__init__`, `app.py`, `bleed.py`, `canvas.py`, `dialogs.py`,
  `document.py`, `fitpage.py`, `objsel.py`, `recolor.py`, `settings.py`, `splitdlg.py`, `svgdoc.py`, `thumbs.py`; neu
  `imagedoc.py`). (79) `canvas.PageItem.set_outline(..., only="finish")` zeichnet auch die Ebene „double“;
  `app._on_outline_shown` hängt bei FINISH `outline.double_title` je Stelle an („– rot markiert“). (81) Bilder öffnen:
  `imagedoc.py` (Kopie aus ProofView 2.0.23, angepasst): `convert(path, ppi)` → `ImgResult(pdf, entries)` in
  `%TEMP%\PrimeView\Bilder\<hash>\<Name>.pdf` (Cache je Pfad/mtime/Größe/ppi, `cleanup` > 3 Tage, 5 s nach Start); JPEG
  unverändert (DCTDecode, Adobe-CMYK `/Decode [1 0 …]`), sonst Flate, ICC nur passend zum Farbraum, Alpha als SMask,
  16-Bit-Grau, Lab mit Decode; mehrseitige TIFFs je Seite eine Seite (`read_entries`); EXIF-Drehung 3/6/8 → `/Rotate`,
  gespiegelte nur gemeldet; TrimBox = MediaBox. `svgdoc.OPEN_EXT`/`FILE_FILTER` um .jpg/.jpeg/.jpe/.png/.tif/.tiff,
  `canvas`/`thumbs` Drop über `_open_ext()`, `app.open_file`/`_insert_files` → `_convert_image`, Statuszeile
  `ImgResult.message()`. Einstellung `image_ppi` 120 (Einstellungsdialog „Bilder öffnen mit … ppi“). installer.iss Aufgabe
  `imgopenwith` (ProgId `PrimeView.Image`, Standard aus). (80) Überfüllung für Bilder: `objsel.PageObj.xname` + `ctm` für
  Bild-XObjects; `bleed.page_ops(..., img_mode, counts)`: Bilder an der Kontur (gleiche Erkennung) → `_image_ext`:
  Ext-Fläche per inverser CTM in Pixelkoordinaten, `np.pad` (edge bzw. symmetric) nur so weit nötig, Pixel außerhalb der
  Ext-Fläche (+2 px, `MaxFilter(5)`) genullt, neues Flate-Bild mit kopiertem Farbraum (`_copy_space`: ICC über
  `_icc_lookup`), /Decode, /Interpolate, /Intent, /Mask, SMask erweitert; `q Clip cm /PVBlImg<n> Do Q` vor der
  Vektor-Überfüllung; `_image_pixels` (Flate/LZW/… roh, DCT über Pillow, Adobe-CMYK zurück invertiert); nicht: Inline-Bilder,
  ImageMask, Stencil-Maske, BPC ≠ 8, JPX/CCITT/JBIG2, > 150 MP. `counts["bounds"]` → `recolor.BLEED_OUT`,
  `Document.bleed_outside` (Hinweis in `app._bleed_note`: Überfüllung ragt über die Seite → „Zuschneiden und skalieren“ mit
  Überfüllung); `recolor.BLEED_IMG`/`Document.bleed_img_count` („davon n Bild(er)“). Bildverfahren je Seite in
  `page_bleed_mode` = "mirror" (vorher ungenutzt „round“), Wert an `rewrite_source` als (mm, "mirror");
  `dialogs.img_bleed_combo`/`IMG_BLEED_TIP` im Schneidekontur-Dialog (5. Rückgabewert), FitDialog (`cb_img`,
  `FitParams.bleed_mode`), SplitDialog (`bleed_mode()`); Einstellung `img_bleed` ("edges"). Tests offscreen: RGB-Flate,
  CMYK-JPEG (Adobe), PNG mit Alpha, JPEG mit ICC; Kanten/Spiegeln; Bild geöffnet + Kontur + Zuschneiden mit Überfüllung
  (Media wächst). Nicht unter Windows getestet.

- 1.8.38 (26.11.2026, vom Nutzer freigegeben „Dann ist 1.8.38 hiermit freigegeben“, Sammelliste Punkte 82–86 und Fix 88;
  geändert LIESMICH, build.bat (hidden-import `primeview.cutshape`, CRLF), `__init__`, `app.py`, `bleed.py`, `canvas.py`,
  `dialogs.py`, `document.py`, `fitpage.py`, `recolor.py`, `recolor_dialog.py`, `settings.py`; neu `cutshape.py`).
  (82) Schneidekontur als Rechteck/Vieleck: `sel_rules`-Schlüssel optional 9-teilig – 9. Element = Formkennung, die Form
  steht in `Document.sel_shape` (cutshape-Beschreibung; `cutshape.SHAPE_ONLY = frozenset({-1})` = Zuweisung ohne Objekte).
  `cutshape.py`: `to_desc`/`poly_desc`/`kind_of`/`geom`/`points`/`merge`/`without`/`move`, `corner_points` (Eckpunkte der
  Objekte zum Einrasten, `CORNER_DEG` 20°, `SNAP_PX` 8), `bbox_rect`, `cut_objects` (angeschnittene Objekte → Hinweis).
  Schneidekontur-Dialog „Form: Objektkontur | Rechteck“ + „Danach Punkte bearbeiten“ (Einstellungen `sel_cut_form`,
  `sel_cut_points`); Punkteditor in `canvas` (`start_poly_edit`, `_poly_press/_move/_snap/_remove`, `finish_poly`,
  `end_poly_edit`, Signal `poly_finished`; Alt = frei, Kante ziehen = Punkt einfügen, Doppelklick/Rechtsklick/Entf =
  entfernen, mindestens 3, Enter/Esc an den Editor geleitet); `app._start_poly`, `_on_poly_finished`, `_edit_points`,
  `_editable_shape`, Rechtsklick „Punkte der Schneidekontur bearbeiten …“. (83) „In PrimeView-Schneidekontur umwandeln“
  (`app._convert_file_cuts`, `_unit_targets`): geschlossene Linien der Datei → Zuweisung mit Form in derselben Spotfarbe,
  Linie entfernt, ein Rückgängig-Schritt; offene bleiben (Statuszeile). (84) `_cut_extra_actions`: Menü der direkt
  markierten Kontur mit „Schneidekontur bearbeiten (versetzen, Überfüllung) …“. (85) „Farben ersetzen“ mit
  Schneide-Spotfarbe für Konturfarben: `recolor.conv_rules`/`scol_matches`/`conv_shapes`, `Document.conv_keys`/
  `is_conv_key`/`convert_file_cuts`; geschlossene Konturen → PrimeView-Konturen, offene umgefärbt; ✂ vor der Spotfarbe im
  Dialog; `color_cuts`/`_cut_targets` prüfen auch conv-Regeln, Cache-Schlüssel von `cut_units` mit s/a-Regeln.
  (86) Schneidekontur als Bezug: `fitpage.cut_contours(doc, ref)` → [(Geometrie, Abstand mm, Löcher, Rundung)] für alle
  Konturarten, `contour_area`, `_absorbed`, `_filled`, `_cut_union`, `shown_free`; `content_box(absorb=)` lässt von einer
  Kontur umschlossene Objekte weg, `plan` misst mit Konturen über `motif_rect` (Breite/Höhe iteriert), Überfüllung liegt
  bei „Weißen Rand hinzufügen“ im Rand; `find_objects`: je Kontur ein Rahmen samt Inhalt, nicht auf die Seite begrenzt
  (Seite wächst, dort weiß). (88) Fix Überfüllung „Kanten verlängern“ bei Kontur neben der Objektecke (Colandis CutPath
  0,9 pt): `bleed._outward` prüft beidseitig mit TOL+0,3, Reichweite b + 3·TOL, Gehrungskeil auch an Konturecken bis 2 pt
  neben der Objektecke, Spalt Objektkante ↔ Kontur aus Vierecken/Keilen ∩ `region_b.buffer(TOL+0,3)` ∩ Region gefüllt.
  Tests offscreen (GUI-Test Punkteditor, Colandis 72 dpi: nur die Logos verbessert, plan/find_objects echter Dateien
  unverändert, Kontur über den Seitenrand → Seite 200 mm exakt). Nicht unter Windows getestet. Erkenntnis: PrintFactory
  Layout erkennt Schneidekonturen nur am Spotfarbnamen (CutPath ja, CutContour nein), der Editor über seine eigene Liste
  „Spot to Cut Tool mappings“ → Punkt 89.

- 1.8.39–1.8.42 (26.11.2026, mit 1.8.42 freigegeben „Freigabe für 1.8.42“; nächster Bau wird 1.9.0). Geändert gegenüber
  1.8.38: LIESMICH, `__init__`, `app.py`, `bleed.py`, `canvas.py`, `corel.py`, `cutprep.py`, `dialogs.py`, `document.py`,
  `fitpage.py`, `objsel.py`, `recolor.py`, `recolor_dialog.py`, `render.py`, `settings.py` (build.bat, installer.iss,
  `pf_style.py`, `spotlib.py` unverändert).
  1.8.39 (Sammelliste 87, 89, 90): (87) Hervorhebung der Schneidekonturen als Overlay: `CutLineWorker` (QThread),
  `PageItem.set_cutlines`, `canvas._want_cutlines`/`refresh_cutlines`, Häkchen im Ebenen-Menü, Einstellung `cut_highlight`.
  (89) Vorgabe-Spotfarbe CutPath: `recolor.SHAPE_DEFAULT[CUT] = ("CutPath", CUT_LAB)`, `set_cut_default`/`cut_default`,
  `file_cut_spots(path)`; Einstellungen `cut_spot`, `cut_ask`, `cut_map`; `dialogs.ForeignCutDialog`/`CutMapDialog`,
  `app._check_foreign_cuts` (fremde Schneide-Spotfarbe → Farbregel auf CutPath), `_count_open_cuts`. (90) Verläufe in der
  Aufbereitung: `corel._weld_collect` reicht `sh` und Shading-Muster als `shade`-Objekte durch, `cutprep` zählt
  `st["shades"]`.
  1.8.40 (91, 92): (91) Objektauswahl nach den Farbregeln: `objsel.set_view_rules(path, fill_off, stroke_off)`
  (`Document._sync_view_rules` in `_apply_rules`/`__init__`), `page_objects(path, index, raw=False)` liefert die Ansicht
  über `_rule_view` (`PageObj.fgeom`/`sgeom`; ausgeblendete Kontur-/Flächenteile zählen nicht); `conv_shapes` und
  `fitpage.has_cut` mit `raw=True`. (92) Einstellungen je Schneidekontur: `sel_rules`-Schlüssel (si, pi, use, name, lab, off,
  holes, rnd, [Formkennung|None], [Überfüllung (mm, Bildmodus)|None], [combo]); `recolor.cut_bleed_of`/`with_cut_bleed`
  (behält `k[10:]`); `Document._src_sel` gibt `r[2:]` weiter; `_merge_selection`: SEL-Ziel mit eigener Überfüllung =
  eigenes Objekt; `rewrite_source` gruppiert die Regionen nach (mm, Bildmodus), `bleed.page_ops(..., forbid=)` je Gruppe
  (übrige Regionen + Nahzonenband – im Spalt zwischen zwei Konturen gilt die kleinere Überfüllung); `_own_bleed_pages`;
  `Document._strip_own_bleed` für Zuschneiden/Zerlegen mit Überfüllungs-Häkchen. Bearbeiten je Kontur:
  `app._edit_cut_units`/`_edit_cut_sel`/`_unit_vals`/`_units_text` (Linien der Datei vorher über `convert_file_cuts`,
  `Document.squash_undo(n_before)` = ein Rückgängig-Schritt; abweichende Werte → Bearbeiten-Dialog).
  1.8.41 (93–95): (93) Konturen pixelgenau: `canvas.PixelLineItem` (ganze Gerätepixel, ohne Antialiasing; Linie 2 px,
  Halo 4 px, Konturauswahl 4 px). (94) `canvas._cut_rect`: Rahmen markiert Schneidekonturen, wenn schon Konturen markiert
  sind (automatische Umschaltung statt Sperren der Druckebene). (95) Schneidekonturen kombinieren (Strg+L/K, Varianten
  „Verschmelzen“ und „Als Einheit“): `app._combine_cuts`/`_uncombine_cuts`/`_cut_canvas`, `recolor.cut_combo_of`/
  `with_cut_combo`, `Document.cut_units` liefert für kombinierte Schlüssel eine Einheit mit `combo: True`.
  1.8.42 (96, 97): (96) Anzeige ohne TrueType-Hinting (MuPDF zeichnete „i“ bei 152 pt 2 % breiter als objsel/Poppler):
  `render.unhint_fonts(doc)`/`_unhinted(data)` entfernen fpgm/prep/cvt aus FontFile2/OpenType-Schriften der geöffneten
  Dokumente (`PdfOpener.get`, Cache, bis 4 MB); Datei unverändert. (97) Überfüllung für Verläufe: `objsel` merkt bei `sh`
  Namen und CTM (`xname`/`ctm`); `bleed._shade_ext`: Typ 2/3 als Kopie mit Extend [true true] ohne BBox, auf die
  Verlängerung beschnitten; andere Typen bei `SHADE_DPI = 300` im Farbraum des Verlaufs gerastert (äußere 2 px
  verworfen) und wie Bilder (`_image_ext`) verlängert.
  Tests offscreen: Lückenregel 4/2 mm → 2 mm im Spalt, Kombinieren/Aufheben/Rückgängig, Verlauf 3 mm nahtlos
  (print_bearbeitet), Unhinting 102,5 → 100,2 pt, Regressionen (tg_b, tg92, tg95, Colandis-Aufbereitung). Offen auf der
  Sammelliste: Punkt 98.

- 1.9.0 (26.11.2026, vom Nutzer freigegeben „Freigabe!“, Sammelliste Punkte 98–101; geändert LIESMICH, build.bat
  (hidden-import `primeview.upscale`, `primeview.upscaledlg`, CRLF), `__init__`, `app.py`, `canvas.py`, `dialogs.py`,
  `document.py`, `fitpage.py`, `objsel.py`, `recolor.py`, `settings.py`, `splitdlg.py`; neu `upscale.py`, `upscaledlg.py`;
  `pf_style.py`, `spotlib.py`, installer.iss unverändert).
  (98) „In Einzelobjekte zerlegen“ mit innen liegenden Schneidekonturen: `fitpage.find_objects(doc, ref, gap_mm,
  ignore_bg, inner_cuts=False)` mit `_bbox`, `_area`, `_inside(r, h, share=0.9)`; Zuordnungsregel: Objekt gehört zur
  Kontur, wenn es absorbiert ist und ≥ 50 % seiner Fläche innen liegen bzw. seine Fläche ≤ der Konturfläche ist.
  `splitdlg`: Beschriftungen außerhalb der Rahmen, Häkchen `cb_inner` in eigener Zeile, `_key()`, Einstellung
  `split_inner`. Bekannt: beim Behalten innerer Konturen wird die Überfüllung der Kontur nicht vergrößert.
  (99) Schneidekontur-Gruppen: `sel_rules`-Schlüssel 12-teilig (si, pi, use, name, lab, off, holes, rnd, Formkennung,
  Überfüllung, combo, Gruppe); Formkennung (k[8]) nur bei Form-Schlüsseln (`set_cut_edits` verwirft sonst Schlüssel mit
  Kennung), Gruppen-Id (k[11]) nur mit combo. Ziel `(("SELG", Name, gid), ())`, verschweißter Eintrag (ops, 1, G,
  Mitglieder [(g, off, own)]), Überfüllung je Mitglied mit off == 0. `recolor.cut_group_of`/`with_cut_group`,
  `with_cut_combo` behält die Gruppe, Gruppen in `_merge_selection`, SELG in Überfüllung und `_own_bleed_pages`, SELG im
  einfachen Zusammenführen übersprungen. `Document.cut_units(si, pi, members=False)`/`_cut_units_all` mit Gruppen- und
  Mitglieds-Einheiten, `cut_removal` mit Mitgliedern. `canvas._cut_units(it, members)`, `cut_member_pick`, gestrichelte
  Konturauswahl (`PixelLineItem(dash=)`), Strg+Klick wählt ein Mitglied. `app`: `_expand_groups`, `_unit_spot`,
  `_group_cuts`, Rückfrage (QMessageBox) in `_combine_cuts`, Mitglieds-Aktionen im Konturmenü, Aufheben mit Schlüsseln/
  Mitgliedern, Gruppe bleibt in `_edit_cut_units`; mehrere Schritte über `squash_undo` = ein Rückgängig-Schritt.
  (100) Doppelte umgewandelte Konturen: `Document.dedup_conv_cuts(names, lab=None, progress=None)`, Aufruf in
  `app._check_foreign_cuts`, `ForeignCutDialog(dedup=)` mit `dedup()`, Einstellung `cut_dedup`.
  (101) „Bild hochrechnen …“ (Rechtsklick bei Bildern unter der Ziel-Auflösung, `app._low_res`, `_upscale_sel`):
  `upscale.py` (`find_esrgan`, `available_models`, `Info`, `read_pixels`, `effective_ppi`, `target_size`,
  `resize_classic` = Lanczos + Schärfen mit eigenem Box-Blur `_blur`, `_run`, `upscale_array`, `write_image`,
  `process_xobject`, `preview_crop`, `Cancelled`); KI über Real-ESRGAN ncnn-vulkan (`-i -o -n Modell -s 4 -f png
  [-t Kachel] -m models`, Fortschritt aus stderr, unter Windows CREATE_NO_WINDOW), danach klassisch auf die Zielgröße;
  CMYK als zwei Bilder (C/M/Y und K), Lab/16 Bit klassisch; Farbraum, Profil, SMask bleiben; JPEG wieder als JPEG
  (Qualität 95) oder verlustfrei, CMYK-JPEG immer verlustfrei. `upscaledlg.UpscaleDialog` (Bildliste, Ziel-ppi,
  Verfahren, Modell, Schärfen, JPEG, Vorschau 100 % vorher/nachher). `Document.upscale_images(ref, idxs, fn, progress)`
  mit Rückgängig; `objsel.PageObj.px` (Pixelmaß bei Bild-Do). Einstellungen `esrgan_exe`, `up_ppi`, `up_method`,
  `up_model`, `up_sharpen`, `up_jpeg`, `up_tile`, `low_ppi` (Einstellungsdialog: Real-ESRGAN-Programm, Grenze
  „niedrige Auflösung“). Real-ESRGAN vom Nutzer unter Windows getestet (Intel Arc 130V, `C:\Tools\Real-ESRGAN`; Lauf
  dauert, 100-MB-PNG).
  Bau-Hinweis: der erste 1.9.0-Build hieß Setup_0.0.0 und startete nicht (AttributeError `__version__`), weil
  `__init__.py` beim Schreiben geleert worden war – aus 1.8.42 wiederhergestellt, ZIP neu ausgeliefert.
  Offscreen getestet (Dokumente ohne Gruppen ausgabegleich zu 1.8.42, Colandis 8 Objekte); unter Windows noch nicht
  getestet: Strg+Klick auf Mitglieder, Kombinieren-Rückfrage.

- 1.9.1 (27.11.2026, vom Nutzer freigegeben „OK, la…“ (gelesen als „läuft“); geändert LIESMICH, `__init__`, `app.py`, `upscale.py`).
  Fix „Bild hochrechnen“ mit Real-ESRGAN: Abbruch bei ca. 88 % (Screenshot Schmetterling, Ziel 12960 × 9720 px).
  Ursache: Real-ESRGAN rechnet immer 4× – das Zwischen-PNG überschritt Pillows Grenze „Decompression Bomb“
  (> 2 × `MAX_IMAGE_PIXELS` = 179 MP → `DecompressionBombError` in `_run`); der Fehler landete als „übersprungen“ nur
  kurz in der Statuszeile. Die 88 % sind die letzte Kachelmeldung (Real-ESRGAN meldet den Anteil zu Beginn jeder Kachel,
  danach rechnet es die letzte Kachel und schreibt das PNG). `upscale._pil()` setzt `Image.MAX_IMAGE_PIXELS = None`
  (alle Pillow-Importe in `upscale.py`), `app.py` setzt es beim Start global (auch Bild-Überfüllung, Bilder öffnen).
  `_run`: nach > 3 s ohne neue Prozentmeldung „Real-ESRGAN arbeitet (n s)“, danach „Ergebnis der KI einlesen“
  (RGB-PNG ohne `convert`-Kopie); `process_xobject`: „Transparenz“, „Bild schreiben“. `_upscale_sel`: kein Bild
  hochgerechnet → QMessageBox mit den Gründen. Test mit Schein-Real-ESRGAN (4000 × 3000 → Zwischenbild 192 MP, Ziel
  12960 × 9720): 1.9.0 bricht mit `DecompressionBombError` ab, 1.9.1 läuft in ca. 17 s durch.

- 1.9.2/1.9.3 (27.11.2026, mit 1.9.3 freigegeben „Freigabe für 1.9.3“; geändert gegenüber 1.9.1: LIESMICH, `__init__`,
  `app.py`, `canvas.py`, `dialogs.py`, `upscale.py`).
  1.9.2 Real-ESRGAN mit Grafikfehlern (Intel UHD 770: „vkQueueSubmit failed -4“ = Gerät verloren, restliche Kacheln
  schwarz, Rückgabewert trotzdem 0 → CMYK weiß, RGB schwarz). `upscale.GpuFailed`, `GPU_ERRORS` (vkqueuesubmit/
  vkwaitforfences/vkallocatememory/vkcreate/device lost/vk_error/out of device memory), `_gpu_error(line)`: `_run` beendet
  den Prozess bei solchen Zeilen und prüft das Ergebnis mit `_empty_result(src, out)` (Anteil Nullpixel > Anteil dunkler
  Quellpixel + 0,03 oder ein Achtel-Band +0,25). `TILES = (128, 64, 32)`, `TILE_CHOICES = (0, 400, 200, 128, 64, 32)`,
  `_tiles(tile)`, `_run_retry` → (Ergebnis, Kachel, Hinweis „Kachel n (nach Grafikfehler verkleinert)“); scheitert auch
  32, RuntimeError mit Empfehlung „Klassisch“. CMYK: K-Lauf mit der für C/M/Y gefundenen Kachel. `LAST_TILE` →
  `app._remember_tile` speichert die gefundene Kachel in `settings.up_tile`; Vorschau und Lauf lesen `up_tile` frisch.
  Einstellungsdialog: Zeile „Real-ESRGAN Kachel“ (`up_tile`, automatisch/400/200/128/64/32). Vom Nutzer bestätigt:
  mit -t 128/64 läuft es durch (mehrere Minuten).
  1.9.3 Strg+Klick-Einzelkontur (Punkt 99): `canvas.obj_menu_select` behält die Mitglieds-Auswahl beim Rechtsklick
  (`_member_of_sel`); `cut_member_pick` meldet in der Statuszeile („keine Schneidekontur unter dem Zeiger“ / „nur in
  Kombinationen aus „Werte behalten und nur verschmelzen““, `_hint`); `_draw_csel` zeichnet einzelne Mitglieder
  gestrichelt mit weißer 6-px-Unterlage (Z 12/12,5), `PixelLineItem` Strichelung FlatCap [2, 1,5];
  `app._on_cut_selection` nennt „n einzelne Kontur(en) aus einer Kombination (gestrichelt)“. Wird mit Punkt 102
  (Gruppieren) teilweise ersetzt.

- 1.9.4/1.9.5 (27.11.2026, mit 1.9.5 freigegeben „Freigabe für 1.9.5“; geändert gegenüber 1.9.3: LIESMICH, `__init__`,
  `build.bat`, `app.py`, `bleed.py`, `canvas.py`, `corel.py`, `dialogs.py`, `document.py`, `layers.py`, `recolor.py`,
  `render.py`; neu `groups.py`, `cutlayer.py`).
  1.9.4 Punkt 102 Gruppieren: `groups.py`, Gruppen in `sel_split` als 4./5. Element (Objektgruppen; Konturgruppen mit
  Punktkennzeichen `cut_sig`); Strg+G/Strg+U, „Alle Gruppierungen aufheben“, Klick = äußerste Gruppe, Strg+Klick =
  Element, Auswahlrahmen nur ganze Gruppen, Wörter als Gruppen; Strg+Klick in Strg+L-Kombinationen entfällt.
  1.9.4 Punkt 103 Schneidelinien in eigener Ebene: `cutlayer.py` – Schneidelinien der Datei im Inhalt „nicht drucken“
  (Kontur), exakte Kopie obenauf; Ebene „Schnittkontur + Überfüllung“ = OCG-Schlüssel `ueb`; Überfüllung `/PVbleed`
  über Druck und unter Weiß/Lack (Abweichung von 103 (b): sonst stanzt die nicht überdruckende Überfüllung Weiß/Lack
  aus), Schneidekonturen `/PVcut` als zweiter Block ganz oben; `bleed.strip` entfernt nur `/PVbleed`; CorelDRAW ohne
  Neuaufbau behält die Ebenen (`corel.clean_structure(keep_layers)`); `Document.write` wendet das auch ohne Änderungen
  an, wenn die Quelle Schneide-Spotfarben enthält (`_has_file_cuts`). Build: Hidden-Imports `groups`, `cutlayer`.
  1.9.5 Fix Überfüllung an Kerben (GCDT_bleed.pdf): `bleed._notches(region)` (Ecken < 140°, Winkelhalbierende nach
  außen, Nachbarn ≥ 0,8 pt, Häufung 1,5 pt); `_edge_ext`: Enden der Teilläufe innerhalb 2,0 pt einer Kerbe enden an
  der Winkelhalbierenden (Länge min(reach/sin(halb), 4·reach), `NOTCH_DEG = 40`); Halbebenen-Schnitt je Ende nur,
  wenn kein Laufpunkt um mehr als TOL+0,3 auf der falschen Seite liegt (Bögen breiter als ihre Basis). GCDT: fehlende
  Fläche 253 pt² → 0,5 pt²; Vergleich über ~40 Dateien unverändert außer MRZ (−23 pt² Fläche, gleiche Abdeckung).

- 1.9.6 (28.11.2026, vom Nutzer freigegeben „Freigabe für 1.9.6“, Sammelliste Punkte 104–111; geändert gegenüber 1.9.5:
  LIESMICH, build.bat (hidden-import `primeview.imgedit`, `primeview.imgeditdlg`, `PIL.ImageCms`, CRLF), `__init__`,
  `app.py`, `bleed.py`, `canvas.py`, `dialogs.py`, `document.py`, `objsel.py`, `settings.py`, `svgdoc.py`, `thumbs.py`,
  `upscale.py`, `upscaledlg.py`; neu `imgedit.py`, `imgeditdlg.py`; `pf_style.py`, `spotlib.py`, installer.iss unverändert).
  Gemeinsamer Weg für Bildbearbeitung: `Document.edit_images(ref, idxs, fn, prefix, progress, after)` – neue Seitenfassung
  mit geänderten Bild-XObjects (gleiche Lage/Größe, Objektnummern und Zuweisungen bleiben), ein Rückgängig-Schritt über
  `_adopt`; fn(XObject, pdf, Objekt, n, Anzahl), Rückgabe (umgerechnet, {Grund: Anzahl}, Hinweise, Objekte, neue Quelle);
  `upscale_images` ist ein Wrapper darum.
  (104) „Schneidekontur aus Bildumriss …“ (Rechtsklick auf ein Bild bzw. Form „Bildumriss“ im Schneidekontur-Dialog,
  `app._contour_sel`, `_cut_dialog(..., img_on)`, `_assign_apply(..., img=True)`): `imgedit.marching_rings` (Marching
  Squares in numpy auf der Alpha-Maske, Schwelle `cut_img_thr`), Tiefe/Löcher über STRtree, Inseln/Löcher unter
  `cut_img_min` verworfen, Glätten mit `cutprep.fit_ring` (`cut_img_smooth`) und fein abgetastet, mit der Bild-CTM auf die
  Seite → Form-Kontur (cutshape „area“): Abstand, Ecken, Punkte, Überfüllung, Gruppen wie andere Form-Konturen. Ohne
  Transparenz Hinweis „erst freistellen“.
  (105) „Farbe anpassen …“ (`app._adjust_sel`, `imgeditdlg`): Helligkeit, Kontrast, Sättigung, nicht zerstörend –
  `Document.img_adjust` {(Quelle, Seite, Objekt): ((H, K, S), (Pfad, Seite, Bildkennung))}; gerechnet wird immer vom
  Ausgangsbild über `imgedit.apply_adjust` (BaseCache), 0/0/0 stellt die Originaldaten exakt wieder her (`_plain()` kopiert
  Filter/DecodeParms ohne Bindung an die Quelldatei). RGB/Grau direkt, Sättigung über Lab/LCh, CMYK über Lab mit Bildprofil
  bzw. ISO Coated v2 (LittleCMS über `PIL.ImageCms`, Hinweis Schwarzaufbau), Lab direkt, Separation/DeviceN nur Tonwert.
  Übertragung bei Seitenumbau über `_remap_adjust` (in `_adopt`, `split_objects`, `duplicate`); `_snap` jetzt 9-teilig
  (undo/redo entpacken `img_adjust`). Abweichung von 105: die Anpassung wird in die Seitenfassung eingerechnet (nicht erst
  beim Schreiben); nach „Bild hochrechnen“ ist sie fest (Einträge verworfen).
  (106) „Bild freistellen …“ Verfahren „einfarbiger Hintergrund“ (`app._cutout_sel`): `imgedit.border_components`
  (Lauflängen-Verknüpfung über die Zeilen vom Bildrand aus), Toleranz `flood_tol` gegen den Median der Randpixel, Kante
  weich (`flood_soft`, `upscale._blur`), Ergebnis per `set_smask` – eine vorhandene SMask wird ersetzt (Abweichung:
  nicht kombiniert). Optional gleich Schneidekontur (`cutout_contour`).
  (107) Verfahren „KI (rembg)“: `rembg i -m <Modell> -om ein.png aus.png`, Bild für rembg höchstens 3000 px (RGB nur für
  die Maske, Pixel bleiben CMYK), Fortschritt als Zeit, Abbrechen; Einstellungen `rembg_exe`, `rembg_model`,
  `cutout_method`; Einstellungszeile „rembg (Freistellen)“.
  (108) Hochrechnen-Dialog: Übersicht des Bildes mit Rahmen des Vorschauausschnitts (`upscaledlg.CropPicker`, Klicken/
  Ziehen), `upscale.preview_crop(..., center=)`, `UpscaleDialog(..., thumb=)`; Fix: Übersicht blieb leer, weil `_fill()` das
  erste Bild vor dem Verbinden von currentItemChanged wählte → `QTimer.singleShot(0, self._show_thumb)`, Laden mit
  Wartecursor.
  (109) Rahmen in Gruppen: ist ein einzelnes Element einer Gruppe markiert (Strg+Klick), wählt der Rahmen einzelne
  Konturen bzw. Objekte (`canvas._cut_member_mode`/`_obj_member_mode`).
  (110) Bildinfos in der Statuszeile bei genau einem markierten Bild (`objsel.image_info` → `PageObj.imginfo`,
  `app._image_status`): Pixel, Farbraum mit Profil, Bit, JPEG, freigestellt, effektive ppi, Größe in mm.
  (111) Dateien nach Inhalt erkennen (`svgdoc.sniff`/`kind_of`/`is_openable`): PDF/AI, PNG, JPEG, TIFF, SVG/SVGZ,
  PostScript-AI; Öffnen, Einfügen, Ziehen & Ablegen, Befehlszeile; Filter „Alle Dateien (*.* *)“; Meldung „Dateiformat
  nicht erkannt“.
  Dazu Überfüllung für Bilder mit Bildumriss-Kontur (`bleed.py`): `alpha_geom` (gemerkt), `at_contour`, Kandidaten
  `alpha_cand` (Fläche rundum gepuffert), `_image_ext(..., grow)` mit `_grow_colors` (Farben über die 8er-Nachbarschaft
  nach außen wachsen lassen, flache Indizes, Quelle 2 px eingezogen gegen Saum-Pixel), MaxFilter(5) durch numpy-Erweiterung
  ersetzt (Ergebnis identisch; 34 MP 5,5 → 4,1 s). Offscreen getestet (CMYK mit FOGRA39L; unter Windows wird ISO Coated v2
  erwartet), nicht unter Windows getestet.

- 1.9.7/1.9.8 (28.11.2026, mit 1.9.8 freigegeben „Freigabe für 1.9.8“, Sammelliste Punkte 112–116; geändert gegenüber
  1.9.6: LIESMICH, `__init__`, `app.py`, `dialogs.py`, `document.py`, `imgedit.py`, `imgeditdlg.py`, `settings.py`,
  `upscale.py`, `upscaledlg.py`; build.bat, installer.iss, `pf_style.py`, `spotlib.py` unverändert).
  1.9.7 (112) Tonwertkorrektur in „Farbe anpassen“: Anpassungswerte `imgedit.norm_vals` → (Helligkeit, Kontrast,
  Sättigung, Tonwert[, Körnung]); Tonwert = Tupel (Kanal, ib, iw, Gamma, ob, ow, Kurvenpunkte) nur für nicht neutrale
  Kanäle, Kanal `ALL` („Gesamt“) oder Index; alte 3er-Tupel gültig (`tone_dict`, `_norm_spec`, `spec_neutral`,
  `is_neutral`, `describe_vals`). Werte als Helligkeit 0–255 (CMYK/Spotfarben = 1 − Farbauftrag), LUT 4096
  (`levels_map`, `tone_lut`, monotone Interpolation `_pchip`). Reihenfolge Einzelkanäle → Gesamt → H/K → S; CMYK nur
  über Lab, wenn Gesamt oder H/K/S gesetzt (sonst bleibt reines K). `channel_names` (DeviceN-/Separation-Namen über
  `info_of` → `chan_names`), `histogram`, `auto_levels` (0,1 %), `pipette` (RGB Schwarz/Weiß je Kanal, Grau per Gamma;
  CMYK Schwarz/Weiß auf Gesamt, Grau über das Profil Lab a = b = 0; Grau/Lab/Spot ohne Graupunkt). Fix aus 1.9.6:
  Pillows LAB-Modus speichert a/b als int8 – Sättigung CMYK über Lab rechnete um 128 statt 0 (Farbverschiebung).
  `imgeditdlg`: `ClickImage` (Pipettenklick in Bildkoordinaten), `LevelsWidget` (Histogramm, fünf Dreiecksregler),
  `CurveWidget` (Punkte ziehen/einfügen, Doppel-/Rechtsklick entfernt), `AdjustDialog(..., prep=)` mit Kanalauswahl,
  Zahlenfeldern, Auto, Pipetten, „Kanal zurücksetzen“, „Alles zurücksetzen“. `Document.adjust_images` speichert
  `norm_vals`. (113) Statuszeile bei beschnittenen Bildern: `app._visible_part(o)` (PageObj.geom gegen
  `objsel._quad(ctm)`, beschnitten ab 0,5 % Flächenunterschied, inverse CTM über `objsel._inv`) → „sichtbar W × H px
  (von …)“, „sichtbar … mm (ganzes Bild … mm)“, nicht rechteckig = Hüllrechteck. (114) Freistellen mit Bereich und
  Pinsel: `imgedit.region_ok/region_poly/region_bbox/region_mask` (normierte Koordinaten, Rechteck oder Lasso),
  `stroke_layer`/`apply_strokes` (Durchmesser in Anteil der längeren Seite, Härte = Weichzeichnung), `cutout_mask(arr,
  info, opts, region, strokes, …, base=)` (rembg nur auf dem Hüllrechteck; einfarbig mit `flood_mask(..., outside=)`,
  Hintergrundfarbe vom Bereichsrand; außerhalb transparent; Pinsel danach), `np_full`, `_erode`. `imgeditdlg.MaskCanvas`
  (Werkzeuge Rechteck/Lasso/Behalten/Entfernen, Pinselkreis, Abdunklung außerhalb), `CutoutDialog` mit Bereich je Bild
  (`area_for`), Pinselgröße/-härte (`cutout_brush`, `cutout_hard`), KI-Vorschau nur auf Knopfdruck (Zwischenspeicher je
  Bereich), Pinsel ohne Neuberechnung. Stufe C (SAM) nicht gebaut.
  1.9.8 (115) Körnung in „Farbe anpassen“ (Reiter „Körnung“): 5. Element der Werte (`imgedit.norm_grain`: Stärke %,
  Korngröße mm im Druck, σ in Bildpixeln = mm · ppi / 25,4 / 2, Struktur %, nur glatte Flächen, Zufallszahl,
  Pinselstriche, Original vor dem Hochrechnen); je Bild eigene Werte (`AdjustDialog.values_for(k)` – σ aus der
  effektiven Auflösung, eigene Striche, eigenes Original), `adjust_images` bekommt {Objekt: Werte}. `apply_grain` nach
  der Farbe: nur Helligkeit (`grain_light`; RGB/Grau/Lab additiv, CMYK/Spotfarben anteilig am Farbauftrag – reines K
  bleibt rein), Gewicht Mitteltöne √(4y(1−y)), `grain_noise` (Gauß σ, große σ über kleineres Feld + bikubisch),
  `smooth_mask` (Hochpass σ 1,5, RMS σ 6, 1–3 → voll/aus, weich σ 4), `grain_mask` mit Pinseln (`stroke_region` für
  Ausschnitte), `origin_detail` (Hochpass σ 5 der Lanczos-Hochrechnung des Originals × 1,8). Original vor dem
  Hochrechnen: `app._upscale_sel` schreibt `/PVOrigin` (JSON Pfad, Seite, Bildkennung; `imgedit.set_origin`/
  `origin_of`/`origin_light`) ins Bild-XObject, `Document.write` entfernt den Vermerk; Struktur damit nur in dieser
  Sitzung. `adjust_array(..., origin_y, region, grain)`: verkleinerte Vorschau ohne Korn; Druckgrößen-Ansicht über
  `app` `full`/`crop`/`mask` (volle Auflösung, Ausschnitt mit `region`). Dialog: `QTabWidget` „Farbe und Tonwert“ /
  „Körnung“ (Gruppe „Körnung hinzufügen“, Stärke, Korngröße mit px-Angabe, Struktur nur mit Original, nur glatte
  Flächen, „Wirkungsbereich bearbeiten …“ = `GrainMaskDialog` mit `MaskCanvas`, „Neues Korn“), rechts `QStackedWidget`
  mit Ansicht „Druckgröße 1:1“ (`upscaledlg.CropPicker` für die Stelle, Betrachtungsabstand/Monitorabstand,
  `screen_pxmm` aus Abgleich bzw. `physicalDotsPerInch`, `CalibrateDialog` 100-mm-Balken, Verkleinerung flächengemittelt
  mit Pillow LANCZOS, Hinweis bei Korn < 1 Monitorpixel). Einstellungen `grain_amt` 2,5, `grain_mm` 0,35, `grain_struct`
  0, `grain_auto`, `grain_view_m` 0,5, `screen_dist_m` 0,5, `screen_pxmm` {Monitor: px/mm}. Überschrift „vorher – mit
  gewählter Pipette hier klicken“. Grundlage: Vergleichstafel mit dem Testbild des Nutzers (General x4v3), gewählt
  „Körnung 3 % fein“ und „Struktur 50 % + Körnung 2 %“.
  (116) Alle Modelle im Ordner models: `upscale.KNOWN` (Anzeige, Hinweis, Lizenz für realesrgan-x4plus(-anime),
  realesr-general-x4v3 / RealESRGAN_General(_WDN)_x4_v3, NMKD-Superscale-SP, NMKD-Siax, 4xLSDIR(plusC/CompactC3),
  4xNomos8kSC, 4x-UltraSharp, Remacri, realesr-animevideov3-x2/x3/x4), `available_models` (alle .param + .bin, bekannte
  zuerst), `model_scale` aus dem Namen (unbekannt 4) → `-s` und Pixelgrenze je Modell, `model_hint` (Wirkung, Faktor,
  Lizenz, „nicht für gewerbliche Nutzung“ bei CC BY-NC); Dialog mit Hinweis und Tooltip je Modell, Modellwechsel
  rechnet die KI-Vorschau neu. Modelle des Nutzers in `C:\Tools\Real-ESRGAN\models` werden alle erkannt.
  Offscreen getestet (Testbild 4000 × 3612, CMYK mit FOGRA39L, Regressionen 1.9.6/1.9.7), nicht unter Windows; echter
  Real-ESRGAN-Lauf mit den neuen Modellen über PrimeView noch nicht geprüft.

- 1.9.9 (28.11.2026, vom Nutzer freigegeben „Ok, ins Projekt“, Sammelliste Punkte 117–120; geändert gegenüber 1.9.8:
  LIESMICH, `__init__`, `app.py`, `dialogs.py`, `imgedit.py`, `imgeditdlg.py`, `settings.py`; build.bat, installer.iss,
  `pf_style.py`, `spotlib.py` unverändert).
  (117) „Kante nachbessern“ im Freistellen: Strichmodi `imgedit.EDGE/FG/BG` („Kante hier“, „gehört dazu“, „gehört nicht
  dazu“, `GC_MODES`), Format wie Pinselstriche (Modus, Breite, Härte, Punkte); `apply_strokes` wertet nur noch
  KEEP/REMOVE aus. `refine_mask(crop_rgb, base, strokes, gc, cancel)`: Striche gerastert (E/F/B), Ausschnitt = Hüllrechteck
  der Striche + Rand, über `GC_MAX = 1400` px verkleinert gerechnet und bilinear zurück; `GC_CODE` (eine Quelle, lokal per
  `exec` oder als Hilfsskript): `gc_refine` – Innenraum = Löcher von (Motiv ∪ Band) minus Löcher des Motivs
  (`cv2.floodFill`), unsichere Zone = Band ∪ Innenraum ∪ F/B gepuffert um 5 × Strichradius; Marken FGD/BGD außerhalb aus
  der Basismaske, PR_FGD/PR_BGD in der Zone, F = FGD, B = BGD; `cv2.grabCut` 5 Iterationen mit `GC_INIT_WITH_MASK`.
  Ergebnis nur in der Zone (weich überblendet), außerhalb bleibt die rembg-Maske (Haare). `cutout_mask(..., gc=)`:
  Kante nach der Basismaske, danach Behalten/Entfernen; ohne gc Hinweis. OpenCV nicht im Build: `GrabCut` nutzt `cv2` im
  eigenen Python (Import über `importlib`, damit PyInstaller es nicht einpackt) oder einen dauerhaften Hilfsprozess
  `python -u -I pv_grabcut.py` im Temp-Ordner (stdin Zeile „in.npz⇥out.npz“, Antwort OK/ERR, Abbruch, `close()`);
  `find_rembg_python` (python.exe neben bzw. über rembg.exe), `grabcut_available`. Fehlt ein Modul, nennt die Meldung den
  Befehl `"…\python.exe" -m pip install opencv-python-headless` (beim Nutzer fehlte OpenCV in Python 3.13 mit rembg –
  per pip nachinstalliert). Dialog: Abschnitt „Kante nachbessern“ (ausgegraut ohne rembg/Python), „Strichbreite“
  (`cutout_edge`, Vorgabe 0,5 %, auch für dazu/nicht dazu), Hinweis zu den Farbgrenzen von GrabCut.
  `app._cutout_sel`: GrabCut-Worker lazy für Vorschau und Freistellen, danach geschlossen; Statuszeile „Kante
  nachgebessert“. Synthetisch getestet (fehlende Hose, Gurt, Großbild 3200 × 2400, Hilfsprozess); am Foto des Nutzers
  (sitzender Junge, Sand/Haut/Grau) bringt GrabCut kein brauchbares Ergebnis – Farben zu ähnlich.
  Striche sichtbar: `MaskCanvas` zeichnet alle fertigen Striche halbtransparent (`STROKE_COLORS`: Kante gelb, dazu grün,
  nicht dazu rot, Behalten blau, Entfernen violett; `stroke_icon` für die Knöpfe), `show_strokes` mit Häkchen „Striche
  anzeigen“ (`cutout_show_strokes`), auch im Wirkungsbereich der Körnung; „Strich rückgängig“/„Alle Striche löschen“.
  (118) Ansichten: `imgeditdlg.mask_view` – „Ergebnis“, „Weggeschnittenes durchscheinend“ (`GHOST_ALPHA = 0.35`), „Rote
  Maske“, „Original“ (`cutout_view`); die Vorschaufunktion liefert jetzt (RGB, Maske, Hinweis) statt eines fertigen
  Schachbretts. Werkzeug aus „Kante nachbessern“ schaltet „Ergebnis“ auf „durchscheinend“. Leertaste gedrückt = Original
  (Eventfilter an der QApplication, verschluckt die Leertaste im Dialog, entfernt in `done`).
  (119) Modelle `bria-rmbg` (2. Eintrag) und `birefnet-massive`; `REMBG_NC` mit Lizenzhinweis (BRIA RMBG 1.4/2.0:
  Creative Commons nur nicht gewerblich, gewerblich mit Vertrag) im Dialog und in der Statuszeile (Modellname wird
  genannt). Test des Nutzers per Kommandozeile: BRIA nimmt Hose, Gurt und Kamera mit, Haare sauber; birefnet-massive
  lässt die Hose auslaufen.
  (120) Freistellen aufrecht: `imgedit.orient_of(ctm, Seitendrehung)` → (Achsen getauscht, links-rechts, oben-unten) in
  90°-Schritten aus Platzierungsmatrix und `/Rotate` + PrimeView-Drehung, `orient`/`unorient`, `resize_mask`; Vorschau,
  rembg und GrabCut rechnen mit dem aufgerichteten Bild, die Maske wird vor `set_smask` zurückgedreht. KI-Vorschau mit
  1024 px (`e["mid"]`, Basismaske verkleinert auf die 480-px-Vorschau). Geprüft gegen PyMuPDF-Rendering in 8 Lagen (0°,
  ±90°, 180°, /Rotate, gespiegelt), Rückdrehung pixelgleich. Anlass: Foto lag im PDF quer gespeichert, BRIA nahm dann
  Sand mit. Regressionen 1.9.6–1.9.8 offscreen bestanden; „Aborted“ beim Beenden der Testskripte gab es schon in 1.9.8
  (Vorschau-Thread beim harten Beenden). Nicht unter Windows getestet: Ansichten/Leertaste, Ausrichtung mit echtem Foto.

- 1.9.10 (29.11.2026, vom Nutzer freigegeben „Freigabe für 1.9.10“, Sammelliste Punkte 121–130 inkl. Fix 127; geändert
  gegenüber 1.9.9: LIESMICH, `__init__`, `app.py`, `bleed.py`, `corel.py`, `cutshape.py`, `dialogs.py`, `document.py`,
  `imgedit.py`, `imgeditdlg.py`, `recolor.py`, `settings.py`, `upscale.py`, `upscaledlg.py`; build.bat, installer.iss,
  `pf_style.py`, `spotlib.py` unverändert).
  (124) GrabCut entfernt (`GC_CODE`, `GrabCut`, `refine_mask`, `find_rembg_python`, `grabcut_available`, Einstellung
  `cutout_edge`); alte Striche edge/fg/bg werden ignoriert. Freistellen-Reihenfolge: Basismaske (KI bzw. einfarbig) →
  Modell-Bereiche → SAM-Klicks → `edge_ops` → Pinsel Behalten/Entfernen (`imgedit.apply_extra`, `cutout_mask`).
  (121) Klickpunkte „Gehört dazu/nicht dazu“: Striche („sam+“|„sam-“, 0, 0, ((u, v),)); je Klick `sam_mask` über die
  rembg-CLI `-m sam -x '{"sam_prompt":[{"type":"point","data":[x,y],"label":1}]}'` (`sam_prompt`, `rembg_mask(...,
  extra=)`, Argumentliste ohne Shell) auf dem aufrechten 1024-px-Mittelbild (`orient_uv`), Ergebnis addiert bzw.
  abgezogen; Zwischenspeicher je Punkt; `sam_model_present` (Hinweis auf den einmaligen Download ~360 MB).
  (122) „Lasso mit Modell“: Striche („model“, Modell, 0, Punkte), `model_area_mask` (rembg auf dem Hüllrechteck),
  `model_area_layer` mit weichem Rand; Modell am Bereich beschriftet (Beschriftung rückt am oberen Rand nach innen);
  Einstellung `cutout_area_model`.
  (123) `edge_ops(m, shift, feather)` (Kante verschieben ± px, weich), `defringe(arr, mask, radius)` = Entmischung im
  Saum F = (I − (1 − a)·B)/a mit geschätzter Hintergrundfarbe B (`_spread`), Begrenzung gegen Ausreißer
  (erste Fassung mit Weichzeichnen verwischte das Gesicht, verworfen); ändert Bildpixel; Einstellung `cutout_defringe`.
  Ansicht zusätzlich „Ergebnis vor Weiß/Schwarz/Grau“. Lupe am Mauszeiger (`MaskCanvas.loupe_active`/`_draw_loupe`,
  2–8×, aus dem 1024-px-Bild, Umschalt schaltet vorübergehend um; Einstellung `cutout_loupe`). Beschnittene Bilder: der
  sichtbare Ausschnitt ist als Bereich vorgewählt.
  (125) Kontur auflösen (Strg+K bzw. Rechtsklick „Kontur auflösen (Löcher einzeln)“ auf einer einzelnen, nicht
  kombinierten Kontur mit Löchern): `Document.cut_split_rings` hält die fertige Form (Abstand/Ecken eingerechnet) als
  Form-Kontur ohne Abstand fest, Beschreibung `cutshape.RINGS` (`is_rings`, `without_ring`); `cut_units` liefert Außenring
  und jedes Loch als eigene Einheit; Entf auf einem Loch = nicht geschnitten, Außenring nimmt seine Löcher mit.
  `app._split_cut_rings`, `_uncombine_cuts` (Kombinationen wie bisher). (125c) „Kleine Schneidekonturen markieren …“
  (`app._mark_small_cuts`, Breite und Höhe unter x mm, Einstellung `cut_small_mm` 3,0).
  (126) Überfüllung je Kante: Objekt „an der Kontur“, wenn sein Teil innerhalb der Schnittlinie auf ≥ 3 pt an der Linie
  liegt (statt 95-%-Regel); Verlängerung vom inneren Teil aus; Objekte/Teile außerhalb sind Abfall und blockieren nicht,
  der Blocker eines höheren Objekts wirkt nur mit seinem sichtbaren Innenteil (Fix der ersten Fassung: weiße Pixel im
  MRZ-Streifen); vereinigt werden nur in der Stapelfolge aufeinanderfolgende gleiche Farben; Bilder/Verläufe und
  Vektor-Verlängerungen in der Stapelfolge. MRZ 0 weiße Pixel im Streifen, Colandis/GCDT/REA praktisch gleich.
  (127) Fix `corel._inline_once`: eingesetzte Grafikzustände mit ausdrücklich „Normal“ bekommen die Füllmethode des
  Aufrufers (`_bm_normal`, Weizen.pdf: Multiply-Verläufe, max. 1/255); `_FontOutlines`: WinAnsi/MacRoman ohne
  Symbol-Kennung über die cmap (3,1) („für“ vollständig).
  (129) MediaBox wächst um die Überfüllung: `recolor.BLEED_BOUNDS` (Hüllrechteck je Seite), `document.grow_boxes` beim
  Schreiben (Media/Crop/Bleed nach außen, TrimBox bleibt bzw. wird aus Crop/Media gesetzt), `EXPAND_MEDIA` aus der
  Einstellung `bleed_grow_media` (Vorgabe an), Statuszeile „n Seite(n) um bis x mm erweitert“; Anzeige unverändert.
  Test: −9,01 pt links, TrimBox erhalten. Beschnitt aus dem überstehenden Bildteil (130b-Zusatz) nicht gebaut – der Clip
  in der Datei verdeckt den Überstand.
  (130a) „Bild hochrechnen“ nur für den sichtbaren Ausschnitt (+2 %): `upscale.crop_to_form` macht aus dem Bild-XObject
  eine Form mit innerem Bild im Einheitsquadrat (Lage/Beschneidung gleich), `np_crop`, `/PVOrigin` mit
  Ausschnitt-Rechteck; mehrfach platzierte Bilder ganz; Einstellung `up_crop`; Dialog-Flags `_has_crop`/`_one_vis`.
  Test 469 × 391 → 782 × 652 px, Darstellung deckungsgleich. (130b) „Danach die Seite auf den Bildausschnitt
  zuschneiden“ bzw. Rechtsklick „Seite auf Bildausschnitt zuschneiden“ (`app._crop_page_to`, wie Beschneiden; Test
  63,5 × 52,9 mm). (130c) „Farbe anpassen“: Vorschau, Histogramm, Auto, Pipetten, Körnung und Druckgröße nur im
  sichtbaren Ausschnitt (Anpassung weiter für das ganze Bild).
  Offscreen getestet (Regressionen bestanden außer dem überholten GrabCut-Test t118), nicht unter Windows: SAM-Aufruf mit
  echtem rembg, Lupe, Kontur auflösen per Maus.

- 1.9.11 (03.12.2026, vom Nutzer freigegeben „Freigabe für 1.9.11“, Sammelliste Punkte 131–133, 136, 139, 141–145, 147
  (Liste des Nutzers 1–3, 6, 9, 11–15, 17); geändert gegenüber 1.9.10: LIESMICH, `__init__`, `app.py`, `bleed.py`,
  `canvas.py`, `corel.py`, `dialogs.py`, `imgedit.py`, `imgeditdlg.py`, `objsel.py`, `settings.py`, `thumbs.py`,
  `upscale.py`, `upscaledlg.py`; build.bat, installer.iss, `pf_style.py`, `spotlib.py` unverändert).
  (144, Fix) Umlaute als Kästchen bzw. ganzer Text als Kästchen bei Objektauswahl/Kombinieren/Element entfernen/Text in
  Kurven (Erasmus-Kittler, Myriad Pro Bold „PERSÖNLICH“; aalberts, Gotham): `corel._FontOutlines._simple_names` nimmt die
  benannte Kodierung (`/Encoding` bzw. `/BaseEncoding` WinAnsi/MacRoman/Standard über `_named_encoding`: cp1252/mac_roman +
  fontTools UV2AGL) plus `/Differences`, die eingebaute CFF-/Type1-Kodierung nur ohne benannte; `self.own_names` als
  Rückfall; `glyph()` versucht uniXXXX → AGL-Name (`_agl_name`) → eigene Kodierung. Prüfung über 25 PDFs: nur die zwei
  Anlassdateien ändern sich.
  (131) `MaskCanvas.loupe_active`: keine Lupe beim Rechteck. (132) Lupe in „Farbe anpassen“: `ClickImage` neu (Signal
  `hovered`, Partnerbild, Modus „native“, `set_hi`), Häkchen „Lupe“ und Vergrößerung über der Vorschau, Umschalt schaltet
  vorübergehend um, Lupenbild aus `e["mid"]` (1260 px) bzw. `hi(e, vals)` in voller Auflösung (verzögert `_htimer`),
  Einstellungen `adjust_loupe`, `adjust_loupe_zoom`. (136) Körnung: Spalte „Stelle wählen“ links (`CropPicker(fit=True)`,
  ganzes Bild) neben den Druckgrößen-Ansichten (`ClickImage` nativ, ebenfalls mit Lupe).
  (133) Freistellen und Hochrechnen nur im sichtbaren Ausschnitt: `app._cutout_sel` rechnet auf `crop_px` (Maske
  außerhalb 0, Farbsaum-Entfernung in das ganze Bild zurückgesetzt, Hinweis „nur sichtbarer Ausschnitt“);
  `upscale.thumbnail(..., box=)`, `upscaledlg.CropPicker` mit `view`, `_clamp`, `fit` (bis 3×).
  (143) JPEG 2000: `upscale.Info.jpx` (`_jpx_header`, Text „, JPEG 2000“), `read_pixels` über Pillow, `write_image`
  verlustfrei (SMaskInData entfernt, Farbraum aus der Kanalzahl, wenn er fehlt); `bleed._image_pixels` mit JPX, BPC-Prüfung
  für JPX entfällt; `imgedit.apply_adjust` setzt fehlendes BitsPerComponent (`int(info.bpc)`).
  (139) Abwählen per Klick neben die Seite (`canvas._osel_pick`, auch Konturauswahl) und in die Miniaturleiste
  (`thumbs.pressed_left` → `app._deselect_objects`). (141) Datei-Menü „Einfügen …“ vor „Speichern unter“.
  (142) Doppelklick auf die Lupen-Schaltfläche = Seite einpassen (`app._DoubleClick`).
  (145) Ansicht „Lack / Weiß / Schnittkontur“: Schneidekonturen anwählbar auch ohne Auswahlwerkzeug (Hand: Klick auf
  Linie oder Fläche innerhalb, `canvas._closed_area`, `_cut_hit` mit Flächentreffer, `finish_view`, `_fin_press`/
  `finish_pick`), Markierung blau mit weißer Unterlage, Rahmen wählt dort Konturen, Rechtsklick `cut_menu_select`,
  Entf/Esc wie gewohnt; Hilfetext ergänzt. (147) Statuszeile bei markiertem Objekt: `objsel.style_info` – Fläche/Kontur
  mit Farbraum und Werten (Spotfarbe mit Name und Tonwert, `color_text`), Konturstärke, Überdrucken, Deckkraft
  (`PageObj.fop/sop/fa/sa/lw`, `_walk` liest OP/op aus ExtGState).
  Offscreen getestet (Regressionen erwartet geändert: r8_t197, t198, t198b); nicht unter Windows: Lupe in „Farbe
  anpassen“, Konturauswahl in der Ansicht „Lack / Weiß / Schnittkontur“, JPX-Bilder.

- 1.9.12 (03.12.2026, mit 1.10.1 freigegeben „Freigabe für 1.10.1“, Sammelliste Punkte 134, 135, 138, 140, 146
  (Bauauftrag „1.9.12 mit 4, 5, 8, 10, 16 bauen“); geändert gegenüber 1.9.11: LIESMICH, `__init__`, `app.py`,
  `canvas.py`, `cutshape.py`, `dialogs.py`, `document.py`, `fitpage.py`, `icons.py`, `objsel.py`, `recolor.py`,
  `render.py`, `settings.py`).
  (134) Erweiterte Seite schon in der Anzeigekopie: `recolor.grow_boxes`/`GROWN` (Erweiterung um die Überfüllung beim
  Schreiben der Variante, `rewrite_source(grow=…)`), `Source.view_boxes` und `Document._view_boxes` lesen die Boxen aus der
  Anzeigekopie – „Media“ zeigt die Überfüllung samt Endformatlinie; `objsel.set_box_override`/`_with_override` halten die
  Objektkoordinaten der Originalquelle passend.
  (135) Seitenhintergrund Weiß / Grau / Raster: `render.page_bg_image`, `render_pil`-Wrapper mit `layers[2]` = "gray" |
  "checker" (Deckung `_coverage` aus Alpha-Render, Seite transparent – weiße Objekte und Weißflächen sichtbar);
  `canvas.page_bg`/`page_bg_brush`; `app.a_bg` (Taste H, `PAGE_BGS`, `set_page_bg`), Symbol `paper` in `icons.py`,
  Einstellung `page_bg`.
  (138) Negativer Rand in „Zuschneiden und skalieren“: `fitpage.plan` erweitert `outer` (Überstand = Beschnitt, TrimBox =
  Endformat, MediaBox größer), `_fill_ops` mit Versatz; FitDialog Ränder bis −200 mm, Tooltip `_NEG_MARGIN_TIP`.
  (140) Form „Linie übernehmen“ im Schneidekontur-Dialog (`app._cut_dialog`, `_adopt_lines`): markierte reine Konturen
  werden PrimeView-Schneidekontur (CutPath) und aus dem Druck genommen (Flächen ausgenommen).
  (146) Offene Schnittkonturen: `cutshape.close_open` (Enden innerhalb der Toleranz schließen, Teilstücke mit
  aufeinandertreffenden Enden zu Ringen verketten, Reste bleiben offene CutPath-Linien ohne Überfüllung);
  `Document.convert_file_cuts(tol, keep_open, name, off, holes, rnd, bleed, report)`; Toleranzfeld im `ForeignCutDialog`,
  Rechtsklick (`app._close_open_cuts`, `_open_subs`, `_ask_close_tol`), Einstellung `cut_close_tol` 0,5 mm; übrige offene
  Schneidelinien rot in der Hervorhebung (`canvas` OpenPts, `CUT_OPEN`); Rechtsklick-Umwandeln lässt offene Linien stehen.
- 1.10.0 (03.12.2026, mit 1.10.1 freigegeben, Sammelliste Punkt 149, Fix): Spotfarben mit „weiß“ als Wortteil („RAL
  Winterweiss“ aus der Bibliothek IKA, Reinweiß, Signalweiß) galten als weiße Druckfarbe (mint-farbene Schicht statt
  Lab-Werte, Ebene „Weiß“). `outline.finish_kind` wortbasiert (`WHITE_WORDS`, `VARNISH_WORDS`, `_TOKEN_RE`, `_words` –
  Trennung an Nicht-Buchstaben und CamelCase); geändert `outline.py`, `__init__`, LIESMICH.
- 1.10.1 (03.12.2026, vom Nutzer freigegeben „Freigabe für 1.10.1“, Sammelliste Punkte 137 und 150; enthält 1.9.12 und
  1.10.0; zusätzlich geändert `imgedit.py`, `imgeditdlg.py`, `outline.py`, `app.py`, `settings.py`).
  (137) Kopierstempel: „Farbe anpassen“ heißt „Bild bearbeiten …“ (Menü „Bild bearbeiten (Farbe, Tonwert, Körnung,
  Retusche) …“), Reiter „Retusche“ (`imgeditdlg.CloneCanvas`, `_retouch_page`: Alt+Klick setzt die Quelle, malen mit Lupe,
  Größe/Härte/Deckkraft, „ausgerichtet“). Nicht zerstörend: Striche als 6. Element der Anpassungswerte
  (`imgedit.norm_vals` 6-Tupel, `norm_retouch`), `apply_retouch(arr, strokes, view)` in reinem numpy vor der Farbanpassung
  (`adjust_array(view=, retouch=)`, `color_neutral`); Vorschau über `view_of`, Ausschnitt mit `rfull`-Cache.
  Einstellungen `retouch_size`, `retouch_hard`, `retouch_opacity`, `retouch_aligned`.
  (150, Fix) Schneidekontur-Namen: „RAL 5007 Brillantblau“ (rill), „Nutmeg“ (nut) galten als Kontur.
  `outline.is_cut_name` mit `CUT_PREFIX`/`CUT_SUFFIX`/`CUT_EXACT` (Wortanfang, Wortende, kurze Wörter nur ganz).
  build.bat, installer.iss, `pf_style.py`, `spotlib.py` unverändert. Offscreen getestet (Regressionen t134, t138, t146,
  t110, GUI-Tests Kopierstempel); unter Windows noch nicht: Raster beim Zoomen, „Media“ mit erweiterter Seite, „Linie
  übernehmen“, Kopierstempel. ProofView nutzt vermutlich dieselbe Namenserkennung (offen).

- 1.11.0–1.14.0 (03./04.12.2026, mit 1.14.0 freigegeben „Freigabe für 1.14.0“; Sammelliste Punkte 148, 151–160, 162–188;
  geändert gegenüber 1.10.1: LIESMICH, build.bat (hidden-import `primeview.vectorize`, `primeview.vectorizedlg`,
  `vtracer`, `primeview.vecedit`, `primeview.nodeedit`, `primeview.snap`, `primeview.nodetools`; CRLF), requirements.txt
  (`vtracer>=1.0,<2`, CRLF), `__init__`, `app.py`, `canvas.py`, `colors.py`, `cutshape.py`, `dialogs.py`, `document.py`,
  `fitpage.py`, `icons.py`, `objsel.py`, `recolor_dialog.py`, `settings.py`; neu `vectorize.py`, `vectorizedlg.py`,
  `vecedit.py`, `nodeedit.py`, `snap.py`, `nodetools.py`; installer.iss, `pf_style.py`, `spotlib.py` unverändert).
  1.11.0 (148 Stufe 1): „Bild vektorisieren …“ mit VTracer (`vectorize.py`/`vectorizedlg.py`; Farbe mit Anzahl Farben,
  gestapelt/ausgeschnitten, Flecken, Ecken; Ergebnis echte Vektorobjekte, ein Rückgängig-Schritt).
  1.12.0: (151) Untermenü „Formen“ (Verschmelzen, Zuschneiden, Schnittmenge, Ausschließen, Vorne/Hinten minus …,
  Aufteilen; `vecedit.shapes`, Farbe/Lage des obersten bzw. untersten Objekts, Häkchen „Ausgangsobjekte behalten“
  `shape_keep`); (152) Ausrichten/Verteilen an Auswahl (zuletzt angeklicktes Objekt) bzw. angezeigter Seite, Tasten wie
  CorelDRAW; (153) Anordnen vor/zurück/ganz vorne/ganz hinten (Blöcke neu geklammert, Plan mit `perm`);
  (148 Stufe 2/3) Bézier-Knoteneditor für PrimeView-Schneidekonturen und Vektorobjekte der Datei (`nodeedit.py`,
  `vecedit.set_object_path`; Block-Verfahren: Objekt als eigenständiger Block q · inverse Ziel-CTM · Prelude
  `/PVrs`-Reset · Zustand · Pfad · Q, `vecedit.Scan` prüft freie Stellen). `fitpage.remap_index` mit `perm`.
  1.13.0 (154–160, 162): Fang (`snap.py`, Knoten/Mitten/Kanten/Seite, Schalter „Fang“ Alt+Y, Alt beim Ziehen aus);
  Verschieben/Skalieren/Drehen mit Griffen und Leiste X/Y/B/H/Drehen/Proportional/Linien mitskalieren
  (`vecedit.transform`, Matrix im Block); Farbfeld in der Statuszeile; interne Zwischenablage Strg+C/V an gleicher
  Stelle, Strg+D dupliziert; Knotenmodus zweistufig beenden; Ecken abrunden/Kerbe/Fase (`vecedit.corner_subs`,
  `object_corners`); Rechteck/Ellipse zeichnen (F6/F7, auch numerisch, Farbe, Konturbreite, „Als Schneidekontur“);
  Pfeiltasten verschieben Objekte (Leiste „Schritt“, Umschalt ×10, Strg ×0,1).
  1.13.1 (163–168): Drucken/Einfügen/Löschen aus der Werkzeugleiste (Kürzel bleiben), Menü „Löschen“; Doppelklick auf
  „Rechteck zeichnen“ = Seitenrechteck; „Farbe zuordnen“ mit Spotfarbe/CMYK/RGB/Graustufen (`objsel.recolor_page(...,
  device=)`, `fitpage.build_recolored`/`Document.recolor_objects(..., device=)`, `SpotPickDialog(modes, init,
  last_mode)`, Einstellung `sel_color_mode`); 9 Bezugspunkte zum Anklicken im Auswahl- und Beschneiden-Rahmen
  (`xf_anchor`/`crop_anchor`, Signal `anchor_changed`); Lupe im Knotenmodus; Knoteneditor „An Knoten trennen“,
  „Endknoten mit Linie verbinden“, „Kombination aufheben und übernehmen“ (`vecedit.group_subpaths`/`uncombine_object`,
  Teile gruppiert; Schneidekonturen je Teil eine Form).
  1.13.2 (169–175): Seitenformat links in der Statuszeile; Teile einer nur in der Auswahl aufgehobenen Kombination vor
  dem Transformieren/Ausrichten/Anordnen herausgelöst (`vecedit.detach_parts`, `app._detached_run`, ein
  Rückgängig-Schritt); Objekte sperren wie CorelDRAW (`Document.obj_meta` {(Quelle, Seite, Objekt): {"lock", "angle"}},
  in `_snap` 10-teilig, `_remap_adjust`; Schlösser statt Griffe, Menü nur „Sperre aufheben“); Messwerkzeug (Taste M,
  Strg+Umschalt+Ziehen, Fang, Anfasser, Statuszeile); Farbfelder über das CMYK-Profil der Anzeige
  (`colors.set_cmyk_path`/`cmyk_to_rgb`/`rgb_to_cmyk`, sonst MuPDF); freier Drehpunkt (bleibt bis Doppelklick bzw.
  Bezugspunkt, Leiste Drehpunkt X/Y); Drehwinkel je Objekt (Bilder aus der Platzierung, Pfade aus PrimeView-Drehungen,
  Feld „Drehen“ dreht auf den Winkel, „–“ bei verschiedenen, „Drehung zurücksetzen“).
  1.13.3 (176): Fang beim Verschieben/Skalieren an der Objektkontur (`canvas._xf_contour`: Knoten + Mitte, höchstens
  200; `_snap_edge_to_target`: Kante an Knoten; Skalieren: Knoten nächst dem Griff).
  1.14.0 (177–188): „Leere Seite einfügen“ (`Document.insert_blank`, Boxen und /Rotate wie die markierte Seite);
  Strg+X; „Umriss …“ (`vecedit.set_outline`: Breite, Farbe, Ecken, Enden, entfernen) und „Kontur in Fläche umwandeln“
  Strg+Umschalt+Q (`vecedit.outline_to_fill`, Band aus `PageObj.sgeom`/`geom`); Standardpaletten und „Zuletzt
  verwendet“ in „Farbe zuordnen“ (`recolor_dialog.PALETTES`, `_Swatch`, Einstellung `color_recent`); Statuszeile nur
  Spotfarbname; Drehpunkt hat Vorrang vor Griffen, Mittelpunkt auch im Drehmodus; Knotenwerkzeuge (`nodetools.py`):
  Ecke schärfen (Schnittpunkt der Tangenten; ganze Objekte „Rundungen schärfen“ für Bögen zwischen Geraden bis Radius),
  Glätten/Knoten reduzieren (Schneider-Fit aus `cutprep`, Toleranz, Ecken ab 40° behalten), Knoten ausrichten,
  zusammenführen, Segment löschen, markierte Knoten transformieren; `vecedit.object_subs_edit`.
  Offscreen getestet (e2e-Skripte je Version), unter Windows vom Nutzer mit 1.14.0 freigegeben.

## PageView 1.7.13 – 1.7.14

- 1.7.13 (15.11.2026, mit 1.7.14 freigegeben): Sammelliste Punkte 26–28. Geändert: LIESMICH, `__init__`, `app.py`,
  `canvas.py`, `recolor.py`, `render.py`.
  (26/28) Weiß, Lack und Schneidekontur je als EIN Objekt: `recolor._welded_shapes(src, keys, scan)` ersetzt
  `_welded_contours`: Gruppe = alle Farben einer Funktion mit derselben Spotfarbe (plus fast gleiche Farben), andere
  Farben HIDE, Gruppenfarben bei mehreren Farben auf die Hilfs-Spotfarbe `GROUP_NAME = "PVForm"` gesetzt →
  `corel.export` verschmilzt alles zu einer Form (überlappende Formen verschiedener Ausgangsfarben = eine gemeinsame
  Kontur). `_combined_ops(instrs, fill)`: löst q/cm auf (Seitenkoordinaten, `_mat_mul`), lässt Beschneidungspfade weg,
  schreibt ALLE Teilpfade als einen Pfad – Kontur `… h S`, Fläche `… h f` (nonzero; Teilpfade aus `f*`-Objekten
  orientiert: Außenring gegen, Löcher im Uhrzeigersinn, `_sub_area`/`_sub_reverse`; Buchstaben `f` unverändert).
  `rewrite_source`: `groups[(use, Ziel)]`, `shape_cache` je Farbmenge, `welded[(keys[0], use)]`; `_contour_ops` ist
  damit unbenutzt. Design.pdf Creme + Schwarz: je 1 Weiß, 1 Lack, 1 Kontur (783 Teilpfade); Praxisschild Petrol 258.
  (27) Ansicht „Lack / Weiß“ mit reinem Grau: `canvas.PageItem._set_gray` (`QGraphicsColorizeEffect`,
  `FINISH_GRAY = 150/150/150` auf Grund- und Detailbild), weißer Schleier entfällt.
  Dazu: `render.finish_info` cached je (Pfad, mtime, Größe) statt nur Pfad (neu geschriebene Datei gleichen Namens).
- 1.7.14 (15.11.2026, vom Nutzer freigegeben): Sammelliste Punkte 29 und 30. Geändert gegenüber 1.7.13: LIESMICH,
  `__init__`, `app.py`, `dialogs.py` (Hilfetext), `icons.py`, `settings.py`; `pf_style.py` unverändert.
  (30) Werkzeugleiste wie ProofView: Leiste 1 `tb` = Datei │ ◀ n / N ▶ │ Einpassen · Breite │ − · 100 % · + · Lupe · T │
  −90° · +90° · Vergleich · Kette; Leiste 2 `tb2` = Ansicht-Auswahl · Trim/Media · Fächer · Umrisse ▾ · Vollbild │
  Löschen · Einfügen · Farben · ↶ · ↷ │ Drucken … ?. `_build_toolbar` legt erst alle Aktionen an und setzt die Leisten am
  Ende zusammen (`a_zout`/`a_zin` als Attribute, „Datei“ ohne „▾“); Umbruch von Leiste 2 wie bisher (`_wrap_toolbars`,
  offscreen 806 + 851 px). Drehen steht an der ProofView-Stelle, dreht aber weiter die Seiten.
  (29) `cmp_btn` (Symbol `compare`; schaltet den Ansichtsmodus „Vergleich“, Eintrag in der Auswahl bleibt; `_on_cmp_btn`,
  `_sync_cmp_btn`) und Kette `link_btn` (Symbol `link`, nur im Vergleich aktiv, jeder Vergleich beginnt synchron; Menü
  „Umrisse mitkoppeln“ = `a_link_outline`, Einstellung `link_outline`, Standard an). Kästchen `cmp_sync` der
  Vergleichsleiste entfällt, `_linked()` ersetzt die Abfragen. Kette an = Zoom, Bildlauf und Umrisse gekoppelt; aus
  (oder „Umrisse mitkoppeln“ aus) = Umrissansicht je Seite: `_outline_split()`, `set_outline_mode` wirkt dann nur auf
  `self.active`, `_show_outline_state()` zeigt Schaltfläche/Menü/Legende der aktiven Seite (bei Aktivwechsel),
  `_join_outlines()` gleicht beim Einschalten an die aktive Seite an; außerhalb des Vergleichs übernimmt `canvas2` die
  Umrissansicht von `canvas`; geänderte CoCut-Optionen rechnen die Schnittvorschau je Seite neu. Symbole
  `compare`/`link` und `OUTLINE_CHECKED` (grauer Grund, blauer Rand) aus ProofView. Trim/Media und Spotfarben-Fächer
  gelten weiter für beide Seiten (hängen am Dokument). Getestet offscreen (A4_2024P_test.pdf), nicht unter Windows.

## PageView 1.7.12

- 1.7.12 (15.11.2026, vom Nutzer freigegeben): Sammelliste Punkte 23–25. Geändert: LIESMICH, `__init__`, `app.py`,
  `canvas.py`, `corel.py`, `outline.py`, `recolor_dialog.py`.
  (23) Pipette im Dialog „Farben ersetzen“: `RecolorDialog(..., picker=)`, `b_pick` „⌖ Pipette“ und `pick_lbl` in der
  Kopfzeile links; `_start_pick` (Fenster 35 % deckend, `grabMouse(Qt.CrossCursor)`, `grabKeyboard`), `_end_pick`,
  `mousePressEvent`/`keyPressEvent`/`reject` im Pipettenmodus (Esc/Rechtsklick bricht ab, schließt nicht),
  `select_by_rgb(rgb)`: nächste Farbe über `row_rgb` (in `_fill_table` gemerkt), `PICK_EXACT = 6`, `PICK_NEAR = 36`
  (max. Kanalabweichung 0–255), markiert alle f/s/a-Zeilen der Farbe. `app.pick_page_rgb(gpos)`: Seite unter dem
  Bildschirmpunkt (`canvas._item_at_view`, beide Ansichten), 0,5-pt-Ausschnitt der Originaldatei (`Source.path`, ohne
  Regeln, Bibliothek, Monitorprofil) mit `render_pil` Maßstab 12, mittlerer Pixel. Offscreen nur die Logik getestet
  (Mausfang und Fensterdeckkraft gibt es dort nicht).
  (24) Hänger bei Pfaden mit sehr vielen Teilpfaden (Anlass `Guacamole.pdf`, Canva: 121 Füllungen mit 3612 Teilpfaden,
  ein Objekt 3264): `corel._obj_geometry` baute die Fläche Teilpfad für Teilpfad (quadratisch, > 100 s). Neu
  `_fill_geometry_many(subs, eo)` ab `MANY_SUBS = 40`: Ringe nach Umlaufrichtung, `unary_union`, Gegenringe innen =
  Löcher (`shapely.contains` gegen vorbereitete, um 0,01 gepufferte Geometrie), darin liegende Ringe = Inseln; even-odd
  über `polygonize` + Überdeckungszahl (STRtree). `find_stacked`: Vorauswahl über Flächenverhältnis und `_bbox_iou`,
  Vereinigungsfläche = A + B − Schnitt. Guacamole: Umrisse 3,5 s, CoCut-Aufbereitung 6 s. Keine Zeitgrenze eingebaut.
  Dabei gefunden: `_inline_once` verlor die Deckkraft einer halbtransparent aufgerufenen Form (Canva setzt `ca 0.5` vor
  `Do`, der Forminhalt selbst `ca 1`) → ExtGState-Einträge der eingesetzten Form werden mit ca/CA des Aufrufers
  multipliziert (Zustand mit q/Q-Stapel `astack`). Guacamole: Abweichung zum Original 6,0 % → 1,8 % der Pixel (Rest:
  Objekt- statt Gruppentransparenz bei Überlappung innerhalb der Gruppe). Transparenz in der Datei: nur ca 0,5/0,56/0,
  Formen mit Transparenzgruppe, keine Masken/Füllmethoden.
  (25) Umrisse-Menü „Lack / Weiß“: `outline.FINISH = "finish"`, `FILL_KEYS`, `_collect` liefert zusätzlich
  `layers["_white"]`/`["_varnish"]` = [(even-odd, Teilpfade)]; `canvas.FINISH_FILL` (mint 122/222/214, rosa 244/171/183,
  Alpha 150), `PageItem.set_outline(..., only="finish")`: weißer Schleier (Alpha 170), gefüllte Pfade, nur Ebene „cut“
  als Linie; `_outline_only` liefert „finish“; `app._on_outline_shown` meldet die Anzahl. Folgewünsche → Sammelliste
  Punkte 26–28 (Weiß/Lack/Schneidekontur je ein Objekt, Hintergrund in reinem Grau).

## PageView 1.7.11

- 1.7.11 (15.11.2026, vom Nutzer freigegeben): Sammelliste Punkte 20–22. Geändert: LIESMICH, `__init__`, `app.py`,
  `canvas.py`, `corel.py`, `outline.py`, `recolor.py`, `recolor_dialog.py`, `render.py`, `spots.py`.
  (20) Schnittvorschau über der Seite: `outline.CUT_OVER = "cut_page"`, `CUTS = (CUT, CUT_OVER)`, Eintrag in `MODES`;
  `outline.compute` und `canvas._outline_key` prüfen `in CUTS`, `_outline_only` bleibt PLAIN/CUT (nur diese blenden das
  Seitenbild aus); `app`: nach geänderten CoCut-Optionen wird der aktuelle Schnittvorschau-Modus neu gerechnet.
  (21) Unsichtbarer Text: Anlass `Orange_Braun_Gelb_Illustrativ_Herbstmarkt.pdf` (Canva) – Schrift mit Schatten steht
  dreimal in der Datei: Schatten, eine schwarze Kopie mit `ca 0` genau unter dem Haupttext, Haupttext. Die Kopie wurde in
  der Umrissansicht (Prüfung nach `text_to_curves`) als deckungsgleich rot markiert, bei der Übergabe (Prüfung vor
  `text_to_curves`) nicht, kam dort aber als unsichtbares Objekt mit. `corel.remove_invisible` behandelt jetzt auch Text
  (Tj/TJ/'/" bei ca bzw. CA 0: `Tr` auf 3 bzw. nur den sichtbaren Teil, danach alter Modus; Tr im q/Q-Stapel);
  `outline.compute` ruft es vor `text_to_curves` auf. Herbstmarkt: 63 statt 14 unsichtbare Objekte entfernt, doppelte
  Abschnitte in der Umrissansicht 36784 → 200 (echte Pfade). `corel._is_finish_obj` (`outline.layer_of` finish/cut):
  Weiß-, Lack- und Schneidekontur-Objekte zählen in `find_double_contours` nicht als deckungsgleich.
  (22) Lack und Weiß in „Farben ersetzen“ (gefüllte Fläche, Reihenfolge egal, einer Farbe können alle drei Funktionen
  zugeordnet werden): `recolor.GLOSS = "g"`, `WHITE = "w"`, `SHAPE_USES = (c, g, w)`, `FILL_USES`, `SHAPE_DEFAULT`
  (CutContour 52/81/−7, RDG_GLOSS 77/29/6, RDG_WHITE 83/−33/−4 als Lab-Alternativfarbe, wenn die Bibliothek den Namen
  nicht kennt). `_welded_contours(src, key, scan, kinds)` liefert je Farbe einmal `{"line": …, "fill": …}`;
  `_contour_ops(instrs, fill=True)` behält die Füllregel (`_FILL_KEEP`); `rewrite_source`: `welded[(key, use)]`,
  `covered` je (Farbe, Funktion), Zusatzinhalt je Seite in der Reihenfolge Weiß, Lack, Kontur; Flächen mit `_fill_setup`
  (`gs` + `cs`/`scn` 100 %) und `_overprint_gs` (ExtGState `/PVop<n>`: OP/op true, OPM 1). Ohne Aufbereitung der Seite
  entsteht keine Lack-/Weißfläche (nur die Schneidekontur hat den Rückfall je Objekt). Dialog: `b_cut` „✂ Kontur · Lack ·
  Weiß“ mit Menü `cut_menu` (Schneidekontur / Lack / Weiß / Alle drei / Lack + Weiß), `_cut(uses)`, `_shape_name(use,
  selected)` (Bibliotheksschreibweise, markierte Bibliotheksfarbe nur für die Schneidekontur), `SHAPE_ROW`, `SHAPE_TIP`,
  `USE_TEXT` g/w, Zeilen je `(key, use)` (`_cut_keys` = Menge von (key, use)); `app._apply_recolor` nennt Lack-/Weißflächen.
  Anzeige wie ProofView (Weiß mint, Lack rosa, halbtransparent über dem Motiv; alle Dateien mit Weiß/Lack-Spotfarben,
  auch Miniaturen und Druck): MuPDF simuliert kein Überdrucken und malt auch Separation `/None` (getestet) – daher
  `render.finish_info(path)` (einmal je Datei, Lock): `_finish_names` (Separation/DeviceN-Namen über
  `outline.finish_kind`), dann `recolor.scan_source` → `kinds` je Seite und temporäre Kopien
  `%TEMP%\PageView\Farben\schicht_<hash>_<base|white|varnish>.pdf` per `rewrite_source` (base: Weiß/Lack HIDE; je Art:
  diese Art mit Schichtfarbe `FINISH_LAB` als Alternativfarbe, die andere HIDE; Löschen per `atexit`). `render_pil`:
  Motiv + `FINISH_ALPHA` (0,5) × (Schicht − Motiv) je Art (numpy), `_render_one` = bisheriger Weg; `spots.PagePatcher`
  lässt Weiß/Lack aus (`_is_finish`). Bilder/Verläufe in Weiß/Lack bleiben deckend.
  Getestet offscreen: Design.pdf und Praxisschild mit allen drei Funktionen (Dialog, Übernehmen, Anzeige, Schnittvorschau
  über der Seite, .pvcolors speichern/laden, Rückgängig), Herbstmarkt. Nicht an PrintFactory/CorelDRAW getestet.

## PageView 1.7.10

- 1.7.10 (14.11.2026, vom Nutzer freigegeben „das passt jetzt“): Schneidekontur erst nach dem Verschmelzen. Anlass
  Praxisschild: Turm aus Linien 124/172/180 und Flächen 123/173/179 – 1.7.9 verschmolz nur Flächen/Text einer Farbe, die
  Kontur lief um die einzelnen Flächenstücke. `recolor.near_color(a, b, tol=CUT_TOL)` (`CUT_TOL = 0.02` wie
  `corel.COLOR_TOL`, gleiche Kanalzahl, keine Spotfarben), `_scan_keys(scan)`; `_welded_contours` blendet nur Farben
  außerhalb der Gruppe (fast gleiche Farbe) aus – Flächen UND Konturen der Gruppe bleiben, `corel.export` wandelt die
  Linien in Objekte und verschmilzt alles, Seiten zählen bei Fläche oder Kontur der Gruppe. `rewrite_source`: fast gleiche
  Farben mit derselben Spotfarbe bekommen nur eine gemeinsame Kontur (`covered`). Dialog: „✂ Schneidekontur“ auch für
  Farben, die nur als Kontur vorkommen; die c-Zeile zählt Fläche + Kontur (`u.pages`). Geändert: LIESMICH, `__init__`,
  `recolor.py`, `recolor_dialog.py`. Praxisschild Petrol: 35 Konturen, Turm eine Außenform; Design.pdf/Save the Date
  wie 1.7.9. Sammelliste Punkt 19 (Schneidekontur deutlicher darstellen) wurde vom Nutzer am 14.11. gestrichen.

## PageView 1.7.8 – 1.7.9

- 1.7.9 (14.11.2026, vom Nutzer freigegeben „so ins Projekt“; enthält 1.7.8): Sammelliste Punkte 15–18.
  (15, 1.7.8) Buchstaben je Wort kombiniert: `corel.TEXT_TAG = "/PVt"` + Wortnummer je Buchstabe (`_text_tag`, in
  `_text_to_paths` `new_word()`/`moved(new)`; `WORD_GAP = 200` (TJ-Versatz 1/1000 em), `WORD_JOIN = 0.2` × Schriftgröße –
  Canva positioniert jeden Buchstaben mit `Td`, der Buchstabe bleibt im Wort, wenn er nahe der erwarteten Position liegt);
  `_weld_collect` merkt `t_word`, `t_m`, `t_op`; `cutprep._text_exact` kombiniert aufeinanderfolgende exakte Buchstaben
  gleicher Wortnummer/Farbe/Matrix/Fülloperator zu einem Pfad (Statistik `text_words`, Status „… je Wort kombiniert: m
  Objekte“). Design.pdf 198 Buchstaben → 41 Objekte, Praxisschild 130 → 13, Save the Date 98 → 31.
  (16, 1.7.8) Fix `boxes.read`: PyMuPDF liefert `page.mediabox` in PDF-Koordinaten, Crop-/TrimBox aber von der Oberkante
  der MediaBox aus; bei MediaBox-Ursprung ≠ 0 (Canva `Design.pdf`) wurde die Seite im Trim-Modus oben/unten je 7,71 pt
  beschnitten (auch Druck „Endformat“), Umrisse lagen versetzt. Jetzt `media = (x0, 0, x1, Höhe)`.
  (17, 1.7.8) Farben ersetzen zählt Verwendung statt Farbangaben: `recolor._State` mit `fk/sk/fp/sp`, `INHERIT`,
  `_walk(..., on_use, on_do, inherit)` meldet eine Farbe erst beim Malen (f/S/B, Text laut Tr, Bildmasken; Formen mit
  geerbter Farbe über `form_inh` in `scan_source.make_cb`); `Document.colors()` lässt nie verwendete Prozessfarben weg
  (Canva setzt zu jedem `rg` ein `RG`, ohne zu konturieren → bisher wirkungslose „Kontur“-Zeilen).
  (18, 1.7.9) Schneidekontur ohne Abstand: Regel mit Verwendung `"c"` (`recolor.CUT`) je Füllfarbe in „Farben ersetzen“
  (Rückgängig, Speichern, Übergabe, `.pvcolors` wie alle Regeln). `rewrite_source`: je Regel `_welded_contours(src, key,
  scan)` – alle anderen Farben (und Konturen) per HIDE in eine temporäre Kopie ausblenden, `corel.export(text, strokes,
  weld, smooth)`, aus dem neu aufgebauten Seiteninhalt mit `_contour_ops` nur die Bahnen übernehmen (Malbefehle → `h S`)
  und als eigenen Inhaltsstrom über die Seite legen (alter Inhalt in `q`/`Q`; `_cut_setup`: Spotfarbe 100 %, `0 w`,
  `[] 0 d`, dazu `1 j`). Gleichfarbige überlappende Elemente werden so verschmolzen (Kontur um die gemeinsame Form; erste
  Fassung je Objekt wurde vom Nutzer abgelehnt: „3“ und „0“ kreuzten sich), Farben bleiben getrennt, die Kontur liegt über
  allen Objekten. Rückfall, wenn eine Seite nicht aufbereitet werden kann (`inline`): je Objekt im Inhalt – `_walk(...,
  stats)` puffert Pfade (`pathbuf`), f/F/f* → `q` + Setup + Pfad + `B`/`B*` + `Q` (`_FILL_TO_BOTH`), Text `Tr 0` → `2 Tr`
  … `0 Tr` mit Wiederherstellung von Konturfarbe/-breite/Strichelung (`_State.sci/lw/ld`). `plan_rules` nimmt c-Regeln in
  `content` auf. Dialog (`recolor_dialog.py`): Knopf „✂ Schneidekontur“ (`b_cut`, `_cut`): eigene Zeile `(key, "c")`,
  Spotfarbe = rechts markierte, sonst „CutContour“ (Bibliothek, sonst `CUT_LAB` = 52/81/−7 in `extra_lab`); `_build_rows`
  mit `_cut_keys`, `_row_use`, `USE_TEXT["c"]`, „Nicht drucken“ gilt nicht für c-Zeilen, `result_rules` immer mit Lab,
  `_compat` (c nur mit c), `load_file` legt fehlende c-Zeilen an. `app._apply_recolor`: Status „Schneidekontur um n
  Farbe(n)“. Getestet offscreen: Design.pdf Creme 7 Konturen („30“ eine Außenform), alle vier Farben 48; Praxisschild 62;
  Save the Date 37; Umrissansicht zeigt die Kontur in „Schnitt/Stanz“; CoCut-Aufbereitung lässt sie als Linien stehen.
  Grenzen: Bilder/Verläufe/Muster ohne Kontur; verschmolzene Formen mit geglätteten Kurven (0,1 pt). Nicht an
  PrintFactory/Cutter getestet. Folgewunsch → Sammelliste Punkt 19 (Schneidekontur deutlicher darstellen).

## PageView 1.7.7

- 1.7.7 (14.11.2026, vom Nutzer freigegeben): Text beim Neuaufbau nicht glätten. Anlass: mit „Kurven glätten“ wurden die
  umgewandelten Buchstaben abgeflacht und per Bézier-Fit neu angenähert → unsaubere Rundungen/falsche Knoten (Screenshot
  „a“, Schriften NOVESansSerif/Now/Telegraf). `corel.text_to_curves(pdf, mark=)` / `_text_to_paths(..., mark)`: `show()`
  liefert je Buchstabe eine eigene Pfadliste, `paint()` setzt beim Neuaufbau jeden Buchstaben einzeln als
  `BMC /PVtext` + Pfad + f/S/B + `EMC` (`TEXT_TAG`); ohne Neuaufbau unverändert ein Pfad je Tj/TJ. `export()` ruft
  `text_to_curves(pdf, mark=rebuild)` und am Ende `strip_text_marks(pdf)` (Reste der Markierung, z. B. übersprungene
  Seiten). `_weld_collect`: `intext` zwischen BMC /PVtext und EMC; Füllobjekte bekommen `text: True`, `t_pre` = q + Clip
  (nur wenn der Beschneidungspfad den Buchstaben anschneidet, `t_clipped`; sonst würde CorelDRAW jeden Buchstaben als
  PowerClip importieren) + cm(CTM), `t_path` = Original-Pfadbefehle + f/F/f* + Q. `cutprep._text_exact(objs, st)` nach Weiß/
  verdeckt, vor dem Verschmelzen: Buchstaben ohne `wcut` (von Weiß beschnitten) und ohne `t_clipped`, die kein anderes Objekt
  gleicher Clusterfarbe überlappen (`TEXT_OVERLAP = 0.05 pt²`, shapely STRtree), werden wie Bilder durchgereicht
  (`image/exact`, Befehle `t_pre` + vereinheitlichte Farbbefehle + `t_path`); Statistik `text_exact` („n Buchstaben mit
  Originalkurven (nicht geglättet)“), `before` ohne sie. Dialog: Tooltip „Kurven glätten“ und Hinweiszeile angepasst
  (Bilder bleiben unverändert seit 1.7.1, Buchstaben behalten ihre Originalkurven). Getestet: Praxisschild 130 von 140
  Buchstaben exakt, keine Clips mehr je Buchstabe; Save the Date 98; Testdatei DejaVu Sans Bold mit Tc −7 („Overlap“)
  verschmolzen, „Normal Text“ exakt. Folgewunsch → Sammelliste Punkt 15 (Buchstaben je Wort kombinieren).

## PageView 1.7.2 – 1.7.6

- 1.7.6 (14.11.2026, vom Nutzer freigegeben; enthält 1.7.2–1.7.5): Sammelliste Punkte 12–14.
  (12) Schneidekonturen bleiben Linien: `corel.is_cut_space(cs_key)` (Separation/DeviceN mit Namen laut
  `outline.is_cut_name`), `_cut_scol`; `_strokes` wandelt solche Konturen nicht um (`strokes_to_fills.last_cut_kept`,
  Statuszeile „n Schneidekontur(en) als Linie belassen“). `_weld_collect` verfolgt jetzt auch den Konturzustand (`scol`,
  `scs`, `sst` = w/J/j/M/d, `anygs`, `w`, rohe Pfadbefehle `raw`) und reicht Schneidekonturen als Objekt durch (`image: True,
  cut: True`; Befehle q + gs + Clip + cm(CTM) + Konturfarbe + Linienzustand + Original-Pfad + S/s + Q; Fläche = Linienband
  w/2 für die Stapellogik; B/b: Fläche als normales Objekt + Linie). Andere verbliebene Konturen (Haarlinien) bleiben
  Abbruchgrund. `cutprep`: `cutlines` gezählt, Bilder ohne Schneidekonturen; deckungsgleiche Schneidekonturen (≥ 98 %
  Überdeckung der Linienbänder) entfallen mit „verdeckte entfernen“.
  (13) Rückläufer: `cutprep.despike(g)` nur für Formen mit Umkehrknoten (`_reversals`, Richtungswechsel > ca. 170°,
  `REVERSAL_COS = -0.985`): Öffnung `buffer(-DESPIKE).buffer(+DESPIKE)` mit Gehrung (mitre_limit 20), `DESPIKE = 0.03 pt`;
  verschwindet/halbiert sich die Form, bleibt sie unverändert; vor dem Glätten; Statistik `spikes` („n Rückläufer
  bereinigt“). Ursache im Praxisschild liegt im Canva-Pfad selbst (Turmlinie x ≈ 765 pt). Praxisschild 4 bereinigt,
  Darstellung pixelgleich zu 1.7.1; vom Nutzer bestätigt („Der Rückläufer ist weg“).
  (14) CorelDRAW maximiert und im Vordergrund (`proofview_link`): `_corel_hwnd(app, L)` = `AppWindow.Handle` → oberstes
  Fenster der Kette (`GetAncestor` GA_ROOT, sichtbare Besitzer), sonst größtes sichtbares Fenster von `coreldrw.exe`
  (EnumWindows); Protokoll mit Klasse/Titel (CorelDRAW 2019: Klasse `CorelDRAW21`). `_win_maximize_front(hwnd, L)`:
  AllowSetForegroundWindow, ShowWindow SW_MAXIMIZE, AttachThreadInput an den Vordergrund-Thread, Alt-Tasten-Trick,
  BringWindowToTop, SetForegroundWindow. `_corel_maximize` wartet bis 10 s auf das sichtbare Hauptfenster, danach
  `ActiveView.ToFitPage()`; `AppWindow.WindowState` nur noch ohne Fensterhandle (Werte von cdrWindowState unbekannt).
  `_watch_maximized(hwnd, L, 10 s)` läuft NACH `CoUninitialize`: CorelDRAW stellt beim Trennen der Automation seine
  gespeicherte Fenstergröße wieder her (1.7.4: kurz maximiert, dann zurück; 1.7.5: blieb während der 8-s-Beobachtung
  maximiert, sprang beim Trennen zurück); prüft IsZoomed und ob das Fenster den Arbeitsbereich des Monitors ausfüllt
  (`GetMonitorInfoW`), sonst SW_RESTORE + SW_MAXIMIZE. Protokoll 1.7.6: „nach dem Trennen erneut maximiert: 1×“ →
  bleibt maximiert (Nutzer bestätigt). Versuchskette: 1.7.2 nur `WindowState` (wirkungslos, im Hintergrund), 1.7.3
  Windows-API (vorne, nicht maximiert), 1.7.4 äußeres Fenster (kurz maximiert), 1.7.5 Beobachtung vor dem Trennen.

## PageView 1.7.1

- 1.7.1 (14.11.2026, vom Nutzer ins Projekt übernommen): Sammelliste Punkte 9–11.
  (9) Bilder beim Aufbereiten: `corel._weld_collect` bricht bei Bild-XObjects nicht mehr ab, sondern merkt das Bild als
  Objekt (`image: True`, Fläche = Einheitsquadrat × CTM ∩ Clip, Befehle `q` + gs + Clip (`_clip_ops`) + `cm` + `Do` + `Q`);
  Formen bleiben Abbruchgrund („Form“). `_weld_groups`: Bild = eigene Gruppe, schließt überdeckte andersfarbige Gruppen,
  Ausgabe `(ops, None, 1)` → unverändert geschrieben. `cutprep.prepare`: Bilder nicht geclustert, von Weiß nicht beschnitten,
  decken bei „verdeckte entfernen“ nichts ab, Statistik `images` („n Bild(er) unverändert übernommen“), `before` ohne Bilder.
  Anlass `65695093-STD_1.pdf` (PowerPoint, Schloss als RGB-Bild 880 × 428): 4 weiße Flächen ausgespart, Rechteck + Bogen
  verschmolzen, praktisch pixelgleich (Testdatei vom Nutzer für gut befunden).
  (10) Umrisse: neues Modul `outline.py` (build.bat hidden-import `pageview.outline`), ohne Ghostscript: `compute(path, index,
  box, rot, mode, cut_opts)` liest die Seite als Einzelseiten-Kopie (pikepdf), `corel.text_to_curves` (verbliebene Textblöcke
  → Hinweis), `corel.collect_strokes(page, fills)` (Flächen-Teilpfade und Konturen in PDF-Koordinaten mit Farbschlüssel),
  `_image_quads` (Bild-XObjects auch in Formen, Inline-Bilder), `corel.find_double_contours` → Ebenen base/images/spot/
  finish/cut/double (`layer_of`, `spot_names`, `is_cut_name`/`finish_kind` mit den Namensmustern aus ProofView).
  `Mapper`/`display_box`: PDF → Anzeige (angezeigte Box selbst aus Media/Crop/TrimBox wie `PageBoxes.box`, y gespiegelt,
  Drehung /Rotate + PageView-Drehung im Uhrzeigersinn) – PyMuPDFs `transformation_matrix` berücksichtigt die im Speicher
  gesetzte CropBox bzw. versetzte MediaBox nicht. Modus CUT: `corel.export` der Einzelseite mit den CoCut-Einstellungen
  (`app._cut_opts`: weld/hidden/white/smooth/flatten), danach dieselbe Auswertung; Statuszeile mit den Schritten.
  `OutlineWorker` (QThread, neueste Aufträge zuerst, LRU 60, Signal `done(key, data)`); Schlüssel (view_path, mtime, Seite,
  Box, Drehung, orig|cut, Optionen). `canvas.py`: `OUTLINE_STYLE` (Farben/Breiten wie ProofView), `PageItem.set_outline`
  (kosmetische `QGraphicsPathItem`s, „nur Umrisse“ blendet Grund- und Detailbild aus), `PageCanvas.set_outline_mode`,
  `_outline_key`, `_want_outline` (in `_update_renders` für Seiten im erweiterten Sichtbereich), `on_outline_done`,
  Signal `outline_shown`. `app.py`: `a_outline` (Taste U, Icon `outline` neu in `icons.py`, QToolButton MenuButtonPopup mit
  Menü Umrisse / Umrisse über der Seite / Schnittvorschau / Aus, auch im Kontextmenü), `set_outline_mode`, `_outline_last`,
  Legende `st_outline` in der Statusleiste, `_on_outline_shown` (Info, Fehler, Anzahl doppelter Abschnitte); nach Änderung
  der CoCut-Optionen im Dialog wird die Schnittvorschau neu gerechnet. Zeiten: Praxisschild 0,65 s / Schnittvorschau 1,9 s.
  (11) Lupe: `PageCanvas.zoom_tool`, `set_zoom_tool`, `QRubberBand`, `fit_rect`, `zoom_at`, `magnifier_cursor` (aus ProofView),
  Alt wechselt den Zeiger; Strg + Ziehen auch ohne Werkzeug. `a_zoom` (Taste Z, Icon `lupe`), schließt Textmodus aus
  (und umgekehrt); Esc: Vollbild → Lupe → Vergleich. Hilfe und LIESMICH ergänzt.
  Getestet offscreen: Umrisse aller Modi mit Save the Date, Praxisschild (auch +90° gedreht, Vergleich, Trim/Media) und
  Spotfarben-Testdatei (CutContour magenta, RDG_WHITE türkis, PANTONE orange, doppelte Kontur rot); Lupe Klick ×2,
  Alt+Klick ×0,5, Rahmen und Strg+Rahmen. Beobachtung → Sammelliste Punkt 12 (Schneidekontur als Linie wird zum Band).

## PageView 1.7.0

- 1.7.0 (13.11.2026, vom Nutzer ins Projekt übernommen; CoCut-Übergabe erst an der Workstation testbar): Sammelliste
  Punkte 3 und 5–8. (3) `find_stacked(objs, page_area, min_iou=0.8, big_share=0.25, big_iou=0.98)`: keine Größengrenze
  mehr, Objekte über ¼ der Seite brauchen IoU ≥ 98 % → doppelter weißer Hintergrund des Praxisschilds wird markiert,
  Hintergrund + kleineres Panel nicht. Neues Modul `cutprep.py` (in build.bat hidden-import): `prepare(pdf, weld,
  hidden, white, smooth)` → Statistik (before, after, white, hidden, skipped, colors_merged); Schritte: (a) Farben je
  Cluster vereinheitlicht (immer bei Neuaufbau), (b) „Weiße Flächen weglassen (aussparen)“: Weiß (`_is_white`) von den
  darunterliegenden Objekten abgezogen, dann entfernt, (c) „Doppelte und verdeckte Objekte entfernen“: von oben nach
  unten, Objekte zu ≥ 99,5 % überdeckt (`_covered`) fallen weg, (d) Verschmelzen wie 1.6.1 oder Objekte einzeln,
  (e) je Polygon ein eigener `f*`-Pfad, mit „Kurven glätten“ über Schneider-Bézier-Fit (`fit_ring`, `_fit`,
  `_generate`, `_reparam`; Ecken ab 40° (`_turn_deg`), vorher auf 1 pt verdichtet (`_densify`, gegen Ausbeulen),
  Toleranz 0,1 pt, kollineare Linien zusammengefasst (`_merge_lines`, `_is_line`), `_ring_ops`).
  `corel.export(..., weld, hidden, white, smooth)`: eine dieser Optionen = Neuaufbau, erzwingt `inline_forms` und
  `strokes_to_fills`, ruft `cutprep.prepare`; Statuszeile nennt vereinheitlichte Farben, ausgesparte Weißflächen,
  entfernte verdeckte Objekte, „verschmolzen: a → b Objekte, Kurven geglättet“ und übersprungene Seiten.
  `_weld_collect` mit Anfangsfüllung `g 0` (Fix „unbekannte Füllfarbe“), `_weld_norm` (rg/RG gemeinsam clustern).
  (8) Rechtsklick „An CoCut übergeben …“ (`a_cocut`, nach CorelDRAW): `_export_for(refs, nums, target, mode)` ist der
  gemeinsame Weg mit „In CorelDRAW öffnen“ (temporäre Datei, Schriftbericht, `CorelDialog(..., mode="corel"|"cocut",
  target_dir)`, Einstellungen je Präfix `corel_`/`cocut_`, Export). `open_in_cocut()`: Ordner `cocut_dir` (leer =
  `dialogs.default_cocut_dir()` = `~/Documents/PageView-CoCut`, für den CoCut-Hotfolder im Dateien-Reiter), Name
  `<Basis>[_S..]_cocut.pdf` mit Zähler, ohne Markierungsebenen; optional `QProcess.startDetached(cocut_exe, [Ziel])`.
  Dialog: Häkchen Text in Kurven, Linien in Objekte, Formen auflösen, Verschmelzen, verdeckte entfernen, Weiß
  aussparen, glätten, Doppelkonturen (nur CorelDRAW); `_cut_toggled` erzwingt Text/Linien. Einstellungen:
  `corel_hidden/_white/_smooth`, `cocut_dir`, `cocut_exe`, `cocut_text/_strokes/_weld/_hidden/_white/_smooth` (an),
  `cocut_flatten` (aus); Einstellungsdialog Zeilen „CoCut-Ordner“, „CoCut-Programm“. Getestet mit Praxisschild und
  Testdateien: Verschmelzen, Glätten, Verdeckte entfernen und Weiß aussparen pixelgleich bzw. praktisch pixelgleich.
  Workstation-Test 14.11.2026: Übergabe an CoCut funktioniert (Nutzer).

## PageView 1.6.0 – 1.6.1

- 1.6.0 (13.11.2026, mit 1.6.1 freigegeben): Sammelliste Punkte 1 und 2. (1) Schriften anzeigen: Rechtsklick „Schriften
  anzeigen …“ (`a_fonts`, markierte Seiten, im Kontextmenü nach „drucken“) und Datei ▾ „Schriften …“ (`a_fonts_all`,
  ganzes Dokument) → `show_fonts(selected)`: `doc.write` in temporäre Datei, `corel.font_report`, Seitenzahlen der Kopie
  auf Dokumentseiten umgerechnet (auch im CorelDRAW-Dialog), `dialogs.FontsDialog(fonts, scope)` mit
  `font_list_widget(fonts, title, max_rows)` (gemeinsam mit `CorelDialog._font_list`), `_pages_text` („1–3, 5“), Hinweiszeile
  (nicht eingebettet/nicht installiert/nicht umwandelbar). (2) Markierungsebenen in CorelDRAW nicht drucken/exportieren:
  `open_in_coreldraw(exe, pdf, layers_off)` → `_corel_layers_off(doc, names, L)` setzt nach `OpenDocument` je Seite (und
  MasterPage) `Layer.Printable = False` für „Doppelkonturen“/„Fläche + Kontur“ (`corel.LAYERS`), Protokoll „Ebenen nicht
  druckbar: n“; 0 → Hinweis in der Statuszeile.
- 1.6.1 (13.11.2026, vom Nutzer freigegeben): Sammelliste Punkt 4 „Gleichfarbige Objekte verschmelzen“ (Option im
  CorelDRAW-Dialog `cb_weld`, Einstellung `corel_weld`; schaltet Text in Kurven und Linien in Objekte zwangsweise mit ein
  und graut sie aus, diese erzwungenen Haken werden nicht gespeichert; erzwingt auch `inline_forms`). `corel.weld_colors(pdf)`
  nach `strokes_to_fills`: `_weld_collect` liest die flache Seite (ctm, Füllfarbe als Original-Befehle cs/sc/scn bzw.
  g/rg/k, Grafikzustand nur bei ca < 1/Überdrucken/BM ≠ Normal im Schlüssel, Beschneidungspfade W/W* als Geometrie
  geschnitten, Kurven mit Toleranz 0,02 pt abgeflacht); `WeldSkip` bei Bildern/Formen (Do), Inline-Bildern, Verläufen
  (sh), Mustern, Text, verbliebenen Konturen (Haarlinien), SMask → Seite unverändert, Grund in der Statuszeile.
  `_weld_groups`: Farben über `_cluster_colors` (Toleranz 0,02, rg/RG gleich), Stapelreihenfolge bleibt – ein Objekt kommt
  nur in die offene Gruppe seiner Farbe, solange kein andersfarbiges Objekt diese seitdem überdeckt hat (sonst neue
  Gruppe); Gruppe an der Position ihres letzten Mitglieds, `unary_union` + `buffer(0)` + `simplify(WELD_SIMPLIFY = 0.02 pt)`.
  Neuer Seiteninhalt: je Gruppe `q` + Farb-/gs-Befehle + je zusammenhängendem Polygon ein Pfad (Außenring + Löcher) `f*`.
  Mit „Doppelkonturen kennzeichnen“: `find_double_contours(..., weld=True)` lässt gleichfarbige Linien-Doppel und
  gleichfarbige deckungsgleiche Paare weg (`_same_color`), Ebene „Fläche + Kontur“ entfällt (`fs.clear()`).
  Getestet: Praxisschild 243 → 173 Objekte (Petrol 140 → 64, Weiß 2 → 1), praktisch pixelgleich, „keine Doppelkonturen“;
  Stapeltest (rot/fast rot verschmolzen, rot über blau neue Gruppe, grün + dunkelgrüne Kontur getrennt) pixelgleich;
  Datei mit nicht eingebetteter Helvetica → „S. 1 nicht verschmolzen (Text …)“. Offen: Knotenzahl (Linienzüge statt
  Kurven) → Sammelliste Punkt 6.

## PageView 1.5.5 – 1.5.9

- 1.5.9 (13.11.2026, vom Nutzer freigegeben „läuft“; enthält 1.5.5–1.5.8): „Speichern für CorelDRAW …“ (Datei-Menü,
  `save_corel`) ersetzt durch Rechtsklick „In CorelDRAW öffnen …“ (`a_corel`, `open_in_corel()` in `app.py`; im
  Kontextmenü nach ProofView, vor den PrintFactory-Einträgen; markierte Seiten wie die anderen Übergaben). Ablauf:
  `doc.write` in eine temporäre Datei → `corel.font_report` → `CorelDialog(settings, fonts=…)` (Knopf „Öffnen“) →
  `corel.export(..., text=)` nach `temp_target(..., "CorelDRAW")` (`%TEMP%\PageView\CorelDRAW`, Aufräumen nach 3 Tagen in
  `cleanup_temp`) → `open_in_coreldraw(exe, pdf)`. CorelDRAW-Pfad: `proofview_link.find_coreldraw(custom)` (Einstellung
  `corel_exe`, Registry „App Paths\CorelDRW.exe“, sonst neueste `Programme\Corel\*\Programs64|Programs\CorelDRW.exe`
  nach Versionsnummern im Pfad); Einstellungen → Zeile „CorelDRAW:“; nicht gefunden → Rückfrage und Dateiauswahl.
  Erkenntnisse aus den Tests (CorelDRAW 2019 = 21.2): Start mit Datei als Parameter (1.5.5) und Dateiverknüpfung =
  Import auf A4-Standardseite; COM `OpenDocument` öffnet wie „Datei → Öffnen“ (Seitenformat 499,9 × 299,9 mm, Ebenen
  „Doppelkonturen“/„Fläche + Kontur“ bleiben), aber ohne Importdialog und mit „Text als Text“ → nicht installierte
  Schrift wird ersetzt; `ImportEx` + `ShowDialog` zeigt per Automation ebenfalls keinen Dialog. Normal gestartetes
  CorelDRAW zeigt erst den Startdialog „Neues Dokument erstellen“ und nimmt solange keine COM-Aufrufe an (1.5.7). Ein per
  Automation gestartetes CorelDRAW bleibt nach dem Trennen offen (Test C). Panda Dome blockierte das unsichtbar gestartete
  PowerShell-Skript (1.5.6–1.5.8, „Goodware-Programm blockiert“) → 1.5.9 ohne PowerShell: `_corel_worker` im eigenen
  Thread mit comtypes (`CoInitialize`, `GetActiveObject` bzw. `CreateObject("CorelDRAW.Application", dynamic=True)`,
  `Visible`, `OpenDocument` bis 60 s wiederholen, `AppWindow.Activate`, Verbindung trennen); Fehler → `_start_exe` (Datei
  als Parameter). Protokoll `_corel_open.log` neben der Datei (`COREL_OK`/`COREL_FAIL`), `check_log` in `app.py` zeigt
  Fehler in der Statuszeile. requirements: `comtypes>=1.2; sys_platform == "win32"`; build.bat `--hidden-import comtypes
  --hidden-import comtypes.client --hidden-import comtypes.client.dynamic` (CRLF beibehalten!).
  Text in Kurven (`corel.text_to_curves`, Option „Text in Kurven umwandeln“, Einstellung `corel_text`, Standard an):
  `_FontOutlines` (TrueType FontFile2, OpenType/CFF FontFile3, Type1C, CIDFontType0C, Type 1 FontFile über PFB-Umweg
  `_from_type1`; Type0 nur Identity-H; einfache Schriften über /Differences, eingebaute CFF-/Type1-Kodierung oder
  cmap (3,0)/(1,0)/(3,1)), `_PdfPen`, `_text_to_paths` (Textzustand mit q/Q-Stapel, Tc/Tw/Tz/TL/Ts/Tr, TJ-Kerning,
  Tr 1/2/5/6 → S/B, Tr 3 unsichtbar, Clip-Modi und nicht unterstützte Schriften → Block bleibt Text), auch in Formen
  (`_each_content`). Läuft nach `find_double_contours`, vor `fix_fonts` (nur noch nötig, wenn Text bleibt) und
  `strokes_to_fills`. Ohne Option: `missing_fonts` (benutzte Schriften gegen Registry „Windows NT\…\Fonts“, `_norm_font`)
  in der Statuszeile. Schriftliste im Dialog (`CorelDialog._font_list`, `corel.font_report`: Name, Art, eingebettet
  ganz/Teilmenge/nein, installiert, → Kurven, Seiten; Teilmengen zusammengefasst; rot = nicht umwandelbar).
  Getestet: Praxisschild 140 Zeichen, kein Text übrig, praktisch pixelgleich; Testdateien TrueType (einfach/Type0), OpenType,
  Type1C, Type 1 (pdfTeX), Helvetica nicht eingebettet bleibt Text.

## PageView 1.5.2 – 1.5.4

- 1.5.2 (11.11.2026, mit 1.5.3 übernommen): Sammelliste Punkte 1 und 2. (1) Letzter Speicherort: Einstellung
  `last_save_dir` (gemeinsam für Speichern unter, Markierte Seiten speichern, Speichern für CorelDRAW);
  `_suggest_name(suffix)` schlägt „<Name>_<suffix>.pdf“ in diesem Ordner vor (fehlt er → Ordner der geöffneten Datei),
  `_remember_save_dir(p)` nach erfolgreichem Speichern. Farbzuordnungen behalten `recolor_dir`. (2) „Spotfarben“ statt
  „Sonderfarben“ in allen Texten (app, canvas, corel, dialogs, document, icons, recolor, recolor_dialog, render,
  spotlib_dialog, spots, LIESMICH); `spotlib.py` unverändert (gemeinsam mit ProofView).
- 1.5.3 (12.11.2026, vom Nutzer übernommen): Speichern für CorelDRAW – Doppelkonturen kennzeichnen. Anlass Praxisschild:
  zwei Objekte (auch verschiedener Farbe) liegen exakt übereinander und sind im Umrissmodus nicht zu erkennen.
  `corel.py`: `remove_invisible(pdf)` (immer: f/S/B mit ca bzw. CA 0 → n, z. B. Canva-Link-/Alt-Text-Flächen; Statuszeile
  nennt die Anzahl). `collect_strokes(page, fills=[])` sammelt Flächen (`kind fill`, Teilpfade, eo) und Konturen
  (`kind stroke`, Geometrie, Breite) mit CTM, Farbe, Deckkraft, auch in Formen; B-Operatoren → beide mit `both=True`.
  `find_double_contours(pdf, src_path, fill_stroke)` läuft VOR `strokes_to_fills` (sonst Fehlalarme an den Stoßstellen der
  umgewandelten Linien): (a) Linien auf derselben Bahn (`find_overlaps` mit `_cluster_colors`, Toleranz 0,02 je Kanal,
  z. B. 124/172/180 ≈ 123/173/179; Abstand 0,25 pt, Winkel 0,6°, Mindestlänge 0,7 pt, Rückläufe < 6 mm im selben Pfad
  zählen nicht), (b) deckungsgleiche Objekte beliebiger Farbe (`find_stacked`, `_obj_geometry`: IoU ≥ 0,8, Objekte > ¼
  der Seite ausgenommen; Nonzero-Füllung: innere Teilpfade in Gegenrichtung = Loch), (c) Objekte aus Fläche + Kontur
  (`find_fill_stroke`: B-Operator; derselbe Pfad gefüllt und konturiert – Kontur gegen die Teilpfade der Fläche,
  Längendifferenz ≤ max(2, 3 %), Hausdorff ≤ max(0,5, w/4); Text mit Konturmodus über PyMuPDF `get_texttrace` type 1).
  `add_marks(pdf, {Seite: {Ebene: [Linienzüge]}})`: je Ebene eine OCG (Print OFF, View ON, in /Order, /ON, /AS), Inhalt
  `/OC /PVmk<k> BDC … EMC` obenauf, Seiteninhalt in q/Q; `LAYERS`: „Doppelkonturen“ magenta 1–5 mm (Seite/250),
  „Fläche + Kontur“ orange 0,5–2 mm (Seite/600, Linie entlang der Kontur). `mark_double_contours` liefert Stellen und Länge
  (`count_places`, `overlap_length_mm`). Reihenfolge in `export(..., doubles)`: clean_structure, remove_invisible,
  find_double_contours, fix_fonts, inline_forms, strokes_to_fills, Markierungen. Dialog: „Doppelkonturen kennzeichnen
  (nicht druckende Ebenen)“ (`cb_doubles`, Einstellung `corel_doubles`), Statuszeile 15 s. Praxisschild: 2 unsichtbare
  Objekte, 5 Doppelkontur-Stellen (38 mm), 36 Fläche + Kontur.
- 1.5.4 (13.11.2026, vom Nutzer übernommen): Markierung „Fläche + Kontur“ neu. Ursache des Problems aus 1.5.3 per
  Testdateien geklärt: T1 (ohne Markierung) und T2 (nur q/Q-Klammer) lassen sich in CorelDRAW verschmelzen, T3
  (Markierungslinien ohne PDF-Ebene) nicht → die orange Linie genau auf der Kontur stört „Verschmelzen“ (Nutzer nutzt
  Verschmelzen, nicht Kombinieren). Verworfen: Markierung hinter dem Inhalt (unsichtbar), PDF-Kommentare (nur beim
  Importieren, nicht beim Öffnen), Rahmen je Objekt, Umriss der vereinigten Form (läge wieder auf der Außenkante).
  Jetzt: `find_fill_stroke` liefert `{"shape": Geometrie}` = `_merged(fill, stroke)` = Fläche (`_obj_geometry`) ∪
  Konturfläche (`_stroke_area`: shapely-Puffer mit w/2, Linienenden/Ecken/Gehrungsgrenze; `collect_strokes` merkt dafür
  J/j/M auch aus ExtGState LC/LJ/ML) bzw. `{"frame": …}` für Text mit Kontur. `add_marks`: alle Formen einer Seite per
  `unary_union` vereinigt und als EIN Pfad mit `f*` geschrieben (in CorelDRAW eine Kombination), Darstellung
  `SHAPE_STYLE = "transparent"` (orange, ExtGState `/PVmkA` ca/CA `SHAPE_ALPHA = 0.5`; weitere Stile „outline“, „fill“
  im Code). Originale bleiben unverändert. Ebene/Farbe orange wie 1.5.3, Rahmenbreite für Text 0,25–1 mm (Seite/1200).
  Praxisschild: 25 Objekte (vorher 36 – Teilpfade einzeln gezählt). Dialog-Tooltip und LIESMICH angepasst.

## PageView 1.5.0 – 1.5.1

- 1.5.0 (11.11.2026): „Speichern für CorelDRAW …“ (Datei-Menü unter „Speichern unter …“, `a_corel`, `save_corel()` in
  `app.py`; als eigener Eintrag, weil der native Windows-Speicherdialog keine eigenen Optionen erlaubt). Anlass:
  `Praxisschild1.pdf` aus Canva – CorelDRAW 2019 meldet „Ungültiges Dateiformat“, PageView/ProofView zeigen sie. Test
  mit drei Varianten (A Struktur bereinigt, B + Formen aufgelöst, C + Text in Kurven): alle öffnen in CorelDRAW → Ursache
  liegt in der Struktur (Tagged PDF, Marked Content über q/Q-Grenzen nicht sauber verschachtelt). Neues Modul `corel.py`:
  `clean_structure` (BMC/BDC/EMC/MP/DP aus allen Inhalten inkl. Formen entfernen; Root: StructTreeRoot, MarkInfo,
  Outlines, Metadata, OutputIntents, ViewerPreferences, Lang, PageMode, PieceInfo; Seiten: StructParents, Tabs,
  Metadata, PieceInfo, leere Annots bzw. StructParent der Annots; Formen: StructParent(s), Metadata, PieceInfo),
  `inline_forms` (Form-XObjects auch verschachtelt in den Seiteninhalt, Ressourcen mit Präfix `/F<n>_`, BBox als Clip,
  eigene Kopie der Seitenressourcen, eingesetzte Formen aus /XObject entfernt), `strokes_to_fills` (Konturen →
  Flächen: Grafikzustand je q/Q mit w/J/j/M/d, Konturfarbe G/RG/K/CS+SC/SCN, ExtGState LW/LC/LJ/ML/D/OP/op/CA/ca;
  Pfad m/l/c/v/y/re/h → Polylinien (`_flatten_cubic`, Toleranz w/100), Strichmuster `_dash_line`, Puffer mit shapely
  (cap flat/round/square, join mitre/round/bevel, `mitre_limit = M`, quad_segs 16; geschlossene Teilpfade als
  LinearRing, Punkte mit runden/eckigen Enden), `unary_union`, Ausgabe als `f*` in `q … Q` mit Füllfarbe = Konturfarbe
  (rg/g/k/cs/sc/scn) und ggf. ExtGState `/PVst<n>` (op = OP der Kontur, ca = CA); B/B*/b/b* → erst Fläche, dann Kontur;
  unverändert bleiben Haarlinien (w = 0, Wunsch Nutzer), Muster-Konturen, Pfade mit Clip (W) und Text-Konturen),
  `export(src, out, flatten, strokes)` (speichert ohne Objektströme, PDF 1.4). Ablauf in `save_corel`: `CorelDialog`
  (`dialogs.py`: Häkchen „Linien in Objekte umwandeln“, „Gruppierte Inhalte auflösen (Form-XObjects)“; Einstellungen
  `corel_strokes`/`corel_flatten`), Speicherdialog mit Vorschlag „_corel“, `doc.write` → `corel.export` → `finish_write`;
  das geöffnete Dokument bleibt unverändert; Statuszeile nennt die Schritte. requirements: `shapely>=2.0`; build.bat
  `--hidden-import pageview.corel --hidden-import shapely --collect-binaries shapely`. Getestet: eigene Testdatei
  (Linienenden/Ecken, Strichmuster, B mit Fläche, Separation-Kontur, überdruckende Kontur, Haarlinie) → 7 Konturen
  umgewandelt, Haarlinie bleibt, Darstellung praktisch pixelgleich; Praxisschild 56 Konturen.
- 1.5.1 (11.11.2026, vom Nutzer freigegeben): Nutzer-Test 1.5.0: CorelDRAW öffnet die Datei, beim Import mit „Text in
  Kurven“ war aber das „c“ (MavenPro-Bold) fehlerhaft. Ursache: in der eingebetteten TrueType-Schrift beginnen Konturen
  mit einem Kurven-Kontrollpunkt (20 Zeichen), was CorelDRAW falsch umsetzt. Beide Testvarianten (Schrift korrigiert,
  Text in Kurven) funktionierten; eingebaut wurde die Schriftkorrektur (Text bleibt Text): `corel.fix_fonts` /
  `_fix_glyf` (fontTools: je einfachem Glyph jede Kontur so rotieren, dass sie auf einem Linienpunkt beginnt; Schrift
  neu speichern, FontFile2 + Length1 ersetzen; Fehler je Schrift werden übergangen), immer nach `clean_structure`.
  requirements: `fonttools>=4.40`; build.bat `--collect-submodules fontTools.ttLib.tables`. Text-in-Kurven-Umwandlung
  (Skript `outline_text.py` im Scratchpad, nur TrueType Identity-H/einfache TrueType) nicht eingebaut.

## PageView 1.4.0

- 1.4.0 (7.11.2026, vom Nutzer freigegeben): Sammelliste Punkte 1–3.
  (1) Fläche/Text und Kontur getrennt. Regel-Schlüssel jetzt `(Farbschlüssel, Verwendung)` mit „f“ (Fläche/Text),
  „s“ (Kontur), „a“ (alle); `Document.rules`/`_src_rules` entsprechend. `recolor.py`: `_rk(key, stroke)`, `_walk(...,
  rewrite={(key, f/s): Ressource}, hide={(key, f/s)})`; `_spot_ops(..., tint)` – beim Umschreiben einer vorhandenen
  Sonderfarbe bleibt der Tonwert. `split_rules()` („a“ gilt für beide, einzelne Verwendung hat Vorrang),
  `_spot_usage(scan, key)`, `plan_rules(rules, scan)` → (content, hides, renames): Prozessfarben je Verwendung im
  Inhalt; vorhandene Sonderfarben: gleiche Zuordnung (oder nur eine Verwendung vorhanden, ausgeblendete Kontur zählt
  als „egal“) → Umbenennen wie bisher; verschieden → Fläche (mit Bildern/Verläufen) umbenennen, Kontur im Inhalt auf
  eigenen Separation-Farbraum (`_spot_space(..., spot_arrays)`: ohne Lab Alternativfarbe+Funktion der Original-
  Sonderfarbe kopiert, Name = Zielname bzw. alter Name); neue Arrays in `protect`, `_rename_spots(..., protect)` lässt sie
  aus. `ColorUse.fpages/spages`. Dialog: `_build_rows()` (Farbe mit Fläche/Text+Bild/Verlauf und Kontur → Zeilen „f“ und
  „s“, sonst „a“), `_rules_for_rows()` (Regeln des Dokuments auf Zeilen abbilden), `_row_use()` (Text, Vorkommen,
  Seiten je Zeile); `self.keys` = Zeilen.
  (2) Zuordnungen speichern/laden: Zeile „Zuordnungen: Speichern … / Laden ▾“ (`b_save`, `b_load` QToolButton mit
  Menü `_fill_load_menu`: bis 25 Dateien des Ordners nach Datum + „Datei wählen …“), „Toleranz beim Laden“ (`cb_tol`,
  `TOLERANCES` 0/0,5/1/2 Prozentpunkte je Kanal, Einstellung `recolor_tol`, Standard 0,5, wird nach dem Dialog
  gespeichert). Datei `*.pvcolors` (JSON, `FILE_FORMAT = "PageView-Farbzuordnungen"`, version 1, created, source, alt,
  rules[]: use, kind spot|device|icc, spot / n + values (4 Stellen) + profile (ICC-Beschreibung), target + target_lab
  bzw. hide). `match_entry(e, tol)`: Sonderfarbe per Name (exakt, sonst `spotlib.norm` → ungefähr); Prozessfarben gleiche
  Kanalzahl, max. Kanalabweichung ≤ Toleranz, Rang (anderer Farbraum, Abstand) – Gerätefarbe ↔ ICC bzw. anderes Profil
  = ungefähr; `_compat()` für Verwendung; `load_file()`: genaue Treffer vor ungefähren, einzelne Verwendung vor „a“,
  `approx` je Zeile (≈ in der Zielspalte, Tooltip gespeichert/gefunden), `extra_lab` (Lab aus der Datei für Namen außerhalb
  der aktiven Bibliotheken, auch aus bestehenden Regeln; `_lab_for()`), Meldung „x von y gefunden, davon z ungefähr“, fehlende
  Einträge und Ziele außerhalb der Bibliotheken; wirksam erst mit „Übernehmen“. `Document.icc_name(space)` aus
  `SourceScan.icc_desc` (`recolor.icc_description()` liest Tag desc/mluc, `_note_icc()` im Scan).
  (3) Einstellungen → „Farbzuordnungen“: `_DirRow` (Ordnerwahl, „Automatisch“), Einstellung `recolor_dir`
  (leer = `recolor_dialog.default_save_dir()` = `%APPDATA%\PageView\Farbzuordnungen`).
  Getestet offscreen mit Testdateien (CMYK-Farbe als Fläche+Kontur, ICC-sRGB-Farbe, Separation „Avery849“ Fläche 50 %
  + Kontur 100 %): Fläche → PANTONE 185 C, Kontur nicht drucken; Sonderfarbe Fläche bleibt Avery849 (50 %), Kontur → 011
  (neuer Farbraum, Tonwert 1); Speichern und Laden in zweiter Datei mit M 99,6 statt 100: exakt 2 von 4, ± 0,5 % 4 von 4
  (2 ≈); Gerätefarbe ↔ ICC als ungefähr erkannt.

## PageView 1.3.0 – 1.3.7

- 1.3.0 (3.11.2026): Farben ersetzen. Neues Modul `pageview/recolor.py`: `scan_source()` liest mit pikepdf alle
  Farbangaben (g/G, rg/RG, k/K, sc/scn/SC/SCN in DeviceGray/RGB/CMYK und ICCBased N=1/3/4; Seiteninhalt und
  Form-XObjects, auch verschachtelt) → `SourceScan` (`page_colors[Seite] = {key: [Fläche, Kontur, Bild/Verlauf]}`,
  `form_keys`); Schlüssel `(Farbraum, Werte)` mit Farbraum "G"/"RGB"/"CMYK"/("ICC", Objektnummer, N), Werte auf
  4 Stellen. `_walk()` verfolgt Farbraum je Fläche/Kontur inkl. q/Q; beim Umschreiben (`rewrite=`) wird eine
  Treffer-Farbe zu `/PVSpotN cs 1 scn` (Kontur CS/SCN); folgt danach ein unveränderter sc-Wert, wird der ursprüngliche
  Farbraum per cs/CS wiederhergestellt. `rewrite_source()` schreibt nur Seiten/Formen mit zugeordneter Farbe neu (neue
  Separation-Farbräume als indirekte Objekte, in die jeweiligen Resources eingetragen), Bilder/Verläufe/Muster/
  Anmerkungen/Grafikzustände unverändert. `Document`: `rules` (Dokument-Schlüssel → (Name, Lab|None); ICC-Schlüssel
  je Quelle `("ICC", si, num, N)`), Rückgängig/Wiederholen mit `(pages, rules)`, `modified` über `_state()`,
  `colors()` (Positionen in PageView), `set_rules()`, `_apply_rules()` (Kopie je Quelle und Regelsatz in
  `%TEMP%\PageView\Farben`, `Source.view_path`/`variants`/`scan`, `Document.gen`), `write()` und alle Render-Aufrufe
  nutzen `view_path`; eingefügte Dateien bekommen die Zuordnung ebenfalls. Canvas-Items/Miniaturen mit `gen`
  (keine alten Bilder nach dem Ersetzen). Dialog `recolor_dialog.py` (`RecolorDialog`: Tabelle der Farben mit Farbfeld,
  Werten, Verwendung, Vorkommen, Seiten, Ziel; rechts Bibliotheksfarben über `spots.libs()` mit Suchfeld, je Name der
  erste Treffer; Zuordnen/Entfernen). `app.py`: `a_recolor` (Text „Farben“, Strg+Umschalt+F, Werkzeugleiste nach
  „Einfügen“, Kontextmenü), `recolor_dialog()`, `_busy()` (Fortschritt), `_reset_renders()`, `_drop_temps()` (Kopien
  früherer Dokumente löschen; `recolor.cleanup_old()` beim Start). Mit Zuordnung Dateiname-Zusatz „_spot“ beim
  Speichern (`_suggest_name("spot")`) und bei der Übergabe (`temp_target(..., suffix)`). Überdrucken bleibt unverändert.
  Build: `PySide6-Essentials` statt `PySide6` (build.bat deinstalliert `PySide6`/`PySide6-Addons` aus alter .venv),
  `opengl32sw.dll` und Qt-Übersetzungen außer `_de` werden gelöscht, ISCC bis zu 3 Versuche mit 5 s Pause.
- Test 1.3.0 (Nutzer): Ersetzung funktioniert; ProofView und Editor zeigen die Ersatzfarbe, PrintFactory Layout zeigt
  in der Vorschau die Alternativfarbe (alte Farbe), im Infofeld aber die Sonderfarbe.
- 1.3.1 (3.11.2026, vom Nutzer bestätigt): Auswahl „Alternativfarbe“ im Dialog (`cb_alt`, Einstellung `recolor_alt`,
  Standard „lab“): Bibliothekswert (Lab D50, Type-2-Funktion 100/0/0 → Lab, wie `_lab_spot` in ProofView) – damit zeigen
  auch Layout und Acrobat die Sonderfarbe; oder bisheriger Farbwert (Verhalten 1.3.0). `rules`-Werte sind
  `(Name, Lab|None)`, `_spot_space(..., lab)`.
- Geklärt 4.11.2026 (Testdatei `DCUM_Test_Editor.pdf` aus dem PrintFactory Editor, Farbe 011 aus „X-Film Normex D-CUM“):
  PrintFactory schreibt nur den Objektnamen „/011“ ohne Bibliotheksnamen (DeviceN `[/011]` mit Lab-Alternativfarbe,
  Typ-0-Funktion und `/Colorants`) – PageView schreibt denselben Namen, `spotlib.py` braucht keine Änderung.
- 1.3.2 (4.11.2026): Tabelle im Dialog: Überschriften wie die Werte ausgerichtet, „→ Sonderfarbe“ dehnt sich und zeigt
  „Name · Bibliothek“ mit Tooltip (Name, Bibliothek, Lab); `library_colors()` liefert zusätzlich `dups` (Name in mehreren
  aktiven Bibliotheken mit ΔE76 > `DUP_DE = 1.0`): Warnzeichen ⚠ in Liste und Tabelle, Warnzeile `warn`, Tooltip
  `_dup_tip` (Treffer der ersten Bibliothek gilt, wie vermutlich im RIP).
- 1.3.3 (4.11.2026): Fix – Dialog öffnete sich nicht bei ICC-Farben (CorelDRAW-PDF `Sk_sg_whd_410x410mm.pdf` mit
  eingebettetem ISO Coated v2): `ncomp`/`space_label` lasen die Kanalzahl an fester Position, im Dokument-Schlüssel
  steht sie aber an letzter Stelle (`space[-1]`). Fehler beim Aufbau des Dialogs werden jetzt gemeldet statt
  verschluckt.
- 1.3.4 (4.11.2026): Vorhandene Sonderfarben im Dialog (Anlass `A_klein_3x.pdf` aus InDesign, Separation „Avery849“,
  Alternativfarbe CMYK 0/97,4/58,8/0; der PF Editor zeigt dafür Lab 51,1/71,4/28,7 = Alternativfarbe über
  ISO Coated v2). `recolor.py`: `_Res.space` liefert `("SPOT", Name)` für Separation/DeviceN mit einer Farbe, Schlüssel
  `spot_key(name) = (("SPOT", name), ())` (unabhängig vom Tonwert), `spot_name_of`, `spot_alt_info` (Alternativfarbraum
  und Vollton aus Typ-2- oder Typ-0-Funktion, `_sampled_last`), `_res_spots` (Definitionen und Nutzung in Verläufen/
  Bildern als „Bild/Verlauf“); `SourceScan.spots`, `ColorUse.other`, `Document.spot_info()`. Zuordnen = Umbenennen
  (`_rename_spots`: alle Separation-/DeviceN-Arrays mit dem Namen in Objekten und Resources inkl. Formen, Verläufen,
  Bildern, Mustern; DeviceN-Attribute werden entfernt; Alternativfarbe Bibliotheks-Lab oder unverändert), Seiteninhalt
  und Tonwerte bleiben. Dialog: Sonderfarben zuerst, Status ✓ (in Bibliothek) / ≈ (ähnlicher Name) / ⚠ (nicht
  gefunden) über `spotlib.lookup`, Tooltip mit Bibliothekswert und Alternativfarbe der PDF.
- 1.3.5 (4.11.2026, vom Nutzer bestätigt): Spalten „Vorkommen“ und „Seiten“ mit Überschrift und Werten zentriert,
  je 16 px breiter. „⊘ Nicht drucken“ (`b_hide`, Regelwert `recolor.HIDE`): `_walk(..., hide=)` merkt je Fläche/Kontur,
  ob die aktuelle Farbe ausgeblendet ist (`_State.fh/sh`, `tr` = Textmodus), und ersetzt Malbefehle laut `_PAINT`
  (f/F/f*/S/s → n; B/B*/b/b* → nur der sichtbare Teil) bzw. setzt bei Text-Ausgabe (`Tj`/`TJ`/`'`/`"`) vorübergehend
  den Textmodus unsichtbar (3, mit Clip 7) bzw. nur Fläche/Kontur. Gilt für Prozessfarben und vorhandene Sonderfarben,
  Bilder/Verläufe bleiben; Statuszeile nennt ersetzte und nicht gedruckte Farben.
- 1.3.6 (5.11.2026, in 1.3.7 enthalten): „Übernehmen“ schließt den Dialog nicht mehr. `RecolorDialog.apply_requested`
  (Signal), Schaltflächen Apply („Übernehmen“) + Cancel („Abbrechen“), ohne Default-Schaltfläche (Enter im Suchfeld löst
  nichts aus); `_state()`/`dirty()`/`_applied`: Übernehmen nur bei nicht übernommenen Änderungen (Zuordnung oder
  Alternativfarbe) aktiv, Anzeige `applied_lbl` („Nicht übernommene Änderungen“ / „Übernommen ✓ – …“),
  `mark_applied(text)`; `reject()` (Abbrechen, X, Esc) fragt bei offenen Änderungen „Jetzt übernehmen?“ (Ja/Nein/
  Abbrechen). `app.py`: `recolor_dialog()` verbindet das Signal mit `_apply_recolor(dlg)` (bisheriger Anwende-Teil,
  Fehlermeldung mit dem Dialog als Eltern) und ruft nur noch `dlg.exec()`; Dialog bleibt modal. Bereits Übernommenes
  bleibt beim Schließen, Rückgängig mit Strg+Z. Die Dokument-Schlüssel bleiben nach dem Anwenden gleich (Scan der
  Originalquelle), daher kann der offene Dialog weiterarbeiten.
- 1.3.7 (5.11.2026, vom Nutzer freigegeben): Sonderfarben-Bibliotheken in PageView verwalten, gemeinsam mit ProofView.
  Neues Modul `spotlib_dialog.py` (`SpotLibDialog(cfg)`: Bibliotheksordner mit „…“/„Automatisch“, Liste mit Häkchen und
  Ziehen wie ProofView `_fill_libs`, „Alle an“/„Alle aus“, Zeile `dup_lbl` mit `count_dups()` = Namen in mehreren aktiven
  Bibliotheken mit ΔE76 > 1,0, Modus always/nolab, ähnliche Namen; `result_config()`). `spots.py`: `LIB_KEYS`,
  `proofview_settings_path()`, `save_proofview_config(cfg)` (liest die ProofView-JSON, ersetzt nur die fünf Schlüssel,
  schreibt über `.pageview.tmp` + `os.replace`; legt die Datei an, wenn es sie nicht gibt). `app.py`: `spot_libraries(parent)`
  (Dialog, speichern, True bei Änderung), `_libs_changed(cfg)` (`spots.configure` → `_configure_color`, Miniaturen und
  Seiten neu rendern); `recolor_dialog()` liest die Auswahl vor dem Öffnen neu (`_libs_changed()`) und übergibt
  `manage_libs=self.spot_libraries`. `recolor_dialog.py`: Schaltfläche „Bibliotheken …“ (`b_libs`) neben der Kopfzeile
  `lib_head` (mit „⚠ n doppelt“), `_load_lib()`, `_update_lib_head()`, `_manage_libs()` baut Liste, Tabelle und Warnungen
  neu auf und behält die Tabellenauswahl. `dialogs.py`: Einstellungen → Sonderfarben mit „Bibliotheken verwalten …“ und
  Kurzinfo (`_lib_text`, Ordner und Anzahl ausgeschalteter Bibliotheken). Anlass: Warnungen durch PANTONE M1/M2 neben M0.
  Einschränkung: Läuft ProofView, übernimmt es die neue Auswahl erst beim nächsten Start; bestätigt man vorher dort die
  Einstellungen mit OK, schreibt ProofView die alte Auswahl zurück (Hinweis im Dialog). Getestet offscreen mit drei
  CSV-Testbibliotheken (M0/M1/M2, doppelte Namen) – nach Abhaken von M1/M2 keine Doppel-Warnungen, übrige ProofView-
  Einstellungen bleiben erhalten.
- Hinweis Tests: die Werkzeugleiste bricht durch „Farben“ unter ca. 1460 px Fensterbreite zweizeilig um.

## PageView 1.2.1

- Sonderfarben mit Bibliothekswerten (ohne Ausgabesimulation): `spotlib.py` aus ProofView übernommen (identisch,
  siehe „Gemeinsame Module“). Neues Modul `pageview/spots.py`: `LibConfig`/`proofview_config()` lesen
  `spotlib_dir/_order/_off/_similar/_mode` aus `%APPDATA%\ProofView\settings.json` (sonst Standard =
  PrintFactory-Ordner); `configure()` (True bei Änderung → `_configure_color()` setzt den Renderer zurück),
  `libs()` lädt einmal (`preload()` beim Start im Hintergrund-Thread), `lookup()` mit Namens-Cache;
  `PagePatcher` liest die Seitenstruktur mit pikepdf (Ressourcen inkl. geerbter, ColorSpace, Shading, XObject
  Form/Image, Pattern; Objektnummern = PyMuPDF-xref) und ersetzt im PyMuPDF-Anzeigedokument per
  `update_object`/`xref_set_key` die Alternativfarbe von Separation bzw. DeviceN mit einer Farbe durch
  `[/Lab …]` + Type-2-Funktion Papierweiß (100/0/0) → Bibliotheks-Lab (wie `_lab_spot` in ProofView);
  Modus „nolab“ überspringt Lab-Alternativfarben. DeviceN-Mischungen bleiben bei der Alternativfarbe.
- `render.py`: `PdfOpener` hält je Datei zwei Dokumente (`docs[(Pfad, spot)]`), `page(path, index, box, spot)`
  patcht je Seite einmal beim ersten Rendern (`patched`), Patcher werden in `close()` geschlossen;
  `render_pil(..., spot=)`, Worker-Aufträge mit `spot`. `Document.spot`, `PageItem.spot`, Render-/Miniatur-
  Schlüssel und Meta mit `spot` (`canvas.py`, `app.py`); Druck und Druckvorschau folgen `doc.spot`
  (`print_pages(..., spot=)`).
- Bedienung: `a_spot` (Farbfächer-Icon `fan` in `icons.py`, wie ProofView; Taste S; checkable), `_set_spot` in
  `app.py`, Einstellung `spot_library` (Standard an, wird gemerkt). Einstellungsdialog nur mit Hinweis auf den
  Bibliotheksordner (gepflegt in ProofView → Einstellungen → Sonderfarben; seit 1.3.7 auch in PageView verwaltbar).
- Hinweis zum Testen ohne Bildschirm: `QTest.qWait` gibt den GIL nicht frei – der Render-Thread blieb bei
  `pikepdf.open` stehen. In Tests mit `QEventLoop` + `QTimer.singleShot` warten; im Programm (app.exec) kein Problem.

## PageView 1.2.0

- Anzeige Endformat / ganze Seite: neues Modul `pageview/boxes.py` (`PageBoxes` je Seite: Media-, Crop-, TrimBox,
  /Rotate, /UserUnit; `box(mode)` = TrimBox ∩ MediaBox bzw. ohne TrimBox die CropBox; `apply()` setzt die CropBox
  nur im Speicher per `set_cropbox`; `inner_in_media()` = Endformat-Rahmen in der Media-Anzeige; `describe()` = Text
  für Statusleiste/Tooltip). `Document.box` (TRIM/MEDIA), `Document.size(ref, box)`, `Document.boxes(ref)`;
  `Source.boxes` ersetzt `sizes`. `render_pil(..., box=)` und `PdfOpener.page(path, index, box)` (merkt die
  ursprünglichen Boxen je Seite), Worker-Aufträge mit `box`; Render- und Miniatur-Schlüssel enthalten die Box.
  `PageItem.box`/`frame` (blaue Linie `TRIM_COLOR`, kosmetischer Stift) in `canvas.py`; `text.page_words(..., box)`.
  Umschalter `a_box` (Text „Trim“/„Media“, Taste B, Datei-Menü, Kontextmenü der Seite), `_set_box` in `app.py`,
  Einstellung `page_box`.
- Druckdialog: „Seitenformat: Endformat (TrimBox) / Ganze Seite (MediaBox)“ (`cb_box`, Einstellung `print_box`,
  `print_pages(..., box=)`), unabhängig von der Anzeige.
- Bildschirmtastatur bei Touch: neues Modul `pageview/osk.py` (`TouchKeyboard`: App-Eventfilter merkt
  Touch-Eingaben, `focusChanged` → bei Eingabefeld nach Touch einblenden, sonst ausblenden, wenn selbst
  eingeblendet; Windows-COM über ctypes: `ITipInvocation::Toggle`, Sichtbarkeit über
  `IFrameworkInputPane::Location`, Fallback Fenster „IPTip_Main_Window“, sonst TabTip.exe starten). Enter im
  Seitenfeld setzt den Fokus zurück auf die Seite (`_page_spin_done`). Einstellung `touch_keyboard`
  (Einstellungen → Touchscreen).

## PageView 1.1.9

- Text markieren und kopieren: neues Modul `pageview/text.py` (Wörter per PyMuPDF erst beim
  Markieren, je Seite und Drehung gecacht, eigenes Text-Dokument, `release()` vor dem Überschreiben).
  Textmodus T in `canvas.py`/`app.py`: Ziehen, Doppelklick = Wort, Dreifachklick = Zeile, Strg+A,
  Strg+C, Kontextmenü „Text der Seite kopieren“; Touch: Ziehen markiert, Doppeltippen = Wort (`touch.py`).
- Helles Design: Trennlinie im Vergleich heller (`QSplitter::handle` #e4e6ea in `app.py`, pf_style unverändert).
- build.bat: `call` in der `for /f`-Zeile (Setup bekommt wieder die Versionsnummer);
  `--exclude-module pymupdf.layout --exclude-module pymupdf4llm --exclude-module onnxruntime`, entfernt
  Reste von PyMuPDF 2.0 aus der .venv; requirements: `pymupdf>=1.24,<1.29` (wie ProofView).

## ProofView 2.0.11 – 2.0.16

- 2.0.11: Messwerte im Druckermodus mit PMM: jede Tinte eine eigene Zeile (Light-Tinten getrennt,
  Namen/Reihenfolge aus der PMM wie in PrintFactory „Inspect Job“; `pmmlin.Linearization.split`).
  build.bat: `--exclude-module pymupdf.layout --exclude-module onnxruntime` (wie PMM-Analyzer);
  requirements: `pymupdf>=1.24,<1.29` (PyMuPDF 2.0 startet im Build sonst nicht).
- 2.0.12: Text markieren und kopieren wie PageView 1.1.9 – neues Modul `proofview/text.py`
  (Wörter per PyMuPDF erst beim Markieren, je Seite gecacht, PDF nur kurz geöffnet),
  Werkzeug „text“ in `viewer.py`, Schaltfläche/Taste T, Strg+C, Strg+A, Strg+Umschalt+C
  (auch im Menü „Datei“). Preflight: „Fehlende Ressourcen“ (ExtGState, XObject, Font, Shading,
  auf die der Inhalt verweist, die aber fehlen) als Warnung unter „Dokument“.
- 2.0.13: Rechtsklick im Textmodus = Kontextmenü (Kopieren, Alles markieren, Text der Seite
  kopieren, Textmodus beenden, Seite einpassen); ohne Textmodus fixiert er weiter die Messwerte.
- 2.0.14: Preflight „Schwarze Fläche überdruckt Inhalt“ (`_black_overprint_checks` in `preflight.py`):
  gefüllte Flächen auf Überdrucken mit K ≥ 95 % (auch Tiefschwarz, DeviceGray, Separation „Black“),
  ab 4 cm² und 5 mm Breite/Höhe, nur wenn vorher gezeichneter Inhalt mit Farbe darunterliegt (`_has_ink`).
  Nach dem Rendering (`_blackop_tac` in `app.py`): Farbauftrag in der Fläche inkl. Sonderfarben;
  Flächen ohne Absatz (< 5 %) entfallen, bleibt keine → Info „ohne Auswirkung“. Grenzwerte in
  `settings.py` (`blackop_k`, `blackop_min_cm2`, `blackop_min_mm`) und Einstellungen → Prüfung.
- 2.0.15: Doppelkontur-Prüfung (`find_overlaps` in `outline.py`) korrigiert: zweites Stück wird auf die
  Gerade des ersten projiziert (vorher eigene Achse je Stück → auf großen Formaten Fehlalarme bei
  aufeinanderfolgenden Kurvenstücken); Vorauswahl mit weiten Klassen (`DBIN`); kurze Rückläufe im
  selben Pfad (< 6 mm entlang des Pfads, `LOCAL_BACKTRACK_PT`) zählen nicht.
- 2.0.16: neues Programm-Icon „Gamutkörper mit großer Lupe“, freigestellt mit grauer Begrenzung
  (`proofview.ico` 16–256 px, `proofview/icon.png` 256×256); `__version__` 2.0.16, Docstring von `app_icon()`
  angepasst. Auslieferung als komplette ZIP (die erste Overlay-ZIP führte zu „No module named 'proofview.app'“).
  Das Icon-Skript liegt nicht im Projekt (Binärdateien nur in der ZIP).

## ProofView 2.0.17 – 2.0.23

- 2.0.17: Format & Beschnitt zeigt Endformat und ganze Seite (alle Boxen mit Abstand zur MediaBox, Beschnitt
  um die TrimBox; `_format_checks` in `preflight.py`). Sonderfarben-Auszüge in Farbe und Deckung wie gedruckt
  (`_spot_sep_image` in `app.py`; Weiß/Lack über `outline.finish_kind`, Murray-Davies-Fallback
  `spot_separation_image` in `render.py`). Anklickbar nur, was in der aktuellen Ansicht sichtbar ist
  (`_visible_in_view`: ausgeblendete Ebenen nie, Auszüge nach Kanalwert bzw. Pixel). Icon mit hellgrauer
  Lupe (#D0D4DA; Binärdateien nur in der ZIP).
- 2.0.18: Sonderfarben-Auszüge mit exakter Tint-LUT wie der Softproof (`spots.tint_lut`, `spot_alternates`,
  `_alt_sep_image`). Preflight je Sonderfarbe: Alternativfarbe der PDF mit Werten und Lab (über Referenz-CMYK;
  Hinweis ohne Output Intent), Bibliothekswert, Warnung ΔE00 > 10 zwischen Alternativfarbe und Bibliothek,
  Warnung bei auffälligen Namen (`spotlib.name_problems`), Hinweis bei DeviceN-Mischungen
  (`spots.devicen_mixes`) – alles in `spot_gamut_findings`. Klick: reine Konturen nur auf der Linie
  (`sgeo` in den Objekten, ± 3 px + halbe Linienbreite), Alt+Klick überspringt Konturen; Esc hebt die
  Objektauswahl auf (`_clear_selection`). Neues Modul `spotlib.py`: Sonderfarben-Bibliotheken (.cxf/.csv) aus
  `C:\Users\Public\PrintFactory\Libraries` (Einstellungen `spotlib_dir/_order/_off/_mode`), Liste mit Häkchen
  und Reihenfolge (oberste gewinnt), Modus „always“ (Standard) / „nolab“; ersetzt die Alternativfarbe in der
  Anzeigekopie (`_strip_devicen_attributes(..., extlib, extmode)`, `_lab_spot` in `render.py`).
- 2.0.19: Folienbibliotheken mit nur `ReflectanceSpectrum` werden gelesen: Lab D50/2° nach ASTM E308
  (`spotlib.spectrum_to_lab`, Gewichte 380–730 nm/10 nm; Gegenprobe 751C-306 = PrintFactory-Lab).
  Ähnliche Namen („PANT/PMS/P 2955 C“, „2955 C“ → PANTONE 2955 C, `similar_key`, `lookup(..., similar=True)`,
  Einstellung `spotlib_similar`) nur für die Anzeige, Preflight-Warnung „nur ähnlich zu …“, Messwerte mit
  „· Bibliothek (ähnlicher Name)“. Schalter „Sonderfarben: Bibliothek / PDF“ (Farbfächer-Icon `fan` in
  `icons.py`, `_toggle_spotlib`/`_apply_spot_display`, nicht gespeichert). Eigener Einstellungsreiter
  „Sonderfarben“; „Sonderfarben-Definition“ heißt jetzt „Mehrfach definiert: Colorants-Eintrag (wie im RIP) /
  Alternativfarbe des Objekts (wie Acrobat)“.
- 2.0.20: Sonderfarben-Preflight über `spot_rating` (drei Stufen; INFO bei „knapp“, WARN bei „außerhalb“;
  Details mit CMYK bzw. Tinten inkl. PMM-Linearisierung über `_ink_rows_for_lab`); `spots.reproduce` nutzt
  ebenfalls `spot_rating.predict`. Beschnitt nach Inhalt (`_bleed_content_checks`, `_weigh_no_bleed` in
  `preflight.py`): WARN „randabfallend ohne Beschnitt“ (Flächen/Bilder bis ±0,2 mm an der TrimBox, weniger als
  Mindestbeschnitt hinein, nicht durch ein anderes Objekt mit vollem Beschnitt gedeckt; Boxen markiert), INFO
  „knapp vor der Schnittkante“ (0,2–1 mm, Länge ≥ 5 mm), „kein Beschnitt“ ohne randabfallendes Motiv nur INFO
  („nicht nötig“), sonst Zusatz zum Platz in der MediaBox. Fenster koppeln: neues Modul `link.py`
  (QLocalServer/QLocalSocket „ProofView-Link-<user>“, JSON-Zeilen; erste Instanz Server, Übernahme bei Ausfall),
  Kettensymbol `link` in `icons.py`, `_on_link_toggled`/`_link_*` in `app.py` (Zoom, Mittelpunkt relativ zur
  TrimBox, Seite, Drehung, optional Ansichtsmodus `settings.link_mode`; Mauszeiger als blaues Kreuz
  `viewer.set_remote_cursor`, Messpunkt/Pin synchron; neue Datei sendet „hello“ und übernimmt die Ansicht).
  „In zweitem Fenster öffnen“ (`open_second_window`, `QProcess.startDetached` mit `--link --follower
  --screen=x,y`, `place_half`), `set_compact_bars` (ohne „Profil:“/„Ansicht:“, Drehen nur Strg+L/R, im
  Folgefenster ohne Zoom-Schaltflächen; Tastenkürzel über `_win_shortcut`), Folgefenster mit eingeklapptem
  Preflight, Messwerte bleiben sichtbar (gekoppelt). build.bat: `--hidden-import PySide6.QtNetwork`.
- 2.0.21: Messwerte-Panel: Sonderfarbennamen mit Bibliotheksvermerk wurden bei eingeschalteter Bibliothek so breit,
  dass die Wertspalte rechts abgeschnitten wurde (Prozentwert fehlte). Jetzt Name mit Zeilenumbruch, Vermerk
  „· Bibliothek“ in eigener Zeile (`<br>`), Spalte 0 dehnbar, Wertspalte nie umbrechend (`_dens_rows`,
  `dens_grid.setColumnStretch`). Farbdarstellung ohne Bibliothek bewusst unverändert (CMYK-Alternativfarbe über
  Referenzprofil). Icon: hellgraue Lupe (Variante mit hellerem Rand) neu erzeugt, Binärdateien nur in der ZIP.
- 2.0.22 (1.11.2026, vom Nutzer bestätigt): Druckerprofil Produktion/Proofing. Neue Einstellung `printer_intent`
  („relative“ = Produktion, „absolute“ = Proofing wie PrintFactory; Einstellungen → Farbe → „Druckerprofil“), „Rendering
  Intent RGB → Ausgabe“ (`rgb_intent`) gilt im CMYK-Modus und bei Produktion (3 → 1). Migration `settings_rev` 3: altes
  `rgb_intent == 3` → `printer_intent = absolute`, `rgb_intent = 1`. `app.eff_intent()` (Druckermodus Proofing immer 1).
  Proofing: Ghostscript rendert relativ, danach `render.apply_paper_scale` (ProPhoto → XYZ · k → ProPhoto, 16 Bit) mit
  `paper_scale_factors(ref, printer)`: k = min(wtpt Referenz / wtpt Medium, 1) je XYZ-Kanal; k überall ≥ 0,998 → None
  (Referenzpapier heller als Medium → auf Medienweiß begrenzt, rechnet wie Produktion). `RenderResult.intent`/`paper_scale`;
  Bildschirm, `_ink_split`, `_printer_tac` nutzen dieselben Daten (mit Papiersimulation bekommt auch unbedrucktes Papier
  Tinte). Ursache vorher: absolut trug den ISO-Papierton (L 95) als Farbe nach ProPhoto, `icclut.PrinterLut` nahm B2A1
  ohne Weißanpassung → Tinte auf Papierton (drk3 Warm Gray 4C 29,8 %, OJ-3551: 13,4 % statt 8,4 %; jetzt 8,4 %).
  `icclut`: `read_wtpt`, `media_white_lab`, `abs_to_rel` (für intent 3, derzeit von der App nicht genutzt).
  Messwerte: „inkl. Papiersimulation <Referenz>“, Statuszeile „Druckermodus · Proofing/Produktion“. Bibliothek aus
  (Schalter „PDF“): je Sonderfarbe Ersatzfarbe an der Messstelle (`_ersatz_rows`: CMYK aus der Tint-LUT mit Zeile
  „Ersatz-CMYK über <Profil> (<Hinweis>)“ aus `ersatz_ref()`; Lab/RGB/Grau mit Werten, im CMYK-Modus „→ im Ausgabeprofil“
  per LittleCMS mit `eff_intent`, im Druckermodus „direkt ins Druckerprofil“; mehrere DeviceN-Mischfarben an der Stelle
  als eine Zeile „Mischung“, Näherung 1−Π(1−c)). Preflight-Alternativfarbe nennt Profil, Hinweis und Rechenweg
  (`spot_gamut_findings(..., ref_note, ref_intent)`). Getestet mit drk3/OJ-3551 und künstlich aufgehelltem Medium.
- 2.0.23 (2.11.2026, vom Nutzer bestätigt): Bilder und getrennte Intents.
  Bilder: neues Modul `imagedoc.py` (`IMAGE_EXT` .jpg/.jpeg/.jpe/.png/.tif/.tiff, `read_entry` → `ImageEntry` mit
  Pixelmaß, Farbraum, Bittiefe, ICC (nur wenn passend zum Farbraum), Datei-dpi, Alpha, TIFF-Ebenen (Tag 37724),
  Seitenzahl, EXIF-Ausrichtung; `ImageDoc(paths, ppi, work_dir("images"))`: `build_base()` einmal je Bildsatz
  (JPEG unverändert als DCTDecode, Adobe-APP14-CMYK mit `/Decode [1 0 …]`; sonst Flate, Alpha als SMask,
  16-Bit-Grau als 16 Bit, Lab mit Decode), `pdf_for_sizes()` schreibt nur MediaBox/TrimBox und Platzierung neu
  (Dateiname mit Größen-Hash); `entry_findings`; `clean_work` nach 24 h). App: `open_images`, `open_paths`
  (Öffnen-Dialog mit Mehrfachauswahl, `viewer.files_dropped`, Befehlszeile), `open_file(path, _img, _page)`,
  `self.image_doc`, `source_path()` (Original für Bericht, PrintFactory, Fenstertitel, Zuletzt geöffnet),
  `_open_paths_now()` fürs zweite Fenster. Ausgabegröße: Einstellung `image_ppi` (120, Einstellungen → Prüfung),
  Schaltfläche `size_btn`/`a_size` neben „Ansicht“ („19,1 × 12,7 cm · 120 ppi“) → `dialogs.ImageSizeDialog`
  (Breite/Höhe/ppi gekoppelt, „für alle Bilder“) → `set_image_size` lädt neu (Zoom/Drehung zurück).
  Preflight bei Bildern (`_image_findings`): Farben-Einträge bleiben (Titel „Bild n:“), Dokument/Format/Schriften/
  Bilder der Hülle ersetzt durch Bild-Einträge (Auflösung gegen `img_ppi_warn/error`). installer.iss: Aufgabe
  `imgopenwith` (ProgId `ProofView.Image`, „Öffnen mit“ für die fünf Endungen); build.bat `--hidden-import
  proofview.imagedoc` und ISCC bis zu 3 Versuche (Fehler 110 auf dem OmniBook, wie ArgyllCal).
  Getrennte Intents: Einstellung `cmyk_intent` („Rendering Intent CMYK → Ausgabe“; Migration `settings_rev` 4:
  = bisheriges `rgb_intent`, 3 → 1). `app.eff_cmyk_intent()`; `render(..., cmyk_intent)`: verschieden →
  Ghostscript-`-sSourceObjectICC` (`render._soi_args`: Profile in den Arbeitsordner kopiert und relativ angegeben,
  GS läuft dort – die Datei wird an Leerzeichen getrennt). Zeilenformat getestet mit GS 10.07: RGB
  `Graphic_RGB <icc> <intent> <bpc> <override>`, CMYK `Graphic_CMYK <icc> <intent> <bpc> <preserveK> <override>`
  (falsche Feldzahl → „unknownerror in .setuserparams2“). Druckermodus: CMYK-Zeilen mit Referenzprofil im
  ProPhoto-Durchgang, dazu ein Maskendurchgang mit `iccgen.build_marker()` (RGB → reines ProPhoto-Grün, override 1
  auch für ICCBased) → `RenderResult.rgb_mask`, `rgb_intent`; `Proofer.proof_result` setzt zwei Transformationen
  per Maske zusammen (`_printer_proof`), `_printer_lut(intent, res)` mit Cache `_luts`, `_ink_split`/`_printer_tac`
  wählen je Pixel. CMYK-Modus: nur mit eigenem DeviceCMYK-Profil (CMYK-Zeilen mit diesem Profil, BPC laut
  Einstellung). Lab, Grau, Sonderfarben zählen im Druckermodus zum CMYK-Intent.
- Offen: Datei „Custom Colors“ im Bibliotheksordner ist ein PrintFactory-Binärformat (nicht gelesen; braucht
  Musterdatei mit bekannten Lab-Werten). Allgemeine Überdruck-Warnungen zurückgestellt.

## PMM-Analyzer 2.4.x – 2.7.x

- Installer wie ProofView/PageView: `build.bat` + `installer.iss` (ersetzt `build_windows.bat`).
- Certify-Report-Auswertung (Ansicht „Zertifizierung“): `pf_certify.py` (PDF einlesen,
  PyMuPDF wird erst bei Bedarf geladen) und `certify_view.py` (Auswertung, Diagramme, Report-Abschnitt).
  Im Build ist `pymupdf.layout` ausgeschlossen (sonst Startfehler im installierten Programm).
- 2.5.0: Zertifizierungsansicht überarbeitet – Auswahl nur als dünne blaue Outline (Delegate in
  `pmm_analyzer_gui.py`, `pf_style.py` unverändert), Auswertung als Liste (rot nur über Toleranz),
  dünne Trennlinien, Diagramm als Overlay (Schaltfläche/Strg+D), Filter „Alle außer Sonderfarben“.
- 2.5.1: Neue Spaltenreihenfolge der Messwerttabelle (Feld · Referenz · Farbfelder · Messung · Delta;
  im A/B-Vergleich inkl. ΔL*), Outline 2 px, Farbfelder mit Monitorprofil (neues Modul
  `monitor_color.py`, Pillow/ImageCms; Einstellung unter Datei → Einstellungen; nur Zertifizierungstabelle).
- 2.5.2: Überschriften linksbündig (Zahlenspalten ebenfalls), Referenz-Farbspalte abgesetzt
  (Abstandsspalten in der Tabelle), „ΔBA“ statt „Differenz B−A“, Seitenleiste per ▸/◂ und F9
  ein-/ausklappbar (wird gemerkt, `sidebar_visible` in settings.json).
- 2.5.3: Optionen der Seitenleiste (Reports A/B, Diagramm, Feldfilter, „Certify-Report hinzufügen“)
  in den oberen Bereich neben die Auswertung verlagert (immer sichtbar); Diagramm-Hinweis als Tooltip.
- 2.5.4: Abstandsspalten korrigiert (`setMinimumSectionSize(1)`, sonst weitet Qt schmale Spalten auf);
  Abstand zum Messtext 24 px; Lücke Ref | A/B nur im A/B-Vergleich (Spalte 3 ausgeblendet beim Einzelreport).
- 2.5.5: Lücke zwischen Referenz- und A/B-Farbfeldern im Vergleich 12 px.
- 2.5.6: Werkzeugleiste „Tonwertkurven“ → „Linearisierung“; Umschalter Tonwert / L*-Verlauf über dem
  Diagramm (`draw_tone_curves(..., mode="tone"|"lstar")` in `pmm_analyzer.py`; Ausgabe folgt der Darstellung,
  HTML-Report bleibt Tonwert).
- 2.5.7: Erklärtext der Linearisierungs-Seitenleiste folgt der Darstellung; Lücke Ref | A/B im Vergleich 7 px.
- 2.5.8: Auswertungsliste mit Toleranz nur einmal rechts (A/B); Kennzahlen je Feldfilter (`MODE_KEYS`,
  `summary_rows` in `certify_view.py`; „Primärfarben (CMYK)“ = Mittelwert C/M/Y/K bei „Alle außer
  Sonderfarben“ und „Primärfarben“, sonst Report-Wert); Zeile + Filter „Sonderfarben außerhalb Farbraum“
  (`spots_outside_gamut`: Referenz-Lab gegen konvexe Hülle des PMM-ICC, Toleranz 0,5); A/B-Tabelle mit allen
  Feldern beider Reports (`compare_patches(outer=True)`, fehlend „–“; HTML-Report bleibt bei Feldern in beiden);
  Einstellungen → Ordner (`pmm_dir`/`report_dir` in settings.json als Startordner der Öffnen-Dialoge);
  Dateikarten: „Erstellt“ (`<Creation>`) und Tinten abgekürzt (`_ink_abbr`).
- 2.6.0: 3D-Gamut: Optionen in festem (nicht scrollendem) Bereich oben in der Seitenleiste (`opt3d` in `sl`,
  Hinweis `opt3d_hint` scrollt); Sonderfarben aus dem Certify-Report im 3D-Gamut (`_draw_spots_3d` in
  `pmm_analyzer.py`: Ring = Referenz, Punkt = Messung mit Rand A/B, Raute = Profil-Vorhersage; Tooltip per
  `_on_3d_motion`); neues Modul `icc_predict.py` (Lab → B2A0 → A2B0 → Lab, mft2/lut16; in build.bat als
  hidden-import). HTML-Report-3D enthält die Sonderfarben nicht.
- 2.6.1: 3D-Sonderfarben-Drop-Down um „Nur außerhalb“ und einen Filter für Profil-erreichbar/Messung-daneben
  erweitert (`_spot_data`); im A/B-Vergleich Checkboxen „Report A“/„Report B“ (`chk_spot_a/b`, `spot_ab`);
  Linearisierungs-Seitenleiste kompakt (Kanäle als Kürzel in Raster, `QGridLayout`, voller Name als Tooltip),
  Erklärtext als Tooltip von „Tonwert“/„L*-Verlauf“ (`_update_curve_help`); Tinten-Kürzel einheitlich
  C/LC/M/LM/Y/K/LK/O/R (`_INK_ABBR`).
- 2.6.2: Filter heißt „Profil innerhalb, Messung über dE4 Toleranz“ (`SPOT_OVER_DE = 4.0`): Referenz nicht außerhalb
  (Hülle), dE00 Vorhersage ↔ Referenz ≤ Spot-Toleranz, Report-dE der Messung > 4; „?“-Schaltfläche ganz rechts
  in der Werkzeugleiste, F1 (`btn_help`, `_show_help`, `HELP_HTML` in `pmm_analyzer_gui.py`).
- 2.6.3 / 2.6.4: Versuche, die Zacken der 3D-Hülle durch Abschneiden zu glätten – fehlerhaft (echte Gamutpunkte,
  z. B. Gelb 9809-09 100 %, lagen sichtbar außerhalb der gezeichneten Fläche). Nicht verwenden; ersetzt durch 2.6.5.
- 2.6.5: Hülle im 3D-Gamut nur aufgefüllt, nie abgeschnitten (nur Darstellung): `_smooth_surface` in
  `pmm_analyzer.py`, aufgerufen in `gamut_surface`. Hüllvolumen und `spots_outside_gamut` bleiben bei der
  ungeglätteten konvexen Hülle. Hintergrund: PMM-Profile haben 6 Kanäle × 6 Stufen (46 656 Knoten), Verdichten
  ändert die konvexe Hülle nicht (`_dense_gamut_points` greift nur bis 4 Kanäle); die Zackenspitzen sind echte
  Knoten, die Zacken an der Silhouette sind Facetten der konvexen Hülle des groben Gitters.
- 2.6.6: Zwei Certify-Reports vergleichen bei nur einer geladenen PMM: ohne PMM B wird der erste Report Slot A,
  ein weiterer (anderer) Report Slot B (`_add_certs`, `_reassign_certs` behält `_slot`); Slot B nutzt dann
  Kalibrierung/Profil von PMM A (`_cal_prof_cert(tag)` statt `_cal_prof(tag)` an allen Report-Stellen:
  `_spot_data`, `_cert_entries`, Cert-Info, `_cert_outside`, Seitenleisten-Varianten). Mit zwei PMMs
  unverändert (`certify_view.best_slot`).
- 2.6.7 (durch 2.6.8 ersetzt): Sonderfarben-Checkbox entfällt, Dropdown `combo_spots` beginnt mit „Aus“ (Key `off`,
  Standard; `_spots_on()`); 3D-Hülle mit 90 × 180 Strahlen abgetastet (`SURFACE_N_L/N_H`).
- 2.6.8: 3D-Hülle zwischen den Spitzen geglättet (nur Darstellung): `_smooth_surface` füllt zuerst die Täler bis zur
  Einhüllenden durch die Spitzen (Dilatation `maximum_filter`, `SURFACE_FILL_EL/HUE = 9/7`, höchstens
  `SURFACE_FILL_MAX = 25` über der Hülle), glättet danach mit Gauß (`SURFACE_SIGMA_EL/HUE = 1.5/2.0`,
  `SURFACE_SMOOTH_PASSES = 5`) und hebt nach jedem Schritt wieder auf mindestens die konvexe Hülle; zu den Polen
  mit cos² verjüngt (Schwarz/Weiß fest). Anhebung im Test im Mittel 3,6 (ISOcoated 2,8), max. 25 Lab-Einheiten.
  Braucht scipy (`gaussian_filter`, `maximum_filter`; bereits Abhängigkeit).
- 2.6.9: Anzeige der Dot-Gain-Korrektur aus der PMM (`<TonalCorrection>` in `PrinterCalibration.xml`: Master unter
  `Linearization/Settings`, je Tinte unter `Color/Settings`; Knoten `<Node X Y>`, Werte 0–1): `_parse_tonal`,
  `_tonal_active`, `tonal_corrections`, `tonal_inner_text` und `draw_dot_gain` in `pmm_analyzer.py`; neue
  Diagrammansicht „Dot Gain“ (Ausgang − Eingang in %-Punkten, Master immer sichtbar, A durchgezogen, B gestrichelt,
  PCHIP) neben „Tonwert“/„L*-Verlauf“, Zeile „Dot Gain“ in der Dateikarte (aktiv: Master, M, Y / linear),
  Abschnitt „Dot-Gain-Korrektur (aus der PMM, Eingang→Ausgang in %)“ in Ausgabe und HTML-Report (einzeln und
  Vergleich). 3D-Gamut: Zwei-Finger-Wischgeste auf dem Touchpad dreht die Ansicht um die L-Achse
  (`eventFilter` auf dem Canvas, horizontal dominante Wheel-Events, `TOUCH_ROTATE_DEG = 6.0` je 120 Einheiten,
  Vorzeichen umkehren = Richtung wechseln). Icon G (3D-Gamutkörper mit grauer Hülle und Kurvenfeld auf dunklem
  Rundquadrat; Binärdateien nur in der ZIP).
- 2.6.10: Sonderfarben-Bewertung wie ProofView über das gemeinsame Modul `spot_rating.py` (in build.bat als
  hidden-import): `certify_view.spot_ratings` (ΔE, Stufe, Vorhersage je Sonderfarbe, relativ farbmetrisch
  B2A1/A2B1 statt `icc_predict` B2A0/A2B0), `spots_outside_gamut` liefert jetzt (nicht im Farbraum, Anzahl,
  davon knapp) statt konvexer Hülle; Auswertung „Sonderfarben nicht im Farbraum: x von n (davon y knapp)“,
  Filter/3D-Auswahl „Nicht im Farbraum (knapp + außerhalb)“, Tooltip mit `spot_rating.label`, Filter „overtol“
  schließt nur „außerhalb“ aus. `icc_predict.py` bleibt im Ordner, wird aber nicht mehr importiert.
- 2.7.0: Laminat-Modell. Neues Modul `laminat.py` (in build.bat hidden-import): `fit(rep_ol, rep_lam)` bestimmt
  XYZ_Laminat = τ·XYZ_ohne + F je Kanal (kleinste Quadrate über alle gemeinsamen Felder) mit Modellfehler, roher
  Abweichung, Crossover-L*, Zonentabelle (Lichter >80, Mitten 55–80, Tiefen 35–55, Dunkel ≤35) und Einstufung je
  Feld (`ok` korrigierbar = bei idealer Korrektur ΔE00 ≤ 1, `paper` Papierweiß-Grenze, `black` Schwarzboden);
  `check()` Plausibilitätshinweise, `report_html()`, `chart_png_b64()` (ΔL*/Δb* über L*). GUI: Ansicht „Laminat“
  (Strg+5, `btn_v_lam`/`act_v_lam`, `_build_lam_view`, `_refresh_lam`, `_swap_lam`; Dropdowns ohne/mit Laminat aus den
  geladenen Reports A/B, Tausch-Schalter; Aufruf auch aus `_refresh_cert`/`apply_theme`). Validierung mit den
  Reports vom 27.10.: τ 0,881/0,884/0,845, ΔE00 2,95/7,57 → Modellfehler 1,12/3,88. Icon G freigestellt: ohne
  Rundquadrat, Kurvenfeld unten rechts mit hellgrauem Rand, Gamutkörper mit einfarbiger glatter grauer Kontur wie
  das ProofView-Icon (Binärdateien nur in der ZIP; Icon-Skript nicht im Projekt, aus dem 2.6.9-Icon freigestellt).
- 2.7.1: Kurvenvorschlag und Simulation (`laminat.py`). `_Model(rep_unlam, rep_lam)` = Vorwärtsmodell: Kurvenänderung
  verschiebt den effektiven Tonwert je Tinte (Master + Kanalanteil), Wirkung je Prozessfeld im Produktmodell
  (Empfindlichkeit d ln XYZ/d Tonwert aus den Einzeltintenrampen des unlaminierten Reports), Laminat
  `XYZ_neu = XYZ_lam + τ·XYZ_ohne·(exp(Δ)−1)`. `suggest(rep_target, rep_unlam, rep_lam, curves)` optimiert Master und
  Kanalkurven (C/M/Y/K) an den Stützpunkten `NODES = 10/20/40/70` per `scipy.optimize.least_squares` (soft_l1,
  Regularisierung `OPT_REG_MASTER = 0,15` / `OPT_REG_CHANNEL = 0,6`, Grenze ±8 Punkte, `DAMP = 0,85`) auf ΔE00 zum
  Ziel (unlaminierter Report OHNE Kurven); `_clamp_curve`: Steigung 0,65–1,5, Master bei 10 % nie unter 6,5
  (Tonwertabrisse), Rundung auf 0,5; Rückfall `_suggest_ramps` (Einzelrampen-Inversion + Graubalance) ohne scipy;
  `suggestion_text`/`suggestion_html`. `simulate(rep_unlam, rep_lam, sugg)` liefert einen simulierten Report (Kopie des
  laminierten mit neuen Messwerten, dE/dL/da/db, Kennzahlen aus den Feldern neu; Primaries/Grays als Veränderung eines
  Näherungssatzes; Sonderfarben unverändert). GUI: Ansicht „Laminat“ mit Auswahl „Ziel (ohne Laminat, ohne Kurven)“ und
  „Vorschlag kopieren“; Zertifizierung: Schaltfläche „Simulation“ neben „Diagramm“ (`btn_cert_sim`, `_toggle_cert_sim`,
  `_lam_select`, `_lam_curves`, `_sim`; `_cert_reps()` liefert bei aktiver Simulation A = laminierter Report, B =
  Simulation; Reset bei neuen Reports). Erreichbarkeits-Rechnung korrigiert (ΔE 29 bei 0/100/0/100 war ein
  Klemmartefakt: je Kanal geklemmt ergab nicht existierende Farben; jetzt höchstens das beste gemessene Druckbild).
  Probe: aus dem ersten Report-Paar (ohne Kurven) Master 7,5/18/37,5/70, M 12/22/42, Y 7/16,5/39 ≈ empirisch
  gefundene Werte; Simulation für den Handwerte-Stand ΔE00 2,15 zum Ziel, gemessen 2,17.
  Messstand und Verworfenes (Master 10→3): `claude/laminat-messung-2026-10-28.md`.
- 2.7.2: Linearisierung ▸ „Simulation“ (`btn_mode_sim`, Modus `sim`; `_sim_curve_data()` in `pmm_analyzer_gui.py`,
  `draw_dot_gain(..., sim=)` / `_draw_dot_gain_sim` in `pmm_analyzer.py`): das Dot-Gain-Diagramm zeigt den Kurvenvorschlag
  der Ansicht Laminat (aktuell dünn, Vorschlag gestrichelt mit Stützpunkten; Kanalauswahl links gilt); „Dot Gain“ und
  „Simulation“ als eigene Gruppe mit Trennstrich (`cmsep`) abgesetzt von „Tonwert“/„L*-Verlauf“; Ausgabe folgt der
  Darstellung. Zertifizierung: Kopfzeile R / A / B über den Farbspalten (Einzelreport R + A bzw. B), Abstandsspalte 3
  (7 px) zwischen Referenz und A bzw. A/B immer sichtbar, zwischen A und B kein Abstand. Laminat: Sonderfarben
  ausgeschlossen (`fit()` nutzt nur `kind == "process"`, sofern ≥ 8 Prozessfelder), `de_ideal = min(de_ideal, de_raw)`,
  bei Klemmung auch die reale laminierte Messung als Kandidat; Wortwahl „Annäherung“ / „bestmögliche Annäherung“
  statt „Erreichbarkeit“ / „bei idealer Korrektur“ (Ziel: möglichst gute Annäherung des laminierten an den unlaminierten
  Druck, primär optisch). Die Simulation in der Zertifizierung (A = laminiert, B = Simulation) blieb unverändert.
- 2.7.3: Linearisierung ▸ „Correction“ (vorher „Simulation“, `btn_mode_sim`; die Schaltfläche in der Zertifizierung bleibt
  „Simulation“): unter dem Diagramm die Tabelle der Korrekturwerte (`_sim_table` in `pmm_analyzer.py`: matplotlib-Tabelle in
  eigener Achse, Zeilen Master/Cyan/Magenta/Yellow/Black soweit sichtbar, Spalten 10/20/40/70 %, „aktuell → Vorschlag“,
  Vorschlag fett, unverändert grau; im Modus `sim` entfällt `subplots_adjust`, Diagramm und Tabelle werden per
  `set_position` angeordnet; gilt auch für die Ausgabe). Kanalauswahl: „Master“ als erster Eintrag (`master_plot_color`:
  immer Schwarz, auch im dunklen Design; Tinte Black ist dort hell), Master ist in Dot Gain/Correction ein normaler
  Kanal (`visible`); `_curve_available()`/`_update_curve_enabled()`: Tonwert/L*-Verlauf → Master deaktiviert,
  Dot Gain/Correction → LC/LM/LK/O/R deaktiviert, „Alle“/„Keine“ nur über wählbare Kanäle. Reihenfolge je Eintrag
  Farbfeld · Abkürzung · Checkbox (`_build_curve_checks`, Klick auf die Abkürzung schaltet mit). Legende „Vorschlag (Correction)“.
- 2.7.4: Kurvenvorschlag nur Master/M/Y: `laminat.suggest` rechnet zwei Optimierungen (alle Kanäle C/M/Y/K und nur M/Y
  plus Master; Hilfsfunktion `run(active)` mit reduziertem Parametervektor) und nimmt Cyan/Black nur, wenn das mittlere
  ΔE00 dadurch um mindestens `OPT_CK_GAIN = 0,3` besser wird; Ergebnis `ck_used`/`ck_gain`, `suggestion_html` nennt den
  Grund. Probe mit den Reports vom 27./28.10.: Gewinn 0,04 → Master 7,5/17,5/37,5/69,5, Magenta 12/22,5/42/70,5,
  Yellow 7/17/39/70,5. Zertifizierung ▸ „Simulation“: A bleibt der Report ohne Laminat, nur B = Simulation
  (`self._sim = (rl, sim, ro)`, `_cert_reps()` liefert `[("A", sim[2]), ("B", sim[1])]`); Sortierung nach ΔBA mit dem
  echten laminierten Report (`real_b` in `_fill_cert_table`), damit die Zeilenreihenfolge mit Simulation gleich bleibt.
  Datei ▸ „Neu“ (Strg+N, `act_new`, `_new_session()`): setzt Dateien, Analyse, Reports, Simulation, Laminat-Auswahl,
  Kurvenmodus und Ansicht zurück (Einstellungen bleiben; bei laufender Analyse nur Hinweis). Laminat: ⇄ und die
  Auswahlfelder rufen `_lam_changed()` → `_follow_lam_order()` auf: liegt „ohne Laminat“ in Slot B und „mit Laminat“ in
  Slot A, werden `certs`, `cert_cur` und `_slot` getauscht (A = ohne, B = mit); `_refresh_lam` behält die Auswahl beim
  Neuaufbau der Listen nach Pfad.
- 2.7.5: Linearisierung ▸ „Correction“ mit kompakter Wertetabelle (`_sim_table` in `pmm_analyzer.py`, neu geschrieben):
  keine matplotlib-Tabelle mehr, sondern eine Achse unter dem Diagramm mit gemeinsamer x-Achse (`sharex`); links der
  Kanalname in Kanalfarbe (`blended_transform_factory`), mittig unter jedem Stützpunkt nur „→ neuer Wert“ (fett bei
  Änderung > 0,25, sonst grau), Führungslinien an den Stützpunkten, Zeilenhöhe fest `rowh = 0,042` der Figurhöhe; x-Ticks
  `0/10/20/40/60/70/80/100` (`_draw_dot_gain_sim`). Die rechtsbündige Ausweichspalte bei 10 % war nicht nötig. „i“-Schaltfläche
  in der Werkzeugleiste links neben „?“ (`btn_info`, `_set_hints`, `self.show_hints`, Einstellung `show_hints`, Standard an):
  blendet Erklärtexte aus – Hinweiszeile „ⓘ …“ (`variant_note`) und Simulationshinweis in `cert_info`, 8-pt-Zeilen unter
  den Kennzahlen (`nospot`/`primary`), Hinweis zum Profil-Schwarzpunkt (`side_cert`), `opt3d_hint`, „Details im Reiter
  Ausgabe“ (`side_notes`), Tooltips der Diagrammumschalter (`_update_curve_help` leer), in `laminat.py`
  `report_html(..., hints=)` und `suggestion_html(..., hints=)` (Zielsatz, „Nicht erfasst …“, Optimierungstext,
  Fußnoten ¹ ², „Richtwert, keine Garantie …“). Messwerte, Tabellen und Warnungen bleiben immer sichtbar.
- 2.7.6 (3.11.2026, Bau ausgeliefert; Freigabe-Rückmeldung des Nutzers steht noch aus, Quellen auf Wunsch „2.7.6 ins
  Projekt“ übernommen): Laminat weniger aufdringlich, ohne das Modul auszulagern (keine doppelte Pflege von Parser, Stil,
  Diagrammen). Anlass: Messungen vom 2./3.11. bestätigen das Verfahren (gleicher Auftrag oL/mL: unkorrigiert ΔE00
  2,64/6,69 → mit Korrektur 2,08/6,47, Vorhersage 2,21/6,69; der schlechte Vormittagstest war Druck-/Laminatdrift);
  Restgrenzen: Papierweiß/Lichter (−3,4 L bei 0 %) und K-reiche 100-%-Felder (+5…7 L).
  (1) Einstellung „Laminat-Funktionen anzeigen“ (`show_lam`, Standard an; Menü Einstellungen `act_show_lam`,
  `_set_show_lam`): aus = Reiter Laminat (auch Strg+5), Schaltfläche „Simulation“ in der Zertifizierung und Modus
  „Correction“ ausgeblendet. (2) `_update_lam_enabled()` (aus `_update_actions`): bei zwei geladenen PMMs ist der Reiter
  Laminat ausgegraut (Tooltip „Laminat arbeitet mit einer PMM und zwei Certify-Reports“). (3) Geführter Ablauf in
  `_build_lam_view`: Schrittzeile `lam_steps` (`_lam_steps_html`), Schaltflächen `btn_lam_add` (Certify-Report laden),
  `btn_lam_sim` (Simulation in der Zertifizierung, `_lam_show_sim`), „Mehr …“ `btn_lam_more` (`_lam_more_toggled`) blendet
  mit/ohne-Auswahl, ⇄ und Zielreport (`lam_bar2`) ein; `_guess_lam` ordnet die Reports nach Namen (z. B. „oL“/„mL“, mit
  Priorität für „ol“), `_refresh_lam` nutzt die geratenen Vorgaben und öffnet „Mehr …“ selbst bei nicht eindeutiger
  Zuordnung; `_follow_lam_order` liefert bool. (4) build.bat: ISCC bis zu 3 Versuche mit 5 s Pause (wie ArgyllCal).
  HELP_HTML, README.md, LIESMICH.txt angepasst. Offen auf der Sammelliste: Test weiterer Laminate.
- `claude/certify-report-konzept.md` und `claude/pf_certify.py` sind das ursprüngliche Konzept
  bzw. der erste Stand des Einlesemoduls; maßgeblich ist `pmm-analyzer/pf_certify.py`.
