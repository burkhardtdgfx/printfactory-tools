# PMM-Analyzer: Funktion „Certify-Report einlesen“ (Konzept)

Stand 19.10.2026 · Entwurf aus dem Chat zur 751C-306-Untersuchung (umgesetzt ab PMM-Analyzer 2.4.x).
Archiviert am 25.12.2026 aus dem claude.ai-Projekt (`claude/certify-report-konzept.md`); maßgeblich ist heute
`pmm-analyzer/pf_certify.py` bzw. `pmm-analyzer/certify_view.py`.

## Ziel

PrintFactory-Certify-Reports (PDF) neben der zugehörigen PMM auswerten:
Richtung der Abweichungen sehen (ΔL/Δa/Δb statt nur dE), zwei Reports vergleichen
und jedes Feld mit den passenden PMM-Einstellungen verbinden.

## Laden

- Datei-Menü: „Certify-Report hinzufügen…“, zusätzlich Drag & Drop einer PDF.
- Zuordnung zu A oder B automatisch über `header['printer_profile']`
  (z. B. `MD5_100G > Color - 720x1440 - 16 Pass (09b_K60 LK75) > Proofing`) gegen Medium + Modusname
  der geladenen PMM. Kein Treffer → nachfragen.
- Mehrere Reports pro PMM möglich (z. B. Proofing und Visual Match), Auswahl per Dropdown.

## Neue Ansicht „Zertifizierung“

1. Kopfzeile: Job, Variante, Datum, Messbedingung, Referenz. Proofing prüft 50 %-Spot-Tonwerte gegen
   echte Referenzwerte, die Produktionsvarianten gegen Lab 100/0/0 (Aussage PrintFactory-Support).
2. Kennzahl-Kacheln: Substrate, Average, Maximum, Primary C/M/Y/K, Spot maximum, Primaries,
   Grays Average/Maximum, jeweils Wert / Toleranz, grün/rot.
3. Feldtabelle: sortierbar (Standard: dE absteigend), Filter Alle / nur Fail / Spots / Grau / Primär.
   Spalten: Farbfeld Referenz + Messung (Lab → sRGB), Feld, Referenz Lab, Messung Lab, ΔL, Δa, Δb, dE00.
4. a*/b*-Diagramm: pro Feld ein Pfeil Referenz → Messung (z. B. Rotstich der K-Rampe bei OJ_3551GRA).

## Seitenleiste (zum angeklickten Feld)

- Einstellungen der Variante aus der PMM: Intent, DeviceLinkType, MulticolorStart (fehlend = „aus“),
  BlackGeneration, Spot-Schwarzaufbau (SpotBlackStart/Max).
- Substrat-Feld: ICC-Weißpunkt gegen gemessenes Papier (ΔE).
- K 100 %: Schwarzpunkt des Profils (`bkpt`) gegen Messung.

## Vergleich A/B

Report zu A und B → Tabelle mit `dE A | dE B | Differenz`, Sortierung nach größter Änderung.

## HTML-Report

Zusätzlicher Abschnitt: Kacheln, Fail-Felder, Pfeildiagramm.

## Grenzen

- Nur Inhalt des PDFs; der Farbaufbau aus „Inspect Job“ steht nicht im Report.
- Defekte Schriftkodierung in vielen PrintFactory-PDFs: feste Zeichenverschiebung, Prüfung über den bekannten
  Referenzwert C100 = 54.99 / -37.00 / -49.99.

## Modul `pf_certify.py`

`read_certify_report(path) -> dict` (Abhängigkeit: `pymupdf`)

```
{
  'garbled_font': bool,
  'header':  {'printer_profile', 'variant', 'date', 'measurement'},
  'summary': {'Primary K': {'dE': 3.06, 'tol': 3.0, 'pass': False}, ...},   # 11 Kennzahlen
  'patches': [{'name': '751C-306 50%', 'kind': 'spot'|'process',
               'ref': (L,a,b), 'meas': (L,a,b), 'dL', 'da', 'db', 'dE'}, ...]
}
```

Getestet (19.10.2026) mit 5 Reports: OJ_3551GRA (10), MD5_100G 09a, 09a (copy/WP), 09b_K60 LK75, decal_PV_75 (2).
Jeweils 11 Kennzahlen, 72 Prozessfelder, 22 bzw. 24 Spotfelder.

Zeichenzuordnung bei defekter Schrift (PyMuPDF-Text): a–z = Zeichencode − 69, A–Z = − 68, Ziffern 1–9 = Code 203–211,
`Ô` = 0, `Þ` = `.`, `ñ` = `-`, `ß` = `:`, `Ĩ` = Leerzeichen, `ĕ` = `%`, `ī` = `+`, `į` = `>`.
