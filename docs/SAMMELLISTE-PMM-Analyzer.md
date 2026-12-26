# Sammelliste PMM-Analyzer nach 2.8.0 (Stand 23.12.2026, noch nicht bauen)

Gebaut wird erst, wenn der Nutzer „bauen“ sagt. Danach Punkte hier streichen und in claude/VERSIONS.md beschreiben.

1. Später: Test weiterer Laminate (glänzend, seidenmatt, andere Hersteller) mit je einem Lauf oL/mL im selben Auftrag,
   dann prüfen, ob ein Modell (τ, F) reicht und ob die Bereichsgrenzen (±8 Punkte) und die Entscheidung gegen
   Cyan/Black noch passen.
2. ~~Eingabefelder~~ – erledigt mit 2.8.0 (kam über `pf_style.py` STYLE_VERSION 3, geprüft).
3. ~~3D-Gamut: neue Darstellung der Hüllen~~ – gebaut in 2.8.0 (GBD aus abgetasteten Geräteflächen über A2B1, schattiertes
   Volumen + graue Schale, Umschalter „Konvexe Hülle (wie bis 2.7)“; Einzelheiten in claude/VERSIONS.md). Offen aus diesem Punkt:
   - wie PrintFactory Orange/Red beim TAC zählt (im Test einfache Summe aller sechs Kanäle),
   - L*-Schnitte müssen aus der geglätteten 3D-Fläche kommen, nicht aus L*-Bändern der Rohpunkte (dort Spitzen durch dünn
     besetzte Farbtonsektoren),
   - Form an den Polen (Weiß/Schwarz) wirkt teils noch zu rund.
4. 3D-Gamut: Hülle am Schwarzpol (Wunsch 23.12.2026, Screenshot mit Wellen/Trichter über dem dunklen Bereich). Ursache: das GBD
   sortiert die Punkte nach Elevation um den Mittelpunkt L* 50; nahe dem Schwarzpol liegen die Segmente sehr schief und dünn
   besetzt, Auffüllen, `maximum_filter` und `max(…, R·0,97)` erzeugen dort Wellen. Vorschlag (im Sandkasten getestet, nicht
   gebaut): zylindrische Parametrisierung (L*-Raster cos-verteilt, dichter an den Polen, × Farbton): je Segment größte Chroma,
   Lücken je Farbton in L* interpolieren, Pole Chroma 0, glätten. Test OJ-3551GRA 6-Kanal: Fläche glatt ohne Wellen, Volumen
   851.000 gegen 843.000 (konvexe Hülle), 0,8 % der Punkte um höchstens 7,7 Lab-Einheiten außerhalb. Offen: Prüfung an
   Gelb/Cyan oben (Überhänge), eventuell Mischform (zylindrisch an den Polen, sphärisch in der Mitte).
