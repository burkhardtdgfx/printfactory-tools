# Sammelliste SpotPalette

Wünsche für die nächste Version. Erst bauen, wenn der Nutzer „bauen“ sagt.
Ausgangsstand: SpotPalette 1.5.0 (`spotpalette/`); 1.5.1 (mehrsprachige Corel-Paletten) ausgeliefert, nicht bestätigt.

## Offen

1. Bezugsfarbe aus der Spotfarben-Bibliothek wählen (Wunsch 20.12.2026) im Fenster „Farbe suchen“:
   - Neben „Aus Farbliste“ eine Schaltfläche „Aus Bibliothek …“ → Auswahlfenster mit allen Farben der Bibliotheken, die die
     Suche gerade benutzt (Ordner wie ProofView/PrimeView, ausgeschaltete nur mit „auch ausgeschaltete“), dazu optional die
     geladenen Paletten. Suchfeld (Name, auch Teil wie „215“), Auswahl „alle Bibliotheken / eine Bibliothek“, Liste mit
     Farbfeld, Name, Bibliothek, L/a/b; Doppelklick oder „Übernehmen“ setzt L/a/b und startet die Suche.
   - Die gewählte Farbe als Bezug über der Ergebnisliste anzeigen („Bezug: PANTONE 215 C · PANTONE+ Solid Coated“, entfällt
     bei Änderung der L/a/b-Felder) und in den Ergebnissen weglassen bzw. als „= Bezug“ kennzeichnen (sonst Platz 1 mit ΔE 0).
   - Zusätzlich: Doppelklick auf ein Suchergebnis macht es zur neuen Bezugsfarbe (weitersuchen von dort).
   - Grundlage 1.5.1, falls bestätigt, sonst 1.5.0.

## Erledigt

### Farbe suchen (Lab → 10 nächste Spotfarben) – gewünscht am 3.12.2026, gebaut in 1.5.0

- Fenster „Farbe suchen“ (Strg+F, Rechtsklick „Ähnliche Spotfarben suchen …“), ΔE00/ΔE76, Quellen Bibliotheken aus den
  ProofView-Einstellungen bzw. PrintFactory-Ordner und geladene Paletten. Vom Nutzer bestätigt („1.5.0 läuft“).

### Eingabefelder (pf_style STYLE_VERSION 3) – gewünscht am 19.11.2026, mit 1.5.0 übernommen

- Eingabefelder (Wunsch 19.11.2026, für alle fünf Programme; `pf_style.py` mit STYLE_VERSION 3 liegt seit PrimeView 1.8.22 schon im Ordner – kommt mit der nächsten Version automatisch mit, nur noch prüfen): Klick ins Feld markiert den ganzen Inhalt, Tippen ersetzt ihn; Zahlenwerte werden beim Tippen (ca. 0,4 s Verzögerung) übernommen. Umsetzung in
  `pf_style.py` (in allen Programmen gleich) – Einzelheiten in `claude/SAMMELLISTE-PrimeView.md` Punkt 49.
- Dazu Zahlenfelder ohne Pfeile über Stylesheet (`_hide_spin_buttons`).

### Getrennte Ausgabeordner für XML und CxF – gewünscht am 6.11.2026, gebaut in 1.4.0

- Je Format ein eigener Zielordner, z. B. XML in den CorelDRAW-Palettenordner, CxF direkt nach
  `C:\Users\Public\PrintFactory\Libraries`. In der Gruppe „Ausgabe“ statt einer Ordnerzeile je Format eine
  („XML-Ordner“, „CxF-Ordner“), jeweils mit „neben der Quelldatei“ / Ordner und „…“; nur die Zeilen der angekreuzten
  Formate aktiv. Einstellungen getrennt merken (`out_mode_xml/out_dir_xml`, `out_mode_cxf/out_dir_cxf`; Migration aus
  `out_mode/out_dir`). „Zielordner öffnen“ als Menü je Format; Statuszeile/Tooltip zeigen beide Ziele.
- Schreibrechte: `C:\Users\Public\…` ist normalerweise beschreibbar; bei Fehlern klare Meldung je Datei.
  Hinweis, dass PrintFactory neue Bibliotheken ggf. erst nach Neustart bzw. neuem Einlesen zeigt (prüfen).

### Farbnamen vor dem Umwandeln anpassen – gewünscht am 6.11.2026, gebaut in 1.4.0

- Anlass: Mactac-ASE „9801-40 MACal Orange Gloss“ – „MACal“ im Namen ist überflüssig und bei MACast sogar falsch.
- Regeln je Palette (und optional „für alle Paletten“), wirken auf Vorschau, XML und CxF gleich:
  Text suchen/ersetzen (auch leer ersetzen = entfernen, optional regulärer Ausdruck), Präfix/Suffix hinzufügen,
  Leerzeichen normalisieren (doppelte, am Rand). Vorher → nachher in der Farbliste sichtbar (Spalte „Neuer Name“
  oder Tooltip), Konflikte (doppelte Namen nach der Regel) markieren.
- Einzelne Namen per Doppelklick in der Farbliste ändern (überschreibt die Regel für diese Farbe).
- Regeln mit der Palette merken (z. B. nach Quelldateiname in den Einstellungen), damit ein erneutes Umwandeln
  dasselbe Ergebnis liefert. Die bestehenden Optionen „Punkt am Ende entfernen“ / „nach Nummer sortieren“ bleiben
  und laufen vor den Regeln.
- Achtung: Der Name muss im RIP exakt zur Bibliothek passen – XML und CxF aus demselben Lauf haben deshalb immer
  dieselben Namen.

### CxF-Export (PrintFactory-Bibliothek) – gewünscht am 5.11.2026, gebaut in 1.3.0

- Stand 6.11.2026: PrintFactory liest die erzeugte CxF (vom Nutzer bestätigt). Format „CorelDRAW-XML“ /
  „PrintFactory-CxF“ (beide möglich), CMYK-Profil-Auswahl, CMYK → Lab über `icc.py` (A2B1, Gleitkomma).
  Ursprüngliche Anforderung:

- Zusätzlich zur CorelDRAW-XML eine **CxF3-Datei** ausgeben, die PrintFactory als Sonderfarben-Bibliothek liest
  (`C:\Users\Public\PrintFactory\Libraries`). Quelle beliebig: ASE, CorelDRAW-XML/-CPL, CxF.
- Aufbau wie die PrintFactory-Bibliotheken (Vorlage `HKS K.cxf`, Creator „PrintFactory“): Namespace
  `http://colorexchangeformat.com/CxF3-core`, `FileInformation` (Description = Bibliotheksname, Creator, CreationDate,
  GUID), je Farbe `<Object Name>` mit `ColorValues/ColorCIELab ColorSpecification="1"` (L, A, B),
  `ColorSpecificationCollection` Id 1: D50, 2_Degree, E308_Table5, WavelengthRange 380/10, Spectrum_Reflectance.
  Zeilenenden CRLF, UTF-8. Einmalig von Hand erzeugt und geprüft: `RDG.cxf` (5.11.2026, aus `RDG.xml` mit CutContour,
  RDG_WHITE, RDG_GLOSS, RDG_MetallicSilver).
- Lab-Quellen: Lab direkt übernehmen; **CMYK → Lab über ein wählbares CMYK-Profil**, relativ farbmetrisch (wie der
  PrintFactory Editor; Gegenprobe Avery849 CMYK 0/97,4/58,8/0 über FOGRA39 = 51,4/71/29, PF zeigt 51,1/71,4/28,7);
  Standard ISO Coated v2 / FOGRA39. Profil nicht mitliefern, sondern auswählen lassen (wie ProofView/PageView-Ordner
  `profile/`) bzw. das System-Farbprofilverzeichnis durchsuchen. RGB → Lab über sRGB. Für genaue Werte LittleCMS mit
  Fließkomma (Pillow-LAB ist 8 Bit, ±0,5) – z. B. wie in ProofView.
- UI: Ausgabeformat „CorelDRAW-XML“ / „PrintFactory-CxF“ / „beide“; bei CxF Profilauswahl für CMYK-Quellen und Hinweis,
  wenn Farben umgerechnet wurden. Zusatz/Dateiname für CxF ohne „_spot“ (Bibliotheksname = Dateiname in PrintFactory).
- Hinweis in der Hilfe: Funktionsfarben (CutContour, White, Gloss …) nur dann in eine Bibliothek aufnehmen, wenn die
  Zuordnung in PrintFactory (Schneidkontur, Tintenkanal) dadurch nicht überstimmt wird.
