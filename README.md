# Programme rund um PrintFactory

Privates Repository für die eigenen Werkzeuge. Jeder Ordner ist ein eigenes Programm mit `build.bat`
(PyInstaller + Inno Setup).

| Ordner | Programm |
|---|---|
| `pmm-analyzer/` | PMM-Analyzer – Analyse von PrintFactory-PMMs und Certify-Reports |
| `proofview/` | ProofView – PDF-Viewer mit Softproof und Preflight |
| `primeview/` | PrimeView (bis 1.7.14 PageView) – PDF-Bearbeitung und Produktionsvorbereitung |
| `argyllcal/` | ArgyllCal – Monitorkalibrierung mit ArgyllCMS |
| `spotpalette/` | SpotPalette – Farbpaletten in CorelDRAW-Volltonpaletten umwandeln |

Versionen: freigegebene Stände stehen in `VERSIONEN.md` (Programm, Version, Commit). Jeder freigegebene Stand ist ein
eigener Commit mit der Nachricht `<Programm> <Version> freigegeben`. Git-Tags lassen sich aus den Claude-Sitzungen nicht
anlegen; bei Bedarf auf github.com unter Releases setzen.
Gemeinsame Module (`pf_style.py`, `spotlib.py`, `spot_rating.py`) immer in allen Ordnern gleich ändern.
Versionshistorie, Regeln und Sammellisten: `docs/` (aus dem claude.ai-Projekt „Printfactory RIP Software“).
Arbeitsregeln für Claude Code: `CLAUDE.md`. Offscreen-Tests: `tests/`.
