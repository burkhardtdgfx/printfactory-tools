# Sammelliste PrimeView – Archiv

Aus `claude/SAMMELLISTE-PrimeView.md` des claude.ai-Projekts am 25.12.2026 ausgelagert, unverändert (Kopfnotizen, Wünsche bis PrimeView 1.16.14, „Erledigt mit …“-Abschnitte, „In Arbeit“ mit ProofView 2.1.5 – inzwischen erledigt).

# Sammelliste PrimeView (bis 1.7.14 PageView)

Stand: 04.12.2026

- Aktuell: PrimeView 1.14.0 im Projekt unter `primeview/` (04.12.2026 freigegeben „Freigabe für 1.14.0“, enthält 1.11.0–1.13.3:
  Punkte 148, 151–160, 162–188); davor 1.10.1 (enthält 1.9.12, 1.10.0; Punkte 134–150 außer 148). Offene Restpunkte unten
  unter „Offen nach 1.9.0“.
  Einzelheiten in `claude/VERSIONS.md`.
- Erledigt mit 1.3.0–1.3.5: schlankerer Build (PySide6-Essentials), ISCC-Wiederholung, Prozessfarben durch
  Sonderfarben ersetzen (nur manuell, exakter Wert; Überdrucken unverändert; Zusatz „_spot“; Alternativfarbe
  Bibliotheks-Lab oder bisheriger Wert), Tabelle mit Name · Bibliothek und Tooltip, Warnhinweis bei Namen in mehreren
  Bibliotheken, Fix für ICC-Farben, vorhandene Sonderfarben mit Status ✓/≈/⚠ und Umbenennen, „Nicht drucken“,
  zentrierte Spalten Vorkommen/Seiten.
- Erledigt mit 1.3.6/1.3.7: „Übernehmen“ in Farben ersetzen schließt das Fenster nicht mehr (Schließen nur über
  Abbrechen/X); Sonderfarben-Bibliotheken in PageView verwalten (gemeinsam mit ProofView), z. B. PANTONE M1/M2
  abschalten, um die Doppel-Warnungen zu reduzieren.
- Erledigt mit 1.4.0: Fläche/Text und Kontur einer Farbe als getrennte Zeilen (auch bei vorhandenen Sonderfarben);
  Zuordnungen speichern/laden (`*.pvcolors`, Toleranz Standard ± 0,5 %, Gerätefarbe ↔ ICC als ungefährer Treffer ≈);
  Ordner für Zuordnungen in den Einstellungen (Standard `%APPDATA%\PageView\Farbzuordnungen`).
- Erledigt mit 1.5.0/1.5.1: „Speichern für CorelDRAW …“ (Struktur bereinigt, eingebettete TrueType-Schriften korrigiert,
  optional „Linien in Objekte umwandeln“ – Haarlinien bleiben – und „Gruppierte Inhalte auflösen“). Anlass
  `Praxisschild1.pdf` aus Canva; Text-in-Kurven-Skript (`outline_text.py`) existiert im Scratchpad, nicht eingebaut.
- Erledigt mit 1.5.2/1.5.3: letzter Speicherort gemeinsam für alle Speicherdialoge (`last_save_dir`), „Spotfarben“
  statt „Sonderfarben“; Speichern für CorelDRAW: unsichtbare Objekte immer entfernt, Option „Doppelkonturen
  kennzeichnen“ (Ebenen „Doppelkonturen“ magenta und „Fläche + Kontur“ orange).
- Erledigt mit 1.5.4: „Fläche + Kontur“ als halbtransparente, vereinigte Form (eine Kombination je Seite) über den
  unveränderten Originalen – Verschmelzen in CorelDRAW stört nicht mehr.
- Erledigt mit 1.5.5–1.5.9: „Speichern für CorelDRAW“ ersetzt durch Rechtsklick „In CorelDRAW öffnen …“ (vor den
  PrintFactory-Einträgen); Öffnen per COM-Automation (comtypes, ohne PowerShell) wie „Datei → Öffnen“ – Seitenformat
  und Ebenen bleiben; Option „Text in Kurven umwandeln“ (Standard an); Schriftliste im Dialog.
- Geklärt (04.11.2026): PrintFactory schreibt als Sonderfarbennamen nur den Objektnamen aus der Bibliothek (z. B. „011“),
  ohne Bibliotheksnamen – gleich wie PageView.

## Offene Wünsche (nächste Version, erst bauen, wenn der Nutzer „bauen“/„Go“ sagt)

1. Rechtsklickmenü „Schriften anzeigen …“ (Wunsch 13.11.2026): Liste der Schriften des Dokuments bzw. der markierten
   Seiten – wie die Schriftliste im Dialog „In CorelDRAW öffnen“ (ab 1.5.7, `corel.font_report`): Name, Art (TrueType,
   OpenType, CFF, Type 1, Type 3), eingebettet ganz/Teilmenge/nein, auf diesem Rechner installiert, in Kurven
   umwandelbar, Seiten.
2. Ebenen „Doppelkonturen“ und „Fläche + Kontur“ in CorelDRAW als nicht druckbar/nicht exportierbar
   (Wunsch 13.11.2026): Beim Öffnen übernimmt CorelDRAW zwar die Ebenen, aber nicht die PDF-Einstellung
   „Druck: aus“ (OCG Usage/Print OFF, /AS Print). Idee: da jetzt per Automation geöffnet wird, nach `OpenDocument`
   die Ebenen direkt setzen – je Seite `Layers("Doppelkonturen")` / `Layers("Fläche + Kontur")` mit
   `Printable = False` (Druck und Export; ggf. auch `Editable = False`); in CorelDRAW prüfen, ob „Exportieren“
   über `Printable` mit abgedeckt ist.
   → beide Punkte in 1.6.0 gebaut und mit 1.6.1 freigegeben (13.11.2026).
3. Doppelte Hintergründe als Doppelkontur kennzeichnen (Wunsch 13.11.2026): Beim Praxisschild liegen zwei weiße
   Flächen in Seitengröße fast deckungsgleich übereinander (0/7,5–1417,5/858,0 und 0/7,4–1417,7/858,0 pt), werden aber
   nicht markiert, weil `find_stacked` Objekte über ¼ der Seite überspringt (`max_share=0.25`). Vorschlag: Grenze
   entfernen, für Objekte über ¼ der Seite stattdessen Überdeckung ≥ 98 % (statt 80 %) verlangen – fast gleiche
   Hintergründe werden markiert, Hintergrund + kleineres Panel nicht.

### Optionen „In CorelDRAW öffnen“ für das Schneiden mit CoCut (Wunsch 13.11.2026, Punkte 4–7)

Hintergrund: Dateien gehen von PageView über CorelDRAW an CoCut (Plugin) zum Folienplotter. Print & Cut bleibt
beim PrintFactory Editor (direkte Verbindung zu Plotter und Drucker) – dafür hier nichts bauen.

4. [erledigt in 1.6.1, freigegeben 13.11.2026: Option „Gleichfarbige Objekte verschmelzen“ im CorelDRAW-Dialog]
   Gleichfarbige Objekte verschmelzen: überlappende Objekte derselben Farbe zu einem Pfad vereinigen (shapely
   `unary_union` je Farbe; Fläche + Kontur gleich mit), sonst schneidet der Plotter jede Überlappung mit.
5. Doppelte/deckungsgleiche Objekte entfernen statt nur markieren (doppelter Schnitt geht durchs Trägerpapier;
   z. B. der doppelte weiße Hintergrund des Praxisschilds).
6. Kurven glätten / Knoten reduzieren: „Linien in Objekte“ erzeugt fein unterteilte Linienzüge (`_flatten_cubic`)
   mit sehr vielen Knoten → ruckelige, facettige Schnitte. Bezier-Fit oder Knotenreduktion mit Toleranz
   (ca. 0,02–0,05 mm), am besten Originalkurven erhalten, wo möglich.
7. Weiße Flächen und Hintergründe weglassen (Weiß wird bei Folie meist nicht geschnitten; Hintergrund in
   Seitengröße erst recht nicht).
8. Rechtsklick „An CoCut übergeben …“ (Wunsch 13.11.2026; als schnellerer Weg für einfache Jobs, CorelDRAW bleibt
   der Hauptweg). CoCut Professional 2017 läuft auch ohne Wirtsprogramm (Handbuch `CC17P_Handbuch_deu.pdf`, Kap. 2.2);
   Import u. a. PDF (Optionen Seitenauswahl, Bilder/Text ignorieren, als Bitmap), AI/EPS, DXF, HPGL, WMF/EMF
   (Kap. 3.2.1, „An Position (0,0) einfügen“, X-/Y-Faktor). Übergabe: aufbereitete PDF (Struktur, Text in Kurven,
   Linien in Objekte, Punkte 4–7) OHNE Markierungsebenen in einen einstellbaren Ordner, den CoCut im Dateien-Reiter
   als Suchpfad mit Hotfolder-Option überwacht (Kap. 8.4: neue Dateien mit gelbem Stern, Doppelklick öffnet); optional
   CoCut mit der Datei starten, falls das klappt (Befehlszeile im Handbuch nicht beschrieben). In CoCut ist jede Farbe
   ein Schneide-Layer (Kap. 3.5.3.3) → fast gleiche Farben vorher zusammenfassen (z. B. 124/172/180 und
   123/173/179 → eine Farbe, Fläche und Kontur gemeinsam). Plot-Manager-Hotfolder (Kap. 7.11) passt nicht (gibt
   Plotdateien direkt ans Gerät aus). Am CoCut-Rechner zu testen: Pfad der CoCut-Programmdatei, öffnet CoCut eine
   übergebene/auf das Programm gezogene PDF, kommt sie in richtiger Größe/Lage an.
   Machbarkeit Verschmelzen (Prototyp 13.11.2026, Praxisschild): 241 Objekte; Teal 140 Objekte (Flächen + umgewandelte
   Linien, rg 123/173/179 und RG 124/172/180) → 64 Teile, Grau 99 → 108 Teile (Glyphen mit Punkt/Umlaut zerfallen in
   Inseln), Weiß 2 → 1 (Hintergrund); shapely `unary_union` je Farbe in 0,04 s. Ergebnis in der Umrissansicht sauber
   (Turm als durchgehende Kontur, Buchstaben einfach, Doppel weg). Offener Punkt: Knotenzahl (Teal 11 246, nach
   `simplify` 0,02 mm 2 637) – Kurven werden zu Linienzügen → Punkt 6 (Bezier-Fit) wichtig; Farbclusterung muss
   Fläche (rg) und Kontur (RG) gemeinsam behandeln.

## Offene Wünsche (nach 1.7.0)

9. Seiten mit Bildern aufbereiten (Wunsch 14.11.2026, Anlass `65695093-STD_1.pdf`, PowerPoint-„Save the Date“):
   1.7.0 übergeht die ganze Seite („S. 1 nicht aufbereitet (Bild/Form)“), weil das Schloss eine Rastergrafik ist
   (Image, 880 × 428 px RGB) → weder Verschmelzen (dunkelgrüne Kontur aus Rechteck + Bogen, je 5 pt) noch Weiß
   aussparen. Prototyp 14.11.2026: Bilder als unveränderte Objekte durchreichen (`_weld_collect` merkt Bild mit CTM
   und Clip, `_clip_ops`; schließt andersfarbige Gruppen wie ein Objekt; deckt bei „verdeckte entfernen“ nichts ab,
   wird von Weiß nicht beschnitten); Formen (Form-XObjects) bleiben Abbruchgrund. Ergebnis: 4 weiße Flächen
   ausgespart (Seitengrund, Karte, Bogenfläche, Band hinter den Namen), Rechteck + Bogen zu einer Kontur verschmolzen,
   Bild unverändert, praktisch pixelgleich. Testdatei `STD_1_cocut_test.pdf` an den Nutzer. Hinweis: drei winzige
   schwarze Punkte (≈ 0,3 mm, unter „SAVE THE DATE“) werden in CoCut eigene Schneide-Ebene „Schwarz“.
   → Testdatei vom Nutzer für gut befunden (14.11.2026): „Bilder einfach unberührt lassen“.
10. Umrissdarstellung wie ProofView (Wunsch 14.11.2026). ProofView rechnet die Umrisse über Ghostscript
    (`outline.OutlineSource`, Ansichten „Umrisse“ und „Umrisse über Softproof“, Farben: Grundlinien dunkel bzw. blau,
    Bilder als Rahmen grau, Spotfarben orange, Schneide-/Stanzkonturen magenta (`is_cut_name`), Weiß/Lack türkis,
    doppelte Konturen rot, Legende in der Statusleiste). PageView hat kein Ghostscript → Umrisse mit PyMuPDF/pikepdf:
    Pfade (`get_drawings`), Text als Glyphenkonturen (wie `corel._text_to_paths`), Bilder als Rahmen; doppelte Konturen
    über die vorhandene Prüfung aus `corel.py` (`find_double_contours`). Umschalter in der Werkzeugleiste (Taste U?),
    zwei Modi wie ProofView, je Seite im Hintergrund berechnet und gecacht, auch im Vergleich. Idee: dritter Modus
    „Schnittvorschau“ = Umrisse der für CoCut aufbereiteten Fassung (verschmolzen, Weiß ausgespart, geglättet).
11. Lupe wie ProofView (Wunsch 14.11.2026): Werkzeug „Lupe“ (Taste Z, Icon `lupe`), Rahmen aufziehen = auf den Rahmen
    zoomen, Klick vergrößert, Alt+Klick verkleinert, Esc beendet; ohne Werkzeug Strg + Rahmen ziehen (in PageView frei:
    Strg wirkt bisher nur am Mausrad). Verträgt sich mit Textmodus T (schließen sich gegenseitig aus).

12. Schneidekonturen in Spotfarbe nicht in Objekte umwandeln (Wunsch 14.11.2026, aus der Schnittvorschau 1.7.1):
    „Linien in Objekte“ (`strokes_to_fills`) macht aus einer Kontur in einer Schneide-Spotfarbe (Name laut
    `outline.is_cut_name`, z. B. „CutContour“, 0,5 pt) ein schmales Band mit zwei Konturen → doppelter Schnitt.
    Solche Konturen als Linie lassen (auch beim Verschmelzen/Aufbereiten durchreichen statt `WeldSkip` „Linien“);
    gilt für „In CorelDRAW öffnen“ und „An CoCut übergeben“. In der Schnittvorschau prüfen.

13. Rückläufer/Spitzen in Konturen bereinigen (Wunsch 14.11.2026, Screenshot Turmlinie Praxisschild): die Kontur läuft
    fast auf der Stelle ein Stück zurück (Knoten, an dem die Linie umkehrt und nahezu auf sich selbst zurückläuft).
    Ursache liegt im Original: der Canva-Pfad selbst kehrt um (Praxisschild bei x ≈ 765 pt, y 735–747 pt; Fläche und
    0,05-pt-Kontur mit identischem Pfad), PageView übernimmt das beim Aufbereiten. Prüfung 1.7.1-Ausgabe: Praxisschild
    6 Umkehrstellen (Winkel > 170°), Save the Date keine. Vorschlag (getestet): beim Neuaufbau in `cutprep.prepare` je
    Form eine morphologische Öffnung `g.buffer(-d, join_style=mitre, mitre_limit=20).buffer(d, …)` mit d = 0,03 pt
    (≈ 0,01 mm) – entfernt alles schmaler als 0,06 pt: 6 → 0 Umkehrstellen, Flächenänderung 0,015 pt², Kontur verschiebt
    sich höchstens 0,21 pt (≈ 0,07 mm, nur an den Rückläufern); Ecken bleiben (Gehrung). Vor dem Glätten anwenden, damit
    der Bézier-Fit keine Schlaufen bildet. Gilt für „In CorelDRAW öffnen“ mit Schneide-Optionen und „An CoCut übergeben“;
    in der Schnittvorschau sichtbar. Ggf. als Zähler in der Statuszeile („n Rückläufer bereinigt“).

14. CorelDRAW bei der Übergabe immer im Vollbild (Wunsch 14.11.2026): in `proofview_link._corel_worker` nach
    `OpenDocument` per Automation das Programmfenster maximieren (`app.AppWindow.WindowState = 3`, cdrWindowMaximized),
    das Dokumentfenster maximieren (`doc.ActiveWindow.WindowState = 3`) und auf die ganze Seite zoomen
    (`ActiveWindow.ActiveView.ToFitPage()`), dann wie bisher `AppWindow.Activate()`; jeder Schritt einzeln in try,
    Protokoll in `_corel_open.log`. Gemeint ist das maximierte Fenster, nicht „Vollbildvorschau“ (F9, nur Ansicht).
    Auch beim Rückfall „Datei als Parameter“ nicht möglich – dort nur per Verknüpfung „Maximiert“.

15. Umgewandelten Text je Wort kombinieren (Wunsch 14.11.2026): Seit 1.7.7 kommt beim Aufbereiten jeder Buchstabe als
    eigenes Objekt (Originalkurven, je `BMC /PVtext`). Stattdessen die exakt durchgereichten Buchstaben eines Wortes zu
    EINEM Pfad kombinieren (Kombinieren, nicht Verschmelzen – Kurven bleiben exakt, in CorelDRAW ein Kurvenobjekt je
    Wort). Wortgrenze: Leerzeichen (Code 32 bzw. Wortabstand) im selben Tj/TJ bzw. großer Abstand zwischen Buchstaben;
    Markierung z. B. `/PVtext <</W n>> BDC` mit Wortnummer in `_text_to_paths`, in `cutprep._text_exact` alle
    durchgereichten Buchstaben gleicher Wortnummer und Farbe zu einem Pfad (gemeinsames q/cm je Wort oder Punkte vorab
    mit der CTM umrechnen). Buchstaben, die verschmolzen werden müssen, bleiben außen vor. Gilt für CorelDRAW und CoCut.

16. FEHLER (14.11.2026, `Design.pdf` aus Canva): Umrisse über der Seite ca. 2,7 mm nach unten versetzt. Ursache nicht
    die Umrisse, sondern die Seitenanzeige seit 1.2.0: MediaBox beginnt nicht bei 0 (`[0 7.71 297.75 426.96]`).
    PyMuPDF liefert `page.mediabox` in PDF-Koordinaten, `cropbox`/`trimbox` aber mit y nach unten ab Oberkante MediaBox;
    `boxes.PageBoxes.box(TRIM)` schnitt Trim (0/0/297,75/419,25) mit der rohen MediaBox (y0 7,71) → `set_cropbox` auf
    (0/7,71/297,75/419,25) → angezeigte Seite oben und unten um 7,71 pt beschnitten (411,5 statt 419,25 pt hoch), Anzeige
    und Druck (Box „Endformat“) betroffen; im Modus „Media“ meist zufällig richtig, weil `set_cropbox` die zu große Box
    still ablehnte. Fix (getestet): `boxes.read` rechnet die MediaBox ins selbe System um (`(x0, 0, x1, Höhe)`); danach
    deckungsgleich, Praxisschild/Testdateien unverändert. ProofView nicht betroffen (Ghostscript).

17. Farben ersetzen: „Kontur“-Zeilen ohne echte Konturen (14.11.2026, `Design.pdf` aus Canva). Canva setzt bei jedem
    Objekt Kontur- und Flächenfarbe zugleich (`RG … rg …`), malt aber nur Flächen (Datei: 16× RG, 10 Füllungen, 223 Tj
    mit Tr 0, genau 1× `S` = Linie unter „München“). `recolor._walk` ruft `on_color` je FarbANGABE auf, nicht je
    Verwendung → Dialog zeigt „Kontur, Vorkommen 7“, obwohl nichts konturiert ist; Zuordnung CutContour wirkt nur auf die
    eine Linie (wird magenta), der Nutzer erwartet eine Wirkung auf die (blauen) Umrisse. Kein Zusammenhang mit Punkt 16.
    Fix: Verwendung erst beim Malbefehl zählen (f/F/f*/B… = Fläche, S/s/B… = Kontur, Text nach Tr), Zeilen ohne Verwendung
    nicht anzeigen. Idee dazu (nicht beauftragt): „Schneidekontur um Objekte erzeugen“ – Außenkontur gefüllter Objekte
    als Linie in einer Spotfarbe (z. B. CutContour) hinzufügen, für Print & Cut.

18. Schneidekontur um Objekte erzeugen – in 1.7.9 gebaut (s. u.). Vorgabe des Nutzers (14.11.2026): an jedem Objekt,
    ohne Abstand. Offen/Idee für später: Kontur um die vereinigte Form, Offset, Bilder.

19. Gestrichen (Nutzer, 14.11.2026): Schneidekontur in PageView deutlicher darstellen – „Die Darstellung ist so ok.“
    Nicht bauen.

26. Weiß- und Lackflächen zu einem Objekt zusammenfassen (Wunsch 15.11.2026, noch nicht bauen): alle als Weiß
    definierten Elemente einer Seite sollen EIN Objekt sein, ebenso alle als Lack definierten. Bisher schreibt
    `rewrite_source` je Ausgangsfarbe einen eigenen Block und darin je Polygon bzw. Wort einen eigenen Pfad
    (Design.pdf Creme: 7 Flächen). Ansatz: je Seite und Spotfarbe (RDG_WHITE / RDG_GLOSS) die Formen aller zugeordneten
    Farben vereinigen und als einen kombinierten Pfad (`f*`) schreiben – in CorelDRAW/PrintFactory dann eine Kombination.
    Zu beachten: Buchstaben mit Originalkurven (nonzero `f`) und verschmolzene Formen (`f*`) haben verschiedene
    Füllregeln → Teilpfade der Buchstaben beim Zusammenfassen passend orientieren oder die Fläche über Geometrie
    neu schreiben; überlappen sich Formen verschiedener Ausgangsfarben, vorher vereinigen.

27. Ansicht „Lack / Weiß“: Hintergrund in reinem Grau absoften (Wunsch 15.11.2026, noch nicht bauen). Bisher liegt nur
    ein weißer Schleier (Alpha 170) über dem farbigen Seitenbild – das Motiv bleibt farbig getönt und die 50-%-Schichten
    der normalen Anzeige scheinen durch. Gewünscht: Motiv entsättigt und aufgehellt in neutralem Grau wie in ProofView
    (`render.gray_base`: Motiv abgeblasst in Grau 150–255), darüber Lack rosa / Weiß mint / Schneidekontur magenta.
    Ansatz: für diesen Modus ein eigenes Grundbild rendern (Variante „base“ ohne Weiß/Lack → Luminanz → auf 150–255
    gestaucht) statt des Schleiers; Render-Schlüssel um den Modus erweitern.

28. Schneidekontur auch als kombiniertes Objekt (Wunsch 15.11.2026, noch nicht bauen): wie Punkt 26 – alle
    Schneidekontur-Linien einer Seite (je Spotfarbe, z. B. CutContour) als EIN kombinierter Pfad statt je Form ein
    eigener (`h S` je Teilpfad → alle Teilpfade in einem Pfad, ein `S`). Zusammen mit Punkt 26 umsetzen.
    Geklärt (Nutzer, 15.11.2026): Haben mehrere Farben eine Schneidekontur und überlappen sich deren Formen, entsteht
    EINE gemeinsame verschmolzene Kontur (Außenkontur der Gesamtform), nicht mehr je Farbe eine eigene. Umsetzung: alle
    Farben mit derselben Spotfarbe in einem Durchgang von `_welded_contours` behandeln (Gruppe = alle zugeordneten
    Farben, vor dem Verschmelzen auf eine Farbe vereinheitlichen) statt je Farbe einzeln.

## Sammelliste nach PrimeView 1.8.9 (Punkte 38–41 erledigt in 1.8.10–1.8.15)

38. [erledigt in 1.8.10–1.8.11 als „Zuschneiden und skalieren …“, freigegeben mit 1.8.15; Antworten des
    Nutzers: Rand gehört zum Endformat, Option „Hintergrund in Seitengröße ignorieren“, Rand ab Schneidekontur,
    Linienbreiten mitskalieren, Abstand der Schneidekonturen bleibt in mm] Seite auf Inhalt zuschneiden mit Rand (Wunsch 18.11.2026): Seite auf das kleinste Rechteck aller
    sichtbaren Objekte beschneiden, dazu ein einstellbarer Rand je Seite (oben/unten/links/rechts, mm, gekoppelt oder
    einzeln). Vorschlag: Rechtsklick Seite → „Auf Inhalt zuschneiden …“ (markierte Seiten, je Seite einzeln berechnet),
    Dialog mit vier Randfeldern + Kette, Vorschau des neuen Formats; Inhalt-Rechteck aus `objsel.page_objects` (sichtbare
    Objekte, Beschneidungen berücksichtigt, Deckkraft 0 ausgenommen). Umsetzung als Box-Änderung je Seite im Dokumentmodell
    (PageRef/Override wie die Drehung → Rückgängig, Anzeige, Speichern, Übergaben), Inhalt bleibt unverändert.
    Offene Fragen an den Nutzer: (a) Rand als Teil des Endformats (Media = Trim = Inhalt + Rand) oder als Beschnitt
    (TrimBox = Inhalt, Media/BleedBox = + Rand)? (b) Weißen bzw. seitengroßen Hintergrund ignorieren (sonst bleibt die
    Seite meist gleich groß)? (c) Schneidekontur/Weiß/Lack mitzählen?
    Ergänzung (Frage des Nutzers 18.11.2026: „Kann PrimeView die zugeschnittene Datei skalieren?“ – bisher nein, nur beim
    Drucken): im selben Dialog Größe ändern – Zielbreite oder -höhe in mm (proportional gekoppelt) oder Prozent; Reihenfolge
    zuschneiden → skalieren → Rand in mm (Rand wird nicht mitskaliert). Umsetzung als echte Transformation des
    Seiteninhalts (q cm … Q bzw. Form-XObject, Boxen umgerechnet), nicht über /UserUnit (wird von vielen Programmen
    ignoriert); Vektoren bleiben Vektoren, Bilder werden nicht neu berechnet (effektive Auflösung sinkt beim Vergrößern →
    Hinweis). Zu klären: Linienbreiten mitskalieren (Standard) oder beibehalten; Schneidekontur-Abstand aus der
    Objektauswahl muss nach dem Skalieren in mm gelten (Formen erst nach der Skalierung erzeugen); Anmerkungen/Links.

39. [erledigt in 1.8.12] Speichern-Dialoge: Ordner der geöffneten Datei vorschlagen (Wunsch 18.11.2026). Bisher schlägt
    `app._suggest_name` (für „Speichern unter“ und „Markierte Seiten speichern“) den zuletzt zum Speichern benutzten
    Ordner vor (`settings.last_save_dir`, seit 1.5.2 gemeinsam für alle Speicherdialoge) und nimmt den Ordner der
    geöffneten Datei nur, wenn es den nicht gibt. Neu: immer den Ordner von `doc.display_path` (bei SVG/AI der Ordner
    der Originaldatei); Rückfall auf `last_save_dir` nur, wenn der Ordner nicht existiert oder im Temp-Ordner liegt
    (z. B. Datei aus einer Übergabe). Dateiname wie bisher „<Name>_bearbeitet.pdf“ bzw. „_spot“/„_auswahl“ mit Zähler.
    Geklärt (Nutzer, 18.11.2026): gilt auch für „Markierte Seiten speichern“; `last_save_dir` bleibt nur als Rückfall.

40. [erledigt in 1.8.14/1.8.15 – Ursache war ein echter weißer Streifen: weiße Canva-Seitenfläche unter dem 0,2 pt
    kleineren Hintergrund; seitengroße Rechtecke unter dem Hintergrund werden jetzt ausgeblendet, Einzelheiten in
    VERSIONS.md] FEHLER Bildschirmdarstellung nach „Zuschneiden und skalieren“ (18.11.2026, Screenshots Design.pdf, PrimeView 1.8.12,
    Ränder 20/10/50/50 mm → 186,4 × 166,2 mm): feine helle Linie genau an der ursprünglichen Seitenbegrenzung (= Kante des
    alten Canva-Hintergrunds, der über der neuen Randfläche gleicher Farbe liegt); liegt fest auf der Seite. Im PrintFactory
    Editor ist die Randfläche ein Vektorobjekt mit gleichmäßiger Füllung. Offscreen nicht nachstellbar (MuPDF-Render mit/
    ohne Output Intent, 100–600 %, PrimeView-Ansicht 150 %/250 %/400 %, auch Windows-Skalierung 1,5: keine Linie) –
    vermutlich Kantenglättung der alten Hintergrundkante im Windows-Rendering. (Erste Vermutung „Rand des Detailbilds“
    war falsch: die Linie wandert mit der Seite, nicht mit dem Ausschnitt.)
    Vorschlag: die alte Kante ganz beseitigen statt eine zweite Fläche darunterzulegen – ist der ignorierte Hintergrund
    eine einfarbige Fläche, diese im neuen Seiteninhalt ausblenden (Malbefehl → `n`, über die Objektnummer aus
    `objsel`) und nur die neue seitengroße Fläche in derselben Farbe zeichnen. Vorteil zusätzlich: kein doppelter
    Hintergrund (zwei deckungsgleiche Flächen) für CoCut/CorelDRAW/Editor. Bilder/Verläufe als Hintergrund wie bisher.
    Nicht bauen, bis der Nutzer „bauen“ sagt (18.11.2026: „Noch nichts neu bauen“).

41. [erledigt in 1.8.13, Variante A: am Motiv-Rechteck bzw. Rechteck um die Schneidekontur abschneiden]
    „Zuschneiden und skalieren“: Option „Weißen Rand hinzufügen“ (Wunsch 18.11.2026). Der Rand bleibt
    weiß statt in der Hintergrundfarbe: keine Randfläche (Punkt 40/1.8.11), Seiteninhalt auf das Motiv-Rechteck
    beschnitten (Clip `re W n` um Inhalt × Maßstab bzw. bis zur Schneidekontur mit Abstand), damit ein ignorierter
    Hintergrund nicht in den Rand ragt. Häkchen im Dialog bei „Hintergrund in Seitengröße ignorieren“, Einstellung merken.
    Zu klären: Hintergrund am Motiv-Rechteck abschneiden (Vorschlag) oder nur dort weiß, wo der Rand über die alte Seite
    hinausgeht; „weiß“ = kein Farbauftrag (Papierweiß), nicht RDG_WHITE.

## Wünsche nach PrimeView 1.8.15 (42, 43, 46–53 erledigt in 1.8.16–1.8.24; 44, 45 gestrichen)

42. [erledigt in 1.8.16] Objekte auswählen: Rechtsklickmenü der Auswahl ganz unten um „Element entfernen“ ergänzen (Wunsch 18.11.2026,
    Screenshot Design.pdf, noch nicht bauen). Bisher endet das Menü mit „Zuweisung entfernen“ / „Auswahl aufheben“.
    Ansatz: ausgewählte Objekte im Seiteninhalt ausblenden (Malbefehl → `n`, Text → `Tr 3`) über ihre Objektnummern aus
    `objsel` – als Regel im Dokument (wie `sel_rules`, Funktion z. B. „x“), damit Rückgängig, Anzeige, Speichern und alle
    Übergaben greifen; Original bleibt unverändert. Danach Auswahl aufheben, Statuszeile „n Objekt(e) entfernt“; auch
    Entf-Taste bei aktiver Objektauswahl (Konflikt: Entf löscht bisher markierte Seiten – nur im Werkzeug „Objekte
    auswählen“ mit Auswahl). Zu klären: Objekte in Formen (Form-XObjects) und Wörter (Buchstaben wortweise) – ganze
    Auswahl wie angezeigt entfernen.
    Geklärt (Frage des Nutzers 18.11.2026, ob „Speichern unter“ die Objekte löscht): ja – in der Anzeige-/Speicherkopie
    werden die Objekte ECHT gelöscht, nicht nur ausgeblendet: Pfadaufbau + Malbefehl entfernen, Bild-`Do` bzw.
    Inline-Bild entfernen, Text-Ausgabe (Tj/TJ/'/") streichen statt `Tr 3`; danach unbenutzte Ressourcen (Bilder,
    Schriften) entfernen. Sonst tauchen sie in PrintFactory Editor/CorelDRAW als unsichtbare Objekte auf (wie die
    Canva-Reste mit Deckkraft 0). Bis zum Speichern über Strg+Z zurückholbar; die Originaldatei bleibt unverändert.
    Gilt ausdrücklich für ALLE Weitergaben (Nutzer 18.11.2026): PrintFactory Layout/Editor, CorelDRAW, CoCut, ProofView,
    „Markierte Seiten speichern“ und Drucken – überall wird die Kopie mit den gelöschten Objekten verwendet.

43. [erledigt in 1.8.16, ab 1.8.18 für alle markierten Seiten] Seite per Rahmen beschneiden mit numerischer Eingabe (Wunsch 18.11.2026, noch nicht bauen). Vorschlag: Werkzeug
    „Beschneiden“ (Werkzeugleiste + Taste, z. B. C; schließt Lupe/Text/Objekte auswählen aus) bzw. Rechtsklick Seite →
    „Beschneiden …“. Rahmen auf der Seite aufziehen, danach mit Griffen an Ecken/Kanten ändern und verschieben; außerhalb
    abgedunkelt. Daneben ein schwebendes Feld (bzw. Leiste) mit X, Y, Breite, Höhe in mm, Bezugspunkt (9 Punkte, Standard
    oben links), Seitenverhältnis sperren, Feldwerte und Rahmen gekoppelt; Enter bzw. „Anwenden“, Esc bricht ab. Werte
    beziehen sich auf die angezeigte Seite (Drehung, Trim/Media). Umsetzung über `fitpage.build` mit festem Rechteck statt
    Inhalt-Rechteck: neue Quelle mit Media = Crop = Trim = Bleed = Rahmen, Inhalt außerhalb per Clip abgeschnitten;
    Rückgängig, Anzeige, Speichern und alle Übergaben wie bei „Zuschneiden und skalieren“; Zuweisungen (Kontur/Lack/Weiß)
    bleiben gültig. Optional im Dialog „Zuschneiden und skalieren“ als dritte Art „Rahmen“.
    Offene Fragen an den Nutzer: (a) Inhalt außerhalb nur abschneiden (Clip, Daten bleiben in der Datei) oder echt
    entfernen? (b) Bei mehreren markierten Seiten denselben Rahmen auf alle? (c) Danach optional skalieren/Rand wie im
    Dialog „Zuschneiden und skalieren“? (d) Rahmen am Inhalt/an Objekten einrasten?
    Geklärt (Nutzer, 18.11.2026): (a) aus der Datei entfernen – Objekte ganz außerhalb des Rahmens werden gelöscht (wie
    Punkt 42: Pfad + Malbefehl, Bild-Do, Text streichen, unbenutzte Ressourcen weg); Objekte, die den Rahmen schneiden,
    bleiben und werden am Rahmen per Clip abgeschnitten (Vektoren nicht geometrisch zerschneiden – Kurven, Text,
    Verläufe blieben sonst nicht exakt); (b) nur die ausgewählte/aktuelle Seite; (c) ja, danach Skalieren und Rand wie
    im Dialog „Zuschneiden und skalieren“ (Rand ab Rahmen, gehört zum Endformat); (d) ja, Einrasten an Seitenkanten,
    Inhalt-Rechteck und Objektkanten (Hüllrechtecke aus `objsel`, Fangabstand ca. 8 px, Alt hält das Einrasten aus).

44. [gestrichen vom Nutzer 19.11.2026] Änderungen festschreiben ohne Speichern (Wunsch 18.11.2026; Nutzer wählte „Festschreiben“): nach
    „Zuschneiden und skalieren“ (und allgemein) das Ergebnis zum neuen Ausgangsstand machen, wie frisch geöffnet –
    Rückgängig-Liste und Zwischenstände (temporäre `format_*`/`entfernt_*`/`farben_*`-Dateien) werden verworfen, das
    Original bleibt unverändert. Vorschlag: Datei ▾ „Änderungen festschreiben“ (auch Rechtsklick) und im Dialog
    „Zuschneiden und skalieren“/„Beschneiden“ ein Häkchen „danach festschreiben“. Umsetzung: `doc.write` in eine
    temporäre PDF (ersetzte Farben, Schneidekontur/Lack/Weiß und entfernte Objekte eingebrannt), als neues Dokument mit
    `origin` = bisheriger `display_path` öffnen (Titel, Speichern-Vorschlag und Ordner bleiben), Seite und Zoom behalten.
    Zu beachten: danach sind Zuweisungen nicht mehr einzeln entfernbar (sie stehen als Objekte in der Datei); beim
    Schließen/Öffnen weiter nachfragen, solange nicht gespeichert (Titel z. B. „festgeschrieben, nicht gespeichert“
    statt *), sonst ginge die Arbeit verloren.

45. [gestrichen vom Nutzer 19.11.2026] Idee, vom Nutzer „im Kopf behalten“ (18.11.2026, evtl. nicht nötig): Knopf „Übernehmen“ im Dialog „Zuschneiden und
    skalieren“, Dialog bleibt offen. Empfehlung: „Nachjustieren“ – jedes Übernehmen geht vom Stand beim Öffnen des
    Dialogs aus und ersetzt das vorige Ergebnis (ein Rückgängig-Schritt). Verketten (jeweils vom letzten Ergebnis) geht
    schon heute durch erneuten Aufruf des Dialogs.

46. [erledigt in 1.8.18] Beschneiden (1.8.17) – Fehler und Erweiterung (18.11.2026, noch nicht bauen):
    (a) FEHLER: Ohne aufgezogenen Rahmen einen Wert bei B eingeben und mit Tab weiter → B springt auf 0 zurück.
    Ursache: `app._crop_spin` legt den Rahmen aus den Feldern an, H ist noch 0 → Rahmen mit Höhe 0, das Beschneiden auf
    die Seite (`set_crop_rect` → `intersected`) ergibt ein leeres Rechteck, die Felder werden mit 0 neu gefüllt (oben
    links bleibt nur ein Griff stehen). Fix: solange kein Rahmen besteht, die Felder mit der ganzen angezeigten Seite
    vorbelegen (X/Y 0, B/H = Seitengröße) bzw. fehlende Werte aus der Seite nehmen; Rahmen mit Breite/Höhe 0 nie anlegen.
    (b) Wunsch (ändert Punkt 43 b „nur die ausgewählte Seite“): die Eingaben für den Zuschnitt auf ALLE in der
    Miniaturleiste markierten Seiten übernehmen. Ansatz: der Rahmen wird auf der aktuellen Seite aufgezogen; beim
    Anwenden gilt er in mm relativ zum Bezugspunkt der angezeigten Seite für jede markierte Seite (gleiche Lage ab
    oben links bzw. ab dem gewählten Bezugspunkt, z. B. Mitte – bei verschieden großen Seiten wichtig), je Seite
    begrenzt auf die Seite; Objekte außerhalb je Seite entfernt; ein Rückgängig-Schritt. Anzeige in der Leiste „gilt
    für n Seiten“, Vorschau im Dialog für die erste Seite, Hinweis bei abweichenden Seitengrößen. Zu klären: Bezug bei
    verschieden großen Seiten (Vorschlag: der gewählte Bezugspunkt der Leiste).

### Erledigt mit 1.8.3–1.8.5 (Wortlaut der Wünsche)

36. [erledigt in 1.8.3] Illustrator-Dateien (.ai) öffnen (Wunsch 17.11.2026). AI ab Illustrator 9 mit „PDF-kompatible Datei erstellen“
    (Standard) ist eine PDF (`%PDF`) mit Illustrators Bearbeitungsdaten (`/PieceInfo /Illustrator /Private`,
    `AIPrivateData1…n`) → direkt mit PyMuPDF/pikepdf öffnen, ohne Umwandlung. Umsetzung wie SVG: `.ai` in Datei-Dialog
    (`FILE_FILTER`), Ziehen & Ablegen (app/canvas/thumbs), Befehlszeile, Zuletzt geöffnet, Einfügen; `Document.origin` /
    `display_path` = AI-Datei, gespeichert wird als PDF (AI nie überschreiben); installer.iss Aufgabe „Öffnen mit für AI“
    (ProgId `PrimeView.AI`). Beim Öffnen Dateianfang prüfen: `%PDF` → öffnen; Platzhalterseite („This is an Adobe
    Illustrator file that was saved without PDF Content“) → Meldung „ohne PDF-Kompatibilität gespeichert – in Illustrator
    mit ‚PDF-kompatible Datei erstellen‘ neu speichern“; `%!PS-Adobe` (Illustrator ≤ 8, PostScript) → Meldung „alte
    AI-Version – in Illustrator als PDF speichern“ (kein Ghostscript in PrimeView). Bei Übergabe/Speichern die
    Illustrator-Privatdaten entfernen (PieceInfo der Seiten; machen oft die Hälfte der Datei aus).
    Testdateien des Nutzers (17.11.2026): `REA_TTO_Pfade.ai` (PDF 1.6, 1366 × 768 pt, ArtBox kleiner als die Seite,
    Ebene „Ebene 1“ als OCG, Privatdaten 332 von 740 KB), `REA_JET_HR_blue.ai` (PDF 1.5, 64,8 × 56 pt, Privatdaten 51 von
    82 KB), `TYROLIT_LOGO_CMYK (1).ai` (PDF 1.5, 2893,6 × 1188,4 pt, Privatdaten 151 von 180 KB), alle eine Zeichenfläche,
    keine Spotfarben, kein Output Intent; MediaBox = Trim = Bleed = Zeichenfläche. `Audi_3D_logo.ai` ist Illustrator 6
    (1999, `%!PS-Adobe-3.0`, Spotfarben PANTONE 186 CV / Pantone Cool Gray 9) → Fall „alte AI-Version“.
    Einzeln hochgeladene AI-Dateien kamen beschädigt an (Bytes > 127 durch EF BF BD ersetzt) – als ZIP unversehrt
    (`Test_AI.zip`, 17.11.2026). Ergebnis mit PyMuPDF: alle drei PDF-basierten Dateien werden richtig dargestellt (reine
    Pfade, kein Text, keine Bilder, Prozessfarben). Creator: Illustrator CC 2017 (JET), 24.3 Mac (TYROLIT), 30.8 (TTO).
    Ohne Privatdaten (PieceInfo entfernt, unbenutzte Objekte weg, Objektströme): TTO 590 → 31 KB, JET 64 → 24 KB,
    TYROLIT 117 → 23 KB. TTO: kleines Logo (ArtBox 72 × 54 pt) auf großer Zeichenfläche 1366 × 768 pt – Idee: Option „auf
    Grafik zuschneiden“ (ArtBox als CropBox/TrimBox), nicht beauftragt. Neu: `Husqvarna_logo.ai` = „Adobe Illustrator(TM)
    exported from CorelDRAW 8.0“, PostScript → ebenfalls Fall „alte AI-Version“.
    Zweite Testsendung (`MRZ_Beschriftung_Fenster_final.zip`, 17.11.2026): `MRZ_Beschriftung_Fenster_final.ai`
    (Illustrator 28.4 Mac, PDF 1.6, 1594 KB): zwei Zeichenflächen → zwei Seiten, je 4365,4 × 5669,3 pt (154 × 200 cm),
    alle Boxen = Zeichenfläche; Spotfarbe Separation „Fensterrahmen“ (Alternativfarbe ICCBased CMYK 0/100/0/0 – Markierung
    der Fensterrahmen, magenta), Text „FENSTERRAHMEN“ live (MyriadPro-Regular, eingebettet), Rest Pfade; eine Ebene, keine
    ausgeblendet; Darstellung richtig. `…_opdf.ai` = ohne PDF-Kompatibilität gespeichert: PDF 1.5, Creator „Adobe
    Illustrator CS5“ (feste Vorlage, unabhängig von der Illustrator-Version), eine Seite in Zeichenflächengröße, KEINE
    Pfade, nur ein kleiner Textblock unten links in mehreren Sprachen, deutsch beginnend „Dies ist eine Adobe®
    Illustrator®-Datei, die ohne PDF-Inhalt gespeichert wurde.“ → Erkennung sprachunabhängig: AIPrivateData vorhanden
    UND Seite ohne Pfade/Bilder UND Text enthält „Illustrator“ und „PDF“ (nicht nur den englischen Satz prüfen).
    Noch ohne Testdatei: ausgeblendete Ebenen.

37. [erledigt in 1.8.4/1.8.5] Schneidekontur / Lack / Weiß für manuell ausgewählte Objekte (Wunsch 17.11.2026). Bisher gilt
    eine Zuordnung in „Farben ersetzen“ immer für alle Objekte einer Farbe. Neu: Werkzeug „Objekte auswählen“
    (Werkzeugleiste + Taste, schließt Lupe/Text aus): Klick wählt das oberste Objekt unter dem Zeiger (Treffer über die
    Geometrie aus `corel.collect_strokes`/`_obj_geometry`, Konturen auf der Linie), Umschalt+Klick fügt hinzu/entfernt,
    Rahmen ziehen wählt alle Objekte im Rahmen, Alt+Klick wählt das darunterliegende; Esc hebt auf. Auswahl als blaue
    Umrisse über der Seite, Statuszeile „n Objekte (Farben …)“. Rechtsklick auf die Auswahl: dasselbe Menü wie in
    „Farben ersetzen“ (✂ Schneidekontur (CutContour) / ◆ Lack als Fläche (RDG_GLOSS) / ◻ Weiß als Fläche (RDG_WHITE) /
    Alle drei / Lack + Weiß) plus „Zuweisung entfernen“. Ergebnis wie bei den Farbregeln seit 1.7.13: je Seite und
    Funktion EIN verschmolzenes Objekt (zusammen mit farbbasierten Zuweisungen derselben Spotfarbe), Weiß/Lack
    überdruckend als Fläche, Schneidekontur als Linie obenauf. Technik: Objekte brauchen eine stabile Kennung (Seite,
    Inhaltsstrom/Form, Index des Malbefehls bzw. Textblock+Buchstabe) → `_welded_shapes` blendet statt „andere Farben“
    alle nicht ausgewählten Objekte per `n` bzw. `Tr 3` aus und verschmilzt den Rest über `corel.export`. Speicherung im
    Dokument (Rückgängig/Wiederholen, Speichern, Übergaben); NICHT in `.pvcolors` (Kennungen gelten nur für diese Datei).
    Anzeige wie bisher (Ansicht „Lack / Weiß“, Schnittvorschau, Umrisse). Offene Fragen an den Nutzer: Abstand/Versatz
    für die Schneidekontur (z. B. 1–3 mm um ein Logo) und Unterfüllen für Weiß gewünscht? Bilder in der Auswahl: Rechteck
    oder Umriss aus dem Alphakanal (freigestellte PNGs)? Auswahl auch „alle Objekte gleicher Farbe“ per Doppelklick?

47. [erledigt in 1.8.19/1.8.20, mit „Füllen“ und „Füllen – Rand wird schmaler“] „Zuschneiden und skalieren“: Endformat ohne Rechnen (Wunsch 19.11.2026). Anlass: A2 quer
    594 × 420 mm mit 7 mm weißem Rand wieder auf 594 × 420 – Nutzer hat in 1.8.18 Breite des Motivs 580 mm, Rand oben 7,
    links/rechts 7, unten 2,9 mm von Hand ausgerechnet (Ergebnis 594,0 × 420,0, Maßstab 97,6 %). Wunsch:
    (a) neue Größenart „Endformat“ mit B × H in mm, Vorgabe „Ausgangsformat beibehalten“ (Seitengröße der jeweiligen Seite,
    vom Nutzer ausdrücklich gut gefunden); daneben die Ränder wie bisher (Vorgabe „alle gleich“).
    (b) Motiv wird proportional so skaliert, dass es in Endformat minus Mindestrand passt („Einpassen“, nichts geht verloren);
    der übrige Platz geht in der kurzen Richtung zusätzlich in den Rand.
    (c) wählbare Ausrichtung des Motivs im Endformat (9 Punkte wie der Bezugspunkt beim Beschneiden, Vorgabe Mitte; im
    Screenshot des Nutzers z. B. oben = Rest komplett unten). Angezeigt werden die tatsächlichen Ränder je Seite.
    Optional (vorgeschlagen, nicht beauftragt): „Füllen“ = Motiv auf das Seitenverhältnis beschneiden, Rand überall exakt.
    Gilt für alle markierten Seiten (je Seite eigenes Ausgangsformat), auch im Beschneiden-Dialog.

48. [erledigt in 1.8.21] Beschneiden (C) und „Zuschneiden und skalieren“ trennen (Wunsch 19.11.2026):
    (a) Rechtsklick „Zuschneiden und skalieren …“ bleibt wie bisher (Dialog mit Größe/Endformat/Rand).
    (b) Beschneiden über die Schaltfläche/Taste C ohne Dialog: „Anwenden“ (bzw. Enter) beschneidet sofort auf den Rahmen –
    Objekte ganz außerhalb entfernt, angeschnittene abgeschnitten, Seitengröße = Rahmen, kein Skalieren, kein Rand; gilt
    weiter für alle markierten Seiten (gleiche Größe/Lage zum Bezugspunkt), Strg+Z.
    (c) Beim Einschalten von C ist sofort die ganze Seite als Rahmen ausgewählt (Griffe an den Seitenkanten, Felder
    vorbelegt). Vorschlag: Ziehen innerhalb des seitengroßen Rahmens zieht einen neuen Rahmen auf, sobald er kleiner ist,
    verschiebt Ziehen innen ihn wie bisher; „Anwenden“ ist gesperrt, solange der Rahmen der ganzen Seite entspricht.
    Skalieren/Rand danach über Rechtsklick → „Zuschneiden und skalieren“ (Zuschneiden aus, Endformat usw.).

49. [erledigt in 1.8.22, pf_style.py in allen fünf Ordnern] Eingabefelder: beim Anklicken sofort aktiv, neue Eingabe ersetzt den Inhalt und wird direkt übernommen (Wunsch
    19.11.2026, noch nicht bauen; Anlass Beschneiden-Leiste B = 210,1 mm). Vorschlag: (a) Klick (Maus/Touch) in ein Zahlen-
    oder Textfeld markiert den ganzen Inhalt (wie bei Tab), Tippen ersetzt ihn; zweiter Klick setzt den Cursor normal.
    Umsetzung als Ereignisfilter für alle QAbstractSpinBox/QLineEdit der Anwendung. (b) „direkt übernommen“: Zahlenfelder
    übernehmen den Wert während des Tippens (kurze Verzögerung ca. 0,4 s, damit 5 → 50 → 500 nicht dreimal rechnet),
    Enter/Tab wie bisher. Umfang (Nutzer, 19.11.2026): ALLE fünf Programme – daher in `pf_style.py` (gemeinsames Modul,
    in PMM-Analyzer, ProofView, PrimeView, ArgyllCal, SpotPalette identisch ändern), z. B. Ereignisfilter, den
    `apply_app_theme` an der QApplication installiert; Teil (b) nur dort, wo das Programm den Wert erst nach Enter
    übernimmt (keyboardTracking aus) – je Programm prüfen. Hinweis in den Sammellisten PMM-Analyzer/ArgyllCal/
    SpotPalette; ProofView hat keine eigene Sammelliste.

50. [erledigt in 1.8.23] „Zuschneiden und skalieren“, Größe Endformat: tatsächliche Ränder direkt in den Randfeldern zeigen (Wunsch 19.11.2026,
    für die nächste Version, noch nicht bauen; Beispiel A2 quer, 7 mm, „Füllen – Rand wird schmaler“, oben Mitte → Feld
    „unten“ zeigt 2,9 statt 7,0). Vorschlag: Die Seiten, deren Rand sich aus Endformat/Ausrichtung ergibt (Einpassen: Seiten
    mit Zuschlag, Rand wird schmaler: Gegenseite der Ausrichtung), zeigen den berechneten Wert, sind gesperrt (andere
    Schriftfarbe, Tooltip „berechnet aus Endformat und Ausrichtung – eingegeben x mm“); die übrigen Felder bleiben Eingabe.
    Der eingegebene Wert bleibt intern Grundlage (keine Rückkopplung), „alle gleich“ wirkt nur auf die Eingabefelder.
    Wechsel von Art/Ausrichtung/Endformat aktualisiert sofort; bei anderen Größenarten wieder alle Felder frei. Mehrere
    markierte Seiten mit verschiedenen Ergebnissen: Werte der ersten Seite, Hinweis in der Vorschauzeile.

51. [erledigt in 1.8.23] Sammelbogen in Einzelobjekte zerlegen (Wunsch 20.11.2026, noch nicht bauen). Anlass `Colandis.pdf` (InDesign CS6
    „Grafik 1zu1“, eine Seite, TrimBox 3186,9 × 1074,7 mm, 568 Vektorobjekte, Text, keine Bilder). Probe mit
    `objsel.page_objects` + Hüllrechtecke, zusammengefasst bei Abstand < 3 mm: genau 8 Objekte wie sichtbar – weiße Tafel mit
    Texten und 6 Icons 1832,1 × 1016,1, drei Farbtafeln je 400,2 × 640,2, QR-Codes 214,6 × 271,1 und 145,8 × 184,2, zwei
    Pfeil-Logos je 203,3 × 160,3 mm. Vorschlag: Rechtsklick „In Einzelobjekte zerlegen …“ (markierte Seiten) → Dialog mit
    Vorschau (gefundene Objekte nummeriert als Rahmen auf der Seite), Abstand zum Zusammenfassen (Vorgabe 3 mm), Rand je
    Objekt (Vorgabe 0), Hintergrund in Seitengröße ignorieren, Reihenfolge von oben links; Klick auf einen Rahmen = weglassen,
    Umschalt+Klick = mit Nachbarn zusammenfassen. Ergebnis: je Objekt eine neue Seite (Größe = Objekt, technisch wie
    Beschneiden je Rahmen: Objekte außerhalb entfernt, angeschnittene abgeschnitten), eingefügt hinter der Originalseite
    (Strg+Z). Entscheidungen des Nutzers (20.11.2026): (1) Originalseite bleibt bestehen, die Einzelseiten kommen direkt
    dahinter; (2) genau auf Objektgröße, kein Rand/Beschnitt (Randfeld entfällt im Dialog); (3) loser Text ohne eigene Fläche
    zählt als eigenes Objekt (wird nur mit Text/Objekten in < Abstand zusammengefasst, nicht dem nächsten Objekt zugeschlagen).

52. [erledigt in 1.8.24] Zerlegen (1.8.23): Objektgröße bei Schneidekonturen auf die Schnittlinie messen (Wunsch 20.11.2026, noch nicht bauen).
    Anlass Colandis: jedes Objekt hat eine Kontur in der Spotfarbe „CutPath“ (Separation, Alternativfarbe 100 % K, 0,5 pt;
    beim Farbfeld Fläche + Kontur in einem B-Objekt). 1.8.23 misst das Hüllrechteck inkl. Linienbreite → Seiten 400,2 ×
    640,2 mm statt 400 × 640, die ganze Linie liegt sichtbar am Seitenrand (beim Nutzer weiß – vermutlich Bibliothekswert
    für „CutPath“ bei eingeschaltetem Farbfächer). Gewählt (Nutzer): Konturen in Schneide-Spotfarben (`corel.is_cut_space` /
    `outline.is_cut_name`) zählen mit der Linienmitte (Pfadgeometrie ohne Linienbreite; bei Fläche + Kontur im selben
    Objekt die Fläche), damit die Seite genau der Schnittlinie entspricht (400 × 640 mm) und die Kontur exakt auf der
    Seitenkante liegt; die Kontur bleibt vollständig in der Datei (äußere halbe Linienbreite außerhalb der Seite, nicht
    sichtbar). Andere Konturen weiter mit Linienbreite. Prüfen, dass der Clip beim Beschneiden die Kontur nicht entfernt
    (Objekt schneidet den Rahmen → bleibt) und die Schnittvorschau sie auf der Kante zeigt.

53. [erledigt in 1.8.24] Verschmelzen schließt Rundungsfugen (Wunsch 20.11.2026, noch nicht bauen). Anlass: QR-Code aus Colandis (nach
    Zerlegen Seite 6) in der Schnittvorschau – viele Innenlinien zwischen den Modulen. Ursache: der QR-Code ist EIN Objekt
    aus 342 Rechtecken (`re`, Kantenlänge 15,214 pt), auf 3 Nachkommastellen gerundet → zwischen Nachbarn Fugen bzw.
    Überlappungen von 0,001–0,004 pt (z. B. 6455,19 + 15,214 = 6470,404, Nachbar beginnt bei 6470,407). Verschmelzen
    (cutprep/`corel._weld_groups`, unary_union) lässt solche Haarfugen stehen: 186 Teile, 1351 Punkte. Probe mit Schließen
    (buffer +ε, dann −ε, Gehrung) ab ε = 0,005 pt: 25 Teile, 427 Punkte, Flächenzuwachs 6,4 pt² (nur die Fugen); diagonal
    sich berührende Module hängen dann an einem Punkt zusammen. Vorschlag: beim Verschmelzen (CoCut, CorelDRAW,
    PrintFactory Editor, Schnittvorschau, Schneidekontur/Lack/Weiß aus Farbregeln) Fugen bis 0,01 pt (≈ 0,004 mm) schließen,
    größere Abstände bleiben unverändert (bisher bewusst ohne Schließen; die Objektauswahl schließt 0,1 pt). Vorher alle
    Testdateien per Pixel-/Objektvergleich gegenprüfen.

## Wünsche nach PrimeView 1.8.25 (54, 55 erledigt in 1.8.26)

54. [erledigt in 1.8.26] Rechtsklickmenü der Objektauswahl: Kennzeichen auch vor „Alle drei …“ und „Lack + Weiß“ (Wunsch 20.11.2026, noch nicht
    bauen). Bisher haben nur die Einzeleinträge Schneidekontur (magenta Rahmen), Lack (rosa 244/171/183) und Weiß (mint
    122/222/214) ein Kennzeichen (`icons.finish_icon`). Vorgabe des Nutzers: immer nur EIN Feld.
    „Lack + Weiß“: ein Feld in der Mischfarbe, die die Seitenansicht zeigt, wo Weiß und Lack übereinanderliegen
    (`render_pil`: Motiv + 0,5 × (Schicht − Motiv) je Art, auf Papierweiß ≈ 183/197/199).
    „Alle drei …“: dasselbe Mischfarbenfeld, zusätzlich mit dem magentafarbenen Rahmen der Schneidekontur.
    Umsetzung z. B. `finish_icon("gw")` / `finish_icon("cgw")`; gleiche Kennzeichen im Menü „✂ Kontur · Lack · Weiß“ in
    „Farben ersetzen“.

55. [erledigt in 1.8.26; „Kombination aufheben“ je Teilpfad wie „Trennen“ in CorelDRAW] Objektauswahl, Rechtsklickmenü: „Gruppierung aufheben“ / „Gruppieren“ und „Kombination aufheben“ / „Kombinieren“
    (Wunsch 20.11.2026, noch nicht bauen). Zweck (Nutzer): in PrimeView genauer arbeiten – z. B. EINEN Buchstaben eines
    Wortes mit Weiß unterlegen oder bei einer Schneidekontur kleine Teile löschen. Die Weitergabe bleibt wie bisher:
    Weiß, Lack und Schneidekontur gehen je als EIN Element an CorelDRAW, Editor, CoCut usw.; der Seiteninhalt wird durch
    Gruppieren/Kombinieren NICHT umgeschrieben.
    Vorschlag:
    - „Gruppierung aufheben“ (Wort): die Buchstaben des gewählten Wortes werden einzeln wählbar (bisher wählt ein Klick immer
      das ganze Wort, `objsel.with_word`). „Gruppieren“ fasst sie wieder zum Wort zusammen. Merkt sich das Dokument je Seite
      (mit Rückgängig), Anzeige der Auswahl wie bisher.
    - „Kombination aufheben“ (Pfad mit mehreren Teilen, z. B. QR-Code, Punkt des „i“, Logo aus vielen Teilflächen): die Teile
      (je Außenform mit Löchern) werden einzeln wählbar; „Kombinieren“ macht das rückgängig. Zuweisungen von Weiß, Lack und
      Schneidekontur können sich dann auf einzelne Teile beziehen (Auswahl-Kennung Objekt + Teil statt nur Objekt).
    - „Element entfernen“ auf einzelne Teile: nur diese Teilpfade werden aus dem Pfad gelöscht (Rest bleibt ein Objekt).
      Für eine Schneidekontur, die schon in der Datei steht (z. B. CutPath bei Colandis), heißt das: Kombination aufheben,
      kleine Teile wählen, entfernen. Für eine von PrimeView erzeugte Schneidekontur: die kleinen Teile der Ausgangsobjekte
      aus der Zuweisung herausnehmen – die Kontur wird ohne sie neu verschmolzen.

## Wünsche nach PrimeView 1.8.26 (56 erledigt in 1.8.27)

56. [erledigt in 1.8.27, dazu Teile einzeln umfärben und „Kombinieren“ wie CorelDRAW] Spotfarbe aus der Bibliothek nur den markierten Objekten zuordnen (Wunsch 21.11.2026). Bisher wirkt
    „Farben ersetzen“ immer auf alle Objekte einer Farbe im ganzen Dokument. Vorschlag:
    - Objektauswahl, Rechtsklick „Spotfarbe zuordnen …“ → kleiner Dialog wie die rechte Seite von „Farben ersetzen“
      (aktive Bibliotheken, Suchfeld, Farbfeld, Name · Bibliothek, ⚠ bei Namen in mehreren Bibliotheken, „Bibliotheken …“),
      Auswahl „Fläche / Kontur / beides“, Alternativfarbe Bibliothekswert (Lab) wie bisher Standard.
    - Umsetzung wie „Element entfernen“: Seite aufbereitet (`objsel.prepared_page`), vor dem Pfad des Objekts
      `q /PVSpotN cs 1 scn` (Kontur `CS`/`SCN`), nach dem Malbefehl `Q`; neuer Separation-Farbraum mit dem Bibliotheksnamen
      und Lab-Alternativfarbe (wie `recolor._spot_space`), neue Quelle über `Document._adopt` (Strg+Z, Zuweisungen bleiben).
      Gilt für Anzeige, Speichern und alle Übergaben; Überdrucken bleibt.
    - Grenzen: Bilder und Verläufe nicht (Hinweis); Teile einer aufgehobenen Kombination nur als ganzes Objekt; auf der
      Seite ist Text danach in Kurven, Formen aufgelöst (wie bei „Element entfernen“); Pfade, die zugleich Beschneidung
      sind, bekommen die Farbe ohne q/Q-Klammer.
    Entscheidungen des Nutzers (21.11.2026): (a) Fläche / Kontur / beides im Dialog wählen; (b) Text der Seite in Kurven ist
    in Ordnung; (c) Tonwert übernehmen – vorhandene Spotfarbe mit 50 % wird zur neuen Spotfarbe mit 50 % (Prozessfarben
    und Vollton 100 %).

## Wünsche nach PrimeView 1.8.27 (57–59 erledigt in 1.8.28; 60, 61, 63 erledigt in 1.8.29; 62 erledigt in 1.8.30)

57. [erledigt in 1.8.28] Statuszeile der Objektauswahl: Hinweis „Tonwert 0 %“ bei Konturen (Wunsch 21.11.2026, noch nicht bauen). Anlass
    `REA_Strategie_A1_06-2026.pdf`: Vision-/Mission-Kasten haben eine Kontur 1,5 pt in Separation „Black“ mit 0 % – nicht
    sichtbar; „Spotfarbe zuordnen …“ übernimmt den Tonwert, die Kontur bleibt unsichtbar („06“ mit 0 %). Gewünscht nur
    eine Info, keine Änderung am Zuordnen: in `objsel.describe` bei Kontur bzw. Fläche+Kontur, deren Konturfarbe
    (`PageObj.scol`) Tonwert 0 hat (Separation/einfarbige DeviceN mit 0, ggf. auch Grau/CMYK ohne Farbauftrag prüfen),
    „1 Kontur (Tonwert 0 %)“ bzw. bei mehreren „3 Konturen, davon 2 mit Tonwert 0 %“; erscheint damit auch in der
    Kopfzeile des Rechtsklickmenüs. Optional dieselbe Info im Dialog „Spotfarbe zuordnen“ (Zeile „Auswahl: …“).

58. [erledigt in 1.8.28] „Spotfarbe zuordnen …“: Auswahl „Anwenden auf“ nur bei Objekten mit Fläche UND Kontur (Wunsch 21.11.2026, noch nicht
    bauen). Bisher immer sichtbar; wählt man „Fläche“ für eine reine Kontur, wird sie übersprungen („keine Fläche“).
    Neu: Sind nur reine Flächen bzw. reine Konturen markiert (`kind` fill/stroke), entfällt die Zeile, jedes Objekt bekommt
    die Spotfarbe auf dem, was es hat (Fläche bzw. Kontur). Ist mindestens ein Objekt „Fläche+Kontur“ (`kind` both, PDF
    `B`/`B*`/`b`/`b*`, z. B. Colandis-Farbtafeln mit Fläche + CutPath-Kontur) dabei, erscheint die Auswahl mit Hinweis
    „n Objekt(e) mit Fläche und Kontur“ und gilt nur für diese; die übrigen werden automatisch umgefärbt. Teile/eigene
    Kombinationen nach dem `kind` ihres Objekts. `objsel.recolor_page` bekommt dafür je Objekt das Ziel (z. B. target
    nur für both, sonst „auto“); `sel_spot_target` merkt weiter die Wahl für Fläche+Kontur.

59. [erledigt in 1.8.28] „Spotfarbe zuordnen …“: Tonwert nur bei echten Spotfarben behalten (Nutzer 21.11.2026). Anlass REA:
    Fläche Separation „Black“ 8,3 % wurde PANTONE 210 C mit 8,3 %. Prozesskanäle als Separation (Cyan, Magenta, Yellow,
    Black) zählen als Prozessfarbe → 100 %. Hinweis „Tonwert 0 %“ (Punkt 57) bleibt trotzdem für alle Konturen mit 0 %.

60. [erledigt in 1.8.29] FEHLER Anzeige „Lack + Weiß“ deckend statt transparent (21.11.2026, Screenshot REA-Vision-Kasten, noch nicht bauen):
    Wo Weiß UND Lack auf derselben Fläche liegen, verschwindet das Motiv (Text) ganz unter einer grauen Fläche; nur Weiß
    bzw. nur Lack ist halbtransparent. Ursache `render.render_pil`: je Schicht `out += 0,5 × (Schicht − Motiv)` – bei zwei
    Schichten heben sich die Motivanteile auf (0,5 W + 0,5 L, Motiv × 0). Vorschlag: Deckung je Schicht abschätzen
    (m = Abweichung vom Motiv, 0–1) und durch die Zahl der überlagernden Schichten teilen:
    `out = Motiv + 0,5 × Σ(Schicht − Motiv) / max(1, Σ m)` → Überlappung in der Mischfarbe (≈ 183/197/199 auf Weiß, wie
    das Kennzeichen „Lack + Weiß“) mit derselben Transparenz wie eine einzelne Schicht; Text bleibt zu 50 % sichtbar.
    Gilt für Seitenansicht, Miniaturen und Druck aus PrimeView; die Datei selbst ist nicht betroffen.

61. [erledigt in 1.8.29] Tastenkürzel wie CorelDRAW in der Objektauswahl (Wunsch 21.11.2026, noch nicht bauen): Strg+L = „Kombinieren“,
    Strg+K = „Kombination aufheben“. Konflikt: Strg+L dreht bisher die markierten Seiten um −90° (`a_rotl`, Strg+R +90°);
    Strg+K ist frei. Vorschlag wie bei Entf: Ist das Werkzeug „Objekte auswählen“ aktiv und eine Objektauswahl vorhanden,
    wirkt Strg+L als Kombinieren (`_split_sel(cv, "combine")`), sonst wie bisher Drehen −90°. Strg+K nur mit Objektauswahl
    (`_split_sel(cv, "uncombine")`). Nichts tun bzw. Statuszeile „nicht möglich“, wenn der Eintrag im Rechtsklickmenü
    gesperrt wäre (`_split_state`). Kürzel im Rechtsklickmenü anzeigen („Kombinieren   Strg+L“), Tooltip/Hilfe/LIESMICH.

62. [erledigt in 1.8.30] Schneidekontur der Objektauswahl standardmäßig nur als Außenkontur (Wunsch 22.11.2026, noch nicht bauen). Anlass REA:
    Rahmen des Vision-Kastens (Kontur Black 0 %, als Linienband = Ring) + Auge markiert → Kontur mit Abstand außen UND
    innen am Loch des Rings. Vorschlag: in `recolor._merge_selection` (bzw. `objsel.shape` für c) bei der Schneidekontur
    Löcher schließen (je Polygon nur `exterior`, vor dem `buffer(Abstand)`), so dass nur die Außenkontur entsteht; im
    Abstandsdialog (`app._assign_sel`, bisher `QInputDialog.getDouble`) ein Häkchen „Innere Konturen (Löcher)
    mitschneiden“ (Standard aus, Einstellung merken, Teil des `sel_rules`-Schlüssels bzw. eigener Wert). Auch für
    „Alle drei …“. Lack/Weiß bleiben unverändert (Löcher dort richtig). Prüfen: Farbregeln aus „Farben ersetzen“
    (Schneidekontur ohne Abstand) – dort nicht ändern, außer der Nutzer wünscht es.

63. [erledigt in 1.8.29] Schneller nach einer Zuweisung (Wunsch 22.11.2026). Messung REA A1, Zoom 200 %:
    Zuweisen selbst 0,1–0,2 s, aber neues Grundbild erst nach 6,3 s, Seite solange weiß. Ursache: Seiten mit Weiß/Lack
    werden 3× ganz gerendert (Motiv + je Schicht); `_reset_renders` gibt alle Bilder frei. Umgesetzt: (a) `canvas.rebuild`
    lässt bei gleicher Seite (uid, Drehung, Box, Größe) das bisherige Bild stehen (`base_scale` None = neu anfordern,
    Detailbild als `tile_stale`, beim neuen Grundbild verworfen); `_reset_renders` gibt nichts mehr frei; Miniaturen über
    `thumb_last` bis zum neuen Bild. (b) `render._finish_regions`: Bereich der Weiß-/Lackflächen je Art aus einer
    700-px-Vorschau (einmal je Datei/Seite/Drehung/Box), `render_pil` rendert die Schichten nur dort (an das Pixelraster
    gelegt, eingesetzt). Ergebnis 2,9 s, Abweichung zur Ganzseiten-Schicht höchstens 5/255 an Kanten.

## Wünsche nach PrimeView 1.8.30 (64–67 erledigt in 1.8.31; 68–74 erledigt in 1.8.32)

64. [erledigt in 1.8.31] Rahmen ziehen wählt berührte Objekte – Tasten wie CorelDRAW (Wunsch 22.11.2026, noch nicht bauen). Bisher beim
    Rahmenziehen im Werkzeug „Objekte auswählen“: ohne Taste = vollständig umschlossene Objekte, Umschalt = hinzufügen,
    Alt = abwählen (seit 1.8.7), Strg = Lupe. Neu (Vorgabe des Nutzers „wie in CorelDRAW“):
    - Umschalt + Rahmen = hinzufügen/abwählen: nicht gewählte Objekte im Rahmen kommen dazu, bereits gewählte fallen
      heraus (umschalten wie in CorelDRAW; Umschalt+Klick wie bisher).
    - Alt + Rahmen = alle Objekte, die der Rahmen berührt (nicht nur vollständig umschlossene); Alt+Umschalt = berührte
      Objekte umschalten (hinzufügen/abwählen).
    - Das bisherige Abwählen mit Alt (1.8.7) entfällt bzw. geht in Umschalt auf. Strg + Rahmen bleibt Lupe;
      Alt+Klick (darunterliegendes Objekt wählen) bleibt.
    Umsetzung: `objsel.in_rect(..., touch=True)` mit `intersects` statt `within` (Teile/eigene Kombinationen und Wörter
    wie bisher – ein berührter Buchstabe wählt das ganze Wort, solange die Gruppierung nicht aufgehoben ist);
    `canvas._osel_rect` wertet Alt/Umschalt aus; Hilfetext, Statuszeile und LIESMICH anpassen.

65. [erledigt in 1.8.31] Rechtsklickmenü der Miniaturleiste: „Seite duplizieren“ (Wunsch 22.11.2026, noch nicht bauen). Eintrag bei
    Drehen/Zuschneiden/Löschen (`app._page_menu`), Text „Seite duplizieren“ bzw. „Markierte Seiten duplizieren (n)“,
    Kürzel Strg+D (frei); jede markierte Seite kommt als Kopie direkt hinter ihr Original, Kopien danach markiert,
    ein Rückgängig-Schritt. Wichtig: die Kopie muss eine EIGENE Seite sein, kein zweiter Verweis auf dieselbe
    Quellseite – Objektauswahl-Zuweisungen (`sel_rules`, Schlüssel Quelle/Seite), Gruppierung/Kombination
    (`sel_split`), Element entfernen und Spotfarbe zuordnen hängen an (Quelle, Seite) und würden sonst beide Seiten
    ändern; außerdem nimmt `Document.write` an, dass jede Quellseite nur einmal vorkommt. Umsetzung: Seiten in eine
    neue Quelle kopieren (wie `_adopt`, Plan ohne Änderungen), `sel_rules`/`sel_split` und ICC-Farbregeln auf die Kopie
    übertragen; Drehung übernehmen. Farbregeln aus „Farben ersetzen“ gelten ohnehin im ganzen Dokument.

66. [erledigt in 1.8.31] Überfüllung für Vektorobjekte mit Schneidekontur, zählt nicht zur Objektgröße (Wunsch 22.11.2026, noch nicht bauen).
    Zweck: Plottertoleranz beim Konturschnitt – liegt die Schneidekontur auf der Objektkante (z. B. Colandis-Farbtafeln mit
    CutPath), entsteht bei Versatz ein weißer Blitzer. Vorschlag: die Objekte, die an die Schneidekontur stoßen, werden
    um die Überfüllung (Vorgabe z. B. 2 mm) nach außen in ihrer eigenen Farbe erweitert – je Objekt `buffer(Überfüllung)`
    in seiner Füllfarbe UNTER den Seiteninhalt gelegt und auf den Streifen außerhalb der Schneidekontur begrenzt (innen
    ändert sich nichts, auch keine weißen Lücken zwischen Objekten). Mehrfarbige Kanten: jedes Objekt verlängert seine
    eigene Farbe. Bilder und Verläufe nicht (Hinweis). Markiert (z. B. `/PVbleed BDC`), damit Inhalt-Rechteck
    (`fitpage.content_box`, Zerlegen `find_objects`), Umrisse und Schnittvorschau die Überfüllung nicht mitzählen;
    Seitengröße/Objektgröße = Schnittlinie, die Überfüllung liegt außerhalb (Beschnitt).
    Zusatz „Weißen Rand hinzufügen“ (Zuschneiden und skalieren): Rand wird ab der Schneidekontur gemessen (schon so für
    Konturen aus der Objektauswahl und Schneide-Spotfarben in der Datei, Linienmitte); der Clip am Motiv-Rechteck muss
    dann um die Überfüllung größer sein, sonst wird sie abgeschnitten. Ist der Rand kleiner als die Überfüllung, wird die
    Überfüllung auf den Rand begrenzt (Hinweis).
    Geklärt (Nutzer, 22.11.2026): (1) für beide – Schneidekonturen in der Datei (CutContour/CutPath …) und aus der
    Objektauswahl; (2) nur Objekte, deren Kante auf der Schneidekontur liegt – bei Kontur mit Abstand bleibt der weiße
    Zwischenraum, keine Überfüllung; (3) Feld „Überfüllung … mm“ im Schneidekontur-Dialog der Objektauswahl und in
    „Zuschneiden und skalieren“ / „In Einzelobjekte zerlegen“, Vorgabe 2 mm, Einstellung merken.

67. [erledigt in 1.8.31] Schneidekonturen im Rechtsklickmenü der Objektauswahl bearbeiten – auch die aus „Farben ersetzen“, mit „Kontur
    versetzen …“ (Wunsch 22.11.2026, noch nicht bauen). Bisher lassen sich Konturen aus Farbregeln nur im Dialog „Farben
    ersetzen“ entfernen, und sie sind in der Objektauswahl nicht wählbar (`objsel` liest die Originalseite `src.path`,
    die erzeugten Konturen stehen nur in der Anzeigekopie). Drei Arten:
    (a) Kontur aus der Objektauswahl (`sel_rules` „c“): Rechtsklick auf die Kontur bzw. ihre Objekte → „Kontur
        versetzen … mm“ (Abstand ändern, auch negativ = nach innen), „Innere Konturen mitschneiden“ an/aus, „Entfernen“.
        Einfach: nur der Schlüssel der Regel ändert sich.
    (b) Kontur aus einer Farbregel (`rules` (Farbe, „c“), gilt im ganzen Dokument, auch in `.pvcolors`): Treffer auf die
        erzeugte Form (aus dem Cache von `recolor._welded_shapes`) wählbar machen; beim Bearbeiten wird die Farbregel für
        die betroffenen Seiten in eine Objektauswahl-Regel umgewandelt (Objekte derselben Farbgruppe wie die Farbregel,
        inkl. fast gleicher Farben `near_color`, Fläche + Kontur) und die Farbregel dort ausgenommen; danach wie (a).
        Zu klären: wirkt das Bearbeiten nur auf die markierten Seiten (Grundsatz) oder ändert es die Farbregel im ganzen
        Dokument?
    (c) Kontur in der Datei (CutContour/CutPath als Linie): „Kontur versetzen … mm“ = Linie durch eine versetzte Linie
        gleicher Spotfarbe/Breite ersetzen (geschlossene Pfade → Fläche → `buffer` → geglättet über den Bézier-Fit aus
        `cutprep`; offene Pfade nicht, Hinweis), neue Quelle wie „Element entfernen“; „Entfernen“ gibt es schon.
    Überfüllung (Punkt 66) richtet sich danach: nach dem Versetzen liegt die Kontur nicht mehr auf der Kante → keine
    Überfüllung, außer bei Abstand 0.

68. [erledigt in 1.8.32] FEHLER Überfüllung (1.8.31, Screenshot 22.11.2026, navy Buchstabe, Zoom 3974 %): schmale weiße Flächen zwischen
    Schneidekontur und Überfüllung. Ursache: Die Überfüllung beginnt erst an der Schnittlinie (Streifen = Kontur-Fläche
    gepuffert minus Kontur-Fläche). Wo die Kontur ein wenig außerhalb der Objektkante liegt, bleibt der Spalt zwischen
    Objektkante und Kontur weiß – im Screenshot an der Ecke unten links (Kontur mit eckigem Absatz) und rechts am Bogen.
    Vorschlag: Streifen etwas nach innen erweitern (Kontur-Fläche gepuffert minus Kontur-Fläche um ca. 0,5 pt nach innen
    verkleinert), so dass die Verlängerung des Objekts lückenlos an seine Kante anschließt; darüberliegende Objekte bleiben
    ausgespart wie bisher. Zusätzlich prüfen, warum die Kontur hier nicht exakt auf der Kante liegt (Datei des Nutzers
    nötig: Kontur aus Objektauswahl, Farbregel oder schon in der Datei gespeichert?).
    Analyse (22.11.2026, `REA_Strategie_A1_06-2026_bleed.pdf`, Kontur über die Objektauswahl, mit dem freigegebenen
    1.8.31 gespeichert): Die Kontur liegt jetzt exakt auf der Buchstabenkante (Kontur nur Linienzüge, innerhalb der Kontur
    nichts ungedruckt; Abweichung nur durch das Abflachen der Bézierkurven, ≤ 0,05 pt) – der eckige Absatz im Screenshot
    stammt vom ersten 1.8.31-Bau (geglättete Kontur). Die weißen Haarfugen gibt es aber weiter: gerendert mit 40-fachem
    Zoom liegen sie AUSSERHALB der Schnittlinie, zwischen Kontur und Überfüllung, bis ca. 0,1 pt breit (fast 10 000 weiße
    Pixel im Streifen ≤ 0,3 pt außen, praktisch keine innen). Ursache: `bleed.page_ops` schreibt die Überfüllung mit
    `objsel.geom_ops(ext, fill=True)` GEGLÄTTET (Bézier-Fit) – die Innenkante der Überfüllung soll genau auf der
    Schnittlinie liegen, wird durch die Glättung aber stellenweise nach außen gezogen. Lösung (noch nicht bauen):
    (a) Überfüllung exakt schreiben (`geom_ops(..., smooth=False)`, wie die Kontur seit 1.8.31); (b) die Überfüllung
    zusätzlich ca. 0,3 pt nach innen auf das eigene Objekt legen (`obj.geom ∩ Innenstreifen der Schnittlinie`, gleiche
    Farbe, darüberliegende Objekte weiter ausgespart) – deckt auch die ≤ 0,05 pt zwischen Kurve und abgeflachter Kontur
    und vermeidet Kantenglättungs-Säume zwischen Objekt und Überfüllung. Nebenbefund: bei offenen Buchstaben (Öffnung
    des „e“) läuft die Überfüllung in die Öffnung hinein – liegt außerhalb der Schnittlinie, wird weggeschnitten.

69. [erledigt in 1.8.32] Form der Überfüllung optimieren (Wunsch 22.11.2026, Screenshot Colandis-Pfeil-Logo, magentafarbene Winkel an der
    Oberkante des Schneiderahmens). Bisher = Objekt rundum um die Überfüllung gepuffert (Gehrung) und auf den Streifen
    außerhalb der Kontur begrenzt – bei schräg auf die Kontur treffenden Objekten wird die Verlängerung seitlich breiter
    und versetzt (Parallelogramm, das über die Winkelkanten hinaussteht), bei dicht nebeneinanderliegenden Objekten
    überlappen sich die Verlängerungen. Vorschlag „Kanten verlängern“: Kanten, die auf die Schnittlinie treffen, werden
    in ihrer Richtung geradlinig um die Überfüllung weitergeführt (der Winkel läuft einfach schräg weiter), begrenzt auf den
    Streifen außerhalb der Kontur; Rückfall, wo das nicht geht (Kurven, sehr flache Winkel unter ca. 15°): Querschnitt an
    der Schnittlinie senkrecht nach außen schieben. Ecken des Objekts auf der Kontur (z. B. Farbtafel-Ecken) bleiben spitz
    (Gehrung). Optional als Wahl im Dialog: „Kanten verlängern“ / „rundum (wie bisher)“.
    Geklärt (Nutzer, 22.11.2026): beide Optionen einbauen – Auswahl „Kanten verlängern“ / „rundum“ überall, wo die
    Überfüllung eingestellt wird (Schneidekontur-Dialog, Bearbeiten im Rechtsklickmenü, Zuschneiden und skalieren,
    Zerlegen), je Seite gespeichert wie `page_bleed`, Einstellung merken; Vorgabe „Kanten verlängern“.

70. [erledigt in 1.8.32] „Schneidekontur entfernen“ entfernt auch die Überfüllung (Frage 22.11.2026, noch nicht bauen). Stand 1.8.31: Die
    Überfüllung wird nur aus den vorhandenen Konturen berechnet (`rewrite_source` → Regionen aus `welded` ohne Abstand +
    `bleed.file_regions`) – ist keine Kontur mehr auf der Seite, wird auch keine Überfüllung gezeichnet. Übrig bleiben aber
    (a) der Wert `page_bleed` der Seite (kommt wieder, sobald dort erneut eine Kontur ohne Abstand entsteht) und (b) nach
    Zuschneiden/Zerlegen mit Überfüllung die vergrößerte Media-/BleedBox. Vorschlag: beim Entfernen der letzten Kontur einer
    Seite `page_bleed` löschen (Statuszeile „Überfüllung entfernt“); bleiben andere Konturen, bleibt deren Überfüllung.
    Zu (b) fragen: Media/BleedBox auf die TrimBox zurücksetzen?

71. [erledigt in 1.8.32] FEHLER Alt + Rahmen von außerhalb der Seite wählt nichts (22.11.2026, Hintergrundbild und -fläche). `objsel.in_rect(...,
    touch=True)` findet sie (REA A1: beide seitengroßen Flächen + Bild bei einem Rahmen über die linke Kante). Ursache in
    `canvas._osel_rect`: die Seite wird über den Startpunkt des Rahmens bestimmt, Rückfall die Rahmenmitte – liegen beide
    neben der Seite (Rahmen ragt nur ein Stück hinein), gibt es keine Seite und es passiert nichts. Fix: Seite mit der
    größten Überschneidung mit dem Rahmen nehmen (Szenenrechteck ∩ PageItem), sonst die nächstliegende.

72. [erledigt in 1.8.32] Strg+A in der Objektauswahl wählt alle Objekte (Wunsch 22.11.2026, wie CorelDRAW). Bisher markiert Strg+A die Seiten in der
    Miniaturleiste (bzw. im Textmodus den Text). Vorschlag: Werkzeug „Objekte auswählen“ aktiv und Fokus in der Seitenansicht
    → alle sichtbaren, wählbaren Objekte der aktuellen Seite (Wörter ganz, bei aufgehobener Kombination die Teile); Fokus in
    der Miniaturleiste → wie bisher Seiten. Optional Umschalt+Strg+A = alle außer Hintergrund in Seitengröße.

73. [erledigt in 1.8.32] Schneidekonturen direkt markieren und mit Überfüllung löschen (Wunsch 22.11.2026, noch nicht bauen). Gewünscht:
    Klick auf eine Schnittkontur wählt sie, mit Alt weitere hinzu, ist eine Kontur gewählt, wählt Strg+A alle
    Schnittkonturen der Seite (sonst Punkt 72: alle Objekte); Entf bzw. Rechtsklick „Schneidekontur entfernen“ löscht sie
    samt der damit erzeugten Überfüllung. Vorschlag:
    - Einheit = eine zusammenhängende Kontur (ein geschlossener Ring der verschmolzenen Kontur bzw. ein Teilpfad einer
      Konturlinie der Datei). Treffer nur auf der Linie (± 3 px), Kontur hat beim Klick Vorrang vor dem Objekt darunter.
    - Erzeugte Konturen (Objektauswahl, Farbregel) stehen nur in der Anzeigekopie → als eigene Auswahl-Elemente
      `("CUT", Herkunft, Ring)` aus den verschmolzenen Formen (`_welded_memo`/`_merge_selection`), Anzeige der Auswahl
      magenta statt blau, Statuszeile „n Schneidekontur(en)“.
    - Löschen je Herkunft: Objektauswahl → Objekte dieses Rings aus der Zuweisung nehmen (übrige Ringe bleiben);
      Farbregel → auf der Seite in Zuweisung umwandeln (wie 1.8.31) ohne diese Objekte; Linie der Datei → Teilpfad
      entfernen (`delete_from_page` mit Teilen). Überfüllung verschwindet automatisch mit, weil sie aus den verbleibenden
      Konturen berechnet wird; ist keine Kontur mehr auf der Seite, auch `page_bleed` löschen (Punkt 70). Ein Rückgängig.
    - Geklärt (Nutzer, 22.11.2026): weitere Konturen mit Umschalt hinzufügen/abwählen wie überall (nicht Alt).

74. [erledigt in 1.8.32] Ebenen „Druck“, „Schnittkontur“, „Überfüllung“ (Idee des Nutzers 22.11.2026, noch nicht bauen) – getrennt ein-/
    ausblenden und aktivieren/deaktivieren. Einschätzung:
    - In PrimeView (Anzeige und Bearbeitung) sinnvoll und risikolos: Ebenenleiste bzw. Menü mit drei Einträgen, je Auge
      (anzeigen) und Schloss (in der Objektauswahl wählbar). Schnittkontur und Überfüllung sind schon getrennt erkennbar
      (verschmolzene Konturen als eigener Inhalt obenauf, Überfüllung im Block `/PVbleed`, Konturen der Datei über die
      Schneide-Spotfarbe). MuPDF beachtet Optional Content → Ausblenden ohne eigene Renderkopie.
    - In der Datei als PDF-Ebenen (OCG) mit Vorsicht: CorelDRAW übernimmt OCGs als Ebenen (seit 1.5.3 genutzt) – für
      CorelDRAW/CoCut hilfreich. PrintFactory erkennt die Schneidekontur über den Spotfarbnamen, nicht über Ebenen; ob
      Editor/Layout OCGs beachten (ausgeblendete Ebene = nicht gedruckt/geschnitten?), ist ungeprüft – Gefahr, dass eine
      ausgeblendete Kontur oder Überfüllung unbemerkt fehlt. Vorschlag: Ebenen in die Übergabe nur mit allen Ebenen „an“
      schreiben bzw. erst nach Test mit einer Testdatei im Editor/Layout; ausgeblendete Ebenen bei Übergabe/Speichern
      entweder weglassen oder Warnung.
    - Konturen, die schon in der Datei stehen, liegen mitten im Seiteninhalt → für eine Ebene in `BDC /OC … EMC` klammern
      (Seite wird dafür aufbereitet wie bei „Element entfernen“) oder nur in PrimeView als Ebene führen.
    - Offene Fragen an den Nutzer: (a) „deaktivieren“ = nur sperren (nicht wählbar) oder nicht ausgeben (Druck/Übergabe)?
      (b) Ebenen nur in PrimeView oder auch in der Datei für CorelDRAW/PrintFactory? (c) Lack/Weiß als vierte Ebene?
    Test im PrintFactory Editor (22.11.2026, `Ebenentest_alle_an.pdf` / `Ebenentest_Lack_aus.pdf`, Ebenen Druck/Weiß/Lack,
    RDG_WHITE/RDG_GLOSS überdruckend mit Lab-Alternativfarbe): Ebenen werden erkannt, Zuordnung zu White/Varnish stimmt.
    Eine im PDF ausgeschaltete Ebene (/D /OFF) zeigt der Editor als „No Output“ – ihr Inhalt wird NICHT ausgegeben (Lack
    fehlt). Folge: ausgeblendete Ebenen nie unbemerkt übergeben (Warnung bzw. Übergabe immer mit allen Ebenen an).
    Nebenbefund: Ebenenname „Weiß“ erscheint als „Wei“ – PrintFactory liest das ß aus PDFDocEncoding nicht; Ebenennamen
    als UTF-16 mit BOM schreiben oder „Weiss“ verwenden (erneut testen).
    Entscheidungen des Nutzers: Lack und Weiß getrennte Ebenen; Schnittkontur und Überfüllung gehören zusammen (eine
    Ebene). Hinweis dazu: die Überfüllung ist Druckfarbe, die Kontur nur Schnitt – wird die gemeinsame Ebene in
    PrintFactory auf „No Output“ gesetzt, fehlt auch die Überfüllung (weiße Blitzer). Vorschlag: in PrimeView EIN Eintrag
    „Schnittkontur + Überfüllung“, in der Datei eine Ebenengruppe „Schnitt“ mit zwei Unterebenen (OCG-Order verschachtelt),
    damit sie in PrintFactory notfalls getrennt schaltbar bleiben – Rückmeldung des Nutzers offen.
    Zweiter Test (22.11.2026, `Ebenentest2_flach.pdf` / `Ebenentest2_Gruppe_Schnitt.pdf`, Ebenen Druck, Überfüllung, Weiß,
    Lack, Schnittkontur; Namen als UTF-16 mit BOM): „Weiß“ und „Überfüllung“ werden jetzt richtig angezeigt (Ebenennamen
    immer UTF-16 schreiben). Der Editor legt die CutContour-Linie selbst in seine Ebene „CutContour“ (Default) – die
    PDF-Ebene „Schnittkontur“ bleibt leer → entfällt (Nutzer). Überfüllung als eigene Print-Ebene passt.
    Festgelegt: Ebenen in der Datei = Druck, Weiß, Lack, Überfüllung (alle Print, immer eingeschaltet übergeben); die
    Schneidekontur bekommt keine Ebene, PrintFactory erkennt sie am Spotfarbnamen. In PrimeView: Druck, Weiß, Lack und
    „Schnittkontur + Überfüllung“ (ein Eintrag, Auge/Schloss).
    Wunsch: Überfüllung in der Ansicht abgesoftet bzw. leicht transparent darstellen (nur Anzeige in PrimeView, in der Datei
    volle Farbe) – z. B. mit 50 % Papierweiß aufgehellt, damit Motiv und Überfüllung zu unterscheiden sind; gilt auch für
    Miniaturen, nicht für Druck aus PrimeView (dort wie gedruckt).

## Wünsche nach PrimeView 1.8.34 (75–78 erledigt in 1.8.36, 79–81 in 1.8.37, 82–85 in 1.8.38)

75. Ebenen-Menü wirkt auch auf Seiten ohne PrimeView-Ebenen (Wunsch 23.11.2026, Screenshot Testform „Cleverprinting“;
    erledigt in 1.8.36). Befund: Auge bei „Druck“ blendet nichts aus – die Seite hat keine Ergänzung (Weiß/Lack/Kontur/
    Überfüllung), daher keine OCGs; `render.PdfOpener._oc` kehrt ohne eigene Ebenen sofort zurück (Grenze seit 1.8.32,
    nur in der LIESMICH genannt, im Programm ohne Hinweis). Gleiche Lücke: Schloss „Druck“ auf solchen Seiten, Seiten
    eines Dokuments, die PrimeView nicht ergänzt hat, sowie Schneidelinien (CutContour/CutPath) und Weiß-/Lackflächen,
    die schon in der Datei stehen – sie liegen immer in „Druck“.
    Vorschlag: In der Anzeige Seiten ohne PrimeView-Ebenen (und Datei-Objekte auf ergänzten Seiten) je Objekt zuordnen
    über `layers.classify(PageObj)` (gibt es schon fürs Sperren): normaler Inhalt = Druck, Schneide-Spotfarben =
    „Schnittkontur + Überfüllung“, Weiß-/Lack-Spotfarben = Weiß bzw. Lack. Ausblenden über eine Anzeigekopie bzw.
    Patch im Speicher (Malbefehle der ausgeblendeten Klassen → `n`, Text → `Tr 3`), Sperren wie bisher über
    `canvas._layer_filter`. Datei, Speichern, Druck und Übergaben unverändert. Zu prüfen: Geschwindigkeit bei großen
    Seiten (Patch je Seite cachen), Bilder/Verläufe gehören zu Druck.

76. Negativer Abstand schon beim Anlegen der Schneidekontur (Wunsch 23.11.2026; erledigt in 1.8.36). Stand 1.8.35:
    `app._cut_dialog` erlaubt negative Werte nur beim Bearbeiten (`sp.setRange(-20.0 if edit else 0.0, 100.0)`);
    beim ersten Zuweisen über die Objektauswahl („Schneidekontur …“, „Alle drei …“) ist 0 das Minimum.
    Vorschlag: Bereich −20 … 100 mm auch beim Anlegen; negativer Wert = Kontur nach innen versetzt (`buffer(−x)`, wie
    beim Bearbeiten). Hinweise: Überfüllung bleibt nur bei Abstand 0 (bei innen liegender Kontur steht das Objekt
    ohnehin über die Schnittlinie – Feld „Überfüllung“ dann ausgrauen); zu kleine Formen/dünne Teile verschwinden bzw.
    zerfallen beim Einschrumpfen → Statuszeile „n Teil(e) entfallen“; „Ecken abrunden“ und „Innere Konturen“ gelten
    wie bisher. Prüfen: Zuschneiden/Zerlegen messen ab der (innen liegenden) Schnittlinie.

77. Umrisse-Menü aufräumen (Wunsch 23.11.2026; erledigt in 1.8.36): Eintrag „Schnittvorschau über der Seite“
    (`outline.CUT_OVER`) entfernen; „Lack / Weiß“ umbenennen in „Lack / Weiß / Schnittkontur“ – die Ansicht zeigt die
    Schneidekontur (magenta) bereits. Umsetzung: `outline.MODES` ohne CUT_OVER (Konstante intern behalten bzw. eine
    gespeicherte/aktive Einstellung `cut_page` auf „Schnittvorschau“ zurückfallen lassen), Beschriftung in `MODES`,
    Tooltip `a_outline`, Hilfe (`dialogs.py`), Statuszeile der Ansicht, LIESMICH. Hinweis: „Lack / Weiß“ zeigt die
    Schneidekontur der Datei bzw. aus PrimeView-Zuweisungen über der aufgehellten Seite, nicht die für CoCut
    aufbereitete Fassung (verschmolzen/geglättet) – die bleibt in „Schnittvorschau (wie an CoCut)“ ohne Seitenbild.

78. „Zuschneiden und skalieren“: Schaltfläche „Zurücksetzen“ (Wunsch 23.11.2026; erledigt in 1.8.36). Der Dialog
    (`dialogs.FitDialog`) merkt sich alle Werte (`fit_crop/_bg/_mode/_value/_margins/_link/_white/_fmt_keep/_fmt_w/
    _fmt_h/_fill/_align/_bleed_on/_bleed`), ein Zurück auf die Grundeinstellung gibt es nicht. Vorschlag: „Zurücksetzen“
    links in der Schaltflächenleiste setzt alle Felder auf die Vorgaben aus `settings.py` (Auf Inhalt zuschneiden an,
    Hintergrund ignorieren an, Größe unverändert 100 %, Ränder 0 mit „alle gleich“, weißer Rand aus, Endformat
    „Ausgangsformat beibehalten“ / Einpassen / Mitte, Überfüllung aus 2 mm); Vorschau aktualisiert sofort, gespeichert
    wird erst mit OK (Abbrechen behält die alten Werte). Zu klären: Grundeinstellung wie oben oder „Seite unverändert“
    (Zuschneiden aus)?

79. [erledigt in 1.8.37] Rote Markierung der doppelten Schnittkontur auch in der Ansicht „Lack / Weiß / Schnittkontur“ (Wunsch 23.11.2026,
    noch nicht bauen). Seit 1.8.35 rechnet `outline._collect` die Doppelkonturen (`spot_doubles`) für alle Modi, aber
    `canvas.PageItem.set_outline(..., only="finish")` zeichnet in dieser Ansicht nur die Ebene „cut“ als Linie. Vorschlag:
    dort zusätzlich die Ebene „double“ (rot, wie in den Umrissen) über der Schneidekontur zeichnen und in der
    Statuszeile der Ansicht die Meldung „Doppelte Schnittkontur … (x mm) – rot markiert“ anhängen (`app._on_outline_shown`
    kehrt bei FINISH bisher vorher zurück). Doppelte Konturen in anderen Spotfarben ebenfalls zeigen oder nur
    Schnittkonturen? – Vorschlag: gleiche Regel wie in den Umrissen (beides).

80. [erledigt in 1.8.37] Überfüllung auch für Bilder (Wunsch 24.11.2026, Empfehlung „in PrimeView integrieren“ vom Nutzer angenommen; noch
    nicht bauen). Bisher überspringt `bleed.page_ops` Bilder und Verläufe. Vorschlag: Bild-Objekte an einer
    Schneidekontur ohne Abstand (gleiche Erkennung wie Vektorobjekte: Kante ≥ `MIN_EDGE` auf der Schnittlinie, Objekt
    überwiegend innen) bekommen eine Überfüllung im selben Ablauf, in der Ebene „Überfüllung“, gleiche Dialoge/Felder.
    - Verfahren: Vorgabe „Kantenpixel verlängern“ (jeder neue Pixel = nächster Bildpixel an der Kante, wie RIPs);
      Option „Spiegeln“ (Bild an der Kante gespiegelt – natürlicher bei Struktur, sichtbar bei Personen/Schrift am Rand).
      Auswahl neben dem Feld „Überfüllung“, Einstellung merken. Inhaltsbasiertes Auffüllen (KI) zurückgestellt, nicht
      ausgeschlossen (Nutzer 24.11.2026: bei 2–3 mm meist ohne Vorteil – später prüfen, falls Fälle auftauchen).
    - Umsetzung: Bild in voller Auflösung aus der Datei (pikepdf/PIL, Farbraum und ICC-Profil bleiben, CMYK bleibt CMYK),
      um die Überfüllung in Pixeln (aus der effektiven Auflösung) erweitern, nur den Randstreifen bearbeiten; als neues
      Bild-XObject geschrieben, per Clip auf den Ring außerhalb der Schnittlinie (+ 0,3 pt innen wie bei Vektoren)
      begrenzt, Bildmatrix aus der CTM des Originals erweitert (gedrehte/gescherte Bilder in Bildkoordinaten rechnen).
      Darüberliegende Objekte werden wie bisher ausgespart.
    - Freigestellte Bilder (SMask/Alpha): Kante aus der Transparenz statt aus dem Bildrechteck; Pixel nur dort
      verlängern, wo das Motiv an die Schnittlinie stößt.
    - Grenzen/Hinweise: Bilder mit Maske/Beschneidungspfad, Inline-Bilder, sehr große Bilder (nur Randstreifen laden);
      Statuszeile „n Bild(er) überfüllt“. Ohne scipy beginnen (numpy + Pillow; nächster Kantenpixel über schrittweise
      Ausdehnung bzw. Kantenzeilen/-spalten bei achsparallelen Bildern).
    - Später denkbar: dieselbe Kantenlogik für Seiten ohne Schneidekontur (Foto ohne Beschnitt → Beschnitt rund um die
      TrimBox erzeugen) bzw. als Funktion für reine Bilddateien.

81. [erledigt in 1.8.37] JPG/TIFF (und PNG) direkt in PrimeView öffnen (Wunsch 24.11.2026, noch nicht bauen). Wie SVG (1.8.1) und AI (1.8.3):
    beim Öffnen in eine temporäre PDF verpacken (`%TEMP%\PrimeView\Bilder\<hash>\<Name>.pdf`, Cache je Pfad/mtime/
    Größe, `cleanup()` > 3 Tage), danach alles wie bei PDFs (Umrisse, Objektauswahl, Schneidekontur/Lack/Weiß,
    Überfüllung, Zuschneiden, Übergaben, Drucken); `Document.origin` = Bilddatei, gespeichert wird als PDF.
    Grundlage: ProofView `imagedoc.py` (2.0.23) – JPEG unverändert als DCTDecode (Adobe-APP14-CMYK mit `/Decode
    [1 0 …]`), sonst Flate; eingebettetes ICC-Profil (nur wenn passend zum Farbraum), Alpha als SMask, 16-Bit-Grau,
    Lab mit Decode, TIFF-Ebenen (Tag 37724: Composite zeigen), mehrseitige TIFFs, EXIF-Drehung. Als eigenes Modul
    übernehmen (gemeinsames Modul mit ProofView wäre möglich, aber ProofView hat Bildgröße/ppi-Dialog und Preflight
    daran – vorerst Kopie, Abweichungen in VERSIONS.md vermerken).
    Einbindung: `svgdoc.OPEN_EXT`/`FILE_FILTER` um .jpg/.jpeg/.jpe/.png/.tif/.tiff, Öffnen, Einfügen (auch zwischen
    PDF-Seiten), Ziehen & Ablegen, Befehlszeile, Zuletzt geöffnet; mehrere Bilder = mehrere Seiten; installer.iss
    Aufgabe „Öffnen mit für Bilder“ (ProgId `PrimeView.Image`); Statuszeile „Bild: B × H px, Farbraum, Profil, x ppi →
    B × H mm“. build.bat hidden-import für das neue Modul.
    Geklärt (Nutzer, 24.11.2026): Seitengröße wie in ProofView aus einem einstellbaren Wert – Einstellung
    `image_ppi`, Standard 120 ppi (Einstellungen, z. B. Bereich Dateien/Öffnen); die Auflösungsangabe der Datei nur
    als Info in der Statuszeile. Größe nachträglich über „Zuschneiden und skalieren“ (Breite/Höhe in mm). Passt zu Punkt 80 (Bildüberfüllung; Foto ohne Beschnitt → Beschnitt
    rund um die TrimBox).

82. [Erledigt in 1.8.38] Schneidekontur als Rechteck/Vieleck mit verschiebbaren Punkten (Wunsch 24.11.2026, Screenshot Colandis-Pfeil-Logo:
    links Auswahl (zwei Quadrate + Doppelwinkel), rechts gewünschte Kontur – links Rechteckkante, rechts entlang der
    Winkelspitze; noch nicht bauen). Vorschlag:
    - Schneidekontur-Dialog der Objektauswahl: neue Auswahl „Form: Objektkontur (wie bisher) / Rechteck um die
      Auswahl“ (Einstellung merken; optional dritte Art „konvexe Hülle“ – automatisch, ohne Punkte setzen).
    - „Rechteck“: kleinstes achsparalleles Rechteck (wie angezeigt, mit Drehung) um alle markierten Objekte, gezeigt als
      magenta Vieleck mit Griffen an den Ecken. Bearbeiten direkt auf der Seite: Doppelklick auf eine Kante = Punkt
      einfügen, Punkte ziehen, Entf/Rechtsklick = Punkt entfernen; Einrasten an den Eckpunkten der Objekte (Knoten der
      Pfade aus `objsel`, Fangabstand ca. 8 px, Alt = frei), zusätzlich an den Ecken des Hüllrechtecks; Enter = übernehmen,
      Esc = abbrechen. Später erneut über Rechtsklick „Schneidekontur bearbeiten …“ (Punkte und Abstand).
    - Abstand wie bisher (auch negativ) als `buffer` des Vielecks; „Ecken abrunden“ wirkt (rund) bzw. spitz mit Gehrung.
      „Innere Konturen“ entfällt bei dieser Form.
    - Speicherung: Vieleck-Punkte in PDF-Koordinaten der Seite je Zuweisung (z. B. `Document.sel_poly` {sel_rules-
      Schlüssel: Punkte}, mit Rückgängig, `_carry_extra`/Duplizieren, Umrechnung bei Zuschneiden/Zerlegen wie die Boxen);
      `recolor.sel_cut_shape` nimmt bei vorhandenem Vieleck dieses statt der Objektform.
    - Überfüllung: nur wo eine Vieleck-Kante auf einer Objektkante liegt (Abstand 0, normale Erkennung), z. B. die linken
      Quadrate an der Rechteckkante.
    - Offene Fragen: Hinweis in der Statuszeile, wenn das Vieleck Objekte anschneidet? Nur gerade Kanten oder auch Bögen?
      Einrasten auch auf Objektkanten (nicht nur Eckpunkte)?

83. [Erledigt in 1.8.38] Schneidekonturen der Datei in PrimeView-Schneidekonturen umwandeln (Wunsch 24.11.2026, noch nicht bauen). Stand 1.8.37:
    Konturlinien der Datei (CutContour, CutPath …) lassen sich markieren, entfernen und über „Schneidekontur bearbeiten“
    einmalig versetzen – das schreibt die Linie in der Datei neu (destruktiv, jedes weitere Versetzen geht vom Ergebnis
    aus), „Ecken abrunden“/Überfüllung/Punkte wie bei Zuweisungen gibt es dafür nicht. Vorschlag:
    - Rechtsklick auf markierte Konturlinien (bzw. alle der Seite) „In PrimeView-Schneidekontur umwandeln“: die Linie wird
      aus der Seite entfernt (wie „Schneidekontur entfernen“) und ihre Fläche (geschlossener Pfad → Polygon, Löcher bleiben
      als innere Konturen) als eigene Zuweisung gespeichert – neue Art „Form“ neben den objektbasierten Zuweisungen
      (gemeinsam mit Punkt 82: `Document.sel_shape` {Schlüssel: Geometrie in PDF-Koordinaten}, Rückgängig, Duplizieren,
      Umrechnung bei Zuschneiden/Zerlegen). Danach wie jede PrimeView-Kontur: Abstand jederzeit neu vom Original (auch
      negativ), Ecken abrunden, innere Konturen an/aus, Überfüllung (Kontur liegt ja auf der Objektkante), Ebene
      „Schnittkontur + Überfüllung“, rot bei Doppelkonturen, ein Objekt bei der Übergabe.
    - Spotfarbe: Name der Datei behalten (z. B. „CutPath“) oder auf CutContour der Bibliothek umstellen – Auswahl im
      Dialog, Vorgabe: Name behalten.
    - Kurven: bleiben exakt (Abstand 0 = Originalpfad, kein Glätten); mit Abstand wie bisher geglättet. Punkte bearbeiten
      (Punkt 82) nur bei geraden Kanten – bei Kurven würden sie zu Linienzügen; Vorschlag: Punkte-Bearbeitung für
      umgewandelte Kurvenkonturen erst einmal nicht.
    - Grenzen: offene Pfade (keine Fläche) werden nicht umgewandelt (Hinweis); Linienbreite der Datei entfällt (PrimeView
      schreibt die Kontur als Haarlinie wie seine eigenen); wie bei „Element entfernen“ ist Text der Seite danach in Kurven.
    - „Zurück in Datei-Kontur“ nicht nötig – Strg+Z bzw. Entfernen der Zuweisung.

84. [Erledigt in 1.8.38] „Schneidekontur bearbeiten …“ auch im Menü der direkt markierten Schneidekontur (Wunsch 24.11.2026, Screenshot: Menü
    „1 Schneidekontur(en) markiert“ bietet nur Entfernen / Alle der Seite / Auswahl aufheben; noch nicht bauen). Bisher gibt
    es Bearbeiten nur im Menü der Objektauswahl (Objekte mit Kontur markieren, `app._cut_targets`/`_edit_cut`).
    Vorschlag: Eintrag „Schneidekontur bearbeiten (versetzen, Überfüllung) …“ in `app._cut_menu` (auch Doppelklick auf die
    Linie): aus den markierten Einheiten (`Document.cut_units`: kind sel → Zuweisungsschlüssel, color → Farbregel-Kontur,
    file → Objektnummer der Linie) dieselben Ziele bilden wie `_cut_targets` und `_edit_cut` damit aufrufen (ohne Umweg
    über die Objektauswahl). Bei einer Zuweisung mit mehreren Konturen (Polygonen) gilt Bearbeiten für die ganze Zuweisung
    – Hinweis im Dialog („gilt für n Konturen dieser Zuweisung“). Mit Punkt 83 zusätzlich „In PrimeView-Schneidekontur
    umwandeln“ für Konturlinien der Datei in diesem Menü.

85. [Erledigt in 1.8.38] Linien, die über „Farben ersetzen“ eine Schneide-Spotfarbe bekommen, als PrimeView-Schneidekonturen führen (Wunsch
    24.11.2026, z. B. Konturfarbe der Datei → „CutPath“ magenta; noch nicht bauen). Stand 1.8.37: Eine solche Farbregel
    färbt die Linien nur um – danach sind es Konturlinien der Datei (markieren, entfernen, destruktiv versetzen).
    Vorschlag (baut auf Punkt 83 auf, gleiche Art „Form“):
    - Farbregel mit Ziel in einer Schneide-Spotfarbe (`outline.is_cut_name`, ohne Weiß/Lack) auf Konturen (Verwendung „s“
      bzw. „a“ bei Konturen) = Umwandlung: beim Anwenden (`rewrite_source`) werden die Linien dieser Farbe nicht
      umgefärbt, sondern aus dem Inhalt genommen (wie „nicht drucken“) und ihre Flächen (geschlossene Pfade) als
      PrimeView-Schneidekontur in der Zielfarbe geschrieben – je Seite verschmolzen, als Haarlinie obenauf, in der Ebene
      „Schnittkontur + Überfüllung“, mit Überfüllung, rot bei Doppelkonturen, wie die Konturen aus „✂ Kontur“.
    - Die Regel gilt weiter im ganzen Dokument und in `.pvcolors`. Bearbeiten (Abstand, Ecken abrunden, innere Konturen,
      Überfüllung, Punkte) wandelt sie auf den markierten Seiten in eine eigene Zuweisung um und nimmt die Farbregel dort
      aus – wie bei den Konturen aus Farbregeln seit 1.8.31 (`rule_skip`).
    - Offene Pfade (keine Fläche) bleiben umgefärbte Linien (Hinweis in der Statuszeile „n offene Linie(n) nur umgefärbt“).
    - Kennzeichnung im Dialog „Farben ersetzen“: Zielspalte z. B. „CutPath · Bibliothek ✂“ mit Tooltip „wird als
      PrimeView-Schneidekontur geführt“; Abschaltbar? (Vorschlag: nein, immer).

## Wünsche nach PrimeView 1.8.37/1.8.38 (86 und 88 erledigt in 1.8.38; 87, 89, 90 erledigt in 1.8.39)

86. [Erledigt in 1.8.38] „In Einzelobjekte zerlegen“: Schneidekonturen berücksichtigen (Wunsch 24.11.2026, Screenshot: Colandis-Pfeil-Logo mit
    Doppelwinkel und zwei Quadraten, PrimeView-Kontur als Vieleck mit Abstand und runden Ecken, die rechts und oben/unten
    über die Seite hinausragt; noch nicht bauen). Stand 1.8.38: `fitpage.find_objects` liest nur die Originalseite
    (`src.path`) – Konturen aus PrimeView (Objektauswahl mit Abstand, Form-Konturen Rechteck/Vieleck/umgewandelt,
    Konturen aus Farbregeln) kennt es nicht; gemessen werden die Hüllrechtecke der Objekte (Schneide-Spotfarben der Datei
    mit der Linienmitte, Punkt 52), jedes Rechteck auf die Seite begrenzt (`max(0, …)`/`min(W, …)`). Folge: Die neue Seite
    endet an den Objekten bzw. am alten Seitenrand, eine Kontur mit Abstand wird abgeschnitten.
    Vorschlag:
    - Je Seite die Schneidekonturen wie in `Document.cut_units` holen (Fläche je Kontur: `area`) und beim Suchen der
      Objekte mitzählen: eine Kontur samt allen Objekten darin (bzw. ihren zugewiesenen Objekten) ist EIN Einzelobjekt –
      unabhängig vom Abstand zum Zusammenfassen; das Rechteck = Hüllrechteck der Kontur (Linienmitte), Objekte innerhalb
      zählen nicht zusätzlich (ragt ein Objekt über die Kontur, wird es wie beim Beschneiden abgeschnitten).
    - Objekte ohne Kontur wie bisher (Hüllrechteck, Abstand zum Zusammenfassen).
    - Kontur über die Seite hinaus: die neue Seite wird so groß wie die Kontur (Bereich außerhalb der alten Seite leer,
      papierweiß), die Begrenzung auf die Seite entfällt dafür.
    - Überfüllung liegt wie bisher außerhalb der Schnittlinie (Beschnitt, zählt nicht zur Seitengröße).
    - Vorschau im Dialog zeigt die Rechtecke ab Kontur; Form-Konturen werden mit `cutshape.move` auf die neue Seite
      umgerechnet (gibt es schon in `split_objects`/`_adopt`).
    - Offene Fragen: (a) Seite genau auf die Kontur oder mit dem bisherigen Feld „Rand“ (entfallen in 1.8.23) bzw. der
      Überfüllung als Beschnitt? (b) Kontur über die Seite hinaus wirklich auf ganze Konturgröße erweitern (Vorschlag ja)?
      (c) Gilt dasselbe für „Zuschneiden und skalieren“ (Auf Inhalt zuschneiden misst seit 1.8.10 ab der Schneidekontur,
      prüfen, ob Form-Konturen und Konturen über die Seite hinaus dabei sind)?
    Geklärt (Nutzer, 24.11.2026):
    (a) Zerlegen: Seite = Hüllrechteck der Schneidekontur PLUS Überfüllung als Beschnitt (TrimBox = Kontur, Media-/
        BleedBox um die Überfüllung größer, wie „Zuschneiden und skalieren“ mit Häkchen „Überfüllung“).
    (b) Ja – ragt die Kontur über die alte Seite, wird die neue Seite auf die volle Konturgröße erweitert (außerhalb
        der alten Seite papierweiß).
    (c) „Zuschneiden und skalieren“: „Auf Inhalt zuschneiden“ bezieht sich auf die Schnittkontur (alle Arten:
        Objektauswahl mit Abstand, Form-Konturen, Farbregeln, Datei-Linien; auch über den Seitenrand hinaus). Die
        Überfüllung fällt dann in den „Weißen Rand“: Sie liegt innerhalb des hinzugefügten Rands und wird nicht
        zusätzlich angehängt (Rand kleiner als die Überfüllung → Überfüllung auf den Rand begrenzt, Hinweis wie seit
        1.8.31).

87. [Erledigt in 1.8.39] Schneidekonturen in der Normalansicht deutlicher darstellen (Wunsch 24.11.2026, Screenshot: Vieleck-Kontur mit Abstand
    um das Colandis-Pfeil-Logo nur als sehr blasse rosa Linie zu erkennen; noch nicht bauen). Ersetzt Punkt 19 (damals
    „so ok“). Ursache: PrimeView schreibt seine Konturen als Haarlinie (`0 w`, `recolor._cut_setup`) in der Spotfarbe
    mit Lab-Alternativfarbe (CutContour 52/81/−7) – MuPDF malt sie 1 Gerätepixel breit und kantengeglättet, beim
    Herunterrechnen bzw. auf hellem Grund wirkt sie fast weiß-rosa; Konturen der Datei (0,25–0,5 pt) je nach Zoom ähnlich.
    Vorschlag (nur Anzeige, Datei unverändert):
    - In der Seitenansicht eine Überlagerung über dem Seitenbild zeichnen: alle Schneidekonturen der Seite aus
      `Document.cut_units` (Linien liegen schon vor, wie für das Markieren) als kosmetische Linie (feste Bildschirmbreite
      ca. 1,5 px, unabhängig vom Zoom) in kräftigem Magenta (230/0/126, wie Markierung/Umrisse), optional mit dünnem
      weißem Saum für dunkle Motive. Markierte Konturen weiter wie bisher hervorgehoben.
    - Folgt der Ebene „Schnittkontur + Überfüllung“ (Auge aus → Überlagerung aus), nicht in Miniaturen und nicht beim
      Drucken aus PrimeView; Umrisse-Ansichten unverändert.
    - Optional Schalter in den Einstellungen bzw. im Menü „Ebenen ▾“ („Schnittkontur hervorheben“, Vorgabe an).
    - Alternative (einfacher, aber weniger gleichmäßig): beim Rendern für die Anzeige Haarlinien in Schneide-Spotfarben
      auf eine Mindestbreite setzen (Patch wie `_layer_patch`), Farbe bleibt die Alternativfarbe.
    Entschieden (Nutzer, 25.11.2026): Weg B – Überlagerung über dem Seitenbild (kosmetische Linie, feste Bildschirmbreite
    ca. 1,5 px, Magenta 230/0/126, optional weißer Saum; liegt immer obenauf, auch über verdeckten Datei-Konturen;
    Schalten ohne Neurendern, folgt dem Auge „Schnittkontur + Überfüllung“; Miniaturen/Druck/Umrisse unberührt). Linien
    aus `cut_units`, bei großen Seiten im Hintergrund berechnen (Linie erscheint kurz nach dem Seitenbild). Weg A
    (Mindestbreite beim Rendern) verworfen: Breite wächst mit dem Zoom, verdeckt bei starkem Zoom die Kante, liegt in der
    Stapelreihenfolge, braucht Neurendern.

88. [Fix in 1.8.38, 25.11.2026] FEHLER Überfüllung „Kanten verlängern“ an der Ecke (Screenshot Colandis-Pfeil, obere
    rechte Ecke): Keil zwischen waagerechter und schräger Verlängerung fehlte, dazu feiner weißer Spalt entlang der Schräge.
    Ursache: CutPath der Datei liegt an der Ecke 0,9 pt neben der Objektecke (7478,7 statt 7477,8 pt) – die Objektkante
    liegt bis 0,7 pt innerhalb der Schnittlinie. `bleed._edge_ext` drehte die Normale mit einem 0,3-pt-Test nach innen
    (Gehrungskeil leer), reichte mit b + TOL nicht bis an den Außenrand, und der Spalt innen wurde nur 0,3 pt gedeckt.
    Fix: `_outward` (Test beidseitig in TOL + 0,3 pt), Reichweite b + 3·TOL, Gehrungskeil auch an der Konturecke daneben
    (≤ 2 pt), Spalt zwischen Objektkante und Kontur aus den Verlängerungsflächen gefüllt (Zone TOL + 0,3 pt innen).
    Colandis sonst pixelgleich (72 dpi, nur am zweiten Pfeil-Logo besser).

89. [Erledigt in 1.8.39] Schneidekontur standardmäßig in „CutPath“ statt „CutContour“ (Wunsch 25.11.2026, für die nächste Version, noch nicht
    bauen). Anlass: PrintFactory Layout (Lizenz ohne Workflow-Editor, Cutcontour-Zuordnung nicht änderbar) erkennt die
    Schneidekontur von Colandis (CutPath), die von PrimeView (CutContour) nicht. Testdateien 25.11.2026
    (`Schnitttest_Konturen.zip`: CutContour/CutPath × Haarlinie mit Lab-Ersatzfarbe / 0,5 pt mit 100 % K): erkannt werden
    nur 3 und 4 (CutPath) → es liegt allein am Namen; Haarlinie und Lab-Ersatzfarbe sind in Ordnung.
    Vorschlag:
    - Vorgabename der Schneidekontur „CutPath“ statt „CutContour“ überall, wo PrimeView ohne gewählte Spotfarbe einen Namen
      setzt: Objektauswahl (✂ Schneidekontur, „Alle drei …“, Rechteck/Vieleck), „Farben ersetzen“ (✂ Kontur · Lack ·
      Weiß), umgewandelte Datei-Konturen ohne erkennbaren Namen, `recolor.SHAPE_DEFAULT`, `cutshape`/`convert_file_cuts`
      (Rückfall „CutContour“). Lab-Ersatzfarbe bleibt (Bibliothekswert, sonst 52/81/−7).
    - Einstellung „Spotfarbe der Schneidekontur“ (Vorgabe CutPath, Eingabe oder Auswahl aus der Bibliothek), damit es
      später ohne neue Version umstellbar ist.
    - Hinweis bzw. Angebot: Datei enthält Schneidekonturen in einem Namen, den Layout nicht erkennt (z. B. CutContour,
      Thru-cut) → über „Farben ersetzen“ / Umbenennen auf CutPath bringen (geht schon heute per Spotfarbe umbenennen);
      optional beim „In PrintFactory Layout öffnen“ automatisch umbenennen (Einstellung, Vorgabe aus).
    - Bestehende Zuweisungen/`.pvcolors` mit CutContour bleiben unverändert (Name gehört zur Zuweisung).
    - Offene Fragen: (a) Auch für den Editor/CoCut/CorelDRAW CutPath (Editor erkannte CutContour im Test 22.11. – CutPath
      vermutlich ebenso, kurz prüfen)? (b) Automatisches Umbenennen bei der Übergabe an Layout gewünscht?
    Geklärt (Nutzer, 25.11.2026) zu (a): Der PrintFactory Editor fragt beim Öffnen, welche Spotfarben er in
    Schnittkonturen wandeln soll, und merkt sich das in einer Liste („Spot to Cut Tool mappings“; beim Nutzer:
    CutContour → Summa S Class 2 S140 – Kiss-cut, CutPath → dasselbe) – dort ist der Name egal. CutPath als Vorgabe passt
    damit für Editor und Layout; das Problem besteht nur in Layout (feste Zuordnung ohne Workflow-Editor).
    Geklärt (Nutzer, 25.11.2026) zu (b): KEIN automatisches Umbenennen bei der Übergabe an Layout. Stattdessen eine
    Abfrage beim Öffnen in PrimeView wie im Editor: Enthält die Datei Schneidekonturen in fremden Spotfarben (Erkennung
    `outline.is_cut_name`, z. B. CutContour, Thru-cut, Kiss-cut – alles außer CutPath), fragt PrimeView, ob sie in
    PrimeView-Schneidekonturen (CutPath) umgewandelt werden sollen. Gespeichert (nach „Speichern unter“) erkennt Layout
    sie dann auch, wenn die Datei das nächste Mal direkt in Layout geöffnet wird.
    Vorschlag zur Umsetzung (noch nicht bauen):
    - Dialog nach dem Öffnen: Liste der gefundenen Schneide-Spotfarben mit Anzahl Konturen/Seiten, je Zeile umwandeln
      ja/nein; Merkliste wie die „Spot to Cut Tool mappings“ des Editors (Einstellung je Spotfarbname: immer umwandeln /
      nie / fragen), „Nicht mehr fragen“ übernimmt die Wahl in die Liste; Liste in den Einstellungen bearbeitbar.
    - Umwandeln = Punkt 83 (`Document.convert_file_cuts`) für alle Seiten, Spotfarbe CutPath (Lab aus der Bibliothek bzw.
      52/81/−7), ein Rückgängig-Schritt. Offene Linien (keine Fläche) lassen sich nicht als Form führen → nur auf CutPath
      umbenennen (Farbregel/Umbenennen), Hinweis in der Statuszeile.
    - Datei gilt danach als geändert (Titel mit *), damit beim Schließen ans Speichern erinnert wird.

90. [Erledigt in 1.8.39] Aufbereitung (CoCut/CorelDRAW/Editor/Schnittvorschau): Verläufe unverändert durchreichen statt die Seite zu
    übergehen (Wunsch 25.11.2026, Screenshot Schnittvorschau `Colandis_S1.pdf` – weiße Icon-Teile Zahnrad/Rahmen/Balken/
    Kreise nicht verschmolzen; noch nicht bauen). Ursache: Die Seite enthält 6 Verläufe (sh, je einer unter den Icon-
    Kacheln, z. B. 4206–4714 / 857–1365 pt, darüber die Kachelfläche 0,2/0,75/0/0 und die weißen Elemente) →
    `corel._weld_collect` wirft `WeldSkip` „Verlauf“, `cutprep.prepare` übergeht die ganze Seite („S. 1 nicht aufbereitet
    (Verlauf)“): Text in Kurven, Formen auflösen und Linien in Objekte laufen, Verschmelzen, verdeckte entfernen, Weiß
    aussparen/weglassen und Glätten nicht – die weißen Teile bleiben einzelne, überlappende Bänder.
    Vorschlag wie bei Bildern (Punkt 9, 1.7.1): Verlauf (`sh` mit gültigem Clip/CTM, auch Shading-Muster als Füllung)
    unverändert als eigenes Objekt durchreichen, an derselben Stelle in der Stapelreihenfolge; deckt beim Verschmelzen
    und bei „verdeckte entfernen“ nichts ab, wird von Weiß nicht beschnitten, schließt andersfarbige Gruppen wie ein Bild
    (`_weld_groups`: Gruppe nicht über den Verlauf hinweg fortsetzen, wenn er sie überdeckt). Alles andere normal
    aufbereitet. Gilt für CoCut, CorelDRAW (Schneide-Optionen), PrintFactory Editor (Aufbereitung) und die
    Schnittvorschau. Prüfen mit Colandis_S1 (Pixelvergleich, Icons verschmolzen) und den bisherigen Testdateien.

## Wünsche nach PrimeView 1.8.39 (91, 92 erledigt in 1.8.40; 93–95 in 1.8.41; 96, 97 in 1.8.42; 98–101 in 1.9.0)

91. [Erledigt in 1.8.40] Objektauswahl: ausgeblendete bzw. umgewandelte Konturen nicht mehr mitzählen (Rückmeldung 26.11.2026, Screenshot
    `STD_1_cocut_test_spot.pdf`, Buchstabe „S“ markiert; für die nächste Version). Befund: Nach dem Umwandeln beim Öffnen
    (Punkt 89) zeigt der Auswahlrahmen einen Streifen von ca. 0,28 pt außen um die Buchstaben – der Nutzer hielt ihn für eine
    Überfüllung (nicht abgesoftet, nicht veränderbar). Ursache: Die Objektauswahl liest immer die Originaldatei; dort ist
    jeder Buchstabe „Fläche+Kontur“ (B*, Kontur CutContour 0,57 pt), Geometrie = Fläche ∪ halbe Linienbreite. In der Anzeige
    und der gespeicherten Datei ist die Kontur weg (keine Überfüllung, keine Ebene „Überfüllung“). Betrifft seit jeher
    auch Konturen, die über „Farben ersetzen“ auf „Nicht drucken“ stehen.
    Vorschlag: `objsel.PageObj` merkt die Flächengeometrie getrennt (z. B. `fgeom`); ist die Konturfarbe eines Objekts
    per Farbregel ausgeblendet (HIDE für „s“/„a“) oder in eine Schneidekontur umgewandelt (`recolor.conv_rules`), gilt für
    Auswahlrahmen, Klicktreffer, Rahmenauswahl, Statuszeile („1 Fläche“ statt „Fläche+Kontur“), Einrasten beim Punkte-
    Bearbeiten und „Auf Inhalt zuschneiden“ nur die Fläche.
    Nebenbefund (Nutzer: ok so): der weiße Saum der magenta Hervorhebung (Punkt 87) ist zum Inhalt hin als heller Rand
    sichtbar.

92. [Erledigt in 1.8.40] Einstellungen der Schneidekontur je Kontur getrennt (Wunsch 26.11.2026). Stand 1.8.39:
    - Abstand, innere Konturen, Ecken abrunden: je Zuweisung (`sel_rules`-Schlüssel). Mehrere Objekte, die in EINER
      Zuweisung angelegt wurden, teilen sich die Werte; „Schneidekontur bearbeiten“ auf einer direkt markierten Kontur
      ändert die ganze Zuweisung (Hinweis „gilt für n Konturen dieser Zuweisung“).
    - Konturen aus Farbregeln (auch umgewandelte Datei-Konturen, Punkt 85/89): Bearbeiten macht aus ALLEN Konturen dieser
      Farbe auf den markierten Seiten eine gemeinsame Zuweisung.
    - Überfüllung (mm) und Bildverfahren (Kantenpixel/spiegeln): je Seite (`page_bleed`, `page_bleed_mode`) – gilt für
      alle Konturen der Seite.
    - Konturlinien der Datei: Versetzen schreibt die Linie neu, Überfüllung je Seite.
    Vorschlag:
    - Einheit = eine zusammenhängende Kontur, wie beim direkten Markieren (`Document.cut_units`).
    - Bearbeiten auf markierten Konturen gilt nur für diese: sie werden aus ihrer Zuweisung bzw. Farbregel herausgelöst
      und bekommen eine eigene Zuweisung (Objekte innerhalb der Kontur bzw. Form-Kontur); die übrigen behalten ihre Werte.
      Sind mehrere markiert, gelten die neuen Werte für alle markierten; abweichende Ausgangswerte zeigt der Dialog als
      „verschieden“ (Feld bleibt dann unverändert, wenn nicht angefasst).
    - Überfüllung je Kontur statt je Seite: neues `Document.cut_bleed` {Zuweisungsschlüssel: (mm, Bildverfahren)};
      `bleed.page_ops` bekommt die Regionen mit eigenem Wert ([(Region, mm, Verfahren)]) statt eines Seitenwerts.
      `page_bleed` bleibt als Vorgabe für Konturen ohne eigenen Wert (Farbregeln, Datei-Linien) und für ältere Dateien.
      Zuschneiden/Zerlegen erweitern die Seite um die größte Überfüllung der betroffenen Konturen.
    - Statuszeile/Kopfzeile des Menüs nennt die Werte der markierten Kontur(en) („2 mm, rund, Überfüllung 3 mm“).
    - Offene Fragen: (a) Konturlinien der Datei beim Bearbeiten automatisch in PrimeView-Konturen umwandeln (dann alles
      je Kontur einstellbar) oder dort bei „Überfüllung je Seite“ bleiben? (b) Stoßen zwei Konturen mit verschiedener
      Überfüllung aneinander (z. B. Farbtafeln nebeneinander), gilt im Zwischenraum die kleinere? (c) Auch „Form“
      (Objektkontur/Rechteck) nachträglich je Kontur umschaltbar?
    Geklärt (Nutzer, 26.11.2026): (a) ja, beim Bearbeiten umwandeln; (b) ja, die kleinere; (c) nein – entfernen und neu
    anlegen. Umgesetzt in 1.8.40: Überfüllung als 10. Element des `sel_rules`-Schlüssels ((mm, Bildverfahren) bzw. None =
    Seitenwert), `recolor.cut_bleed_of`/`with_cut_bleed`, SEL-Ziel mit eigener Überfüllung wird nicht mit Farbregel-
    Konturen vereinigt, `bleed.page_ops(..., forbid=)` je Gruppe gleicher Überfüllung, `app._edit_cut_units`.

93. [Erledigt in 1.8.41] Hervorhebung der Schneidekontur (Punkt 87) in ganzen Gerätepixeln zeichnen (Rückmeldung 26.11.2026, Screenshot
    Colandis-Pfeil-Logo bei 254 %: obere Kante der Kontur stückweise dicker, die dicken Stücke springen beim Zoomen;
    noch nicht bauen). Ursache: kosmetische Linie 1,5 px (Saum 3,5 px) mit Kantenglättung – je nach Lage zum Pixelraster
    ein kräftiger Pixel oder zwei halb deckende Reihen; die Teilstücke einer Kante weichen um Bruchteile eines Punkts
    voneinander ab, daher wechselt es mitten in der Kante. Mit Windows-Skalierung (125/150 %) verstärkt.
    Vorschlag: `canvas.PageItem.set_cutlines` mit eigener Klasse (QGraphicsPathItem, `paint` ohne Antialiasing), Breite
    in ganzen Gerätepixeln: Linie 2, Saum 4 (logische Breite = Gerätepixel / devicePixelRatio). Waagerechte und
    senkrechte Kanten dann bei jedem Zoom gleich scharf und dick; schräge Kanten/Rundungen mit leichter Treppe (bei 2 px
    Magenta kaum sichtbar). Markierte Konturen (`_draw_csel`) ggf. gleich behandeln.

94. [Erledigt in 1.8.41] Schneidekonturen mit dem Auswahlrechteck markieren (Wunsch 26.11.2026, noch nicht bauen). Stand 1.8.40: Konturen
    lassen sich nur per Klick auf die Linie (Umschalt = hinzufügen/abwählen) und mit Strg+A (alle der Seite, wenn schon
    eine markiert ist) markieren; ein aufgezogener Rahmen im Werkzeug „Objekte auswählen“ wählt immer Objekte
    (`canvas._osel_rect`), Objekt- und Konturauswahl schließen sich aus.
    Vorschlag:
    - Rahmen wählt Schneidekonturen statt Objekte, wenn beim Aufziehen schon eine Schneidekontur markiert ist
      (Konturauswahl aktiv) – sonst wie bisher Objekte. Tasten wie bei Objekten (wie CorelDRAW): ohne Taste = Konturen,
      die der Rahmen vollständig umschließt; Alt = alle berührten; Umschalt = umschalten (hinzufügen/abwählen);
      Alt+Umschalt = berührte umschalten. Strg + Rahmen bleibt Lupe; von außerhalb der Seite aufgezogen wie bisher
      (Seite mit der größten Überdeckung).
    - Einheit = eine zusammenhängende Kontur (`Document.cut_units`, Linie in Seitenkoordinaten); Test „umschlossen“ über
      die Linie (`line.within(Rahmen)`), „berührt“ über `intersects`; gesperrte/ausgeblendete Ebene „Schnittkontur +
      Überfüllung“ wird übersprungen (`_layer_filter`).
    - Statuszeile/Menü wie beim Klick (Anzahl, Herkunft, Werte aus Punkt 92); Rechtsklick › „Schneidekontur bearbeiten“
      wirkt dann auf alle so markierten Konturen.
    - Offene Frage: Umschalten zwischen „Rahmen wählt Objekte“ und „Rahmen wählt Konturen“ so (abhängig von der
      bestehenden Markierung) oder über eine eigene Taste bzw. einen Schalter in der Werkzeugleiste/im Rechtsklickmenü
      („Rahmen wählt: Objekte | Schneidekonturen“)?
    Geklärt (Nutzer, 26.11.2026): automatische Umschaltung, sobald eine Kontur markiert ist (besser, als die Druckebene
    sperren zu müssen).

95. [Erledigt in 1.8.41] Schneidekonturen kombinieren (Strg+L) und trennen (Strg+K) wie Objekte (Wunsch 26.11.2026, noch nicht bauen).
    Stand 1.8.40: PrimeView-Konturen gleicher Spotfarbe und gleicher Einstellungen werden je Seite als EIN Pfad
    geschrieben (überlappende verschmolzen); seit 1.8.40 werden Konturen mit verschiedenen Werten (Abstand, Ecken,
    Überfüllung) getrennt geschrieben; Linien der Datei bleiben einzelne Objekte. In PrimeView ist jede zusammenhängende
    Kontur eine eigene Einheit (`Document.cut_units`); Kombinieren/Kombination aufheben gibt es nur für Objekte.
    Entscheidungen des Nutzers (26.11.2026): (1) überlappende Konturen werden VERSCHMOLZEN (eine gemeinsame Außenlinie,
    kein doppelter Schnitt); (2) die kombinierten Konturen gelten in PrimeView danach als EINE Einheit (ein Klick markiert
    alle, „Bearbeiten“/Entfernen wirken auf alle, Strg+K trennt wieder in Einzelkonturen).
    Vorschlag zur Umsetzung:
    - Strg+L bzw. Rechtsklick „Schneidekonturen kombinieren“ bei mindestens zwei markierten Konturen (Konturauswahl,
      auch per Rahmen aus Punkt 94); Strg+K bzw. „Kombination aufheben“ bei einer kombinierten Kontur. Wie bei Objekten
      Vorrang vor Drehen (Strg+L) nur bei aktiver Konturauswahl.
    - Gemeinsame Einstellungen: die der zuerst markierten Kontur (Spotfarbe, Abstand, innere Konturen, Ecken,
      Überfüllung); weichen sie ab, Hinweis in der Statuszeile („Werte von Kontur 1 übernommen“) – zu klären, ob statt
      dessen der Bearbeiten-Dialog erscheinen soll. Geklärt (Nutzer, 26.11.2026): bei abweichenden Werten den
      Bearbeiten-Dialog anzeigen.
    - Daten: eine Zuweisung (`sel_rules`-Schlüssel) mit allen Objekten bzw. bei Form-Konturen eine Form aus der
      Vereinigung (`cutshape.to_desc(unary_union(...))`); Linien der Datei werden vorher umgewandelt (wie Punkt 92),
      Konturen aus Farbregeln auf der Seite herausgelöst (rule_skip). Verschmolzen über die vorhandene Vereinigung beim
      Schreiben (`_merge_selection`); Kennzeichen „kombiniert“ im Schlüssel bzw. in einer eigenen Liste, damit
      `cut_units` die Polygone der Zuweisung als EINE Einheit liefert (line = alle Linien, area = Vereinigung).
    - Trennen (Strg+K): je zusammenhängender Kontur der Zuweisung eine eigene Zuweisung mit denselben Werten (Objekte
      je Polygon wie bisher in `cut_units`; Form-Konturen je Teilfläche). Überlappend verschmolzene Konturen bleiben eine
      Kontur (nicht rückgängig zu trennen außer per Strg+Z).
    - Ein Rückgängig-Schritt; Statuszeile „n Schneidekonturen kombiniert (verschmolzen) – Strg+K trennt“.

96. [Erledigt in 1.8.42] Seitenbild ohne TrueType-Hinting (Rückmeldung 26.11.2026, `print_bearbeitet.pdf`, Screenshots „air“/„b“:
    Objektauswahl neben der Fläche, Versatz je Buchstabe verschieden, je nach Drehung in die eine oder andere Richtung).
    Ursache: MuPDF führt die Hinting-Programme (fpgm/prep/cvt) der eingebetteten TrueType-Schrift „AptosDisplay“ aus –
    Buchstaben ~2 % höher (i bei 152 pt: Schrift 100,3 pt, Objektauswahl 100, MuPDF 102,5; ohne Hinting-Tabellen 100,2;
    Poppler deckungsgleich mit der Objektauswahl; „Aptos-Black“ nicht betroffen; 1.8.38 gleich). Entscheidung (Nutzer):
    Hinting-Tabellen nur in der Anzeige-/Druckkopie im Speicher entfernen (`render.unhint_fonts` in `PdfOpener.get`,
    Cache je Schriftdaten, FontFile2 und FontFile3/OpenType mit glyf, bis 4 MB); Datei und Übergaben unverändert.

97. [Erledigt in 1.8.42] Überfüllung für Verläufe (Wunsch 26.11.2026, Screenshot Kachel mit grauem Verlaufsrand aus PowerPoint:
    sechs lineare CMYK-Verläufe, Extend an, je Kachel einer). Entscheidung (Nutzer): Weg A (Vektor) mit Rückfall B
    (Raster). `objsel` merkt bei `sh` Name und CTM; `bleed.page_ops` behandelt Verläufe wie Bilder (`_shade_ext`):
    Typ 2/3 → derselbe Verlauf (Kopie mit Extend [true true], ohne BBox) beschnitten auf die Verlängerungsfläche; andere
    Typen → im Objektbereich gerastert (300 ppi, Farbraum des Verlaufs, äußerste 2 Pixel weggelassen) und über
    `_image_ext` verlängert (Kantenpixel/spiegeln). Verlaufsmuster als Füllung (scn /Pattern) noch nicht.

98. [Erledigt in 1.9.0] „In Einzelobjekte zerlegen“: Vorschau und Zusammenfassen verbessern (Rückmeldung 26.11.2026, Screenshot
    `print_bearbeitet.pdf`: Elemente 7 und 8 klein im Rahmen von Element 5 – Ursache: die Buchstaben „g“ und „o“ von
    „clean air to go“ hatten je eine Schneidekontur, Konturen sind seit 1.8.38 (Punkt 86) immer eigene Elemente; die
    Nummernfelder verdeckten die Buchstaben; noch nicht bauen). Vom Nutzer gewünscht, alle drei Teile:
    (1) Nummern in der Vorschau (`splitdlg._Preview`) außen an der Ecke des Rahmens statt innen, damit sie kleine
        Elemente nicht verdecken (bei Platzmangel am Seitenrand nach innen ausweichen).
    (2) Rahmen ohne Schneidekontur, die ganz bzw. fast ganz (≥ 90 % ihrer Fläche) in einem anderen Rahmen liegen, werden
        diesem zugeschlagen, wiederholt bis nichts mehr dazukommt (`fitpage.find_objects`; laut Beschreibung seit 1.8.23
        vorgesehen, aber nie umgesetzt – bisher zählt nur der Abstand zwischen den Teilen).
    (3) Häkchen „Schneidekonturen innerhalb eines Elements mitnehmen“ (Einstellung merken, Vorgabe aus = Verhalten wie
        bisher): Konturen, deren Rahmen ganz in einem Element ohne eigene Kontur liegt, bleiben samt Inhalt auf dessen
        Seite (z. B. „go“ mit Konturen auf der Seite von „clean air to go“), statt eigene Seiten zu bekommen; die Objekte
        werden dann nicht aus dem umgebenden Element herausgenommen. Die Seitengröße richtet sich weiter nach dem
        umgebenden Element (plus Überfüllung der Konturen, falls sie hinausragt).

99. [Erledigt in 1.9.0] Überlappende Schneidekonturen mit verschiedenen Einstellungen verschmelzen, ohne sie auf gemeinsame Werte zu setzen
    (Wunsch 26.11.2026, für 1.9.0, noch nicht bauen). Stand 1.8.42 (Punkt 95): Kombinieren (Strg+L) verlangt gemeinsame
    Werte – bei Abweichungen erscheint der Bearbeiten-Dialog, danach gelten Abstand, Ecken, innere Konturen und
    Überfüllung für alle. Neu als zusätzliche Wahl:
    - Jede Kontur behält ihre Werte (Abstand auch negativ, Ecken rund/spitz, innere Konturen, Form, Überfüllung). Erst
      wird jede Kontur mit ihren eigenen Werten gebildet (`recolor.sel_cut_shape` bzw. Form-Kontur), danach werden die
      fertigen Flächen gleicher Spotfarbe vereinigt → EINE Außenlinie, kein doppelter Schnitt im Überlappungsbereich.
    - Daten: gemeinsame Gruppenkennung im `sel_rules`-Schlüssel (statt `combo True` z. B. eine Kennung an Stelle 11),
      Werte bleiben je Schlüssel; `_merge_selection` vereinigt am Ende alle Ziele derselben Gruppe, Seite und Spotfarbe zu
      einem Pfad. `cut_units` liefert die Gruppe als eine Einheit (Klick markiert alle, Strg+K trennt wieder, Strg+Z).
    - Überfüllung: bleibt je Ausgangskontur (Regionen je Mitglied an `bleed.page_ops`, im Spalt/an der Naht die kleinere
      wie bei Punkt 92) – nicht von der vereinigten Fläche.
    - Bearbeiten einer solchen Gruppe: Dialog zeigt abweichende Felder als „verschieden“; nicht angefasste Felder bleiben je
      Kontur, angefasste gelten für alle.
    - Nur gleiche Spotfarbe (CutPath + CutContour bleiben getrennt, Hinweis).
    Geklärt (Nutzer, 26.11.2026): (a) bei Strg+L mit abweichenden Werten Abfrage „Gemeinsame Werte setzen / Werte
    behalten und nur verschmelzen“.
    (b) Geklärt (Nutzer, 26.11.2026): Strg+L mit „Werte behalten“ nimmt auch Konturen ohne Überlappung an – sie werden
    in PrimeView als Einheit markiert/bearbeitet/entfernt und getrennt geschrieben. Keine eigene Funktion „Als Einheit
    gruppieren“ (kein neuer Menüpunkt); beim Zerlegen deckt Punkt 98 (3) den Fall ab, sonst später neu prüfen.
    Bearbeiten einzelner Konturen in einer Kombination (gilt für (a) und (b), Vorschlag): Strg+Klick auf die Linie markiert nur diese eine
    Kontur innerhalb der Kombination (wie Strg+Klick in einer CorelDRAW-Gruppe; Strg+Ziehen bleibt Lupe), Anzeige
    gestrichelt bzw. mit Kennzeichen „in Kombination“; Rechtsklick › „Schneidekontur bearbeiten“ ändert nur ihre Werte,
    sie bleibt in der Kombination, die gemeinsame Außenlinie wird neu gebildet; Entf nimmt sie aus der Kombination heraus
    und löscht sie; „Aus Kombination lösen“ trennt nur sie ab. Normaler Klick markiert weiter die ganze Kombination.

100. [Erledigt in 1.9.0] Doppelte Schnittkonturen beim Umwandeln in CutPath entfernen (Wunsch 26.11.2026, für 1.9.0, noch nicht bauen).
    Stand 1.8.42: Beim Umwandeln fremder Schneide-Spotfarben (Abfrage beim Öffnen, Farbregel, „In PrimeView-Schneidekontur
    umwandeln“) werden die umgewandelten geschlossenen Linien je Seite und Zielfarbe vereinigt – Doppel untereinander
    verschwinden. CutPath-Linien, die schon in der Datei stehen, werden aber nicht umgewandelt; liegt eine umgewandelte
    Kontur deckungsgleich darauf, entsteht ein doppelter Schnitt (nur rot markiert). Offene Linien werden nur umgefärbt.
    Entscheidung (Nutzer): Häkchen „Doppelte Schnittkonturen entfernen“ in der Abfrage (`dialogs.ForeignCutDialog`,
    Einstellung merken). An: CutPath-Linien der Datei (bzw. Linien in der Zielfarbe), die eine umgewandelte Kontur auf
    ≥ ca. 0,5 mm Länge deckungsgleich überlagern (Regel wie `outline.spot_doubles`/`corel.find_overlaps`, Toleranz
    0,25 pt), werden mit umgewandelt (geschlossen → in die Vereinigung, Linie entfernt) bzw. bei offenen Linien die
    doppelten Abschnitte entfernt; Statuszeile „n doppelte Schnittkontur(en) entfernt“; ein Rückgängig-Schritt mit der
    Umwandlung. Zu prüfen: auch für „Farben ersetzen“ mit Schneide-Spotfarbe und Punkt 83 dasselbe Häkchen.

101. [Erledigt in 1.9.0] Bild hochrechnen (Upscaling) (Wunsch 26.11.2026, für 1.9.0, noch nicht bauen).
    Entscheidung (Nutzer): Variante 1 (klassisch, in PrimeView) und Variante 3 (externes Programm Real-ESRGAN);
    kein KI-Modell in PrimeView selbst (kein onnxruntime im Build), Topaz nicht vorgesehen.
    Bedienung: Objektauswahl, Rechtsklick auf ein Bild → „Bild hochrechnen …“. Dialog zeigt effektive Auflösung
    (ppi auf der Seite), Ziel-Auflösung (Vorgabe 150 ppi, merken) bzw. Faktor, Verfahren:
    – „Klassisch (Lanczos + Schärfen)“: Pillow/numpy, immer verfügbar; Farbraum (RGB/CMYK/Grau/Lab), 16 Bit,
      ICC-Profil und Alpha/SMask bleiben unverändert; Schärfen einstellbar (Aus/leicht/mittel, Unscharf maskieren).
    – „KI (Real-ESRGAN)“: externes `realesrgan-ncnn-vulkan.exe` (Windows-Binary aus den GitHub-Releases von
      xinntao/Real-ESRGAN bzw. upscayl-bin, Vulkan, jede GPU, Kacheln), Pfad in den Einstellungen wie CorelDRAW,
      nicht im Setup; Modell wählbar (realesrgan-x4plus = Fotos, realesrgan-x4plus-anime = Grafik/Flächen);
      Faktor 2/3/4, Zwischengröße danach klassisch auf Zielauflösung. Nur sichtbar/aktiv, wenn das Programm gefunden
      wird. RGB direkt; CMYK standardmäßig klassisch, KI für CMYK nur mit Hinweis (Kanäle als C/M/Y- und K-Bild,
      mögliche Farbsäume); Alpha wird getrennt klassisch hochgerechnet; ICC-Profil wird wieder angehängt.
      Fortschritt/Abbrechen, Fehlermeldung des Programms anzeigen.
    Vorschau: 100-%-Ausschnitt vorher/nachher im Dialog.
    Technik: wie „Spotfarbe zuordnen“ neue Seitenfassung mit neuem Bild-XObject in gleicher Lage/Größe (Matrix
    unverändert, nur mehr Pixel); JPEG-Quelle wahlweise als JPEG hoher Qualität oder verlustfrei (Flate); ein
    Rückgängig-Schritt; nur markierte Seiten der Miniaturleiste.
    Zusätzlich: Hinweis in der Statuszeile bzw. bei Zuschneiden/Skalieren, wenn ein Bild unter einer einstellbaren
    Mindestauflösung liegt (Einstellungen, Vorgabe 100 ppi), mit Sprung zu „Bild hochrechnen“; bei mehreren markierten
    Bildern „Alle unter x ppi hochrechnen“.

## Wünsche nach PrimeView 1.9.1 (102 offen)

102. [Gebaut in 1.9.4] Gruppieren wie CorelDRAW (Wunsch 27.11.2026). Anlass: Strg+Klick (1.9.0–1.9.3 nur in
    Schneidekontur-Kombinationen mit eigenen Werten) gehört in CorelDRAW zu GRUPPEN, nicht zu Kombinationen. Ersetzt die
    Entscheidung aus Punkt 99 (b) „keine eigene Funktion Als Einheit gruppieren“.
    Entscheidungen des Nutzers (27.11.2026):
    (a) Gilt für Objekte (Objektauswahl) UND Schneidekonturen; die Wörter (Buchstaben eines Wortes) werden zu normalen
        Gruppen (bisherige Einträge „Gruppierung aufheben (Buchstaben einzeln)“/„Gruppieren (ganzes Wort)“ gehen darin auf).
    (b) Strg+L „Werte behalten und nur verschmelzen“ (Punkt 99) bleibt, aber OHNE Strg+Klick – wie eine Kombination in
        CorelDRAW; einzelne Konturen nur über Strg+K trennen.
    (c) Gruppen wenn möglich in die Datei weitergeben (Gruppe in CorelDRAW/PrintFactory Editor).
    Vorschlag:
    - Strg+G „Gruppieren“ / Strg+U „Gruppierung aufheben“ (eine Ebene) / „Alle Gruppierungen aufheben“, im Rechtsklickmenü
      von Objekt- und Konturauswahl; Gruppen verschachtelbar (wie CorelDRAW).
    - Klick auf ein Element wählt die (äußerste) Gruppe, Strg+Klick ein einzelnes Element darin (Strg+Ziehen bleibt Lupe),
      Umschalt+Strg+Klick weitere einzelne hinzu; Rahmen wählt ganze Gruppen. Anzeige: Gruppe mit einem Rahmen um alle
      Elemente, einzelnes Element in einer Gruppe gestrichelt bzw. mit eigener Kennzeichnung; Statuszeile „Gruppe aus n
      Elementen“ / „1 Element aus Gruppe“.
    - Zuweisen (Schneidekontur/Lack/Weiß/Spotfarbe), Entfernen, Bearbeiten wirken auf die markierte Gruppe bzw. das
      einzeln markierte Element. Schneidekontur auf eine Objektgruppe = Kontur um die Gruppe (wie bisher um die Auswahl).
    - Konturgruppen: Konturen bleiben getrennte Linien mit eigenen Werten (kein Verschmelzen – dafür Strg+L); Klick markiert
      alle, Bearbeiten/Entf wirken auf alle, Strg+Klick auf eine.
    - Speicherung im Dokument je Seite (wie `sel_split`, mit Rückgängig, Duplizieren, Umrechnung bei Zuschneiden/Zerlegen).
    - Weitergabe (c): in PDF ist eine Gruppe am ehesten ein Form-XObject (Elemente aus dem Seiteninhalt in eine Form
      verschoben, wie „Gruppieren“ in CorelDRAW rücken die Elemente dabei in der Stapelreihenfolge zum obersten Element);
      Alternative Marked Content (`/PVGroup BDC … EMC`). Vorher testen, was CorelDRAW und der PrintFactory Editor daraus
      machen: Testdatei `Gruppentest.pdf` (27.11.2026 an den Nutzer: A Form-XObject, B Marked Content, C verschachtelte
      Formen, D ohne Gruppe). Grenzen: Die Aufbereitung für CorelDRAW/CoCut/Editor („Formen auflösen“, Verschmelzen) löst
      Formen auf – dort gingen Gruppen verloren bzw. „Formen auflösen“ müsste Gruppen-Formen behalten; Seite wird dafür
      aufbereitet (Text in Kurven) wie bei „Element entfernen“. Ergebnis des Tests abwarten.
    Testergebnis (Nutzer, 27.11.2026): Weder CorelDRAW noch PrintFactory Editor übernehmen A, B oder C als Gruppe –
    beim Öffnen alles Einzelelemente; beim Importieren in CorelDRAW ist nur das ganze Dokument eine Gruppe, aufgelöst
    wieder Einzelelemente; keine Ebenen. Folge: Gruppen wirken zunächst nur in PrimeView (Auswahl/Bearbeiten), die Datei
    bleibt unverändert. Möglicher Weg nur für „In CorelDRAW öffnen“ (Automation): je Gruppe eine Hilfsebene (OCG, die
    CorelDRAW als Ebene übernimmt) → nach `OpenDocument` per COM die Objekte jeder Hilfsebene gruppieren
    (`ShapeRange.Group`), auf die eigentliche Ebene verschieben und die Hilfsebene löschen. Editor/CoCut/Layout: keine
    Gruppen möglich. Entschieden (Nutzer, 27.11.2026): Gruppen gelten NUR in PrimeView – in CoCut/CorelDRAW sind
    Einzelobjekte kein Problem; der CorelDRAW-Weg über Hilfsebenen entfällt. (c) damit erledigt: Datei unverändert.

103. [Gebaut in 1.9.4] Schneidekontur und Überfüllung bei der Übergabe in EINE gemeinsame Ebene (Wunsch 27.11.2026).
    Stand 1.9.x (Punkt 74): Ebenen in der Datei Druck, Weiß, Lack, Überfüllung (Überfüllung UNTER dem Druckinhalt);
    PrimeView-Schneidekonturen ohne Ebene obenauf (`/PVcut BMC`), Schneidelinien der Datei mitten im Druckinhalt.
    Entscheidungen des Nutzers (27.11.2026):
    (a) Gemeinsame Ebene „Schnittkontur + Überfüllung“ (wie der Eintrag im Menü „Ebenen ▾“; ersetzt die Datei-Ebene
        „Überfüllung“), gilt für alle Weitergaben (Speichern, Markierte Seiten speichern, CorelDRAW, CoCut, Editor, Layout,
        ProofView, Drucken) – überall, wo `Document.write`/`recolor.rewrite_source` die Ebenen schreibt.
    (b) Lage OBEN (über Druck/Weiß/Lack): Überfüllung und Kontur zusammen obenauf. Die Überfüllung spart darüberliegende
        Objekte schon heute aus; neu liegt sie auch über tieferen Objekten – nur im Streifen außerhalb der Schnittlinie
        (wird weggeschnitten) und 0,3 pt innen auf dem eigenen Objekt. Mit Testdateien (Colandis, REA, Bild-/Verlaufs-
        überfüllung) per Pixelvergleich prüfen; Überdrucken/Transparenz der Überfüllung beachten.
    (c) AUCH Schneidelinien der Datei (CutPath, CutContour … laut `outline.is_cut_name`, ohne Weiß/Lack) kommen in die
        Ebene: aus dem Druckinhalt entfernt und unverändert (Pfad, Spotfarbe, Linienbreite, CTM) in der Ebene obenauf
        geschrieben; Seite dafür aufbereitet wie bei „Element entfernen“ (Text in Kurven, Formen aufgelöst) – nur Seiten,
        die solche Linien haben. Fläche+Kontur-Objekte (B/B*) mit Schneidekontur: Fläche bleibt in Druck, Linie in die Ebene.
    Hinweise: Der PrintFactory Editor legt CutContour/CutPath ohnehin in seine eigene Ebene „CutContour“ (Test 22.11.2026)
    – dort bleibt in der PDF-Ebene nur die Überfüllung. Die Ebene immer eingeschaltet schreiben („No Output“ im Editor
    würde auch die Überfüllung weglassen), Name als UTF-16. Anzeige in PrimeView: Eintrag „Schnittkontur + Überfüllung“
    gibt es schon; Absoften der Überfüllung (50 %) bleibt. CoCut: Ebenen ohne Bedeutung (Schneide-Layer je Farbe).


## Wünsche nach PrimeView 1.9.4 (104–111 erledigt in 1.9.6)

Grundlage (Gespräch 27.11.2026): Bildbearbeitung wie „Bild hochrechnen“ (`upscale.py`: Bild lesen/schreiben, Farbraum,
ICC, SMask bleiben, gleiche Lage/Größe). Vorgeschlagene Reihenfolge vom Nutzer übernommen: 104 → 105 → 106 → 107.

104. [Erledigt in 1.9.6] Schneidekontur aus dem Bildumriss (vorhandene Transparenz). Für Bilder mit Alpha/SMask (freigestellte PNG, PSD/TIFF
    in der PDF) und später für Ergebnisse von 106/107: Maske lesen, Schwelle (Vorgabe 50 %), Umrisse per Marching Squares
    in numpy (kein OpenCV – Build), Inseln/Löcher unter Mindestgröße verwerfen, Kurven mit dem Bézier-Fit aus `cutprep`
    glätten, mit der Bild-CTM auf die Seite rechnen → Form-Kontur (`cutshape`/`sel_shape` wie Rechteck/Vieleck seit
    1.8.38): Abstand (auch innen), Ecken abrunden, Punkte bearbeiten, Überfüllung (Bildüberfüllung aus der Transparenz gibt
    es seit 1.8.37), Gruppen, Ebene „Schnittkontur + Überfüllung“. Bedienung: Objektauswahl, Rechtsklick auf ein Bild →
    „Schneidekontur aus Bildumriss …“ (bzw. Form „Bildumriss“ im Schneidekontur-Dialog), Schwelle/Mindestgröße/Glätten im
    Dialog mit Vorschau. Ohne Transparenz: Hinweis „erst freistellen (106/107)“.

105. [Erledigt in 1.9.6] Farbanpassung für Bilder: Helligkeit, Kontrast, Sättigung (in PrimeView, kein externes Programm). Entscheidung
    (Nutzer 27.11.2026): CMYK über Lab (CMYK → Lab mit Bildprofil bzw. ISO Coated v2 → anpassen → zurück, LittleCMS über
    Pillow ImageCms); Hinweis im Dialog: dabei wird der Schwarzaufbau neu erzeugt (reines K kann vierfarbig werden).
    RGB/Grau direkt (Kontrast als Kurve um die Mitte, Sättigung über Lab/LCh – Farbton stabil); Spotfarben-/DeviceN-Bilder
    nur Tonwertkurve; Lab-Bilder direkt. Vorschlag: nicht zerstörend – Werte je Bild im Dokument gespeichert (wie
    `sel_rules`), angewendet beim Schreiben der Anzeige-/Ausgabekopie, jederzeit nachregelbar (keine Rundungsfehler durch
    mehrfaches Anpassen); Rückgängig, Duplizieren, Umrechnung bei Zuschneiden/Zerlegen. Dialog mit Reglern und
    Live-Vorschau (Ausschnitt bzw. verkleinertes Bild), „Zurücksetzen“; Transparenz und Profil bleiben.

106. [Erledigt in 1.9.6] Freistellen bei einfarbigem Hintergrund (eingebaut): Hintergrundfarbe vom Bildrand aus mit Toleranz füllen (Flood
    Fill), Kante leicht weich, Ergebnis als Transparenzmaske (SMask) – Bildpixel bleiben, nur die Maske kommt dazu bzw.
    wird ersetzt. Dialog: Toleranz, Kantenweichheit, Vorschau; optional gleich Schneidekontur (104).

107. [Erledigt in 1.9.6] Freistellen mit KI über externes Programm (wie Real-ESRGAN): rembg (github.com/danielgatis/rembg), Befehlszeile
    `rembg i -m <Modell> ein.png aus.png` bzw. `-om` (nur Maske), `-dc` gegen Farbsäume; Modelle BiRefNet (general/
    portrait …), ISNet, U²-Net, SAM. Kein fertiges Windows-Programm – eigene Python-Umgebung (z. B. C:\Tools\rembg mit
    .venv, `pip install "rembg[cpu]"`), Pfad zu `rembg.exe` in den Einstellungen, Modelle vorab laden (`rembg d`).
    GPU nur NVIDIA (CUDA)/AMD (ROCm) – auf Intel UHD 770/Arc 130V CPU (langsamer). Nicht in PrimeView einbauen
    (onnxruntime ist bewusst aus dem Build ausgeschlossen, Modelle mehrere hundert MB). Ergebnis-Maske wie 106 als SMask,
    danach optional 104. CMYK-Bilder: für rembg nach RGB (nur für die Maske), Pixel bleiben CMYK.

108. [Erledigt in 1.9.6] „Bild hochrechnen“: Position des Vorschauausschnitts wählbar (Wunsch 27.11.2026). Bisher immer 160 × 160 px aus der
    Bildmitte (`upscale.preview_crop`). Vorschlag: kleine Übersicht des ganzen Bildes im Dialog mit Rahmen des Ausschnitts –
    Klicken/Ziehen setzt die Position, Vorschau vorher/nachher rechnet neu (bei KI mit kurzer Verzögerung); Position je
    Bild gemerkt, solange der Dialog offen ist. Gleiches später für die Vorschau von 105–107. (Bestätigt vom Nutzer
    27.11.2026: gemeint ist der Bildausschnitt der Vorschau.)

109. [Erledigt in 1.9.6] Schneidekonturen innerhalb von Gruppen mit dem Auswahlrahmen markieren (Wunsch 27.11.2026). Seit 1.9.4 wählt der
    Rahmen Gruppen nur ganz; einzelne Konturen einer Gruppe nur per Strg+Klick. Strg + Rahmen ist die Lupe. Vorschlag wie die
    automatische Umschaltung aus Punkt 94: Ist gerade eine einzelne Kontur aus einer Gruppe markiert (Strg+Klick,
    gestrichelt), wählt der Rahmen einzelne Konturen ohne Rücksicht auf Gruppen (Alt = berührte, Umschalt = umschalten);
    sonst wie bisher ganze Gruppen. Entschieden (Nutzer 27.11.2026): automatische Umschaltung wie vorgeschlagen, gleiches
    Prinzip für gruppierte Objekte (ist ein einzelnes Objekt aus einer Gruppe per Strg+Klick markiert – grauer
    Gruppenrahmen –, wählt der Rahmen einzelne Objekte ohne Rücksicht auf Gruppen; Wörter dabei wie bisher ganz bzw. bei
    aufgehobener Gruppierung einzeln).

110. [Erledigt in 1.9.6] Bildinfos in der Statusleiste (Wunsch 27.11.2026). Bisher nennt die Objektauswahl bei Bildern nur „1 Bild“ und ggf.
    die Warnung unter der Mindestauflösung. Vorschlag: bei markierten Bildern „Bild: 2400 × 1600 px, CMYK (ISO Coated v2),
    8 Bit, JPEG, freigestellt · effektiv 152 × 150 ppi · 401 × 271 mm“ (Daten aus `upscale.Info` + `effective_ppi`; Profil
    über die ICC-Beschreibung). Entschieden (Nutzer 27.11.2026): nur wenn genau EIN Bild markiert ist – bei mehreren Bildern
    keine Bildinfos (bleibt bei der Warnung unter der Mindestauflösung wie bisher). Kein Tooltip beim Überfahren.

111. [Erledigt in 1.9.6] Dateien am Inhalt erkennen statt nur an der Endung (Wunsch 27.11.2026; Anlass: PNG ohne Endung ließ sich nicht
    öffnen). Bisher entscheidet `svgdoc.OPEN_EXT`/`is_openable` bzw. `is_svg`/`aidoc.is_ai`/`imagedoc.is_image` nach der
    Endung. Vorschlag: bei fehlender oder unbekannter Endung die ersten Bytes prüfen – `%PDF` (PDF bzw. AI mit
    PDF-Kompatibilität), PNG-Signatur `89 50 4E 47 0D 0A 1A 0A`, JPEG `FF D8 FF`, TIFF `II*\0`/`MM\0*`, SVG (`<svg`
    bzw. `<?xml` … `<svg` in den ersten KB, gzip `1F 8B` → svgz), `%!PS-Adobe` (alte AI → bekannte Meldung). Gilt für
    Öffnen, Einfügen, Ziehen & Ablegen (Fenster, Seitenansicht, Miniaturleiste), Befehlszeile und „Zuletzt geöffnet“. Im
    Datei-Dialog zusätzlich Filter „Alle Dateien (*.*)“. Falsche Endung (z. B. PNG als .jpg) ebenfalls nach Inhalt.
    Nicht erkannte Dateien: Meldung „Dateiformat nicht erkannt“.

## Wünsche nach PrimeView 1.9.6 (112–116 erledigt in 1.9.7/1.9.8)

112. [Erledigt in 1.9.7] Tonwertkorrektur im Dialog „Farbe anpassen“ (Wunsch 28.11.2026, noch nicht bauen). Bisher (105, 1.9.6) nur
    Helligkeit, Kontrast, Sättigung. Vorschlag: zusätzlicher Bereich „Tonwertkorrektur“ wie in Photoshop/CorelDRAW –
    Histogramm des Ausgangsbildes, Eingabe-Schwarzpunkt, Eingabe-Weißpunkt und Gamma (Mittelton), optional
    Ausgabe-Schwarz/-Weiß; Schaltfläche „Auto“ (Schwarz/Weiß auf 0,1 % der Pixel) und „Zurücksetzen“. Nicht zerstörend
    wie 105: Werte zusätzlich in `Document.img_adjust` (Tupel erweitern, alte Einträge ohne Tonwert = neutral), gerechnet
    immer vom Ausgangsbild über `imgedit.apply_adjust`, Reihenfolge Tonwert → Helligkeit/Kontrast → Sättigung;
    Live-Vorschau, Rückgängig, Übertragung bei Seitenumbau wie bisher. Farbräume wie 105: RGB/Grau direkt (gemeinsam für
    alle Kanäle, Farbton bleibt), CMYK über Lab auf L* (Hinweis Schwarzaufbau), Lab auf L*, Separation/DeviceN als
    Tonwertkurve des Kanals. Offene Fragen: (a) nur gemeinsam oder auch je Kanal (R/G/B bzw. C/M/Y/K – bei CMYK dann
    direkt auf den Kanälen statt über Lab, Schwarzaufbau bleibt)? (b) zusätzlich Gradationskurve mit Punkten? (c) Pipetten
    für Schwarz-/Weiß-/Graupunkt im Vorschaubild?
    Geklärt (Nutzer, 28.11.2026): (a) je Kanal getrennt einstellbar (Auswahl „Gesamt“ + Einzelkanäle R/G/B bzw.
    C/M/Y/K; bei CMYK auf den Kanälen selbst, Schwarzaufbau bleibt – „Gesamt“ bei CMYK über L*); (b) ja, zusätzlich
    Gradationskurve mit Punkten (je Kanal, Punkte ziehen/einfügen/entfernen, monotone Interpolation); (c) ja, Pipetten
    für Schwarz-, Weiß- und Graupunkt im Vorschaubild (Graupunkt bei RGB/CMYK je Kanal neutralisierend).
    Bauauftrag 28.11.2026 („Du kannst mit 112-114 bauen“). Umsetzung 1.9.7: Werte (H, K, S, Tonwert) mit Tonwert =
    (Kanal, ib, iw, Gamma, ob, ow, Kurvenpunkte) je nicht neutralem Kanal, alte 3er-Tupel gültig; Reihenfolge
    Einzelkanäle → Gesamt → H/K → S; CMYK nur über Lab, wenn Gesamt oder H/K/S gesetzt. Pipetten: RGB Schwarz/Weiß je
    Kanal, Grau per Gamma je Kanal; CMYK Schwarz/Weiß auf Gesamt, Grau über das Profil (a* = b* = 0). Dabei Fehler aus
    1.9.6 behoben: Sättigung CMYK über Lab las a*/b* ohne Vorzeichen.

113. [Erledigt in 1.9.7] Bildinfos in der Statuszeile bei beschnittenen Bildern auf den sichtbaren Ausschnitt beziehen (Wunsch 28.11.2026,
    noch nicht bauen). Bisher (110, 1.9.6) nennt `objsel.image_info` immer das ganze Bild (Pixel, Größe in mm), auch wenn
    eine Beschneidung (Clip, PowerClip, Bildrahmen aus InDesign) nur einen Teil zeigt. Vorschlag: sichtbare Fläche = Bild-
    rechteck ∩ Beschneidung (`PageObj.geom` ist schon geclippt), per inverser CTM in Pixel umgerechnet → „Bild: sichtbar
    1200 × 800 px (von 2400 × 1600), CMYK …, effektiv 152 ppi · sichtbar 203 × 135 mm (ganzes Bild 406 × 271 mm)“. Die
    effektive Auflösung bleibt gleich (hängt nur von der Skalierung ab). Nicht rechteckige Beschneidung: Hüllrechteck in
    Pixeln, Fläche in mm. Ohne Beschneidung wie bisher. Bauauftrag 28.11.2026, umgesetzt in 1.9.7 (`app._visible_part`,
    beschnitten erst ab 0,5 % Flächenunterschied).

114. [Erledigt in 1.9.7] Freistellen: Bereich auswählen (Frage 28.11.2026, noch nicht bauen). Vorschlag in drei Stufen:
    (A) Rechteck bzw. Lasso im Vorschaubild des Freistellen-Dialogs: nur dieser Bereich geht an rembg (bzw. an das
        einfarbige Verfahren), außerhalb wird die Maske transparent – hilft bei Bildern mit mehreren Motiven, macht rembg
        schneller (kleineres Bild, höhere Auflösung des Motivs innerhalb der 3000-px-Grenze). Gilt für jedes Modell.
    (B) Pinsel zum Nachbessern der fertigen Maske („behalten“ / „entfernen“, Größe und Härte einstellbar, Rückgängig im
        Dialog) – für Stellen, die rembg falsch erkennt (Lücken im Motiv, Reste vom Hintergrund).
    (C) Optional mit dem Modell SAM (Segment Anything): Klickpunkte „gehört dazu“ / „gehört nicht dazu“ bzw. Rahmen als
        Hinweis an rembg (`-x` mit Prompt-Angaben); die KI stellt dann gezielt dieses Objekt frei. Modell muss vorab geladen
        sein (`rembg d sam`), auf CPU langsamer; Aufrufformat mit der installierten rembg-Version prüfen.
    Ergebnis wie bisher als SMask, danach optional Schneidekontur (104). Offene Fragen: Welche Stufen (Vorschlag A + B,
    C später)? Rechteck oder auch Lasso/Vieleck? Pinsel auch für das einfarbige Verfahren?
    Geklärt (Nutzer, 28.11.2026): nur A + B (C später); Rechteck und Lasso; Pinsel auch für das einfarbige Verfahren.
    Bauauftrag 28.11.2026. Umsetzung 1.9.7: Koordinaten normiert (Vorschau = volle Auflösung), einfarbig mit
    Hintergrundfarbe vom Bereichsrand, rembg nur auf dem Hüllrechteck; Pinsel (Durchmesser in % der längeren Seite,
    Härte = Weichzeichnung) der Reihe nach auf die Maske; Bereich/Pinsel je Bild, solange der Dialog offen ist.
    Offen für später: Stufe C (SAM).

115. [Erledigt in 1.9.8] Körnung/Rauschen für KI-hochgerechnete Bilder (Wunsch 28.11.2026, noch nicht bauen). Anlass: Real-ESRGAN glättet
    Haut, Himmel und Verläufe wachsartig. Vorschlag (Gespräch 28.11.2026):
    (1) Körnung nur auf der Luminanz (kein Farbrauschen), Stärke in % (Haut ca. 2–4 %), Korngröße (weichgezeichnetes
        Rauschen statt Pixelrauschen), tonwertabhängig (am stärksten in den Mitteltönen, schwach in Lichtern/Tiefen),
        feste Zufallszahl (Seed) – gleiche Einstellung = gleiches Korn, nachregelbar ohne „Springen“.
    (2) Korngröße in mm im Druck statt in Pixeln (über die effektive Auflösung umgerechnet) – zu feines Korn verschwindet
        im FM-Raster des RIP bzw. wirkt wie Dithering.
    (3) Wo: automatisch über eine Glätte-Maske (wenig lokale Struktur nach der KI = Haut, Himmel, Verläufe; Kanten/Haare/
        Text bleiben frei), optional Hauttonbereich in Lab (Farbton/Chroma, erwischt auch Holz/Sand/Beige), von Hand mit
        Bereich/Pinsel aus 114 („Korn hier“ / „hier nicht“).
    (4) Struktur des Originals zurückmischen: Hochpassanteil des klassisch hochgerechneten Originals (Lanczos) mit
        einstellbarer Stärke in das KI-Ergebnis – echte Poren/Korn, allerdings weich.
    (5) KI-Anteil mischen (KI-Ergebnis mit klassischer Hochrechnung, z. B. 70/30); Modellwahl siehe 116.
    Einbau: Variante A als Schritt in „Bild hochrechnen“ (fest eingerechnet) oder Variante B als Bereich „Körnung“ in
    „Farbe anpassen“ (nicht zerstörend in `img_adjust`, vom Original gerechnet; Vorschlag B). CMYK: Korn über L*
    (Schwarzaufbau neu) oder auf alle Kanäle gleich anteilig (reines K bleibt rein). Hinweis: Rauschen vergrößert
    JPEG-Dateien deutlich. Vorschlag für den Anfang: (1) + (2) + Glätte-Maske aus (3) als Variante B, Pinsel aus 114;
    (4) und (5) später. Offene Fragen: (a) welche Teile (Vorschlag ok?), (b) Variante A oder B, (c) Korngröße in mm im
    Druck, in Pixeln oder umschaltbar?
    Modelltest des Nutzers (28.11.2026, Testbild `Haut1.jpg` 1000 × 903, Handy-JPEG): x4plus zu glatt/künstlich,
    General x4v3 besser, aber noch zu glatt → 115 nötig. Vergleichstafel (Prototyp im Scratchpad `k115/grain.py`, auf dem
    4000-px-Ergebnis von General x4v3, Ausschnitte 1:1): (1) Lanczos, (2) KI pur, (3/4) Struktur des Originals 40/70 %,
    (5) Körnung 3 % fein, (6) Körnung 3 % gröber, (7) Struktur 50 % + Körnung 2 % fein, (8) KI 70 / klassisch 30.
    Ergebnis (Nutzer): deutlich 5 und 7 bei allen drei Ausschnitten. Prototyp-Werte: Körnung nur auf Y (YCbCr),
    Gauß-Rauschen weichgezeichnet σ 0,7 px („fein“; „gröber“ σ 1,6 px), auf Standardabweichung 1 normiert, Stärke % von
    255, Gewicht Mitteltöne √(4·y·(1−y)), feste Zufallszahl; Glätte-Maske = lokale Struktur (Hochpass σ 1,5 px,
    RMS über σ 6 px) < 1 → voll, > 3 → aus, weichgezeichnet σ 4 px (trifft Haut, Handtücher, Verläufe; Kies, Haare,
    Kanten frei); Struktur = Hochpass der Lanczos-Hochrechnung (Y − Blur σ 5) × 1,8 × Anteil. Bei stark komprimierten
    Originalen bringt „Struktur“ JPEG-Blöcke mit → als Zusatz mit niedriger Vorgabe. Druckbezug: bei 4000 px auf 1 m
    ist 1 px = 0,25 mm, „fein“ ≈ 0,3–0,4 mm Korn.
    Geklärt (Nutzer, 28.11.2026): (b) Variante B – Bereich „Körnung“ im Dialog „Farbe anpassen“, nicht zerstörend in
    `img_adjust`, nachregelbar; (c) Korngröße in mm im Druck (über die effektive Auflösung in Pixel umgerechnet) mit
    Vorschau „Druckgröße 1:1“: Ausschnitt so groß wie gedruckt (effektive Auflösung + Pixeldichte des Monitors),
    Abgleich der Pixeldichte über ein Bildschirmlineal (z. B. 100 mm mit echtem Lineal vergleichen, je Monitor
    gespeichert), Ausschnitt per Klick in der Übersicht wie Punkt 108, vorher/nachher; optional Feld
    „Betrachtungsabstand“ (Darstellung verkleinert um Monitorabstand / Betrachtungsabstand, z. B. 50 cm / 2 m);
    Hinweis, wenn das Korn feiner als ein Monitorpixel ist. Vorgaben aus dem Test: Körnung 2–3 %, „fein“, Struktur
    als Zusatz niedrig. Bauauftrag 28.11.2026 (zusammen mit 116), umgesetzt in 1.9.8: Körnung als 5. Element der
    Anpassungswerte (`imgedit.norm_grain`: Stärke, mm, σ px, Struktur, nur glatt, Zufallszahl, Pinselstriche, Original),
    je Bild eigene Werte (σ aus der effektiven Auflösung, eigene Striche); Original vor dem Hochrechnen als Vermerk
    `/PVOrigin` im Bild-XObject (beim Speichern/Übergeben entfernt), Struktur nur in dieser Sitzung.

116. [Erledigt in 1.9.8] Weitere Real-ESRGAN-Modelle in „Bild hochrechnen“ (Wunsch 28.11.2026, noch nicht bauen). Stand 1.9.6/1.9.7:
    `upscale.MODELS` fest mit realesrgan-x4plus („Foto“) und realesrgan-x4plus-anime („Grafik / Flächen“); angeboten nur,
    wenn `.param`/`.bin` im Ordner `models` neben der exe liegen; andere Dateien dort werden ignoriert. Anlass: weniger
    glättendes Modell für natürlichere Fotos (vgl. 115).
    Vorschlag: (a) realesr-general-x4v3 fest aufnehmen („Foto natürlich – weniger Glättung“). ncnn-Dateien gibt es z. B. in
    github.com/upscayl/custom-models (Ordner `models`: `RealESRGAN_General_x4_v3.param/.bin`, dazu die WDN-Variante
    `RealESRGAN_General_WDN_x4_v3` mit stärkerer Entrauschung) bzw. auf Hugging Face (tumuyan2/realsr-models,
    `models-RealeSR-general-v3/x4.param/.bin`); beide Namensformen erkennen. (b) Alle Modelle im Ordner `models`
    automatisch anbieten – bekannte mit Erklärung, unbekannte mit Dateinamen (z. B. 4x-UltraSharp, Remacri, NMKD-Siax,
    LSDIR aus upscayl/custom-models); Faktor aus dem Namen (x2/x3/x4, „4x“) bzw. beim Lauf prüfen, sonst falsche
    Zielgröße. (c) Kurzer Hinweis unter der Modellauswahl, wie stark das Modell glättet.
    Offen: in realesrgan-ncnn-vulkan (nicht nur upscayl-bin) mit den Upscayl-Dateien testen.
    Nutzer hat 28.11.2026 in `C:\Tools\Real-ESRGAN\models` NMKD-Siax, NMKD-Superscale-SP (je 65 MB), 4xLSDIRCompactC3,
    4xLSDIRplusC, 4xNomos8kSC, RealESRGAN_General_x4_v3 zu den Standardmodellen gelegt; Aufruf von der Befehlszeile mit
    `-n <Dateiname>` lief. Testergebnis: General x4v3 besser als x4plus, aber noch zu glatt (→ 115).
    Bauauftrag 28.11.2026 („Wenn du die Auswahl der zusätzlichen Modelle integrierst, kannst du bauen“), umgesetzt in
    1.9.8: `upscale.KNOWN` (Name, Hinweis, Lizenz), `available_models` liest alle .param/.bin, `model_scale` aus dem Namen
    (unbekannt 4), `-s` je Modell, Hinweis „nicht für gewerbliche Nutzung“ bei CC BY-NC.

## Wünsche nach PrimeView 1.9.8 (117–120 erledigt in 1.9.9)

117. [Erledigt in 1.9.9 – am Foto des Nutzers wenig brauchbar, BRIA RMBG (119) löst den Anlass] Freistellen: fehlende Bereiche mit klarer Kante per Pinsel vorgeben (Wunsch 28.11.2026, noch nicht bauen). Anlass:
    rembg stellt Haare sehr gut frei, lässt aber teils ganze Bereiche mit eindeutiger Kante weg (Hose einer sitzenden
    Person, Kameragurt einer Kamera in der Hand). Der Pinsel „Behalten/Entfernen“ aus 114 malt das Ergebnis fest und hilft
    dafür wenig. Gewünscht: rembg grob den Bereich vorgeben, in dem die Kante liegen soll.
    Vorschlag (wie „Schnellauswahl/Objektauswahl“ in Photoshop, Verfahren GrabCut):
    - Werkzeug „Kante hier“ (breiter Pinsel): grob über den Umriss des fehlenden Teils fahren; die genaue Kante wird im
      Streifen an die stärkste Farbkante gelegt. Was Streifen und schon erkanntes Motiv einschließen (Inneres der Hose),
      gilt als „wahrscheinlich Motiv“, außerhalb bleibt Hintergrund wie bei rembg.
    - Werkzeuge „gehört dazu“ / „gehört nicht dazu“ (dünner Strich): sichere Vorgaben für schwierige Stellen (z. B. ein Strich
      auf den schmalen Kameragurt, der ganz im Kantenstreifen liegt).
    - Ablauf: rembg wie bisher (sicher erkanntes Motiv bleibt, Haare unangetastet) → Vorgabemaske (sicher Motiv, sicher
      Hintergrund, Streifen, eingeschlossenes Inneres) → `cv2.grabCut` mit Maske im Ausschnitt um die Striche → mit der
      rembg-Maske vereinigt, neue Kante leicht geglättet; Vorschau ohne erneuten rembg-Lauf (Zwischenspeicher der
      rembg-Maske wie in 114). OpenCV aus der Python-Umgebung von rembg (`python.exe` neben `rembg.exe` mit Hilfsskript;
      nach Kenntnis dort schon installiert, sonst Hinweis mit Installationsbefehl) – nichts Neues im PrimeView-Build.
    - Pinsel „Behalten/Entfernen“ bleibt für harte Korrekturen.
    - Wunsch (Nutzer, 28.11.2026): die Pinselstriche bleiben sichtbar – alle Striche als halbtransparente Überlagerung im
      Vorschaubild (Farbe je Werkzeug, z. B. Kante gelb, dazu grün, nicht dazu rot, Behalten/Entfernen wie bisher), Schalter
      „Striche anzeigen“, Rückgängig/Striche löschen; je Bild, solange der Dialog offen ist (bisher war nur der laufende
      Strich zu sehen). Vorschlag: gleiche Darstellung auch für die Pinsel aus 114 und den Wirkungsbereich der Körnung.
    Später möglich (nicht beauftragt): SAM per Klick („Bereich hinzufügen“) als Zusatz.
    Rückmeldung (Nutzer, 28.11.2026): „Kante nachbessern“ ist so nicht brauchbar – erst fehlte OpenCV in der rembg-Umgebung
    (Python 3.13, per pip nachinstalliert), dann war das Weggeschnittene nicht zu sehen (→ 118), dann lag der grüne Strich
    mit der Pinselgröße 3,5 % ≈ 186 px weit über den Sand (→ eigene Strichbreite in 119). GrabCut trennt nur nach Farben –
    Sand, Haut, grauer Gurt liegen zu dicht.

118. [Erledigt in 1.9.9] Ansicht beim Freistellen (Wunsch 28.11.2026: „Wie soll ich um den Kameragurt malen, wenn ich ihn
    nicht sehe?“): Auswahl „Ansicht“ – Ergebnis / Weggeschnittenes durchscheinend (ca. 35 %) / Rote Maske / Original;
    Werkzeug aus „Kante nachbessern“ schaltet automatisch auf „durchscheinend“; Leertaste gedrückt = Original;
    Kantenbreite ab 0,1 %.

119. [Erledigt in 1.9.9] Weitere rembg-Modelle statt SAM (28.11.2026): Nutzer testete `bria-rmbg` und `birefnet-massive`
    auf der Kommandozeile – BRIA nimmt Hose, Gurt und Kamera mit („Bria macht genau was es soll“). In die Modellliste
    mit Lizenzhinweis (BRIA nur nicht gewerblich, gewerblich mit Vertrag von BRIA AI). „Kante hier“/„gehört dazu“/„nicht
    dazu“ mit eigener Strichbreite (Vorgabe 0,5 %). SAM (Klickpunkte, Apache-Lizenz, gewerblich frei) zurückgestellt.

120. [Erledigt in 1.9.9] Freistellen rechnet aufrecht (Anlass 28.11.2026: in PrimeView nahm BRIA ein Stück Sand mit, auf
    der Kommandozeile nicht – das Foto lag im PDF quer gespeichert und wurde erst durch die Platzierung aufgerichtet;
    die Vorschau rechnete außerdem nur mit 480 px). Bild für rembg/GrabCut/Vorschau nach Platzierung und Seitendrehung
    aufrichten (90°-Schritte, auch gespiegelt), Maske zurückdrehen; KI-Vorschau mit 1024 px.

## Wünsche nach PrimeView 1.9.9 (121–127 erledigt in 1.9.10)

Bestätigt (Nutzer, 29.11.2026): 121–125 auf der Liste, 125 mit (c). Bauauftrag 29.11.2026 „OK, bauen mit 121-126“, erweitert
„Ok, dann baue 1.9.10 mit den Änderungen 121-130“ → `PrimeView_1.9.10.zip`, freigegeben
29.11.2026 „Freigabe für 1.9.10“, im Projekt.

Anlass (28.11.2026): Wie lässt sich ein BRIA-Ergebnis optimieren, wenn es mal nicht passt? „Kante nachbessern“ (GrabCut)
bringt dem Nutzer nichts. Gewählt: 121, 122, 123 auf die Liste, GrabCut raus (124). „Maske exportieren/einlesen“ nicht
gewählt.

121. [Erledigt in 1.9.10] Freistellen: Klicken statt Malen mit SAM (Segment Anything) – fehlende bzw. zu viel erkannte Teile ergänzen/abziehen.
    - Werkzeuge „gehört dazu“ / „gehört nicht dazu“ werden Klickpunkte (statt GrabCut-Pinsel), Anzeige als grüne bzw.
      rote Punkte in der Vorschau (gleiche Overlay-Logik wie die Striche), Rückgängig/Löschen wie bisher.
    - rembg mit Modell `sam`: `rembg i -m sam -x '{"sam_prompt":[{"type":"point","data":[x,y],"label":1}]}' ein aus`
      (label 1 = dazu, 0 = nicht dazu; laut rembg-README nur Punkte dokumentiert, Rechteck im Code prüfen). SAM liefert nur
      das angeklickte Objekt → Maske je Klickgruppe zur Basismaske (BRIA/BiRefNet) addieren bzw. „nicht dazu“-Objekte
      abziehen; außerhalb bleibt die Basismaske (Haare). Ausschnitt um die Klicks an SAM (schneller), aufrecht wie 120.
    - Koordinaten in Pixeln des an rembg übergebenen Bildes (nach Verkleinerung/Ausschnitt umrechnen); Windows-Quoting der
      JSON-Angabe beachten (Liste an subprocess, kein Shell).
    - Lizenz SAM: Apache 2.0, gewerblich frei. Modell lädt rembg beim ersten Aufruf (Größe prüfen), CPU einige Sekunden;
      Ergebnis je Klickstand zwischenspeichern, Vorschau nach jedem Klick (ggf. mit kurzer Verzögerung, Warteanzeige).
    - Zu prüfen: Aufrufzeit je Klick (Modell jedes Mal neu laden?) – evtl. ein Klicklauf mit allen Punkten statt je Klick;
      Verhalten mit `-om` (nur Maske).
122. [Erledigt in 1.9.10] Freistellen: zwei Modelle bereichsweise kombinieren. Lasso/Rechteck um eine Stelle → nur dort mit einem anderen
    Modell (Auswahl im Dialog) neu rechnen und die Maske in diesem Bereich ersetzen, z. B. Haare von BiRefNet, Rest von
    BRIA. Mehrere Bereiche je Bild möglich, je Bereich Modell; weicher Übergang am Bereichsrand. Zwischenspeicher je
    (Modell, Bereich) wie bisher; aufrecht wie 120. Darstellung der Bereiche im Vorschaubild mit Modellname.
123. [Erledigt in 1.9.10] Freistellen: Kante für den Druck nachbearbeiten (wirkt auf die fertige Maske, nach 121/122 und vor Behalten/Entfernen):
    - „Kante verschieben“ ± px (bzw. in mm im Druck über die effektive Auflösung) – gegen hellen/dunklen Lichthof vom alten
      Hintergrund (Maske erodieren/dilatieren, weich).
    - „Kante weich“ (px) – glättet bzw. weicht die Kante auf.
    - „Farbsaum entfernen“ (Option, ändert Bildpixel!): Randpixel im halbtransparenten Saum bekommen die Farbe des Motivs
      aus dem Inneren statt der des alten Hintergrunds (Farbe nach außen wachsen lassen wie `bleed._grow_colors`); nur im
      Saum, CMYK/RGB im Farbraum des Bildes. Hinweis im Dialog, dass hier Pixel geändert werden.
    - Vorschau mit Ansicht „Ergebnis“ auf wählbarem Hintergrund (Schachbrett / Weiß / Schwarz / Farbe), damit Lichthöfe
      sichtbar werden.
124. [Erledigt in 1.9.10] GrabCut entfernen: Abschnitt „Kante nachbessern“ mit „Kante hier“ samt `refine_mask`, `GC_CODE`, `GrabCut`-Worker,
    `find_rembg_python`/`grabcut_available`, Einstellung `cutout_edge` und Hilfetexten entfernen (die Klick-Werkzeuge
    „gehört dazu/nicht dazu“ übernimmt 121; Strichbreite entfällt). Ansichten (118), Behalten/Entfernen, sichtbare Striche
    und Ausrichtung (120) bleiben. Alte gespeicherte Striche der Modi edge/fg/bg werden ignoriert.
125. [Erledigt in 1.9.10] Schneidekonturen wie Objekte behandeln: Kombination auflösen und einzelne Konturen löschen (Wunsch 29.11.2026, z. B. um
    kleine Objekte vom Schneiden auszunehmen). Nutzer: Löcher/Punzen sind meist schon über „Innere Konturen mitschneiden“
    abgedeckt. Stand 1.9.9: jede zusammenhängende Kontur ist einzeln markier- und entfernbar (Klick, Umschalt, Entf),
    Strg+K trennt Strg+L-Kombinationen, Strg+U Gruppen, Datei-Linien mit mehreren Teilpfaden je Teilpfad. Lücken:
    (a) Kontur mit inneren Konturen = eine Einheit – Strg+K bzw. „Kombination aufheben“ auf jeder PrimeView-Kontur (auch
        ohne vorheriges Strg+L) zerlegt sie in Außenkontur und einzelne Löcher; ein entferntes Loch wird nicht
        geschnitten (Form-Kontur ohne diesen Ring, Rückgängig), eine entfernte Außenkontur nimmt das Teil samt Löchern
        weg. Überfüllung richtet sich nach der verbleibenden Kontur.
    (b) Datei-Linie aus einem einzigen Teilpfad mit mehreren geschlossenen Ringen bzw. ein Datei-Objekt, das nur als Ganzes
        markiert wird: Strg+K wie bei Objekten (Teilpfade einzeln).
    (c) Bestätigt (Nutzer, 29.11.2026): Rechtsklick „Kleine Schneidekonturen markieren …“ (Fläche bzw. Breite/Höhe
        unter x mm, Vorgabe merken) – danach Entf, um alle kleinen Teile auf einmal vom Schneiden auszunehmen.
    Nicht trennbar bleiben Konturen, die beim Anlegen (Abstand) zu einer Außenlinie verschmolzen sind – dafür das kleine
    Objekt vor dem Zuweisen weglassen bzw. „Zuweisung entfernen“ auf dem Objekt.
126. [Erledigt in 1.9.10] Überfüllung je Kante statt je Objekt (Frage 29.11.2026, `MRZ_Beschriftung_Fenster`: nur der magenta Streifen bekam
    eine Überfüllung, an den Bögen des grünen Kreises weiße Blitzer). Ursache 1.9.9: der Kreis lag zu ca. 96 % innen, knapp
    an der 95-%-Regel; weiße Flächen darüber blockierten die Überfüllung. Gebaut in 1.9.10 (mit dem Bauauftrag für
    121–126 beauftragt): jedes Objekt, dessen innerer Teil auf ≥ 3 pt Länge an der Schnittlinie liegt, wird dort
    verlängert (vom inneren Teil aus); Objekte bzw. Teile außerhalb der Kontur sind Abfall und blockieren nicht; ein
    höheres Objekt, das innen sichtbar über die Linie läuft, behält sein Stück außen; Überfüllungen in der
    Stapelreihenfolge (Bilder und Vektoren gemischt). Test MRZ: 0 statt 360 weiße Pixel im Streifen, blauer Kasten nicht
    übermalt; Colandis/GCDT/REA praktisch gleich (Colandis: Chevron-Spitze bekommt jetzt Überfüllung).
127. FEHLER Objekt löschen ändert Verläufe mit Füllmethode und verliert Umlaute (29.11.2026, `Weizen.pdf`, Krombacher-Logo:
    Foto unten gelöscht → Verlauf im orangen Band rot–weiß statt rot–orange; „für“ ohne ü). Ursachen: (a)
    `corel._inline_once` setzt Formen (Transparenzgruppen) ein und übernimmt zwar die Deckkraft des Aufrufers, nicht aber
    die Füllmethode – die Verlaufs-Gruppen werden mit `/BM /Multiply` aufgerufen, setzen innen selbst `/BM /Normal`;
    (b) einfache TrueType-Schrift (Palatino, WinAnsi, nicht symbolisch) wird über die Mac-Tabelle (1,0) gelesen, dort
    steht unter Code 252 „cedilla“ statt „udieresis“. Fix getestet (Testkopie): (a) eingesetzte Grafikzustände mit
    ausdrücklich „Normal“ bekommen die Füllmethode des Aufrufers; (b) WinAnsi/MacRoman ohne Symbol-Kennung über die
    Unicode-Tabelle (3,1) wie im PDF-Standard. Ergebnis: Band nach dem Löschen pixelgleich (max. 1/255), „für“
    vollständig; Regressionen unverändert. [Erledigt in 1.9.10]

## Wünsche nach PrimeView 1.9.9, zweiter Teil (128–130 erledigt in 1.9.10)

Bestätigt (Nutzer, 29.11.2026): 1–3 auf die Liste; Copy/Paste zurückgestellt (nicht auf der Liste).

128. [Erledigt in 1.9.10, Lupe am Mauszeiger 2–8×, Umschalt schaltet um] Lupe für die Klickpunkte im Freistellen-Dialog (Wunsch 29.11.2026). Die Vorschau ist klein, Klickpunkte (121) und
    Pinsel sitzen oft ungenau. Vorschlag: bei gedrückter Taste (z. B. Umschalt+Leertaste) ein runder Ausschnitt am
    Mauszeiger, 3–4fach vergrößert aus dem KI-Bild mit 1024 px (bzw. voller Auflösung), aktuelle Maske/Ansicht darin;
    Klick setzt den Punkt genau an der Stelle. Nutzer: in der Objektauswahl auch ok, muss aber nicht (dort Trefferprüfung
    über die Objektgeometrie, Objekt unter dem Zeiger hervorgehoben).
129. [Erledigt in 1.9.10, Einstellung „bleed_grow_media“] MediaBox um die Überfüllung erweitern, wenn Schneidekonturen mit Überfüllung über den Seitenrand gehen (Wunsch
    29.11.2026). Bisher schneidet die MediaBox die Überfüllung am Rand ab (weißer Blitzer genau an der Kante). Vorschlag:
    beim Schreiben MediaBox/CropBox/BleedBox nur der betroffenen Seiten um die über den Rand ragende Überfüllung (+
    Toleranz) erweitern, TrimBox bleibt das Endformat; Koordinaten der Kontur unverändert (Box wächst nur nach außen).
    Option, Vorgabe an, Statuszeile „Seite um x mm erweitert“. Prüfen: PrintFactory Editor/Layout, CoCut, CorelDRAW
    (Platzierung nach TrimBox).
130. [Erledigt in 1.9.10 außer dem Beschnitt aus dem überstehenden Bildteil bei (b)] Zugeschnittene Fotos (Wunsch 29.11.2026; Bild mit Beschneidung/Clip, Bildrahmen):
    (a) „Bild hochrechnen“ nur für den sichtbaren Ausschnitt (+ Reserve ca. 2–3 %) – spart Rechenzeit und Dateigröße;
        neues Bild mit angepasster Platzierungsmatrix im Seiteninhalt, verdeckter Teil danach weg; Häkchen „nur sichtbaren
        Ausschnitt“, Vorgabe an, Strg+Z.
    (b) Option, den Ausschnitt als neues Endformat zu übernehmen (TrimBox bzw. Seite = sichtbarer Bildrahmen, auf Wunsch
        mit Beschnitt aus dem überstehenden Bildteil); auch als Rechtsklick „Seite auf Bildausschnitt zuschneiden“.
    (c) „Farbe anpassen“ (und Freistellen/Körnung) zeigt in Vorschau und Histogramm nur den zugeschnittenen Bereich.

## Wünsche nach PrimeView 1.9.10 (131–150; 131–133, 136, 139, 141–145, 147 erledigt in 1.9.11; 134, 135, 138, 140, 146 in 1.9.12; 149 in 1.10.0; 137, 150 in 1.10.1; 148 offen)

Liste des Nutzers vom 29.11.2026 (Punkte 1–18), zunächst zur Planung; Antworten 03.12.2026: (1) ja, Freistellen-Dialog;
(5) Raster für Klarfolie; (8) Beschnitt behalten, über Trim/Media ein-/ausblenden; (16) alle drei Varianten; (7) Umbenennung
in „Bild bearbeiten …“ ok; (18) Vorrang farbige Grafiken. Bauauftrag 03.12.2026: „Du kannst 1.9.11 mit 14 (Bugfix), dazu
1, 2, 3, 6, 9, 11, 12, 13, 15, 17 bauen.“ Vorgeschlagene Reihenfolge: 1.9.11 wie beauftragt, 1.9.12 = 134, 135, 138, 140,
146; 1.10.0 = 137; 1.11.x = 148 (Stufe 1 VTracer, danach Knoteneditor).

131. [Erledigt in 1.9.11] Freistellen: bei der Rechteckauswahl generell keine Lupe (bei Klickpunkten, Pinsel, Lasso bleibt sie).
132. [Erledigt in 1.9.11] Lupe in „Farbe anpassen“ (Vorschau vorher/nachher und Druckgrößen-Ansicht der Körnung), nur Anzeige.
133. [Erledigt in 1.9.11] „Bild freistellen“ und „Bild hochrechnen“ zeigen nur den zugeschnittenen (sichtbaren) Bildteil.
134. [Erledigt in 1.9.12] Erweiterte MediaBox (129) in PrimeView anzeigen: Erweiterung schon in der Anzeigekopie, Boxen von dort lesen –
     „Media“ zeigt die Überfüllung samt Endformatlinie.
135. [Erledigt in 1.9.12] Schaltfläche in der Werkzeugleiste: Untergrund der Seite Weiß / Grau / transparentes Raster (Schachbrett, Seite
     transparent gerendert – weiße Objekte und Weiß-Flächen sichtbar, für Klarfolie).
136. [Erledigt in 1.9.11] Körnung: Übersicht zur Bereichsauswahl so anordnen, dass das ganze Bild zu sehen ist.
137. [Erledigt in 1.10.1] Kopierstempel: „Farbe anpassen“ wird „Bild bearbeiten …“ mit Reiter „Retusche“ (Alt+Klick Quelle, malen mit Lupe;
     nicht zerstörend, Striche in den Anpassungswerten, Retusche vor der Farbanpassung, reines numpy).
138. [Erledigt in 1.9.12] „Zuschneiden und skalieren“: negativer Rand – der Überstand bleibt als Beschnitt (TrimBox = Endformat, MediaBox
     größer), sichtbar über Trim/Media.
139. [Erledigt in 1.9.11] Markiertes Objekt abwählen per Klick auf die graue Fläche neben der Seite und in die Miniaturleiste
     (Mauszeiger außerhalb des Fensters wird bewusst nicht ausgewertet).
140. [Erledigt in 1.9.12] Markierte Kontur selbst als Schneidekontur übernehmen – zusätzliche Form im Dialog „Schneidekontur“ („Linie
     übernehmen“: Kontur wird PrimeView-Schneidekontur (CutPath) und aus dem Druck genommen).
141. [Erledigt in 1.9.11] Menü „Datei“: Eintrag „Einfügen …“.
142. [Erledigt in 1.9.11] Doppelklick auf die Lupen-Schaltfläche: Seite einpassen.
143. [Erledigt in 1.9.11] JPXDecode-Bilder (JPEG 2000) freistellen, Farbe anpassen, hochrechnen, Überfüllung (Lesen über Pillow/
     OpenJPEG, zurückgeschrieben verlustfrei; Farbraum ggf. aus dem Bildstrom).
144. [Erledigt in 1.9.11, Fix] Kombinieren/Auswahl: Umlaute als X-Kästchen (Erasmus-Kittler FFM, Myriad Pro Bold „PERSÖNLICH“) bzw.
     ganzer Text als Kästchen (aalberts, Gotham). Ursache: `corel._FontOutlines` nahm bei einfachen Type1C-/Type1-Schriften
     die interne CFF-Kodierung statt der benannten (`/WinAnsiEncoding` bzw. `/BaseEncoding`) + Differences – bei
     Teilmengen ergibt das `.notdef`. Betraf Objektauswahl, Element entfernen, Kombinieren, Spotfarbe zuordnen und
     Text in Kurven (CorelDRAW, CoCut, Editor); die Anzeige (MuPDF) war richtig.
145. [Erledigt in 1.9.11] Ansicht „Lack / Weiß / Schnittkontur“: Schneidekonturen anwählbar (markieren, bearbeiten, entfernen).
146. [Erledigt in 1.9.12] Nicht geschlossene Schnittkonturen, alle drei Bausteine: (a) Enden innerhalb einer Toleranz (z. B. 0,5 mm) schließen,
     (b) offene Teilstücke mit aufeinandertreffenden Enden zu Ringen verketten, (c) offene Linie bleibt als offene
     CutPath-Linie (ohne Überfüllung); per Rechtsklick und im Umwandeln-Dialog mit Toleranzfeld, Reste rot markiert.
147. [Erledigt in 1.9.11] Statusleiste bei markiertem Objekt: Fläche/Kontur mit Farbraum und Werten (Spotfarbe mit Name und
     Tonwert), Konturstärke, Überdrucken, Deckkraft.
148. [Erledigt in 1.11.0 (Stufe 1) und 1.12.0 (Stufe 2/3), freigegeben mit 1.14.0] Knotenbearbeitung/Vektorisierung: Stufe 1 „Bild vektorisieren …“ mit VTracer (MIT, Python-Wheels, im Build;
     Vorrang farbige Grafiken: Farbe mit Anzahl Farben, Stapelung übereinander/ausgeschnitten, Flecken, Ecken; Ergebnis
     echte Vektorobjekte, ein Rückgängig-Schritt); Stufe 2 Bézier-Knoteneditor für PrimeView-Schneidekonturen; Stufe 3
     Knotenbearbeitung beliebiger Vektorobjekte der Datei.
149. [Erledigt in 1.10.0, Fix] Spotfarben mit „weiß“ als Wortteil („RAL Winterweiss“ aus der Bibliothek IKA, Reinweiß, Signalweiß)
     wurden als weiße Druckfarbe erkannt (mint-farbene Schicht statt Lab-Werte, Ebene „Weiß“). Gemeldet 03.12.2026.
     Fix: `outline.finish_kind` verlangt Weiß/White bzw. Lack/Gloss … als eigenes Wort (Wortliste, CamelCase getrennt).
150. [Erledigt in 1.10.1, Fix] Schneidekontur-Namen ebenso: „RAL 5007 Brillantblau“ (rill), „Nutmeg“ (nut) galten als Kontur.
     `outline.is_cut_name`: Wortanfang, Wortende bzw. kurze Wörter nur ganz. Beauftragt 03.12.2026 mit 137 („baue die
     Version mit dem Kopierstempel inklusive dem rill Fix“). ProofView hat vermutlich dieselbe Namenserkennung (offen).

## Wünsche nach PrimeView 1.11.0 (151–153, noch nicht bauen)

Gespräch 03.12.2026 nach dem Bau von 1.11.0 („Bild vektorisieren“). Antworten des Nutzers zu 151: (1) Farbe und
Stapelposition vom OBERSTEN beteiligten Objekt (wie „Kombinieren“ in PrimeView); (2) Häkchen „Ausgangsobjekte
behalten“; (3) auch für PrimeView-Schneidekonturen (CutPath). Version offen – Vorschlag 1.11.1 auf 1.11.0 nach dem
Windows-Test von 1.11.0.

151. [Erledigt in 1.12.0, freigegeben mit 1.14.0] Boolesche Operationen für Vektorflächen (Wunsch 03.12.2026): Untermenü „Formen“ im Rechtsklick der Objektauswahl
     (wie CorelDRAW „Formen“ / Illustrator „Pathfinder“):
     - Verschmelzen (Vereinigung aller markierten Flächen, keine inneren Überlappungen),
     - Zuschneiden (die oberen Objekte schneiden ihre Form aus dem untersten heraus),
     - Schnittmenge (nur die gemeinsame Überlappung als neues Objekt),
     - Ausschließen (Überlappungen werden zu Löchern),
     - Vorne minus hinten / Hinten minus vorne,
     - Aufteilen (jede Überlappung ein eigenes Stück in der Farbe des dort oben liegenden Objekts – passt zum
       Vektorisieren: gestapelte Flächen → aneinanderstoßende Einzelteile, z. B. zum Plotten je Farbe).
     Umsetzung: Geometrie über shapely (`objsel`-Geometrie bzw. `geom_from_ops`), Ergebnis über `objsel.geom_ops` mit
     Bézier-Fit zurück in PDF-Pfade (Form auf ca. 0,05 pt genau, Knoten neu verteilt); neue Seitenfassung wie
     „Kombinieren“ (`fitpage`-Plan mit delete/after), ein Rückgängig-Schritt, Text der Seite danach in Kurven.
     Farbe/Farbraum/Überdrucken/Deckkraft des obersten Objekts (CMYK bleibt CMYK, Spotfarbe bleibt). Häkchen
     „Ausgangsobjekte behalten“ (Zuschneiden, Schnittmenge, ggf. weitere; Einstellung merken). Reine Konturen zählen mit
     ihrer Fläche samt Linienbreite; bei Fläche+Kontur entfällt die Kontur am Ergebnis; Bilder und Verläufe nicht
     (Hinweis). Auch für PrimeView-Schneidekonturen (Form-Konturen/`sel_shape`, Zuweisungen; Verschmelzen gibt es dort
     schon per Strg+L) – z. B. Kontur mit einer anderen zuschneiden, Schnittmenge.

152. [Erledigt in 1.12.0, freigegeben mit 1.14.0; Bezug zuletzt angeklicktes Objekt bzw. angezeigte Seite, Verteilen,
     Tasten wie CorelDRAW] Ausrichten (Wunsch 03.12.2026): markierte Objekte ausrichten – links / horizontal zentriert / rechts, oben /
     vertikal zentriert / unten; Bezug „an Auswahl“ (Hüllrechteck der Auswahl bzw. wie CorelDRAW am zuletzt/als Ziel
     gewählten Objekt – zu klären) und „an Seite“ (angezeigte Seite bzw. Endformat/TrimBox – zu klären). Umsetzung als
     Verschiebung je Objekt/Gruppe (`cm` vor dem Objekt in einer neuen Seitenfassung, ein Rückgängig-Schritt); Gruppen
     bewegen sich als Ganzes. Offen: Verteilen (gleiche Abstände) dazu? Tastenkürzel wie CorelDRAW (L/R/T/B/C/E, P = an
     Seite zentrieren)?

153. [Erledigt in 1.12.0, freigegeben mit 1.14.0] Anordnen (Wunsch 03.12.2026): Stapelreihenfolge der markierten Objekte ändern – „Eine Ebene nach vorne“,
     „Eine Ebene nach hinten“, „Nach ganz vorne (auf der Seite)“, „Nach ganz hinten (auf der Seite)“ (wie CorelDRAW
     Strg+Bild↑/Bild↓, Umschalt+Bild↑/Bild↓). Umsetzung: Befehlsblöcke der Objekte im aufbereiteten Seiteninhalt
     verschieben, jeweils mit eigenem Grafikzustand (q/Q, Farbe, CTM, Clip, ExtGState) neu geklammert; Objektnummern über
     einen Plan umrechnen (Zuweisungen, Gruppen bleiben); ein Rückgängig-Schritt. Zu beachten: Objekte innerhalb eines
     Clips/einer Transparenzgruppe nur innerhalb dieses Bereichs bzw. mit eigenem Clip verschieben.

## Wünsche nach PrimeView 1.12.0 (154–162; 154–160 und 162 erledigt in 1.13.0; 161 zurückgestellt)

Liste des Nutzers vom 03.12.2026, Antworten am selben Abend; Bauauftrag „Du kannst gleich alles ohne 5 in 1.13.0 bauen“.

154. Fangfunktion für Punkte und Objekte: Knoten, Objektmitten, Kantenmitten, Objektkanten, Seite (Ecken, Kantenmitten,
     Mitte); Marke mit Beschriftung; Schalter „Fang“ (Alt+Y), Alt hält ihn beim Ziehen aus. Gilt für Verschieben,
     Skalieren, Zeichnen und Knoteneditor (`snap.py`).
155. Objekte verschieben/skalieren/drehen, auch über Koordinaten: Griffe wie CorelDRAW (Klick auf die Auswahl schaltet
     auf Drehen), Leiste wie beim Beschneiden (X, Y, B, H, Drehen, Bezugspunkt, Proportional, Linien mitskalieren –
     Vorgabe an, Nutzer). Umsetzung: `vecedit.transform` (Matrix statt Verschiebung im Block).
156. Farbquadrat in der Statusleiste vor Füll-/Konturfarbe.
157. Kopieren/Einfügen innerhalb von PrimeView: ohne Zuweisungen, an derselben Stelle, interne Zwischenablage (Nutzer);
     Strg+D mit Objektauswahl = an Ort und Stelle duplizieren.
158. Knotenmodus: Klick ins Leere hebt die Knotenmarkierung auf, nächster Klick ins Leere übernimmt; Klick neben die Seite
     übernimmt immer (zweistufig, vom Nutzer bestätigt).
159. Ecken abrunden mit Abfrage des Radius – auch Kerbe und Fase, auch ohne Knotenmodus für ganze Objekte (Nutzer).
160. Rechteck/Ellipse zeichnen, auch numerisch (F6/F7), Farbe in der Leiste (keine/CMYK/Spotfarbe), Konturbreite,
     „Als Schneidekontur“ (Nutzer: passt).
161. Umbenennung in „PrimeWork“ – zurückgestellt (Empfehlung: PrimeView behalten, allenfalls zu 2.0 neu überlegen).
162. Pfeiltasten verschieben markierte Objekte statt der Seite, Schrittweite einstellbar (Leiste „Schritt“, Vorgabe
     0,1 mm, Umschalt ×10, Strg ×0,1), geschrieben nach kurzer Pause als ein Rückgängig-Schritt.

## Wünsche nach PrimeView 1.13.0 (163–168 erledigt in 1.13.1)

Liste des Nutzers vom 03.12.2026, Antworten am 04.12.2026; Bauauftrag „Du kannst bauen“.

163. Schaltflächen Drucken/Einfügen/Löschen aus der Werkzeugleiste ganz entfernen (Kurzbefehle und Menüs bleiben); im
     Rechtsklickmenü der Objekte „Element entfernen“ → „Löschen“ (Nutzer).
164. Doppelklick auf „Rechteck zeichnen“: Rechteck im Seitenformat, nur aktuelle Seite (Nutzer), danach markiert.
165. „Spotfarbe zuordnen“ → „Farbe zuordnen“: Spotfarbe (wie bisher), CMYK, RGB und Graustufen (Nutzer) mit numerischer
     Eingabe; vorbelegt mit der Objektfarbe, Übernahme beim Wechsel der Farbart, RGB-Hinweis. Umsetzung: `device` in
     `objsel.recolor_page` (k/rg/g ohne Separation).
166. Bezugspunkt über die 9 Punkte im Auswahl- bzw. Beschneiden-Rahmen statt Auswahlliste: Klick = Bezugspunkt, Ziehen =
     skalieren/verschieben; gespeichert (`xf_anchor`, `crop_anchor`).
167. Lupe der Werkzeugleiste im Knotenmodus, ohne ihn zu beenden (Esc schaltet zuerst die Lupe ab).
168. Knoteneditor: „An Knoten trennen“, „Endknoten mit Linie verbinden“, „Kombination aufheben und übernehmen“ (Löcher
     bleiben bei ihrer Außenform, Teile gruppiert; Schneidekonturen je Teil eine eigene Kontur). Umsetzung:
     `vecedit.group_subpaths`/`uncombine_object`.

## Wünsche nach PrimeView 1.13.1 (169–175 erledigt in 1.13.2)

Liste des Nutzers vom 04.12.2026 (Screenshots „2“ mit Teil-Auswahl und Dialog „Farbe zuordnen“), Antworten am selben Tag;
Bauauftrag „Ok, du kannst mit allen neuen Punkten bauen.“

169. Seitenformat in der Statusleiste nach links verschieben, damit es sich der markierten Seite besser zuordnen lässt
     (die Anzeige gibt es schon; nur Statusleiste, nicht unter den Miniaturen – Nutzer).
170. FEHLER: Teile einer aufgehobenen Kombination (Strg+K, nur Auswahl) bewegen beim Verschieben/Skalieren/Drehen und mit
     den Pfeiltasten das ganze Objekt (`vecedit.transform` arbeitet auf `objsel.base_index`). Fix: sind nur Teile markiert,
     werden sie vorher als eigene Objekte herausgelöst (wie „Kombination aufheben und übernehmen“, `uncombine_object`),
     zusammen ein Rückgängig-Schritt; Ausrichten, Anordnen, Ecken und Kopieren ebenso prüfen.
171. Objekte sperren wie in CorelDRAW (Nutzer): Rechtsklick „Objekt sperren“ / „Sperre aufheben“, auf der Seite „Alle Sperren
     aufheben“; gesperrte Objekte bleiben wählbar (Schloss-Griffe, im Menü nur „Sperre aufheben“), lassen sich aber nicht
     verschieben, ändern oder löschen; Alt+Klick wählt das Objekt darunter. Nur in PrimeView (wie Gruppen), Objektnummern
     über den Plan umrechnen; auch für Schneidekonturen.
172. Messwerkzeug wie in ProofView, nur das Messrechteck (Nutzer): Schaltfläche in der Werkzeugleiste und
     Strg+Umschalt+Ziehen; Breite oben, Höhe rechts, Diagonale in mm; Fang über `snap.py` (Alt = frei); Anfasser zum
     Nachjustieren; Esc blendet aus.
173. FEHLER Farbvorschau in „Farbe zuordnen“: CMYK 100/20/40/0 als Mint statt Petrol – Feld und Übernahme beim Wechsel der
     Farbart über dasselbe CMYK-Profil wie die Seitenanzeige (ohne ISO Coated v2 der MuPDF-Standard, Profil im Hinweis).
174. Frei verschiebbarer Drehpunkt (Wunsch 04.12.2026). Stand 1.13.1: im Drehmodus lässt sich der Drehpunkt ziehen, er
     springt aber bei neuer Auswahl bzw. Klick auf einen Bezugspunkt zurück. Vorschlag: Drehpunkt überall auf der Seite
     (auch außerhalb der Auswahl) mit Fang, bleibt bis zum Zurücksetzen (Doppelklick = zurück auf den Bezugspunkt), im
     Drehmodus X/Y des Drehpunkts in der Leiste, gilt auch für das Feld „Drehen“ der Leiste.
175. Drehwinkel je Objekt merken, Feld „Drehen“ nicht auf 0 zurücksetzen (Wunsch 04.12.2026). Vorschlag: Bilder, Text und
     Formen mit eigener Matrix – Winkel aus der Platzierung lesen (gilt auch für Objekte, die schon gedreht in der Datei
     stehen); Pfade – Winkel aus PrimeView-Drehungen in einer Liste je Seite (wie Gruppen, nur in PrimeView, über den Plan
     umgerechnet, mit Rückgängig; vorher gedrehte Pfade der Datei beginnen bei 0°). Das Feld zeigt den Gesamtwinkel, eine
     Eingabe dreht auf diesen Winkel (Differenz); mehrere Objekte mit verschiedenen Winkeln: Feld leer. Optional „Drehung
     zurücksetzen“ (auf 0°) im Rechtsklickmenü.

## Wünsche nach PrimeView 1.13.2 (176 erledigt in 1.13.3)

176. Fang beim Verschieben an der Objektkontur statt am Auswahlrahmen (Wunsch 04.12.2026, Screenshot: schräges Objekt,
     Oberkante des Auswahlrahmens rastete an der Kante des Buchstabens ein, die Kontur lag daneben). Stand 1.13.2: beim
     Verschieben dienen die 9 Punkte des Auswahlrahmens als Fangpunkte (`canvas._xf_move`, `snap_many`). Vorschlag:
     Fangpunkte = Knoten (Eckpunkte) der Umrisse der verschobenen Objekte plus Objektmitte, einmal beim Start des Ziehens
     berechnet (`snap._corners`, bei sehr vielen Knoten ausgedünnt); sie rasten an Knoten, Mitten und Kanten der anderen
     Objekte und an der Seite ein (Punkte vor Kanten, Marke zeigt den Knoten). Zusätzlich umgekehrt: Kanten der
     verschobenen Objekte an Knoten der anderen. Rahmenpunkte nur noch als Rückfall (Bilder ohne Umriss) bzw. abschaltbar.
     Geklärt (Nutzer, 04.12.2026): auch beim Skalieren (Knoten nächst dem Griff rastet ein); Pfeiltasten ohne Fang.
     Bauauftrag „Du kannst das gleich einbauen.“

## Wünsche nach PrimeView 1.13.3 (177–188 erledigt in 1.14.0)

Liste des Nutzers vom 04.12.2026, Antworten am selben Tag. Schnittkonturen per Auswahlrechteck: bleibt wie es ist
(Rahmen wählt Konturen, sobald eine Kontur markiert ist – seit 1.8.41).

177. Leere Seite einfügen: Rechtsklick in der Miniaturleiste › „Leere Seite einfügen“ – Größe der markierten Seite (mit
     Trim-/BleedBox), direkt dahinter; bei mehreren markierten hinter die letzte mit deren Größe; neue Seite markiert,
     Strg+Z.
178. Ausschneiden mit Strg+X: Kopieren + Löschen in einem Rückgängig-Schritt, Einfügen mit Strg+V; gesperrte Objekte bleiben.
179. Kontur in Fläche umwandeln (Linie → gefülltes Band in der Linienfarbe, wie „Linien in Objekte“, Strg+Umschalt+Q) –
     Nutzer wählte (b). Dazu (Nutzer): Flächen einen Umriss mit definierter Linienstärke zuweisen bzw. ändern/entfernen –
     Rechtsklick „Umriss …“: Linienstärke in mm, Farbe (Spotfarbe/CMYK/RGB/Graustufen wie „Farbe zuordnen“), Ecken
     (spitz/rund/abgeschrägt), Linienenden; Fläche bleibt, Umriss liegt mittig auf der Kante (PDF). Zusammen mit 179
     ergibt das Umrisse außen/innen als Fläche.
180. „Farbe zuordnen“: Standardpalette unter den Eingabefeldern – CMYK wie die CorelDRAW-Standardpalette (Grundfarben,
     Mischtöne, Graustufen 10–100 % K), RGB Grundpalette; Klick übernimmt die Werte, Doppelklick übernimmt mit OK; Felder
     über das Profil wie seit 1.13.2; dazu eine Reihe „zuletzt verwendet“ (Nutzer).
181. Statuszeile: statt „Spotfarbe <Name>“ nur der komplette Farbname mit Tonwert; zu lang → ganz im Tooltip.
182. FEHLER Drehpunkt auf einer Ecke (Screenshot 04.12.2026): liegt der Drehpunkt auf dem Bezugspunkt in einer Ecke, gewinnt
     beim Klicken der Drehgriff der Ecke – der Drehpunkt lässt sich nicht wegziehen, Doppelklick führt nur zur Ecke zurück.
     Fix: Drehpunkt hat Vorrang vor Griffen an derselben Stelle; im Drehmodus auch ein Mittelpunkt als Bezugspunkt.

Knotenwerkzeuge (Frage des Nutzers 04.12.2026; „Alles bis auf Startknoten und Richtung einbauen. Du kannst sofort
starten.“):

183. Ecke schärfen: markierte Knoten einer abgerundeten Ecke → angrenzende Kanten bis zum Schnittpunkt verlängern, ein
     spitzer Eckknoten statt des Bogens; für ganze Objekte „Rundungen bis Radius x mm schärfen“.
184. Glätten / Knoten reduzieren: markierten Kurvenabschnitt (bzw. ganze Kontur) mit Toleranz in mm neu als Bézierkurven
     anpassen (Schneider-Fit wie in `cutprep`), Vorschau.
185. Knoten ausrichten: markierte Knoten waagerecht bzw. senkrecht auf eine Linie.
186. Knoten zusammenführen: zwei markierte Knoten zu einem (Mitte); bei zwei offenen Enden wird verbunden.
187. Segment löschen: Stück zwischen zwei benachbarten markierten Knoten entfernen, Kontur dort offen.
188. Markierte Knoten skalieren, drehen, spiegeln (nur die markierten Knoten).
Nicht gewünscht: Startknoten/Richtung für den Plotter.

## Wünsche nach PrimeView 1.14.0 (189–194 gebaut in 1.15.0, noch nicht freigegeben)

Liste des Nutzers vom 04.12.2026 mit der Freigabe von 1.14.0; Antworten am selben Abend.

189. Kurzbefehl Knotenmodus: Strg+Doppelklick auf ein Objekt und F10 (wie das Form-Werkzeug in CorelDRAW) für die
     Auswahl (Nutzer: OK).
190. Knotenbearbeitung schneller. Testdatei des Nutzers `14-februar-valentinstag.pdf` (Canva, 15 Objekte, Objekt 0
     Fläche+Kontur mit 16 Teilpfaden/375 Knoten, insgesamt 706 Knoten). Messung (offscreen): je Mausbewegung baut
     `NodeEditor.draw` alle Knoten-Items neu (375 Items ≈ 7 ms), `hit` prüft bei jeder Bewegung alle Segmente
     (`nearest_on` ≈ 6 ms), Ziehen kopiert die ganzen Teilpfade (`deepcopy` ≈ 1 ms). Vorschlag: Knoten-/Griff-Items
     einmal anlegen und nur verschieben bzw. umfärben, Konturpfad nur neu setzen; Trefferprüfung mit Hüllrechteck-
     Vorauswahl je Segment (bzw. Raster), Segmenttest nur, wenn kein Knoten getroffen; beim Ziehen nur die bewegten Knoten
     aus dem Original übernehmen; Neuzeichnen auf Bildwiederholrate begrenzen; Hover nur neu einfärben.
191. Statusleiste: Bibliotheksname nur, wenn der Farbname ein reiner Zahlencode ist (z. B. „026 · <Bibliothek>“); bei
     Platzmangel fällt zuerst das Monitorprofil weg.
192. Kopie beim Ziehen: Rechtsklick während des Ziehens (wie CorelDRAW) und Alt beim LOSLASSEN (Touchpad); Alt beim Drücken
     bleibt „Objekt darunter“; Umschalt+Alt = Kopie und nur waagerecht/senkrecht.
193. „Befehl wiederholen“ mit Strg+R (letzter Bearbeitungsschritt mit denselben Werten auf die aktuelle Auswahl); Seite
     drehen einheitlich auf Strg+Alt+L / Strg+Alt+R; Strg+L bleibt Kombinieren.
194. Frage 04.12.2026: Wann bleibt beim Kombinieren der Umriss? Stand: `objsel.combine_page` übernimmt Farbe,
     Grafikzustand und Malbefehl des OBERSTEN beteiligten Objekts – Kontur nur, wenn das oberste eine hat (dann für alle
     Teile, mit dessen Breite); ist das oberste eine reine Kontur, verlieren die anderen ihre Füllung. Entschieden
     (Nutzer, 04.12.2026, „Bauen mit 6 (a)“): Ziel ist das zuletzt angeklickte Objekt (Farbe, Umriss, Stapelposition),
     ohne Klick (Rahmen) wie bisher das oberste.
     Bauauftrag 189–194 am 04.12.2026 → `PrimeView_1.15.0.zip`. Nachtrag zu 190 (Rückmeldung 04.12.2026: Neuaufbau nach
     Verschieben/Kopieren dauert lange, auch bei einfachen Objekten): Ursache war der Umfang der Seite, nicht die
     Knotenzahl – aufbereitete Seite zwischengespeichert, Objekte der neuen Fassung vorgemerkt, Kopie beim Ziehen in einem
     Durchgang, Objektsuche mit verzögerter Farbauswertung; Valentinstag: Verschieben 1,55 → 0,3 s, Kopie 3,6 → 0,6 s.

## Wünsche nach PrimeView 1.15.0 (195–198 gebaut in 1.15.1, 199 gestrichen, 200/201 in 1.15.0; noch nicht freigegeben)

Liste des Nutzers vom 04.12.2026 nach der Frage, wie sich Farbe/Füllung/Umriss neu gezeichneter Rechtecke/Ellipsen
beeinflussen lassen (Stand 1.15.0: Zeichenleiste mit Fläche/Kontur „Keine / CMYK … / Spotfarbe …“, Konturbreite, Radius,
„Als Schneidekontur“; nachträglich über „Farbe zuordnen …“, „Umriss …“, Ecken).

195. [Gebaut in 1.15.1] Zeichenleiste (Rechteck/Ellipse), Fläche und Kontur: zusätzlich RGB (und wie in „Farbe zuordnen“ Graustufen) sowie die
     Paletten mit „Zuletzt verwendet“ (180). Vorschlag: statt des Menüs „Keine / CMYK … / Spotfarbe …“ derselbe Dialog wie
     „Farbe zuordnen“ (`SpotPickDialog` mit modes, Palette, `color_recent`, Vorschau über das Profil) plus „Keine“; Feld
     in der Leiste mit Farbquadrat und Kurztext; `settings.draw_fill`/`draw_stroke` um ["rgb", …]/["gray", …] erweitern,
     `vecedit.append_shape`/`_color_ops` für rg/g. „Zuletzt verwendet“ gemeinsam mit „Farbe zuordnen“ und „Umriss“.
196. [Gebaut in 1.15.1: Werkzeug bleibt, Form markiert, Rechtsklick/Strg+R/Strg+C/Entf wirken, nächste Form hebt auf] Neu gezeichnete Form markieren: nach dem Zeichnen (Ziehen, „Erzeugen“, Doppelklick = Seitenformat) ist die neue Form
     in der Objektauswahl markiert, damit Farbe/Umriss/Ecken gleich per Rechtsklick bzw. Strg+R gehen. Zu klären: Werkzeug
     bleibt „Rechteck/Ellipse“ (nächste Form direkt zeichnen, Markierung sichtbar, Rechtsklick wirkt auf sie) oder Wechsel
     zu „Objekte auswählen“ wie CorelDRAW? Vorschlag: Werkzeug bleibt, Markierung mit Griffen; Esc bzw. V wechselt.
197. [Gebaut in 1.15.1 wie geklärt: `upscale.normalize` beim Hochrechnen/Bearbeiten/Freistellen/Vektorisieren] Bilder vereinfachen („flache Bitmaps“, Frage 04.12.2026): indizierte Bilder sowie Bilder mit Farbmaske (/Mask als
     Farbbereich), Maskenbild (/Mask als 1-Bit-Bild) oder Transparenzmaske (/SMask) in einfache Bilder umwandeln.
     Machbarkeit (Antwort 04.12.2026): ja, Bausteine aus `upscale.py`/`imgedit.py` (Lesen/Schreiben, Farbraum, ICC).
     Stufen: (a) Indiziert → Grundfarbraum der Palette (RGB/CMYK/Grau/ICC, auch Palette auf Separation/DeviceN), 1/2/4/8
     Bit, verlustfrei; (b) Farbmaske und Maskenbild → Transparenzmaske (SMask), verlustfrei, Transparenz bleibt;
     (c) wirklich flach ohne Transparenz: auf Papierweiß verrechnen (richtig nur, wenn darunter nichts liegt) oder mit dem
     Untergrund verrechnen (Seite unter dem Bild in der Bildauflösung und im Farbraum des Bildes rendern, MuPDF kann CMYK;
     Spotfarben/Weiß/Lack darunter gingen dabei in CMYK auf) – Ergebnis Flate (JPEG-Quellen werden größer), Bildrahmen
     bleibt. Nebeneffekt: solche Bilder lassen sich danach hochrechnen, freistellen, bearbeiten und vektorisieren (bisher
     „Farbpalette (indiziert)“ bzw. „Bild mit Maskenbild“ abgelehnt). Offene Fragen an den Nutzer: Anlass (RIP-Problem,
     Bearbeiten in PrimeView)? Nur (a)+(b) oder auch (c), und dann auf Weiß oder mit Untergrund? Automatisch bei
     Übergabe/Speichern (Option) oder per Rechtsklick „Bild vereinfachen …“ je Bild bzw. für alle Bilder der markierten
     Seiten? 1-Bit-Bildmasken (/ImageMask, gefärbte Schablone) einbeziehen?
     Geklärt (Nutzer, 04.12.2026): Zweck nur, solche Bilder bei Bedarf freistellen bzw. hochrechnen zu können. Damit
     reichen (a) + (b); (c) entfällt, ebenso eine Option bei Übergabe/Speichern. Vorschlag: kein eigener Befehl –
     „Bild hochrechnen“, „Bild freistellen“ (und „Bild bearbeiten“, „Bild vektorisieren“) nehmen solche Bilder an und
     wandeln sie beim Schreiben um: indiziert → Grundfarbraum, Farbmaske/Maskenbild → SMask (beim Freistellen als
     Ausgangsmaske, beim Hochrechnen mit hochgerechnet). 1-Bit-Schablonen (/ImageMask) nicht (keine Bildfarben; dafür
     gibt es Vektorisieren). Bilder, die nicht bearbeitet werden, bleiben unverändert.
198. [Gebaut in 1.15.1, neues Modul `props.py`, Alt+Enter] Rechtsklick in der Miniaturleiste „Eigenschaften …“ (Wunsch 04.12.2026): alle relevanten Angaben aus der
     Ursprungsdatei. Vorschlag, gegliedert: Datei (Name, Pfad, Größe, PDF-Version, Seitenzahl, verschlüsselt/Rechte,
     Erzeuger/Producer, Titel/Autor, erstellt/geändert, PDF/X bzw. PDF/A laut XMP, Output Intent mit Profilname);
     Seite (Media/Crop/Trim/Bleed/ArtBox in mm, Drehung, UserUnit); Farben (Farbräume samt ICC-Profilbeschreibung,
     Spotfarben mit Alternativfarbe, Überdrucken, Transparenz/Füllmethoden); Schriften (Name, Art, eingebettet/Teilmenge –
     wie `corel.font_report`); Bilder (Anzahl, je Bild Pixel, Farbraum, Bit, Kompression, effektive ppi, Maske/Transparenz,
     indiziert); Ebenen (OCG, ein/aus), Anmerkungen/Formularfelder, Schneidekonturen/Weiß/Lack; Objekte (Anzahl
     Flächen/Konturen/Texte). Bei mehreren markierten Seiten je Seite bzw. zusammengefasst; „Kopieren“ als Text.
199. [Gestrichen vom Nutzer 04.12.2026: „Auswahl speichern“ reicht] Rechtsklick in der Miniaturleiste „Diese Seite speichern …“ bzw. „Markierte Seiten speichern …“ (Wunsch 04.12.2026).
     Stand: gibt es schon als „Auswahl speichern …“ (Strg+E, `save_selection`) im selben Menü. Vorschlag: nur umbenennen –
     Text je nach Anzahl „Diese Seite speichern …“ / „Markierte Seiten speichern (n) …“, Strg+E bleibt.
200. [Gebaut in 1.15.0, noch nicht freigegeben] FEHLER Weiß nicht ausgespart (04.12.2026, `Weiß_cut.pdf`, Kreis blau – Ring weiß – Kreis grün mit weißer Figur;
     Frage zu CorelDRAW, Screenshot mit „An CoCut übergeben“). Ursache: Die Datei hat ihre Farben in ICC-basiertem RGB
     (`/ICCBased`, N 3); `cutprep._is_white` erkennt Weiß nur in DeviceGray/-RGB/-CMYK → weder der weiße Ring
     (Kontur 4,5 pt, nach „Linien in Objekte“ Fläche) noch die weiße Figur wurden ausgespart; gilt für CorelDRAW, CoCut,
     Editor und Schnittvorschau. Fix (getestet an einer Kopie): ICC-Farbräume nach Kanalzahl wie Grau/RGB/CMYK behandeln
     (CalRGB/CalGray ebenso). Dazu: Teile eines von Weiß zerteilten Objekts, die ganz verdeckt sind (inneres Stück des
     blauen Kreises unter dem grünen), mit „verdeckte entfernen“ weglassen – sonst doppelter Schnitt am grünen Kreis.
     Ergebnis: blauer Ring (2 Teilpfade) + grüne Fläche mit ausgesparter Figur, 5 → 2 Objekte; übrige Testdateien
     unverändert (Inhaltsströme gleich).
201. [Gebaut in 1.15.0, noch nicht freigegeben; dazu: unbenutzte Einträge beim Schreiben jeder Seitenfassung entfernt – `Weiß_cut.pdf` 356 → 7 KB] FEHLER Kopieren/Einfügen vervielfacht die Ressourcen (gefunden 04.12.2026 an `Weiß_cut.pdf`: 5 Objekte, aber 257
     ExtGState-, 193 Farbraum- und 64 Properties-Einträge, 647 PDF-Objekte, 348 KB; benutzt werden 6). Ursache:
     `vecedit.copy_objects` übernimmt das ganze Ressourcenverzeichnis der Seite in die Zwischenablage
     (`remove_unreferenced_resources` räumt es nicht auf), `paste_objects` hängt alles mit neuem Präfix an
     (`PVp0_PVp1_…`) – jede Kopie verdoppelt die Ressourcen. Betrifft Strg+C/V, Strg+D, Strg+X/V und ab 1.15.0 die Kopie
     beim Ziehen und Strg+R (Wiederholen mit Kopie wächst exponentiell). Vorschlag: in der Zwischenablage nur die Namen
     übernehmen, die die kopierten Befehle benutzen (auch in Formen/Mustern), beim Einfügen gleiche Objekte wiederverwenden
     statt neu zu benennen, beim Schreiben einer Seitenfassung unbenutzte Einträge entfernen.

## Wünsche nach PrimeView 1.15.1 (202–204 gebaut in 1.15.2, noch nicht freigegeben)

Liste des Nutzers vom 04.12.2026 (dort als 199–201 nummeriert; 199–201 sind schon vergeben, daher 202–204).

202. [Gebaut in 1.15.2 als dritte Stellung „Alles“ (Nutzer); Miniaturen zeigen ebenfalls alles] Ansicht mit allen Elementen, auch außerhalb der Seite (wie die Arbeitsfläche in CorelDRAW). Vorschlag: dritte
     Stellung der Schaltfläche Trim/Media: „Alles“ – angezeigt wird das Rechteck aus MediaBox und den Hüllrechtecken
     aller Objekte (aus `objsel`, Geometrie ohne Seitenbegrenzung) plus kleinem Rand. Umsetzung über die erweiterte
     MediaBox der Anzeigekopie (wie 1.9.12/Punkt 134, `objsel.set_box_override`), Datei/Speichern/Druck/Übergaben
     unverändert. Bereich außerhalb der Seite abgedunkelt bzw. Raster, Linien für MediaBox (dünn) und TrimBox
     (Endformat). Objekte außerhalb lassen sich markieren, verschieben, löschen (findet z. B. Canva-Reste neben der
     Seite); X/Y in der Leiste bleiben auf die Seite bezogen. Miniaturen bleiben auf der Seite. Statuszeile „n Objekt(e)
     ganz bzw. teilweise außerhalb der Seite“. Offen: Schaltflächen-Stellung oder eigener Schalter; Taste?
203. [Gebaut in 1.15.2: Raster ja, keine Gruppierung (Nutzer)] Kopieren in Reihe („Schritt und Wiederholen“ wie CorelDRAW Strg+Umschalt+D): Dialog mit Waagerecht und Senkrecht
     je Anzahl Kopien, Art „Abstand zwischen den Objekten“ oder „Versatz (Mitte zu Mitte)“ in mm, Richtung
     (rechts/links bzw. unten/oben); beide Richtungen zugleich = Raster (Zeilen × Spalten). Vorschau als gestrichelte
     Umrisse auf der Seite, solange der Dialog offen ist. Umsetzung in EINEM Durchgang: Blöcke der markierten Objekte
     einmal kopieren (`copy_objects`), je Kopie mit `q 1 0 0 1 dx dy cm … Q` versetzt in einen Inhalt schreiben und
     einmal einfügen – ein Seitendurchlauf statt einer Kopie nach der anderen (auch bei 100 Kopien schnell); Abstand
     über das Hüllrechteck der Auswahl in Anzeige-Koordinaten (Drehung der Seite beachtet); ein Rückgängig-Schritt;
     danach Original + Kopien markiert; Strg+R wiederholt mit denselben Werten. Gruppen werden als Gruppen kopiert.
     Offen: Raster gleich mit anbieten? Kopien mit dem Original gruppieren?
204. [Stufe 1 gebaut in 1.15.2 (Nutzer: nur Stufe 1), F8, Modul `objmgr.py`] Objektmanager: Übersicht aller Objekte der Seite. Vorschlag: andockbares Fenster rechts (ein-/ausblendbar, Taste),
     Liste in Stapelreihenfolge (oben = vorne wie CorelDRAW): Art (Fläche, Kontur, Fläche+Kontur, Bild mit Pixeln,
     Verlauf, Text), Farbfelder Fläche/Kontur mit Farbname (Spotfarbe/CMYK/RGB), Größe in mm, Kennzeichen gesperrt,
     außerhalb der Seite, Schneidekontur; Gruppen und Wörter als aufklappbare Knoten (`groups.py`); eigene Knoten für
     PrimeView-Schneidekonturen, Weiß, Lack. Auswahl synchron mit der Seite (Klick, Strg/Umschalt), Rechtsklick = das
     bekannte Objektmenü, Doppelklick = Knoten bearbeiten. Stufe 2: Reihenfolge per Ziehen ändern (über `vecedit`
     Anordnen), Objekt vorübergehend ausblenden (nur Ansicht), eigene Namen (nur in PrimeView), Filter (nur Bilder,
     nur Spotfarbe x). Bei vielen Objekten (Canva: tausende) als Modell/QTreeView, Aktualisierung nach jeder Änderung.
     Offen: Stufe 1 allein oder gleich mit Stufe 2?
205. [Gebaut in 1.15.2] Kopien außerhalb der Seite mit weitergeben (Rückmeldung 05.12.2026, Screenshot `Weiß_cut.pdf`
     mit Raster aus „Kopieren in Reihe“ neben der Seite: „Es wird nur die Ursprungsdatei weitergegeben. Ich möchte aber,
     dass die komplette Rasterkopie übergeben wird.“). Umsetzung: Befehl „Seite auf alle Objekte erweitern“ (Rechtsklick
     Miniaturleiste/Seite) – neue Seite = MediaBox ∪ Hüllrechteck aller sichtbaren Objekte über `fitpage` mit festem
     Rahmen (nicht skaliert, nichts abgeschnitten, Ursprung wieder 0/0, TrimBox = neues Format, Strg+Z); in der Ansicht
     „Alles“ fragt PrimeView vor Speichern/Übergaben (CorelDRAW, CoCut, Editor/Layout, ProofView, Auswahl speichern),
     ob vorher erweitert werden soll. Test: 12er-Raster aus Weiß_cut gespeichert als 415 × 312 mm, alle Kopien enthalten.

## Wünsche nach PrimeView 1.15.2 (206–209 gebaut in 1.15.3, noch nicht freigegeben)

Liste des Nutzers vom 05.12.2026 (dort 205/206; 205 ist schon vergeben, daher 206/207).

206. [Gebaut in 1.15.3] Objektmanager ein-/ausklappen mit Pfeil wie in ProofView: in der Titelzeile des Fensters „Objekte“ ein ▸ (klappt
     nach rechts ein), danach bleibt am rechten Rand eine schmale Leiste mit ◂ zum Wiedereinblenden (wie das
     Preflight-Panel in ProofView bzw. die Seitenleiste im PMM-Analyzer 2.5.2); F8 schaltet weiter um, Zustand gemerkt.
207. [Gebaut in 1.15.3: Blocknummer und Wortlaut in der Markierung `/PVt<Wort>_<Block>_<hex>`] Objektmanager: Text kompakter – zusätzliche Ebene Text › Wort › Fläche (Buchstaben). Ein Knoten „Text“ je
     Textblock der Ursprungsdatei (BT … ET bzw. zusammenhängende Zeile), darunter die Wörter, darunter die
     Buchstaben-Flächen; Seiten mit viel Text zeigen dann je Textblock nur eine Zeile. Umsetzung: beim Umwandeln in
     Kurven zusätzlich die Blocknummer vermerken (`corel._text_to_paths`, Markierung `/PVt<Wort>` um den Block erweitern,
     `objsel` liest sie mit); ohne Blocknummer Rückfall: aufeinanderfolgende Wörter gleicher Farbe ohne andere Objekte
     dazwischen. Optional als Beschriftung der erkannte Wortlaut (über ToUnicode der Schrift), sonst „Wort (n Buchstaben)“.
208. [Gebaut in 1.15.3] Vorschlag (aus der Frage „Wo sehe ich die Kennzeichen?“, 05.12.2026): Die Kennzeichen stehen in 1.15.2 in der
     vierten Spalte ohne Überschrift ganz rechts – bei der Anfangsbreite des Fensters nur nach Rollen nach rechts zu
     sehen. Besser: Kennzeichen als kurze Symbole direkt hinter dem Objektnamen in der ersten Spalte (🔒 gesperrt,
     ◌ unsichtbar, ⇱ außerhalb/ragt über die Seite, ✂ Schneidekontur, W Weiß, L Lack, farbig wie die Kennzeichen im Menü),
     Tooltip je Zeile mit allen Angaben im Klartext, Spalte „Größe“ nach vorne, Fenster anfangs breiter (ca. 420 px).
     Vom Nutzer so bestätigt (05.12.2026).
209. [Gebaut in 1.15.3] Objektmanager: Zuweisungen am Objekt zeigen (Frage 05.12.2026: „Zugewiesene Schneidekontur ergibt einen neuen
     Punkt und ist nicht an das Objekt gekoppelt. Für Lack und Weiß kann ich gar keinen Eintrag finden.“). Stand 1.15.2:
     Kennzeichen ✂/Weiß/Lack nur, wenn das Objekt selbst in einer solchen Spotfarbe steht; Zuweisungen von PrimeView
     (`sel_rules` „c“/„w“/„g“) fehlen am Objekt, Schneidekonturen stehen nur gesammelt im Knoten „Schneidekonturen“.
     Vorschlag: (a) am Objekt Kennzeichen aus den Zuweisungen (✂ mit Abstand, W, L; Tooltip „zugewiesen über PrimeView“),
     auch für Konturen aus Farbregeln („Farben ersetzen“); (b) die zugewiesene Kontur als Unterpunkt des Objekts bzw.
     der Gruppe, für die sie angelegt wurde („Schneidekontur 2 mm“, „Weiß“, „Lack“) – Klick markiert die Kontur bzw.
     die Zuweisung, Rechtsklick bietet Bearbeiten/Entfernen; mehrere Objekte in einer Zuweisung: Unterpunkt beim obersten,
     Kennzeichen bei allen; (c) der Sammelknoten „Schneidekonturen“ bleibt nur für Konturen ohne Objekt (Form-Konturen
     Rechteck/Vieleck, umgewandelte Datei-Linien, Farbregeln ohne Objektbezug).

## Wünsche nach PrimeView 1.15.3 (210 Stufe 1 und 211–214 gebaut in 1.15.4, noch nicht freigegeben)

210. Behälter wie PowerClip in CorelDRAW, Stufe 1 (Wunsch 05.12.2026; ersetzt die Idee „Bild zuschneiden“ – Frage
     „Gibt es schon eine Funktion um Bilder auf einer Seite zuzuschneiden?“: bisher nur „Seite auf Bildausschnitt
     zuschneiden“, „Bild hochrechnen“ mit „nur sichtbaren Ausschnitt“ und Freistellen mit Rechteck/Lasso). In PDF ist
     ein Behälter ein Beschneidungspfad (W n) um den Inhalt in q … Q; der Inhalt bleibt vollständig in der Datei.
     CorelDRAW macht aus solchen Beschneidungen beim PDF-Import wieder PowerClips, PrintFactory/CoCut kennen sie.
     Stufe 1 (vom Nutzer gewählt):
     (1) „In Behälter legen“: Inhalt markieren, Behälter zuletzt anklicken (Bezug wie beim Kombinieren, 194) →
         Rechtsklick „In Behälter legen“ (Strg+Umschalt+P o. ä., Kürzel prüfen); Behälter beliebig geformt (Rechteck,
         Ellipse, Vieleck, Buchstaben in Kurven …). Füllung des Behälters hinter dem Inhalt, Kontur darüber (wie
         CorelDRAW). Ein Rückgängig-Schritt, Objektnummern über den Plan.
     (2) Behälter verschieben/skalieren/drehen: der Inhalt geht mit (Behälter + Inhalt als eine Einheit wählbar).
     (4) Inhalt einpassen: proportional einpassen, Rahmen füllen, zentrieren.
     (5) „Inhalt entnehmen“: Behälter und Inhalt wieder normale Objekte.
     (7) Bei Bildern Option „Pixel außerhalb verwerfen“: neues, kleineres Bild-XObject auf den Ausschnitt (Datei
         kleiner; wie Hochrechnen „nur sichtbaren Ausschnitt“).
     Zu beachten: Gruppen, Zuweisungen (Schneidekontur/Weiß/Lack), Überfüllung, Objektauswahl-Geometrie (schon geclippt),
     CoCut-/CorelDRAW-Aufbereitung, Ansicht „Alles“.
     Geklärt (Nutzer, 05.12.2026): zunächst EIN Bild im Behälter.
     Stufe 2 (später): (3) Inhalt bearbeiten (Strg+Klick/Doppelklick, übrige Seite abgeblendet, Esc), vorhandene
     Beschneidungen der Datei (Canva, InDesign-Bildrahmen) als Behälter erkennen und bearbeitbar machen, (6) Anzeige im
     Objektmanager (Behälter als Knoten, Inhalt darunter).
     GEBAUT in 1.15.4: Rechtsklick › Behälter › „Bild in Behälter legen“ (Strg+Alt+P – Strg+Umschalt+P ist ProofView)
     mit genau einem Bild + einer Fläche/Kontur markiert (kein Bezug „zuletzt angeklickt“ nötig); Bild mit dem Pfad
     beschnitten direkt über dem Behälter (`vecedit.clip_into`, Kennzeichen leerer Grafikzustand /PVbox im Inhalt),
     Kontur als Kopie obenauf (/PVboxS, nicht bei Schneidekonturen), alles gruppiert; „Beim Hineinlegen“ Lage behalten/
     proportional einpassen/füllen/zentrieren (settings.box_fit), „Inhalt einpassen“ (`vecedit.refit`), „Inhalt
     entnehmen“ (`vecedit.unclip`, auch nach Verschieben/Skalieren). (7) „Pixel außerhalb verwerfen“ noch NICHT gebaut.

211. Messwerkzeug: Esc beendet die Messung UND schaltet die Schaltfläche „Messen“ in der Werkzeugleiste aus (bisher
     blendet das erste Esc nur das Messrechteck aus, erst das zweite Esc schaltet das Werkzeug ab – `app._on_escape`).
     GEBAUT in 1.15.4.
212. „Bild freistellen“, Rechteckauswahl: das Bild auf diesen Bereich beschneiden und die Vorschau auf den Bereich
     vergrößern (maximal groß). Rückfrage an den Nutzer offen: echtes Beschneiden in der Datei (Bild/Bildrahmen danach
     nur noch der Rechteckbereich, Rest weg – ähnlich 210 „Pixel außerhalb verwerfen“) oder wie bisher außerhalb nur
     transparent, aber Vorschau und Rechnen nur auf dem Bereich?
     Entscheidung (Nutzer, 05.12.2026): (a) echtes Beschneiden, auch für das Lasso (auf sein Hüllrechteck, außerhalb
     transparent). GEBAUT in 1.15.4: zugeschnitten wird auf die nicht transparenten Pixel (`imgedit.mask_box`,
     `crop_placed`: Bilddaten + Maske beschnitten, jeder Aufruf des Bildes bekommt eine Matrix, Lage bleibt);
     Vorschau zeigt den Bereich maximal groß (`MaskCanvas.zoom`), Klick mit Rechteck/Lasso zeigt wieder das ganze Bild.
213. „Bild bearbeiten“ › Körnung: Übersichtsbild zur Ausschnittwahl links anordnen wie bei „Bild hochrechnen“; dafür
     die Druckgrößen-Vorschau vorher/nachher größer. GEBAUT in 1.15.4.
214. Rechtsklick › Formen › „Ausgangsobjekte behalten“: nach dem Setzen/Wegnehmen des Hakens bleibt das Menü offen,
     erst der nächste Klick (auf eine Form-Funktion bzw. daneben) schließt es (Häkchen als QWidgetAction mit Kontrollkästchen
     bzw. Menü beim Umschalten nicht schließen). GEBAUT in 1.15.4 (auch „Ausgangskonturen behalten“ bei Schneidekonturen).

## Wünsche nach PrimeView 1.15.4 (215 gebaut in 1.15.6; 216, 218, 219 gebaut in 1.15.5, 217 = 206)

215. Unsichtbarer Behälter – nur Beschneidung, wie ein PowerClip ohne Füllung und Umriss in CorelDRAW (Frage 05.12.2026:
     „Wie kann ich unsichtbare Behälter erzeugen?“). Stand 1.15.4: Formen ohne Fläche und Kontur werden beim Zeichnen
     abgelehnt (ein Pfad mit `n` ist für Objektauswahl, CorelDRAW und PrintFactory kein Objekt); Behelf: Fläche ohne
     Kontur + „Rahmen füllen“, die Fläche bleibt aber unter dem Bild in der Datei. Umriss mit Linienstärke 0 ist keine
     Lösung (`0 w` = dünnste druckbare Linie). Gewählt (Nutzer, 05.12.2026): Teile 1 und 3.
     (1) Behälter › „Beim Hineinlegen“: Option „Behälterform entfernen (nur Beschneidung)“ – der Pfad der Form wird nur
         noch zur Beschneidung des Bildes, die Form selbst entfällt (kein Objekt unter dem Bild, keine Kontur-Kopie).
         Übrig bleibt ein Objekt (Bild mit dem Umriss der Form); Markieren/Verschieben/Skalieren/Drehen wie bei jedem
         Bild, Auswahl folgt dem sichtbaren Umriss. „Inhalt einpassen“ nimmt die Form aus der Beschneidung (Pfad zwischen
         `gs /PVbox` und `W n`), „Inhalt entnehmen“ legt das Bild wieder frei (Form kommt nicht zurück).
     (3) „Farbe zuordnen“: Farbfeld (X) = Fläche entfernen (Umriss entfernen gibt es schon über „Umriss …“) – damit
         lässt sich auch eine vorhandene Form zum unsichtbaren Behälter machen.
     Nicht gewählt: (2) Zeichnen ohne Fläche und Kontur als Hilfsform nur in PrimeView.
     GEBAUT in 1.15.6: (1) Häkchen „Behälterform entfernen (nur Beschneidung)“ unter „Beim Hineinlegen“
     (settings.box_drop, `vecedit.clip_into(drop=True)`, Einpassen über `box_clip_subs`); (3) „⊠ Keine Fläche“ in
     „Farbe zuordnen“ (`vecedit.remove_fill`, B→S; reine Flächen werden übersprungen), Strg+R wiederholt.
216. [Gebaut in 1.15.5] Behälter für beliebige Objekte („Objekte in Behälter platzieren“, Wunsch 05.12.2026): das zuletzt
     angeklickte Element ist der Behälter (Fläche/Kontur), die übrigen markierten Objekte (Flächen, Konturen, Text in
     Kurven, Bilder, Verläufe, Gruppen) sind der Inhalt, Stapelreihenfolge bleibt. Geklärt (Nutzer): (a) ohne angeklickten
     Behälter (Rahmenauswahl) ist der Befehl gesperrt; (b) Schneidekontur/Weiß/Lack an Inhaltsobjekten am Behälter
     abschneiden (ergibt sich aus der beschnittenen Objektgeometrie); (c) kein Behälter im Behälter (Vorschlag, nicht
     widersprochen). „Inhalt einpassen“ nach dem Hüllrechteck aller Inhalte; „Inhalt entnehmen“ holt alle Inhalte der
     Behältergruppe heraus (auch nach Verschieben/Skalieren, wenn jeder Inhalt einen eigenen Block hat).
217. Objektleiste mit Pfeil ein-/ausblenden wie in ProofView (Wunsch 05.12.2026) – laut Nutzer der ursprünglich als 205
     geplante Punkt; ist als 206 in 1.15.3 gebaut (▸ in der Titelzeile „Objekte“, ◂-Leiste am rechten Rand, F8). Keine
     Änderung in 1.15.5; falls es unter Windows nicht wie erwartet wirkt, Rückmeldung mit Screenshot.
218. [Gebaut in 1.15.5] Umrisse: Objekte mit ausgeblendeter Farbe („Nicht drucken“ in „Farben ersetzen“) gestrichelt hellblau
     anzeigen (Nutzer), nur in „Umrisse“ und „Umrisse über der Seite“, Hinweis in der Statuszeile (`objsel.hidden_lines`,
     `set_hide_rules`). Objekte mit Deckkraft 0 nicht (Rückfrage offen geblieben).
219. [Gebaut in 1.15.5] Behälter › „Beim Hineinlegen“: Auswahl bleibt beim Umschalten offen, erst der nächste Klick schließt
     das Menü; auf Vorschlag gleich für alle Schalter in Kontextmenüs („An der Seite ausrichten“).

## Wünsche nach PrimeView 1.15.5 (220, 221 gebaut in 1.15.6, noch nicht freigegeben)

220. Weggeschnittene Objekte kennzeichnen und entfernen (Frage 05.12.2026 zu `EKS_auswahl.pdf`: „Wo kommen die vielen
     blauen Flächen her?“). Befund: InDesign CC 2014, Logo als platzierte Grafik (`/PlacedGraphic`) mit rechteckigem
     Rahmen (Beschneidung ca. 62 × 63 mm um den Kreis); InDesign schreibt den ganzen Inhalt der platzierten Datei mit –
     21 blaue (RGB 29/113/184) und 7 orange Flächen (239/125/0) liegen rechts neben dem Kreis, teils außerhalb der Seite,
     vollständig außerhalb ihrer Beschneidung (unsichtbar, nicht anklickbar, nur im Objektmanager); dazu eine schwarze
     Fläche deckungsgleich unter der grünen Kreisfläche. Gewählt (Nutzer, 05.12.2026): Teile 1 und 2.
     (1) Objektmanager: Kennzeichen für vollständig beschnittene Objekte (z. B. ⊘, Tooltip „vollständig beschnitten –
         unsichtbar“).
     (2) Rechtsklick Seite bzw. Miniaturleiste › „Weggeschnittene Objekte entfernen“ für die markierten Seiten: Objekte
         vollständig außerhalb ihrer Beschneidung; mit Option „auch vollständig verdeckte Objekte entfernen“ (z. B. die
         schwarze Fläche unter dem grünen Kreis; Prüfung mit Deckkraft/Überdrucken/Füllmethode beachten). Statuszeile
         „n Objekte entfernt“, Strg+Z.
     Nicht gewählt: (3) automatisch bei der Übergabe an CoCut/CorelDRAW/Editor.
     GEBAUT in 1.15.6: ⊘ im Objektmanager; „Weggeschnittene Objekte entfernen …“ (Rechtsklick Miniaturleiste/Seite) mit
     Rückfrage und Häkchen „Auch vollständig verdeckte Objekte entfernen“ (settings.clean_covered; verdeckt = unter
     deckenden Flächen ohne Deckkraft < 1/Überdrucken bzw. Bildern ohne Transparenz; Schneidekonturen, Weiß, Lack bleiben).
     EKS: 28 weggeschnittene + 1 verdeckte Fläche entfernt, Anzeige gleich (nur Text in Kurven).
221. Überfüllung an Schneidekonturen verbessern (Frage 05.12.2026, `Wappen_pc1.pdf`, Spitze des schwarzen Stabs am
     graugrünen Dreieck oben rechts; nachgestellt mit 0,2 mm, dazu 0,5 mm). Gewählt (Nutzer): alle drei Teile.
     (1) Zuständigkeit im Streifen: jede Stelle außerhalb der Schnittlinie bekommt die Farbe des Objekts an der
         nächstgelegenen Stelle der Schnittlinie (Grenze senkrecht dort, wo die Objekte aneinanderstoßen); „Kanten
         verlängern“ bleibt, läuft aber nicht in den Bereich des Nachbarn (bisher: Stab-Unterkante trifft die Linie unter
         ca. 25°, erst unter 15° Querschnitt – langes schwarzes Parallelogramm über der graugrünen Überfüllung).
     (2) Lücken im Streifen schließen (weiße Kerbe an der nach innen gerichteten Ecke zwischen Stabrundung und
         Dreieckskante) – freie Stellen mit der Farbe des nächstgelegenen Objekts.
     (3) Überfüllung nie innerhalb einer anderen Schneidekontur; im Spalt zwischen zwei Konturen höchstens bis zur Mitte
         (bei 0,5 mm ragte ein schwarzer Keil in die dunkelgraue Nachbarform – über dem Druck sichtbar).
     GEBAUT in 1.15.6. Ursache des Parallelogramms war das Vieleck aus allen Punkten eines Abschnitts (Kante + runde
     Spitze) – jetzt Keile nur an den Enden. Umsetzung (1) abweichend von „Zuständigkeit nach nächstem Objekt“: Kanten
     flacher als ca. 40° (bisher 15°) senkrecht, steilere laufen weiter in Kantenrichtung (Pfeilspitzen wie Colandis
     bleiben); (2) Lücken über Schließen des Streifens, Farbe des nächstgelegenen Objekts; (3) Überfüllung nur im
     Streifen der eigenen Kontur(en), Spalt zwischen zwei Konturen per Voronoi je zur Hälfte; zusätzlich: innerhalb der
     Schnittlinie nie über einem anderen Objekt (der Spalt-Ausgleich Objektkante–Kontur malte bisher über Nachbarn).
     Colandis/Colandis_S1 pixelgleich zu 1.15.5.

## Rückmeldungen nach PrimeView 1.15.6 (222, 223 gebaut in 1.15.7; 224 gebaut in 1.15.8; noch nicht freigegeben)

222. FEHLER (05.12.2026, Screenshot REA): Pfeil und „?“ rutschen irgendwann rechts aus dem Anzeigebereich, erst
     Verkleinern und erneutes Maximieren holt sie zurück. Ursache: Mindestbreite des Fensters größer als der Bildschirm –
     Objektleiste (X/Y/B/H … Fang, ca. 1150 px) mit dem langen Hinweistext (ca. 870 px), Objektmanager (≥ 300 px),
     Seitenleiste und Statusleiste (ca. 800 px). GEBAUT in 1.15.7: Leisten Objekte/Beschneiden/Zeichnen/Vergleich mit
     umbrechendem Layout (`app.FlowRow`, Beschriftung bleibt bei ihrem Feld, Hinweistext füllt den Zeilenrest), Labels der
     Statusleiste schrumpfen; Mindestbreite mit Objektmanager 1775 → 758 px.
223. Langsamer Neuaufbau nach dem Verschieben einfacher Objekte bei REA (1036 Objekte). GEBAUT in 1.15.7: Geometrie je
     Pfad nach Inhalt + Matrix + Malbefehl zwischengespeichert (`objsel._GEO_CACHE`, Pfadbefehle erst beim Malbefehl
     ausgewertet), `vecedit.Scan` berechnet Punkte nur noch für Beschneidungen; Bearbeiten 2,4 → 0,8 s. Objektanalyse
     auf 8 Testdateien identisch.
224. Bearbeiten flüssiger wie in CorelDRAW (Frage 05.12.2026: „Warum läuft die Bearbeitung der REA-Datei in CorelDRAW
     so viel flüssiger?“ – CorelDRAW ändert nur die Matrix im Speicher und zeichnet den geänderten Bereich neu;
     PrimeView schreibt je Schritt eine neue PDF-Fassung, liest die Seite neu ein und rendert die ganze Seite neu).
     Gewählt (Nutzer, 05.12.2026): Teile 1–3; 10.12.2026: 1–4 bauen. GEBAUT in 1.15.8 (siehe unten).
     (1) Sofortige Anzeige: beim Loslassen das verschobene Objekt als kleines Pixelbild gleich an der Zielstelle zeigen,
         die alte Stelle übermalen; der Neuaufbau läuft im Hintergrund und ersetzt das Bild unauffällig.
     (2) Nur den geänderten Bereich neu rendern (Rechteck aus alter und neuer Lage, MuPDF mit Ausschnitt) und ins
         vorhandene Seitenbild einsetzen statt die ganze Seite.
     (3) Objektmanager (nur geänderte Zeilen) und Miniatur (nach kurzer Pause) verzögert bzw. teilweise aktualisieren.
     (4) Vorbild PitStop (Nutzer, 05.12.2026: als nächster Ausbauschritt nach 1–3 vermerkt, eigene Version): Bearbeiten im
         Speicher wie Enfocus PitStop Pro (Acrobat-Plugin, bearbeitet die PDF nativ im Speicher, Datei erst beim
         Speichern) – zerlegte Seite (Inhaltsstrom + Objektliste) zwischen den Schritten im Speicher halten, MuPDF aus dem
         Speicher rendern, PDF erst beim Speichern, bei Übergaben oder nach einer Pause schreiben, Rückgängig über
         Seitenstände im Speicher statt Dateien. Kein eigenes Arbeitsformat wie PrintFactory (`.aur`, Aurelon) oder
         CorelDRAW (`.cdr`) – die PDF-Treue (Formen, Ebenen, Transparenz, Output Intent) bleibt.

## Wünsche nach PrimeView 1.15.7 (224–228 gebaut in 1.15.8, noch nicht freigegeben)

224. (siehe oben) GEBAUT in 1.15.8: (1) `canvas.show_placeholder` – beim Loslassen Pixelbild der Auswahl (aus Grund-
     bzw. Detailbild, auf den Umriss maskiert) mit der Matrix an der Zielstelle, alte Stelle in Seitenfarbe übermalt;
     verschwindet, sobald das Teilbild da ist (spätestens nach 6 s). (2) `app._vec_patch` / `canvas.patch_next`,
     `_start_patch`, `PageItem.patch_image`: bei Plänen mit „xform“ (Verschieben/Skalieren/Drehen/Ausrichten/
     Pfeiltasten) nur Rechteck aus alter und neuer Lage (+ Rand) in Grund- und Detailauflösung rendern und einsetzen
     (Aufträge „cvp“, Vorrang −1); erst ab dem zweiten Schritt auf einer Seite (`fitpage.PREPARED_OUT`), weil der erste
     Text in Kurven setzt. REA: Teilbild 0,12–0,16 s statt zwei ganzen Seiten (je 0,25–0,3 s); Pixelvergleich mit voller
     Seite max. 3 Tonwertstufen am Rand. (3) Miniaturen: nur die geänderte Seite verworfen, Anforderung 1,5 s nach dem
     Bearbeiten; Objektmanager nach 450 ms, bei unveränderter Reihenfolge nur die geänderten Zeilen (`patch_hint`).
     (4) Seitenstand im Speicher: aufbereitete Seite der neuen Fassung direkt in den Vorrat von
     `objsel.prepared_page`, Befehlsliste der letzten Fassung wiederverwendet (`fitpage._LAST_INSTRS`, Einlesen
     0,09 → 0,002 s), zweiter Durchlauf in `vecedit.transform` nur bis zur Zielstelle (`Scan(upto=…)`). Die PDF wird
     weiter je Schritt als temporäre Datei geschrieben (0,02–0,04 s) – Renderer, Rückgängig und Übergaben brauchen sie;
     PDF-Treue bleibt. Bearbeiten (Hauptthread) REA 0,8 → ca. 0,5 s, sichtbar sofort.
225. Optimierung der Fangfunktion (10.12.2026): Fangpunkte am markierten Element bei Cursorkontakt anzeigen, als
     Haltepunkt beim Verschieben nutzen, am Zielobjekt mit Anzeige des Punktes einrasten; bei Geraden den Mittelpunkt
     als Fangpunkt. GEBAUT in 1.15.8: `snap.py` neu – `SnapBase` je Seitenfassung (numpy, Punkte je Fläche nach WKB
     zwischengespeichert: Neuaufbau nach einer Bearbeitung REA 0,2 → 0,02 s), Ausschluss erst bei der Abfrage
     (`view`), viele Kandidaten über STRtree (`snap_many` 53 → 8 ms), Art „Linienmitte“; `object_points` = Fangpunkte
     der Auswahl. Canvas: blaues Quadrat beim Darüberfahren (`_hold_hit`), Ziehen daran = Haltepunkt (folgt dem
     Mauszeiger, nur er rastet ein; rastet er nicht, die übrigen Knoten wie bisher), Fangziele im Leerlauf
     vorbereitet. Griffe 10 px außerhalb des Rahmens (wie CorelDRAW), Skalieren rechnet ab Druckpunkt. Fangmarken mit
     hellem Hintergrund.
226. Ersatzfarbe im Objektmanager anzeigen (10.12.2026). GEBAUT in 1.15.8: Farben aus „Farben ersetzen“ (Regeln f/s/a,
     eigene Regel vor „alle“) als „Farbe → Ersatzfarbe“ bzw. „→ nicht drucken“, Farbfeld in der Ersatzfarbe (Lab).
227. FEHLER (10.12.2026, Screenshot): erzeugte Schnittkontur zieht nicht mit dem Bild mit. Ursache: Form-Konturen
     (Bildumriss, Rechteck/Vieleck, umgewandelte Linien) tragen feste Koordinaten. GEBAUT in 1.15.8:
     `vecedit.transform` liefert „xform“ je Objekt, `document._adopt` rechnet Form-Konturen mit
     (`cutshape.follow_matrix`/`transform`), wenn alle zugewiesenen Objekte mit derselben Matrix verändert wurden.
228. Knoten bearbeiten: Umschalt wie beim Verschieben von Objekten – waagerecht/senkrecht einrasten (10.12.2026).
     GEBAUT in 1.15.8: Knoten und Segmente nur waagerecht/senkrecht (auch mit Fang), Griffe waagerecht/senkrecht zum
     Knoten; Umschalt+Klick auf einen markierten Knoten wählt ihn erst beim Loslassen ohne Ziehen ab.

## Rückmeldungen nach PrimeView 1.15.8 (10.12.2026: 224, 225, 227, 228 ok; 226 nachgebessert und 229–233 gebaut in 1.15.9, noch nicht freigegeben; 226 ok)

226. NACHBESSERN (Nutzer, 10.12.2026): Ersatzfarbe erscheint nur nach „Farbe zuordnen“ (Rechtsklick – schreibt die Farbe
     in die Seite, der Objektmanager zeigt dann ohnehin die neue Farbe), nicht nach „Farben ersetzen“ (Werkzeugleiste).
     Ursache gefunden: Die Regeln des Dokuments tragen bei ICC-Farben den Schlüssel („ICC“, Quelle, Objekt, N),
     `recolor.scol_matches` erwartet den Schlüssel der Quelle („ICC“, Objekt, N) – ICC-Farben (z. B. ICC-RGB aus Canva)
     werden nie gefunden. Fix: Regeln vorher mit `Document._src_rules(si, …)` auf die Quelle umrechnen; betrifft auch die
     Kennzeichen aus Farbregeln (✂/W/L, Punkt 209) im Objektmanager. GEBAUT in 1.15.9 (getestet mit `Weiß_cut.pdf`).
229. „Bild vektorisieren“ nur den sichtbaren Ausschnitt (Wunsch 10.12.2026): der Dialog zeigt und rechnet das ganze
     Bild-XObject, auch wenn das Bild beschnitten ist (Behälter, Bildrahmen, „Beschneiden“). Vorschlag wie „Bild
     hochrechnen“ (Punkt 130 a): nur der sichtbare Teil (+ kleine Reserve) geht an VTracer und in die Vorschau, die
     Flächen bekommen die passende Lage; Häkchen „nur sichtbaren Ausschnitt“, Vorgabe an. GEBAUT in 1.15.9
     (`vectorize.Source.cropped`, `content` setzt die Flächen an die Stelle des Ausschnitts; nicht bei mehrfach
     verwendeten Bildern; Einstellung `vec_visible`).
230. „Bild vektorisieren“: jedes neue Bild mit den Standardeinstellungen laden (Wunsch 10.12.2026), z. B. reduzierte
     Farben zurücksetzen. Bisher übernimmt der Dialog die zuletzt benutzten Werte (`settings.vec_opts`).
     Geklärt (Nutzer): nur Farbanzahl und Farbreduzierung zurücksetzen, Schaltfläche „Als Standard speichern“. GEBAUT in
     1.15.9: Anzahl Farben, Modus (Farbe/Schwarzweiß) und Schwelle beginnen mit `settings.vec_std` (`vectorize.RESET_KEYS`),
     der Rest wie zuletzt gewählt.
231. Bild auf das Behälterformat zuschneiden (Wunsch 10.12.2026; = Punkt 210 (7) „Pixel außerhalb verwerfen“, bisher nicht
     gebaut): Behälter-Menü › „Bild auf Behälter zuschneiden“ – neues, kleineres Bild-XObject auf das Hüllrechteck des
     Behälters (wie `imgedit.crop_placed`), Lage bleibt, Beschneidung bleibt, Strg+Z. Geklärt (Nutzer): Rechteck um den
     Behälter, Pixel nur ausblenden, ohne Transparenz. GEBAUT in 1.15.9 (`app._box_crop`, über `doc.edit_images`).
232. Knoten löschen in Kurven (Wunsch 10.12.2026): die beiden Nachbarknoten werden spitze Knoten, die Kurve dazwischen wird
     als eine Bézierkurve an den bisherigen Verlauf angepasst (Bézier-Fit wie „Glätten“), statt dass der Verlauf springt.
     Zwei Geraden ergeben eine Gerade. Ergänzt (Nutzer): nach dem Übernehmen per Klick ins Leere im Knotenmodus bleiben.
     GEBAUT in 1.15.9 (`nodeedit._bridge`/`_fit_cubic`, kleinste Quadrate mit Newton-Nachbesserung; Kreisbogen r = 100:
     max. 0,23 Abweichung; `cv._nodes_stay` → Editor startet nach dem Schreiben neu; Enter/Esc/Klick neben die Seite
     beenden).
233. Beim Übernehmen einer Außenkontur bekommen alle Elemente innerhalb das Schneidesymbol (Rückmeldung 10.12.2026).
     Ursache: „Linie übernehmen“/umgewandelte Konturen weisen der Form-Kontur alle Objekte innerhalb zu (für
     Überfüllung, Zerlegen); der Objektmanager zeigte für jede Zuweisung ✂. GEBAUT in 1.15.9: bei Form-Konturen ✂ nur am
     Objekt, das die Kontur trägt (Hüllrechteck der Form liegt im Hüllrechteck des Objekts, z. B. Bild beim Bildumriss),
     sonst nur Tooltip „liegt innerhalb einer Schneidekontur“; die Kontur steht dann unter „Schneidekonturen ohne eigenes
     Objekt“.

## Wünsche nach PrimeView 1.15.9 (226-Ergänzung, 234–237 gebaut in 1.15.10, 236/237 nachgebessert in 1.15.11, noch nicht freigegeben)

226. Ergänzung (Nutzer, 10.12.2026): Ersatzname mit Bibliotheksnamen, wenn er nur ein Zahlencode ist; Ersatzfarbe auch in
     der Statusleiste. GEBAUT in 1.15.10 (`objsel.replace_rules`/`replacement`, `style_info(rules=…)`, Objektmanager nutzt
     dieselben Funktionen).
234. Textmodus: Schrift und Größe des markierten Texts in der Statusleiste (Wunsch 10.12.2026). GEBAUT in 1.15.10
     (`text.page_spans`/`fonts_of` über MuPDF „dict“, Teilmengen-Kennung ABCDEF+ weggelassen, bis 3 Schriften + Anzahl).
235. Überfüllung gerastert (Wunsch 10.12.2026, Anlass `Leistungsgrafik_Jubi_bearbeitet.pdf`: 57 Bildkacheln aus der
     Transparenzreduzierung neben 155 Vektorflächen – Vektor-Überfüllung je Teil mit Lücke, Kerbe und Keil an der Stufe
     zwischen Allergologie- und Haut-Sechseck). Gewählt: mit Option „Automatisch“. GEBAUT in 1.15.10: Verfahren
     automatisch (Vorgabe; gerastert, wenn Bilder/Verläufe auf ≥ 3 pt an der Kontur liegen) / Vektor / gerastert, Auswahl im
     Schneidekontur-Dialog, gilt für alle Konturen (Einstellung `bleed_raster`, Teil des Schlüssels der Anzeige-Dateien).
     `bleed.raster_ops`: Ausschnitt um den Streifen ohne Schneidekontur/Weiß/Lack gerendert (300 ppi, große Bereiche mit
     weniger), CMYK nur bei CMYK/Spot/CMYK-Bildern auf der Seite, sonst RGB; nächster bekannter Pixel per Ausbreitung,
     „spiegeln“ am nächsten Kantenpunkt; ein Bild je Seite, beschnitten auf Streifen + 0,3 pt innen. Jubi: lückenlos,
     1,3–1,6 s; Colandis, Colandis_S1, Wappen pixelgleich zu 1.15.9 (automatisch → Vektor).
236. Aneinanderstoßende Objekte verschmelzen (QR-Codes), nur für markierte Objekte (Nutzer). GEBAUT in 1.15.10: Formen ›
     „Aneinanderstoßende verschmelzen (Fugen schließen) …“ mit Toleranz (Vorgabe 0,01 mm, `weld_gap`), Strg+R wiederholt;
     Test: 52 Module mit 0,02-pt-Fugen → 8 Teile statt 52.
237. CoCut: Seitenumriss als Schneidekontur, Farbauswahl, Kombination je Seite und Farbe (10.12.2026). Test des Nutzers:
     CoCut fasst jeden Import zu einer Gruppe; Form-XObjects/Marked Content werden keine Gruppen; je Seite eine Datei ergibt
     je eine Gruppe; Kombinationen bleiben nach „Gruppierung auflösen“ ein Objekt (Folienoptimierung: Gruppen und
     Kombinationen je ein Objekt, Handbuch Kap. 3.10.1.1). Gewählt: (a)–(c), Vorgabe nur Schneidekonturen. GEBAUT in
     1.15.10 (`cocutpost.py`): Farbliste im CoCut-Dialog (Vorgabe Schneide-Spotfarben, sonst alle), „Seitenumriss als
     Schneidekontur (Endformat)“ (`cocut_frame`), „Je Seite und Farbe kombinieren“ (`cocut_combine`, Vorgabe an).
     Nicht gebaut: (d) „Jede Seite als eigene Datei“.
     Präzisiert (Nutzer, 10.12.2026): Bei CoCut sind üblicherweise die Objekte selbst die Schneidekontur – pro Farbe die
     Objekte mit dem Seitenumriss kombinieren, in der Farbe der Objektfüllung. GEBAUT in 1.15.11: „Seitenumriss je
     Farbe“ (`vecedit.fill_to_stroke`: Flächen → Haarlinie in der Füllfarbe, Rechteck des Endformats als Teilpfad je
     Farbe), dann je Farbe kombiniert; Vorgabe der Farbauswahl alle Farben. Colandis_S1: je Seite und Farbe ein Objekt.
236. Nachtrag (Nutzer, 10.12.2026): beim QR-Code (EIN Pfad mit 342 Teilen) war „Fugen schließen“ gesperrt – verlangte
     zwei Objekte. GEBAUT in 1.15.11: auch für ein einzelnes Objekt (Test: 52 Teile mit 0,02-pt-Fugen → 8).

## Wünsche nach PrimeView 1.15.11 (238–240 gebaut in 1.15.12, noch nicht freigegeben)

238. Fehler (Nutzer, 10.12.2026, `Unternehmensbroschuere_cut.pdf`): Freistellen mit KI (rembg) + „Danach Schneidekontur
     anlegen“ – nach „Weiter …“ im Dialog „Schneidekontur aus Bildumriss“ entsteht keine Kontur. Ursache (seit 1.15.10,
     Punkt 235): `_cut_dialog` importiert `QComboBox` nur im Zweig `form_on` → `UnboundLocalError` bei allen Aufrufen ohne
     „Form“-Feld (Bildumriss, „Schneidekontur bearbeiten“ u. a.), Qt verschluckt den Fehler, der Dialog erscheint nicht.
     Nicht rembg-spezifisch. Korrektur: Import an den Anfang der Funktion (in Kopie geprüft: Kontur „2 mm CutPath
     (Bildumriss, 1 Teil)“ entsteht). Beim Bau alle Wege zum Dialog mit dem echten Dialog testen. Nutzer: auf die Liste.
239. Fehler (Nutzer, 10.12.2026, `Vereinfachen_cut.pdf`, Ventil-Symbol): Übergabe an CorelDRAW mit Verschmelzen –
     nicht alle Teile der in Flächen umgewandelten dunkelblauen Linien werden verschmolzen. Ursache: `corel._weld_groups`
     schloss eine Farbgruppe, sobald ein andersfarbiges Objekt sie überdeckte (Reihenfolge erhalten); im Symbol wechseln
     dunkelblaue Linien und hellblaue 30-%-Flächen ab → 48 überlappende gleichfarbige Teile. Lösung (in Kopie geprüft):
     gleichfarbige Teile, die sich berühren (bis 0,02 pt), werden eine Gruppe; Gruppe an der Stelle ihres letzten Mitglieds;
     Teile, die dadurch über ein ursprünglich darüberliegendes Objekt kämen, werden um dieses beschnitten; Bilder/
     durchgereichte Objekte nie beschnitten, Gruppen über einem Bild nehmen danach nichts mehr auf. Ergebnis: 0
     gleichfarbige Überlappungen, Linienwerk des Ventils EIN Objekt (die zwei inneren „Zahnräder“ bleiben eigene Teile,
     sie hängen zwischen den hellblauen Ringen nicht zusammen). Sichtbare Fläche je Farbe gleich (Abweichung nur
     Rundung < 0,02 pt; Wappen, Colandis-Wappen, REA, Weizen, Jubi, EKS), QR-Code weiter 52 → 20.
240. Neu (Nutzer, 10.12.2026): Formen-Funktion für die markierten Objekte, die in einem Schritt 1. Linien in Objekte
     umwandelt, 2. gleichfarbige Elemente verschmilzt, 3. weiße Flächen ausstanzt; passenden Namen finden. Vorschlag:
     „Plottfertig machen“ (Alternative „In Farbflächen umwandeln“), Ablauf wie die CorelDRAW-Aufbereitung (dieselben
     Funktionen, also dasselbe Ergebnis wie 239): Konturen → Bänder, Weiß (nicht die Weiß-Spotfarbe) aus den darunter
     liegenden Teilen ausstanzen und entfernen, je Farbe verschmelzen; je Farbe EIN Objekt (kombiniert, wie
     „Verschmelzen“ in CorelDRAW), Rückgängig als ein Schritt, Strg+R wiederholt. Name gewählt: „In Farbflächen
     umwandeln“. GEBAUT in 1.15.12 (`vecedit.to_color_areas`, `corel._weld_groups(all_same=True)`, Formen-Menü,
     Farbflächen gruppiert; transparente Objekte werden abgelehnt). Ventil: 16 Objekte → 2 Farbflächen, 5 Weiß
     ausgestanzt. 238 und 239 ebenfalls GEBAUT in 1.15.12 (Dialog auf allen 6 Aufrufwegen geprüft; e2e10–12 und
     Feature-Tests ohne Abweichung, CoCut Colandis_S1 identisch).

## Rückmeldungen nach PrimeView 1.15.12 (241–243 gebaut in 1.15.13, noch nicht freigegeben)

241. Fehler (Nutzer, 10.12.2026, Broschüre nach Freistellen): Schneidekontur aus Bildumriss ist jetzt da, die Überfüllung
     stimmt nicht – graue/weiße Schlieren, teils fehlend, dunkle Flecken. Ursache (seit 1.15.10, Punkt 235): „Verfahren
     automatisch“ wählte gerastert, weil ein Bild an der Kontur liegt (hier nur ein 2 pt schmaler Bildstreifen am linken
     Seitenrand); gerastert werden die Pixel direkt innerhalb der Kontur verlängert – beim freigestellten Bild liegt die
     Kontur auf der halbtransparenten Kante (Schwelle 50 %), dort sind die Pixel mit dem Hintergrund gemischt. Korrektur
     (im Bauordner 1.15.12 vorbereitet): liegt ein freigestelltes Bild an der Kontur, nimmt „automatisch“ den Bildweg über
     die Transparenz (Punkt 104, wie bis 1.15.9). Geprüft: Broschüre automatisch = Vektor/Bildweg pixelgleich; Jubi
     weiter gerastert und pixelgleich, Colandis, Colandis_S1, Wappen unverändert.
     GEBAUT in 1.15.13.
242. Fang auch beim manuellen Skalieren über die Anfasspunkte – am markierten Objekt und am Objekt unter dem Cursor
     (Nutzer, 10.12.2026). GEBAUT in 1.15.13 (`canvas._xf_scale_snap`): Fangpunkte der Auswahl (wie 225) skalieren mit,
     der Punkt nächst dem Mauszeiger ist Haltepunkt (blau) und rastet an Punkt/Kante des Objekts unter dem Mauszeiger ein
     (grün); sonst der nächstbeste andere Punkt (`snap_many(with_index=True)`); Kantengriff in seiner Achse, Eckgriff
     proportional (Wert, der das Ziel am besten trifft). Test: Kantengriff → Seitenrand exakt 200,0; Eckgriff
     proportional → Unterkante exakt; Alt ohne Fang.
243. Knotenbearbeitung: Änderung nach dem ersten Doppelklick anwenden (Nutzer). Ursache: der erste Klick des Doppelklicks
     hob nur die Knotenmarkierung auf, erst ein zweiter Doppelklick übernahm. GEBAUT in 1.15.13: Doppelklick ins Leere
     übernimmt sofort (Modus bleibt, 232); ohne Änderung wie bisher Ende des Modus.

## Wünsche nach PrimeView 1.15.13 (244–246, 248, 249 gebaut in 1.15.14, noch nicht freigegeben)

244. Farben ersetzen: gleiche Farbe mehrfach in der Liste (Nutzer, 10.12.2026, Broschüre 14 Seiten: 239/125/0 einmal für
     S. 1–5, 11–12, 14, einmal nur S. 10, einmal nur S. 13; ebenso Weiß und 188/207/33 für S. 10). Ursache: ICC-Farbschlüssel
     im Dokument = (Quelle, Objektnummer des ICC-Profils, Kanalzahl) + Werte; jede mit Vektor-/Bildwerkzeugen bearbeitete
     Seite wird eine eigene einseitige Quelle mit eigener Kopie des Profils (`document._adopt`) → eigene Zeile. Regeln
     von vor der Bearbeitung werden übertragen, danach muss jede Zeile einzeln zugeordnet werden. Gewünscht (Nutzer: „so
     auf die Liste“): Einträge mit gleichen Werten und inhaltsgleichem ICC-Profil (z. B. Hash der Profildaten) unabhängig
     von der Quelle zu EINER Zeile zusammenfassen (alle Seiten, Zuordnung gilt für alle zugrunde liegenden Schlüssel);
     bei wirklich verschiedenen Profilen getrennte Zeilen, dann mit Profilnamen in der Spalte „Farbraum“
     (`recolor.icc_description`).
     GEBAUT in 1.15.14: `Scan.icc_hash` (SHA-1 der Profildaten), `document.colors_merged` → Dialog bekommt
     Stellvertreter-Schlüssel, `dlg.color_alias`; `_apply_recolor` setzt die Regel für alle zugrunde liegenden Schlüssel;
     Profilname in „Farbraum“ nur bei gleichen Werten mit verschiedenen Profilen (`_icc_twins`), sonst als Tooltip.
     Test: 2 Seiten, Seite 2 bearbeitet → 8 Einträge → 4 Zeilen; Zuordnung landet in beiden Quellen.
245. Fang wie in CorelDRAW (Nutzer, 10.12.2026): der markierte Punkt rastet beim Verschieben und Skalieren an dem Objekt
     bzw. Punkt ein, an dem sich der Mauszeiger befindet. Umsetzung wie vorgeschlagen:
     1. Haltepunkt beim Drücken festlegen, für den ganzen Zug gleich – Verschieben: gegriffener Fangpunkt der Auswahl
        (blaues Quadrat), sonst die Klickstelle; Skalieren: Fangpunkt der Auswahl nächst dem gegriffenen Anfasser
        (Eckknoten bzw. Kantenmitte).
     2. Ziel nur im Fangradius um den MAUSZEIGER; Vorrang Objekt unter dem Mauszeiger (Punkte, dann Kante), dann Punkte
        anderer Objekte im Radius, zuletzt die Seite.
     3. Haltepunkt springt genau aufs Ziel; Skalieren: Faktor daraus (Kantengriff in seiner Achse, Eckgriff
        proportional); grüne Marke mit Fangart.
     4. Ohne Treffer folgt das Objekt frei dem Mauszeiger – die bisherige Suche über alle Knoten (snap_many in
        `_xf_move`, Rückfall in `_xf_scale_snap` aus 242) entfällt ersatzlos, KEINE Einstellung dafür (Nutzer). Alt =
        ohne Fang wie bisher.
     Zusätzlich: beim Skalieren am Objekt selbst einrasten können (z. B. Rechteck halbieren) – als Ziele zählen auch die
     Fangpunkte und Kanten des Objekts im Zustand vor dem Zug (Knoten, Mitte, Kantenmitten, Linienmitten); die
     mitbewegte Vorschau selbst ist kein Ziel. Beispiel: rechten Kantengriff auf die eigene Mitte ziehen → halbe Breite.
     GEBAUT in 1.15.14: `Snapper.snap_at(x, y, tol, prefer)`, `canvas._under_top` (Schneidekontur bzw. oberstes Objekt
     unter dem Mauszeiger), Verschieben ohne snap_many/Kante-an-Knoten, `_xf_scale_snap` mit festem Haltepunkt und
     Selbstfang (Punkte + Umriss vor dem Zug, wenn der Mauszeiger über der Auswahl liegt). Test: Halbieren exakt 15/30,
     Ecke an Kreispunkt exakt, e2e225 jetzt exakt am Ziel (vorher 1 pt daneben); e2e12 „Ecke rastet bei Griff in der
     Mitte ein“ entfällt gewollt. REA: _under_top 1,3 ms, snap_at 0,3 ms je Bewegung.
246. Objektmanager kompakter (Nutzer, 10.12.2026): Zeilen, die nur Beschreibungstext enthalten (Text „…“, Wort,
     „Kennzahlen“-Wörter, „Gruppe (n Elemente)“, „Schneidekonturen ohne eigenes Objekt“ – Größe und Farbe leer), laufen
     über die ganze Breite (`setFirstColumnSpanned`), kein Abschneiden mit „…“ nach Spalte 1; Startbreite Spalte 1 von
     230 auf ca. 130 px, damit Größe/Farbe nach links rücken. Zeilen mit eigener Farbe (z. B. „Kontur 1 – …“) behalten
     ihre Spalten. Zeilenhöhe bleibt (Nutzer); `pf_style.py` unverändert.
     GEBAUT in 1.15.14 (`objmgr._span_text_rows`, Startbreite 170 px – „Bild 239 × 328 px“ passt).
247. GESTRICHEN (Nutzer, 10.12.2026): „Schneidekontur“ im Kontur-Menü beim Zeichnen – deckt das vorhandene Häkchen
     „Als Schneidekontur“ bereits ab.
248. Mit dem Häkchen „Als Schneidekontur“ gezeichnete Rechtecke/Ellipsen wie normale Objekte skalieren können (Nutzer,
     10.12.2026). Stand: Schneidekonturen lassen sich markieren (Konturauswahl `_csel`), Knoten bearbeiten (F10) und über
     „Schneidekontur bearbeiten“ ändern, aber keine Anfasser/Transformation. Vorgesehen: für markierte Schneidekonturen
     ohne eigenes Objekt (gezeichnete gehören dazu) dieselben Anfasser wie bei Objekten – Skalieren (Kanten/Ecken,
     Umschalt = aus der Mitte), Verschieben, Drehen, Transformleiste (X/Y/B/H), Pfeiltasten, Fang (wie 242/245);
     umgesetzt über `cutshape.transform(desc, m)` (227), ein Rückgängig-Schritt. Konturen, die an ein Objekt gebunden sind
     (Bildumriss, Auswahl), folgen weiter ihrem Objekt.
     GEBAUT in 1.15.14: `canvas._xf_cut`, `cut_xf_ok` (alle Zuweisungen SHAPE_ONLY mit Form), Griffe in `_draw_csel`,
     gemeinsame Griff-/Fang-Logik (`_xf_uid`), `app._xform_cuts` (cutshape.transform, Alt = Kopie mit neuem Schlüssel),
     Leiste/Pfeiltasten/Strg+R über `_apply_disp_transform`. Test: halbieren, Haltepunkt-Ecke an Kreispunkt, Pfeiltaste
     0,1 mm, Leiste 50 mm, Alt-Kopie, Rückgängig.
249. Fangen des Messwerkzeugs auch an Schneidekonturen (Nutzer, 10.12.2026). GEBAUT in 1.15.14: Schneidekonturen
     (`cut_units` „line“) sind in `canvas.snapper` Fangziele (Eigentümer −100−n), `snap._geom_points` kennt Linien –
     gilt damit für Messen, Verschieben, Skalieren, Zeichnen. Test: Ellipse als Schneidekontur → Kantenmitten/Kante.

## Wünsche nach PrimeView 1.15.14 (250–254 gebaut in 1.15.15, noch nicht freigegeben)

Rückmeldung zu 1.15.15 (Nutzer, 10.12.2026): 250, 253, 254 passen. 251 „verhält sich anders als das Messwerkzeug“ –
Ursache: Ziel wurde am Rahmenpunkt gesucht (Griff 10 px versetzt), nicht am Mauszeiger; jetzt Fang am Mauszeiger, der
Rahmenpunkt springt aufs Ziel, Eckgriff nur bei erreichbarem Ziel (`fit_corner`/`on_target`). 252 „nur Strg+X geht“ –
Ursache: QAction übergibt `checked` an `_paste_objects(data=False)` → Kontur-Zwischenablage übergangen; außerdem Strg+D
bei gebundener Kontur → Seite dupliziert. Beides behoben, GEBAUT in 1.15.16 (getestet über die echten Tastenkürzel).

Fehler in 1.15.14 (Nutzer, 10.12.2026, Screenshot „'int' object is not iterable“): Alt-Kopie einer freien
Schneidekontur mit eigener Überfüllung – Kopie ersetzte das letzte Schlüsselelement statt Stelle 8 (Form-Nummer), der
Überfüllungswert ging verloren. Behoben in 1.15.15 (`app._transform_cut_uids`: neue Nummer an Stelle 8, Überfüllung/
kombiniert/Gruppe bleiben, kopierte Gruppe = neue Gruppe).
250. Messmodus synchronisieren (Nutzer): Strg+Umschalt+Ziehen schaltet „Messen“ in der Leiste ein
     (`canvas.measure_requested`); Messen ist eigenes Werkzeug (schaltet Auswählen/Text/Beschneiden/Zeichnen aus);
     „Objekte auswählen“ und die anderen Werkzeuge beenden es (`app._end_measure`); Esc beendet und holt „Objekte
     auswählen“ zurück, wenn es vorher aktiv war. GEBAUT in 1.15.15.
251. Fang beim Skalieren genau wie beim Messwerkzeug (Nutzer): Haltepunkt = Punkt des Auswahlrahmens am gegriffenen Griff,
     `Snapper.snap` (nächster Punkt, sonst Kante; Objekte, Schneidekonturen, Seite) plus Selbstfang (Punkte/Umriss vor
     dem Zug), Punkt vor Kante, dann der nähere. GEBAUT in 1.15.15 (`_xf_scale_snap`).
252. Copy/Paste von Schneidekonturen (Nutzer): Strg+C/V/X/D; Form in Anzeige-Koordinaten samt Werten (Spotfarbe,
     Abstand, Löcher, Ecken, Überfüllung, Gruppe → neue Gruppe), gebundene Konturen als freie Form mit aktuellem Umriss
     (Abstand 0); Einfügen an gleicher Stelle, auch auf anderen Seiten (`_cut_clip_data`, `_paste_cuts`). GEBAUT.
253. Objekte ausblenden mit Kennzeichnung im Objektmanager (Nutzer: ausgeblendete Objekte fallen bei weiteren Aktionen
     weg). Umsetzung: Block mit ExtGState /PVHide (ca=CA=0, Kennzeichen /PVHide) – nicht sichtbar, nicht anklickbar, nicht
     in Strg+A, CorelDRAW/CoCut entfernen Deckkraft 0; objsel `pvh`; Objektmanager ⊝; Rechtsklick „Ausblenden“/
     „Einblenden“, „Alle ausgeblendeten Objekte der Seite einblenden“, Seitenmenü „Ausgeblendete Objekte einblenden (n)“;
     Einblenden entfernt nur den /PVHide-Befehl vor dem Objekt (`vecedit.set_hidden`). GEBAUT.
254. Freie Schneidekonturen an anderen Objekten ausrichten, zuletzt gewähltes zählt (Nutzer: vollständig). Umsetzung:
     gemischte Auswahl per Umschalt+Klick (nur freie Konturen), gemeinsamer Rahmen/Griffe, Verschieben/Skalieren/Drehen/
     Pfeiltasten/Leiste/Strg+R (`app._xform_mixed`: Objekte, dann Konturen per Form-Nummer, ein Rückgängig-Schritt),
     Ausrichten mit Konturen als Einheiten und Bezug `canvas._sel_last`, Kopieren/Einfügen/Duplizieren, Löschen.
     GEBAUT. Test: verschieben, 1 mm Pfeiltaste, links ausrichten an der Kontur, Strg+C/V gemischt, Entf, Strg+Z.

## Wünsche nach PrimeView 1.15.16 (noch nicht bauen)

255. Viewer-Modus für sehr große Dateien (Nutzer, 11.12.2026; vom Nutzer als „253“ genannt, Nummer 253 ist schon
     vergeben): z. B. CAD-PDF mit 20 GB und mehr als 500.000 Elementen. Nur anzeigen (Rendern, Zoomen, Blättern) ohne
     Aufbereitung für die Bearbeitung (Objektauswahl, Fang, Umrisse, Farbscan …), mit dem Hinweis, dass die Aufbereitung
     zur Bearbeitung sehr zeitintensiv ist. Geklärt (Nutzer, 11.12.2026): automatisch, wenn das Öffnen bzw. Aufbereiten
     voraussichtlich länger als etwa 15 s dauert (Schätzung aus Dateigröße/Objektzahl vor der Aufbereitung); dazu die
     Option, nur eine einzelne Seite zur Bearbeitung aufzubereiten. GEBAUT in 1.15.18 (Bauauftrag 11.12.2026 „Den
     Viewer-Modus 255 mit einbauen“): `document.estimate_prep` (Länge der Inhaltsströme samt Formen aus den Stream-
     Wörterbüchern, Flate ×3, 35 Byte je Objekt, Seite 60 µs/Objekt, Scan 4 µs/Objekt, höchstens 3 s Schätzzeit),
     `VIEWER_SEC = 15`; `Document.viewer`/`viewer_est`; `open_file(…, force_edit=)`: Hinweis `_viewer_notice` („Nur
     anzeigen“ / „Diese Seite bearbeiten …“ / „Trotzdem alles bearbeiten“), Statuszeilen-Schaltfläche „Viewer-Modus ▾“;
     gesperrt `VIEWER_ACTIONS` (Auswählen, Beschneiden, Zeichnen, Messen, Umrisse, Zuschneiden, Überfüllung, Zerlegen,
     Farben ersetzen, CorelDRAW/CoCut/Editor, Eigenschaften, Befehl wiederholen); `canvas.obj_context` liefert
     `objsel.empty_page` (keine Objekte), keine Konturhervorhebung, Objektmanager leer, keine Abfrage fremder
     Schneide-Spotfarben. „Diese Seite bearbeiten“: `document.extract_page` in den Temp-Ordner, öffnen mit force_edit
     (Rückfrage mit Zeitschätzung ab 3 s). Test: 200.000 Linien (Schätzung 14,3 s, hier gemessen 21,6 s Aufbereitung) mit
     Grenze 5 s → Viewer, Werkzeuge gesperrt, Seite bearbeiten, Beenden; RollUp normal.
     Dazu (Nutzer): „Ecken abrunden“ im Dialog
     „Schneidekontur bearbeiten“ bleibt wie es ist (bei Abstand 0 ausgegraut, Häkchen = gemerkter Wert).

256. FEHLER (Nutzer, 11.12.2026, `RollUp_FloorVibration2.pdf`, Seitenrechteck als Schneidekontur, Farbe geändert):
     Überfüllung neben der Fläche verschoben – läuft unten über die Fläche hinaus, außen fehlt sie teils. Ursache:
     „Verfahren: automatisch“ wählt wegen der Bilder an der Kontur den Rasterweg (235); `bleed.raster_ops` rendert mit
     MuPDF einen Ausschnitt, der über die MediaBox hinausreicht – MuPDF liefert nur den Teil innerhalb der Seite, das Bild
     wurde aber an der angeforderten Ecke und in voller Größe platziert (verschoben ≈ Überfüllungsbreite, verzerrt).
     GEBAUT in 1.15.17: Bild in voller Größe des angeforderten Bereichs (`clip * Matrix`.irect), gerenderte Pixel an
     ihrer Stelle, außerhalb der Seite wie Überfüllung aufgefüllt; Ecke aus dem Pixelraster. Test: Seitenrechteck 5 mm
     – Überfüllung rundum, Kante deckungsgleich (≤ 0,5 pt); Kontur innerhalb der Seite praktisch unverändert zu 1.15.16.
     Bekannt (unverändert): der Rasterweg kennt keine Farbregeln aus „Farben ersetzen“ (nur „Farbe zuordnen“ wirkt).

257. FEHLER (Nutzer, 11.12.2026, Beschilderung „4.OG/3.OG“, CCB; Seitenrechteck als Schneidekontur, Überfüllung 2 mm,
     „Verfahren: Vektor“): die dünnen waagerechten Trennlinien bekamen an der Seitenkante statt einer Verlängerung in
     Linienbreite einen Klotz von Linienbreite + 2 × Überfüllung. Ursache in `bleed._edge_ext`: (a) eine Linie quer über
     die ganze Seite hat alle vier Ecken auf der Schnittlinie → „ganzer Umriss auf der Kontur“ → rundum gepuffert;
     (b) endet die Linie nur auf einer Seite, ist der Abschnitt auf der Kontur (= Linienbreite) kürzer als MIN_EDGE und
     wurde übersprungen → Rückfall Puffer rundum. at_contour ließ die Linie trotzdem zu (Seitenkanten im Toleranzband).
     GEBAUT in 1.15.18: Zwischenpunkt auf Strecken, deren Enden auf der Kontur liegen, deren Mitte aber weiter als die
     Reichweite daneben (kleine Abweichungen wie beim Colandis-Logo zählen weiter als „auf der Linie“); kurze Abschnitte
     (ab 0,05 pt) werden in Kantenrichtung verlängert. Test: Linien 1,2 pt quer/halb/senkrecht → Verlängerung genau in
     Linienbreite; Regression Colandis, Colandis_S1, GCDT (g/src), REA_TTO: pixelgleich zu 1.15.17. Enthält 256.

258. Überfüllung an den Seitenrändern ohne Schneidekontur (Nutzer, 11.12.2026), in „Zuschneiden und skalieren“.
     Vorschlag: das Häkchen „Überfüllung für Schneidekonturen“ wird zu „Überfüllung an den Seitenrändern“ (mm, Bilder
     Kantenpixel/spiegeln, Verfahren automatisch/Vektor/gerastert) und wirkt auch ohne Kontur: die Endformat-Kante
     (neue TrimBox) gilt als unsichtbare Schnittlinie – randabfallende Objekte werden mit denselben Verfahren wie bei
     Konturen (bleed.page_ops/raster_ops) nach außen verlängert, MediaBox/BleedBox wachsen um die Überfüllung, TrimBox =
     Endformat, keine Schneidekontur in der Datei. Mit Schneidekonturen wie bisher an den Konturen. Bei „Weißen Rand
     hinzufügen“ bzw. Rand > 0 nur, wo das Motiv bis an die Seitenkante reicht. Rückfrage an den Nutzer vor dem Bau.
     Geklärt (Nutzer, 11.12.2026): auf Seiten mit Schneidekontur KEINE zusätzliche Seitenrand-Überfüllung; zusätzlich
     Rechtsklick „Überfüllung an den Seitenrändern …“ für die markierten Seiten. GEBAUT in 1.15.18: `Document.page_edge`
     {(Quelle, Seite): True} (in `_state`, `_snap` 11-teilig, Rückgängig über `_restore_edge`, `_carry_extra`; bei
     „Einzelobjekte zerlegen“ verworfen), Wert/Bildverfahren aus page_bleed/page_bleed_mode; `Document._bleed_val` liefert
     (mm, Bildverfahren, "edge") an `rewrite_source`; dort ohne Konturen Region = `outline.display_box(…, "trim")`, Inhalt,
     der schon über die Kante reicht, als forbid (bleibt echt). `Document.set_edge_bleed(refs, mm, mode)` (Seiten mit Kontur
     übersprungen, 0 = entfernen). `FitParams(edge=True)` aus dem FitDialog („Überfüllung:“), `fitpage._bleed_of` auch ohne
     Kontur; `app.edge_bleed_pages` (Dialog mm, Bilder, Verfahren, „Entfernen“); `_bleed_after_removal` lässt Seitenrand-
     Überfüllung stehen. Test: Linien-Testdatei und RollUp 3 mm rundum (Spalten außen = innen bis auf Kantenpixel),
     Zuschneiden 50 % mit Überfüllung 3 mm (Media 317 × 417, Trim 300 × 400), Rückgängig.

259. Flex-cut-Konturen in PrimeView anlegen (Nutzer, 11.12.2026): der PrintFactory Editor soll sie als eigene
     Flex-cut-Ebene übernehmen. Grundlage: der Editor ordnet Spotfarben über „Spot to Cut Tool mappings“ einem Werkzeug
     zu (beim Nutzer CutContour/CutPath → Summa S Class 2 S140 – Kiss-cut); eine zweite Spotfarbe (Vorschlag „Thru-cut“,
     Summa-Konvention für FlexCut) wird dort einmal dem Flex-cut-Werkzeug zugeordnet.
     Vorschlag (noch nicht bauen, Rückfrage):
     - Zweite Schneide-Spotfarbe in den Einstellungen „Spotfarbe Flex-cut“ (Vorgabe Thru-cut), Lab aus der Bibliothek
       bzw. eigene Ersatzfarbe (z. B. Rot statt Magenta), damit beide in PrimeView unterscheidbar sind.
     - Überall, wo eine Schneidekontur entsteht (Schneidekontur-Dialog, Rechteck/Ellipse „Als Schneidekontur“, Bildumriss,
       „Linie übernehmen“, Punkte bearbeiten), Auswahl „Art: Kiss-cut (CutPath) / Flex-cut (Thru-cut)“, gemerkt; im
       Bearbeiten-Dialog umschaltbar (Kontur wechselt die Spotfarbe, Werte bleiben).
     - Hervorhebung/Markierung in eigener Farbe; Umrisse/„Lack/Weiß/Schnittkontur“ zeigen beide.
     - Merkliste fremder Schneide-Spotfarben: die Flex-cut-Spotfarbe gilt als eigene (nie nach CutPath umwandeln);
       Konturen in Thru-cut aus der Datei werden wie CutPath-Linien zu PrimeView-Flex-cut-Konturen (Punkt 83/89).
     - Überfüllung: an Flex-cut-Konturen wie an Kiss-cut (Schnitt durch das Material); doppelte Konturen: Kiss- und
       Flex-cut übereinander = doppelter Schnitt (Warnung bleibt, gehören beide zur Gruppe Schneidekontur).
     - Kombinieren/Gruppieren nur innerhalb derselben Art; CoCut-Übergabe: eigene Farbe = eigener Layer in CoCut.
     Geklärt (Nutzer, 11.12.2026): Spotfarbe „Thru-cut“. PrintFactory Layout spielt keine Rolle – dort lassen sich die
     Flex-cut-Parameter nicht einstellen, Dateien mit Flex-cut gehen immer über den Editor. Folge: bei „In PrintFactory
     Layout öffnen“ mit Flex-cut-Konturen Hinweis „Flex-cut nur im Editor – Datei im Editor öffnen?“ (Vorschlag).
     Befund aus `Flex-cut.aur`/`Flex-cut.pdf` des Nutzers: im .aur hängt das Werkzeug an der Ebene (XML je Ebene:
     `<TOOL>Flex-cut</TOOL>` mit FlexCut 2, Cut_length_2 10, Flex_length_2 1, Flex_Pressure 200, DRIVERGROUP Summa S Class 2
     S140; andere Ebene `<TOOL>Kiss-cut</TOOL>`), Pfade binär, keine Spotfarbnamen – .aur schreiben nicht sinnvoll. Die
     PDF-Ausgabe des Editors verliert die Schnittinfo (Ebenen nur als `/Layer<</Title …>> BDC`, Konturen als fast weiße
     CMYK-Flächen f*). Testdatei `Flex-cut_Test_ThruCut.pdf` (äußere Kontur Thru-cut, innere CutPath als Linien)
     an den Nutzer zum Test im Editor. Ergebnis (Nutzer, 11.12.2026): positiv – der Editor legt mit der Thru-cut-Kontur
     eine Flex-cut-Ebene an. Weg bestätigt; noch nicht bauen (Nutzer sammelt weiter).
     Festgelegt (Nutzer, 11.12.2026): CutPath hat gegenüber Thru-cut immer Vorrang – die Auswahl „Art“ steht bei jedem
     neuen Anlegen auf „Kiss-cut (CutPath)“; „Flex-cut (Thru-cut)“ gilt nur für diesen einen Vorgang und wird NICHT
     gespeichert (abweichend vom Vorschlag „gemerkt“ oben).
     Ergänzt (Nutzer, 12.12.2026): Flex-cut muss auch für offene Linien gehen (nicht geschlossene Konturen), z. B.
     Abrisslinien bei Aufklebern. Folgen für den Bau: PrimeView-Konturen sind bisher Flächen-Formen (geschlossen) –
     für Flex-cut zusätzlich offene Linien als eigene Konturart (Bézierpfad, Punkte/Knoten bearbeitbar, verschieben/
     transformieren, entfernen, kopieren wie andere Konturen); ohne Überfüllung, ohne Versatz/Ecken/Löcher; offene
     Thru-cut-Linien aus der Datei werden NICHT per Toleranz geschlossen, sondern bleiben offene Flex-cut-Linien (nicht
     rot als „offene Schneidelinie“ markieren). Anlegen: „Linie übernehmen“ für markierte offene Pfade mit Art Flex-cut;
     dazu Vorschlag Werkzeug „Linie zeichnen“ (gerade Linie/Polylinie, Umschalt = 0/45/90°, Fang) mit „Als
     Schneidekontur“ – beim Bau mit dem Nutzer klären. Doppelte-Kontur-Warnung auch für offene Linien.
     Vom Nutzer bestätigt (12.12.2026): Werkzeug „Linie zeichnen“ kommt auf die Liste → eigener Punkt 268.

260. Spiegeln horizontal/vertikal im Bearbeiten-Modus (Skalieren/Drehen) (Nutzer, 11.12.2026). Vorschlag (noch nicht
     bauen): zwei Schaltflächen „Horizontal spiegeln“ / „Vertikal spiegeln“ in der Transformationsleiste (neben Drehen),
     dazu im Rechtsklickmenü der Auswahl; Kürzel wie CorelDRAW Strg+Umschalt+H / Strg+Umschalt+V (prüfen, ob frei).
     Spiegelachse durch den Bezugspunkt bzw. freien Drehpunkt (sonst Mitte der Auswahl); umgesetzt als Matrix
     (−1 0 0 1 bzw. 1 0 0 −1) im Block über `vecedit.transform` – Vektorobjekte, Bilder, Verläufe, Text in Kurven,
     PrimeView-Schneidekonturen (Form mit `cutshape.move`/Bézierknoten); ein Rückgängig-Schritt, Mehrfachauswahl um
     die gemeinsame Achse. Drehwinkel je Objekt (`obj_meta["angle"]`) beim Spiegeln anpassen (−Winkel). Zuweisungen
     (Weiß/Lack/Kontur) ziehen mit wie beim Drehen.

261. Überfüllung nach „Zuschneiden und skalieren“ (Nutzer, 11.12.2026, RollUp_FloorVibration2, Screenshot: am rechten
     Rand neben der Kopfzeile läuft in der Überfüllung nur das Grau weiter, weiße Trennlinie/hellblauer Bereich nicht).
     Nachstellung mit 1.15.18 (Seitenrand-Überfüllung 3 mm, mit und ohne Seitenrechteck-Kontur): Überfüllung in der
     Datei und in der Anzeige korrekt – Ursache beim Nutzer noch unklar, gespeicherte Datei angefragt.
     Dabei gefunden (FEHLER): `bleed.raster_ops` scheitert auf Seiten mit MediaBox-Ursprung ≠ 0 (nach Zuschneiden mit
     Überfüllung: MediaBox −8,5/−8,5 …) an `page.set_cropbox(page.mediabox)` („CropBox not in MediaBox“, PyMuPDF-
     Koordinaten) – der Fehler wird verschluckt, „gerastert“/„automatisch“ fällt still auf Vektor zurück.
     Wunsch: „Verfahren“ (automatisch/Vektor/gerastert) auch im Dialog „Zuschneiden und skalieren“ wählbar (bisher nur
     über den Schneidekontur-Dialog bzw. „Überfüllung an den Seitenrändern …“, globale Einstellung `bleed_raster`).
     Ursache gefunden mit `IDE_Bleed.pdf` des Nutzers (Zuschneiden: Inhalt zuschneiden an, Hintergrund ignorieren aus,
     3 mm, unten 80 mm, keine Kontur, 1.15.18): der graue Hintergrund reicht in der Datei über das Endformat hinaus (echter
     Beschnitt nur für den Hintergrund); `rewrite_source` nahm allen Inhalt außerhalb als „echt“ (forbid) – rechts blieb
     dort nur Grau, die weiße Linie/Bildfläche darüber wurden nicht verlängert.
     GEBAUT in 1.15.19: `recolor._edge_forbid` – Inhalt außerhalb gilt nur dort als echt, wo kein darüberliegendes Objekt,
     das bis an die Endformat-Kante reicht, hin verlängert würde (Verlängerungszone = Kantenstreifen 1 pt innen,
     senkrecht zur Kante auf Überfüllungsbreite gestreckt); `bleed.raster_ops`: CropBox als Rect(mb.x0, 0, mb.x1,
     Höhe) (PyMuPDF-Koordinaten); FitDialog `cb_meth` „Verfahren“ (speichert `bleed_raster`, setzt `bleed.RASTER_MODE`).
     Test: Nutzerdatei ohne Überfüllung neu gerechnet – 1.15.18 Grau, 1.15.19 Weiß/Hellblau am Rand (Vektor und
     gerastert); Regression Konturen (Colandis, GCDT, REA_TTO) pixelgleich zu 1.15.18.

262. FEHLER (Nutzer, 11.12.2026): Strg+R („Befehl wiederholen“, 193) wiederholt Verschieben, aber nicht Drehen.
     Befund im Code (1.15.19): Ziehen an den Griffen (Verschieben/Skalieren/Drehen) läuft über `app._on_xform_done` und
     merkt sich den Befehl (`_remember_cmd("xform", …)`). Drehen über das Feld „Drehen“ der Leiste (`_rotate_to`) und
     X/Y/B/H-Eingaben (`_xf_spin`) rufen `_apply_disp_transform` OHNE `_remember_cmd` – Strg+R wiederholt dann den
     vorherigen Befehl (z. B. das letzte Verschieben). Zusätzlich wäre „Gedreht AUF x°“ als Wiederholung sinnlos (Objekt
     steht schon auf x°).
     Vorschlag Fix: `_rotate_to` merkt die tatsächliche Drehung als „Gedreht um Δ°“ (T mit Fixpunkt = Drehpunkt bzw.
     Bezugspunkt, `_xf_fixpoint`), `_xf_spin` merkt Skalieren (Faktor) bzw. Verschieben (Δ); Wiederholen dreht die neue
     Auswahl um denselben Winkel um ihren Bezugspunkt. Vor dem Bau prüfen, ob auch Drehen per Griff (mit/ohne freien
     Drehpunkt) und per Pfeil-/Tastenkürzel zuverlässig gemerkt wird. Noch nicht bauen (Fehlerbehebung erst auf Nachfrage).

263. Erkannte Schneidekonturen generell in PrimeView-Schneidekonturen umwandeln (Nutzer, 11.12.2026). Festgelegt:
     - Nur Kiss-cut-Namen (CutContour, CutPath, Kiss-cut, Cut … – Liste beim Bau festlegen) werden automatisch zu
       PrimeView-Konturen in CutPath; Vorgabe der Merkliste (`cut_map`) dafür „immer umwandeln“ statt Abfrage.
     - Thru-cut bleibt Flex-cut (Punkt 259: wird PrimeView-Flex-cut-Kontur in Thru-cut, nie CutPath).
     - Andere Werkzeugnamen (Rillen, Falz, Perforation, Fräsen, Laser, Plot …) werden nicht umgewandelt.
     - KEINE Linienzüge: die Umwandlung übernimmt die Bézierkurven der Linie (Form-Kontur mit Bézierknoten,
       `cutshape.with_bez`/`vecedit.subs_to_tuple` wie bei „Knoten bearbeiten“); bisher baut `Document.convert_file_cuts`
       die Form aus den abgeflachten Punkten (`o.subs`) – vor dem Bau umstellen; auch Ausgabe (Kontur, Versatz 0,
       Überfüllungsregion) muss die Kurven schreiben, nicht die Ringe. Beim Schließen offener Linien (Toleranz) Kurven
       erhalten, nur die Stoßstelle anpassen.
     Vorschläge dazu (aus der Antwort, beim Bau bestätigen lassen): im Viewer-Modus (255) keine Umwandlung; Umwandlung
     möglichst erst beim ersten Bearbeiten/Speichern/Übergeben fest einschreiben, damit die Datei nicht schon beim Öffnen
     als geändert gilt; „Doppelte entfernen“ bleibt wie bisher einstellbar.

264. FEHLER (Nutzer, 11.12.2026, Colandis.pdf, 1.15.19): nach „In Einzelobjekte zerlegen“ hängt an jeder neuen Seite
     zusätzlich eine fremde Schneidekontur (z. B. das große Trapez der Ausgangsseite neben der kleinen QR-Seite, in der
     Ansicht außerhalb der Seite sichtbar). Ursache in `Document.split_objects`: Form-Konturen (`sel_shape`, z. B.
     umgewandelte CutPath-Linien) werden für JEDEN Teil übernommen – `nid = nid or cutshape.SHAPE_ONLY` behält sie auch,
     wenn keine zugehörigen Objekte auf der neuen Seite liegen und die Form außerhalb des Rahmens liegt.
     Vorschlag Fix: Form-Kontur nur übernehmen, wenn sie den Rahmen des Teils schneidet (nach `cutshape.move` gegen die
     neue Seite/Box prüfen) bzw. zu den Objekten des Teils gehört; dieselbe Prüfung bei Zuschneiden/Beschneiden
     (`_adopt`/`fit_pages` mit rect) ansehen. Noch nicht bauen (Fehlerbehebung erst auf Nachfrage).

265. „Ausrichten und verteilen“ (Nutzer, 11.12.2026): Seitenrand als Ziel direkt anwählbar machen; den Schalter „An der
     Seite ausrichten (statt am zuletzt angeklickten Objekt)“ (`settings.align_page`, 219) entfernen.
     Vorschlag (noch nicht bauen, Rückfrage offen): im Untermenü je Richtung zusätzlich „… am Seitenrand“ (Links/Rechts/
     Oben/Unten am Seitenrand, Mitte waagerecht/senkrecht auf der Seite) – das Ziel wird pro Befehl gewählt statt über
     einen gemerkten Schalter; ohne „am Seitenrand“ wie bisher am zuletzt angeklickten Objekt (bei nur einem Objekt an
     der Seite). Alternative: Klick auf den Seitenrand mit dem Auswahlwerkzeug macht die Seite zum Bezug (wie ein
     zuletzt angeklicktes Objekt). Strg+R wiederholt mit demselben Ziel; Seitenrand = angezeigte Box (Endformat bzw.
     MediaBox, Ansicht „Alles“: eigentliche Seite).
     Entschieden (Nutzer, 11.12.2026): Variante B – Klick (bzw. Umschalt+Klick zur bestehenden Auswahl) auf den
     Seitenrand mit dem Auswahlwerkzeug macht die Seite zum Bezug wie ein zuletzt angeklicktes Objekt; die normalen
     Ausrichten-Befehle richten dann an der Seite aus. Beim Bau klären/festlegen: Trefferbreite am Rand (± wenige px,
     Vorrang vor Objekten darunter?), Anzeige (Seitenrand hervorgehoben, Statuszeile „Bezug: Seite“), Bezug endet mit
     neuer Auswahl bzw. Klick auf ein Objekt; Klick neben die Seite hebt weiter die Auswahl auf (139). Schalter
     `align_page` entfernen (Einstellung ignorieren).

266. „Bild bearbeiten“ soll das aktuelle Bild bekommen – mit Freistellung (Nutzer, 11.12.2026).
     Befund im Code (1.15.19): (a) Die Vorschau (`app._adjust_sel` → `prep`) liest nur die Pixel (`upscale.read_pixels`)
     und zeigt sie als RGB ohne Transparenz – ein freigestelltes Bild erscheint mit seinem ganzen Hintergrund.
     (b) Gibt es schon eine Anpassung (`Document.img_adjust`), rechnet der Dialog vom Ausgangsbild VOR der ersten
     Anpassung (`rec[1]`, nicht zerstörend). Was danach am Bild geändert wurde, fehlt in der Vorschau und wird beim
     Anwenden überschrieben (z. B. „Farbsaum entfernen“ beim Freistellen, das Bildpixel ändert); die neue SMask selbst
     bleibt erhalten, da `apply_adjust` nur die Bilddaten schreibt.
     Vorschlag: Vorschau, Lupe und Druckgrößen-Ansicht mit der aktuellen SMask (Freistellung) vor Schachbrett bzw. der
     gewählten Hintergrundfarbe wie im Freistellen-Dialog (Ansichten Ergebnis/Weiß/Schwarz/Grau); Histogramm, Auto und
     Pipetten nur über die deckenden Pixel. Freistellen (und andere Schritte, die Bildpixel ändern) machen das aktuelle
     Bild zum neuen Ausgangsbild der Anpassung (die bisherigen Anpassungswerte bleiben eingerechnet bzw. werden
     übernommen) – Rückfrage beim Bau, ob die Anpassung danach als feste Änderung gelten darf.

267. Beschneiden-Werkzeug (C): neben „Anwenden“ und „Abbrechen“ eine Schaltfläche „Entfernen“, die den markierten
     Bereich löscht (Nutzer, 12.12.2026) – Umkehrung von „Anwenden“: Seite bleibt gleich groß, der Inhalt im Rahmen
     verschwindet. Vorschlag (noch nicht bauen, Rückfrage offen): Objekte ganz im Rahmen werden entfernt (wie „Element
     entfernen“, `fitpage.build_deleted`), angeschnittene Objekte werden am Rahmen beschnitten (Beschneidungspfad Seite
     minus Rahmen, even-odd – Objekte bleiben Objekte, Bilder bleiben ganz in der Datei) statt geteilt; gilt wie
     „Anwenden“ für alle markierten Seiten (gleiche Lage zum Bezugspunkt); Entf-Taste bei aktivem Rahmen als Kürzel;
     ein Rückgängig-Schritt. Schneidekonturen/Zuweisungen im Rahmen: mit entfernen bzw. beschneiden (beim Bau klären).
     Entschieden (Nutzer, 12.12.2026): NUR die ganz im Rahmen enthaltenen Objekte löschen; angeschnittene Objekte
     bleiben unverändert (kein Beschneiden). Wörter/Gruppen wie beim Rahmen der Objektauswahl nur, wenn ganz enthalten.

268. Werkzeug „Linie zeichnen“ (Nutzer, 12.12.2026; Anlass Flex-cut-Abrisslinien, Punkt 259). Vorschlag (noch nicht
     bauen): neben Rechteck/Ellipse (eigene Schaltfläche/Taste, z. B. F5 – beim Bau prüfen, ob frei); Klick-Klick bzw.
     Ziehen = gerade Linie, weitere Klicks = Polylinie, Doppelklick/Enter beendet, Esc bricht ab; Umschalt rastet auf
     0/45/90°; Fang wie beim Zeichnen; numerisch über die Zeichenleiste (Länge/Winkel bzw. Endpunkt X/Y). Zeichenleiste
     wie bei Rechteck/Ellipse: Konturfarbe, Konturbreite, „Als Schneidekontur“ mit Art Kiss-cut (CutPath, Vorgabe) /
     Flex-cut (Thru-cut, nicht gemerkt). Als normale Linie ein Vektorobjekt (Kontur, keine Fläche); als Schneidekontur
     eine offene PrimeView-Kontur (259). Ein Rückgängig-Schritt je Linie; danach bleibt die Linie markiert (195).

269. Zu einer CutPath-Kontur (Kiss-cut) eine Thru-cut-Kontur (Flex-cut) mit einstellbarem Abstand hinzufügen
     (Nutzer, 12.12.2026; typisch: Aufkleber mit Anschnitt Kiss-cut und Trägerausschnitt Flex-cut drumherum).
     Vorschlag (noch nicht bauen, setzt 259 voraus): Rechtsklick auf markierte Kiss-cut-Kontur(en) „Flex-cut-Kontur
     hinzufügen …“ und Option im Schneidekontur-Dialog; Dialog: Abstand in mm (positiv = außen, negativ = innen),
     „Ecken abrunden“, „Konturen zusammenfassen“ (überlappende Flex-cut-Konturen mehrerer Aufkleber verschmelzen) bzw.
     je Kontur einzeln. Die Flex-cut-Kontur ist eine eigene PrimeView-Kontur in Thru-cut (Form = Kiss-cut-Form gepuffert,
     als Bézierkurven, vgl. 263), unabhängig weiter bearbeitbar; ohne Überfüllung. Abstand gemerkt (Einstellung),
     Art Thru-cut nur für diesen Vorgang. Doppelte-Kontur-Prüfung: bei Abstand 0 Warnung (deckungsgleich).
     Offen: soll die Flex-cut-Kontur an die Kiss-cut-Kontur gekoppelt bleiben (ändert sich mit, wenn die Kiss-cut-Kontur
     verschoben/versetzt wird) oder unabhängig sein?

Entscheidungen und Bauauftrag (Nutzer, 12.12.2026, „Du kannst bauen“) zu 259–269:
- 259: CutPath nur als Vorgabe beim Anlegen (kein Vorrang bei Überlagerung); Warnung bei „In PrintFactory Layout
  öffnen“, wenn Flex-cut-Konturen enthalten sind (Angebot: im Editor öffnen).
- 262: gedreht wurde per Feld „Drehen“ (Ursache wie gefunden).
- 263: im Viewer-Modus keine Umwandlung; Umwandlung erst beim ersten Bearbeiten/Speichern/Übergeben fest einschreiben.
- 266: in Ordnung – nach dem Freistellen wird das aktuelle Bild das neue Ausgangsbild (Anpassung davor fest).
- 267: ja – Schneidekonturen/Zuweisungen ganz im Rahmen werden mit entfernt.
- 269: Flex-cut-Kontur wandert mit der Kiss-cut-Kontur mit, ist aber einzeln entfernbar.
- Bauauftrag für 259, 260, 262–269 (261 und 255–258 bereits in 1.15.19).

GEBAUT in 1.16.0 (12.12.2026, auf 1.15.19, noch nicht freigegeben) – 259, 260, 262–269:
- 259 Flex-cut: Einstellung `cut_flex_spot` (Vorgabe „Thru-cut“, Einstellungen › Schneidekontur „Flex-cut“),
  `recolor.flex_default/is_flex_name`, Ersatzfarbe `FLEX_LAB` (grün). Auswahl „Art“ (`_art_combo`) im Schneidekontur-
  Dialog (auch Bildumriss, Linie übernehmen) und in der Zeichenleiste (`dr_art`), Vorgabe immer Kiss-cut, nicht gespeichert
  (`_cut_art` gilt nur für den einen Vorgang); Hinweis „Layout kennt keine Flex-cut-Parameter“ im Dialog. Bearbeiten-Dialog
  (`_edit_cut_units`) schaltet die Art um (Spotfarbe wechselt, Werte bleiben). Hervorhebung grün (`canvas.FlexPts`,
  `CUT_FLEX`), offene Thru-cut-Linien der Datei nicht rot. `_check_foreign_cuts`: Flex-Namen nie umwandeln. Kombinieren
  und Gruppieren nur innerhalb einer Art (`_unit_art`). „In PrintFactory Layout öffnen“ mit Flex-cut: Warnung mit „Im
  Editor öffnen …“ / „Trotzdem in Layout“ (`_has_flex`). Offene Linien: neue Konturart `cutshape.LINE` (nur Bézierknoten,
  `line_desc/line_geom/line_area`), Einheit mit "open" in `cut_units`, Knoten bearbeiten offen (`_apply_cut_nodes`),
  Transformieren/Entfernen/Zerlegen (`clip_to`) wie Form-Konturen; Ausgabe eigenes Ziel ("SELO", Name) ohne Überfüllung.
  „Linie übernehmen“ mit Art Flex-cut: offene Linien werden offene Konturen (`convert_file_cuts(open_as_line=True)`),
  keine Toleranz-Schließung. Thru-cut-Linien der Datei bleiben Datei-Linien (grün), Umwandeln über „Linie übernehmen“.
- 260 Spiegeln: `_mirror` (Achse = freier Bezugspunkt bzw. Mitte), ⇆/⇅ in der Leiste, Rechtsklick, Strg+Umschalt+H/V,
  Drehwinkel −Winkel, Strg+R wiederholt.
- 262 Strg+R nach Drehen per Feld: `_rotate_to` und `_xf_spin` merken den Befehl (`_remember_cmd`).
- 263 Bézier-Ausgabe: `rewrite_source(curves=)` / `_merge_selection` mit Teilen (`_cut_pieces_ops`): Form-Konturen ohne
  Abstand mit Bézierknoten (`cutshape.out_curves`) und offene Linien als Kurven, sich überlappende Teile weiter vereinigt;
  umgewandelte Farbregel-Konturen über `recolor.conv_curves`; `convert_file_cuts` behält die Bézierknoten (`_file_bez`,
  nur ohne Überlappung/ohne verkettete Ringe). Automatische Umwandlung bekannter Kiss-cut-Namen (`recolor.KISS_NAMES`,
  Merkliste „nie“ gilt) aufgeschoben in `doc.pending_conv`: nach der ersten Bearbeitung (`_after_change`, mit ihr ein
  Rückgängig-Schritt), vor Speichern/Drucken/Übergabe (`_flush_cut_conv`); im Viewer-Modus nicht. Andere Namen wie bisher
  mit Rückfrage (dann sofort).
- 264 Zerlegen: `cutshape.clip_to` – jedes Teil nur seine Konturen (Colandis: 8 Teile je 1 Kontur statt 8).
- 265 Seitenrand als Ausrichteziel (`canvas._page_edge_at/_page_ref_ok`, `_sel_last=("page", uid)`, orange gestrichelt);
  Menüpunkt „An Seite ausrichten“ entfernt.
- 266 Bild bearbeiten mit Freistellung (`_with_alpha`, Schachbrett), nach dem Freistellen `img_adjust` der Bilder verworfen.
- 267 Beschneiden: „Entfernen“/Entf löscht ganz enthaltene Objekte und Schneidekonturen (`_crop_remove`), ein Schritt.
- 268 „Linie zeichnen“ (F5, `a_line`): `canvas` Linienzug (aufziehen/Klicks, Doppelklick/Enter/Rechtsklick beendet,
  Rücktaste, Umschalt 45°, Fang), Zeichenleiste Start/Länge/Winkel, Konturobjekt (`V.append_shape`, bleibt markiert) bzw.
  offene Schneidekontur mit Art.
- 269 „Flex-cut-Kontur hinzufügen …“ (Rechtsklick auf Kiss-cut-Kontur): `Document.add_flex_companions`, Kopplung
  `cut_links` (im Rückgängig-Schnappschuss, 12. Element), Abgleich in `set_cut_edits` (`_sync_links`): folgt Form/Abstand/
  Objekten der Kiss-cut-Kontur, wird mit ihr entfernt, einzeln entfernbar, eigener Abstand änderbar (delta). Einstellungen
  `flex_off_mm` (3), `flex_round`. Warnung bei 0. Überlappende Flex-cut-Konturen werden beim Schreiben verschmolzen
  (keine Option „einzeln“ – sonst doppelter Schnitt).
- Tests: Spiegeln/Strg+R, Zerlegen Colandis, Ausrichten Seitenrand, Bild bearbeiten, Beschneiden-Entfernen, Bézier-Ausgabe
  (Ellipse/Rechteck, Colandis), automatische Umwandlung CutContour → CutPath mit Kurven (aufgeschoben, ein Rückgängig-
  Schritt mit der ersten Bearbeitung), Linie zeichnen (Objekt, Linienzug, Zahlen, Flex-cut-Linie), Linie übernehmen
  Flex-cut (offen + geschlossen), Art-Umschaltung, Flex-cut-Kopplung (Abstand folgt, eigener Abstand, Entfernen, Undo);
  Überfüllungs-Regression 1.15.19 ↔ 1.16.0 ohne Unterschied.

## Rückmeldungen nach PrimeView 1.16.0 (12.12.2026; 260, 265, 267, 270, 271 gebaut in 1.16.1, noch nicht freigegeben)

260 (Nachbesserung). Spiegeln: Schaltflächensymbole ⇆/⇅ etwas größer. Spiegelachse = gewählter Bezugspunkt (9 Punkte,
     `_anchor("xf")`), z. B. „links Mitte“ → Spiegelung an der linken Kante; freier Drehpunkt hat weiter Vorrang, „Mitte“
     wie bisher. Umschalt + Schaltfläche (auch Umschalt beim Kürzel/Menü „… mit Kopie“) spiegelt eine Kopie, das
     Original bleibt (wie CorelDRAW „Kopie anwenden“); ein Rückgängig-Schritt; Strg+R wiederholt mit Kopie.

265 (Nachbesserung). Ausrichten am Seitenrand auch für freie Schneidekonturen (Form-Konturen ohne Objekt). `_align_core`
     kennt freie Konturen schon (Punkt 254); vermutlich verliert der Klick auf den Seitenrand die Kontur-Markierung bzw.
     `_page_ref_ok` prüft nur die Objektauswahl – beim Bau prüfen.

267 (Nachbesserung). Beschneiden „Entfernen“: den markierten Bereich auch aus dem Hintergrundbild entfernen – Bilder,
     die den Rahmen nur teilweise überdecken, bekommen im Rahmen transparente Pixel (Maske wie beim Freistellen, 266/
     `imgedit`), Bild bleibt sonst unverändert. Vorschlag: nur Bilder; angeschnittene Vektorobjekte bleiben (Entscheidung
     12.12.2026). Offen: transparent (Vorschlag) oder weiß füllen? Nur Bilder ganz unten („Hintergrund“) oder alle
     angeschnittenen Bilder?

270. Vorschau bei Knotenbearbeitung/Ecken bearbeiten (Nutzer, 12.12.2026). Vorschlag: Dialoge „Ecken abrunden/mit Kerbe/
     abschrägen“ (Objekte und Knoten) und „Rundungen schärfen“ als eigener Dialog mit Wertfeld und Häkchen „Vorschau“:
     Ergebnis als Überlagerung (gestrichelt bzw. halbtransparent) live auf der Seite, erst OK schreibt (ein Schritt);
     Berechnung im Hintergrund entprellt (~150 ms). Offen: welche Funktionen genau (nur Ecken oder auch weitere Knoten-
     werkzeuge, z. B. Glätten/Vereinfachen)?

271. Drehen mit Kopie (Nutzer, 12.12.2026). Vorschlag: gleiches Prinzip wie 260 – Umschalt + Enter im Feld „Drehen“ bzw.
     Umschalt + Drehen-Schaltfläche dreht eine Kopie; Strg+R wiederholt (Kopie der Kopie, gleicher Drehpunkt) → z. B.
     8 × 45° als Rosette. Optional Feld „Kopien“ (Anzahl) für einen Schritt. Allgemein „mit Kopie“ auch für Skalieren/
     Verschieben über die Felder (vorschlagsweise gleich mitbauen).

Entscheidungen und Bauauftrag (Nutzer, 12.12.2026, „direkt bei 1.16.0 weiterbauen“): 260 ok wie vorgeschlagen; 271
auch für Skalieren und Verschieben; 267 transparent, alle angeschnittenen Bilder; 270 auch bei den anderen
Knotenwerkzeugen, wo nützlich und gut umsetzbar.
GEBAUT in 1.16.1 (12.12.2026, auf 1.16.0):
- 260: `_mirror(cv, horiz, copy=None)` – Achse durch `_anchor("xf")` bzw. freien Drehpunkt (fix "rel"/"abs" für
  Strg+R), Umschalt (`_shift_held`) bzw. Menü „… spiegeln mit Kopie“ = Kopie; Schaltflächen 42 px, Schrift ×1,6.
- 271: `_xf_apply(cv, T, txt, copy)`; `_rotate_to(…, copy)`, `_xf_spin` mit Umschalt+Enter; `_remember_cmd(copy=)`;
  `_repeat_cmd` wiederholt Kopien auch bei nur freien Schneidekonturen.
- 265: Seitenrand-Bezug für freie Konturen: `_osel_pick` zeichnet über `_draw_csel` (oranger Rahmen dort),
  `clear_cut_selection` beendet den Bezug, Tasten L/R/T/B/C/E/P (`_cut_align_key`, `_on_obj_key`), Untermenü
  „Ausrichten und verteilen“ im Kontur-Rechtsklickmenü.
- 267: `_crop_clear_images` – angeschnittene Bilder: Rahmen per inverser CTM in Pixel (PIL-Polygon), SMask = vorhandene
  Maske × außerhalb (`imgedit.alpha_of/set_smask` über `edit_images`, Präfix ausschnitt_), `img_adjust` verworfen.
- 270: `_preview_value` (Wertfeld, Häkchen „Vorschau“ – Einstellung `tool_preview`, entprellt 150 ms,
  `canvas.set_tool_preview` rot gestrichelt) für Ecken abrunden/Kerbe/Fase, Rundungen schärfen, Glätten (ganze
  Objekte); Knoten-Editor `_corner_preview` live. Glätten/Knoten transformieren im Editor hatten schon Vorschau;
  „Ecke schärfen“, Ausrichten, Zusammenführen ohne Wert → keine Vorschau nötig.
- Tests: Spiegeln mit Kopie an linker/rechter Kante (Objekte und freie Kontur), Strg+R-Kette, Drehen mit Kopie ×3,
  Verschieben mit Kopie, Seitenrand-Ausrichten freie Kontur, Bild halb im Rahmen → linke Hälfte transparent,
  Vorschau Ecken (4 Ecken) und Knoten-Editor (2 Ecken); Regression 1.16.0 ↔ 1.16.1 ohne Unterschied.

## Rückmeldungen nach PrimeView 1.16.1 (12.12.2026; 271, 272, 273 gebaut in 1.16.2, noch nicht freigegeben)

260, 265, 270: ok (Nutzer, 12.12.2026).

271 (Nachbesserung, FEHLER): Umschalt+Enter in den Feldern wirkt praktisch nicht – die Zahlenfelder übernehmen den
     getippten Wert schon nach 0,45 s Tipp-Pause (`pf_style._InputHelper._live`, LIVE_DELAY_MS), dann ändert Umschalt+Enter
     nichts mehr. Vorschlag: umschaltbare Schaltfläche „Kopie“ in der Objektleiste (hervorgehoben, wenn an): erste
     Übernahme in einem Feld erzeugt eine Kopie, weitere Übernahmen im selben Feld (bis Enter/Verlassen) verändern diese
     Kopie (absolute Werte); ⇆/⇅ und Strg+R mit Kopie; Umschalt+Enter entfällt (Umschalt+Klick auf ⇆/⇅ bleibt).
     Entschieden (Nutzer, 12.12.2026): „Kopie“ geht beim Aufheben der Auswahl aus.

272. Zwei Bildteile zu einem Bild zusammenfassen (Nutzer, 12.12.2026). Vorschlag (noch nicht bauen): Rechtsklick bei
     zwei (oder mehr) markierten Bildern „Bilder zusammenfassen“. Neues Bild über den gemeinsamen Rahmen (Seiten-
     koordinaten), Pixel der Teile hineinkopiert: gleiche Auflösung, Farbraum, ohne Drehung und auf dem Pixelraster →
     verlustfrei (nur kopieren); sonst auf die höhere Auflösung umgerechnet. Überlappung: das obere Bild gewinnt; Lücken
     transparent (SMask); vorhandene Freistellungen, sichtbare Ausschnitte (Beschneiden) und Anpassungen („Bild
     bearbeiten“) fließen ein. Gleicher Farbraum nötig (RGB/CMYK/Grau, ICC des unteren Bildes); Sonderfarben-Bilder
     (Separation/DeviceN) nicht. Ergebnis an der Stelle des oberen Bildes in der Stapelfolge, Zuweisungen
     (Weiß/Lack/Kontur) wandern mit; ein Rückgängig-Schritt. Kompression: Flate (verlustfrei), JPEG-Quellen optional
     wieder JPEG.
     Entschieden (Nutzer, 12.12.2026, Screenshot RollUp: Person im Reinraumanzug aus zwei Bildteilen – großes Bild plus
     unteres rechtes Stück, soll als ein Bild bearbeitet werden): Lücken transparent; verschiedene Farbräume ablehnen;
     immer verlustfrei (Flate). Ergebnis sieht aus wie vorher (oberes Teil gewinnt in der Überlappung, auch mit weißem
     Hintergrund).

273. Linke Seitenleiste mit Pfeil ein-/ausblendbar (Nutzer, 12.12.2026).

Bauauftrag (Nutzer, 12.12.2026): „1.16.2 auf 1.16.1 aufbauen“.
GEBAUT in 1.16.2 (12.12.2026):
- 271: Schaltfläche `xf_copy` „Kopie“ (pink, wenn an); `_copy_mode(key)` – erste Übernahme im Feld = Kopie, weitere im
  selben Feld verändern die Kopie, `editingFinished` beendet (`_copy_field_done`); ⇆/⇅ und Strg+R mit Kopie, wenn an;
  aus beim Aufheben der Auswahl (`_copy_off_check`, 400 ms verzögert, Objekt- und Konturauswahl). Umschalt+Enter
  entfernt; Umschalt+Klick auf ⇆/⇅ bleibt.
- 272: neues Modul `imgmerge.py` (collect/plan/compose/check_top/write_into), Rechtsklick „Bilder zusammenfassen“
  (`_merge_images`): Raster exakt (gleiche Auflösung, ungedreht, Ecken auf dem Raster → Pixel kopiert) bzw. PIL-AFFINE
  bilinear auf die höchste Auflösung; „über“-Mischung unten → oben mit SMask und sichtbarer Fläche (o.geom) je Teil;
  /Decode-Umkehr berücksichtigt; Ergebnis Flate ins obere Bild-XObject (`edit_images`), Aufrufe per `_wrap_do` auf
  den neuen Rahmen, übrige Bilder gelöscht, ein Rückgängig-Schritt. Abgelehnt: verschiedene Farbräume, Bilder in
  Formen/Inline, oberes Bild mit Clip, > MAX_PIXELS. Rückfrage bei Objekten zwischen den Bildern. build.bat:
  hidden-import primeview.imgmerge. `imgedit._wrap_do` schreibt Matrizen jetzt mit 10 Stellen (Decimal) statt 6.
  Zuweisungen der unteren Bilder entfallen (die des oberen bleiben).
- 273: `panel_arrow` (14 px, ◀/▶) links neben der Arbeitsfläche, schaltet `a_panel` (F9).
- Nachgebessert in 1.16.2 (gleiche Nummer, 12.12.2026, Rückmeldung Nutzer: Meldung „oberes Bild durch Clip-Pfad
  beschnitten“ bei der Reinraum-Person; Pfeil nicht gefunden – war unsichtbar, nur ein leerer Streifen):
  272 `imgmerge.unclip_do`: eigener Clip des oberen Bildes (äußerste q…Q-Gruppe, die nur dieses Bild malt) wird
  entfernt, das Sichtbare steckt schon in der Maske; Prüfung danach (Fläche des neuen Bildes), sonst alles zurück und
  Hinweis (Clip betrifft auch andere Objekte). 273 jetzt wie der Objektmanager rechts: ◂ in der Titelzeile „Seiten“,
  eingeklappt schmale Werkzeugleiste `pages_side` mit ▸ am linken Rand (Vollbild/Kiosk blendet sie aus).
  Tests: oberes Bild mit eigenem Rahmen-Clip → zusammengefasst, Render identisch; gemeinsamer Clip → abgelehnt, nichts
  geändert.
- Tests: Kopie-Schaltfläche (Tippen „3“, Pause, „30“ → eine Kopie; neues Feld → neue Kopie; Strg+R; aus nach
  Aufheben), Zusammenfassen exakt/Überlappung mit Lücke/halbe Auflösung (Render-Vergleich 0 / 0 / max 2), Undo,
  Pfeil/F9; frühere Tests 1.16.0/1.16.1 und Überfüllungs-Regression ohne Unterschied.

274. Kombinationen im PrintFactory Editor erhalten (Nutzer, 12.12.2026, `Plakat_Frühlingskonzert_Thru-cut_layout.pdf`):
     Lackfläche kommt als ein Objekt an (1.8.9), die übrigen in PrimeView kombinierten Objekte (zwei orange Rechtecke,
     ehemaliger Text) als Einzelelemente; Buchstaben behalten ihre Punzen. Gewünscht: Kombinationen kommen im Editor so an,
     wie sie in PrimeView angelegt sind – auch kombinierte Elemente mit Lack und Weiß.
     Befund in der Datei: PrimeView schreibt die Kombinationen schon als EINEN Pfad (Druck: f mit 9, 61, 143 Teilpfaden;
     Lack: f mit 60 Teilpfaden) – das Zerlegen geschieht beim Import im Editor. Unterschiede Lack ↔ Druck: Lack in
     Separation + Überdrucken, direkt auf der Seite; Druck in ICC-RGB (PVv0) unter drei verschachtelten Clips (W n,
     Zeichenfläche der Vorlage) mit cm. Vermutung: der Editor zerlegt beim Anwenden der Clips bzw. je Farbraum.
     Testdatei `Kombinationstest_Editor.pdf` an den Nutzer (8 Varianten je EIN Pfad aus 3 Quadraten + O mit Loch:
     RGB, RGB+Clip, ICC-RGB, ICC-RGB+verschachtelte Clips+cm, CMYK, Spot, Spot+Überdrucken, f*).
     Ergebnis (Nutzer, 12.12.2026): alle Kombinationen bleiben im Editor erhalten → der Editor zerlegt nicht.
     Ursache gefunden: die Aufbereitung „Gleichfarbige Objekte verschmelzen“ (`cutprep.prepare`) schreibt jedes Polygon
     einer verschmolzenen Gruppe als eigenes Objekt (`for poly in polys: … f*`) – Plakat: „verschmolzen: 5 → 283 Objekte“;
     Korrektur (Nutzer, 12.12.2026: auch ohne „verschmelzen“ aufgelöst): JEDE der vier Aufbereitungs-Optionen
     (verschmelzen, verdeckte entfernen, weiß aussparen, glätten) baut die Seite neu auf und schreibt je Polygon ein
     Objekt (Plakat: verdeckte/glätten allein 202 Objekte); nur ohne alle vier bleiben die 8 Pfade. Lack/Weiß werden seit
     1.8.9 durchgereicht, daher ein Objekt.
     Vorschlag: Herkunft der Polygone verfolgen – Polygone, die aus demselben Ausgangsobjekt (Kombination) stammen oder
     durchs Verschmelzen verbunden wurden, als EIN Pfad (ein f*) schreiben; nicht zusammengehörige Objekte gleicher Farbe
     bleiben getrennt. Gilt für Editor, CorelDRAW und CoCut (gemeinsame Aufbereitung). Noch nicht bauen.

275. Zeichenwerkzeuge: Start-/Endpunkt fangen (Objekte und Seitenrand) (Nutzer, 12.12.2026).
276. Pipette bei „Farbe zuordnen“ (Nutzer, 12.12.2026).
277. Warnung bei „In PrintFactory Layout öffnen“ für Thru-cut entfernen – in der neuen Layout-Version sind die
     Thru-cut-Parameter einstellbar (Nutzer, 12.12.2026).

Bauauftrag (Nutzer, 12.12.2026): 274 „Ja, und auch die Kombinationen von Lack und Weiß so erhalten wie in PrimeView“,
dazu 275–277 in 1.16.3.
GEBAUT in 1.16.3 (12.12.2026, auf 1.16.2):
- 274: `cutprep.prepare` schreibt je Gruppe (ein Ausgangsobjekt bzw. durchs Verschmelzen verbundene Objekte aus
  `corel._weld_groups`) EINEN Pfad mit allen Polygonen und einem f* statt je Polygon ein Objekt. Plakat: verschmelzen
  283 → 7 Pfade, verdeckte/glätten 202 → 8; Weiß/Lack (seit 1.8.9 durchgereicht) bleiben je Seite und Spotfarbe eine
  Kombination. Render-Vergleich 1.16.2 ↔ 1.16.3 (Colandis, Design, Praxisschild, Herbstmarkt, EKS, Wappen, Guacamole,
  Plakat): nur Kantenglättung (max. 16/255, kein Pixel > 40). Gilt für Editor, CorelDRAW, CoCut.
- 275: `snap.SnapBase` – Endpunkte und Mittellinie offener Teilpfade von Konturen (Art „Endpunkt“, Vorrang vor
  gleichauf liegenden Punkten); `canvas._draw_point` mit `snap_at` und Vorrang für Objekte unter dem Zeiger
  (`_objs_under`), Linienzug-Startpunkt zum Schließen („Startpunkt“, Klick darauf schließt → geschlossener Pfad bzw.
  Form-Kontur mit Bézier); Fangmarke schon vor dem ersten Klick (`_draw_hover`).
- 276: `SpotPickDialog(picker=)` mit „⌖ Pipette“ (grabMouse wie im Farben-Dialog), `app.pick_page_color`: oberstes
  Objekt unter dem Klick, Fläche vor Kontur → Spotfarbe (in der Bibliothek suchen), CMYK/RGB/Grau-Werte in die Felder;
  in „Farbe zuordnen“, Farbe neuer Formen und Umriss.
- 277: Layout-Warnung entfernt (`_has_flex` bleibt ungenutzt), Hinweistexte (Art-Auswahl, Einstellungen, Flex-cut
  hinzufügen, Statuszeile Linie) ohne „Layout kennt keine Parameter“.
- Tests: Plakat/Testdateien Aufbereitung, Endpunkt-Fang, geschlossener Linienzug (Objekt und Form-Kontur), Pipette
  CMYK/Spot, frühere Tests 1.16.0–1.16.2, Überfüllungs-Regression ohne Unterschied.
- Nachgebessert in 1.16.3 (gleiche Nummer, Rückmeldung Nutzer 12.12.2026, `Plakat_Frühlingskonzert_kombi.pdf`: „Passt,
  bis auf 274 – die Lackfläche wird wieder in einem Element übergeben und nicht für Text und Rechtecke getrennt“):
  Weiß/Lack je Element (ersetzt Punkt 26 „alle Weiß/Lack einer Seite ein Objekt“ für Auswahl-Zuweisungen):
  `objsel.element_shapes` (je Objekt/Kombination, Teil einer aufgehobenen Kombination, Wort), `document._apply_rules`
  gibt sie als `curves[("FILLPARTS",)+k]` mit, `recolor._merge_selection` sammelt je Ziel/Seite Flächen
  (`_fill_pieces_ops`): je Gruppe sich überlappender Elemente ein Pfad (f), sich nur berührende bleiben getrennt;
  Farbregel-Flächen bleiben eine Fläche. Test: Lack auf zwei Objekte → zwei Pfade in der Ansicht und nach der
  Editor-Aufbereitung (je eigener Block).

278. Lack und Weiß konsequent „Varnish“ und „White“ nennen (Nutzer, 12.12.2026, noch nicht bauen). Anlass: Test
     `Varnish_White_Test.pdf` – der PrintFactory Editor erkennt die Spotfarben „Varnish“ und „White“, ordnet sie den
     Kanälen Varnish/White zu – kein Spotfarben-Mapping mehr nötig (RDG_GLOSS muss im Editor von Hand auf einen Kanal
     gelegt werden). Ebenen legt der Editor nicht automatisch an (eigene Anweisungen je Weiß-Methode) – so in Ordnung.
     Stand: PrimeView schreibt RDG_GLOSS (Lack) und RDG_WHITE (Weiß) – `recolor.SHAPE_DEFAULT`, dazu Stellen in corel,
     layers, outline, recolor_dialog, render, viewlayers (14 Fundstellen). Vorschlag: neue Zuweisungen schreiben
     „Varnish“/„White“ (Alternativfarbe Lab wie bisher, rosa/mint), Texte in Menüs/Dialogen/Statuszeile/LIESMICH
     („Lack (Varnish)“, „Weiß (White)“); Erkennung beim Öffnen bleibt für alle Schreibweisen (RDG_GLOSS, RDG_WHITE,
     Lack, Gloss, Weiß … laut `outline.finish_kind`).
     Entschieden (Nutzer, 12.12.2026): Dateien mit RDG_GLOSS-/RDG_WHITE-Flächen automatisch umbenennen (in Varnish/
     White, beim Speichern und bei allen Übergaben). ProofView: Erkennung von Varnish/White beim Bau prüfen;
     pf_style/spotlib unverändert. Noch nicht bauen.

279. Speicherverwaltung: PrimeView wird langsamer, je länger an einer Datei gearbeitet wird (Nutzer, 12.12.2026,
     noch nicht bauen). Bisher kein eigener Punkt (nur Tempo je Schritt: 223/224). Befund im Code: die meisten
     Zwischenspeicher sind begrenzt (objsel 12 Seiten/_GEO_CACHE 60000, snap, Schweißen 40, Unhint 200, Fitpage 6,
     Schneidelinien 120); wachsen ohne Grenze: `Document.sources` (jede Bearbeitung eine neue Quelle mit Scan,
     Varianten und Anzeige-Kopien; nur über Rückgängig – bis 200 Schritte – erreichbar), `Source.variants`,
     `render._finish_cache` (je Datei), temporäre PDF-Fassungen auf der Platte; dazu MuPDF-/Qt-Seitenbilder je Quelle.
     Vorschlag: (1) Diagnose – Hilfe › „Speicher/Leistung …“: Arbeitsspeicher des Prozesses, Anzahl Quellen/Fassungen,
     Rückgängig-Schritte, Größe der Zwischenspeicher, temporäre Dateien (Anzahl/MB), Dauer des letzten Neuaufbaus; optional
     Protokoll je Bearbeitungsschritt. (2) Aufräumen – Quellen, die von keiner Seite und keinem Rückgängig-/Wiederholen-
     Schritt mehr benutzt werden, samt Scan, Varianten, Zwischenspeichern und temporären Dateien freigeben; Rückgängig auf
     z. B. 50 Schritte bzw. nach Speicherbedarf begrenzen (Einstellung); `_finish_cache`/Varianten je Quelle begrenzen;
     MuPDF-Dokumente alter Fassungen schließen. Erst messen (1), dann gezielt (2).
     Beobachtung des Nutzers (12.12.2026, Screenshots): Plakat_kombi bei Zoom 1958 % – Skalieren eines einfachen
     Vektorelements „dauert eine Ewigkeit“, Fenster „Keine Rückmeldung“, PrimeView 1243 MB (nach Neustart 224 MB).
     Nachgestellt (offscreen, Plakat, Breite 6× um 5 % geändert): Zoom 100 % 270–277 MB; Zoom 1958 % 1,8–2,8 GB.
     Ursachen gefunden: (a) Grundbild der Seite bis 36 Mio. Pixel (`render.MAX_PIXELS`) – bei kleiner Seite und hohem
     Zoom wird nach JEDER Bearbeitung die ganze Seite mit 6920 × 4812 px neu gerendert (PIL → QImage → QPixmap, je
     ca. 130 MB, mehrere Kopien gleichzeitig), obwohl der Detailausschnitt den sichtbaren Teil ohnehin scharf zeigt.
     (b) Speicherleck: `render.PdfOpener` (Render-Thread, lebt bis zur nächsten Farbeinstellung) hält jedes je geöffnete
     Dokument offen – jede Bearbeitung erzeugt neue Dateien (Fassung + Schicht-Dateien base/varnish/white …), dazu
     je Datei ein pikepdf-`PagePatcher`; nach 16 Schritten 35 MuPDF- und 34 pikepdf-Dokumente offen.
     Test-Fix (nur Versuch, nicht ausgeliefert): Grundbild höchstens 8 Mio. Pixel (`canvas.MAX_BASE_PIXELS`, Details
     über den Ausschnitt wie bisher) und `PdfOpener` mit LRU (höchstens 10 offene Dokumente, ältere samt Patcher/Boxen
     geschlossen) → Zoom 1958 %: 0,4–0,7 GB statt 1,8–2,8 GB, offene Dokumente bleiben bei 11; Rest-Anstieg ca.
     15 MB/Schritt (alte Fassungen für Rückgängig, Speicherverwaltung von Python/Qt) – mit (2) aus dem Vorschlag
     (nicht mehr erreichbare Fassungen freigeben, Rückgängig begrenzen) weiter angehen.

Bauauftrag (Nutzer, 12.12.2026): „baue 1.16.4 mit 278 (Varnish/White) und 279. 30 Schritte zurück sind ausreichend.“
GEBAUT in 1.16.4 (12.12.2026, auf 1.16.3, noch nicht freigegeben):
- 278: `recolor.SHAPE_DEFAULT` GLOSS „Varnish“ (Lab 77/29/6), WHITE „White“ (83/−33/−4); `_shape_target` bzw.
  `RecolorDialog._shape_name` ohne Bibliotheks-Lookup für Lack/Weiß; `recolor.FINISH_RENAME` +
  `rename_finish_spots` (über `_rename_spots`) in `Document.write` → gilt für Speichern und alle Übergaben (Layout,
  Editor/CorelDRAW/CoCut über die Aufbereitung). Texte im Farben-Dialog angepasst. ProofView erkennt Varnish/White
  bereits (WHITE_RE/VARNISH_RE) – unverändert.
- 279: (a) `canvas.MAX_BASE_PIXELS = 8e6` für das Grundbild (bisher `render.MAX_PIXELS` 36e6), Details über den
  Ausschnitt; (b) `render.PdfOpener` LRU (`MAX_DOCS = 10`, `_evict` schließt Dokument + PagePatcher, räumt Boxen/
  Patch-Mengen), `RenderWorker.opener` für die Anzeige; (c) `Document.UNDO_MAX = 30`, `_UndoList` (len zählt
  weggefallene Schritte mit – squash_undo/„seitdem geändert“ bleiben stimmig, `squash_undo` rechnet um),
  `prune_sources` nach Wegfall/Leeren von Wiederholen (Scan, Varianten, `_finish_cache`, BLEED_BOUNDS/GROWN je Datei;
  Liste behält Plätze); (d) Datei › „Speicher und Leistung …“ (`_mem_dialog`, `_mem_stats`, `_proc_rss_mb` mit
  psutil/Windows-API//proc, „Aufräumen“ = `_mem_cleanup`: prune, `worker.release`, objsel-Zwischenspeicher, gc).
  `Document.last_apply_s` (Dauer `_apply_rules`).
  Test Plakat Zoom 1958 %, 34 Skalier-Schritte: 0,55–0,99 GB (vorher 1,8–2,8 GB), offene Dokumente konstant 10,
  Rückgängig 30 (len 34), Fassungen im Speicher sinken nach Erreichen der Grenze; squash nach Wegfall geprüft;
  Umbenennen RDG_GLOSS/RDG_WHITE → Varnish/White beim Schreiben, neue Zuweisungen Varnish/White; frühere Tests und
  Überfüllungs-Regression ohne Unterschied. Temporäre Dateien werden weiter erst nach einem Tag beim Start gelöscht.

Fehlermeldung (Nutzer, 12.12.2026): „Farben ersetzen funktioniert nicht mehr korrekt. Es wurde nur eine Farbe
ausgewählt, aber alles mit Lack belegt.“ – Bauauftrag: „Ja, baue 1.16.5“.
GEBAUT in 1.16.5 (12.12.2026, auf 1.16.4, Fehlerbehebung, noch nicht freigegeben):
- Ursache seit 1.16.0 (Punkt 263): `recolor._PAINT` (Zeile 36, Tabelle fürs Ausblenden f/S → n) wurde durch eine
  gleichnamige frozenset weiter unten überschrieben → `_PAINT[op]` scheiterte, Flächen anderer Farben blieben in
  `_welded_shapes` stehen (Lack/Weiß/Schneidekontur nach Farbe über die ganze Seite bzw. zu groß), „Ausblenden“
  unvollständig. Umbenannt in `_PAINT_ALL` (`_cut_pieces_ops`, `_ops_path_only`). Keine weiteren Doppelungen auf
  Modulebene (AST-Prüfung aller Module).
  Test: Design, col, Plakat × Lack/Weiß/Schneidekontur × 3 Farben pixelgleich mit 1.15.16 (1.16.4 abweichend);
  Ausblenden gleich 1.15.16; Überfüllungs-Regression und Tests 264/269/274/278/Übernahme unverändert.

Neuer Punkt (Nutzer, 12.12.2026, nach Test 1.16.5): „Jetzt hängen aber wieder die White und Varnish Flächen zusammen.
Ich möchte, dass sie so gruppiert (kombiniert) sind wie die Objekte zu denen sie gehören.“
- 280 (OFFEN, Plan vom Nutzer bestätigt 12.12.2026 „Klingt gut! So auf die Liste.“, noch nicht beauftragt): Lack/Weiß aus „Farben ersetzen“ (Farbregel) je Element statt einer Fläche je
  Seite – wie 274 bei markierten Objekten. Bisher bewusst eine Fläche (`_welded_shapes` → `_combined_ops`, 1.8.9/274).
  Plan: Objekte der Farbe(n) (Fläche/Kontur/Text, fast gleiche Farbe) je Seite → `objsel.element_shapes` (Objekt,
  Kombination, Wort) → `_fill_pieces_ops` (überlappende Elemente vereinigt, berührende getrennt); Schneidekontur
  aus Farbregel unverändert (eine Kontur um die verschmolzene Form). Gilt für Anzeige, Speichern und alle Übergaben.

Neuer Punkt (Nutzer, 12.12.2026): „281 - Die Kennzeichnung im Objektmanager für Lack ändern von L in V“
- 281 (OFFEN, noch nicht beauftragt): Kürzel für Lack im Objektmanager „L“ → „V“ (Varnish, passend zu 278), an beiden
  Stellen in objmgr.py: Spotfarbe in der Datei (`"varnish": ("L", …)`, Z. 186) und Zuordnung (`recolor.GLOSS: "L"`,
  Z. 328); Tooltip-Text mit „Varnish“. Weiß bleibt „W“ (White).

Neuer Punkt (Nutzer, 12.12.2026): „282. Im Rechtsklickmenue Umriss, die Auswahl Cutpath, Thru-cut hinzufügen.“
- 282 (OFFEN, noch nicht beauftragt): Dialog „Umriss …“ (`app._outline_dialog`) – neben „Farbe …“ Schnellwahl
  „CutPath“ (eingestellte Kiss-cut-Spotfarbe, `SHAPE_DEFAULT[CUT]`) und „Thru-cut“ (`recolor.flex_default()`),
  Haarlinie. Entschieden (Nutzer, 12.12.2026): „2. Der Umriss soll zu einer echten PrimeView Schneidekontur werden.“
  → echte PrimeView-Schneidekontur (Ebene Schnittkontur, ✂ im Objektmanager, Überfüllung, offene Linien = Flex-cut,
  wie 263/259), nicht nur ein Umriss in der Spotfarbe.

Neuer Punkt (Nutzer, 13.12.2026): „283 - Beim drehen von Objekten als Kopie, diese als eigene Objektgruppe erstellen.“
- 283 (OFFEN, noch nicht beauftragt): Drehen mit „Kopie“ (271, `_rotate_to(…, copy)` → `_apply_disp_transform(copy=True)`)
  legt die Kopien als eigene neue Objektgruppe an (groups.py), auch wenn die Originale nicht gruppiert waren; bisher
  werden nur schon gruppierte Originale als neue Gruppe kopiert (`_transform_cut_uids`, gmap).
  Präzisierung (Nutzer, 13.12.2026): „Es sollen die einzelnen kopierten Elemente gruppiert werden, nicht mit dem
  Ausgangsobjekt und nicht mit den weiteren Kopien.“ → je Kopiervorgang eine eigene Gruppe aus genau den kopierten
  Elementen; nie in die Gruppe des Originals, nie mit einer anderen Kopie (mehrfaches Drehen mit Kopie = mehrere
  getrennte Gruppen). Vorschlag (gilt, falls der Nutzer nicht widerspricht): ebenso für Verschieben/Skalieren/
  Spiegeln mit Kopie; bei nur einem kopierten Element keine Gruppe.

Neuer Punkt (Nutzer, 13.12.2026): „Was PrimeView noch fehlt ist eine Kennzeichnung der Methode wie White und Varnish
Flächen angelegt werden sollen. Es müssten 8 Unterschiede möglich sein (Flood bis Fill-up) damit Layout sie an Hand des
Namens zuordnen kann.“ (Screenshots: Editor „White Generation“ und Layout „White & Special ink“, Methoden je Kanal:
No Undercoat, Flood, Under Color, Under White, Transparency, Inv. Density, Density, Shape, Fill-up, CutPath, Thru-cut)
- 284 (OFFEN, noch nicht beauftragt, Klärung nötig): Methode für Weiß/Lack bei der Zuordnung wählbar (8: Flood, Under
  Color, Under White, Transparency, Inv. Density, Density, Shape, Fill-up) und im Spotfarbennamen kodiert, damit Layout
  die Methode über den Namen zuordnet. Offen: (a) welche Namen Layout erkennt bzw. wo dort die Zuordnung Name → Methode
  eingestellt wird (Vorschlag Testdatei mit 8 je Kanal benannten Flächen, wie beim Varnish/White-Test); (b) Bedeutung der
  Fläche bei den berechneten Methoden (Bereich, in dem Layout die Methode anwendet?); (c) Standardmethode = Shape (heutiges
  Verhalten, Name bleibt „White“/„Varnish“?); Darstellung/Kürzel im Objektmanager und Farben-Dialog.
  Klärung (Nutzer, 13.12.2026, Screenshot Layout-Liste mit Methoden + allen Spotfarben des Dokuments): „Die Zuordnung
  dürfte das Problem sein. Layout erkennt die Spotfarben im Dokument und diese können White oder Varnish zugeordnet
  werden. Ich denke dafür gilt dann aber immer die Methode Shape.“ → Je Kanal genau EINE Wahl: entweder eine berechnete
  Methode oder eine Spotfarbe (= deren Fläche, wie Shape). Methode im Namen kodieren funktioniert daher nicht.
  Neue Richtung (Vorschlag, noch zu bestätigen): PrimeView berechnet das Ergebnis der Methode selbst und schreibt es als
  White/Varnish-Fläche (in Layout Kanal → Spotfarbe „White“/„Varnish“), so dass je Objekt/Bereich verschiedene Methoden
  in einer Datei möglich sind. Offen: welche Methoden gebraucht werden und was sie genau tun (PrintFactory-Hilfe erklärt
  sie nicht); Abstufungen (Density/Inv. Density/Transparency) als Tonwert der Spotfläche, bei Bildern als Graustufenmaske.
  Quelle vom Nutzer (13.12.2026): PrintFactory-KB-Artikel „White Generation“ (White_Generation.pdf). Definitionen dort:
  Flood = volle Deckung unabhängig vom Inhalt; Under Color = Weiß überall, wo Helligkeit ≠ 1; Under White = Weiß, wo das
  Ergebnis weiß ist (CMYK 0/0/0/0, RGB 255), wo kein Objekt liegt kein Weiß; Transparency = Alphakanal → Weißkanal;
  Density = inverse Helligkeit → Weiß (dunkel viel, hell wenig); Inv. Density = Helligkeit → Weiß (nur wo Objekte);
  Shape = Form des Objekts; Filler/Fill-up = Füll-Tinte für Textil (z. B. 20 % Tinte + 80 % Fill-up); White Amount =
  Menge in %; Spread/Choke in mm. Im Editor als „White Layer“ je Ebene, mehrere Ebenen mit verschiedenen Methoden,
  Reihenfolge zählt, Berechnung im RIP je Pixel – Layout kann je Kanal nur eine Methode. → PrimeView-Umsetzung je Objekt:
  Shape/Under Color/Under White/Flood als Vektorfläche (sichtbare Teile), Density/Inv. Density bei Vektoren als Tonwert
  der Spotfläche, bei Bildern/Verläufen/Transparenz als Graustufenbild im Separation-Farbraum White/Varnish; Menge =
  Tonwert, Spread/Choke = vorhandener Abstand.
  Nutzer (13.12.2026): „Fill-up kann entfallen. Spread/Choke würde dann auch PrimeView übernehmen?“ → Fill-up gestrichen
  (7 Methoden). Spread/Choke ja, in PrimeView: bisher bekommen Lack/Weiß allein immer Abstand 0 (`_assign_sel`: off=0.0,
  nur bei „Alle drei“ der Abstand der Schneidekontur) – neu eigener Wert je Zuordnung (+ Spread, − Choke, mm) im Dialog
  mit der Methode, getrennt für White und Varnish; Vektor exakt versetzt, Graustufenbild per Erweitern/Schrumpfen der
  Maske; nachträglich änderbar. In Layout dann Spread/Choke des Kanals auf 0 lassen (sonst doppelt).
  Nutzer (13.12.2026): „Die Deckkraft muss auch noch berücksichtigt werden.“ – Präzisierung: „Ich habe 1. gemeint, was
  PrimeView ja dann auch übernehmen muss. 2. ergibt sich aus der Methode.“ → Deckkraft der Weiß-/Lackschicht (= White
  Amount / Layout-Spalte „%“) je Zuordnung in %, Vorgabe 100 %, Fläche in diesem Tonwert; bei Density/Inv. Density/
  Transparency Obergrenze (Graustufen skaliert), dazu Mindestwert wie Layout „min %“ (darunter 0). Deckkraft der Motiv-
  Objekte folgt aus der jeweiligen Methode (kein eigener Schalter). In Layout dann „%“ auf 100 lassen.

Neuer Punkt (Nutzer, 13.12.2026): „Müsste die Bearbeitung von Dateien im Umriss Modus nicht deutlich flüssiger wie in der
Normalansicht laufen? Mir scheint es so, als ob beim Verschieben von Elementen die Farbansicht auch neu gerendert wird.
Das könnte ja auch erst beim Umschalten erfolgen.“
- 285 (OFFEN, noch nicht beauftragt): Befund im Code (1.16.5): in „Umrisse“/„Schnittvorschau“ (nur Umrisse,
  `_outline_only()` True) werden Grundbild und Ausschnitt nur ausgeblendet (`set_outline`: base/tile setVisible False),
  `_update_renders` fordert sie trotzdem an, Teilbilder nach Bearbeitung (`_start_patch`) laufen ebenfalls; zusätzlich
  werden die Umrisse der ganzen Seite nach jeder Änderung neu ermittelt (Schlüssel mit Änderungszeit der Anzeige-Datei).
  Plan: im reinen Umriss-Modus keine Farb-Renders/Patches (Seiten als „veraltet“ markieren, beim Umschalten in eine
  Ansicht mit Farbbild neu rendern); „Umrisse über der Seite“ und „Lack / Weiß“ unverändert. Optional: Umrisse nach
  Bearbeitung nur für geänderte Objekte neu ermitteln. Das Neuschreiben der Datei selbst bleibt.

Neuer Punkt (Nutzer, 13.12.2026): „Die Zeit bis das Rechtsklickmenue öffnet ist stark davon abhängig wieviele oder wie
komplex die markierten Objekte sind. Kannst du das optimieren?“
- 286 (OFFEN, Korrektur in Testkopie /home/claude/t166/fx geprüft, noch nicht beauftragt): Ursache Untermenü „Behälter“
  (`_box_menu` → `_boxed` → `vecedit.box_of` je markiertem Objekt → `_boxed_state` → `Scan` über den GANZEN Seiteninhalt
  je Objekt = quadratisch). Design.pdf, 211 Objekte markiert: Menü 3,0 s, davon 2,93 s in `_boxed`. Korrektur:
  `vecedit.boxed_many(page, idxs)` – ein `Scan` mit allen Startpositionen; `_boxed` nutzt es → Menü 0,11 s. Ergebnis
  gleich box_of (Test mit echtem Behälter: Inhalte [205, 206] alt = neu). Übrige Menüteile < 0,04 s.

Vorgehen (Nutzer, 13.12.2026): „Auf die Freigabe warten und dann alles zusammen.“ → keine neue Version vor der Freigabe
der ausgelieferten Stände (1.15.17–1.16.5); danach 280–286 gemeinsam in einer Version (284 nach Klärung der Feinheiten).

Entscheidungen zu 284 (Nutzer, 13.12.2026, zum Entwurf): „1. Schneidekontur zusätzlich wäre sinnvoll 2. OK 3. Immer über
den Dialog“ – Bauauftrag: „Du kannst mit 280 bis 286 bauen“.
GEBAUT in 1.16.6 (13.12.2026, auf 1.16.5, noch nicht freigegeben):
- 280: `recolor._color_element_pieces` (Objekte der Farbgruppe `_near_group`, Fläche/Kontur getrennt bei „both“, je Objekt
  bzw. Wort; Schneide-Spotfarben ausgenommen) → `_fill_pieces_ops`; `color_parts` an `_merge_selection`, damit markierte
  Objekte gleicher Spotfarbe die Elemente nicht wieder vereinen. Rückfall auf `_welded_memo`, wenn eine Seite keine
  Elemente liefert. Design: Text 1 → 40 Pfade, Fläche ±1 %.
- 281: objmgr „V“ statt „L“ (Datei und Zuweisung).
- 282: Umriss-Dialog Zeile „Als Schneidekontur“ mit Schaltflächen CutPath/Thru-cut → `app._outline_to_cut`: Flächen
  `_assign_apply` (Abstand 0, Überfüllung `sel_cut_bleed`, flex 0), reine Konturen `_adopt_lines` (offen = Flex-cut bei
  Thru-cut); ein Rückgängig-Schritt.
- 283: `_group_copies` (Objekte, `groups.group`) und `_group_copy_cuts` (Schneidekontur-Gruppen cg) nach jedem Kopieren
  (`_apply_disp_transform_core` copy, `_xform_cuts`, `_xform_mixed`) – eigene Gruppe je Vorgang, ≥ 2 Elemente, gleicher
  Rückgängig-Schritt.
- 284: neue Module `finishgen.py` (Methoden, `build` mit Zwischenspeicher, sichtbare Teile `_visible_parts`, Bilder/
  Verläufe einzeln über `vecedit.copy_objects` gerendert → Graustufen, Spread/Choke per Max/Min-Filter bzw. buffer) und
  `finishdlg.py` (Dialog je Kanal, Vorgabe = zuletzt benutzt `settings.finish_last`). Schlüssel: spec
  ("M", Methode, %, min %, Bereich) an Stelle 6 (holes), Spread mm an Stelle 5 (off); Shape 100 % 0 mm = alter Schlüssel.
  `Document._src_sel` lässt spec durch, `_apply_rules_impl` legt curves[("FINISH",)+k] an (Flood/Schneidekontur:
  Konturen der Seite aus Auswahl und Farbregeln), Fassungsschlüssel mit ("FDPI", dpi). recolor: Ziel ("SELF", …)
  bzw. ("RULEF", …) für Farbregeln, `finish_ops` (scn je Tonwert, Platzhalter PVIMG), `_materialize` → Bild-XObject
  /Separation White|Varnish 8 bit, Beschnitt W n. Farbregel-Wert (Name, Lab, spec, Spread), `rule_specs`, Dialog
  „Farben ersetzen“ (specs, Anzeige, Speichern/Laden „finish“). Rechtsklick „Weiß / Lack bearbeiten …“
  (`_finish_current`, `_finish_edit`). Objektmanager W·UC/V·D 80% + Tooltip. Ansicht Lack/Weiß: Tonwert als Deckkraft,
  Graustufenbilder als Rahmen 50 %. Einstellungen › Weiß/Lack-Graustufen (finish_dpi, 300). build.bat hidden-imports.
  Test: alle 7 Methoden Design/Unternehmensbroschüre (Bild: Density-Graustufen 1036×2000 px, Lage geprüft), Farbregeln
  (dens/idens/flood/uwhite/ucol), Undo, Bearbeiten, cutprep erhält Tonwerte.
- 285: `canvas.rebuild` im reinen Umriss-Modus ohne Teilbild (Seite veraltet, bisherige Umrisse bleiben bis die neuen da
  sind), `_update_renders` überspringt Grundbild/Ausschnitt. Test: 3× Verschieben → vorher base 1 + pbase 2, jetzt 0;
  beim Zurückschalten 1 Grundbild. (Optional „nur geänderte Objekte neu umreißen“ nicht umgesetzt.)
- 286: `vecedit.boxed_many` (wie geprüft).
  Regression: Tests 263–269, 271/272, 274, 278, Überfüllung pixelgleich; Farbe nach Regel Lack/Weiß ±1 % (Polygon statt
  Bézier), Schneidekontur unverändert.

Neuer Punkt (Nutzer, 13.12.2026, nach Frage zu 280 „Warum bestehen die Kanten … aus Polygonen“): „Ja, auf die Liste.
Kurven sind mir lieber. Deshalb, wo möglich diese erhalten.“
- 287 (GEBAUT in 1.16.7): Lack/Weiß (nach Farbe 280, markierte Objekte 274, Methoden 284 mit Vektorflächen)
  mit den Bézierkurven der Vorlage statt Linienzug (heute `objsel.geom_ops(smooth=False)`, 0,05 pt aufgelöst – viele
  Knoten). Wie 263 bei Schneidekonturen: je Element `vecedit.object_subpaths` (Text: Glyphen-Kurven) übernehmen, solange
  sich Elemente nicht überlappen; überlappende vereinigt (Linienzug, ggf. Kurven-Fit), Konturen mit Strichstärke und
  Spread/Choke ≠ 0 weiter als Linienzug (ggf. Kurven-Fit prüfen). Grundsatz des Nutzers: Kurven wo möglich erhalten.

Neuer Punkt (Nutzer, 13.12.2026, Frage „Bei welchen Aktionen trennen sich Schneidekontur und Überfüllung?“) – Befund:
im Programm nie (Überfüllung wird nach jeder Änderung aus der Kontur neu berechnet), aber nach Speichern und
Wiederöffnen: Kontur = CutPath-Linie der Datei, Überfüllung = feste Objekte (Test: 4 Objekte). Bauauftrag: „Baue neu mit
287 und 288“.
GEBAUT in 1.16.7 (13.12.2026, auf 1.16.6, noch nicht freigegeben):
- 287: `recolor.element_curve_ops` (Element = genau ein Objekt fill/both, `vecedit.object_subpaths` + f/f*, nur wenn
  die Fläche mit der Element-Fläche übereinstimmt – Beschneidung/Konturanteil → nein), `objsel.element_groups`;
  `_fill_pieces_ops` nimmt (Fläche, Befehle), Einzelteile mit Kurven der Vorlage, Vereinigungen `geom_ops(smooth=True)`
  mit Prüfung `_fit_ok`, sonst Linienzug. Genutzt in 274 (FILLPARTS immer), 280 (`_color_element_pieces`), 284
  (Shape ohne Spread, sichtbare Teile unverdeckter Objekte, Farbregeln). Design Lack auf Text 13486 l → 715 c + 954 l,
  Maske 200 dpi: Abweichung nur am Kantenpixel.
- 288: `recolor.SEL_TAG` „/PVsel BMC“ um jede Schneidekontur der Objektauswahl (SEL/SELG/SELO), `SEL_MIXED` (mit
  Farbregel-Kontur verschmolzen → nicht vermerken). `Document.write` legt je Seite `/PVState` (JSON: Schlüssel ohne
  Quelle/Seite, Mitglieder [Nummer, Art, Hüllrechteck], Form, page_bleed/mode/edge, nsel) an. Öffnen
  (`app.open_file`): `document.pv_prepare` prüft nsel und findet die Objekte über Art+Hüllrechteck (0,05 pt) wieder,
  Kopie ohne /PVsel- und /PVbleed-Blöcke und ohne /PVState, `Document(Kopie)` mit origin = Datei, `restore_pv`
  (Form-Nummern/Gruppen neu, kein Rückgängig-Schritt, unverändert). Tests: Bild-Kontur 3 mm + Form-Kontur 2 mm Spiegeln
  → Rundlauf pixelgleich (auch 2. Speichern), Verschieben nach Wiederöffnen nimmt Überfüllung mit, Seiten-Überfüllung
  allein, aufbereitete Übergabe (cutprep) und alte Dateien → keine Wiederherstellung. Nicht: Kopplung 269, Weiß/Lack,
  Teile aufgehobener Kombinationen.
  Regression: Tests 263–269, 271/272, 274, 278, Überfüllung pixelgleich.

Bauauftrag (Nutzer, 13.12.2026): „288 - Bei Weiß/Lack anlegen: Auswahl nicht merken immer auf Shape/100/10/0
289 - Kopplung von Weiß und Lack an die Flächen auch beibehalten. Mit diesen beiden Punkten neu bauen.“ (Die Nummer 288
war schon vergeben – Dialog-Vorgabe hier als 290 geführt.)
GEBAUT in 1.16.8 (13.12.2026, auf 1.16.7, noch nicht freigegeben):
- 290: `finishdlg._last` liefert immer Shape/100/10/sel/0 mm, `result()` merkt nichts mehr (settings.finish_last
  ungenutzt); Bearbeiten weiter mit den aktuellen Werten.
- 289: `recolor.SEL_TAGS` {c: /PVsel, w: /PVselW, g: /PVselG}, Blöcke der Ziele SEL/SELG/SELO/SELF markiert;
  `SEL_MIXED` jetzt (Seite, Funktion). `/PVState` Version 2: je Funktion „funcs“ + „nsel“ (Anzahl Blöcke je Kennung),
  „strip_bleed“ (nur wenn die Schneidekonturen wiederherstellbar sind); Version 1 (1.16.7) wird weiter gelesen.
  `pv_prepare` entfernt nur die Kennungen der wiederherstellbaren Funktionen. finishgen: Graustufen an festem Raster
  (MediaBox der Einzelobjekt-Kopie auf 72/dpi gerundet, ganze Seite gerendert) → nach Wiederöffnen identisch (vorher
  wegen der erweiterten MediaBox 1036×2000 vs. 1045×2008 px).
  Tests: Bild mit Kontur 3 mm + White Shape + Varnish Density 80 % −0,1 mm → Rundlauf pixelgleich, Tags vollständig
  entfernt; Design ohne Lack-Ausgabe (Tonwert 0) ebenso; Regression wie 1.16.7.

Meldung (Nutzer, 13.12.2026, Test 1.16.8): „Die Datei zerfällt beim speichern immer noch in ihre Einzelteile.“
- 291 (GEBAUT in 1.16.9): Befund – Schneidekonturen, Weiß und Lack der
  Objektauswahl kommen nach Speichern unter + automatischem Wiederöffnen zurück (App-Test Plakat/Broschüre/Design, alle
  drei Funktionen). Verloren gehen dagegen alle Angaben, die nur im Dokument stehen: Objektgruppen und
  Schneidekontur-Gruppen (`sel_split[3]/[4]`, Test: Gruppe aus 3 Objekten → nach Speichern leer), aufgehobene
  Kombinationen (`sel_split`), Objekt-Eigenschaften (`obj_meta`: gesperrt, Drehwinkel). Vermutlich das „Zerfallen“.
  Plan: diese Angaben ebenfalls in /PVState (Objekte über Art + Hüllrechteck, Teile über ihr Objekt, Kontur-Gruppen
  über die wiederhergestellten Konturen) und beim Öffnen wiederherstellen. Weiß/Lack/Konturen aus „Farben ersetzen“
  bleiben fest (Farbregeln werden nicht gespeichert).

Bauauftrag (Nutzer, 13.12.2026): „Ja, bauen“ (291).
GEBAUT in 1.16.9 (13.12.2026, auf 1.16.8, noch nicht freigegeben):
- 291: /PVState Version 3 – „objs“ {Nummer: [Art, Hüllrechteck]} aller vermerkten Objekte, Mitglieder als
  Auswahl-Elemente (Nummer oder [Objekt, Teil…]), „split“ (Wörter, Objekte mit aufgehobener Kombination, eigene
  Kombinationen, Objektgruppen og inkl. Verschachtelung, Konturgruppen cg über cut_sig), „meta“ (obj_meta: gesperrt,
  Drehwinkel). `pv_prepare`: Objekte einzeln zuordnen; Funktion mit nicht gefundenem Mitglied bleibt fest (nur sie,
  Überfüllung nur wenn Schneidekonturen ok); `restore_pv` stellt split/Gruppen/meta per `_store_split` ohne
  Rückgängig wieder her; Versionen 1/2 werden weiter gelesen.
  Tests (App, Speichern unter + automatisches Wiederöffnen): 3 Gruppen verschachtelt + gesperrtes Objekt + Kontur →
  gleich, auch 2. Rundlauf; aufgehobene Kombination + Gruppe aus zwei Teilen + Kontur an einem Teil → gleich;
  Konturgruppe aus 2 Konturen → gleich; Tests 288/289 und Regression unverändert.

Neue Punkte (Nutzer, 13.12.2026): „292 - Bei der Ansicht in ProofView nur die aktiven Ebenen anzeigen
293 - Überfüllungen innerhalb von Thru-cut ermöglichen“
- 292 (OFFEN, noch nicht beauftragt): „In ProofView anzeigen“ (`open_in_proofview`) übergibt nur die in PrimeView
  sichtbaren Ebenen (`doc.view_layers`, Ebenen-Bedienfeld: Druck, Weiß, Lack, Schnittkontur + Überfüllung, Ebenen der
  Datei) – ausgeblendete werden in der Übergabedatei weggelassen bzw. als ausgeschaltet gesetzt.
- 293 (OFFEN, noch nicht beauftragt, Rückfrage): Befund – geschlossene Thru-cut-Konturen ohne Abstand bekommen
  technisch schon Überfüllung (nur offene Flex-cut-Linien und Konturen mit Abstand nicht; „Umriss → Thru-cut“ (282)
  setzt bewusst 0). Rückfrage, was gemeint ist: Überfüllung bis an eine Thru-cut-Kontur mit Abstand (z. B. Aufkleber:
  Kiss-cut um das Motiv, Thru-cut mit Abstand außen – Zwischenraum mit Überfüllung statt weiß) oder Überfüllungswert
  bei Thru-cut im Dialog/bei 282 einstellbar.
  Präzisierung (Nutzer, 13.12.2026): „Ich möchte die CutPath Überfüllungen behalten, wenn außerhalb eine Thru-cut Kontur
  verläuft.“ Prüfung in 1.16.9 (Anzeige-Datei, Block /PVbleed): Kiss-cut mit eigener 3 mm Überfüllung bzw. Seitenwert
  3 mm + Thru-cut 0 mm / 5 mm an denselben Objekten, gekoppelte Flex-cut (269, 5 mm) und gezeichnetes Thru-cut-Rechteck
  außen (Broschüre, Design, Plakat) → Überfüllung jeweils unverändert (gleiche Anzahl, identischer Block). Rückfrage an
  den Nutzer: wo verschwindet sie (Anzeige, nach Speichern/Wiederöffnen, in Layout/Editor), wie ist die Thru-cut-Kontur
  entstanden – Beispieldatei erbeten.

Meldung (Nutzer, 13.12.2026): „Der Viewer-Modus für große CAD-Dateien ist wohl verloren gegangen.“
- 295 (vorher als 294 geführt; OFFEN, noch nicht beauftragt): Prüfung 1.16.9 – Viewer-Modus (255) unverändert vorhanden:
  `open_file` → `estimate_prep` > `VIEWER_SEC` (15 s, fest) → viewer; GUI-Test big.pdf mit Schwelle 1 s in 1.15.18,
  1.16.0, 1.16.3, 1.16.5, 1.16.9 jeweils Viewer-Modus + Hinweis; Schätzung identisch (big.pdf 14,25 s → knapp unter
  15 s, öffnet zum Bearbeiten). Mögliche Ursachen: (a) Datei knapp unter der Schwelle, auf dem Rechner aber deutlich
  langsamer; (b) seit 1.16.7 läuft `pv_prepare` (288) VOR der Schätzung – hat die Datei /PVState (schon einmal aus
  PrimeView gespeichert), ermittelt es alle Objekte der Seite (= volle Aufbereitung) → lange Wartezeit. Vorschlag:
  Schätzung zuerst, Wiederherstellen nur außerhalb des Viewer-Modus (bzw. beim Wechsel in die Bearbeitung);
  Schwelle in den Einstellungen („Viewer-Modus ab … s“). Rückfrage: welche Datei, Hinweis erschienen?, schon aus
  PrimeView gespeichert?

Abstimmungsliste für die nächste Version (Nutzer, 17.12.2026, wörtlich):
„293 - Überfüllungen innerhalb von Thru-cut generell ermöglichen, wie es bei der Erstellung durch "Flex-cut hinzufügen"
funktioniert. Nicht eindeutig reproduzierbar (Screenshots, Datei)
294 - Im Knotenbearbeitungsmodus "An Knoten trennen" bei einem markierten Punkt die Kontur an dieser Stelle trennen. Nicht
verbundene Punkte einer Kontur kenntlich machen und beim Verschieben von Punkten einer offenen Kontur beim eingerasteten
zweier Punkte diese automatisch verbinden
295 - Viewer-Modus: Anzeige erst nach Minuten bei großer CAD-Datei. Bei bisher noch nicht geöffneten Dateien greift der
Viewer-Modus und die Anzeige erfolgt zügig. Also Ursache 2 deiner Analyse
296 - Bei Copy/Past aus aufgelösten Kombinationen nur die Elemente kopieren die markiert sind
297 - Verlaufsfüllungen entfernen/bearbeiten
298 - Die Möglichkeit Schneidekonturen von Flächen zu lösen und ihre Kombination auflösen
299 - In der Ebenenauswahl mit "Schnittkontur hervorheben" die Darstellung der Schnittkontur eine Stufe deutlicher
300 - Die Möglichkeit eine Schnittkontur in eine normale Kontur umzuwandeln
301 - Im Knotenbearbeitungsmodus bei aktiviertem Fangmodus bei allen Objekten auch an den Punkten der eigenen Kontur fangen
302 - Ein Tool um Markierungen für Lochbohrungen hinzuzufügen. Kreis mit Zentrierkreuz (Durchmesser, Randabstand
vertikal/horizontal, Anzahl) für ausgewählte Seiten.
303 - Ecken abrunden. Zwischen 0 und 1 mit den Pfeiltasten in 0,1 Schritten, dann 0,5 Schritte bis 10, ab 10 ganze mm
304 - Nach Möglichkeiten suchen die allgemeine Performance zu verbessern“
(Nummern des Nutzers gelten; der frühere Eintrag 294 Viewer-Modus ist jetzt 295.)
- 293 Befund mit Wappen_clean.pdf (aus 1.16.9, /PVState): Wappen-Kontur „Thru-cut“ mit eigener Überfüllung 1 mm + Thru-cut-
  Rahmen (Form, Seitenrand) gleicher Spotfarbe → der Rahmen wird in `_merge_selection` in das Ziel der Wappen-Kontur
  einsortiert (Suche nach Ziel gleicher Spotfarbe), die Überfüllung rechnet mit der vereinigten (eo) Fläche → 0
  Überfüllungen; ohne Rahmen 1. Bei „Flex-cut hinzufügen“ ist die innere CutPath (andere Spotfarbe) – daher dort ok.
  Korrektur im Arbeitsstand 1.17.0 (noch nicht ausgeliefert): je Ziel Ausgangskonturen (Fläche, Abstand, eigene
  Überfüllung) mitführen und Überfüllung je Kontur (wie SELG); `_bleed_units`: verschachtelte Konturen als eigene
  Einheit, die umschließende bekommt ein Loch und darf als Ziel der inneren Überfüllung dienen. Wappen: 0 → 1, mit
  Seitenwert 2 mm (beide ohne eigenen Wert): 0 → 2.
- 295 Ursache 2 bestätigt (Nutzer) → Schätzung vor `pv_prepare`, im Viewer-Modus nicht wiederherstellen (erst beim
  Wechsel zur Bearbeitung).
- Vorschläge (Claude, 17.12.2026): 295 Schätzung zuerst; 296 nur markierte Teile in die Zwischenablage; 298 Rechtsklick
  „Von Objekten lösen“ (freie Form) und „Kombination aufheben“ (je Teilpfad eine Kontur); 299 Linie dicker/kräftiger;
  301 Fangen auch an den übrigen Knoten der eigenen Kontur (gezogener Knoten ausgenommen); 303 Schrittweite 0,1 bis 1,
  0,5 bis 10, darüber 1 mm; 304 Messung typischer Abläufe mit Nutzerdateien.
- Antworten (Nutzer, 17.12.2026): „294 - Nur wenn die Konturen kombiniert sind 297 - Erste Stufe reicht vorerst
  300 - Ok“ → 294: automatisches Verbinden beim Einrasten nur zwischen Enden innerhalb derselben (kombinierten)
  Kontur, nicht zwischen getrennten Objekten; offene Enden als hohles Quadrat. 297: Stufe 1 – Verlauf in Fläche mit
  wählbarer Farbe umwandeln, Farben der Verlaufspunkte ändern (auch Spotfarben); Anfasser für Richtung/Lage später.
  300: Dialog „Umriss …“, Vorgabe Haarlinie Schwarz. Offen: 302 (Anzahl je Kante bzw. waagerecht/senkrecht,
  Bezugskante, Druck oder Spotfarbe, Kreuz über den Kreis hinaus).
- Antworten (Nutzer, 17.12.2026): „302 - 1. Waagrecht/senkrecht getrennt 2. Endformat 3. Gedruckt als dünne Linie, soll
  noch gut sichtbar sein 4. Innerhalb / 293 - Kannst du streichen. Überfüllung bei CutPath ist ausreichend / 292 - Mit
  auf die Liste und komplett bauen“
- 293 GESTRICHEN (Nutzer, 17.12.2026). Der Arbeitsstand „1.17.0“ mit der Korrektur wird nicht verwendet.
- GEBAUT in 1.16.10 (17.12.2026, ausgeliefert, noch nicht freigegeben): 292, 294–304.
  - 292: „Zur Analyse in ProofView anzeigen“ übergibt nur die eingeblendeten Ebenen (`_visible_layers_only`:
    viewlayers.build, bei ausgeblendeter Schnittkontur auch die Blöcke /PVbleed und /PVcut entfernt).
  - 294: Offene Enden im Knoteneditor mit orangefarbenem Rahmen. „An Knoten trennen“ und „Teilpfad öffnen“ jetzt auch
    für Schneidekonturen; offen übernommen → offene Schneidelinie (line_desc). Automatisches Verbinden beim Einrasten
    eines gezogenen Endknotens auf einen Endknoten derselben Kontur (ein Rückgängig-Schritt mit dem Ziehen).
  - 295: `estimate_prep` vor `pv_prepare`; im Viewer-Modus `pv_pending`, Wiederherstellen beim Wechsel zur Bearbeitung.
  - 296: Zwischenablage nur mit den Teilpfaden der markierten Teile (`vecedit._parts_body`).
  - 297 Stufe 1: neues Modul gradient.py. Rechtsklick › „Verlauf“ › „Verlaufsfarben bearbeiten …“ (je Stufe Farbe,
    gemischt → DeviceN mit Typ-4-Funktion, eine Spotfarbe → Separation) und „In Vollfläche umwandeln …“.
    Verläufe als `sh` und als Verlaufsmuster (PatternType 2), Funktionen Typ 2/3. Kopie unter neuem Namen
    (PVsh/PVpt). Anfasser für Richtung/Lage: später.
  - 298: Rechtsklick Schneidekontur › „Von Objekten lösen (freie Schneidekontur)“ (SHAPE_ONLY, Abstand/Ecken
    eingerechnet, Kurven bei einem Objekt ohne Abstand). „Kombination aufheben“ gab es schon (Strg+K).
  - 299: CUT_LINE_W 3, Saum 6 px, kräftigere Farben.
  - 300: Rechtsklick Schneidekontur › „In normale Kontur umwandeln …“ (Linienstärke, Farbe; Vorgabe Haarlinie Schwarz).
  - 301: Knoteneditor fängt an den Knoten der eigenen Kontur (gezogene ausgenommen, Vorrang vor Kante/Seite).
  - 302: Seitenmenü › „Bohrmarken hinzufügen …“ (Durchmesser, Randabstand waagerecht/senkrecht vom Endformat,
    Anzahl waagerecht/senkrecht, Linienstärke, Vorgabe 0,25 mm Schwarz; Kreuz innerhalb des Kreises; ein Objekt je
    Seite; Werte in settings.holes).
  - 303: StepSpin (0,1 bis 1 mm, 0,5 bis 10 mm, darüber 1 mm) für Ecken abrunden/Kerbe/Fase.
  - 304: Scan.find mit Sprungtabellen (gleiches Ergebnis, geprüft an 1600 Stichproben); „Kombination aufheben“ im
    Menü wird nur bis zum ersten Treffer geprüft. Gemessen: Rechtsklickmenü mit allen Objekten (400/568) 0,25–0,4 s,
    Verschieben von 40 Objekten 0,4 s.

Liste für 1.16.11 (Nutzer, 17.12.2026, wörtlich): „294. Knoten werden zwar markiert aber nicht getrennt / 302. Zentrierkreuz
nur 50% vom Durchmesser / 304. Löschaktionen dauern sehr lange. Ist das notwendig?“ (Bau beauftragt 17.12.2026: „Ja, bauen“)
- 294 Ursache: Nach „An Knoten trennen“ liegen beide Enden deckungsgleich. Beim Ziehen eines Endes fängt der neue
  Eigenfang (301) sofort das andere Ende, und beim Loslassen verbindet das automatische Verbinden (294) beide wieder.
  Korrektur: Knoten, die beim Ziehbeginn deckungsgleich mit dem gezogenen Knoten lagen, sind weder Fangziel noch
  Verbindungsziel. Verbunden wird nur, wenn ein Ende wirklich auf ein anderes Ende gezogen wurde.
- 302: Kreuzarme r/2 statt r (Kreuz = 50 % des Durchmessers).
- 304 Befund (Wappen_clean, 1 Objekt löschen, Testrechner): 4,8 s, Verschieben desselben Objekts 2,1 s. Beim Löschen
  (`fitpage.build_deleted`) fehlen die Abkürzungen von `build_vecedit` (224): Die neue Fassung wird komplett neu
  aufbereitet (Text in Kurven, Formen einsetzen) und zweimal neu durchlaufen. Vorschlag: Löschen über denselben Weg
  wie Verschieben (Seite im Speicher fortschreiben, Objekte vormerken) → etwa halb so lang. Der Rest ist das
  Neuberechnen von Schneidekontur/Überfüllung (_apply_rules) – prüfen, ob es bei Seiten ohne betroffene Zuweisung
  entfallen kann.
- GEBAUT in 1.16.11 (17.12.2026, ausgeliefert, noch nicht freigegeben): 294 (Zwillinge beim Ziehbeginn kein Fang-/
  Verbindungsziel), 302 (Kreuz r/2), 304 (Löschen über `vec_edit` mit `vecedit.delete_objs`, Fallback build_deleted;
  Wappen 4,8 → 2,0–2,7 s; Ergebnis identisch zu 1.16.10 geprüft). Rest beim Löschen: Farbscan der neuen Fassung
  (`ensure_scan`, ~0,8 s) – könnte aus der alten Fassung übernommen werden, noch nicht umgesetzt.

Nachtrag 294 / neue Punkte (Nutzer, 17.12.2026, wörtlich): „Mit 1. auf die Liste. Offene Konturen ohne Füllung. / 305 -
Beim aktivieren der Lupe im Knotenbearbeitungsmodus, das Auswahlwerkzeug deaktivieren und mit einem Klick wieder
aktivieren. / 306 - Beim Auflösen einer Kombination bei einem Objekt, dass an Knoten getrennt wurde, gleichzeitig die
Gruppierung auflösen. / Du kannst bauen, wenn alles passt.“
- Befund 294 (nach 1.16.11): Bei gefüllten Flächen schließt die PDF-Füllung offene Teilpfade, object_subpaths liest
  sie wieder geschlossen ein → Trennen ohne dauerhafte Wirkung.
- GEBAUT in 1.16.12 (17.12.2026, ausgeliefert, noch nicht freigegeben):
  - 294: `vecedit._set_path_open`/`open_body` – offene Teilpfade von Flächen werden Konturen ohne Füllung (Fläche:
    Füllfarbe als Haarlinie; Fläche+Kontur: Kontur bleibt). Geschlossene Rest-Teilpfade bleiben die Fläche, die offenen
    ein eigenes Objekt direkt darüber. Linienstärke ohne Kontur: Haarlinie (vom Nutzer nicht festgelegt).
  - 305: Lupe im Knoteneditor schaltet a_select sichtbar aus (Canvas bleibt im Auswahlmodus); Klick auf das
    Auswahlwerkzeug schaltet die Lupe aus. Lupe aus (Esc) → Auswahl wieder an.
  - 306: „Kombination aufheben und übernehmen“ mit offenen Teilpfaden: keine Gruppe; Gruppen allein aus den Teilen
    werden aufgelöst; offene Teile ohne Füllung.
  - Nebenbei: `_dest_near` – Ersatzblöcke (Kombination aufheben, offene Teilpfade) bleiben in der Stapelfolge an der
    Stelle des Objekts (vorher bei Objekten in Ebenen-Markierungen weiter oben).

307 – Konturen beim Skalieren (Nutzer, 17.12.2026): „Fehler beim Mitskalieren von Konturen. Sie werden auch wenn der Haken
nicht gesetzt ist optisch mit skaliert. Ist der Haken gesetzt passiert das selbe. Wird aus der Kontur eine Fläche erzeugt
hat das Objekt wieder die ursprüngliche Linienstärke. als Fläche.“ Datei Kontur_skal.pdf: Quadrat, an „unten Mitte“
(nur senkrecht) skaliert; rechts verzerrte Kontur, Mitte in Fläche umgewandelt (gleichmäßig, aber zu dick).
- Ursache: vecedit.transform setzt die Matrix als `cm` vor das Objekt. Bei ungleichmäßiger Skalierung (Seitenanfasser)
  verzerrt das auch die Linienbreite (waagerechte Kanten dick, senkrechte dünn). Die Korrektur „w / mittlerer Maßstab“
  bei Haken aus hilft nur bei gleichmäßiger Skalierung. objsel rechnet die Breite als w·√|det| (mittlerer Maßstab) →
  „Kontur in Fläche“ ergibt ein gleichmäßiges, aber falsches Band.
- Vorschlag (gebaut in 1.16.13): Konturobjekte (stroke/both) nicht per `cm` verzerren, sondern die
  Pfadpunkte selbst umrechnen (Kurven bleiben) und die Linienbreite im Seitenraum neu setzen: Haken aus = bisherige
  Breite, Haken an = Breite × √(sx·sy). Schon verzerrte Konturen werden beim nächsten Skalieren gleichmäßig.

308 – Weiß/Lack anlegen: vorhandene Farbe ersetzen (Nutzer, 17.12.2026): „Bei Weiß/Lack anlegen noch die Option die
vorhandene Farbe zu ersetzen.“ Antworten: „1. Warum Spread/Choke gesperrt? Weiß/Lack wie bisher anlegen und dann
ursprüngliche Fläche löschen. Nur bei Shape. 2. Nur bei Flächen.“
- Umsetzung: Option im Dialog „Weiß / Lack anlegen“, nur aktiv bei Methode Shape. Weiß/Lack wird wie bisher angelegt
  (Deckkraft, Mindestwert, Spread/Choke gelten), danach wird die ursprüngliche Fläche gelöscht. Nur Flächen (fill).
  Bei Fläche+Kontur (Nutzer: „Die Kontur wenn vorhanden stehen lassen.“): nur die Füllung entfernen, Kontur bleibt.
  Die Weiß-/Lackform ist danach nicht mehr an ein Objekt gekoppelt (freie Form). 308 GEKLÄRT.

309 – „Farbe zuordnen“ (Nutzer, 17.12.2026): „In eine geschlossenen Kontur mit "Farbe zuordnen" eine Fläche bis zur
halben Linienstärke einfügen. Bei Objekten mit Fläche und Kontur, mit Farbe zuordnen nur die Farbe der Fläche ändern.“
- Verständnis: geschlossene reine Kontur → Füllung (Pfadinneres bis Linienmitte) in der gewählten Farbe, Kontur bleibt;
  Fläche+Kontur → nur Fläche. Nutzer zur Auswahl „Anwenden auf“ (Zeile im Dialog „Farbe zuordnen“ bei Objekten mit
  Fläche und Kontur): „Die Farbe der Kontur kann ich doch immer über "Umriss" verändern.“ → Zeile entfällt, Farbe
  zuordnen färbt nur Flächen. Offene Konturen (Nutzer): „Bei offenen Konturen nichts tun. Klare Trennung von Fläche und
  Umriss.“ → „Farbe zuordnen“ lässt offene Konturen unverändert (Hinweis auf „Umriss“). 309 GEKLÄRT.

GEBAUT in 1.16.13 (17.12.2026, ausgeliefert, noch nicht freigegeben; Auftrag: „Ok, 1.16.13 mit 307, 308 und 309 bauen.“):
- 307: `vecedit._stroke_xform_body` – stroke/both: Punkte in den Seitenraum, w neu (Haken aus = o.lw, an = o.lw·√|det M|);
  greift auch bei reiner Verschiebung, wenn die CTM schon verzerrt ist. Strichmuster (Dash) werden nicht umgerechnet.
- 308: finishdlg-Option „Vorhandene Farbe ersetzen“ (nur Shape, nicht zusammen mit Schneidekontur);
  `app._finish_replace` (freie Formen mit Kurven, Schlüssel mit uid + SHAPE_ONLY), `vecedit.remove_fills`,
  `finishgen.build_geom` für Spec-Schlüssel mit Form; bleibt nach Speichern/Öffnen erhalten (/PVState).
- 309: Ziel „fill_only“ in objsel.recolor_page; Dialog ohne „Anwenden auf“; geschlossene reine Konturen: Fläche +
  Malbefehl S→B (s→b); offene Konturen, Teile von Konturen und Schneidekontur-Linien der Datei werden übersprungen.
- Beobachtung (vorbestehend, nicht geändert): Ist eine Schneidekontur-Linie der Datei Mitglied einer Weiß-/Lack-
  Zuordnung, wird diese Zuordnung nach dem Speichern nicht wiederhergestellt (Linie im Speicherstand doppelt → nicht
  eindeutig).
FREIGEGEBEN: 1.16.13 (17.12.2026, „Freigabe für 1.16.13“, im Projekt).

310 – Rechtsklickmenü aufräumen (Nutzer, 17.12.2026): „310 - Dialog Rechtsklick aufräumen / 1. Nur noch ein Punkt für
Weiß/Lack / 2. Bearbeitungspunkte für Schneidekontur und normale Kontur nur einmal, wo möglich. / 3. Funktionen für die
Schneidefunktion in einem Block zusammenfassen.“ Vorschlag mit Varianten A (flach mit Abschnitten), B (Untermenüs),
C (Mischform); Nutzer: „Mit 1. C, 2. entfällt und 3. direkt im Menü auf die Liste.“ → Variante C, „Alle drei …“
entfällt ersatzlos, Sperren/Ausblenden bleiben direkt im Menü. 310 GEKLÄRT (gebaut in 1.16.14).
- Gleiches Gerüst für Objekt- und Konturmenü (Auswahlen schließen sich aus → jeder Eintrag wirkt auf das Markierte).
- Objektmenü:
  Kopfzeile · Farbe zuordnen … · Umriss … · Weiß / Lack … · ✂ Schneidekontur ▸
  │ Kombinieren Strg+L · Kombination aufheben Strg+K · Gruppieren Strg+G · Gruppierung aufheben Strg+U ·
    Knoten bearbeiten F10
  │ Bild ▸ (nur Bilder) · Verlauf ▸ (nur Verläufe) · Umwandeln ▸ (Kontur in Fläche, Linie als Schneidekontur) ·
    Anordnen und transformieren ▸ (Ausrichten, Spiegeln, Drehung zurücksetzen, Kopieren in Reihe)
  │ Sperren · Ausblenden/Einblenden · Alle Sperren/Ausgeblendeten der Seite (direkt, wie bisher)
  │ Löschen Entf · Auswahl aufheben Esc
- Untermenü „✂ Schneidekontur“: Anlegen (CutPath) … · Aus Bildumriss … (Bilder) │ Bearbeiten (Abstand, Überfüllung) …
  (nur mit Zuweisung) · Flex-cut-Kontur hinzufügen … · In PrimeView-Schneidekontur umwandeln (n) (Linien der Datei)
  │ Schneidekontur entfernen.
- Konturmenü (Schneidekonturen markiert): Kopfzeile │ Bearbeiten (Abstand, Überfüllung) … · Flex-cut … · Von Objekten
  lösen · In normale Kontur umwandeln … │ Kombinieren/Kombination aufheben bzw. Kontur auflösen · Gruppieren/
  Gruppierung aufheben · Knoten bearbeiten │ Ausrichten und verteilen ▸ · Auswählen ▸ (Alle der Seite Strg+A, kleine
  Konturen …) │ Löschen (inkl. Überfüllung) Entf · Auswahl aufheben Esc.
- (1) Ein Eintrag „Weiß / Lack …“ → FinishDialog mit beiden Häkchen; mit vorhandener Zuweisung im Bearbeiten-Modus,
  neue Schaltfläche „Entfernen“. Entfallen: Lack als Fläche, Weiß als Fläche, Lack + Weiß, Alle drei, Weiß/Lack
  bearbeiten, Zuweisung entfernen.
- (2) „Knoten bearbeiten“ wählt den Editor nach Art (Form-Konturen Rechteck/Vieleck → Punkteditor, sonst
  Bézier-Knoteneditor); „Alle Gruppierungen aufheben“ als Umschalt-Variante von „Gruppierung aufheben“. „Umriss …“ und
  „Schneidekontur bearbeiten“ bleiben getrennt.
- (3) Linie als Schneidekontur übernehmen (140) und In normale Kontur umwandeln (300) als Gegenstücke unter Umwandeln
  bzw. im Konturmenü.
311 – Langsames Öffnen/Bearbeiten (Nutzer, 17.12.2026): „Warum dauert das öffnen und bearbeiten der Datei so lange?“
(FRP_Nymphenburger-Str-64_München_A3-Trägerplatte_bearbeitet.pdf; Original von AutoCAD LT 2021 über macOS Quartz).
- Befund: Original 75.185 Befehle, bearbeitete Fassung 3.131.604 (2,18 Mio. `j`, je 182.000 cs/sc; 93 % wirkungslos).
  Ursache in PrimeView: `vecedit.block` schrieb `State.replay` (alle Zustandsbefehle seit Seitenbeginn) vor jedes neu
  geschriebene Objekt – bei flach geschriebenen Inhalten wächst die Seite quadratisch. Nachgestellt: alle 6.703 Objekte
  um 5 pt verschoben → 4.181.799 Befehle.
- Auftrag: „Baue neu mit 310 und 311“ (Vorschlag: Korrektur in block, aufgeblähte Inhalte beim Öffnen entschlacken,
  PVt/Tf beim Speichern entfernen).
- Nebenbefund (nicht geändert): `State.fill/stroke` im Scan stimmen nicht immer mit dem tatsächlichen Farbstand überein
  (mit ihnen statt der Werte aus replay 243.910 abweichende Pixel) – derzeit nur für Farbabfragen genutzt.

GEBAUT in 1.16.14 (17.12.2026, ausgeliefert, freigegeben 20.12.2026 mit 1.16.17; Auftrag „Baue neu mit 310 und 311“):
- 310: `app._obj_menu` neu (Farbe zuordnen, Umriss, „Weiß / Lack …“ → `_finish_sel`, Untermenü „Schneidekontur“ →
  `_cut_submenu`; Kombinieren/Kombination aufheben/Gruppieren/Gruppierung aufheben (Umschalt = alle Ebenen,
  `_shift_held`)/Knoten bearbeiten; `_shape_menus` (Formen, Ecken, Behälter), Verlauf, Bild, Umwandeln (Kontur in
  Fläche, „Linie als Schneidekontur übernehmen …“ = `_cut_form_sel(cv, "line")`), `_arrange_menu` (Stapelfolge,
  `_align_menu`, Spiegeln, Drehung zurücksetzen, Kopieren in Reihe); Sperren/Ausblenden direkt; Löschen, Auswahl
  aufheben). `_cut_menu` neu im selben Gerüst (Bearbeiten, `_cut_more_actions` = Umwandeln der Datei-Linien/Flex-cut,
  Von Objekten lösen, In normale Kontur umwandeln │ Kombinieren … Knoten │ Formen, Ausrichten, Auswählen ▸ │ Löschen,
  Auswahl aufheben). `_edit_cut_nodes`: Rechteck/Vieleck-Form ohne Kurven → Punkteditor, sonst Bézier; F10 nutzt es
  ebenfalls. `_vec_menus`/`_cut_extra_actions` entfallen. „Weiß / Lack …“: ohne Zuweisung `_assign_sel` mit
  `settings.fin_uses` (zuletzt angehakt, Vorgabe White), mit Zuweisung `finishdlg.ask(edit=True, remove=True)`:
  Schaltfläche „Weiß/Lack entfernen“ (Rückgabe "remove"), abgehakte Kanäle werden entfernt
  (`_assign_apply(drop=True)`), ein Rückgängig-Schritt. Hilfetext angepasst.
- 311: `vecedit.compact_replay` in `block` (cm/gs/Beschneidungen vollständig, je Linienwert der letzte, je Farbe die
  letzte vollständige Angabe). Neues Modul `slim.py` (build.bat hidden-import): `squash` (wirkungslose
  Zustandsbefehle, leere q/Q, Textzustand ohne BT/Do), `needs_slim`/`bloated` (grobe Zählung ab 1 MB Inhalt, ≥ 50 %
  Zustandsbefehle), `slim_copy` beim Öffnen und Einfügen (Kopie %TEMP%\PrimeView\Bereinigt, `doc.origin` = Original,
  Statuszeile, Cache je Pfad/mtime/Größe, `cleanup` nach 3 Tagen), `tidy` beim Speichern (`Document.write`).
- Abweichung vom Vorschlag: /PVt-Wortmarkierungen bleiben beim Öffnen und Speichern erhalten – objsel liest daraus beim
  nächsten Öffnen die Wörter (Buchstaben in Kurven bleiben als Wort wählbar); RIPs übergehen Markierungen.
- Tests (offscreen): Original alle Objekte verschoben 4.181.799 → 301.529 Befehle, 21 → 8 s, pixelgleich; Guacamole,
  Herbstmarkt, Colandis, Design ebenfalls pixelgleich; bearbeitete Datei öffnen → bereinigt 3,1 Mio. → 255.717,
  pixelgleich (200 dpi); Menüs per Skript aufgebaut, Weiß/Lack anlegen → wechseln → entfernen, F10 Rechteck →
  Punkteditor; Regression treg, t294b/d, t295–t298, t302, t305, t307, t308, t309/b, tdel ohne Abweichung.
312 – Bohrmarken schneller (Nutzer, 17.12.2026): „Siehst du eine Möglichkeit die Bohrmarken auf eine andere Art zu
generieren? Bei dieser Datei dauert es so lange, dass die Funktion praktisch nicht nutzbar ist. Die Markierungen müssen
auch nicht in editierbare Elemente umgewandelt werden können, sondern nur bei der Übergabe zum Layout eingeblendet
sein.“ (FRP_ERGO_Thomas-Dehler-Str_München.pdf: 23 Seiten 500 × 500 mm, AutoCAD LT über macOS Quartz, 0,8–2,9 MB
Inhalt je Seite, bis 320.000 Befehle, 18.000–27.000 Objekte.)
- Befund: `hole_marks_pages` geht über `doc.vec_edit` (prepared_page: Formen einsetzen, Text in Kurven, Objekte
  einlesen, Seite neu schreiben) – gemessen 10–19 s je Seite, 23 Seiten ≈ 5–6 min; Nebenwirkung: Text der Seiten wird
  zu Kurven, weitere Schritte auf diesen Seiten langsamer.
- Vorschlag (vom Nutzer angenommen): Bohrmarken als Einstellung je Seite (wie Überfüllung je Seite), kein Objekt.
  Dialog bleibt; Setzen speichert nur die Werte (Durchmesser, Abstände, Anzahl, Linienstärke) je markierter Seite,
  Rückgängig wie gewohnt. In PrimeView als nicht wählbare Überlagerung angezeigt. Ausgabe: eigener angehängter
  Inhaltsstrom je Seite (vorne `q`, hinten `Q` + Marken in eigener q … Q-Klammer, Kennung für den Markenblock) – der
  vorhandene Inhalt wird nicht gelesen. Werte in `/PVState`, beim Öffnen wieder als Einstellung erkannt. Entfernen über
  denselben Dialog („Bohrmarken entfernen“ bzw. Anzahl 0).
- Antworten des Nutzers: „1. Nur bei „An PrintFactory Layout übergeben“. 2. Einfach mitdrucken. 3. Nicht umwandeln.“
  → Marken nur in der Übergabe an Layout (nicht Editor, Speichern unter, ProofView, CoCut, CorelDRAW); keine eigene
  Ebene, normal mitgedruckt; mit 1.16.10–1.16.14 als Objekte gesetzte Bohrmarken bleiben normale Objekte.
- Offen beim Bau: Da die Marken nur bei der Layout-Übergabe in die Datei kommen, gibt es beim Speichern keinen
  Markenblock – die Einstellung wird nur im `/PVState` gemerkt (wieder öffnen → Marken wieder als Einstellung).
  312 GEKLÄRT (gebaut in 1.16.15).
313 – Größere Miniaturen (Nutzer, 17.12.2026): „Kannst du die maximale Größe der Miniaturen in der Seitenleiste noch
erhöhen, ohne die Zeit beim öffnen deutlich zu verlängern?“ Messung je Miniatur: ERGO-Plan 320 px 0,079 s, 640 px
0,103 s; Engpass ist der Speicher (640 px ≈ 1,6 MB, mit 150 % Skalierung ≈ 3,7 MB je Seite). Vorschlag (Regler bis
640, ab 320 px nur Miniaturen im Umkreis der Ansicht, Speicher nach Größe begrenzt) – Auftrag „Baue mit 312 und 313.“

GEBAUT in 1.16.15 (17.12.2026, ausgeliefert, freigegeben 20.12.2026 mit 1.16.17; Auftrag „Baue mit 312 und 313.“; Basis 1.16.14):
- 312: neues Modul `holes.py` (build.bat hidden-import): `norm`, `freeze`, `points` (aus `app.hole_points`),
  `page_box`, `shapes`, `content` (`/PVholes BMC q 0 0 0 1 K … Q EMC`), `apply` (angehängte Ströme: vorne `q`, hinten
  `Q` + Marken; Seiteninhalt wird nicht gelesen), `store`/`read` (`/PVHoles` JSON am Seitenobjekt).
  `Document.page_holes` {Seiten-uid: Angabe} in `_state` und `_snap` (13. Stelle, undo/redo), `set_holes`,
  `_read_holes` beim Öffnen (Quelle 0), `duplicate` nimmt sie mit; `write(..., holes_out=)`: Layout → Marken
  anhängen (`last_holes`), sonst `/PVHoles` vermerken. `app.hole_marks_pages` neu (Dialog wie bisher, Titel
  „Bohrmarken“, Hinweis, „Bohrmarken entfernen“, Anzahl je Seite über `objsel.empty_page`), Aktion „Bohrmarken …“, im
  Viewer-Modus erlaubt; `_hand_over` mit `holes_out` nur für PrintFactory Layout, Statuszeile nennt die Anzahl.
  `canvas._add_holes`: Überlagerung (QGraphicsPathItem, Schwarz in Linienstärke, nicht wählbar) in `rebuild`.
- Dabei gefunden und behoben: `Document.write` las für /PVState jede Seite mit `objsel.page_objects` ein, auch ohne
  Zustand (`_state_page` prüft jetzt vorher, ob die Seite Zuweisungen/Überfüllung/Gruppen/Eigenschaften hat) –
  ERGO-Datei 3 Seiten schreiben 65 s → 2,6 s, alle 23 Seiten mit Bohrmarken an Layout 1,5 s (vorher ≈ 4 min).
- 313: `THUMB_MAX = 640`, `THUMB_LAZY = 320`, `THUMB_BYTES = 300 MB` (app.py); `_request_thumbs` fordert über 320 px
  nur Miniaturen im Umkreis einer Bildschirmhöhe an (Nachladen beim Blättern über den vorhandenen Timer);
  `_trim_thumb_cache` (Speicher nach Bytes, thumb_last je Seite nur das neueste). `ThumbList.eff()`: wirksame Größe
  höchstens Leistenbreite − 24 (20er-Schritte), Signal `resized`; Delegate und `_thumb_px` nutzen `eff()`;
  Anfangsbreite der Leiste höchstens wie bei 320 px.
- Tests (offscreen): ERGO 23 Seiten – Bohrmarken setzen ohne Aufbereitung, Überlagerung auf 23 Seiten, Layout-Datei
  92 Marken (Lage 15 mm vom Endformat geprüft), Speichern vermerkt /PVHoles, Wiederöffnen 23, Rückgängig;
  Miniaturen 640 px: 3 von 23 angefordert, nach Blättern die letzten 3; Regression gegen 1.16.14 ohne Abweichung
  (t302 erwartet geändert, Punkte identisch).

## In Arbeit (noch nicht freigegeben)

- ProofView 2.1.5: doppelte Konturen nach derselben Regel wie PrimeView 1.8.35 – wartet auf `ProofView_2.1.4.zip` vom
  Nutzer.

## Erledigt mit PrimeView 1.15.0 – 1.15.16 (04.–10.12.2026, freigegeben, im Projekt unter `primeview/`)

- PrimeView 1.15.16 (10.12.2026 freigegeben „Freigabe für 1.15.16“, `PrimeView_1.15.16.zip`, enthält 1.15.0–1.15.15):
  Punkte 189–198, 200–246, 248–254 (199 und 247 gestrichen). Die Abschnitte „Wünsche nach PrimeView 1.14.0“ bis
  „Wünsche nach PrimeView 1.15.14“ oben sind damit erledigt („noch nicht freigegeben“ dort gilt nicht mehr).
  Weiter offen: 210 Stufe 2, 237(d) „Jede Seite als eigene Datei“. Einzelheiten in VERSIONS.md.

## Erledigt mit PrimeView 1.11.0 – 1.14.0 (03./04.12.2026, freigegeben, im Projekt unter `primeview/`)

- PrimeView 1.14.0 (04.12.2026 freigegeben „Freigabe für 1.14.0“, `PrimeView_1.14.0.zip`, enthält 1.11.0–1.13.3):
  1.11.0 (148 Stufe 1) Bild vektorisieren (VTracer); 1.12.0 (151–153, 148 Stufe 2/3) Formen, Ausrichten/Verteilen,
  Anordnen, Knoteneditor; 1.13.0 (154–160, 162) Fang, Transformieren mit Griffen/Leiste, Farbfeld, Zwischenablage, Ecken,
  Zeichnen, Pfeiltasten; 1.13.1 (163–168); 1.13.2 (169–175) Teile herauslösen, Sperren, Messwerkzeug, Farbvorschau über
  das Profil, freier Drehpunkt, Drehwinkel je Objekt; 1.13.3 (176) Fang an der Objektkontur; 1.14.0 (177–188) leere
  Seite, Strg+X, Umriss/Kontur in Fläche, Palette + zuletzt verwendet, Spotfarbname, Drehpunkt-Fix, Knotenwerkzeuge.
  Einzelheiten in VERSIONS.md.

## Erledigt mit PrimeView 1.8.0 – 1.10.1 (16.11.–03.12.2026, freigegeben, im Projekt unter `primeview/`)

- PrimeView 1.10.1 (03.12.2026 freigegeben „Freigabe für 1.10.1“, `PrimeView_1.10.1.zip`, enthält 1.9.12 und 1.10.0):
  137 Kopierstempel – „Farbe anpassen“ heißt „Bild bearbeiten …“, Reiter „Retusche“ (nicht zerstörend, Striche in den
  Anpassungswerten, Retusche vor der Farbanpassung); 150 Schneidekontur-Namen als Wort (rill/nut); 1.10.0: 149 Weiß/Lack
  als Wort; 1.9.12: 134 erweiterte Seite in der Anzeige, 135 Seitenhintergrund Weiß/Grau/Raster (Taste H), 138 negativer
  Rand in „Zuschneiden und skalieren“, 140 „Linie übernehmen“, 146 offene Schnittkonturen schließen/verketten.
  Einzelheiten in VERSIONS.md.

- PrimeView 1.9.11 (03.12.2026 freigegeben „Freigabe für 1.9.11“, `PrimeView_1.9.11.zip`): Punkte 131–133, 136, 139,
  141–145, 147 – Fix Umlaute/Kästchen bei Type1C-Schriften (144), Lupe in „Farbe anpassen“ und keine Lupe beim Rechteck,
  Körnungs-Übersicht mit ganzem Bild, Freistellen/Hochrechnen nur im sichtbaren Ausschnitt, JPEG 2000, Abwählen neben der
  Seite und in der Miniaturleiste, „Einfügen …“ im Datei-Menü, Doppelklick Lupe = einpassen, Schneidekonturen in der
  Ansicht „Lack / Weiß / Schnittkontur“ anwählbar, Farbinfos des Objekts in der Statuszeile. Einzelheiten in VERSIONS.md.

- PrimeView 1.9.10 (29.11.2026 freigegeben „Freigabe für 1.9.10“, `PrimeView_1.9.10.zip`): Punkte 121–130 – Freistellen
  ohne GrabCut mit SAM-Klickpunkten, „Lasso mit Modell“, Kante verschieben/weich, Farbsaum entfernen, Ansicht vor
  Weiß/Schwarz/Grau, Lupe; Kontur auflösen (Löcher einzeln), kleine Schneidekonturen markieren; Überfüllung je Kante;
  Fix Füllmethode in Gruppen und Umlaute (127); MediaBox wächst um die Überfüllung; Hochrechnen nur des sichtbaren
  Ausschnitts, Seite auf Bildausschnitt zuschneiden, „Farbe anpassen“ nur im Ausschnitt. Einzelheiten in VERSIONS.md.

- PrimeView 1.9.9 (28.11.2026 freigegeben „Ok, ins Projekt“, `PrimeView_1.9.9.zip`): Punkte 117–120 – „Kante nachbessern“
  mit GrabCut (OpenCV aus der rembg-Umgebung) und sichtbaren Strichen, Ansichten beim Freistellen (durchscheinend, rote
  Maske, Leertaste = Original), Modelle BRIA RMBG (Lizenzhinweis) und BiRefNet massive, Freistellen rechnet mit dem
  aufgerichteten Bild und KI-Vorschau mit 1024 px. Einzelheiten in VERSIONS.md.

- PrimeView 1.9.7/1.9.8 (28.11.2026 freigegeben „Freigabe für 1.9.8“, `PrimeView_1.9.8.zip`): 1.9.7 Punkte 112–114 –
  Tonwertkorrektur/Gradation/Pipetten je Kanal, Statuszeile für beschnittene Bilder, Freistellen mit Bereich (Rechteck/
  Lasso) und Pinsel, Fix Sättigung CMYK; 1.9.8 Punkte 115/116 – Körnung mit Druckgrößen-Ansicht und Monitorabgleich, alle
  Real-ESRGAN-Modelle im Ordner models wählbar. Einzelheiten in VERSIONS.md.

- PrimeView 1.9.6 (28.11.2026 freigegeben „Freigabe für 1.9.6“, `PrimeView_1.9.6.zip`): Punkte 104–111 – Schneidekontur
  aus Bildumriss, Farbanpassung Helligkeit/Kontrast/Sättigung (nicht zerstörend), Freistellen einfarbig und mit rembg,
  Ausschnitt der Hochrechnen-Vorschau wählbar (Fix leere Übersicht), Rahmen in Gruppen, Bildinfos in der Statuszeile,
  Dateien nach Inhalt erkennen; dazu Überfüllung für Bilder mit Bildumriss-Kontur. Einzelheiten in VERSIONS.md.

- PrimeView 1.9.4/1.9.5 (27.11.2026 freigegeben „Freigabe für 1.9.5“, `PrimeView_1.9.5.zip`): 1.9.4 Punkt 102 Gruppieren
  (`groups.py`, Strg+G/Strg+U, Klick = äußerste Gruppe, Strg+Klick = Element) und Punkt 103 Schneidelinien in eigener
  Ebene (`cutlayer.py`, Ebene „Schnittkontur + Überfüllung“, Überfüllung über Druck/unter Weiß-Lack, Schneidekonturen
  ganz oben; Abweichung von 103 (b) siehe VERSIONS.md); 1.9.5 Fix Überfüllung an Kerben und an Bögen, die breiter als
  ihre Basis sind (GCDT_bleed.pdf).
- PrimeView 1.9.2/1.9.3 (27.11.2026 freigegeben „Freigabe für 1.9.3“, `PrimeView_1.9.3.zip`): 1.9.2 Real-ESRGAN – Vulkan-Fehler
  („vkQueueSubmit failed -4“, Intel UHD 770) und leere Ergebnisse erkennen, automatisch mit kleinerer Kachel (128/64/32)
  neu versuchen, Kachel merken, Einstellung „Real-ESRGAN Kachel“; 1.9.3 Strg+Klick-Einzelkontur deutlich gestrichelt
  (weiße Unterlage), Rechtsklick behält sie, Hinweise in der Statuszeile. Wird mit Punkt 102 (Gruppieren) teilweise
  ersetzt (Strg+Klick nur noch in Gruppen).
- PrimeView 1.9.1 (27.11.2026 freigegeben, `PrimeView_1.9.1.zip`): Fix „Bild hochrechnen“ mit Real-ESRGAN – Abbruch bei
  ca. 88 % bei großen Bildern (4×-Zwischenbild über Pillows Grenze von 179 MP), Fortschritt nach der letzten
  Prozentmeldung, Fehler als Meldung statt nur Statuszeile.
- PrimeView 1.9.0 (26.11.2026 freigegeben „Freigabe!“, `PrimeView_1.9.0.zip`): Punkte 98–101 – (98) Zerlegen mit
  innen liegenden Schneidekonturen (Häkchen, Zuordnung nach Flächenanteil, Beschriftung außerhalb der Rahmen);
  (99) Schneidekonturen mit verschiedenen Einstellungen zu einer Gruppe verschmelzen (jedes Mitglied behält Abstand,
  Ecken, Löcher, Überfüllung; Strg+Klick wählt ein Mitglied, Mitglieds-Aktionen im Konturmenü); (100) doppelte
  Schnittkonturen beim Umwandeln in CutPath entfernen (Häkchen in der Abfrage); (101) „Bild hochrechnen …“ klassisch
  (Lanczos + Schärfen) oder mit Real-ESRGAN, Vorschau 100 %, Hinweis bei niedriger Auflösung. Erster Build startete nicht
  (leeres `__init__.py`), korrigierte ZIP ausgeliefert.
- PrimeView 1.8.42 (26.11.2026 freigegeben „Freigabe für 1.8.42“, `PrimeView_1.8.42.zip`, enthält 1.8.39–1.8.41):
  1.8.39 Punkte 87, 89, 90 (Hervorhebung der Schneidekonturen, Vorgabe CutPath mit Abfrage beim Öffnen, Verläufe in der
  Aufbereitung – vom Nutzer unter Windows getestet); 1.8.40 Punkte 91, 92 (Objektauswahl nach Farbregeln, Einstellungen je
  Kontur, im Spalt die kleinere Überfüllung); 1.8.41 Punkte 93–95 (Konturen pixelgenau, Rahmen markiert Konturen, Konturen
  kombinieren/trennen); 1.8.42 Punkte 96, 97 (Anzeige ohne TrueType-Hinting, Überfüllung für Verläufe).
- PrimeView 1.8.38 (26.11.2026 freigegeben, `PrimeView_1.8.38.zip`): Punkte 82–86 und Fix 88 – Schneidekontur als
  Rechteck/Vieleck mit Punkteditor, Datei-Konturen umwandeln, Bearbeiten im Konturmenü, Farbregel auf Schneide-Spotfarbe =
  PrimeView-Kontur, Zerlegen/Zuschneiden ab Schneidekontur, Überfüllungsecke bei Kontur neben der Objektecke.

- PrimeView 1.8.37 (24.11.2026 freigegeben, `PrimeView_1.8.37.zip`): Punkte 79–81 – Doppelkonturen rot in „Lack / Weiß /
  Schnittkontur“, Überfüllung für Bilder (Kantenpixel/spiegeln), JPG/PNG/TIFF öffnen (`image_ppi` 120).

- PrimeView 1.8.36 (24.11.2026 freigegeben „Freigabe für 1.8.36“, `PrimeView_1.8.36.zip`, enthält 1.8.35): Punkte 75–78 –
  Ebenen auf jeder Seite (`viewlayers.py`), negativer Abstand beim Anlegen der Schneidekontur, Umrisse-Menü ohne
  „Schnittvorschau über der Seite“ und „Lack / Weiß / Schnittkontur“, „Zurücksetzen“ in „Zuschneiden und skalieren“.
- PrimeView 1.8.35 (mit 1.8.36 freigegeben): doppelte Konturen in den Umrissen nach der ProofView-Regel (doppelte
  Schnittkontur – alle Schneide-Spotfarben als eine Gruppe – und doppelte Kontur in derselben Spotfarbe, ab 0,5 mm),
  Statuszeile mit Wortlaut wie im ProofView-Preflight.

- PrimeView 1.8.34 (23.11.2026, freigegeben „Freigabe“, `PrimeView_1.8.34.zip`): Überfüllung in der über „Farben
  ersetzen“ zugeordneten Spotfarbe (Anlass `REA_TTO_Pfade_spot.pdf`), ausgeblendete Farben ohne Überfüllung,
  Umbenennungen wirken mit. Einzelheiten in VERSIONS.md.

- PrimeView 1.8.33 (22.11.2026, freigegeben „Freigabe“, `PrimeView_1.8.33.zip`): „Kanten verlängern“ an Ecken der
  Schneidekontur in beide Richtungen mit Gehrungsecke (Wunsch 22.11.2026, Colandis-Pfeil-Logo); Option „rundum“ entfällt
  (Nutzer). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.32 (22.11.2026, freigegeben „Freigabe!“, `PrimeView_1.8.32.zip`): Überfüllung exakt mit 0,3 pt innen
  (Punkt 68), Form „Kanten verlängern“/„rundum“ (Punkt 69), letzte Kontur entfernt → Überfüllung weg (Punkt 70), Alt-Rahmen
  von außen (Punkt 71), Strg+A alle Objekte (Punkt 72), Schneidekonturen direkt markieren und löschen (Punkt 73), Ebenen
  Druck/Weiß/Lack/Überfüllung in der Datei und „Ebenen ▾“ mit Auge/Schloss, Überfüllung am Bildschirm 50 % abgesoftet
  (Punkt 74). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.31 (22.11.2026, freigegeben „Freigabe für 1.8.31“, `PrimeView_1.8.31.zip`): Rahmen wie CorelDRAW
  (Punkt 64), Seite duplizieren Strg+D (Punkt 65), Überfüllung an Schneidekonturen (Punkt 66, neues Modul `bleed.py`),
  Schneidekontur im Rechtsklickmenü bearbeiten/versetzen/entfernen (Punkt 67); dazu exakte Kontur ohne Abstand und
  „Ecken abrunden (nur mit Abstand)“. Einzelheiten in VERSIONS.md.

- PrimeView 1.8.30 (22.11.2026, freigegeben, `PrimeView_1.8.30.zip`): Schneidekontur der Objektauswahl nur außen, Häkchen
  „Innere Konturen mitschneiden“ (Punkt 62). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.29 (22.11.2026, freigegeben, `PrimeView_1.8.29.zip`): Lack + Weiß transparent (Punkt 60), Strg+L/Strg+K
  (Punkt 61), schnellerer Neuaufbau nach Zuweisungen (Punkt 63). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.28 (21.11.2026, freigegeben, `PrimeView_1.8.28.zip`): Tonwert nur bei echten Spotfarben (Punkt 59),
  Hinweis „Tonwert 0 %“ bei Konturen (Punkt 57), „Anwenden auf“ nur bei Fläche+Kontur (Punkt 58). Einzelheiten in
  VERSIONS.md.

- PrimeView 1.8.27 (21.11.2026, freigegeben, `PrimeView_1.8.27.zip`): „Spotfarbe zuordnen …“ für markierte Objekte und
  einzelne Teile (Punkt 56, Tonwert bleibt); „Kombinieren“ wie CorelDRAW – Teile eines Objekts als eigene Kombination
  (nur Auswahl), mehrere Objekte echt zu einem Pfad (Farbe/Position des obersten). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.26 (21.11.2026, freigegeben „1.8.26 ins Projekt“, `PrimeView_1.8.26.zip`): Kennzeichen für „Lack + Weiß“ und
  „Alle drei“ (Punkt 54); Gruppierung/Kombination für die Objektauswahl aufheben und wiederherstellen, Teile einzeln
  zuweisen und entfernen (Punkt 55); Ansicht bleibt nach Bearbeiten und Rückgängig stehen. Einzelheiten in VERSIONS.md.

- PrimeView 1.8.25 (20.11.2026, freigegeben „1.8.25 ins Projekt“, `PrimeView_1.8.25.zip`): RGB-Output-Intent (sRGB aus
  Canva) wird bei der Übergabe an PrintFactory Editor/Layout entfernt – Weiß/Lack landen damit wie bei Colandis in den
  Kanälen White/Varnish. Einzelheiten in VERSIONS.md.

- PrimeView 1.8.23–1.8.24 (20.11.2026, freigegeben „So ins Projekt.“, `PrimeView_1.8.24.zip`): berechnete Ränder im
  Randfeld bei Endformat (Punkt 50), „In Einzelobjekte zerlegen …“ (Punkt 51), Schneidekonturen zählen beim Zerlegen mit
  der Linienmitte (Punkt 52), Verschmelzen schließt Rundungsfugen bis 0,01 pt (Punkt 53); dazu Fix heller Strich am
  rechten/unteren Seitenrand in der Anzeige (Seitenbild auf ganze Pixel je Achse). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.22 (19.11.2026, freigegeben, `PrimeView_1.8.22.zip`): Eingabefelder markieren beim Anklicken den Inhalt,
  Zahlenwerte nach Tipp-Pause übernommen – in `pf_style.py`, für alle fünf Programme (Punkt 49).

- PrimeView 1.8.21 (19.11.2026, freigegeben „1.8.21 ins Projekt“, `PrimeView_1.8.21.zip`): Beschneiden (C) ohne Dialog,
  Start mit ganzer Seite als Rahmen; „Zuschneiden und skalieren“ nur noch per Rechtsklick (Punkt 48).

- PrimeView 1.8.19–1.8.20 (19.11.2026, freigegeben „Freigabe. Ab ins Projekt.“, `PrimeView_1.8.20.zip`): Größe
  „Endformat“ mit „Ausgangsformat beibehalten“, Motiv Einpassen / Füllen – Rand wird schmaler / Füllen – Motiv wird
  beschnitten, Ausrichtung 9 Punkte, Vorschau mit tatsächlichen Rändern (Punkt 47). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.16–1.8.18 (19.11.2026, freigegeben „1.8.18 ins Projekt“, `PrimeView_1.8.18.zip`): Element entfernen
  (Punkt 42), Beschneiden per Rahmen (Punkt 43), Größenfeld zeigt aktuelle Größe (1.8.17), Beschneiden für alle
  markierten Seiten und Fix Feld B (Punkt 46). Grundsatz (Nutzer): Änderungen wirken immer nur auf die in der
  Miniaturleiste markierten Seiten. Einzelheiten in VERSIONS.md.

- PrimeView 1.8.10–1.8.15 (18.11.2026, freigegeben „1.8.15 ins Projekt“, `PrimeView_1.8.15.zip`): Zuschneiden und
  skalieren (Punkt 38), Randfläche in Hintergrundfarbe (1.8.11), Speicherordner = Ordner der Datei (Punkt 39), Option
  „Weißen Rand hinzufügen“ (Punkt 41), seitengroße Rechtecke unter dem Hintergrund ausgeblendet (Punkt 40). Einzelheiten
  in VERSIONS.md.

- PrimeView 1.8.8–1.8.9 (17.11.2026, freigegeben „Passt. Ins Projekt.“, `PrimeView_1.8.9.zip`): 1.8.8 Kennzeichen
  einheitlich – Weiß mint, Lack rosa, Schneidekontur magenta (gezeichnete Symbole statt ◆ ◻, die Windows als Emoji zeigte);
  1.8.9 Weiß-/Lackflächen bleiben bei der Aufbereitung (Editor, CorelDRAW, CoCut) ein Objekt. Einzelheiten in VERSIONS.md.

- PrimeView 1.8.6–1.8.7 (17.11.2026, freigegeben „1.8.7 ins Projekt“, `PrimeView_1.8.7.zip`): 1.8.6 Fix – Pinselschrift-
  Buchstaben mit sich selbst schneidendem Umriss (orange „b“ im Herbstmarkt) waren nicht wählbar (Füllregel jetzt über
  Umlaufzahl je Flächenstück, auch für CoCut/CorelDRAW/Editor); 1.8.7 Wunsch: Alt + Rahmen wählt vollständig
  umschlossene Objekte ab (Wörter nur ganz). Einzelheiten in VERSIONS.md.

- PrimeView 1.8.3–1.8.5 (17.11.2026, freigegeben „1.8.5 ins Projekt“, `PrimeView_1.8.5.zip`): 1.8.3 AI-Dateien öffnen
  (Punkt 36), 1.8.4 Werkzeug „Objekte auswählen“ mit Schneidekontur (Abstand) / Lack / Weiß für gewählte Objekte
  (Punkt 37; Antworten des Nutzers: Kontur mit einstellbarem Abstand, Weiß/Lack auf der Kante, Bilder nur als Rechteck,
  Doppelklick = gleiche Farbe), 1.8.5 Fix fehlende Punzen (nonzero exakt, auch CoCut/CorelDRAW/Editor) und Fugen
  zwischen aneinanderstoßenden Teilen. Einzelheiten in VERSIONS.md. Offen: Windows-Test des Rechtsklick-Menüs und der
  Kontur mit Abstand am Plotter. Idee (nicht beauftragt): Fugen-Schließen auch für Farbregeln/CoCut; Option „auf Grafik
  zuschneiden“ (ArtBox) für AI-Dateien.

- PrimeView 1.8.2 (16.11.2026, freigegeben „Sieht gut aus. Ins Projekt.“, `PrimeView_1.8.2.zip`):
  Punkt 34 – „In PrintFactory Editor öffnen …“ mit Dialog und Aufbereitung (Linien in Objekte, verschmelzen,
  doppelte/verdeckte entfernen, glätten an; Weiß aussparen aus – nur opake Medien; Text in Kurven nur erzwungen durch die
  Aufbereitung). Punkt 35 – Haarlinien auf Mindestbreite (Standard an, 0,10 mm, „nur Haarlinien“ / „alle dünneren
  Linien“; Schneidekonturen bleiben). Für PrintFactory bleiben Output Intent, Metadaten, Ebenen, PDF-Version und
  transparent aufgerufene Gruppen erhalten (Fix Guacamole-Schüssel). Layout ohne Dialog. Einzelheiten in VERSIONS.md.
  Offscreen getestet; Rückmeldung des Nutzers: „Sieht gut aus.“

- PrimeView 1.8.1 (16.11.2026, freigegeben „1.8.1 ins Projekt“, `PrimeView_1.8.1.zip`, enthält 1.8.0):
  Punkt 33 SVG-Dateien. Neues Modul `svgdoc.py` (build.bat hidden-import `primeview.svgdoc`, `svglib.svglib`,
  `reportlab.graphics.renderPDF`, `--collect-data reportlab`, Submodule `reportlab.pdfbase`/`reportlab.graphics`;
  requirements `svglib>=1.5,<3`, `reportlab>=4.0`). `convert(path)` → `SvgResult(pdf, notes, size_mm)`: `.svgz` entpacken,
  `_repair` (`data:img/` → `data:image/`), `_inspect` (lxml mit Entities; zählt nur Elemente im SVG-Namensraum,
  `foreignObject` mit `requiredExtensions` = private Illustrator-Daten zählt nicht; sammelt font-family/-weight/-style),
  `_register_fonts` (Windows-Registry-Schriften .ttf/.ttc über `_pick_font` nach Familie, Stärke 100–900, kursiv →
  `svglib.svglib.register_font`; sonst svglib/fontconfig), `svg2rlg` + `renderPDF.drawToFile(autoSize=1)` nach
  `%TEMP%\PrimeView\SVG\<hash>\<Name>.pdf`, `_patch_images` (reportlab-Bilder mit `mask="auto"`, Palettenbilder → RGBA:
  Transparenz bleibt), `_clean_pdf` (leere BT/ET-Blöcke und unbenutzte Schriften – reportlab setzt immer Times-Roman –
  entfernen). Hinweise: Datei repariert, Text eingebettet/Ersatzschrift, Pixelbilder, nicht umgesetzte Elemente (filter,
  mask, foreignObject, pattern, animate). `cleanup()` löscht Umwandlungen > 3 Tage (4 s nach Start).
  `Document.origin` / `display_path` (Original statt temporärer PDF); in `app.py` alle `doc.path` → `display_path`
  (Titel, Zuletzt geöffnet, last_dir, Namensvorschlag, Übergabe-Namen, Druckname, Farbzuordnungen). `open_file`
  wandelt SVG über `_convert_svg` (Wartecursor, Fehlermeldung), Statuszeile „SVG umgewandelt: B × H mm · Hinweise“;
  `_insert_files` wandelt SVGs vor `insert_file`; Datei-/Einfügen-Dialog `svgdoc.FILE_FILTER`; Ziehen & Ablegen (app,
  canvas, thumbs) und Befehlszeile nehmen .svg/.svgz. installer.iss: Aufgabe `svgopenwith` (ProgId `PrimeView.SVG`,
  OpenWithProgids .svg/.svgz, SupportedTypes). Getestet offscreen mit den vier Dateien des Nutzers: ridestall 735,3 ×
  172,0 mm (Ersatzschrift, „Text in Kurven“ wandelt 12 Textblöcke), Suzuki 132,3 × 89,0, Malteser 544,9 × 132,3 (ohne
  Hinweise), 3defacto 309,3 × 207,4 (repariert, Pixelbild mit Transparenz – weiße Schrift erst auf dunklem Grund
  sichtbar); Öffnen, Titel, Zuletzt geöffnet, Einfügen als zweite Seite. Unter Windows bestätigt (16.11.2026: Installation ok, JetBrains Mono gefunden und eingebettet) (Build mit
  reportlab/svglib, Schriftsuche über die Registry).

- PrimeView 1.8.0 (16.11.2026, mit 1.8.1 freigegeben, baut auf PageView 1.7.14 auf):
  Punkte 31 und 32.
  (32) Umbenennung PageView → PrimeView (Name vom Nutzer gewählt; „to prime“ = vorbereiten/grundieren). Paket
  `primeview/`, `PrimeView.exe`, `primeview.ico`, `primeview/icon.png`, Setup `PrimeView_Setup_x.exe`; alle Texte per
  Ersetzung PageView → PrimeView. `settings.config_path`: erster Start kopiert `%APPDATA%\PageView` (Einstellungen +
  Farbzuordnungen) nach `%APPDATA%\PrimeView` (`OLD_NAME`, `shutil.copytree`, alter Ordner bleibt).
  `recolor_dialog.FILE_FORMATS` liest „PageView-Farbzuordnungen“ weiter, geschrieben wird „PrimeView-Farbzuordnungen“;
  Endung `.pvcolors` bleibt. `dialogs.default_cocut_dir`: vorhandenes `Dokumente\PageView-CoCut` (CoCut-Hotfolder) wird
  weiter benutzt, sonst `PrimeView-CoCut`. Temp-Ordner `%TEMP%\PrimeView`; `app._clean_old_temp` löscht `%TEMP%\PageView`
  3 s nach dem Start. Drag-MIME `application/x-primeview-pages`. installer.iss: AppId unverändert,
  `UsePreviousAppDir=no`/`UsePreviousGroup=no`, eigene Profile aus `{autopf}\PageView\profile` per `external` übernommen,
  `[Code] CurStepChanged(ssPostInstall)` löscht `{autopf}\PageView`, `{autoprograms}\PageView`, Desktop-`PageView.lnk`;
  `[Registry]` entfernt `PageView.PDF`, `Applications\PageView.exe`, OpenWithProgids-Wert `PageView.PDF`. Keine
  AppUserModelID gesetzt (wie bisher). Icon (16.11.2026, nach Entwürfen A–D, Icon C, Gamut+Zusatzelement-
  Varianten vom Nutzer gewählt): Gamutkörper aus `proofview.ico` (256 px, Lupe entfernt, Lücke per OpenCV-Inpainting
  innerhalb der konvexen Hülle ergänzt, graue Begrenzung 128/136/150 nachgezogen), auf 84 % verkleinert vor einer
  Seite mit umgeklappter Ecke (Fläche 241/243/245, Ecke 196/202/211, gleiche graue Begrenzung), davor ein kräftiger
  dunkelgrauer Pfeil nach rechts (Fläche 96/105/120) mit hellem Rand wie die ProofView-Lupe (208/212/218, 5,5 px bei 256 px, etwas dünner als der Lupenring) und schmaler grauer Außenlinie (128/136/150, 1,5 px). `.ico` 16/20/24/32/40/48/64/128/256 per
  Verkleinerung aus 256 px; Erzeugungsskript nicht im Projekt (Binärdateien nur in der ZIP).
  (31) Übergabe an PrintFactory: `app._remove_invisible_file(path)` (pikepdf, `corel.remove_invisible`, speichert nur bei
  Treffern über `.tmp` + `os.replace`); `_hand_over(..., clean=)` nur für Layout/Editor mit Einstellung `pf_invisible`
  (Standard an, Häkchen in den Einstellungen unter den PrintFactory-Pfaden); Statuszeile „n unsichtbare(s) Objekt(e)
  entfernt“. ProofView-Übergabe unverändert. Pixelvergleich (60 dpi, alle Seiten): Herbstmarkt 63 entfernt,
  Praxisschild 2, Guacamole 10, A4_2024P_test 0 – jeweils Abweichung 0.
  Getestet offscreen (Start, Migration, Einstellungsdialog, Übergabe mit Schein-Programm, Werkzeugleiste). Setup/
  Umstieg nicht unter Windows getestet.
  Projektordner: seit der Freigabe 16.11.2026 `primeview/` (Projektanweisung vom Nutzer angepasst), `pageview/` entfernt.

## Erledigt mit 1.7.13 – 1.7.14 (15.11.2026, freigegeben, im Projekt)

- 1.7.14 (15.11.2026, gebaut und ausgeliefert, baut auf 1.7.13 auf): Punkte 29 und 30. Geändert gegenüber 1.7.13:
  LIESMICH, `__init__`, `app.py`, `dialogs.py` (Hilfetext), `icons.py`, `settings.py`. `pf_style.py` unverändert.
  (30) Werkzeugleiste wie ProofView (Reihenfolge vom Nutzer am 15.11. bestätigt): Leiste 1 `tb` = Datei │ ◀ n / N ▶ │
  Einpassen · Breite │ − · 100 % · + · Lupe · T │ −90° · +90° · Vergleich · Kette; Leiste 2 `tb2` = Ansicht-Auswahl ·
  Trim/Media · Fächer · Umrisse ▾ · Vollbild │ Löschen · Einfügen · Farben · ↶ · ↷ │ Drucken … ?. `_build_toolbar`
  legt erst alle Aktionen an und setzt die Leisten am Ende zusammen (`a_zout`/`a_zin` neu als Attribute); „Datei“ ohne
  „▾“. Breiten offscreen 806 + 851 px, Umbruch von Leiste 2 wie bisher (`_wrap_toolbars`). Drehen bleibt an der
  ProofView-Stelle, dreht aber weiter die Seiten (nicht nur die Anzeige).
  (29) `cmp_btn` (Symbol `compare`, schaltet den Ansichtsmodus „Vergleich“, der Eintrag in der Auswahl bleibt;
  `_on_cmp_btn`, `_sync_cmp_btn`) und `link_btn` (Symbol `link`, nur im Vergleich aktiv, jeder Vergleich beginnt
  synchron; Menü „Umrisse mitkoppeln“ = `a_link_outline`, Einstellung `link_outline`, Standard an). Das Kästchen
  `cmp_sync` in der Vergleichsleiste entfällt; `_linked()` ersetzt die Abfragen. Kette an = Zoom, Bildlauf und Umrisse
  gekoppelt; aus (oder „Umrisse mitkoppeln“ aus) = Umrissansicht je Seite: `_outline_split()`, `set_outline_mode` wirkt
  dann nur auf `self.active`, `_show_outline_state()` zeigt Schaltfläche/Menü/Legende der aktiven Seite (bei
  Aktivwechsel aufgerufen), `_join_outlines()` gleicht beim Einschalten an die aktive Seite an; außerhalb des Vergleichs
  übernimmt `canvas2` die Umrissansicht von `canvas`. Symbole `compare`/`link` aus ProofView in `icons.py`,
  `OUTLINE_CHECKED` (grauer Grund, blauer Rand) wie ProofView. Trim/Media und Spotfarben-Fächer gelten weiter für beide
  Seiten (hängen am Dokument). Getestet offscreen (A4_2024P_test.pdf): Reihenfolge, Umbruch, Vergleich per Schaltfläche/
  Auswahl/Esc, Zoom und Umrisse gekoppelt und getrennt. Nicht unter Windows getestet.

- 1.7.13 (15.11.2026, gebaut und ausgeliefert): Punkte 26–28. Geändert gegenüber 1.7.12: LIESMICH, `__init__`, `app.py`,
  `canvas.py`, `recolor.py`, `render.py`.
  (26/28) `recolor._welded_shapes(src, keys, scan)` ersetzt `_welded_contours`: Gruppe = alle Farben einer Funktion mit
  derselben Spotfarbe (plus fast gleiche Farben), andere Farben HIDE, Gruppenfarben bei mehreren Farben auf die
  Hilfs-Spotfarbe `GROUP_NAME = "PVForm"` gesetzt → `corel.export` verschmilzt alles zu einer Form. `_combined_ops(instrs,
  fill)`: löst q/cm auf (Seitenkoordinaten, `_mat_mul`), lässt Beschneidungspfade weg, schreibt ALLE Teilpfade als einen
  Pfad – Kontur `… h S`, Fläche `… h f` (nonzero; Teilpfade aus `f*`-Objekten orientiert: Außenring gegen, Löcher im
  Uhrzeigersinn, `_sub_area`/`_sub_reverse`; Buchstaben `f` unverändert). `rewrite_source`: `groups[(use, Ziel)]`,
  `shape_cache` je Farbmenge, `welded[(keys[0], use)]`. `_contour_ops` ist damit unbenutzt.
  Design.pdf Creme + Schwarz: je 1 Weiß, 1 Lack, 1 Kontur (783 Teilpfade); Praxisschild Petrol 258 Teilpfade.
  (27) `canvas.PageItem._set_gray`: `QGraphicsColorizeEffect` mit `FINISH_GRAY = 150/150/150` auf Grund- und Detailbild
  (Graustufen, per „Screen“ auf 150–255 aufgehellt), weißer Schleier entfällt.
  Dazu: `render.finish_info` cached je (Pfad, mtime, Größe) statt nur Pfad.
  Hinweis (15.11.2026 abends): Der Arbeitsordner der Sitzung wurde zurückgesetzt; der Nutzer hat `PageView_1.7.13.zip`
  wieder hochgeladen (Quellen 1.7.13 liegen damit wieder vor). Im Projekt steht weiter 1.7.12, Freigabe steht aus.

## Erledigt mit 1.7.12 (15.11.2026, freigegeben, im Projekt)

23. Farbpipette im Dialog „Farben ersetzen“ (Wunsch 15.11.2026, noch nicht bauen): Farbe in der Seite anklicken und
    damit die passende Zeile in der Farbtabelle des Dialogs markieren. Ansatz: Pipetten-Schaltfläche im Dialog, Dialog
    solange nicht modal/ausgeblendet, Klick in `PageCanvas` → Objekt unter dem Zeiger (Geometrie + Farbschlüssel aus
    `corel.collect_strokes` wie in der Umrissansicht) → Zeile `(key, f/s/a)` wählen; Rückfall über den Farbwert des
    Pixels, wenn kein Vektorobjekt getroffen wird (Bild/Verlauf → Hinweis).

24. Fehler: Umrissansicht/Aufbereitung hängt bei Pfaden mit sehr vielen Teilpfaden (gemeldet 15.11.2026, `Guacamole.pdf`
    aus Canva; noch nicht bauen). Nicht die Transparenz ist die Ursache (Datei: nur Flächendeckkraft ca 0,5 / 0,56 und
    einmal 0, Formen mit Transparenzgruppe, keine Masken/Füllmethoden), sondern die Illustration in Form `X15/X5`: 121
    Füllungen mit zusammen 3612 Teilpfaden, ein Objekt mit 3264. `corel._obj_geometry` baut die Fläche Teilpfad für
    Teilpfad auf (`g.union(p)` bzw. `g.buffer(0.01).contains(p)` + `difference`) → quadratisch, > 100 s (Abbruch im
    Test). Betroffen: `find_stacked` (Umrissansicht, Doppelkonturen) und `_weld_collect.geom_of` (CorelDRAW/CoCut-
    Aufbereitung, Schnittvorschau, Schneidekontur/Lack/Weiß). Messung: Text in Kurven 0,5 s, `collect_strokes` 0,6 s,
    danach hängt es. Ansatz: Fläche in einem Schritt bilden (Ringe nach Umlaufrichtung trennen, `unary_union` der
    Außenringe minus `unary_union` der innenliegenden Gegenringe, Enthaltensein über STRtree/prepared geometry statt
    Puffer je Schritt); zusätzlich Zeitgrenze/Abbruchmeldung statt endlosem Rechnen.

25. Umrisse-Menü: Eintrag „Lack / Weiß“ (Wunsch 15.11.2026, mit „1.7.12 bauen“ beauftragt): unter „Schnittvorschau über
    der Seite“. Umgesetzt als Ansicht: Seite aufgehellt, Lackflächen rosa, Weißflächen mint, Schneidekontur magenta.

- 1.7.12 (15.11.2026, gebaut, freigegeben 15.11.2026): Punkte 23–25. Geändert gegenüber 1.7.11: LIESMICH, `__init__`, `app.py`,
  `canvas.py`, `corel.py`, `outline.py`, `recolor_dialog.py`.
  (23) Pipette: `RecolorDialog(..., picker=)`, `b_pick` „⌖ Pipette“ + `pick_lbl` in der Kopfzeile links, `_start_pick`
  (Fenster 35 % deckend, `grabMouse(CrossCursor)`, `grabKeyboard`), `mousePressEvent`/`keyPressEvent`/`reject` im
  Pipettenmodus, `select_by_rgb(rgb)` (nächste Farbe über `row_rgb`, `PICK_EXACT = 6`, `PICK_NEAR = 36`, markiert alle
  f/s/a-Zeilen der Farbe). `app.pick_page_rgb(gpos)`: Seite unter dem Bildschirmpunkt (`canvas._item_at_view`), 0,5-pt-
  Ausschnitt der ORIGINALDATEI (`src.path`, ohne Regeln/Bibliothek/Monitorprofil) mit `render_pil` Maßstab 12, mittlerer
  Pixel. Offscreen nur die Logik getestet (Maus-Grab und Fensterdeckkraft gibt es dort nicht) – unter Windows prüfen.
  (24) `corel._fill_geometry_many` (ab `MANY_SUBS = 40` Teilpfaden: Ringe nach Richtung, `unary_union`, Löcher/Inseln über
  `shapely.contains` mit vorbereiteter Geometrie; even-odd über `polygonize` + Überdeckungszahl), `find_stacked` mit
  Vorauswahl (Flächenverhältnis, `_bbox_iou`), Vereinigungsfläche = A + B − Schnitt. Guacamole: Umrisse 3,5 s (vorher
  > 100 s), CoCut-Aufbereitung 6 s. Keine Zeitgrenze eingebaut.
  Zusätzlich gefunden: `_inline_once` verlor die Deckkraft einer halbtransparent aufgerufenen Form (Inhalt setzt selbst
  `ca 1`) → Grafikzustände der eingesetzten Form werden mit ca/CA des Aufrufers multipliziert (Stapel `astack`).
  Guacamole: Abweichung zum Original 6,0 % → 1,8 % der Pixel (Rest: Gruppen- statt Objekttransparenz bei Überlappung).
  (25) `outline.FINISH = "finish"`, `FILL_KEYS`, `_collect` liefert `layers["_white"]`/`["_varnish"]` = [(even-odd,
  Teilpfade)]; `canvas.FINISH_FILL`, `PageItem.set_outline(..., only="finish")` (weißer Schleier 170, gefüllte Pfade
  Alpha 150, nur Ebene „cut“ als Linie), `_outline_only` liefert „finish“; `app._on_outline_shown` meldet die Anzahl.

## Erledigt mit 1.7.11 (15.11.2026, freigegeben, im Projekt)

20. Schnittvorschau über der Seite (Wunsch 14.11.2026, noch nicht bauen): im Umrisse-Menü (Umrisse / Umrisse über der
    Seite / Schnittvorschau (wie an CoCut) / Aus) ein zusätzlicher Eintrag „Schnittvorschau über der Seite“ – die Konturen
    der aufbereiteten CoCut-Fassung über dem Seitenbild statt auf leerem Grund. Ansatz: neuer Modus in `outline.MODES`
    (CUT-Berechnung, Darstellung wie OVER), `canvas.PageItem.set_outline` / `app.a_outline`-Menü und Kontextmenü.

21. Fehler: unsichtbarer Text wird als Doppelkontur markiert (gemeldet 15.11.2026, `Orange_Braun_Gelb_Illustrativ_
    Herbstmarkt.pdf` aus Canva; noch nicht bauen). Canva schreibt bei Schrift mit Schatten den Text dreimal: Schatten
    (versetzt, 128/76/27), eine schwarze Kopie mit `gs /G10` = `ca 0` (unsichtbar) genau auf der Position des Haupttexts,
    dann den Haupttext. `corel.remove_invisible` entfernt nur Pfade (f/S/B) mit Deckkraft 0, keinen Text, und läuft vor
    `text_to_curves` → die unsichtbare Kopie wird zu Kurven und von `find_stacked` als deckungsgleich mit dem Haupttext
    markiert (rot). Betroffen: Umrissansicht (`outline.compute` ruft `remove_invisible` gar nicht auf) und die Übergabe an
    CorelDRAW/CoCut (unsichtbare Buchstaben bleiben als Objekte mit Deckkraft 0 in der Datei; Markierung „2 Doppelkontur-
    Stellen (2201 mm)“). Ansatz: `remove_invisible` auch für Text (Tj/TJ/'/" bei ca 0 → nicht ausgeben bzw. Tr 3 und in
    `_text_to_paths` überspringen) und in `outline.compute` vor `text_to_curves` aufrufen.
    Nachtrag (Frage des Nutzers, warum in CorelDRAW bei der Schrift keine Markierung erscheint wie beim Pilz): `export`
    prüft Doppelkonturen VOR `text_to_curves` (Text wird dabei nicht untersucht, die 2 markierten Stellen sind echte
    Pfade), die Umrissansicht NACH `text_to_curves` – daher rot nur in der Umrissansicht. Mit dem Entfernen des
    unsichtbaren Texts erledigt sich beides.

22. Farben ersetzen: Schaltflächen für RDG_GLOSS und RDG_WHITE (Wunsch 15.11.2026, noch nicht bauen): „Funktion wie
    Schnittkontur“ – Objekte der markierten Farbe(n) verschmelzen und die gemeinsame Form in der Spotfarbe RDG_GLOSS
    (Lack) bzw. RDG_WHITE (Weiß) anlegen, je eigene Zeile im Dialog. Bei Platzmangel dürfen die drei Funktionen
    (Schneidekontur, Gloss, White) in einer Dropdown-Schaltfläche stehen.
    Geklärt (Nutzer, 15.11.2026): Weiß und Gloss als GEFÜLLTE FLÄCHE (keine Haarlinie). Die Stapelreihenfolge in der
    Datei ist egal – die Reihenfolge der Schichten wird in PrintFactory je nach Bedarf festgelegt. Darstellung in
    PageView wie in ProofView: überlagerte transparente Flächen, Gloss rosa und White mint/türkis (ProofView
    `render.FINISH_RGB`: White 122/222/214, Varnish/Gloss 244/171/183; Erkennung über `outline.finish_kind`).
    Schreibweise der Namen wie in den Dateien des Nutzers (`RDG_WHITE`, `RDG_GLOSS`, vgl. `A4_2024P_test_vital.pdf`).
    Ansatz: `recolor.CUT`-Weg verallgemeinern (Verwendung je Funktion; `_welded_contours` liefert die Form, statt `h S`
    füllen `f*`, überdruckend damit das Motiv in der Datei erhalten bleibt); Anzeige: Weiß/Lack-Separationen im
    Seitenbild nicht mit der Alternativfarbe deckend malen, sondern als halbtransparente Schicht in Rosa/Mint darüber.

- 1.7.11 (15.11.2026, gebaut, freigegeben 15.11.2026): Punkte 20–22. Geändert gegenüber 1.7.10: LIESMICH, `__init__`, `app.py`,
  `canvas.py`, `corel.py`, `outline.py`, `recolor.py`, `recolor_dialog.py`, `render.py`, `spots.py`.
  (20) `outline.CUT_OVER = "cut_page"`, `CUTS`, Eintrag in `MODES`; `canvas._outline_key` / `outline.compute` mit `in CUTS`,
  `_outline_only` unverändert (nur PLAIN/CUT blenden die Seite aus).
  (21) `corel.remove_invisible` auch für Text (Tj/TJ/'/" bei ca/CA 0 → `3 Tr` … alter Modus, bzw. nur sichtbarer Teil);
  `outline.compute` ruft es vor `text_to_curves`. Herbstmarkt: 63 statt 14 unsichtbare Objekte, doppelte Abschnitte in
  der Umrissansicht 36784 → 200 (echte Pfade). `corel._is_finish_obj`: Weiß/Lack/Schneidekontur zählen in
  `find_double_contours` nicht als deckungsgleich.
  (22) Zusatz des Nutzers: einer Fläche können alle drei RDG-Funktionen zugeordnet werden. `recolor.GLOSS = "g"`,
  `WHITE = "w"`, `SHAPE_USES`, `FILL_USES`, `SHAPE_DEFAULT` (CutContour / RDG_GLOSS Lab 77/29/6 / RDG_WHITE Lab 83/−33/−4);
  `_welded_contours(..., kinds=("line","fill"))` einmal je Farbe, `_contour_ops(fill=True)` behält die Füllregel,
  `_fill_setup` + `_overprint_gs` (ExtGState OP/op true, OPM 1), Reihenfolge im Zusatzinhalt Weiß, Lack, Kontur.
  Dialog: `b_cut` „✂ Kontur · Lack · Weiß“ mit Menü (`cut_menu`: drei Einträge, „Alle drei“, „Lack + Weiß“),
  `_cut(uses)`, `_shape_name`, `SHAPE_ROW`/`SHAPE_TIP`, Zeilen je `(key, use)`.
  Anzeige: `render.finish_info(path)` (einmal je Datei; `_finish_names` Vorprüfung, dann `recolor.scan_source` und je
  Variante eine temporäre Kopie `schicht_<hash>_<base|white|varnish>.pdf` per `rewrite_source` mit HIDE bzw.
  Schichtfarbe als Lab-Alternativfarbe), `render_pil` mischt Motiv + 0,5 × (Schicht − Motiv) je Art (numpy);
  `spots.PagePatcher` lässt Weiß/Lack aus. Grund: MuPDF simuliert kein Überdrucken und malt auch Separation /None.
  Getestet offscreen: Design.pdf und Praxisschild mit allen drei Funktionen, .pvcolors speichern/laden, Rückgängig.

## Erledigt mit 1.7.10 (14.11.2026, freigegeben, im Projekt)

- 1.7.10 (14.11.2026): Nachbesserung Schneidekontur (Rückmeldung mit Praxisschild: „Die Schnittkontur erst anwenden, wenn
  die Objekte verschmolzen sind“ – Turm aus Linien 124/172/180 und Flächen 123/173/179, Kontur lief nur um die Flächen).
  `recolor.near_color` (`CUT_TOL = 0.02`), `_scan_keys`; `_welded_contours` blendet nur noch Farben außerhalb der Gruppe
  (fast gleiche Farbe) aus – Flächen UND Konturen der Gruppe bleiben, `corel.export` wandelt die Linien in Objekte und
  verschmilzt alles; `rewrite_source`: fast gleiche Farben mit derselben Spotfarbe nur einmal (`covered`). Dialog:
  „✂ Schneidekontur“ auch für Farben, die nur als Kontur vorkommen (Zeile zählt Fläche + Kontur). Geändert gegenüber
  1.7.9: LIESMICH, `__init__`, `recolor.py`, `recolor_dialog.py`. Praxisschild Petrol: 35 Konturen, Turm eine Außenform.
  Punkt 19 ist nicht enthalten.

## Erledigt mit 1.7.8–1.7.9 (14.11.2026, freigegeben, im Projekt)

- 1.7.8 (14.11.2026): Punkte 15–17 gebaut. (16) `boxes.read`: MediaBox ins System von Crop-/TrimBox umgerechnet
  (`(x0, 0, x1, Höhe)`). (17) `recolor._walk(..., on_use, on_do, inherit)`: `_State.fk/sk/fp/sp`, Zählung je Farbangabe
  erst beim Malen (f/S/B, Text nach Tr, Bildmasken, Formen mit geerbter Farbe über `form_inh`); `scan_source.make_cb`;
  `Document.colors` lässt nie verwendete Prozessfarben weg. (15) `/PVt<Wortnummer>` je Buchstabe (`_text_tag`, `new_word`,
  `moved` mit `WORD_JOIN = 0.2`, `WORD_GAP = 200`), `cutprep._text_exact` kombiniert aufeinanderfolgende exakte Buchstaben
  gleicher Wortnummer/Farbe/Matrix zu einem Pfad. Tests: Design.pdf Seite 419,25 pt hoch, Umrisse deckungsgleich, nur noch
  eine „Kontur“-Zeile (Linie), 198 Buchstaben → 41 Objekte; Praxisschild 130 → 13; Save the Date 98 → 31.
- 1.7.9 (14.11.2026): Punkt 18 gebaut, baut auf 1.7.8 auf (geändert gegenüber 1.7.8: LIESMICH, `__init__`, `app.py`,
  `recolor.py`, `recolor_dialog.py`). Schneidekontur als Regel in „Farben ersetzen“ mit Verwendung `"c"` (`recolor.CUT`)
  je Füllfarbe: `_walk` puffert Pfade (`pathbuf`) und schreibt bei f/F/f* `q` + Spot-Kontur (`_cut_setup`: `0 w`, `[] 0 d`)
  + Pfad + `B`/`B*` + `Q`; Text mit `Tr 0` → `2 Tr` … `0 Tr`, danach Konturfarbe/-breite/Strichelung wiederhergestellt
  (`_State.sci/lw/ld`). Dialog: Knopf „✂ Schneidekontur“ (`_cut`, eigene Zeile `(key, "c")`, Spotfarbe = rechts markierte,
  sonst „CutContour“, `CUT_LAB` als Alternativfarbe; „Nicht drucken“ gilt nicht für c-Zeilen; `.pvcolors` mit use "c").
  Bekannte Grenzen: Bilder/Verläufe/Muster ohne Kontur; in eine Form geerbte Füllfarbe wird nicht erfasst.
  Tests: Design.pdf 229 Konturen (Umrissansicht 296 Linienzüge in „Schnitt/Stanz“), Praxisschild 193, Save the Date 15;
  Rendering sonst unverändert; CoCut-Aufbereitung lässt die Konturen als Linien stehen.
  Nachbesserung am selben Tag (Rückmeldung: „Gleichfarbige Elemente sind nicht mehr verschmolzen“ – Konturen der „3“ und
  „0“ kreuzten sich): Kontur jetzt um die Vereinigung je Farbe. `recolor._welded_contours(src, key, scan)`: alle anderen
  Farben per HIDE ausblenden, `corel.export(text, weld, smooth, strokes)`, daraus mit `_contour_ops` nur die Bahnen als
  `S` übernehmen und als eigenen Inhaltsstrom über die Seite legen (`q`/`Q` um den alten Inhalt). Das Inline-Verfahren
  (B / Tr 2 je Objekt) bleibt nur als Rückfall, wenn eine Seite nicht aufbereitet werden kann. Design.pdf: Creme 7
  Konturen, „30“ eine Außenform.

## Erledigt mit 1.7.7 (14.11.2026, freigegeben)

- 1.7.7 (14.11.2026, Wunsch: „Kurven glätten“ macht Text unsauber, Screenshot „a“): `text_to_curves(pdf, mark=)` setzt
  beim Neuaufbau jeden Buchstaben einzeln in `BMC /PVtext … EMC`; `_weld_collect` merkt dafür die Originalbefehle
  (`t_pre` = q + ggf. Clip + cm, `t_path` = Pfad + f + Q; Clip nur, wenn er den Buchstaben anschneidet, sonst PowerClip in
  CorelDRAW); `cutprep._text_exact` reicht Buchstaben unverändert durch (Farbe = vereinheitlichte Gruppenfarbe), außer sie
  überlappen ein gleichfarbiges Objekt (> 0,05 pt², STRtree), wurden von Weiß beschnitten oder angeschnitten;
  `strip_text_marks` entfernt Reste. Praxisschild 130 von 140 Buchstaben mit Originalkurven, Save the Date 98; Testdatei
  mit Tc −7 („Overlap“) wird verschmolzen, „Normal Text“ bleibt exakt. Dialog-Tooltip/Hinweis angepasst.

## Erledigt mit 1.7.2–1.7.6 (14.11.2026, freigegeben)

- 1.7.2 (14.11.2026): Punkte 12–14 gebaut; 1.7.3–1.7.6 Maximieren von CorelDRAW nachgebessert (Einzelheiten in VERSIONS.md). (12) `corel.is_cut_space`/`_cut_scol`: `_strokes` wandelt Konturen in
  Schneide-Spotfarben nicht um (Statistik `cut_kept`, „n Schneidekontur(en) als Linie belassen“); `_weld_collect` reicht
  sie als eigenes Objekt durch (Befehle q + gs + Clip + cm + Konturfarbe + w/J/j/M/d + Original-Pfad + S/s + Q; Fläche =
  Linienband für die Stapellogik; bei B/b Fläche als normales Objekt + Linie); `cutprep`: deckungsgleiche Schneidekonturen
  (≥ 98 %) entfallen mit „verdeckte entfernen“. (13) `cutprep.despike`: nur Formen mit Umkehrknoten (> 170°) werden
  geöffnet (buffer −/+ 0,03 pt, Gehrung, mitre_limit 20), „n Rückläufer bereinigt“; Praxisschild 4 bereinigt, Darstellung
  identisch zu 1.7.1. (14) `proofview_link._corel_maximize`: AppWindow.WindowState = 3 (Rückfall ShowWindow über
  AppWindow.Handle), Dokumentfenster WindowState = 3, ActiveView.ToFitPage(), Protokoll in `_corel_open.log`.

## Erledigt mit 1.7.1 (14.11.2026, ins Projekt übernommen)

- 1.7.1 (14.11.2026): Punkte 9–11 gebaut – Bilder werden beim Aufbereiten unverändert durchgereicht; Umrisse
  (neues Modul `outline.py`, ohne Ghostscript: `corel.collect_strokes` auf einer Kopie mit Text in Kurven, Bilder als
  Rahmen, `find_double_contours`; Modi Umrisse / über der Seite / Schnittvorschau über `corel.export` mit den
  CoCut-Einstellungen; `OutlineWorker`-Thread mit Cache; Taste U, Schaltfläche mit Menü, Legende in der Statusleiste);
  Lupe (Z, Strg + Rahmen, Alt+Klick, Esc). Beobachtung: Eine Schneidekontur als Linie (z. B. Spotfarbe „CutContour“,
  0,5 pt) wird von „Linien in Objekte“ zu einem schmalen Band mit zwei Konturen – in der Schnittvorschau sichtbar,
  beim Plotten doppelter Schnitt. Noch nicht geändert (Vorschlag: Konturen in Schneide-Spotfarben nicht umwandeln).

## Erledigt mit 1.7.0 (13.11.2026)

- Punkte 3, 5, 6, 7 und 8 gebaut und ins Projekt übernommen: Hintergründe als Doppelkontur (≥ 98 % bei großen
  Objekten), „Doppelte und verdeckte Objekte entfernen“, „Weiße Flächen weglassen (aussparen)“, „Kurven glätten“
  (`cutprep.py`, Schneider-Bézier-Fit), Farben immer vereinheitlicht; Rechtsklick „An CoCut übergeben …“.
- CoCut-Übergabe an der Workstation getestet: funktioniert (14.11.2026).

