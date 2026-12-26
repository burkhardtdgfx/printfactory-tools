# Sammelliste ArgyllCal

Stand: 01.11.2026

- ArgyllCal 2.1.0 ist vom Nutzer freigegeben und liegt im Projekt unter `argyllcal/`
  (der alte Ordner `argyllkalibrator/` wurde entfernt). Einzelheiten in `claude/VERSIONS.md`.

## Icon C3 (Binärdateien nur in der ZIP: `argyllcal.ico`, `argyllcal/icon.png`)

- Monitor mit Fuß, auf dem Bildschirm der Gamutkörper aus `pmm_analyzer.ico` (256 px), oben und unten
  leicht angeschnitten; Messgerät (Puck) am Kabel rechts unten.
- Herstellung: Gamutkörper aus dem 256-px-Bild des PMM-Analyzer-Icons, Kurvenfeld (98,123–255,255)
  entfernt und per konvexer Hülle + Füllung rekonstruiert; auf der 1024-px-Fläche Körperhöhe 700,
  horizontal bei 40 % der Bildschirmbreite zentriert; Puck r = 145 bei (740, 575).
- Nach einem Icon-Wechsel zeigt Windows oft das alte Symbol (Icon-Cache): Explorer beenden,
  `IconCache.db` und `Explorer\iconcache*` löschen, Explorer neu starten.

## Offene Wünsche (nächste Version, erst bauen, wenn der Nutzer „bauen“ sagt)

1. Icon: Messgerät (Puck) etwas größer und weiter ins Zentrum des Monitors verschieben
   (bisher r = 145 bei (740, 575) auf 1024 px). Gamutkörper ggf. leicht nach links/kleiner,
   damit der Puck ihn nicht zu stark verdeckt; in 16/24/32 px prüfen.
2. Build schlanker: `requirements.txt` → `PySide6-Essentials>=6.8` statt `PySide6` (Addons wie WebEngine,
   Quick/QML, Multimedia/FFmpeg, 3D werden nicht gebraucht; `--exclude-module` hält deren DLLs/Plugins
   nicht zuverlässig fern). Bisher: Build-Ordner nach build.bat ~830 MB (davon `.venv` ~600 MB),
   installiertes Programm ~120 MB. Ziel: `.venv` ~200 MB, Programm kleiner. Optional nach PyInstaller
   `opengl32sw.dll` und `translations` außer Deutsch entfernen. In LIESMICH erwähnen, dass `.venv\`
   und `build\` nach dem Bauen gelöscht werden dürfen; bei vorhandener alter `.venv` (mit Addons) diese
   einmal löschen bzw. in build.bat `PySide6-Addons` deinstallieren. Gleiches später für PageView prüfen.
3. Eingabefelder (Wunsch 19.11.2026, für alle fünf Programme; `pf_style.py` mit STYLE_VERSION 3 liegt seit PrimeView 1.8.22 schon im Ordner – kommt mit der nächsten Version automatisch mit, nur noch prüfen): Klick ins Feld markiert den ganzen Inhalt, Tippen ersetzt ihn; Zahlenwerte werden beim Tippen (ca. 0,4 s Verzögerung) übernommen. Umsetzung in
   `pf_style.py` (in allen Programmen gleich) – Einzelheiten in `claude/SAMMELLISTE-PrimeView.md` Punkt 49.
